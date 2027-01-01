"""The chat key: encryption at rest for message text and chart cards (plan 13 sections 4.3, 5.5 and 7.1 task 2).

- Each workspace has chat key versions (32 random bytes each). A version is stored sealed with the workspace's data
  key (phase 07 4.17, `app/governance/keys.py`), so the chat key is "a data key wrapped by the workspace key ring".
- Messages are sealed with AES-256-GCM under the current version. The text uses the row's `nonce`; the card carries
  a nonce of its own as its first 12 bytes (one nonce never seals two texts). The associated data binds each
  ciphertext to its workspace, conversation and seq, so a ciphertext copied to another row doesn't open.
- Rotate key (6.9): version n+1 becomes current at once; a background task re-seals older messages in batches of
  1,000 and sets `retired_at` on the older versions once none is left. "Rotating" is simply "an older version isn't
  retired yet", so the state survives restarts; the nightly chat task resumes a rotation a stopped worker left.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.crypto import NONCE_BYTES
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.db import new_session
from app.governance import keys as workspace_keys
from app.models import ChatKey, ChatMessage

log = logging.getLogger("dataviz.chat")

BATCH = 1000
LOCK_SECONDS = 30 * 60
ROTATION_RUNNING = "A key rotation is already running."


def _wrap_aad(organization_id: int, version: int) -> str:
    return f"chat_keys:{organization_id}:{version}"


def _aad(organization_id: int, conversation_id: int, seq: int, part: str) -> bytes:
    return f"chat_messages:{organization_id}:{conversation_id}:{seq}:{part}".encode()


def _only(stmt: Any) -> Any:
    """Key rows are read from jobs too; the organization is always explicit."""
    return stmt.execution_options(skip_org_scope=True)


# --- Versions ---------------------------------------------------------------------------------------------------------


def _insert_version(db: Session, organization_id: int, version: int) -> bool:
    """A new key version, sealed with the workspace's active data key. False when it already existed."""
    blob, data_version = workspace_keys.seal(
        db, organization_id, base64.b64encode(os.urandom(32)).decode(), _wrap_aad(organization_id, version)
    )
    result = db.execute(
        insert(ChatKey)
        .values(organization_id=organization_id, version=version, wrapped_key=blob, data_key_version=data_version)
        .on_conflict_do_nothing(index_elements=["organization_id", "version"])
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]


def versions(db: Session, organization_id: int) -> list[ChatKey]:
    return list(
        db.scalars(_only(select(ChatKey).where(ChatKey.organization_id == organization_id).order_by(ChatKey.version)))
    )


def ensure(db: Session, organization_id: int) -> ChatKey:
    """The current (newest) version, making version 1 on first use (safe when two requests race)."""
    found = versions(db, organization_id)
    if not found:
        _insert_version(db, organization_id, 1)
        found = versions(db, organization_id)
    return found[-1]


def _key_bytes(db: Session, organization_id: int, version: int) -> bytes:
    """The unsealed key of one version, cached on the session (rows never change once written)."""
    cache: dict[tuple[int, int], bytes] = db.info.setdefault("chat_key_bytes", {})
    found = cache.get((organization_id, version))
    if found is not None:
        return found
    row = db.scalar(
        _only(select(ChatKey).where(ChatKey.organization_id == organization_id, ChatKey.version == version))
    )
    if row is None:
        raise LookupError(f"workspace {organization_id} has no chat key version {version}")
    text = workspace_keys.open_sealed(
        db, organization_id, row.wrapped_key, row.data_key_version, _wrap_aad(organization_id, version)
    )
    found = cache[(organization_id, version)] = base64.b64decode(text)
    return found


# --- Sealing and opening messages -------------------------------------------------------------------------------------


def seal(
    db: Session, organization_id: int, conversation_id: int, seq: int, text: str | None, card: dict[str, Any] | None
) -> tuple[bytes | None, bytes | None, bytes | None, int]:
    """(body_ct, card_ct, nonce, key_version) for a message's text and card under the current version."""
    current = ensure(db, organization_id)
    return _seal_with(db, organization_id, current.version, conversation_id, seq, text, card)


def _seal_with(
    db: Session,
    organization_id: int,
    version: int,
    conversation_id: int,
    seq: int,
    text: str | None,
    card: dict[str, Any] | None,
) -> tuple[bytes | None, bytes | None, bytes | None, int]:
    cipher = AESGCM(_key_bytes(db, organization_id, version))
    body_ct = nonce = card_ct = None
    if text is not None:
        nonce = os.urandom(NONCE_BYTES)
        body_ct = cipher.encrypt(nonce, text.encode(), _aad(organization_id, conversation_id, seq, "body"))
    if card is not None:
        card_nonce = os.urandom(NONCE_BYTES)
        sealed = cipher.encrypt(
            card_nonce, json.dumps(card, separators=(",", ":")).encode(),
            _aad(organization_id, conversation_id, seq, "card"),
        )  # fmt: skip
        card_ct = card_nonce + sealed
    return body_ct, card_ct, nonce, version


def open_body(db: Session, message: ChatMessage) -> str | None:
    if message.body_ct is None or message.nonce is None:
        return None
    cipher = AESGCM(_key_bytes(db, message.organization_id, message.key_version))
    aad = _aad(message.organization_id, message.conversation_id, message.seq, "body")
    return cipher.decrypt(message.nonce, message.body_ct, aad).decode()


def open_card(db: Session, message: ChatMessage) -> dict[str, Any] | None:
    if message.card_ct is None:
        return None
    cipher = AESGCM(_key_bytes(db, message.organization_id, message.key_version))
    aad = _aad(message.organization_id, message.conversation_id, message.seq, "card")
    nonce, sealed = message.card_ct[:NONCE_BYTES], message.card_ct[NONCE_BYTES:]
    found = json.loads(cipher.decrypt(nonce, sealed, aad).decode())
    return found if isinstance(found, dict) else None


# --- Rotation ---------------------------------------------------------------------------------------------------------


def rotating(db: Session, organization_id: int) -> bool:
    """True while an older version isn't retired yet (its messages are still moving)."""
    found = versions(db, organization_id)
    return any(k.retired_at is None for k in found[:-1])


def progress(db: Session, organization_id: int) -> int | None:
    """Percent of messages already on the current version while rotating, else None."""
    if not rotating(db, organization_id):
        return None
    current = ensure(db, organization_id).version
    total = int(db.scalar(_only(select(func.count()).where(ChatMessage.organization_id == organization_id))) or 0)
    if total == 0:
        return 100
    old = int(
        db.scalar(
            _only(
                select(func.count()).where(
                    ChatMessage.organization_id == organization_id, ChatMessage.key_version < current
                )
            )
        )
        or 0
    )
    return int((total - old) * 100 / total)


def start_rotation(db: Session, organization_id: int, user_id: int) -> ChatKey:
    """Make version n+1 current (409 `rotation_running` while one runs) and audit `chat_key.rotate`. The caller
    commits, then calls `dispatch_rekey`."""
    if rotating(db, organization_id):
        raise ApiError(409, "rotation_running", ROTATION_RUNNING)
    current = ensure(db, organization_id)
    version = current.version + 1
    if not _insert_version(db, organization_id, version):
        raise ApiError(409, "rotation_running", ROTATION_RUNNING)
    audit.write(db, organization_id=organization_id, action="rotate", entity_type="chat_key",
                entity_id=organization_id, before={"version": current.version}, after={"version": version})  # fmt: skip
    return ensure(db, organization_id)


def dispatch_rekey(organization_id: int) -> None:
    from app.chat import jobs

    jobs.dispatch("dataviz.chat.rekey", [organization_id])


def rekey(organization_id: int) -> int:
    """The Celery side: re-seal older messages in batches of 1,000, then retire the older versions. Returns how many
    messages moved. One run per workspace at a time (Redis lock)."""
    r = get_redis()
    lock = f"chat:rekey:{organization_id}"
    if not r.set(lock, "1", nx=True, ex=LOCK_SECONDS):
        return 0
    moved = 0
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        current = ensure(db, organization_id).version
        while True:
            batch = list(
                db.scalars(
                    select(ChatMessage)
                    .where(ChatMessage.key_version < current)
                    .order_by(ChatMessage.id)
                    .limit(BATCH)
                    .with_for_update()
                )
            )
            if not batch:
                break
            for message in batch:
                text = open_body(db, message)
                card = open_card(db, message)
                body_ct, card_ct, nonce, _ = _seal_with(
                    db, organization_id, current, message.conversation_id, message.seq, text, card
                )
                message.body_ct, message.card_ct, message.nonce, message.key_version = body_ct, card_ct, nonce, current
                moved += 1
            db.commit()
        db.execute(
            update(ChatKey)
            .where(ChatKey.organization_id == organization_id, ChatKey.version < current, ChatKey.retired_at.is_(None))
            .values(retired_at=clock.now())
            .execution_options(synchronize_session=False)
        )
        db.commit()
        return moved
    except Exception:
        db.rollback()
        log.exception("chat.rekey_failed", extra={"organization_id": organization_id})
        return moved
    finally:
        db.close()
        r.delete(lock)


def unfinished() -> list[int]:
    """Workspaces with an older key version not yet retired (a rotation a stopped worker left)."""
    from app.db import platform_session

    with platform_session() as db:
        # The current version is never retired, so "rotating" means more than one unretired version.
        rows = db.scalars(
            select(ChatKey.organization_id)
            .where(ChatKey.retired_at.is_(None))
            .group_by(ChatKey.organization_id)
            .having(func.count() > 1)
        )
        return sorted(int(r) for r in rows)


def rewrap(db: Session, organization_id: int) -> int:
    """Phase 07 rotates the workspace data key: re-seal every chat key version with the new active data key."""
    changed = 0
    for row in versions(db, organization_id):
        aad = _wrap_aad(organization_id, row.version)
        plain = workspace_keys.open_sealed(db, organization_id, row.wrapped_key, row.data_key_version, aad)
        row.wrapped_key, row.data_key_version = workspace_keys.seal(db, organization_id, plain, aad)
        changed += 1
    return changed
