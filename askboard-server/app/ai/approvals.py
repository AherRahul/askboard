"""AI approvals (plan 08 sections 3.16, 4.8, 5.8 and 6.7): what a tool does when it must ask the member first.

A tool that must ask calls `request(...)`: it stores an `ai_approvals` row (the exact tool arguments, a title,
reasons, details, the buttons, and a fingerprint of every target) and returns the `needs_approval` content the
model reads plus an approval card for the chat. Nothing has happened yet.

The member then opens `/app/ai-approvals/{token}` (the token is 32 random bytes; only its SHA-256 is stored):

- **approve**: only the member the AI acted for; a request past its 30 minutes is `expired`; a target that changed
  since the AI asked makes it `cancelled` and nothing runs; otherwise the stored arguments run again through
  `run_tool` with the member's rights at that moment (`Caller.approval_id` set, so the tool doesn't ask again),
  and the result is stored (`approved`, or `failed` when the tool refused or broke);
- **reject**: `rejected`, nothing changes.

Each decision writes an AI Activity row of kind `approval`. A worker task marks pending rows past `expires_at` as
`expired` every minute, and every read treats them as expired anyway. `decision_notes` tells the next question in
the conversation what the member decided, so the AI knows whether a request went through and how it ended
(4.8).

AI clients (plan 09 sections 3.19 and 4.12): their `needs_approval` reply also carries the approval's code
(`apr_...`, for `check_action`) and speaks to the member; the page's "Requested by" line names the connection
(`requested_by.connection_label`, the AI Activity label "{client} · {connection name}"), and the approved run and
the decision rows keep that label.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, object_session

from app.ai import activity
from app.ai.tools.base import ToolContext, ToolResult
from app.config import get_settings
from app.core import clock
from app.core.envelope import ApiError, forbidden
from app.models import (
    AiActivity,
    AiApproval,
    AiProposal,
    Alert,
    Chart,
    Dashboard,
    McpConnection,
    Organization,
    Workflow,
)

if TYPE_CHECKING:
    from app.api.deps import Auth

LIFETIME = timedelta(minutes=30)
WAITING = "Waiting for the member's approval. Tell them to open the link; nothing has happened yet."
# What an AI client's model reads (plan 09 4.12): the member is the one in front of it.
MCP_WAITING = "Waiting for your approval. Open the link to approve or reject it; nothing has happened yet."
NOT_AVAILABLE = "This request isn't available to you."

# "Why this needs you" lines (4.8 table).
STRICT_REASON = "Your workspace asks before every AI change."
SENT_REASON = "Changes something a digest sends to other people."
ADD_REASON = "Adds a board to the workspace."
PUBLISH_REASON = "Makes it visible to everyone who can open boards."

# 409s of 6.7, with the page's texts (3.16).
EXPIRED = "This request expired. Ask the AI again if you still want it."
CANCELLED = (
    "Something changed after the AI asked, so nothing ran. Ask again and the AI will work from how things are now."
)
DECIDED = "This request was already decided."
DECIDED_STATUSES = ("approved", "rejected", "failed")

# Phase 10 adds the alerts and reports that send a chart or dashboard to people: (db, kind, id) -> recipients
# other than the member. Until then nothing is sent by a schedule, so nothing asks for that reason.
RecipientsFinder = Callable[[Session, str, int, int], list[str]]
SCHEDULE_RECIPIENTS: list[RecipientsFinder] = []


# --- When a tool must ask -----------------------------------------------------------------------------------------


def needs_policy_approval(ctx: ToolContext) -> bool:
    """A "Policy" write (4.6) asks first when the workspace rule says so, unless this is the approved run."""
    return ctx.write_policy == "approval_required" and not ctx.approved


def scheduled_recipients(db: Session, kind: str, item_id: int, user_id: int) -> list[str]:
    """People other than the member a report or alert sends this chart or dashboard to (phase 10; none yet)."""
    found: list[str] = []
    for finder in SCHEDULE_RECIPIENTS:
        found.extend(finder(db, kind, item_id, user_id))
    return found


def target_fingerprint(db: Session, kind: str, item_id: int) -> str:
    """What "the target changed" compares (4.8): a dashboard's version, a chart's last save; "gone" once deleted."""
    if kind == "dashboard":
        board = db.get(Dashboard, item_id)
        return "gone" if board is None or board.deleted_at is not None else f"v{board.version}"
    if kind == "chart":
        chart = db.get(Chart, item_id)
        return "gone" if chart is None else chart.updated_at.isoformat()
    if kind == "alert":  # alerts and reports (phase 10); their runs leave updated_at alone
        alert = db.get(Alert, item_id)
        return "gone" if alert is None else alert.updated_at.isoformat()
    if kind == "workflow":  # every save bumps the version; publishing, pausing and the schedule move updated_at
        workflow = db.get(Workflow, item_id)
        return "gone" if workflow is None else f"v{workflow.version}:{workflow.updated_at.isoformat()}"
    return ""


def target(db: Session, kind: str, item_id: int) -> dict[str, Any]:
    return {"type": kind, "id": item_id, "fingerprint": target_fingerprint(db, kind, item_id)}


# --- Creating a request ---------------------------------------------------------------------------------------------


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def page_url(db: Session, organization_id: int, token: str) -> str:
    organization = db.get(Organization, organization_id)
    slug = organization.slug if organization is not None else ""
    return f"{get_settings().workspace_url(slug)}/app/ai-approvals/{token}"


def request(
    ctx: ToolContext,
    arguments: dict[str, Any],
    *,
    title: str,
    reasons: list[str],
    summary: str = "",
    details: Iterable[dict[str, Any]] = (),
    buttons: str = "approve",
    targets: Iterable[dict[str, Any]] = (),
    preview: dict[str, Any] | None = None,
) -> ToolResult:
    """Store a pending approval for this exact call and answer `needs_approval` (4.8 "Creating an approval").

    `arguments` are the tool's input as given (codes, not ids): approving runs them again as they are.
    """
    token = secrets.token_urlsafe(32)  # 32 random bytes
    expires_at = clock.now() + LIFETIME
    row = AiApproval(
        organization_id=ctx.organization_id,
        token_hash=token_hash(token),
        user_id=ctx.user_id,
        through=ctx.caller.through,
        connection_id=ctx.caller.connection_id,
        conversation_id=ctx.caller.conversation_id,
        message_id=ctx.caller.message_id,
        tool=ctx.spec.name,
        arguments=arguments,
        title=title[:300],
        summary=summary,
        reasons=reasons,
        details=list(details),
        buttons=buttons,
        targets=list(targets),
        status="pending",
        expires_at=expires_at,
    )
    ctx.db.add(row)
    ctx.db.flush()
    url = page_url(ctx.db, ctx.organization_id, token)
    when = expires_at.isoformat()
    content: dict[str, Any] = {"status": "needs_approval", "approval_url": url, "expires_at": when, "message": WAITING}
    if ctx.caller.through == "mcp":  # plan 09 4.12: the code check_action takes, and words for the member
        content = {"status": "needs_approval", "approval": ctx.code("approval", row.id), "approval_url": url,
                   "expires_at": when, "message": MCP_WAITING}  # fmt: skip
    if preview is not None:
        content["preview"] = preview
    block = {
        "type": "approval",
        "approval_id": row.id,
        "token": token,
        "approval_url": url,
        "title": row.title,
        "expires_at": when,
        "status": "pending",
    }
    return ToolResult(
        content=content,
        ui_blocks=[block],
        approval={"approval_id": row.id, "approval_url": url, "expires_at": when},
        summary=f"Asked for approval: {row.title}"[:400],
    )


# --- Reading one ----------------------------------------------------------------------------------------------------


def _is_due(row: AiApproval, now: datetime) -> bool:
    return row.status == "pending" and row.expires_at <= now


def expire(db: Session, row: AiApproval) -> None:
    """A pending request past its 30 minutes: expired as of its deadline."""
    row.status = "expired"
    row.decided_at = row.expires_at
    _reopen_proposals_of(db, row)


def find(db: Session, auth: Auth, token: str) -> AiApproval:
    """The request behind a URL token, for the member the AI acted for only (404 for anyone else and unknown
    tokens). A pending one past its deadline is marked expired on the way."""
    row = db.scalar(select(AiApproval).where(AiApproval.token_hash == token_hash(token)))
    if row is None or row.user_id != auth.user.id:
        raise ApiError(404, "not_found", NOT_AVAILABLE)
    if _is_due(row, clock.now()):
        expire(db, row)
        db.commit()
    return row


def client_label(db: Session | None, row: AiApproval) -> str | None:
    """The AI connection that asked (plan 09 3.19, "Requested by An AI connector (MCP) · {connection name}"): the
    label its AI Activity row was written with, else the connection's own; None for Insight AI."""
    if row.through != "mcp" or db is None:
        return None
    if row.activity_id is not None:
        asked = db.get(AiActivity, row.activity_id)
        if asked is not None and asked.client_label:
            return asked.client_label
    if row.connection_id is not None:
        from app.mcp import connections  # phase 09; loaded when used

        found = db.get(McpConnection, row.connection_id)
        if found is not None:
            return connections.label(db, found)
    return None


def view(row: AiApproval) -> dict[str, Any]:
    """`GET /ai/approvals/{token}` (6.7)."""
    result = row.result
    if row.status == "failed" and result is None:
        result = {"message": row.error_message}
    return_url = f"/app/insight-ai/{row.conversation_id}" if row.conversation_id else "/app/home"
    requested_by: dict[str, Any] = {
        "through": row.through,
        "label": activity.THROUGH_LABELS.get(row.through, row.through),
    }
    if row.through == "mcp":  # plan 09 3.19: "An AI connector (MCP) · {connection name}"; Insight AI has none
        requested_by["connection_label"] = client_label(object_session(row), row)
    return {
        "id": row.id,
        "title": row.title,
        "summary": row.summary,
        "status": row.status,
        "tool": row.tool,
        "requested_by": requested_by,
        "requested_at": row.created_at,
        "reasons": list(row.reasons or []),
        "details": list(row.details or []),
        "exact_request": row.arguments,
        "buttons": row.buttons,
        "expires_at": row.expires_at,
        "decided_at": row.decided_at,
        "result": result,
        "error_message": row.error_message,
        "return_url": return_url,
    }


# --- Deciding -------------------------------------------------------------------------------------------------------


def _check_open(row: AiApproval) -> None:
    if row.status == "expired":
        raise ApiError(409, "approval_expired", EXPIRED)
    if row.status == "cancelled":
        raise ApiError(409, "approval_cancelled", CANCELLED)
    if row.status != "pending":
        raise ApiError(409, "approval_decided", DECIDED)


def _note(db: Session, row: AiApproval, auth: Auth, result: str, summary: str, reason: str | None = None) -> None:
    """The AI Activity row of one decision (kind `approval`)."""
    activity.record(
        db,
        organization_id=row.organization_id,
        kind="approval",
        result=result,
        summary=summary,
        through=row.through,
        user_id=row.user_id,
        actor_user_id=auth.user.id,
        tool=row.tool,
        reason=reason,
        conversation_id=row.conversation_id,
        message_id=row.message_id,
        approval_id=row.id,
        connection_id=row.connection_id,
        client_label=client_label(db, row),
    )


def _changed_targets(db: Session, row: AiApproval) -> bool:
    return any(
        target_fingerprint(db, str(t.get("type")), int(t.get("id") or 0)) != t.get("fingerprint")
        for t in row.targets or []
        if isinstance(t, dict)
    )


def _proposals_of(db: Session, row: AiApproval) -> list[AiProposal]:
    return list(db.scalars(select(AiProposal).where(AiProposal.approval_id == row.id)))


def _reopen_proposals_of(db: Session, row: AiApproval) -> None:
    """A proposal waiting on a request that ended without running can be tried again."""
    for proposal in _proposals_of(db, row):
        if proposal.status == "waiting":
            proposal.status = "open"


def offer_problem(db: Session, auth: Auth, row: AiApproval) -> str | None:
    """Why the member can't run this tool now (rights lost, feature off), or None."""
    from app.ai.tools import registry
    from app.ai.tools.runner import offer_context

    spec = registry.get(row.tool)
    if spec is None:
        return "This tool no longer exists."
    return registry.offer_reason(spec, offer_context(db, auth, row.through))


def reject(db: Session, auth: Auth, token: str) -> dict[str, Any]:
    row = find(db, auth, token)
    _check_open(row)
    taken = db.execute(
        update(AiApproval)
        .where(AiApproval.id == row.id, AiApproval.status == "pending")
        .values(status="rejected", decided_at=clock.now())
    )
    if getattr(taken, "rowcount", 0) != 1:
        db.rollback()
        raise ApiError(409, "approval_decided", DECIDED)
    db.refresh(row)
    _reopen_proposals_of(db, row)
    _note(db, row, auth, "refused", f'Rejected "{row.title}"'[:400], "Rejected - nothing was changed.")
    db.commit()
    return view(row)


def approve(db: Session, auth: Auth, token: str) -> dict[str, Any]:
    """Carry out the request with the member's rights now (4.8 lifecycle)."""
    from app.ai.tools.base import Caller
    from app.ai.tools.runner import run_tool

    row = find(db, auth, token)
    _check_open(row)
    if _changed_targets(db, row):
        row.status = "cancelled"
        row.decided_at = clock.now()
        _reopen_proposals_of(db, row)
        _note(db, row, auth, "refused", f'Cancelled "{row.title}"'[:400], CANCELLED)
        db.commit()
        raise ApiError(409, "approval_cancelled", CANCELLED)
    if offer_problem(db, auth, row) is not None:
        raise forbidden()  # stays pending: rights may come back before it expires
    # Take the request with a conditional update (no row lock held while the tool runs in its own session).
    taken = db.execute(
        update(AiApproval)
        .where(AiApproval.id == row.id, AiApproval.status == "pending")
        .values(status="approved", decided_at=clock.now())
    )
    if getattr(taken, "rowcount", 0) != 1:
        db.rollback()
        raise ApiError(409, "approval_decided", DECIDED)
    db.commit()

    caller = Caller(
        organization_id=row.organization_id,
        user_id=row.user_id,
        through="mcp" if row.through == "mcp" else "insight_ai",
        session_id=auth.session.id or None,
        connection_id=row.connection_id,
        client_label=client_label(db, row),
        conversation_id=row.conversation_id,
        message_id=row.message_id,
        approval_id=row.id,
    )
    done = run_tool(caller, row.tool, dict(row.arguments or {}), offered=None)
    db.refresh(row)
    body = _parsed(done.content)
    if done.outcome == "ok":
        changes = [b for b in done.blocks if b.get("type") == "change"]
        message = ". ".join(str(c["summary"]) for c in changes) + "." if changes else "Done."
        row.result = {"message": message, "content": body, "changes": changes}
        for proposal in _proposals_of(db, row):  # "Add dashboard" on a proposal card: now saved
            # The item of the proposal's own kind (a built dashboard also lists the charts it created first).
            made = next((c for c in changes if c["entity"]["type"] == proposal.kind), None)
            proposal.status = "saved"
            if made is not None:
                proposal.entity_id = int(made["entity"]["id"])
        _note(db, row, auth, "ok", f'Approved "{row.title}"'[:400])
    else:
        why = str(body.get("message") or "It couldn't be carried out.") if isinstance(body, dict) else str(body)
        row.status = "failed"
        row.error_message = why
        row.result = {"message": why}
        _reopen_proposals_of(db, row)
        _note(db, row, auth, "error", f'Approved "{row.title}", but it failed'[:400], why)
    db.commit()
    return view(row)


def _parsed(content: str) -> Any:
    try:
        return json.loads(content)
    except ValueError:
        return {"message": content}


# --- The expiry job and the next question's notes -----------------------------------------------------------------


def expire_due(db: Session) -> int:
    """Mark every pending request past its deadline as expired (the minute job; every workspace)."""
    now = clock.now()
    rows = list(
        db.scalars(
            select(AiApproval)
            .where(AiApproval.status == "pending", AiApproval.expires_at <= now)
            .execution_options(skip_org_scope=True)
        )
    )
    for row in rows:
        expire(db, row)
    db.commit()
    return len(rows)


def decision_notes(db: Session, organization_id: int, conversation_id: int, after: datetime | None) -> list[str]:
    """One sentence per request of this conversation decided since `after` (brief contract 3), oldest first, for
    the mid-conversation system message of the next question (4.8)."""
    now = clock.now()
    pending = db.scalars(
        select(AiApproval).where(
            AiApproval.organization_id == organization_id,
            AiApproval.conversation_id == conversation_id,
            AiApproval.status == "pending",
            AiApproval.expires_at <= now,
        )
    )
    due = list(pending)
    for row in due:
        expire(db, row)
    if due:
        db.commit()
    stmt = select(AiApproval).where(
        AiApproval.organization_id == organization_id,
        AiApproval.conversation_id == conversation_id,
        AiApproval.status != "pending",
        AiApproval.decided_at.is_not(None),
    )
    if after is not None:
        stmt = stmt.where(AiApproval.decided_at > after)
    return [_sentence(row) for row in db.scalars(stmt.order_by(AiApproval.decided_at, AiApproval.id))]


def _sentence(row: AiApproval) -> str:
    title = row.title
    result = (row.result or {}).get("message") if isinstance(row.result, dict) else None
    match row.status:
        case "approved":
            return f'The member approved "{title}". Result: {result or "done."}'
        case "failed":
            return f'The member approved "{title}", but it failed: {row.error_message or "unknown error."}'
        case "rejected":
            return f'The member rejected "{title}". Nothing was changed.'
        case "cancelled":
            return f'"{title}" was cancelled because it changed after the AI asked. Nothing ran.'
        case _:
            return f'The request "{title}" expired before the member decided. Nothing ran.'
