"""The Schedules tools (plan 08 section 4.5 rows 3, 6, 28, 30, 40 and 44; plan 09 row 21 `delete_schedule`): alerts
and reports made, changed and sent by Insight AI and by AI clients (MCP), with the same checks as the dialog.

Sending to anyone but the member asks first; through an AI client, email outside the member's domain and the
policy's allowed domains is refused. The model stays the fake one and email goes to the in-memory mailer.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from app.ai.codes import CodeSigner
from app.ai.tools.base import Caller
from app.ai.tools.runner import ToolOutcome, run_tool
from app.config import get_settings
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.models import Alert, AlertDelivery
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.mcp_support import call_as_client, enable_connectors, make_key
from tests.test_alerts_api import chart_source, create

OTHERS = "Sends data to people other than you."
OUTSIDE = "Sends data outside your domain."
STRICT = "Your workspace asks before every AI change."
DELETES = "Deletes it for everyone, with its delivery log. It can't be restored."
UTC = "UTC"


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


def call(org: Org, name: str, args: dict[str, Any], who: str = "admin") -> ToolOutcome:
    return run_tool(Caller(organization_id=org.id, user_id=getattr(org, who).id), name, args, tool_use_id="t1")


def ok(done: ToolOutcome) -> Any:
    assert done.outcome == "ok", done.content
    return json.loads(done.content)


def refused(done: ToolOutcome) -> dict[str, Any]:
    assert done.outcome in ("refused", "error"), done.content
    return dict(json.loads(done.content))


def asks(done: ToolOutcome) -> str:
    """The approval token of a tool that asked first."""
    assert done.outcome == "needs_approval", done.content
    [block] = [b for b in done.blocks if b["type"] == "approval"]
    return str(block["token"])


def code(org: Org, kind: str, item_id: int) -> str:
    return CodeSigner(org.id).encode(kind, item_id)


def approve(api: Api, token: str) -> dict[str, Any]:
    done = data(api.post(f"/ai/approvals/{token}/approve"))
    assert done["status"] == "approved", done
    return dict(done)


def alert_row(org: Org, name: str) -> Alert:
    with platform_session() as db:
        row = db.scalar(select(Alert).where(Alert.organization_id == org.id, Alert.name == name))
        assert row is not None, name
        db.expunge(row)
        return row


def below(value: int) -> dict[str, Any]:
    return {"column": "revenue", "operator": "<", "value": value}


# --- list_schedules and preview_schedule ----------------------------------------------------------------------------


def test_list_and_preview_schedules(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    made = create(api, chart_id=chart_id, timezone=UTC)

    listed = ok(call(org_a, "list_schedules", {}))
    assert listed["url"].endswith("/app/alerts-reports")
    [found] = listed["schedules"]
    assert found == {
        "schedule": code(org_a, "schedule", made["id"]),
        "kind": "alert",
        "name": "Region revenue below $250k",
        "target": code(org_a, "chart", chart_id),
        "schedule_text": found["schedule_text"],
        "recipients_count": 1,
        "next_run_at": made["next_run_at"],
        "is_active": True,
    }
    assert found["schedule"].startswith("sch_") and found["schedule_text"]
    assert ok(call(org_a, "list_schedules", {"kind": "report"}))["schedules"] == []

    preview = ok(call(org_a, "preview_schedule", {"schedule": "every monday at 9:00", "timezone": UTC}))
    assert preview["cron"] == "0 9 * * 1" and len(preview["next_runs"]) == 3 and preview["description"]
    assert all(run.endswith("+00:00") for run in preview["next_runs"])
    assert ok(call(org_a, "preview_schedule", {"schedule": "*/1 * * * *", "timezone": UTC})) == {
        "error": "Schedules can run at most every 5 minutes."
    }
    assert "error" in ok(call(org_a, "preview_schedule", {"schedule": "whenever it rains", "timezone": UTC}))


# --- create_alert ---------------------------------------------------------------------------------------------------


def test_create_alert_for_yourself_runs_and_for_others_asks_first(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    ch = code(org_a, "chart", chart_source(api))

    made = ok(call(org_a, "create_alert", {"source": ch, "condition": below(250000), "schedule": "daily at 9:00",
                                           "timezone": UTC}))  # fmt: skip
    assert made["alert"].startswith("sch_") and made["name"] == "Alert: revenue < 250000" and made["next_run_at"]
    row = alert_row(org_a, "Alert: revenue < 250000")
    assert (row.type, row.channel, row.recipients, row.created_by) == (
        "alert", "email", [org_a.admin.email], org_a.admin.id,
    )  # fmt: skip
    assert (row.schedule_cron, row.timezone, row.approval_status) == ("0 9 * * *", UTC, "not_needed")
    assert row.condition["expression"] == "revenue < 250000"

    # Someone else in the workspace: asks first, and approving makes it.
    token = asks(call(org_a, "create_alert", {"source": ch, "condition": "revenue < 1000", "schedule": "0 8 * * *",
                                              "timezone": UTC, "recipients": [org_a.member.email],
                                              "name": "Team alert"}))  # fmt: skip
    page = data(api.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == ('Create the alert "Team alert"', [OTHERS])
    with platform_session() as db:
        assert db.scalar(select(Alert).where(Alert.name == "Team alert")) is None
    [change] = approve(api, token)["result"]["changes"]
    assert change["undo_label"] is None  # recorded, not undoable
    team = alert_row(org_a, "Team alert")
    assert (team.recipients, team.approval_status) == ([org_a.member.email], "approved")

    # Outside the domain adds the second reason.
    outside = asks(call(org_a, "create_alert", {"source": ch, "condition": below(1), "schedule": "0 8 * * *",
                                                "recipients": ["pat@elsewhere.example"]}))  # fmt: skip
    assert data(api.get(f"/ai/approvals/{outside}"))["reasons"] == [OTHERS, OUTSIDE]

    # Only to you, but the workspace asks before every AI change.
    monkeypatch.setattr("app.ai.tools.runner.write_policy", lambda db, organization_id: "approval_required")
    strict = asks(call(org_a, "create_alert", {"source": ch, "condition": below(5), "schedule": "0 8 * * *"}))
    assert data(api.get(f"/ai/approvals/{strict}"))["reasons"] == [STRICT]


def test_create_alert_refusals(org_a: Org) -> None:
    api = signed_in(org_a)
    ch = code(org_a, "chart", chart_source(api))
    base = {"source": ch, "condition": below(1000), "schedule": "0 9 * * *", "timezone": UTC}

    two = refused(call(org_a, "create_alert", {**base, "channels": ["email", "slack"]}))
    assert two == {"error": "one_channel", "message": "An alert sends on one channel. Make one alert per channel."}
    unknown = refused(call(org_a, "create_alert", {**base, "condition": {"column": "profit", "operator": ">",
                                                                         "value": 1}}))  # fmt: skip
    assert unknown["error"] == "invalid" and "profit" in unknown["message"]
    often = refused(call(org_a, "create_alert", {**base, "schedule": "every minute"}))
    assert often == {"error": "invalid_schedule", "message": "Schedules can run at most every 5 minutes."}
    slack = refused(call(org_a, "create_alert", {**base, "channels": ["slack"]}))
    assert slack["error"] == "recipients_required"
    with platform_session() as db:
        assert db.scalar(select(Alert).where(Alert.organization_id == org_a.id)) is None


# --- create_report, update_schedule and send_schedule_now -----------------------------------------------------------


def test_report_made_changed_and_sent_now(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    ch = code(org_a, "chart", chart_source(api))

    made = ok(call(org_a, "create_report", {"target": ch, "format": "csv", "schedule": "every monday at 8:00",
                                            "timezone": UTC, "name": "Weekly revenue"}))  # fmt: skip
    sch = made["report"]
    row = alert_row(org_a, "Weekly revenue")
    assert (row.type, row.format, row.schedule_cron, row.recipients) == (
        "report", "csv", "0 8 * * 1", [org_a.admin.email],
    )  # fmt: skip
    query = refused(call(org_a, "create_report", {"target": {"sql": "select 1"}, "schedule": "0 8 * * 1",
                                                  "name": "Query"}))  # fmt: skip
    assert query["error"] == "not_supported" and query["message"].startswith("Digests send a saved chart")

    # A change that adds no one runs; adding someone asks first, with its approval title.
    changed = ok(call(org_a, "update_schedule", {"schedule": sch, "name": "Weekly revenue (EU)",
                                                 "schedule_text": "every tuesday at 7:30"}))  # fmt: skip
    assert changed["schedule"] == sch and changed["next_run_at"]
    assert alert_row(org_a, "Weekly revenue (EU)").schedule_cron == "30 7 * * 2"
    token = asks(call(org_a, "update_schedule", {"schedule": sch,
                                                 "recipients": [org_a.admin.email, org_a.member.email]}))  # fmt: skip
    page = data(api.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == ('Schedule the digest "Weekly revenue (EU)"', [OTHERS])
    approve(api, token)
    assert alert_row(org_a, "Weekly revenue (EU)").recipients == [org_a.admin.email, org_a.member.email]
    nothing = refused(call(org_a, "update_schedule", {"schedule": sch}))
    assert nothing["error"] == "nothing_to_change"

    # Now it goes to the member too, so sending asks first; approved, it sends straight away.
    send = asks(call(org_a, "send_schedule_now", {"schedule": sch}))
    assert data(api.get(f"/ai/approvals/{send}"))["title"] == 'Send the digest "Weekly revenue (EU)" now'
    result = approve(api, send)["result"]
    assert result["changes"][0]["action"] == "send"
    sent = sorted(m.to for m in mailer.outbox)
    assert sent == sorted([org_a.admin.email, org_a.member.email])
    assert {m.subject for m in mailer.outbox} == {"Weekly revenue (EU)"}
    with platform_session() as db:
        [logged] = db.scalars(select(AlertDelivery).where(AlertDelivery.alert_id == row.id)).all()
        assert (logged.status, logged.trigger) == ("sent", "send_now")


def test_send_now_of_an_alert_that_does_not_fire(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    ch = code(org_a, "chart", chart_source(api))
    quiet = ok(call(org_a, "create_alert", {"source": ch, "condition": below(1), "schedule": "0 9 * * *",
                                            "name": "Never fires"}))  # fmt: skip
    assert ok(call(org_a, "send_schedule_now", {"schedule": quiet["alert"]})) == {
        "sent": False, "fired": False, "message": "It didn't fire, so nothing was sent.",
    }  # fmt: skip
    loud = ok(call(org_a, "create_alert", {"source": ch, "condition": below(10_000_000), "schedule": "0 9 * * *",
                                           "name": "Always fires"}))  # fmt: skip
    assert ok(call(org_a, "send_schedule_now", {"schedule": loud["alert"]})) == {
        "sent": True, "delivered_to": [org_a.admin.email],
    }  # fmt: skip
    assert [m.subject for m in mailer.outbox] == ["Alert: Always fires"]


def test_only_the_owner_or_an_admin_changes_one(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    made = create(api, chart_id=chart_source(api), timezone=UTC)
    sch = code(org_a, "schedule", made["id"])
    grant(org_a, org_a.member.id, "insight_ai.use", "alerts.read", "alerts.manage", "charts.read", role_name="Ops")

    for name, args in (("update_schedule", {"schedule": sch, "name": "Mine now"}),
                       ("send_schedule_now", {"schedule": sch})):  # fmt: skip
        assert refused(call(org_a, name, args, who="member")) == {
            "error": "forbidden", "message": "Only its owner or an admin can change this.",
        }  # fmt: skip
    # A code from another workspace finds nothing.
    assert refused(call(org_b, "update_schedule", {"schedule": sch, "name": "Theirs"}))["error"] == "not_found"
    assert alert_row(org_a, "Region revenue below $250k").name == "Region revenue below $250k"


# --- Through an AI client (MCP) -------------------------------------------------------------------------------------


def test_ai_clients_keep_email_inside_the_allowed_domains(org_a: Org) -> None:
    api = signed_in(org_a)
    ch = code(org_a, "chart", chart_source(api))
    enable_connectors(org_a)
    connection_id, _ = make_key(org_a)
    report = {"target": ch, "schedule": "0 8 * * 1", "timezone": UTC, "name": "Partner report",
              "recipients": ["pat@elsewhere.example"]}  # fmt: skip

    blocked = refused(call_as_client(org_a, connection_id, "create_report", report))
    assert blocked == {
        "error": "domain_not_allowed",
        "message": "AI-made digests can't go to elsewhere.example. An admin can allow it under AI connectors.",
    }
    enable_connectors(org_a, report_allowed_domains=["elsewhere.example"])
    token = asks(call_as_client(org_a, connection_id, "create_report", report))
    page = data(api.get(f"/ai/approvals/{token}"))
    assert page["reasons"] == [OTHERS, OUTSIDE] and page["requested_by"]["through"] == "mcp"
    # The member's own domain is always allowed, and only the member asks nothing.
    mine = {**report, "name": "My report", "recipients": [org_a.admin.email]}
    assert call_as_client(org_a, connection_id, "create_report", mine).outcome == "ok"


def test_delete_schedule_is_for_ai_clients_and_asks_first(org_a: Org) -> None:
    api = signed_in(org_a)
    made = create(api, chart_id=chart_source(api), timezone=UTC, type="report", condition={},
                  name="Old report")  # fmt: skip
    sch = code(org_a, "schedule", made["id"])

    assert call(org_a, "delete_schedule", {"schedule": sch}).outcome != "ok"  # not offered in Insight AI
    enable_connectors(org_a, admin_tools_enabled=True)
    connection_id, _ = make_key(org_a, access=("read", "write", "admin"), toolsets=("core", "schedules", "manage"))
    token = asks(call_as_client(org_a, connection_id, "delete_schedule", {"schedule": sch}))
    page = data(api.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == ('Delete the digest "Old report"', [DELETES])
    with platform_session() as db:
        assert db.get(Alert, made["id"]) is not None  # nothing yet
    [change] = approve(api, token)["result"]["changes"]
    assert (change["action"], change["undo_label"]) == ("delete", None)
    with platform_session() as db:
        assert db.get(Alert, made["id"]) is None


def test_an_approval_lapses_when_the_schedule_changes_first(org_a: Org) -> None:
    # The approver must see what will be deleted: an edit after the request cancels it (as for charts and dashboards).
    api = signed_in(org_a)
    made = create(api, chart_id=chart_source(api), timezone=UTC, type="report", condition={}, name="Old report")
    enable_connectors(org_a, admin_tools_enabled=True)
    connection_id, _ = make_key(org_a, access=("read", "write", "admin"), toolsets=("core", "schedules", "manage"))
    sch = code(org_a, "schedule", made["id"])
    token = asks(call_as_client(org_a, connection_id, "delete_schedule", {"schedule": sch}))
    assert api.patch(f"/alerts/{made['id']}", json={"name": "Weekly revenue"}).status_code == 200
    lapsed = api.post(f"/ai/approvals/{token}/approve")
    assert (lapsed.status_code, error(lapsed)["code"]) == (409, "approval_cancelled")
    with platform_session() as db:
        assert db.get(Alert, made["id"]) is not None
