"""Sessions, verification codes, one-time tokens, workspace preferences and settings, announcements,
platform status (plan 7.1 step 7).

Revision ID: 0002_auth_workspace
Revises: 0001_identity
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002_auth_workspace"
down_revision = "0001_identity"
branch_labels = None
depends_on = None


def _ts(name: str, nullable: bool = False, default_now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default_now else None,
        nullable=nullable,
    )


def _org_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["organization_id"],
        ["organizations.id"],
        name=op.f(f"fk_{table}_organization_id_organizations"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("id", sa.String(length=43), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=True),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("refresh_token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("previous_refresh_token_hash", sa.LargeBinary(), nullable=True),
        _ts("rotated_at", nullable=True),
        sa.Column("remember", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("device_id", sa.String(length=43), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        _ts("created_at", default_now=True),
        _ts("last_seen_at", default_now=True),
        _ts("idle_expires_at"),
        _ts("absolute_expires_at"),
        _ts("revoked_at", nullable=True),
        sa.Column("revoke_reason", sa.String(length=40), nullable=True),
        _org_fk("sessions"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_sessions_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("refresh_token_hash", name=op.f("uq_sessions_refresh_token_hash")),
    )
    op.create_index("ix_sessions_family_id", "sessions", ["family_id"], unique=False)
    op.create_index(
        "ix_sessions_previous_refresh_token_hash", "sessions", ["previous_refresh_token_hash"], unique=False
    )
    op.create_index(
        "ix_sessions_user_id_active",
        "sessions",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "verification_codes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=True),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("destination", sa.String(length=255), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("verification_token_hash", sa.LargeBinary(), nullable=True),
        sa.Column("attempts", sa.SmallInteger(), server_default="0", nullable=False),
        _ts("expires_at"),
        _ts("resend_available_at"),
        _ts("consumed_at", nullable=True),
        _ts("superseded_at", nullable=True),
        _ts("created_at", default_now=True),
        _org_fk("verification_codes"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_verification_codes_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verification_codes")),
    )
    op.create_index(
        "ix_verification_codes_open",
        "verification_codes",
        ["user_id", "purpose", "channel"],
        unique=False,
        postgresql_where=sa.text("consumed_at IS NULL AND superseded_at IS NULL"),
    )
    op.create_index(
        "ix_verification_codes_verification_token_hash", "verification_codes", ["verification_token_hash"], unique=False
    )

    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=True),
        sa.Column("family_id", sa.UUID(), nullable=True),
        sa.Column("next_path", sa.String(length=500), nullable=True),
        sa.Column("remember", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        _ts("expires_at"),
        _ts("used_at", nullable=True),
        sa.Column("created_ip", postgresql.INET(), nullable=True),
        _ts("created_at", default_now=True),
        _org_fk("auth_tokens"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_auth_tokens_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_tokens_token_hash")),
    )
    op.create_index("ix_auth_tokens_expires_at", "auth_tokens", ["expires_at"], unique=False)

    op.create_table(
        "workspace_preferences",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("week_start", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("fiscal_start", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="USD", nullable=False),
        sa.Column("locale", sa.String(length=16), server_default="en-US", nullable=False),
        sa.Column("default_dataset_mode", sa.String(length=20), server_default="direct_query", nullable=False),
        sa.Column("brand_logo_url", sa.Text(), server_default="", nullable=False),
        _ts("updated_at", default_now=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.CheckConstraint("fiscal_start BETWEEN 1 AND 12", name=op.f("ck_workspace_preferences_fiscal_start")),
        sa.CheckConstraint("week_start BETWEEN 0 AND 6", name=op.f("ck_workspace_preferences_week_start")),
        _org_fk("workspace_preferences"),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_workspace_preferences_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("organization_id", name=op.f("pk_workspace_preferences")),
    )

    op.create_table(
        "workspace_settings",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("is_secret", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("value_encrypted", sa.LargeBinary(), nullable=True),
        sa.Column("key_version", sa.SmallInteger(), nullable=True),
        _ts("updated_at", default_now=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        _org_fk("workspace_settings"),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_workspace_settings_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("organization_id", "key", name=op.f("pk_workspace_settings")),
    )

    op.create_table(
        "announcements",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=True),
        sa.Column("level", sa.String(length=10), server_default="info", nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("link_url", sa.Text(), nullable=True),
        _ts("starts_at", default_now=True),
        _ts("ends_at", nullable=True),
        _ts("created_at", default_now=True),
        _org_fk("announcements"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_announcements")),
    )
    op.create_index(
        "ix_announcements_organization_id_starts_at", "announcements", ["organization_id", "starts_at"], unique=False
    )

    op.create_table(
        "platform_status",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("maintenance_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("maintenance_message", sa.Text(), nullable=True),
        _ts("maintenance_until", nullable=True),
        _ts("updated_at", default_now=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_platform_status_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_status")),
    )
    op.execute("INSERT INTO platform_status (id) VALUES (1)")


def downgrade() -> None:
    op.drop_table("platform_status")
    op.drop_index("ix_announcements_organization_id_starts_at", table_name="announcements")
    op.drop_table("announcements")
    op.drop_table("workspace_settings")
    op.drop_table("workspace_preferences")
    op.drop_index("ix_auth_tokens_expires_at", table_name="auth_tokens")
    op.drop_table("auth_tokens")
    op.drop_index("ix_verification_codes_verification_token_hash", table_name="verification_codes")
    op.drop_index("ix_verification_codes_open", table_name="verification_codes")
    op.drop_table("verification_codes")
    op.drop_index("ix_sessions_user_id_active", table_name="sessions")
    op.drop_index("ix_sessions_previous_refresh_token_hash", table_name="sessions")
    op.drop_index("ix_sessions_family_id", table_name="sessions")
    op.drop_table("sessions")
