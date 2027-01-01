"""AI connections shared by keys, OAuth sign-in and the jobs (plan 09 sections 4.14 and 4.15): how a connection is
labelled in AI Activity, how it ends, and the records each event leaves.

A connection ends by setting `ended_at` and `ended_reason`; its OAuth tokens are revoked with it. Nothing else is
deleted. Pausing things (the kill switch, Workspace features, a toolset turned off) never ends a connection.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.ai import activity
from app.core import audit, clock
from app.core.redis import get_redis
from app.models import McpConnection, McpOAuthClient, McpToken, User, WorkspacePreferences

# The client name an AI client last sent in `initialize` (Claude Code, Cursor...), kept per connection so AI
# Activity can say which client a personal key was used from.
SEEN_CLIENT_KEY = "mcp:client:{connection_id}"
SEEN_CLIENT_TTL = 90 * 24 * 3600

# "Claude", "ChatGPT", "Gemini" for the families; others use their registered name.
FAMILY_NAMES = {"claude": "Claude", "chatgpt": "ChatGPT", "gemini": "Gemini"}


def remember_client(connection_id: int, client_name: str | None) -> None:
    if client_name:
        get_redis().set(SEEN_CLIENT_KEY.format(connection_id=connection_id), client_name[:60], ex=SEEN_CLIENT_TTL)


def seen_client(connection_id: int) -> str | None:
    try:
        value = get_redis().get(SEEN_CLIENT_KEY.format(connection_id=connection_id))
    except Exception:  # Redis down: the label just leaves the client out
        return None
    if value is None:
        return None
    return value.decode() if isinstance(value, bytes) else str(value)


def calls_key(db: Session, organization_id: int, connection_id: int) -> str:
    """The daily tool call counter `mcp:calls:{connection}:{yyyymmdd}` (4.13), the day in the workspace's timezone."""
    prefs = db.get(WorkspacePreferences, organization_id)
    try:
        zone = ZoneInfo(prefs.timezone if prefs is not None else "UTC")
    except (KeyError, ValueError):
        zone = ZoneInfo("UTC")
    return f"mcp:calls:{connection_id}:{clock.now().astimezone(zone).strftime('%Y%m%d')}"


def used_today(db: Session, organization_id: int, connection_id: int) -> int:
    try:
        value = get_redis().get(calls_key(db, organization_id, connection_id))
    except Exception:
        return 0
    return int(value) if value else 0


def client_name(db: Session, row: McpConnection) -> str | None:
    """The AI app behind a connection: the OAuth client's name, or for a key the client it was last used from."""
    if row.kind == "oauth" and row.oauth_client_id is not None:
        client = db.get(McpOAuthClient, row.oauth_client_id)
        if client is not None:
            return client.name
        return FAMILY_NAMES.get(row.client_family or "")
    return seen_client(row.id)


def label(db: Session, row: McpConnection) -> str:
    """AI Activity's THROUGH text: "Claude Code · Claude Code on my laptop", or the connection's name alone."""
    client = client_name(db, row)
    if client and client != row.name:
        return f"{client} · {row.name}"
    return row.name


def _member_name(db: Session, user_id: int) -> str:
    user = db.get(User, user_id)
    if user is None:
        return "a member"
    return f"{user.first_name} {user.last_name}".strip() or user.email


def record_event(
    db: Session,
    row: McpConnection,
    summary: str,
    *,
    actor_user_id: int | None,
    result: str = "ok",
    reason: str | None = None,
    arguments: dict[str, Any] | None = None,
) -> None:
    """One `connection` row in AI Activity, in the caller's transaction."""
    activity.record(
        db,
        organization_id=row.organization_id,
        kind="connection",
        result=result,
        summary=summary,
        through="mcp",
        user_id=row.user_id,
        actor_user_id=actor_user_id,
        connection_id=row.id,
        client_label=label(db, row),
        reason=reason,
        arguments=arguments,
    )


def _end_summary(db: Session, row: McpConnection, reason: str) -> str:
    client = client_name(db, row) or row.name
    key = row.kind == "personal_key"
    texts = {
        "revoked": "Revoked a personal key" if key else f"Disconnected {client}",
        "disconnected": f"Disconnected {client}",
        "revoked_by_admin": f"Revoked {_member_name(db, row.user_id)}'s connection",
        "expired": "A personal key expired" if key else f"{client}'s sign-in expired",
        "signed_out": f"Signed out {client} (stay-signed-in time ended)",
        "token_reuse": f"Ended {client}: an old sign-in token was used again",
        "member_removed": "Ended a connection: the member was removed",
        "client_deleted": "Ended a connection: its OAuth client was deleted",
        "replaced": f"Replaced {client} with a new sign-in",
    }
    return texts.get(reason, "Ended a connection")


def end(db: Session, row: McpConnection, reason: str, ended_by: int | None) -> bool:
    """End one connection now: tokens revoked, AI Activity and audit rows written. False if it had already ended.
    The caller commits."""
    if row.ended_at is not None:
        return False
    now = clock.now()
    row.ended_at = now
    row.ended_reason = reason
    row.ended_by = ended_by
    db.execute(
        update(McpToken)
        .where(McpToken.connection_id == row.id, McpToken.revoked_at.is_(None))
        .values(revoked_at=now)
        .execution_options(synchronize_session=False)
    )
    record_event(db, row, _end_summary(db, row, reason), actor_user_id=ended_by, arguments={"reason": reason})
    by_owner_or_admin = reason in ("revoked", "revoked_by_admin")
    action = "mcp.key.revoke" if row.kind == "personal_key" and by_owner_or_admin else "mcp.connection.end"
    audit.write(
        db,
        organization_id=row.organization_id,
        action=action,
        entity_type="mcp_connection",
        entity_id=row.id,
        before={"name": row.name, "kind": row.kind},
        after={"ended_reason": reason},
        actor=audit.actor_for(db, ended_by),  # None: the request's person, or "system" in a job
    )
    db.flush()
    return True


def end_for_member(db: Session, organization_id: int, user_id: int, reason: str = "member_removed") -> int:
    """Phase 07's hook: a removed member, or one whose sign-in was turned off, loses every connection here."""
    rows = db.scalars(
        select(McpConnection).where(
            McpConnection.organization_id == organization_id,
            McpConnection.user_id == user_id,
            McpConnection.ended_at.is_(None),
        )
    ).all()
    return sum(1 for row in rows if end(db, row, reason, None))


# --- Jobs (4.13, 4.14) -------------------------------------------------------------------------------------------

KEEP_ENDED_DAYS = 90


def expire_due(db: Session) -> int:
    """Every 10 minutes, across workspaces: keys past their expiry end as `expired`, apps past their stay-signed-in
    time as `signed_out` (reads already treat them as ended). Commits."""
    rows = db.scalars(
        select(McpConnection)
        .where(McpConnection.ended_at.is_(None), McpConnection.expires_at <= clock.now())
        .execution_options(skip_org_scope=True)
    ).all()
    ended = 0
    for row in rows:
        reason = "expired" if row.kind == "personal_key" else "signed_out"
        ended += int(end(db, row, reason, None))
    db.commit()
    return ended


def purge(db: Session) -> dict[str, int]:
    """Nightly, across workspaces: connections ended more than 90 days ago (their tokens and codes go with them; AI
    Activity keeps its rows with the connection left blank) and AI client results past their 24 hours. Commits."""
    from app.models import AiResult

    now = clock.now()
    skip = {"skip_org_scope": True, "synchronize_session": False}
    old = db.execute(
        delete(McpConnection)
        .where(McpConnection.ended_at < now - timedelta(days=KEEP_ENDED_DAYS))
        .execution_options(**skip)
    )
    results = db.execute(
        delete(AiResult).where(AiResult.expires_at.is_not(None), AiResult.expires_at < now).execution_options(**skip)
    )
    db.commit()
    return {"connections": int(getattr(old, "rowcount", 0) or 0), "results": int(getattr(results, "rowcount", 0) or 0)}
