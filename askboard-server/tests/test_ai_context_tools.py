"""Insight AI's context, warehouse and raw tools and find_data (plan 08 sections 4.6, 4.7, 4.13 and 4.14):
codes not ids, the member's rights and reach, the chat's scope, personal data never sampled, AI changes for
writes, and `run_sql` under the three Raw SQL access settings."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from app.ai import raw_sql
from app.ai.codes import CodeSigner
from app.ai.tools import registry
from app.ai.tools.base import Caller
from app.ai.tools.runner import ToolOutcome, run_tool
from app.ai.tools.warehouse import PII_NOTE
from app.config import get_settings
from app.db import platform_session
from app.models import AiAction, AiResult, QueryHistory
from tests.conftest import Api, Org, data, grant, signed_in
from tests.test_ai_data_context import detail, sync, upload_people
from tests.test_ai_verified import add, set_raw
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_security_policies import make as make_policy
from tests.test_security_policies import role
from tests.test_sqllab import REGIONS, upload_demo

COUNT = "SELECT COUNT(*) AS n FROM demo_sales"


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


def call(org: Org, name: str, args: dict[str, Any], who: str = "admin", **extra: Any) -> ToolOutcome:
    caller = Caller(organization_id=org.id, user_id=getattr(org, who).id, **extra)
    return run_tool(caller, name, args, tool_use_id="t1")


def content(done: ToolOutcome) -> Any:
    assert done.outcome == "ok", done.content
    return json.loads(done.content)


def refusal(done: ToolOutcome) -> dict[str, Any]:
    assert done.outcome in ("refused", "error"), done.content
    return dict(json.loads(done.content))


def code(org: Org, kind: str, item_id: int) -> str:
    return CodeSigner(org.id).encode(kind, item_id)


def demo(api: Api) -> tuple[int, int]:
    """The demo file's connection and a dataset of every row on it ("Demo rows")."""
    connection_id = upload_demo(api)
    body = sql_body(connection_id, name="Demo rows", sql_text="SELECT * FROM demo_sales")
    return connection_id, int(create_dataset(api, body)["id"])


# --- find_data ------------------------------------------------------------------------------------------------


def test_find_data_finds_verified_answers_datasets_and_tables(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id, dataset_id = demo(api)
    sql = 'SELECT region, SUM(revenue) AS revenue FROM "Demo rows" GROUP BY region'
    checked = add(api, question="Total revenue by region", sql=sql, dataset_id=dataset_id, is_verified=True)
    add(api, question="Total revenue by region, unchecked", sql=sql, dataset_id=dataset_id)  # not verified
    data(
        api.put(
            f"/connections/{connection_id}/context/tables/demo_sales",
            json={"description": "Daily sales per region and product category."},
        )
    )

    found = content(call(org_a, "find_data", {"question": "What is the revenue by region?"}))
    [answer] = found["verified_answers"]
    assert answer["code"] == code(org_a, "verified_answer", checked["id"])
    assert answer["applies_to"] == code(org_a, "dataset", dataset_id) and answer["applies_to_name"] == "Demo rows"
    assert answer["score"] > 0
    [dataset] = found["datasets"]
    assert dataset["code"] == code(org_a, "dataset", dataset_id) and dataset["name"] == "Demo rows"
    [table] = found["tables"]
    assert table["connection"] == code(org_a, "connection", connection_id)
    assert (table["schema"], table["table"], table["connection_name"]) == (None, "demo_sales", "demo sales")
    assert "Demo rows" not in json.dumps(found["tables"])

    nothing = content(call(org_a, "find_data", {"question": "headcount of the support team"}))
    assert nothing == {"verified_answers": [], "datasets": [], "tables": []}

    # A chat scoped to another database finds nothing here; a member without read rights finds nothing.
    other = upload_demo(api, "other")
    scoped = content(call(org_a, "find_data", {"question": "revenue by region"}, scope_connection_id=other))
    assert scoped == {"verified_answers": [], "datasets": [], "tables": []}
    grant(org_a, org_a.member.id, "insight_ai.use", role_name="Asker")
    alone = content(call(org_a, "find_data", {"question": "revenue by region"}, who="member"))
    assert alone == {"verified_answers": [], "datasets": [], "tables": []}


# --- get_documentation_gaps and update_data_context ------------------------------------------------------------


def test_documentation_gaps_and_documenting_a_table(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id, dataset_id = demo(api)
    conn = code(org_a, "connection", connection_id)

    gaps = content(call(org_a, "get_documentation_gaps", {}))
    assert gaps["tables"] == [{"connection": conn, "schema": None, "table": "demo_sales"}]
    assert gaps["columns"] == []  # nothing read yet
    [dataset] = gaps["datasets"]
    assert dataset["dataset"] == code(org_a, "dataset", dataset_id) and dataset["described"] is True
    assert set(dataset["undescribed_columns"]) == {"id", "sold_on", "region", "category", "revenue"}
    assert gaps["totals"]["tables"] == 1

    done = call(
        org_a,
        "update_data_context",
        {
            "connection": conn,
            "table": "demo_sales",
            "description": "One row per region, product category and day.",
            "columns": [{"name": "region", "label": "Region", "meaning": "Where the sale was booked."}],
        },
    )
    assert content(done) == {
        "table": "demo_sales",
        "schema": None,
        "described": True,
        "documented_columns": 1,
        "total_columns": 5,
    }
    # The columns were read first, so the editor shows the values too.
    table = detail(api, connection_id)
    region = next(c for c in table["columns"] if c["name"] == "region")
    assert (region["label"], region["description"], region["values"]) == (
        "Region",
        "Where the sale was booked.",
        REGIONS,
    )

    with platform_session() as db:
        [change] = list(db.scalars(select(AiAction).where(AiAction.organization_id == org_a.id)))
    assert (change.action, change.entity_type, change.entity_name) == ("update", "data_context_table", "demo_sales")
    assert change.summary == 'Documented the table "demo_sales"'
    # The text before: none (the columns were read in the same call, so they are listed with no text).
    assert change.before is not None and change.before["description"] is None
    assert all(c == {"label": None, "description": None} for c in change.before["columns"].values())
    assert change.after is not None and change.after["columns"]["region"]["description"] == "Where the sale was booked."
    assert [b["type"] for b in done.blocks] == ["change"]

    after = content(call(org_a, "get_documentation_gaps", {"connection": conn}))
    assert after["tables"] == [] and after["datasets"] == []
    assert sorted(c["column"] for c in after["columns"]) == ["category", "id", "revenue", "sold_on"]

    # A meaning alone keeps the label; unknown columns are refused with words the model can act on.
    table_args = {"connection": conn, "table": "demo_sales"}
    meaning = [{"name": "region", "meaning": "Booking region."}]
    content(call(org_a, "update_data_context", {**table_args, "columns": meaning}))
    assert next(c for c in detail(api, connection_id)["columns"] if c["name"] == "region")["label"] == "Region"
    unknown = refusal(call(org_a, "update_data_context", {**table_args, "columns": [{"name": "nope", "meaning": "x"}]}))
    assert unknown["error"] == "validation_error" and '"nope"' in unknown["message"]
    missing = refusal(call(org_a, "update_data_context", {"connection": conn, "table": "nope", "description": "x"}))
    assert missing["error"] == "not_found"


def test_documenting_needs_the_manage_right(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    grant(org_a, org_a.member.id, "insight_ai.use", "databases.read", role_name="Reader")
    conn = code(org_a, "connection", connection_id)
    args = {"connection": conn, "table": "demo_sales", "description": "x"}
    assert refusal(call(org_a, "update_data_context", args, who="member"))["error"] == "forbidden"
    assert content(call(org_a, "get_documentation_gaps", {}, who="member"))["tables"] != []


# --- create_verified_query ------------------------------------------------------------------------------------


def test_the_ais_verified_answers_start_unverified(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    _, dataset_id = demo(api)
    ds = code(org_a, "dataset", dataset_id)
    sql = 'SELECT category, COUNT(*) AS n FROM "Demo rows" GROUP BY category'
    done = call(org_a, "create_verified_query", {"question": "Sales rows per category", "sql": sql, "applies_to": ds})
    body = content(done)
    assert body["is_verified"] is False and body["verified_answer"].startswith("va_")

    [answer] = data(api.get("/verified-answers"))
    assert (answer["is_verified"], answer["created_through"], answer["sql"]) == (False, "insight_ai", sql)
    assert body["verified_answer"] == code(org_a, "verified_answer", answer["id"])
    with platform_session() as db:
        [change] = list(db.scalars(select(AiAction).where(AiAction.organization_id == org_a.id)))
    assert (change.action, change.entity_type, change.entity_id) == ("create", "verified_answer", answer["id"])

    elsewhere = {"question": "Rows elsewhere", "sql": "SELECT * FROM t", "applies_to": ds}
    other_table = refusal(call(org_a, "create_verified_query", elsewhere))
    assert other_table["error"] == "unknown_table" and '"Demo rows"' in other_table["message"]
    theirs = code(org_a, "dataset", demo(signed_in(org_b))[1])
    foreign = refusal(call(org_a, "create_verified_query", {**elsewhere, "sql": "SELECT 1", "applies_to": theirs}))
    assert foreign["error"] == "not_found"


# --- The warehouse tools ---------------------------------------------------------------------------------------


def test_warehouse_tools(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    conn = code(org_a, "connection", connection_id)

    listed = content(call(org_a, "list_connections", {}))
    assert listed == {
        "connections": [
            {"connection": conn, "name": "demo sales", "engine": "csv", "described_tables": 0, "total_tables": 1}
        ]
    }
    schema = content(call(org_a, "inspect_schema", {"connection": conn}))
    assert schema["tables"] == [{"schema": None, "table": "demo_sales", "type": "table", "described": False}]
    assert schema["total_tables"] == 1 and schema["truncated"] is False

    described = content(call(org_a, "describe_table", {"connection": conn, "table": "demo_sales"}))
    assert [c["name"] for c in described["columns"]] == ["id", "sold_on", "region", "category", "revenue"]
    assert described["description"] is None and described["columns"][0]["label"] is None

    live = content(call(org_a, "inspect_columns", {"connection": conn, "table": "demo_sales", "columns": ["Region"]}))
    assert live["source"] == "live"
    assert live["columns"] == [{"name": "region", "type": "VARCHAR", "nullable": True, "values": REGIONS}]

    sync(api, connection_id)
    stored = content(call(org_a, "inspect_columns", {"connection": conn, "table": "demo_sales"}))
    assert stored["source"] == "data_context"
    by_name = {c["name"]: c for c in stored["columns"]}
    assert by_name["id"]["distinct_values"] == 200 and "values" not in by_name["id"]

    missing = refusal(call(org_a, "describe_table", {"connection": conn, "table": "nope"}))
    assert missing["error"] == "not_found"
    assert refusal(call(org_a, "inspect_schema", {"connection": connection_id}))["error"] in (
        "not_found",
        "invalid_input",
    )
    other = upload_demo(api, "other")
    scoped = refusal(call(org_a, "inspect_schema", {"connection": conn}, scope_connection_id=other))
    assert scoped["error"] == "out_of_scope"
    scoped_list = content(call(org_a, "list_connections", {}, scope_connection_id=other))
    assert [c["name"] for c in scoped_list["connections"]] == ["other"]

    grant(org_a, org_a.member.id, "insight_ai.use", role_name="Asker")
    assert refusal(call(org_a, "list_connections", {}, who="member"))["error"] == "forbidden"


def test_inspect_columns_never_samples_personal_data(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_people(api)
    conn = code(org_a, "connection", connection_id)
    for _ in ("live", "stored"):
        found = content(call(org_a, "inspect_columns", {"connection": conn, "table": "people"}))
        by_name = {c["name"]: c for c in found["columns"]}
        for name in ("customer_email", "phone", "contact"):
            assert by_name[name]["is_pii"] is True and by_name[name]["note"] == PII_NOTE
            assert "values" not in by_name[name] and "distinct_values" not in by_name[name]
        assert "@" not in json.dumps(found)
        sync(api, connection_id, "people")


def test_another_workspaces_connection_is_not_found(org_a: Org, org_b: Org) -> None:
    theirs = upload_demo(signed_in(org_b))
    for given in (code(org_b, "connection", theirs), code(org_a, "connection", theirs)):
        assert refusal(call(org_a, "inspect_schema", {"connection": given}))["error"] == "not_found"
        assert refusal(call(org_a, "run_sql", {"connection": given, "sql": COUNT}))["error"] in (
            "not_found",
            "forbidden",
        )


# --- run_sql ------------------------------------------------------------------------------------------------------


def test_run_sql_is_offered_only_when_raw_sql_is_allowed(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    conn = code(org_a, "connection", connection_id)
    spec = registry.get("run_sql")
    assert spec is not None and spec.group == "raw"

    off = refusal(call(org_a, "run_sql", {"connection": conn, "sql": COUNT}))
    assert (off["error"], off["message"]) == ("forbidden", raw_sql.NOT_IN_WORKSPACE)

    set_raw(org_a, "always")
    done = call(org_a, "run_sql", {"connection": conn, "sql": COUNT + ";"})
    body = content(done)
    assert (body["columns"], body["rows"], body["row_count"]) == (["n"], [[648]], 1)
    assert body["unfiltered"] is True and body["rls_applied"] is False and body["sql"] == COUNT
    assert body["result"].startswith("res_")
    assert done.result is not None and done.result.unfiltered is True
    [step] = done.result.steps
    assert (step["tool"], step["source_type"], step["source_id"]) == ("run_sql", "connection", connection_id)
    assert (
        step["code"] == COUNT
        and step["unfiltered"] is True
        and step["verified"] is False
        and len(step["fingerprint"]) == 64
    )
    with platform_session() as db:
        stored = db.scalar(select(AiResult).where(AiResult.organization_id == org_a.id))
        assert stored is not None and stored.source_type == "connection" and stored.rows == [{"n": 648}]
        assert stored.query_spec == {"kind": "sql", "connection_id": connection_id, "sql": COUNT}
        sources = list(db.scalars(select(QueryHistory.source).where(QueryHistory.organization_id == org_a.id)))
        assert "insight_ai" in sources

    write = refusal(call(org_a, "run_sql", {"connection": conn, "sql": "DROP TABLE demo_sales"}))
    assert write["error"] == "statement_not_allowed"  # the assistant never writes
    broken = refusal(call(org_a, "run_sql", {"connection": conn, "sql": "SELECT nope FROM demo_sales"}))
    assert broken["error"] == "query_failed"


def test_run_sql_under_policy_gated(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id, dataset_id = demo(api)
    conn = code(org_a, "connection", connection_id)
    role_id = grant(org_a, org_a.member.id, "insight_ai.use", "databases.read", "datasets.read", "sqllab.execute",
                    "charts.export.raw", role_name="Raw reader")  # fmt: skip
    make_policy(api, dataset_id, targets=role(role_id))  # Europe only, for the member

    set_raw(org_a, "policy_gated")
    gated = refusal(call(org_a, "run_sql", {"connection": conn, "sql": COUNT}, who="member"))
    assert (gated["error"], gated["message"]) == ("raw_sql_not_allowed", raw_sql.RULES_APPLY)
    assert content(call(org_a, "run_sql", {"connection": conn, "sql": COUNT}))["rows"] == [[648]]  # not covered

    set_raw(org_a, "always")
    assert content(call(org_a, "run_sql", {"connection": conn, "sql": COUNT}, who="member"))["rows"] == [[648]]

    # It needs the raw export right as well as Run SQL.
    grant(org_a, org_a.member.id, "insight_ai.use", "databases.read", "sqllab.execute", role_name="Runner")
    with platform_session() as db:
        from app.models import MembershipRole

        for link in db.scalars(select(MembershipRole).where(MembershipRole.role_id == role_id)):
            db.delete(link)
        db.commit()
    assert refusal(call(org_a, "run_sql", {"connection": conn, "sql": COUNT}, who="member"))["error"] == "forbidden"
