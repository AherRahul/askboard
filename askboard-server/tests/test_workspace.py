"""The signed-in person and the workspace: me, preferences, settings, stats, plan, members (plan 7.3 item 10)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import update

from app.core import clock
from app.data import currencies
from app.db import platform_session
from app.models import Announcement, PlatformStatus, User
from app.services import workspace as ws
from app.services.accounts import add_member
from tests.conftest import PASSWORD, Api, Org, data, error, make_org, signed_in

# --- Me -------------------------------------------------------------------------------------------


def test_me(org_a: Org) -> None:
    me = data(signed_in(org_a).get("/me"))
    # Phase 07: requires_email_verification follows the workspace's Security & access setting.
    assert set(me) == {"user", "profile", "organization", "roles", "permissions", "requires_email_verification"}
    assert me["requires_email_verification"] is False  # the fixture's addresses are verified
    assert me["profile"] == {"theme": "default"}
    assert me["organization"]["slug"] == org_a.slug


def test_update_me(org_a: Org) -> None:
    api = signed_in(org_a, "member")
    blank = api.patch("/me", json={"first_name": "  "})
    assert error(blank)["details"]["fields"] == {"first_name": "This field is required."}
    bad = api.patch("/me", json={"mobile_number": "12"})
    assert error(bad)["details"]["fields"] == {"mobile_number": "Enter a valid mobile number."}
    me = data(api.patch("/me", json={"first_name": " Vikram ", "mobile_number": "+44 20 7946 0958"}))
    assert me["user"]["first_name"] == "Vikram"
    assert me["user"]["last_name"] == "Bluebird"  # left out, so kept
    assert me["user"]["mobile_number"] == "+442079460958"
    cleared = data(api.patch("/me", json={"mobile_number": None}))
    assert cleared["user"]["mobile_number"] is None


def test_invitations_are_empty_for_now(org_a: Org) -> None:
    assert data(signed_in(org_a).get("/me/invitations")) == []


# --- Preferences ----------------------------------------------------------------------------------


def test_preferences_defaults_and_update(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert data(admin.get("/workspace/preferences")) == {
        "timezone": "UTC", "week_start": 0, "fiscal_start": 1, "currency": "USD", "locale": "en-US",
        "default_dataset_mode": "direct_query", "brand_logo_url": "",
    }  # fmt: skip
    updated = data(admin.put("/workspace/preferences", json={"timezone": "Asia/Kolkata", "currency": "INR"}))
    assert updated["timezone"] == "Asia/Kolkata" and updated["currency"] == "INR"
    assert updated["week_start"] == 0  # untouched fields come back too


def test_preferences_reject_values_not_in_the_lists(org_a: Org) -> None:
    admin = signed_in(org_a)
    response = admin.put(
        "/workspace/preferences",
        json={"timezone": "Mars/Base", "week_start": True, "fiscal_start": 13, "currency": "XXX", "locale": "zz"},
    )
    assert response.status_code == 400
    fields = error(response)["details"]["fields"]
    assert set(fields) == {"timezone", "week_start", "fiscal_start", "currency", "locale"}
    assert set(fields.values()) == {"Choose one of the listed values."}


def test_members_cannot_change_preferences(org_a: Org) -> None:
    member = signed_in(org_a, "member")
    assert data(member.get("/workspace/preferences"))["currency"] == "USD"
    response = member.put("/workspace/preferences", json={"currency": "INR"})
    assert response.status_code == 403 and error(response)["code"] == "forbidden"


def test_preference_options(org_a: Org) -> None:
    options = data(signed_in(org_a).get("/workspace/preferences/options"))
    assert len(options["currencies"]) == len(currencies.CURRENCY_TABLE)  # every active ISO 4217 currency
    assert options["currencies"][0] == {
        "code": "USD",
        "symbol": "$",
        "name": "US Dollar",
        "label": "USD ($ - US Dollar)",
        "minor_units": 2,
    }
    codes = [c["code"] for c in options["currencies"]]
    assert codes[:4] == ["USD", "EUR", "GBP", "INR"] and codes[40:] == sorted(codes[40:])  # common first, then A-Z
    assert next(c for c in options["currencies"] if c["code"] == "JPY")["minor_units"] == 0
    assert "Asia/Kolkata" in options["timezones"] and "UTC" in options["timezones"]
    assert options["week_days"][0] == {"value": 0, "label": "Monday"}
    assert options["fiscal_months"][0] == {"value": 1, "label": "January"}
    assert len(options["locales"]) == 24


# --- Settings ---------------------------------------------------------------------------------------


def by_key(rows: list[dict]) -> dict[str, dict]:
    return {row["key"]: row for row in rows}


def test_settings(org_a: Org) -> None:
    admin = signed_in(org_a)
    fresh = by_key(data(admin.get("/workspace/settings")))
    # Every registered setting is listed with its default until someone saves it (phase 07).
    assert fresh["query_timeout_seconds"] == {
        "key": "query_timeout_seconds",
        "value": "30",
        "is_secret": False,
        "is_set": False,
        "is_default": True,
    }
    assert all(row["is_default"] and not row["is_set"] for row in fresh.values())
    unknown = admin.put("/workspace/settings", json=[{"key": "made_up", "value": "1"}])
    assert error(unknown)["code"] == "unknown_setting"
    saved = by_key(data(admin.put("/workspace/settings", json=[{"key": "chat_setup_done", "value": "true"}])))
    assert saved["chat_setup_done"] == {
        "key": "chat_setup_done",
        "value": "true",
        "is_secret": False,
        "is_set": True,
        "is_default": False,
    }
    member = signed_in(org_a, "member")
    assert member.put("/workspace/settings", json=[{"key": "chat_setup_done", "value": "false"}]).status_code == 403


def test_secret_settings_never_leave_the_server(org_a: Org) -> None:
    ws.register_setting(ws.SettingSpec("test_secret", is_secret=True))
    try:
        admin = signed_in(org_a)
        saved = by_key(data(admin.put("/workspace/settings", json=[{"key": "test_secret", "value": "hunter2"}])))
        assert saved["test_secret"] == {
            "key": "test_secret",
            "value": None,
            "is_secret": True,
            "is_set": True,
            "is_default": False,
        }
        assert "hunter2" not in admin.get("/workspace/settings").text
        with platform_session() as db:
            assert ws.read_secret_setting(db, org_a.id, "test_secret") == "hunter2"
            # Rotating keys is a no-op while every row is on the current key.
            assert ws.rotate_setting_keys(db) == 0
    finally:
        ws.SETTINGS.pop("test_secret", None)


# --- Stats, plan, announcements -------------------------------------------------------------------


def test_stats_on_a_new_workspace(org_a: Org) -> None:
    stats = data(signed_in(org_a).get("/workspace/stats"))
    assert stats == {
        "stats": {
            "dashboards": 0,
            "charts": 0,
            "datasets": 0,
            "members": 2,
            "roles": 2,
            "databases": 0,
            "saved_queries": 0,
        },
        "activity": [],
        "success_rate": 100,
        "average_response_time_ms": 0,
    }


def test_stats_are_cached_for_a_minute(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/workspace/stats"))["stats"]["members"] == 2
    with platform_session() as db:
        from app.models import Organization

        organization = db.get(Organization, org_a.id)
        assert organization is not None
        newcomer = User(email="new@bluebird.example", first_name="New", last_name="Person", password_hash="x")
        db.add(newcomer)
        db.flush()
        add_member(db, organization, newcomer, "member")
        db.commit()
    assert data(api.get("/workspace/stats"))["stats"]["members"] == 2
    ws.forget_stats(org_a.id)
    assert data(api.get("/workspace/stats"))["stats"]["members"] == 3


def test_success_rate_rounds_to_one_decimal(org_a: Org) -> None:
    from app.schemas import ActivityDay

    real = ws._activity_source  # query history's source; put it back so later tests still see real activity
    ws.register_activity(lambda db, org: [ActivityDay(date="2026-12-01", count=3, success=2, failed=1)])
    try:
        assert data(signed_in(org_a).get("/workspace/stats"))["success_rate"] == 66.7
    finally:
        ws._activity_source = real


def test_plan_card_during_and_after_the_trial(root: Api) -> None:
    clock.freeze(clock.now())
    org = make_org("Trial Co", "owner@trial.example", "helper@trial.example")
    plan = data(signed_in(org).get("/workspace/plan"))
    assert plan["plan"] == {"key": "free_tier", "name": "Free tier"}
    assert plan["status"] == "trialing" and plan["trialing"] is True
    assert [limit["key"] for limit in plan["limits"]][:2] == ["members", "roles"]
    assert plan["limits"][0]["used"] == 2
    clock.advance(timedelta(days=14, seconds=1))
    grace = data(signed_in(org).get("/workspace/plan"))
    assert grace["status"] == "grace" and grace["trialing"] is False and grace["grace_ends_at"]
    clock.advance(timedelta(days=7))
    locked = data(signed_in(org).get("/workspace/plan"))  # the plan stays readable once locked (4.7)
    assert locked["status"] == "locked" and locked["locked_at"]


def test_announcements_show_ours_and_everyones_only(org_a: Org, org_b: Org) -> None:
    now = clock.now()
    with platform_session() as db:
        db.add_all(
            [
                Announcement(organization_id=None, message="For everyone", starts_at=now - timedelta(hours=1)),
                Announcement(organization_id=org_a.id, message="For Bluebird", starts_at=now - timedelta(hours=2)),
                Announcement(organization_id=org_b.id, message="For Kestrel", starts_at=now - timedelta(hours=1)),
                Announcement(organization_id=None, message="Later", starts_at=now + timedelta(hours=1)),
                Announcement(
                    organization_id=None,
                    message="Over",
                    starts_at=now - timedelta(days=2),
                    ends_at=now - timedelta(days=1),
                ),
            ]
        )
        db.commit()
    messages = [a["message"] for a in data(signed_in(org_a).get("/workspace/announcements"))]
    assert messages == ["For everyone", "For Bluebird"]


def test_maintenance_banner(root: Api) -> None:
    assert data(root.get("/public/status")) == {"maintenance": {"enabled": False, "message": None, "until": None}}
    with platform_session() as db:
        db.execute(update(PlatformStatus).values(maintenance_enabled=True, maintenance_message="Upgrading tonight"))
        db.commit()
    assert data(root.get("/public/status"))["maintenance"] == {
        "enabled": True, "message": "Upgrading tonight", "until": None,
    }  # fmt: skip


# --- Members ------------------------------------------------------------------------------------


def test_members_list(org_a: Org) -> None:
    admin = signed_in(org_a)
    response = admin.get("/members", params={"sort": "email"})
    body = response.json()
    assert body["meta"] == {"page": 1, "page_size": 20, "total": 2}
    assert [m["email"] for m in body["data"]] == [org_a.admin.email, org_a.member.email]
    assert {m["email"]: [r["name"] for r in m["roles"]] for m in body["data"]} == {
        org_a.admin.email: ["admin"], org_a.member.email: ["member"],
    }  # fmt: skip
    assert "password_hash" not in response.text

    searched = admin.get("/members", params={"q": "vikram"}).json()
    assert [m["email"] for m in searched["data"]] == [org_a.member.email]
    paged = admin.get("/members", params={"page": 2, "page_size": 1, "sort": "-email"}).json()
    assert [m["email"] for m in paged["data"]] == [org_a.admin.email]
    assert paged["meta"] == {"page": 2, "page_size": 1, "total": 2}


def test_members_list_checks(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert error(admin.get("/members", params={"sort": "age"}))["details"]["fields"]["sort"].startswith(
        "Sort by one of"
    )
    too_big = admin.get("/members", params={"page_size": 101})
    assert too_big.status_code == 400 and "page_size" in error(too_big)["details"]["fields"]
    member = signed_in(org_a, "member")
    assert member.get("/members").status_code == 403


# --- Chat stubs the shell calls -------------------------------------------------------------------


def test_chat_stubs(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/chat/unread-summary")) == {"conversations": [], "badge": 0, "mentions": 0}
    notifications = api.get("/chat/notifications").json()
    assert notifications["data"] == [] and notifications["meta"] == {"unread": 0, "next_before": None}


def test_workspace_endpoints_need_a_workspace_address(root: Api, org_a: Org) -> None:
    data(root.login(org_a.admin.email, PASSWORD))
    response = root.get("/workspace/preferences")
    assert response.status_code == 404 and error(response)["code"] == "workspace_not_found"
    assert root.get("/me").status_code == 200  # the person themselves is fine on the root address
