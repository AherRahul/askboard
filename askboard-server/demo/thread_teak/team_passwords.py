"""Give every Thread & Teak team member the sample password, so each one can be signed in as to see what their role,
row rules and column rules let them see. Local development only. Runs in the api container (PYTHONPATH=/code):

    docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/team_passwords.py

New members get a temporary password when the admin adds them (build.py's people step); this replaces it. The
person whose sign-in is switched off keeps the password too, so switching them back on is all it takes.
"""

from sqlalchemy import select

from app.core.passwords import hash_password
from app.db import platform_session
from app.models import Membership, Organization, User

SLUG = "thread-teak"
PASSWORD = "Sample-Pass-2026"  # sample data for local development only

with platform_session() as db:
    org = db.scalar(select(Organization).where(Organization.slug == SLUG))
    assert org is not None, "no Thread & Teak workspace"
    users = db.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.organization_id == org.id,
            Membership.removed_at.is_(None),
            User.email.like("%@threadteak.example"),
        )
    ).all()
    hashed = hash_password(PASSWORD)
    for user in users:
        user.password_hash = hashed
        user.is_email_verified = True
    db.commit()
    print(len(users), "passwords set:", ", ".join(sorted(u.email for u in users)))
