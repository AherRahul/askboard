"""AI proposals (plan 08 sections 3.9, 5.7 and 6.6): a chart, dataset or dashboard the AI shows without saving.

`propose_chart`, `propose_dataset` and `propose_dashboard` store an `ai_proposals` row with the arguments the
matching write tool takes (codes, as the model gave them) and put a proposal card in the chat. "Save chart",
"Create dataset" and "Add dashboard" (`POST /ai/proposals/{id}/save`) then run that write tool through
`run_tool` for the member, with their rights now:

- `create_chart` and `create_dataset` save straight away (or ask first when the workspace rule says so);
- `build_dashboard` always asks first, so "Add dashboard" answers with the approval to open.

A proposal belongs to a chat message (`message_id` is required), so a tool call made outside a conversation
(phase 09's AI clients) shows the proposal without storing it.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.ai.tools.base import Caller, ToolContext
from app.core.envelope import ApiError
from app.models import AiConversation, AiMessage, AiProposal, Dashboard

if TYPE_CHECKING:
    from app.api.deps import Auth

# The write tool each kind of proposal saves through.
SAVE_TOOLS = {"chart": "create_chart", "dataset": "create_dataset", "dashboard": "build_dashboard"}
NOT_FOUND = "This proposal doesn't exist."
ALREADY_SAVED = "This proposal was already saved."
WAITING = "This proposal is already waiting for your approval."


def store(ctx: ToolContext, kind: str, spec: dict[str, Any]) -> AiProposal | None:
    """Keep the proposal for its Save button; None outside a chat message."""
    if ctx.caller.message_id is None:
        return None
    row = AiProposal(organization_id=ctx.organization_id, message_id=ctx.caller.message_id, kind=kind, spec=spec)
    ctx.db.add(row)
    ctx.db.flush()
    return row


def block(
    ctx: ToolContext,
    row: AiProposal | None,
    *,
    kind: str,
    title: str,
    spec: dict[str, Any],
    valid: bool,
    problems: list[dict[str, Any]],
    preview: dict[str, Any] | None,
    **extra: Any,
) -> dict[str, Any]:
    """The proposal card (brief contract 6)."""
    return {
        "type": "proposal",
        "proposal": ctx.code("proposal", row.id) if row is not None else None,
        "proposal_id": row.id if row is not None else None,
        "kind": kind,
        "title": title,
        "spec": spec,
        "valid": valid,
        "problems": problems,
        "preview": preview,
        **extra,
    }


def entity_url(db: Session, kind: str, entity_id: int) -> str:
    """The app path of a saved item."""
    if kind == "chart":
        return f"/app/charts/{entity_id}/edit"
    if kind == "dataset":
        return f"/app/datasets/{entity_id}"
    board = db.get(Dashboard, entity_id)
    return f"/app/dashboards/{board.slug}" if board is not None else "/app/dashboards"


def _owned(db: Session, auth: Auth, proposal_id: int) -> tuple[AiProposal, AiConversation]:
    """The proposal, if it is in one of the member's own conversations (a shared chat's readers can't save)."""
    row = db.get(AiProposal, proposal_id)
    message = db.get(AiMessage, row.message_id) if row is not None else None
    conversation = db.get(AiConversation, message.conversation_id) if message is not None else None
    if row is None or conversation is None or conversation.created_by != auth.user.id:
        raise ApiError(404, "not_found", NOT_FOUND)
    return row, conversation


def save(db: Session, auth: Auth, proposal_id: int) -> dict[str, Any]:
    """`POST /ai/proposals/{id}/save` (6.6)."""
    from app.ai.tools.runner import run_tool

    row, conversation = _owned(db, auth, proposal_id)
    if row.status == "saved":
        raise ApiError(409, "already_saved", ALREADY_SAVED)
    if row.status == "waiting":
        raise ApiError(409, "approval_pending", WAITING)
    caller = Caller(
        organization_id=row.organization_id,
        user_id=auth.user.id,
        session_id=auth.session.id or None,
        conversation_id=conversation.id,
        message_id=row.message_id,
        scope_connection_id=conversation.scope_connection_id,
    )
    done = run_tool(caller, SAVE_TOOLS[row.kind], dict(row.spec or {}), offered=None)
    body = json.loads(done.content) if done.content else {}
    if done.outcome == "needs_approval" and done.result is not None and done.result.approval:
        row.status = "waiting"
        row.approval_id = int(done.result.approval["approval_id"])
        db.commit()
        return {
            "status": "needs_approval",
            "approval_url": done.result.approval["approval_url"],
            "expires_at": done.result.approval["expires_at"],
        }
    if done.outcome == "ok":
        changes = [b for b in done.blocks if b.get("type") == "change" and b.get("action") == "create"]
        entity = changes[0]["entity"] if changes else None
        row.status = "saved"
        row.entity_id = int(entity["id"]) if entity else None
        db.commit()
        kind = str(entity["type"]) if entity else row.kind
        entity_id = int(entity["id"]) if entity else 0
        return {"status": "saved", "entity": {"type": kind, "id": entity_id, "url": entity_url(db, kind, entity_id)}}
    found = body if isinstance(body, dict) else {}
    message = str(found.get("message") or "This proposal can't be saved.")
    if found.get("error") == "forbidden":
        raise ApiError(403, "forbidden", message)  # the right to save it (or to use Insight AI) is gone
    raise ApiError(422, "validation_error", message, {"problems": found.get("problems")})
