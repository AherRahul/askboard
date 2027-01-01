"""Effective access (plan 07 section 4.3): which rights a person or a role holds right now.

1. Owner, or holder of the admin role: every right in the catalogue. Otherwise the union of the rights of
   their switched-on roles (switched-off roles are left out when the membership is loaded).
2. Minus the rights of every part the workspace switched off (4.14), owners and admins included.
3. Minus the rights the workspace's plan doesn't include (phase 12, `PLAN_FEATURE_RIGHTS`), owners and admins
   included; they show `plan_off` in GET /permissions and answer 403 `plan_feature`.

It is worked out on every request from three small queries (roles were loaded with the membership, then
role_permissions and the feature switches), so a change counts at once on the next API call, and at the next
page load or session refresh in the browser.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.permissions import ADMIN_ROLE, ALL_PERMISSIONS
from app.governance import catalogue
from app.models import Role, RolePermission, WorkspaceFeatureSwitch


@dataclass(frozen=True)
class Access:
    codes: frozenset[str]
    is_owner: bool = False
    is_admin: bool = False
    role_ids: tuple[int, ...] = ()
    # Parts the workspace switched off ("sqllab.query_history"): their rights are gone for everyone.
    off: frozenset[str] = field(default_factory=frozenset)
    # Rights the plan takes away (phase 12): session codes, gone for everyone too.
    plan_off: frozenset[str] = field(default_factory=frozenset)

    def can(self, code: str) -> bool:
        return catalogue.code_for(code) in self.codes


NONE = Access(codes=frozenset())


def is_admin_role(role: Role) -> bool:
    return role.is_system and role.name == ADMIN_ROLE


def switched_off(db: Session, organization_id: int) -> frozenset[str]:
    """The parts switched off in this workspace. Essentials never are, whatever a row says."""
    rows = db.scalars(
        select(WorkspaceFeatureSwitch.place).where(
            WorkspaceFeatureSwitch.organization_id == organization_id, WorkspaceFeatureSwitch.is_on.is_(False)
        )
    )
    return frozenset(p for p in rows if not catalogue.is_essential(p))


def codes_of_roles(db: Session, roles: Iterable[Role]) -> frozenset[str]:
    """The union of what these roles give, before feature switches: admin gives everything."""
    roles = list(roles)
    if any(is_admin_role(r) for r in roles):
        return frozenset(ALL_PERMISSIONS)
    custom = [r.id for r in roles if not r.is_system and r.is_active]
    if not custom:
        return frozenset()
    ids = db.scalars(
        select(RolePermission.permission_id)
        .where(RolePermission.role_id.in_(custom))
        .execution_options(skip_org_scope=True)  # the role ids were already read in this organization
    )
    found = (catalogue.by_id(i) for i in set(ids))
    return frozenset(p.code for p in found if p is not None)


def without_off(codes: frozenset[str], off: frozenset[str]) -> frozenset[str]:
    if not off:
        return codes
    return frozenset(c for c in codes if (p := catalogue.by_code(c)) is None or p.submodule not in off)


def plan_off(db: Session, organization_id: int) -> frozenset[str]:
    """The rights the workspace's plan doesn't include (phase 12; read through the cached plan state)."""
    from app.plans import service as plans  # imported late: the plan service reads models that import this one

    return plans.plan_off_codes(db, organization_id)


def for_membership(db: Session, organization_id: int, roles: list[Role], is_owner: bool) -> Access:
    off = switched_off(db, organization_id)
    by_plan = plan_off(db, organization_id)
    is_admin = any(is_admin_role(r) for r in roles)
    base = frozenset(ALL_PERMISSIONS) if is_owner else codes_of_roles(db, roles)
    return Access(
        codes=without_off(base, off) - by_plan,
        is_owner=is_owner,
        is_admin=is_admin,
        role_ids=tuple(r.id for r in roles),
        off=off,
        plan_off=by_plan,
    )


def role_codes(role: Role) -> frozenset[str]:
    """What a public link, embed or TV that sees as this role may do (phase 06): the role's rights minus the
    workspace's switched-off parts and the rights its plan doesn't include. A switched-off role gives nothing."""
    if not role.is_active:
        return frozenset()
    db = object_session(role)
    if db is None:  # a detached role: only the admin answer is known without the database
        return frozenset(ALL_PERMISSIONS) if is_admin_role(role) else frozenset()
    codes = without_off(codes_of_roles(db, [role]), switched_off(db, role.organization_id))
    return codes - plan_off(db, role.organization_id)


def feature_name(code: str) -> str | None:
    """The part a right belongs to, for "An admin has switched {Feature} off for this workspace." """
    p = catalogue.by_code(code)
    if p is None:
        return None
    return catalogue.submodules_by_place()[p.submodule].name
