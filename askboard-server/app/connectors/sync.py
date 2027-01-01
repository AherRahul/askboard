"""Keeping an app connection's copy up to date (plan 13 sections 4.10 and 4.11), and MongoDB's the same way.

A sync reads the source (readers.py), writes the tables as Parquet into a temporary folder, then swaps them in at
once with the table list and row counts. A failure keeps the last good copy, records the error on the connection
and in `connection_syncs`, and writes `connection.sync_failed` to the audit log. One sync per connection at a time:
a Redis lock (`sync:lock:{connection}`, one hour), and "Update now" answers 409 `sync_running` while one runs.

Triggers: `initial` (right after Connect, and after an edit that changes what is read), `schedule` (the every-minute
beat, `due`), `manual` ("Update now") and `agent` (an upload from the Tally program). Syncs run on the `sync` queue,
or in a thread when `jobs_runner` is "thread" (tests). Dataset caches on the connection are cleared after each
successful sync, and its datasets' columns follow the new copy like a replaced file (plan 01 3.20).
"""

from __future__ import annotations

import logging
import shutil
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import files, metadata
from app.connections import service as connections
from app.connectors import readers
from app.connectors.common import SyncFailed, next_sync
from app.core import audit, clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.db import new_session, platform_session
from app.models import Connection, ConnectionFile, ConnectionSync
from app.plans import service as plans

log = logging.getLogger(__name__)

LOCK_SECONDS = 3600
KEEP_DAYS = 90
RUNNING = "An update is already running."
UNEXPECTED = "The update stopped unexpectedly. The next update tries again."


def lock_key(connection_id: int) -> str:
    return f"sync:lock:{connection_id}"


def is_running(connection_id: int) -> bool:
    return bool(get_redis().exists(lock_key(connection_id)))


def schedule_interval(row: Connection) -> str:
    """What the beat schedules by: the form's "Keep it up to date"; the Tally program sends on its own."""
    options = row.options or {}
    if row.db_type == "tallyprime" and options.get("reach") != "direct":
        return "manual"
    return str(options.get("sync_interval") or "15m")


def apply_schedule(row: Connection) -> None:
    """After create and edit: mirror the interval to its column and plan the next run from the last one."""
    row.sync_interval = schedule_interval(row)
    base = row.last_synced_at or clock.now()
    row.next_sync_at = next_sync(row.sync_interval, base) if row.last_synced_at else None


def waits_for_program(row: Connection) -> bool:
    return row.db_type == "tallyprime" and (row.options or {}).get("reach") != "direct"


# --- Starting -------------------------------------------------------------------------------------------------------


def start(db: Session, row: Connection, trigger: str, upload: Path | None = None) -> ConnectionSync:
    """Record a running sync and hand it to the `sync` queue. 409 `sync_running` while one runs."""
    if is_running(row.id) or (row.last_sync_status == "running" and _recent_running(db, row.id)):
        raise ApiError(409, "sync_running", RUNNING)
    sync = ConnectionSync(organization_id=row.organization_id, connection_id=row.id, trigger=trigger, status="running")
    db.add(sync)
    row.last_sync_status = "running"
    db.commit()
    dispatch(sync.id, str(upload) if upload else None)
    return sync


def _recent_running(db: Session, connection_id: int) -> bool:
    """A sync row still running and started less than the lock's hour ago (a worker that died leaves one behind)."""
    since = clock.now() - timedelta(seconds=LOCK_SECONDS)
    return (
        db.scalar(
            select(ConnectionSync.id).where(
                ConnectionSync.connection_id == connection_id,
                ConnectionSync.status == "running",
                ConnectionSync.started_at > since,
            )
        )
        is not None
    )


def dispatch(sync_id: int, upload: str | None = None) -> None:
    if get_settings().jobs_runner == "thread":
        threading.Thread(target=run, args=(sync_id, upload), daemon=True).start()
        return
    from app.worker import celery_app

    celery_app.send_task("dataviz.connectors.sync", args=[sync_id, upload], queue="sync")


# --- Running --------------------------------------------------------------------------------------------------------


def _store(db: Session, row: Connection, converted: list[files.Converted], staging: Path) -> None:
    """Swap the new tables in: rows and files at once (the folder rename is the switch)."""
    db.execute(delete(ConnectionFile).where(ConnectionFile.connection_id == row.id))
    for table in converted:
        db.add(
            ConnectionFile(
                organization_id=row.organization_id,
                connection_id=row.id,
                table_name=table.table_name,
                source_sheet=table.source_sheet,
                storage_key=files.storage_key(row.organization_id, row.id, table.table_name),
                row_count=table.row_count,
                size_bytes=table.size_bytes,
                columns=table.columns,
                source_file_name=row.name[:255],
                source_size_bytes=table.size_bytes,
                source_sha256="",
            )
        )
    db.flush()
    files.move_into_place(staging, row.organization_id, row.id)


def _write(tables: list[Any], staging: Path) -> list[files.Converted]:
    out: list[files.Converted] = []
    for table in tables:
        path = staging / f"{table.name}.parquet"
        if table.parquet is not None:  # MongoDB wrote its own file while reading
            shutil.move(table.parquet, path)
        else:
            files._frame_to_parquet(table.frame, path)
        columns, rows = files.describe_parquet(path)
        out.append(files.Converted(table.name, table.source, path, rows, path.stat().st_size, columns))
    return out


def _summary(tables: list[Any], converted: list[files.Converted]) -> list[dict[str, Any]]:
    """The sync's table list: name and rows, plus what a cut-short collection left out (the card shows it)."""
    out: list[dict[str, Any]] = []
    for table, written in zip(tables, converted, strict=True):
        item: dict[str, Any] = {"name": written.table_name, "rows": written.row_count}
        if table.cut_short:
            item["cut_short"] = dict(table.cut_short)
        out.append(item)
    return out


def _remove_work(tables: list[Any]) -> None:
    """The folders readers wrote their own Parquet files in (empty once the files moved into place)."""
    for table in tables:
        if table.parquet is not None:
            shutil.rmtree(Path(table.parquet).parent, ignore_errors=True)


def _after_success(db: Session, row: Connection) -> None:
    """Dataset caches on the connection are cleared, and its datasets follow the new columns (4.11)."""
    from app.datasets import source as dataset_source
    from app.models import Dataset

    metadata.forget(row.organization_id, row.id)
    for dataset_id in db.scalars(select(Dataset.id).where(Dataset.connection_id == row.id)):
        dataset_source.forget(row.organization_id, dataset_id)
    for hook in connections.ON_REPLACED:
        try:
            hook(db, row)
        except Exception:  # the copy is in place either way
            log.exception("after syncing connection %s", row.id)
            db.rollback()


def run(sync_id: int, upload: str | None = None) -> None:
    """The sync itself (the `sync` queue's task). Never raises: the outcome is on the rows."""
    redis = get_redis()
    with platform_session() as lookup:
        found = lookup.get(ConnectionSync, sync_id)
        organization_id = found.organization_id if found else None
    if organization_id is None:
        return
    db = new_session()
    db.info["organization_id"] = organization_id
    staging: Path | None = None
    locked = False
    sync: ConnectionSync | None = None
    tables: list[Any] = []
    try:
        sync = db.get(ConnectionSync, sync_id)
        row = db.get(Connection, sync.connection_id) if sync else None
        if sync is None or row is None:
            return
        locked = bool(redis.set(lock_key(row.id), str(sync_id), nx=True, ex=LOCK_SECONDS))
        if not locked:
            _finish_failed(db, sync, None, RUNNING)
            return
        try:
            cfg = connections.config_from_row(db, row)
            tables = readers.read(db, cfg, Path(upload) if upload else None)
            if not tables:
                raise SyncFailed("The source has nothing to copy.")
            staging = files.new_staging()
            converted = _write(tables, staging)
            _store(db, row, converted, staging)
            staging = None
            now = clock.now()
            sync.status, sync.finished_at = "success", now
            sync.tables = _summary(tables, converted)
            sync.rows_total = sum(c.row_count for c in converted)
            row.table_count, row.row_count = len(converted), sync.rows_total
            row.last_synced_at, row.last_sync_status, row.last_sync_error = now, "success", None
            row.sync_interval = schedule_interval(row)
            row.next_sync_at = next_sync(row.sync_interval, now)
            row.config_version += 1  # pooled DuckDB views and cached schemas see the new files
            db.commit()
            _after_success(db, row)
        except SyncFailed as failed:
            db.rollback()
            _finish_failed(db, sync, row, failed.message)
        except Exception:
            log.exception("sync %s of connection %s", sync_id, row.id)
            db.rollback()
            _finish_failed(db, sync, row, UNEXPECTED)
    finally:
        if locked and sync is not None:
            redis.delete(lock_key(sync.connection_id))
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        _remove_work(tables)
        if upload:
            Path(upload).unlink(missing_ok=True)
        db.close()


def _finish_failed(db: Session, sync: ConnectionSync, row: Connection | None, message: str) -> None:
    """The last good copy stays; the error shows on the card ("Update failed: ...") and in the audit log."""
    now = clock.now()
    sync = db.merge(sync)
    sync.status, sync.finished_at, sync.error = "failed", now, message
    if row is not None:
        row = db.merge(row)
        row.last_sync_status, row.last_sync_error = "failed", message
        row.sync_interval = schedule_interval(row)
        row.next_sync_at = next_sync(row.sync_interval, now)
        audit.write(
            db,
            organization_id=row.organization_id,
            action="sync_failed",
            entity_type="connection",
            entity_id=row.id,
            after={"error": message, "trigger": sync.trigger},
        )
    db.commit()


# --- The beat -------------------------------------------------------------------------------------------------------


def due() -> int:
    """Every minute: start the syncs whose time has come, across workspaces; locked workspaces are skipped (4.11)."""
    now = clock.now()
    started = 0
    with platform_session() as db:
        rows = list(
            db.scalars(
                select(Connection).where(
                    Connection.sync_interval.is_not(None),
                    Connection.sync_interval != "manual",
                    Connection.next_sync_at <= now,
                    or_(Connection.last_sync_status.is_(None), Connection.last_sync_status != "running"),
                )
            )
        )
        for row in rows:
            if plans.jobs_paused(db, row.organization_id):
                continue
            try:
                start(db, row, "schedule")
                started += 1
            except ApiError:
                db.rollback()
        cutoff = now - timedelta(days=KEEP_DAYS)
        db.execute(delete(ConnectionSync).where(ConnectionSync.started_at < cutoff))
        db.commit()
    return started


def history(db: Session, connection_id: int, limit: int) -> list[ConnectionSync]:
    return list(
        db.scalars(
            select(ConnectionSync)
            .where(ConnectionSync.connection_id == connection_id)
            .order_by(ConnectionSync.started_at.desc(), ConnectionSync.id.desc())
            .limit(limit)
        )
    )
