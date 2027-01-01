"""Workspaces, members and the "who am I" replies (plan 4.1, 4.3, 4.11 and section 6.1)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.passwords import hash_password
from app.core.permissions import ADMIN_ROLE, MEMBER_ROLE
from app.governance import access
from app.governance.security_settings import needs_email_confirmation
from app.models import (
    Membership,
    MembershipRole,
    Organization,
    Role,
    User,
    UserProfile,
    WorkspacePreferences,
)
from app.plans import service as plans
from app.pylab import defaults as pylab_defaults
from app.schemas import (
    LoginOut,
    MeOut,
    OrganizationChoice,
    OrganizationOut,
    ProfileOut,
    RoleRef,
    UserOut,
)
from app.services import sessions

SKIP = {"skip_org_scope": True}  # these lookups deliberately cross organizations; each filters by hand


@dataclass
class MembershipInfo:
    organization: Organization
    membership: Membership
    roles: list[Role]

    @property
    def is_admin(self) -> bool:
        return any(r.name == ADMIN_ROLE and r.is_system for r in self.roles)


def create_workspace(
    db: Session,
    *,
    organization_name: str,
    slug: str,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
    mobile_number: str | None,
    email_verified: bool = False,
) -> tuple[Organization, User]:
    """Everything sign-up makes, in the caller's transaction (plan 4.3 step 4)."""
    organization = Organization(name=organization_name, slug=slug)
    user = User(
        email=email,
        password_hash=hash_password(password),
        first_name=first_name,
        last_name=last_name,
        mobile_number=mobile_number,
        is_email_verified=email_verified,
    )
    db.add_all([organization, user])
    db.flush()
    db.add_all(
        [
            Role(organization_id=organization.id, name=ADMIN_ROLE, description="System admin role", is_system=True),
            Role(organization_id=organization.id, name=MEMBER_ROLE, description="System member role", is_system=True),
            WorkspacePreferences(organization_id=organization.id),
            # Python Lab's "Default" runtime environment (plan 11 section 4.7).
            pylab_defaults.new_default(organization.id),
        ]
    )
    db.flush()
    add_member(db, organization, user, ADMIN_ROLE, is_owner=True)
    # The 14-day free trial (plan 12 4.6): every new workspace starts on it, seeded ones too.
    plans.start_trial(db, organization)
    return organization, user


def add_member(
    db: Session,
    organization: Organization,
    user: User,
    role_name: str,
    invited_by: int | None = None,
    *,
    is_owner: bool = False,
) -> Membership:
    membership = Membership(organization_id=organization.id, user_id=user.id, invited_by=invited_by, is_owner=is_owner)
    db.add(membership)
    db.flush()
    role = db.scalar(
        select(Role).where(Role.organization_id == organization.id, Role.name == role_name).execution_options(**SKIP)
    )
    if role is None:
        raise ValueError(f"role {role_name} missing in organization {organization.id}")
    db.add(MembershipRole(organization_id=organization.id, membership_id=membership.id, role_id=role.id))
    db.add(UserProfile(organization_id=organization.id, user_id=user.id))
    db.flush()
    return membership


def _roles_of(db: Session, membership: Membership) -> list[Role]:
    return list(
        db.scalars(
            select(Role)
            .join(MembershipRole, MembershipRole.role_id == Role.id)
            .where(
                MembershipRole.membership_id == membership.id,
                MembershipRole.organization_id == membership.organization_id,
                Role.is_active.is_(True),
            )
            .order_by(Role.id)
            .execution_options(**SKIP)
        )
    )


def membership_in(db: Session, user_id: int, organization_id: int) -> MembershipInfo | None:
    """The person's active membership in one organization, with its roles."""
    row = db.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
            Membership.is_active.is_(True),
        )
        .execution_options(**SKIP)
    ).first()
    if row is None:
        return None
    membership, organization = row
    return MembershipInfo(organization, membership, _roles_of(db, membership))


def memberships_of(db: Session, user_id: int) -> list[MembershipInfo]:
    rows = db.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user_id, Membership.is_active.is_(True), Organization.status != "deleting")
        .order_by(Organization.name, Organization.id)
        .execution_options(**SKIP)
    ).all()
    return [MembershipInfo(org, m, _roles_of(db, m)) for m, org in rows]


def access_for(db: Session, info: MembershipInfo | None) -> access.Access:
    """What this membership may do right now (phase 07 section 4.3)."""
    if info is None:
        return access.NONE
    return access.for_membership(db, info.organization.id, info.roles, info.membership.is_owner)


def permissions_for(db: Session, info: MembershipInfo | None) -> list[str]:
    """The session codes, sorted alphabetically."""
    return sorted(access_for(db, info).codes)


def profile_for(db: Session, user_id: int, organization_id: int | None) -> ProfileOut:
    if organization_id is None:
        return ProfileOut(theme="default")
    profile = db.scalar(
        select(UserProfile)
        .where(UserProfile.user_id == user_id, UserProfile.organization_id == organization_id)
        .execution_options(**SKIP)
    )
    return ProfileOut(theme=profile.theme if profile else "default")


def build_me(db: Session, user: User, info: MembershipInfo | None) -> MeOut:
    return MeOut(
        user=UserOut.model_validate(user),
        profile=profile_for(db, user.id, info.organization.id if info else None),
        organization=OrganizationOut.model_validate(info.organization) if info else None,
        roles=[RoleRef(id=r.id, name=r.name) for r in info.roles] if info else [],
        permissions=permissions_for(db, info),
        requires_email_verification=_needs_email_confirmation(db, user, info),
    )


def _needs_email_confirmation(db: Session, user: User, info: MembershipInfo | None) -> bool:
    """Unconfirmed, and the workspace asks members to confirm (phase 07 "Require email verification")."""
    return needs_email_confirmation(db, user.id, user.is_email_verified, info.organization.id if info else None)


def organization_choices(all_memberships: list[MembershipInfo], current_id: int | None) -> list[OrganizationChoice]:
    return [
        OrganizationChoice(
            id=m.organization.id,
            name=m.organization.name,
            slug=m.organization.slug,
            status=m.organization.status,
            roles=[r.name for r in m.roles],
            is_current=m.organization.id == current_id,
        )
        for m in all_memberships
    ]


def build_login(
    db: Session,
    user: User,
    info: MembershipInfo | None,
    all_memberships: list[MembershipInfo],
    issued: sessions.Issued,
    requires_organization_selection: bool,
) -> LoginOut:
    me = build_me(db, user, info)
    return LoginOut(
        user=me.user,
        organization=me.organization,
        organizations=organization_choices(all_memberships, info.organization.id if info else None),
        requires_organization_selection=requires_organization_selection,
        requires_email_verification=me.requires_email_verification,
        permissions=me.permissions,
        roles=me.roles,
        profile=me.profile,
        csrf_token=sessions.csrf_for(issued.row),
        session=sessions.session_out(issued.row),
    )
