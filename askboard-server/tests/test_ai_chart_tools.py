"""Insight AI's chart and dataset tools (plan 08 sections 4.6, 4.9 and 5.7): the catalogue, charts drawn from
query results, charts and datasets the AI saves for the member, proposals, and undoing what the AI did."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from app.ai.codes import CodeSigner
from app.ai.tools.base import Caller
from app.ai.tools.runner import ToolOutcome, org_session, run_tool
from app.config import get_settings
from app.db import platform_session
from app.models import AiAction, AiActivity, AiConversation, AiMessage, AiProposal, Chart, Dataset
from tests.conftest import Org, data, error, grant, signed_in
from tests.test_charts import BAR, new_chart, rows_dataset
from tests.test_security_policies import make as make_policy
from tests.test_security_policies import role
from tests.test_sqllab import REGIONS, upload_demo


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


def block_of(done: ToolOutcome, kind: str) -> dict[str, Any]:
    found = [b for b in done.blocks if b["type"] == kind]
    assert len(found) == 1, done.blocks
    return found[0]


def chat_message(org: Org, who: str = "admin") -> dict[str, int]:
    """A conversation with one assistant message, so proposals have somewhere to live (they belong to a message)."""
    with org_session(org.id) as db:
        conversation = AiConversation(organization_id=org.id, created_by=getattr(org, who).id)
        db.add(conversation)
        db.flush()
        message = AiMessage(organization_id=org.id, conversation_id=conversation.id, role="assistant")
        db.add(message)
        db.commit()
        return {"conversation_id": conversation.id, "message_id": message.id}


# --- Catalogue, recommendations, validation -----------------------------------------------------------------------


def test_catalog_recommend_and_validate(org_a: Org) -> None:
    ds = code(org_a, "dataset", rows_dataset(signed_in(org_a)))

    catalog = content(call(org_a, "get_chart_catalog", {}))
    keys = [t["key"] for t in catalog["chart_types"]]
    assert {"bar", "line", "pie", "big_number", "table"} <= set(keys)
    assert len(json.dumps(catalog)) < 20_000  # small enough to read in one go (4.6)
    bar = next(t for t in catalog["chart_types"] if t["key"] == "bar")
    assert any(s.startswith("x (") for s in bar["slots"])
    evolution = content(call(org_a, "get_chart_catalog", {"category": "Evolution"}))
    assert 0 < len(evolution["chart_types"]) < len(keys)

    recommended = content(
        call(org_a, "recommend_charts", {"dataset": ds, "goal": "revenue by region", "columns": ["region", "revenue"]})
    )
    assert recommended["recommendations"]
    first = recommended["recommendations"][0]
    assert set(first) == {"chart_type", "score", "reason", "config", "valid"}

    valid = content(call(org_a, "validate_chart", {"dataset": ds, "chart_type": "bar", "config": BAR}))
    assert valid == {"valid": True, "problems": []}
    broken = content(call(org_a, "validate_chart", {"dataset": ds, "chart_type": "bar", "config": {"y": ["gone"]}}))
    assert broken["valid"] is False
    assert {p["code"] for p in broken["problems"]} >= {"unknown_column"}
    assert all(set(p) == {"slot", "code", "message"} for p in broken["problems"])
    unknown = refusal(call(org_a, "validate_chart", {"dataset": ds, "chart_type": "nope", "config": {}}))
    assert unknown["error"] == "unknown_chart_type"


# --- list_charts and get_chart ------------------------------------------------------------------------------------


def test_list_and_get_charts_keep_hidden_columns_out(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    chart = new_chart(admin, dataset_id, name="Revenue by region")
    ch = code(org_a, "chart", chart["id"])

    listed = content(call(org_a, "list_charts", {"q": "revenue"}))
    assert [c["chart"] for c in listed["charts"]] == [ch]
    assert listed["charts"][0]["dataset"] == code(org_a, "dataset", dataset_id)
    got = content(call(org_a, "get_chart", {"chart": ch}))
    assert got["name"] == "Revenue by region" and got["chart_type"] == "bar" and got["config"]["x"] == "region"
    assert got["url"].endswith(f"/app/charts/{chart['id']}/edit")

    # The member, from whom a rule hides revenue, learns the chart exists but not its config.
    role_id = grant(org_a, org_a.member.id, "insight_ai.use", "datasets.read", "charts.read", role_name="Reader")
    make_policy(
        admin, dataset_id, name="No revenue", policy_type="cls", condition=None, hidden_columns=["revenue"],
        targets=role(role_id),
    )  # fmt: skip
    theirs = content(call(org_a, "get_chart", {"chart": ch}, who="member"))
    assert "config" not in theirs and "revenue" not in json.dumps(theirs).replace("Revenue by region", "")
    assert theirs["note"]

    # Another workspace's chart is not found, even with its own valid code.
    b = signed_in(org_b)  # one sign-in: a second one signs the first out
    other = new_chart(b, rows_dataset(b))
    assert refusal(call(org_a, "get_chart", {"chart": code(org_b, "chart", other["id"])}))["error"] == "not_found"
    assert refusal(call(org_a, "get_chart", {"chart": code(org_a, "chart", other["id"])}))["error"] == "not_found"


# --- render_chart -------------------------------------------------------------------------------------------------


def test_render_chart_draws_the_result_rows(org_a: Org) -> None:
    ds = code(org_a, "dataset", rows_dataset(signed_in(org_a)))
    queried = content(call(org_a, "query_dataset", {"dataset": ds, "metrics": ["revenue"], "dimensions": ["region"]}))
    result = queried["result"]

    done = call(org_a, "render_chart", {"result": result, "chart_type": "bar", "x": "region", "y": ["revenue"],
                                         "title": "Revenue by region"})  # fmt: skip
    assert content(done) == {"rendered": True}
    block = block_of(done, "chart")
    assert set(block) == {"type", "result", "chart_type", "title", "x", "y", "series", "config", "columns", "rows"}
    assert (block["result"], block["chart_type"], block["x"], block["y"], block["series"]) == (
        result, "bar", "region", ["revenue"], None,
    )  # fmt: skip
    assert block["config"] == {"x": "region", "y": ["revenue"]}
    # The very rows the numbers came from.
    assert sorted(r["region"] for r in block["rows"]) == sorted(REGIONS)
    assert {r["region"]: r["revenue"] for r in block["rows"]} == {r[0]: r[1] for r in queried["rows"]}

    wrong = refusal(call(org_a, "render_chart", {"result": result, "chart_type": "bar", "x": "nope", "y": ["revenue"],
                                                  "title": "x"}))  # fmt: skip
    assert wrong["error"] == "unknown_column"
    no_x = refusal(
        call(org_a, "render_chart", {"result": result, "chart_type": "line", "y": ["revenue"], "title": "x"})
    )
    assert no_x["error"] == "invalid_input"
    # A result belongs to the member who asked: someone else's code finds nothing.
    grant(org_a, org_a.member.id, "insight_ai.use", "datasets.read", role_name="Reader")
    theirs = call(org_a, "render_chart", {"result": result, "chart_type": "big_number", "y": ["revenue"], "title": "x"},
                  who="member")  # fmt: skip
    assert refusal(theirs)["error"] == "not_found"


def test_render_chart_writes_ratios_as_percents(org_a: Org) -> None:
    # A rate of 0.15 must read "15%" on the axis, not "0.15": the format goes into the config the chat draws with.
    ds = code(org_a, "dataset", rows_dataset(signed_in(org_a)))
    queried = content(call(org_a, "query_dataset", {"dataset": ds, "metrics": ["revenue"], "dimensions": ["region"]}))
    chart = {"result": queried["result"], "chart_type": "bar", "x": "region", "y": ["revenue"], "title": "Share"}
    done = call(org_a, "render_chart", {**chart, "y_format": "percent"})
    assert block_of(done, "chart")["config"] == {"x": "region", "y": ["revenue"], "yFormat": "percent"}
    wrong = call(org_a, "render_chart", {**chart, "y_format": "ratio"})
    assert refusal(wrong)["error"] == "invalid_input"


# --- create_chart, update_chart and undo --------------------------------------------------------------------------


def test_create_chart_then_undo_deletes_it(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)

    done = call(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "AI revenue", "config": BAR})
    made = content(done)
    assert made["status"] == "saved" and made["name"] == "AI revenue" and made["chart"].startswith("ch_")
    assert made["note"]
    card = block_of(done, "change")
    assert (card["action"], card["undo_label"], card["undoable"]) == ("create", "Delete it", True)
    assert card["entity"]["type"] == "chart" and card["summary"] == 'Created the chart "AI revenue"'
    with platform_session() as db:
        chart = db.scalar(select(Chart).where(Chart.organization_id == org_a.id, Chart.name == "AI revenue"))
        assert chart is not None and chart.created_by == org_a.admin.id and chart.dataset_id == dataset_id
        action = db.get(AiAction, card["change_id"])
        assert action is not None and action.after is not None and action.after_fingerprint

    listed = admin.get("/ai/changes")
    assert listed.json()["meta"]["total"] == 1
    [item] = data(listed)
    assert item["id"] == card["change_id"] and item["open_url"].endswith(f"/app/charts/{chart.id}/edit")
    assert item["through"] == {"type": "insight_ai", "label": "Ask AI"} and item["undone_at"] is None

    undone = data(admin.post(f"/ai/changes/{card['change_id']}/undo"))
    assert undone["undone"] is True and undone["message"]
    with platform_session() as db:
        assert db.get(Chart, chart.id) is None
        kinds = [a.kind for a in db.scalars(select(AiActivity).where(AiActivity.organization_id == org_a.id))]
        assert "undo" in kinds
    again = admin.post(f"/ai/changes/{card['change_id']}/undo")
    assert again.status_code == 409 and error(again)["code"] == "already_undone"
    assert data(admin.get("/ai/changes"))[0]["undone_at"] is not None


def test_create_chart_refusals(org_a: Org) -> None:
    dataset_id = rows_dataset(signed_in(org_a))
    ds = code(org_a, "dataset", dataset_id)
    unknown = refusal(call(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "x",
                                                   "config": {"x": "gone", "y": ["revenue"]}}))  # fmt: skip
    assert unknown["error"] == "invalid_chart_config" and unknown["problems"][0]["code"] == "unknown_column"
    grant(org_a, org_a.member.id, "insight_ai.use", "datasets.read", role_name="Reader")
    forbidden = refusal(call(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "x", "config": BAR},
                             who="member"))  # fmt: skip
    assert forbidden["error"] == "forbidden"
    with platform_session() as db:
        assert db.scalar(select(Chart).where(Chart.organization_id == org_a.id)) is None


def test_update_chart_undo_puts_it_back_unless_it_changed_since(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    chart = new_chart(admin, dataset_id, name="Revenue by region")
    ch = code(org_a, "chart", chart["id"])

    done = call(org_a, "update_chart", {"chart": ch, "name": "Revenue by category", "config": {"x": "category"}})
    assert content(done)["chart"] == ch
    card = block_of(done, "change")
    assert (card["action"], card["undo_label"]) == ("update", "Put it back")
    got = content(call(org_a, "get_chart", {"chart": ch}))
    assert got["name"] == "Revenue by category" and got["config"]["x"] == "category"
    assert got["config"]["y"] == ["revenue"]  # merged, not replaced

    data(admin.post(f"/ai/changes/{card['change_id']}/undo"))
    back = content(call(org_a, "get_chart", {"chart": ch}))
    assert back["name"] == "Revenue by region" and back["config"]["x"] == "region"

    # A second change, then someone edits the chart by hand: undo refuses rather than overwrite them.
    second = block_of(call(org_a, "update_chart", {"chart": ch, "name": "Second name"}), "change")
    data(admin.put(f"/charts/{chart['id']}", json={"name": "Edited by hand"}))
    refused = admin.post(f"/ai/changes/{second['change_id']}/undo")
    assert refused.status_code == 409 and error(refused)["code"] == "changed_since"
    assert content(call(org_a, "get_chart", {"chart": ch}))["name"] == "Edited by hand"


# --- The ask-first rule and approvals -----------------------------------------------------------------------------


def test_ask_first_makes_create_chart_wait_for_approval(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ai.tools.runner.write_policy", lambda db, organization_id: "approval_required")
    admin = signed_in(org_a)
    ds = code(org_a, "dataset", rows_dataset(admin))

    done = call(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "Asked", "config": BAR})
    assert done.outcome == "needs_approval"
    body = json.loads(done.content)
    assert body["status"] == "needs_approval" and "/app/ai-approvals/" in body["approval_url"] and body["message"]
    block = block_of(done, "approval")
    assert set(block) == {"type", "approval_id", "token", "approval_url", "title", "expires_at", "status"}
    assert block["title"] == 'Create the chart "Asked"' and block["status"] == "pending"
    assert block["approval_url"].endswith(block["token"])
    with platform_session() as db:
        assert db.scalar(select(Chart).where(Chart.organization_id == org_a.id)) is None

    page = data(admin.get(f"/ai/approvals/{block['token']}"))
    assert page["status"] == "pending" and page["tool"] == "create_chart"
    assert page["reasons"] == ["Your workspace asks before every AI change."]
    assert page["exact_request"]["name"] == "Asked" and page["buttons"] == "approve"
    assert page["requested_by"] == {"through": "insight_ai", "label": "Ask AI"}

    approved = data(admin.post(f"/ai/approvals/{block['token']}/approve"))
    assert approved["status"] == "approved" and approved["decided_at"] is not None
    assert approved["result"]["changes"] and approved["result"]["message"]
    with platform_session() as db:
        chart = db.scalar(select(Chart).where(Chart.organization_id == org_a.id))
        assert chart is not None and chart.name == "Asked"
        action = db.scalar(select(AiAction).where(AiAction.organization_id == org_a.id))
        assert action is not None and action.approval_id == block["approval_id"]
    again = admin.post(f"/ai/approvals/{block['token']}/approve")
    assert again.status_code == 409


# --- Proposals ----------------------------------------------------------------------------------------------------


def test_propose_chart_then_save_it(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    where = chat_message(org_a)

    done = call(org_a, "propose_chart", {"dataset": ds, "chart_type": "bar", "name": "Proposed", "config": BAR,
                                          "reason": "Compares regions"}, **where)  # fmt: skip
    card = block_of(done, "proposal")
    assert {"type", "proposal", "proposal_id", "kind", "title", "spec", "valid", "problems", "preview"} <= set(card)
    assert (card["kind"], card["title"], card["valid"], card["problems"]) == ("chart", "Proposed", True, [])
    assert card["proposal"].startswith("prop_") and card["spec"]["name"] == "Proposed" and "reason" not in card["spec"]
    assert (card["chart_type"], card["dataset_id"], card["dataset_name"], card["reason"]) == (
        "bar", dataset_id, "Demo rows", "Compares regions",
    )  # fmt: skip
    assert sorted(r["region"] for r in card["preview"]["rows"]) == sorted(REGIONS)
    with platform_session() as db:
        assert db.scalar(select(Chart).where(Chart.organization_id == org_a.id)) is None

    saved = data(admin.post(f"/ai/proposals/{card['proposal_id']}/save"))
    assert saved["status"] == "saved" and saved["entity"]["type"] == "chart"
    assert saved["entity"]["url"].endswith(f"/app/charts/{saved['entity']['id']}/edit")
    with platform_session() as db:
        row = db.get(AiProposal, card["proposal_id"])
        assert row is not None and (row.status, row.entity_id) == ("saved", saved["entity"]["id"])
    twice = admin.post(f"/ai/proposals/{card['proposal_id']}/save")
    assert twice.status_code == 409 and error(twice)["code"] == "already_saved"
    # Someone else's proposal is not theirs to save.
    grant(org_a, org_a.member.id, "insight_ai.use", "datasets.read", "charts.manage", role_name="Maker")
    assert signed_in(org_a, "member").post(f"/ai/proposals/{card['proposal_id']}/save").status_code == 404

    invalid = call(org_a, "propose_chart", {"dataset": ds, "chart_type": "bar", "name": "Bad",
                                             "config": {"y": ["gone"]}}, **where)  # fmt: skip
    bad = block_of(invalid, "proposal")
    assert bad["valid"] is False and bad["problems"] and bad["preview"] is None


# --- create_dataset and propose_dataset ---------------------------------------------------------------------------


def test_create_dataset_from_a_table_and_from_a_description(org_a: Org) -> None:
    admin = signed_in(org_a)
    conn = code(org_a, "connection", upload_demo(admin))

    done = call(org_a, "create_dataset", {"connection": conn, "name": "Sales copy", "table": {"table": "demo_sales"}})
    made = content(done)
    assert made["status"] == "saved" and made["columns"] == ["id", "sold_on", "region", "category", "revenue"]
    card = block_of(done, "change")
    assert (card["action"], card["entity"]["type"]) == ("create", "dataset")

    name = "Revenue per region"
    described = content(call(org_a, "create_dataset", {"connection": conn, "name": name, "description": {
        "tables": [{"table": "demo_sales"}], "group_by": ["region"],
        "measures": [{"column": "revenue", "aggregate": "sum", "name": "total"}],
        "filters": [{"column": "category", "operator": "!=", "value": "nothing'; DROP TABLE x; --"}],
    }}))  # fmt: skip
    assert described["columns"] == ["region", "total"]
    totals = content(call(org_a, "query_dataset", {"dataset": described["dataset"], "metrics": ["total"],
                                                    "dimensions": ["region"]}))  # fmt: skip
    assert len(totals["rows"]) == len(REGIONS)

    # Undo deletes the dataset the AI made.
    data(admin.post(f"/ai/changes/{card['change_id']}/undo"))
    with platform_session() as db:
        assert db.scalar(select(Dataset).where(Dataset.name == "Sales copy")) is None


def test_create_dataset_refuses_protected_data_and_bad_input(org_a: Org) -> None:
    admin = signed_in(org_a)
    covered = rows_dataset(admin)
    role_id = grant(org_a, org_a.member.id, "insight_ai.use", "datasets.read", "datasets.manage", "databases.read",
                    role_name="Builder")  # fmt: skip
    # A rule covers the member on a dataset of this database: no new datasets from it (4.6).
    with platform_session() as db:
        found = db.get(Dataset, covered)
        assert found is not None
        covered_conn = code(org_a, "connection", found.connection_id)
    make_policy(admin, covered, targets=role(role_id))
    protected = refusal(call(org_a, "create_dataset", {"connection": covered_conn, "name": "Copy",
                                                       "table": {"table": "demo_sales"}}, who="member"))  # fmt: skip
    assert protected["error"] == "protected_data"
    both = refusal(call(org_a, "create_dataset", {"connection": covered_conn, "name": "x"}))
    assert both["error"] == "invalid_input"


def test_propose_dataset_then_save_it(org_a: Org) -> None:
    admin = signed_in(org_a)
    conn = code(org_a, "connection", upload_demo(admin))
    where = chat_message(org_a)
    named = {"connection": conn, "name": "Per category", "reason": "Totals"}
    done = call(org_a, "propose_dataset", {**named, "description": {
        "tables": [{"table": "demo_sales"}], "group_by": ["category"],
        "measures": [{"aggregate": "count", "name": "sales"}],
    }}, **where)  # fmt: skip
    body = content(done)
    assert body["valid"] is True and body["columns"] == ["category", "sales"] and "COUNT(*)" in body["sql"]
    card = block_of(done, "proposal")
    assert card["kind"] == "dataset" and card["preview"]["columns"] == ["category", "sales"]
    assert card["connection_name"] == "demo sales" and card["preview"]["source"] == "description"

    saved = data(admin.post(f"/ai/proposals/{card['proposal_id']}/save"))
    assert saved["status"] == "saved" and saved["entity"]["type"] == "dataset"
    with platform_session() as db:
        dataset = db.get(Dataset, saved["entity"]["id"])
        assert dataset is not None and dataset.name == "Per category" and dataset.created_by == org_a.admin.id
