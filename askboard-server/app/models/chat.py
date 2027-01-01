"""Team chat (plan 13 sections 5.1 to 5.6).

- `chat_conversations`: channels (public or private), direct messages, group messages and dashboard comment threads.
- `chat_members`: who is in a conversation, with their read position and notification choices.
- `chat_messages`: the messages, numbered per conversation by `seq`. Text and chart cards are encrypted at rest with
  the workspace's chat key (`chat_keys`); mentions stay in clear (user ids only) so notifications work.
- `chat_notifications`: the bell's rows (mentions, @all, direct and group messages, thread comments).
- `chat_keys`: the workspace's chat data keys per version, each wrapped by the workspace key ring (phase 07).
- `chat_usage_daily`: counts per workspace and day for the Usage card (no text).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

CONVERSATION_KINDS = ("channel", "dm", "group", "thread")
MEMBER_ROLES = ("member", "admin")
NOTIFY_LEVELS = ("all", "mentions", "none")
MESSAGE_SOURCES = ("user", "alert", "report", "system")
NOTIFICATION_KINDS = ("mention", "all", "dm", "group", "thread")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ChatConversation(OrgScoped, Base):
    """A channel, DM, group message or dashboard thread (5.1)."""

    __tablename__ = "chat_conversations"
    __table_args__ = (
        CheckConstraint(_in("kind", CONVERSATION_KINDS), name="kind"),
        # One channel per slug (archived ones included), one DM or group per member set, one thread per resource.
        Index(
            "uq_chat_conversations_channel_slug",
            "organization_id",
            "slug",
            unique=True,
            postgresql_where=text("kind = 'channel'"),
        ),
        Index(
            "uq_chat_conversations_dm_key",
            "organization_id",
            "dm_key",
            unique=True,
            postgresql_where=text("kind IN ('dm', 'group')"),
        ),
        Index(
            "uq_chat_conversations_thread",
            "organization_id",
            "resource_type",
            "resource_id",
            unique=True,
            postgresql_where=text("kind = 'thread'"),
        ),
        Index("ix_chat_conversations_org_last_message", "organization_id", text("last_message_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str | None] = mapped_column(String(80))
    slug: Mapped[str | None] = mapped_column(String(80))
    topic: Mapped[str | None] = mapped_column(String(250))
    is_private: Mapped[bool] = mapped_column(default=False, server_default=false())
    resource_type: Mapped[str | None] = mapped_column(String(20))  # threads: 'dashboard'
    resource_id: Mapped[int | None] = mapped_column(BigInteger)
    dm_key: Mapped[str | None] = mapped_column(String(200))  # dm and group: sorted member ids joined by "-"
    archived: Mapped[bool] = mapped_column(default=False, server_default=false())
    archived_at: Mapped[datetime | None]
    archived_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    last_seq: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    last_message_at: Mapped[datetime | None]
    member_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # kept by the service
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ChatMember(OrgScoped, Base):
    """A person in a conversation (5.2). `left_at` set: they left (the row keeps nothing else worth keeping, but a
    rejoin reuses it). Thread rows are made when someone reads or comments, to hold their read position."""

    __tablename__ = "chat_members"
    __table_args__ = (
        CheckConstraint(_in("role", MEMBER_ROLES), name="role"),
        CheckConstraint(_in("notify_level", NOTIFY_LEVELS), name="notify_level"),
        Index("ix_chat_members_organization_id_user_id", "organization_id", "user_id"),
    )

    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("chat_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(10), default="member", server_default="member")
    joined_at: Mapped[datetime] = created_at_column()
    last_read_seq: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    notify_level: Mapped[str] = mapped_column(String(10), default="mentions", server_default="mentions")
    muted_until: Mapped[datetime | None]
    left_at: Mapped[datetime | None]


class ChatMessage(OrgScoped, Base):
    """One message (5.3). `body_ct` is the text sealed with AES-256-GCM under `nonce`; `card_ct` is the chart card's
    JSON sealed under a nonce of its own, kept as its first 12 bytes (one nonce must never seal two texts)."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "seq"),
        CheckConstraint(_in("source", MESSAGE_SOURCES), name="source"),
        Index("ix_chat_messages_organization_id_created_at", "organization_id", "created_at"),
        Index(
            "uq_chat_messages_conversation_client",
            "conversation_id",
            "client_id",
            unique=True,
            postgresql_where=text("client_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("chat_conversations.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(BigInteger)
    author_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    body_ct: Mapped[bytes | None] = mapped_column(LargeBinary)
    card_ct: Mapped[bytes | None] = mapped_column(LargeBinary)
    nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger)
    mention_user_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), default=list, server_default=text("'{}'::bigint[]")
    )
    mentions_all: Mapped[bool] = mapped_column(default=False, server_default=false())
    source: Mapped[str] = mapped_column(String(10), default="user", server_default="user")
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    client_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    edited_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]
    deleted_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class ChatNotification(OrgScoped, Base):
    """A row in the bell's list (5.4)."""

    __tablename__ = "chat_notifications"
    __table_args__ = (
        CheckConstraint(_in("kind", NOTIFICATION_KINDS), name="kind"),
        Index("ix_chat_notifications_org_user_created", "organization_id", "user_id", text("created_at DESC")),
        Index("ix_chat_notifications_unread", "user_id", postgresql_where=text("read_at IS NULL")),
        Index("ix_chat_notifications_message_id", "message_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))
    conversation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("chat_conversations.id", ondelete="CASCADE"))
    message_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("chat_messages.id", ondelete="CASCADE"))
    actor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    read_at: Mapped[datetime | None]
    emailed_at: Mapped[datetime | None]
    pushed_at: Mapped[datetime | None]


class ChatKey(OrgScoped, Base):
    """A version of the workspace's chat key (5.5): 32 random bytes sealed with the workspace's data key (phase 07
    key ring); `data_key_version` says which data key sealed it. `retired_at` is set once no message uses it."""

    __tablename__ = "chat_keys"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    data_key_version: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = created_at_column()
    retired_at: Mapped[datetime | None]


class ChatUsageDaily(OrgScoped, Base):
    """Counts per workspace and day (5.6)."""

    __tablename__ = "chat_usage_daily"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    messages: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    active_authors: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    active_readers: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    mentions: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    all_mentions: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    push_sent: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    push_failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    email_sent: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    email_failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
