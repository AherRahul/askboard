"""Make Omkar Deshpande, the senior data engineer, a second admin of Paylark Finance (sample data, local only).

Kabir Malhotra is the workspace owner and the founder signs in as Kabir in the browser. Askboard keeps one
signed-in device per person, so the build scripts never sign in as Kabir: admin-only work is done as Omkar, who
runs the data platform with Kabir, as a real company would set it up.

Adds the workspace's built-in admin role to Omkar's membership (keeping Data Engineering), the same row the
Team & roles page writes. Run it once after `build.py people`, before any other step:

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/second_admin.py
"""

from __future__ import annotations

from sqlalchemy import select

from app.db import new_session
from app.models import Membership, MembershipRole, Role, User

ORG_ID = 42  # Paylark Finance
SECOND_ADMIN = "omkar.deshpande@paylark.example"


def main() -> None:
    with new_session() as db:
        db.info["organization_id"] = ORG_ID
        user = db.scalar(select(User).where(User.email == SECOND_ADMIN))
        assert user is not None, "run build.py people first"
        membership = db.scalar(
            select(Membership).where(Membership.organization_id == ORG_ID, Membership.user_id == user.id)
        )
        role = db.scalar(
            select(Role).where(Role.organization_id == ORG_ID, Role.is_system.is_(True), Role.name.ilike("admin"))
        )
        assert membership is not None and role is not None
        have = db.scalar(
            select(MembershipRole).where(
                MembershipRole.membership_id == membership.id, MembershipRole.role_id == role.id
            )
        )
        if have is None:
            db.add(MembershipRole(organization_id=ORG_ID, membership_id=membership.id, role_id=role.id))
            db.commit()
            print("Omkar Deshpande is now an admin too")
        else:
            print("Omkar Deshpande is already an admin")


if __name__ == "__main__":
    main()
