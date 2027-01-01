"""Time-based one-time codes (RFC 6238) and recovery codes, written by hand (plan 07 section 4.13).

Pure functions with no database or settings access, so they are easy to test against the RFC's vectors:

- HOTP (RFC 4226): HMAC-SHA1 of the 8-byte big-endian counter, dynamic truncation, the last `digits` digits.
- TOTP (RFC 6238): HOTP with counter = Unix time // 30. Codes are accepted one step either side of now
  (clock drift on a phone), and a step that was already used is refused (replay guard).
- Secrets are 20 random bytes, shown as base32 without padding, in groups of 4 for people who type them.
- The `otpauth://totp/...` URI is what authenticator apps scan from the QR code.
- Recovery codes are `xxxx-xxxx` from lower-case letters and digits (minus the look-alikes 0/o, 1/l/i),
  ten per set; only a keyed hash of each is stored.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from datetime import datetime
from urllib.parse import quote, urlencode

STEP_SECONDS = 30
DIGITS = 6
SECRET_BYTES = 20
# How many 30-second steps either side of now still count (RFC 6238 section 5.2 suggests one).
DRIFT_STEPS = 1

RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
RECOVERY_COUNT = 10


# --- Secrets -------------------------------------------------------------------------------------------------


def new_secret() -> bytes:
    return secrets.token_bytes(SECRET_BYTES)


def to_base32(secret: bytes) -> str:
    """The secret as base32, "JBSWY3DPEHPK3PXP...", without "=" padding (authenticator apps don't want it)."""
    return base64.b32encode(secret).decode().rstrip("=")


def from_base32(text: str) -> bytes:
    """Accepts the grouped, lower-case or unpadded forms people copy around."""
    cleaned = "".join(text.split()).upper()
    return base64.b32decode(cleaned + "=" * (-len(cleaned) % 8))


def grouped(base32: str) -> str:
    """The key written out under the QR code in groups of 4: "JBSW Y3DP EHPK 3PXP"."""
    return " ".join(base32[i : i + 4] for i in range(0, len(base32), 4))


def otpauth_uri(secret_base32: str, account: str, issuer: str) -> str:
    """otpauth://totp/Askboard:jane%40example.com?secret=...&issuer=Askboard..."""
    label = f"{quote(issuer, safe='')}:{quote(account, safe='')}"
    query = urlencode(
        {"secret": secret_base32, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": STEP_SECONDS},
        quote_via=quote,
    )
    return f"otpauth://totp/{label}?{query}"


# --- Codes ---------------------------------------------------------------------------------------------------


def hotp(key: bytes, counter: int, digits: int = DIGITS) -> str:
    """RFC 4226 section 5.3."""
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def step_at(moment: datetime | int | float) -> int:
    """The 30-second step a moment falls in (T in RFC 6238, with T0 = 0)."""
    seconds = moment.timestamp() if isinstance(moment, datetime) else moment
    return int(seconds // STEP_SECONDS)


def totp(key: bytes, moment: datetime | int | float, digits: int = DIGITS) -> str:
    return hotp(key, step_at(moment), digits)


def clean_code(code: str | None) -> str:
    """Only the digits: people type "123 456" and "123-456" too."""
    return "".join(c for c in (code or "") if c.isdigit())


def matching_step(key: bytes, code: str | None, moment: datetime, last_used_step: int | None = None) -> int | None:
    """The step whose code this is, within the drift window, or None.

    Steps at or before `last_used_step` are skipped, so a code can't be used twice (replay), not even the
    next code of a step that was already used for an earlier sign-in. Comparisons are constant-time.
    """
    typed = clean_code(code)
    if len(typed) != DIGITS:
        return None
    now = step_at(moment)
    found: int | None = None
    for step in range(now - DRIFT_STEPS, now + DRIFT_STEPS + 1):
        if last_used_step is not None and step <= last_used_step:
            continue
        # Every candidate is compared, so the time taken doesn't say which one matched.
        if hmac.compare_digest(hotp(key, step), typed) and found is None:
            found = step
    return found


# --- Recovery codes ------------------------------------------------------------------------------------------


def new_recovery_code() -> str:
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def new_recovery_codes(count: int = RECOVERY_COUNT) -> list[str]:
    codes: set[str] = set()
    while len(codes) < count:
        codes.add(new_recovery_code())
    return sorted(codes)


def normalise_recovery_code(code: str | None) -> str | None:
    """One spelling for "K7QM 2XVP", "k7qm2xvp" and "k7qm-2xvp"; None when it can't be a recovery code."""
    cleaned = "".join(c for c in (code or "").lower() if c.isalnum())
    if len(cleaned) != 8:
        return None
    return f"{cleaned[:4]}-{cleaned[4:]}"


def recovery_code_hash(code: str, user_id: int, server_secret: str) -> bytes:
    """A keyed hash (HMAC-SHA256 with the server secret, bound to the account), so a leaked table of these
    short codes can't be brute-forced offline the way a plain SHA-256 could."""
    message = f"recovery:{user_id}:{code}".encode()
    return hmac.new(server_secret.encode(), message, hashlib.sha256).digest()
