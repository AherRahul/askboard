"""Keys, tokens, codes and client secrets for AI connections (plan 09 sections 4.7, 4.8, 4.11 and 4.16).

All are random strings with a readable prefix, shown once and stored only as an HMAC-SHA-256 with a key derived
from the server secret, so a copy of the database can't be used to act as anyone. Lookups go through the unique
hash index; nothing compares secrets in the clear.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import string
from functools import lru_cache

from app.config import get_settings

ALPHABET = string.ascii_letters + string.digits  # base62

PAT_PREFIX = "aidv_pat_"  # personal API key
ACCESS_PREFIX = "aidv_oat_"  # OAuth access token
REFRESH_PREFIX = "aidv_ort_"  # OAuth refresh token
CODE_PREFIX = "aidv_oac_"  # OAuth authorization code
CLIENT_ID_PREFIX = "aidv_oc_"  # OAuth client ID (admin-made and registered)
CLIENT_SECRET_PREFIX = "aidv_ocs_"  # noqa: S105 - a prefix, not a secret: OAuth client secret (admin-made)

SECRET_CHARS = 40  # about 238 bits
CLIENT_ID_CHARS = 24
SHOWN_CHARS = 4  # aidv_pat_3UcG...


def random_part(length: int = SECRET_CHARS) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def new_secret(prefix: str, length: int = SECRET_CHARS) -> str:
    return prefix + random_part(length)


@lru_cache(maxsize=1)
def _key(secret_key: str) -> bytes:
    return hmac.new(secret_key.encode(), b"dataviz-mcp-secrets-v1", hashlib.sha256).digest()


def fingerprint(value: str) -> bytes:
    """What the database keeps for a key, token, code or client secret."""
    return hmac.new(_key(get_settings().secret_key), value.encode(), hashlib.sha256).digest()


def display_prefix(key: str) -> str:
    """`aidv_pat_3UcG` for the list (the page adds the ellipsis)."""
    for prefix in (PAT_PREFIX, ACCESS_PREFIX, REFRESH_PREFIX, CLIENT_SECRET_PREFIX):
        if key.startswith(prefix):
            return key[: len(prefix) + SHOWN_CHARS]
    return key[:SHOWN_CHARS]


def looks_like(value: str, prefix: str) -> bool:
    body = value[len(prefix) :]
    return value.startswith(prefix) and len(body) == SECRET_CHARS and all(c in ALPHABET for c in body)
