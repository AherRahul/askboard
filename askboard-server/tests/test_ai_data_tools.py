"""Insight AI's data tools (plan 08 sections 4.6, 4.7 and 4.10): datasets, values and queries with the member's
rights, row and column rules; results kept for charts and shared chats."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from app.ai import results
from app.ai.codes import CodeSigner
from app.ai.tools.base import Caller, ToolContext
from app.ai.tools.runner import ToolOutcome, build_auth, org_session, run_tool
from app.config import get_settings
from app.db import platform_session
from app.models import AiResult
from tests.conftest import Org, grant, signed_in
from tests.test_charts import rows_dataset
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_security_policies import make as make_policy
from tests.test_security_policies import role
from tests.test_sqllab import REGIONS, upload_demo


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


def caller(org: Org, who: str = "admin", **extra: Any) -> Caller:
    return Caller(organization_id=org.id, user_id=getattr(org, who).id, **extra)


def call(org: Org, name: str, args: dict[str, Any], who: str = "admin", **extra: Any) -> ToolOutcome:
    return run_tool(caller(org, who, **extra), name, args, tool_use_id="t1")


def content(done: ToolOutcome) -> Any:
    assert done.outcome == "ok", done.content
    return json.loads(done.content)


def refusal(done: ToolOutcome) -> dict[str, Any]:
    assert done.outcome in ("refused", "error"), done.content
    return dict(json.loads(done.content))


def code(org: Org, kind: str, item_id: int) -> str:
    return CodeSigner(org.id).encode(kind, item_id)


def member_reader(org: Org, *codes: str) -> int:
    """The member, with Insight AI and dataset reads (plus `codes`); returns the role id."""
    return grant(org, org.member.id, "insight_ai.use", "datasets.read", "charts.read", *codes, role_name="Reader")


# --- list_datasets and describe_dataset -------------------------------------------------------------------------


def test_list_and_describe_datasets(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    ds = code(org_a, "dataset", dataset_id)

    listed = content(call(org_a, "list_datasets", {"q": "demo"}))
    assert [d["dataset"] for d in listed["datasets"]] == [ds]
    assert listed["datasets"][0]["name"] == "Demo rows"
    assert listed["datasets"][0]["connection"].startswith("conn_")
    assert listed["next_cursor"] is None

    described = content(call(org_a, "describe_dataset", {"dataset": ds}))
    assert described["name"] == "Demo rows"
    assert [c["name"] for c in described["columns"]] == ["id", "sold_on", "region", "category", "revenue"]
    assert described["time_range"]["column"] == "sold_on"
    assert str(described["time_range"]["min"]).startswith("2026-01-01")
    assert str(described["time_range"]["max"]).startswith("2026-01-12")
    assert described["url"].endswith(f"/app/datasets/{dataset_id}")


def test_dataset_codes_refuse_numbers_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    dataset_id = rows_dataset(signed_in(org_a))
    theirs = rows_dataset(signed_in(org_b))
    for given in (dataset_id, str(dataset_id), code(org_b, "dataset", theirs), code(org_a, "chart", dataset_id)):
        found = refusal(call(org_a, "describe_dataset", {"dataset": given}))
        assert found["error"] in ("not_found", "invalid_input"), found
    # Another workspace's own code, used in its own workspace, still finds nothing here.
    assert refusal(call(org_a, "describe_dataset", {"dataset": code(org_a, "dataset", theirs)}))["error"] == "not_found"


def test_reads_need_the_right(org_a: Org) -> None:
    dataset_id = rows_dataset(signed_in(org_a))
    grant(org_a, org_a.member.id, "insight_ai.use", role_name="Asker")
    found = refusal(call(org_a, "describe_dataset", {"dataset": code(org_a, "dataset", dataset_id)}, who="member"))
    assert found["error"] == "forbidden"


# --- query_dataset ------------------------------------------------------------------------------------------------


def test_query_dataset_groups_filters_sorts_and_stores_the_result(org_a: Org) -> None:
    dataset_id = rows_dataset(signed_in(org_a))
    ds = code(org_a, "dataset", dataset_id)
    done = call(
        org_a,
        "query_dataset",
        {
            "dataset": ds,
            "metrics": [{"column": "revenue", "aggregate": "sum"}, {"aggregate": "count", "name": "orders"}],
            "dimensions": ["region"],
            "filters": [{"column": "category", "operator": "in", "value": ["Laptops", "Phones"]}],
            "sort": [{"column": "revenue", "direction": "desc"}],
            "limit": 3,
        },
    )
    body = content(done)
    assert body["columns"] == ["region", "revenue", "orders"]
    assert len(body["rows"]) == 3
    assert body["rows"][0][0] == REGIONS[-1]  # the highest revenue region comes first
    assert [r[2] for r in body["rows"]] == [24, 24, 24]  # 12 days x 2 categories
    assert body["truncated"] is True and body["rls_applied"] is False
    assert body["result"].startswith("res_")

    [step] = done.result.steps if done.result else []
    assert step["tool"] == "query_dataset" and step["source_type"] == "dataset" and step["source_id"] == dataset_id
    assert (step["source_name"], step["row_count"], step["rls_applied"], step["unfiltered"]) == (
        "Demo rows",
        3,
        False,
        False,
    )
    assert "code" not in step and step["verified"] is False and len(step["fingerprint"]) == 64

    with platform_session() as db:
        stored = db.scalar(select(AiResult).where(AiResult.organization_id == org_a.id))
        assert stored is not None
        assert stored.row_count == 3 and stored.source_type == "dataset" and stored.source_id == dataset_id
        assert [c["name"] for c in stored.columns] == ["region", "revenue", "orders"]
        assert stored.rows[0]["region"] == REGIONS[-1]
        assert stored.query_spec["kind"] == "dataset"


def test_query_dataset_labels_aliases_by_their_column(org_a: Org) -> None:
    # A legend reads these headings: an alias the model gave ("rev_total") falls back to the column's label, a name
    # written in words is kept, and an aggregate other than sum is said in words.
    dataset_id = rows_dataset(signed_in(org_a))
    ds = code(org_a, "dataset", dataset_id)
    call(
        org_a,
        "query_dataset",
        {
            "dataset": ds,
            "metrics": [
                {"column": "revenue", "aggregate": "sum", "name": "rev_total"},
                {"column": "revenue", "aggregate": "avg", "name": "Average sale"},
                {"column": "revenue", "aggregate": "max", "name": "rev_max"},
            ],
            "dimensions": ["region"],
        },
    )
    with platform_session() as db:
        stored = db.scalars(
            select(AiResult).where(AiResult.organization_id == org_a.id).order_by(AiResult.id.desc())
        ).first()
        assert stored is not None
        assert [(c["name"], c["label"]) for c in stored.columns] == [
            ("region", "region"),
            ("rev_total", "revenue"),
            ("Average sale", "Average sale"),
            ("rev_max", "Highest revenue"),
        ]


def test_query_dataset_time_grain_and_range(org_a: Org) -> None:
    ds = code(org_a, "dataset", rows_dataset(signed_in(org_a)))
    body = content(
        call(
            org_a,
            "query_dataset",
            {
                "dataset": ds,
                "metrics": ["revenue"],
                "time": {"column": "sold_on", "grain": "day", "range": {"start": "2026-01-03", "end": "2026-01-05"}},
            },
        )
    )
    assert body["columns"] == ["sold_on", "revenue"]
    assert [str(r[0])[:10] for r in body["rows"]] == ["2026-01-03", "2026-01-04", "2026-01-05"]


def test_query_dataset_refuses_unknown_names(org_a: Org) -> None:
    ds = code(org_a, "dataset", rows_dataset(signed_in(org_a)))
    cases = [
        {"dataset": ds, "metrics": ["profit"]},
        {"dataset": ds, "metrics": ["revenue"], "dimensions": ["country"]},
        {"dataset": ds, "metrics": ["revenue"], "filters": [{"column": "secret", "operator": "=", "value": 1}]},
    ]
    for args in cases:
        found = refusal(call(org_a, "query_dataset", args))
        assert found["error"] == "unknown_column", found
    assert refusal(call(org_a, "query_dataset", {"dataset": ds}))["error"] == "invalid_input"
    assert refusal(call(org_a, "query_dataset", {"metrics": ["revenue"]}))["error"] == "invalid_input"


def test_a_row_rule_limits_every_read(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    role_id = member_reader(org_a)
    make_policy(admin, dataset_id, targets=role(role_id))  # Europe only
    make_policy(
        admin, dataset_id, name="No revenue", policy_type="cls", condition=None, hidden_columns=["revenue"],
        targets=role(role_id),
    )  # fmt: skip

    done = call(org_a, "query_dataset", {"dataset": ds, "metrics": ["id"], "dimensions": ["region"]}, who="member")
    body = content(done)
    assert [r[0] for r in body["rows"]] == ["Europe"]
    assert body["rls_applied"] is True
    assert done.result is not None and done.result.steps[0]["rls_applied"] is True

    values = content(call(org_a, "find_values", {"dataset": ds, "column": "region"}, who="member"))
    assert values["values"] == ["Europe"] and values["distinct_count"] == 1

    described = content(call(org_a, "describe_dataset", {"dataset": ds}, who="member"))
    assert "revenue" not in [c["name"] for c in described["columns"]]
    assert "revenue" not in json.dumps([described["columns"], described["metrics"]])
    found = refusal(call(org_a, "query_dataset", {"dataset": ds, "metrics": ["revenue"]}, who="member"))
    assert found == {"error": "unknown_column", "message": 'Column "revenue" is not in this dataset.'}
    assert refusal(call(org_a, "find_values", {"dataset": ds, "column": "revenue"}, who="member"))["error"] == (
        "unknown_column"
    )

    # The admin, whom no rule covers, sees every region; the member's fingerprint differs from theirs.
    admin_rows = content(
        call(org_a, "query_dataset", {"dataset": ds, "metrics": ["revenue"], "dimensions": ["region"]})
    )
    assert sorted(r[0] for r in admin_rows["rows"]) == sorted(REGIONS)


def test_find_values_refuses_personal_data(org_a: Org) -> None:
    admin = signed_in(org_a)
    body = sql_body(upload_demo(admin), name="People", sql_text="SELECT region, 'a@b.example' AS email FROM demo_sales")
    dataset_id = int(create_dataset(admin, body)["id"])
    ds = code(org_a, "dataset", dataset_id)
    found = refusal(call(org_a, "find_values", {"dataset": ds, "column": "email"}))
    assert found == {
        "error": "personal_data",
        "message": "This column holds personal data, so its values aren't shared.",
    }
    values = content(call(org_a, "find_values", {"dataset": ds, "column": "region", "search": "america", "limit": 5}))
    assert sorted(values["values"]) == ["Latin America", "North America"]
    assert values["distinct_count"] == 2 and values["truncated"] is False


# --- Results for other readers (4.12, brief contract 4) ------------------------------------------------------------


def test_reader_view_reruns_under_the_readers_rules(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    done = call(org_a, "query_dataset", {"dataset": ds, "metrics": ["revenue"], "dimensions": ["region"]})
    result_id = CodeSigner(org_a.id).decode("result", content(done)["result"])

    role_id = member_reader(org_a)
    with org_session(org_a.id) as db:
        reader, _ = build_auth(db, caller(org_a, "member"))
        owner, _ = build_auth(db, caller(org_a))
        assert reader is not None and owner is not None
        same = results.reader_view(db, owner, result_id)
        assert same is not None and same["row_count"] == 6
        # No rule yet: the member sees what the admin saw, from the stored rows.
        assert results.reader_view(db, reader, result_id) == same

    make_policy(admin, dataset_id, targets=role(role_id))
    with org_session(org_a.id) as db:
        reader, _ = build_auth(db, caller(org_a, "member"))
        assert reader is not None
        view = results.reader_view(db, reader, result_id)
        assert view is not None
        assert [r["region"] for r in view["rows"]] == ["Europe"] and view["row_count"] == 1
        admin_auth, _ = build_auth(db, caller(org_a))
        assert admin_auth is not None
        theirs = results.fingerprint_for(db, admin_auth, "dataset", dataset_id)
        assert results.fingerprint_for(db, reader, "dataset", dataset_id) != theirs

    # Without the dataset right the reader sees nothing at all.
    with org_session(org_a.id) as db:
        nobody, _ = build_auth(db, caller(org_a, "member"))
        assert nobody is not None
        nobody.permissions = [p for p in nobody.permissions if p != "datasets.read"]
        assert results.reader_view(db, nobody, result_id) is None


def test_query_dataset_runs_a_verified_answer(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    """The verified branch calls agent C's run_verified_answer (brief contract 1); a stand-in here."""
    import sys
    import types
    from dataclasses import dataclass

    dataset_id = rows_dataset(signed_in(org_a))

    @dataclass
    class Run:
        columns: list[dict[str, Any]]
        rows: list[Any]
        row_count: int
        sql: str
        source_type: str
        source_id: int
        source_name: str
        rls_applied: bool
        unfiltered: bool

    seen: list[tuple[int, int]] = []

    def run_verified_answer(ctx: ToolContext, answer_id: int, limit: int) -> Run:
        seen.append((answer_id, limit))
        sql = "SELECT region, SUM(revenue) AS total FROM Orders"
        columns = [{"name": "region"}, {"name": "total"}]
        return Run(columns, [["Europe", 10.5], ["Africa", 2]], 2, sql, "dataset", dataset_id, "Demo rows", True, False)

    stand_in = types.ModuleType("app.ai.verified")
    stand_in.run_verified_answer = run_verified_answer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.ai.verified", stand_in)
    va = code(org_a, "verified_answer", 7)
    done = call(org_a, "query_dataset", {"verified_answer": va, "limit": 50})
    body = content(done)
    assert seen == [(7, 50)]
    assert body["columns"] == ["region", "total"] and body["rows"] == [["Europe", 10.5], ["Africa", 2]]
    assert body["verified"] is True and body["rls_applied"] is True
    assert done.result is not None
    [step] = done.result.steps
    assert step["verified"] is True and step["code"].startswith("SELECT region")
    with platform_session() as db:
        stored = db.scalar(select(AiResult).where(AiResult.organization_id == org_a.id))
        assert stored is not None and stored.rows == [
            {"region": "Europe", "total": 10.5},
            {"region": "Africa", "total": 2},
        ]
        assert stored.query_spec == {"kind": "verified_answer", "answer_id": 7, "limit": 50}
