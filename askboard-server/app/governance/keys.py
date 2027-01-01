"""Key management: each workspace's data key and its rotation (plan 07 sections 3.16, 4.17, 5.11 and 6.8).

Envelope encryption. Each workspace has a data key (32 random bytes) per version; the data key is stored wrapped
by the platform key ring (DV_KEYS, the "Application Key" provider: the master material comes from the
environment). Connection secrets and secret workspace settings are sealed with the workspace's active data key,
and each row keeps the `data_key_version` that sealed it. Rows written before this phase have NULL there and are
still sealed by the key ring directly; they keep working and move over at the first rotation.

Rotate Now makes version n+1 the active key, re-seals every secret row of the workspace in a Celery task, then
retires version n. Old versions keep decrypting until then, so connections work during a rotation. A daily beat
task rotates workspaces past `next_rotation_at`. Only the Application Key provider works in this build.
"""

from __future__ import annotations

import base64
import logging
import os
from datetime import timedelta
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.crypto import NONCE_BYTES, get_keyring
from app.core.envelope import ApiError, validation_error
from app.core.redis import get_redis
from app.db import new_session, platform_session
from app.governance.schemas import KeysIn, KeysOut
from app.models import (
    Connection,
    ConnectionSecret,
    WorkflowSecret,
    WorkspaceDataKey,
    WorkspaceKey,
    WorkspaceSetting,
)

log = logging.getLogger(__name__)

PROVIDERS = ("application", "aws_kms", "gcp_kms", "azure_key_vault", "hashicorp_vault")
PROVIDER_UNAVAILABLE = "Only Application Key works in this build."
ROTATION_DAYS = (1, 3650)
ROTATION_RUNNING = "A rotation is already running."
LOCK_SECONDS = 30 * 60


def _wrap_aad(organization_id: int, version: int) -> str:
    return f"workspace_data_keys:{organization_id}:{version}"


def _only(stmt: Any) -> Any:
    """Key rows are read by id from jobs and platform sessions too; the organization is always explicit."""
    return stmt.execution_options(skip_org_scope=True)


def ensure(db: Session, organization_id: int) -> WorkspaceKey:
    """The workspace's key row and first data key, made on first use (safe when two requests race)."""
    db.execute(
        insert(WorkspaceKey)
        .values(organization_id=organization_id, key_id=f"org-{organization_id}-primary")
        .on_conflict_do_nothing(index_elements=["organization_id"])
    )
    has_key = db.scalar(
        _only(
            select(func.count())
            .select_from(WorkspaceDataKey)
            .where(WorkspaceDataKey.organization_id == organization_id)
        )
    )
    if not has_key:
        blob, master_version = get_keyring().encrypt(
            base64.b64encode(os.urandom(32)).decode(), _wrap_aad(organization_id, 1)
        )
        db.execute(
            insert(WorkspaceDataKey)
            .values(organization_id=organization_id, version=1, wrapped_key=blob, master_key_version=master_version)
            .on_conflict_do_nothing(index_elements=["organization_id", "version"])
        )
    row = db.scalar(_only(select(WorkspaceKey).where(WorkspaceKey.organization_id == organization_id)))
    assert row is not None
    return row


def _key_row(db: Session, organization_id: int, version: int | None) -> WorkspaceDataKey:
    stmt = select(WorkspaceDataKey).where(WorkspaceDataKey.organization_id == organization_id)
    stmt = (
        stmt.where(WorkspaceDataKey.version == version) if version else stmt.where(WorkspaceDataKey.state == "active")
    )
    # Callers seal while building the row that will hold the result: don't flush that half-built row here.
    with db.no_autoflush:
        row = db.scalar(_only(stmt))
        if row is None and version is None:
            ensure(db, organization_id)
            row = db.scalar(_only(stmt))
    if row is None:
        raise LookupError(f"workspace {organization_id} has no data key version {version}")
    return row


def _unwrap(row: WorkspaceDataKey) -> bytes:
    text = get_keyring().decrypt(row.wrapped_key, row.master_key_version, _wrap_aad(row.organization_id, row.version))
    return base64.b64decode(text)


def seal(db: Session, organization_id: int, plaintext: str, aad: str) -> tuple[bytes, int]:
    """Encrypt with the workspace's active data key: (blob, data key version)."""
    row = _key_row(db, organization_id, None)
    nonce = os.urandom(NONCE_BYTES)
    sealed = AESGCM(_unwrap(row)).encrypt(nonce, plaintext.encode(), aad.encode() or None)
    return nonce + sealed, row.version


def open_sealed(db: Session, organization_id: int, blob: bytes, version: int, aad: str) -> str:
    key = _unwrap(_key_row(db, organization_id, version))
    nonce, sealed = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
    return AESGCM(key).decrypt(nonce, sealed, aad.encode() or None).decode()


# --- The rows that hold secrets (a registry, so rotation finds them all) --------------------------------------------


def _reseal_all(db: Session, organization_id: int) -> int:
    """Re-seal every secret row of the workspace with the active data key. Returns how many."""
    from app.ai import provider_keys
    from app.connections import secrets as connection_secrets
    from app.services import workspace as ws
    from app.workflows import service as workflows

    count = 0
    for row in db.scalars(_only(select(ConnectionSecret).where(ConnectionSecret.organization_id == organization_id))):
        connection_secrets.reseal(db, row, connection_secrets.read_text(db, row))
        count += 1
    settings = db.scalars(
        _only(
            select(WorkspaceSetting).where(
                WorkspaceSetting.organization_id == organization_id, WorkspaceSetting.value_encrypted.is_not(None)
            )
        )
    )
    for setting in settings:
        ws.reseal_secret_row(db, setting, ws.read_secret_row(db, setting))
        count += 1
    for provider in provider_keys.all_rows(db, organization_id):  # Insight AI provider keys (phase 08)
        provider_keys.reseal(db, provider, provider_keys.read_row(db, provider))
        count += 1
    for secret in db.scalars(_only(select(WorkflowSecret).where(WorkflowSecret.organization_id == organization_id))):
        workflows.reseal_secret(db, secret)  # API step credentials (phase 10)
        count += 1
    from app.chat import keys as chat_keys

    count += chat_keys.rewrap(db, organization_id)  # Team chat keys (phase 13 4.3)
    return count


# --- The page ---------------------------------------------------------------------------------------------------


def keys_out(db: Session, organization_id: int) -> KeysOut:
    key = ensure(db, organization_id)
    total = int(db.scalar(select(func.count()).select_from(Connection)) or 0)
    broken = 0
    secret_ids = set()
    for row in db.scalars(_only(select(ConnectionSecret).where(ConnectionSecret.organization_id == organization_id))):
        secret_ids.add(row.connection_id)
        try:
            from app.connections.secrets import read_text

            read_text(db, row)
        except Exception:  # a row no live key opens
            broken += 1
    status = "healthy"
    if broken:
        status = "degraded"
    elif key.next_rotation_at is not None and key.next_rotation_at <= clock.now():
        status = "rotation_due"
    return KeysOut(
        provider=key.provider,
        key_id=key.key_id,
        rotation_days=key.rotation_days,
        last_rotated_at=key.last_rotated_at,
        next_rotation_at=key.next_rotation_at,
        encrypted_connections=total - broken,  # a connection without secrets (a file) counts as protected
        total_connections=total,
        status=status,
        master_key_configured=bool(get_keyring().versions),
        managed_material="external-env",
        rotation_state=key.rotation_state,
    )


def update(db: Session, organization_id: int, user_id: int, body: KeysIn) -> None:
    key = ensure(db, organization_id)
    before = {"provider": key.provider, "key_id": key.key_id, "rotation_days": key.rotation_days}
    if body.provider is not None and body.provider != key.provider:
        if body.provider not in PROVIDERS:
            raise validation_error({"provider": "Pick a provider from the list."})
        if body.provider != "application":
            raise ApiError(
                400, "provider_unavailable", PROVIDER_UNAVAILABLE, {"fields": {"provider": PROVIDER_UNAVAILABLE}}
            )
    if body.key_id is not None:
        key_id = body.key_id.strip()
        if not 1 <= len(key_id) <= 120:
            raise validation_error({"key_id": "Use 1 to 120 characters."})
        key.key_id = key_id
    if body.rotation_days is not None:
        low, high = ROTATION_DAYS
        if not low <= body.rotation_days <= high:
            raise validation_error({"rotation_days": f"Use a value from {low} to {high:,}."})
        key.rotation_days = body.rotation_days
        if key.last_rotated_at is not None:
            key.next_rotation_at = key.last_rotated_at + timedelta(days=key.rotation_days)
    key.updated_by = user_id
    after = {"provider": key.provider, "key_id": key.key_id, "rotation_days": key.rotation_days}
    if after != before:
        audit.write(db, organization_id=organization_id, action="update", entity_type="workspace_key",
                    entity_id=organization_id, before=before, after=after)  # fmt: skip


def dispatch(organization_id: int, user_id: int | None) -> None:
    from app.worker import celery_app

    celery_app.send_task("dataviz.governance.rotate_key", args=[organization_id, user_id])


def start_rotation(db: Session, organization_id: int, user_id: int | None) -> str:
    """Mark the rotation running (409 when one is); the caller commits, then dispatches."""
    key = ensure(db, organization_id)
    if key.rotation_state == "running":
        raise ApiError(409, "rotation_running", ROTATION_RUNNING)
    key.rotation_state = "running"
    key.updated_by = user_id
    version = int(
        db.scalar(
            _only(select(func.max(WorkspaceDataKey.version)).where(WorkspaceDataKey.organization_id == organization_id))
        )
        or 0
    )
    return f"keyrot_{organization_id}_{version + 1}"


def rotate(organization_id: int, user_id: int | None) -> str:
    """The Celery side: make a new data key, re-seal every secret, retire the old key."""
    lock = f"keyrot:{organization_id}"
    r = get_redis()
    if not r.set(lock, "1", nx=True, ex=LOCK_SECONDS):
        return "locked"
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        key = ensure(db, organization_id)
        old = _key_row(db, organization_id, None)
        old.state = "retiring"
        db.flush()  # the active slot is free before the new key takes it
        version = old.version + 1
        blob, master_version = get_keyring().encrypt(
            base64.b64encode(os.urandom(32)).decode(), _wrap_aad(organization_id, version)
        )
        db.add(
            WorkspaceDataKey(
                organization_id=organization_id, version=version, wrapped_key=blob, master_key_version=master_version
            )
        )
        db.flush()
        resealed = _reseal_all(db, organization_id)
        old.state = "retired"
        old.retired_at = clock.now()
        for leftover in db.scalars(
            _only(
                select(WorkspaceDataKey).where(
                    WorkspaceDataKey.organization_id == organization_id, WorkspaceDataKey.state == "retiring"
                )
            )
        ):
            leftover.state, leftover.retired_at = "retired", clock.now()
        key.last_rotated_at = clock.now()
        key.next_rotation_at = key.last_rotated_at + timedelta(days=key.rotation_days)
        key.rotation_state = "idle"
        audit.write(db, organization_id=organization_id, action="rotate", entity_type="workspace_key",
                    entity_id=organization_id, after={"version": version, "resealed": resealed},
                    actor=audit.actor_for(db, user_id) or {"actor_type": "system"})  # fmt: skip
        db.commit()
        return "done"
    except Exception:
        db.rollback()
        log.exception("key rotation failed", extra={"organization_id": organization_id})
        failed = ensure(db, organization_id)
        failed.rotation_state = "failed"
        db.commit()
        return "failed"
    finally:
        db.close()
        r.delete(lock)


def rotate_due() -> int:
    """Daily: start a rotation in every workspace past its next rotation date."""
    started = 0
    with platform_session() as db:
        due = list(
            db.scalars(
                select(WorkspaceKey.organization_id).where(
                    WorkspaceKey.next_rotation_at <= clock.now(), WorkspaceKey.rotation_state != "running"
                )
            )
        )
    for organization_id in due:
        if rotate(organization_id, None) == "done":
            started += 1
    return started


def rewrap_all(db: Session) -> int:
    """`python -m app.cli rotate-keys`: wrap every data key with the newest key-ring version."""
    keyring = get_keyring()
    changed = 0
    rows = db.scalars(
        _only(select(WorkspaceDataKey).where(WorkspaceDataKey.master_key_version != keyring.current_version))
    )
    for row in rows:
        aad = _wrap_aad(row.organization_id, row.version)
        plain = keyring.decrypt(row.wrapped_key, row.master_key_version, aad)
        row.wrapped_key, row.master_key_version = keyring.encrypt(plain, aad)
        changed += 1
    return changed
