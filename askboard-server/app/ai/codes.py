"""Signed codes: what AI tools take and return instead of database ids (plan 08 section 4.5).

A code is a kind prefix, then the id and a 48-bit HMAC of (organization, kind, id), both in lowercase base32:
`ds_` + base32(id) + base32(mac, 10 characters). The HMAC key is derived per workspace from the server secret,
so a code made up by the model, a bare number, or a code from another workspace never decodes: each is refused
as `not_found`.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from functools import lru_cache

from app.config import get_settings

# Kind -> prefix (plan 08 section 4.5).
PREFIXES: dict[str, str] = {
    "dataset": "ds",
    "chart": "ch",
    "dashboard": "dash",
    "connection": "conn",
    "schedule": "sch",
    "workflow": "wf",
    "run": "run",
    "verified_answer": "va",
    "result": "res",
    "proposal": "prop",
    "approval": "apr",
    "member": "mem",
    "role": "role",
    "policy": "pol",
}
KINDS: dict[str, str] = {prefix: kind for kind, prefix in PREFIXES.items()}

_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"  # RFC 4648 base32, lowercase
_DIGIT = {c: i for i, c in enumerate(_ALPHABET)}
_MAC_CHARS = 10  # 48 bits in 5-bit digits
_MAC_BITS = 48


class CodeError(ValueError):
    """Not a code of this workspace (or not of the kind asked for)."""


def _b32(number: int, width: int = 0) -> str:
    out = []
    while number:
        number, digit = divmod(number, 32)
        out.append(_ALPHABET[digit])
    text = "".join(reversed(out)) or _ALPHABET[0]
    return text.rjust(width, _ALPHABET[0])


def _from_b32(text: str) -> int:
    number = 0
    for c in text:
        digit = _DIGIT.get(c)
        if digit is None:
            raise CodeError(text)
        number = number * 32 + digit
    return number


@lru_cache(maxsize=1024)
def _workspace_key(secret: str, organization_id: int) -> bytes:
    return hmac.new(secret.encode(), f"ai-codes:v1:{organization_id}".encode(), hashlib.sha256).digest()


@dataclass(frozen=True)
class CodeSigner:
    """Encodes and decodes the codes of one workspace."""

    organization_id: int

    def _mac(self, kind: str, item_id: int) -> int:
        key = _workspace_key(get_settings().secret_key, self.organization_id)
        digest = hmac.new(key, f"{self.organization_id}:{kind}:{item_id}".encode(), hashlib.sha256).digest()
        return int.from_bytes(digest[: _MAC_BITS // 8], "big")

    def encode(self, kind: str, item_id: int) -> str:
        if kind not in PREFIXES:
            raise KeyError(kind)
        if item_id < 1:
            raise ValueError("ids start at 1")
        return f"{PREFIXES[kind]}_{_b32(item_id)}{_b32(self._mac(kind, item_id), _MAC_CHARS)}"

    def decode_any(self, code: object, kinds: tuple[str, ...] | None = None) -> tuple[str, int]:
        """(kind, id) for a code of one of `kinds` (any kind when None). Raises CodeError otherwise."""
        if not isinstance(code, str):
            raise CodeError(str(code))  # a number, a list...
        prefix, sep, body = code.strip().partition("_")
        kind = KINDS.get(prefix)
        if not sep or kind is None or (kinds is not None and kind not in kinds):
            raise CodeError(code)
        if len(body) <= _MAC_CHARS:
            raise CodeError(code)
        id_part, mac_part = body[:-_MAC_CHARS], body[-_MAC_CHARS:]
        if id_part.startswith(_ALPHABET[0]):
            raise CodeError(code)  # ids are at least 1: a leading zero digit means a second spelling
        item_id = _from_b32(id_part)
        mac = _from_b32(mac_part)
        if not hmac.compare_digest(_b32(mac, _MAC_CHARS), _b32(self._mac(kind, item_id), _MAC_CHARS)):
            raise CodeError(code)
        return kind, item_id

    def decode(self, kind: str, code: object) -> int:
        """The id behind a code of this kind. Raises CodeError for anything else."""
        return self.decode_any(code, (kind,))[1]

    def try_decode(self, kind: str, code: object) -> int | None:
        try:
            return self.decode(kind, code)
        except CodeError:
            return None


def signer_for(organization_id: int) -> CodeSigner:
    return CodeSigner(organization_id)
