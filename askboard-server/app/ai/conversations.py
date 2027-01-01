"""Insight AI conversations (plan 08 sections 4.12 and 6.3): list, start, open, rename, share, scope, delete, and the
Knows popover.

A conversation belongs to its creator: only they can ask, rename, change scope or delete (403 `forbidden` for a
reader of a shared chat). Anyone else gets 404 unless it is shared and they hold `insight_ai.use`; another
workspace's ids are 404 (the session is scoped to the workspace). Its title stays "New conversation" until the
first answer completes (the loop sets it), and a rename locks it. It holds at most 60 questions.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import attachments, loop, prompt, sharing
from app.ai import status as ai_status
from app.ai.model import base as model_base
from app.core import clock
from app.core.envelope import ApiError, forbidden, not_found, validation_error
from app.models import AiAttachment, AiConversation, AiMessage, Connection, User

if TYPE_CHECKING:
    from app.api.deps import Auth

QUESTION_LIMIT = 60
TITLE_MAX = 200

CHAT_FULL = "This chat is long. Start a new chat to keep answers fast."
NOT_YOURS = "Only the person who started this chat can ask here."
NOT_CONFIGURED = "Ask AI isn't set up yet. An admin can set it up in Settings > Integrations > AI services."
ANSWERING = "An answer is still being written. Wait for it to finish or stop it."
EMPTY = "This field can't be empty."
INTERRUPTED_CODE = "answer_interrupted"
INTERRUPTED = "This answer stopped before it finished. Ask again."


# --- Shapes ------------------------------------------------------------------------------------------------------


class AiUserRef(BaseModel):
    id: int
    name: str


class AiKnowsDatabaseOut(BaseModel):
    connection_id: int | None
    name: str | None
    described: int
    total: int


class AiKnowsOut(BaseModel):
    described: int = 0
    total_tables: int = 0
    columns: int = 0
    datasets: int = 0
    verified_answers: int = 0
    databases: list[AiKnowsDatabaseOut] = []
    read_at: datetime | None = None


class AiConversationItem(BaseModel):
    id: int
    title: str
    is_shared: bool
    scope_connection_id: int | None
    last_message_at: datetime | None
    created_at: datetime


class AiConversationOut(AiConversationItem):
    title_locked: bool
    shared_at: datetime | None
    knows: AiKnowsOut
    question_count: int
    question_limit: int = QUESTION_LIMIT
    total_tokens: int
    created_by: AiUserRef | None
    is_mine: bool
    # Phase 13: the document files chosen for this chat (plan 13 3.12); deleted files drop out on their own.
    document_ids: list[int] = []


class AiConversationIn(BaseModel):
    scope_connection_id: int | None = None


class AiConversationPatch(BaseModel):
    """Any of the three; `scope_connection_id: null` means all sources (so it counts only when sent)."""

    title: str | None = Field(None, max_length=TITLE_MAX)
    is_shared: bool | None = None
    scope_connection_id: int | None = None
    # Phase 13: the chosen document files; [] chooses none (plan 13 3.12).
    document_ids: list[int] | None = Field(None, max_length=500)


class AiSourcesOut(BaseModel):
    summary: dict[str, int] | None
    steps: list[dict[str, Any]]


class AiUsageOut(BaseModel):
    tokens: int
    cached_tokens: int
    model_calls: int


class AiMessageError(BaseModel):
    code: str
    message: str
    detail: str | None = None  # the provider's reason, for members who may configure Insight AI


class AiMessageOut(BaseModel):
    id: int
    role: str
    content: str
    blocks: list[dict[str, Any]]
    sources: AiSourcesOut | None
    unfiltered: bool
    out_of_steps: bool
    usage: AiUsageOut | None
    status: str
    error: AiMessageError | None
    attachments: list[attachments.AiAttachmentOut]
    created_at: datetime
    completed_at: datetime | None


class AiConversationDetail(BaseModel):
    conversation: AiConversationOut
    messages: list[AiMessageOut]
    can_ask: bool
    ask_blocked: str | None  # why the composer is off: not yours, chat full, not configured


class AiDeleted(BaseModel):
    deleted: bool = True


# --- Finding one -------------------------------------------------------------------------------------------------


def readable(db: Session, auth: Auth, conversation_id: int) -> AiConversation:
    """The member's own conversation, or a shared one they may read; 404 otherwise."""
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        raise not_found()
    if conv.created_by != auth.user.id and not (conv.is_shared and auth.can(ai_status.USE)):
        raise not_found()
    return conv


def own(db: Session, auth: Auth, conversation_id: int) -> AiConversation:
    """The member's own conversation: 404 when they can't read it, 403 when they only read it (shared)."""
    conv = readable(db, auth, conversation_id)
    if conv.created_by != auth.user.id:
        raise forbidden()
    return conv


def answering(conversation_id: int) -> bool:
    from app.ai import stream

    return stream.is_answering(conversation_id)


# --- Shapes out --------------------------------------------------------------------------------------------------


def knows_out(conv: AiConversation) -> AiKnowsOut:
    knows = conv.knows or {}
    return AiKnowsOut(
        described=int(knows.get("described") or 0),
        total_tables=int(knows.get("total_tables") or 0),
        columns=int(knows.get("columns") or 0),
        datasets=int(knows.get("datasets") or 0),
        verified_answers=int(knows.get("verified_answers") or 0),
        databases=[AiKnowsDatabaseOut(**d) for d in knows.get("databases") or [] if isinstance(d, dict)],
        read_at=conv.knows_at,
    )


def _user_ref(db: Session, user_id: int) -> AiUserRef | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    return AiUserRef(id=user.id, name=f"{user.first_name} {user.last_name}".strip() or user.email)


def item(conv: AiConversation) -> AiConversationItem:
    return AiConversationItem(
        id=conv.id,
        title=conv.title,
        is_shared=conv.is_shared,
        scope_connection_id=conv.scope_connection_id,
        last_message_at=conv.last_message_at,
        created_at=conv.created_at,
    )


def out(db: Session, auth: Auth, conv: AiConversation) -> AiConversationOut:
    return AiConversationOut(
        **item(conv).model_dump(),
        title_locked=conv.title_locked,
        shared_at=conv.shared_at,
        knows=knows_out(conv),
        question_count=conv.question_count,
        total_tokens=int(conv.total_tokens or 0),
        created_by=_user_ref(db, conv.created_by),
        is_mine=conv.created_by == auth.user.id,
        document_ids=list(conv.document_ids or []),
    )


def _error(auth: Auth, message: AiMessage) -> AiMessageError | None:
    if message.status != "error" or not message.error_code:
        return None
    text = INTERRUPTED if message.error_code == INTERRUPTED_CODE else model_base.MESSAGES.get(message.error_code)
    return AiMessageError(
        code=message.error_code,
        message=text or model_base.MESSAGES[model_base.UNAVAILABLE],
        detail=message.error_message if auth.can(ai_status.CONFIGURE) else None,
    )


def message_out(db: Session, auth: Auth, message: AiMessage, mine: bool, files: list[AiAttachment]) -> AiMessageOut:
    """One message as this member sees it: a reader who isn't the asker gets the shared view (4.12)."""
    steps = loop.public_steps(message.steps or [])
    content, blocks = message.content, list(message.blocks or [])
    if message.role == "assistant" and not mine:
        content, blocks, steps = sharing.reader_parts(db, auth, message, steps)
    assistant = message.role == "assistant"
    summary = loop.summary_of(steps)
    return AiMessageOut(
        id=message.id,
        role=message.role,
        content=content,
        blocks=blocks,
        sources=AiSourcesOut(summary=summary, steps=steps) if assistant and steps else None,
        unfiltered=message.unfiltered,
        out_of_steps=message.out_of_steps,
        usage=AiUsageOut(
            tokens=message.input_tokens
            + message.output_tokens
            + message.cache_read_tokens
            + message.cache_write_tokens,
            cached_tokens=message.cache_read_tokens,
            model_calls=message.model_calls,
        )
        if assistant
        else None,
        status=message.status,
        error=_error(auth, message),
        attachments=[attachments.out(f) for f in files],
        created_at=message.created_at,
        completed_at=message.completed_at,
    )


def _mark_interrupted(db: Session, conv: AiConversation, messages: list[AiMessage]) -> None:
    """An answer left `streaming` with no lock held was cut off (a restart, a crash): store it as an error."""
    stale = [m for m in messages if m.status == "streaming"]
    if not stale or answering(conv.id):
        return
    for message in stale:
        message.status = "error"
        message.error_code = INTERRUPTED_CODE
        message.completed_at = message.completed_at or clock.now()
    db.commit()


def ask_blocked(db: Session, auth: Auth, conv: AiConversation) -> str | None:
    if conv.created_by != auth.user.id:
        return NOT_YOURS
    if conv.question_count >= QUESTION_LIMIT:
        return CHAT_FULL
    if not ai_status.feature_on(auth):
        return ai_status.FEATURE_OFF
    try:
        ai_status.resolve(db, auth.org_id)
    except ai_status.NotConfigured:
        return NOT_CONFIGURED
    return None


def detail(db: Session, auth: Auth, conv: AiConversation) -> AiConversationDetail:
    messages = list(db.scalars(select(AiMessage).where(AiMessage.conversation_id == conv.id).order_by(AiMessage.id)))
    _mark_interrupted(db, conv, messages)
    files: dict[int, list[AiAttachment]] = {}
    for row in db.scalars(
        select(AiAttachment)
        .where(AiAttachment.conversation_id == conv.id, AiAttachment.message_id.is_not(None))
        .order_by(AiAttachment.id)
    ):
        files.setdefault(int(row.message_id or 0), []).append(row)
    mine = conv.created_by == auth.user.id
    blocked = ask_blocked(db, auth, conv)
    return AiConversationDetail(
        conversation=out(db, auth, conv),
        messages=[message_out(db, auth, m, mine, files.get(m.id, [])) for m in messages],
        can_ask=blocked is None,
        ask_blocked=blocked,
    )


# --- Changes -----------------------------------------------------------------------------------------------------


def list_page(db: Session, auth: Auth, page: int, page_size: int) -> tuple[list[AiConversationItem], int]:
    """The member's own conversations, most recent first."""
    where = AiConversation.created_by == auth.user.id
    total = int(db.scalar(select(func.count()).select_from(AiConversation).where(where)) or 0)
    rows = db.scalars(
        select(AiConversation)
        .where(where)
        .order_by(
            func.coalesce(AiConversation.last_message_at, AiConversation.created_at).desc(), AiConversation.id.desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [item(r) for r in rows], total


def _check_scope(db: Session, connection_id: int | None) -> None:
    if connection_id is None:
        return
    if db.get(Connection, connection_id) is None:  # scoped to this workspace: another's is not found
        raise validation_error({"scope_connection_id": ai_status.PICK_ONE})


def create(db: Session, auth: Auth, body: AiConversationIn) -> AiConversation:
    try:
        ai_status.resolve(db, auth.org_id)
    except ai_status.NotConfigured as exc:
        detail_text = exc.detail if auth.can(ai_status.CONFIGURE) else None
        raise ApiError(400, "ai_not_configured", NOT_CONFIGURED, {"detail": detail_text}) from None
    _check_scope(db, body.scope_connection_id)
    conv = AiConversation(
        organization_id=auth.org_id,
        created_by=auth.user.id,
        scope_connection_id=body.scope_connection_id,
        knows=prompt.build_knows(db, auth, body.scope_connection_id),
        knows_at=clock.now(),
        tool_groups=[],
    )
    db.add(conv)
    db.commit()
    return conv


def update(db: Session, auth: Auth, conv: AiConversation, body: AiConversationPatch) -> AiConversation:
    sent = body.model_fields_set
    if "title" in sent:
        title = " ".join((body.title or "").split())
        if not title:
            raise validation_error({"title": EMPTY})
        conv.title, conv.title_locked = title, True
    if "is_shared" in sent and body.is_shared is not None and body.is_shared != conv.is_shared:
        conv.is_shared = body.is_shared
        conv.shared_at = clock.now() if body.is_shared else None
    if "scope_connection_id" in sent and body.scope_connection_id != conv.scope_connection_id:
        if answering(conv.id):
            raise ApiError(409, "answer_in_progress", ANSWERING)
        _check_scope(db, body.scope_connection_id)
        conv.scope_connection_id = body.scope_connection_id
        conv.knows = prompt.build_knows(db, auth, body.scope_connection_id)  # the snapshot is read again
        conv.knows_at = clock.now()
    if "document_ids" in sent and body.document_ids is not None:
        _choose_documents(db, auth, conv, body.document_ids)
    db.commit()
    return conv


def _choose_documents(db: Session, auth: Auth, conv: AiConversation, ids: list[int]) -> None:
    """Phase 13 (plan 13 3.12, 4.9): the files Insight AI may search in this chat. Choosing any needs Read Databases;
    every id must be one of this workspace's ready files (another workspace's are simply not found)."""
    from app.documents import service as documents

    wanted = list(dict.fromkeys(i for i in ids if isinstance(i, int)))
    if wanted == list(conv.document_ids or []):
        return
    if wanted and not auth.can("databases.read"):
        raise forbidden()
    if answering(conv.id):
        raise ApiError(409, "answer_in_progress", ANSWERING)
    if len(documents.ready_ids(db, wanted)) != len(wanted):
        raise validation_error({"document_ids": "Choose documents from the list. Some aren't ready or were deleted."})
    conv.document_ids = wanted


def delete(db: Session, auth: Auth, conv: AiConversation) -> None:
    """Messages, results, proposals and attachments go with it (foreign keys); AI Activity and changes stay."""
    if answering(conv.id):
        raise ApiError(409, "answer_in_progress", ANSWERING)
    organization_id, conversation_id = conv.organization_id, conv.id
    db.delete(conv)
    db.commit()
    attachments.remove_conversation_files(organization_id, conversation_id)
