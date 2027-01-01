"""Members of a workspace: the list, one member, Create user, edits, removal and effective access
(plan 07 sections 4.1, 4.3, 4.6, 4.7 and 6.3).

Rules kept here:
- The owner can't be removed or switched off and keeps the admin role.
- The last active admin can't lose the admin role, be switched off or be removed (409 `last_admin`).
- Nobody can switch off their own sign-in or remove themselves.
- Removal is soft: the membership leaves the list, its role rows go, its sessions here end, and open
  invitations to that email are cancelled. Things they made stay with `created_by` unchanged.
- Each write records one audit entry (members aren't covered by the automatic flush hooks).
"""

from __future__ import annotations

import csv
import io
import secrets
import string
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.envelope import ApiError, not_found, validation_error
from app.core.mail import send_mail
from app.core.passwords import hash_password, password_problem
from app.core.permissions import ADMIN_ROLE, MEMBER_ROLE
from app.core.redis import get_redis
from app.core.security import random_token, sha256
from app.core.validation import FieldErrors
from app.governance import access, catalogue, reach, roles, security_settings
from app.governance import emails as governance_emails
from app.governance.schemas import (
    AccessPermissionOut,
    AccessPolicyOut,
    MemberAccessOut,
    MemberAccessRoleOut,
    MemberDetailOut,
    MemberItemOut,
)
from app.models import (
    AuthToken,
    Dataset,
    Invitation,
    Membership,
    MembershipRole,
    Organization,
    Role,
    SecurityPolicy,
    SecurityPolicyTarget,
    User,
    UserProfile,
    UserSession,
    UserTwoStep,
)
from app.plans import service as plans
from app.schemas import RoleRef, UserOut
from app.services import emails
from app.services import workspace as ws

if TYPE_CHECKING:
    from app.api.deps import Auth

LAST_ADMIN = "A workspace needs at least one admin. Make someone else an admin first."
ALREADY_MEMBER = "{email} is already a member."
DOMAIN_REFUSED = "Invitations to @{domain} aren't allowed in this workspace."
RESET_TTL = timedelta(minutes=60)
RESETS_PER_HOUR = 3
# Phase 00 sorted the list by email; that sort stays for older callers.
SORTS = ("-joined_at", "joined_at", "name", "-name", "email", "-email")


# --- Reading members -----------------------------------------------------------------------------------------------


@dataclass
class Row:
    membership: Membership
    user: User
    roles: list[Role]
    two_step: bool


def _roles_by_membership(db: Session, ids: list[int]) -> dict[int, list[Role]]:
    found: dict[int, list[Role]] = {}
    if not ids:
        return found
    for membership_id, role in db.execute(
        select(MembershipRole.membership_id, Role)
        .join(Role, Role.id == MembershipRole.role_id)
        .where(MembershipRole.membership_id.in_(ids))
        .order_by(Role.is_system.desc(), Role.name)
    ):
        found.setdefault(membership_id, []).append(role)
    return found


def _two_step_users(db: Session, user_ids: list[int]) -> set[int]:
    if not user_ids:
        return set()
    return set(
        db.scalars(
            select(UserTwoStep.user_id).where(UserTwoStep.user_id.in_(user_ids), UserTwoStep.enabled_at.isnot(None))
        )
    )


def rows(db: Session, *, user_id: int | None = None) -> list[Row]:
    """Every member not removed (both Active and Sign-in off), with roles and the two-step flag."""
    stmt = select(Membership, User).join(User, User.id == Membership.user_id).where(Membership.removed_at.is_(None))
    if user_id is not None:
        stmt = stmt.where(Membership.user_id == user_id)
    found = db.execute(stmt).all()
    by_membership = _roles_by_membership(db, [m.id for m, _ in found])
    two_step = _two_step_users(db, [u.id for _, u in found])
    return [Row(m, u, by_membership.get(m.id, []), u.id in two_step) for m, u in found]


def status_of(row: Row) -> str:
    return "active" if row.membership.is_active else "inactive"


def item(row: Row) -> MemberItemOut:
    base = UserOut.model_validate(row.user).model_dump()
    base["is_active"] = row.membership.is_active  # the membership's flag (6.3)
    return MemberItemOut(
        **base,
        roles=[RoleRef(id=r.id, name=r.name) for r in row.roles],
        joined_at=row.membership.joined_at,
        last_seen_at=row.membership.last_seen_at,
        is_owner=row.membership.is_owner,
        two_step_enabled=row.two_step,
        deactivated_at=row.membership.deactivated_at,
    )


def _matches(row: Row, text: str) -> bool:
    haystack = " ".join(
        [roles.full_name(row.user.first_name, row.user.last_name), row.user.email, *(r.name for r in row.roles)]
    ).lower()
    return text in haystack


def _sorted(found: list[Row], sort: str) -> list[Row]:
    if sort in ("email", "-email"):
        return sorted(found, key=lambda r: (r.user.email.lower(), r.user.id), reverse=sort == "-email")
    if sort in ("name", "-name"):
        return sorted(
            found,
            key=lambda r: (roles.full_name(r.user.first_name, r.user.last_name).lower(), r.user.id),
            reverse=sort == "-name",
        )
    return sorted(found, key=lambda r: (r.membership.joined_at, r.membership.id), reverse=sort == "-joined_at")


def search(db: Session, *, q: str, status: str | None, sort: str) -> list[Row]:
    if sort not in SORTS:
        raise validation_error({"sort": f"Sort by one of: {', '.join(SORTS)}."})
    if status not in (None, "", "active", "inactive"):
        raise validation_error({"status": "Use active or inactive."})
    found = rows(db)
    text = q.strip().lower()
    if text:
        found = [r for r in found if _matches(r, text)]
    if status:
        found = [r for r in found if status_of(r) == status]
    return _sorted(found, sort)


def get_row(db: Session, user_id: int) -> Row:
    found = rows(db, user_id=user_id)
    if not found:
        raise not_found()
    return found[0]


def detail(db: Session, row: Row) -> MemberDetailOut:
    inviter = roles.people(db, [row.membership.invited_by]).get(row.membership.invited_by or 0)
    return MemberDetailOut(**item(row).model_dump(), invited_by=inviter)


# --- Guards --------------------------------------------------------------------------------------------------------


def _admin_role(db: Session) -> Role:
    role = db.scalar(select(Role).where(Role.is_system.is_(True), Role.name == ADMIN_ROLE))
    assert role is not None, "every workspace has the admin role"
    return role


def active_admins(db: Session) -> set[int]:
    """Membership ids of active, not removed members holding the admin role."""
    admin = _admin_role(db)
    return set(
        db.scalars(
            select(Membership.id)
            .join(MembershipRole, MembershipRole.membership_id == Membership.id)
            .where(
                MembershipRole.role_id == admin.id,
                Membership.is_active.is_(True),
                Membership.removed_at.is_(None),
            )
        )
    )


def _is_admin(row: Row) -> bool:
    return any(access.is_admin_role(r) for r in row.roles)


def _guard_last_admin(db: Session, row: Row) -> None:
    """Refuse a change that would take away this workspace's last active admin."""
    if _is_admin(row) and row.membership.is_active and active_admins(db) <= {row.membership.id}:
        raise ApiError(409, "last_admin", LAST_ADMIN)


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower()


def check_domain(db: Session, organization_id: int, email: str) -> None:
    """Allowed invite domains (4.7): exact match after "@", case-insensitive, subdomains not included."""
    allowed = [d.lower().lstrip("@") for d in ws.get_value(db, organization_id, "allowed_invite_domains") or []]
    if allowed and domain_of(email) not in allowed:
        raise ApiError(
            403,
            "access_policy_denied",
            DOMAIN_REFUSED.format(domain=domain_of(email)),
            {"allowed_domains": allowed, "fields": {"email": DOMAIN_REFUSED.format(domain=domain_of(email))}},
        )


def givable_role(db: Session, auth: Auth, role_id: int | None, *, field: str = "role_id") -> Role:
    """A switched-on role of this workspace that the person may give (the granting rule, 4.4)."""
    role = db.get(Role, role_id) if role_id is not None else None
    if role is None or role.organization_id != auth.org_id or not role.is_active:
        raise validation_error({field: "Pick a role from the list."})
    roles.check_can_give(db, auth, [role])
    return role


def end_sessions(db: Session, organization_id: int, user_id: int, reason: str) -> None:
    """Sign the person out of this workspace only (their other workspaces keep going)."""
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.organization_id == organization_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=clock.now(), revoke_reason=reason)
    )


def snapshot(row: Row) -> dict[str, Any]:
    return {
        "user_id": row.user.id,
        "name": roles.full_name(row.user.first_name, row.user.last_name),
        "email": row.user.email,
        "roles": [r.name for r in row.roles],
        "is_active": row.membership.is_active,
    }


# --- Create user (3.3) ---------------------------------------------------------------------------------------------


def temporary_password(length: int = 16) -> str:
    """Random characters (16, or the workspace's longer minimum) with every kind the password rules count, so
    it always passes them."""
    letters = string.ascii_letters + string.digits + "!@#$%^&*-_"
    while True:
        candidate = "".join(secrets.choice(letters) for _ in range(length))
        if password_problem(candidate, length) is None and any(c in "!@#$%^&*-_" for c in candidate):
            return candidate


def split_name(full: str) -> tuple[str, str]:
    """Full Name splits at the first space into first and last name (3.1.2)."""
    first, _, last = full.strip().partition(" ")
    return first, last.strip()


def _existing_membership(db: Session, organization_id: int, user_id: int) -> Membership | None:
    return db.scalar(
        select(Membership).where(Membership.organization_id == organization_id, Membership.user_id == user_id)
    )


def join(db: Session, organization: Organization, user: User, role: Role, invited_by: int | None) -> Membership:
    """Make (or bring back) a membership holding one role. Raises `already_member` when the person is in the
    workspace already (Active or Sign-in off)."""
    membership = _existing_membership(db, organization.id, user.id)
    if membership is not None and membership.removed_at is None:
        raise ApiError(409, "already_member", ALREADY_MEMBER.format(email=user.email),
                       {"fields": {"email": ALREADY_MEMBER.format(email=user.email)}})  # fmt: skip
    if membership is None:
        membership = Membership(organization_id=organization.id, user_id=user.id, invited_by=invited_by)
        db.add(membership)
        db.flush()
    else:  # a removed member comes back
        membership.removed_at = None
        membership.removed_by = None
        membership.is_active = True
        membership.deactivated_at = None
        membership.deactivated_by = None
        membership.invited_by = invited_by
        membership.joined_at = clock.now()
    db.execute(delete(MembershipRole).where(MembershipRole.membership_id == membership.id))
    db.add(MembershipRole(organization_id=organization.id, membership_id=membership.id, role_id=role.id))
    has_profile = db.scalar(
        select(UserProfile.user_id).where(
            UserProfile.user_id == user.id, UserProfile.organization_id == organization.id
        )
    )
    if has_profile is None:
        db.add(UserProfile(organization_id=organization.id, user_id=user.id))
    db.flush()
    return membership


def create_user(
    db: Session, auth: Auth, *, full_name: str | None, email: str | None, role_id: int | None
) -> tuple[Row, bool, str | None]:
    errors = FieldErrors()
    name = errors.required("full_name", full_name)
    if name is not None and len(name) > 200:
        errors.add("full_name", "Use 200 characters or fewer.")
    address = errors.email("email", email)
    if role_id is None:
        errors.add("role_id", "Pick a role from the list.")
    errors.raise_if_any()
    assert name is not None and address is not None
    check_domain(db, auth.org_id, address)
    role = givable_role(db, auth, role_id)
    organization = auth.organization
    assert organization is not None
    plans.check_limit(db, auth.org_id, "members")  # phase 12

    user = db.scalar(select(User).where(User.email == address))
    password: str | None = None
    new_account = user is None
    if user is None:
        first, last = split_name(name)
        # At least the workspace's minimum length, so the person can sign in with it as given.
        password = temporary_password(max(16, security_settings.min_password_length_for_org(db, organization.id)))
        user = User(email=address, first_name=first, last_name=last, password_hash=hash_password(password))
        db.add(user)
        db.flush()
    join(db, organization, user, role, auth.user.id)
    row = get_row(db, user.id)
    audit.write(db, organization_id=auth.org_id, action="create", entity_type="member", entity_id=user.id,
                after={**snapshot(row), "new_account": new_account})  # fmt: skip
    return row, new_account, password


def notify_added(organization: Organization, user: User, new_account: bool) -> str:
    url = f"{get_settings().workspace_url(organization.slug)}/login"
    send_mail(governance_emails.added_to_workspace(user.email, user.first_name, organization.name, url, new_account))
    return url


# --- Edit (3.1.2) --------------------------------------------------------------------------------------------------


def update_member(
    db: Session,
    auth: Auth,
    row: Row,
    *,
    first_name: str | None,
    last_name: str | None,
    full_name: str | None,
    role_ids: list[int] | None,
    is_active: bool | None,
    fields: set[str],
) -> Row:
    before = snapshot(row)
    errors = FieldErrors()
    if "full_name" in fields:
        name = errors.required("full_name", full_name)
        if name is not None:
            if len(name) > 200:
                errors.add("full_name", "Use 200 characters or fewer.")
            first_name, last_name = split_name(name)
            fields |= {"first_name", "last_name"}
    if "first_name" in fields and "full_name" not in fields:
        first_name = errors.required("first_name", first_name)
    errors.raise_if_any()
    if "first_name" in fields and first_name is not None:
        row.user.first_name = first_name[:100]
    if "last_name" in fields:
        row.user.last_name = (last_name or "").strip()[:100]

    if "role_ids" in fields:
        wanted_ids = sorted(set(role_ids or []))
        if not wanted_ids:
            raise validation_error({"role_ids": "Give them at least one role."})
        wanted = list(db.scalars(select(Role).where(Role.id.in_(wanted_ids))))
        if len(wanted) != len(wanted_ids):
            raise validation_error({"role_ids": "Pick roles from the list."})
        current = {r.id for r in row.roles}
        added = [r for r in wanted if r.id not in current]
        roles.check_can_give(db, auth, added)
        keeps_admin = any(access.is_admin_role(r) for r in wanted)
        if _is_admin(row) and not keeps_admin:
            if row.membership.is_owner:
                raise ApiError(400, "cannot_change_owner", "The workspace owner keeps the admin role.")
            _guard_last_admin(db, row)
        db.execute(delete(MembershipRole).where(MembershipRole.membership_id == row.membership.id))
        db.add_all(
            MembershipRole(organization_id=auth.org_id, membership_id=row.membership.id, role_id=r.id) for r in wanted
        )
        row.roles = sorted(wanted, key=lambda r: (not r.is_system, r.name))

    if "is_active" in fields and is_active is not None and is_active != row.membership.is_active:
        if not is_active:
            if row.user.id == auth.user.id:
                raise ApiError(400, "cannot_change_self", "You can't switch off your own sign-in.")
            if row.membership.is_owner:
                raise ApiError(400, "cannot_change_owner", "The workspace owner can always sign in.")
            _guard_last_admin(db, row)
            row.membership.is_active = False
            row.membership.deactivated_at = clock.now()
            row.membership.deactivated_by = auth.user.id
            end_sessions(db, auth.org_id, row.user.id, "membership_off")
            end_ai_connections(db, auth.org_id, row.user.id)  # sign-in off ends AI connections too (09 4.14)
        else:
            plans.check_limit(db, auth.org_id, "members")  # phase 12: sign-in back on counts again
            row.membership.is_active = True
            row.membership.deactivated_at = None
            row.membership.deactivated_by = None
    db.flush()
    after = snapshot(row)
    if after != before:
        audit.write(db, organization_id=auth.org_id, action="update", entity_type="member", entity_id=row.user.id,
                    before=before, after=after)  # fmt: skip
    return row


# --- Remove (4.6) --------------------------------------------------------------------------------------------------


def end_ai_connections(db: Session, organization_id: int, user_id: int) -> None:
    """Phase 09 (4.14): the member's personal keys and signed-in AI apps in this workspace end (`member_removed`)."""
    from app.mcp.connections import end_for_member  # imported late: the MCP package imports the AI layer

    end_for_member(db, organization_id, user_id)


# Run when a member is removed; phase 09 ends their AI connections.
REMOVAL_HOOKS: list[Any] = [end_ai_connections]


def remove_member(db: Session, auth: Auth, row: Row) -> None:
    if row.user.id == auth.user.id:
        raise ApiError(400, "cannot_remove_self", "You can't remove yourself.")
    if row.membership.is_owner:
        raise ApiError(400, "cannot_remove_owner", "The workspace owner can't be removed.")
    _guard_last_admin(db, row)
    before = snapshot(row)
    now = clock.now()
    row.membership.removed_at = now
    row.membership.removed_by = auth.user.id
    row.membership.is_active = False
    db.execute(delete(MembershipRole).where(MembershipRole.membership_id == row.membership.id))
    end_sessions(db, auth.org_id, row.user.id, "removed")
    db.execute(
        update(Invitation)
        .where(Invitation.email == row.user.email, Invitation.status == "pending")
        .values(status="cancelled", cancelled_at=now, cancelled_by=auth.user.id)
    )
    for hook in REMOVAL_HOOKS:
        hook(db, auth.org_id, row.user.id)
    db.flush()
    audit.write(db, organization_id=auth.org_id, action="remove", entity_type="member", entity_id=row.user.id,
                before=before)  # fmt: skip


# --- Password reset link (3.1.1) -----------------------------------------------------------------------------------


def send_password_reset(db: Session, auth: Auth, row: Row, ip: str | None) -> None:
    """Phase 00's reset email, sent by an admin; at most 3 an hour per member."""
    key = f"member:reset:{auth.org_id}:{row.user.id}"
    r = get_redis()
    count = int(r.incr(key))
    if count == 1:
        r.expire(key, 3600)
    if count > RESETS_PER_HOUR:
        raise ApiError(429, "too_many_attempts", "A reset link was sent 3 times this hour. Try again later.",
                       {"retry_after": max(int(r.ttl(key)), 1)})  # fmt: skip
    token = random_token()
    db.add(
        AuthToken(
            kind="password_reset",
            token_hash=sha256(token),
            user_id=row.user.id,
            organization_id=auth.org_id,
            expires_at=clock.now() + RESET_TTL,
            created_ip=audit.clean_ip(ip),  # test clients send "testclient"
        )
    )
    audit.write(db, organization_id=auth.org_id, action="send_password_reset", entity_type="member",
                entity_id=row.user.id)  # fmt: skip
    db.commit()
    organization = auth.organization
    assert organization is not None
    url = f"{get_settings().workspace_url(organization.slug)}/reset-password#token={token}"
    send_mail(emails.password_reset(row.user.email, row.user.first_name, url))


# --- Check their access (3.1.3) ---------------------------------------------------------------------------


def _reach_reply(db: Session, holder_roles: list[Role], is_full: bool) -> dict[str, Any]:
    """Per kind: "all", or the items reached through the scoped roles that give its read right."""
    if is_full:
        return {kind: "all" for kind in reach.KINDS}
    active = [r for r in holder_roles if r.is_active and not r.is_system]
    rights = {r.id: access.codes_of_roles(db, [r]) for r in active}
    scoped = reach.scope_rows(db, [r.id for r in active])
    out: dict[str, Any] = {}
    for kind in reach.KINDS:
        code = catalogue.code_for(reach.READ_RIGHT[kind])
        giving = [rid for rid, codes in rights.items() if code in codes]
        if not giving:
            out[kind] = []
            continue
        if any(rid not in scoped for rid in giving):
            out[kind] = "all"
            continue
        items: dict[int, str] = {}
        for rid in giving:
            reached = reach.flow(db, scoped[rid])
            for item_id in reached.ids[kind]:
                items.setdefault(item_id, reached.via.get((kind, item_id), f"{kind}:{item_id}"))
        names = {i["resource_id"]: i["name"] for i in reach.describe(db, {kind: set(items)})}
        out[kind] = [{"id": i, "name": names.get(i, f"#{i}"), "via": v} for i, v in sorted(items.items())]
    return out


def policies_covering(db: Session, user_id: int, role_ids: Iterable[int]) -> list[AccessPolicyOut]:
    """Active row and column rules that cover the person: everyone, one of their switched-on roles, or them."""
    ids = list(role_ids)
    targeted = select(SecurityPolicyTarget.policy_id).where(
        or_(
            (SecurityPolicyTarget.target_type == "user") & (SecurityPolicyTarget.target_id == user_id),
            (SecurityPolicyTarget.target_type == "role") & SecurityPolicyTarget.target_id.in_(ids or [-1]),
        )
    )
    found = db.execute(
        select(SecurityPolicy, Dataset.name)
        .join(Dataset, Dataset.id == SecurityPolicy.dataset_id)
        .where(
            SecurityPolicy.status == "active",
            or_(SecurityPolicy.applies_to_everyone.is_(True), SecurityPolicy.id.in_(targeted)),
        )
        .order_by(Dataset.name, SecurityPolicy.name)
    )
    return [
        AccessPolicyOut(
            id=p.id,
            name=p.name,
            dataset_id=p.dataset_id,
            dataset_name=name,
            policy_type=p.policy_type,
            condition=p.condition,
            hidden_columns=p.hidden_columns,
            is_valid=p.is_valid,
        )
        for p, name in found
    ]


def access_of(db: Session, auth: Auth, row: Row) -> MemberAccessOut:
    is_admin = _is_admin(row)
    is_full = row.membership.is_owner or is_admin
    off = auth.access.off
    from_roles: dict[str, list[int]] = {}
    if is_full:
        admin_ids = [r.id for r in row.roles if access.is_admin_role(r)] or []
        for code in catalogue.all_codes():
            from_roles[code] = admin_ids
    else:
        for role in row.roles:
            if not role.is_active or role.is_system:
                continue
            for code in access.codes_of_roles(db, [role]):
                from_roles.setdefault(code, []).append(role.id)
    # In catalogue order, so the reply reads like the role editor.
    permissions = [
        AccessPermissionOut(
            key=p.key,
            code=p.code,
            from_roles=from_roles[p.code],
            workspace_off=p.submodule in off,
            plan_off=p.code in auth.access.plan_off,
        )
        for p in catalogue.PERMISSIONS
        if p.code in from_roles
    ]
    return MemberAccessOut(
        roles=[MemberAccessRoleOut(id=r.id, name=r.name, is_active=r.is_active) for r in row.roles],
        is_owner=row.membership.is_owner,
        is_admin=is_admin,
        permissions=permissions,
        reach=_reach_reply(db, row.roles, is_full),
        policies=policies_covering(db, row.user.id, [r.id for r in row.roles if r.is_active]),
    )


# --- Export (3.1.4) ------------------------------------------------------------------------------------------------


def export_csv(db: Session, auth: Auth, found: list[Row], invites: list[dict[str, Any]]) -> str:
    """UTF-8 with a BOM (Excel opens it right), one row per member and pending invite."""
    out = io.StringIO()
    out.write("\ufeff")
    writer = csv.writer(out)
    writer.writerow(["Name", "Email", "Roles", "Status", "Joined", "Last seen", "Two-step sign-in"])
    for row in found:
        writer.writerow(
            [
                roles.full_name(row.user.first_name, row.user.last_name),
                row.user.email,
                ", ".join(r.name for r in row.roles),
                "Active" if row.membership.is_active else "Sign-in off",
                row.membership.joined_at.date().isoformat(),
                row.membership.last_seen_at.date().isoformat() if row.membership.last_seen_at else "",
                "On" if row.two_step else "Off",
            ]
        )
    for invite in invites:
        writer.writerow(
            [
                "",
                invite["email"],
                invite["role"] or MEMBER_ROLE,
                invite["status"].capitalize(),
                invite["created_at"].date().isoformat(),
                "",
                "",
            ]
        )
    audit.write(db, organization_id=auth.org_id, action="export", entity_type="member",
                after={"members": len(found), "invites": len(invites)})  # fmt: skip
    return out.getvalue()


def count_members(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Membership).where(Membership.removed_at.is_(None))) or 0)
