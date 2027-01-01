"""Trial, grace and the lock with the clock moved (plan 12 sections 4.6, 4.7 and 7.4), and `plans.advance`.

Day 14 of the trial: grace, with `grace_ends_at` 7 days on. Day 21: locked. A locked workspace answers only the
allow-list, its public links show the unavailable page, its schedules skip; assigning a plan opens it again at once,
with everything still there.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select

from app.alerts import runner
from app.config import get_settings
from app.core import clock
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.models import (
    Alert,
    AlertDelivery,
    Chart,
    Connection,
    Dashboard,
    Dataset,
    Organization,
    OrganizationSubscription,
    ShareLink,
    SubscriptionEvent,
)
from app.plans import advance, operator
from tests.conftest import Api, Org, data, error, make_org, signed_in
from tests.mcp_support import enable_connectors, make_key
from tests.test_alerts_api import create as create_alert
from tests.test_alerts_runner import payload, set_row
from tests.test_mcp_server import mcp
from tests.test_sharing import create as create_link
from tests.test_sharing import page, published_board, token_of

DAY = timedelta(days=1)


def at(value: str) -> datetime:
    """A timestamp of a reply ("...Z") as a datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    monkeypatch.setattr(runner, "dispatch", lambda payload, countdown=0: found.append(payload))
    return found


def events(org: Org) -> list[str]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(SubscriptionEvent.kind)
                .where(SubscriptionEvent.organization_id == org.id)
                .order_by(SubscriptionEvent.id)
                .execution_options(skip_org_scope=True)
            )
        )


def stored_status(org: Org) -> str:
    with platform_session() as db:
        sub = db.scalar(
            select(OrganizationSubscription)
            .where(OrganizationSubscription.organization_id == org.id)
            .execution_options(skip_org_scope=True)
        )
        assert sub is not None
        return sub.status


def counts(org: Org) -> dict[str, int]:
    with platform_session() as db:
        return {
            model.__tablename__: int(
                db.scalar(select(func.count()).select_from(model).where(model.organization_id == org.id)) or 0
            )
            for model in (Connection, Dataset, Chart, Dashboard, ShareLink, Alert)
        }


def change(org: Org, what: str, *args: Any, **kwargs: Any) -> None:
    """One operator change, committed (the CLI and the staff endpoints call the same functions)."""
    with platform_session() as db:
        organization = db.get(Organization, org.id)
        assert organization is not None
        getattr(operator, what)(db, organization, *args, **kwargs)
        db.commit()


def locked(response: Any) -> None:
    assert response.status_code == 403, response.text
    body = error(response)
    assert body["code"] == "workspace_locked" and body["details"]["locked_at"], body
    assert body["message"] == "This workspace stays locked until a plan is chosen."


def test_trial_grace_lock_and_a_plan_that_opens_it_again(queued: list[dict[str, Any]]) -> None:
    clock.freeze(clock.now())
    org = make_org("Trial Co", "owner@trial.example", "helper@trial.example")
    api = signed_in(org)
    board_id = published_board(api)
    link = create_link(api, board_id)
    alert = create_alert(api, chart_id=data(api.get("/charts"))[0]["id"])
    visitor = Api("app.localhost")
    before = counts(org)
    trial_ends = data(api.get("/workspace/plan"))["trial_ends_at"]

    # Day 14: grace, 7 days long; everything still works.
    clock.advance(14 * DAY + timedelta(seconds=1))
    api = signed_in(org)  # a new sign-in after the days went by
    plan = data(api.get("/workspace/plan"))
    assert plan["status"] == "grace" and plan["trial_ends_at"] == trial_ends
    assert clock.now() + 7 * DAY - timedelta(seconds=1) <= at(plan["grace_ends_at"]) <= clock.now() + 7 * DAY
    assert api.get("/dashboards").status_code == 200
    assert advance.advance()["changed"] == 1
    assert stored_status(org) == "grace" and events(org)[-1] == "grace_started"

    # Day 21: locked. Signing in still works (the allow-list).
    clock.advance(7 * DAY)
    api = signed_in(org)
    locked(api.get("/dashboards"))
    locked(api.post("/dashboards", json={"name": "New"}))
    assert data(api.get("/workspace/plan"))["locked"] is True  # the allow-list
    assert api.get("/workspace/preferences").status_code == 200
    assert data(api.get("/auth/workspace"))["slug"] == org.slug
    assert data(api.post("/auth/refresh"))["csrf_token"]
    shown = page(visitor, token_of(link))
    assert shown.status_code == 404 and error(shown)["code"] == "link_not_found"
    advance.advance()
    assert stored_status(org) == "locked" and events(org)[-1] == "locked"

    # Schedules keep their time but run nothing.
    set_row(alert["id"], next_run_at=clock.now() - timedelta(minutes=1))
    assert runner.schedule_tick() == 0 and queued == []
    runner.run_task(payload(org, alert["id"]))
    with platform_session() as db:
        skipped = [(d.status, d.skip_reason) for d in
                   db.scalars(select(AlertDelivery).execution_options(skip_org_scope=True))]  # fmt: skip
    assert skipped == [("skipped", "paused")]

    # A plan, assigned by us, opens it at once; nothing was deleted.
    change(org, "assign", "team", billing_period="monthly", members_included=5)
    assert api.get("/dashboards").status_code == 200
    assert page(visitor, token_of(link)).status_code == 200
    assert events(org)[-2:] == ["plan_assigned", "unlocked"]
    assert counts(org) == before
    plan = data(api.get("/workspace/plan"))
    assert (plan["plan"]["key"], plan["status"], plan["grace_ends_at"], plan["locked_at"]) == ("team", "active",
                                                                                                None, None)  # fmt: skip


def test_suspended_beats_locked() -> None:
    clock.freeze(clock.now())
    org = make_org("Trial Co", "owner@trial.example", "helper@trial.example")
    clock.advance(22 * DAY)
    api = signed_in(org)
    locked(api.get("/dashboards"))
    with platform_session() as db:
        organization = db.get(Organization, org.id)
        assert organization is not None
        organization.is_suspended = True
        db.commit()
    response = api.get("/dashboards")
    assert response.status_code == 403 and error(response)["code"] == "workspace_suspended"


def test_mcp_refuses_a_locked_workspace() -> None:
    clock.freeze(clock.now())
    org = make_org("Trial Co", "owner@trial.example", "helper@trial.example")
    enable_connectors(org)
    _, key = make_key(org, days=60)
    assert mcp(org, key, "tools/list").status_code == 200
    clock.advance(22 * DAY)
    refused = mcp(org, key, "tools/list")
    assert refused.status_code == 403 and refused.json()["error"] == "workspace_locked"


def test_extend_trial_and_cancel_now() -> None:
    clock.freeze(clock.now())
    org = make_org("Trial Co", "owner@trial.example", "helper@trial.example")
    clock.advance(22 * DAY)
    api = signed_in(org)
    locked(api.get("/dashboards"))
    change(org, "extend_trial", 7)
    plan = data(api.get("/workspace/plan"))
    assert plan["status"] == "trialing" and at(plan["trial_ends_at"]) == clock.now() + 7 * DAY
    assert events(org)[-2:] == ["trial_extended", "unlocked"]
    change(org, "cancel", at="now")
    assert data(api.get("/workspace/plan"))["status"] == "grace"


def test_scheduled_change_cancel_and_renewal_in_development() -> None:
    clock.freeze(clock.now())
    org = make_org("Paid Co", "owner@paid.example", "helper@paid.example")
    api = signed_in(org)
    change(org, "assign", "team", billing_period="monthly", members_included=5)
    period_end = at(data(api.get("/workspace/plan"))["current_period_end"])

    # A move to Enterprise at the end of the period waits for it.
    change(org, "assign", "enterprise", billing_period="yearly", starts="period_end")
    plan = data(api.get("/workspace/plan"))
    assert plan["plan"]["key"] == "team" and plan["pending_plan_name"] == "Enterprise"
    clock.freeze(period_end + timedelta(minutes=1))
    assert advance.advance()["applied"] == 1
    api = signed_in(org)
    plan = data(api.get("/workspace/plan"))
    assert (plan["plan"]["key"], plan["billing_period"], plan["pending_plan_name"]) == ("enterprise", "yearly", None)
    assert "plan_changed" in events(org)

    # Development renews a paid period by itself; a cancel at the period end stops that, then grace.
    end = at(plan["current_period_end"])
    clock.freeze(end + DAY)
    api = signed_in(org)
    assert data(api.get("/workspace/plan"))["status"] == "active"
    assert advance.advance()["renewed"] == 1 and events(org)[-1] == "period_renewed"
    change(org, "cancel")
    plan = data(api.get("/workspace/plan"))
    assert plan["cancel_scheduled"] is True and plan["status"] == "active"
    clock.freeze(at(plan["current_period_end"]) + timedelta(minutes=1))
    assert data(signed_in(org).get("/workspace/plan"))["status"] == "grace"


def test_reminder_emails_are_sent_once(mailer: MemoryMailer, monkeypatch: pytest.MonkeyPatch) -> None:
    clock.freeze(clock.now())
    org = make_org("Trial Co", "owner@trial.example", "helper@trial.example")
    advance.advance()
    clock.advance(11 * DAY + timedelta(hours=1))
    advance.advance()
    assert mailer.outbox == []  # off by default
    monkeypatch.setattr(get_settings(), "plan_reminder_emails", True)
    advance.advance()
    advance.advance()
    [ending] = mailer.outbox
    assert ending.to == "owner@trial.example" and ending.subject.startswith("The free trial of Trial Co ends on")
    assert "Nothing is deleted." in ending.text and "/pricing" in ending.text
    clock.advance(3 * DAY)
    advance.advance()
    advance.advance()
    assert [m.subject for m in mailer.outbox][1:] == ["The free trial of Trial Co has ended"]
    assert events(org).count("reminder_sent") == 2
