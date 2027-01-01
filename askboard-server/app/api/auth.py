"""Sign-up, sign-in, sessions and one-time links (plan sections 4.3 to 4.9 and 6.1)."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    CSRF_FAILED,
    Auth,
    client_ip,
    current_auth,
    device_of,
    get_db,
    host_info,
    platform_db,
    require_origin,
    workspace_by_slug,
)
from app.config import get_settings
from app.core import audit, clock, ratelimit
from app.core.envelope import ERROR_RESPONSES, REQUIRED, ApiError, Envelope, forbidden, ok, validation_error
from app.core.hosts import HostInfo
from app.core.mail import send_mail
from app.core.passwords import hash_password, password_problem, verify_password
from app.core.security import random_token, read_access_token, same, sha256
from app.core.slug import is_reserved, slugify
from app.core.validation import BAD_MOBILE, MOBILE_RE, FieldErrors, normalise_mobile
from app.governance import security_settings, two_step
from app.models import AuthToken, Membership, Organization, User, UserSession
from app.plans import operator
from app.schemas import (
    CodeIn,
    CodeTimesOut,
    EmailIn,
    Empty,
    HandoffIn,
    LoginIn,
    LoginOut,
    OrganizationOut,
    RefreshOut,
    ResendIn,
    ResetPasswordIn,
    SignupIn,
    SignupOut,
    SignupStatusOut,
    TokenIn,
    UrlOut,
    UserOut,
    VerifyIn,
    VerifyOut,
    WorkspaceAddressOut,
    WorkspaceInfoOut,
)
from app.services import codes, emails, sessions
from app.services.accounts import (
    MembershipInfo,
    build_login,
    build_me,
    create_workspace,
    membership_in,
    memberships_of,
)

router = APIRouter(tags=["auth"], responses=ERROR_RESPONSES)
pre_session = [Depends(require_origin)]

HANDOFF_TTL = timedelta(seconds=60)
MAGIC_LINK_TTL = timedelta(minutes=15)
RESET_TTL = timedelta(minutes=60)

INVALID_CREDENTIALS = "Invalid email or password"
MEMBERSHIP_INACTIVE = "Your access to this workspace is switched off. Ask an admin."
SLUG_TAKEN = "That workspace name is taken. Try another."
EMAIL_TAKEN = "An account with this email already exists. Sign in instead."
NO_SLUG = "Use at least one letter or number."
WORKSPACE_NOT_FOUND = "We couldn't find a workspace at this address."
LINK_INVALID = "This link has expired or was already used."


def _sign_in_off(db: Session, user_id: int, organization_id: int) -> bool:
    """An admin switched this member's sign-in off (phase 07 4.6); a removed member has `removed_at` set instead."""
    found = db.scalar(
        select(Membership.id)
        .where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
            Membership.is_active.is_(False),
            Membership.removed_at.is_(None),
        )
        .execution_options(skip_org_scope=True)
    )
    return found is not None


def _invalid_credentials() -> ApiError:
    return ApiError(401, "invalid_credentials", INVALID_CREDENTIALS)


def _base_url(slug: str | None) -> str:
    s = get_settings()
    return s.workspace_url(slug) if slug else s.root_url()


def _slug_unavailable(db: Session, slug: str) -> bool:
    from app.governance.danger import slug_on_hold  # a deleted workspace's slug is held for 30 days (07 4.16)

    return (
        is_reserved(slug)
        or bool(db.scalar(select(exists().where(Organization.slug == slug))))
        or slug_on_hold(db, slug)
        or operator.slug_used_before(db, slug)  # phase 12 4.10: an old address is never given to another workspace
    )


# --- Session bootstrap ------------------------------------------------------------------------


@router.post("/auth/refresh", name="auth_refresh", response_model=Envelope[RefreshOut], dependencies=pre_session)
def refresh(request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)) -> JSONResponse:
    """Every page load starts here: renew the session from the refresh cookie (401 = not signed in)."""
    issued = sessions.rotate(db, request.cookies.get(get_settings().refresh_cookie), host.hostname)
    row = issued.row
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise sessions.ended_error(None)
    info = membership_in(db, user.id, row.organization_id) if row.organization_id is not None else None
    if row.organization_id is not None and info is None:
        raise sessions.ended_error(None)
    if host.is_workspace and (info is None or info.organization.slug != host.slug):
        raise sessions.ended_error(None)
    reply = RefreshOut(
        csrf_token=sessions.csrf_for(row), session=sessions.session_out(row), me=build_me(db, user, info)
    )
    db.commit()
    response = ok(reply)
    sessions.set_cookies(response, issued)
    return response


# --- Sign-up ----------------------------------------------------------------------------------


@router.get("/auth/signup/status", name="auth_signup_status", response_model=Envelope[SignupStatusOut])
def signup_status() -> JSONResponse:
    s = get_settings()
    if s.signup_open:
        return ok(SignupStatusOut(open=True, message=None, support_email=None, support_url=None))
    return ok(
        SignupStatusOut(
            open=False,
            message=s.signup_closed_message or "Sign-up is closed for now.",
            support_email=s.support_email,
            support_url=s.support_url,
        )
    )


@router.get("/workspaces/address", name="workspace_address", response_model=Envelope[WorkspaceAddressOut])
def workspace_address(request: Request, name: str = "", db: Session = Depends(platform_db)) -> JSONResponse:
    """Live preview of the web address a workspace name gives (sign-up form)."""
    ratelimit.hit("address", client_ip(request) or "unknown")
    slug = slugify(name)
    if not slug:
        raise validation_error({"name": NO_SLUG})
    return ok(
        WorkspaceAddressOut(
            slug=slug, url=get_settings().workspace_url(slug), available=not _slug_unavailable(db, slug)
        )
    )


@router.post(
    "/auth/signup", name="auth_signup", response_model=Envelope[SignupOut], status_code=201, dependencies=pre_session
)
def signup(body: SignupIn, request: Request, db: Session = Depends(platform_db)) -> JSONResponse:
    s = get_settings()
    if not s.signup_open:
        raise ApiError(403, "signup_closed", s.signup_closed_message or "Sign-up is closed for now.")

    errors = FieldErrors()
    first_name = errors.required("user.first_name", body.user.first_name)
    errors.length("user.first_name", first_name, 1, 100, "First name")
    last_name = errors.required("user.last_name", body.user.last_name)
    errors.length("user.last_name", last_name, 1, 100, "Last name")
    email = errors.email("user.email", body.user.email)
    mobile = normalise_mobile(body.user.mobile_number)
    if not mobile:
        errors.add("user.mobile_number", REQUIRED)
    elif not MOBILE_RE.match(mobile):
        errors.add("user.mobile_number", BAD_MOBILE)
    org_name = errors.required("organization.name", body.organization.name)
    errors.length("organization.name", org_name, 2, 100, "Workspace name")
    slug = slugify(org_name) if org_name else ""
    if org_name and not slug:
        errors.add("organization.name", NO_SLUG)
    password = body.user.password or ""
    if not password:
        errors.add("user.password", REQUIRED)
    elif problem := password_problem(password):
        errors.add("user.password", problem)
    errors.raise_if_any()
    assert first_name and last_name and email and org_name

    ratelimit.hit("signup", client_ip(request) or "unknown")
    if _slug_unavailable(db, slug):
        raise ApiError(409, "slug_taken", SLUG_TAKEN)
    if db.scalar(select(exists().where(User.email == email))):
        raise ApiError(409, "email_taken", EMAIL_TAKEN)

    organization, user = create_workspace(
        db,
        organization_name=org_name,
        slug=slug,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        mobile_number=mobile,
    )
    token = random_token()
    issued = codes.issue_code(
        db,
        user_id=user.id,
        organization_id=organization.id,
        purpose="signup",
        channel="email",
        destination=email,
        token_hash=sha256(token),
    )
    audit.write(
        db, organization_id=organization.id, action="signup", entity_type="organization", entity_id=organization.id,
        after={"name": org_name, "slug": slug, "email": email}, actor=two_step.actor_of(user),
    )  # fmt: skip
    try:
        db.commit()
    except IntegrityError:
        # Two sign-ups raced for the same address or email.
        db.rollback()
        if _slug_unavailable(db, slug):
            raise ApiError(409, "slug_taken", SLUG_TAKEN) from None
        raise ApiError(409, "email_taken", EMAIL_TAKEN) from None

    send_mail(emails.signup_code(email, first_name, issued.code, int(codes.CODE_TTL.total_seconds() // 60)))
    return ok(
        SignupOut(
            organization=OrganizationOut.model_validate(organization),
            user=UserOut.model_validate(user),
            email_verification_required=s.email_verification_required,
            mobile_verification_required=s.mobile_verification_required,
            verification_token=token,
            code_expires_at=issued.row.expires_at,
            resend_available_at=issued.row.resend_available_at,
        ),
        status_code=201,
    )


def _channel(value: str | None) -> str:
    channel = value or "email"
    if channel not in ("email", "sms"):
        raise validation_error({"channel": "This value isn't valid."})
    return channel


@router.post(
    "/auth/signup/verify", name="auth_signup_verify", response_model=Envelope[VerifyOut], dependencies=pre_session
)
def signup_verify(body: VerifyIn, db: Session = Depends(platform_db)) -> JSONResponse:
    channel = _channel(body.channel)
    code = (body.code or "").strip()
    if not code:
        raise validation_error({"code": REQUIRED})
    if not body.verification_token:
        raise ApiError(400, "invalid_code", codes.INVALID_CODE)
    row = codes.verify_for_token(db, body.verification_token, channel, code)
    user = db.get(User, row.user_id)
    assert user is not None
    now = clock.now()
    if channel == "email":
        user.is_email_verified, user.email_verified_at = True, now
    else:
        user.is_otp_verified, user.otp_verified_at = True, now
    db.commit()
    s = get_settings()
    done = (not s.email_verification_required or user.is_email_verified) and (
        not s.mobile_verification_required or user.is_otp_verified
    )
    return ok(VerifyOut(is_email_verified=user.is_email_verified, is_otp_verified=user.is_otp_verified, done=done))


@router.post(
    "/auth/signup/resend", name="auth_signup_resend", response_model=Envelope[CodeTimesOut], dependencies=pre_session
)
def signup_resend(body: ResendIn, db: Session = Depends(platform_db)) -> JSONResponse:
    channel = _channel(body.channel)
    token = body.verification_token or ""
    latest = codes.latest_for_token(db, token, channel) if token else None
    if latest is None:
        raise ApiError(400, "invalid_code", codes.INVALID_CODE)
    now = clock.now()
    if now < latest.resend_available_at:
        wait = math.ceil((latest.resend_available_at - now).total_seconds())
        raise ApiError(
            429,
            "rate_limited",
            "Wait a moment before asking for another code.",
            {"retry_after": wait},
            headers={"Retry-After": str(wait)},
        )
    user = db.get(User, latest.user_id)
    assert user is not None
    ratelimit.hit("codes", f"user:{user.id}", "Wait a moment before asking for another code.")
    issued = codes.issue_code(
        db,
        user_id=user.id,
        organization_id=latest.organization_id,
        purpose=latest.purpose,
        channel=channel,
        destination=latest.destination,
        token_hash=sha256(token),
    )
    db.commit()
    send_mail(emails.signup_code(user.email, user.first_name, issued.code, int(codes.CODE_TTL.total_seconds() // 60)))
    return ok(CodeTimesOut(code_expires_at=issued.row.expires_at, resend_available_at=issued.row.resend_available_at))


# --- Sign-in ----------------------------------------------------------------------------------


def _complete_sign_in(
    db: Session,
    request: Request,
    host: HostInfo,
    user: User,
    info: MembershipInfo | None,
    remember: bool,
    requires_selection: bool,
    *,
    method: str = "password",
    two_step_passed: str | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    """A new sign-in: sign out every other device (plan 4.7), start a session, set the cookies.

    Phase 07: the one place that decides "challenge or session" (4.13), so every way in (password, magic link,
    invite accept) gets two-step sign-in for free. Unless the caller already checked a code (`two_step_passed`
    says how: 'totp', 'recovery' or 'setup'), an account with two-step on is answered 401 two_step_required,
    and one that must set it up 401 two_step_setup_required, before any other device is signed out.
    `method` names the way in for the challenge and the audit entry; `extra` adds fields to the reply."""
    if two_step_passed is None:
        two_step.gate(
            db, user, info, host=host.hostname, remember=remember, requires_selection=requires_selection,
            method=method, ip=client_ip(request),
        )  # fmt: skip
    device = device_of(request)
    new_device = device is None
    device = device or random_token()
    sessions.revoke(db, user_id=user.id, reason="signed_in_elsewhere")
    issued = sessions.start_session(
        db,
        user_id=user.id,
        organization_id=info.organization.id if info else None,
        host=host.hostname,
        remember=remember,
        device_id=device,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    now = clock.now()
    user.last_login_at = now
    if two_step_passed is not None:
        two_step.mark_passed(db, issued.row, two_step_passed)  # the handoff's workspace session inherits it
    if info is not None:
        info.membership.last_seen_at = now
        audit.write(
            db, organization_id=info.organization.id, action="login", entity_type="user", entity_id=user.id,
            after={"method": method, "two_step": two_step_passed, "remember": remember},
            actor=two_step.actor_of(user),
        )  # fmt: skip
    reply = build_login(db, user, info, memberships_of(db, user.id), issued, requires_selection)
    db.commit()
    response = ok({**reply.model_dump(mode="json"), **extra} if extra else reply)
    sessions.set_cookies(response, issued)
    if new_device:
        sessions.set_device_cookie(response, device)
    return response


@router.post("/auth/login", name="auth_login", response_model=Envelope[LoginOut], dependencies=pre_session)
def login(
    body: LoginIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    errors = FieldErrors()
    email = errors.email("email", body.email)
    if not body.password:
        errors.add("password", REQUIRED)
    errors.raise_if_any()
    assert email is not None

    ratelimit.hit("login", client_ip(request) or "unknown")
    # The lockout counts per device; a browser without the device cookie counts by IP.
    device = device_of(request) or f"ip:{client_ip(request)}"
    ratelimit.check_lockout(email, device)

    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(user.password_hash if user else None, body.password or "")

    info: MembershipInfo | None = None
    organization: Organization | None = None
    requires_selection = False
    slug = host.slug if host.is_workspace else (body.organization_slug or "").strip().lower() or None
    if user is not None and password_ok and user.is_active:
        if slug is not None:
            organization = workspace_by_slug(db, slug)
            info = membership_in(db, user.id, organization.id) if organization else None
        else:
            all_memberships = memberships_of(db, user.id)
            if len(all_memberships) == 1:
                info = all_memberships[0]
            requires_selection = len(all_memberships) > 1

    # The right password for a member whose sign-in is off: say so (only after the password proved who it is).
    proven = user is not None and password_ok and user.is_active
    if (
        proven
        and user is not None
        and organization is not None
        and info is None
        and _sign_in_off(db, user.id, organization.id)
    ):
        ratelimit.clear_failed_logins(email, device)
        raise ApiError(403, "membership_inactive", MEMBERSHIP_INACTIVE)
    # Wrong password, unknown email, or not a member of this workspace: one answer for all three.
    if user is None or not password_ok or not user.is_active or (slug is not None and info is None):
        failures = ratelimit.record_failed_login(email, device)
        if user is not None and failures == ratelimit.LOCKOUT_ATTEMPTS:  # phase 07: lockouts are audited
            two_step.record_password_lockout(db, user, workspace_by_slug(db, slug), slug is not None)
        raise _invalid_credentials()
    ratelimit.clear_failed_logins(email, device)
    if host.is_workspace and info is not None and info.organization.is_suspended:
        raise ApiError(403, "workspace_suspended", "This workspace is suspended. Contact your admin.")
    return _complete_sign_in(db, request, host, user, info, body.remember, requires_selection)


@router.post("/auth/handoff", name="auth_handoff", response_model=Envelope[UrlOut])
def handoff(
    body: HandoffIn, request: Request, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """A one-time code (60 s) that carries this sign-in to a workspace's own address (plan 3.5)."""
    next_path = body.next or "/app"
    if not _is_app_path(next_path):
        raise validation_error({"next": "Choose a page inside the app."})
    organization_id = body.organization_id or auth.session.organization_id
    if organization_id is None:
        raise validation_error({"organization_id": REQUIRED})
    info = membership_in(db, auth.user.id, organization_id)
    if info is None:
        raise forbidden()
    if info.organization.is_suspended:
        raise ApiError(403, "workspace_suspended", "This workspace is suspended. Contact your admin.")
    token = random_token()
    db.add(
        AuthToken(
            kind="handoff",
            token_hash=sha256(token),
            user_id=auth.user.id,
            organization_id=organization_id,
            family_id=auth.session.family_id,
            next_path=next_path,
            remember=auth.session.remember,
            expires_at=clock.now() + HANDOFF_TTL,
            created_ip=sessions.clean_ip(client_ip(request)),
        )
    )
    db.commit()
    url = (
        f"{get_settings().workspace_url(info.organization.slug)}/continue#code={token}&next={quote(next_path, safe='')}"
    )
    return ok(UrlOut(url=url))


def _is_app_path(path: str) -> bool:
    """Only same-host paths inside the app: /app, /app/..., /app?..., never //host or backslashes."""
    return (path == "/app" or path[:5] in ("/app/", "/app?", "/app#")) and "//" not in path and "\\" not in path


def _take_token(db: Session, token: str | None, kind: str) -> AuthToken:
    """A one-time token that is unused and not expired, marked used; else 400 invalid_code."""
    row = (
        db.scalar(
            select(AuthToken).where(AuthToken.token_hash == sha256(token), AuthToken.kind == kind).with_for_update()
        )
        if token
        else None
    )
    if row is None or row.used_at is not None or row.expires_at <= clock.now():
        raise ApiError(400, "invalid_code", LINK_INVALID)
    row.used_at = clock.now()
    return row


@router.post(
    "/auth/handoff/redeem", name="auth_handoff_redeem", response_model=Envelope[LoginOut], dependencies=pre_session
)
def handoff_redeem(
    body: CodeIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    """On the workspace host: turn the handoff code into a session for this host, same sign-in family."""
    if not host.is_workspace:
        raise ApiError(400, "invalid_code", LINK_INVALID)
    row = _take_token(db, body.code, "handoff")
    organization = workspace_by_slug(db, host.slug)
    if organization is None or row.organization_id != organization.id or row.family_id is None:
        raise ApiError(400, "invalid_code", LINK_INVALID)
    source = db.scalar(
        select(UserSession)
        .where(UserSession.family_id == row.family_id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at)
        .limit(1)
    )
    user = db.get(User, row.user_id)
    info = membership_in(db, row.user_id, organization.id)
    if source is None or not sessions.is_live(source) or user is None or not user.is_active or info is None:
        raise ApiError(400, "invalid_code", LINK_INVALID)
    issued = sessions.start_session(
        db,
        user_id=user.id,
        organization_id=organization.id,
        host=host.hostname,
        remember=row.remember,
        device_id=device_of(request),
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        family_id=row.family_id,
        absolute_expires_at=source.absolute_expires_at,
    )
    info.membership.last_seen_at = clock.now()
    if source.organization_id is None:
        # A root sign-in that picked this workspace: its first entry into it (one with a workspace was
        # recorded at sign-in).
        audit.write(
            db, organization_id=organization.id, action="login", entity_type="user", entity_id=user.id,
            after={"method": "handoff"}, actor=two_step.actor_of(user),
        )  # fmt: skip
    reply = build_login(db, user, info, memberships_of(db, user.id), issued, False)
    db.commit()
    response = ok(reply)
    sessions.set_cookies(response, issued)
    return response


@router.get("/auth/workspace", name="auth_workspace", response_model=Envelope[WorkspaceInfoOut])
def auth_workspace(
    slug: str | None = None, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    """The workspace of this host (sign-in title); on the root host, the one named by ?slug=."""
    target = host.slug if host.is_workspace else (slug or "").strip().lower()
    organization = workspace_by_slug(db, target)
    moved = False
    if organization is None and target:  # an old address (phase 12 4.10): the sign-in page goes to the new one
        organization = operator.moved_to(db, target)
        moved = organization is not None
    if organization is None or organization.status == "deleting":
        raise ApiError(404, "workspace_not_found", WORKSPACE_NOT_FOUND)
    return ok(
        WorkspaceInfoOut(
            name=organization.name,
            slug=organization.slug,
            url=get_settings().workspace_url(organization.slug),
            moved=moved,
        )
    )


@router.post("/auth/logout", name="auth_logout", response_model=Envelope[Empty], dependencies=pre_session)
def logout(request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)) -> JSONResponse:
    """Sign out: end this sign-in on every host it reached, and clear the cookies."""
    s = get_settings()
    row: UserSession | None = None
    access = request.cookies.get(s.access_cookie)
    session_id = read_access_token(access, s.secret_key, int(clock.now().timestamp())) if access else None
    if session_id is not None:
        row = db.get(UserSession, session_id)
        if row is not None and row.host == host.hostname and sessions.is_live(row):
            header = request.headers.get("x-csrf-token", "")
            if not header or not same(header, sessions.csrf_for(row)):
                raise ApiError(403, "csrf_failed", CSRF_FAILED)
    if row is None and (refresh_token := request.cookies.get(s.refresh_cookie)):
        row = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == sha256(refresh_token)))
    if row is not None and row.host == host.hostname:
        sessions.revoke(db, user_id=row.user_id, reason="logout", only_family=row.family_id)
        if row.organization_id is not None:
            audit.write(
                db, organization_id=row.organization_id, action="logout", entity_type="user", entity_id=row.user_id,
                actor=audit.actor_for(db, row.user_id),
            )  # fmt: skip
        db.commit()
    response = ok({})
    sessions.clear_cookies(response)
    return response


# --- Links by email: reset password, magic link, find workspaces ------------------------------
# Each answers {} whether or not the email has an account (plan 4.9).


def _email_only(body: EmailIn) -> str:
    errors = FieldErrors()
    email = errors.email("email", body.email)
    errors.raise_if_any()
    assert email is not None
    return email


def _active_user(db: Session, email: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))
    return user if user is not None and user.is_active else None


def _target_workspace(db: Session, body: EmailIn, host: HostInfo, user: User) -> tuple[bool, Organization | None]:
    """(allowed, workspace) for a link: a named or current workspace must be one the person belongs to."""
    slug = host.slug if host.is_workspace else (body.organization_slug or "").strip().lower() or None
    if slug is None:
        return True, None
    organization = workspace_by_slug(db, slug)
    if organization is None or membership_in(db, user.id, organization.id) is None:
        return False, None
    return True, organization


@router.post(
    "/auth/password/forgot", name="auth_password_forgot", response_model=Envelope[Empty], dependencies=pre_session
)
def password_forgot(
    body: EmailIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    email = _email_only(body)
    ratelimit.hit("password_reset", email)
    user = _active_user(db, email)
    if user is not None:
        allowed, organization = _target_workspace(db, body, host, user)
        token = random_token()
        db.add(
            AuthToken(
                kind="password_reset",
                token_hash=sha256(token),
                user_id=user.id,
                organization_id=organization.id if organization else None,
                expires_at=clock.now() + RESET_TTL,
                created_ip=sessions.clean_ip(client_ip(request)),
            )
        )
        db.commit()
        base = _base_url(organization.slug if organization and allowed else None)
        send_mail(emails.password_reset(user.email, user.first_name, f"{base}/reset-password#token={token}"))
    return ok({})


@router.post(
    "/auth/password/reset", name="auth_password_reset", response_model=Envelope[Empty], dependencies=pre_session
)
def password_reset(body: ResetPasswordIn, db: Session = Depends(platform_db)) -> JSONResponse:
    password = body.password or ""
    if not password:
        raise validation_error({"password": REQUIRED})
    if problem := password_problem(password):
        raise validation_error({"password": problem})
    row = _take_token(db, body.token, "password_reset")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ApiError(400, "invalid_code", LINK_INVALID)
    # Phase 07: the largest minimum length among the person's workspaces (4.12); the link stays unused.
    if problem := security_settings.password_problem_for_user(db, user.id, password):
        raise validation_error({"password": problem})
    _set_password(db, user, password)
    sessions.revoke(db, user_id=user.id, reason="password_changed")
    two_step.audit_account(db, user, "reset_password", actor=two_step.actor_of(user))
    db.commit()
    ratelimit.clear_failed_logins(user.email)
    return ok({})


def _set_password(db: Session, user: User, password: str) -> None:
    user.password_hash = hash_password(password)
    user.password_changed_at = clock.now()


@router.post("/auth/magic-link", name="auth_magic_link", response_model=Envelope[Empty], dependencies=pre_session)
def magic_link(
    body: EmailIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    email = _email_only(body)
    ratelimit.hit("magic_link", email)
    user = _active_user(db, email)
    if user is not None:
        allowed, organization = _target_workspace(db, body, host, user)
        if allowed:
            token = random_token()
            db.add(
                AuthToken(
                    kind="magic_link",
                    token_hash=sha256(token),
                    user_id=user.id,
                    organization_id=organization.id if organization else None,
                    expires_at=clock.now() + MAGIC_LINK_TTL,
                    created_ip=sessions.clean_ip(client_ip(request)),
                )
            )
            db.commit()
            base = _base_url(organization.slug if organization else None)
            send_mail(
                emails.magic_link(
                    user.email,
                    user.first_name,
                    f"{base}/magic-link#token={token}",
                    organization.name if organization else None,
                )
            )
    return ok({})


@router.post(
    "/auth/magic-link/redeem",
    name="auth_magic_link_redeem",
    response_model=Envelope[LoginOut],
    dependencies=pre_session,
)
def magic_link_redeem(
    body: TokenIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    row = _take_token(db, body.token, "magic_link")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ApiError(400, "invalid_code", LINK_INVALID)
    info: MembershipInfo | None = None
    requires_selection = False
    if row.organization_id is not None:
        organization = workspace_by_slug(db, host.slug) if host.is_workspace else None
        if organization is None or organization.id != row.organization_id:
            raise ApiError(400, "invalid_code", LINK_INVALID)
        info = membership_in(db, user.id, organization.id)
        if info is None:
            raise ApiError(400, "invalid_code", LINK_INVALID)
    else:
        if host.is_workspace:
            raise ApiError(400, "invalid_code", LINK_INVALID)
        all_memberships = memberships_of(db, user.id)
        info = all_memberships[0] if len(all_memberships) == 1 else None
        requires_selection = len(all_memberships) > 1
    # Following the link proves the person reads this inbox.
    if not user.is_email_verified:
        user.is_email_verified, user.email_verified_at = True, clock.now()
    return _complete_sign_in(db, request, host, user, info, False, requires_selection, method="magic_link")


@router.post(
    "/auth/find-workspaces", name="auth_find_workspaces", response_model=Envelope[Empty], dependencies=pre_session
)
def find_workspaces(body: EmailIn, db: Session = Depends(platform_db)) -> JSONResponse:
    email = _email_only(body)
    ratelimit.hit("find_workspaces", email)
    user = _active_user(db, email)
    if user is not None:
        found = memberships_of(db, user.id)
        if found:
            s = get_settings()
            send_mail(
                emails.find_workspaces(
                    user.email,
                    user.first_name,
                    [(m.organization.name, f"{s.workspace_url(m.organization.slug)}/login") for m in found],
                )
            )
    return ok({})
