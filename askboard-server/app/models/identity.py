"""Organizations, users, memberships and roles (plan sections 5.1 to 5.6)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column


class Organization(Base):
    """A workspace. Its address is <slug>.<domain>."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(63), unique=True)
    # 'active', later 'suspended' and 'deleting' (phase 07). Trial and plan state live in phase 12's tables.
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    is_suspended: Mapped[bool] = mapped_column(default=False, server_default=false())
    suspended_at: Mapped[datetime | None]
    suspended_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    suspension_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class User(Base):
    """A person's account. Global: the same account can belong to several organizations."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    salutation: Mapped[str] = mapped_column(String(20), default="", server_default="")
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    mobile_number: Mapped[str | None] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(Text)
    password_changed_at: Mapped[datetime | None]
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    is_email_verified: Mapped[bool] = mapped_column(default=False, server_default=false())
    email_verified_at: Mapped[datetime | None]
    is_otp_verified: Mapped[bool] = mapped_column(default=False, server_default=false())
    otp_verified_at: Mapped[datetime | None]
    mfa_enabled_at: Mapped[datetime | None]
    last_login_at: Mapped[datetime | None]
    # Our own staff (plan 12 section 4.9): may call the /platform endpoints on the root app host.
    is_platform_staff: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Membership(OrgScoped, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id"),
        Index("ix_memberships_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    joined_at: Mapped[datetime] = created_at_column()
    last_seen_at: Mapped[datetime | None]
    invited_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    # Phase 07 (5.1). The owner (the sign-up's creator) keeps complete access whatever their roles.
    is_owner: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Danger zone rights: set by the platform (the CLI), never by the API (4.16).
    can_suspend_organization: Mapped[bool] = mapped_column(default=False, server_default=false())
    can_delete_organization: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Removed members keep the row (is_active false); lists skip them (4.6).
    removed_at: Mapped[datetime | None]
    removed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    deactivated_at: Mapped[datetime | None]
    deactivated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    # An admin reset of two-step sign-in: setup is forced at the next sign-in.
    two_step_reset_at: Mapped[datetime | None]


class Role(OrgScoped, Base):
    """admin and member are created for every organization at sign-up (is_system); phase 07 adds custom roles."""

    __tablename__ = "roles"
    __table_args__ = (
        Index("uq_roles_organization_id_lower_name", "organization_id", text("lower(name)"), unique=True),
        CheckConstraint("is_system OR lower(name) NOT IN ('admin', 'member')", name="reserved_name"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text)
    is_system: Mapped[bool] = mapped_column(default=False, server_default=false())
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class MembershipRole(OrgScoped, Base):
    __tablename__ = "membership_roles"
    __table_args__ = (Index("ix_membership_roles_organization_id_role_id", "organization_id", "role_id"),)

    membership_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("memberships.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_at_column()


class UserProfile(OrgScoped, Base):
    """A person's choices inside one organization (theme, sidebar, chat notifications)."""

    __tablename__ = "user_profiles"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    theme: Mapped[str] = mapped_column(String(30), default="default", server_default="default")
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = updated_at_column()
