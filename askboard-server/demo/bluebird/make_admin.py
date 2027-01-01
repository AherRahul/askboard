"""Make the demo admin of Bluebird Traders, so the rest of the build-out goes through the API as a real admin.

Ananya Krishnan, Head of Analytics, ananya.krishnan@bluebird.example, admin role, sample password, email verified.
Runs in the api container (PYTHONPATH=/code). Safe to run again: an existing account or membership is left alone.
"""

from sqlalchemy import select

from app.core.passwords import hash_password
from app.core.permissions import ADMIN_ROLE
from app.db import platform_session
from app.governance.members import join
from app.models import Membership, Organization, Role, User

SLUG = "bluebird-traders"
EMAIL = "ananya.krishnan@bluebird.example"
PASSWORD = "Sample-Pass-2026"  # sample data for local development only

with platform_session() as db:
    org = db.scalar(select(Organization).where(Organization.slug == SLUG))
    assert org is not None, "no Bluebird workspace"
    user = db.scalar(select(User).where(User.email == EMAIL))
    if user is None:
        user = User(
            email=EMAIL,
            first_name="Ananya",
            last_name="Krishnan",
            password_hash=hash_password(PASSWORD),
            is_email_verified=True,
        )
        db.add(user)
        db.flush()
        print("user made", user.id)
    member = db.scalar(select(Membership).where(Membership.organization_id == org.id, Membership.user_id == user.id))
    if member is None or member.removed_at is not None:
        role = db.scalar(select(Role).where(Role.organization_id == org.id, Role.name == ADMIN_ROLE))
        join(db, org, user, role, None)
        print("joined as admin")
    db.commit()
    print("ok", org.id, user.id)
