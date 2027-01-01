"""Random tokens, hashes and the signed values the session layer uses.

- Tokens (refresh, handoff, magic link, reset, verification) are 32 random bytes, stored only as SHA-256.
- Six-digit codes are stored as an HMAC with the server secret, so a leaked table can't be brute-forced
  offline.
- The access cookie is "<session id>.<expiry>.<signature>"; every request still loads the session row,
  so a revoked session stops working at once.
- The CSRF token is an HMAC of the session id, so it needs no storage (plan 4.7).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets


def random_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def sha256(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def _hmac(secret: str, message: str) -> bytes:
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).digest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def code_hash(code: str, secret: str) -> bytes:
    return _hmac(secret, f"code:{code}")


def same(a: bytes | str, b: bytes | str) -> bool:
    """Constant-time comparison."""
    a_bytes = a.encode() if isinstance(a, str) else a
    b_bytes = b.encode() if isinstance(b, str) else b
    return hmac.compare_digest(a_bytes, b_bytes)


def make_access_token(session_id: str, expires_ts: int, secret: str) -> str:
    sig = _b64(_hmac(secret, f"access:{session_id}:{expires_ts}"))
    return f"{session_id}.{expires_ts}.{sig}"


def read_access_token(token: str, secret: str, now_ts: int) -> str | None:
    """The session id, or None when the token is malformed, forged or past its expiry."""
    parts = token.split(".")
    if len(parts) != 3 or not parts[1].isdigit():
        return None
    session_id, expires, sig = parts
    if not same(sig, _b64(_hmac(secret, f"access:{session_id}:{expires}"))):
        return None
    if int(expires) <= now_ts:
        return None
    return session_id


def csrf_token(session_id: str, secret: str) -> str:
    return _b64(_hmac(secret, f"csrf:{session_id}"))
