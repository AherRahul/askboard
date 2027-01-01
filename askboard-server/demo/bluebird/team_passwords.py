"""Give every Bluebird Traders team member the sample password, so each one can be signed in as to see what their
role and row rules let them see. Local development only. Runs in the api container (PYTHONPATH=/code).
The workspace's original admin (admin@bluebird.example) is left alone."""

from sqlalchemy import select

from app.core.passwords import hash_password
from app.db import platform_session
from app.models import Membership, Organization, User

SLUG = "bluebird-traders"
PASSWORD = "Sample-Pass-2026"  # sample data for local development only
KEEP = {"admin@bluebird.example"}

with platform_session() as db:
    org = db.scalar(select(Organization).where(Organization.slug == SLUG))
    assert org is not None, "no Bluebird workspace"
    users = db.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.organization_id == org.id, Membership.removed_at.is_(None), User.email.like("%@bluebird.example")
        )
    ).all()
    hashed = hash_password(PASSWORD)
    done = []
    for user in users:
        if user.email.lower() in KEEP:
            continue
        user.password_hash = hashed
        user.is_email_verified = True
        done.append(user.email)
    db.commit()
    print(len(done), "passwords set:", ", ".join(sorted(done)))
