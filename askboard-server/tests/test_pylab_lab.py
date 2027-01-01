"""Python Lab, everything but runs (plan 11 section 7, Tests): limits, live checks, Black, saved scripts and their
versions, runtime environments, saving an output as a dataset (the "rolling average" done-when), SQL Lab's inline
preview, organization isolation and permissions.

No sandbox is needed: an output is made by writing its Parquet file into artifact storage and inserting the job and
artifact rows directly, as a finished run would have. The image's package list is replaced with a fixed one.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import func, select

from app.core import clock
from app.db import platform_session
from app.models import AuditEntry, DatasetImport, QueryHistory, WorkspaceFeatureSwitch
from app.models.python_lab import PythonLabArtifact, PythonLabEnvironment, PythonLabJob, PythonLabScriptVersion
from app.pylab import checks, packages, storage
from app.pylab import constants as c
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_charts import preview as chart_preview
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_security_policies import make as make_rule
from tests.test_security_policies import role
from tests.test_sqllab import set_guardrail, upload_demo, wait

BASE = {
    "pandas": "3.1.2",
    "numpy": "2.5.5",
    "scipy": "1.18.1",
    "scikit-learn": "1.10.0",
    "matplotlib": "3.11.2",
    "plotly": "7.3.0",
    "pyarrow": "27.0.0",
}
ENV_KEYS = [
    "name", "description", "python_version", "packages", "resource_limits", "network_policy", "allowed_hosts", "id",
    "status", "is_default", "is_system", "built_at", "script_count", "created_at", "updated_at",
]  # fmt: skip
SCRIPT_ITEM_KEYS = {
    "id", "name", "description", "environment_id", "version", "inputs", "created_by", "created_by_name", "updated_by",
    "updated_by_name", "created_at", "updated_at",
}  # fmt: skip
STAGED = {"alias": "sales", "type": "sql", "connection_id": 12, "connection_name": "demo sales",
          "schema": "demo_sales", "sql": "SELECT * FROM demo_sales LIMIT 500", "row_limit": 10000}  # fmt: skip


@pytest.fixture(autouse=True)
def image_packages(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sandbox image's packages, fixed for these tests (the real list is pylab-runtime/requirements.txt)."""
    monkeypatch.setattr(packages, "base_packages", lambda: dict(BASE))


def default_env(api: Api) -> dict[str, Any]:
    return next(e for e in data(api.get("/python-lab/environments?page_size=100&page=1")) if e["is_default"])


def new_env(api: Api, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"name": "Forecasting", "description": "Pinned for the forecasts", "python_version": "3.12",
                            "packages": ["pandas==3.1.2"], **extra}  # fmt: skip
    response = api.post("/python-lab/environments", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def new_script(api: Api, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"name": "Daily Revenue Transformation", "description": "Revenue by region",
                            "code": c.STARTER_SCRIPT, "inputs": [STAGED], **extra}  # fmt: skip
    response = api.post("/python-lab/scripts", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def make_output(
    org: Org,
    user_id: int,
    table: pa.Table | None = None,
    *,
    kind: str = "dataframe",
    name: str = "monthly_revenue_with_growth",
    dtypes: dict[str, str] | None = None,
    expires_in: timedelta = timedelta(days=30),
    inputs: list[dict[str, Any]] | None = None,
) -> str:
    """A finished run's output, as the runner leaves it: the file in artifact storage, a job row and an artifact row."""
    artifact_id = uuid.uuid4()
    relpath = storage.artifact_relpath(org.id, artifact_id, kind)
    path = storage.path_of(relpath)
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "dataframe":
        assert table is not None
        pq.write_table(table, path)
    else:
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    now = clock.now()
    with platform_session() as db:
        job = PythonLabJob(organization_id=org.id, user_id=user_id, status="succeeded", code="lab.output('x', df)",
                           inputs=inputs or [], artifact_count=1, duration_ms=776, started_at=now,
                           finished_at=now)  # fmt: skip
        db.add(job)
        db.flush()
        db.add(
            PythonLabArtifact(
                id=artifact_id, organization_id=org.id, job_id=job.id, position=0, kind=kind, name=name,
                mime_type="application/vnd.apache.parquet" if kind == "dataframe" else "image/png",
                byte_size=path.stat().st_size, row_count=table.num_rows if table is not None else None,
                schema=[{"name": k, "type": v} for k, v in (dtypes or {}).items()] or None, storage_path=relpath,
                expires_at=now + expires_in,
            )
        )  # fmt: skip
        db.commit()
    return str(artifact_id)


def monthly_growth() -> tuple[pa.Table, dict[str, str]]:
    """A sample output: 22 months of revenue, month-on-month growth and a 3-month rolling average,
    worked out with pandas from a daily sales table. The first growth and the first two averages are empty: growth is
    a real float NaN in the file, the rolling average a Parquet null (pandas writes NaN either way, by path)."""
    days = pd.date_range("2025-01-01", "2026-10-31", freq="D")
    daily = pd.DataFrame({"sold_on": days, "revenue": [1000.0 + (i % 31) * 10 + i for i in range(len(days))]})
    monthly = daily.groupby(daily["sold_on"].dt.to_period("M"))["revenue"].sum()
    df = pd.DataFrame({"month": monthly.index.to_timestamp(), "revenue": monthly.to_numpy()})
    df["growth_pct"] = df["revenue"].pct_change() * 100
    df["rolling_3m"] = df["revenue"].rolling(3).mean()
    table = pa.table(
        {
            "month": pa.array(df["month"]),
            "revenue": pa.array(df["revenue"]),
            "growth_pct": pa.array(df["growth_pct"].to_numpy(), from_pandas=False),  # NaN stays NaN
            "rolling_3m": pa.array(df["rolling_3m"], from_pandas=True),  # NaN becomes null
        }
    )
    return table, {name: str(df[name].dtype) for name in df.columns}


# --- Limits (6.1, 4.12) --------------------------------------------------------------------------------------------


def test_limits_reply_follows_the_guardrails(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/python-lab/limits")) == {
        "max_code_bytes": 20000, "max_timeout_seconds": 10, "max_concurrent_jobs": 5, "max_input_rows": 100000,
        "max_inputs": 20, "max_output_mb": 200, "max_artifacts_per_job": 50, "max_log_bytes": 20000,
        "artifact_retention_days": 30, "cpu": 1.0, "memory_mb": 512, "network_policy": "none",
        "can_manage_environments": True,
    }  # fmt: skip
    assert list(data(api.get("/python-lab/limits"))) == list(
        ["max_code_bytes", "max_timeout_seconds", "max_concurrent_jobs", "max_input_rows", "max_inputs",
         "max_output_mb", "max_artifacts_per_job", "max_log_bytes", "artifact_retention_days", "cpu", "memory_mb",
         "network_policy", "can_manage_environments"]
    )  # fmt: skip
    # The guardrails screen (phase 07) moves the run row's numbers.
    set_guardrail(api, "python_timeout_seconds", "5")
    set_guardrail(api, "python_memory_mb", "256")
    set_guardrail(api, "python_max_result_rows", "5000")
    moved = data(api.get("/python-lab/limits"))
    assert (moved["max_timeout_seconds"], moved["memory_mb"], moved["max_input_rows"]) == (5, 256, 5000)
    # An environment's own lower limits win for its tab.
    env = new_env(api, resource_limits={"cpu": 0.5, "memory_mb": 200, "timeout_seconds": 3, "max_output_mb": 50})
    tab = data(api.get(f"/python-lab/limits?environment_id={env['id']}"))
    assert (tab["max_timeout_seconds"], tab["memory_mb"], tab["cpu"], tab["max_output_mb"]) == (3, 200, 0.5, 50)
    assert api.get("/python-lab/limits?environment_id=999999").status_code == 404


def test_can_manage_environments_follows_the_rights(org_a: Org) -> None:
    grant(org_a, org_a.member.id, "python_lab.run.execute", role_name="Python runner")
    member = signed_in(org_a, "member")
    assert data(member.get("/python-lab/limits"))["can_manage_environments"] is False
    grant(org_a, org_a.member.id, "python_lab.environment.edit", role_name="Environment editor")
    assert data(signed_in(org_a, "member").get("/python-lab/limits"))["can_manage_environments"] is True


# --- Validate (6.4, 4.6) -------------------------------------------------------------------------------------------


def test_the_starter_script_validates_and_pandas_is_not_missing(org_a: Org) -> None:
    api = signed_in(org_a)
    reply = data(api.post("/python-lab/validate", json={"code": c.STARTER_SCRIPT}))
    assert reply == {"valid": True, "errors": [], "warnings": [], "imports": ["pandas"], "missing_packages": [],
                     "outputs_detected": ["summary"]}  # fmt: skip


def test_validate_warns_about_the_network_missing_packages_and_scripts_that_show_nothing(org_a: Org) -> None:
    api = signed_in(org_a)
    code = (
        "import requests\n"
        "import os.path, sklearn.linear_model\n"
        "from matplotlib import pyplot as plt\n"
        "import dateutil\n"
        "import prophet\n"
        "x = __import__('socket')\n"
        "lab.output('first', x)\n"
        "lab.output(name='second', value=x)\n"
        "lab.output(f'{x}', x)\n"
        "lab.output('first', x)\n"
    )
    reply = data(api.post("/python-lab/validate", json={"code": code}))
    assert reply["valid"] is True and reply["errors"] == []
    assert reply["imports"] == ["requests", "os", "sklearn", "matplotlib", "dateutil", "prophet", "socket"]
    # sklearn is scikit-learn, dateutil comes with pandas; requests and prophet aren't in the image.
    assert reply["missing_packages"] == ["requests", "prophet"]
    assert reply["outputs_detected"] == ["first", "second"]
    assert reply["warnings"] == [
        {"line": 1, "col": 1, "message": "requests: network and other programs aren't available in the Python editor."},
        {"line": 5, "col": 1, "message": "prophet isn't installed in the Python editor."},
        {"line": 6, "col": 5, "message": "socket: network and other programs aren't available in the Python editor."},
    ]
    quiet = data(api.post("/python-lab/validate", json={"code": "import pandas as pd\nx = 1\n"}))
    assert quiet["warnings"] == [{"line": 1, "col": 1, "message": checks.SHOWS_NOTHING}]
    # A script that leaves a df is shown as "df", so it gets no warning.
    assert data(api.post("/python-lab/validate", json={"code": "df = 1\n"}))["warnings"] == []


def test_validate_reports_syntax_errors_and_size(org_a: Org) -> None:
    api = signed_in(org_a)
    broken = data(api.post("/python-lab/validate", json={"code": "x = 1\nif x\n    y = 2\n"}))
    assert broken["valid"] is False and broken["imports"] == [] and broken["outputs_detected"] == []
    assert broken["errors"] == [{"line": 2, "col": 5, "message": "expected ':'"}]
    indented = data(api.post("/python-lab/validate", json={"code": "x = 1\n  y = 2\n"}))
    assert indented["errors"] == [{"line": 2, "col": 2, "message": "unexpected indent"}]
    code = "df = 1\n" + ("# " + "x" * 97 + "\n") * 250  # 100 bytes a line: line 201 crosses 20,000 bytes
    reply = data(api.post("/python-lab/validate", json={"code": code}))
    assert reply["valid"] is False
    assert reply["errors"] == [{"line": 201, "col": 1, "message": "The script is longer than 20,000 bytes."}]


# --- Format (6.5) --------------------------------------------------------------------------------------------------


def test_format_applies_black_and_refuses_invalid_code(org_a: Org) -> None:
    api = signed_in(org_a)
    messy = "import pandas as pd\nx=pd.DataFrame( {'a':[1,2]} )\nif True :\n        y = [1,\n  2,3]\n"
    assert data(api.post("/python-lab/format", json={"code": messy})) == {
        "code": 'import pandas as pd\n\nx = pd.DataFrame({"a": [1, 2]})\nif True:\n    y = [1, 2, 3]\n'
    }
    # Already formatted code comes back as it was.
    tidy = 'import pandas as pd\n\ndf = pd.DataFrame({"a": [1, 2]})\nlab.output("summary", df)\n'
    assert data(api.post("/python-lab/format", json={"code": tidy})) == {"code": tidy}
    refused = api.post("/python-lab/format", json={"code": "x = 1\nif x\n    y = 2\n"})
    assert refused.status_code == 400
    assert error(refused)["code"] == "invalid_code"
    assert error(refused)["message"] == "Format needs valid Python: expected ':' (line 2)."
    assert error(refused)["details"] == {"line": 2, "col": 5}


# --- Scripts and versions (6.14, 6.15, 4.11) -----------------------------------------------------------------------


def test_save_version_open_an_old_version_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/python-lab/scripts?page_size=100&page=1")) == []
    script = new_script(api)
    env = default_env(api)
    assert script["version"] == 1 and script["latest_version"] == 1 and script["code"] == c.STARTER_SCRIPT
    assert script["environment_id"] == env["id"] and script["inputs"] == [STAGED]
    assert script["created_by_name"] == "Admin Bluebird" and script["updated_by_name"] == "Admin Bluebird"

    # Saving again keeps the earlier version too.
    second = api.post(f"/python-lab/scripts/{script['id']}/versions", json={"code": "df = 2\n", "inputs": []})
    assert second.status_code == 201, second.text
    assert data(second)["version"] == 2 and data(second)["code"] == "df = 2\n" and data(second)["inputs"] == []
    old = data(api.get(f"/python-lab/scripts/{script['id']}?version=1"))
    assert (old["version"], old["latest_version"], old["code"], old["inputs"]) == (1, 2, c.STARTER_SCRIPT, [STAGED])
    assert api.get(f"/python-lab/scripts/{script['id']}?version=9").status_code == 404
    versions = data(api.get(f"/python-lab/scripts/{script['id']}/versions"))
    assert [(v["version"], v["is_current"]) for v in versions] == [(2, True), (1, False)]
    assert versions[0]["created_by_name"] == "Admin Bluebird"

    # A rename makes no new version; the list holds no code.
    renamed = data(api.patch(f"/python-lab/scripts/{script['id']}", json={"name": "Revenue by region"}))
    assert renamed["name"] == "Revenue by region" and renamed["version"] == 2
    [item] = data(api.get("/python-lab/scripts?page_size=100&page=1"))
    assert set(item) == SCRIPT_ITEM_KEYS and item["version"] == 2 and item["name"] == "Revenue by region"
    assert default_env(api)["script_count"] == 1

    deleted = api.delete(f"/python-lab/scripts/{script['id']}")
    assert deleted.status_code == 200 and data(deleted) == {"id": script["id"], "deleted": True}
    assert api.get(f"/python-lab/scripts/{script['id']}").status_code == 404
    with platform_session() as db:
        left = db.scalar(select(func.count()).select_from(PythonLabScriptVersion))
        actions = [a for a, in db.execute(select(AuditEntry.action).where(AuditEntry.entity_type == "python_script")
                                          .order_by(AuditEntry.id))]  # fmt: skip
    assert left == 0
    assert actions == ["create", "update", "update", "delete"]


def test_script_names_are_unique_ignoring_case_and_search_finds_them(org_a: Org) -> None:
    api = signed_in(org_a)
    first = new_script(api)
    taken = api.post("/python-lab/scripts", json={"name": "daily revenue TRANSFORMATION", "code": "df = 1\n"})
    assert taken.status_code == 409
    assert error(taken)["code"] == "name_taken" and error(taken)["message"] == "A script with this name already exists."
    other = new_script(api, name="Churn model", description="Weekly churn by plan")
    renamed = api.patch(f"/python-lab/scripts/{other['id']}", json={"name": "DAILY REVENUE transformation"})
    assert renamed.status_code == 409
    assert error(api.post("/python-lab/scripts", json={"name": "  ", "code": ""}))["details"] == {
        "fields": {"name": "This field is required."}
    }
    assert [s["id"] for s in data(api.get("/python-lab/scripts?q=churn"))] == [other["id"]]
    assert [s["id"] for s in data(api.get("/python-lab/scripts?q=region"))] == [first["id"]]
    assert data(api.get("/python-lab/scripts?q=100%25")) == []
    paged = api.get("/python-lab/scripts?page_size=1&page=2")
    assert paged.json()["meta"] == {"page": 2, "page_size": 1, "total": 2} and len(data(paged)) == 1
    too_long = api.post("/python-lab/scripts", json={"name": "Big", "code": "#" * 20_001})
    assert too_long.status_code == 400 and error(too_long)["code"] == "code_too_large"
    bad_env = api.post("/python-lab/scripts", json={"name": "Elsewhere", "code": "", "environment_id": 999999})
    assert bad_env.status_code == 400 and error(bad_env)["details"]["fields"] == {
        "environment_id": "Pick an environment of this workspace."
    }


# --- Environments (6.2, 6.3, 4.7) ----------------------------------------------------------------------------------


def test_the_default_environment_is_listed(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.get("/python-lab/environments?page_size=100&page=1")
    [env] = data(response)
    assert response.json()["meta"] == {"page": 1, "page_size": 100, "total": 1}
    assert list(env) == ENV_KEYS
    assert {k: env[k] for k in ENV_KEYS if k not in ("id", "built_at", "created_at", "updated_at")} == {
        "name": "Default", "description": "Used by every run that doesn't name another environment.",
        "python_version": "3.12", "packages": [],
        "resource_limits": {"cpu": 1.0, "memory_mb": 512, "timeout_seconds": 600, "max_output_mb": 200},
        "network_policy": "none", "allowed_hosts": [], "status": "ready", "is_default": True, "is_system": False,
        "script_count": 0,
    }  # fmt: skip
    assert env["created_at"].endswith("Z")


def test_environments_pin_only_the_image_packages_and_have_no_network(org_a: Org) -> None:
    api = signed_in(org_a)
    wanted = {"cpu": 8, "memory_mb": 4096, "timeout_seconds": 600, "max_output_mb": 50}
    env = new_env(api, packages=["Pandas==3.1.2", "scikit_learn==1.10.0"], resource_limits=wanted)
    assert env["status"] == "ready" and env["is_default"] is False and env["image_tag"] == "algoinsight-pylab:base"
    assert env["packages"] == ["pandas==3.1.2", "scikit-learn==1.10.0"]
    # Capped at the ceilings: timeout 10 s and 512 MB (the guardrails' maximums), 2 CPUs.
    assert env["resource_limits"] == {"cpu": 2.0, "memory_mb": 512, "timeout_seconds": 10, "max_output_mb": 50}
    assert "No build needed" in env["build_log"]
    assert data(api.get(f"/python-lab/environments/{env['id']}"))["build_log"] == env["build_log"]

    def refused(body: dict[str, Any]) -> dict[str, Any]:
        response = api.post("/python-lab/environments", json={"name": "Other", **body})
        assert response.status_code == 400, response.text
        return error(response)

    unknown = refused({"packages": ["prophet==1.1.6"]})
    assert unknown["code"] == "package_not_available"
    assert unknown["message"] == (
        "prophet isn't in the Python editor image. Environments can pin only the packages it already has."
    )
    assert unknown["details"]["fields"] == {"packages": unknown["message"]}
    version = refused({"packages": ["pandas==2.2.3"]})
    assert version["message"] == "pandas is available only at version 3.1.2 in the Python editor."
    assert refused({"packages": ["pandas>=2"]})["message"] == (
        "Write each package as name==version, for example pandas==3.1.2."
    )
    assert refused({"packages": ["numpy==2.5.5", "NumPy==2.5.5"]})["message"] == "numpy is listed twice."
    network = refused({"network_policy": "allowlist", "allowed_hosts": ["api.example.com"]})
    assert (network["code"], network["message"]) == ("not_supported", "Python editor runs have no network.")
    assert refused({"allowed_hosts": ["api.example.com"]})["code"] == "not_supported"
    wrong_python = refused({"python_version": "3.11"})
    assert wrong_python["details"]["fields"] == {"python_version": "The Python editor runs Python 3.12."}
    taken = api.post("/python-lab/environments", json={"name": "FORECASTING"})
    assert taken.status_code == 409 and error(taken)["code"] == "name_taken"

    edited = data(api.patch(f"/python-lab/environments/{env['id']}", json={"packages": ["numpy==2.5.5"],
                                                                         "description": "Numbers only"}))  # fmt: skip
    assert edited["packages"] == ["numpy==2.5.5"] and edited["description"] == "Numbers only"
    assert edited["name"] == "Forecasting" and edited["status"] == "ready"
    assert api.patch(f"/python-lab/environments/{env['id']}", json={"network_policy": "all"}).status_code == 400


def test_the_default_and_environments_in_use_cant_be_deleted_and_set_default_moves_the_flag(org_a: Org) -> None:
    api = signed_in(org_a)
    default = default_env(api)
    refused = api.delete(f"/python-lab/environments/{default['id']}")
    assert refused.status_code == 409 and error(refused)["code"] == "environment_in_use"
    env = new_env(api)
    script = new_script(api, environment_id=env["id"])
    in_use = api.delete(f"/python-lab/environments/{env['id']}")
    assert in_use.status_code == 409
    assert error(in_use)["message"] == "Move its scripts to another environment first."
    assert data(api.get(f"/python-lab/environments/{env['id']}"))["script_count"] == 1

    moved = api.post(f"/python-lab/environments/{env['id']}/set-default")
    assert moved.status_code == 200 and data(moved)["is_default"] is True
    listed = data(api.get("/python-lab/environments"))
    assert [(e["name"], e["is_default"]) for e in listed] == [("Forecasting", True), ("Default", False)]
    # The old default (no scripts) can go now; the new one can't, as the default and as its script's environment.
    assert api.delete(f"/python-lab/environments/{default['id']}").status_code == 200
    assert data(api.get("/python-lab/scripts"))[0]["environment_id"] == env["id"] == script["environment_id"]
    assert api.delete(f"/python-lab/environments/{env['id']}").status_code == 409
    with platform_session() as db:
        actions = [a for a, in db.execute(select(AuditEntry.action)
                                          .where(AuditEntry.entity_type == "python_environment")
                                          .order_by(AuditEntry.id))]  # fmt: skip
    assert actions == ["create", "set_default", "delete"]


# --- Save an output as a dataset (6.12, 4.10) ----------------------------------------------------------------------


def test_a_rolling_average_saved_as_a_dataset_is_read_by_charts_with_duckdb(org_a: Org) -> None:
    """The OVERVIEW done-when: a rolling average worked out in Python is saved as a dataset a chart can use."""
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    table, dtypes = monthly_growth()
    inputs = [{**STAGED, "connection_id": connection_id}]
    artifact_id = make_output(org_a, org_a.admin.id, table, dtypes=dtypes, inputs=inputs)
    body = {"name": "Monthly Revenue With Growth", "description": "Rolling 3-month average"}
    response = api.post(f"/python-lab/artifacts/{artifact_id}/dataset", json=body)
    assert response.status_code == 201, response.text
    dataset = data(response)
    assert dataset["name"] == "Monthly Revenue With Growth"
    assert (dataset["source_type"], dataset["query_mode"]) == ("python", "import")
    assert dataset["refresh_schedule"] == "manual" and dataset["column_count"] == 4
    assert dataset["import_status"] == "succeeded" and dataset["imported_row_count"] == 22
    assert dataset["connection_id"] == connection_id and dataset["sql_text"] is None
    with platform_session() as db:
        job_id = db.scalar(select(PythonLabArtifact.job_id).where(PythonLabArtifact.id == uuid.UUID(artifact_id)))
        record = db.scalar(select(DatasetImport).where(DatasetImport.dataset_id == dataset["id"]))
        assert record is not None
        stored = (record.status, record.trigger, record.row_count, [p["path"] for p in record.parts])
    assert dataset["extra_json"]["python_job_id"] == job_id
    assert stored == ("succeeded", "python", 22, ["part-0001.parquet"])
    columns = {col["column_name"]: col for col in data(api.get(f"/datasets/{dataset['id']}/columns"))}
    assert {name: col["data_type"] for name, col in columns.items()} == {
        "month": "datetime64[ns]", "revenue": "float64", "growth_pct": "float64", "rolling_3m": "float64",
    }  # fmt: skip
    assert columns["month"]["is_temporal"] is True

    # A Phase 04 chart reads the snapshot through DuckDB; the empty values arrive as null.
    reply = chart_preview(api, dataset["id"], "table",
                          {"queryMode": "raw", "rawColumns": ["month", "growth_pct", "rolling_3m"]})  # fmt: skip
    assert reply.status_code == 200, reply.text
    body = data(reply)
    assert body["summary"]["engine"] == "duckdb"
    rows = sorted(body["rows"], key=lambda r: str(r["month"]))
    assert len(rows) == 22
    assert rows[0]["growth_pct"] is None and rows[0]["rolling_3m"] is None and rows[1]["rolling_3m"] is None
    assert isinstance(rows[1]["growth_pct"], float) and isinstance(rows[2]["rolling_3m"], float)

    # The dataset keeps its own copy: the artifact's file going away doesn't touch it.
    with platform_session() as db:
        found = db.get(PythonLabArtifact, uuid.UUID(artifact_id))
        assert found is not None
        storage.path_of(found.storage_path).unlink()
    assert len(data(chart_preview(api, dataset["id"], "table", {"queryMode": "raw", "rawColumns": ["month"]}))
               ["rows"]) == 22  # fmt: skip
    gone = api.post(f"/python-lab/artifacts/{artifact_id}/dataset", json={"name": "Again"})
    assert gone.status_code == 410 and error(gone)["code"] == "artifact_expired"


def test_saving_an_output_checks_kind_expiry_name_and_rights(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    table = pa.table({"region": ["North America", "Europe"], "revenue": [111625.0, 52599.75]})
    dtypes = {"region": "object", "revenue": "float64"}
    artifact_id = make_output(org_a, org_a.admin.id, table, name="revenue_by_region", dtypes=dtypes)
    path = f"/python-lab/artifacts/{artifact_id}/dataset"
    assert api.post(path, json={"name": "Revenue By Region"}).status_code == 201
    again = api.post(path, json={"name": "revenue by region"})
    assert again.status_code == 409 and error(again)["code"] == "name_taken"
    assert error(again)["message"] == "A dataset with this name already exists."
    assert api.post(path, json={"name": " "}).status_code == 400

    image = make_output(org_a, org_a.admin.id, kind="image", name="chart")
    not_table = api.post(f"/python-lab/artifacts/{image}/dataset", json={"name": "Chart"})
    assert not_table.status_code == 400 and error(not_table)["code"] == "not_a_table"
    assert error(not_table)["message"] == "Only table results can be saved as a dataset."
    old = make_output(org_a, org_a.admin.id, table, dtypes=dtypes, expires_in=timedelta(seconds=-1))
    expired = api.post(f"/python-lab/artifacts/{old}/dataset", json={"name": "Old"})
    assert expired.status_code == 410 and error(expired)["code"] == "artifact_expired"
    assert api.post(f"/python-lab/artifacts/{uuid.uuid4()}/dataset", json={"name": "X"}).status_code == 404
    assert api.post("/python-lab/artifacts/not-a-uuid/dataset", json={"name": "X"}).status_code == 404

    # Another workspace's output is not found.
    assert signed_in(org_b).post(path, json={"name": "Stolen"}).status_code == 404

    # A member needs save_dataset and datasets.manage, and sees only their own runs' outputs without view_all.
    member_id = org_a.member.id
    grant(org_a, member_id, "python_lab.artifact.save_dataset", role_name="Saver")
    member = signed_in(org_a, "member")
    assert member.post(path, json={"name": "Mine"}).status_code == 403  # no datasets.manage
    grant(org_a, member_id, "datasets.manage", role_name="Dataset manager")
    member = signed_in(org_a, "member")
    assert member.post(path, json={"name": "Mine"}).status_code == 404  # the admin's run
    own = make_output(org_a, member_id, table, dtypes=dtypes)
    assert member.post(f"/python-lab/artifacts/{own}/dataset", json={"name": "Mine"}).status_code == 201
    grant(org_a, member_id, "python_lab.run.view_all", role_name="Run watcher")
    assert signed_in(org_a, "member").post(path, json={"name": "Theirs"}).status_code == 201


# --- SQL Lab's inline preview (6.13, 3.4, 4.9) ---------------------------------------------------------------------


def preview_sql(api: Api, connection_id: int, sql: str = "SELECT * FROM demo_sales LIMIT 500", **extra: Any) -> Any:
    body = {"connection_id": connection_id, "sql": sql, "fetch_size": 100, "offset": 0, "inline": True,
            "preview": True, **extra}  # fmt: skip
    return api.post("/sql/run", json=body)


def history_rows() -> int:
    with platform_session() as db:
        return int(db.scalar(select(func.count()).select_from(QueryHistory)) or 0)


def test_preview_sql_answers_inline_with_rows_and_writes_no_history(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    response = preview_sql(api, connection_id)
    assert response.status_code == 200, response.text
    reply = data(response)
    assert set(reply) == {"rows", "columns", "row_count", "has_more", "duration_ms", "limited_by_workspace"}
    assert reply["row_count"] == 100 and len(reply["rows"]) == 100 and reply["has_more"] is True  # "100+ rows"
    assert list(reply["rows"][0]) == ["id", "sold_on", "region", "category", "revenue"]
    assert reply["rows"][0]["id"] == 1 and reply["rows"][0]["region"] == "North America"
    assert [col["name"] for col in reply["columns"]] == ["id", "sold_on", "region", "category", "revenue"]
    assert isinstance(reply["duration_ms"], int)
    whole = data(preview_sql(api, connection_id, fetch_size=1000))
    assert (whole["row_count"], whole["has_more"]) == (500, False)
    # The staging check asks for one row.
    assert data(preview_sql(api, connection_id, fetch_size=1))["row_count"] == 1
    assert history_rows() == 0
    # Inline without `preview` is recorded like any run; a normal run is still a 202 job.
    assert preview_sql(api, connection_id, preview=False).status_code == 200
    with platform_session() as db:
        statuses = list(db.scalars(select(QueryHistory.status)))
    assert statuses == ["success"]
    job = api.post("/sql/run", json={"connection_id": connection_id, "sql": "SELECT 1", "preview": True})
    assert job.status_code == 202
    assert wait(api, data(job)["id"])["status"] == "succeeded" and history_rows() == 1

    bad = preview_sql(api, connection_id, sql="SELECT nope FROM demo_sales")
    assert bad.status_code == 400 and error(bad)["code"] == "query_failed"
    unparsable = preview_sql(api, connection_id, sql="SELEC 1")
    assert unparsable.status_code == 400
    assert history_rows() == 1


def test_python_lab_members_may_preview_but_a_security_rule_stops_them(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    dataset_id = int(create_dataset(api, sql_body(connection_id, name="Demo rows",
                                                  sql_text="SELECT * FROM demo_sales"))["id"])  # fmt: skip
    member = signed_in(org_a, "member")
    assert preview_sql(member, connection_id).status_code == 403
    role_id = grant(org_a, org_a.member.id, "python_lab.run.execute", role_name="Python analyst")
    member = signed_in(org_a, "member")
    assert preview_sql(member, connection_id).status_code == 200
    # Only the inline preview is widened: a SQL Lab job still needs sqllab.execute.
    job = member.post("/sql/run", json={"connection_id": connection_id, "sql": "SELECT 1"})
    assert job.status_code == 403

    make_rule(api, dataset_id, name="Europe only", targets=role(role_id))
    refused = preview_sql(member, connection_id)
    assert refused.status_code == 403 and error(refused)["code"] == "security_policy_applies"
    assert error(refused)["message"] == (
        "An access rule covers you on demo sales, so the Python editor can't read it. Use its datasets, "
        "charts and boards instead."
    )
    assert preview_sql(api, connection_id).status_code == 200  # the admin isn't covered
    # A member who may also run SQL gets the SQL editor's own words, unless the Python editor sent the preview.
    grant(org_a, org_a.member.id, "sqllab.execute", role_name="SQL runner")
    member = signed_in(org_a, "member")
    from_sql = preview_sql(member, connection_id)
    assert from_sql.status_code == 403 and "Python editor" not in error(from_sql)["message"]
    from_python = preview_sql(member, connection_id, source="python_lab")
    assert "Python editor" in error(from_python)["message"]
    grant(org_a, org_a.member.id, "security_policies.bypass", role_name="Bypass")
    assert preview_sql(signed_in(org_a, "member"), connection_id).status_code == 200


# --- Isolation and permissions (4.13) ------------------------------------------------------------------------------


def test_another_workspace_gets_404(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    env = new_env(api)
    script = new_script(api)
    other = signed_in(org_b)
    for response in (
        other.get(f"/python-lab/limits?environment_id={env['id']}"),
        other.get(f"/python-lab/environments/{env['id']}"),
        other.patch(f"/python-lab/environments/{env['id']}", json={"name": "Mine"}),
        other.delete(f"/python-lab/environments/{env['id']}"),
        other.post(f"/python-lab/environments/{env['id']}/set-default"),
        other.get(f"/python-lab/scripts/{script['id']}"),
        other.get(f"/python-lab/scripts/{script['id']}/versions"),
        other.post(f"/python-lab/scripts/{script['id']}/versions", json={"code": "df = 1\n"}),
        other.patch(f"/python-lab/scripts/{script['id']}", json={"name": "Mine"}),
        other.delete(f"/python-lab/scripts/{script['id']}"),
    ):
        assert response.status_code == 404, response.text
    assert data(other.get("/python-lab/scripts")) == []
    assert [e["name"] for e in data(other.get("/python-lab/environments"))] == ["Default"]
    # Org B can reuse the names: they are unique per workspace.
    assert new_env(other)["name"] == "Forecasting" and new_script(other)["version"] == 1
    script_b = new_script(other, name="Other")
    assert other.post("/python-lab/scripts", json={"name": "x", "environment_id": env["id"]}).status_code == 400
    assert api.get(f"/python-lab/scripts/{script_b['id']}").status_code == 404


def test_rights_and_the_feature_switch(org_a: Org) -> None:
    api = signed_in(org_a)
    env = new_env(api)
    script = new_script(api)
    member = signed_in(org_a, "member")
    calls = [
        ("GET", "/python-lab/limits", None),
        ("GET", "/python-lab/environments", None),
        ("POST", "/python-lab/environments", {"name": "x"}),
        ("PATCH", f"/python-lab/environments/{env['id']}", {"name": "x"}),
        ("DELETE", f"/python-lab/environments/{env['id']}", None),
        ("POST", f"/python-lab/environments/{env['id']}/set-default", None),
        ("POST", "/python-lab/validate", {"code": "x = 1"}),
        ("POST", "/python-lab/format", {"code": "x = 1"}),
        ("GET", "/python-lab/scripts", None),
        ("POST", "/python-lab/scripts", {"name": "x", "code": ""}),
        ("GET", f"/python-lab/scripts/{script['id']}", None),
        ("PATCH", f"/python-lab/scripts/{script['id']}", {"name": "x"}),
        ("POST", f"/python-lab/scripts/{script['id']}/versions", {"code": ""}),
        ("DELETE", f"/python-lab/scripts/{script['id']}", None),
    ]
    for method, path, body in calls:
        response = member.request(method, path, json=body)
        assert response.status_code == 403 and error(response)["code"] == "forbidden", (method, path)

    # Viewing scripts doesn't allow saving them; environment.view lists environments without run.execute.
    grant(org_a, org_a.member.id, "python_lab.script.view", "python_lab.environment.view", role_name="Viewer")
    member = signed_in(org_a, "member")
    assert member.get("/python-lab/scripts").status_code == 200
    assert member.get(f"/python-lab/environments/{env['id']}").status_code == 200
    assert member.post("/python-lab/scripts", json={"name": "x"}).status_code == 403
    assert member.post(f"/python-lab/scripts/{script['id']}/versions", json={"code": ""}).status_code == 403
    assert member.get("/python-lab/limits").status_code == 403

    # Switching the Scripts part of Python Lab off closes the scripts routes, owners and admins included.
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="python_lab.script", is_on=False))
        db.commit()
    off = api.get("/python-lab/scripts")
    assert off.status_code == 403 and error(off)["code"] == "feature_disabled"
    assert api.get("/python-lab/environments").status_code == 200


def test_the_package_list_reader() -> None:
    parsed = packages.parse(
        "# comment\npandas==3.1.2\nScikit_Learn == 1.10.0  # trailing\nrequests>=2\n"
        "foo[bar]==1.0 ; python_version>'3'\n"
    )
    assert parsed == {"pandas": "3.1.2", "scikit-learn": "1.10.0", "foo": "1.0"}
    assert packages.dist_of("sklearn") == "scikit-learn" and packages.dist_of("PIL") == "pillow"
    assert packages.is_missing("json") is False and packages.is_missing("lab") is False
    with platform_session() as db:
        assert db.scalar(select(func.count()).select_from(PythonLabEnvironment)) == 0
