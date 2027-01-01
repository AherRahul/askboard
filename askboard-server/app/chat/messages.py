"""Messages: post, edit, delete, pages, read positions, mention candidates and posting on someone's behalf (plan 13
sections 4.3, 4.4, 4.6, 4.7, 6.4 and 6.7; build tasks 5, 6, 8 and 14).

- **Posting** checks Post in Chat, the archive, the DM switches and (cards) the chart cards switch; numbers the
  message with the conversation's next `seq` (a row-locked UPDATE, so concurrent posts take turns); seals text and
  card with the workspace's current chat key; makes the notifications and sends `message.created` after the commit.
  A repeated `client_id` returns the first message (a retried send). Posting in a public channel joins it.
- **Mentions** are `<@{user_id}>` tokens: kept for people who can open the conversation. `<!all>` is @all: public
  channels only, with Allow @all and the Notify Everyone right, within the per-person hourly limit, the workspace's
  daily limit (its time zone's day) and the plan's `chat_all_mentions_per_day` (429 `all_mention_limit`).
- **Edit**: the author, within `edit_window_minutes` (0 = any time), 403 `edit_window_passed` after. New mentions
  notify; @all can't be added. **Delete**: the author when "Authors may delete their messages" is on, or Manage Chat
  (audited `chat_message.delete` with the conversation, never the text); text and card are wiped.
- **post_as** (4.6) is the only way other features post: as the given person, with their rights; it raises
  `CannotPost` with the reason Phase 10 shows on the delivery.
"""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Auth
from app.chat import access, cards, events, keys, notify, service, settings
from app.chat.schemas import ChatMessageOut
from app.core import audit, clock
from app.core.envelope import ApiError, not_found, validation_error
from app.core.redis import get_redis
from app.models import Alert, ChatConversation, ChatMember, ChatMessage, ChatNotification

TEXT_MAX = 4000
PAGE_DEFAULT = 50
PAGE_MAX = 100
TOKEN = re.compile(r"<@(\d+)>")
ALL_MENTION = "<!all>"

WRITE_SOMETHING = "Write a message."
TOO_LONG = "Use 4,000 characters at most."
BAD_CLIENT_ID = "Use a UUID."
EDIT_WINDOW_PASSED = "This message can no longer be edited."
NO_ALL_IN_EDIT = "@all can't be added in an edit."
ALL_NOT_ALLOWED = "@all isn't available here."
ALL_HOUR = "@all can be used {n} times an hour by one person."
ALL_DAY = "@all has been used {n} times today in this workspace."
FORBIDDEN = "You don't have permission to do that."

# post_as reasons (4.6; shown on the alert's delivery).
OWNER_GONE = "The owner is no longer a member of this workspace."
CHAT_OFF = "Team chat is switched off in this workspace."
NO_POST_RIGHT = "The owner doesn't have the Post in Team chat right."
CHANNEL_GONE = "The chat channel no longer exists."
NOT_A_MEMBER = "The owner isn't a member of that private channel."
CHANNEL_ARCHIVED = "The chat channel is archived."


class CannotPost(Exception):
    """`cannot_post` (4.6): the person can't post there; `reason` says why."""

    code = "cannot_post"

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# --- Output -----------------------------------------------------------------------------------------------------------


def _source_names(db: Session, rows: list[ChatMessage]) -> dict[int, str]:
    ids = {m.source_id for m in rows if m.source in ("alert", "report") and m.source_id is not None}
    if not ids:
        return {}
    return {a.id: a.name for a in db.scalars(select(Alert).where(Alert.id.in_(ids)))}


def outputs(db: Session, organization_id: int, rows: list[ChatMessage]) -> list[dict[str, Any]]:
    """Message items (6.4): decrypted text with the tokens kept, the author, the card."""
    people = access.people(db, organization_id, [m.author_id for m in rows])
    sources = _source_names(db, rows)
    out = []
    for m in rows:
        deleted = m.deleted_at is not None
        author = people.get(m.author_id or 0)
        out.append(
            {
                "id": m.id,
                "seq": m.seq,
                "conversation_id": m.conversation_id,
                "author": author.author() if author is not None else None,
                "text": "" if deleted else (keys.open_body(db, m) or ""),
                "mentions": [] if deleted else [int(u) for u in (m.mention_user_ids or [])],
                "mentions_all": False if deleted else m.mentions_all,
                "card": None if deleted else keys.open_card(db, m),
                "source": m.source,
                "source_id": m.source_id,
                "source_name": sources.get(m.source_id or 0),
                "client_id": str(m.client_id) if m.client_id is not None else None,
                "edited_at": m.edited_at,
                "deleted": deleted,
                "created_at": m.created_at,
            }
        )
    return out


def output(db: Session, organization_id: int, message: ChatMessage) -> dict[str, Any]:
    return outputs(db, organization_id, [message])[0]


def _json(item: dict[str, Any]) -> dict[str, Any]:
    return ChatMessageOut.model_validate(item).model_dump(mode="json")


# --- Checks -----------------------------------------------------------------------------------------------------------


def _check_text(text: str, has_card: bool) -> str:
    if len(text) > TEXT_MAX:
        raise validation_error({"text": TOO_LONG})
    if not text.strip() and not has_card:
        raise validation_error({"text": WRITE_SOMETHING})
    return text


def _client_id(raw: str | None) -> uuid.UUID | None:
    if raw is None or raw == "":
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        raise validation_error({"client_id": BAD_CLIENT_ID}) from None


def check_can_post(db: Session, auth: Auth, conversation: ChatConversation) -> None:
    """Post in Chat, not archived, DMs and groups still allowed (the person already sees the conversation)."""
    if not auth.can(access.POST):
        raise ApiError(403, "forbidden", FORBIDDEN)
    if conversation.archived:
        raise service.archived_error()
    cfg = settings.config(db, auth.org_id)
    if conversation.kind == "dm" and not cfg["allow_dms"]:
        raise ApiError(403, "dms_off", service.DMS_OFF)
    if conversation.kind == "group" and not cfg["allow_group_dms"]:
        raise ApiError(403, "group_dms_off", service.GROUP_DMS_OFF)


def _mentions(db: Session, auth: Auth, conversation: ChatConversation, text: str) -> list[int]:
    """The mentioned people who can open the conversation (others' tokens stay in the text, inert)."""
    ids = list(dict.fromkeys(int(m) for m in TOKEN.findall(text)))
    readers = access.readers(db, auth.org_id)
    out = []
    for uid in ids[:50]:
        if uid not in readers:
            continue
        if conversation.kind == "channel" and not conversation.is_private:
            out.append(uid)
            continue
        person = access.auth_for(db, auth.org_id, uid)
        if person is not None and access.can_see(db, person, conversation):
            out.append(uid)
    return out


def _hour_stamp(db: Session, organization_id: int) -> tuple[str, str]:
    """(hour, day) of the workspace's clock, for the @all counters."""
    from zoneinfo import ZoneInfo

    from app.schedules.service import workspace_timezone

    now = clock.now().astimezone(ZoneInfo(workspace_timezone(db, organization_id)))
    return now.strftime("%Y%m%d%H"), now.strftime("%Y%m%d")


def _all_keys(db: Session, organization_id: int, user_id: int) -> tuple[str, str]:
    hour, day = _hour_stamp(db, organization_id)
    return f"chat:all:h:{organization_id}:{user_id}:{hour}", f"chat:all:d:{organization_id}:{day}"


def all_allowed_here(db: Session, auth: Auth, conversation: ChatConversation | None) -> bool:
    cfg = settings.config(db, auth.org_id)
    return (
        conversation is not None
        and conversation.kind == "channel"
        and not conversation.is_private
        and not conversation.archived
        and bool(cfg["allow_mention_all"])
        and auth.can(access.MENTION_ALL)
    )


def all_limit_reached(db: Session, auth: Auth) -> ApiError | None:
    """The 429 the next @all would get, or None."""
    cfg = settings.config(db, auth.org_id)
    hour_key, day_key = _all_keys(db, auth.org_id, auth.user.id)
    r = get_redis()
    used_hour = int(r.get(hour_key) or 0)
    used_day = int(r.get(day_key) or 0)
    per_hour = int(cfg["mention_all_per_hour"])
    per_day = int(cfg["mention_all_per_day"])
    plan_cap = cfg.plan["all_mentions_per_day"]
    if used_hour >= per_hour:
        return ApiError(429, "all_mention_limit", ALL_HOUR.format(n=per_hour), {"limit": "hour", "max": per_hour})
    if used_day >= per_day:
        which = "plan" if plan_cap is not None and int(plan_cap) <= per_day else "day"
        return ApiError(429, "all_mention_limit", ALL_DAY.format(n=per_day), {"limit": which, "max": per_day})
    return None


def _count_all(db: Session, organization_id: int, user_id: int) -> None:
    """Use one @all (after the commit)."""
    hour_key, day_key = _all_keys(db, organization_id, user_id)

    def count() -> None:
        pipe = get_redis().pipeline()
        pipe.incr(hour_key)
        pipe.expire(hour_key, 3600)
        pipe.incr(day_key)
        pipe.expire(day_key, 26 * 3600)
        pipe.execute()

    events.on_commit(db, count)


# --- Posting ----------------------------------------------------------------------------------------------------------


def _create(
    db: Session,
    auth: Auth,
    conversation: ChatConversation,
    text: str,
    card: dict[str, Any] | None,
    *,
    mentions: list[int],
    mentions_all: bool,
    client_id: uuid.UUID | None,
    source: str,
    source_id: int | None,
) -> ChatMessage:
    org = auth.org_id
    seq = service.touch(db, conversation.id)
    body_ct, card_ct, nonce, version = keys.seal(db, org, conversation.id, seq, text, card)
    message = ChatMessage(
        organization_id=org, conversation_id=conversation.id, seq=seq, author_id=auth.user.id, body_ct=body_ct,
        card_ct=card_ct, nonce=nonce, key_version=version, mention_user_ids=mentions, mentions_all=mentions_all,
        source=source, source_id=source_id, client_id=client_id, created_at=clock.now(),
    )  # fmt: skip
    db.add(message)
    db.flush()
    # The author has read their own message; a thread keeps a row for its readers' positions.
    row = access.member_row(db, conversation.id, auth.user.id)
    if row is None and conversation.kind == "thread":
        row = service._add_member(db, conversation, auth.user.id)
    bells_read = 0
    if row is not None:
        row.last_read_seq = max(row.last_read_seq, seq)
        # Replying reads what came before it: its bells go too, or they'd stay lit with nothing left to open.
        bells_read = notify.read_up_to(db, auth.user.id, conversation.id, row.last_read_seq)
    notify.on_message(db, conversation, message, mention_ids=mentions, mentions_all=mentions_all)
    notify.bump(db, org, messages=1, all_mentions=1 if mentions_all else 0)
    notify.seen_active(db, org, auth.user.id, "au")
    if mentions_all:
        _count_all(db, org, auth.user.id)
    item = _json(output(db, org, message))
    events.queue(
        db, org, "message.created", {"conversation_id": conversation.id, "seq": seq, "message": item},
        service.audience_for(db, conversation),
    )  # fmt: skip
    if bells_read:
        notify.announce_counts(db, org, [auth.user.id], conversation.id)
    return message


def post(
    db: Session, auth: Auth, conversation: ChatConversation, text: str, card_in: dict[str, Any] | None,
    client_id_raw: str | None,
) -> tuple[ChatMessage, bool]:  # fmt: skip
    """`POST .../messages` as the signed-in person. Returns (message, created)."""
    client_id = _client_id(client_id_raw)
    if client_id is not None:
        earlier = db.scalar(
            select(ChatMessage).where(
                ChatMessage.conversation_id == conversation.id, ChatMessage.client_id == client_id
            )
        )
        if earlier is not None:
            return earlier, False
    check_can_post(db, auth, conversation)
    card = cards.validate(db, auth, card_in) if card_in is not None else None
    text = _check_text(text or "", card is not None)
    mentions_all = ALL_MENTION in text
    if mentions_all:
        if not all_allowed_here(db, auth, conversation):
            raise ApiError(403, "all_mention_not_allowed", ALL_NOT_ALLOWED)
        problem = all_limit_reached(db, auth)
        if problem is not None:
            raise problem
    mentions = _mentions(db, auth, conversation, text)
    # Posting in a public channel joins it.
    if conversation.kind == "channel" and access.member_row(db, conversation.id, auth.user.id) is None:
        service.join(db, auth, conversation)
    message = _create(
        db, auth, conversation, text, card, mentions=mentions, mentions_all=mentions_all, client_id=client_id,
        source="user", source_id=None,
    )  # fmt: skip
    return message, True


def post_as(
    db: Session,
    organization_id: int,
    user_id: int,
    conversation_id: int,
    text: str,
    *,
    source: str = "alert",
    source_id: int | None = None,
) -> ChatMessage:
    """Post as someone (alerts and reports, 4.6), with their rights. Raises `CannotPost` with the reason."""
    if not access.feature_on(db, organization_id):
        raise CannotPost(CHAT_OFF)
    auth = access.auth_for(db, organization_id, user_id)
    if auth is None or not auth.can(access.READ):
        raise CannotPost(OWNER_GONE if auth is None else NO_POST_RIGHT)
    if not auth.can(access.POST):
        raise CannotPost(NO_POST_RIGHT)
    conversation = db.get(ChatConversation, conversation_id)
    if conversation is None or conversation.organization_id != organization_id or conversation.kind != "channel":
        raise CannotPost(CHANNEL_GONE)
    if not access.can_see(db, auth, conversation):
        raise CannotPost(NOT_A_MEMBER)
    if conversation.archived:
        raise CannotPost(CHANNEL_ARCHIVED)
    body = (text or "").replace(ALL_MENTION, "@all").strip()[:TEXT_MAX] or "(empty message)"
    mentions = _mentions(db, auth, conversation, body)
    with db.begin_nested():
        return _create(
            db, auth, conversation, body, None, mentions=mentions, mentions_all=False, client_id=None, source=source,
            source_id=source_id,
        )  # fmt: skip


def postable_channels(db: Session, organization_id: int, user_id: int) -> list[ChatConversation]:
    """Channels this person can post in (alerts' channel picker): public ones and private ones they are in."""
    if not access.feature_on(db, organization_id):
        return []
    auth = access.auth_for(db, organization_id, user_id)
    if auth is None or not auth.can(access.READ) or not auth.can(access.POST):
        return []
    mine = select(ChatMember.conversation_id).where(ChatMember.user_id == user_id, ChatMember.left_at.is_(None))
    return list(
        db.scalars(
            select(ChatConversation)
            .where(
                ChatConversation.organization_id == organization_id,
                ChatConversation.kind == "channel",
                ChatConversation.archived.is_(False),
                (ChatConversation.is_private.is_(False)) | (ChatConversation.id.in_(mine)),
            )
            .order_by(ChatConversation.name)
            .execution_options(skip_org_scope=True)
        )
    )


# --- Edit and delete --------------------------------------------------------------------------------------------------


def get_message(db: Session, auth: Auth, message_id: int) -> tuple[ChatMessage, ChatConversation]:
    """A message in a conversation the person may open (404 otherwise)."""
    message = db.get(ChatMessage, message_id)
    if message is None or message.organization_id != auth.org_id:
        raise not_found()
    conversation = service.get_visible(db, auth, message.conversation_id)
    return message, conversation


def edit(db: Session, auth: Auth, message: ChatMessage, conversation: ChatConversation, text: str) -> None:
    if message.deleted_at is not None or message.author_id != auth.user.id or message.source != "user":
        raise ApiError(403, "forbidden", FORBIDDEN)
    if not auth.can(access.POST):
        raise ApiError(403, "forbidden", FORBIDDEN)
    if conversation.archived:
        raise service.archived_error()
    window = int(settings.config(db, auth.org_id)["edit_window_minutes"])
    if window > 0 and clock.now() - message.created_at > timedelta(minutes=window):
        raise ApiError(403, "edit_window_passed", EDIT_WINDOW_PASSED)
    card = keys.open_card(db, message)
    text = _check_text(text or "", card is not None)
    if ALL_MENTION in text and not message.mentions_all:
        raise validation_error({"text": NO_ALL_IN_EDIT})
    old = {int(u) for u in (message.mention_user_ids or [])}
    mentions = _mentions(db, auth, conversation, text)
    body_ct, card_ct, nonce, version = keys.seal(db, auth.org_id, conversation.id, message.seq, text, card)
    message.body_ct, message.card_ct, message.nonce, message.key_version = body_ct, card_ct, nonce, version
    message.mention_user_ids = mentions
    message.mentions_all = message.mentions_all and ALL_MENTION in text
    message.edited_at = clock.now()
    db.flush()
    new = [u for u in mentions if u not in old]
    if new:
        notify.on_message(db, conversation, message, mention_ids=new, mentions_all=False, edit=True)
    events.queue(
        db, auth.org_id, "message.updated",
        {"conversation_id": conversation.id, "seq": message.seq, "message": _json(output(db, auth.org_id, message))},
        service.audience_for(db, conversation),
    )  # fmt: skip


def delete(db: Session, auth: Auth, message: ChatMessage, conversation: ChatConversation) -> None:
    if message.deleted_at is not None:
        return
    own = message.author_id == auth.user.id and message.source == "user"
    cfg = settings.config(db, auth.org_id)
    manager = auth.can(access.MANAGE)
    if own and not manager and conversation.archived:
        raise service.archived_error()
    if not ((own and cfg["allow_delete_own"]) or manager):
        raise ApiError(403, "forbidden", FORBIDDEN)
    message.body_ct = message.card_ct = message.nonce = None
    message.mention_user_ids = []
    message.mentions_all = False
    message.deleted_at = clock.now()
    message.deleted_by = auth.user.id
    touched = [
        int(u) for u in db.scalars(select(ChatNotification.user_id).where(ChatNotification.message_id == message.id))
    ]
    db.execute(
        sql_delete(ChatNotification)
        .where(ChatNotification.message_id == message.id)
        .execution_options(synchronize_session=False)
    )
    db.flush()
    if not own:
        audit.write(
            db, organization_id=auth.org_id, action="delete", entity_type="chat_message", entity_id=message.id,
            before={"conversation_id": conversation.id, "seq": message.seq, "author_id": message.author_id},
        )  # fmt: skip
    events.queue(
        db, auth.org_id, "message.deleted",
        {"conversation_id": conversation.id, "seq": message.seq, "message_id": message.id},
        service.audience_for(db, conversation),
    )  # fmt: skip
    if touched:
        notify.announce_counts(db, auth.org_id, touched, conversation.id)


# --- Pages and read positions -----------------------------------------------------------------------------------------


def page(
    db: Session,
    auth: Auth,
    conversation: ChatConversation,
    *,
    limit: int,
    before_seq: int | None,
    after_seq: int | None,
    around_seq: int | None,
) -> dict[str, Any]:
    """6.4: oldest first. No cursor = the newest page."""
    limit = max(1, min(limit, PAGE_MAX))
    base = select(ChatMessage).where(ChatMessage.conversation_id == conversation.id)
    rows: list[ChatMessage]
    if after_seq is not None:
        rows = list(db.scalars(base.where(ChatMessage.seq > after_seq).order_by(ChatMessage.seq).limit(limit)))
    elif around_seq is not None:
        half = limit // 2
        older = list(db.scalars(base.where(ChatMessage.seq < around_seq).order_by(ChatMessage.seq.desc()).limit(half)))
        newer = list(
            db.scalars(base.where(ChatMessage.seq >= around_seq).order_by(ChatMessage.seq).limit(limit - len(older)))
        )
        rows = list(reversed(older)) + newer
    else:
        stmt = base
        if before_seq is not None:
            stmt = stmt.where(ChatMessage.seq < before_seq)
        rows = list(reversed(list(db.scalars(stmt.order_by(ChatMessage.seq.desc()).limit(limit)))))

    def exists(condition: Any) -> bool:
        found = db.scalar(
            select(ChatMessage.id).where(ChatMessage.conversation_id == conversation.id, condition).limit(1)
        )
        return found is not None

    if rows:
        more_before = exists(ChatMessage.seq < rows[0].seq)
        more_after = exists(ChatMessage.seq > rows[-1].seq)
    else:
        more_before = before_seq is not None and exists(ChatMessage.seq < before_seq)
        more_after = after_seq is not None and exists(ChatMessage.seq > after_seq)
    return {
        "items": outputs(db, auth.org_id, rows),
        "has_more_before": more_before,
        "has_more_after": more_after,
        "last_seq": conversation.last_seq,
        "conversation_id": conversation.id,
    }


def mark_read(db: Session, auth: Auth, conversation: ChatConversation, seq: int) -> int:
    """Move the person's read position forward (never back, never past the newest) and read their rows up to it."""
    row = access.member_row(db, conversation.id, auth.user.id)
    if row is None and conversation.kind == "thread":
        row = service._add_member(db, conversation, auth.user.id)
    if row is None:
        return 0
    target = min(seq, conversation.last_seq)
    notify.seen_active(db, auth.org_id, auth.user.id, "ar")
    if target <= row.last_read_seq:
        # Already read this far (a reply of their own moved the position): bells left from before still clear.
        if notify.read_up_to(db, auth.user.id, conversation.id, row.last_read_seq):
            notify.announce_counts(db, auth.org_id, [auth.user.id], conversation.id)
        return row.last_read_seq
    row.last_read_seq = target
    notify.read_up_to(db, auth.user.id, conversation.id, target)
    db.flush()
    events.queue(
        db, auth.org_id, "conversation.read", {"conversation_id": conversation.id, "last_read_seq": target},
        events.to_users(auth.user.id),
    )  # fmt: skip
    notify.announce_counts(db, auth.org_id, [auth.user.id], conversation.id)
    return target


# --- Mention candidates (6.7) -----------------------------------------------------------------------------------------


def candidates(db: Session, auth: Auth, q: str, limit: int, conversation: ChatConversation | None) -> dict[str, Any]:
    """Active members who can read chat (not you) whose name or email starts with q; the conversation's people
    first. Private channels, DMs and groups: only their members; threads: people who can open the dashboard."""
    limit = max(1, min(limit, 50))
    query = (q or "").strip().lower().lstrip("@")
    pool = access.readers(db, auth.org_id) - {auth.user.id}
    inside: set[int] = set()
    if conversation is not None:
        inside = set(service.member_ids(db, conversation.id))
        if conversation.kind in ("dm", "group") or (conversation.kind == "channel" and conversation.is_private):
            pool &= inside
        elif conversation.kind == "thread":
            pool = {
                u
                for u in pool
                if (person := access.auth_for(db, auth.org_id, u)) is not None
                and access.can_see(db, person, conversation)
            }
    found = access.people(db, auth.org_id, pool)

    def matches(p: access.Person) -> bool:
        if not query:
            return True
        words = [p.first_name.lower(), p.last_name.lower(), p.name.lower(), p.email.lower()]
        return any(w.startswith(query) for w in words if w)

    people = sorted(
        (p for p in found.values() if p.active and matches(p)),
        key=lambda p: (p.id not in inside, p.name.lower(), p.id),
    )[:limit]
    everyone: dict[str, Any] | None = None
    if (
        conversation is not None
        and all_allowed_here(db, auth, conversation)
        and "all".startswith(query or "")
        and all_limit_reached(db, auth) is None
    ):
        everyone = {"label": "@all", "count": len(access.readers(db, auth.org_id) - {auth.user.id})}
    return {
        "people": [
            {"id": p.id, "name": p.name, "email": p.email, "initials": p.initials, "in_conversation": p.id in inside}
            for p in people
        ],
        "all": everyone,
    }
