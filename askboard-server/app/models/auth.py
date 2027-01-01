"""Sessions, verification codes and one-time tokens (plan sections 5.7 to 5.9).

These tables are reached by token hash before anyone is signed in, so they are not OrgScoped; the code
that reads them always checks the organization itself.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, LargeBinary, SmallInteger, String, Text, false, text
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, created_at_column


class UserSession(Base):
    """One signed-in browser on one host. A family is one sign-in: the root-host session and the
    workspace session made by its handoff share a family_id."""

    __tablename__ = "sessions"
    __table_args__ = (
        Index("ix_sessions_user_id_active", "user_id", postgresql_where=text("revoked_at IS NULL")),
        Index("ix_sessions_family_id", "family_id"),
        Index("ix_sessions_previous_refresh_token_hash", "previous_refresh_token_hash"),
    )

    id: Mapped[str] = mapped_column(String(43), primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    organization_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"))
    host: Mapped[str] = mapped_column(String(255))
    refresh_token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    previous_refresh_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    # When the refresh token was last replaced (for the two-tabs grace window).
    rotated_at: Mapped[datetime | None]
    remember: Mapped[bool] = mapped_column(default=False, server_default=false())
    device_id: Mapped[str | None] = mapped_column(String(43))
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()
    last_seen_at: Mapped[datetime] = created_at_column()
    idle_expires_at: Mapped[datetime]
    absolute_expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    # 'logout', 'signed_in_elsewhere', 'password_changed', 'reuse_detected', 'admin'
    revoke_reason: Mapped[str | None] = mapped_column(String(40))


class VerificationCode(Base):
    __tablename__ = "verification_codes"
    __table_args__ = (
        Index(
            "ix_verification_codes_open",
            "user_id",
            "purpose",
            "channel",
            postgresql_where=text("consumed_at IS NULL AND superseded_at IS NULL"),
        ),
        Index("ix_verification_codes_verification_token_hash", "verification_token_hash"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    organization_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(30))  # 'signup', 'email_reverify'; later 'connect_ai', 'api_key'
    channel: Mapped[str] = mapped_column(String(10))  # 'email' or 'sms'
    destination: Mapped[str] = mapped_column(String(255))
    code_hash: Mapped[bytes] = mapped_column(LargeBinary)
    verification_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    expires_at: Mapped[datetime]
    resend_available_at: Mapped[datetime]
    consumed_at: Mapped[datetime | None]
    superseded_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()


class AuthToken(Base):
    """Handoff codes, magic links and password reset links: one use, short lived, stored as SHA-256."""

    __tablename__ = "auth_tokens"
    __table_args__ = (Index("ix_auth_tokens_expires_at", "expires_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # 'handoff', 'magic_link', 'password_reset'; phase 07 adds 'two_step_challenge' and 'two_step_setup'
    kind: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    organization_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"))
    family_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    next_path: Mapped[str | None] = mapped_column(String(500))
    # The sign-in being continued keeps its "Remember me" choice and absolute expiry (handoff only).
    remember: Mapped[bool] = mapped_column(default=False, server_default=false())
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = created_at_column()
    # Phase 07: what a two-step challenge carries (remember flag, sign-in method, wrong-code count, next path).
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
