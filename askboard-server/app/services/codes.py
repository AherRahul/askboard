"""Six-digit verification codes (plan 4.6).

- valid 10 minutes; "Resend code" waits 60 s after each send;
- only the newest code works: a resend supersedes the open one;
- 5 wrong tries kill a code;
- the sign-up reply's verification_token ties codes to the pending account; it is stored as SHA-256
  and stays the same across resends.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock
from app.core.envelope import ApiError
from app.core.security import code_hash, new_code, same, sha256
from app.models import VerificationCode

CODE_TTL = timedelta(minutes=10)
RESEND_AFTER = timedelta(seconds=60)
MAX_ATTEMPTS = 5

INVALID_CODE = "That code isn't right. Check it and try again."
EXPIRED_CODE = "That code has expired. Send a new one."
TOO_MANY = "Too many wrong codes. Send a new one."


@dataclass
class IssuedCode:
    code: str
    row: VerificationCode


def issue_code(
    db: Session,
    *,
    user_id: int,
    organization_id: int | None,
    purpose: str,
    channel: str,
    destination: str,
    token_hash: bytes | None,
) -> IssuedCode:
    now = clock.now()
    db.execute(
        update(VerificationCode)
        .where(
            VerificationCode.user_id == user_id,
            VerificationCode.purpose == purpose,
            VerificationCode.channel == channel,
            VerificationCode.consumed_at.is_(None),
            VerificationCode.superseded_at.is_(None),
        )
        .values(superseded_at=now)
    )
    code = new_code()
    row = VerificationCode(
        user_id=user_id,
        organization_id=organization_id,
        purpose=purpose,
        channel=channel,
        destination=destination,
        code_hash=code_hash(code, get_settings().secret_key),
        verification_token_hash=token_hash,
        expires_at=now + CODE_TTL,
        resend_available_at=now + RESEND_AFTER,
    )
    db.add(row)
    db.flush()
    return IssuedCode(code, row)


def latest_for_token(db: Session, token: str, channel: str, purpose: str = "signup") -> VerificationCode | None:
    """The newest code row sent for this verification token (any state)."""
    return db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.verification_token_hash == sha256(token),
            VerificationCode.channel == channel,
            VerificationCode.purpose == purpose,
        )
        .order_by(VerificationCode.id.desc())
        .limit(1)
        .with_for_update()
    )


def verify_for_token(db: Session, token: str, channel: str, code: str, purpose: str = "signup") -> VerificationCode:
    """Check a code typed for a verification token. A code from an earlier send that a resend replaced
    is "expired" (plan 4.4), not "wrong", and doesn't use up a try."""
    row = latest_for_token(db, token, channel, purpose)
    typed_hash = code_hash(code.strip(), get_settings().secret_key)
    open_row = (
        row is not None
        and row.consumed_at is None
        and row.superseded_at is None
        and row.expires_at > clock.now()
        and row.attempts < MAX_ATTEMPTS
    )
    if open_row and row is not None and not same(row.code_hash, typed_hash):
        replaced = db.scalar(
            select(VerificationCode.id).where(
                VerificationCode.verification_token_hash == sha256(token),
                VerificationCode.channel == channel,
                VerificationCode.purpose == purpose,
                VerificationCode.superseded_at.is_not(None),
                VerificationCode.code_hash == typed_hash,
            )
        )
        if replaced is not None:
            raise ApiError(400, "code_expired", EXPIRED_CODE)
    return check_code(db, row, code)


def check_code(db: Session, row: VerificationCode | None, code: str) -> VerificationCode:
    """Consume the code or raise the matching error. Wrong tries are saved even when we raise."""
    if row is None:
        raise ApiError(400, "invalid_code", INVALID_CODE)
    now = clock.now()
    if row.consumed_at is not None or row.superseded_at is not None or row.expires_at <= now:
        raise ApiError(400, "code_expired", EXPIRED_CODE)
    if row.attempts >= MAX_ATTEMPTS:
        raise ApiError(429, "too_many_attempts", TOO_MANY)
    if not same(row.code_hash, code_hash(code.strip(), get_settings().secret_key)):
        row.attempts += 1
        db.commit()
        if row.attempts >= MAX_ATTEMPTS:
            raise ApiError(429, "too_many_attempts", TOO_MANY)
        raise ApiError(400, "invalid_code", INVALID_CODE)
    row.consumed_at = now
    return row
