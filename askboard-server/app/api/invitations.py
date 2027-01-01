"""Invitations (plan 07 section 6.4): the workspace's list and actions, the public accept page's two calls, and
the signed-in person's own invitations on the root host."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import INVALID_CREDENTIALS, _complete_sign_in, pre_session
from app.api.deps import Auth, current_auth, get_db, host_info, platform_db, require
from app.core import clock, ratelimit
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, PagedEnvelope, ok, validation_error
from app.core.hosts import HostInfo
from app.core.passwords import hash_password, password_problem, verify_password
from app.core.validation import BAD_MOBILE, MOBILE_RE, FieldErrors, normalise_mobile
from app.governance import invitations, members
from app.governance.schemas import (
    InvitationCreatedOut,
    InvitationOut,
    InviteAcceptIn,
    InviteIn,
    InviteInspectOut,
    InviteLinkOut,
    InviteTokenIn,
    JoinedOut,
    MyInvitationOut,
    WorkspaceRef,
)
from app.models import Invitation, Organization, User
from app.schemas import Empty, LoginOut
from app.services import workspace as ws
from app.services.accounts import membership_in

router = APIRouter(tags=["invitations"], responses=ERROR_RESPONSES)


# --- The workspace's invitations -----------------------------------------------------------------------------------


@router.get("/invitations", name="invitations_list", response_model=PagedEnvelope[InvitationOut])
def invitations_list(
    status: str = "pending",
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=100),
    auth: Auth = Depends(require("members.read")),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if status not in invitations.STATUSES:
        raise validation_error({"status": f"Use one of: {', '.join(invitations.STATUSES)}."})
    found = invitations.search(db, status)
    start = (page - 1) * page_size
    data = invitations.replies(db, found[start : start + page_size])
    return ok(data, meta={"page": page, "page_size": page_size, "total": len(found)})


@router.post("/invitations", name="invitations_create", response_model=Envelope[InvitationCreatedOut], status_code=201)
def invitations_create(
    body: InviteIn, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    invitation, url = invitations.create(db, auth, email=body.email, role_id=body.role_id)
    db.commit()
    item = invitations.replies(db, [invitation])[0]
    return ok(InvitationCreatedOut(**item.model_dump(), invite_url=url), status_code=201)


@router.post("/invitations/{invitation_id}/resend", name="invitations_resend", response_model=Envelope[InvitationOut])
def invitations_resend(
    invitation_id: int, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    invitation = invitations.resend(db, auth, invitations.get(db, invitation_id))
    db.commit()
    return ok(invitations.replies(db, [invitation])[0])


@router.get("/invitations/{invitation_id}/link", name="invitations_link", response_model=Envelope[InviteLinkOut])
def invitations_link(
    invitation_id: int, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    """For "Copy invite link": the same link the email carried, while the invite is open."""
    invitation = invitations.get(db, invitation_id)
    if invitations.status_now(invitation) != "pending":
        raise ApiError(409, "invite_closed", "This invite isn't open. Resend it to get a working link.")
    organization = auth.organization
    assert organization is not None
    return ok(InviteLinkOut(invite_url=invitations.invite_url(organization.slug, invitations.token_of(invitation))))


@router.delete("/invitations/{invitation_id}", name="invitations_cancel", response_model=Envelope[Empty])
def invitations_cancel(
    invitation_id: int, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    invitations.cancel(db, auth, invitations.get(db, invitation_id))
    db.commit()
    return ok({})


# --- The accept page (public, on the workspace host) ---------------------------------------------------------------


def _open_invite(db: Session, token: str | None, host: HostInfo) -> tuple[Invitation, Organization]:
    """The invitation behind a token, on its own workspace's address only; domains re-checked."""
    invitation, organization = invitations.by_token(db, token)
    if not host.is_workspace or host.slug != organization.slug:
        raise ApiError(410, "invite_invalid", invitations.INVALID.format(workspace=organization.name))
    if organization.is_suspended:
        raise ApiError(403, "workspace_suspended", "This workspace is suspended. Contact your admin.")
    members.check_domain(db, organization.id, invitation.email)
    return invitation, organization


@router.post(
    "/auth/invitations/inspect", name="invitations_inspect", response_model=Envelope[InviteInspectOut],
    dependencies=pre_session,
)  # fmt: skip
def invitations_inspect(
    body: InviteTokenIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    ratelimit.hit("login", request.client.host if request.client else "unknown")
    invitation, organization = _open_invite(db, body.token, host)
    return ok(invitations.inspect_reply(db, invitation, organization))


@router.post(
    "/auth/invitations/accept", name="invitations_accept", response_model=Envelope[LoginOut], dependencies=pre_session
)
def invitations_accept(
    body: InviteAcceptIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    """New account: names, password, terms. Existing account: their own password. Then the person is signed in
    on this workspace's address, through the same path as a password sign-in (two-step included)."""
    ratelimit.hit("login", request.client.host if request.client else "unknown")
    invitation, organization = _open_invite(db, body.token, host)
    user = db.scalar(select(User).where(User.email == invitation.email))
    if user is not None:
        if not body.password:
            raise validation_error({"password": "This field is required."})
        if not user.is_active or not verify_password(user.password_hash, body.password):
            raise ApiError(401, "invalid_credentials", INVALID_CREDENTIALS)
    else:
        errors = FieldErrors()
        first = errors.required("first_name", body.first_name)
        last = errors.required("last_name", body.last_name)
        errors.length("first_name", first, 1, 100, "First name")
        errors.length("last_name", last, 1, 100, "Last name")
        minimum = int(ws.get_value(db, organization.id, "min_password_length") or 12)
        if not body.password:
            errors.add("password", "This field is required.")
        elif (problem := password_problem(body.password, minimum)) is not None:
            errors.add("password", problem)
        mobile = normalise_mobile(body.mobile_number)
        if mobile is not None and not MOBILE_RE.match(mobile):
            errors.add("mobile_number", BAD_MOBILE)
        if not body.accept_terms:
            errors.add("accept_terms", "Accept the terms to continue.")
        errors.raise_if_any()
        assert first is not None and last is not None and body.password is not None
        user = User(
            email=invitation.email,
            first_name=first,
            last_name=last,
            mobile_number=mobile,
            password_hash=hash_password(body.password),
            # The link reached this address when it was emailed; a copied link proves nothing.
            is_email_verified=invitation.email_sent,
            email_verified_at=clock.now() if invitation.email_sent else None,
        )
        db.add(user)
        db.flush()
    if membership_in(db, user.id, organization.id) is not None:
        message = members.ALREADY_MEMBER.format(email=user.email)
        raise ApiError(409, "already_member", message)
    invitations.accept_into(db, invitation, organization, user)
    info = membership_in(db, user.id, organization.id)
    return _complete_sign_in(db, request, host, user, info, False, False)


# --- The signed-in person's own invitations (root host) ------------------------------------------------------------


def _across_workspaces(db: Session) -> None:
    """Invitations to this email live in other workspaces. A root sign-in can still be bound to the person's
    own workspace, which would scope every lookup to it, so drop that scope for these two routes."""
    db.info.pop("organization_id", None)
    db.info["platform"] = True


@router.get("/me/invitations", name="me_invitations", response_model=Envelope[list[MyInvitationOut]])
def me_invitations(auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    _across_workspaces(db)
    return ok(invitations.mine(db, auth.user.email))


@router.post("/me/invitations/{invitation_id}/accept", name="me_invitations_accept", response_model=Envelope[JoinedOut])
def me_invitations_accept(
    invitation_id: int, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """One click for someone already signed in: join, then the page hands the sign-in over to the workspace's
    own address with phase 00's `POST /auth/handoff`."""
    _across_workspaces(db)
    invitation = db.get(Invitation, invitation_id)
    if invitation is None or invitation.email.lower() != auth.user.email.lower():
        raise ApiError(404, "not_found", "Not found.")
    found, organization = invitations.by_token(db, invitations.token_of(invitation))
    if organization.is_suspended:
        raise ApiError(403, "workspace_suspended", "This workspace is suspended. Contact your admin.")
    members.check_domain(db, organization.id, invitation.email)
    invitations.accept_into(db, found, organization, auth.user)
    db.commit()
    workspace = WorkspaceRef(name=organization.name, slug=organization.slug)
    return ok(JoinedOut(organization_id=organization.id, workspace=workspace))
