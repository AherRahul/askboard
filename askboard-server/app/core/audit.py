"""The audit log (plan 07 section 4.10).

Three ways in:

- `write(db, ...)`: one entry in the caller's transaction, so there is no change without its entry. Phase 07's
  own writes (members, roles, invitations, settings...) use it.
- Automatic entries: a flush hook records creates, changes and deletes of the content models of phases 01 to
  05 (connections, datasets, charts, dashboards, saved queries) and security policies, with the old and new
  values, in the same transaction. Columns that only move with use (last test result, refresh times...) don't
  count as a change.
- `record(event, ...)`: the dotted event names of phases 05 and 06 ("share_link.replaced"), written after
  their caller's commit in a short transaction of its own. The name maps to entity type + present-tense verb.

Every entry carries the actor (the signed-in person, or "system" in workers and the CLI), the IP address,
user agent and request id of the request. Secret-looking fields are masked as "••••••", and passwords,
codes and tokens never reach `before` or `after`.
"""

from __future__ import annotations

import ipaddress
import json
from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import event, insert, inspect, select
from sqlalchemy.orm import Session

from app.core.context import current_request_id
from app.core.logging import get_logger

log = get_logger("dataviz.audit")

MASK = "••••••"
SECRET_WORDS = ("password", "secret", "token", "passphrase", "private_key", "api_key", "ciphertext", "_hash", "code")
SEARCH_LIMIT = 4000

# Per request (the middleware puts a fresh dict here): ip, user_agent; current_auth adds the actor.
# A mutable dict, because sync dependencies run in a copy of the context.
audit_context_var: ContextVar[dict[str, Any] | None] = ContextVar("audit_context", default=None)


def set_actor(user_id: int, email: str, name: str, actor_type: str = "user") -> None:
    found = audit_context_var.get()
    if found is not None:
        found.update(user_id=user_id, email=email, name=name, actor_type=actor_type)


def clean_ip(value: str | None) -> str | None:
    """An IP address the inet column accepts, or None (test clients send "testclient")."""
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


def _context() -> dict[str, Any]:
    return audit_context_var.get() or {}


# --- Values --------------------------------------------------------------------------------------------------


def is_secret(key: str) -> bool:
    lowered = key.lower()
    if lowered in {"code", "codes"} or lowered.endswith("_code") or lowered.endswith("_codes"):
        return True
    return any(word in lowered for word in SECRET_WORDS if word != "code")


def plain(value: Any) -> Any:
    """A JSON-safe copy, with secret-looking keys masked at every depth."""
    if isinstance(value, dict):
        return {str(k): (MASK if is_secret(str(k)) and v not in (None, "", []) else plain(v)) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [plain(v) for v in value]
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes | memoryview):
        return MASK
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


def _search_text(entry: dict[str, Any]) -> str:
    parts = [
        entry.get("actor_email") or "",
        entry.get("actor_name") or "",
        entry["action"],
        f"{entry['entity_type']}#{entry.get('entity_id') or ''}",
    ]
    for side in ("before", "after"):
        if entry.get(side) is not None:
            parts.append(json.dumps(entry[side], ensure_ascii=False, default=str))
    return " ".join(parts)[:SEARCH_LIMIT]


def _row(
    organization_id: int,
    action: str,
    entity_type: str,
    entity_id: Any,
    before: Any,
    after: Any,
    actor: dict[str, Any] | None,
) -> dict[str, Any]:
    ctx = _context()
    who = actor if actor is not None else ctx
    entry: dict[str, Any] = {
        "organization_id": organization_id,
        "actor_user_id": who.get("user_id"),
        "actor_email": who.get("email"),
        "actor_name": who.get("name"),
        "actor_type": who.get("actor_type") or ("user" if who.get("user_id") else "system"),
        "action": action,
        "entity_type": entity_type,
        "entity_id": None if entity_id is None else str(entity_id),
        "before": plain(before) if before is not None else None,
        "after": plain(after) if after is not None else None,
        "ip": clean_ip(ctx.get("ip")),
        "user_agent": ctx.get("user_agent"),
        "request_id": current_request_id(),
    }
    entry["search_text"] = _search_text(entry)
    return entry


def write(
    db: Session,
    *,
    organization_id: int,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    before: Any = None,
    after: Any = None,
    actor: dict[str, Any] | None = None,
) -> None:
    """One entry in the caller's transaction. `actor` overrides the request's signed-in person."""
    from app.models import AuditEntry

    db.execute(insert(AuditEntry).values(**_row(organization_id, action, entity_type, entity_id, before, after, actor)))


def actor_for(db: Session, user_id: int | None) -> dict[str, Any] | None:
    """The actor fields for a user id (workers and post-commit records know only the id)."""
    if user_id is None:
        return None
    from app.models import User

    user = db.get(User, user_id)
    if user is None:
        return {"user_id": user_id}
    return {"user_id": user.id, "email": user.email, "name": f"{user.first_name} {user.last_name}".strip()}


# --- Dotted event names (phases 05 and 06) -------------------------------------------------------------------

VERBS = {
    "created": "create",
    "updated": "update",
    "deleted": "delete",
    "replaced": "replace",
    "enabled": "enable",
    "disabled": "disable",
    "added": "add",
    "removed": "remove",
    "connected": "connect",
    "paused": "pause",
    "published": "publish",
    "unpublished": "unpublish",
    "archived": "archive",
    "restored": "restore",
    "imported": "import",
    "access_granted": "grant_access",
    "access_changed": "change_access",
    "access_removed": "remove_access",
    "secret_rotated": "rotate_secret",
    "viewer_preview": "preview",
    "refresh_schedule_changed": "update",
}
ID_FIELDS = {"share_link": "link_id", "embed": "link_id", "tv": "tv_screen_id", "export": "job_id"}


def split_event(name: str, fields: dict[str, Any]) -> tuple[str, str, Any]:
    """("share_link.replaced", {...}) -> ("share_link", "replace", link id)."""
    head, _, tail = name.partition(".")
    if head == "export":  # "export.pdf", "export.csv_rows": an export of a dashboard or a chart
        kind = "dashboard" if fields.get("dashboard_id") and not fields.get("chart_id") else "chart"
        return kind, "export", fields.get(f"{kind}_id")
    entity = "tv_screen" if head == "tv" else head
    action = VERBS.get(tail, tail or "update")
    entity_id = fields.get(ID_FIELDS.get(head, f"{head}_id"), fields.get("id"))
    return entity, action, entity_id


def record(event_name: str, *, organization_id: int, actor_id: int | None, **fields: Any) -> None:
    """An entry for a dotted event name, after the caller's commit, in a transaction of its own."""
    from app.db import platform_session

    entity, action, entity_id = split_event(event_name, fields)
    try:
        with platform_session() as db:
            actor = actor_for(db, actor_id) if actor_id is not None else None
            write(
                db,
                organization_id=organization_id,
                action=action,
                entity_type=entity,
                entity_id=entity_id,
                after={"event": event_name, **fields},
                actor=actor,
            )
            db.commit()
    except Exception:  # the change itself already committed: never fail the request over its entry
        log.exception("audit.record_failed", audit_event=event_name, organization_id=organization_id)


# --- Automatic entries for content models --------------------------------------------------------------------

# entity type, and the columns whose change alone isn't worth an entry (they move with use, not with edits).
_IGNORED_ALWAYS = {"updated_at", "updated_by"}
AUDITED: dict[str, tuple[str, set[str]]] = {
    "Connection": (
        "connection",
        {
            "status", "last_test_status", "last_tested_at", "last_test_error", "last_test_warnings",
            "read_only_verified", "server_version", "failures_in_row", "metadata_sync_job_id", "config_version",
            # phase 13: an app connection's syncs move these (a failed sync writes connection.sync_failed itself)
            "sync_interval", "next_sync_at", "last_synced_at", "last_sync_status", "last_sync_error", "table_count",
            "row_count",
        },
    ),
    "Dataset": (
        "dataset",
        {
            "next_refresh_at", "last_refreshed_at", "current_import_id", "import_status", "import_error",
            "imported_at", "imported_row_count", "imported_bytes", "import_schema_drift", "version",
        },
    ),
    "Chart": ("chart", {"config_version"}),
    "Dashboard": ("dashboard", {"next_refresh_at", "last_refreshed_at", "last_refresh_status"}),
    "SavedQuery": ("saved_query", set()),
    "SecurityPolicy": ("security_policy", {"is_valid", "invalid_reason"}),
}  # fmt: skip


def _snapshot(obj: Any, old: bool = False) -> dict[str, Any]:
    """The row's column values from what is loaded (never a query inside a flush); `old` = before this flush."""
    state = inspect(obj)
    out: dict[str, Any] = {}
    for attr in state.mapper.column_attrs:
        if old:
            history = state.attrs[attr.key].history
            if history.deleted:
                out[attr.key] = history.deleted[0]
                continue
            if history.added and not history.unchanged:
                out[attr.key] = None  # the old value was never loaded
                continue
        out[attr.key] = state.dict.get(attr.key)
    return out


def _changed(obj: Any, ignored: set[str]) -> set[str]:
    state = inspect(obj)
    return {
        a.key
        for a in state.mapper.column_attrs
        if a.key not in ignored and a.key not in _IGNORED_ALWAYS and state.attrs[a.key].history.has_changes()
    }


def _entry_for_change(session: Session, obj: Any, deleted: bool) -> dict[str, Any] | None:
    entity, ignored = AUDITED[type(obj).__name__]
    if deleted:
        return _row(obj.organization_id, "delete", entity, obj.id, _snapshot(obj), None, None)
    if not session.is_modified(obj, include_collections=False):
        return None
    changed = _changed(obj, ignored)
    if not changed:
        return None
    action = "update"
    if "deleted_at" in changed:
        action = "delete" if getattr(obj, "deleted_at", None) is not None else "restore"
    elif "is_archived" in changed:
        action = "archive" if getattr(obj, "is_archived", False) else "restore"
    return _row(obj.organization_id, action, entity, obj.id, _snapshot(obj, old=True), _snapshot(obj), None)


@event.listens_for(Session, "before_flush")
def _collect(session: Session, flush_context: Any, instances: Any) -> None:
    """Changes and deletes are written up before the flush, while the old values are known; creates after
    it, once they have their ids."""
    if session.info.get("audit_off"):
        return
    pending = session.info.setdefault("audit_pending", [])
    with session.no_autoflush:
        for obj in list(session.dirty):
            if type(obj).__name__ in AUDITED and (entry := _entry_for_change(session, obj, False)):
                pending.append(entry)
        for obj in list(session.deleted):
            if type(obj).__name__ in AUDITED and (entry := _entry_for_change(session, obj, True)):
                pending.append(entry)
    session.info.setdefault("audit_new", []).extend(o for o in session.new if type(o).__name__ in AUDITED)


@event.listens_for(Session, "after_flush")
def _write(session: Session, flush_context: Any) -> None:
    from app.models import AuditEntry

    pending: list[dict[str, Any]] = session.info.pop("audit_pending", [])
    news = session.info.pop("audit_new", [])
    for obj in news:
        spec = AUDITED[type(obj).__name__]
        # Inside after_flush a new row isn't marked persistent yet (that happens once the flush is finalised),
        # but its INSERT has run: it has its id. A row taken back out before the flush has none.
        state = inspect(obj)
        if state.dict.get("id") is not None and not state.deleted and not state.detached:
            pending.append(_row(obj.organization_id, "create", spec[0], obj.id, None, _snapshot(obj), None))
    if pending:
        session.connection().execute(insert(AuditEntry), pending)


@event.listens_for(Session, "after_rollback")
def _forget(session: Session) -> None:
    session.info.pop("audit_pending", None)
    session.info.pop("audit_new", None)


def latest(db: Session, organization_id: int, limit: int = 20) -> list[Any]:
    """Newest entries first (tests and the CLI)."""
    from app.models import AuditEntry

    return list(
        db.scalars(
            select(AuditEntry)
            .where(AuditEntry.organization_id == organization_id)
            .order_by(AuditEntry.id.desc())
            .limit(limit)
            .execution_options(skip_org_scope=True)
        )
    )
