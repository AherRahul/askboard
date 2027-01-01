"""Two-step sign-in for an account (plan 07 sections 3.23, 3.24, 4.6, 4.12, 4.13 and 5.14).

The account is global, so two-step sign-in is too: one secret per person, whatever workspaces they belong to.

- Setup: "Set up" makes a pending secret (encrypted, 10 minutes); the first right code turns it on, and the
  reply carries 10 recovery codes, shown once and stored only as keyed hashes.
- Codes: TOTP from `app.governance.totp`, one step of drift either way, a used step is refused (replay). Five
  wrong codes within 15 minutes lock code entry for that account for 15 minutes; recovery codes still work.
- Sign-in: `gate()` runs inside phase 00's `_complete_sign_in` before any session exists. An account with
  two-step on gets 401 `two_step_required` with a 5-minute challenge token; one without it, whose workspace
  requires it or whose admin reset it, gets 401 `two_step_setup_required` with a 15-minute setup token.
  `POST /auth/two-step/verify` (or the forced setup's enable) turns the token into the session.
- The "passed" mark: a successful code writes an `auth_tokens` row of kind `two_step_passed` on the sign-in's
  session family. The root-host session and the workspace session its handoff makes share that family, so
  the code is asked once, and `this_session_passed` (needed to require two-step for a workspace) reads it.
- Turning it off needs a current code (or a recovery code) and is refused while a workspace requires it.
  An admin reset wipes the secret and codes and forces setup at the next sign-in to that workspace.

Every change is written to the audit log of each workspace the person belongs to (an admin reset: only the
admin's workspace). Codes, secrets and tokens never enter an entry.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.crypto import get_keyring
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.core.redis import get_redis
from app.core.security import random_token, sha256
from app.governance import totp
from app.governance.security_settings import values_for, workspace_ids_of
from app.governance.two_step_schemas import RequiredByOut, TwoStepOut, TwoStepPolicyOut, TwoStepSetupOut
from app.models import AuthToken, Membership, Organization, User, UserRecoveryCode, UserSession, UserTwoStep
from app.services.accounts import MembershipInfo, membership_in, memberships_of
from app.services.workspace import get_value

SKIP = {"skip_org_scope": True}

# auth_tokens kinds (5.1)
CHALLENGE = "two_step_challenge"
SETUP = "two_step_setup"
PASSED = "two_step_passed"

CHALLENGE_TTL = timedelta(minutes=5)
SETUP_TOKEN_TTL = timedelta(minutes=15)
PENDING_TTL = timedelta(minutes=10)
MAX_WRONG_CODES = 5
LOCK_TIME = timedelta(minutes=15)
# Wrong recovery codes one challenge may take before it ends (each challenge needs the password again).
MAX_WRONG_RECOVERY = 5

CODE_NEEDED = "Type the code from your authenticator app."
SETUP_NEEDED = "{workspace} asks everyone to use two-step sign-in. Set it up to continue."
RESET_SETUP = "An admin reset your two-step sign-in. Set it up again to continue."
INVALID_CODE = "That code isn't right."
SETUP_CODE_WRONG = "That code isn't right. Check the time on your phone and try again."
TOO_MANY = "Too many tries. Wait 15 minutes, or use a recovery code."
CHALLENGE_EXPIRED = "Sign in again."
SETUP_EXPIRED = "This setup ran out. Start again."
ALREADY_ON = "Two-step sign-in is already on."
NOT_ON = "Two-step sign-in isn't on."
REQUIRED_BY_WORKSPACE = "Your workspace requires two-step sign-in."
NEEDED_FIRST = "Turn on two-step sign-in for your own account first."


# --- Errors --------------------------------------------------------------------------------------------------


def _challenge_expired() -> ApiError:
    return ApiError(401, "challenge_expired", CHALLENGE_EXPIRED)


def _setup_expired() -> ApiError:
    return ApiError(410, "setup_expired", SETUP_EXPIRED)


def _too_many(locked_until: datetime) -> ApiError:
    wait = max(int((locked_until - clock.now()).total_seconds()), 1)
    return ApiError(429, "too_many_attempts", TOO_MANY, {"retry_after": wait}, headers={"Retry-After": str(wait)})


# --- The account's row ---------------------------------------------------------------------------------------


def _aad(user_id: int, pending: bool = False) -> str:
    """Binds the ciphertext to its row and column, so a secret copied to another account fails to decrypt."""
    return f"user_two_step:{user_id}:{'pending' if pending else 'secret'}"


def is_on(row: UserTwoStep | None) -> bool:
    return row is not None and row.secret_encrypted is not None and row.enabled_at is not None


def row_for(db: Session, user_id: int, *, lock: bool = False) -> UserTwoStep | None:
    """The account's row; `lock` holds it (FOR UPDATE) so two code checks can't both use one step."""
    return db.get(UserTwoStep, user_id, with_for_update=lock)


def enabled(db: Session, user_id: int) -> bool:
    return is_on(row_for(db, user_id))


def _key(row: UserTwoStep) -> bytes:
    assert row.secret_encrypted is not None and row.secret_key_version is not None
    text = get_keyring().decrypt(row.secret_encrypted, row.secret_key_version, _aad(row.user_id))
    return totp.from_base32(text)


def _fail_key(user_id: int) -> str:
    return f"2fa:fail:{user_id}"  # plan 5.16: the wrong-code count, 15 minutes from the first one


def actor_of(user: User) -> dict[str, Any]:
    """Audit actor fields for flows with no session yet (sign-in, forced setup)."""
    return {"user_id": user.id, "email": user.email, "name": f"{user.first_name} {user.last_name}".strip()}


def audit_account(
    db: Session, user: User, action: str, after: dict[str, Any] | None = None, *, actor: dict[str, Any] | None = None
) -> None:
    """One entry in each workspace the person belongs to, in the caller's transaction (account-wide events:
    two-step on and off, new recovery codes, a recovery code used, password changes)."""
    for organization_id in workspace_ids_of(db, user.id):
        audit.write(
            db, organization_id=organization_id, action=action, entity_type="user", entity_id=user.id,
            after={"email": user.email, **(after or {})}, actor=actor,
        )  # fmt: skip


# --- Recovery codes ------------------------------------------------------------------------------------------


def _code_hash(code: str, user_id: int) -> bytes:
    return totp.recovery_code_hash(code, user_id, get_settings().secret_key)


def new_recovery_codes(db: Session, user_id: int) -> list[str]:
    """A fresh set of 10 ("Make new codes"); the old set stops working at once."""
    db.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user_id))
    codes = totp.new_recovery_codes()
    db.add_all(UserRecoveryCode(user_id=user_id, code_hash=_code_hash(code, user_id)) for code in codes)
    db.flush()
    return codes


def recovery_codes_left(db: Session, user_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(UserRecoveryCode)
            .where(UserRecoveryCode.user_id == user_id, UserRecoveryCode.used_at.is_(None))
        )
        or 0
    )


def use_recovery_code(db: Session, user_id: int, code: str | None) -> bool:
    """Marks the code used and answers True when it is one of the person's unused codes."""
    normal = totp.normalise_recovery_code(code)
    if normal is None:
        return False
    found = db.scalar(
        select(UserRecoveryCode)
        .where(
            UserRecoveryCode.user_id == user_id,
            UserRecoveryCode.code_hash == _code_hash(normal, user_id),
            UserRecoveryCode.used_at.is_(None),
        )
        .with_for_update()
    )
    if found is None:
        return False
    found.used_at = clock.now()
    return True


def _looks_like_recovery_code(code: str | None) -> bool:
    """Six digits is an app code; eight letters and digits (with or without the hyphen) a recovery code."""
    return len([c for c in (code or "") if c.isalnum()]) == 8


# --- Checking a code -----------------------------------------------------------------------------------------


def _wrong_code(db: Session, row: UserTwoStep, user: User) -> ApiError:
    """Count a wrong code (and commit, since the request is about to fail); the fifth in 15 minutes locks code
    entry for 15 minutes and is written to the audit log."""
    r = get_redis()
    count = int(r.incr(_fail_key(user.id)))
    if count == 1:
        r.expire(_fail_key(user.id), int(LOCK_TIME.total_seconds()))
    row.failed_count = min(count, MAX_WRONG_CODES)
    if count >= MAX_WRONG_CODES:
        row.locked_until = clock.now() + LOCK_TIME
        r.delete(_fail_key(user.id))
        audit_account(db, user, "login_failed_lockout", {"kind": "two_step"}, actor=actor_of(user))
        db.commit()
        return _too_many(row.locked_until)
    db.commit()
    return ApiError(400, "invalid_code", INVALID_CODE)


def verify_app_code(db: Session, row: UserTwoStep, user: User, code: str | None) -> None:
    """A code from the authenticator app, or raise (400 invalid_code, 429 too_many_attempts). `row` must be
    locked by the caller. Remembers the step so the same code can't be used again."""
    now = clock.now()
    if row.locked_until is not None and row.locked_until > now:
        raise _too_many(row.locked_until)
    step = totp.matching_step(_key(row), code, now, row.last_used_step)
    if step is None:
        raise _wrong_code(db, row, user)
    row.last_used_step = step
    row.failed_count = 0
    row.locked_until = None
    get_redis().delete(_fail_key(user.id))


def _locked_row(db: Session, user: User) -> UserTwoStep:
    row = row_for(db, user.id, lock=True)
    if row is None or not is_on(row):
        raise ApiError(409, "two_step_not_on", NOT_ON)
    return row


# --- Setting it up and turning it off ------------------------------------------------------------------------


def issuer() -> str:
    return get_settings().brand_name


def start_setup(db: Session, user: User) -> TwoStepSetupOut:
    """A new pending secret (an earlier unfinished setup is replaced). Refused while two-step is on."""
    row = row_for(db, user.id, lock=True)
    if row is None:
        row = UserTwoStep(user_id=user.id)
        db.add(row)
    if is_on(row):
        raise ApiError(409, "two_step_on", ALREADY_ON)
    secret = totp.to_base32(totp.new_secret())
    row.pending_secret_encrypted, row.pending_key_version = get_keyring().encrypt(secret, _aad(user.id, pending=True))
    row.pending_expires_at = clock.now() + PENDING_TTL
    db.flush()
    return TwoStepSetupOut(
        secret=totp.grouped(secret),
        otpauth_uri=totp.otpauth_uri(secret, user.email, issuer()),
        expires_at=row.pending_expires_at,
        account=user.email,
        issuer=issuer(),
    )


def confirm_setup(db: Session, user: User, code: str | None) -> list[str]:
    """The first right code turns two-step on; returns the recovery codes (shown once)."""
    row = row_for(db, user.id, lock=True)
    now = clock.now()
    if row is not None and is_on(row):
        raise ApiError(409, "two_step_on", ALREADY_ON)
    if row is None or row.pending_secret_encrypted is None or row.pending_key_version is None:
        raise _setup_expired()
    if row.pending_expires_at is None or row.pending_expires_at <= now:
        raise _setup_expired()
    if not totp.clean_code(code):
        raise validation_error({"code": REQUIRED})
    secret = get_keyring().decrypt(row.pending_secret_encrypted, row.pending_key_version, _aad(user.id, pending=True))
    step = totp.matching_step(totp.from_base32(secret), code, now)
    if step is None:
        raise ApiError(400, "invalid_code", SETUP_CODE_WRONG)
    row.secret_encrypted, row.secret_key_version = get_keyring().encrypt(secret, _aad(user.id))
    row.pending_secret_encrypted = row.pending_key_version = row.pending_expires_at = None
    row.last_used_step = step  # the confirming code can't then sign anyone in
    row.enabled_at = now
    row.failed_count = 0
    row.locked_until = None
    user.mfa_enabled_at = now
    get_redis().delete(_fail_key(user.id))
    # An admin's reset asked for exactly this: setup is no longer forced anywhere.
    db.execute(
        update(Membership)
        .where(Membership.user_id == user.id, Membership.two_step_reset_at.is_not(None))
        .values(two_step_reset_at=None)
        .execution_options(**SKIP)
    )
    return new_recovery_codes(db, user.id)


def _wipe(db: Session, row: UserTwoStep, user: User) -> None:
    """Off: no secret, no recovery codes, no lock."""
    row.secret_encrypted = row.secret_key_version = None
    row.pending_secret_encrypted = row.pending_key_version = row.pending_expires_at = None
    row.last_used_step = None
    row.enabled_at = None
    row.failed_count = 0
    row.locked_until = None
    user.mfa_enabled_at = None
    db.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user.id))
    get_redis().delete(_fail_key(user.id))


def turn_off(db: Session, user: User, code: str | None) -> str:
    """Needs a current code, or a recovery code (lost phone); refused while a workspace requires it.
    Returns how the person proved it ('totp' or 'recovery')."""
    row = _locked_row(db, user)
    requiring = required_by(db, user.id)
    if requiring:
        raise ApiError(
            409, "two_step_required_by_workspace", REQUIRED_BY_WORKSPACE,
            {"required_by": [{"slug": o.slug, "name": o.name} for o in requiring]},
        )  # fmt: skip
    if not (code or "").strip():
        raise validation_error({"code": REQUIRED})
    if _looks_like_recovery_code(code):
        if not use_recovery_code(db, user.id, code):
            raise _wrong_code(db, row, user)
        proof = "recovery"
    else:
        verify_app_code(db, row, user, code)
        proof = "totp"
    _wipe(db, row, user)
    return proof


def renew_recovery_codes(db: Session, user: User, code: str | None) -> list[str]:
    """ "Make new codes": a current code from the app, then a new set; the old one stops working at once."""
    row = _locked_row(db, user)
    if not totp.clean_code(code):
        raise validation_error({"code": REQUIRED})
    verify_app_code(db, row, user, code)
    return new_recovery_codes(db, user.id)


def reset_member(db: Session, organization_id: int, target_user_id: int) -> User:
    """An admin's "Reset two-step sign-in (lost phone)" (4.6): the secret and recovery codes go, setup is
    forced at their next sign-in to this workspace, and their sign-ins that reached it end now."""
    membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == organization_id,
            Membership.user_id == target_user_id,
            Membership.removed_at.is_(None),
        )
    )
    user = db.get(User, target_user_id)
    if membership is None or user is None:
        raise not_found()
    row = row_for(db, user.id, lock=True)
    if row is None or not is_on(row):
        name = f"{user.first_name} {user.last_name}".strip() or user.email
        raise ApiError(409, "two_step_not_on", f"{name} doesn't have two-step sign-in on.")
    _wipe(db, row, user)
    membership.two_step_reset_at = clock.now()
    families = select(UserSession.family_id).where(
        UserSession.user_id == user.id,
        UserSession.organization_id == organization_id,
        UserSession.revoked_at.is_(None),
    )
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.family_id.in_(families), UserSession.revoked_at.is_(None))
        .values(revoked_at=clock.now(), revoke_reason="two_step_reset")
    )
    audit.write(
        db, organization_id=organization_id, action="reset_two_step", entity_type="user", entity_id=user.id,
        after={"email": user.email},
    )  # fmt: skip
    return user


# --- Who requires it -----------------------------------------------------------------------------------------


def required_by(db: Session, user_id: int) -> list[Organization]:
    """The person's workspaces that require two-step sign-in."""
    values = values_for(db, workspace_ids_of(db, user_id), "two_step_required")
    ids = [org_id for org_id, value in values.items() if value]
    if not ids:
        return []
    return list(db.scalars(select(Organization).where(Organization.id.in_(ids)).order_by(Organization.name)))


def setup_reason(db: Session, user_id: int, info: MembershipInfo | None) -> tuple[str, Organization] | None:
    """Why setup is forced at this sign-in, if it is: ('reset', workspace) after an admin reset, ('required',
    workspace) when a workspace requires it. Signing in to one workspace looks at that one; the root host
    with several workspaces looks at all of them (the account is the same in each)."""
    infos = [info] if info is not None else memberships_of(db, user_id)
    for m in infos:
        if m.membership.two_step_reset_at is not None:
            return "reset", m.organization
    required = values_for(db, [m.organization.id for m in infos], "two_step_required")
    for m in infos:
        if required.get(m.organization.id):
            return "required", m.organization
    return None


# --- The "passed" mark on a sign-in --------------------------------------------------------------------------


def mark_passed(db: Session, session_row: UserSession, method: str) -> None:
    """Record that this sign-in (its whole session family) proved the second step. Lives as long as the
    sign-in can, so the workspace session a handoff makes later finds it."""
    now = clock.now()
    db.add(
        AuthToken(
            kind=PASSED,
            token_hash=sha256(random_token()),
            user_id=session_row.user_id,
            organization_id=session_row.organization_id,
            family_id=session_row.family_id,
            used_at=now,
            created_at=now,
            expires_at=session_row.absolute_expires_at,
            meta={"method": method},
        )
    )


def passed_mark(db: Session, row: UserTwoStep | None, session_row: UserSession) -> AuthToken | None:
    """This sign-in's mark, if it proved the second step since two-step was (last) turned on."""
    if row is None or not is_on(row):
        return None
    assert row.enabled_at is not None
    return db.scalar(
        select(AuthToken)
        .where(
            AuthToken.kind == PASSED,
            AuthToken.user_id == session_row.user_id,
            AuthToken.family_id == session_row.family_id,
            AuthToken.created_at >= row.enabled_at,
        )
        .order_by(AuthToken.created_at.desc())
        .limit(1)
    )


def state(db: Session, user: User, session_row: UserSession | None) -> TwoStepOut:
    """GET /me/two-step."""
    row = row_for(db, user.id)
    on = is_on(row)
    mark = passed_mark(db, row, session_row) if session_row is not None else None
    now = clock.now()
    locked = row.locked_until if row is not None and row.locked_until is not None and row.locked_until > now else None
    return TwoStepOut(
        enabled=on,
        enabled_at=row.enabled_at if on and row is not None else None,
        recovery_codes_left=recovery_codes_left(db, user.id) if on else 0,
        required_by=[RequiredByOut(slug=o.slug, name=o.name) for o in required_by(db, user.id)],
        this_session_passed=mark is not None,
        used_recovery_code=mark is not None and (mark.meta or {}).get("method") == "recovery",
        locked_until=locked,
    )


# --- Sign-in: the challenge ----------------------------------------------------------------------------------


def _issue(
    db: Session,
    user: User,
    info: MembershipInfo | None,
    kind: str,
    ttl: timedelta,
    meta: dict[str, Any],
    ip: str | None,
) -> tuple[str, datetime]:
    token = random_token()
    expires_at = clock.now() + ttl
    db.add(
        AuthToken(
            kind=kind,
            token_hash=sha256(token),
            user_id=user.id,
            organization_id=info.organization.id if info else None,
            remember=bool(meta.get("remember")),
            expires_at=expires_at,
            created_ip=audit.clean_ip(ip),
            meta=meta,
        )
    )
    return token, expires_at


def gate(
    db: Session,
    user: User,
    info: MembershipInfo | None,
    *,
    host: str,
    remember: bool,
    requires_selection: bool,
    method: str,
    ip: str | None,
) -> None:
    """Before a sign-in becomes a session: raise the challenge (or the forced setup) when one is due.

    Commits first (the token must outlive this failing request, and so must what the caller already did,
    such as using up a magic link), then raises 401 `two_step_required` or `two_step_setup_required` with
    `details.challenge_token`. Returns quietly when no second step is needed."""
    meta = {"host": host, "remember": remember, "requires_selection": requires_selection, "method": method}
    if enabled(db, user.id):
        token, expires_at = _issue(db, user, info, CHALLENGE, CHALLENGE_TTL, meta, ip)
        db.commit()
        raise ApiError(
            401, "two_step_required", CODE_NEEDED,
            {"challenge_token": token, "expires_at": expires_at.isoformat()},
        )  # fmt: skip
    reason = setup_reason(db, user.id, info)
    if reason is None:
        return
    why, organization = reason
    token, expires_at = _issue(db, user, info, SETUP, SETUP_TOKEN_TTL, {**meta, "reason": why}, ip)
    db.commit()
    message = RESET_SETUP if why == "reset" else SETUP_NEEDED.format(workspace=organization.name)
    raise ApiError(
        401, "two_step_setup_required", message,
        {
            "challenge_token": token, "expires_at": expires_at.isoformat(), "reason": why,
            "workspace": organization.name,
        },
    )  # fmt: skip


def open_challenge(db: Session, token: str | None, kind: str, host: str) -> tuple[AuthToken, User]:
    """The open, unexpired token of this kind (locked), issued on this host; else 401 challenge_expired."""
    row = (
        db.scalar(
            select(AuthToken).where(AuthToken.token_hash == sha256(token), AuthToken.kind == kind).with_for_update()
        )
        if token
        else None
    )
    if row is None or row.used_at is not None or row.expires_at <= clock.now():
        raise _challenge_expired()
    if (row.meta or {}).get("host") != host:
        raise _challenge_expired()
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise _challenge_expired()
    return row, user


def answer_challenge(db: Session, row: AuthToken, user: User, code: str | None, recovery_code: str | None) -> str:
    """Check the code typed at sign-in; returns 'totp' or 'recovery' and closes the challenge.

    Wrong app codes count toward the account's lockout (then 429). Wrong recovery codes count per challenge:
    the fifth ends it, so guessing needs the password again each time."""
    two = row_for(db, user.id, lock=True)
    if two is None or not is_on(two):
        raise _challenge_expired()  # turned off or reset since the password was typed
    if (recovery_code or "").strip():
        if not use_recovery_code(db, user.id, recovery_code):
            meta = dict(row.meta or {})
            meta["wrong_recovery"] = int(meta.get("wrong_recovery", 0)) + 1
            row.meta = meta
            ended = meta["wrong_recovery"] >= MAX_WRONG_RECOVERY
            if ended:
                row.used_at = clock.now()
            db.commit()
            raise _challenge_expired() if ended else ApiError(400, "invalid_code", INVALID_CODE)
        proof = "recovery"
        audit_account(db, user, "use_recovery_code", {"left": recovery_codes_left(db, user.id)}, actor=actor_of(user))
    elif totp.clean_code(code):
        verify_app_code(db, two, user, code)
        proof = "totp"
    else:
        raise validation_error({"code": REQUIRED})
    row.used_at = clock.now()
    return proof


def challenge_membership(db: Session, row: AuthToken, user: User) -> MembershipInfo | None:
    """The workspace the challenged sign-in was for, re-checked now (it may have changed in five minutes)."""
    if row.organization_id is None:
        return None

    info = membership_in(db, user.id, row.organization_id)
    if info is None:
        raise _challenge_expired()
    if info.organization.is_suspended:
        raise ApiError(403, "workspace_suspended", "This workspace is suspended. Contact your admin.")
    return info


def record_password_lockout(
    db: Session, user: User, organization: Organization | None, on_workspace_host: bool
) -> None:
    """Five wrong passwords lock that device out (phase 00); the lockout goes to the audit log in its own
    transaction (the sign-in itself fails): the workspace whose address it was, or all of the person's."""
    if on_workspace_host:
        ids = [organization.id] if organization is not None and organization.id in workspace_ids_of(db, user.id) else []
    else:
        ids = workspace_ids_of(db, user.id)
    for organization_id in ids:
        audit.record(
            "user.login_failed_lockout", organization_id=organization_id, actor_id=user.id, user_id=user.id,
            kind="password",
        )  # fmt: skip


# --- The workspace's policy ----------------------------------------------------------------------------------


def policy(db: Session, organization_id: int, user: User, session_row: UserSession) -> TwoStepPolicyOut:
    """GET /workspace/two-step-policy: the switch, the count line, and whether the viewer may switch it on."""

    members = select(Membership.user_id).where(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True),
        Membership.removed_at.is_(None),
    )
    total = int(db.scalar(select(func.count()).select_from(members.subquery())) or 0)
    with_two_step = int(
        db.scalar(
            select(func.count())
            .select_from(UserTwoStep)
            .where(
                UserTwoStep.user_id.in_(members),
                UserTwoStep.enabled_at.is_not(None),
                UserTwoStep.secret_encrypted.is_not(None),
            )
        )
        or 0
    )
    row = row_for(db, user.id)
    return TwoStepPolicyOut(
        required=bool(get_value(db, organization_id, "two_step_required")),
        members=total,
        members_with_two_step=with_two_step,
        you_have_two_step=is_on(row),
        this_session_passed=passed_mark(db, row, session_row) is not None,
    )
