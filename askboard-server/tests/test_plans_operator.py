"""Our side of plans (plan 12 sections 4.9 to 4.11, 4.14, 6.5 to 6.7 and 7.4): the trial a sign-up starts, the
staff endpoints, the `plans` command line, address changes, the public plan list and the newsletter.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update

from app.core import clock
from app.core.mail import Mail, MemoryMailer
from app.db import platform_session
from app.models import AuditEntry, NewsletterSubscriber, Organization, OrganizationSubscription, User, UserSession
from app.plans import cli as plans_cli
from tests.conftest import Api, Org, browser, data, error, signed_in
from tests.test_signup import sign_up

# --- The trial a sign-up starts (4.11) -----------------------------------------------------------------------------


def test_sign_up_starts_a_14_day_trial(root: Api) -> None:
    clock.freeze(datetime(2026, 12, 1, 9, 0, tzinfo=UTC))
    assert sign_up(root).status_code == 201
    with platform_session() as db:
        organization = db.scalar(select(Organization).where(Organization.slug == "acme-marketing-2"))
        assert organization is not None
        sub = db.scalar(select(OrganizationSubscription).where(OrganizationSubscription.organization_id ==
                                                               organization.id))  # fmt: skip
        assert sub is not None
        assert (sub.plan_key, sub.status, sub.billing_period) == ("free_tier", "trialing", None)
        assert sub.trial_started_at == datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
        assert sub.trial_ends_at == datetime(2026, 12, 15, 9, 0, tzinfo=UTC)


# --- Staff endpoints (6.7) -------------------------------------------------------------------------------------------


def staff(org: Org) -> Api:
    """That workspace's admin, made platform staff, signed in on the root app host."""
    with platform_session() as db:
        db.execute(update(User).where(User.id == org.admin.id).values(is_platform_staff=True))
        db.commit()
    api = Api("app.localhost")
    assert api.login(org.admin.email).status_code == 200
    return api


def test_staff_endpoints_are_hidden_from_everyone_else(org_a: Org, org_b: Org, root: Api) -> None:
    path = f"/platform/organizations/{org_a.id}/subscription"
    assert root.get(path).status_code == 404  # not signed in
    member = Api("app.localhost")
    assert member.login(org_a.admin.email).status_code == 200
    assert member.get(path).status_code == 404  # signed in, not staff
    assert member.get("/platform/organizations").status_code == 404
    on_workspace = signed_in(org_b)
    staff(org_b)
    assert on_workspace.get(path).status_code == 404  # staff, but on a workspace host
    assert error(on_workspace.get(path))["code"] == "not_found"


def test_staff_change_plans_limits_features_and_support(org_a: Org, org_b: Org) -> None:
    api = staff(org_b)
    found = data(api.get("/platform/organizations", params={"q": "blue"}))
    assert [(o["id"], o["slug"], o["status"]) for o in found] == [(org_a.id, org_a.slug, "trialing")]
    base = f"/platform/organizations/{org_a.id}"
    detail = data(api.get(f"{base}/subscription"))
    assert detail["plan_key"] == "free_tier" and detail["events"][0]["kind"] == "trial_started"
    assert api.get("/platform/organizations/999999/subscription").status_code == 404

    body = {"plan_key": "team", "billing_period": "yearly", "members_included": 5, "extra_members": 2}
    assigned = data(api.post(f"{base}/subscription/assign", json=body))
    assert (assigned["plan_key"], assigned["status"], assigned["billing_period"]) == ("team", "active", "yearly")
    assert next(x for x in assigned["limits"] if x["key"] == "members")["max"] == 7  # 5 included and 2 more
    unknown = api.post(f"{base}/subscription/assign", json={"plan_key": "gold"})
    assert unknown.status_code == 400 and error(unknown)["code"] == "unknown_plan"
    assert error(unknown)["details"]["fields"]["plan_key"].startswith("Pick a plan")

    capped = data(api.put(f"{base}/limits/dashboards", json={"max": 3}))
    dashboards = next(x for x in capped["limits"] if x["key"] == "dashboards")
    assert dashboards == {"key": "dashboards", "name": "Boards", "kind": "count", "max": 3, "override": True}
    cleared = data(api.delete(f"{base}/limits/dashboards"))
    dashboards = next(x for x in cleared["limits"] if x["key"] == "dashboards")
    assert (dashboards["max"], dashboards["override"]) == (100, False)  # the Team plan's own
    assert api.put(f"{base}/limits/rockets", json={"max": 3}).status_code == 404
    off = data(api.put(f"{base}/features/service.public_links", json={"enabled": False}))
    assert next(f for f in off["features"] if f["key"] == "service.public_links")["enabled"] is False
    support = data(api.put(f"{base}/support", json={"email": "Help@Bluebird.example", "url": "https://help.example"}))
    assert (support["support_email"], support["support_url"]) == ("help@bluebird.example", "https://help.example")
    plan = data(signed_in(org_a).get("/workspace/plan"))
    assert plan["support"] == {"email": "help@bluebird.example", "url": "https://help.example"}

    renewed = data(api.post(f"{base}/subscription/renew"))
    assert renewed["current_period_end"] > assigned["current_period_end"]
    cancelled = data(api.post(f"{base}/subscription/cancel", json={"at": "period_end"}))
    assert cancelled["cancel_scheduled"] is True
    trial = api.post(f"{base}/subscription/extend-trial", json={"days": 7})
    assert trial.status_code == 409 and error(trial)["code"] == "not_on_trial"

    # Every change is in the workspace's own audit log, by "Askboard support".
    with platform_session() as db:
        entries = list(db.scalars(select(AuditEntry).where(AuditEntry.organization_id == org_a.id,
                                                           AuditEntry.entity_type == "plan")))  # fmt: skip
    assert {e.after["event"] for e in entries if e.after} == {
        "plan.assigned", "plan.limit_changed", "plan.feature_changed", "plan.support_changed", "plan.renewed",
        "plan.cancelled"}  # fmt: skip
    assert {(e.actor_name, e.actor_type, e.actor_user_id) for e in entries} == {
        ("Askboard support", "system", None)}  # fmt: skip


def test_moving_an_address(org_a: Org, org_b: Org, root: Api) -> None:
    api = staff(org_b)
    signed_in(org_a)
    base = f"/platform/organizations/{org_a.id}/address"
    taken = api.post(base, json={"slug": org_b.slug})
    assert taken.status_code == 409 and error(taken)["code"] == "slug_taken"
    reserved = api.post(base, json={"slug": "admin"})
    assert reserved.status_code == 400 and error(reserved)["code"] == "slug_reserved"
    assert error(api.post(base, json={"slug": "-bad-"}))["code"] == "validation_error"

    moved = data(api.post(base, json={"slug": "bluebird-global"}))
    assert moved["organization"]["slug"] == "bluebird-global"
    assert moved["events"][0]["kind"] == "address_changed"
    with platform_session() as db:  # every session of the workspace ended
        reasons = set(db.scalars(select(UserSession.revoke_reason).where(UserSession.organization_id == org_a.id)))
    assert reasons == {"address_changed"}

    # The old address points to the new one; nothing else answers there.
    expected = {"name": org_a.name, "slug": "bluebird-global", "url": "http://bluebird-global.localhost:5173"}
    assert data(browser(org_a).get("/auth/workspace")) == {**expected, "moved": True}
    assert data(root.get("/auth/workspace", params={"slug": org_a.slug})) == {**expected, "moved": True}
    assert browser(org_a).login(org_a.admin.email).status_code == 401
    fresh = Api("bluebird-global.localhost")
    assert fresh.login(org_a.admin.email).status_code == 200
    assert data(fresh.get("/auth/workspace")) == {**expected, "moved": False}
    assert fresh.get("/dashboards").status_code == 200

    # The old address is never given to another workspace, and no other workspace can move to it.
    assert data(root.get("/workspaces/address", params={"name": org_a.name}))["available"] is False
    again = sign_up(root, organization__name=org_a.name)
    assert again.status_code == 409 and error(again)["code"] == "slug_taken"
    other = api.post(f"/platform/organizations/{org_b.id}/address", json={"slug": org_a.slug})
    assert other.status_code == 409 and error(other)["code"] == "slug_taken"
    with platform_session() as db:
        entry = db.scalar(select(AuditEntry).where(AuditEntry.organization_id == org_a.id,
                                                   AuditEntry.action == "change_address"))  # fmt: skip
        assert entry is not None and entry.before == {"slug": org_a.slug}
        assert entry.after is not None and entry.after["event"] == "workspace.address_changed"


# --- The command line (4.9) ------------------------------------------------------------------------------------------


def cli(*args: str) -> None:
    plans_cli.main(list(args))


def test_the_plans_command_line(org_a: Org, capsys: pytest.CaptureFixture[str]) -> None:
    cli("show", org_a.slug)
    shown = capsys.readouterr().out
    assert "  plan      free_tier, trialing\n" in shown and re.search(r"members +2 / no limit\n", shown)
    cli("assign", org_a.slug, "--plan", "team", "--members", "5", "--extra", "1")
    assert capsys.readouterr().out.startswith(f"{org_a.slug}: now on team, until ")
    cli("set-limit", org_a.slug, "charts", "10")
    cli("set-feature", org_a.slug, "service.embedding", "off")
    cli("support", org_a.slug, "--email", "plans@bluebird.example")
    assert capsys.readouterr().out.splitlines() == [
        f"{org_a.slug}: charts = 10",
        f"{org_a.slug}: service.embedding off",
        f"{org_a.slug}: support contact saved",
    ]
    cli("show", org_a.slug)
    shown = capsys.readouterr().out
    assert "  plan      team, active\n" in shown and "  members   5 included + 1 extra\n" in shown
    assert re.search(r"charts +0 / 10 \(override\)\n", shown) and re.search(r"members +2 / 6\n", shown)
    assert "  features  off: service.embedding\n" in shown and "  support   plans@bluebird.example\n" in shown
    cli("cancel", org_a.slug)
    cli("clear-limit", org_a.slug, "charts")
    assert capsys.readouterr().out.splitlines() == [
        f"{org_a.slug}: cancelled (period_end)",
        f"{org_a.slug}: charts back to the plan's",
    ]

    with pytest.raises(SystemExit) as refused:
        cli("extend-trial", org_a.slug, "--days", "7")
    assert str(refused.value) == "This workspace isn't on the free trial."
    with pytest.raises(SystemExit) as missing:
        cli("show", "nowhere")
    assert str(missing.value) == "No workspace with the address 'nowhere'."
    with pytest.raises(SystemExit) as bad:
        cli("set-limit", org_a.slug, "charts", "lots")
    assert str(bad.value) == "The limit must be a whole number, 0 or more, or none for no limit."

    cli("move-address", org_a.slug, "bluebird-two")
    assert capsys.readouterr().out.strip() == f"{org_a.slug}: moved to http://bluebird-two.localhost:5173"
    with platform_session() as db:
        sub = db.scalar(select(OrganizationSubscription).where(OrganizationSubscription.organization_id == org_a.id))
        assert sub is not None and (sub.plan_key, sub.cancel_scheduled) == ("team", True)
        actors = set(db.scalars(select(AuditEntry.actor_name).where(AuditEntry.organization_id == org_a.id,
                                                                    AuditEntry.actor_type == "system")))  # fmt: skip
    assert actors == {"Askboard support"}


# --- GET /public/plans (6.5) -----------------------------------------------------------------------------------------


def test_public_plans(root: Api) -> None:
    response = root.get("/public/plans")
    assert response.headers["cache-control"] == "public, max-age=300"
    plans = data(response)["plans"]
    assert [p["key"] for p in plans] == ["free_tier", "team", "enterprise"]
    trial, team = plans[0], plans[1]
    assert (trial["name"], trial["is_trial"], trial["trial_days"], trial["grace_days"]) == ("Free tier", True, 14, 7)
    assert trial["limits"][0] == {"key": "members", "name": "Members", "max": None, "kind": "count", "unit": None,
                                  "group": None}  # fmt: skip
    assert trial["features"][0] == {"key": "integration.smtp", "label": "Own email server (SMTP)",
                                    "group": "Integrations", "enabled": True}  # fmt: skip
    assert (team["name"], team["is_trial"], team["limits"], team["features"]) == ("Team plan", False, [], [])
    assert data(Api("localhost").get("/public/plans")) == data(response)  # the same from the website host (cached)


# --- Newsletter (4.14, 6.6) ------------------------------------------------------------------------------------------


def token_of(mail: Mail, page: str) -> str:
    found = re.search(rf"/newsletter/{page}#token=([A-Za-z0-9_-]+)", mail.text)
    assert found is not None, mail.text
    return found.group(1)


def signup(api: Api, email: str) -> httpx.Response:
    return api.post("/public/newsletter", json={"email": email, "source": "resources"})


def subscriber(email: str) -> NewsletterSubscriber:
    with platform_session() as db:
        row = db.scalar(select(NewsletterSubscriber).where(NewsletterSubscriber.email == email))
        assert row is not None
        return row


def post(api: Api, path: str, token: str) -> Any:
    return api.post(f"/public/newsletter/{path}", json={"token": token})


def test_newsletter_double_opt_in(root: Api, mailer: MemoryMailer) -> None:
    clock.freeze(clock.now())
    response = signup(root, "Reader@Example.com")
    assert response.status_code == 202 and data(response) == {"status": "pending"}
    [mail] = mailer.outbox
    assert mail.to == "reader@example.com" and mail.subject == "Confirm your Askboard updates"
    assert "http://localhost:5173/newsletter/confirm#token=" in mail.text and "Unsubscribe" in mail.html
    assert not {"\u2014", "\u2013"} & set(mail.text + mail.html)
    row = subscriber("reader@example.com")
    assert (row.status, row.source) == ("pending", "resources")
    assert row.ip_hash and len(row.unsubscribe_token_hash) == 64

    # A second sign-up within 10 minutes sends nothing more; the reply is the same.
    assert data(signup(root, "reader@example.com")) == {"status": "pending"}
    assert len(mailer.outbox) == 1

    confirm = token_of(mail, "confirm")
    assert data(post(root, "confirm", confirm)) == {"status": "confirmed"}
    assert data(post(root, "confirm", confirm)) == {"status": "confirmed"}  # a second click is fine
    assert subscriber("reader@example.com").status == "confirmed"
    clock.advance(timedelta(minutes=11))
    assert data(signup(root, "reader@example.com")) == {"status": "pending"}  # on the list: same reply, no mail
    assert len(mailer.outbox) == 1

    bad = post(root, "confirm", "nope")
    assert bad.status_code == 400 and error(bad)["code"] == "invalid_token"
    unsubscribe = token_of(mail, "unsubscribe")
    assert data(post(root, "unsubscribe", unsubscribe)) == {"status": "unsubscribed"}
    assert data(post(root, "unsubscribe", unsubscribe)) == {"status": "unsubscribed"}
    assert subscriber("reader@example.com").status == "unsubscribed"
    assert error(post(root, "unsubscribe", "nope"))["code"] == "invalid_token"
    assert error(post(root, "confirm", confirm))["code"] == "invalid_token"  # confirming again needs a new sign-up

    # Signing up again sends a new confirm link; the old unsubscribe link still works.
    assert signup(root, "reader@example.com").status_code == 202
    assert len(mailer.outbox) == 2 and token_of(mailer.outbox[1], "unsubscribe") == unsubscribe
    assert data(post(root, "confirm", token_of(mailer.outbox[1], "confirm"))) == {"status": "confirmed"}


def test_newsletter_checks_and_rate_limits(root: Api, mailer: MemoryMailer) -> None:
    bad = signup(root, "not-an-email")
    assert bad.status_code == 400 and error(bad)["code"] == "validation_error"
    assert error(bad)["details"] == {"fields": {"email": "Enter a valid email address."}}
    for index in range(4):  # 5 sign-ups per IP address per hour, the bad one included
        assert signup(root, f"reader{index}@example.com").status_code == 202
    too_many = signup(root, "reader9@example.com")
    assert too_many.status_code == 429 and error(too_many)["code"] == "rate_limited"
    assert len(mailer.outbox) == 4


def test_newsletter_confirm_links_last_a_week(root: Api, mailer: MemoryMailer) -> None:
    clock.freeze(clock.now())
    signup(root, "late@example.com")
    clock.advance(timedelta(days=8))
    late = post(root, "confirm", token_of(mailer.outbox[0], "confirm"))
    assert late.status_code == 400 and error(late)["code"] == "invalid_token"
    assert subscriber("late@example.com").status == "pending"
