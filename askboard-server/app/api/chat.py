"""Team chat API (plan 13 section 6.1 to 6.10; build task 7.1 A). The logic lives in `app/chat/`.

Every route needs the Team Chat module on (403 `feature_disabled`) and Read Chat, except `GET /chat/unread-summary`,
which the shell polls on every page: it answers zeros when chat is off or the person can't read it. Conversations a
person can't open answer 404, never 403. The first chat call in a workspace sets chat up (4.2).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.chat import access, cards, events, keys, notify, service, settings
from app.chat import messages as chat_messages
from app.chat.schemas import (
    ChatBrowseChannelOut,
    ChatCandidatesOut,
    ChatCardViewOut,
    ChatChannelCreateIn,
    ChatChartCandidateOut,
    ChatConversationDetailOut,
    ChatConversationOut,
    ChatConversationPatchIn,
    ChatDeletedOut,
    ChatKeyReplyOut,
    ChatLeftOut,
    ChatMemberOut,
    ChatMeOut,
    ChatMessageEditIn,
    ChatMessageIn,
    ChatMessageOut,
    ChatMessagesPageOut,
    ChatNotificationOut,
    ChatNotificationsReadIn,
    ChatPreferencesIn,
    ChatPreferencesOut,
    ChatReadIn,
    ChatReadOut,
    ChatSettingsChannelOut,
    ChatSettingsIn,
    ChatSettingsOut,
    ChatUnreadCountOut,
    ChatUnreadSummaryOut,
    ChatUserIdsIn,
)
from app.core.envelope import ERROR_RESPONSES, Envelope, ok
from app.models import ChatConversation

router = APIRouter(prefix="/chat", tags=["chat"], responses=ERROR_RESPONSES)

READ = access.READ
POST = access.POST


def _setup(db: Session, auth: Auth) -> None:
    service.ensure_setup(db, auth.org_id, auth.user.id)


def _detail(db: Session, auth: Auth, conversation: ChatConversation) -> dict[str, object]:
    return service.detail_out(db, auth, conversation)


# --- 6.1 Me -----------------------------------------------------------------------------------------------------------


@router.get("/me", name="chat_me", response_model=Envelope[ChatMeOut])
def chat_me(auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    """Rights and settings; joins the default channels the person isn't in."""
    _setup(db, auth)
    joined = service.join_defaults(db, auth)
    for conversation_id in joined:
        found = db.get(ChatConversation, conversation_id)
        if found is not None:
            service.announce(db, found, "joined", also=[auth.user.id])
    db.commit()
    cfg = settings.config(db, auth.org_id)
    return ok(
        {
            "user_id": auth.user.id,
            "organization_id": auth.org_id,
            "support_session": False,
            "can": access.can_flags(auth),
            "settings": {
                k: cfg[k]
                for k in (
                    "allow_dms",
                    "allow_group_dms",
                    "group_dm_max_members",
                    "edit_window_minutes",
                    "allow_delete_own",
                    "chart_cards_enabled",
                )
            },
            "member_count": len(access.readers(db, auth.org_id)),
            "stream": {"available": True},
        }
    )


# --- 6.2 and 6.3 Conversations ----------------------------------------------------------------------------------------


@router.get("/conversations", name="chat_conversations", response_model=Envelope[list[ChatConversationOut]])
def chat_conversations(auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    _setup(db, auth)
    return ok(service.list_conversations(db, auth))


@router.get(
    "/conversations/{conversation_id}", name="chat_conversation", response_model=Envelope[ChatConversationDetailOut]
)
def chat_conversation(
    conversation_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    return ok(_detail(db, auth, service.get_visible(db, auth, conversation_id)))


@router.patch(
    "/conversations/{conversation_id}", name="chat_conversation_update",
    response_model=Envelope[ChatConversationDetailOut],
)  # fmt: skip
def chat_conversation_update(
    conversation_id: int,
    body: ChatConversationPatchIn,
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.get_visible(db, auth, conversation_id)
    service.patch(db, auth, conversation, body.model_dump(exclude_unset=True))
    db.commit()
    return ok(_detail(db, auth, conversation))


@router.get(
    "/conversations/{conversation_id}/members", name="chat_conversation_members",
    response_model=Envelope[list[ChatMemberOut]],
)  # fmt: skip
def chat_conversation_members(
    conversation_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    conversation = service.get_visible(db, auth, conversation_id)
    return ok(service.members_out(db, auth, conversation))


@router.post(
    "/conversations/{conversation_id}/members", name="chat_conversation_add_members",
    response_model=Envelope[ChatConversationDetailOut],
)  # fmt: skip
def chat_conversation_add_members(
    conversation_id: int, body: ChatUserIdsIn, auth: Auth = Depends(require(POST)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.get_visible(db, auth, conversation_id)
    service.add_people(db, auth, conversation, body.user_ids)
    db.commit()
    return ok(_detail(db, auth, conversation))


# --- 6.4 Messages -----------------------------------------------------------------------------------------------------


@router.get(
    "/conversations/{conversation_id}/messages", name="chat_messages", response_model=Envelope[ChatMessagesPageOut]
)
def chat_messages_page(
    conversation_id: int,
    limit: int = Query(chat_messages.PAGE_DEFAULT, ge=1, le=chat_messages.PAGE_MAX),
    before_seq: int | None = Query(None, ge=0),
    after_seq: int | None = Query(None, ge=0),
    around_seq: int | None = Query(None, ge=0),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.get_visible(db, auth, conversation_id)
    return ok(
        chat_messages.page(
            db, auth, conversation, limit=limit, before_seq=before_seq, after_seq=after_seq, around_seq=around_seq
        )
    )


def _post(db: Session, auth: Auth, conversation: ChatConversation, body: ChatMessageIn) -> JSONResponse:
    card = body.card.model_dump() if body.card is not None else None
    message, created = chat_messages.post(db, auth, conversation, body.text, card, body.client_id)
    db.commit()
    return ok(chat_messages.output(db, auth.org_id, message), status_code=201 if created else 200)


@router.post(
    "/conversations/{conversation_id}/messages", name="chat_message_create", status_code=201,
    response_model=Envelope[ChatMessageOut],
)  # fmt: skip
def chat_message_create(
    conversation_id: int, body: ChatMessageIn, auth: Auth = Depends(require(POST)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    return _post(db, auth, service.get_visible(db, auth, conversation_id), body)


@router.patch("/messages/{message_id}", name="chat_message_update", response_model=Envelope[ChatMessageOut])
def chat_message_update(
    message_id: int, body: ChatMessageEditIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    message, conversation = chat_messages.get_message(db, auth, message_id)
    chat_messages.edit(db, auth, message, conversation, body.text)
    db.commit()
    return ok(chat_messages.output(db, auth.org_id, message))


@router.delete("/messages/{message_id}", name="chat_message_delete", response_model=Envelope[ChatDeletedOut])
def chat_message_delete(
    message_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    message, conversation = chat_messages.get_message(db, auth, message_id)
    chat_messages.delete(db, auth, message, conversation)
    db.commit()
    return ok({"deleted": True})


@router.get("/messages/{message_id}/card", name="chat_message_card", response_model=Envelope[ChatCardViewOut])
def chat_message_card(
    message_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    """A chart card drawn as the reader: their rights, row and column rules apply."""
    message, _ = chat_messages.get_message(db, auth, message_id)
    return ok(cards.view(db, auth, message))


@router.post(
    "/conversations/{conversation_id}/read", name="chat_conversation_read", response_model=Envelope[ChatReadOut]
)
def chat_conversation_read(
    conversation_id: int, body: ChatReadIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    conversation = service.get_visible(db, auth, conversation_id)
    seq = chat_messages.mark_read(db, auth, conversation, body.seq)
    db.commit()
    return ok({"last_read_seq": seq})


# --- 6.5 Channels -----------------------------------------------------------------------------------------------------


@router.get("/channels", name="chat_channels", response_model=Envelope[list[ChatBrowseChannelOut]])
def chat_channels(
    q: str | None = Query(None, max_length=80), auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    return ok(service.browse(db, auth, q))


@router.post(
    "/channels", name="chat_channel_create", status_code=201, response_model=Envelope[ChatConversationDetailOut]
)
def chat_channel_create(
    body: ChatChannelCreateIn,
    auth: Auth = Depends(require(access.CREATE_CHANNELS)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.create_channel(db, auth, body.name, body.topic, body.is_private, body.member_ids)
    db.commit()
    return ok(_detail(db, auth, conversation), status_code=201)


@router.post(
    "/channels/{conversation_id}/join", name="chat_channel_join", response_model=Envelope[ChatConversationDetailOut]
)
def chat_channel_join(
    conversation_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.get_visible(db, auth, conversation_id)
    service.join(db, auth, conversation)
    db.commit()
    return ok(_detail(db, auth, conversation))


@router.post("/channels/{conversation_id}/leave", name="chat_channel_leave", response_model=Envelope[ChatLeftOut])
def chat_channel_leave(
    conversation_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.get_visible(db, auth, conversation_id)
    service.leave(db, auth, conversation)
    db.commit()
    return ok({"left": True})


@router.post(
    "/channels/{conversation_id}/archive", name="chat_channel_archive",
    response_model=Envelope[ChatSettingsChannelOut],
)  # fmt: skip
def chat_channel_archive(
    conversation_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Archive (6.9): Manage Chat or the channel's admin. Private channels: Manage Chat may archive them unseen."""
    conversation = _channel_for_admin(db, auth, conversation_id)
    service.archive(db, auth, conversation)
    db.commit()
    return ok(service.channel_row(conversation, set(settings.config(db, auth.org_id)["default_channels"])))


@router.post(
    "/channels/{conversation_id}/unarchive", name="chat_channel_unarchive",
    response_model=Envelope[ChatSettingsChannelOut],
)  # fmt: skip
def chat_channel_unarchive(
    conversation_id: int, auth: Auth = Depends(require(access.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    conversation = _channel_for_admin(db, auth, conversation_id)
    service.unarchive(db, auth, conversation)
    db.commit()
    return ok(service.channel_row(conversation, set(settings.config(db, auth.org_id)["default_channels"])))


def _channel_for_admin(db: Session, auth: Auth, conversation_id: int) -> ChatConversation:
    """A channel the person may see, or any channel for Manage Chat (the settings list shows private ones)."""
    if auth.can(access.MANAGE):
        found = db.get(ChatConversation, conversation_id)
        if found is not None and found.kind == "channel" and found.organization_id == auth.org_id:
            return found
    return service.get_visible(db, auth, conversation_id)


# --- 6.6 DMs and groups -----------------------------------------------------------------------------------------------


@router.post("/dms", name="chat_dm_open", response_model=Envelope[ChatConversationDetailOut])
def chat_dm_open(
    body: ChatUserIdsIn, auth: Auth = Depends(require(POST)), db: Session = Depends(get_db)
) -> JSONResponse:
    """New message (3.4): an existing DM or group with exactly these people (200) or a new one (201)."""
    _setup(db, auth)
    conversation, created = service.open_dm(db, auth, body.user_ids)
    db.commit()
    return ok(_detail(db, auth, conversation), status_code=201 if created else 200)


# --- 6.7 Mention candidates -------------------------------------------------------------------------------------------


@router.get("/mention-candidates", name="chat_mention_candidates", response_model=Envelope[ChatCandidatesOut])
def chat_mention_candidates(
    q: str = Query("", max_length=100),
    limit: int = Query(8, ge=1, le=50),
    conversation_id: int | None = Query(None),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    conversation = service.get_visible(db, auth, conversation_id) if conversation_id is not None else None
    return ok(chat_messages.candidates(db, auth, q, limit, conversation))


# --- 6.8 Unread, notifications and the stream -------------------------------------------------------------------------


@router.get("/unread-summary", name="chat_unread_summary", response_model=Envelope[ChatUnreadSummaryOut])
def chat_unread_summary(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """Polled by the shell on every page: zeros when chat is off or the person can't read it."""
    if not auth.can(READ):
        return ok({"conversations": [], "badge": 0, "mentions": 0})
    return ok(notify.unread_summary(db, auth))


@router.get("/notifications", name="chat_notifications", response_model=Envelope[list[ChatNotificationOut]])
def chat_notifications(
    before: int | None = Query(None, ge=1),
    limit: int = Query(20, ge=1, le=notify.PAGE_MAX),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    rows, next_before = notify.list_rows(db, auth, before, limit)
    return ok(rows, meta={"unread": notify.unread_total(db, auth), "next_before": next_before})


@router.post("/notifications/read", name="chat_notifications_read", response_model=Envelope[ChatUnreadCountOut])
def chat_notifications_read(
    body: ChatNotificationsReadIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    unread = notify.mark_rows_read(db, auth, body.ids, body.all)
    db.commit()
    return ok({"unread": unread})


@router.get("/stream", name="chat_stream")
def chat_stream(
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Server-sent events (4.7): `retry`, then events for this person, a comment every 25 s; `Last-Event-ID` replays
    the last 5 minutes."""
    organization_id, user_id = auth.org_id, auth.user.id
    db.close()  # the stream holds no database connection while it waits
    after = int(last_event_id) if last_event_id and last_event_id.strip().isdigit() else None

    async def body() -> AsyncIterator[str]:
        async for chunk in events.stream(organization_id, user_id, after):
            yield chunk

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


# --- 6.9 Settings and preferences -------------------------------------------------------------------------------------


def _settings_out(db: Session, auth: Auth) -> dict[str, object]:
    org = auth.org_id
    settings.forget(db)
    cfg = settings.config(db, org)
    return {
        "settings": settings.stored(db, org),
        "effective": cfg.values,
        "plan": cfg.plan,
        "channels": service.settings_channels(db, org),
        "key": _key_out(db, org),
        "usage": notify.usage_out(db, org),
    }


def _key_out(db: Session, organization_id: int) -> dict[str, object]:
    found = keys.versions(db, organization_id)
    if not found:
        found = [keys.ensure(db, organization_id)]
    current = found[-1]
    return {
        "current_version": current.version,
        "created_at": current.created_at,
        "rotating": keys.rotating(db, organization_id),
        "versions": [{"version": k.version, "created_at": k.created_at, "retired_at": k.retired_at} for k in found],
        "progress": keys.progress(db, organization_id),
    }


@router.get("/settings", name="chat_settings", response_model=Envelope[ChatSettingsOut])
def chat_settings(auth: Auth = Depends(require(access.MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    _setup(db, auth)
    return ok(_settings_out(db, auth))


@router.put("/settings", name="chat_settings_update", response_model=Envelope[ChatSettingsOut])
def chat_settings_update(
    body: ChatSettingsIn, auth: Auth = Depends(require(access.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    settings.update(db, auth.org_id, auth.user.id, body.model_dump(exclude_unset=True), service.public_channel_ids(db))
    db.commit()
    return ok(_settings_out(db, auth))


@router.post(
    "/settings/rotate-key", name="chat_settings_rotate_key", status_code=202,
    response_model=Envelope[ChatKeyReplyOut],
)  # fmt: skip
def chat_settings_rotate_key(
    auth: Auth = Depends(require(access.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    keys.start_rotation(db, auth.org_id, auth.user.id)
    db.commit()
    keys.dispatch_rekey(auth.org_id)
    return ok({"key": _key_out(db, auth.org_id)}, status_code=202)


@router.get("/me/notification-preferences", name="chat_preferences", response_model=Envelope[ChatPreferencesOut])
def chat_preferences(auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(notify.preferences_out(db, auth.org_id, auth.user.id))


@router.put("/me/notification-preferences", name="chat_preferences_update", response_model=Envelope[ChatPreferencesOut])
def chat_preferences_update(
    body: ChatPreferencesIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    notify.save_preferences(db, auth.org_id, auth.user.id, body.model_dump(exclude_unset=True))
    db.commit()
    return ok(notify.preferences_out(db, auth.org_id, auth.user.id))


# --- 6.10 Chart picker and dashboard threads --------------------------------------------------------------------------


@router.get("/chart-candidates", name="chat_chart_candidates", response_model=Envelope[list[ChatChartCandidateOut]])
def chat_chart_candidates(
    q: str | None = Query(None, max_length=120), auth: Auth = Depends(require(POST)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(cards.candidates(db, auth, q))


@router.get(
    "/threads/dashboard/{dashboard_id}", name="chat_thread", response_model=Envelope[ChatConversationDetailOut | None]
)
def chat_thread(dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    _setup(db, auth)
    found = service.thread_of(db, auth, dashboard_id)
    return ok(_detail(db, auth, found) if found is not None else None)


@router.post(
    "/threads/dashboard/{dashboard_id}/messages", name="chat_thread_message_create", status_code=201,
    response_model=Envelope[ChatMessageOut],
)  # fmt: skip
def chat_thread_message_create(
    dashboard_id: int, body: ChatMessageIn, auth: Auth = Depends(require(POST)), db: Session = Depends(get_db)
) -> JSONResponse:
    _setup(db, auth)
    conversation = service.thread_of(db, auth, dashboard_id, create=True)
    assert conversation is not None
    return _post(db, auth, conversation, body)
