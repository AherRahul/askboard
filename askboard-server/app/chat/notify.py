"""Notifications, unread counts, emails, personal preferences and usage numbers (plan 13 sections 4.7, 4.8, 6.8 and
6.9; build tasks 6, 7, 9 and 12).

- **Rows** (4.7): one per mention, per @all (people with "Notify me when someone uses @all" on), per DM or group
  message (one row per conversation while unread: it moves to the newest message), and per comment in a dashboard
  thread for the people taking part in it (its earlier authors and the dashboard's owner). A mention wins over the
  other kinds. Nobody is notified about their own message; `notify_level: none` mutes a conversation's rows.
- **Badge** = unread messages in DMs and groups set to "all" (not muted) + unread mention and @all rows elsewhere
  (not muted); `mentions` = every unread mention and @all row.
- **Email** (4.7): a task runs `email_delay_minutes` after a row is made; it sends when the row is still unread, the
  person isn't online, their effective preference is on, the plan has `chat.email`, and no email went out for that
  conversation to them in the last hour. It lists the unread rows (sender, time, snippet; the snippet is left out when
  "Show message text in push" is off) with "Open in Askboard". "immediate" and "delayed" both wait.
- **Usage** (4.8): counters per workspace day (the workspace's time zone) upserted as things happen; distinct
  authors and readers through Redis sets `chat:au:{org}:{day}` and `chat:ar:{org}:{day}` (2 days).
- **Push**: our build has no phone app (section 9): the switches are stored and shown, nothing is sent.
"""

from __future__ import annotations

import html
import logging
import re
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, not_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import Auth
from app.chat import access, events, jobs, keys, settings
from app.core import clock
from app.core.envelope import validation_error
from app.core.redis import get_redis
from app.models import (
    Alert,
    ChatConversation,
    ChatMember,
    ChatMessage,
    ChatNotification,
    ChatUsageDaily,
    Dashboard,
    Organization,
    User,
    UserProfile,
)

log = logging.getLogger("dataviz.chat")

SNIPPET_MAX = 140
PAGE_MAX = 50
EMAIL_HOUR_S = 3600
EMAIL_ROWS_MAX = 10
SET_TTL_S = 2 * 24 * 3600
PREF_EMAIL = "chat_email_mentions"
PREF_PUSH = "chat_push_enabled"
PREF_ALL = "chat_receive_all_mentions"
EMAIL_PREFS = ("default", "delayed", "off")
TOKEN = re.compile(r"<@(\d+)>|<!all>")
USAGE_KEYS = (
    "messages", "active_authors", "active_readers", "mentions", "all_mentions", "push_sent", "push_failed",
    "email_sent", "email_failed",
)  # fmt: skip


# --- Words ------------------------------------------------------------------------------------------------------------


def readable(db: Session, organization_id: int, text: str) -> str:
    """Mention tokens as "@Name" and "@all"."""
    ids = [int(m.group(1)) for m in TOKEN.finditer(text) if m.group(1)]
    names = access.people(db, organization_id, ids)

    def swap(match: re.Match[str]) -> str:
        if match.group(1) is None:
            return "@all"
        person = names.get(int(match.group(1)))
        return f"@{person.name}" if person is not None else "@someone"

    return TOKEN.sub(swap, text)


def snippet(db: Session, organization_id: int, text: str | None, card: dict[str, Any] | None) -> str:
    """The text with readable mentions on one line, cut to 140 characters; a card-only message names the chart."""
    plain = " ".join(readable(db, organization_id, text or "").split())
    if not plain and card is not None:
        plain = f"Shared a chart: {card.get('title') or 'Chart'}"
    if len(plain) > SNIPPET_MAX:
        plain = plain[: SNIPPET_MAX - 3].rstrip() + "..."
    return plain


# The Markdown subset of plan 13 4.3 (bold, italic, inline code, code blocks, links, line breaks), drawn as email HTML.
MD_CODE = re.compile(r"```(.+?)```|`([^`\n]+)`", re.DOTALL)
MD_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)|(https?://[^\s<>()]+)")
MD_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
MD_ITALIC = re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])|(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])")
CODE_STYLE = "font-family:Menlo,Consolas,monospace;background:#f3f4f6;border-radius:4px;padding:1px 4px"
BLOCK_STYLE = CODE_STYLE + ";padding:8px;white-space:pre-wrap"


def markdown_html(text: str) -> str:
    """Chat text as safe email HTML (plan 13 7.1 A item 5): every piece is escaped first, then the subset is drawn;
    only http(s) links become links (rel="noopener noreferrer"), anything else (javascript:, data:) stays text."""
    out: list[str] = []
    last = 0
    for match in MD_CODE.finditer(text):
        out.append(_md_links(text[last : match.start()]))
        if match.group(1) is not None:
            out.append(f'<pre style="{BLOCK_STYLE}">{html.escape(match.group(1))}</pre>')
        else:
            out.append(f'<code style="{CODE_STYLE}">{html.escape(match.group(2))}</code>')
        last = match.end()
    out.append(_md_links(text[last:]))
    return "".join(out)


def _md_links(part: str) -> str:
    pieces: list[str] = []
    last = 0
    for match in MD_LINK.finditer(part):
        pieces.append(_md_emphasis(part[last : match.start()]))
        label, url = (match.group(1), match.group(2)) if match.group(3) is None else (match.group(3), match.group(3))
        if url.lower().startswith(("http://", "https://")):
            shown = _md_emphasis(label) if match.group(3) is None else html.escape(label)
            pieces.append(f'<a href="{html.escape(url)}" rel="noopener noreferrer">{shown}</a>')
        else:
            pieces.append(_md_emphasis(match.group(0)))
        last = match.end()
    pieces.append(_md_emphasis(part[last:]))
    return "".join(pieces)


def _md_emphasis(raw: str) -> str:
    escaped = MD_BOLD.sub(r"<strong>\1</strong>", html.escape(raw))
    escaped = MD_ITALIC.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", escaped)
    return escaped.replace("\n", "<br>")


def titles(db: Session, user_id: int, conversations: Iterable[ChatConversation]) -> dict[int, str]:
    """What one person sees as each conversation's name: "#name", the other people, or the dashboard's name."""
    rows = list(conversations)
    out: dict[int, str] = {}
    boards_wanted = {c.resource_id for c in rows if c.kind == "thread" and c.resource_id is not None}
    boards = (
        {d.id: d.name for d in db.scalars(select(Dashboard).where(Dashboard.id.in_(boards_wanted)))}
        if boards_wanted
        else {}
    )
    groups = [c.id for c in rows if c.kind in ("dm", "group")]
    members: dict[int, list[int]] = {i: [] for i in groups}
    if groups:
        for conversation_id, uid in db.execute(
            select(ChatMember.conversation_id, ChatMember.user_id)
            .where(ChatMember.conversation_id.in_(groups), ChatMember.left_at.is_(None))
            .order_by(ChatMember.joined_at, ChatMember.user_id)
        ):
            members[conversation_id].append(int(uid))
    org = rows[0].organization_id if rows else 0
    names = access.people(db, org, {u for ids in members.values() for u in ids})
    for c in rows:
        if c.kind == "channel":
            out[c.id] = f"#{c.name}"
        elif c.kind == "thread":
            out[c.id] = boards.get(c.resource_id or 0, "Board")
        else:
            others = [names[u].name for u in members.get(c.id, []) if u != user_id and u in names]
            out[c.id] = ", ".join(others) or "Just you"
    return out


# --- Preferences (6.9) ------------------------------------------------------------------------------------------------


def _profile(db: Session, organization_id: int, user_id: int) -> UserProfile | None:
    return db.scalar(
        select(UserProfile)
        .where(UserProfile.organization_id == organization_id, UserProfile.user_id == user_id)
        .execution_options(skip_org_scope=True)
    )


def _prefs_of(raw: dict[str, Any] | None, cfg: settings.ChatConfig) -> dict[str, Any]:
    raw = raw or {}
    email = raw.get(PREF_EMAIL)
    push = raw.get(PREF_PUSH)
    receive_all = raw.get(PREF_ALL)
    return {
        "email_mentions": email if email in EMAIL_PREFS else "default",
        "push_enabled": push if isinstance(push, bool) else bool(cfg["push_default"]),
        "receive_all_mentions": receive_all if isinstance(receive_all, bool) else True,
    }


def preferences(db: Session, organization_id: int, user_id: int) -> dict[str, Any]:
    profile = _profile(db, organization_id, user_id)
    return _prefs_of(profile.preferences if profile is not None else None, settings.config(db, organization_id))


def email_effective(choice: str, cfg: settings.ChatConfig) -> str:
    """4.7: off -> off; delayed -> after the workspace delay; default -> the workspace choice; off without the
    plan."""
    if choice == "off" or not cfg.plan["email"]:
        return "off"
    if choice == "delayed":
        return "delayed"
    return "immediate" if cfg["email_default"] == "immediate" else "off"


def preferences_out(db: Session, organization_id: int, user_id: int) -> dict[str, Any]:
    cfg = settings.config(db, organization_id)
    mine = preferences(db, organization_id, user_id)
    return {
        **mine,
        "email_effective": email_effective(mine["email_mentions"], cfg),
        "workspace_defaults": {
            "email": cfg["email_default"],
            "push": bool(cfg["push_default"]),
            "email_delay_minutes": int(cfg["email_delay_minutes"]),
        },
        "plan": {"email": bool(cfg.plan["email"]), "push": bool(cfg.plan["push"])},
    }


def save_preferences(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> None:
    changes: dict[str, Any] = {}
    if body.get("email_mentions") is not None:
        if body["email_mentions"] not in EMAIL_PREFS:
            raise validation_error({"email_mentions": "Pick one of the options."})
        changes[PREF_EMAIL] = body["email_mentions"]
    if body.get("push_enabled") is not None:
        changes[PREF_PUSH] = bool(body["push_enabled"])
    if body.get("receive_all_mentions") is not None:
        changes[PREF_ALL] = bool(body["receive_all_mentions"])
    if not changes:
        return
    profile = _profile(db, organization_id, user_id)
    if profile is None:
        profile = UserProfile(organization_id=organization_id, user_id=user_id, preferences={})
        db.add(profile)
    profile.preferences = {**(profile.preferences or {}), **changes}
    flag_modified(profile, "preferences")
    db.flush()


def _receive_all(db: Session, organization_id: int, user_ids: set[int]) -> set[int]:
    """Of these people, who wants @all notifications (the default is yes)."""
    if not user_ids:
        return set()
    off = {
        int(uid)
        for uid, prefs in db.execute(
            select(UserProfile.user_id, UserProfile.preferences)
            .where(UserProfile.organization_id == organization_id, UserProfile.user_id.in_(user_ids))
            .execution_options(skip_org_scope=True)
        )
        if isinstance(prefs, dict) and prefs.get(PREF_ALL) is False
    }
    return user_ids - off


# --- Usage (4.8) ------------------------------------------------------------------------------------------------------


def today(db: Session, organization_id: int) -> date:
    from app.schedules.service import workspace_timezone

    return clock.now().astimezone(ZoneInfo(workspace_timezone(db, organization_id))).date()


def bump(db: Session, organization_id: int, **counts: int) -> None:
    """Add to today's counters (one upsert)."""
    counts = {k: v for k, v in counts.items() if v}
    if not counts:
        return
    unknown = set(counts) - set(USAGE_KEYS)
    assert not unknown, unknown
    stmt = insert(ChatUsageDaily).values(organization_id=organization_id, day=today(db, organization_id), **counts)
    stmt = stmt.on_conflict_do_update(
        index_elements=[ChatUsageDaily.organization_id, ChatUsageDaily.day],
        set_={k: getattr(ChatUsageDaily, k) + stmt.excluded[k] for k in counts},
    )
    db.execute(stmt)


def seen_active(db: Session, organization_id: int, user_id: int, kind: str) -> None:
    """Count a person once a day as an author ("au") or a reader ("ar")."""
    key = f"chat:{kind}:{organization_id}:{today(db, organization_id).isoformat()}"
    try:
        r = get_redis()
        added = int(r.sadd(key, str(user_id)))
        r.expire(key, SET_TTL_S)
    except Exception:  # usage numbers are best effort
        log.exception("chat.usage_set_failed")
        return
    if added:
        bump(db, organization_id, **{"active_authors" if kind == "au" else "active_readers": 1})


def usage_out(db: Session, organization_id: int, days: int = 30) -> dict[str, Any]:
    """The settings page's Usage card: the last 30 days, oldest first."""
    last = today(db, organization_id)
    first = last - timedelta(days=days - 1)
    rows = {
        r.day: r
        for r in db.scalars(
            select(ChatUsageDaily).where(ChatUsageDaily.organization_id == organization_id, ChatUsageDaily.day >= first)
        )
    }
    totals = {k: sum(int(getattr(r, k) or 0) for r in rows.values()) for k in USAGE_KEYS}
    series = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        row = rows.get(day)
        series.append(
            {"day": day, **{k: int(getattr(row, k) or 0) if row else 0 for k in USAGE_KEYS[:5]}}
        )  # fmt: skip
    active_people = 0
    try:
        r = get_redis()
        keys_today = [f"chat:au:{organization_id}:{last.isoformat()}", f"chat:ar:{organization_id}:{last.isoformat()}"]
        active_people = int(r.sunionstore(f"chat:people:{organization_id}", keys_today) or 0)
        r.delete(f"chat:people:{organization_id}")
    except Exception:
        log.exception("chat.usage_people_failed")
    channels = int(
        db.scalar(
            select(func.count())
            .select_from(ChatConversation)
            .where(ChatConversation.organization_id == organization_id, ChatConversation.kind == "channel")
        )
        or 0
    )
    return {"days": days, "totals": totals, "active_people": active_people, "channels": channels, "series": series}


# --- Counts (4.7) -----------------------------------------------------------------------------------------------------


def counts(db: Session, user_ids: Iterable[int]) -> dict[int, tuple[int, int]]:
    """(badge, mentions) per person."""
    ids = sorted({int(u) for u in user_ids})
    out = {u: (0, 0) for u in ids}
    if not ids:
        return out
    now = clock.now()
    not_muted = or_(ChatMember.muted_until.is_(None), ChatMember.muted_until <= now)
    dm_unread = dict(
        db.execute(
            select(ChatMember.user_id, func.count(ChatMessage.id))
            .join(ChatConversation, ChatConversation.id == ChatMember.conversation_id)
            .join(
                ChatMessage,
                and_(
                    ChatMessage.conversation_id == ChatMember.conversation_id,
                    ChatMessage.seq > ChatMember.last_read_seq,
                ),
            )
            .where(
                ChatMember.user_id.in_(ids),
                ChatMember.left_at.is_(None),
                ChatConversation.kind.in_(("dm", "group")),
                ChatMember.notify_level == "all",
                not_muted,
                ChatMessage.deleted_at.is_(None),
                or_(ChatMessage.author_id.is_(None), ChatMessage.author_id != ChatMember.user_id),
            )
            .group_by(ChatMember.user_id)
        ).all()
    )
    member = and_(
        ChatMember.conversation_id == ChatNotification.conversation_id,
        ChatMember.user_id == ChatNotification.user_id,
    )
    unread_mention = and_(
        ChatNotification.user_id.in_(ids),
        ChatNotification.read_at.is_(None),
        ChatNotification.kind.in_(("mention", "all")),
    )
    badge_mentions = dict(
        db.execute(
            select(ChatNotification.user_id, func.count())
            .join(ChatConversation, ChatConversation.id == ChatNotification.conversation_id)
            .outerjoin(ChatMember, member)
            .where(
                unread_mention,
                or_(ChatMember.user_id.is_(None), not_muted),
                not_(
                    and_(
                        ChatConversation.kind.in_(("dm", "group")),
                        func.coalesce(ChatMember.notify_level, "mentions") == "all",
                    )
                ),
            )
            .group_by(ChatNotification.user_id)
        ).all()
    )
    mentions = dict(
        db.execute(
            select(ChatNotification.user_id, func.count()).where(unread_mention).group_by(ChatNotification.user_id)
        ).all()
    )
    for u in ids:
        out[u] = (int(dm_unread.get(u, 0)) + int(badge_mentions.get(u, 0)), int(mentions.get(u, 0)))
    return out


def announce_counts(db: Session, organization_id: int, user_ids: Iterable[int], conversation_id: int | None) -> None:
    """`unread.changed` to each person, after the commit."""
    for uid, (badge, mentions) in counts(db, user_ids).items():
        events.queue(
            db, organization_id, "unread.changed",
            {"conversation_id": conversation_id, "badge": badge, "mentions": mentions}, events.to_users(uid),
        )  # fmt: skip


def unread_summary(db: Session, auth: Auth) -> dict[str, Any]:
    """6.8: every joined channel, DM and group with its counts, the badge and the mentions total."""
    from app.chat import service

    rows = db.execute(
        select(ChatConversation, ChatMember)
        .join(ChatMember, ChatMember.conversation_id == ChatConversation.id)
        .where(
            ChatMember.user_id == auth.user.id,
            ChatMember.left_at.is_(None),
            ChatConversation.kind != "thread",
        )
        .order_by(ChatConversation.id)
    ).all()
    ids = [c.id for c, _ in rows]
    unread = service.unread_counts(db, auth.user.id, ids)
    mention = service.mention_counts(db, auth.user.id)
    badge, mentions = counts(db, [auth.user.id])[auth.user.id]
    return {
        "conversations": [
            {
                "id": c.id, "last_seq": c.last_seq, "last_read_seq": m.last_read_seq, "unread": unread.get(c.id, 0),
                "mentions": mention.get(c.id, 0), "kind": c.kind, "notify_level": m.notify_level,
                "muted": access.muted(m),
            }
            for c, m in rows
        ],
        "badge": badge,
        "mentions": mentions,
    }  # fmt: skip


# --- Making rows ------------------------------------------------------------------------------------------------------


def _can_see(db: Session, organization_id: int, user_id: int, conversation: ChatConversation) -> bool:
    person = access.auth_for(db, organization_id, user_id)
    return person is not None and access.can_see(db, person, conversation)


def _thread_people(db: Session, conversation: ChatConversation, message_id: int) -> set[int]:
    """The people taking part in a dashboard thread: its earlier authors and the dashboard's owner."""
    found = {
        int(u or 0)
        for u in db.scalars(
            select(ChatMessage.author_id)
            .where(
                ChatMessage.conversation_id == conversation.id,
                ChatMessage.id != message_id,
                ChatMessage.author_id.is_not(None),
            )
            .distinct()
        )
    }
    board = db.get(Dashboard, conversation.resource_id) if conversation.resource_id else None
    if board is not None and board.created_by is not None:
        found.add(int(board.created_by))
    return found


def on_message(
    db: Session,
    conversation: ChatConversation,
    message: ChatMessage,
    *,
    mention_ids: Iterable[int],
    mentions_all: bool,
    edit: bool = False,
) -> list[ChatNotification]:
    """Make (or move) the notification rows a new message (or an edit's new mentions) calls for."""
    org = conversation.organization_id
    author = message.author_id
    members = {
        r.user_id: r
        for r in db.scalars(
            select(ChatMember).where(ChatMember.conversation_id == conversation.id, ChatMember.left_at.is_(None))
        )
    }
    wanted: dict[int, str] = {}
    for uid in mention_ids:
        if uid != author and uid not in wanted and _can_see(db, org, uid, conversation):
            wanted[uid] = "mention"
    if not edit:
        if mentions_all and conversation.kind == "channel" and not conversation.is_private:
            others = access.readers(db, org) - set(wanted) - {author or 0}
            for uid in _receive_all(db, org, others):
                wanted[uid] = "all"
        if conversation.kind in ("dm", "group"):
            for uid, member in members.items():
                if uid != author and uid not in wanted and member.notify_level == "all":
                    wanted[uid] = conversation.kind
        if conversation.kind == "thread":
            for uid in _thread_people(db, conversation, message.id):
                if uid != author and uid not in wanted and _can_see(db, org, uid, conversation):
                    wanted[uid] = "thread"
    for uid in list(wanted):
        quiet = members.get(uid)
        if quiet is not None and quiet.notify_level == "none":
            del wanted[uid]
    if not wanted:
        return []

    now = clock.now()
    made: list[ChatNotification] = []
    collapsing = [u for u, k in wanted.items() if k in ("dm", "group", "thread")]
    existing: dict[int, ChatNotification] = {}
    if collapsing:
        for row in db.scalars(
            select(ChatNotification).where(
                ChatNotification.conversation_id == conversation.id,
                ChatNotification.user_id.in_(collapsing),
                ChatNotification.read_at.is_(None),
                ChatNotification.kind.in_(("dm", "group", "thread")),
            )
        ):
            existing.setdefault(row.user_id, row)
    for uid, kind in wanted.items():
        found = existing.get(uid) if kind in ("dm", "group", "thread") else None
        if found is not None:
            found.message_id, found.actor_id, found.created_at, found.emailed_at = message.id, author, now, None
            made.append(found)
            continue
        row = ChatNotification(
            organization_id=org, user_id=uid, kind=kind, conversation_id=conversation.id, message_id=message.id,
            actor_id=author, created_at=now,
        )  # fmt: skip
        db.add(row)
        made.append(row)
    db.flush()

    mention_count = sum(1 for k in wanted.values() if k == "mention")
    bump(db, org, mentions=mention_count)
    text = keys.open_body(db, message)
    card = keys.open_card(db, message)
    names = titles(db, 0, [conversation]) if conversation.kind != "dm" and conversation.kind != "group" else None
    cfg = settings.config(db, org)
    for row in made:
        title = names[conversation.id] if names else titles(db, row.user_id, [conversation])[conversation.id]
        payload = _row_out(db, row, conversation, message, title, text, card)
        events.queue(db, org, "notification.created", _json(payload), events.to_users(row.user_id))
        if cfg.plan["email"]:
            events.on_commit(db, _email_later(org, row.id, int(cfg["email_delay_minutes"]) * 60))
    announce_counts(db, org, [r.user_id for r in made], conversation.id)
    return made


def _email_later(organization_id: int, notification_id: int, delay_s: int) -> Callable[[], None]:
    """The email task for one row, `email_delay_minutes` from now (sent once the session commits)."""

    def send() -> None:
        jobs.dispatch("dataviz.chat.email", [organization_id, notification_id], countdown=delay_s)

    return send


def _json(payload: dict[str, Any]) -> dict[str, Any]:
    from app.chat.schemas import ChatNotificationOut

    return ChatNotificationOut.model_validate(payload).model_dump(mode="json")


def _source_name(db: Session, message: ChatMessage) -> str | None:
    if message.source in ("alert", "report") and message.source_id is not None:
        found = db.get(Alert, message.source_id)
        return found.name if found is not None else None
    return None


def _row_out(
    db: Session,
    row: ChatNotification,
    conversation: ChatConversation,
    message: ChatMessage,
    title: str,
    text: str | None,
    card: dict[str, Any] | None,
) -> dict[str, Any]:
    org = conversation.organization_id
    actor = access.people(db, org, [row.actor_id]).get(row.actor_id or 0)
    slug = None
    if conversation.kind == "thread" and conversation.resource_id is not None:
        board = db.get(Dashboard, conversation.resource_id)
        slug = board.slug if board is not None else None
    return {
        "id": row.id,
        "kind": row.kind,
        "conversation_id": conversation.id,
        "conversation_title": title,
        "message_seq": message.seq,
        "actor": actor.author() if actor is not None else None,
        "snippet": "This message was deleted." if message.deleted_at else snippet(db, org, text, card),
        "created_at": row.created_at,
        "read": row.read_at is not None,
        "conversation_kind": conversation.kind,
        "resource_type": conversation.resource_type,
        "resource_id": conversation.resource_id,
        "resource_slug": slug,
        "message_id": message.id,
        "source": message.source,
        "source_name": _source_name(db, message),
    }


# --- Reading rows (6.8) -----------------------------------------------------------------------------------------------


def _visible(db: Session, auth: Auth, ids: Iterable[int]) -> dict[int, ChatConversation]:
    wanted = set(ids)
    if not wanted:
        return {}
    rows = db.scalars(select(ChatConversation).where(ChatConversation.id.in_(wanted)))
    return {c.id: c for c in rows if access.can_see(db, auth, c)}


def unread_total(db: Session, auth: Auth) -> int:
    per = dict(
        db.execute(
            select(ChatNotification.conversation_id, func.count())
            .where(ChatNotification.user_id == auth.user.id, ChatNotification.read_at.is_(None))
            .group_by(ChatNotification.conversation_id)
        ).all()
    )
    seen = _visible(db, auth, per)
    return sum(int(n) for c, n in per.items() if c in seen)


def list_rows(db: Session, auth: Auth, before: int | None, limit: int) -> tuple[list[dict[str, Any]], int | None]:
    """Newest first, `before` an id; rows of conversations the person can no longer open are left out."""
    limit = max(1, min(limit, PAGE_MAX))
    out: list[dict[str, Any]] = []
    cursor = before
    more = False
    while len(out) < limit:
        stmt = select(ChatNotification).where(ChatNotification.user_id == auth.user.id)
        if cursor is not None:
            stmt = stmt.where(ChatNotification.id < cursor)
        batch = list(db.scalars(stmt.order_by(ChatNotification.id.desc()).limit(limit + 1)))
        if not batch:
            more = False
            break
        seen = _visible(db, auth, {r.conversation_id for r in batch})
        names = titles(db, auth.user.id, seen.values())
        messages = {
            m.id: m for m in db.scalars(select(ChatMessage).where(ChatMessage.id.in_([r.message_id for r in batch])))
        }
        for row in batch:
            cursor = row.id
            conversation = seen.get(row.conversation_id)
            message = messages.get(row.message_id)
            if conversation is None or message is None:
                continue
            if len(out) == limit:
                more = True
                break
            out.append(
                _row_out(db, row, conversation, message, names[conversation.id], keys.open_body(db, message),
                         keys.open_card(db, message))
            )  # fmt: skip
        if more or len(batch) <= limit:
            break
    return out, (out[-1]["id"] if more and out else None)


def mark_rows_read(db: Session, auth: Auth, ids: list[int] | None, everything: bool) -> int:
    """`POST /chat/notifications/read`; returns the unread count after."""
    stmt = update(ChatNotification).where(ChatNotification.user_id == auth.user.id, ChatNotification.read_at.is_(None))
    if not everything:
        if not ids:
            return unread_total(db, auth)
        stmt = stmt.where(ChatNotification.id.in_(ids))
    db.execute(stmt.values(read_at=clock.now()).execution_options(synchronize_session=False))
    db.expire_all()
    announce_counts(db, auth.org_id, [auth.user.id], None)
    return unread_total(db, auth)


def read_up_to(db: Session, user_id: int, conversation_id: int, seq: int) -> int:
    """Mark the person's rows for messages up to `seq` read (their read position moved)."""
    done = db.execute(
        update(ChatNotification)
        .where(
            ChatNotification.user_id == user_id,
            ChatNotification.conversation_id == conversation_id,
            ChatNotification.read_at.is_(None),
            ChatNotification.message_id.in_(
                select(ChatMessage.id).where(ChatMessage.conversation_id == conversation_id, ChatMessage.seq <= seq)
            ),
        )
        .values(read_at=clock.now())
        .execution_options(synchronize_session=False)
    )
    return int(getattr(done, "rowcount", 0) or 0)


# --- Email (4.7) ------------------------------------------------------------------------------------------------------


def _hour_key(organization_id: int, user_id: int, conversation_id: int) -> str:
    return f"chat:email:{organization_id}:{user_id}:{conversation_id}"


def send_email(organization_id: int, notification_id: int) -> str:
    """The delayed email for one notification row (its own session). Returns what happened (tests, logs)."""
    from app.db import new_session

    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        outcome = _send_email(db, organization_id, notification_id)
        db.commit()
        return outcome
    except Exception:
        db.rollback()
        log.exception("chat.email_failed", extra={"notification_id": notification_id})
        try:
            bump(db, organization_id, email_failed=1)
            db.commit()
        except Exception:
            db.rollback()
        return "failed"
    finally:
        db.close()


def _send_email(db: Session, organization_id: int, notification_id: int) -> str:
    from app.integrations import senders

    row = db.get(ChatNotification, notification_id)
    if row is None or row.organization_id != organization_id:
        return "gone"
    if row.read_at is not None:
        return "read"
    if row.emailed_at is not None:
        return "emailed"
    if not access.feature_on(db, organization_id):
        return "chat_off"
    cfg = settings.config(db, organization_id)
    if not cfg.plan["email"]:
        return "plan"
    person = access.auth_for(db, organization_id, row.user_id)
    conversation = db.get(ChatConversation, row.conversation_id)
    if person is None or conversation is None or not access.can_see(db, person, conversation):
        return "no_access"
    member = access.member_row(db, conversation.id, row.user_id)
    if access.muted(member) or (member is not None and member.notify_level == "none"):
        return "muted"
    if email_effective(preferences(db, organization_id, row.user_id)["email_mentions"], cfg) == "off":
        return "off"
    if events.is_online(organization_id, row.user_id):
        return "online"
    if not get_redis().set(_hour_key(organization_id, row.user_id, conversation.id), "1", nx=True, ex=EMAIL_HOUR_S):
        return "hourly"

    rows = list(
        db.scalars(
            select(ChatNotification)
            .where(
                ChatNotification.user_id == row.user_id,
                ChatNotification.conversation_id == conversation.id,
                ChatNotification.read_at.is_(None),
                ChatNotification.emailed_at.is_(None),
            )
            .order_by(ChatNotification.created_at)
            .limit(EMAIL_ROWS_MAX)
        )
    )
    user = db.get(User, row.user_id)
    assert user is not None
    title = titles(db, row.user_id, [conversation])[conversation.id]
    lines = _email_lines(db, organization_id, rows, bool(cfg["push_show_text"]))
    subject, text, page = _email(db, organization_id, conversation, title, lines)
    result = senders.send_email(db, organization_id, recipients=[user.email], subject=subject, text=text, html=page)
    if not result.ok:
        get_redis().delete(_hour_key(organization_id, row.user_id, conversation.id))
        bump(db, organization_id, email_failed=1)
        log.warning("chat.email_not_sent", extra={"notification_id": notification_id, "error": result.error})
        return "failed"
    now = clock.now()
    for r in rows:
        r.emailed_at = now
    bump(db, organization_id, email_sent=1)
    return "sent"


def _email_lines(
    db: Session, organization_id: int, rows: list[ChatNotification], show_text: bool
) -> list[dict[str, str]]:
    from app.schedules.service import workspace_timezone

    zone = ZoneInfo(workspace_timezone(db, organization_id))
    messages = {
        m.id: m for m in db.scalars(select(ChatMessage).where(ChatMessage.id.in_([r.message_id for r in rows])))
    }
    names = access.people(db, organization_id, [r.actor_id for r in rows])
    out = []
    for r in rows:
        message = messages.get(r.message_id)
        if message is None or message.deleted_at is not None:
            continue
        actor = names.get(r.actor_id or 0)
        what = {"mention": "mentioned you", "all": "notified everyone", "thread": "commented"}.get(r.kind, "wrote")
        line = {
            "who": actor.name if actor is not None else "Someone",
            "what": what,
            "when": message.created_at.astimezone(zone).strftime("%d %b %Y, %H:%M"),
            "text": snippet(db, organization_id, keys.open_body(db, message), keys.open_card(db, message))
            if show_text
            else "",
            "seq": str(message.seq),
        }
        out.append(line)
    return out


def _link(db: Session, organization_id: int, conversation: ChatConversation, seq: str | None) -> str:
    from app.alerts.messages import link_for

    if conversation.kind == "thread" and conversation.resource_id is not None:
        board = db.get(Dashboard, conversation.resource_id)
        return link_for(db, organization_id, f"/app/dashboards/{board.slug if board else conversation.resource_id}")
    suffix = f"?m={seq}" if seq else ""
    return link_for(db, organization_id, f"/app/chat/{conversation.id}{suffix}")


def _email(
    db: Session, organization_id: int, conversation: ChatConversation, title: str, lines: list[dict[str, str]]
) -> tuple[str, str, str]:
    organization = db.get(Organization, organization_id)
    workspace = organization.name if organization is not None else "your workspace"
    where = title if conversation.kind in ("channel", "thread") else f"your conversation with {title}"
    if len(lines) == 1:
        subject = f"{lines[0]['who']} {lines[0]['what']} in {where}"
    else:
        subject = f"{len(lines) or 1} unread messages in {where}"
    link = _link(db, organization_id, conversation, lines[-1]["seq"] if lines else None)
    text_parts = [f"You have unread messages in {where} ({workspace}).", ""]
    for line in lines:
        text_parts.append(f"{line['who']} {line['what']} - {line['when']}")
        if line["text"]:
            text_parts.append(f"  {line['text']}")
    text_parts += ["", f"Open in Askboard: {link}"]
    items = "".join(
        '<li style="margin:0 0 12px"><strong>{}</strong> {} <span style="color:#6b7280">{}</span>{}</li>'.format(
            html.escape(line["who"]),
            html.escape(line["what"]),
            html.escape(line["when"]),
            f"<br><span>{markdown_html(line['text'])}</span>" if line["text"] else "",
        )
        for line in lines
    )
    page = (
        '<div style="font-family:Arial,sans-serif;font-size:14px;color:#111827">'
        f"<p>You have unread messages in {html.escape(where)} ({html.escape(workspace)}).</p>"
        f'<ul style="padding-left:18px">{items}</ul>'
        f'<p><a href="{html.escape(link)}" style="display:inline-block;padding:8px 14px;background:#2563eb;'
        'color:#ffffff;border-radius:6px;text-decoration:none">Open in Askboard</a></p></div>'
    )
    return subject, "\n".join(text_parts), page
