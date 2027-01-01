"""Invitations: send, list, resend, copy the link, cancel, and accept (plan 07 sections 3.4, 3.5, 4.6, 6.4).

- A 32-byte random token. Stored as a SHA-256 hash for lookup and encrypted so "Copy invite link" can show
  it again. The link carries it in the fragment (`/invite#token=...`) so it never reaches server logs.
- Expires 7 days after it was last sent. Read as "expired" once past that (a pending row past its expiry is
  marked expired when someone looks it up or invites the same email again).
- One open invitation per email per workspace; at most 5 resends a day.
- Accepting re-checks the allowed domains and the inviter's right to give the role.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.crypto import get_keyring
from app.core.envelope import ApiError, not_found
from app.core.mail import get_mailer
from app.core.permissions import MEMBER_ROLE
from app.core.redis import get_redis
from app.core.security import random_token, sha256
from app.core.validation import FieldErrors
from app.governance import access, members, roles
from app.governance import emails as governance_emails
from app.governance.schemas import InvitationOut, PersonRef
from app.models import Invitation, Membership, Organization, Role, User
from app.plans import service as plans
from app.schemas import RoleRef
from app.services.accounts import membership_in

if TYPE_CHECKING:
    from app.api.deps import Auth

TTL = timedelta(days=7)
RESENDS_PER_DAY = 5
INVITE_EXISTS = "{email} already has an open invite. Resend it from the list."
INVALID = "This invite no longer works. Ask an admin of {workspace} for a new one."
AAD = "invitation"
STATUSES = ("pending", "expired", "accepted", "cancelled", "all")


def status_now(invitation: Invitation) -> str:
    if invitation.status == "pending" and invitation.expires_at <= clock.now():
        return "expired"
    return invitation.status


def invite_url(slug: str, token: str) -> str:
    return f"{get_settings().workspace_url(slug)}/invite#token={token}"


def token_of(invitation: Invitation) -> str:
    return get_keyring().decrypt(invitation.token_encrypted, invitation.key_version, AAD)


def replies(db: Session, found: list[Invitation]) -> list[InvitationOut]:
    role_ids = {i.role_id for i in found if i.role_id is not None}
    found_roles = db.execute(select(Role.id, Role.name).where(Role.id.in_(role_ids))).all() if role_ids else []
    role_names = dict(found_roles)
    inviters = roles.people(db, (i.invited_by for i in found))
    out = []
    for invitation in found:
        role = (
            RoleRef(id=invitation.role_id, name=role_names[invitation.role_id])
            if invitation.role_id in role_names
            else None
        )
        out.append(
            InvitationOut(
                id=invitation.id,
                email=invitation.email,
                role=role,
                status=status_now(invitation),
                invited_by=inviters.get(invitation.invited_by) or PersonRef(id=invitation.invited_by, name=""),
                email_sent=invitation.email_sent,
                send_count=invitation.send_count,
                last_sent_at=invitation.last_sent_at,
                expires_at=invitation.expires_at,
                created_at=invitation.created_at,
            )
        )
    return out


def search(db: Session, status: str) -> list[Invitation]:
    """`pending` includes ones past their expiry (shown as expired), as the plan says; `expired` gives both
    marked and unmarked ones."""
    stmt = select(Invitation).order_by(Invitation.created_at.desc(), Invitation.id.desc())
    now = clock.now()
    if status in ("pending", "accepted", "cancelled"):
        stmt = stmt.where(Invitation.status == status)
    elif status == "expired":
        stmt = stmt.where(
            (Invitation.status == "expired") | ((Invitation.status == "pending") & (Invitation.expires_at <= now))
        )
    return list(db.scalars(stmt))


def get(db: Session, invitation_id: int) -> Invitation:
    invitation = db.get(Invitation, invitation_id)
    if invitation is None or invitation.organization_id != db.info.get("organization_id"):
        raise not_found()
    return invitation


def _send(organization: Organization, invitation: Invitation, inviter: str, role_name: str, url: str) -> bool:
    """True when the mail server took it; False shows the "copy the link and send it yourself" text."""
    try:
        get_mailer().send(governance_emails.invitation(invitation.email, organization.name, inviter, role_name, url))
        return True
    except Exception:
        return False


def create(db: Session, auth: Auth, *, email: str | None, role_id: int | None) -> tuple[Invitation, str]:
    errors = FieldErrors()
    address = errors.email("email", email)
    if role_id is None:
        errors.add("role_id", "Pick a role from the list.")
    errors.raise_if_any()
    assert address is not None
    members.check_domain(db, auth.org_id, address)
    member = db.scalar(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(User.email == address, Membership.removed_at.is_(None))
    )
    if member is not None:
        message = members.ALREADY_MEMBER.format(email=address)
        raise ApiError(409, "already_member", message, {"fields": {"email": message}})
    role = members.givable_role(db, auth, role_id)
    now = clock.now()
    for open_one in db.scalars(select(Invitation).where(Invitation.email == address, Invitation.status == "pending")):
        if open_one.expires_at > now:
            message = INVITE_EXISTS.format(email=address)
            raise ApiError(409, "invite_exists", message, {"fields": {"email": message}})
        open_one.status = "expired"  # frees the one-open-invite index for the new one
    db.flush()
    plans.check_limit(db, auth.org_id, "members")  # phase 12: a pending invite holds a member's place

    token = random_token()
    blob, version = get_keyring().encrypt(token, AAD)
    invitation = Invitation(
        organization_id=auth.org_id,
        email=address,
        role_id=role.id,
        token_hash=sha256(token),
        token_encrypted=blob,
        key_version=version,
        invited_by=auth.user.id,
        last_sent_at=now,
        expires_at=now + TTL,
    )
    db.add(invitation)
    db.flush()
    organization = auth.organization
    assert organization is not None
    url = invite_url(organization.slug, token)
    inviter = roles.full_name(auth.user.first_name, auth.user.last_name)
    invitation.email_sent = _send(organization, invitation, inviter, role.name, url)
    audit.write(db, organization_id=auth.org_id, action="invite", entity_type="invitation", entity_id=invitation.id,
                after={"email": address, "role": role.name, "email_sent": invitation.email_sent})  # fmt: skip
    return invitation, url


def _end_of_day(now: datetime) -> int:
    tomorrow = (now.astimezone(UTC) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(int((tomorrow - now).total_seconds()), 1)


def resend(db: Session, auth: Auth, invitation: Invitation) -> Invitation:
    if invitation.status not in ("pending", "expired"):
        raise ApiError(409, "invite_closed", "This invite was already used or cancelled.")
    if invitation.status == "expired" or invitation.expires_at <= clock.now():
        plans.check_limit(db, auth.org_id, "members")  # phase 12: an expired invite takes a place again
    key = f"invite:resend:{invitation.id}"
    r = get_redis()
    count = int(r.incr(key))
    if count == 1:
        r.expire(key, _end_of_day(clock.now()))
    if count > RESENDS_PER_DAY:
        raise ApiError(429, "too_many_attempts", "This invite was sent again 5 times today. Try again tomorrow.")
    now = clock.now()
    invitation.status = "pending"
    invitation.last_sent_at = now
    invitation.expires_at = now + TTL
    invitation.send_count += 1
    organization = auth.organization
    assert organization is not None
    role = db.get(Role, invitation.role_id) if invitation.role_id else None
    inviter = roles.full_name(auth.user.first_name, auth.user.last_name)
    url = invite_url(organization.slug, token_of(invitation))
    invitation.email_sent = _send(organization, invitation, inviter, role.name if role else MEMBER_ROLE, url)
    db.flush()
    audit.write(db, organization_id=auth.org_id, action="resend", entity_type="invitation", entity_id=invitation.id,
                after={"email": invitation.email, "send_count": invitation.send_count})  # fmt: skip
    return invitation


def cancel(db: Session, auth: Auth, invitation: Invitation) -> None:
    if invitation.status in ("pending", "expired"):
        invitation.status = "cancelled"
        invitation.cancelled_at = clock.now()
        invitation.cancelled_by = auth.user.id
        db.flush()
        audit.write(db, organization_id=auth.org_id, action="cancel", entity_type="invitation",
                    entity_id=invitation.id, before={"email": invitation.email})  # fmt: skip


# --- Accepting (public, 3.5) ---------------------------------------------------------------------------------------


def by_token(db: Session, token: str | None) -> tuple[Invitation, Organization]:
    """The open invitation for a token, or 410 `invite_invalid` (used, cancelled, expired or unknown)."""
    invitation = db.scalar(select(Invitation).where(Invitation.token_hash == sha256(token or "")))
    organization = db.get(Organization, invitation.organization_id) if invitation else None
    if invitation is None or organization is None or organization.status == "deleting":
        raise ApiError(410, "invite_invalid", INVALID.format(workspace="the workspace"))
    if status_now(invitation) != "pending":
        raise ApiError(410, "invite_invalid", INVALID.format(workspace=organization.name))
    return invitation, organization


def role_at_accept(db: Session, invitation: Invitation, organization: Organization) -> Role:
    """The invited role, or `member` when it was deleted or switched off. The inviter must still be able to
    give it (4.4); when they can't, the invite stops working."""
    role = db.get(Role, invitation.role_id) if invitation.role_id else None
    if role is None or not role.is_active:
        role = db.scalar(
            select(Role)
            .where(Role.organization_id == organization.id, Role.is_system.is_(True), Role.name == MEMBER_ROLE)
            .execution_options(skip_org_scope=True)
        )
        assert role is not None
        return role
    inviter = membership_in(db, invitation.invited_by, organization.id)
    if inviter is None:
        raise ApiError(410, "invite_invalid", INVALID.format(workspace=organization.name))
    found = access.for_membership(db, organization.id, inviter.roles, inviter.membership.is_owner)
    if not (found.is_owner or found.is_admin):
        held = access.codes_of_roles(db, inviter.roles)
        if not roles.role_grant_codes(db, role) <= held:
            raise ApiError(410, "invite_invalid", INVALID.format(workspace=organization.name))
    return role


def accept_into(db: Session, invitation: Invitation, organization: Organization, user: User) -> Membership:
    """Join the workspace with the invited role and close the invitation; one audit entry by the invitee."""
    role = role_at_accept(db, invitation, organization)
    db.info["organization_id"] = organization.id  # scope the join's lookups to the invited workspace
    membership = members.join(db, organization, user, role, invitation.invited_by)
    invitation.status = "accepted"
    invitation.accepted_at = clock.now()
    invitation.accepted_user_id = user.id
    db.flush()
    audit.write(
        db, organization_id=organization.id, action="accept", entity_type="invitation", entity_id=invitation.id,
        after={"email": invitation.email, "role": role.name},
        actor=audit.actor_for(db, user.id),
    )  # fmt: skip
    return membership


def inspect_reply(db: Session, invitation: Invitation, organization: Organization) -> dict[str, Any]:
    from app.services import workspace as ws

    role = db.get(Role, invitation.role_id) if invitation.role_id else None
    inviter = roles.people(db, [invitation.invited_by]).get(invitation.invited_by)
    account = db.scalar(select(User).where(User.email == invitation.email))
    return {
        "workspace": {"name": organization.name, "slug": organization.slug},
        "email": invitation.email,
        "role": role.name if role and role.is_active else MEMBER_ROLE,
        "invited_by": inviter.name if inviter else "",
        "account_exists": account is not None,
        # A non-member can't hold a session on the workspace host; the one-click join for someone signed in
        # elsewhere is `POST /me/invitations/{id}/accept` on the root host.
        "signed_in_as_invitee": False,
        "mobile_required": False,
        "email_verification_required": bool(ws.get_value(db, organization.id, "require_email_verification"))
        and not (account.is_email_verified if account else False),
        "min_password_length": int(ws.get_value(db, organization.id, "min_password_length") or 12),
    }


def mine(db: Session, email: str) -> list[dict[str, Any]]:
    """Open invitations to the signed-in person's email, in every workspace (6.4 `GET /me/invitations`)."""
    now = clock.now()
    found = db.execute(
        select(Invitation, Organization)
        .join(Organization, Organization.id == Invitation.organization_id)
        .where(Invitation.email == email, Invitation.status == "pending", Invitation.expires_at > now)
        .order_by(Invitation.created_at.desc())
        .execution_options(skip_org_scope=True)
    ).all()
    role_ids = {i.role_id for i, _ in found if i.role_id}
    role_query = select(Role.id, Role.name).where(Role.id.in_(role_ids)).execution_options(skip_org_scope=True)
    names = dict(db.execute(role_query).all()) if role_ids else {}
    inviters = roles.people(db, (i.invited_by for i, _ in found))
    return [
        {
            "id": i.id,
            "workspace": {"name": o.name, "slug": o.slug},
            "role": names.get(i.role_id or 0, MEMBER_ROLE),
            "invited_by": inviters[i.invited_by].name if i.invited_by in inviters else "",
            "expires_at": i.expires_at,
        }
        for i, o in found
    ]


def expire_old(db: Session) -> int:
    """Nightly: mark pending invitations past their expiry as expired. Returns how many."""
    result = db.execute(
        update(Invitation)
        .where(Invitation.status == "pending", Invitation.expires_at <= clock.now())
        .values(status="expired")
        .execution_options(skip_org_scope=True)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
