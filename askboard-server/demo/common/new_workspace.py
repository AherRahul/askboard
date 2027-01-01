"""Make a demo company's workspace and its admin, as sign-up would, with the email already verified.

Runs in the api container (PYTHONPATH=/code). Safe to run again: an existing workspace is left alone.
    docker compose exec -T api python demo/common/new_workspace.py \
        "Thread & Teak" Meera Iyer meera.iyer@threadteak.example
Then put it on Enterprise with no end date:
    docker compose exec -T api python -m app.cli plans assign <slug> --plan enterprise --period none
"""

import sys

from sqlalchemy import select

from app.config import get_settings
from app.core.slug import slugify
from app.db import platform_session
from app.models import Organization
from app.services.accounts import create_workspace

PASSWORD = "Sample-Pass-2026"  # the demo companies' sample password, for local development only

if get_settings().env == "production":
    raise SystemExit("demo workspaces are for development only")
name, first, last, email = sys.argv[1:5]
slug = slugify(name)
with platform_session() as db:
    found = db.scalar(select(Organization).where(Organization.slug == slug))
    if found is not None:
        print(f"{name}: already there ({slug}, id {found.id})")
    else:
        organization, user = create_workspace(
            db,
            organization_name=name,
            slug=slug,
            email=email,
            password=PASSWORD,
            first_name=first,
            last_name=last,
            mobile_number=None,
            email_verified=True,
        )
        db.commit()
        print(f"{name}: made {slug} (id {organization.id}), admin {email} (user {user.id})")
