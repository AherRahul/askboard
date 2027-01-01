"""Encryption for stored secrets (plan 4.14): AES-256-GCM with a versioned key ring.

DV_KEYS="1:<base64>,2:<base64>": the highest version encrypts, every listed version decrypts.
Each stored value keeps its key_version; `python -m app.cli rotate-keys` re-encrypts old rows.
The optional `aad` binds a ciphertext to where it is stored (for example "workspace_settings:7:smtp"),
so a value copied into another row fails to decrypt.
"""

from __future__ import annotations

import base64
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

NONCE_BYTES = 12


class KeyRingError(ValueError):
    pass


class KeyRing:
    def __init__(self, spec: str) -> None:
        self._keys: dict[int, bytes] = {}
        for part in filter(None, (p.strip() for p in spec.split(","))):
            version_text, _, encoded = part.partition(":")
            if not version_text.isdigit() or not encoded:
                raise KeyRingError("DV_KEYS must look like 1:<base64>,2:<base64>")
            key = base64.b64decode(encoded)
            if len(key) != 32:
                raise KeyRingError(f"key version {version_text} is not 32 bytes")
            self._keys[int(version_text)] = key
        if not self._keys:
            raise KeyRingError("DV_KEYS is empty")

    @property
    def current_version(self) -> int:
        return max(self._keys)

    @property
    def versions(self) -> list[int]:
        return sorted(self._keys)

    def encrypt(self, plaintext: str, aad: str = "") -> tuple[bytes, int]:
        version = self.current_version
        nonce = os.urandom(NONCE_BYTES)
        sealed = AESGCM(self._keys[version]).encrypt(nonce, plaintext.encode(), aad.encode() or None)
        return nonce + sealed, version

    def decrypt(self, blob: bytes, version: int, aad: str = "") -> str:
        key = self._keys.get(version)
        if key is None:
            raise KeyRingError(f"key version {version} is not in DV_KEYS")
        nonce, sealed = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
        return AESGCM(key).decrypt(nonce, sealed, aad.encode() or None).decode()


def generate_key() -> str:
    return base64.b64encode(os.urandom(32)).decode()


@lru_cache
def get_keyring() -> KeyRing:
    return KeyRing(get_settings().keys)
