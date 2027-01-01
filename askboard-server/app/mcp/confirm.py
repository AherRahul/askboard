"""Confirm it's you (plan 09 section 4.9): the member types a one-time code before an app is connected or a
key is made.

- With two-step sign-in on (phase 07), the code comes from the authenticator app; recovery codes are not accepted.
- Otherwise "Email me a code" sends a 6-digit code through phase 00's `verification_codes` (purpose `api_key` for
  keys, `connect_ai` for apps): 10 minutes, a resend after 60 s, 5 wrong tries end the code.

A code is used up by the create or allow it confirmed: `check` consumes it in the caller's transaction.
"""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.envelope import ApiError
from app.core.mail import send_mail
from app.governance import two_step
from app.models import User, VerificationCode
from app.services import codes, emails

Purpose = Literal["api_key", "connect_ai"]
PURPOSES = ("api_key", "connect_ai")

INVALID = "That code isn't right. Check it and try again."
EXPIRED = "That code has expired. Email yourself a new one."
TOO_MANY = "Too many tries. Wait 15 minutes and try again."
NO_CODE = "Enter the 6-digit code."


def mask_email(email: str) -> str:
    """a•••@acme-retail.example.com: first letter, "•••@", the domain."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}•••@{domain}" if domain else "•••"


def method_for(db: Session, user_id: int) -> Literal["totp", "email"]:
    return "totp" if two_step.enabled(db, user_id) else "email"


def _open_code(db: Session, user_id: int, organization_id: int, purpose: str) -> VerificationCode | None:
    return db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.user_id == user_id,
            VerificationCode.organization_id == organization_id,
            VerificationCode.purpose == purpose,
            VerificationCode.channel == "email",
        )
        .order_by(VerificationCode.id.desc())
        .limit(1)
        .with_for_update()
    )


def send(
    db: Session, user: User, organization_id: int, workspace: str, purpose: Purpose, action: str
) -> dict[str, Any]:
    """ "Email me a code". `action` completes "Use this code to {action} in {workspace}". The caller commits."""
    if method_for(db, user.id) == "totp":
        return {"method": "totp"}
    latest = _open_code(db, user.id, organization_id, purpose)
    now = clock.now()
    if latest is not None and latest.consumed_at is None and latest.superseded_at is None:
        wait = int((latest.resend_available_at - now).total_seconds())
        if wait > 0:
            raise ApiError(429, "code_rate_limited", f"Wait {wait} s before asking for another code.")
    issued = codes.issue_code(
        db,
        user_id=user.id,
        organization_id=organization_id,
        purpose=purpose,
        channel="email",
        destination=user.email,
        token_hash=None,
    )
    minutes = int(codes.CODE_TTL.total_seconds() // 60)
    send_mail(emails.confirm_ai_code(user.email, user.first_name, issued.code, action, workspace, minutes))
    resend_in = int(codes.RESEND_AFTER.total_seconds())
    return {"method": "email", "sent_to": mask_email(user.email), "resend_in": resend_in}


def check(db: Session, user: User, organization_id: int, purpose: Purpose, code: str | None) -> int | None:
    """Check and use up the code; returns the `verification_codes` id for email codes (None for the app). Raises
    400 `invalid_code` / `code_expired` or 429 `too_many_attempts` with the plan's texts."""
    typed = (code or "").strip()
    if not typed:
        raise ApiError(400, "invalid_code", NO_CODE)
    if method_for(db, user.id) == "totp":
        row = two_step.row_for(db, user.id, lock=True)
        if row is None:  # turned off between the two calls
            raise ApiError(400, "invalid_code", INVALID)
        try:
            two_step.verify_app_code(db, row, user, typed)
        except ApiError as exc:
            raise _translated(exc) from None
        return None
    found = _open_code(db, user.id, organization_id, purpose)
    try:
        used = codes.check_code(db, found, typed)
    except ApiError as exc:
        raise _translated(exc) from None
    return used.id


def _translated(exc: ApiError) -> ApiError:
    texts = {"invalid_code": INVALID, "code_expired": EXPIRED, "too_many_attempts": TOO_MANY}
    return ApiError(exc.status, exc.code, texts.get(exc.code, exc.message), exc.details, exc.headers)
