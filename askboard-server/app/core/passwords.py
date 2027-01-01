"""Password rules and hashing (plan 4.5): 12+ characters, 3 of 4 kinds, argon2id."""

from __future__ import annotations

import string
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.config import get_settings

MIN_LENGTH = 12
RULE_MESSAGE = "At least 12 characters, using 3 or more of: lowercase, uppercase, digits, symbols."


def password_problem(password: str, min_length: int = MIN_LENGTH) -> str | None:
    """None when the password is acceptable, else the field message to show.

    `min_length` is the hook for the workspace's own minimum (phase 07); it can only raise the bar.
    """
    kinds = sum(
        (
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(c in string.punctuation or not c.isalnum() for c in password),
        )
    )
    if len(password) < max(min_length, MIN_LENGTH) or kinds < 3:
        if min_length > MIN_LENGTH:
            return f"At least {min_length} characters, using 3 or more of: lowercase, uppercase, digits, symbols."
        return RULE_MESSAGE
    return None


@lru_cache
def _hasher() -> PasswordHasher:
    if get_settings().argon2_profile == "fast":
        return PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
    return PasswordHasher()  # argon2id with the library's recommended cost


def hash_password(password: str) -> str:
    return _hasher().hash(password)


@lru_cache
def _dummy_hash() -> str:
    return _hasher().hash("dummy-password-for-timing")


def verify_password(password_hash: str | None, password: str) -> bool:
    """Checks a password. With no hash (unknown email) it still spends the same time hashing."""
    try:
        return _hasher().verify(password_hash or _dummy_hash(), password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
