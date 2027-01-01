"""Who can open a dashboard, and the People tab (plan 06 sections 3.2, 4.1 and 6.1).

A member opens a dashboard when their role holds `dashboards.read` and any of: they own it, they were added
on the People tab, or their role reaches it (role scopes are phase 07; until then a role with the read
permission reaches every dashboard). They edit with `dashboards.manage` and the same three ways in.
Adding someone never grants a permission their role lacks: the dialog says so, and the API refuses.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.envelope import ApiError
from app.models import Dashboard, Membership, MembershipRole, Role, Share, User
from app.sharing import policy

LEVELS = ("view", "edit")
CANDIDATES = 5

NOT_A_MEMBER = "No one in this workspace matches. Invite them from Members first."
ROLE_CANNOT_OPEN = "{name}'s role can't open boards. Assign them a role that can, then try again."
ROLE_CANNOT_EDIT = "{name} can only view: their role can't edit boards."
CANNOT_REMOVE_OWNER = "The owner always has access."
IS_OWNER = "{name} owns this board."
TOO_MANY = "A board can be shared with up to 200 people."
LEVEL_UNKNOWN = "Choose Can view or Can edit."


def _name(user: User) -> str:
    return f"{user.first_name} {user.last_name}".strip() or user.email


def _member_roles(db: Session, user_ids: list[int]) -> dict[int, list[Role]]:
    """Each active member's roles in this workspace (people who left have none)."""
    out: dict[int, list[Role]] = {i: [] for i in user_ids}
    if not user_ids:
        return out
    rows = db.execute(
        select(Membership.user_id, Role)
        .join(MembershipRole, MembershipRole.membership_id == Membership.id)
        .join(Role, Role.id == MembershipRole.role_id)
        .where(Membership.user_id.in_(user_ids), Membership.is_active.is_(True), Role.is_active.is_(True))
    )
    for user_id, role in rows:
        out[user_id].append(role)
    return out


def _abilities(roles: list[Role]) -> tuple[bool, bool]:
    return any(policy.role_can_open(r) for r in roles), any(policy.role_can_edit(r) for r in roles)


def person_out(user: User, roles: list[Role], level: str | None) -> dict[str, Any]:
    can_open, can_edit = _abilities(roles)
    return {
        "user_id": user.id,
        "name": _name(user),
        "email": user.email,
        "level": level,
        "roles": [r.name for r in roles],
        "role_can_open": can_open,
        "role_can_edit": can_edit,
    }


def access_out(db: Session, row: Dashboard) -> dict[str, Any]:
    shares = list(
        db.scalars(
            select(Share)
            .where(Share.object_type == "dashboard", Share.object_id == row.id)
            .order_by(Share.created_at, Share.id)
        )
    )
    user_ids = [s.user_id for s in shares if s.user_id is not None]
    owner_id = row.created_by
    ids = [*user_ids, *([owner_id] if owner_id else [])]
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
    roles = _member_roles(db, ids)
    role_rows = {r.id: r for r in db.scalars(select(Role))}
    owner = users.get(owner_id) if owner_id else None
    return {
        "owner": person_out(owner, roles.get(owner.id, []), "owner") if owner else None,
        "users": [
            person_out(users[s.user_id], roles.get(s.user_id, []), s.level)
            for s in shares
            if s.user_id is not None and s.user_id in users
        ],
        "roles": [
            {"role_id": s.role_id, "name": role_rows[s.role_id].name, "level": s.level}
            for s in shares
            if s.role_id is not None and s.role_id in role_rows
        ],
        # Roles that reach every dashboard (phase 07 narrows this with role scopes).
        "inherited": [
            {"role_id": r.id, "name": r.name, "level": "edit" if policy.role_can_edit(r) else "view"}
            for r in policy.roles(db)
            if policy.role_can_open(r)
        ],
    }


def candidates(db: Session, row: Dashboard, q: str) -> list[dict[str, Any]]:
    """Up to 5 active members matching a name or email, with what their role allows and their current level."""
    text = q.strip().lower()
    stmt = select(User).join(Membership, Membership.user_id == User.id).where(Membership.is_active.is_(True))
    if text:
        pattern = f"%{text.replace('%', r'\%').replace('_', r'\_')}%"
        full = func.lower(func.concat(User.first_name, " ", User.last_name))
        stmt = stmt.where(or_(full.like(pattern), func.lower(User.email).like(pattern)))
    users = list(db.scalars(stmt.order_by(func.lower(User.first_name), User.id).limit(CANDIDATES)))
    roles = _member_roles(db, [u.id for u in users])
    levels = dict(
        db.execute(
            select(Share.user_id, Share.level).where(
                Share.object_type == "dashboard", Share.object_id == row.id, Share.user_id.is_not(None)
            )
        ).all()
    )
    out = []
    for user in users:
        level = "owner" if user.id == row.created_by else levels.get(user.id)
        out.append(person_out(user, roles.get(user.id, []), level))
    return out


def _member(db: Session, user_id: int) -> User:
    user = db.scalar(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(User.id == user_id, Membership.is_active.is_(True))
    )
    if user is None:
        raise ApiError(404, "not_found", NOT_A_MEMBER)
    return user


def grant(db: Session, row: Dashboard, actor_id: int, user_id: int, level: str) -> dict[str, Any]:
    if level not in LEVELS:
        raise ApiError(422, "level_invalid", LEVEL_UNKNOWN)
    user = _member(db, user_id)
    name = _name(user)
    if user.id == row.created_by:
        raise ApiError(422, "is_owner", IS_OWNER.format(name=name))
    roles = _member_roles(db, [user.id])[user.id]
    can_open, can_edit = _abilities(roles)
    if not can_open:
        raise ApiError(
            422, "role_cannot_open", ROLE_CANNOT_OPEN.format(name=name), {"role": ", ".join(r.name for r in roles)}
        )
    if level == "edit" and not can_edit:
        raise ApiError(422, "role_cannot_edit", ROLE_CANNOT_EDIT.format(name=name))
    share = db.scalar(
        select(Share).where(Share.object_type == "dashboard", Share.object_id == row.id, Share.user_id == user.id)
    )
    if share is None:
        count = db.scalar(
            select(func.count()).select_from(Share).where(Share.object_type == "dashboard", Share.object_id == row.id)
        )
        if (count or 0) >= policy.LIMITS["people"]:
            raise ApiError(422, "too_many_people", TOO_MANY)
        share = Share(
            organization_id=row.organization_id, object_id=row.id, user_id=user.id, level=level, created_by=actor_id
        )
        db.add(share)
        event = "dashboard.access_granted"
    else:
        share.level = level
        event = "dashboard.access_changed"
    db.commit()
    audit.record(
        event, organization_id=row.organization_id, actor_id=actor_id, dashboard_id=row.id, user_id=user.id,
        level=level,
    )  # fmt: skip
    return person_out(user, roles, level)


def remove(db: Session, row: Dashboard, actor_id: int, user_id: int) -> None:
    if user_id == row.created_by:
        raise ApiError(409, "cannot_remove_owner", CANNOT_REMOVE_OWNER)
    share = db.scalar(
        select(Share).where(Share.object_type == "dashboard", Share.object_id == row.id, Share.user_id == user_id)
    )
    if share is None:
        return
    db.delete(share)
    db.commit()
    audit.record(
        "dashboard.access_removed", organization_id=row.organization_id, actor_id=actor_id, dashboard_id=row.id,
        user_id=user_id,
    )  # fmt: skip


def can_open(db: Session, row: Dashboard, user_id: int, permissions: list[str]) -> bool:
    """The resolver of 4.1 (role scopes arrive with phase 07, so a role with the read permission reaches all)."""
    if policy.OPEN not in permissions:
        return False
    return True if row.created_by == user_id else _role_reaches(row, permissions) or _shared(db, row, user_id)


def can_edit(db: Session, row: Dashboard, user_id: int, permissions: list[str]) -> bool:
    if policy.EDIT not in permissions:
        return False
    if row.created_by == user_id or _role_reaches(row, permissions):
        return True
    return _shared(db, row, user_id, level="edit")


def _role_reaches(row: Dashboard, permissions: list[str]) -> bool:
    return True  # phase 07: role scopes


def _shared(db: Session, row: Dashboard, user_id: int, level: str | None = None) -> bool:
    stmt = select(Share.id).where(Share.object_type == "dashboard", Share.object_id == row.id, Share.user_id == user_id)
    if level is not None:
        stmt = stmt.where(Share.level == level)
    return db.scalar(stmt.limit(1)) is not None
