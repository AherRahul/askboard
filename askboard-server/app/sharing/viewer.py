"""Per-viewer rows in embeds (plan 06 sections 3.8 and 4.4).

The customer's server signs a JWT with HS256 and the embed's secret; the embed page sends it with every
call (`X-Viewer-Token`). Claims:
- `exp` (required): at most 24 hours after `iat`, or after now when `iat` is missing;
- `rows` (required): a value, or a list of up to 1,000 values, for each column that limits the embed;
- `filters` (optional): filter values the viewer cannot change.

Only HS256 is accepted: `none` and every other algorithm are refused before the signature is looked at.
The secret is the text the editor copied (base64url); like jsonwebtoken and PyJWT, the HMAC key is that
text's UTF-8 bytes, so the samples in the dialog work unchanged.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass, field
from typing import Any

from app.core.envelope import ApiError

MAX_LIFETIME_S = 24 * 3600
MAX_VALUES = 1000
PREVIEW_LIFETIME_S = 10 * 60
CLOCK_SKEW_S = 60
# Pandas dtypes (int64, float64, uint8) as datasets record them, and SQL names in case a dataset reports those.
NUMERIC_TYPES = ("int", "float", "uint", "decimal", "number", "double", "bigint", "smallint", "tinyint", "numeric",
                 "real")  # fmt: skip

MISSING = "This board needs a sign-in from the site it is shown on."
INVALID = "This board couldn't confirm who you are. Reload the page."
EXPIRED = "Your session ran out. Reload the page to carry on."

Scalar = str | int | float


@dataclass(frozen=True)
class Viewer:
    """What a valid token allows: values per limited column, and filter values fixed by the host page."""

    rows: dict[str, list[Scalar]]
    filters: dict[str, Any] = field(default_factory=dict)
    expires_at: int = 0


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(secret: str, signing_input: str) -> bytes:
    return hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()


def sign(secret: str, claims: dict[str, Any]) -> str:
    """A compact HS256 JWT (used by "Open as this viewer" and by the tests)."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps(claims, separators=(",", ":"), default=str).encode())
    signing_input = f"{header}.{payload}"
    return f"{signing_input}.{_b64(_signature(secret, signing_input))}"


def invalid() -> ApiError:
    return ApiError(401, "viewer_token_invalid", INVALID)


def missing() -> ApiError:
    return ApiError(401, "viewer_token_missing", MISSING)


def _json_part(text: str) -> dict[str, Any]:
    try:
        value = json.loads(_unb64(text))
    except (ValueError, binascii.Error):
        raise invalid() from None
    if not isinstance(value, dict):
        raise invalid()
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _number(value: Any) -> float | None:
    return float(value) if _is_number(value) else None


def _values(raw: Any, numeric: bool) -> list[Scalar]:
    items = raw if isinstance(raw, list) else [raw]
    if not items or len(items) > MAX_VALUES:
        raise invalid()
    out: list[Scalar] = []
    for item in items:
        if numeric and not _is_number(item):
            raise invalid()
        if not numeric and not (isinstance(item, str) or _is_number(item)):
            raise invalid()
        out.append(item)
    return out


def is_numeric(data_type: str | None) -> bool:
    kind = (data_type or "").lower()
    return any(kind.startswith(prefix) for prefix in NUMERIC_TYPES)


def verify(token: str | None, secret: str, columns: dict[str, str | None], now: int) -> Viewer:
    """The viewer a token stands for. `columns` maps each limited column to its data type (None when the
    type isn't known: any scalar then). Raises 401 viewer_token_missing, _invalid or _expired."""
    if not token:
        raise missing()
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise invalid()
    header = _json_part(parts[0])
    if header.get("alg") != "HS256":
        raise invalid()
    try:
        signature = _unb64(parts[2])
    except (ValueError, binascii.Error):
        raise invalid() from None
    if not hmac.compare_digest(signature, _signature(secret, f"{parts[0]}.{parts[1]}")):
        raise invalid()
    claims = _json_part(parts[1])

    exp = _number(claims.get("exp"))
    if exp is None:
        raise invalid()
    iat = _number(claims.get("iat"))
    start = iat if iat is not None and iat <= now + CLOCK_SKEW_S else now
    if exp - start > MAX_LIFETIME_S:
        raise invalid()
    if exp <= now:
        raise ApiError(401, "viewer_token_expired", EXPIRED)

    rows = claims.get("rows")
    if not isinstance(rows, dict):
        raise invalid()
    allowed: dict[str, list[Scalar]] = {}
    for column, data_type in columns.items():
        if column not in rows:
            raise invalid()
        allowed[column] = _values(rows[column], is_numeric(data_type))

    filters = claims.get("filters") or {}
    if not isinstance(filters, dict):
        raise invalid()
    return Viewer(rows=allowed, filters=filters, expires_at=int(exp))
