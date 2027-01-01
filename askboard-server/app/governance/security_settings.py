"""The Security & access settings put to work (plan 07 sections 3.18 and 4.12).

The keys are registered in `app.governance.settings`; this module reads them where they apply:

- `min_password_length`: every password write (sign-up, change, reset, user creation, invite accept). A person
  in several workspaces gets the largest minimum among them. Existing passwords stay valid.
- `idle_timeout_minutes`: the session's idle limit is the smaller of the platform limit (phase 00: 12 hours,
  7 days with "Remember me") and the strictest value among the person's workspaces.
- `require_email_verification`: whether an unconfirmed address is asked to confirm (the phase 00 reminder).
- `allowed_invite_domains`: only the value check lives here; invitations and created users enforce it.

The person's account is global and their workspaces are many, so these reads cross organizations on purpose
(`skip_org_scope`), always filtered to the person's own active memberships.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.passwords import MIN_LENGTH, password_problem
from app.models import Membership, Organization, WorkspaceSetting
from app.services.workspace import SETTINGS, parse_value

SKIP = {"skip_org_scope": True}

# Allowed invite domains (3.18): "acme-retail.com", no "@", lower case, at most 50 of them.
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
MAX_DOMAINS = 50
BAD_DOMAIN = "That doesn't look like a domain, such as acme-retail.com."
TOO_MANY_DOMAINS = f"Use {MAX_DOMAINS} domains at most."
DUPLICATE_DOMAIN = "Each domain can be listed once."


# --- Reading one key across workspaces -----------------------------------------------------------------------


def workspace_ids_of(db: Session, user_id: int) -> list[int]:
    """The organizations the person is an active member of (deleting ones don't count)."""
    rows = db.scalars(
        select(Membership.organization_id)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user_id, Membership.is_active.is_(True), Organization.status != "deleting")
        .execution_options(**SKIP)
    )
    return list(rows)


def values_for(db: Session, organization_ids: Iterable[int], key: str) -> dict[int, object]:
    """One setting's typed value in each of these workspaces (the default where nothing is stored)."""
    ids = list(dict.fromkeys(organization_ids))
    spec = SETTINGS[key]
    found = {org_id: parse_value(spec, None) for org_id in ids}
    if not ids:
        return found
    rows = db.execute(
        select(WorkspaceSetting.organization_id, WorkspaceSetting.value)
        .where(WorkspaceSetting.organization_id.in_(ids), WorkspaceSetting.key == key)
        .execution_options(**SKIP)
    )
    for org_id, value in rows:
        found[org_id] = parse_value(spec, value)
    return found


def value_in(db: Session, organization_id: int, key: str) -> object:
    """One workspace's value, readable from any session (sign-in runs before a workspace is chosen)."""
    return values_for(db, [organization_id], key)[organization_id]


# --- Minimum password length ---------------------------------------------------------------------------------


def min_password_length_for_org(db: Session, organization_id: int) -> int:
    value = value_in(db, organization_id, "min_password_length")
    return max(int(value) if isinstance(value, int) else MIN_LENGTH, MIN_LENGTH)


def min_password_length_for_user(db: Session, user_id: int, also_organization_id: int | None = None) -> int:
    """The largest minimum among the person's workspaces (and one they are joining, if given)."""
    ids = workspace_ids_of(db, user_id)
    if also_organization_id is not None:
        ids.append(also_organization_id)
    values = [int(v) for v in values_for(db, ids, "min_password_length").values() if isinstance(v, int)]
    return max([MIN_LENGTH, *values])


def password_problem_for_user(
    db: Session, user_id: int, password: str, also_organization_id: int | None = None
) -> str | None:
    """`password_problem` with the person's workspaces' minimum."""
    return password_problem(password, min_password_length_for_user(db, user_id, also_organization_id))


def password_problem_for_org(db: Session, organization_id: int, password: str) -> str | None:
    """For a password set on joining one workspace (a created user, an accepted invitation by a new person)."""
    return password_problem(password, min_password_length_for_org(db, organization_id))


# --- Idle session timeout ------------------------------------------------------------------------------------


def idle_cap(db: Session, user_id: int) -> timedelta | None:
    """The strictest idle timeout among the person's workspaces; None when they belong to none."""
    ids = workspace_ids_of(db, user_id)
    if not ids:
        return None
    minutes = [int(v) for v in values_for(db, ids, "idle_timeout_minutes").values() if isinstance(v, int)]
    return timedelta(minutes=min(minutes)) if minutes else None


# --- Email verification --------------------------------------------------------------------------------------


def email_verification_required(db: Session, organization_ids: Iterable[int]) -> bool:
    """True when any of these workspaces asks members to confirm their email (the default)."""
    values = values_for(db, organization_ids, "require_email_verification")
    return any(bool(v) for v in values.values())


def needs_email_confirmation(db: Session, user_id: int, is_email_verified: bool, organization_id: int | None) -> bool:
    """Whether to remind this person to confirm their address: in the current workspace when there is one,
    otherwise in any of theirs (the root host, before a workspace is picked)."""
    if is_email_verified:
        return False
    ids = [organization_id] if organization_id is not None else workspace_ids_of(db, user_id)
    return email_verification_required(db, ids) if ids else True


# --- Value checks for PUT /workspace/settings ----------------------------------------------------------------


def domain_problem(domains: list[str]) -> str | None:
    """None when the list is fine to store. The page sends clean values (lower case, no "@")."""
    if len(domains) > MAX_DOMAINS:
        return TOO_MANY_DOMAINS
    if any(not DOMAIN_RE.match(domain) for domain in domains):
        return BAD_DOMAIN
    if len(set(domains)) != len(domains):
        return DUPLICATE_DOMAIN
    return None


def setting_problem(key: str, text: str | None) -> str | None:
    """Checks beyond the registry's type and range, for the keys this module owns."""
    if key == "allowed_invite_domains" and text is not None:
        try:
            found = json.loads(text)
        except ValueError:
            return None  # the registry's own check reports it
        if isinstance(found, list) and all(isinstance(v, str) for v in found):
            return domain_problem(found)
    return None
