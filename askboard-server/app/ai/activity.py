"""AI Activity rows (plan 08 section 4.16): every tool call, approval decision, undo, AI connection event and AI
settings change. The list endpoint lives with the approvals and undo API; this module only writes rows.

Arguments are stored as the AI sent them, with secrets (keys, passwords, tokens) replaced by "•••". Rows and
file contents never come here: tools take codes and questions, not data.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AiActivity

KINDS = ("tool_call", "undo", "approval", "connection", "settings")
RESULTS = ("ok", "refused", "error", "needs_approval")
THROUGH_LABELS = {"insight_ai": "Ask AI", "mcp": "An AI connector (MCP)"}

MASK = "•••"
_SECRET_WORDS = (
    "password",
    "passphrase",
    "secret",
    "token",
    "api_key",
    "apikey",
    "access_key",
    "private_key",
    "credential",
    "authorization",
)
_MAX_STRING = 4000  # a longer argument (pasted SQL, a long description) is cut, with a note


def is_secret(key: object) -> bool:
    lowered = str(key).lower()
    return any(word in lowered for word in _SECRET_WORDS)


def redact(value: Any) -> Any:
    """A copy with secret values masked and very long strings cut."""
    if isinstance(value, dict):
        return {k: (MASK if is_secret(k) and v not in (None, "") else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str) and len(value) > _MAX_STRING:
        return value[:_MAX_STRING] + f"... ({len(value) - _MAX_STRING:,} more characters)"
    return value


def record(
    db: Session,
    *,
    organization_id: int,
    kind: str,
    result: str,
    summary: str,
    through: str = "insight_ai",
    user_id: int | None = None,
    actor_user_id: int | None = None,
    tool: str | None = None,
    arguments: dict[str, Any] | None = None,
    reason: str | None = None,
    conversation_id: int | None = None,
    message_id: int | None = None,
    approval_id: int | None = None,
    connection_id: int | None = None,
    client_label: str | None = None,
    duration_ms: int | None = None,
) -> AiActivity:
    """Add one row in the caller's transaction (flushed, so its id is known). The caller commits."""
    if kind not in KINDS or result not in RESULTS:
        raise ValueError(f"unknown AI log kind or result: {kind}, {result}")
    row = AiActivity(
        organization_id=organization_id,
        kind=kind,
        result=result,
        user_id=user_id,
        actor_user_id=actor_user_id,
        through=through,
        connection_id=connection_id,
        client_label=client_label,
        tool=tool,
        summary=summary[:400],
        arguments=redact(arguments) if arguments is not None else None,
        reason=reason,
        conversation_id=conversation_id,
        message_id=message_id,
        approval_id=approval_id,
        duration_ms=duration_ms,
    )
    db.add(row)
    db.flush()
    return row
