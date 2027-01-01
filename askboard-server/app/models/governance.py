"""Governance and security tables (plan 07 section 5).

Global (no organization): the permission catalogue (5.2 to 5.4), two-step sign-in per account (5.14) and the
platform's record of deleted workspaces (5.15). Everything else belongs to one organization.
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
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

# --- The permission catalogue (global, seeded by migration 0009) ---------------------------------------------


class PermissionModule(Base):
    __tablename__ = "permission_modules"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(String(40))
    editor_title: Mapped[str] = mapped_column(String(40))
    place: Mapped[int] = mapped_column(SmallInteger)
    essential: Mapped[bool] = mapped_column(default=False, server_default=false())


class PermissionSubmodule(Base):
    __tablename__ = "permission_submodules"
    __table_args__ = (Index("uq_permission_submodules_module_id_key", "module_id", "key", unique=True),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    module_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("permission_modules.id"))
    key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    essential: Mapped[bool] = mapped_column(default=False, server_default=false())
    place: Mapped[int] = mapped_column(SmallInteger)


class PermissionRow(Base):
    """One right. Named PermissionRow so it doesn't clash with the catalogue's dataclass."""

    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    submodule_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("permission_submodules.id"))
    action: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(80), unique=True)
    code: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    editor_label: Mapped[str | None] = mapped_column(String(120))
    editor_description: Mapped[str | None] = mapped_column(Text)
    place: Mapped[int] = mapped_column(SmallInteger)


# --- Roles: rights and resource scopes (5.5, 5.6) ------------------------------------------------------------


class RolePermission(OrgScoped, Base):
    __tablename__ = "role_permissions"
    __table_args__ = (Index("ix_role_permissions_org_permission", "organization_id", "permission_id"),)

    role_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("permissions.id"), primary_key=True)
    created_at: Mapped[datetime] = created_at_column()


class RoleScope(OrgScoped, Base):
    """A role limited to particular items. No foreign key on resource_id: it points at four tables, and each
    delete clears its rows through `governance.reach.forget_item`."""

    __tablename__ = "role_scopes"
    __table_args__ = (
        Index("ix_role_scopes_organization_id_resource", "organization_id", "resource_type", "resource_id"),
        CheckConstraint("resource_type IN ('database', 'dataset', 'chart', 'dashboard')", name="resource_type"),
    )

    role_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(20), primary_key=True)
    resource_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = created_at_column()


# --- Invitations (5.7) ---------------------------------------------------------------------------------------


class Invitation(OrgScoped, Base):
    __tablename__ = "invitations"
    __table_args__ = (
        Index(
            "uq_invitations_org_email_pending",
            "organization_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_invitations_org_status_created_at", "organization_id", "status", "created_at"),
        CheckConstraint("status IN ('pending', 'accepted', 'cancelled', 'expired')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(CITEXT)
    role_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("roles.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending")
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    token_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger)
    invited_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    email_sent: Mapped[bool] = mapped_column(default=False, server_default=false())
    send_count: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    last_sent_at: Mapped[datetime] = created_at_column()
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None]
    accepted_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at: Mapped[datetime | None]
    cancelled_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


# --- Row and column security (5.8, 5.9) ----------------------------------------------------------------------


class SecurityPolicy(OrgScoped, Base):
    __tablename__ = "security_policies"
    __table_args__ = (
        Index("ix_security_policies_org_dataset_status", "organization_id", "dataset_id", "status"),
        Index("uq_security_policies_dataset_id_lower_name", "dataset_id", text("lower(name)"), unique=True),
        CheckConstraint("policy_type IN ('rls', 'cls')", name="policy_type"),
        CheckConstraint("status IN ('draft', 'active')", name="status"),
        CheckConstraint(
            "(policy_type = 'rls' AND condition IS NOT NULL AND hidden_columns IS NULL) OR "
            "(policy_type = 'cls' AND condition IS NULL AND cardinality(hidden_columns) > 0)",
            name="rule_shape",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(500))
    policy_type: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(10), default="draft", server_default="draft")
    applies_to_everyone: Mapped[bool] = mapped_column(default=False, server_default=false())
    condition: Mapped[str | None] = mapped_column(Text)
    hidden_columns: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    columns_used: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=text("'{}'::text[]"))
    variables_used: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=text("'{}'::text[]"))
    is_valid: Mapped[bool] = mapped_column(default=True, server_default=true())
    invalid_reason: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class SecurityPolicyTarget(OrgScoped, Base):
    """A policy's role or member. No foreign key on target_id (roles or users): deleting a role or removing a
    member clears its rows through `governance.reach.forget_item`."""

    __tablename__ = "security_policy_targets"
    __table_args__ = (
        Index(
            "ix_security_policy_targets_org_target",
            "organization_id",
            "target_type",
            "target_id",
        ),
        CheckConstraint("target_type IN ('role', 'user')", name="target_type"),
    )

    policy_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("security_policies.id", ondelete="CASCADE"), primary_key=True
    )
    target_type: Mapped[str] = mapped_column(String(4), primary_key=True)
    target_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


# --- The audit log (5.10) ------------------------------------------------------------------------------------


class AuditEntry(OrgScoped, Base):
    """Written in the same transaction as the change it records; a trigger refuses UPDATE (migration 0009)."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index(
            "ix_audit_log_organization_id_created_at_id", "organization_id", text("created_at DESC"), text("id DESC")
        ),
        Index("ix_audit_log_organization_id_action", "organization_id", "action"),
        Index("ix_audit_log_org_entity", "organization_id", "entity_type", "entity_id"),
        Index("ix_audit_log_organization_id_actor_user_id", "organization_id", "actor_user_id"),
        Index(
            "ix_audit_log_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(BigInteger)  # no FK: entries outlive accounts
    actor_email: Mapped[str | None] = mapped_column(String(255))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    actor_type: Mapped[str] = mapped_column(String(12), default="user", server_default="user")
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(String(40))
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = created_at_column()


# --- Workspace features (5.13) -------------------------------------------------------------------------------


class WorkspaceFeatureSwitch(OrgScoped, Base):
    """No row = on."""

    __tablename__ = "workspace_feature_switches"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    place: Mapped[str] = mapped_column(String(80), primary_key=True)
    is_on: Mapped[bool] = mapped_column(Boolean)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at_column()


# --- Key management (5.11) -----------------------------------------------------------------------------------


class WorkspaceKey(OrgScoped, Base):
    __tablename__ = "workspace_keys"
    __table_args__ = (CheckConstraint("rotation_state IN ('idle', 'running', 'failed')", name="rotation_state"),)

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(String(20), default="application", server_default="application")
    key_id: Mapped[str] = mapped_column(String(120))
    rotation_days: Mapped[int] = mapped_column(SmallInteger, default=90, server_default="90")
    last_rotated_at: Mapped[datetime | None]
    next_rotation_at: Mapped[datetime | None]
    rotation_state: Mapped[str] = mapped_column(String(10), default="idle", server_default="idle")
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at_column()


class WorkspaceDataKey(OrgScoped, Base):
    __tablename__ = "workspace_data_keys"
    __table_args__ = (
        Index(
            "uq_workspace_data_keys_org_active",
            "organization_id",
            unique=True,
            postgresql_where=text("state = 'active'"),
        ),
        CheckConstraint("state IN ('active', 'retiring', 'retired')", name="state"),
    )

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    master_key_version: Mapped[int] = mapped_column(SmallInteger)
    state: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    created_at: Mapped[datetime] = created_at_column()
    retired_at: Mapped[datetime | None]


# --- Two-step sign-in (5.14, global per account) -------------------------------------------------------------


class UserTwoStep(Base):
    __tablename__ = "user_two_step"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    secret_key_version: Mapped[int | None] = mapped_column(SmallInteger)
    pending_secret_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    pending_key_version: Mapped[int | None] = mapped_column(SmallInteger)
    pending_expires_at: Mapped[datetime | None]
    last_used_step: Mapped[int | None] = mapped_column(BigInteger)
    failed_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    locked_until: Mapped[datetime | None]
    enabled_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = updated_at_column()


class UserRecoveryCode(Base):
    __tablename__ = "user_recovery_codes"
    __table_args__ = (
        Index("ix_user_recovery_codes_user_id_unused", "user_id", postgresql_where=text("used_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[bytes] = mapped_column(LargeBinary)
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()


# --- Deleted workspaces (5.15, a platform record) ------------------------------------------------------------


class OrganizationDeletion(Base):
    __tablename__ = "organization_deletions"
    __table_args__ = (CheckConstraint("status IN ('pending', 'running', 'done', 'failed')", name="status"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    organization_id: Mapped[int] = mapped_column(BigInteger)  # no FK: the organization goes away
    organization_name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(63))
    requested_by: Mapped[int | None] = mapped_column(BigInteger)
    requested_by_email: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    error: Mapped[str | None] = mapped_column(Text)
    requested_at: Mapped[datetime] = created_at_column()
    completed_at: Mapped[datetime | None]
