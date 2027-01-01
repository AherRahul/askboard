"""Reply and request shapes of the governance endpoints (plan 07 section 6).

Kept apart from `app/schemas.py` so the phase's pieces can grow without touching the shared file. Request
bodies use loose optional fields, as elsewhere: the endpoints check them and answer with the plan's own
messages instead of pydantic's.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.schemas import MemberOut, Model, RoleRef, UtcDatetime

# --- Shared --------------------------------------------------------------------------------------------------------


class PersonRef(Model):
    id: int
    name: str


# --- Catalogue (6.2) -----------------------------------------------------------------------------------------------


class CataloguePermissionOut(Model):
    id: int
    action: str
    key: str
    code: str
    name: str
    description: str
    editor_label: str
    editor_description: str
    workspace_off: bool
    plan_off: bool


class CatalogueSubmoduleOut(Model):
    id: int
    key: str
    place: str
    name: str
    essential: bool
    workspace_off: bool
    permissions: list[CataloguePermissionOut]


class CatalogueModuleOut(Model):
    id: int
    key: str
    name: str
    icon: str | None
    editor_title: str
    essential: bool
    workspace_off: bool
    submodules: list[CatalogueSubmoduleOut]


class CatalogueOut(Model):
    modules: list[CatalogueModuleOut]


# --- Roles (6.5) ---------------------------------------------------------------------------------------------------


class RoleOut(Model):
    id: int
    name: str
    description: str | None
    is_system: bool
    is_active: bool
    # Only for people who may read roles or members; null for everyone else.
    permission_count: int | None
    user_count: int | None
    scope_summary: dict[str, int] | None
    created_by: PersonRef | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    warnings: list[str]


class ScopeItemOut(Model):
    resource_type: str
    resource_id: int
    name: str
    detail: str | None = None
    missing: bool = False  # the item was deleted since (the role reaches less, 5.6)


class HolderOut(Model):
    id: int
    name: str
    email: str


class RoleDetailOut(RoleOut):
    permission_ids: list[int]
    scopes: list[ScopeItemOut]
    holders: list[HolderOut]
    used_by_links: int


class RolePermissionItem(Model):
    id: int
    key: str
    action: str
    name: str


class RolePermissionsOut(Model):
    permission_ids: list[int]
    permissions: list[RolePermissionItem]


class RoleIn(BaseModel):
    name: str | None = None
    description: str | None = None
    permission_ids: list[int] | None = None
    is_active: bool | None = None


class RolePermissionsIn(BaseModel):
    permission_ids: list[int] | None = None


class ScopeRefIn(BaseModel):
    resource_type: str | None = None
    resource_id: int | None = None


class ScopesIn(BaseModel):
    mode: str | None = None  # all, only
    items: list[ScopeRefIn] | None = None


class ReachedThroughOut(Model):
    resource_type: str
    resource_id: int
    via: str  # "database:12"


class ScopesOut(Model):
    mode: str
    items: list[ScopeItemOut]
    reached_through: list[ReachedThroughOut]


# --- Members (6.3) -------------------------------------------------------------------------------------------------


class MemberItemOut(MemberOut):
    # `is_active` (inherited) is the membership's flag here, not the account's (6.3).
    is_owner: bool
    two_step_enabled: bool
    deactivated_at: UtcDatetime | None


class MemberDetailOut(MemberItemOut):
    invited_by: PersonRef | None


class CreateUserIn(BaseModel):
    full_name: str | None = None
    email: str | None = None
    role_id: int | None = None


class CreatedUserOut(Model):
    member: MemberItemOut
    new_account: bool
    temporary_password: str | None
    sign_in_url: str


class MemberPatchIn(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    role_ids: list[int] | None = None
    is_active: bool | None = None


class MemberAccessRoleOut(Model):
    id: int
    name: str
    is_active: bool


class AccessPermissionOut(Model):
    key: str
    code: str
    from_roles: list[int]
    workspace_off: bool
    plan_off: bool


class AccessPolicyOut(Model):
    id: int
    name: str
    dataset_id: int
    dataset_name: str
    policy_type: str
    condition: str | None
    hidden_columns: list[str] | None
    is_valid: bool


class MemberAccessOut(Model):
    roles: list[MemberAccessRoleOut]
    is_owner: bool
    is_admin: bool
    permissions: list[AccessPermissionOut]
    # Per kind: "all", or the items reached ({id, name, via}).
    reach: dict[str, Any]
    policies: list[AccessPolicyOut]


# --- Invitations (6.4) ---------------------------------------------------------------------------------------------


class InvitationOut(Model):
    id: int
    email: str
    role: RoleRef | None
    status: str
    invited_by: PersonRef | None
    email_sent: bool
    send_count: int
    last_sent_at: UtcDatetime
    expires_at: UtcDatetime
    created_at: UtcDatetime


class InvitationCreatedOut(InvitationOut):
    invite_url: str


class InviteLinkOut(Model):
    invite_url: str


class InviteIn(BaseModel):
    email: str | None = None
    role_id: int | None = None


class InviteTokenIn(BaseModel):
    token: str | None = None


class InviteAcceptIn(BaseModel):
    token: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    password: str | None = None
    mobile_number: str | None = None
    accept_terms: bool | None = None


class WorkspaceRef(Model):
    name: str
    slug: str


class InviteInspectOut(Model):
    workspace: WorkspaceRef
    email: str
    role: str
    invited_by: str
    account_exists: bool
    signed_in_as_invitee: bool
    mobile_required: bool
    email_verification_required: bool
    min_password_length: int


class MyInvitationOut(Model):
    id: int
    workspace: WorkspaceRef
    role: str
    invited_by: str
    expires_at: UtcDatetime


class JoinedOut(Model):
    """`POST /me/invitations/{id}/accept`: the workspace joined; the page then calls `POST /auth/handoff`."""

    organization_id: int
    workspace: WorkspaceRef


# --- Audit (6.7) ---------------------------------------------------------------------------------------------------


class AuditEventOut(Model):
    id: int
    organization_id: int
    actor_user_id: int | None
    actor_email: str | None
    actor_name: str | None
    actor_type: str
    action: str
    entity_type: str
    entity_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    ip_hash: str | None
    user_agent: str | None
    created_at: UtcDatetime


class AuditActorOut(Model):
    id: int
    email: str | None
    name: str | None


class AuditFacetsOut(Model):
    actions: list[str]
    entity_types: list[str]
    actors: list[AuditActorOut]


# --- Workspace features (6.9) --------------------------------------------------------------------------------------


class FeaturePartOut(Model):
    place: str
    key: str
    name: str
    description: str
    essential: bool
    switch: bool
    plan_off: bool
    on: bool


class FeatureModuleOut(Model):
    place: str
    key: str
    name: str
    description: str
    icon: str
    essential: bool
    whole_module_essential: bool
    switch: bool
    plan_off: bool
    on: bool
    submodules: list[FeaturePartOut]


class WorkspacePlanFeatureOut(Model):
    """One of the plan's switches (phase 12): `enabled` false shows "Not in your plan"."""

    key: str
    label: str
    group: str
    enabled: bool


class FeaturesOut(Model):
    enforced: bool
    configured: bool
    updated_at: UtcDatetime | None
    modules: list[FeatureModuleOut]
    # Ours (phase 12): the plan's feature switches, for cards that aren't catalogue parts (Slack, SMTP, ...).
    plan_features: list[WorkspacePlanFeatureOut]


class FeaturesIn(BaseModel):
    switches: dict[str, bool] | None = None


# --- Key management (6.8) ------------------------------------------------------------------------------------------


class KeysOut(Model):
    provider: str
    key_id: str
    rotation_days: int
    last_rotated_at: UtcDatetime | None
    next_rotation_at: UtcDatetime | None
    encrypted_connections: int
    total_connections: int
    status: str
    master_key_configured: bool
    managed_material: str
    rotation_state: str


class KeysIn(BaseModel):
    provider: str | None = None
    rotation_days: int | None = None
    key_id: str | None = None


class RotationOut(Model):
    job_id: str
    state: str


# --- Danger zone (6.11) --------------------------------------------------------------------------------------------


class DangerIn(BaseModel):
    confirm_name: str | None = None
    reason: str | None = None


class DangerOut(Model):
    status: str


class DangerRightsOut(Model):
    can_suspend: bool
    can_delete: bool
