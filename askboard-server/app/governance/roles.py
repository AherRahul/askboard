"""Roles: the list, one role, its rights and scopes, and the rules for changing them (plan 07 4.1, 4.4, 6.5).

- Built-in roles (admin, member) can be given to members, never changed; their names are reserved.
- The granting rule (4.4): a role can only be given, or a right added to one, by someone who holds every
  right in it. Owners and admins hold everything, so it never stops them. Scopes are not part of the check.
- A role that public links, embeds or TV screens see as (phase 06) can't be deleted.
- Roles aren't audited by the automatic flush hooks: each write here records one entry with `audit.write`.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.envelope import ApiError, not_found, validation_error
from app.core.permissions import ADMIN_ROLE, MEMBER_ROLE
from app.governance import access, catalogue, reach
from app.governance.schemas import (
    HolderOut,
    PersonRef,
    RoleDetailOut,
    RoleOut,
    ScopeItemOut,
)
from app.models import (
    Membership,
    MembershipRole,
    Role,
    RolePermission,
    RoleScope,
    SecurityPolicyTarget,
    ShareLink,
    TvScreen,
    User,
)
from app.plans import service as plans

if TYPE_CHECKING:
    from app.api.deps import Auth

RESERVED = {ADMIN_ROLE, MEMBER_ROLE}
NAME_TAKEN = "A role with this name already exists."
IS_SYSTEM = "A built-in role can be given to members, not changed."
CANNOT_GRANT = "You can only give rights you hold yourself."
IN_USE = "Public links, embeds or TV screens see as this role. Pick another role for them first."
NAME_MAX = 80
DESCRIPTION_MAX = 300


# --- Small lookups -------------------------------------------------------------------------------------------------


def full_name(first: str | None, last: str | None) -> str:
    return f"{first or ''} {last or ''}".strip()


def people(db: Session, ids: Iterable[int | None]) -> dict[int, PersonRef]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = db.execute(
        select(User.id, User.first_name, User.last_name)
        .where(User.id.in_(wanted))
        .execution_options(skip_org_scope=True)  # users are global; the ids came from this workspace's rows
    )
    return {i: PersonRef(id=i, name=full_name(f, ln)) for i, f, ln in rows}


def get_role(db: Session, role_id: int) -> Role:
    role = db.get(Role, role_id)
    if role is None or role.organization_id != db.info.get("organization_id"):
        raise not_found()
    return role


def permission_ids_of(db: Session, role_ids: Iterable[int]) -> dict[int, list[int]]:
    found: dict[int, list[int]] = {}
    ids = list(role_ids)
    if not ids:
        return found
    for role_id, permission_id in db.execute(
        select(RolePermission.role_id, RolePermission.permission_id)
        .where(RolePermission.role_id.in_(ids))
        .order_by(RolePermission.permission_id)
    ):
        found.setdefault(role_id, []).append(int(permission_id))
    return found


def holder_counts(db: Session, role_ids: Iterable[int]) -> dict[int, int]:
    """Members (not removed) holding each role; sign-in-off members still hold it."""
    ids = list(role_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(MembershipRole.role_id, func.count())
        .join(Membership, Membership.id == MembershipRole.membership_id)
        .where(MembershipRole.role_id.in_(ids), Membership.removed_at.is_(None))
        .group_by(MembershipRole.role_id)
    )
    return {int(r): int(c) for r, c in rows}


def links_using(db: Session, role_id: int) -> int:
    """Live public links and embeds plus TV screens that see as this role (phase 06)."""
    links = db.scalar(
        select(func.count()).select_from(ShareLink).where(ShareLink.role_id == role_id, ShareLink.replaced_at.is_(None))
    )
    tvs = db.scalar(select(func.count()).select_from(TvScreen).where(TvScreen.role_id == role_id))
    return int(links or 0) + int(tvs or 0)


def _off_modules(role_ids: list[int], off: frozenset[str]) -> list[str]:
    """Module names of the switched-off parts the role's rights belong to, in catalogue order."""
    if not off:
        return []
    parts = {catalogue.by_id(i).submodule for i in role_ids if catalogue.by_id(i) is not None}  # type: ignore[union-attr]
    hit = {p.split(".", 1)[0] for p in parts & off}
    return [m.name for m in catalogue.ordered_modules() if m.key in hit]


def warnings_for(db: Session, role: Role, permission_ids: list[int], off: frozenset[str], scoped: Any) -> list[str]:
    if role.is_system:
        return []
    out: list[str] = []
    modules = _off_modules(permission_ids, off)
    if modules:
        out.append(f"Gives rights the workspace has switched off: {', '.join(modules)}.")
    if scoped and reach.has_missing(db, scoped):
        out.append(reach.DELETED_SCOPE)
    return out


def _sort_key(role: Role) -> tuple[int, int, str]:
    """Built-in roles first (admin, then member), then custom roles by name (3.6)."""
    if role.is_system:
        return (0, 0 if role.name == ADMIN_ROLE else 1, role.name)
    return (1, 0, role.name.lower())


# --- Replies -------------------------------------------------------------------------------------------------------


def role_items(db: Session, roles: list[Role], *, with_counts: bool, off: frozenset[str]) -> list[RoleOut]:
    ids = [r.id for r in roles]
    perms = permission_ids_of(db, ids)
    holders = holder_counts(db, ids) if with_counts else {}
    scopes = reach.scope_rows(db, ids)
    creators = people(db, (r.created_by for r in roles))
    out = []
    for role in roles:
        permission_ids = perms.get(role.id, [])
        out.append(
            RoleOut(
                id=role.id,
                name=role.name,
                description=role.description,
                is_system=role.is_system,
                is_active=role.is_active,
                permission_count=len(permission_ids) if with_counts else None,
                user_count=holders.get(role.id, 0) if with_counts else None,
                scope_summary=reach.summary(scopes.get(role.id)),
                created_by=creators.get(role.created_by) if role.created_by else None,
                created_at=role.created_at,
                updated_at=role.updated_at,
                warnings=warnings_for(db, role, permission_ids, off, scopes.get(role.id)),
            )
        )
    return out


def list_roles(db: Session, auth: Auth, *, q: str, is_active: bool | None) -> list[RoleOut]:
    stmt = select(Role)
    if is_active is not None:
        stmt = stmt.where(Role.is_active.is_(is_active))
    text = q.strip().lower()
    roles = [r for r in db.scalars(stmt) if not text or text in r.name.lower() or text in (r.description or "").lower()]
    roles.sort(key=_sort_key)
    with_counts = auth.can("roles.read") or auth.can("members.read")
    return role_items(db, roles, with_counts=with_counts, off=auth.access.off)


def role_detail(db: Session, auth: Auth, role: Role) -> RoleDetailOut:
    item = role_items(db, [role], with_counts=True, off=auth.access.off)[0]
    scoped = reach.scope_rows(db, [role.id]).get(role.id)
    holders = db.execute(
        select(User.id, User.first_name, User.last_name, User.email)
        .join(Membership, Membership.user_id == User.id)
        .join(MembershipRole, MembershipRole.membership_id == Membership.id)
        .where(MembershipRole.role_id == role.id, Membership.removed_at.is_(None))
        .order_by(User.first_name, User.last_name, User.id)
    )
    return RoleDetailOut(
        **item.model_dump(),
        permission_ids=permission_ids_of(db, [role.id]).get(role.id, []),
        scopes=[ScopeItemOut(**s) for s in reach.describe(db, scoped or {})],
        holders=[HolderOut(id=i, name=full_name(f, ln), email=e) for i, f, ln, e in holders],
        used_by_links=links_using(db, role.id),
    )


def snapshot(db: Session, role: Role) -> dict[str, Any]:
    """What an audit entry keeps of a role: its fields, its rights (catalogue keys) and its scopes."""
    ids = permission_ids_of(db, [role.id]).get(role.id, [])
    scoped = reach.scope_rows(db, [role.id]).get(role.id) or {}
    return {
        "id": role.id,
        "name": role.name,
        "description": role.description,
        "is_active": role.is_active,
        "permissions": [p.key for i in ids if (p := catalogue.by_id(i)) is not None],
        "scopes": {kind: sorted(v) for kind, v in scoped.items() if v},
    }


# --- The granting rule (4.4) ---------------------------------------------------------------------------------------


def held_codes(db: Session, auth: Auth) -> frozenset[str] | None:
    """The rights this person may give: None for owners and admins (everything), otherwise their roles' rights.
    Switched-off parts don't stop a grant: roles keep their rights while a part is off (4.14)."""
    if auth.access.is_owner or auth.access.is_admin:
        return None
    roles = list(db.scalars(select(Role).where(Role.id.in_(auth.access.role_ids)))) if auth.access.role_ids else []
    return access.codes_of_roles(db, roles)


def check_grant(db: Session, auth: Auth, codes: Iterable[str]) -> None:
    held = held_codes(db, auth)
    if held is None:
        return
    missing = sorted({c for c in codes if c not in held})
    if missing:
        keys = [p.key for c in missing if (p := catalogue.by_code(c)) is not None]
        raise ApiError(403, "cannot_grant", CANNOT_GRANT, {"permissions": keys})


def role_grant_codes(db: Session, role: Role) -> frozenset[str]:
    """Everything a role gives, for the granting rule when it's handed to a member. Admin gives everything."""
    if access.is_admin_role(role):
        return frozenset(catalogue.all_codes())
    ids = permission_ids_of(db, [role.id]).get(role.id, [])
    return frozenset(p.code for i in ids if (p := catalogue.by_id(i)) is not None)


def check_can_give(db: Session, auth: Auth, roles: Iterable[Role]) -> None:
    codes: set[str] = set()
    for role in roles:
        codes |= role_grant_codes(db, role)
    check_grant(db, auth, codes)


# --- Writes --------------------------------------------------------------------------------------------------------


def _clean_name(db: Session, name: str | None, *, current: Role | None = None) -> str:
    text = (name or "").strip()
    if not text:
        raise validation_error({"name": "This field is required."})
    if len(text) < 2:
        raise validation_error({"name": "Use at least 2 characters."})
    if len(text) > NAME_MAX:
        raise validation_error({"name": f"Use {NAME_MAX} characters or fewer."})
    if text.lower() in RESERVED:
        raise ApiError(409, "role_name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
    clash = db.scalar(select(Role.id).where(func.lower(Role.name) == text.lower()))
    if clash is not None and (current is None or clash != current.id):
        raise ApiError(409, "role_name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
    return text


def _clean_description(text: str | None) -> str | None:
    value = (text or "").strip()
    if len(value) > DESCRIPTION_MAX:
        raise validation_error({"description": f"Use {DESCRIPTION_MAX} characters or fewer."})
    return value or None


def _clean_permissions(ids: list[int] | None) -> list[int]:
    wanted = sorted(set(ids or []))
    if any(catalogue.by_id(i) is None for i in wanted):
        raise validation_error({"permission_ids": "Pick rights from the list."})
    return wanted


def _codes(ids: Iterable[int]) -> set[str]:
    return {p.code for i in ids if (p := catalogue.by_id(i)) is not None}


def _set_permissions(db: Session, role: Role, ids: list[int]) -> None:
    db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    db.add_all(RolePermission(organization_id=role.organization_id, role_id=role.id, permission_id=i) for i in ids)
    db.flush()


def create_role(
    db: Session, auth: Auth, *, name: str | None, description: str | None, ids: list[int] | None, active: bool | None
) -> Role:
    clean = _clean_name(db, name)
    wanted = _clean_permissions(ids)
    check_grant(db, auth, _codes(wanted))
    plans.check_limit(db, auth.org_id, "roles")  # phase 12: custom roles, active or not
    role = Role(
        organization_id=auth.org_id,
        name=clean,
        description=_clean_description(description),
        is_system=False,
        is_active=True if active is None else active,
        created_by=auth.user.id,
        updated_by=auth.user.id,
    )
    db.add(role)
    db.flush()
    _set_permissions(db, role, wanted)
    audit.write(db, organization_id=auth.org_id, action="create", entity_type="role", entity_id=role.id,
                after=snapshot(db, role))  # fmt: skip
    return role


def update_role(
    db: Session, auth: Auth, role: Role, *, name: str | None, description: str | None, active: bool | None,
    fields: set[str],
) -> Role:  # fmt: skip
    if role.is_system:
        raise ApiError(400, "role_is_system", IS_SYSTEM)
    before = snapshot(db, role)
    if "name" in fields:
        role.name = _clean_name(db, name, current=role)
    if "description" in fields:
        role.description = _clean_description(description)
    if "is_active" in fields and active is not None:
        role.is_active = active
    role.updated_by = auth.user.id
    db.flush()
    after = snapshot(db, role)
    if after != before:
        audit.write(db, organization_id=auth.org_id, action="update", entity_type="role", entity_id=role.id,
                    before=before, after=after)  # fmt: skip
    return role


def replace_permissions(db: Session, auth: Auth, role: Role, ids: list[int] | None) -> Role:
    if role.is_system:
        raise ApiError(400, "role_is_system", IS_SYSTEM)
    wanted = _clean_permissions(ids)
    current = permission_ids_of(db, [role.id]).get(role.id, [])
    # Only added rights are checked: taking a right away needs nothing more than roles.manage.
    check_grant(db, auth, _codes(set(wanted) - set(current)))
    if wanted == current:
        return role
    before = snapshot(db, role)
    _set_permissions(db, role, wanted)
    role.updated_by = auth.user.id
    db.flush()
    audit.write(db, organization_id=auth.org_id, action="update", entity_type="role", entity_id=role.id,
                before=before, after=snapshot(db, role))  # fmt: skip
    return role


def delete_role(db: Session, auth: Auth, role: Role) -> None:
    if role.is_system:
        raise ApiError(400, "role_is_system", IS_SYSTEM)
    links = links_using(db, role.id)
    if links:
        raise ApiError(409, "role_in_use", IN_USE, {"links": links})
    before = snapshot(db, role)
    # Holders keep their other roles (membership_roles cascade); policy targets naming the role go too.
    db.execute(
        delete(SecurityPolicyTarget).where(
            SecurityPolicyTarget.target_type == "role", SecurityPolicyTarget.target_id == role.id
        )
    )
    db.delete(role)
    db.flush()
    audit.write(db, organization_id=auth.org_id, action="delete", entity_type="role", entity_id=before["id"],
                before=before)  # fmt: skip


# --- Scopes (3.9, 6.5) ---------------------------------------------------------------------------------------------


def scopes_reply(db: Session, role: Role) -> dict[str, Any]:
    scoped = reach.scope_rows(db, [role.id]).get(role.id)
    if not scoped:
        return {"mode": "all", "items": [], "reached_through": []}
    reached = reach.flow(db, scoped)
    through = [
        {"resource_type": kind, "resource_id": item_id, "via": via}
        for (kind, item_id), via in sorted(reached.via.items())
    ]
    return {"mode": "only", "items": reach.describe(db, scoped), "reached_through": through}


def replace_scopes(
    db: Session, auth: Auth, role: Role, mode: str | None, items: list[tuple[str | None, int | None]]
) -> None:
    if role.is_system:
        raise ApiError(400, "role_is_system", IS_SYSTEM)
    if mode not in ("all", "only"):
        raise validation_error({"mode": "Choose Everything or Only these."})
    wanted: set[tuple[str, int]] = set()
    if mode == "only":
        for kind, item_id in items:
            if kind not in reach.KINDS or item_id is None or not reach.exists(db, kind, item_id):
                raise validation_error({"items": "Pick items that exist in this workspace."})
            wanted.add((kind, item_id))
        if not wanted:
            raise validation_error({"items": "Pick at least one item, or choose Everything."})
    before = snapshot(db, role)
    db.execute(delete(RoleScope).where(RoleScope.role_id == role.id))
    db.add_all(
        RoleScope(organization_id=role.organization_id, role_id=role.id, resource_type=kind, resource_id=item_id)
        for kind, item_id in sorted(wanted)
    )
    role.updated_by = auth.user.id
    db.flush()
    after = snapshot(db, role)
    if after != before:
        audit.write(db, organization_id=auth.org_id, action="update", entity_type="role", entity_id=role.id,
                    before=before, after=after)  # fmt: skip
