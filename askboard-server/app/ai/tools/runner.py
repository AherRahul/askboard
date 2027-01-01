"""Running one tool call (plan 08 sections 4.2, 4.5, 4.9 and 4.16).

`run_tool` is what the Insight AI loop, an approval being carried out, and phase 09's MCP server call. It is
synchronous: the loop runs it in a worker thread (`asyncio.to_thread`), several at once for read tools, and
each call opens its own database session. Every call, whatever happens:

1. rebuilds the member's rights in that session ("with your permissions" at that moment);
2. checks the tool is offered to them now (rights, features, settings) and was offered in this conversation;
3. validates the input against the tool's model (eager input streaming means the API did not);
4. runs the handler, and on success records its changes in `ai_actions` for undo;
5. writes one AI Activity row and one `ai.tool_call` audit row, in the same transaction.
"""

from __future__ import annotations

import contextvars
import json
import time
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai import activity
from app.ai.codes import signer_for
from app.ai.tools import registry
from app.ai.tools.base import (
    EXTRA_GROUPS,
    Caller,
    OfferContext,
    Outcome,
    ToolContext,
    ToolError,
    ToolResult,
    ToolSpec,
    fit_content,
    to_json,
)
from app.api.deps import Auth
from app.core import audit
from app.core.envelope import ApiError
from app.core.logging import get_logger
from app.db import new_session
from app.models import AiAction, AiApproval, AiConversation, User, UserSession
from app.services import sessions
from app.services import workspace as ws
from app.services.accounts import access_for, membership_in

log = get_logger("dataviz.ai.tools")

SESSION_ENDED = "Your session ended. Sign in again to continue."
NO_ACCESS = "You no longer have access to this workspace."
# Undo button texts by what the AI did (4.9). No entry: no button.
UNDO_LABELS = {
    "create": "Delete it",
    "update": "Put it back",
    "delete": "Restore it",
    "restore": "Put it back",
    "publish": "Unpublish it",
    "schedule": "Delete it",
}
FAILED = "Something went wrong running this tool."


@dataclass
class ToolOutcome:
    """One finished call: the tool_result for the model and what the chat and How I got this need."""

    tool: str
    tool_use_id: str | None
    outcome: Outcome
    content: str  # the tool_result text (JSON)
    result: ToolResult | None  # None when nothing ran
    activity_id: int | None
    duration_ms: int
    # The chat blocks: the handler's, then one "change" card per AI change recorded (its id exists only now).
    blocks: list[dict[str, Any]] = field(default_factory=list)

    @property
    def is_error(self) -> bool:
        return self.outcome in ("refused", "error")

    def tool_result_block(self) -> dict[str, Any]:
        block: dict[str, Any] = {"type": "tool_result", "tool_use_id": self.tool_use_id, "content": self.content}
        if self.is_error:
            block["is_error"] = True
        return block


@contextmanager
def org_session(organization_id: int) -> Iterator[Session]:
    """A session scoped to one workspace, outside any request."""
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        yield db
    finally:
        db.close()


def build_auth(db: Session, caller: Caller) -> tuple[Auth | None, str]:
    """The member's rights right now, or None and why they can't act."""
    user = db.get(User, caller.user_id)
    if user is None or not user.is_active:
        return None, NO_ACCESS
    info = membership_in(db, user.id, caller.organization_id)
    if info is None:
        return None, NO_ACCESS
    if info.organization.is_suspended:
        return None, "This workspace is suspended. Contact your admin."
    # An empty id means "no browser session" (an Auth built outside a request, like chat's), same as None.
    if caller.session_id:
        session_row = db.get(UserSession, caller.session_id)
        if session_row is None or not sessions.is_live(session_row):
            return None, SESSION_ENDED
    else:
        # Phase 09's MCP clients act through a personal key, not a browser session.
        session_row = UserSession(id="", user_id=user.id, organization_id=caller.organization_id)
    found = access_for(db, info)
    return Auth(session=session_row, user=user, membership=info, permissions=sorted(found.codes), access=found), ""


def raw_sql_mode(db: Session, organization_id: int, through: str = "insight_ai") -> str:
    """Insight AI's own Raw SQL access setting (off, policy_gated, always), or for AI clients the AI connectors
    policy's (off or policy_gated: AI clients never get unrestricted raw SQL, plan 09 3.12)."""
    if through == "mcp":
        from app.mcp import policy  # phase 09; loaded when used

        return policy.read(db, organization_id).raw_sql_mode
    return str(ws.get_value(db, organization_id, "insight_ai_raw_sql"))


def write_policy(db: Session, organization_id: int) -> str:
    """ "When an AI creates or changes something" (plan 09 3.12): drafts_direct or approval_required. It is the
    AI connectors policy's setting and applies to Insight AI too, since both follow one set of tools and rules."""
    from app.mcp import policy

    return policy.read(db, organization_id).write_policy


def offer_context(db: Session, auth: Auth, through: str, conversation_id: int | None = None) -> OfferContext:
    """`conversation_id`: an Insight AI conversation, whose chosen documents decide whether search_documents is
    offered (plan 13 section 4.9)."""
    document_ids: tuple[int, ...] = ()
    if conversation_id is not None and through == "insight_ai":
        conv = db.get(AiConversation, conversation_id)
        document_ids = tuple(conv.document_ids or ()) if conv is not None else ()
    return OfferContext(
        auth=auth,
        through=through,
        raw_sql=raw_sql_mode(db, auth.org_id, through),
        built_phases=registry.BUILT_PHASES,
        document_ids=document_ids,
    )


def _error(code: str, message: str) -> str:
    return to_json({"error": code, "message": message})


def run_tool(
    caller: Caller,
    name: str,
    raw_input: Any,
    *,
    tool_use_id: str | None = None,
    offered: Collection[str] | None = None,
) -> ToolOutcome:
    """Run one tool call for `caller`. `offered` is the set of tool names sent to
    the model in this conversation (None: skip that check, for approvals and MCP, which check offering alone)."""
    # A copy of the context: the audit actor and log fields set for this call don't leak into the caller's.
    return contextvars.copy_context().run(_run, caller, name, raw_input, tool_use_id, offered)


def _run(
    caller: Caller, name: str, raw_input: Any, tool_use_id: str | None, offered: Collection[str] | None
) -> ToolOutcome:
    started = time.monotonic()
    arguments: dict[str, Any] = raw_input if isinstance(raw_input, dict) else {"input": raw_input}
    with org_session(caller.organization_id) as db:
        outcome: Outcome
        result: ToolResult | None = None
        spec = registry.get(name)
        auth: Auth | None = None
        if spec is None:
            outcome, content = "refused", _error("unknown_tool", f'There is no tool called "{name}".')
        elif offered is not None and name not in offered:
            hint = " Ask for it with request_tools first." if spec.group in EXTRA_GROUPS else ""
            outcome, content = "refused", _error("not_offered", f"This tool wasn't offered in this conversation.{hint}")
        else:
            auth, why = build_auth(db, caller)
            if auth is None:
                outcome, content = "refused", _error("forbidden", why)
            else:
                db.info["auth"] = auth
                full_name = f"{auth.user.first_name} {auth.user.last_name}".strip()
                audit.set_actor(auth.user.id, auth.user.email, full_name, actor_type="ai")
                reason = registry.offer_reason(spec, offer_context(db, auth, caller.through, caller.conversation_id))
                if reason is None and caller.through == "mcp":
                    from app.mcp import gate  # phase 09: the connection, the policy and the three layers

                    reason = gate.tool_reason(db, auth, caller, spec)
                if reason is not None:
                    outcome, content = "refused", _error("forbidden", reason)
                else:
                    outcome, content, result = _call(db, caller, spec, auth, arguments, tool_use_id)
        duration = int((time.monotonic() - started) * 1000)
        activity_id, changes = _record(db, caller, name, arguments, outcome, content, result, auth, duration)
    blocks = list(result.ui_blocks) if result is not None else []
    blocks += [change_block(c) for c in changes]
    return ToolOutcome(name, tool_use_id, outcome, content, result, activity_id, duration, blocks)


def change_block(row: AiAction) -> dict[str, Any]:
    """The chat's "change done" card (3.9) for one AI change."""
    label = UNDO_LABELS.get(row.action) if row.undoable else None
    return {
        "type": "change",
        "change_id": row.id,
        "action": row.action,
        "summary": row.summary,
        "entity": {"type": row.entity_type, "id": row.entity_id, "name": row.entity_name},
        "undo_label": label,
        "undoable": label is not None,
    }


def _call(
    db: Session, caller: Caller, spec: ToolSpec, auth: Auth, arguments: dict[str, Any], tool_use_id: str | None
) -> tuple[Outcome, str, ToolResult | None]:
    try:
        args = spec.input_model.model_validate(arguments)
    except ValidationError as exc:
        problems = [
            {"field": ".".join(str(p) for p in err["loc"]) or "(input)", "message": err["msg"]}
            for err in exc.errors(include_url=False)
        ]
        body = {"error": "invalid_input", "message": "The input isn't valid.", "problems": problems}
        return "error", to_json(body), None
    ctx = ToolContext(
        db=db,
        auth=auth,
        caller=caller,
        signer=signer_for(caller.organization_id),
        spec=spec,
        raw_sql=raw_sql_mode(db, caller.organization_id, caller.through),
        write_policy=write_policy(db, caller.organization_id),
        tool_use_id=tool_use_id,
    )
    try:
        result: ToolResult = spec.handler(ctx, args)
    except ToolError as exc:
        db.rollback()
        return exc.outcome, _error(exc.code, exc.message), None
    except ApiError as exc:  # a service function said no (403, 404, 409, 422) or failed
        db.rollback()
        return ("refused" if exc.status < 500 else "error"), _error(exc.code, exc.message), None
    except Exception:
        db.rollback()
        log.exception("ai.tool_failed", tool=spec.name, organization_id=caller.organization_id)
        return "error", _error("tool_failed", FAILED), None
    if result.refusal is not None:
        body = result.content if result.content is not None else {"error": "refused", "message": result.refusal}
        return "refused", fit_content(body), result
    outcome: Outcome = "needs_approval" if result.approval is not None else "ok"
    return outcome, fit_content(result.content), result


def _record(
    db: Session,
    caller: Caller,
    name: str,
    arguments: dict[str, Any],
    outcome: Outcome,
    content: str,
    result: ToolResult | None,
    auth: Auth | None,
    duration_ms: int,
) -> tuple[int | None, list[AiAction]]:
    """The AI Activity row, the audit row and the AI changes, committed together. Never raises: the call's own
    work is already done (or rolled back)."""
    try:
        reason = None
        if outcome in ("refused", "error"):
            reason = result.refusal if result is not None and result.refusal else _message_of(content)
        row = activity.record(
            db,
            organization_id=caller.organization_id,
            kind="tool_call",
            result=outcome,
            summary=(result.summary if result is not None and result.summary else f"Called {name}"),
            through=caller.through,
            user_id=caller.user_id,
            tool=name,
            arguments=arguments,
            reason=reason,
            conversation_id=caller.conversation_id,
            message_id=caller.message_id,
            approval_id=caller.approval_id,
            connection_id=caller.connection_id,
            client_label=caller.client_label,
            duration_ms=duration_ms,
        )
        actions: list[AiAction] = []
        if result is not None and outcome == "ok":
            for change in result.changes:
                actions.append(
                    AiAction(
                        organization_id=caller.organization_id,
                        user_id=caller.user_id,
                        through=caller.through,
                        connection_id=caller.connection_id,
                        client_label=caller.client_label,
                        activity_id=row.id,
                        approval_id=caller.approval_id,
                        action=change.action,
                        entity_type=change.entity_type,
                        entity_id=change.entity_id,
                        entity_name=change.entity_name[:300],
                        summary=change.summary[:400],
                        before=change.before,
                        after=change.after,
                        after_fingerprint=change.after_fingerprint,
                        undoable=change.undoable,
                    )
                )
            db.add_all(actions)
        if result is not None and result.approval is not None and result.approval.get("approval_id"):
            approval = db.get(AiApproval, result.approval["approval_id"])
            if approval is not None:
                approval.activity_id = row.id
        user = auth.user if auth is not None else db.get(User, caller.user_id)
        actor: dict[str, Any] = {"user_id": caller.user_id, "actor_type": "ai"}
        if user is not None:
            actor.update(email=user.email, name=f"{user.first_name} {user.last_name}".strip())
        audit.write(
            db,
            organization_id=caller.organization_id,
            action="ai.tool_call",
            entity_type="ai_tool_call",
            entity_id=row.id,
            after={"tool": name, "result": outcome, "through": caller.through},
            actor=actor,
        )
        db.commit()
        return row.id, actions
    except Exception:
        db.rollback()
        log.exception("ai.activity_failed", tool=name, organization_id=caller.organization_id)
        return None, []


def _message_of(content: str) -> str | None:
    try:
        found = json.loads(content)
    except ValueError:
        return None
    return found.get("message") if isinstance(found, dict) else None
