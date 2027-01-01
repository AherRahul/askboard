"""Two-step sign-in endpoints (plan 07 sections 6.3, 6.9 and 6.10).

- `/me/two-step...`: the signed-in person's own setup, recovery codes and turning it off (User Settings).
- `/auth/two-step/...`: public, holding the challenge token a sign-in answered with instead of a session.
  Verify turns it into the session; setup and enable are the forced setup of a workspace that requires it.
- `/workspace/two-step-policy`: the Security & access switch "Require two-step sign-in".
- `/members/{user_id}/two-step/reset`: an admin's "Reset two-step sign-in (lost phone)".

The rules themselves live in `app.governance.two_step`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.auth import _complete_sign_in, pre_session
from app.api.deps import Auth, client_ip, current_auth, get_db, host_info, platform_db, require, require_any
from app.core import audit, clock, ratelimit
from app.core.envelope import ERROR_RESPONSES, REQUIRED, ApiError, Envelope, ok, validation_error
from app.core.hosts import HostInfo
from app.governance import two_step
from app.governance.two_step_schemas import (
    ChallengeEnableIn,
    ChallengeIn,
    ChallengeVerifyIn,
    ForcedSetupOut,
    RecoveryCodesOut,
    TwoStepCodeIn,
    TwoStepDisabledOut,
    TwoStepEnabledOut,
    TwoStepLoginOut,
    TwoStepOut,
    TwoStepPolicyIn,
    TwoStepPolicyOut,
    TwoStepSetupOut,
)
from app.models import Organization
from app.schemas import Empty
from app.services import sessions
from app.services.workspace import get_value, put_setting

router = APIRouter(tags=["two-step"], responses=ERROR_RESPONSES)


# --- The signed-in person (User Settings) --------------------------------------------------------------------


@router.get("/me/two-step", name="me_two_step_get", response_model=Envelope[TwoStepOut])
def me_two_step(auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(two_step.state(db, auth.user, auth.session))


@router.post("/me/two-step/setup", name="me_two_step_setup", response_model=Envelope[TwoStepSetupOut])
def me_two_step_setup(auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """A new secret for the QR code; nothing changes until the first code confirms it (10 minutes)."""
    reply = two_step.start_setup(db, auth.user)
    db.commit()
    return ok(reply)


@router.post("/me/two-step/enable", name="me_two_step_enable", response_model=Envelope[TwoStepEnabledOut])
def me_two_step_enable(
    body: TwoStepCodeIn, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Turn on: the code proves the app has the secret. Other devices' sign-ins end, since they never passed
    a code; this one counts as passed (it just typed one)."""
    codes = two_step.confirm_setup(db, auth.user, body.code)
    sessions.revoke(db, user_id=auth.user.id, reason="two_step_enabled", keep_family=auth.session.family_id)
    two_step.mark_passed(db, auth.session, "setup")
    two_step.audit_account(db, auth.user, "enable_two_step")
    db.commit()
    return ok(TwoStepEnabledOut(enabled=True, recovery_codes=codes))


@router.post(
    "/me/two-step/recovery-codes", name="me_two_step_recovery_codes", response_model=Envelope[RecoveryCodesOut]
)
def me_two_step_recovery_codes(
    body: TwoStepCodeIn, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """ "Make new codes": needs a current code from the app; the old codes stop working at once."""
    codes = two_step.renew_recovery_codes(db, auth.user, body.code)
    two_step.audit_account(db, auth.user, "regenerate_recovery_codes")
    db.commit()
    return ok(RecoveryCodesOut(recovery_codes=codes))


@router.post("/me/two-step/disable", name="me_two_step_disable", response_model=Envelope[TwoStepDisabledOut])
def me_two_step_disable(
    body: TwoStepCodeIn, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """ "Turn off": a current code or a recovery code; refused while a workspace of theirs requires it."""
    proof = two_step.turn_off(db, auth.user, body.code)
    two_step.audit_account(db, auth.user, "disable_two_step", {"proof": proof})
    db.commit()
    return ok(TwoStepDisabledOut(enabled=False))


# --- At sign-in (public, with the challenge token) -----------------------------------------------------------


@router.post(
    "/auth/two-step/verify", name="auth_two_step_verify", response_model=Envelope[TwoStepLoginOut],
    dependencies=pre_session,
)  # fmt: skip
def auth_two_step_verify(
    body: ChallengeVerifyIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    """A 6-digit code (or a recovery code) for the challenge; the reply is the phase 00 sign-in reply, with
    `recovery_codes_left` when a recovery code was used."""
    ratelimit.hit("login", client_ip(request) or "unknown")
    if not (body.code or "").strip() and not (body.recovery_code or "").strip():
        raise validation_error({"code": REQUIRED})
    row, user = two_step.open_challenge(db, body.challenge_token, two_step.CHALLENGE, host.hostname)
    proof = two_step.answer_challenge(db, row, user, body.code, body.recovery_code)
    info = two_step.challenge_membership(db, row, user)
    meta = row.meta or {}
    extra = {"recovery_codes_left": two_step.recovery_codes_left(db, user.id)} if proof == "recovery" else None
    return _complete_sign_in(
        db, request, host, user, info, row.remember, bool(meta.get("requires_selection")),
        method=str(meta.get("method") or "password"), two_step_passed=proof, extra=extra,
    )  # fmt: skip


@router.post(
    "/auth/two-step/setup", name="auth_two_step_setup", response_model=Envelope[ForcedSetupOut],
    dependencies=pre_session,
)  # fmt: skip
def auth_two_step_setup(
    body: ChallengeIn, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    """Forced setup (3.24): the secret for the QR code, for the person holding a setup token."""
    row, user = two_step.open_challenge(db, body.challenge_token, two_step.SETUP, host.hostname)
    setup = two_step.start_setup(db, user)
    meta = row.meta or {}
    organization = db.get(Organization, row.organization_id) if row.organization_id is not None else None
    db.commit()
    return ok(
        ForcedSetupOut(
            **setup.model_dump(),
            workspace_name=organization.name if organization else None,
            reason=str(meta.get("reason") or "required"),
        )
    )


@router.post(
    "/auth/two-step/enable", name="auth_two_step_enable", response_model=Envelope[TwoStepLoginOut],
    dependencies=pre_session,
)  # fmt: skip
def auth_two_step_enable(
    body: ChallengeEnableIn, request: Request, db: Session = Depends(platform_db), host: HostInfo = Depends(host_info)
) -> JSONResponse:
    """Forced setup's "Turn on": the sign-in reply, plus the recovery codes (shown once)."""
    ratelimit.hit("login", client_ip(request) or "unknown")
    row, user = two_step.open_challenge(db, body.challenge_token, two_step.SETUP, host.hostname)
    codes = two_step.confirm_setup(db, user, body.code)
    two_step.audit_account(db, user, "enable_two_step", {"forced": True}, actor=two_step.actor_of(user))
    row.used_at = clock.now()
    info = two_step.challenge_membership(db, row, user)
    meta = row.meta or {}
    return _complete_sign_in(
        db, request, host, user, info, row.remember, bool(meta.get("requires_selection")),
        method=str(meta.get("method") or "password"), two_step_passed="setup", extra={"recovery_codes": codes},
    )  # fmt: skip


# --- The workspace's policy (Settings > Security & access) ---------------------------------------------------


@router.get(
    "/workspace/two-step-policy", name="workspace_two_step_policy_get", response_model=Envelope[TwoStepPolicyOut]
)
def two_step_policy_get(
    auth: Auth = Depends(require_any("organization.read", "organization.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(two_step.policy(db, auth.org_id, auth.user, auth.session))


@router.put(
    "/workspace/two-step-policy", name="workspace_two_step_policy_update", response_model=Envelope[TwoStepPolicyOut]
)
def two_step_policy_update(
    body: TwoStepPolicyIn, auth: Auth = Depends(require("organization.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    """`{"required": true}` needs two-step on for yourself and passed in this sign-in (409
    two_step_needed_first), so an admin can't lock everyone into something they haven't tried. Members
    without it set it up at their next sign-in; open sessions carry on until then."""
    if body.required is None:
        raise validation_error({"required": REQUIRED})
    current = two_step.policy(db, auth.org_id, auth.user, auth.session)
    if body.required and not (current.you_have_two_step and current.this_session_passed):
        raise ApiError(409, "two_step_needed_first", two_step.NEEDED_FIRST)
    before = bool(get_value(db, auth.org_id, "two_step_required"))
    if before != body.required:
        put_setting(db, auth.org_id, auth.user.id, "two_step_required", "true" if body.required else "false")
        audit.write(
            db, organization_id=auth.org_id, action="update", entity_type="workspace_settings", entity_id=auth.org_id,
            before={"two_step_required": before}, after={"two_step_required": body.required},
        )  # fmt: skip
        db.commit()
    return ok(two_step.policy(db, auth.org_id, auth.user, auth.session))


# --- An admin's reset (Users & access row menu) --------------------------------------------------------------


@router.post("/members/{user_id}/two-step/reset", name="member_two_step_reset", response_model=Envelope[Empty])
def member_two_step_reset(
    user_id: int, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Lost phone: their secret and recovery codes go, and they set it up again at their next sign-in."""
    two_step.reset_member(db, auth.org_id, user_id)
    db.commit()
    return ok({})
