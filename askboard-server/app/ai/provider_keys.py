"""Stored provider API keys (plan 08 sections 4.1 and 5.2).

One key per provider, sealed with the workspace data key (phase 07 key management) and re-sealed when that key
rotates (`app.governance.keys._reseal_all`). The key never leaves the server: callers get `key_set`, the last
4 characters and when it was set.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AiProvider


def _aad(organization_id: int, provider: str) -> str:
    return f"ai_providers:{organization_id}:{provider}"


def fingerprint(key: str) -> str:
    """The first 16 hex characters of the key's SHA-256: tells two saves of the same key apart from a change."""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def store(db: Session, organization_id: int, provider: str, key: str, user_id: int | None) -> AiProvider:
    """Save (or replace) the provider's key. The caller commits."""
    from app.governance import keys

    row = db.get(AiProvider, (organization_id, provider))
    if row is None:
        row = AiProvider(organization_id=organization_id, provider=provider)
        db.add(row)
    row.api_key_encrypted, row.key_version = keys.seal(db, organization_id, key, _aad(organization_id, provider))
    row.key_last4 = key[-4:]
    row.key_fingerprint = fingerprint(key)
    row.set_by = user_id
    row.set_at = clock.now()
    return row


def remove(db: Session, organization_id: int, provider: str) -> bool:
    row = db.get(AiProvider, (organization_id, provider))
    if row is None:
        return False
    db.delete(row)
    return True


def read(db: Session, organization_id: int, provider: str) -> str | None:
    """The provider's key in clear, for the adapter. None when none is stored."""
    row = db.get(AiProvider, (organization_id, provider))
    return None if row is None else read_row(db, row)


def read_row(db: Session, row: AiProvider) -> str:
    from app.governance import keys

    assert row.key_version is not None
    return keys.open_sealed(
        db, row.organization_id, row.api_key_encrypted, row.key_version, _aad(row.organization_id, row.provider)
    )


def reseal(db: Session, row: AiProvider, key: str) -> None:
    """Seal again with the workspace's active data key (key rotation)."""
    from app.governance import keys

    row.api_key_encrypted, row.key_version = keys.seal(
        db, row.organization_id, key, _aad(row.organization_id, row.provider)
    )


def all_rows(db: Session, organization_id: int) -> list[AiProvider]:
    return list(
        db.scalars(
            select(AiProvider)
            .where(AiProvider.organization_id == organization_id)
            .execution_options(skip_org_scope=True)
            .order_by(AiProvider.provider)
        )
    )
