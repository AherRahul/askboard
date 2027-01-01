"""AI Activity (plan 08 sections 3.22, 4.16 and 6.9): GET /ai/activity, every AI call, refusal, approval, undo,
AI connection event and AI settings change in this workspace. The rows are written by `app/ai/activity.py`.

- Readers need `mcp.manage` or `audit_logs.read`.
- Filters: `kind`, `result`, `through`, `user_id`, `tool`, `from` and `to` (UTC instants, `to` not included);
  25 rows a page, newest first.
- `meta`: the `kinds`, `results` and `tools` (every tool name in the registry, both surfaces,
  alphabetical), `can_see_arguments`, and `members` for the member filter, so the filter works for an
  audit-only reader who can't list members.
- Arguments: everyone's for `mcp.manage`; a reader who sees the page only through `audit_logs.read` gets the
  arguments of their own rows only, so `can_see_arguments` is false for them and other rows carry
  `arguments: null`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import activity
from app.ai.tools import registry
from app.api.deps import Auth, get_db, require_any
from app.core.envelope import ERROR_RESPONSES, PageMeta, ok, validation_error
from app.models import AiActivity, Membership, User
from app.schemas import UtcDatetime

router = APIRouter(tags=["ai log"], responses=ERROR_RESPONSES)

READERS = ("mcp.manage", "audit_logs.read")
PAGE_SIZE = 25
THROUGH = ("insight_ai", "mcp")


# --- Shapes ---------------------------------------------------------------------------------------------------


class AiActivityPerson(BaseModel):
    id: int
    name: str
    email: str


class AiActivityThrough(BaseModel):
    type: str  # insight_ai, mcp
    label: str  # "Insight AI", or the AI client's name


class AiActivityOut(BaseModel):
    id: int
    created_at: UtcDatetime
    kind: str
    result: str
    user: AiActivityPerson | None  # WHO: the member the AI acted for
    actor: AiActivityPerson | None  # who approved, undid or changed settings
    through: AiActivityThrough
    tool: str | None
    summary: str
    reason: str | None
    arguments: dict[str, Any] | None
    approval_id: int | None
    approval_url: str | None
    conversation_id: int | None
    duration_ms: int | None


class AiActivityMeta(PageMeta):
    can_see_arguments: bool
    kinds: list[str]
    results: list[str]
    tools: list[str]
    members: list[AiActivityPerson]


class AiActivityListEnvelope(BaseModel):
    success: Literal[True] = True
    data: list[AiActivityOut]
    meta: AiActivityMeta


# --- Helpers --------------------------------------------------------------------------------------------------


def _people(db: Session, user_ids: set[int]) -> dict[int, dict[str, Any]]:
    if not user_ids:
        return {}
    rows = db.execute(select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(user_ids)))
    return {
        int(user_id): {"id": int(user_id), "name": f"{first or ''} {last or ''}".strip() or email, "email": email}
        for user_id, first, last, email in rows
    }


def _members(db: Session, organization_id: int) -> list[dict[str, Any]]:
    """The workspace's members by name: the member filter's options."""
    rows = db.execute(
        select(User.id, User.first_name, User.last_name, User.email)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id, Membership.removed_at.is_(None))
        .order_by(func.lower(User.first_name), func.lower(User.last_name), User.id)
    )
    return [
        {"id": int(user_id), "name": f"{first or ''} {last or ''}".strip() or email, "email": email}
        for user_id, first, last, email in rows
    ]


def _through(row: AiActivity) -> dict[str, str]:
    if row.through == "mcp":
        return {"type": "mcp", "label": row.client_label or "AI client (MCP)"}
    return {"type": row.through, "label": activity.THROUGH_LABELS.get(row.through, row.through)}


def _row_out(row: AiActivity, people: dict[int, dict[str, Any]], arguments_shown: bool) -> dict[str, Any]:
    return {
        "id": row.id,
        "created_at": row.created_at,
        "kind": row.kind,
        "result": row.result,
        "user": people.get(row.user_id) if row.user_id else None,
        "actor": people.get(row.actor_user_id) if row.actor_user_id else None,
        "through": _through(row),
        "tool": row.tool,
        "summary": row.summary,
        "reason": row.reason,
        "arguments": row.arguments if arguments_shown else None,
        "approval_id": row.approval_id,
        "approval_url": None,  # approval links carry a token only its member holds; it isn't stored
        "conversation_id": row.conversation_id,
        "duration_ms": row.duration_ms,
    }


# --- The list -------------------------------------------------------------------------------------------------


@router.get("/ai/activity", name="ai_activity_list", response_model=AiActivityListEnvelope)
def ai_activity_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(PAGE_SIZE, ge=1, le=100),
    kind: str | None = Query(None, max_length=12),
    result: str | None = Query(None, max_length=16),
    through: str | None = Query(None, max_length=12),
    user_id: int | None = None,
    tool: str | None = Query(None, max_length=60),
    start: datetime | None = Query(None, alias="from", description="UTC; the page converts the browser's zone."),
    end: datetime | None = Query(None, alias="to", description="UTC, not included."),
    auth: Auth = Depends(require_any(*READERS)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Newest first."""
    problems: dict[str, str] = {}
    if kind and kind not in activity.KINDS:
        problems["kind"] = f"Filter by one of: {', '.join(activity.KINDS)}."
    if result and result not in activity.RESULTS:
        problems["result"] = f"Filter by one of: {', '.join(activity.RESULTS)}."
    if through and through not in THROUGH:
        problems["through"] = f"Filter by one of: {', '.join(THROUGH)}."
    if start is not None and end is not None and end <= start:
        problems["to"] = "Pick an end after the start."
    if problems:
        raise validation_error(problems)

    query = select(AiActivity)
    if kind:
        query = query.where(AiActivity.kind == kind)
    if result:
        query = query.where(AiActivity.result == result)
    if through:
        query = query.where(AiActivity.through == through)
    if user_id is not None:
        query = query.where(AiActivity.user_id == user_id)
    if tool:
        query = query.where(AiActivity.tool == tool)
    if start is not None:
        query = query.where(AiActivity.created_at >= start)
    if end is not None:
        query = query.where(AiActivity.created_at < end)

    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = list(
        db.scalars(
            query.order_by(AiActivity.created_at.desc(), AiActivity.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    everyone = auth.can("mcp.manage")
    people = _people(db, {u for r in rows for u in (r.user_id, r.actor_user_id) if u})
    me = auth.user.id
    data = [
        AiActivityOut.model_validate(_row_out(r, people, everyone or me in (r.user_id, r.actor_user_id))) for r in rows
    ]
    meta = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "can_see_arguments": everyone,
        "kinds": list(activity.KINDS),
        "results": list(activity.RESULTS),
        "tools": registry.all_tool_names(),
        "members": _members(db, auth.org_id),
    }
    return ok(data, meta=meta)
