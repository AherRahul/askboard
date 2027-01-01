"""Link tokens (plan 06 section 4.3): 32 random bytes, base64url (43 characters).

Stored twice: the SHA-256 for lookup (an index hit, compared by the database, so nothing about a wrong token
leaks through timing beyond "no such row") and encrypted, bound to the row, so the card can show the
address again. Embed secrets are 32 random bytes too, stored encrypted.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import get_settings
from app.core.crypto import get_keyring
from app.core.security import random_token, sha256


@dataclass(frozen=True)
class NewToken:
    token: str
    token_hash: bytes
    encrypted: bytes
    key_version: int


def _aad(kind: str) -> str:
    # Bound to the column it lives in (the row id isn't known before the insert; the hash ties token to row).
    return f"share_links:{kind}"


def seal(token: str) -> NewToken:
    """A given token, ready to store (new links make one; the example links have fixed ones)."""
    encrypted, version = get_keyring().encrypt(token, _aad("token"))
    return NewToken(token, sha256(token), encrypted, version)


def new_token() -> NewToken:
    return seal(random_token(32))


def reveal(encrypted: bytes, version: int) -> str:
    return get_keyring().decrypt(encrypted, version, _aad("token"))


def lookup_hash(token: str) -> bytes:
    return sha256(token.strip())


def new_secret() -> tuple[str, bytes, int]:
    secret = random_token(32)
    encrypted, version = get_keyring().encrypt(secret, _aad("secret"))
    return secret, encrypted, version


def reveal_secret(encrypted: bytes, version: int) -> str:
    return get_keyring().decrypt(encrypted, version, _aad("secret"))


def public_url(token: str) -> str:
    return f"{get_settings().root_url()}/s/{token}"


def embed_url(token: str) -> str:
    return f"{get_settings().root_url()}/embed/dashboards/{token}"


def iframe_code(url: str) -> str:
    return (
        f'<iframe src="{url}" title="Board" width="100%" height="640" style="border:0" '
        'loading="lazy" allow="fullscreen"></iframe>'
    )
