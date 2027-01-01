"""The signed-in person: profile, password, invitations (plan 6.1, "GET /me" and friends)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, current_auth, get_db
from app.core import clock, ratelimit
from app.core.envelope import ERROR_RESPONSES, REQUIRED, ApiError, Envelope, ok
from app.core.passwords import hash_password, verify_password
from app.core.validation import BAD_MOBILE, MOBILE_RE, FieldErrors, normalise_mobile
from app.governance import security_settings, two_step
from app.schemas import Empty, MeOut, MePatchIn, PasswordChangeIn
from app.services import sessions
from app.services.accounts import build_me

router = APIRouter(tags=["me"], responses=ERROR_RESPONSES)


@router.get("/me", name="me_get", response_model=Envelope[MeOut])
def me_get(auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(build_me(db, auth.user, auth.membership))


@router.patch("/me", name="me_update", response_model=Envelope[MeOut])
def me_update(body: MePatchIn, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """User Settings: full name and mobile number. Fields left out are kept."""
    errors = FieldErrors()
    sent = body.model_fields_set
    user = auth.user
    if "first_name" in sent:
        first_name = errors.required("first_name", body.first_name)
        errors.length("first_name", first_name, 1, 100, "First name")
    if "last_name" in sent:
        last_name = (body.last_name or "").strip()
        errors.length("last_name", last_name or None, 1, 100, "Last name")
    mobile = normalise_mobile(body.mobile_number) if "mobile_number" in sent else None
    if mobile is not None and not MOBILE_RE.match(mobile):
        errors.add("mobile_number", BAD_MOBILE)
    errors.raise_if_any()
    if "first_name" in sent and first_name:
        user.first_name = first_name
    if "last_name" in sent:
        user.last_name = last_name
    if "mobile_number" in sent:
        user.mobile_number = mobile
    db.commit()
    return ok(build_me(db, user, auth.membership))


@router.post("/me/password", name="me_change_password", response_model=Envelope[Empty])
def me_change_password(
    body: PasswordChangeIn, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Needs the current password; signs the person out on every other device (plan 4.5)."""
    errors = FieldErrors()
    if not body.current_password:
        errors.add("current_password", REQUIRED)
    if not body.new_password:
        errors.add("new_password", REQUIRED)
    # Phase 07: the largest minimum length among the person's workspaces (4.12).
    elif problem := security_settings.password_problem_for_user(db, auth.user.id, body.new_password):
        errors.add("new_password", problem)
    errors.raise_if_any()
    user = auth.user
    if not verify_password(user.password_hash, body.current_password or ""):
        raise ApiError(
            400, "invalid_credentials", "That isn't your current password.",
            {"fields": {"current_password": "That isn't your current password."}},
        )  # fmt: skip
    assert body.new_password is not None
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = clock.now()
    sessions.revoke(db, user_id=user.id, reason="password_changed", keep_family=auth.session.family_id)
    two_step.audit_account(db, user, "change_password")
    db.commit()
    ratelimit.clear_failed_logins(user.email)
    return ok({})


# GET /me/invitations and accepting one live in app/api/invitations.py (phase 07).
