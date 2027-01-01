"""Alerts and reports API (plan 10 sections 4.6, 4.7, 4.10, 4.13 and 6.1; plan 7.3 items 2, 3 and 5).

The sources are phase 04 charts and phase 03 datasets over the uploaded demo sales file (DuckDB). Email goes
to the in-memory mailer; nothing reaches a real mail server, Slack or Meta.
"""

from __future__ import annotations

import base64
import json
import time
from typing import Any

import pytest

from app.core.mail import MemoryMailer
from app.db import platform_session
from app.integrations import senders
from app.models import Alert, AlertDelivery, WorkspaceFeatureSwitch
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_charts import demo_dataset, new_chart

DIALOG_ALERT = {
    "name": "Untitled alert",
    "type": "alert",
    "dataset_id": None,
    "chart_id": None,
    "dashboard_id": None,
    "condition": {},
    "channel": "email",
    "recipients": [],
    "format": "csv",
    "schedule_cron": "0 9 * * *",
    "timezone": "Asia/Calcutta",
}
RECIPIENTS_REQUIRED = {
    "path": "recipients",
    "code": "REQUIRED",
    "message": "Add at least one recipient so the message reaches someone.",
}
CONDITION_REQUIRED = {
    "path": "condition",
    "code": "CONDITION_REQUIRED",
    "message": "Add a condition that says when the alert fires, such as revenue < 1000.",
}
ITEM_KEYS = {
    "id", "type", "name", "description", "dataset_id", "chart_id", "dashboard_id", "source", "dashboard",
    "condition", "channel", "recipients", "format", "schedule_cron", "timezone", "schedule_description", "active",
    "status", "paused_reason", "broken_reason", "next_run_at", "last_run_at", "last_triggered_at", "last_status",
    "last_error", "approval_status", "created_by", "owner_name", "can_edit", "created_at", "updated_at",
}  # fmt: skip


def chart_source(api: Api, name: str = "Revenue by region") -> int:
    """A bar chart of revenue per region (6 rows, each between 114,000 and 168,000)."""
    return int(new_chart(api, demo_dataset(api), name=name)["id"])


def body(**extra: Any) -> dict[str, Any]:
    found = {
        **DIALOG_ALERT,
        "name": "Region revenue below $250k",
        "condition": {"expression": "revenue < 250000", "mode": "text", "rows": []},
        "recipients": ["ops@bluebird.example"],
    }
    found.update(extra)
    return found


def validate(api: Api, **extra: Any) -> dict[str, Any]:
    return dict(data(api.post("/alerts/test", json={"mode": "validate", "alert": body(**extra)})))


def codes(reply: dict[str, Any]) -> list[str]:
    return [i["code"] for i in reply["issues"]]


def create(api: Api, **extra: Any) -> dict[str, Any]:
    response = api.post("/alerts", json=body(**extra))
    assert response.status_code == 201, response.text
    return dict(data(response))


def wait_delivery(api: Api, alert_id: int, delivery_id: int, timeout: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        rows = data(api.get(f"/alerts/{alert_id}/deliveries"))
        for row in rows:
            if row["id"] == delivery_id:
                return dict(row)
        assert time.monotonic() < deadline, rows
        time.sleep(0.2)


def attachments(mail: Any) -> dict[str, bytes]:
    names = json.loads(mail.meta.get("attachments", "[]"))
    return {n: base64.b64decode(mail.meta[f"attachment:{n}"]) for n in names}


# --- The dialog: validate, check, send a test -----------------------------------------------------------------------


def test_validate_on_open_replies(org_a: Org) -> None:
    api = signed_in(org_a)
    reply = data(api.post("/alerts/test", json={"mode": "validate", "alert": DIALOG_ALERT}))
    assert reply == {
        "valid": False,
        "issues": [RECIPIENTS_REQUIRED, CONDITION_REQUIRED],
        "warnings": [],
        "channel_ready": True,
        "test_message_sent": False,
    }
    report = data(api.post("/alerts/test", json={"mode": "validate", "alert": {**DIALOG_ALERT, "type": "report"}}))
    assert report["issues"] == [RECIPIENTS_REQUIRED]


def test_channels_and_chat_channels_shape(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/alerts/channels")) == [
        {"channel": "email", "configured": True, "missing_keys": [], "recipient_format": "email",
         "max_recipients": 50, "formats": ["csv", "pdf", "image", "none"]},
        {"channel": "slack", "configured": False, "missing_keys": ["slack.bot_token"],
         "recipient_format": "Channel (#name or C0123) or user (U0123)", "max_recipients": 20, "formats": ["none"]},
        {"channel": "whatsapp", "configured": False,
         "missing_keys": ["whatsapp.phone_number_id", "whatsapp.access_token"],
         "recipient_format": "E.164 phone number", "max_recipients": 20, "formats": ["none"]},
        {"channel": "chat", "configured": True, "missing_keys": [], "recipient_format": "Team chat channel",
         "max_recipients": 5, "formats": ["none"]},
    ]  # fmt: skip
    # Phase 13: the first chat call sets chat up, so "general" is there for the owner to post in.
    assert [(c["name"], c["is_private"]) for c in data(api.get("/alerts/chat-channels"))] == [("general", False)]
    assert data(api.get("/alerts/stats")) == {"alerts": 0, "active": 0, "paused": 0, "reports": 0}


def test_columns_of_a_chart_and_a_dataset(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    chart_id = int(new_chart(api, dataset_id)["id"])
    assert data(api.get(f"/alerts/columns?chart_id={chart_id}")) == [
        {"name": "region", "kind": "text"},
        {"name": "revenue", "kind": "number"},
    ]
    names = [c["name"] for c in data(api.get(f"/alerts/columns?dataset_id={dataset_id}"))]
    assert names == ["category", "days", "region", "revenue"]
    assert api.get("/alerts/columns").status_code == 400
    assert api.get("/alerts/columns?chart_id=99999").status_code == 404


def test_every_issue_has_its_words(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    chart_id = int(new_chart(api, dataset_id, name="Revenue by region")["id"])
    assert validate(api, chart_id=chart_id)["issues"] == []
    assert validate(api, chart_id=chart_id)["warnings"] == [
        {
            "path": "recipients",
            "code": "RECIPIENT_EXTERNAL",
            "message": "Some recipients are outside your workspace; they get the data you can see.",
        }
    ]
    assert validate(api, chart_id=chart_id, recipients=["asha@bluebird.example"])["warnings"] == []

    def first(reply: dict[str, Any]) -> dict[str, Any]:
        return dict(reply["issues"][0])

    assert first(validate(api, chart_id=chart_id, condition={"expression": "revenue >"})) == {
        "path": "condition",
        "code": "CONDITION_INVALID",
        "message": "This condition can't be read near \">\": the comparison isn't complete.",
    }
    assert first(validate(api, chart_id=chart_id, condition={"expression": "profit > 1"}))["message"] == (
        "There's no column profit in Revenue by region."
    )
    assert first(validate(api, dataset_id=dataset_id, condition={"expression": "sum(revenue) < 50000"})) == {
        "path": "condition",
        "code": "TOTAL_ON_DATASET",
        "message": "Totals need every row, and an alert reads only the first 500 rows of a dataset. Use a chart "
        "that adds it up instead.",
    }
    assert first(validate(api)) == {
        "path": "dataset_id",
        "code": "SOURCE_REQUIRED",
        "message": "Choose a dataset or a chart to read.",
    }
    assert first(validate(api, chart_id=chart_id, format="pdf")) == {
        "path": "dashboard_id",
        "code": "DASHBOARD_REQUIRED",
        "message": "Choose which board to print.",
    }
    slack = validate(api, chart_id=chart_id, channel="slack", recipients=["#sales", "sales"])
    assert slack["channel_ready"] is False
    assert [(i["code"], i["message"]) for i in slack["issues"]] == [
        ("FORMAT_NOT_SUPPORTED", "Slack can't carry attachments; it sends a summary instead."),
        ("CHANNEL_NOT_READY", "Slack isn't set up yet. An admin can connect it in Settings > Integrations."),
        ("INVALID_RECIPIENT", "Not a Slack channel or user: sales"),
    ]
    whatsapp = validate(
        api, chart_id=chart_id, channel="whatsapp", format="none", recipients=["98123", "+1 415 555 0134"]
    )
    assert [i["message"] for i in whatsapp["issues"]][-1] == "Not a phone number in international format: 98123"
    assert first(validate(api, chart_id=chart_id, recipients=["a"])) == {
        "path": "recipients",
        "code": "INVALID_RECIPIENT",
        "message": "Invalid email address: a",
    }
    many = [f"p{i}@bluebird.example" for i in range(51)]
    assert first(validate(api, chart_id=chart_id, recipients=many))["message"] == (
        "Email can send to at most 50 recipients."
    )
    assert first(validate(api, chart_id=chart_id, schedule_cron="* * * * *")) == {
        "path": "schedule_cron",
        "code": "SCHEDULE_TOO_FREQUENT",
        "message": "Schedules can run at most every 5 minutes.",
    }
    assert codes(validate(api, chart_id=chart_id, schedule_cron="every blue moon")) == ["SCHEDULE_INVALID"]
    data(api.put("/workspace/settings", json=[{"key": "allowed_invite_domains", "value": '["bluebird.example"]'}]))
    assert first(validate(api, chart_id=chart_id, recipients=["ops@acme.example"])) == {
        "path": "recipients",
        "code": "DOMAIN_NOT_ALLOWED",
        "message": "ops@acme.example is outside the workspace's allowed domains.",
    }


def test_a_source_the_person_cant_read_is_an_issue(org_a: Org, org_b: Org) -> None:
    chart_b = chart_source(signed_in(org_b))
    api = signed_in(org_a)
    assert validate(api, chart_id=chart_b)["issues"][0] == {
        "path": "chart_id",
        "code": "NO_ACCESS",
        "message": "That chart doesn't exist any more. Choose another.",
    }
    chart_id = chart_source(api)
    grant(org_a, org_a.member.id, "alerts.read", "alerts.manage")
    member = signed_in(org_a, "member")
    assert validate(member, chart_id=chart_id)["issues"][0] == {
        "path": "chart_id",
        "code": "NO_ACCESS",
        "message": "You can't read Revenue by region.",
    }


def test_check_against_the_data(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)

    def check(**extra: Any) -> dict[str, Any]:
        reply = data(api.post("/alerts/test", json={"mode": "check", "alert": body(chart_id=chart_id, **extra)}))
        return dict(reply["check"])

    fired = check()
    assert fired == {
        "fires": True,
        "rows_read": 6,
        "matching_rows": 6,
        "totals": {},
        "message": "It would fire now: 6 rows have revenue < 250000 (read 6 rows).",
    }
    quiet = check(condition={"expression": "revenue > 1000000"})
    assert quiet["message"] == "It wouldn't fire now: no row has revenue > 1000000 (read 6 rows)."
    total = check(condition={"expression": "sum(revenue) < 50000"})
    assert total["fires"] is False
    assert total["message"].startswith("It wouldn't fire now: sum(revenue) is ")
    assert total["message"].endswith(", not below 50,000 (read 6 rows).")
    report = data(api.post("/alerts/test", json={"mode": "check", "alert": body(chart_id=chart_id, type="report")}))
    assert report["check"]["message"] == "It would send 6 rows."
    # Nothing to check until there is a source and a condition that parses.
    assert data(api.post("/alerts/test", json={"mode": "check", "alert": body()}))["check"] is None


def test_send_a_test_emails_the_csv_and_logs_it(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    saved = create(api, chart_id=chart_id)
    reply = data(
        api.post(
            "/alerts/test",
            json={"mode": "send", "alert": body(id=saved["id"], chart_id=chart_id, recipients=["a@x.example"])},
        )
    )
    assert reply["test_message_sent"] is True and reply["issues"] == []
    [mail] = mailer.outbox
    assert mail.to == "a@x.example"
    assert mail.subject == "[Test] Alert: Region revenue below $250k"
    assert "It fired: revenue < 250000 (6 rows matched of 6 in Revenue by region)." in mail.text
    assert "View in Askboard: http://bluebird-traders.localhost:5173/app/charts/" in mail.text
    files = attachments(mail)
    [name] = files
    assert name.startswith("Region revenue below $250k - ") and name.endswith(".csv")
    lines = files[name].decode("utf-8-sig").splitlines()
    assert lines[0] == "region,revenue" and len(lines) == 7
    log = data(api.get(f"/alerts/{saved['id']}/deliveries"))
    assert [(d["trigger"], d["is_test"], d["status"], d["recipients"], d["id"]) for d in log] == [
        ("test", True, "sent", ["a@x.example"], reply["delivery_id"])
    ]


def test_a_test_that_cant_be_sent_says_why(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    monkeypatch.setattr(senders, "send_email", lambda *a, **k: senders.SendResult(False, "535 Authentication failed"))
    reply = data(api.post("/alerts/test", json={"mode": "send", "alert": body(chart_id=chart_id)}))
    assert reply["test_message_sent"] is False
    assert reply["issues"][-1] == {
        "path": "channel",
        "code": "SEND_FAILED",
        "message": "The test couldn't be sent: 535 Authentication failed",
    }


def test_test_sends_are_limited_to_5_a_minute(org_a: Org) -> None:
    api = signed_in(org_a)
    request = {"mode": "send", "alert": body(type="report", format="none")}
    for _ in range(5):
        assert api.post("/alerts/test", json=request).status_code == 200
    limited = api.post("/alerts/test", json=request)
    assert limited.status_code == 429 and error(limited)["code"] == "rate_limited"
    # Validating is never limited.
    assert api.post("/alerts/test", json={"mode": "validate", "alert": body()}).status_code == 200


# --- Saving, the list, the row actions ------------------------------------------------------------------------------


def test_create_list_stats_and_get(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    assert set(item) == ITEM_KEYS
    assert item["source"] == {"kind": "chart", "id": chart_id, "name": "Revenue by region"}
    assert item["schedule_description"] == "Every day at 09:00 (Asia/Calcutta)"
    assert (item["status"], item["active"], item["can_edit"]) == ("active", True, True)
    assert item["next_run_at"] is not None and item["next_run_at"].endswith("T03:30:00+00:00")
    create(api, name="Weekly revenue", type="report", chart_id=chart_id, condition={})
    page = api.get("/alerts?page=1&page_size=12&sort=-updated_at&type=alert")
    assert data(page)[0]["id"] == item["id"]
    assert page.json()["meta"] == {"page": 1, "page_size": 12, "total": 1}
    assert page.json()["data"][0]["condition"] == {"expression": "revenue < 250000", "mode": "text", "rows": []}
    assert [r["name"] for r in data(api.get("/alerts?type=report&page_size=9"))] == ["Weekly revenue"]
    assert data(api.get("/alerts/stats")) == {"alerts": 1, "active": 1, "paused": 0, "reports": 1}
    assert data(api.get(f"/alerts/{item['id']}"))["name"] == "Region revenue below $250k"
    assert data(api.get("/alerts?q=weekly"))[0]["type"] == "report"


def test_a_save_with_issues_is_refused(org_a: Org) -> None:
    api = signed_in(org_a)
    refused = api.post("/alerts", json=DIALOG_ALERT)
    assert refused.status_code == 400
    assert error(refused)["code"] == "validation_error"
    assert error(refused)["details"]["issues"] == [RECIPIENTS_REQUIRED, CONDITION_REQUIRED]
    named = api.post("/alerts", json={**DIALOG_ALERT, "name": ""})
    assert error(named)["details"]["issues"][0] == {"path": "name", "code": "REQUIRED", "message": "Give it a name."}


def test_pause_resume_edit_duplicate_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    alert_id = item["id"]
    paused = data(api.patch(f"/alerts/{alert_id}", json={"active": False}))
    assert (paused["active"], paused["status"], paused["next_run_at"]) == (False, "paused", None)
    assert data(api.get("/alerts?type=alert&active=false"))[0]["id"] == alert_id
    assert data(api.get("/alerts?type=alert&active=true")) == []
    assert data(api.get("/alerts/stats"))["paused"] == 1
    resumed = data(api.patch(f"/alerts/{alert_id}", json={"active": True}))
    assert (resumed["status"], resumed["next_run_at"] is not None) == ("active", True)
    edited = data(api.patch(f"/alerts/{alert_id}", json={"schedule_cron": "0 9 * * 1-5", "timezone": "UTC"}))
    assert edited["schedule_description"] == "Weekdays at 09:00 (UTC)"
    retyped = api.patch(f"/alerts/{alert_id}", json={"type": "report"})
    assert retyped.status_code == 400 and error(retyped)["message"] == "The type can't change. Make a new one instead."
    bad = api.patch(f"/alerts/{alert_id}", json={"recipients": ["a"]})
    assert bad.status_code == 400 and error(bad)["details"]["issues"][0]["message"] == "Invalid email address: a"
    copy = api.post(f"/alerts/{alert_id}/duplicate")
    assert copy.status_code == 201
    assert (data(copy)["name"], data(copy)["active"], data(copy)["status"]) == (
        "Region revenue below $250k (copy)",
        False,
        "paused",
    )
    assert data(api.delete(f"/alerts/{alert_id}")) == {"deleted": True}
    assert api.get(f"/alerts/{alert_id}").status_code == 404


def test_send_now_queues_a_run_and_logs_it(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    started = api.post(f"/alerts/{item['id']}/send-now")
    assert started.status_code == 202
    delivery_id = data(started)["delivery_id"]
    row = wait_delivery(api, item["id"], delivery_id)
    assert (row["trigger"], row["status"], row["rows_read"], row["matching_rows"]) == ("send_now", "sent", 6, 6)
    assert [m.subject for m in mailer.outbox] == ["Alert: Region revenue below $250k"]
    after = data(api.get(f"/alerts/{item['id']}"))
    assert (after["last_status"], after["last_triggered_at"] is not None) == ("sent", True)
    # An alert that doesn't fire is checked and logged, and nothing is sent.
    quiet = create(api, name="Quiet", chart_id=chart_id, condition={"expression": "revenue > 1000000"})
    delivery_id = data(api.post(f"/alerts/{quiet['id']}/send-now"))["delivery_id"]
    assert wait_delivery(api, quiet["id"], delivery_id)["status"] == "not_fired"
    assert len(mailer.outbox) == 1


def test_permissions_feature_switch_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    member = signed_in(org_a, "member")
    assert member.get("/alerts").status_code == 403
    grant(org_a, org_a.member.id, "alerts.read", "charts.read", role_name="Alert reader")
    assert len(data(member.get("/alerts"))) == 1
    refused = member.post("/alerts", json=body(chart_id=chart_id))
    assert refused.status_code == 403 and error(refused)["code"] == "forbidden"
    assert member.post("/alerts/test", json={"mode": "send", "alert": body()}).status_code == 403
    assert member.post(f"/alerts/{item['id']}/send-now").status_code == 403
    grant(org_a, org_a.member.id, "alerts.manage", role_name="Alert maker")
    # Someone else's alert needs its owner or an admin.
    not_yours = member.patch(f"/alerts/{item['id']}", json={"active": False})
    assert not_yours.status_code == 403 and error(not_yours)["message"] == "Only its owner or an admin can change this."
    assert member.delete(f"/alerts/{item['id']}").status_code == 403
    # Another workspace's alert is not found.
    other = signed_in(org_b)
    for response in (
        other.get(f"/alerts/{item['id']}"),
        other.patch(f"/alerts/{item['id']}", json={"active": False}),
        other.delete(f"/alerts/{item['id']}"),
        other.post(f"/alerts/{item['id']}/send-now"),
        other.post(f"/alerts/{item['id']}/duplicate"),
        other.get(f"/alerts/{item['id']}/deliveries"),
    ):
        assert response.status_code == 404
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="alerts.alerts", is_on=False))
        db.commit()
    off = api.get("/alerts/stats")
    assert off.status_code == 403 and error(off)["code"] == "feature_disabled"
    assert error(off)["message"] == "An admin has switched Alerts & digests off for this workspace."
    assert api.post("/alerts/test", json={"mode": "validate", "alert": body()}).status_code == 403


def test_audit_entries_for_alert_changes(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    data(api.patch(f"/alerts/{item['id']}", json={"active": False}))
    data(api.delete(f"/alerts/{item['id']}"))
    with platform_session() as db:
        from sqlalchemy import select

        from app.models import AuditEntry

        rows = db.scalars(
            select(AuditEntry.action).where(AuditEntry.entity_type == "alert").order_by(AuditEntry.id)
        ).all()
    assert list(rows) == ["create", "pause", "delete"]


# --- When the things they use go away (4.13) ------------------------------------------------------------------------


def test_deleting_the_chart_pauses_its_alerts(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    chart = data(api.get(f"/charts/{chart_id}"))
    assert chart["alerts_count"] == 1
    blocked = api.delete(f"/charts/{chart_id}")
    assert blocked.status_code == 409
    assert api.delete(f"/charts/{chart_id}?force=true").status_code == 200
    after = data(api.get(f"/alerts/{item['id']}"))
    assert (after["status"], after["active"], after["paused_reason"]) == ("paused", False, "The chart was deleted.")


def test_deleting_the_dataset_lists_then_pauses_its_alerts(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    item = create(api, dataset_id=dataset_id, condition={"expression": "revenue > 100"})
    deps = data(api.get(f"/datasets/{dataset_id}/dependencies"))
    assert deps["alerts"] == {"count": 1, "items": [{"id": item["id"], "name": "Region revenue below $250k"}]}
    assert api.delete(f"/datasets/{dataset_id}?cascade=true").status_code == 200
    after = data(api.get(f"/alerts/{item['id']}"))
    assert (after["status"], after["paused_reason"], after["dataset_id"]) == (
        "paused",
        "The dataset was deleted.",
        None,
    )


def test_dataset_alerts_read_at_most_500_rows(org_a: Org) -> None:
    from tests.test_charts import rows_dataset

    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    check = data(
        api.post(
            "/alerts/test",
            json={"mode": "check", "alert": body(dataset_id=dataset_id, condition={"expression": "revenue > 0"})},
        )
    )["check"]
    assert (check["rows_read"], check["matching_rows"]) == (500, 500)


def test_deliveries_page(org_a: Org) -> None:
    api = signed_in(org_a)
    item = create(api, chart_id=chart_source(api))
    with platform_session() as db:
        for status in ("sent", "failed", "not_fired"):
            db.add(
                AlertDelivery(
                    organization_id=org_a.id,
                    alert_id=item["id"],
                    trigger="schedule",
                    status=status,
                    channel="email",
                    recipients=["ops@bluebird.example"],
                    error="SMTP is not configured" if status == "failed" else None,
                )
            )
        db.commit()
    page = api.get(f"/alerts/{item['id']}/deliveries?page=1&page_size=2")
    assert page.json()["meta"] == {"page": 1, "page_size": 2, "total": 3}
    assert set(data(page)[0]) == {
        "id", "alert_id", "trigger", "is_test", "status", "skip_reason", "channel", "recipients", "rows_read",
        "matching_rows", "totals", "attachment_name", "attachment_bytes", "error", "created_by", "started_at",
        "finished_at",
    }  # fmt: skip
    with platform_session() as db:
        assert db.get(Alert, item["id"]) is not None
