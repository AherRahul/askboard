"""Dashboard usage (plan 13 part D: 3.16, 4.13, 5.10, 6.13).

Counting: the dashboard and the page shown, once per person (or public visitor) per 30 minutes, per day in the
workspace's timezone; public visitors are never named. Reading: per dashboard, across the workspace (with the
"Not opened in 90 days" list only after 90 days of counting) and per public link. Rows older than 400 days go.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select, update

from app.core import clock
from app.core.redis import get_redis
from app.dashboards import usage
from app.db import platform_session
from app.models import DashboardUsageDaily, ShareLink, ShareLinkOpensDaily, WorkspacePreferences
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_dashboards import new_dashboard, saved
from tests.test_sharing import create, token_of

TABS = [{"key": "t1", "name": "Regions"}, {"key": "t2", "name": "Products"}]


def board_with_tabs(api: Api, name: str = "Sales overview") -> int:
    """A published dashboard with the first tab and two more ("t1", "t2")."""
    board = new_dashboard(api, name=name)
    document = saved(api, board["id"], board["version"], name=name, tabs=TABS)
    assert api.patch(
        f"/dashboards/{board['id']}", json={"version": document["dashboard"]["version"], "publish": True}
    ).is_success
    return int(board["id"])


def viewed(api: Api, board_id: int, tab_key: str | None) -> bool:
    reply = api.post(f"/dashboards/{board_id}/views", json={"tab_key": tab_key})
    assert reply.status_code == 200, reply.text
    return bool(data(reply)["counted"])


def usage_of(api: Api, board_id: int, days: int = 30) -> dict[str, Any]:
    return dict(data(api.get(f"/dashboards/{board_id}/usage", params={"days": days})))


def forget_recent_opens() -> None:
    """Half an hour passes for the de-duplication keys (they live in Redis, not on the app clock)."""
    redis = get_redis()
    for key in redis.scan_iter("dv:*"):
        redis.delete(key)


def add_row(org: Org, board_id: int, day: date, opens: int = 1, user_id: int | None = None) -> None:
    with platform_session() as db:
        db.add(
            DashboardUsageDaily(
                organization_id=org.id, dashboard_id=board_id, day=day, tab_key=None, user_id=user_id, opens=opens
            )
        )
        db.commit()


def test_members_count_once_per_half_hour_per_page(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = board_with_tabs(admin)
    grant(org_a, org_a.member.id, "dashboards.read", role_name="Reader")
    reader = signed_in(org_a, "member")

    # The first tab: the dashboard and the tab count; the same again within 30 minutes doesn't.
    assert [viewed(reader, board_id, ""), viewed(reader, board_id, "")] == [True, False]
    # Another tab counts the tab only (the dashboard was already counted).
    assert [viewed(reader, board_id, "t1"), viewed(reader, board_id, "t1")] == [True, False]
    # A cover page sends no tab: the admin's open counts the dashboard alone.
    assert viewed(admin, board_id, None) is True
    forget_recent_opens()
    assert viewed(reader, board_id, "") is True

    report = usage_of(admin, board_id)
    assert report["days"] == 30 and len(report["series"]) == 30
    assert report["totals"] == {"opens": 3, "people": 2, "public_opens": 0, "public_last_opened_at": None}
    assert report["series"][-1]["opens"] == 3 and report["series"][-1]["public_opens"] == 0
    assert [(p["user_id"], p["opens"]) for p in report["people"]] == [(org_a.member.id, 2), (org_a.admin.id, 1)]
    assert {t["tab_key"]: (t["name"], t["views"]) for t in report["tabs"]} == {
        "": ("Board", 2),
        "t1": ("Regions", 1),
        "t2": ("Products", 0),
    }

    # Only people who can change the dashboard read its usage (`can.usage`).
    assert reader.get(f"/dashboards/{board_id}/usage").status_code == 403
    view = data(admin.get(f"/dashboards/{board_id}/view"))
    assert view["can"]["usage"] is True
    assert admin.get(f"/dashboards/{board_id}/usage", params={"days": 10}).status_code == 400


def test_renaming_a_tab_keeps_its_count_and_removed_tabs_say_so(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = board_with_tabs(admin)
    viewed(admin, board_id, "t1")
    viewed(admin, board_id, "t2")
    version = data(admin.get(f"/dashboards/{board_id}/document"))["dashboard"]["version"]
    saved(admin, board_id, version, tabs=[{"key": "t1", "name": "By region"}])  # t2 removed, t1 renamed
    tabs = {t["tab_key"]: (t["name"], t["views"]) for t in usage_of(admin, board_id)["tabs"]}
    assert tabs == {"": ("Board", 0), "t1": ("By region", 1), "t2": ("Removed tab", 1)}


def test_public_opens_are_counted_without_names(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = board_with_tabs(admin)
    link = create(admin, board_id)
    token = token_of(link)
    visitor = Api("app.localhost")

    def opened(who: str, tab_key: str | None) -> bool:
        body = {"visitor_id": who, "tab_key": tab_key}
        return bool(data(visitor.post(f"/public/dashboards/{token}/opens", json=body))["counted"])

    assert [opened("v-1", ""), opened("v-1", ""), opened("v-1", "t1"), opened("v-2", None)] == [
        True,
        False,
        True,
        True,
    ]
    assert data(admin.get(f"/dashboards/{board_id}/share-links"))[0]["open_count"] == 2

    report = usage_of(admin, board_id)
    assert report["totals"]["opens"] == 2 and report["totals"]["public_opens"] == 2
    assert report["totals"]["people"] == 0 and report["people"] == []
    assert report["totals"]["public_last_opened_at"] is not None
    assert {t["tab_key"]: t["views"] for t in report["tabs"]} == {"": 1, "t1": 1, "t2": 0}
    with platform_session() as db:
        assert db.scalars(select(DashboardUsageDaily.user_id).distinct()).all() == [None]

    series = data(admin.get(f"/share-links/{link['id']}/usage"))["series"]
    assert len(series) == 30 and series[-1]["opens"] == 2 and sum(d["opens"] for d in series) == 2

    # A link that doesn't count opens leaves no rows at all.
    # (Only the example gallery's links turn counting off, so the test turns it off in the database.)
    quiet = create(admin, board_id)
    with platform_session() as db:
        db.execute(update(ShareLink).where(ShareLink.id == quiet["id"]).values(count_opens=False))
        db.commit()
    body = {"visitor_id": "v-3", "tab_key": ""}
    assert data(visitor.post(f"/public/dashboards/{token_of(quiet)}/opens", json=body))["counted"] is False
    assert sum(d["opens"] for d in data(admin.get(f"/share-links/{quiet['id']}/usage"))["series"]) == 0


def test_days_follow_the_workspace_timezone(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = board_with_tabs(admin)
    with platform_session() as db:
        db.execute(
            update(WorkspacePreferences)
            .where(WorkspacePreferences.organization_id == org_a.id)
            .values(timezone="Asia/Kolkata")
        )
        db.commit()
    clock.freeze(datetime(2026, 12, 24, 20, 0, tzinfo=UTC))  # 01:30 on the 25th in India
    viewed(admin, board_id, "")
    with platform_session() as db:
        assert db.scalars(select(DashboardUsageDaily.day).distinct()).all() == [date(2026, 12, 25)]
    assert usage_of(admin, board_id, days=7)["series"][-1] == {"day": "2026-12-25", "opens": 1, "public_opens": 0}


def test_workspace_usage_and_the_never_opened_list(org_a: Org) -> None:
    admin = signed_in(org_a)
    busy = board_with_tabs(admin, "Busy board")
    quiet = board_with_tabs(admin, "Quiet board")
    viewed(admin, busy, "")

    report = data(admin.get("/dashboards/usage"))
    assert report["counting_days"] == 1 and report["never_opened"] is None
    items = {i["name"]: i for i in report["items"]}
    assert items["Busy board"]["opens"] == 1 and items["Busy board"]["people"] == 1
    assert items["Busy board"]["spark"][-1] == 1 and len(items["Busy board"]["spark"]) == 30
    assert items["Quiet board"]["opens"] == 0 and items["Quiet board"]["last_opened_at"] is None
    assert report["items"][0]["name"] == "Busy board"

    # Counting started 120 days ago (an old open of the busy board): the list appears, with the quiet board only.
    first = clock.now().date() - timedelta(days=119)  # the workspace's timezone is UTC here
    add_row(org_a, busy, first, opens=4, user_id=org_a.admin.id)
    report = data(admin.get("/dashboards/usage", params={"days": 365}))
    assert report["counting_since"] == first.isoformat() and report["counting_days"] >= 90
    assert [n["dashboard_id"] for n in report["never_opened"]] == [quiet]
    assert {i["name"]: i["opens"] for i in report["items"]}["Busy board"] == 5

    # The 30-day period leaves the old open out; the 365-day one keeps it.
    assert {i["name"]: i["opens"] for i in data(admin.get("/dashboards/usage"))["items"]}["Busy board"] == 1
    bad = admin.get("/dashboards/usage", params={"days": 14})
    assert bad.status_code == 400 and "7, 30, 90 or 365" in str(error(bad))


def test_rows_are_kept_for_400_days(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = board_with_tabs(admin)
    link = create(admin, board_id)
    today = clock.now().date()
    add_row(org_a, board_id, today - timedelta(days=402))
    add_row(org_a, board_id, today - timedelta(days=399))
    with platform_session() as db:
        db.add(
            ShareLinkOpensDaily(
                organization_id=org_a.id, share_link_id=link["id"], day=today - timedelta(days=402), opens=3
            )
        )
        db.commit()
    assert usage.cleanup() == 2
    with platform_session() as db:
        assert db.scalars(select(DashboardUsageDaily.day)).all() == [today - timedelta(days=399)]
        assert db.scalars(select(ShareLinkOpensDaily.id)).all() == []


def test_other_workspaces_get_404(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    board_id = board_with_tabs(admin)
    link = create(admin, board_id)
    viewed(admin, board_id, "")
    outsider = signed_in(org_b)
    assert outsider.post(f"/dashboards/{board_id}/views", json={"tab_key": ""}).status_code == 404
    assert outsider.get(f"/dashboards/{board_id}/usage").status_code == 404
    assert outsider.get(f"/share-links/{link['id']}/usage").status_code == 404
    assert data(outsider.get("/dashboards/usage"))["items"] == []
    assert data(outsider.get("/dashboards/usage"))["counting_since"] is None
