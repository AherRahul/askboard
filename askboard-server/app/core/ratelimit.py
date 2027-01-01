"""Rate limits and the sign-in lockout, both kept in Redis (plan 4.8 and 5.13).

Rate limits are fixed windows per bucket and subject: `rl:{bucket}:{subject}`.
The lockout counts wrong passwords per email and device: `lock:login:{email}:{device}`; five within
15 minutes make that device wait until the 15 minutes from the first failure are over.
"""

from __future__ import annotations

import re

from app.config import get_settings
from app.core.envelope import ApiError, rate_limited
from app.core.redis import get_redis

# bucket -> (requests allowed, window in seconds)
BUCKETS: dict[str, tuple[int, int]] = {
    "signup": (5, 3600),  # per IP
    "login": (20, 60),  # per IP
    "codes": (5, 3600),  # code sends per account
    "magic_link": (5, 3600),  # per email
    "password_reset": (5, 3600),  # per email
    "find_workspaces": (5, 3600),  # per email
    "address": (60, 60),  # address preview, per IP
    "connection_test": (10, 60),  # Test connection, per person (phase 01, 6.8)
    "public_dashboard": (120, 60),  # public dashboard page calls, per token and address (phase 05, 6.9)
    "public_token": (600, 60),  # public link and embed calls, per token from every address (phase 06, 4.6)
    "export": (20, 60),  # PDF and CSV downloads started, per person or per public link and address (phase 06, 6.5)
    "tv_code": (20, 600),  # /tv codes asked for, per IP (phase 06, 4.9)
    "tv_device": (120, 60),  # a TV's claim polls, playlist and data calls, per claim or TV (phase 06, 4.9)
}

LOCKOUT_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60
LOCKOUT_MESSAGE = "Too many attempts. Try again in 15 minutes, or reset your password."


def hit(bucket: str, subject: str, message: str | None = None) -> None:
    """Count one request; raise 429 rate_limited once the bucket's limit is passed."""
    if not get_settings().rate_limits_enabled:
        return
    limit, window = BUCKETS[bucket]
    r = get_redis()
    key = f"rl:{bucket}:{subject.lower()}"
    count = int(r.incr(key))
    if count == 1:
        r.expire(key, window)
    if count > limit:
        ttl = int(r.ttl(key))
        raise rate_limited(max(ttl, 1), message) if message else rate_limited(max(ttl, 1))


def _lock_key(email: str, device: str) -> str:
    return f"lock:login:{email.lower()}:{device}"


def check_lockout(email: str, device: str) -> None:
    r = get_redis()
    key = _lock_key(email, device)
    count = r.get(key)
    if count is not None and int(count) >= LOCKOUT_ATTEMPTS:
        retry = max(int(r.ttl(key)), 1)
        raise ApiError(
            429, "too_many_attempts", LOCKOUT_MESSAGE, {"retry_after": retry}, headers={"Retry-After": str(retry)}
        )


def record_failed_login(email: str, device: str) -> int:
    """Count a wrong password; returns the count so far (the caller audits the one that locks)."""
    r = get_redis()
    key = _lock_key(email, device)
    count = int(r.incr(key))
    if count == 1:
        r.expire(key, LOCKOUT_SECONDS)
    return count


def clear_failed_logins(email: str, device: str | None = None) -> None:
    """After a good sign-in (that device) or a password reset (every device)."""
    r = get_redis()
    if device is not None:
        r.delete(_lock_key(email, device))
        return
    pattern = re.sub(r"([*?\[\]\\])", r"\\\1", f"lock:login:{email.lower()}:") + "*"
    keys = list(r.scan_iter(match=pattern))
    if keys:
        r.delete(*keys)
