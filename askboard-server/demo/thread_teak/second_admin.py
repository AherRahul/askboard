"""Give Prakash Iyengar (Data Engineer) the admin role as well, so Thread & Teak has a second admin.

The owner admin, Meera Iyer, is the account the founder uses in his browser, and Askboard allows one signed-in device
per person: every build step that needs admin rights signs in as Prakash instead. A real company would do the same,
with the data engineer who runs the sources as the second admin.

Runs in the api container, as a server-side call (nobody signs in):

    docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/second_admin.py

Safe to run again: a role he already holds is left alone. Writes one membership_roles row, the way the members
service writes it (organization, membership, role); his Data Engineer role stays.
"""

from sqlalchemy import select

from app.core.permissions import ADMIN_ROLE
from app.db import platform_session
from app.models import Membership, MembershipRole, Organization, Role, User

SLUG = "thread-teak"
EMAIL = "prakash.iyengar@threadteak.example"

with platform_session() as db:
    org = db.scalar(select(Organization).where(Organization.slug == SLUG))
    assert org is not None, "no Thread & Teak workspace"
    user = db.scalar(select(User).where(User.email == EMAIL))
    assert user is not None, "run build.py people first"
    member = db.scalar(select(Membership).where(Membership.organization_id == org.id, Membership.user_id == user.id))
    assert member is not None and member.removed_at is None, "Prakash is not a member"
    role = db.scalar(select(Role).where(Role.organization_id == org.id, Role.name == ADMIN_ROLE))
    held = db.scalar(
        select(MembershipRole).where(MembershipRole.membership_id == member.id, MembershipRole.role_id == role.id)
    )
    if held is None:
        db.add(MembershipRole(organization_id=org.id, membership_id=member.id, role_id=role.id))
        db.commit()
        print("Prakash Iyengar is now an admin too")
    else:
        print("Prakash Iyengar is already an admin")
