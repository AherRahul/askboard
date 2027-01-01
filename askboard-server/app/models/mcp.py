"""AI connectors (MCP) tables (plan 09 section 5): the workspace policy, personal keys and signed-in apps, OAuth
clients, authorization codes and tokens.

Keys, tokens, codes and client secrets are stored only as HMACs (`app/mcp/secrets.py`), never in the clear. A
connection is "ended" by setting `ended_at`; rows are kept 90 days so admins can see the ones that stopped, and
why.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

ALL_TOOLSETS = (
    "core",
    "charts",
    "dashboards",
    "schedules",
    "workflows",
    "semantic",
    "context",
    "warehouse",
    "raw",
    "manage",
    "admin",
)
DEFAULT_TOOLSETS = ("core", "charts", "dashboards", "schedules")
ALL_SCOPES = ("aidv:read", "aidv:write", "aidv:admin")
ENDED_REASONS = (
    "revoked",
    "disconnected",
    "revoked_by_admin",
    "expired",
    "signed_out",
    "token_reuse",
    "member_removed",
    "client_deleted",
    "replaced",
)


def _array_literal(values: tuple[str, ...]) -> str:
    return "'{" + ",".join(values) + "}'"


class McpSettings(OrgScoped, Base):
    """One row per workspace, created with the defaults the first time it is read (5.1)."""

    __tablename__ = "mcp_settings"
    __table_args__ = (
        CheckConstraint("raw_sql_mode IN ('off', 'policy_gated')", name="raw_sql_mode"),
        CheckConstraint("write_policy IN ('drafts_direct', 'approval_required')", name="write_policy"),
        CheckConstraint("daily_tool_call_cap BETWEEN 0 AND 1000000", name="daily_tool_call_cap"),
        CheckConstraint("pat_max_days BETWEEN 1 AND 365", name="pat_max_days"),
        CheckConstraint("access_token_minutes BETWEEN 5 AND 1440", name="access_token_minutes"),
        CheckConstraint("refresh_token_days BETWEEN 1 AND 90", name="refresh_token_days"),
        CheckConstraint("'core' = ANY(allowed_toolsets)", name="allowed_has_core"),
        CheckConstraint("'core' = ANY(default_toolsets)", name="defaults_have_core"),
        CheckConstraint("default_toolsets <@ allowed_toolsets", name="defaults_allowed"),
        CheckConstraint("'aidv:read' = ANY(allowed_scopes)", name="scopes_have_read"),
    )

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    allow_loopback_clients: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    admin_tools_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    raw_sql_mode: Mapped[str] = mapped_column(String(16), default="off", server_default="off")
    write_policy: Mapped[str] = mapped_column(String(20), default="drafts_direct", server_default="drafts_direct")
    allowed_toolsets: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=lambda: list(ALL_TOOLSETS), server_default=text(_array_literal(ALL_TOOLSETS))
    )
    default_toolsets: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=lambda: list(DEFAULT_TOOLSETS), server_default=text(_array_literal(DEFAULT_TOOLSETS))
    )
    allowed_scopes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=lambda: list(ALL_SCOPES), server_default=text(_array_literal(ALL_SCOPES))
    )
    allowed_client_hosts: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    report_allowed_domains: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    disabled_tools: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    daily_tool_call_cap: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pat_max_days: Mapped[int] = mapped_column(SmallInteger, default=90, server_default="90")
    access_token_minutes: Mapped[int] = mapped_column(SmallInteger, default=60, server_default="60")
    refresh_token_days: Mapped[int] = mapped_column(SmallInteger, default=30, server_default="30")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at_column()


class McpOAuthClient(OrgScoped, Base):
    """An OAuth client: registered by an AI app itself (dynamic registration) or made by an admin (5.3)."""

    __tablename__ = "mcp_oauth_clients"
    __table_args__ = (
        Index("ix_mcp_oauth_clients_client_id", "client_id", unique=True),
        Index("ix_mcp_oauth_clients_origin", "organization_id", "origin", postgresql_where=text("deleted_at IS NULL")),
        CheckConstraint("origin IN ('registered', 'admin')", name="origin"),
        CheckConstraint(
            "token_endpoint_auth_method IN ('none', 'client_secret_basic', 'client_secret_post')",
            name="token_endpoint_auth_method",
        ),
        CheckConstraint("client_family IN ('claude', 'chatgpt', 'gemini', 'other')", name="client_family"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64))  # aidv_oc_...
    origin: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(120))
    redirect_uris: Mapped[list[str]] = mapped_column(ARRAY(Text))
    token_endpoint_auth_method: Mapped[str] = mapped_column(String(24), default="none", server_default="none")
    secret_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    secret_rotated_at: Mapped[datetime | None]
    client_family: Mapped[str] = mapped_column(String(10), default="other", server_default="other")
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, server_default="{}")
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    last_used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()
    deleted_at: Mapped[datetime | None]


class McpConnection(OrgScoped, Base):
    """A personal API key or a signed-in AI app, acting as one member (5.2)."""

    __tablename__ = "mcp_connections"
    __table_args__ = (
        Index("ix_mcp_connections_key_hash", "key_hash", unique=True, postgresql_where=text("key_hash IS NOT NULL")),
        Index(
            "ix_mcp_connections_member_active",
            "organization_id",
            "user_id",
            postgresql_where=text("ended_at IS NULL"),
        ),
        Index("ix_mcp_connections_organization_id_ended_at", "organization_id", "ended_at"),
        Index(
            "ix_mcp_connections_family",
            "organization_id",
            "user_id",
            "client_family",
            postgresql_where=text("kind = 'oauth' AND ended_at IS NULL"),
        ),
        Index("ix_mcp_connections_expiry", "expires_at", postgresql_where=text("ended_at IS NULL")),
        CheckConstraint("kind IN ('personal_key', 'oauth')", name="kind"),
        CheckConstraint(
            "ended_reason IS NULL OR ended_reason IN (" + ", ".join(f"'{r}'" for r in ENDED_REASONS) + ")",
            name="ended_reason",
        ),
        CheckConstraint("(kind = 'personal_key') = (key_hash IS NOT NULL)", name="key_only_for_keys"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(14))
    name: Mapped[str] = mapped_column(String(80))
    oauth_client_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("mcp_oauth_clients.id", ondelete="SET NULL")
    )
    client_family: Mapped[str | None] = mapped_column(String(10))
    key_prefix: Mapped[str | None] = mapped_column(String(20))  # aidv_pat_3UcG
    key_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    access: Mapped[list[str]] = mapped_column(ARRAY(Text), default=lambda: ["read"], server_default="{read}")
    toolsets: Mapped[list[str]] = mapped_column(ARRAY(Text), default=lambda: ["core"], server_default="{core}")
    expires_at: Mapped[datetime]
    last_used_at: Mapped[datetime | None]
    last_ip: Mapped[str | None] = mapped_column(INET)
    verification_code_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("verification_codes.id", ondelete="SET NULL")
    )
    ended_at: Mapped[datetime | None]
    ended_reason: Mapped[str | None] = mapped_column(String(20))
    ended_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class McpOAuthCode(OrgScoped, Base):
    """A one-time authorization code from the consent page, 5 minutes long (5.4)."""

    __tablename__ = "mcp_oauth_codes"
    __table_args__ = (Index("ix_mcp_oauth_codes_code_hash", "code_hash", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    code_hash: Mapped[bytes] = mapped_column(LargeBinary)
    oauth_client_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("mcp_oauth_clients.id", ondelete="CASCADE"))
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("mcp_connections.id", ondelete="CASCADE"))
    redirect_uri: Mapped[str] = mapped_column(Text)
    code_challenge: Mapped[str] = mapped_column(String(128))
    resource: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()


class McpToken(OrgScoped, Base):
    """An OAuth access or refresh token of one connection (5.5)."""

    __tablename__ = "mcp_tokens"
    __table_args__ = (
        Index("ix_mcp_tokens_token_hash", "token_hash", unique=True),
        Index("ix_mcp_tokens_live", "connection_id", postgresql_where=text("revoked_at IS NULL")),
        Index("ix_mcp_tokens_expires_at", "expires_at"),
        CheckConstraint("kind IN ('access', 'refresh')", name="kind"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("mcp_connections.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    replaced_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("mcp_tokens.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
