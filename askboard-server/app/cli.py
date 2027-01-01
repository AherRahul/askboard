"""Command line tools.

python -m app.cli generate-keys   print a DV_SECRET_KEY and a DV_KEYS line for .env
python -m app.cli seed            the sample workspaces, each with an admin and a member
python -m app.cli rotate-keys     re-encrypt stored secrets with the newest key version
python -m app.cli seed-examples   create or refresh the 7 public example dashboards (plan 05 section 4.13)
python -m app.cli seed-automation SLUG EMAIL   demo alert, report and workflow owned by EMAIL (plan 10 5.13)
python -m app.cli grant-danger-rights SLUG EMAIL   let a member suspend or delete the workspace (plan 07 4.16)
python -m app.cli reactivate-workspace SLUG        lift a suspension (support only; plan 07 4.16)
python -m app.cli plans COMMAND ...                plans, limits, the trial and addresses (plan 12 4.9; --help)
"""

from __future__ import annotations

import argparse
import secrets
import sys

from sqlalchemy import select

from app.config import get_settings
from app.connections import secrets as connection_secrets
from app.core.crypto import generate_key
from app.core.passwords import hash_password
from app.core.slug import slugify
from app.db import platform_session
from app.governance import danger, keys
from app.models import Membership, Organization, User
from app.services.accounts import add_member, create_workspace
from app.services.workspace import rotate_setting_keys

# Our own made-up sample workspaces (plan 5.14). Development only: the passwords are printed below.
Person = tuple[str, str, str]  # first name, last name, email
SEED: list[tuple[str, Person, Person]] = [
    ("Bluebird Traders", ("Asha", "Rao", "admin@bluebird.example"), ("Vikram", "Shah", "member@bluebird.example")),
    ("Kestrel Labs", ("Maya", "Iyer", "admin@kestrel.example"), ("Dev", "Menon", "member@kestrel.example")),
    # A third workspace so two end-to-end runs can go at once (a user is signed in on one device at a time).
    ("Osprey Labs", ("Ira", "Kulkarni", "admin@osprey.example"), ("Kabir", "Das", "member@osprey.example")),
    # Three more for phase 07, whose parts were built and tested side by side.
    ("Heron Labs", ("Tara", "Bose", "admin@heron.example"), ("Arjun", "Pillai", "member@heron.example")),
    ("Wren Labs", ("Neha", "Kapoor", "admin@wren.example"), ("Rohan", "Joshi", "member@wren.example")),
    ("Plover Labs", ("Leela", "Varma", "admin@plover.example"), ("Sameer", "Gill", "member@plover.example")),
    # The sign-in, databases, datasets and SQL Lab specs' own, so no test signs in to the Bluebird demo.
    ("Avocet Labs", ("Nisha", "Rao", "admin@avocet.example"), ("Karan", "Mehta", "member@avocet.example")),
]
SEED_PASSWORD = "Sample-Pass-2026"  # noqa: S105 - sample data for local development only


def seed() -> None:
    settings = get_settings()
    if settings.env == "production":
        raise SystemExit("seed is for development only")
    with platform_session() as db:
        for name, (first, last, email), (member_first, member_last, member_email) in SEED:
            slug = slugify(name)
            if db.scalar(select(Organization).where(Organization.slug == slug)):
                print(f"{name}: already there, skipped")
                continue
            organization, _ = create_workspace(
                db,
                organization_name=name,
                slug=slug,
                email=email,
                password=SEED_PASSWORD,
                first_name=first,
                last_name=last,
                mobile_number=None,
                email_verified=True,
            )
            member = User(
                email=member_email,
                first_name=member_first,
                last_name=member_last,
                password_hash=hash_password(SEED_PASSWORD),
                is_email_verified=True,
            )
            db.add(member)
            db.flush()
            add_member(db, organization, member, "member")
            db.commit()
            print(f"{name}: {settings.workspace_url(slug)}")
        print(f"Sign in with any of the emails above, password: {SEED_PASSWORD}")
        for _, admin_person, member_person in SEED:
            print(f"  admin {admin_person[2]}   member {member_person[2]}")


def rotate_keys() -> None:
    with platform_session() as db:
        changed = rotate_setting_keys(db) + connection_secrets.rotate(db)
        wrapped = keys.rewrap_all(db)
        db.commit()
    print(f"Re-encrypted {changed} stored secret(s) and re-wrapped {wrapped} workspace data key(s).")


def grant_danger_rights(slug: str, email: str) -> None:
    """The platform sets these membership flags; they aren't catalogue rights (plan 07 4.16)."""
    with platform_session() as db:
        membership = db.scalar(
            select(Membership)
            .join(Organization, Organization.id == Membership.organization_id)
            .join(User, User.id == Membership.user_id)
            .where(Organization.slug == slug, User.email == email, Membership.removed_at.is_(None))
        )
        if membership is None:
            raise SystemExit(f"{email} isn't a member of {slug}.")
        membership.can_suspend_organization = True
        membership.can_delete_organization = True
        db.commit()
    print(f"{email} can now suspend or delete {slug}.")


def reactivate_workspace(slug: str) -> None:
    with platform_session() as db:
        try:
            danger.reactivate(db, slug)
        except LookupError as problem:
            raise SystemExit(str(problem)) from None
        db.commit()
    print(f"{slug} is active again. Its members sign in afresh.")


def generate_keys() -> None:
    print(f"DV_SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"DV_KEYS=1:{generate_key()}")


def seed_examples() -> None:
    """The "AlgoInsight Examples" workspace and its 7 published dashboards; safe to run again (4.13).
    Runs in every environment: the website's example links open these dashboards."""
    from app.examples.seed import seed as seed_all  # loads the data stack only for this command

    result = seed_all()
    if result is None:  # seed() makes the workspace when it is missing, so this doesn't happen
        raise SystemExit("The examples workspace couldn't be made.")
    print(f"Examples up to the month starting {result.end_month.isoformat()} (workspace {result.organization_id}):")
    for example in result.examples:
        status = ", ".join(example.changes) if example.changes else "unchanged"
        print(f"  {example.name}: {example.rows:,} rows - {status}")
        print(f"    /{example.slug}, public link /api/v2/public/dashboards/{example.token}")
    print(f"Warmed {result.tiles_ok} tile(s) into the cache.")
    for error in result.tile_errors:
        print(f"  tile failed: {error}")
    if result.tile_errors:
        raise SystemExit(1)


def seed_automation(slug: str, email: str) -> None:
    """Plan 10 5.13: the demo alert, report and workflow in one workspace (development and demos only)."""
    if get_settings().env == "production":
        raise SystemExit("seed-automation is for development and demos only")
    from app.examples.automation import SeedError, seed  # loads the data stack only for this command

    try:
        result = seed(slug, email)
    except SeedError as error:
        raise SystemExit(str(error)) from None
    for item in result.made:
        print(f"  made {item}")
    for item in result.found:
        print(f"  already there: {item}")


def main() -> None:
    if sys.argv[1:2] == ["plans"]:  # its own sub-commands and options (app/plans/cli.py)
        from app.plans import cli as plans_cli

        plans_cli.main(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument(
        "command",
        choices=[
            "seed",
            "rotate-keys",
            "generate-keys",
            "seed-examples",
            "seed-automation",
            "grant-danger-rights",
            "reactivate-workspace",
        ],
    )
    parser.add_argument(
        "values", nargs="*", help="grant-danger-rights, seed-automation: SLUG EMAIL; reactivate-workspace: SLUG"
    )
    args = parser.parse_args()
    if args.command == "seed-automation":
        if len(args.values) != 2:
            parser.error("seed-automation needs SLUG EMAIL")
        seed_automation(*args.values)
        return
    if args.command == "grant-danger-rights":
        if len(args.values) != 2:
            parser.error("grant-danger-rights needs SLUG EMAIL")
        grant_danger_rights(*args.values)
        return
    if args.command == "reactivate-workspace":
        if len(args.values) != 1:
            parser.error("reactivate-workspace needs SLUG")
        reactivate_workspace(args.values[0])
        return
    commands = {
        "seed": seed,
        "rotate-keys": rotate_keys,
        "generate-keys": generate_keys,
        "seed-examples": seed_examples,
    }
    commands[args.command]()


if __name__ == "__main__":
    main()
