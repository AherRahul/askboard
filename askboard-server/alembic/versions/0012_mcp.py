"""AI connectors, MCP (plan 09 section 5): the workspace policy, personal keys and signed-in apps, OAuth clients,
authorization codes and tokens; foreign keys from Insight AI's tables to the connections, and the index behind
"Calls, 30 days".

Revision ID: 0012_mcp
Revises: 0011_insight_ai
Create Date: 2026-12-24
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0012_mcp"
down_revision = "0011_insight_ai"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mcp_oauth_clients",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("origin", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("redirect_uris", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("token_endpoint_auth_method", sa.String(length=24), server_default="none", nullable=False),
        sa.Column("secret_hash", sa.LargeBinary(), nullable=True),
        sa.Column("secret_rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("client_family", sa.String(length=10), server_default="other", nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "client_family IN ('claude', 'chatgpt', 'gemini', 'other')", name=op.f("ck_mcp_oauth_clients_client_family")
        ),
        sa.CheckConstraint("origin IN ('registered', 'admin')", name=op.f("ck_mcp_oauth_clients_origin")),
        sa.CheckConstraint(
            "token_endpoint_auth_method IN ('none', 'client_secret_basic', 'client_secret_post')",
            name=op.f("ck_mcp_oauth_clients_token_endpoint_auth_method"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_mcp_oauth_clients_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_mcp_oauth_clients_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mcp_oauth_clients")),
    )
    op.create_index("ix_mcp_oauth_clients_client_id", "mcp_oauth_clients", ["client_id"], unique=True)
    op.create_index(
        "ix_mcp_oauth_clients_origin",
        "mcp_oauth_clients",
        ["organization_id", "origin"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "mcp_settings",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("allow_loopback_clients", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("admin_tools_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("raw_sql_mode", sa.String(length=16), server_default="off", nullable=False),
        sa.Column("write_policy", sa.String(length=20), server_default="drafts_direct", nullable=False),
        sa.Column(
            "allowed_toolsets",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text(
                "'{core,charts,dashboards,schedules,workflows,semantic,context,warehouse,raw,manage,admin}'"
            ),
            nullable=False,
        ),
        sa.Column(
            "default_toolsets",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{core,charts,dashboards,schedules}'"),
            nullable=False,
        ),
        sa.Column(
            "allowed_scopes",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{aidv:read,aidv:write,aidv:admin}'"),
            nullable=False,
        ),
        sa.Column("allowed_client_hosts", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column("report_allowed_domains", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column("disabled_tools", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column("daily_tool_call_cap", sa.Integer(), server_default="0", nullable=False),
        sa.Column("pat_max_days", sa.SmallInteger(), server_default="90", nullable=False),
        sa.Column("access_token_minutes", sa.SmallInteger(), server_default="60", nullable=False),
        sa.Column("refresh_token_days", sa.SmallInteger(), server_default="30", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("'aidv:read' = ANY(allowed_scopes)", name=op.f("ck_mcp_settings_scopes_have_read")),
        sa.CheckConstraint("'core' = ANY(allowed_toolsets)", name=op.f("ck_mcp_settings_allowed_has_core")),
        sa.CheckConstraint("'core' = ANY(default_toolsets)", name=op.f("ck_mcp_settings_defaults_have_core")),
        sa.CheckConstraint("raw_sql_mode IN ('off', 'policy_gated')", name=op.f("ck_mcp_settings_raw_sql_mode")),
        sa.CheckConstraint(
            "write_policy IN ('drafts_direct', 'approval_required')", name=op.f("ck_mcp_settings_write_policy")
        ),
        sa.CheckConstraint(
            "access_token_minutes BETWEEN 5 AND 1440", name=op.f("ck_mcp_settings_access_token_minutes")
        ),
        sa.CheckConstraint(
            "daily_tool_call_cap BETWEEN 0 AND 1000000", name=op.f("ck_mcp_settings_daily_tool_call_cap")
        ),
        sa.CheckConstraint("default_toolsets <@ allowed_toolsets", name=op.f("ck_mcp_settings_defaults_allowed")),
        sa.CheckConstraint("pat_max_days BETWEEN 1 AND 365", name=op.f("ck_mcp_settings_pat_max_days")),
        sa.CheckConstraint("refresh_token_days BETWEEN 1 AND 90", name=op.f("ck_mcp_settings_refresh_token_days")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_mcp_settings_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_mcp_settings_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("organization_id", name=op.f("pk_mcp_settings")),
    )
    op.create_table(
        "mcp_connections",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=14), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("oauth_client_id", sa.BigInteger(), nullable=True),
        sa.Column("client_family", sa.String(length=10), nullable=True),
        sa.Column("key_prefix", sa.String(length=20), nullable=True),
        sa.Column("key_hash", sa.LargeBinary(), nullable=True),
        sa.Column("access", postgresql.ARRAY(sa.Text()), server_default="{read}", nullable=False),
        sa.Column("toolsets", postgresql.ARRAY(sa.Text()), server_default="{core}", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_ip", postgresql.INET(), nullable=True),
        sa.Column("verification_code_id", sa.BigInteger(), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_reason", sa.String(length=20), nullable=True),
        sa.Column("ended_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "(kind = 'personal_key') = (key_hash IS NOT NULL)", name=op.f("ck_mcp_connections_key_only_for_keys")
        ),
        sa.CheckConstraint(
            "ended_reason IS NULL OR ended_reason IN ('revoked', 'disconnected', 'revoked_by_admin', 'expired', 'signed_out', 'token_reuse', 'member_removed', 'client_deleted', 'replaced')",
            name=op.f("ck_mcp_connections_ended_reason"),
        ),
        sa.CheckConstraint("kind IN ('personal_key', 'oauth')", name=op.f("ck_mcp_connections_kind")),
        sa.ForeignKeyConstraint(
            ["ended_by"], ["users.id"], name=op.f("fk_mcp_connections_ended_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["oauth_client_id"],
            ["mcp_oauth_clients.id"],
            name=op.f("fk_mcp_connections_oauth_client_id_mcp_oauth_clients"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_mcp_connections_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_mcp_connections_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["verification_code_id"],
            ["verification_codes.id"],
            name=op.f("fk_mcp_connections_verification_code_id_verification_codes"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mcp_connections")),
    )
    op.create_index(
        "ix_mcp_connections_expiry",
        "mcp_connections",
        ["expires_at"],
        unique=False,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_index(
        "ix_mcp_connections_family",
        "mcp_connections",
        ["organization_id", "user_id", "client_family"],
        unique=False,
        postgresql_where=sa.text("kind = 'oauth' AND ended_at IS NULL"),
    )
    op.create_index(
        "ix_mcp_connections_key_hash",
        "mcp_connections",
        ["key_hash"],
        unique=True,
        postgresql_where=sa.text("key_hash IS NOT NULL"),
    )
    op.create_index(
        "ix_mcp_connections_member_active",
        "mcp_connections",
        ["organization_id", "user_id"],
        unique=False,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_index(
        "ix_mcp_connections_organization_id_ended_at", "mcp_connections", ["organization_id", "ended_at"], unique=False
    )
    op.create_table(
        "mcp_oauth_codes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("oauth_client_id", sa.BigInteger(), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("code_challenge", sa.String(length=128), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["mcp_connections.id"],
            name=op.f("fk_mcp_oauth_codes_connection_id_mcp_connections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["oauth_client_id"],
            ["mcp_oauth_clients.id"],
            name=op.f("fk_mcp_oauth_codes_oauth_client_id_mcp_oauth_clients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_mcp_oauth_codes_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mcp_oauth_codes")),
    )
    op.create_index("ix_mcp_oauth_codes_code_hash", "mcp_oauth_codes", ["code_hash"], unique=True)
    op.create_table(
        "mcp_tokens",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("kind IN ('access', 'refresh')", name=op.f("ck_mcp_tokens_kind")),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["mcp_connections.id"],
            name=op.f("fk_mcp_tokens_connection_id_mcp_connections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_mcp_tokens_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by"], ["mcp_tokens.id"], name=op.f("fk_mcp_tokens_replaced_by_mcp_tokens"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mcp_tokens")),
    )
    op.create_index("ix_mcp_tokens_expires_at", "mcp_tokens", ["expires_at"], unique=False)
    op.create_index(
        "ix_mcp_tokens_live",
        "mcp_tokens",
        ["connection_id"],
        unique=False,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index("ix_mcp_tokens_token_hash", "mcp_tokens", ["token_hash"], unique=True)
    op.create_foreign_key(
        op.f("fk_ai_actions_connection_id_mcp_connections"),
        "ai_actions",
        "mcp_connections",
        ["connection_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_ai_activity_connection",
        "ai_activity",
        ["organization_id", "connection_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_ai_activity_connection_id_mcp_connections"),
        "ai_activity",
        "mcp_connections",
        ["connection_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_ai_approvals_connection_id_mcp_connections"),
        "ai_approvals",
        "mcp_connections",
        ["connection_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_ai_results_connection_id_mcp_connections"),
        "ai_results",
        "mcp_connections",
        ["connection_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_ai_results_connection_id_mcp_connections"), "ai_results", type_="foreignkey")
    op.drop_constraint(op.f("fk_ai_approvals_connection_id_mcp_connections"), "ai_approvals", type_="foreignkey")
    op.drop_constraint(op.f("fk_ai_activity_connection_id_mcp_connections"), "ai_activity", type_="foreignkey")
    op.drop_index("ix_ai_activity_connection", table_name="ai_activity")
    op.drop_constraint(op.f("fk_ai_actions_connection_id_mcp_connections"), "ai_actions", type_="foreignkey")
    op.drop_index("ix_mcp_tokens_token_hash", table_name="mcp_tokens")
    op.drop_index("ix_mcp_tokens_live", table_name="mcp_tokens", postgresql_where=sa.text("revoked_at IS NULL"))
    op.drop_index("ix_mcp_tokens_expires_at", table_name="mcp_tokens")
    op.drop_table("mcp_tokens")
    op.drop_index("ix_mcp_oauth_codes_code_hash", table_name="mcp_oauth_codes")
    op.drop_table("mcp_oauth_codes")
    op.drop_index("ix_mcp_connections_organization_id_ended_at", table_name="mcp_connections")
    op.drop_index(
        "ix_mcp_connections_member_active", table_name="mcp_connections", postgresql_where=sa.text("ended_at IS NULL")
    )
    op.drop_index(
        "ix_mcp_connections_key_hash", table_name="mcp_connections", postgresql_where=sa.text("key_hash IS NOT NULL")
    )
    op.drop_index(
        "ix_mcp_connections_family",
        table_name="mcp_connections",
        postgresql_where=sa.text("kind = 'oauth' AND ended_at IS NULL"),
    )
    op.drop_index(
        "ix_mcp_connections_expiry", table_name="mcp_connections", postgresql_where=sa.text("ended_at IS NULL")
    )
    op.drop_table("mcp_connections")
    op.drop_table("mcp_settings")
    op.drop_index(
        "ix_mcp_oauth_clients_origin", table_name="mcp_oauth_clients", postgresql_where=sa.text("deleted_at IS NULL")
    )
    op.drop_index("ix_mcp_oauth_clients_client_id", table_name="mcp_oauth_clients")
    op.drop_table("mcp_oauth_clients")
