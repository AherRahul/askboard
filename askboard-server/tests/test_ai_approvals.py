"""Insight AI's dashboard tools, approvals and AI changes (plan 08 sections 4.8, 4.9, 6.6 to 6.8, tests 1, 4, 5
and 6): what asks first, the approval lifecycle, who decides, undo for each change type, and isolation."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, update

from app.ai import approvals
from app.ai.codes import CodeSigner
from app.ai.tools.base import Caller
from app.ai.tools.runner import ToolOutcome, org_session, run_tool
from app.config import get_settings
from app.core import clock
from app.db import platform_session
from app.models import (
    AiAction,
    AiActivity,
    AiApproval,
    AiConversation,
    AiMessage,
    AiProposal,
    Chart,
    Dashboard,
    RolePermission,
)
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_charts import BAR, rows_dataset
from tests.test_dashboards import new_dashboard, saved, two_chart_board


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


def asked(done: ToolOutcome) -> str:
    """The approval token of a call that must wait for the member."""
    assert done.outcome == "needs_approval", done.content
    [block] = [b for b in done.blocks if b["type"] == "approval"]
    return str(block["token"])


def changes_of(done: ToolOutcome) -> list[dict[str, Any]]:
    return [b for b in done.blocks if b["type"] == "change"]


def chat(org: Org, who: str = "admin") -> dict[str, int]:
    with org_session(org.id) as db:
        conversation = AiConversation(organization_id=org.id, created_by=getattr(org, who).id)
        db.add(conversation)
        db.flush()
        message = AiMessage(organization_id=org.id, conversation_id=conversation.id, role="assistant")
        db.add(message)
        db.commit()
        return {"conversation_id": conversation.id, "message_id": message.id}


def board_code(org: Org, api: Api) -> tuple[int, str, dict[str, Any]]:
    board_id, document, _, _ = two_chart_board(api)
    return board_id, code(org, "dashboard", board_id), document


def build_args(org: Org, dataset_id: int, chart_id: int) -> dict[str, Any]:
    ds = code(org, "dataset", dataset_id)
    return {
        "name": "AI board",
        "tiles": [
            {"chart": code(org, "chart", chart_id)},
            {"new_chart": {"dataset": ds, "chart_type": "bar", "config": BAR, "title": "Revenue per region"}},
        ],
        "filters": [{"dataset": ds, "column": "region"}],
    }


# --- list_dashboards and get_dashboard -----------------------------------------------------------------------------


def test_list_and_get_dashboards(org_a: Org, org_b: Org) -> None:
    _, dash, _ = board_code(org_a, signed_in(org_a))
    listed = content(call(org_a, "list_dashboards", {"q": "sales"}))
    assert [d["dashboard"] for d in listed["dashboards"]] == [dash]
    assert listed["dashboards"][0]["status"] == "draft"

    got = content(call(org_a, "get_dashboard", {"dashboard": dash}))
    assert (got["name"], got["version"], got["status"]) == ("Sales overview", 2, "draft")
    assert [t["id"] for t in got["tiles"]] == ["a", "b"]
    assert all(t["chart"].startswith("ch_") for t in got["tiles"])
    assert [(f["key"], f["column"]) for f in got["filters"]] == [("region", "region")]
    assert got["url"].endswith("/app/dashboards/" + got["url"].rsplit("/", 1)[1])

    theirs, _, _ = board_code(org_b, signed_in(org_b))
    assert (
        refusal(call(org_a, "get_dashboard", {"dashboard": code(org_a, "dashboard", theirs)}))["error"] == "not_found"
    )


# --- build_dashboard: asks first; the lifecycle of a request -------------------------------------------------------


def test_build_dashboard_waits_then_runs_on_approve(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    chart = data(admin.post("/charts", json={"name": "Existing", "chart_type": "bar", "dataset_id": dataset_id,
                                             "config": BAR}))  # fmt: skip
    where = chat(org_a)
    done = call(org_a, "build_dashboard", build_args(org_a, dataset_id, chart["id"]), **where)
    token = asked(done)
    body = json.loads(done.content)
    assert body["preview"]["tiles"][1] == {"title": "Revenue per region", "chart_type": "bar", "chart": None, "w": 6,
                                           "h": 6}  # fmt: skip
    assert body["preview"]["filters"] == [{"name": "region", "type": "multi_value", "column": "region",
                                           "dataset_name": "Demo rows"}]  # fmt: skip
    assert done.result is not None and done.result.approval is not None
    assert set(done.result.approval) == {"approval_id", "approval_url", "expires_at"}
    with platform_session() as db:
        assert db.scalar(select(Dashboard).where(Dashboard.organization_id == org_a.id)) is None
        row = db.scalar(select(AiApproval).where(AiApproval.organization_id == org_a.id))
        assert row is not None and row.token_hash != token.encode() and len(row.token_hash) == 32
        assert abs((row.expires_at - clock.now()) - timedelta(minutes=30)) < timedelta(minutes=1)
        activity = db.scalar(select(AiActivity).where(AiActivity.organization_id == org_a.id))
        assert activity is not None and activity.result == "needs_approval" and row.activity_id == activity.id

    page = data(admin.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["status"], page["buttons"]) == ('Add the board "AI board"', "pending", "add")
    assert page["reasons"] == ["Adds a board to the workspace."]
    assert page["details"][0] == {"label": "Tiles", "items": ["Existing", "Revenue per region"]}
    assert page["return_url"] == f"/app/insight-ai/{where['conversation_id']}"

    # Only the member the AI acted for sees or decides it.
    grant(org_a, org_a.member.id, "insight_ai.use", "dashboards.read", "dashboards.manage", role_name="Builder")
    member = signed_in(org_a, "member")
    assert member.get(f"/ai/approvals/{token}").status_code == 404
    assert member.post(f"/ai/approvals/{token}/approve").status_code == 404
    assert admin.get("/ai/approvals/not-a-token").status_code == 404

    approved = data(admin.post(f"/ai/approvals/{token}/approve"))
    assert approved["status"] == "approved"
    made = approved["result"]["changes"]
    assert [(c["action"], c["entity"]["type"]) for c in made] == [("create", "chart"), ("create", "dashboard")]
    with platform_session() as db:
        board = db.scalar(select(Dashboard).where(Dashboard.organization_id == org_a.id))
        assert board is not None and board.name == "AI board" and board.publish_state == "draft-only"
        assert board.created_by == org_a.admin.id
        actions = list(db.scalars(select(AiAction).where(AiAction.organization_id == org_a.id)))
        assert len(actions) == 2 and all(a.approval_id == page["id"] for a in actions)
        decisions = list(db.scalars(select(AiActivity).where(AiActivity.kind == "approval")))
        assert [(d.result, d.actor_user_id) for d in decisions] == [("ok", org_a.admin.id)]
    shown = content(call(org_a, "get_dashboard", {"dashboard": code(org_a, "dashboard", board.id)}))
    assert len(shown["tiles"]) == 2 and shown["filters"][0]["column"] == "region"

    # The new chart can't be undone while the dashboard shows it; the dashboard itself can (a soft delete).
    in_use = admin.post(f"/ai/changes/{made[0]['change_id']}/undo")
    assert in_use.status_code == 409 and error(in_use)["code"] == "chart_in_use"
    data(admin.post(f"/ai/changes/{made[1]['change_id']}/undo"))
    with platform_session() as db:
        deleted = db.get(Dashboard, board.id)
        assert deleted is not None and deleted.deleted_at is not None

    # Decided once: a second click is a 409, and the next question hears what happened.
    again = admin.post(f"/ai/approvals/{token}/approve")
    assert again.status_code == 409 and error(again)["code"] == "approval_decided"
    with org_session(org_a.id) as db:
        notes = approvals.decision_notes(db, org_a.id, where["conversation_id"], None)
    assert notes == [
        'The member approved "Add the board "AI board"". Result: '
        'Created the chart "Revenue per region". Built the board "AI board".'
    ]


def test_reject_expire_and_the_expiry_job(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    where = chat(org_a)
    args = {"name": "Board", "tiles": [{"new_chart": {"dataset": code(org_a, "dataset", dataset_id),
                                                       "chart_type": "bar", "config": BAR, "title": "x"}}]}  # fmt: skip

    rejected = asked(call(org_a, "build_dashboard", args, **where))
    page = data(admin.post(f"/ai/approvals/{rejected}/reject"))
    assert page["status"] == "rejected" and page["decided_at"] is not None
    late = admin.post(f"/ai/approvals/{rejected}/approve")
    assert late.status_code == 409 and error(late)["code"] == "approval_decided"

    # Past its 30 minutes, a request reads as expired even before the job runs.
    expired = asked(call(org_a, "build_dashboard", args, **where))
    with platform_session() as db:
        db.execute(update(AiApproval).where(AiApproval.status == "pending")
                   .values(expires_at=clock.now() - timedelta(minutes=1)))  # fmt: skip
        db.commit()
    assert data(admin.get(f"/ai/approvals/{expired}"))["status"] == "expired"
    gone = admin.post(f"/ai/approvals/{expired}/approve")
    assert gone.status_code == 409 and error(gone)["code"] == "approval_expired"

    # The minute job marks the ones nobody opened.
    unopened = asked(call(org_a, "build_dashboard", args, **where))
    with platform_session() as db:
        db.execute(update(AiApproval).where(AiApproval.status == "pending")
                   .values(expires_at=clock.now() - timedelta(seconds=1)))  # fmt: skip
        db.commit()
        assert approvals.expire_due(db) == 1
        row = db.scalar(select(AiApproval).where(AiApproval.id == data(admin.get(f"/ai/approvals/{unopened}"))["id"]))
        assert row is not None and row.status == "expired" and row.decided_at == row.expires_at
    with platform_session() as db:
        assert db.scalar(select(Dashboard).where(Dashboard.organization_id == org_a.id)) is None
    with org_session(org_a.id) as db:
        notes = approvals.decision_notes(db, org_a.id, where["conversation_id"], None)
    # Oldest decision first: the expired ones count from their deadlines, before the rejection.
    assert sorted(notes) == sorted([
        'The member rejected "Add the board "Board"". Nothing was changed.',
        *['The request "Add the board "Board"" expired before the member decided. Nothing ran.'] * 2,
    ])  # fmt: skip


def test_a_changed_target_cancels_the_request(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, dash, document = board_code(org_a, admin)
    token = asked(call(org_a, "duplicate_dashboard", {"dashboard": dash}))
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Copy the board "Sales overview"' and page["buttons"] == "add"

    saved(admin, board_id, document["dashboard"]["version"], name="Sales overview, edited")
    cancelled = admin.post(f"/ai/approvals/{token}/approve")
    assert cancelled.status_code == 409 and error(cancelled)["code"] == "approval_cancelled"
    assert data(admin.get(f"/ai/approvals/{token}"))["status"] == "cancelled"
    with platform_session() as db:
        boards = list(db.scalars(select(Dashboard).where(Dashboard.organization_id == org_a.id)))
        assert len(boards) == 1

    # Unchanged, it runs: a draft copy sharing the charts.
    token = asked(call(org_a, "duplicate_dashboard", {"dashboard": dash, "name": "Copy"}))
    approved = data(admin.post(f"/ai/approvals/{token}/approve"))
    assert approved["status"] == "approved"
    assert [c["entity"]["type"] for c in approved["result"]["changes"]] == ["dashboard"]
    assert approved["result"]["content"]["name"] == "Copy" and approved["result"]["content"]["status"] == "draft"


def test_approving_runs_with_the_members_rights_now(org_a: Org) -> None:
    admin = signed_in(org_a)
    role_id = grant(org_a, org_a.member.id, "insight_ai.use", "dashboards.read", "dashboards.manage",
                    role_name="Builder")  # fmt: skip
    board = new_dashboard(admin, name="Theirs")
    token = asked(call(org_a, "publish_dashboard", {"dashboard": code(org_a, "dashboard", board["id"])}, who="member"))
    member = signed_in(org_a, "member")
    assert data(member.get(f"/ai/approvals/{token}"))["status"] == "pending"
    # The right is taken away before they approve: refused, and the request stays open.
    with platform_session() as db:
        db.execute(RolePermission.__table__.delete().where(RolePermission.role_id == role_id))
        db.commit()
    grant(org_a, org_a.member.id, "insight_ai.use", "dashboards.read", role_name="Reader")
    member = signed_in(org_a, "member")
    assert member.post(f"/ai/approvals/{token}/approve").status_code == 403
    assert data(member.get(f"/ai/approvals/{token}"))["status"] == "pending"


# --- publish_dashboard, edit_dashboard and their undo ---------------------------------------------------------------


def test_publish_then_undo_unpublishes(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, dash, _ = board_code(org_a, admin)
    token = asked(call(org_a, "publish_dashboard", {"dashboard": dash}))
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Publish "Sales overview"' and page["buttons"] == "approve"
    approved = data(admin.post(f"/ai/approvals/{token}/approve"))
    [change] = approved["result"]["changes"]
    assert (change["action"], change["undo_label"]) == ("publish", "Unpublish it")
    assert content(call(org_a, "get_dashboard", {"dashboard": dash}))["status"] == "published"
    assert refusal(call(org_a, "publish_dashboard", {"dashboard": dash}))["error"] == "already_published"

    data(admin.post(f"/ai/changes/{change['change_id']}/undo"))
    with platform_session() as db:
        board = db.get(Dashboard, board_id)
        assert board is not None and board.publish_state == "draft-only" and not board.is_published


def test_edit_dashboard_checks_the_version_and_undo_puts_it_back(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    board = new_dashboard(admin, name="Plain")
    dash = code(org_a, "dashboard", board["id"])
    ops = [
        {"op": "rename", "name": "Renamed"},
        {"op": "add_tile", "text": "## Notes"},
        {"op": "add_filter", "dataset": code(org_a, "dataset", dataset_id), "column": "region", "name": "Region"},
    ]
    stale = refusal(call(org_a, "edit_dashboard", {"dashboard": dash, "base_version": 99, "operations": ops}))
    assert stale["error"] == "version_conflict"

    done = call(org_a, "edit_dashboard", {"dashboard": dash, "base_version": board["version"], "operations": ops})
    assert content(done)["version"] == board["version"] + 1
    [change] = changes_of(done)
    assert (change["action"], change["undo_label"]) == ("update", "Put it back")
    got = content(call(org_a, "get_dashboard", {"dashboard": dash}))
    assert got["name"] == "Renamed" and got["tiles"][0]["kind"] == "text" and got["tiles"][0]["text"] == "## Notes"
    assert [f["name"] for f in got["filters"]] == ["Region"]
    missing = refusal(call(org_a, "edit_dashboard", {"dashboard": dash, "base_version": got["version"],
                                                     "operations": [{"op": "remove_tile", "tile": "zz"}]}))  # fmt: skip
    assert missing["error"] == "not_found"

    data(admin.post(f"/ai/changes/{change['change_id']}/undo"))
    back = content(call(org_a, "get_dashboard", {"dashboard": dash}))
    assert back["name"] == "Plain" and back["tiles"] == [] and back["filters"] == []


# --- Proposals that need approval ("Add dashboard") -----------------------------------------------------------------


def test_add_dashboard_from_a_proposal_asks_then_saves(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    where = chat(org_a)
    args = {
        "name": "Proposed board",
        "reason": "One view",
        "tiles": [
            {
                "new_chart": {
                    "dataset": code(org_a, "dataset", dataset_id),
                    "chart_type": "bar",
                    "config": BAR,
                    "title": "By region",
                }
            }
        ],
    }
    done = call(org_a, "propose_dashboard", args, **where)
    [card] = [b for b in done.blocks if b["type"] == "proposal"]
    assert card["kind"] == "dashboard" and card["valid"] is True and card["reason"] == "One view"
    assert card["preview"]["tiles"][0]["preview"]["rows"]

    reply = data(admin.post(f"/ai/proposals/{card['proposal_id']}/save"))
    assert reply["status"] == "needs_approval" and "/app/ai-approvals/" in reply["approval_url"]
    waiting = admin.post(f"/ai/proposals/{card['proposal_id']}/save")
    assert waiting.status_code == 409
    token = reply["approval_url"].rsplit("/", 1)[1]
    data(admin.post(f"/ai/approvals/{token}/approve"))
    with platform_session() as db:
        proposal = db.get(AiProposal, card["proposal_id"])
        board = db.scalar(select(Dashboard).where(Dashboard.organization_id == org_a.id))
        assert proposal is not None and board is not None
        assert (proposal.status, proposal.entity_id) == ("saved", board.id)


def test_a_rejected_add_reopens_the_proposal(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_code(org_a, admin)
    with platform_session() as db:
        chart_id = db.scalar(select(Chart.id).where(Chart.organization_id == org_a.id))
    assert chart_id is not None
    where = chat(org_a)
    done = call(org_a, "propose_dashboard", {"name": "P", "tiles": [{"chart": code(org_a, "chart", chart_id)}]},
                **where)  # fmt: skip
    [card] = [b for b in done.blocks if b["type"] == "proposal"]
    token = data(admin.post(f"/ai/proposals/{card['proposal_id']}/save"))["approval_url"].rsplit("/", 1)[1]
    data(admin.post(f"/ai/approvals/{token}/reject"))
    with platform_session() as db:
        proposal = db.get(AiProposal, card["proposal_id"])
        assert proposal is not None and proposal.status == "open"


# --- update_dataset_semantics and its undo ------------------------------------------------------------------------


def test_semantics_update_and_undo(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    original = content(call(org_a, "describe_dataset", {"dataset": ds}))
    done = call(org_a, "update_dataset_semantics", {
        "dataset": ds, "description": "Every sale",
        "columns": [{"name": "revenue", "label": "Revenue", "description": "In dollars"}],
        "metrics": [{"name": "total_revenue", "label": "Total revenue", "expression": "SUM([revenue])"}],
    })  # fmt: skip
    described = content(done)
    assert described["description"] == "Every sale"
    assert next(c for c in described["columns"] if c["name"] == "revenue")["description"] == "In dollars"
    assert [m["name"] for m in described["metrics"]] == ["total_revenue"]
    [change] = changes_of(done)
    assert (change["action"], change["entity"]["type"]) == ("update", "dataset")

    bad = refusal(call(org_a, "update_dataset_semantics", {"dataset": ds, "metrics": [
        {"name": "Bad Key", "label": "x", "expression": "SUM([revenue])"}]}))  # fmt: skip
    assert bad["error"] == "invalid_input"
    unknown = refusal(call(org_a, "update_dataset_semantics", {"dataset": ds, "columns": [{"name": "gone"}]}))
    assert unknown["error"] == "unknown_column"

    data(admin.post(f"/ai/changes/{change['change_id']}/undo"))
    assert content(call(org_a, "describe_dataset", {"dataset": ds})) == original


# --- AI changes: who sees what, refusals, isolation ----------------------------------------------------------------


def test_changes_lists_and_undo_refusals(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    role_id = grant(org_a, org_a.member.id, "insight_ai.use", "datasets.read", "charts.read", "charts.manage",
                    role_name="Maker")  # fmt: skip
    done = call(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "Member's", "config": BAR},
                who="member")  # fmt: skip
    [change] = changes_of(done)
    call(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "Admin's", "config": BAR})

    member = signed_in(org_a, "member")
    mine = data(member.get("/ai/changes"))
    assert [c["entity"]["name"] for c in mine] == ["Member's"]
    assert member.get("/ai/changes?who=everyone").status_code == 403
    everyone = data(admin.get("/ai/changes?who=everyone"))
    assert {c["entity"]["name"] for c in everyone} == {"Member's", "Admin's"}
    assert {c["user"]["id"] for c in everyone} == {org_a.admin.id, org_a.member.id}

    # Someone else's change is not found for a member; an admin with mcp.manage may undo it.
    admins = [c for c in everyone if c["entity"]["name"] == "Admin's"]
    assert member.post(f"/ai/changes/{admins[0]['id']}/undo").status_code == 404

    # Without the right now, undo is refused (and recorded).
    with platform_session() as db:
        db.execute(RolePermission.__table__.delete().where(RolePermission.role_id == role_id))
        db.commit()
    grant(org_a, org_a.member.id, "insight_ai.use", role_name="Asker")
    member = signed_in(org_a, "member")
    assert member.post(f"/ai/changes/{change['change_id']}/undo").status_code == 403
    with platform_session() as db:
        refused = list(db.scalars(select(AiActivity).where(AiActivity.kind == "undo")))
        assert [r.result for r in refused] == ["refused"]

    # Already gone: deleted by hand before the undo.
    with platform_session() as db:
        chart_id = db.scalar(select(Chart.id).where(Chart.name == "Member's"))
    admin.delete(f"/charts/{chart_id}")
    gone = admin.post(f"/ai/changes/{change['change_id']}/undo")
    assert gone.status_code == 409 and error(gone)["code"] == "already_gone"

    # Another workspace sees none of it.
    b = signed_in(org_b)
    assert data(b.get("/ai/changes?who=everyone")) == []
    assert b.post(f"/ai/changes/{change['change_id']}/undo").status_code == 404


def test_another_workspace_cannot_open_requests_or_proposals(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    _, dash, _ = board_code(org_a, admin)
    where = chat(org_a)
    token = asked(call(org_a, "publish_dashboard", {"dashboard": dash}, **where))
    with platform_session() as db:
        chart_id = db.scalar(select(Chart.id).where(Chart.organization_id == org_a.id))
    assert chart_id is not None
    done = call(org_a, "propose_dashboard", {"name": "P", "tiles": [{"chart": code(org_a, "chart", chart_id)}]},
                **where)  # fmt: skip
    [card] = [b for b in done.blocks if b["type"] == "proposal"]

    b = signed_in(org_b)
    assert b.get(f"/ai/approvals/{token}").status_code == 404
    assert b.post(f"/ai/approvals/{token}/approve").status_code == 404
    assert b.post(f"/ai/approvals/{token}/reject").status_code == 404
    assert b.post(f"/ai/proposals/{card['proposal_id']}/save").status_code == 404
    assert data(admin.get(f"/ai/approvals/{token}"))["status"] == "pending"
