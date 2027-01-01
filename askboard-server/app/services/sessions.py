"""Sessions, cookies and refresh-token rotation (plan 4.7).

- dv_access: short-lived (15 min) signed session id, sent on every API call.
- dv_refresh: opaque random token, sent only under /api/v2/auth; SHA-256 stored. Each refresh replaces
  it. Presenting a replaced token again revokes the whole sign-in (token theft), except within a short
  grace window, so two tabs refreshing together don't sign the person out.
- Lifetimes: idle = last refresh + 12 h, absolute = sign-in + 24 h; with "Remember me", idle 7 days and
  absolute 30 days.
- Cookies are host-only (no Domain), HttpOnly, SameSite=Lax, Secure except on plain-http development.
"""

from __future__ import annotations

import ipaddress
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.config import get_settings
from app.core import clock
from app.core.envelope import ApiError
from app.core.security import csrf_token, make_access_token, random_token, sha256
from app.governance.security_settings import idle_cap
from app.models import UserSession
from app.schemas import SessionOut

REFRESH_PATH = "/api/v2/auth"
MISSING_REFRESH = "Missing refresh token"
SESSION_ENDED = "Your session ended. Sign in again."
SIGNED_IN_ELSEWHERE = "You were signed out because your account signed in on another device."


@dataclass
class Issued:
    row: UserSession
    refresh_token: str


def _lifetimes(remember: bool) -> tuple[timedelta, timedelta]:
    s = get_settings()
    if remember:
        return timedelta(days=s.remember_idle_days), timedelta(days=s.remember_absolute_days)
    return timedelta(hours=s.idle_hours), timedelta(hours=s.absolute_hours)


def _idle_for(db: Session, user_id: int, remember: bool) -> timedelta:
    """The platform idle limit, shortened by the strictest "Idle session timeout" among the person's
    workspaces (phase 07, 4.12). Read at sign-in and at every refresh, so a change counts from the next one."""
    idle, _ = _lifetimes(remember)
    cap = idle_cap(db, user_id)
    return min(idle, cap) if cap is not None else idle


def clean_ip(value: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


def start_session(
    db: Session,
    *,
    user_id: int,
    organization_id: int | None,
    host: str,
    remember: bool,
    device_id: str | None,
    ip: str | None,
    user_agent: str | None,
    family_id: uuid.UUID | None = None,
    absolute_expires_at: datetime | None = None,
) -> Issued:
    """A new session row. A handoff passes the family and absolute expiry of the sign-in it continues."""
    now = clock.now()
    _, absolute = _lifetimes(remember)
    idle = _idle_for(db, user_id, remember)
    absolute_at = absolute_expires_at or now + absolute
    token = random_token()
    row = UserSession(
        id=random_token(),
        family_id=family_id or uuid.uuid4(),
        user_id=user_id,
        organization_id=organization_id,
        host=host,
        refresh_token_hash=sha256(token),
        remember=remember,
        device_id=device_id,
        ip=clean_ip(ip),
        user_agent=(user_agent or "")[:500] or None,
        last_seen_at=now,
        idle_expires_at=min(now + idle, absolute_at),
        absolute_expires_at=absolute_at,
    )
    db.add(row)
    db.flush()
    return Issued(row, token)


def revoke(
    db: Session,
    *,
    user_id: int,
    reason: str,
    keep_family: uuid.UUID | None = None,
    only_family: uuid.UUID | None = None,
) -> None:
    stmt = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if keep_family is not None:
        stmt = stmt.where(UserSession.family_id != keep_family)
    if only_family is not None:
        stmt = stmt.where(UserSession.family_id == only_family)
    db.execute(stmt.values(revoked_at=clock.now(), revoke_reason=reason))


def ended_error(row: UserSession | None) -> ApiError:
    if row is not None and row.revoke_reason == "signed_in_elsewhere":
        return ApiError(401, "session_revoked", SIGNED_IN_ELSEWHERE)
    return ApiError(401, "invalid_refresh_token", SESSION_ENDED)


def is_live(row: UserSession) -> bool:
    now = clock.now()
    return row.revoked_at is None and now < row.idle_expires_at and now < row.absolute_expires_at


def rotate(db: Session, presented: str | None, hostname: str) -> Issued:
    """POST /auth/refresh: swap the refresh token for a new one and slide the idle expiry."""
    if not presented:
        raise ApiError(401, "invalid_refresh_token", MISSING_REFRESH)
    s = get_settings()
    now = clock.now()
    presented_hash = sha256(presented)
    row = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == presented_hash).with_for_update())
    if row is None:
        row = db.scalar(
            select(UserSession).where(UserSession.previous_refresh_token_hash == presented_hash).with_for_update()
        )
        if row is None:
            raise ended_error(None)
        in_grace = row.rotated_at is not None and now - row.rotated_at <= timedelta(seconds=s.refresh_grace_seconds)
        if row.revoked_at is None and not in_grace:
            # A token that was already replaced came back: treat the whole sign-in as stolen.
            revoke(db, user_id=row.user_id, reason="reuse_detected", only_family=row.family_id)
            db.commit()
            raise ended_error(None)
    if row.host != hostname or not is_live(row):
        raise ended_error(row)
    idle = _idle_for(db, row.user_id, row.remember)
    token = random_token()
    row.previous_refresh_token_hash = row.refresh_token_hash
    row.refresh_token_hash = sha256(token)
    row.rotated_at = now
    row.last_seen_at = now
    row.idle_expires_at = min(now + idle, row.absolute_expires_at)
    db.flush()
    return Issued(row, token)


def session_out(row: UserSession) -> SessionOut:
    return SessionOut(
        session_id=row.id, idle_expires_at=row.idle_expires_at, absolute_expires_at=row.absolute_expires_at
    )


def csrf_for(row: UserSession) -> str:
    return csrf_token(row.id, get_settings().secret_key)


def set_cookies(response: Response, issued: Issued) -> None:
    s = get_settings()
    row = issued.row
    now = clock.now()
    access_expires = min(now + timedelta(seconds=s.access_ttl_seconds), row.absolute_expires_at)
    access = make_access_token(row.id, int(access_expires.timestamp()), s.secret_key)
    response.set_cookie(
        s.access_cookie,
        access,
        max_age=max(int((access_expires - now).total_seconds()), 1),
        path="/",
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    # Without "Remember me" the refresh cookie lasts as long as the browser session.
    refresh_max_age = int((row.absolute_expires_at - now).total_seconds()) if row.remember else None
    response.set_cookie(
        s.refresh_cookie,
        issued.refresh_token,
        max_age=refresh_max_age,
        path=REFRESH_PATH,
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.access_cookie, path="/", secure=s.cookie_secure, httponly=True, samesite="lax")
    response.delete_cookie(s.refresh_cookie, path=REFRESH_PATH, secure=s.cookie_secure, httponly=True, samesite="lax")


def set_device_cookie(response: Response, device_id: str) -> None:
    s = get_settings()
    response.set_cookie(
        s.device_cookie,
        device_id,
        max_age=400 * 24 * 3600,
        path="/",
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )
