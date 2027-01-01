"""Scheduled evaluation (plan 10 sections 4.5, 4.8, 4.9 and 4.13; plan 7.3 items 3 and 5).

The tick and the runs are called directly; `runner.dispatch` is swapped for a list so retries can be seen.
Slack and Meta are answered by respx; nothing reaches the internet.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import delete, select, update

from app.alerts import messages, runner
from app.core import clock
from app.core.mail import MemoryMailer
from app.core.redis import get_redis
from app.db import platform_session
from app.integrations import senders
from app.models import Alert, AlertDelivery, Membership, MembershipRole, WorkspaceFeatureSwitch
from app.services import workspace as ws
from tests.conftest import Org, data, grant, signed_in
from tests.test_alerts_api import chart_source, create
from tests.test_charts import BAR


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict[str, Any], int]]:
    found: list[tuple[dict[str, Any], int]] = []
    monkeypatch.setattr(runner, "dispatch", lambda payload, countdown=0: found.append((payload, countdown)))
    return found


def payload(org: Org, alert_id: int, **extra: Any) -> dict[str, Any]:
    return {"alert_id": alert_id, "organization_id": org.id, "trigger": "schedule", "delivery_id": None,
            "attempt": 1, **extra}  # fmt: skip


def deliveries(alert_id: int) -> list[AlertDelivery]:
    with platform_session() as db:
        rows = db.scalars(
            select(AlertDelivery)
            .where(AlertDelivery.alert_id == alert_id)
            .order_by(AlertDelivery.id)
            .execution_options(skip_org_scope=True)
        )
        return list(rows)


def alert_row(alert_id: int) -> Alert:
    with platform_session() as db:
        row = db.scalar(select(Alert).where(Alert.id == alert_id).execution_options(skip_org_scope=True))
        assert row is not None
        return row


def set_row(alert_id: int, **values: Any) -> None:
    with platform_session() as db:
        db.execute(update(Alert).where(Alert.id == alert_id).values(**values).execution_options(skip_org_scope=True))
        db.commit()


def test_the_tick_queues_due_rows_once_and_plans_the_next_time(org_a: Org, queued: list[Any]) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    due = create(api, chart_id=chart_id)
    later = create(api, name="Later", chart_id=chart_id)
    paused = create(api, name="Paused", chart_id=chart_id)
    pending = create(api, name="Pending", chart_id=chart_id)
    now = clock.now()
    for alert_id in (due["id"], paused["id"], pending["id"]):
        set_row(alert_id, next_run_at=now - timedelta(hours=30))  # missed slots run once, not once each
    set_row(paused["id"], active=False, status="paused")
    set_row(pending["id"], approval_status="pending")
    set_row(later["id"], next_run_at=now + timedelta(minutes=5))
    assert runner.schedule_tick() == 1
    assert queued == [(payload(org_a, due["id"]), 0)]
    assert alert_row(due["id"]).next_run_at > now
    assert runner.schedule_tick() == 0  # the queued row moved on to its next time
    assert len(queued) == 1


def test_runs_dont_count_as_changes(org_a: Org, queued: list[Any], mailer: MemoryMailer) -> None:
    # "Last modified" (the list's default order) and an approval's "the target changed" check read updated_at:
    # the tick planning the next time and a run logging its outcome must leave it alone.
    api = signed_in(org_a)
    row = create(api, chart_id=chart_source(api), condition={"expression": "revenue > 150000"})
    set_row(row["id"], next_run_at=clock.now() - timedelta(minutes=1))
    edited = alert_row(row["id"]).updated_at
    clock.freeze(clock.now() + timedelta(hours=2))
    assert runner.schedule_tick() == 1
    runner.run_task(payload(org_a, row["id"]))
    after = alert_row(row["id"])
    assert after.last_status == "sent" and after.next_run_at is not None
    assert after.updated_at == edited


def test_a_firing_run_sends_and_a_quiet_one_logs_not_fired(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    fires = create(api, chart_id=chart_id, condition={"expression": "revenue > 150000"})
    quiet = create(api, name="Quiet", chart_id=chart_id, condition={"expression": "revenue > 1000000"})
    runner.run_task(payload(org_a, fires["id"]))
    runner.run_task(payload(org_a, quiet["id"]))
    [sent] = deliveries(fires["id"])
    assert (sent.status, sent.rows_read, sent.matching_rows, sent.trigger) == ("sent", 6, 2, "schedule")
    assert sent.attachment_name is not None and sent.attachment_name.endswith(".csv")
    [mail] = mailer.outbox
    assert mail.subject == "Alert: Region revenue below $250k"
    assert "It fired: revenue > 150000 (2 rows matched of 6 in Revenue by region)." in mail.text
    assert "First matching rows:" in mail.text
    [logged] = deliveries(quiet["id"])
    assert (logged.status, logged.error) == ("not_fired", None)
    row = alert_row(quiet["id"])
    assert (row.last_status, row.last_triggered_at) == ("not_fired", None)
    assert alert_row(fires["id"]).last_triggered_at is not None


def test_smtp_not_configured_fails_the_run_and_retries_twice(
    org_a: Org, queued: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    item = create(api, chart_id=chart_source(api))
    monkeypatch.setattr(senders, "platform_mail_ready", lambda: False)
    runner.run_task(payload(org_a, item["id"]))
    [failed] = deliveries(item["id"])
    assert (failed.status, failed.error) == ("failed", "SMTP is not configured")
    row = alert_row(item["id"])
    assert (row.last_status, row.last_error) == ("failed", "SMTP is not configured")
    assert data(api.get(f"/alerts/{item['id']}"))["last_error"] == "SMTP is not configured"
    assert [(p["attempt"], p["delivery_id"], c) for p, c in queued] == [(2, failed.id, 60)]
    runner.run_task(queued[0][0])
    assert [(p["attempt"], c) for p, c in queued[1:]] == [(3, 300)]
    runner.run_task(queued[1][0])
    assert len(queued) == 2  # then left failed until the next scheduled time
    assert [d.id for d in deliveries(item["id"])] == [failed.id]  # the retries reuse the row
    # Send-now isn't retried.
    runner.run_task(payload(org_a, item["id"], trigger="send_now"))
    assert len(queued) == 2
    # The channel shows it isn't set up.
    assert data(api.get("/alerts/channels"))[0] == {
        "channel": "email",
        "configured": False,
        "missing_keys": ["smtp.host", "smtp.user"],
        "recipient_format": "email",
        "max_recipients": 50,
        "formats": ["csv", "pdf", "image", "none"],
    }


def test_a_column_gone_from_the_source_breaks_the_alert(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    item = create(api, chart_id=chart_id)
    config = {**BAR, "y": ["days"], "metricAggregations": {"days": "sum"}}
    changed = api.put(f"/charts/{chart_id}", json={"config": config})
    assert changed.status_code == 200, changed.text
    runner.run_task(payload(org_a, item["id"]))
    row = alert_row(item["id"])
    assert (row.status, row.broken_reason, row.next_run_at) == (
        "broken",
        "revenue is no longer in Revenue by region.",
        None,
    )
    [logged] = deliveries(item["id"])
    assert (logged.status, logged.error) == ("failed", "revenue is no longer in Revenue by region.")
    [mail] = mailer.outbox
    assert (mail.to, mail.subject) == ("asha@bluebird.example", "Your alert Region revenue below $250k stopped")
    assert "stopped because revenue is no longer in Revenue by region." in mail.text
    # Saving it with a condition that reads again turns it back on.
    fixed = data(api.patch(f"/alerts/{item['id']}", json={"condition": {"expression": "days > 1"}}))
    assert (fixed["status"], fixed["broken_reason"], fixed["next_run_at"] is not None) == ("active", None, True)


def test_skips_are_logged_with_their_reason(org_a: Org, queued: list[Any]) -> None:
    api = signed_in(org_a)
    item = create(api, chart_id=chart_source(api))
    get_redis().set(f"alerts:running:{item['id']}", "1")
    runner.run_task(payload(org_a, item["id"]))
    get_redis().delete(f"alerts:running:{item['id']}")
    set_row(item["id"], active=False, status="paused")
    runner.run_task(payload(org_a, item["id"]))
    set_row(item["id"], active=True, status="active")
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="alerts.alerts", is_on=False))
        db.commit()
    runner.run_task(payload(org_a, item["id"]))
    assert [(d.status, d.skip_reason) for d in deliveries(item["id"])] == [
        ("skipped", "already_running"),
        ("skipped", "paused"),
        ("skipped", "feature_off"),
    ]
    assert queued == []


def test_an_owner_who_left_pauses_the_alert(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    grant(org_a, org_a.member.id, "alerts.read", "alerts.manage", "charts.read", "datasets.read")
    item = create(signed_in(org_a, "member"), chart_id=chart_id)
    with platform_session() as db:
        db.execute(
            update(Membership)
            .where(Membership.user_id == org_a.member.id, Membership.organization_id == org_a.id)
            .values(is_active=False)
            .execution_options(skip_org_scope=True)
        )
        db.commit()
    runner.run_task(payload(org_a, item["id"]))
    row = alert_row(item["id"])
    assert (row.status, row.active, row.paused_reason) == ("paused", False, "Paused: the owner left the workspace")
    assert [(d.status, d.skip_reason) for d in deliveries(item["id"])] == [("skipped", "owner_inactive")]


def test_an_owner_who_lost_access_fails_with_the_reason(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    grant(org_a, org_a.member.id, "alerts.read", "alerts.manage", "charts.read", "datasets.read")
    item = create(signed_in(org_a, "member"), chart_id=chart_id)
    with platform_session() as db:
        db.execute(
            delete(MembershipRole)
            .where(MembershipRole.organization_id == org_a.id)
            .execution_options(skip_org_scope=True)
        )
        db.commit()
    runner.run_task(payload(org_a, item["id"]))
    [logged] = deliveries(item["id"])
    assert (logged.status, logged.error) == ("failed", 'The owner can no longer read the chart "Revenue by region".')
    assert alert_row(item["id"]).status == "active"  # the alert itself is unchanged


def test_reports_send_every_time_with_their_attachment(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    csv = create(api, name="Daily revenue", type="report", chart_id=chart_id, condition={})
    picture = create(api, name="Revenue picture", type="report", chart_id=chart_id, condition={}, format="image")
    plain = create(api, name="Plain", type="report", condition={}, format="none")
    for item in (csv, picture, plain):
        runner.run_task(payload(org_a, item["id"]))
    subjects = {m.subject: m for m in mailer.outbox}
    assert set(subjects) == {"Daily revenue", "Revenue picture", "Plain"}
    assert "6 rows from Revenue by region." in subjects["Daily revenue"].text
    assert json.loads(subjects["Daily revenue"].meta["attachments"])[0].endswith(".csv")
    [svg] = json.loads(subjects["Revenue picture"].meta["attachments"])
    assert svg.endswith(".svg") and subjects["Revenue picture"].meta[f"attachment_type:{svg}"] == "image/svg+xml"
    assert json.loads(subjects["Plain"].meta["attachments"]) == []
    assert [d.status for d in deliveries(csv["id"])] == ["sent"]


def test_csv_attachments_are_cut_at_the_limit(
    org_a: Org, monkeypatch: pytest.MonkeyPatch, mailer: MemoryMailer
) -> None:
    monkeypatch.setattr(messages, "CSV_LIMIT_BYTES", 60)
    api = signed_in(org_a)
    item = create(api, name="Daily revenue", type="report", chart_id=chart_source(api), condition={})
    runner.run_task(payload(org_a, item["id"]))
    [mail] = mailer.outbox
    assert "The attachment was cut at 10 MB: it has 1 of 6 rows." in mail.text


def test_slack_and_whatsapp_runs_post_the_summary(org_a: Org) -> None:
    api = signed_in(org_a)
    chart_id = chart_source(api)
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        ws.put_setting(db, org_a.id, org_a.admin.id, "slack.bot_token", "xoxb-test-token")
        ws.put_setting(db, org_a.id, org_a.admin.id, "whatsapp.phone_number_id", "1234567890")
        ws.put_setting(db, org_a.id, org_a.admin.id, "whatsapp.access_token", "EAAG-test")
        ws.put_setting(db, org_a.id, org_a.admin.id, "whatsapp.template_name", "daily_alert")
        db.commit()
    slack = create(api, chart_id=chart_id, channel="slack", format="none", recipients=["#sales", "U0123456"])
    whatsapp = create(api, chart_id=chart_id, channel="whatsapp", format="none", recipients=["+1 415 555 0134"])
    with respx.mock(assert_all_called=True) as mock:
        posted = mock.post("https://slack.com/api/chat.postMessage").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        meta = mock.post("https://graph.facebook.com/v21.0/1234567890/messages").mock(
            return_value=httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})
        )
        runner.run_task(payload(org_a, slack["id"]))
        runner.run_task(payload(org_a, whatsapp["id"]))
    assert [json.loads(c.request.content)["channel"] for c in posted.calls] == ["#sales", "U0123456"]
    first = posted.calls[0].request
    assert first.headers["Authorization"] == "Bearer xoxb-test-token"
    assert json.loads(first.content)["text"].startswith("Alert: Region revenue below $250k\nIt fired: revenue < 250000")
    sent = json.loads(meta.calls[0].request.content)
    assert sent["to"] == "14155550134" and sent["type"] == "template"
    assert sent["template"]["name"] == "daily_alert"
    assert "\n" not in sent["template"]["components"][0]["parameters"][0]["text"]
    assert [d.status for d in deliveries(slack["id"])] == ["sent"]
    assert [(d.status, d.recipients) for d in deliveries(whatsapp["id"])] == [("sent", ["+14155550134"])]


def test_cleanup_drops_deliveries_older_than_90_days(org_a: Org) -> None:
    api = signed_in(org_a)
    item = create(api, chart_id=chart_source(api))
    now = clock.now()
    with platform_session() as db:
        for age in (91, 10):
            db.add(
                AlertDelivery(
                    organization_id=org_a.id,
                    alert_id=item["id"],
                    trigger="schedule",
                    status="sent",
                    channel="email",
                    started_at=now - timedelta(days=age),
                )
            )
        db.commit()
    assert runner.cleanup() == 1
    assert len(deliveries(item["id"])) == 1
