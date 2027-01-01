"""Make Neeraj Pawar, the analytics engineer who runs the data platform with Sana, a second admin of Quillstack
(sample data, local only).

Sana Qureshi owns the workspace and the founder signs in as Sana in the browser. Askboard keeps one signed-in
device per person, so the build scripts never sign in as Sana: admin-only work is done as Neeraj, as a real company
would set it up. This adds the workspace's built-in admin role to Neeraj's membership (keeping RevOps & Data
Engineering), the same row the Team & roles page writes. Run it once after `build.py people`:

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/quillstack/second_admin.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select

from app.db import new_session
from app.models import Membership, MembershipRole, Role, User

sys.path.insert(0, str(Path(__file__).resolve().parent))
from company import ORG_ID, SECOND_ADMIN, email_of


def main() -> None:
    with new_session() as db:
        db.info["organization_id"] = ORG_ID
        user = db.scalar(select(User).where(User.email == email_of(SECOND_ADMIN)))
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
            print(SECOND_ADMIN, "is now an admin too")
        else:
            print(SECOND_ADMIN, "is already an admin")


if __name__ == "__main__":
    main()
