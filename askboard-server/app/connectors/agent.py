"""The TallyPrime program's key and download (plan 13 sections 3.15 and 4.12).

"Get the Tally program" makes a new key (32 random bytes), keeps only its SHA-256 hash, revokes the old key, and
returns a zip of the program (tally_program/askboard_tally.py), its README and a config.json with the server address,
the connection id, the key, Tally's local address and the XML requests to send (the day it runs fills `{TO_DATE}`).
Each accepted upload records `last_seen_at` and the address it came from; uploads sooner than 15 minutes after the
last one are refused (429 `too_soon`).
"""

from __future__ import annotations

import hashlib
import io
import json
import secrets
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.connections.config import ConnConfig
from app.connectors import tallyprime
from app.core import audit, clock
from app.models import Connection, ConnectorAgentKey

PROGRAM_DIR = Path(__file__).parent / "tally_program"
MIN_GAP = timedelta(minutes=15)  # an upload at most every 15 minutes


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def reset_key(db: Session, row: Connection, user_id: int) -> str:
    """A new key for the connection; the old one stops working. Returns the key (shown once, inside the zip)."""
    now = clock.now()
    db.execute(
        update(ConnectorAgentKey)
        .where(ConnectorAgentKey.connection_id == row.id, ConnectorAgentKey.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    key = secrets.token_urlsafe(32)
    db.add(
        ConnectorAgentKey(
            organization_id=row.organization_id, connection_id=row.id, key_hash=hash_key(key), created_by=user_id
        )
    )
    audit.write(
        db,
        organization_id=row.organization_id,
        action="key_reset",
        entity_type="tally_program",
        entity_id=row.id,
        after={"connection": row.name},
    )
    db.commit()
    return key


def program_zip(cfg: ConnConfig, server_url: str, key: str, from_date: Any) -> bytes:
    requests = {
        name: tallyprime.request_xml(name, cfg.options.get("company"), from_date, tallyprime.TO_DATE)
        for name in tallyprime.REQUESTS
    }
    config = {
        "server": server_url,
        "connection_id": cfg.connection_id,
        "key": key,
        "tally": f"http://localhost:{tallyprime.DEFAULT_PORT}",
        "company": cfg.options.get("company") or None,
        "requests": requests,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "AskboardTally/askboard_tally.py", (PROGRAM_DIR / "askboard_tally.py").read_text(encoding="utf-8")
        )
        archive.writestr("AskboardTally/README.txt", (PROGRAM_DIR / "README.txt").read_text(encoding="utf-8"))
        archive.writestr("AskboardTally/config.json", json.dumps(config, indent=2))
    return buffer.getvalue()


def find_key(db: Session, key: str) -> ConnectorAgentKey | None:
    """The live key row for a program's bearer key (no workspace scope: the key says which one)."""
    if not key:
        return None
    return db.scalar(
        select(ConnectorAgentKey).where(
            ConnectorAgentKey.key_hash == hash_key(key), ConnectorAgentKey.revoked_at.is_(None)
        )
    )


def last_seen(db: Session, connection_id: int) -> datetime | None:
    return db.scalar(
        select(ConnectorAgentKey.last_seen_at)
        .where(ConnectorAgentKey.connection_id == connection_id, ConnectorAgentKey.last_seen_at.is_not(None))
        .order_by(ConnectorAgentKey.last_seen_at.desc())
        .limit(1)
    )


def has_key(db: Session, connection_id: int) -> bool:
    return (
        db.scalar(
            select(ConnectorAgentKey.id).where(
                ConnectorAgentKey.connection_id == connection_id, ConnectorAgentKey.revoked_at.is_(None)
            )
        )
        is not None
    )


def program_states(db: Session, connection_ids: list[int]) -> dict[int, tuple[bool, datetime | None]]:
    """For the cards: per TallyPrime connection, whether a live key exists and when the program last sent data."""
    found: dict[int, tuple[bool, datetime | None]] = {}
    if not connection_ids:
        return found
    rows = db.execute(
        select(ConnectorAgentKey.connection_id, ConnectorAgentKey.revoked_at, ConnectorAgentKey.last_seen_at).where(
            ConnectorAgentKey.connection_id.in_(connection_ids)
        )
    )
    for connection_id, revoked_at, seen in rows:
        live, latest = found.get(connection_id, (False, None))
        if seen is not None and (latest is None or seen > latest):
            latest = seen
        found[connection_id] = (live or revoked_at is None, latest)
    return found
