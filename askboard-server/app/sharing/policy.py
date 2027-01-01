"""What roles may do, workspace switches and limits for sharing (plan 06 sections 4.1, 4.3 and 4.10).

Phase 07 filled in custom roles, the feature switches and row rules; phase 12 brings the plan limits.
Everything that depends on those answers asks here.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, select
from sqlalchemy.orm import Session, object_session

from app.core.permissions import ADMIN_ROLE, MEMBER_ROLE
from app.governance import access
from app.models import Role

OPEN = "dashboards.read"
EDIT = "dashboards.manage"

LIMITS: dict[str, int] = {
    "people": 200,  # people added per dashboard
    "public": 20,  # public links per dashboard
    "embed": 20,  # embeds per dashboard
    "tv_screens": 5,  # TV screens per workspace (by plan, phase 12)
    "tv_dashboards": 20,  # dashboards per TV
}
MAX_EXPIRY_DAYS = 365


def role_codes(role: Role) -> frozenset[str]:
    """What a link, embed or TV seeing as this role may do: its rights minus switched-off parts (phase 07)."""
    return access.role_codes(role)


def role_can_open(role: Role) -> bool:
    return OPEN in role_codes(role)


def role_can_edit(role: Role) -> bool:
    return EDIT in role_codes(role)


def row_rules(role: Role) -> list[dict[str, Any]]:
    """A role's row rules (phase 07); links and embeds show them next to the role's name."""
    db = object_session(role)
    if db is None:
        return []
    # Imported here: the policies package imports the data layer, which imports sharing in turn.
    from app.governance.policies import enforce

    return enforce.role_rules(db, role)


def roles(db: Session) -> list[Role]:
    """The workspace's active roles: admin, member, then custom roles A to Z."""
    order = case((Role.name == ADMIN_ROLE, 0), (Role.name == MEMBER_ROLE, 1), else_=2)
    return list(db.scalars(select(Role).where(Role.is_active.is_(True)).order_by(order, Role.name, Role.id)))


def default_role(db: Session) -> Role | None:
    """The role a new link or embed starts with: admin."""
    return next((r for r in roles(db) if r.is_system and r.name == ADMIN_ROLE), None)


# The plan feature behind each sharing switch (phase 12, 4.5). TV screens aren't a plan feature.
PLAN_FEATURES = {"public_links": "service.public_links", "embeds": "service.embedding"}


def feature_on(db: Session, feature: str) -> bool:
    """Sharing switches: "public_links", "embeds", "tv_screens". Links and embeds need their plan feature (phase
    12); turning it off keeps every link stored, and they open again once the plan has it."""
    from app.plans import service as plans  # imported late: the plan service reads models that import this one

    plan_feature = PLAN_FEATURES.get(feature)
    organization_id = db.info.get("organization_id")
    if plan_feature is None or organization_id is None:
        return True
    return plans.feature_enabled(db, int(organization_id), plan_feature)


def max_expiry_days(db: Session) -> int:
    return MAX_EXPIRY_DAYS
