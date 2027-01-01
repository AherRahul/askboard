"""Insight AI (plan 08): settings and status (6.1, 6.2), conversations (6.3), asking (6.4) and attachments (6.5).

Every id belongs to the signed-in workspace: the session is scoped to it, so another workspace's conversation,
message or attachment is 404. Asking needs `insight_ai.use` (403 `feature_disabled` when an admin switched Insight
AI off); the settings need `insight_ai.configure` to change.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.ai import attachments, conversations, stream
from app.ai import status as ai_status
from app.ai.tools.runner import org_session
from app.api.deps import Auth, get_db, require, require_any, workspace_auth
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok

router = APIRouter(tags=["ask ai"], responses=ERROR_RESPONSES)

USE = ai_status.USE
CONFIGURE = ai_status.CONFIGURE
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


# --- Status and settings (6.1, 6.2) ------------------------------------------------------------------------------


@router.get("/ai/status", name="ai_status", response_model=Envelope[ai_status.AiStatusOut])
def ai_status_get(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(ai_status.status(db, auth))


@router.get("/ai/settings", name="ai_settings_get", response_model=Envelope[ai_status.AiSettingsOut])
def ai_settings_get(auth: Auth = Depends(require_any(CONFIGURE, USE)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(ai_status.settings_out(db, auth.org_id))


@router.put("/ai/settings", name="ai_settings_update", response_model=Envelope[ai_status.AiSettingsOut])
def ai_settings_update(
    body: ai_status.AiSettingsIn, auth: Auth = Depends(require(CONFIGURE)), db: Session = Depends(get_db)
) -> JSONResponse:
    ai_status.update_settings(db, auth, body)
    return ok(ai_status.settings_out(db, auth.org_id))


# --- Conversations (6.3) -----------------------------------------------------------------------------------------


@router.get(
    "/ai/conversations", name="ai_conversations_list", response_model=PagedEnvelope[conversations.AiConversationItem]
)
def ai_conversations_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    auth: Auth = Depends(require(USE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    rows, total = conversations.list_page(db, auth, page, page_size)
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.post(
    "/ai/conversations",
    name="ai_conversations_create",
    response_model=Envelope[conversations.AiConversationOut],
    status_code=201,
)
def ai_conversations_create(
    body: conversations.AiConversationIn, auth: Auth = Depends(require(USE)), db: Session = Depends(get_db)
) -> JSONResponse:
    conv = conversations.create(db, auth, body)
    return ok(conversations.out(db, auth, conv), status_code=201)


@router.get(
    "/ai/conversations/{conversation_id}",
    name="ai_conversations_get",
    response_model=Envelope[conversations.AiConversationDetail],
)
def ai_conversations_get(
    conversation_id: int, auth: Auth = Depends(require(USE)), db: Session = Depends(get_db)
) -> JSONResponse:
    conv = conversations.readable(db, auth, conversation_id)
    return ok(conversations.detail(db, auth, conv))


@router.patch(
    "/ai/conversations/{conversation_id}",
    name="ai_conversations_update",
    response_model=Envelope[conversations.AiConversationOut],
)
def ai_conversations_update(
    conversation_id: int,
    body: conversations.AiConversationPatch,
    auth: Auth = Depends(require(USE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    conv = conversations.update(db, auth, conversations.own(db, auth, conversation_id), body)
    return ok(conversations.out(db, auth, conv))


@router.delete(
    "/ai/conversations/{conversation_id}",
    name="ai_conversations_delete",
    response_model=Envelope[conversations.AiDeleted],
)
def ai_conversations_delete(
    conversation_id: int, auth: Auth = Depends(require(USE)), db: Session = Depends(get_db)
) -> JSONResponse:
    conversations.delete(db, auth, conversations.own(db, auth, conversation_id))
    return ok(conversations.AiDeleted())


@router.get(
    "/ai/conversations/{conversation_id}/knows",
    name="ai_conversations_knows",
    response_model=Envelope[conversations.AiKnowsOut],
)
def ai_conversations_knows(
    conversation_id: int, auth: Auth = Depends(require(USE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(conversations.knows_out(conversations.readable(db, auth, conversation_id)))


# --- Asking (6.4) ------------------------------------------------------------------------------------------------


@router.post(
    "/ai/conversations/{conversation_id}/messages",
    name="ai_messages_ask",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "The answer's events (4.11)"}},
)
async def ai_messages_ask(
    conversation_id: int, body: stream.AiAskIn, auth: Auth = Depends(require(USE))
) -> StreamingResponse:
    """Errors before the stream starts are the usual JSON errors; after that they arrive as an `error` event."""
    prepared = await asyncio.to_thread(stream.prepare, auth, conversation_id, body)
    task = stream.launch(prepared)
    events = stream.relay(prepared.assistant_message_id, prepared.conversation_id, None, task)
    return StreamingResponse(events, media_type="text/event-stream", headers=SSE_HEADERS)


def _resume_check(auth: Auth, message_id: int) -> tuple[int, str | None]:
    """(conversation id, closing events when the stream is gone) for a message the member may read."""
    with org_session(auth.org_id) as db:
        db.info["auth"] = auth
        message = stream.readable_message(db, auth, message_id, mine=False)
        if stream.has_events(message.id):
            return message.conversation_id, None
        return message.conversation_id, stream.final_events(message)


@router.get(
    "/ai/messages/{message_id}/events",
    name="ai_messages_events",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "The answer's events from `after` on"}},
)
async def ai_messages_events(
    message_id: int, after: str | None = Query(None, max_length=40), auth: Auth = Depends(require(USE))
) -> StreamingResponse:
    conversation_id, closing = await asyncio.to_thread(_resume_check, auth, message_id)
    if closing is not None:

        async def ended() -> AsyncIterator[str]:
            yield closing

        return StreamingResponse(ended(), media_type="text/event-stream", headers=SSE_HEADERS)
    task = stream.RUNNING.get(message_id)
    events = stream.relay(message_id, conversation_id, after, task)
    return StreamingResponse(events, media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("/ai/messages/{message_id}/stop", name="ai_messages_stop", response_model=Envelope[stream.AiStopped])
def ai_messages_stop(
    message_id: int, auth: Auth = Depends(require(USE)), db: Session = Depends(get_db)
) -> JSONResponse:
    stream.stop(db, auth, message_id)
    return ok(stream.AiStopped())


# --- Attachments (6.5) -------------------------------------------------------------------------------------------


@router.post(
    "/ai/attachments",
    name="ai_attachments_upload",
    response_model=Envelope[attachments.AiAttachmentOut],
    status_code=201,
)
def ai_attachments_upload(
    file: UploadFile = File(...),
    conversation_id: int = Form(...),
    auth: Auth = Depends(require(USE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    data = file.file.read(attachments.MAX_BYTES + 1)  # one byte more tells "larger than 10 MB"
    row = attachments.upload(db, auth, conversation_id, file.filename or "file", data)
    return ok(attachments.out(row), status_code=201)


@router.delete(
    "/ai/attachments/{attachment_id}", name="ai_attachments_delete", response_model=Envelope[conversations.AiDeleted]
)
def ai_attachments_delete(
    attachment_id: int, auth: Auth = Depends(require(USE)), db: Session = Depends(get_db)
) -> JSONResponse:
    attachments.delete(db, auth, attachment_id)
    return ok(conversations.AiDeleted())
