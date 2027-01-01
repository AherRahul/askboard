"""Dashboard usage (plan 13 part D: sections 3.16, 4.13, 5.10 and 6.13).

What counts (4.13): a dashboard page that stayed visible for about 3 seconds, in the app or on a public link or
embed. The page waits the 3 seconds itself and then calls `count_member_open` (signed-in members) or
`count_public_open` (public links and embeds). One call counts two things:

- the dashboard as a whole (`tab_key` null): once per person per 30 minutes, whatever pages they flip through;
- the page itself: `""` for the first tab, a tab's stable key for the others (renaming keeps the count). A cover
  page sends no tab, so it counts only the dashboard.

The same person within 30 minutes counts once (a Redis key per dashboard, page and person or public visitor).
Public visitors are never named: their rows have `user_id` null. Only counts are kept, per day in the
workspace's timezone; nothing about time spent, clicks or filters.

Who sees the numbers: people who can change the dashboard (`can.usage`, plan 05 4.16). There is no separate
"Usage" feature switch in our Phase 07 catalogue, so edit access is the whole rule (our reading of 4.13).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core import clock
from app.core.redis import get_redis
from app.dashboards import service
from app.db import platform_session
from app.models import (
    Dashboard,
    DashboardTab,
    DashboardUsageDaily,
    ShareLink,
    ShareLinkOpensDaily,
    WorkspacePreferences,
)

DEDUP_SECONDS = 30 * 60  # a repeat visit by the same person within 30 minutes counts once
KEEP_DAYS = 400  # counts are kept 400 days; a renamed tab keeps its count (rows are keyed by tab key)
NEVER_OPENED_AFTER_DAYS = 90  # the "Not opened in 90 days" list waits for 90 days of counting
SPARK_DAYS = 30  # the workspace table's sparkline and the link card's bars
PERIODS = (7, 30, 90, 365)  # the period select (3.16)
FIRST_TAB_KEY = ""  # the address writes the first tab as `tab=`; usage rows do the same
FIRST_TAB_NAME = "Board"
REMOVED_TAB_NAME = "Removed tab"
UNIQUE_OPEN = "uq_dashboard_usage_daily_dashboard_id_day_tab_key_user_id"
UNIQUE_LINK_DAY = "uq_share_link_opens_daily_share_link_id_day"


# --- Days ---------------------------------------------------------------------------------------------------------


def _zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except (KeyError, ValueError):  # ZoneInfoNotFoundError is a KeyError; a bad name never stops counting
        return ZoneInfo("UTC")


def today(db: Session) -> date:
    """Today in the workspace's timezone (the session is scoped to one workspace)."""
    zone = db.scalar(select(WorkspacePreferences.timezone))
    return clock.now().astimezone(_zone(zone)).date()


def _days(end: date, count: int) -> list[date]:
    return [end - timedelta(days=count - 1 - i) for i in range(count)]


# --- Counting -----------------------------------------------------------------------------------------------------


def _first_time(dashboard_id: int, page: str, viewer: str) -> bool:
    """True the first time this viewer opens this page within 30 minutes (Redis SET NX with a 30-minute life)."""
    return bool(get_redis().set(f"dv:{dashboard_id}:{page}:{viewer}", "1", nx=True, ex=DEDUP_SECONDS))


def _add(
    db: Session, organization_id: int, dashboard_id: int, day: date, tab_key: str | None, user_id: int | None
) -> None:
    stmt = pg_insert(DashboardUsageDaily).values(
        organization_id=organization_id,
        dashboard_id=dashboard_id,
        day=day,
        tab_key=tab_key,
        user_id=user_id,
        opens=1,
        last_opened_at=clock.now(),
    )
    db.execute(
        stmt.on_conflict_do_update(
            constraint=UNIQUE_OPEN,
            set_={"opens": DashboardUsageDaily.opens + 1, "last_opened_at": stmt.excluded.last_opened_at},
        )
    )


def _count(db: Session, dashboard: Dashboard, viewer: str, user_id: int | None, tab_key: str | None) -> bool:
    """Counts the dashboard and, when a tab is given, the tab. True when anything was counted."""
    day = today(db)
    counted = False
    if _first_time(dashboard.id, "*", viewer):
        _add(db, dashboard.organization_id, dashboard.id, day, None, user_id)
        counted = True
    if tab_key is not None and _first_time(dashboard.id, tab_key or "~", viewer):
        _add(db, dashboard.organization_id, dashboard.id, day, tab_key, user_id)
        counted = True
    if counted:
        db.commit()
    return counted


def count_member_open(db: Session, dashboard: Dashboard, user_id: int, tab_key: str | None) -> bool:
    """`POST /dashboards/{id}/views`: a signed-in member saw the dashboard (and this tab) for 3 seconds."""
    return _count(db, dashboard, f"u{user_id}", user_id, tab_key)


def count_public_open(db: Session, link: ShareLink, dashboard: Dashboard, visitor_id: str, tab_key: str | None) -> bool:
    """`POST /public/dashboards/{token}/opens`: a public link or embed visitor, never named. The caller has
    already checked `count_opens` and the visitor id (Phase 06 4.5). The link's own per-day row counts the
    whole-dashboard open only, like its `open_count`."""
    counted_whole = _first_time(dashboard.id, "*", f"p{visitor_id}")
    day = today(db)
    if counted_whole:
        _add(db, dashboard.organization_id, dashboard.id, day, None, None)
        stmt = pg_insert(ShareLinkOpensDaily).values(
            organization_id=link.organization_id, share_link_id=link.id, day=day, opens=1
        )
        db.execute(
            stmt.on_conflict_do_update(constraint=UNIQUE_LINK_DAY, set_={"opens": ShareLinkOpensDaily.opens + 1})
        )
    counted_tab = tab_key is not None and _first_time(dashboard.id, tab_key or "~", f"p{visitor_id}")
    if counted_tab:
        _add(db, dashboard.organization_id, dashboard.id, day, tab_key, None)
    if counted_whole or counted_tab:
        db.commit()
    return counted_whole or counted_tab


# --- One dashboard (3.16 "Usage of {dashboard}") -------------------------------------------------------------------


def _tab_names(db: Session, dashboard_id: int) -> dict[str, str]:
    names = {FIRST_TAB_KEY: FIRST_TAB_NAME}
    for key, name in db.execute(
        select(DashboardTab.key, DashboardTab.name)
        .where(DashboardTab.dashboard_id == dashboard_id)
        .order_by(DashboardTab.sort_order, DashboardTab.id)
    ):
        names[key] = name
    return names


def dashboard_usage(db: Session, dashboard: Dashboard, days: int) -> dict[str, Any]:
    """Opens, people and public opens in the period, opens per day, who opened it and the tabs' views.

    `opens` always means every open (members and public); `public_opens` is the public link and embed part,
    so the chart's "Members" line is `opens - public_opens`."""
    end = today(db)
    start = end - timedelta(days=days - 1)
    rows = db.execute(
        select(
            DashboardUsageDaily.day,
            DashboardUsageDaily.tab_key,
            DashboardUsageDaily.user_id,
            DashboardUsageDaily.opens,
            DashboardUsageDaily.last_opened_at,
        ).where(DashboardUsageDaily.dashboard_id == dashboard.id, DashboardUsageDaily.day >= start)
    ).all()

    per_day: dict[date, list[int]] = {d: [0, 0] for d in _days(end, days)}
    per_person: dict[int, list[Any]] = {}
    per_tab: dict[str, int] = defaultdict(int)
    public_opens = 0
    public_last: datetime | None = None
    for day, tab_key, user_id, opens, last in rows:
        if tab_key is not None:
            per_tab[tab_key] += opens
            continue
        bucket = per_day.setdefault(day, [0, 0])
        bucket[0] += opens
        if user_id is None:
            bucket[1] += opens
            public_opens += opens
            public_last = last if public_last is None or last > public_last else public_last
        else:
            person = per_person.setdefault(user_id, [0, last])
            person[0] += opens
            person[1] = max(person[1], last)

    names = service.people(db, per_person.keys())
    people = sorted(
        (
            {
                "user_id": user_id,
                "name": names.get(user_id, {}).get("name", "Former member"),
                "opens": opens,
                "last_opened_at": last,
            }
            for user_id, (opens, last) in per_person.items()
        ),
        key=lambda p: (-p["opens"], p["name"].lower()),
    )
    tab_names = _tab_names(db, dashboard.id)
    tabs: list[dict[str, Any]] = [
        {"tab_key": key, "name": name, "views": per_tab.get(key, 0)} for key, name in tab_names.items()
    ]
    tabs += [
        {"tab_key": key, "name": REMOVED_TAB_NAME, "views": views}
        for key, views in sorted(per_tab.items())
        if key not in tab_names
    ]
    tabs.sort(key=lambda t: -t["views"])  # stable: tabs with equal views keep the dashboard's order
    total = sum(opens for opens, _ in per_day.values())
    return {
        "days": days,
        "totals": {
            "opens": total,
            "people": len(per_person),
            "public_opens": public_opens,
            "public_last_opened_at": public_last,
        },
        "series": [{"day": d, "opens": v[0], "public_opens": v[1]} for d, v in sorted(per_day.items())],
        "people": people,
        "tabs": tabs,
    }


# --- The workspace (3.16 "Dashboard usage") ------------------------------------------------------------------------


def counting_since(db: Session) -> date | None:
    """The first day anything was counted in this workspace (`usage_counting_started_at` of 4.13, read from the
    rows themselves; the oldest are deleted after 400 days, long after the 90-day wait is over)."""
    return db.scalar(select(func.min(DashboardUsageDaily.day)))


def workspace_usage(db: Session, days: int, limit: ColumnElement[bool] | None) -> dict[str, Any]:
    """Every dashboard the person can change (`limit` is their role-scope clause), with opens, people, last
    opened and a 30-day sparkline; and, after 90 days of counting, the ones nobody opened in 90 days."""
    end = today(db)
    start = end - timedelta(days=days - 1)
    spark_start = end - timedelta(days=SPARK_DAYS - 1)
    stmt = select(Dashboard.id, Dashboard.name, Dashboard.slug).where(
        Dashboard.deleted_at.is_(None), Dashboard.is_archived.is_(False)
    )
    if limit is not None:
        stmt = stmt.where(limit)
    dashboards = db.execute(stmt.order_by(func.lower(Dashboard.name), Dashboard.id)).all()
    ids = [d.id for d in dashboards]

    whole = DashboardUsageDaily.tab_key.is_(None)
    opens: dict[int, int] = defaultdict(int)
    people: dict[int, set[int]] = defaultdict(set)
    spark: dict[int, dict[date, int]] = defaultdict(lambda: defaultdict(int))
    last: dict[int, datetime] = {}
    recent: set[int] = set()
    if ids:
        oldest = min(start, spark_start)
        for dashboard_id, day, user_id, count in db.execute(
            select(
                DashboardUsageDaily.dashboard_id,
                DashboardUsageDaily.day,
                DashboardUsageDaily.user_id,
                DashboardUsageDaily.opens,
            ).where(whole, DashboardUsageDaily.dashboard_id.in_(ids), DashboardUsageDaily.day >= oldest)
        ):
            if day >= start:
                opens[dashboard_id] += count
                if user_id is not None:
                    people[dashboard_id].add(user_id)
            if day >= spark_start:
                spark[dashboard_id][day] += count
        last = dict(
            db.execute(
                select(DashboardUsageDaily.dashboard_id, func.max(DashboardUsageDaily.last_opened_at))
                .where(whole, DashboardUsageDaily.dashboard_id.in_(ids))
                .group_by(DashboardUsageDaily.dashboard_id)
            ).all()
        )
        # Opened by anyone in the last 90 days (the "Not opened in 90 days" list is the rest).
        cutoff = end - timedelta(days=NEVER_OPENED_AFTER_DAYS - 1)
        recent = set(
            db.scalars(
                select(DashboardUsageDaily.dashboard_id)
                .where(whole, DashboardUsageDaily.dashboard_id.in_(ids), DashboardUsageDaily.day >= cutoff)
                .distinct()
            )
        )

    spark_days = _days(end, SPARK_DAYS)
    items = [
        {
            "dashboard_id": d.id,
            "name": d.name,
            "slug": d.slug,
            "opens": opens.get(d.id, 0),
            "people": len(people.get(d.id, ())),
            "last_opened_at": last.get(d.id),
            "spark": [spark[d.id][day] if d.id in spark else 0 for day in spark_days],
        }
        for d in dashboards
    ]
    items.sort(key=lambda i: -i["opens"])  # most opened first; the table can re-sort
    since = counting_since(db)
    counted_days = (end - since).days + 1 if since else 0
    never = (
        [{"dashboard_id": d.id, "name": d.name, "slug": d.slug} for d in dashboards if d.id not in recent]
        if counted_days >= NEVER_OPENED_AFTER_DAYS
        else None
    )
    return {
        "days": days,
        "counting_since": since,
        "counting_days": counted_days,
        "items": items,
        "never_opened": never,
    }


# --- Public link sparkline (3.16 "Public link rows") ---------------------------------------------------------------


def link_usage(db: Session, link: ShareLink, days: int) -> dict[str, Any]:
    end = today(db)
    start = end - timedelta(days=days - 1)
    counts = dict(
        db.execute(
            select(ShareLinkOpensDaily.day, ShareLinkOpensDaily.opens).where(
                ShareLinkOpensDaily.share_link_id == link.id, ShareLinkOpensDaily.day >= start
            )
        ).all()
    )
    return {"days": days, "series": [{"day": d, "opens": counts.get(d, 0)} for d in _days(end, days)]}


# --- Keeping 400 days ----------------------------------------------------------------------------------------------


def cleanup() -> int:
    """Deletes rows older than 400 days in every workspace (nightly). The cutoff is a day earlier than the
    UTC date would give, so no workspace loses a day it still keeps."""
    cutoff = clock.now().date() - timedelta(days=KEEP_DAYS + 1)
    with platform_session() as db:
        gone = db.execute(delete(DashboardUsageDaily).where(DashboardUsageDaily.day < cutoff))
        removed = int(getattr(gone, "rowcount", 0) or 0)
        gone = db.execute(delete(ShareLinkOpensDaily).where(ShareLinkOpensDaily.day < cutoff))
        removed += int(getattr(gone, "rowcount", 0) or 0)
        db.commit()
    return int(removed)
