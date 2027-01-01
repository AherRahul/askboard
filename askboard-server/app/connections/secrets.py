"""A connection's secrets (plan 01 section 4.3).

Every secret field that is set (password, private key and passphrase, service account JSON, secret access
key, Snowflake token, SECURE EXTRA) is kept as one encrypted JSON object in `connection_secrets`, using the
workspace's data key (phase 07, app/governance/keys.py; rows written earlier stay sealed by the phase 00
key ring until the first key rotation, `data_key_version` NULL). The ciphertext is bound to its connection,
so a blob copied into another row won't decrypt. Replies never carry a value: only `has_password` and the
`secrets_set` list of names.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import get_keyring
from app.governance import keys
from app.models import ConnectionSecret

SECURE_EXTRA = "secure_extra"


def _aad(organization_id: int, connection_id: int) -> str:
    return f"connection_secrets:{organization_id}:{connection_id}"


def read_text(db: Session, row: ConnectionSecret) -> str:
    """The row's plain JSON, whichever key sealed it."""
    aad = _aad(row.organization_id, row.connection_id)
    if row.data_key_version is None:
        return get_keyring().decrypt(row.ciphertext, row.key_version, aad)
    return keys.open_sealed(db, row.organization_id, row.ciphertext, row.data_key_version, aad)


def reseal(db: Session, row: ConnectionSecret, plain: str) -> None:
    """Seal the plain JSON with the workspace's active data key (writes and key rotation)."""
    row.ciphertext, version = keys.seal(db, row.organization_id, plain, _aad(row.organization_id, row.connection_id))
    row.key_version = row.data_key_version = version


def read(db: Session, organization_id: int, connection_id: int) -> dict[str, Any]:
    row = db.get(ConnectionSecret, connection_id)
    if row is None or row.organization_id != organization_id:
        return {}
    return dict(json.loads(read_text(db, row)))


def fields_set(db: Session, connection_id: int) -> list[str]:
    row = db.get(ConnectionSecret, connection_id)
    return list(row.fields_set) if row else []


def fields_set_for(db: Session, connection_ids: list[int]) -> dict[int, list[str]]:
    if not connection_ids:
        return {}
    rows = db.execute(
        select(ConnectionSecret.connection_id, ConnectionSecret.fields_set).where(
            ConnectionSecret.connection_id.in_(connection_ids)
        )
    ).all()
    return {cid: list(names) for cid, names in rows}


def write(db: Session, organization_id: int, connection_id: int, values: dict[str, Any]) -> None:
    """Store `values` (empty strings and empty objects dropped). An empty result removes the row."""
    kept = {k: v for k, v in values.items() if v not in (None, "", {})}
    row = db.get(ConnectionSecret, connection_id)
    if not kept:
        if row is not None:
            db.delete(row)
        return
    if row is None:
        row = ConnectionSecret(organization_id=organization_id, connection_id=connection_id)
        db.add(row)
    reseal(db, row, json.dumps(kept, sort_keys=True))
    row.fields_set = sorted(kept)


def merge(saved: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    """Edit rule: an absent or empty secret keeps the saved value; a non-empty one replaces it."""
    merged = dict(saved)
    for key, value in incoming.items():
        if value not in (None, "", {}):
            merged[key] = value
    return merged


def rotate(db: Session) -> int:
    """Re-encrypt rows still sealed by an older key-ring version (`python -m app.cli rotate-keys`). Rows sealed by a
    workspace data key are left alone: rotate-keys re-wraps the data keys instead."""
    keyring = get_keyring()
    changed = 0
    rows = db.scalars(
        select(ConnectionSecret)
        .where(ConnectionSecret.data_key_version.is_(None), ConnectionSecret.key_version != keyring.current_version)
        .execution_options(skip_org_scope=True)
    )
    for row in rows:
        aad = _aad(row.organization_id, row.connection_id)
        plain = keyring.decrypt(row.ciphertext, row.key_version, aad)
        row.ciphertext, row.key_version = keyring.encrypt(plain, aad)
        changed += 1
    return changed
