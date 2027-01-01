"""Give every Quillstack team member the sample password, so each one can be signed in as to see what their role
and row rules let them see. Local development only. Runs in the api container (PYTHONPATH=/code):
    docker compose exec -T -e PYTHONPATH=/code api python demo/quillstack/team_passwords.py
Only Quillstack's own people (members of the quillstack workspace with a quillstack.example address) are changed.
"""

import sys
from pathlib import Path

from sqlalchemy import select

from app.core.passwords import hash_password
from app.db import platform_session
from app.models import Membership, Organization, User

sys.path.insert(0, str(Path(__file__).resolve().parent))
from company import DOMAIN, PASSWORD, SLUG

with platform_session() as db:
    org = db.scalar(select(Organization).where(Organization.slug == SLUG))
    assert org is not None, "no Quillstack workspace"
    users = db.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == org.id, User.email.like(f"%@{DOMAIN}"))
    ).all()
    hashed = hash_password(PASSWORD)
    done = []
    for user in users:
        user.password_hash = hashed
        user.is_email_verified = True
        done.append(user.email)
    db.commit()
    print(len(done), "passwords set:", ", ".join(sorted(done)))
