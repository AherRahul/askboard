"""Personal API keys and the connections lists (plan 09 sections 3.7, 3.10, 3.15, 4.8, 4.14, 6.3 and 6.4).

- A key is `aidv_pat_` + 40 random characters, shown once with the ready Claude Code command and stored only as an
  HMAC. It always expires (7 to 90 days, never past the policy's `pat_max_days`), and its access and toolsets can
  be narrowed later, never widened: widening needs a new key.
- Making one needs Connect AI Clients, AI connectors on, and a one-time code ("Confirm it's you").
- The member sees their own keys and apps; a manager (`mcp.manage`) sees everyone's, ended ones too.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.envelope import ApiError
from app.core.mail import Mail, send_mail
from app.mcp import confirm, connections, grants, secrets, toolsets
from app.mcp.policy import Policy
from app.models import AiActivity, McpConnection, McpOAuthClient, User

MAX_ACTIVE_KEYS = 20
NAME_MAX = 80
EXPIRY_CHOICES = (7, 30, 60, 90)

CONNECTORS_OFF = "AI connectors are off for this workspace."
NO_NAME = "Give the key a name."
NAME_TOO_LONG = f"Use at most {NAME_MAX} characters."
TOO_MANY_KEYS = f"You have {MAX_ACTIVE_KEYS} keys. Revoke one you don't use before making another."
CANNOT_WIDEN = "A key can only be narrowed. Make a new key for more."
ALREADY_ENDED = "This connection has already stopped."
NOT_FOUND = "We couldn't find that connection."


def max_days_message(cap: int) -> str:
    return f"This workspace allows keys for up to {cap} days."


def claude_code_command(mcp_url: str, key: str) -> str:
    """The Setup tab's command with the real key (3.9); the label `dataviz` is only a local name."""
    return f'claude mcp add --transport http askboard {mcp_url} \\\n  --header "Authorization: Bearer {key}"'


# --- Shapes ---------------------------------------------------------------------------------------------------


def _client(db: Session, row: McpConnection) -> dict[str, Any] | None:
    """The AI app behind the row: the signed-in app, or for a key the client it was last used from (if seen)."""
    name = connections.client_name(db, row)
    if row.kind == "oauth":
        if name is None and row.oauth_client_id is not None:
            client = db.get(McpOAuthClient, row.oauth_client_id)
            name = client.name if client is not None else None
        return {"name": name or row.name, "family": row.client_family or "other"}
    return {"name": name, "family": None} if name else None


def out(db: Session, row: McpConnection, *, admin: bool = False, calls: int = 0) -> dict[str, Any]:
    """One row of `GET /mcp/connections` (6.3)."""
    found: dict[str, Any] = {
        "id": row.id,
        "kind": row.kind,
        "name": row.name,
        "key_prefix": row.key_prefix,
        "client": _client(db, row),
        "access": toolsets.ordered_levels(row.access),
        "toolsets": toolsets.ordered(row.toolsets),
        "created_at": row.created_at,
        "last_used_at": row.last_used_at,
        "expires_at": row.expires_at,
        "ended_at": row.ended_at,
        "ended_reason": row.ended_reason,
        "ended_by": _person(db, row.ended_by),
    }
    if admin:
        found["user"] = _person(db, row.user_id)
        found["last_ip"] = str(row.last_ip) if row.last_ip is not None else None
        found["calls_30d"] = calls
    return found


def _person(db: Session, user_id: int | None) -> dict[str, Any] | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None:
        return None
    return {"id": user.id, "name": f"{user.first_name} {user.last_name}".strip(), "email": user.email}


# --- Listing --------------------------------------------------------------------------------------------------


def _calls_30d(db: Session, organization_id: int, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    since = clock.now() - timedelta(days=30)
    rows = db.execute(
        select(AiActivity.connection_id, func.count())
        .where(
            AiActivity.organization_id == organization_id,
            AiActivity.connection_id.in_(ids),
            AiActivity.kind == "tool_call",
            AiActivity.created_at >= since,
        )
        .group_by(AiActivity.connection_id)
    ).all()
    return {int(cid): int(n) for cid, n in rows if cid is not None}


def listing(
    db: Session,
    organization_id: int,
    user_id: int,
    *,
    everyone: bool,
    include_ended: bool,
    kind: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The member's own connections (newest first), or for a manager everyone's: active first by last use, then
    ended ones by when they ended (3.15). Expired-but-not-yet-swept rows count as ended."""
    now = clock.now()
    query = select(McpConnection).where(McpConnection.organization_id == organization_id)
    if not everyone:
        query = query.where(McpConnection.user_id == user_id)
    if kind in ("personal_key", "oauth"):
        query = query.where(McpConnection.kind == kind)
    active = McpConnection.ended_at.is_(None) & (McpConnection.expires_at > now)
    if not include_ended:
        query = query.where(active)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    if everyone:
        query = query.order_by(
            active.desc(),
            McpConnection.last_used_at.desc().nulls_last(),
            McpConnection.ended_at.desc().nulls_last(),
            McpConnection.id.desc(),
        )
    else:
        query = query.order_by(McpConnection.created_at.desc(), McpConnection.id.desc())
    rows = list(db.scalars(query.offset((page - 1) * page_size).limit(page_size)))
    calls = _calls_30d(db, organization_id, [r.id for r in rows]) if everyone else {}
    data = [out(db, r, admin=everyone, calls=calls.get(r.id, 0)) for r in rows]
    meta: dict[str, Any] = {"page": page, "page_size": page_size, "total": total}
    if everyone:
        live = select(McpConnection).where(McpConnection.organization_id == organization_id, active).subquery()
        meta["active"] = int(db.scalar(select(func.count()).select_from(live)) or 0)
        meta["members"] = int(db.scalar(select(func.count(func.distinct(live.c.user_id)))) or 0)
    return data, meta


def find(db: Session, organization_id: int, connection_id: int) -> McpConnection:
    row = db.get(McpConnection, connection_id)
    if row is None or row.organization_id != organization_id:
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


# --- Creating, narrowing and ending -----------------------------------------------------------------------------


def _check_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned:
        raise ApiError(422, "validation_error", NO_NAME, {"fields": {"name": NO_NAME}})
    if len(cleaned) > NAME_MAX:
        raise ApiError(422, "validation_error", NAME_TOO_LONG, {"fields": {"name": NAME_TOO_LONG}})
    return cleaned


def create_key(
    db: Session,
    *,
    policy: Policy,
    user: User,
    rights: set[str],
    mcp_url: str,
    name: str,
    expires_in_days: int,
    access: list[str],
    chosen_toolsets: list[str],
    code: str | None,
) -> tuple[McpConnection, str, str]:
    """Make a key (6.4). Everything is checked before the code is used, so a typo elsewhere doesn't burn it. The
    caller commits. Returns the row, the key (shown once) and the Claude Code command."""
    if not policy.enabled:
        raise ApiError(409, "connectors_off", CONNECTORS_OFF)
    cleaned = _check_name(name)
    if not 1 <= expires_in_days <= policy.pat_max_days:
        message = max_days_message(policy.pat_max_days)
        raise ApiError(422, "validation_error", message, {"fields": {"expires_in_days": message}})
    levels, sets = grants.check_choice(policy, rights, access, chosen_toolsets, None)
    now = clock.now()
    active = db.scalar(
        select(func.count()).where(
            McpConnection.organization_id == policy.organization_id,
            McpConnection.user_id == user.id,
            McpConnection.kind == "personal_key",
            McpConnection.ended_at.is_(None),
            McpConnection.expires_at > now,
        )
    )
    if int(active or 0) >= MAX_ACTIVE_KEYS:
        raise ApiError(409, "too_many_keys", TOO_MANY_KEYS)
    code_id = confirm.check(db, user, policy.organization_id, "api_key", code)
    key = secrets.new_secret(secrets.PAT_PREFIX)
    row = McpConnection(
        organization_id=policy.organization_id,
        user_id=user.id,
        kind="personal_key",
        name=cleaned,
        key_prefix=secrets.display_prefix(key),
        key_hash=secrets.fingerprint(key),
        access=levels,
        toolsets=sets,
        expires_at=now + timedelta(days=expires_in_days),
        verification_code_id=code_id,
    )
    db.add(row)
    db.flush()
    connections.record_event(
        db,
        row,
        "Created a personal key",
        actor_user_id=user.id,
        arguments={"name": cleaned, "access": levels, "toolsets": sets, "expires_in_days": expires_in_days},
    )
    audit.write(
        db,
        organization_id=policy.organization_id,
        action="mcp.key.create",
        entity_type="mcp_connection",
        entity_id=row.id,
        after={"name": cleaned, "access": levels, "toolsets": sets, "expires_at": row.expires_at.isoformat()},
    )
    return row, key, claude_code_command(mcp_url, key)


def narrow(db: Session, row: McpConnection, user_id: int, access: list[str] | None, chosen: list[str] | None) -> None:
    """Edit key (3.7): untick only. Read and Core always stay. The caller commits."""
    if row.user_id != user_id:
        raise ApiError(404, "not_found", NOT_FOUND)
    if row.ended_at is not None or row.expires_at <= clock.now():
        raise ApiError(409, "already_ended", ALREADY_ENDED)
    before = {"access": list(row.access), "toolsets": list(row.toolsets)}
    if access is not None:
        wanted = set(access) | {"read"}
        if not wanted <= set(row.access):
            raise ApiError(422, "cannot_widen", CANNOT_WIDEN, {"field": "access"})
        row.access = toolsets.ordered_levels(wanted)
    if chosen is not None:
        wanted = set(chosen) | {"core"}
        if not wanted <= set(row.toolsets):
            raise ApiError(422, "cannot_widen", CANNOT_WIDEN, {"field": "toolsets"})
        row.toolsets = toolsets.ordered(wanted)
    after = {"access": list(row.access), "toolsets": list(row.toolsets)}
    if after != before:
        summary = "Changed a personal key" if row.kind == "personal_key" else f"Changed {row.name}"
        connections.record_event(db, row, summary, actor_user_id=user_id, arguments={"before": before, "after": after})
        audit.write(
            db,
            organization_id=row.organization_id,
            action="mcp.key.update",
            entity_type="mcp_connection",
            entity_id=row.id,
            before=before,
            after=after,
        )
    db.flush()


def stop(db: Session, row: McpConnection, actor: User, *, manager: bool, workspace: str) -> str:
    """Revoke a key, disconnect an app, or (a manager) revoke anyone's. Returns the toast text. The caller
    commits."""
    own = row.user_id == actor.id
    if not own and not manager:
        raise ApiError(404, "not_found", NOT_FOUND)
    if row.ended_at is not None or row.expires_at <= clock.now():
        raise ApiError(409, "already_ended", ALREADY_ENDED)
    own_reason = "revoked" if row.kind == "personal_key" else "disconnected"
    reason = own_reason if own else "revoked_by_admin"
    connections.end(db, row, reason, actor.id)
    if reason == "disconnected":
        client = (_client(db, row) or {}).get("name") or row.name
        return f"Disconnected {client}. It's signed out now."
    if reason == "revoked_by_admin":
        _tell_member(db, row, workspace)
    return f'Revoked "{row.name}". Clients using it stop working now.'


def _tell_member(db: Session, row: McpConnection, workspace: str) -> None:
    """Emails the member that an admin stopped their AI connection (3.15)."""
    from html import escape

    member = db.get(User, row.user_id)
    if member is None:
        return
    subject = f'An admin stopped your AI connection "{row.name}"'
    text = (
        f'Hi {member.first_name},\n\nAn admin of {workspace} stopped your AI connection "{row.name}". '
        "Clients using it can't reach the workspace any more. Ask your admin if you need it back."
    )
    html = "".join(f"<p>{escape(p)}</p>" for p in text.split("\n\n"))
    send_mail(Mail(to=member.email, subject=subject, text=text, html=html, meta={"kind": "mcp_revoked"}))
