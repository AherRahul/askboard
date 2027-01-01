"""Reading the audit log (plan 07 sections 3.14 and 6.7) and its nightly purge (4.10).

Entries are written by app/core/audit.py and can't be changed (a trigger refuses UPDATE). Readers need the audit
read right or the roles read right. The list is newest first, 25 a page; the selects are filled from
`facets()`, cached for 5 minutes per workspace. The CSV export streams up to 100,000 entries from its own
session (the request's session is closed by the time a streamed body is sent) and is itself audited.

Purging deletes entries older than each workspace's Audit Log Retention (days), 365 unless changed (30 to
3,650). DELETE is allowed; only UPDATE is refused.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.redis import get_redis
from app.db import new_session, platform_session
from app.governance.schemas import AuditActorOut, AuditEventOut, AuditFacetsOut
from app.models import AuditEntry, Organization

PAGE_SIZE = 25
EXPORT_LIMIT = 100_000
EXPORT_COLUMNS = (
    "time_utc", "actor_email", "actor_name", "actor_type", "action", "entity_type", "entity_id", "ip",
    "user_agent", "before", "after",
)  # fmt: skip
FACETS_TTL = 300  # seconds
RETENTION_KEY = "audit_log_retention_days"


@dataclass(frozen=True)
class Filters:
    """The page's filters: text, three selects and a date range (UTC; the browser converts its own zone)."""

    q: str = ""
    action: str | None = None
    entity_type: str | None = None
    actor_user_id: int | None = None
    start: datetime | None = None
    end: datetime | None = None


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def query(filters: Filters) -> Select[AuditEntry]:
    """The filtered entries of the session's workspace, newest first. Search covers the actor, the entity and
    the text of the before and after values (`search_text`, kept by the writer, with a trigram index)."""
    stmt = select(AuditEntry)
    text = filters.q.strip()
    if text:
        stmt = stmt.where(AuditEntry.search_text.ilike(_like(text), escape="\\"))
    if filters.action:
        stmt = stmt.where(AuditEntry.action == filters.action)
    if filters.entity_type:
        stmt = stmt.where(AuditEntry.entity_type == filters.entity_type)
    if filters.actor_user_id is not None:
        stmt = stmt.where(AuditEntry.actor_user_id == filters.actor_user_id)
    if filters.start is not None:
        stmt = stmt.where(AuditEntry.created_at >= filters.start)
    if filters.end is not None:
        stmt = stmt.where(AuditEntry.created_at < filters.end)
    return stmt.order_by(AuditEntry.created_at.desc(), AuditEntry.id.desc())


def search(db: Session, filters: Filters, page: int, page_size: int) -> tuple[list[AuditEventOut], int]:
    stmt = query(filters)
    total = int(db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))
    return [event_out(row) for row in rows], total


def event_out(row: AuditEntry) -> AuditEventOut:
    """`ip_hash` carries the address as stored (the page shows it as IP)."""
    return AuditEventOut(
        id=row.id,
        organization_id=row.organization_id,
        actor_user_id=row.actor_user_id,
        actor_email=row.actor_email,
        actor_name=row.actor_name,
        actor_type=row.actor_type,
        action=row.action,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        before=row.before,
        after=row.after,
        ip_hash=str(row.ip) if row.ip is not None else None,
        user_agent=row.user_agent,
        created_at=row.created_at,
    )


def _facets_key(organization_id: int) -> str:
    return f"audit:facets:{organization_id}"


def facets(db: Session, organization_id: int) -> AuditFacetsOut:
    """The actions, entity types and people present in this workspace's log, for the three selects."""
    r = get_redis()
    cached = r.get(_facets_key(organization_id))
    if cached:
        return AuditFacetsOut.model_validate_json(cached)
    actions = sorted(db.scalars(select(AuditEntry.action).distinct()))
    entity_types = sorted(db.scalars(select(AuditEntry.entity_type).distinct()))
    # The latest email and name each person was written with (accounts can change or go away).
    latest = (
        select(
            AuditEntry.actor_user_id,
            func.max(AuditEntry.id).label("last_id"),
        )
        .where(AuditEntry.actor_user_id.is_not(None))
        .group_by(AuditEntry.actor_user_id)
        .subquery()
    )
    people = db.execute(
        select(AuditEntry.actor_user_id, AuditEntry.actor_email, AuditEntry.actor_name).join(
            latest, AuditEntry.id == latest.c.last_id
        )
    ).all()
    actors = sorted(
        (AuditActorOut(id=user_id, email=email, name=name) for user_id, email, name in people if user_id is not None),
        key=lambda a: (a.email or "").lower(),
    )
    out = AuditFacetsOut(actions=actions, entity_types=entity_types, actors=actors)
    r.setex(_facets_key(organization_id), FACETS_TTL, out.model_dump_json())
    return out


def forget_facets(organization_id: int) -> None:
    get_redis().delete(_facets_key(organization_id))


def _json_cell(value: Any) -> str:
    return "" if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)


def export_lines(organization_id: int, filters: Filters) -> Iterator[str]:
    """The CSV, a few lines at a time: a BOM, the header, up to 100,000 entries, then a comment row when cut."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    def flush() -> str:
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)
        return text

    writer.writerow(EXPORT_COLUMNS)
    yield "\ufeff" + flush()
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        rows = db.scalars(query(filters).limit(EXPORT_LIMIT + 1).execution_options(yield_per=1000))
        for written, row in enumerate(rows):
            if written == EXPORT_LIMIT:
                writer.writerow([f"# Cut at {EXPORT_LIMIT:,} rows"])
                break
            writer.writerow(
                [
                    row.created_at.astimezone(UTC).isoformat(),
                    row.actor_email or "",
                    row.actor_name or "",
                    row.actor_type,
                    row.action,
                    row.entity_type,
                    row.entity_id or "",
                    str(row.ip) if row.ip is not None else "",
                    row.user_agent or "",
                    _json_cell(row.before),
                    _json_cell(row.after),
                ]
            )
            if (written + 1) % 500 == 0:
                yield flush()
        yield flush()
    finally:
        db.close()


def purge() -> int:
    """Nightly: delete entries past each workspace's retention. Returns the number deleted."""
    from app.services.workspace import get_value

    deleted = 0
    with platform_session() as platform:
        organization_ids = list(platform.scalars(select(Organization.id)))
    for organization_id in organization_ids:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            days = int(get_value(db, organization_id, RETENTION_KEY))
            cutoff = clock.now() - timedelta(days=days)
            result = db.execute(delete(AuditEntry).where(AuditEntry.created_at < cutoff))
            db.commit()
            count = int(getattr(result, "rowcount", 0) or 0)
            if count:
                forget_facets(organization_id)
            deleted += count
        finally:
            db.close()
    return deleted
