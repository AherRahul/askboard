"""Insight AI approvals (6.7), proposals (6.6), and AI changes with undo (6.8), plan 08.

- `GET /ai/approvals/{token}`, `POST .../approve`, `POST .../reject`: the Approve AI action page (3.16). Only the
  member the AI acted for sees or decides a request; anyone else (and an unknown token) gets 404.
- `POST /ai/proposals/{id}/save`: "Save chart", "Create dataset", "Add dashboard" on a proposal card (3.9).
- `GET /ai/changes?who=mine|everyone`, `POST /ai/changes/{id}/undo`: the AI changes card (3.23).

The work is in `app/ai/approvals.py`, `app/ai/proposals.py` and `app/ai/changes.py`.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import approvals, changes, proposals
from app.api.deps import Auth, get_db, workspace_auth
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok
from app.schemas import UtcDatetime

router = APIRouter(tags=["ai changes"], responses=ERROR_RESPONSES)


# --- Shapes -----------------------------------------------------------------------------------------------------


class AiApprovalRequester(BaseModel):
    through: str  # insight_ai, mcp
    label: str  # "Insight AI", "An AI connector (MCP)"
    # Phase 09 (3.19): the AI connection that asked, "Claude Code · Claude Code on my laptop". Only requests from
    # AI clients carry it: Insight AI's keep phase 08's two fields.
    connection_label: str | None = Field(None, exclude_if=lambda v: v is None)


class AiApprovalOut(BaseModel):
    id: int
    title: str
    summary: str
    status: str  # pending, approved, rejected, expired, cancelled, failed
    tool: str
    requested_by: AiApprovalRequester
    requested_at: UtcDatetime
    reasons: list[str]
    details: list[dict[str, Any]]  # {label, value} or {label, items}
    exact_request: dict[str, Any]
    buttons: str  # approve (Approve / Reject) or add (Yes, add it / No, don't add it)
    expires_at: UtcDatetime
    decided_at: UtcDatetime | None
    result: dict[str, Any] | None  # {message, content, changes} when approved; {message} when failed
    error_message: str | None
    return_url: str


class AiProposalEntity(BaseModel):
    type: str
    id: int
    url: str


class AiProposalSaveOut(BaseModel):
    status: Literal["saved", "needs_approval"]
    entity: AiProposalEntity | None = None
    approval_url: str | None = None
    expires_at: str | None = None


class AiChangeEntity(BaseModel):
    type: str
    id: int
    name: str


class AiChangeThrough(BaseModel):
    type: str
    label: str


class AiChangeUser(BaseModel):
    id: int
    name: str


class AiChangeOut(BaseModel):
    id: int
    action: str
    summary: str
    entity: AiChangeEntity
    through: AiChangeThrough
    user: AiChangeUser
    created_at: UtcDatetime
    open_url: str | None
    undo_label: str | None
    undoable: bool
    undone_at: UtcDatetime | None


class AiUndoOut(BaseModel):
    undone: bool
    message: str


def _approval(view: dict[str, Any]) -> AiApprovalOut:
    return AiApprovalOut(**view)


def _changed(item: dict[str, Any]) -> AiChangeOut:
    return AiChangeOut(**item)


# --- Approvals (6.7) --------------------------------------------------------------------------------------------


@router.get("/ai/approvals/{token}", name="ai_approval_get", response_model=Envelope[AiApprovalOut])
def ai_approval_get(token: str, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(_approval(approvals.view(approvals.find(db, auth, token))))


@router.post("/ai/approvals/{token}/approve", name="ai_approval_approve", response_model=Envelope[AiApprovalOut])
def ai_approval_approve(
    token: str, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(_approval(approvals.approve(db, auth, token)))


@router.post("/ai/approvals/{token}/reject", name="ai_approval_reject", response_model=Envelope[AiApprovalOut])
def ai_approval_reject(token: str, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(_approval(approvals.reject(db, auth, token)))


# --- Proposals (6.6) --------------------------------------------------------------------------------------------


@router.post("/ai/proposals/{proposal_id}/save", name="ai_proposal_save", response_model=Envelope[AiProposalSaveOut])
def ai_proposal_save(
    proposal_id: int, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(AiProposalSaveOut(**proposals.save(db, auth, proposal_id)))


# --- AI changes (6.8) -------------------------------------------------------------------------------------------


@router.get("/ai/changes", name="ai_changes_list", response_model=PagedEnvelope[AiChangeOut])
def ai_changes_list(
    who: Literal["mine", "everyone"] = "mine",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    items, total = changes.list_changes(db, auth, who, page, page_size)
    return ok([_changed(i) for i in items], meta={"page": page, "page_size": page_size, "total": total})


@router.post("/ai/changes/{change_id}/undo", name="ai_changes_undo", response_model=Envelope[AiUndoOut])
def ai_changes_undo(
    change_id: int, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(AiUndoOut(**changes.undo(db, auth, change_id)))
