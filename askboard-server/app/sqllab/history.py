"""Query history (plan 02 sections 3.16, 4.4 and API 6.15 to 6.19) and Home's query activity (plan 00, 4.12).

Who sees what: with `query_history.read` a member sees every run in the workspace (the Query History
page); without it, someone who can run SQL Lab still sees their own runs (SQL Lab's History tab).
Only failed or refused runs can be removed, by whoever ran them or by an admin.

Statuses: success, failed, rejected (refused by the checks), stopped, running. The page's "Failed"
filter covers failed, rejected and stopped.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, func, or_, select, text
from sqlalchemy.orm import Session

from app.core import clock
from app.core.envelope import ApiError, not_found
from app.models import QueryHistory, WorkspacePreferences
from app.schemas import ActivityDay
from app.services.workspace import register_activity, register_average
from app.sqllab.saved import like

TIMEFRAMES = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30), "all": None}
STATUS_FILTERS = {
    "success": ("success",),
    "failed": ("failed", "rejected", "stopped"),
    "running": ("running",),
}
FAILURES = ("failed", "rejected", "stopped")
DELETABLE = ("failed", "rejected")
EXPORT_MAX_ROWS = 50_000
EXPORT_COLUMNS = [
    "Status", "SQL", "User", "Email", "Source", "Schema", "Duration (ms)", "Rows", "Executed at", "Error",
]  # fmt: skip
ACTIVITY_DAYS = 30


def scope(user_id: int, can_read_all: bool, mine: bool) -> list[ColumnElement[bool]]:
    """Without `query_history.read` (or with "mine"), only the caller's own runs."""
    return [QueryHistory.user_id == user_id] if mine or not can_read_all else []


def filtered(
    *,
    user_id: int,
    can_read_all: bool,
    mine: bool = False,
    timeframe: str = "all",
    status: str | None = None,
    person: int | None = None,
    search: str = "",
    connection_id: int | None = None,
) -> Select[QueryHistory]:
    query: Select[QueryHistory] = select(QueryHistory).where(*scope(user_id, can_read_all, mine))
    window = TIMEFRAMES[timeframe]
    if window is not None:
        query = query.where(QueryHistory.created_at >= clock.now() - window)
    if status:
        query = query.where(QueryHistory.status.in_(STATUS_FILTERS[status]))
    if person is not None:
        query = query.where(QueryHistory.user_id == person)
    if connection_id is not None:
        query = query.where(QueryHistory.connection_id == connection_id)
    term = search.strip()
    if term:
        pattern = like(term)
        query = query.where(
            or_(
                QueryHistory.sql_text.ilike(pattern),
                QueryHistory.user_name.ilike(pattern),
                QueryHistory.connection_name.ilike(pattern),
            )
        )
    return query


def page_of(db: Session, query: Select[QueryHistory], page: int, page_size: int) -> tuple[list[QueryHistory], int]:
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = list(
        db.scalars(
            query.order_by(QueryHistory.created_at.desc(), QueryHistory.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return rows, total


def summary(db: Session, user_id: int, can_read_all: bool) -> dict[str, Any]:
    """The three cards: always the last 24 hours, whatever the filters."""
    since = clock.now() - timedelta(hours=24)
    sub = select(QueryHistory).where(QueryHistory.created_at >= since, *scope(user_id, can_read_all, False)).subquery()
    total = int(db.scalar(select(func.count()).select_from(sub)) or 0)
    failed = int(db.scalar(select(func.count()).select_from(sub).where(sub.c.status.in_(FAILURES))) or 0)
    average = db.scalar(select(func.avg(sub.c.duration_ms)).where(sub.c.duration_ms.is_not(None)))
    return {
        "total_24h": total,
        "avg_duration_ms_24h": round(float(average)) if average is not None else 0,
        "failure_rate_24h": round(failed / total * 100, 1) if total else 0.0,
    }


def people(db: Session, user_id: int, can_read_all: bool) -> list[dict[str, Any]]:
    """Everyone who has runs in the history (the USER filter)."""
    query = (
        select(QueryHistory.user_id, func.max(QueryHistory.user_name), func.max(QueryHistory.user_email))
        .where(QueryHistory.user_id.is_not(None), *scope(user_id, can_read_all, False))
        .group_by(QueryHistory.user_id)
    )
    rows = [
        {"id": int(uid), "name": name or email, "email": email}
        for uid, name, email in db.execute(query)
        if uid is not None
    ]
    return sorted(rows, key=lambda r: str(r["name"]).lower())


def get_row(db: Session, history_id: int, user_id: int, can_read_all: bool) -> QueryHistory:
    row = db.get(QueryHistory, history_id) if history_id > 0 else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    if not can_read_all and row.user_id != user_id:
        raise not_found()
    return row


def delete(db: Session, row: QueryHistory, user_id: int, is_admin: bool) -> None:
    if row.user_id != user_id and not is_admin:
        raise ApiError(403, "forbidden", "You don't have permission to do that.")
    if row.status not in DELETABLE:
        raise ApiError(409, "cannot_delete_successful", "Only failed queries can be removed from the history.")
    db.delete(row)
    db.commit()


def export_lines(db: Session, query: Select[QueryHistory]) -> Iterator[str]:
    """The filtered list as CSV, newest first, at most 50,000 rows (UTF-8 with a BOM for Excel)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EXPORT_COLUMNS)
    yield "\ufeff" + buffer.getvalue()
    rows = db.scalars(query.order_by(QueryHistory.created_at.desc(), QueryHistory.id.desc()).limit(EXPORT_MAX_ROWS))
    for row in rows:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(
            [
                row.status,
                row.sql_text,
                row.user_name,
                row.user_email,
                row.connection_name,
                row.schema_name or "",
                "" if row.duration_ms is None else row.duration_ms,
                row.row_count,
                row.created_at.isoformat(),
                row.error_message or "",
            ]
        )
        yield buffer.getvalue()


# --- Home's query activity and average run time --------------------------------------------------------------------


def _timezone(db: Session, organization_id: int) -> str:
    preferences = db.get(WorkspacePreferences, organization_id)
    return preferences.timezone if preferences is not None and preferences.timezone else "UTC"


def activity(db: Session, organization_id: int) -> list[ActivityDay]:
    """One entry per day that had queries in the last 30 days, by the workspace's calendar."""
    day = func.date(func.timezone(_timezone(db, organization_id), QueryHistory.created_at))
    rows = db.execute(
        select(
            day.label("day"),
            func.count(),
            func.count().filter(QueryHistory.status == "success"),
            func.count().filter(QueryHistory.status.in_(FAILURES)),
        )
        .where(QueryHistory.created_at >= clock.now() - timedelta(days=ACTIVITY_DAYS))
        .group_by(text("day"))
        .order_by(text("day"))
    )
    return [
        ActivityDay(date=d.isoformat(), count=int(total), success=int(ok), failed=int(bad))
        for d, total, ok, bad in rows
    ]


def average_ms(db: Session) -> int:
    since = clock.now() - timedelta(days=ACTIVITY_DAYS)
    value = db.scalar(
        select(func.avg(QueryHistory.duration_ms)).where(
            QueryHistory.created_at >= since, QueryHistory.duration_ms.is_not(None)
        )
    )
    return round(float(value)) if value is not None else 0


register_activity(activity)
register_average(average_ms)
