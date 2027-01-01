"""Conversations: setup, lists, channels, direct and group messages, members, dashboard threads (plan 13 sections
4.1, 4.2, 6.1 to 6.3, 6.5, 6.6 and 6.10; build tasks 3, 4, 10 (archive) and 13).

- **Setup** on the first chat call in a workspace (4.2): under an advisory lock, the public channel
  "general" with the topic "Everyone in the workspace", chat key version 1, and the settings
  `chat_default_channels` and `chat_setup_done`. Concurrent first calls make one channel.
- **Default channels**: every `GET /chat/me` joins the person to the default channels they aren't in.
- **Channels**: slug = the name lower-cased, spaces to "-", only a-z 0-9 - _; unique per workspace with archived ones.
  The creator is the channel's admin. Archived channels are read-only, listed last, and still count toward the
  `chat_channels` plan limit. Leaving: not from default channels; a private channel nobody is left in is archived.
- **DMs and groups** are unique by their member set (`dm_key`: sorted ids joined by "-"); New message reopens one.
- **Threads** (dashboard comments): one per dashboard, made with the first comment; readers of the dashboard may read
  them; a row in `chat_members` holds a reader's position once they read or comment.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Auth
from app.chat import access, events, keys, settings
from app.chat.access import Person
from app.core import audit, clock
from app.core.envelope import ApiError, not_found, validation_error
from app.models import (
    ChatConversation,
    ChatMember,
    ChatMessage,
    ChatNotification,
    Dashboard,
    Membership,
    WorkspaceSetting,
)
from app.plans import service as plans

GENERAL = "general"
GENERAL_TOPIC = "Everyone in the workspace"
NAME_MAX = 80
TOPIC_MAX = 250

NAME_TAKEN = "A channel with this name already exists."
NAME_INVALID = "Use 1 to 80 letters, digits, hyphens or underscores."
TOPIC_TOO_LONG = "Use 250 characters at most."
ARCHIVED = "This channel is archived. It can be read but not written in."
DEFAULT_CHANNEL = "Everyone stays in default channels."
CANNOT_LEAVE = "You can't leave a direct or group message."
NOT_MEMBER = "Join the channel first."
DMS_OFF = "Direct messages are switched off in this workspace."
GROUP_DMS_OFF = "Group messages are switched off in this workspace."
GROUP_TOO_LARGE = "A group message can have up to {max} people."
DM_FIXED = "A direct message is between two people. Start a group message instead."
GROUP_EXISTS = "A group message with these people already exists."
PICK_PEOPLE = "Pick at least one person."
PEOPLE_INVALID = "Pick people from this workspace."


def _only(stmt: Any) -> Any:
    return stmt.execution_options(skip_org_scope=True)


def archived_error() -> ApiError:
    return ApiError(409, "archived", ARCHIVED)


# --- Setup (4.2) ------------------------------------------------------------------------------------------------------


def _setting_text(db: Session, organization_id: int, key: str) -> str | None:
    """The stored text straight from the table (not the session's identity map: another request may have set it)."""
    return db.scalar(
        _only(
            select(WorkspaceSetting.value).where(
                WorkspaceSetting.organization_id == organization_id, WorkspaceSetting.key == key
            )
        )
    )


def ensure_setup(db: Session, organization_id: int, user_id: int) -> None:
    """Set chat up on the first chat call in the workspace (commits when it does)."""
    if _setting_text(db, organization_id, "chat_setup_done") == "true":
        return
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"chat_setup:{organization_id}"})
    if _setting_text(db, organization_id, "chat_setup_done") == "true":
        db.commit()
        return
    keys.ensure(db, organization_id)
    general = db.scalar(
        select(ChatConversation).where(ChatConversation.kind == "channel", ChatConversation.slug == GENERAL)
    )
    if general is None:
        general = ChatConversation(
            organization_id=organization_id, kind="channel", name=GENERAL, slug=GENERAL, topic=GENERAL_TOPIC,
            is_private=False, created_by=user_id,
        )  # fmt: skip
        db.add(general)
        db.flush()
    settings.set_default_channels(db, organization_id, user_id, [general.id])
    from app.services.workspace import put_setting

    put_setting(db, organization_id, user_id, "chat_setup_done", "true")
    db.commit()


def join_defaults(db: Session, auth: Auth) -> list[int]:
    """Join the person to every default channel they aren't in (their visit to the Chat page). Returns the ids."""
    ids = settings.config(db, auth.org_id)["default_channels"]
    if not ids:
        return []
    joined = []
    for conversation in db.scalars(
        select(ChatConversation).where(
            ChatConversation.id.in_(ids),
            ChatConversation.kind == "channel",
            ChatConversation.is_private.is_(False),
            ChatConversation.archived.is_(False),
        )
        .order_by(ChatConversation.id)  # one order for everyone, so two joins never lock in opposite orders
    ):
        if access.member_row(db, conversation.id, auth.user.id) is None:
            _add_member(db, conversation, auth.user.id)
            joined.append(conversation.id)
    for conversation_id in joined:
        _recount(db, conversation_id)
    return joined


# --- Members ----------------------------------------------------------------------------------------------------------


def _add_member(db: Session, conversation: ChatConversation, user_id: int, role: str = "member") -> ChatMember:
    """Add (or bring back) a person. Channels start them at the newest message; DMs and groups notify on all."""
    level = "all" if conversation.kind in ("dm", "group") else "mentions"
    if conversation.id is not None:
        # Lock the conversation before the member row goes in. The row's foreign key takes a share lock on the
        # conversation; taken first, two people joining at once each held one and then waited for the other in
        # _recount's FOR UPDATE (a deadlock: the first visit to Team chat failed for one of them).
        db.execute(select(ChatConversation.id).where(ChatConversation.id == conversation.id).with_for_update())
    row = db.get(ChatMember, (conversation.id, user_id))
    if row is None:
        row = ChatMember(
            organization_id=conversation.organization_id, conversation_id=conversation.id, user_id=user_id,
            role=role, notify_level=level, last_read_seq=conversation.last_seq,
        )  # fmt: skip
        db.add(row)
    elif row.left_at is not None:
        row.left_at = None
        row.joined_at = clock.now()
        row.last_read_seq = max(row.last_read_seq, conversation.last_seq)
        if role == "admin":
            row.role = role
    db.flush()
    return row


def _recount(db: Session, conversation_id: int) -> int:
    """member_count = people in it who are still active members of the workspace (5.1: kept by the service). The
    row lock makes two people joining at once count each other (the later one counts after the earlier commits)."""
    conversation = db.get(ChatConversation, conversation_id)
    assert conversation is not None
    db.flush()
    db.execute(select(ChatConversation.id).where(ChatConversation.id == conversation_id).with_for_update())
    count = int(
        db.scalar(
            select(func.count())
            .select_from(ChatMember)
            .join(
                Membership,
                and_(
                    Membership.user_id == ChatMember.user_id,
                    Membership.organization_id == ChatMember.organization_id,
                    Membership.is_active.is_(True),
                ),
            )
            .where(ChatMember.conversation_id == conversation_id, ChatMember.left_at.is_(None))
        )
        or 0
    )
    conversation.member_count = count
    return count


def member_ids(db: Session, conversation_id: int) -> list[int]:
    return [
        int(u)
        for u in db.scalars(
            select(ChatMember.user_id).where(
                ChatMember.conversation_id == conversation_id, ChatMember.left_at.is_(None)
            )
        )
    ]


def audience_for(db: Session, conversation: ChatConversation, also: Iterable[int] = ()) -> events.Audience:
    """Who hears about this conversation: everyone for public channels, the dashboard's readers for threads, the
    members otherwise (plus `also`, people who just left or were added)."""
    if conversation.kind == "channel" and not conversation.is_private:
        return events.PUBLIC
    if conversation.kind == "thread" and conversation.resource_id is not None:
        return events.to_dashboard(conversation.resource_id)
    return events.to_users(*member_ids(db, conversation.id), *also)


def announce(db: Session, conversation: ChatConversation, reason: str, also: Iterable[int] = ()) -> None:
    events.queue(
        db, conversation.organization_id, "conversation.updated",
        {"conversation_id": conversation.id, "kind": conversation.kind, "reason": reason},
        audience_for(db, conversation, also),
    )  # fmt: skip


# --- Reading rows -----------------------------------------------------------------------------------------------------


def get_visible(db: Session, auth: Auth, conversation_id: int) -> ChatConversation:
    """A conversation the person may open (404 otherwise, never 403)."""
    conversation = db.get(ChatConversation, conversation_id)
    if conversation is None or not access.can_see(db, auth, conversation):
        raise not_found()
    return conversation


def _dashboards(db: Session, ids: Iterable[int | None]) -> dict[int, Dashboard]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    return {d.id: d for d in db.scalars(select(Dashboard).where(Dashboard.id.in_(wanted)))}


def _people_of(db: Session, conversations: list[ChatConversation]) -> dict[int, list[int]]:
    """The member ids of DMs and groups (for their names)."""
    ids = [c.id for c in conversations if c.kind in ("dm", "group")]
    out: dict[int, list[int]] = {i: [] for i in ids}
    if ids:
        for conversation_id, user_id in db.execute(
            select(ChatMember.conversation_id, ChatMember.user_id)
            .where(ChatMember.conversation_id.in_(ids), ChatMember.left_at.is_(None))
            .order_by(ChatMember.joined_at, ChatMember.user_id)
        ):
            out[conversation_id].append(int(user_id))
    return out


def unread_counts(db: Session, user_id: int, conversation_ids: list[int]) -> dict[int, int]:
    """Messages after the person's read position not written by them (4.7), per conversation they are in."""
    if not conversation_ids:
        return {}
    rows = db.execute(
        select(ChatMessage.conversation_id, func.count())
        .join(
            ChatMember,
            and_(ChatMember.conversation_id == ChatMessage.conversation_id, ChatMember.user_id == user_id),
        )
        .where(
            ChatMessage.conversation_id.in_(conversation_ids),
            ChatMessage.seq > ChatMember.last_read_seq,
            ChatMember.left_at.is_(None),
            or_(ChatMessage.author_id.is_(None), ChatMessage.author_id != user_id),
            ChatMessage.deleted_at.is_(None),
        )
        .group_by(ChatMessage.conversation_id)
    )
    return {int(c): int(n) for c, n in rows}


def mention_counts(db: Session, user_id: int) -> dict[int, int]:
    """Unread mention and @all notifications per conversation."""
    rows = db.execute(
        select(ChatNotification.conversation_id, func.count())
        .where(
            ChatNotification.user_id == user_id,
            ChatNotification.read_at.is_(None),
            ChatNotification.kind.in_(("mention", "all")),
        )
        .group_by(ChatNotification.conversation_id)
    )
    return {int(c): int(n) for c, n in rows}


def _thread_unread(db: Session, user_id: int, conversation: ChatConversation, row: ChatMember | None) -> int:
    """A thread's unread comments for someone with no row yet: every comment not theirs."""
    after = row.last_read_seq if row is not None else 0
    return int(
        db.scalar(
            select(func.count()).where(
                ChatMessage.conversation_id == conversation.id,
                ChatMessage.seq > after,
                or_(ChatMessage.author_id.is_(None), ChatMessage.author_id != user_id),
                ChatMessage.deleted_at.is_(None),
            )
        )
        or 0
    )


class Outputs:
    """Builds conversation items for one person, loading names, members and counts in a few queries."""

    def __init__(self, db: Session, auth: Auth, conversations: list[ChatConversation]) -> None:
        self.db = db
        self.auth = auth
        me = auth.user.id
        ids = [c.id for c in conversations]
        self.rows: dict[int, ChatMember] = {}
        if ids:
            self.rows = {
                r.conversation_id: r
                for r in db.scalars(
                    select(ChatMember).where(ChatMember.conversation_id.in_(ids), ChatMember.user_id == me)
                )
                if r.left_at is None
            }
        self.unread = unread_counts(db, me, [i for i in ids if i in self.rows])
        self.mentions = mention_counts(db, me)
        self.members = _people_of(db, conversations)
        wanted: set[int] = {u for users in self.members.values() for u in users}
        wanted |= {c.created_by for c in conversations if c.created_by is not None}
        self.people = access.people(db, auth.org_id, wanted)
        self.boards = _dashboards(db, [c.resource_id for c in conversations if c.kind == "thread"])
        self.defaults = set(settings.config(db, auth.org_id)["default_channels"])

    def _title(self, conversation: ChatConversation, others: list[Person]) -> str:
        if conversation.kind == "channel":
            return f"#{conversation.name}"
        if conversation.kind == "thread":
            board = self.boards.get(conversation.resource_id or 0)
            return board.name if board is not None else "Board"
        if not others:
            return "Just you"
        return ", ".join(p.name for p in others)

    def item(self, conversation: ChatConversation) -> dict[str, Any]:
        me = self.auth.user.id
        row = self.rows.get(conversation.id)
        others = [self.people[u] for u in self.members.get(conversation.id, []) if u != me and u in self.people]
        if conversation.kind == "thread":
            unread = _thread_unread(self.db, me, conversation, row)
        else:
            unread = self.unread.get(conversation.id, 0) if row is not None else 0
        creator = self.people.get(conversation.created_by or 0)
        board = self.boards.get(conversation.resource_id or 0) if conversation.kind == "thread" else None
        return {
            "id": conversation.id,
            "kind": conversation.kind,
            "name": conversation.name,
            "slug": conversation.slug,
            "title": self._title(conversation, others),
            "topic": conversation.topic,
            "is_private": conversation.is_private,
            "resource_type": conversation.resource_type,
            "resource_id": conversation.resource_id,
            "archived": conversation.archived,
            "member_count": conversation.member_count,
            "last_seq": conversation.last_seq,
            "last_message_at": conversation.last_message_at,
            "people": [p.person() for p in others],
            "me": {
                "joined": row is not None,
                "role": row.role if row is not None else None,
                "last_read_seq": row.last_read_seq if row is not None else 0,
                "notify_level": row.notify_level if row is not None else "mentions",
                "muted_until": row.muted_until if row is not None else None,
            },
            "unread": unread,
            "mentions": self.mentions.get(conversation.id, 0),
            "is_default": conversation.id in self.defaults,
            "created_by": creator.author() if creator is not None else None,
            "created_at": conversation.created_at,
            "archived_at": conversation.archived_at,
            "resource_slug": board.slug if board is not None else None,
        }

    def detail(self, conversation: ChatConversation) -> dict[str, Any]:
        found = self.item(conversation)
        row = self.rows.get(conversation.id)
        admin = access.is_channel_admin(self.db, self.auth, conversation)
        found.update(
            can_admin=admin,
            can_post=can_post(self.db, self.auth, conversation),
            can_leave=conversation.kind == "channel" and row is not None and conversation.id not in self.defaults,
            can_add_people=(
                not conversation.archived
                and self.auth.can(access.POST)
                and row is not None
                and conversation.kind in ("channel", "group")
            ),
            can_archive=admin and conversation.kind == "channel" and not conversation.archived,
            can_unarchive=self.auth.can(access.MANAGE) and conversation.kind == "channel" and conversation.archived,
        )
        return found


def can_post(db: Session, auth: Auth, conversation: ChatConversation) -> bool:
    """Whether the composer shows (rights, archive, DM switches); membership is already implied by seeing it."""
    if conversation.archived or not auth.can(access.POST):
        return False
    cfg = settings.config(db, auth.org_id)
    if conversation.kind == "dm" and not cfg["allow_dms"]:
        return False
    return not (conversation.kind == "group" and not cfg["allow_group_dms"])


def detail_out(db: Session, auth: Auth, conversation: ChatConversation) -> dict[str, Any]:
    return Outputs(db, auth, [conversation]).detail(conversation)


def list_conversations(db: Session, auth: Auth) -> list[dict[str, Any]]:
    """6.2: joined channels, DMs and groups (no threads); newest activity first, archived last."""
    rows = list(
        db.scalars(
            select(ChatConversation)
            .join(ChatMember, ChatMember.conversation_id == ChatConversation.id)
            .where(
                ChatMember.user_id == auth.user.id,
                ChatMember.left_at.is_(None),
                ChatConversation.kind != "thread",
            )
            .order_by(
                ChatConversation.archived,
                ChatConversation.last_message_at.desc().nulls_last(),
                ChatConversation.created_at.desc(),
            )
        )
    )
    outputs = Outputs(db, auth, rows)
    return [outputs.item(c) for c in rows]


def members_out(db: Session, auth: Auth, conversation: ChatConversation) -> list[dict[str, Any]]:
    """The members popover: active members, sorted by name."""
    if conversation.kind == "thread":
        return []
    rows = list(
        db.scalars(
            select(ChatMember).where(ChatMember.conversation_id == conversation.id, ChatMember.left_at.is_(None))
        )
    )
    found = access.people(db, auth.org_id, [r.user_id for r in rows])
    out = []
    for row in rows:
        person = found.get(row.user_id)
        if person is None or not person.active:
            continue
        out.append(
            {
                "user_id": person.id, "name": person.name, "initials": person.initials, "email": person.email,
                "role": row.role, "joined_at": row.joined_at, "you": person.id == auth.user.id,
            }
        )  # fmt: skip
    return sorted(out, key=lambda p: (p["name"].lower(), p["user_id"]))


# --- Channels (6.5) ---------------------------------------------------------------------------------------------------


def clean_name(raw: str | None) -> str:
    """ "Sales Weekly!" -> "sales-weekly" (4.2: lower-case, spaces to "-", only a-z 0-9 - _)."""
    name = re.sub(r"\s+", "-", (raw or "").strip().lower())
    return re.sub(r"[^a-z0-9_-]", "", name)


def _check_name(raw: str | None) -> str:
    name = clean_name(raw)
    if not 1 <= len(name) <= NAME_MAX:
        raise validation_error({"name": NAME_INVALID})
    return name


def _check_topic(raw: str | None) -> str | None:
    topic = (raw or "").strip()
    if len(topic) > TOPIC_MAX:
        raise validation_error({"topic": TOPIC_TOO_LONG})
    return topic or None


def _slug_taken(db: Session, slug: str, except_id: int | None = None) -> bool:
    stmt = select(ChatConversation.id).where(ChatConversation.kind == "channel", ChatConversation.slug == slug)
    if except_id is not None:
        stmt = stmt.where(ChatConversation.id != except_id)
    return db.scalar(stmt) is not None


def _valid_people(db: Session, organization_id: int, ids: Iterable[int], me: int) -> list[int]:
    """Active members who can read chat; anyone else makes the list invalid (None)."""
    wanted = list(dict.fromkeys(int(i) for i in ids if int(i) != me))
    allowed = access.readers(db, organization_id)
    if any(i not in allowed for i in wanted):
        raise ApiError(404, "not_found", "Not found.", {"fields": {"user_ids": PEOPLE_INVALID}})
    return wanted


def browse(db: Session, auth: Auth, q: str | None) -> list[dict[str, Any]]:
    """Browse channels (3.3): every public channel, archived last."""
    stmt = select(ChatConversation).where(ChatConversation.kind == "channel", ChatConversation.is_private.is_(False))
    if q and q.strip():
        stmt = stmt.where(ChatConversation.name.ilike(f"%{clean_name(q) or q.strip().lower()}%"))
    rows = list(db.scalars(stmt.order_by(ChatConversation.archived, ChatConversation.name)))
    mine = set(
        db.scalars(
            select(ChatMember.conversation_id).where(
                ChatMember.user_id == auth.user.id,
                ChatMember.left_at.is_(None),
                ChatMember.conversation_id.in_([c.id for c in rows] or [0]),
            )
        )
    )
    defaults = set(settings.config(db, auth.org_id)["default_channels"])
    return [
        {
            "id": c.id, "name": c.name or "", "title": f"#{c.name}", "topic": c.topic, "member_count": c.member_count,
            "joined": c.id in mine, "last_message_at": c.last_message_at, "archived": c.archived,
            "is_default": c.id in defaults,
        }
        for c in rows
    ]  # fmt: skip


def create_channel(
    db: Session, auth: Auth, name: str, topic: str | None, is_private: bool, member_ids_in: list[int]
) -> ChatConversation:
    """New channel (3.5): the plan's `chat_channels` limit, a unique slug; the creator becomes its admin."""
    slug = _check_name(name)
    clean_topic = _check_topic(topic)
    try:
        people_ids = _valid_people(db, auth.org_id, member_ids_in, auth.user.id)
    except ApiError:
        raise validation_error({"member_ids": PEOPLE_INVALID}) from None
    plans.check_limit(db, auth.org_id, "chat_channels")
    if _slug_taken(db, slug):
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
    conversation = ChatConversation(
        organization_id=auth.org_id, kind="channel", name=slug, slug=slug, topic=clean_topic, is_private=is_private,
        created_by=auth.user.id,
    )  # fmt: skip
    try:
        with db.begin_nested():
            db.add(conversation)
            db.flush()
    except IntegrityError:
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from None
    _add_member(db, conversation, auth.user.id, role="admin")
    for user_id in people_ids:
        _add_member(db, conversation, user_id)
    _recount(db, conversation.id)
    audit.write(db, organization_id=auth.org_id, action="create", entity_type="chat_channel", entity_id=conversation.id,
                after={"name": slug, "is_private": is_private, "members": len(people_ids) + 1})  # fmt: skip
    announce(db, conversation, "created")
    return conversation


def join(db: Session, auth: Auth, conversation: ChatConversation) -> None:
    if conversation.kind != "channel" or conversation.is_private:
        raise not_found()
    if conversation.archived:
        raise archived_error()
    if access.member_row(db, conversation.id, auth.user.id) is None:
        _add_member(db, conversation, auth.user.id)
        _recount(db, conversation.id)
        announce(db, conversation, "joined", also=[auth.user.id])


def leave(db: Session, auth: Auth, conversation: ChatConversation) -> None:
    if conversation.kind != "channel":
        raise ApiError(409, "cannot_leave", CANNOT_LEAVE)
    if conversation.id in settings.config(db, auth.org_id)["default_channels"]:
        raise ApiError(409, "default_channel", DEFAULT_CHANNEL)
    row = access.member_row(db, conversation.id, auth.user.id)
    if row is None:
        return
    row.left_at = clock.now()
    db.flush()
    left = _recount(db, conversation.id)
    if conversation.is_private and left == 0 and not conversation.archived:
        conversation.archived, conversation.archived_at, conversation.archived_by = True, clock.now(), auth.user.id
    announce(db, conversation, "left", also=[auth.user.id])


def add_people(db: Session, auth: Auth, conversation: ChatConversation, user_ids: list[int]) -> None:
    """Add people (private channels, groups; any channel member). DMs are fixed at two people."""
    if conversation.kind == "dm":
        raise ApiError(409, "dm_fixed", DM_FIXED)
    if conversation.kind == "thread":
        raise not_found()
    if conversation.archived:
        raise archived_error()
    if not auth.can(access.POST):
        raise ApiError(403, "forbidden", "You don't have permission to do that.")
    if access.member_row(db, conversation.id, auth.user.id) is None:
        raise ApiError(409, "not_member", NOT_MEMBER)
    people_ids = [u for u in _valid_people(db, auth.org_id, user_ids, auth.user.id)]
    current = set(member_ids(db, conversation.id))
    new = [u for u in people_ids if u not in current]
    if not new:
        return
    if conversation.kind == "group":
        cfg = settings.config(db, auth.org_id)
        maximum = int(cfg["group_dm_max_members"])
        if len(current) + len(new) > maximum:
            raise ApiError(409, "group_full", GROUP_TOO_LARGE.format(max=maximum), {"max": maximum})
        key = "-".join(str(u) for u in sorted(current | set(new)))
        other = db.scalar(
            select(ChatConversation.id).where(
                ChatConversation.kind.in_(("dm", "group")), ChatConversation.dm_key == key
            )
        )
        if other is not None:
            raise ApiError(409, "group_exists", GROUP_EXISTS, {"conversation_id": other})
        conversation.dm_key = key
    for user_id in new:
        _add_member(db, conversation, user_id)
    _recount(db, conversation.id)
    announce(db, conversation, "members", also=new)


# --- DMs and groups (6.6) ---------------------------------------------------------------------------------------------


def open_dm(db: Session, auth: Auth, user_ids: list[int]) -> tuple[ChatConversation, bool]:
    """New message (3.4): one person = a DM, more = a group; an existing one with exactly these people is reopened."""
    wanted = list(dict.fromkeys(int(u) for u in user_ids if int(u) != auth.user.id))
    if not wanted:
        raise validation_error({"user_ids": PICK_PEOPLE})
    cfg = settings.config(db, auth.org_id)
    kind = "dm" if len(wanted) == 1 else "group"
    if kind == "dm" and not cfg["allow_dms"]:
        raise ApiError(403, "dms_off", DMS_OFF)
    if kind == "group":
        if not cfg["allow_group_dms"]:
            raise ApiError(403, "group_dms_off", GROUP_DMS_OFF)
        maximum = int(cfg["group_dm_max_members"])
        if len(wanted) + 1 > maximum:
            raise ApiError(400, "group_too_large", GROUP_TOO_LARGE.format(max=maximum), {"max": maximum})
    _valid_people(db, auth.org_id, wanted, auth.user.id)
    everyone = sorted({*wanted, auth.user.id})
    key = "-".join(str(u) for u in everyone)
    found = db.scalar(
        select(ChatConversation).where(ChatConversation.kind.in_(("dm", "group")), ChatConversation.dm_key == key)
    )
    if found is not None:
        return found, False
    conversation = ChatConversation(organization_id=auth.org_id, kind=kind, dm_key=key, created_by=auth.user.id)
    try:
        with db.begin_nested():
            db.add(conversation)
            db.flush()
    except IntegrityError:  # someone opened the same one a moment ago
        again = db.scalar(
            select(ChatConversation).where(ChatConversation.kind.in_(("dm", "group")), ChatConversation.dm_key == key)
        )
        if again is None:
            raise
        return again, False
    for user_id in everyone:
        _add_member(db, conversation, user_id)
    _recount(db, conversation.id)
    announce(db, conversation, "created")
    return conversation, True


# --- Changing a conversation (6.3) and archiving (6.9) ----------------------------------------------------------------


def patch(db: Session, auth: Auth, conversation: ChatConversation, body: dict[str, Any]) -> None:
    changed: dict[str, Any] = {}
    if body.get("name") is not None or body.get("topic") is not None:
        if not access.is_channel_admin(db, auth, conversation):
            raise ApiError(403, "forbidden", "You don't have permission to do that.")
        if body.get("name") is not None:
            slug = _check_name(body["name"])
            if slug != conversation.slug:
                if _slug_taken(db, slug, conversation.id):
                    raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
                changed["name"] = (conversation.name, slug)
                conversation.name = conversation.slug = slug
        if body.get("topic") is not None:
            topic = _check_topic(body["topic"])
            if topic != conversation.topic:
                changed["topic"] = (conversation.topic, topic)
                conversation.topic = topic
    if body.get("archived") is not None:
        if body["archived"] and not conversation.archived:
            archive(db, auth, conversation)
        elif not body["archived"] and conversation.archived:
            unarchive(db, auth, conversation)
    me = body.get("me")
    if isinstance(me, dict) and me:
        row = access.member_row(db, conversation.id, auth.user.id)
        if row is None and conversation.kind == "thread":
            row = _add_member(db, conversation, auth.user.id)
        if row is None:
            raise ApiError(409, "not_member", NOT_MEMBER)
        if "notify_level" in me:
            if me["notify_level"] not in ("all", "mentions", "none"):
                raise validation_error({"me.notify_level": "Pick one of the options."})
            row.notify_level = me["notify_level"]
        if "muted_until" in me:
            row.muted_until = me["muted_until"]
    if changed:
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError:
            raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from None
        announce(db, conversation, "updated")


def archive(db: Session, auth: Auth, conversation: ChatConversation) -> None:
    """Read-only for everyone (Manage Chat or the channel's admin). A default channel stops being one."""
    if conversation.kind != "channel":
        raise not_found()
    if not access.is_channel_admin(db, auth, conversation):
        raise ApiError(403, "forbidden", "You don't have permission to do that.")
    if conversation.archived:
        return
    conversation.archived, conversation.archived_at, conversation.archived_by = True, clock.now(), auth.user.id
    defaults = settings.config(db, auth.org_id)["default_channels"]
    if conversation.id in defaults:
        settings.set_default_channels(db, auth.org_id, auth.user.id, [i for i in defaults if i != conversation.id])
    audit.write(db, organization_id=auth.org_id, action="archive", entity_type="chat_channel",
                entity_id=conversation.id, after={"name": conversation.name})  # fmt: skip
    announce(db, conversation, "archived")


def unarchive(db: Session, auth: Auth, conversation: ChatConversation) -> None:
    if conversation.kind != "channel":
        raise not_found()
    if not auth.can(access.MANAGE):
        raise ApiError(403, "forbidden", "You don't have permission to do that.")
    if not conversation.archived:
        return
    conversation.archived, conversation.archived_at, conversation.archived_by = False, None, None
    audit.write(db, organization_id=auth.org_id, action="unarchive", entity_type="chat_channel",
                entity_id=conversation.id, after={"name": conversation.name})  # fmt: skip
    announce(db, conversation, "unarchived")


def settings_channels(db: Session, organization_id: int) -> list[dict[str, Any]]:
    """The settings page's Channels table (3.8): every channel, archived last."""
    defaults = set(settings.config(db, organization_id)["default_channels"])
    rows = db.scalars(
        select(ChatConversation)
        .where(ChatConversation.kind == "channel")
        .order_by(ChatConversation.archived, ChatConversation.name)
    )
    return [channel_row(c, defaults) for c in rows]


def channel_row(conversation: ChatConversation, defaults: set[int]) -> dict[str, Any]:
    return {
        "id": conversation.id, "name": conversation.name or "", "is_private": conversation.is_private,
        "archived": conversation.archived, "member_count": conversation.member_count,
        "last_message_at": conversation.last_message_at, "default": conversation.id in defaults,
    }  # fmt: skip


def public_channel_ids(db: Session) -> set[int]:
    """Channels that may be default: public and not archived."""
    return {
        int(i)
        for i in db.scalars(
            select(ChatConversation.id).where(
                ChatConversation.kind == "channel",
                ChatConversation.is_private.is_(False),
                ChatConversation.archived.is_(False),
            )
        )
    }


# --- Threads (3.9, 6.10) ----------------------------------------------------------------------------------------------


def thread_of(db: Session, auth: Auth, dashboard_id: int, *, create: bool = False) -> ChatConversation | None:
    """The dashboard's comment thread (404 when the person can't open the dashboard); made on the first comment."""
    board = access.dashboard_for(db, auth, dashboard_id)
    if board is None:
        raise not_found()
    stmt = select(ChatConversation).where(
        ChatConversation.kind == "thread",
        ChatConversation.resource_type == "dashboard",
        ChatConversation.resource_id == board.id,
    )
    found = db.scalar(stmt)
    if found is not None or not create:
        return found
    conversation = ChatConversation(
        organization_id=auth.org_id, kind="thread", resource_type="dashboard", resource_id=board.id,
        created_by=auth.user.id,
    )  # fmt: skip
    try:
        with db.begin_nested():
            db.add(conversation)
            db.flush()
    except IntegrityError:
        again = db.scalar(stmt)
        if again is None:
            raise
        return again
    return conversation


# --- Small queries ----------------------------------------------------------------------------------------------------


def channel_count(db: Session) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(ChatConversation)
            .where(ChatConversation.kind == "channel", ChatConversation.archived.is_(False))
        )
        or 0
    )


def touch(db: Session, conversation_id: int) -> int:
    """The next seq of a conversation (row-locked, so concurrent posts take turns)."""
    now = clock.now()
    seq = db.execute(
        update(ChatConversation)
        .where(ChatConversation.id == conversation_id)
        .values(last_seq=ChatConversation.last_seq + 1, last_message_at=now, updated_at=now)
        .returning(ChatConversation.last_seq)
        .execution_options(synchronize_session=False)
    ).scalar_one()
    conversation = db.get(ChatConversation, conversation_id)
    if conversation is not None:
        db.refresh(conversation, ["last_seq", "last_message_at", "updated_at"])
    return int(seq)
