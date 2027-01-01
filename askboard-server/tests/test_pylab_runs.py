"""Python Lab runs without Docker (plan 11 sections 4.1 to 4.5, 4.8, 4.13 and 6.6 to 6.11, 6.16, 6.17; Tests).

Runs start in a thread of the test process (`PYLAB_RUNNER=inline`). The sandbox is stood in for (tests/pylab_support):
`LocalBackend` runs the real harness as a subprocess without its guards, `ScriptedBackend` plays containers that end
in a given way. The sandbox's own limits (network, time, memory, processes, files) are in test_pylab_sandbox.py,
which needs Docker. The uploaded "demo sales" file is 648 rows (12 days x 6 regions x 9 categories).
"""

from __future__ import annotations

import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import select

from app.core import clock
from app.core.redis import get_redis
from app.db import platform_session
from app.models import Organization, WorkspaceFeatureSwitch
from app.models.python_lab import PythonLabArtifact, PythonLabEnvironment, PythonLabJob
from app.plans import operator
from app.pylab import jobs as pylab_jobs
from app.pylab import runner, sandbox, storage
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.pylab_support import (  # noqa: F401 - the `inline` and `local` fixtures
    ERROR,
    STAGED,
    STARTER,
    LocalBackend,
    ScriptedBackend,
    inline_fixture,
    job,
    local_fixture,
    log_texts,
    outputs,
    run_and_wait,
    sql_input,
    submit,
    wait,
    wait_for,
)
from tests.test_sqllab import CATEGORIES, REGIONS, set_guardrail, upload_demo

JOB_KEYS = [
    "id", "status", "user_id", "script_id", "script_name", "environment_id", "error_message", "duration_ms",
    "cancel_requested", "created_at", "started_at", "finished_at", "script_version", "parameters", "inputs", "code",
    "error", "result", "artifact_count", "resource_usage", "expires_at", "queue_position",
]  # fmt: skip
ARTIFACT_KEYS = [
    "id", "job_id", "kind", "name", "mime_type", "byte_size", "row_count", "schema", "preview", "contains_pii",
    "created_at", "expires_at",
]  # fmt: skip
SLEEPER = "import time\ntime.sleep({seconds})\nlab.output('done', 'yes')\n"


@pytest.fixture
def scripted(inline: None) -> Any:
    """Set a ScriptedBackend for the test; Docker's comes back afterwards."""

    def use(backend: ScriptedBackend) -> ScriptedBackend:
        sandbox.set_backend(backend)
        return backend

    yield use
    sandbox.set_backend(None)


def member_with(org: Org, *codes: str, role_name: str = "Python") -> Api:
    grant(org, org.member.id, *codes, role_name=role_name)
    return signed_in(org, "member")


RUNNER = ("python_lab.run.execute", "python_lab.run.view", "python_lab.artifact.view")


# --- The starter, staged and error runs (6.6 to 6.11) ---------------------------------------------------------------


def test_the_starter_script_runs_and_shows_its_table(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    response = submit(api, STARTER)
    assert response.status_code == 202, response.text
    queued = data(response)
    assert list(queued) == ["job_id", "status", "queue_position"]
    assert queued["status"] == "queued" and queued["queue_position"] == 1
    assert queued["job_id"].startswith("job_") and len(queued["job_id"]) == 20

    done = wait(api, queued["job_id"])
    assert list(done) == JOB_KEYS
    assert done["status"] == "succeeded", done["error_message"]
    assert (done["error_message"], done["error"], done["code"], done["queue_position"]) == (None, None, None, None)
    assert done["result"] == {"error": None, "status": "succeeded", "duration_ms": done["duration_ms"],
                              "artifacts_count": 1}  # fmt: skip
    assert done["artifact_count"] == 1 and done["inputs"] == [] and done["parameters"] == {}
    assert done["created_at"].endswith("Z") and done["finished_at"].endswith("Z")
    assert set(done["resource_usage"]) == {"max_memory_mb", "cpu_seconds"}
    assert data(api.get(f"/python-lab/jobs/{done['id']}?include=code"))["code"] == STARTER

    logs = data(api.get(f"/python-lab/jobs/{done['id']}/logs?limit=5000"))
    assert [i["text"] for i in logs["items"]] == ["[system] Completed with 1 artifact(s)"]
    assert logs["items"][0]["stream"] == "stdout" and logs["items"][0]["cell_id"] is None
    assert (logs["next_after"], logs["finished"], logs["truncated"]) == (1, True, False)
    assert data(api.get(f"/python-lab/jobs/{done['id']}/logs?after=1"))["items"] == []

    [summary] = outputs(api, done["id"])
    assert list(summary) == ARTIFACT_KEYS
    assert (summary["kind"], summary["name"], summary["mime_type"]) == (
        "dataframe", "summary", "application/vnd.apache.parquet",
    )  # fmt: skip
    assert summary["row_count"] == 2 and summary["contains_pii"] is False and summary["byte_size"] > 0
    assert summary["schema"] == [{"name": "greeting", "type": "object"}, {"name": "version", "type": "object"}]
    assert summary["preview"] == {
        "rows": [["Hello from the Python editor", "Python 3.12"], ["Runs in a sandbox", "pandas + Parquet"]],
        "columns": ["greeting", "version"],
    }
    page = data(api.get(f"/python-lab/artifacts/{summary['id']}/data?offset=0&limit=500"))
    assert page == {
        "columns": summary["schema"], "rows": summary["preview"]["rows"], "offset": 0, "limit": 500, "row_count": 2,
        "has_more": False, "masked_columns": [],
    }  # fmt: skip

    csv_file = api.get(f"/python-lab/artifacts/{summary['id']}/download")
    assert csv_file.status_code == 200 and 'filename="summary.csv"' in csv_file.headers["content-disposition"]
    assert csv_file.content.decode("utf-8-sig").splitlines() == [
        "greeting,version", "Hello from the Python editor,Python 3.12", "Runs in a sandbox,pandas + Parquet",
    ]  # fmt: skip
    raw = api.get(f"/python-lab/artifacts/{summary['id']}/download?format=parquet")
    assert raw.status_code == 200 and raw.content[:4] == b"PAR1"


def test_a_staged_dataframe_is_read_through_sql_lab(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    done = run_and_wait(api, STAGED, [sql_input(connection_id, "SELECT * FROM demo_sales LIMIT 500",
                                                schema="demo_sales")])  # fmt: skip
    assert done["status"] == "succeeded", done["error_message"]
    assert done["inputs"] == [{
        "alias": "sales", "type": "sql", "dataset_id": None, "columns": None, "connection_id": connection_id,
        "schema": "demo_sales", "sql": "SELECT * FROM demo_sales LIMIT 500", "saved_query_id": None, "params": None,
        "artifact_id": None, "row_limit": 10000,
    }]  # fmt: skip
    lines = log_texts(api, done["id"])
    assert lines[0] == "[system] Loaded table 'sales' (500 rows)"
    assert lines[-1] == "[system] Completed with 1 artifact(s)"
    assert len(lines) == 8  # the loaded line, print(df.head()) as 6 lines, completed
    assert lines[1].split() == ["region", "category", "revenue"]

    [table] = outputs(api, done["id"])
    assert table["name"] == "revenue_by_region" and table["row_count"] == 54
    assert [c["type"] for c in table["schema"]] == ["object", "object", "float64"]
    first = table["preview"]["rows"][0]
    assert first[:2] == [REGIONS[-1], CATEGORIES[-1]]  # the highest revenue: the last region and category
    assert isinstance(first[2], float)


def test_the_row_limit_cuts_a_staged_table(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    done = run_and_wait(api, "lab.output('n', len(sales))", [sql_input(connection_id, "SELECT * FROM demo_sales",
                                                                       row_limit=100)])  # fmt: skip
    assert done["status"] == "succeeded", done["error_message"]
    assert log_texts(api, done["id"])[0] == "[system] Loaded table 'sales' (100 rows, cut at the row limit)"
    [count] = outputs(api, done["id"])
    assert (count["kind"], count["preview"]) == ("json", {"text": "100"})


def test_a_failing_script_reports_its_line_without_harness_frames(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    done = run_and_wait(api, ERROR)
    assert done["status"] == "failed"
    assert done["error_message"] == "ValueError: study: show me an error (line 2)"
    assert done["error"] == {"type": "ValueError", "message": "study: show me an error", "line": 2, "cell_id": None,
                             "traceback": None}  # fmt: skip
    assert done["result"] == {"error": {"line": 2, "type": "ValueError", "message": "study: show me an error"},
                              "status": "failed", "duration_ms": done["duration_ms"], "artifacts_count": 0}  # fmt: skip
    assert done["artifact_count"] == 0 and isinstance(done["duration_ms"], int)
    logs = data(api.get(f"/python-lab/jobs/{done['id']}/logs?limit=5000"))
    assert [(i["stream"], i["text"]) for i in logs["items"]] == [
        ("stderr", "Traceback (most recent call last):"),
        ("stderr", '  File "<python_lab>", line 2, in <module>'),
        ("stderr", "ValueError: study: show me an error"),
    ]
    assert outputs(api, done["id"]) == []


def test_library_frames_stay_and_chained_errors_show(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    code = "import json\n\ntry:\n    json.loads('{')\nexcept ValueError as exc:\n    raise KeyError('x') from exc\n"
    done = run_and_wait(api, code)
    assert done["error_message"] == "KeyError: 'x' (line 6)"
    text = "\n".join(log_texts(api, done["id"]))
    assert "json/decoder.py" in text and "The above exception was the direct cause" in text
    assert "harness" not in text and "lab.py" not in text and "pylab-runtime" not in text


# --- Outputs (4.8) ------------------------------------------------------------------------------------------------


def test_output_kinds_and_the_df_fallback(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    code = (
        "import math\n"
        "lab.output('notes', 'line one\\nline two')\n"
        "lab.output('stats', {'n': 3, 'avg': 2.5, 'missing': math.nan, 'when': pd.Timestamp('2025-01-01'),"
        " 'arr': np.arange(3)})\n"
        "lab.output('nums', [1, 2, 3])\n"
        "s = pd.Series([1.5, None], name='price')\n"
        "lab.output('series', s)\n"
        "g = pd.DataFrame({'region': ['a', 'b', 'a'], 'v': [1, 2, 3]}).groupby('region')['v'].sum()\n"
        "lab.output('grouped', g)\n"
        "lab.output('notes', 'replaced')\n"
        "df = pd.DataFrame({'x': [1]})\n"
    )
    done = run_and_wait(api, code)
    assert done["status"] == "succeeded", done["error_message"]
    found = {o["name"]: o for o in outputs(api, done["id"])}
    assert list(found) == ["notes", "stats", "nums", "series", "grouped"]  # lab.output order; no "df"
    assert (found["notes"]["kind"], found["notes"]["preview"]) == ("text", {"text": "replaced"})
    assert found["stats"]["kind"] == "json" and found["stats"]["mime_type"] == "application/json"
    stats = api.get(f"/python-lab/artifacts/{found['stats']['id']}/download")
    assert stats.json() == {"n": 3, "avg": 2.5, "missing": None, "when": "2025-01-01T00:00:00", "arr": [0, 1, 2]}
    assert 'filename="stats.json"' in stats.headers["content-disposition"]
    assert found["nums"]["preview"] == {"text": "[1, 2, 3]"}
    assert found["series"]["schema"] == [{"name": "price", "type": "float64"}]
    assert data(api.get(f"/python-lab/artifacts/{found['series']['id']}/data"))["rows"] == [[1.5], [None]]
    assert found["grouped"]["preview"] == {"rows": [["a", 4], ["b", 2]], "columns": ["region", "v"]}
    text = api.get(f"/python-lab/artifacts/{found['notes']['id']}/download")
    assert text.text == "replaced" and 'filename="notes.txt"' in text.headers["content-disposition"]
    not_table = api.get(f"/python-lab/artifacts/{found['notes']['id']}/data")
    assert not_table.status_code == 400 and error(not_table)["code"] == "not_a_table"

    only_df = run_and_wait(api, "df = pd.DataFrame({'a': [1, 2], 'email': ['x@y.io', 'z@y.io']})\nprint('hi')\n")
    [fallback] = outputs(api, only_df["id"])
    assert fallback["name"] == "df" and fallback["row_count"] == 2 and fallback["contains_pii"] is True
    assert log_texts(api, only_df["id"]) == ["hi", "[system] Completed with 1 artifact(s)"]
    nothing = run_and_wait(api, "x = 1\n")
    assert nothing["status"] == "succeeded" and outputs(api, nothing["id"]) == []
    assert log_texts(api, nothing["id"]) == ["[system] Completed with 0 artifact(s)"]


def test_conversions_paging_and_limits_of_table_outputs(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    code = (
        "df = pd.DataFrame({'n': range(1200), 'cat': pd.Categorical(['a', 'b'] * 600),"
        " 'gap': pd.to_timedelta(range(1200), unit='s'), 'mixed': [1, 'a'] * 600,"
        " 'month': pd.period_range('2025-01', periods=1200, freq='M').astype('period[M]')})\n"
        "df.columns = ['n', 'cat', 'gap', 'mixed', 'n']\n"
        "lab.output('big', df[(df.iloc[:, 0] >= 0).values])\n"
    )
    done = run_and_wait(api, code)
    assert done["status"] == "succeeded", done["error_message"]
    [big] = outputs(api, done["id"])
    assert [c["name"] for c in big["schema"]] == ["n", "cat", "gap", "mixed", "n_1"]
    assert [c["type"] for c in big["schema"]] == ["int64", "object", "float64", "object", "datetime64[ns]"]
    first = data(api.get(f"/python-lab/artifacts/{big['id']}/data?offset=0&limit=500"))
    assert (len(first["rows"]), first["has_more"], first["row_count"]) == (500, True, 1200)
    assert first["rows"][1] == [1, "b", 1.0, "a", "2025-02-01T00:00:00"]
    last = data(api.get(f"/python-lab/artifacts/{big['id']}/data?offset=1000&limit=1000"))
    assert (len(last["rows"]), last["has_more"]) == (200, False)
    assert api.get(f"/python-lab/artifacts/{big['id']}/data?limit=1001").status_code == 400

    # The workspace's Max Result Rows cuts each table output.
    set_guardrail(api, "python_max_result_rows", "1000")
    cut = run_and_wait(api, "lab.output('t', pd.DataFrame({'n': range(1500)}))\n")
    assert outputs(api, cut["id"])[0]["row_count"] == 1000
    assert log_texts(api, cut["id"]) == ["[system] t was cut to 1,000 rows", "[system] Completed with 1 artifact(s)"]


def test_fifty_one_outputs_fail_the_run(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    done = run_and_wait(api, "for i in range(51):\n    lab.output(f'o{i}', i)\n")
    assert done["status"] == "failed"
    assert done["error_message"] == "OutputLimitError: A run can make at most 50 outputs."
    assert done["error"]["type"] == "OutputLimitError" and done["error"]["line"] == 2
    assert outputs(api, done["id"]) == []
    fifty = run_and_wait(api, "for i in range(50):\n    lab.output(f'o{i}', i)\n")
    assert fifty["status"] == "succeeded" and len(outputs(api, fifty["id"])) == 50


def test_a_long_log_is_cut_at_the_byte_cap(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    done = run_and_wait(api, "for i in range(10_000):\n    print('x' * 99)\n")  # 1,000,000 bytes
    assert done["status"] == "succeeded", done["error_message"]
    logs = data(api.get(f"/python-lab/jobs/{done['id']}/logs?limit=5000"))
    assert logs["truncated"] is True
    printed = [i["text"] for i in logs["items"] if not i["text"].startswith("[system]")]
    assert sum(len(t) + 1 for t in printed) == 20_000
    assert logs["items"][-1]["text"] == "[system] Completed with 0 artifact(s)"


# --- Checks when a run is submitted (4.3) -------------------------------------------------------------------------


def test_the_checks_of_a_submitted_run(org_a: Org, org_b: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    too_long = submit(api, "x = 1\n" + "#" * 20_000)
    assert too_long.status_code == 400 and error(too_long)["code"] == "code_too_large"
    assert error(too_long)["message"] == "The script is longer than 20,000 bytes."
    broken = submit(api, "x = (\n")
    assert broken.status_code == 400 and error(broken)["code"] == "invalid_code"
    assert error(broken)["message"].startswith("Line 1: ")

    connection_id = upload_demo(api)
    good = sql_input(connection_id, "SELECT * FROM demo_sales")
    cases: list[tuple[list[dict[str, Any]], int, str]] = [
        ([{**good, "alias": "2x"}], 400, "validation_error"),
        ([{**good, "alias": "lab"}], 400, "validation_error"),
        ([{**good, "alias": "print"}], 400, "validation_error"),
        ([good, dict(good)], 400, "validation_error"),
        ([{**good, "row_limit": 0}], 400, "validation_error"),
        ([{**good, "row_limit": 100_001}], 400, "validation_error"),
        ([{**good, "alias": f"t{i}"} for i in range(21)], 400, "validation_error"),
        ([{"alias": "d", "type": "dataset", "dataset_id": 1}], 400, "not_supported"),
        ([{**good, "type": "parquet"}], 400, "validation_error"),  # only the server's own callers
        ([{**good, "connection_id": 999_999}], 404, "not_found"),
        ([{**good, "sql": "SELEC * FROM demo_sales"}], 400, "invalid_query"),
        ([{**good, "sql": "SELECT 1; SELECT 2"}], 400, "multiple_statements"),
    ]
    for inputs, status, code in cases:
        response = submit(api, "x = 1", inputs)
        assert (response.status_code, error(response)["code"]) == (status, code), (inputs, response.text)
    parse = error(submit(api, "x = 1", [{**good, "sql": "SELEC * FROM demo_sales"}]))
    assert parse["message"].startswith("sales: Couldn't read the SQL")

    other = upload_demo(signed_in(org_b))
    assert submit(api, "x = 1", [sql_input(other, "SELECT 1")]).status_code == 404

    assert submit(api, "x = 1", environment_id=999_999).status_code == 404
    with platform_session() as db:
        env = PythonLabEnvironment(organization_id=org_a.id, name="Slow", status="building")
        db.add(env)
        db.commit()
        building_id = env.id
    building = submit(api, "x = 1", environment_id=building_id)
    assert building.status_code == 409 and error(building)["message"] == "The Slow environment is still being built."
    with platform_session() as db:
        env_b = db.scalar(select(PythonLabEnvironment).where(PythonLabEnvironment.organization_id == org_b.id))
    other_env = env_b.id if env_b else None
    if other_env is not None:
        assert submit(api, "x = 1", environment_id=other_env).status_code == 404


def test_permissions_and_the_feature_switch(org_a: Org, local: LocalBackend) -> None:
    member = signed_in(org_a, "member")
    refused = submit(member, STARTER)
    assert refused.status_code == 403 and error(refused)["code"] == "forbidden"
    member = member_with(org_a, *RUNNER)
    done = run_and_wait(member, STARTER)
    assert done["status"] == "succeeded"
    # Without artifact.download the files stay closed; without run.delete so does deleting.
    [summary] = outputs(member, done["id"])
    assert member.get(f"/python-lab/artifacts/{summary['id']}/download").status_code == 403
    assert member.delete(f"/python-lab/jobs/{done['id']}").status_code == 403
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="python_lab.run", is_on=False))
        db.commit()
    off = submit(signed_in(org_a), STARTER)
    assert off.status_code == 403 and error(off)["code"] == "feature_disabled"


# --- Row and column rules (4.9) -------------------------------------------------------------------------------------


def test_a_security_rule_refuses_staging_from_the_connection(org_a: Org, local: LocalBackend) -> None:
    from tests.test_datasets import create as create_dataset
    from tests.test_datasets import sql_body
    from tests.test_security_policies import make, role

    api = signed_in(org_a)
    connection_id = upload_demo(api)
    dataset_id = int(create_dataset(api, sql_body(connection_id, name="Demo rows",
                                                  sql_text="SELECT * FROM demo_sales"))["id"])  # fmt: skip
    role_id = grant(org_a, org_a.member.id, *RUNNER, "datasets.read", role_name="Analyst")
    member = signed_in(org_a, "member")
    make(api, dataset_id, name="Active", targets=role(role_id))
    refused = submit(member, "x = 1", [sql_input(connection_id, "SELECT * FROM demo_sales")])
    assert refused.status_code == 403 and error(refused)["code"] == "security_policy_applies"
    assert error(refused)["message"] == (
        "An access rule covers you on demo sales, so the Python editor can't read it. Use its "
        "datasets, charts and boards instead."
    )
    # The admin isn't covered; the bypass right lets the member through.
    assert run_and_wait(api, "x = 1", [sql_input(connection_id, "SELECT 1 AS one")])["status"] == "succeeded"
    grant(org_a, org_a.member.id, "security_policies.bypass", role_name="Bypass")
    member = signed_in(org_a, "member")
    allowed = run_and_wait(member, "x = 1", [sql_input(connection_id, "SELECT * FROM demo_sales")])
    assert allowed["status"] == "succeeded"


# --- Stop, queueing and the per-member limit (4.3, 6.8) -------------------------------------------------------------


def test_a_running_job_is_stopped(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    started = data(submit(api, SLEEPER.format(seconds=30)))
    wait_for(api, started["job_id"], "running")
    time.sleep(0.5)
    stopped = api.post(f"/python-lab/jobs/{started['job_id']}/cancel")
    assert stopped.status_code == 200 and data(stopped)["cancel_requested"] is True
    began = time.monotonic()
    done = wait(api, started["job_id"], timeout=10)
    assert time.monotonic() - began < 3
    assert done["status"] == "cancelled"
    assert done["error_message"] == "Stopped by Admin Bluebird."
    assert done["error"]["type"] == "Cancelled"
    assert log_texts(api, started["job_id"])[-1] == "[system] Stopped by Admin Bluebird"
    again = api.post(f"/python-lab/jobs/{started['job_id']}/cancel")
    assert again.status_code == 409 and error(again)["code"] == "job_finished"


def test_a_queued_job_waits_for_a_slot_and_can_be_stopped(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    get_redis().zadd(runner.slot_key(org_a.id), {f"other-{i}": time.time() + 600 for i in range(5)})
    queued = data(submit(api, STARTER))
    time.sleep(1)
    found = job(api, queued["job_id"])
    assert (found["status"], found["queue_position"]) == ("queued", 1)
    second = data(submit(api, STARTER))
    assert second["queue_position"] == 2
    stopped = data(api.post(f"/python-lab/jobs/{queued['job_id']}/cancel"))
    assert stopped["status"] == "cancelled" and stopped["error_message"] == "Stopped by Admin Bluebird."
    assert job(api, second["job_id"])["queue_position"] == 1
    get_redis().delete(runner.slot_key(org_a.id))  # the other runs end: the second one goes
    assert wait(api, second["job_id"])["status"] == "succeeded"


def test_five_run_at_once_and_a_member_may_have_ten(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    ids = [data(submit(api, SLEEPER.format(seconds=6)))["job_id"] for _ in range(7)]
    deadline = time.monotonic() + 30
    while True:
        states = [job(api, i) for i in ids]
        if sum(s["status"] == "running" for s in states) == 5:
            break
        assert time.monotonic() < deadline, [s["status"] for s in states]
        time.sleep(0.2)
    waiting = [s for s in states if s["status"] == "queued"]
    assert sorted(s["queue_position"] for s in waiting) == [1, 2]
    ids += [data(submit(api, SLEEPER.format(seconds=1)))["job_id"] for _ in range(3)]
    eleventh = submit(api, STARTER)
    assert eleventh.status_code == 429 and error(eleventh)["code"] == "too_many_runs"
    assert error(eleventh)["message"] == "You already have 10 runs waiting. Wait for one to finish or stop it."
    assert all(wait(api, i, timeout=90)["status"] == "succeeded" for i in ids)


# --- What the container did (scripted) ------------------------------------------------------------------------------


def test_container_outcomes_map_to_the_plans_errors(org_a: Org, scripted: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    scripted(ScriptedBackend(exit_code=137, oom_killed=True))
    memory = run_and_wait(api, "x = 1")
    assert memory["error_message"] == "MemoryError: The run used more than 512 MB of memory and was stopped."

    scripted(ScriptedBackend(exit_code=137))
    assert run_and_wait(api, "x = 1")["error"]["type"] == "MemoryError"

    scripted(ScriptedBackend(unavailable=True))
    broken = run_and_wait(api, "x = 1")
    assert broken["error_message"] == "SandboxError: The sandbox couldn't start. Try again."

    scripted(ScriptedBackend(exit_code=1, files={"error.json": {"type": "TimeoutError", "message": "x", "line": 3,
                                                                "timed_out": True}}))  # fmt: skip
    timed = run_and_wait(api, "x = 1")
    assert timed["error_message"] == "TimeoutError: The run took longer than 10 s and was stopped."
    assert timed["error"]["line"] == 3

    scripted(ScriptedBackend(exit_code=1, files={"error.json": {"type": "MemoryError", "message": "", "line": 1}}))
    assert run_and_wait(api, "x = 1")["error_message"] == (
        "MemoryError: The run used more than 512 MB of memory and was stopped."
    )

    # The watchdog: past the time limit (plus the start allowance), and past the output budget (plus 10 MB).
    monkeypatch.setattr(sandbox, "START_ALLOWANCE_SECONDS", 0)
    set_guardrail(api, "python_timeout_seconds", "1")
    hanging = scripted(ScriptedBackend(hang=True))
    killed = run_and_wait(api, "x = 1", timeout=20)
    assert killed["error_message"] == "TimeoutError: The run took longer than 1 s and was stopped."
    assert hanging.killed and hanging.removed
    set_guardrail(api, "python_timeout_seconds", "10")
    scripted(ScriptedBackend(hang=True, sparse_bytes=300 * 1024 * 1024))
    flooded = run_and_wait(api, "x = 1", timeout=20)
    assert flooded["error_message"] == "OutputLimitError: Outputs went over 200 MB."

    # A run that ends without results; a manifest naming a file outside its folder.
    scripted(ScriptedBackend(exit_code=0))
    assert run_and_wait(api, "x = 1")["error_message"] == ("SandboxError: The run ended without reporting its results.")
    secret = Path("/tmp") / f"secret-{uuid.uuid4().hex}.txt"
    secret.write_text("not yours", encoding="utf-8")
    manifest = {"status": "succeeded", "outputs": [{"position": 0, "name": "x", "kind": "text",
                                                    "file": "artifacts/0.txt"}]}  # fmt: skip
    backend = scripted(ScriptedBackend(files={"manifest.json": manifest}))
    original = backend.start

    def with_link(spec: sandbox.ContainerSpec) -> str:
        found = original(spec)
        (spec.out_dir / "artifacts").mkdir(exist_ok=True)
        (spec.out_dir / "artifacts" / "0.txt").symlink_to(secret)
        return found

    backend.start = with_link  # type: ignore[method-assign]
    linked = run_and_wait(api, "x = 1")
    secret.unlink()
    assert linked["status"] == "failed" and linked["error_message"] == 'OutputError: The output "x" couldn\'t be read.'


# --- Isolation, deleting, housekeeping ------------------------------------------------------------------------------


def test_jobs_and_outputs_of_others_are_404(org_a: Org, org_b: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    done = run_and_wait(api, STARTER)
    [summary] = outputs(api, done["id"])
    stranger = signed_in(org_b)
    member = member_with(org_a, *RUNNER, "python_lab.artifact.download")
    for other in (stranger, member):
        for path in (f"/python-lab/jobs/{done['id']}", f"/python-lab/jobs/{done['id']}/logs",
                     f"/python-lab/jobs/{done['id']}/artifacts", f"/python-lab/artifacts/{summary['id']}/data",
                     f"/python-lab/artifacts/{summary['id']}/download"):  # fmt: skip
            assert other.get(path).status_code == 404, path
        assert other.post(f"/python-lab/jobs/{done['id']}/cancel").status_code == 404
    assert stranger.delete(f"/python-lab/jobs/{done['id']}").status_code == 404
    assert stranger.delete(f"/python-lab/artifacts/{summary['id']}").status_code == 404
    assert api.get("/python-lab/artifacts/not-a-uuid/data").status_code == 404
    assert api.get("/python-lab/jobs/job_0000000000000000").status_code == 404

    # Lists: one's own; everyone's with view_all.
    assert data(member.get("/python-lab/jobs")) == []
    assert member.get("/python-lab/jobs?all=true").status_code == 403
    assert [j["id"] for j in data(api.get("/python-lab/jobs"))] == [done["id"]]
    assert data(stranger.get("/python-lab/jobs?all=true")) == []
    viewer = member_with(org_a, "python_lab.run.view_all", role_name="Viewer")
    listed = viewer.get("/python-lab/jobs?all=true")
    assert [j["id"] for j in data(listed)] == [done["id"]] and listed.json()["meta"]["total"] == 1
    assert data(listed)[0]["code"] is None
    assert viewer.get(f"/python-lab/jobs/{done['id']}").status_code == 200


def test_deleting_runs_and_outputs(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    running = data(submit(api, SLEEPER.format(seconds=30)))
    wait_for(api, running["job_id"], "running")
    busy = api.delete(f"/python-lab/jobs/{running['job_id']}")
    assert busy.status_code == 409 and error(busy)["code"] == "job_not_finished"
    api.post(f"/python-lab/jobs/{running['job_id']}/cancel")
    wait(api, running["job_id"])

    done = run_and_wait(api, "lab.output('a', 'x')\nlab.output('b', pd.DataFrame({'n': [1]}))\n")
    first, second = outputs(api, done["id"])
    with platform_session() as db:
        paths = [storage.path_of(a.storage_path) for a in db.scalars(select(PythonLabArtifact))
                 if a.job_id == done["id"]]  # fmt: skip
    assert all(p.exists() for p in paths)
    assert data(api.delete(f"/python-lab/artifacts/{first['id']}")) == {"id": first["id"], "deleted": True}
    assert [o["id"] for o in outputs(api, done["id"])] == [second["id"]]
    assert api.get(f"/python-lab/artifacts/{first['id']}/download").status_code == 404
    assert data(api.delete(f"/python-lab/jobs/{done['id']}")) == {"id": done["id"], "deleted": True}
    assert api.get(f"/python-lab/jobs/{done['id']}").status_code == 404
    assert not any(p.exists() for p in paths)


def test_expired_outputs_and_old_jobs_are_cleaned_up(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    done = run_and_wait(api, STARTER)
    [summary] = outputs(api, done["id"])
    assert summary["expires_at"] > summary["created_at"]
    with platform_session() as db:  # phase 12: a month on, the free trial alone would have locked the workspace
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.assign(db, organization, "enterprise", billing_period=None)
        db.commit()
    clock.advance(timedelta(days=31))
    api = signed_in(org_a)  # the session from a month ago has ended
    assert outputs(api, done["id"]) == []
    gone = api.get(f"/python-lab/artifacts/{summary['id']}/data")
    assert gone.status_code == 410 and error(gone)["code"] == "artifact_expired"
    assert runner.cleanup() == {"artifacts": 1, "jobs": 0}
    clock.advance(timedelta(days=60))
    assert runner.cleanup() == {"artifacts": 0, "jobs": 1}
    with platform_session() as db:
        assert db.scalar(select(PythonLabJob)) is None


def test_a_stuck_job_is_closed_off_when_read(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    get_redis().zadd(runner.slot_key(org_a.id), {f"other-{i}": time.time() + 600 for i in range(5)})
    queued = data(submit(api, STARTER))
    with platform_session() as db:
        row = db.get(PythonLabJob, queued["job_id"])
        assert row is not None
        row.created_at = clock.now() - timedelta(hours=1)
        db.commit()
    closed = job(api, queued["job_id"])
    assert closed["status"] == "failed" and closed["error"]["type"] == "SandboxError"
    get_redis().delete(runner.slot_key(org_a.id))


# --- The workflow step's way in (no HTTP) ---------------------------------------------------------------------------


def test_the_internal_submit_reads_a_stored_parquet_table(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    relpath = f"org_{org_a.id}/workflows/run-1/orders.parquet"
    target = storage.path_of(relpath)
    target.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"order_id": [1, 2, 3], "amount": [9.5, 3.0, None]}), target)
    with platform_session() as db:
        found = pylab_jobs.submit(
            db,
            organization_id=org_a.id,
            user_id=org_a.admin.id,
            code="lab.output('total', float(orders.amount.sum()))",
            inputs=[{"alias": "orders", "type": "parquet", "path": relpath}],
            source="workflow",
            parameters={"run": 1},
        )
        job_id = found.id
    done = wait(api, job_id)
    assert done["status"] == "succeeded", done["error_message"]
    assert done["parameters"] == {"run": 1} and "path" not in done["inputs"][0]
    assert log_texts(api, job_id)[0] == "[system] Loaded table 'orders' (3 rows)"
    assert outputs(api, job_id)[0]["preview"] == {"text": "12.5"}
    with platform_session() as db:
        assert db.get(PythonLabJob, job_id).source == "workflow"  # type: ignore[union-attr]
        for path in (f"org_{org_a.id + 1}/x.parquet", f"org_{org_a.id}/../x.parquet"):
            with pytest.raises(Exception) as refused:
                pylab_jobs.submit(db, organization_id=org_a.id, user_id=None, code="x = 1",
                                  inputs=[{"alias": "t", "type": "parquet", "path": path}])  # fmt: skip
            assert getattr(refused.value, "code", None) == "validation_error"
