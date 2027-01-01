"""Team chat (plan 13 part A, sections 5.1 to 5.6): conversations, members, encrypted messages, notifications, the
workspace chat keys and the daily usage counts.

Revision ID: 0016_team_chat
Revises: 0015_plans
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0016_team_chat"
down_revision = "0015_plans"
branch_labels = ("chat",)
depends_on = None


def _org_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["organization_id"],
        ["organizations.id"],
        name=op.f(f"fk_{table}_organization_id_organizations"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "chat_conversations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=True),
        sa.Column("slug", sa.String(length=80), nullable=True),
        sa.Column("topic", sa.String(length=250), nullable=True),
        sa.Column("is_private", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=True),
        sa.Column("resource_id", sa.BigInteger(), nullable=True),
        sa.Column("dm_key", sa.String(length=200), nullable=True),
        sa.Column("archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_by", sa.BigInteger(), nullable=True),
        sa.Column("last_seq", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("kind IN ('channel', 'dm', 'group', 'thread')", name=op.f("ck_chat_conversations_kind")),
        sa.ForeignKeyConstraint(
            ["archived_by"], ["users.id"], name=op.f("fk_chat_conversations_archived_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_chat_conversations_created_by_users"), ondelete="SET NULL"
        ),
        _org_fk("chat_conversations"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_conversations")),
    )
    op.create_index(
        "ix_chat_conversations_org_last_message",
        "chat_conversations",
        ["organization_id", sa.literal_column("last_message_at DESC")],
        unique=False,
    )
    op.create_index(
        "uq_chat_conversations_channel_slug",
        "chat_conversations",
        ["organization_id", "slug"],
        unique=True,
        postgresql_where=sa.text("kind = 'channel'"),
    )
    op.create_index(
        "uq_chat_conversations_dm_key",
        "chat_conversations",
        ["organization_id", "dm_key"],
        unique=True,
        postgresql_where=sa.text("kind IN ('dm', 'group')"),
    )
    op.create_index(
        "uq_chat_conversations_thread",
        "chat_conversations",
        ["organization_id", "resource_type", "resource_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'thread'"),
    )

    op.create_table(
        "chat_keys",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.SmallInteger(), nullable=False),
        sa.Column("wrapped_key", sa.LargeBinary(), nullable=False),
        sa.Column("data_key_version", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        _org_fk("chat_keys"),
        sa.PrimaryKeyConstraint("organization_id", "version", name=op.f("pk_chat_keys")),
    )

    op.create_table(
        "chat_usage_daily",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("messages", sa.Integer(), server_default="0", nullable=False),
        sa.Column("active_authors", sa.Integer(), server_default="0", nullable=False),
        sa.Column("active_readers", sa.Integer(), server_default="0", nullable=False),
        sa.Column("mentions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("all_mentions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("push_sent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("push_failed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("email_sent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("email_failed", sa.Integer(), server_default="0", nullable=False),
        _org_fk("chat_usage_daily"),
        sa.PrimaryKeyConstraint("organization_id", "day", name=op.f("pk_chat_usage_daily")),
    )

    op.create_table(
        "chat_members",
        sa.Column("conversation_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(length=10), server_default="member", nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_read_seq", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("notify_level", sa.String(length=10), server_default="mentions", nullable=False),
        sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("notify_level IN ('all', 'mentions', 'none')", name=op.f("ck_chat_members_notify_level")),
        sa.CheckConstraint("role IN ('member', 'admin')", name=op.f("ck_chat_members_role")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["chat_conversations.id"],
            name=op.f("fk_chat_members_conversation_id_chat_conversations"),
            ondelete="CASCADE",
        ),
        _org_fk("chat_members"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_chat_members_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("conversation_id", "user_id", name=op.f("pk_chat_members")),
    )
    op.create_index(
        "ix_chat_members_organization_id_user_id", "chat_members", ["organization_id", "user_id"], unique=False
    )

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("conversation_id", sa.BigInteger(), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.BigInteger(), nullable=True),
        sa.Column("body_ct", sa.LargeBinary(), nullable=True),
        sa.Column("card_ct", sa.LargeBinary(), nullable=True),
        sa.Column("nonce", sa.LargeBinary(), nullable=True),
        sa.Column("key_version", sa.SmallInteger(), nullable=False),
        sa.Column(
            "mention_user_ids",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'::bigint[]"),
            nullable=False,
        ),
        sa.Column("mentions_all", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("source", sa.String(length=10), server_default="user", nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=True),
        sa.Column("client_id", sa.UUID(), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("source IN ('user', 'alert', 'report', 'system')", name=op.f("ck_chat_messages_source")),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_chat_messages_author_id_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["chat_conversations.id"],
            name=op.f("fk_chat_messages_conversation_id_chat_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["deleted_by"], ["users.id"], name=op.f("fk_chat_messages_deleted_by_users"), ondelete="SET NULL"
        ),
        _org_fk("chat_messages"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
        sa.UniqueConstraint("conversation_id", "seq", name=op.f("uq_chat_messages_conversation_id_seq")),
    )
    op.create_index(
        "ix_chat_messages_organization_id_created_at",
        "chat_messages",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_chat_messages_conversation_client",
        "chat_messages",
        ["conversation_id", "client_id"],
        unique=True,
        postgresql_where=sa.text("client_id IS NOT NULL"),
    )

    op.create_table(
        "chat_notifications",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("conversation_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("actor_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pushed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('mention', 'all', 'dm', 'group', 'thread')", name=op.f("ck_chat_notifications_kind")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_chat_notifications_actor_id_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["chat_conversations.id"],
            name=op.f("fk_chat_notifications_conversation_id_chat_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name=op.f("fk_chat_notifications_message_id_chat_messages"),
            ondelete="CASCADE",
        ),
        _org_fk("chat_notifications"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_chat_notifications_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_notifications")),
    )
    op.create_index("ix_chat_notifications_message_id", "chat_notifications", ["message_id"], unique=False)
    op.create_index(
        "ix_chat_notifications_org_user_created",
        "chat_notifications",
        ["organization_id", "user_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_chat_notifications_unread",
        "chat_notifications",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("read_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_chat_notifications_unread", table_name="chat_notifications", postgresql_where=sa.text("read_at IS NULL")
    )
    op.drop_index("ix_chat_notifications_org_user_created", table_name="chat_notifications")
    op.drop_index("ix_chat_notifications_message_id", table_name="chat_notifications")
    op.drop_table("chat_notifications")
    op.drop_index(
        "uq_chat_messages_conversation_client",
        table_name="chat_messages",
        postgresql_where=sa.text("client_id IS NOT NULL"),
    )
    op.drop_index("ix_chat_messages_organization_id_created_at", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_members_organization_id_user_id", table_name="chat_members")
    op.drop_table("chat_members")
    op.drop_table("chat_usage_daily")
    op.drop_table("chat_keys")
    op.drop_index(
        "uq_chat_conversations_thread", table_name="chat_conversations", postgresql_where=sa.text("kind = 'thread'")
    )
    op.drop_index(
        "uq_chat_conversations_dm_key",
        table_name="chat_conversations",
        postgresql_where=sa.text("kind IN ('dm', 'group')"),
    )
    op.drop_index(
        "uq_chat_conversations_channel_slug",
        table_name="chat_conversations",
        postgresql_where=sa.text("kind = 'channel'"),
    )
    op.drop_index("ix_chat_conversations_org_last_message", table_name="chat_conversations")
    op.drop_table("chat_conversations")
