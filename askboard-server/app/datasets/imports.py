"""Imports, schedules and column profiling (plan 03 sections 4.5 and 4.10).

An import reads the dataset's source in batches of 50,000 rows and writes each batch as one Parquet part
(zstd) into a staging folder. Strategies:

- full: the new parts are the snapshot;
- incremental (an incremental key): only rows with `key > high-water mark` are read and added to a copy
  of the last snapshot's parts (hard links, so nothing is copied twice);
- merge (an incremental key and key columns): the last snapshot's rows without a key match in the new rows,
  plus the new rows, written again by DuckDB.

A partition column rewrites the snapshot as `<column>=<value>/part-N.parquet` folders (dates by day). The
version folder `{storage}/org_{org}/datasets/{id}/imports/{import_id}/` is moved into place, and only then
does the dataset point at it, in one transaction; a failure leaves the previous snapshot in use. The three
newest versions are kept.

One import at a time per dataset: a Redis lock (`dsimport:{id}`) taken when the import is queued.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import zoneinfo
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import duck, files
from app.core import clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.datasets import columns as cols
from app.datasets import source, sync
from app.db import new_session, platform_session
from app.models import Dataset, DatasetColumn, DatasetImport, WorkspaceSetting
from app.plans import service as plans
from app.sqllab import checker, runner
from app.sqllab.values import json_value

log = logging.getLogger(__name__)

BATCH_ROWS = 50_000
MAX_ROWS = 10_000_000
MAX_BYTES = 2 * 1024**3
TIME_LIMIT_S = 3600
KEEP_VERSIONS = 3  # the default of the workspace setting below
RETENTION_KEY = "import_version_retention"
LOCK_SECONDS = TIME_LIMIT_S + 300
PROFILE_ROWS = 10_000

RUNNING = "An import of this dataset is already running."
NOT_IMPORTED = "Only imported datasets can be refreshed."
PYTHON_NO_REFRESH = "A Python editor dataset is a snapshot of one run; run its script again to refresh it."
IMPORTED_FEATURE = "service.imported_datasets"  # the plan feature imports need (phase 12, 4.5)
TOO_LARGE = "This import is larger than your plan allows ({limit})."
DRIFT = "The source's columns changed in a way that would break charts. Open the dataset and sync its columns."
UNEXPECTED = "Something went wrong importing this dataset. Try again."
TIMED_OUT = "The import took longer than an hour and was stopped."
ACTIVE = ("queued", "running")


def lock_key(dataset_id: int) -> str:
    return f"dsimport:{dataset_id}"


# --- Starting -----------------------------------------------------------------------------------------------------


def _expire_stuck(db: Session, dataset_id: int) -> None:
    """An import a dead worker left queued or running is marked failed after the time limit."""
    cutoff = clock.now() - timedelta(seconds=LOCK_SECONDS)
    db.execute(
        update(DatasetImport)
        .where(DatasetImport.dataset_id == dataset_id, DatasetImport.status.in_(ACTIVE),
               DatasetImport.created_at < cutoff)
        .values(status="failed", error=UNEXPECTED, finished_at=clock.now())
    )  # fmt: skip


def start(db: Session, dataset: Dataset, *, trigger: str, user_id: int | None, strategy: str = "auto") -> DatasetImport:
    """Queue an import (409 `import_running` when one is queued or running). A locked workspace (403
    `workspace_locked`) or a plan without imported datasets (403 `plan_feature`, phase 12) starts none: the dataset
    keeps its last copy, and scheduled imports carry on once the plan allows them."""
    if dataset.source_type == "python":
        raise ApiError(400, "not_imported", PYTHON_NO_REFRESH)
    if dataset.query_mode != "import":
        raise ApiError(400, "not_imported", NOT_IMPORTED)
    if plans.is_locked(db, dataset.organization_id):
        raise plans.locked_error(db, dataset.organization_id)
    plans.check_feature(db, dataset.organization_id, IMPORTED_FEATURE)
    _expire_stuck(db, dataset.id)
    running = db.scalar(
        select(DatasetImport.id).where(DatasetImport.dataset_id == dataset.id, DatasetImport.status.in_(ACTIVE))
    )
    redis = get_redis()
    if running is not None or not redis.set(lock_key(dataset.id), "pending", nx=True, ex=LOCK_SECONDS):
        raise ApiError(409, "import_running", RUNNING)
    try:
        row = DatasetImport(
            organization_id=dataset.organization_id,
            dataset_id=dataset.id,
            trigger=trigger,
            strategy="full" if strategy == "full" else "auto",
            status="queued",
            created_by=user_id,
        )
        db.add(row)
        dataset.import_status = "queued"
        dataset.import_error = None
        db.commit()
    except Exception:
        redis.delete(lock_key(dataset.id))
        raise
    redis.set(lock_key(dataset.id), str(row.id), ex=LOCK_SECONDS)
    _dispatch(db, row)
    return row


def _dispatch(db: Session, row: DatasetImport) -> None:
    if get_settings().jobs_runner == "thread":
        threading.Thread(target=run_import, args=(row.id,), daemon=True, name=f"import-{row.id}").start()
        return
    from app.worker import celery_app

    result = celery_app.send_task("dataviz.datasets.run_import", args=[row.id], queue="imports")
    row.celery_task_id = result.id
    db.commit()


# --- Running ------------------------------------------------------------------------------------------------------


def run_import(import_id: int) -> None:
    with platform_session() as platform:
        found = platform.get(DatasetImport, import_id)
        if found is None or found.status != "queued":
            return
        organization_id, dataset_id = found.organization_id, found.dataset_id
    db = new_session()
    db.info["organization_id"] = organization_id
    staging = source.import_dir(organization_id, dataset_id) / f".staging-{import_id}"
    try:
        _run(db, import_id, staging)
    except Exception:
        log.exception("dataset import %s failed unexpectedly", import_id)
        db.rollback()
        _fail(db, import_id, UNEXPECTED)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        redis = get_redis()
        if redis.get(lock_key(dataset_id)) in (str(import_id), str(import_id).encode()):
            redis.delete(lock_key(dataset_id))
        db.close()


def _fail(db: Session, import_id: int, message: str, drift: list[Any] | None = None) -> None:
    row = db.get(DatasetImport, import_id)
    if row is None:
        return
    row.status, row.error, row.finished_at = "failed", message, clock.now()
    row.schema_drift = drift or []
    dataset = db.get(Dataset, row.dataset_id)
    if dataset is not None:
        dataset.import_status, dataset.import_error = "failed", message
        dataset.import_schema_drift = drift or []
    db.commit()


class PartWriter:
    """Writes each batch of rows as one Parquet part, and stops past the row and size limits."""

    def __init__(self, folder: Path, max_rows: int, max_bytes: int) -> None:
        self.folder = folder
        self.max_rows = max_rows
        self.max_bytes = max_bytes
        self.paths: list[Path] = []
        self.rows = 0
        self.bytes = 0
        folder.mkdir(parents=True, exist_ok=True)

    def write(self, names: list[str], types: list[Any], rows: list[Sequence[Any]]) -> None:
        if not rows and self.paths:
            return
        table = arrow_table(names, types, rows)
        path = self.folder / f"part-{len(self.paths) + 1:04d}.parquet"
        pq.write_table(table, path, compression="zstd")
        self.paths.append(path)
        self.rows += len(rows)
        self.bytes += path.stat().st_size
        if self.rows > self.max_rows:
            raise runner.Abort(TOO_LARGE.format(limit=f"{self.max_rows:,} rows"))
        if self.bytes > self.max_bytes:
            raise runner.Abort(TOO_LARGE.format(limit=f"{self.max_bytes // 1024**3} GB"))


ARROW_TYPES = {
    "int64": pa.int64(),
    "float64": pa.float64(),
    "bool": pa.bool_(),
    "datetime64[ns]": pa.timestamp("us"),
    "datetime64[ns, UTC]": pa.timestamp("us", tz="UTC"),
}


def arrow_table(names: list[str], types: list[Any], rows: Sequence[Sequence[Any]]) -> pa.Table:
    """One batch as an Arrow table; a column Arrow can't type (mixed values) is stored as text."""
    keys = cols.unique_names(list(names))
    arrays = []
    for index, _name in enumerate(keys):
        values = [row[index] for row in rows]
        fallback = ARROW_TYPES.get(cols.dtype_from_type_code(types[index] if index < len(types) else None), pa.string())
        if not any(v is not None for v in values):
            arrays.append(pa.array(values, type=fallback))
            continue
        try:
            arrays.append(pa.array(values))
        except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError):
            arrays.append(pa.array([None if v is None else str(json_value(v)) for v in values], type=pa.string()))
    return pa.Table.from_arrays(arrays, names=keys)


def _literal(value: Any) -> str:
    """A high-water mark as SQL: numbers bare, anything else a quoted string."""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def _mark_value(value: Any) -> Any:
    """The high-water mark stored as JSON: numbers as numbers, date-times as `YYYY-MM-DD HH:MM:SS`."""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    return json_value(value)


def _read_mark(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw).get("value")
    except (ValueError, AttributeError):
        return None


def _list(paths: Sequence[Path]) -> str:
    return "[" + ", ".join(duck.quote_literal(str(p)) for p in paths) + "]"


def _read(paths: Sequence[Path]) -> str:
    return f"read_parquet({_list(paths)}, union_by_name = true, hive_partitioning = false)"


def _merge(old: list[Path], new: list[Path], keys: list[str], target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    match = " AND ".join(f"n.{duck.quote_ident(k)} IS NOT DISTINCT FROM o.{duck.quote_ident(k)}" for k in keys)
    sql = (
        f"COPY (SELECT o.* FROM {_read(old)} AS o WHERE NOT EXISTS (SELECT 1 FROM {_read(new)} AS n WHERE {match}) "  # noqa: S608 - names go through quote_ident, paths through quote_literal
        f"UNION ALL BY NAME SELECT * FROM {_read(new)}) TO {duck.quote_literal(str(target))} "
        "(FORMAT parquet, COMPRESSION zstd)"
    )
    con = duckdb.connect(":memory:")
    try:
        con.execute(sql)
    finally:
        con.close()


def _partition(inputs: list[Path], column: str, target: Path) -> None:
    """Rewrite the snapshot as `<column>=<value>/part-N.parquet` folders; dates and timestamps by day."""
    con = duckdb.connect(":memory:")
    try:
        described = con.execute(f"DESCRIBE SELECT * FROM {_read(inputs)}").fetchall()  # noqa: S608 - paths go through quote_literal
        found = next((row for row in described if str(row[0]) == column), None)
        if found is None:
            raise runner.QueryFailed(f"The partition column {column} isn't in the source.")
        quoted = duck.quote_ident(column)
        kind = str(found[1]).upper()
        part = f"CAST({quoted} AS DATE)" if ("TIMESTAMP" in kind or kind == "DATE") else quoted
        con.execute(
            f"COPY (SELECT *, {part} AS __part FROM {_read(inputs)}) TO {duck.quote_literal(str(target))} "  # noqa: S608 - names go through quote_ident, paths through quote_literal
            "(FORMAT parquet, COMPRESSION zstd, PARTITION_BY (__part), FILENAME_PATTERN 'part-{i}')"
        )
    finally:
        con.close()
    for folder in list(target.iterdir()):
        if folder.is_dir() and folder.name.startswith("__part="):
            folder.rename(target / f"{column}={folder.name[len('__part=') :]}")


def _place(paths: list[Path], target: Path, link: bool) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for index, path in enumerate(paths, start=1):
        destination = target / f"part-{index:04d}.parquet"
        if link:
            try:
                os.link(path, destination)
                continue
            except OSError:
                shutil.copy2(path, destination)
                continue
        shutil.move(str(path), destination)


def _describe(paths: list[Path], key: str | None) -> tuple[int, list[dict[str, str]], Any]:
    con = duckdb.connect(":memory:")
    try:
        count = con.execute(f"SELECT count(*) FROM {_read(paths)}").fetchone()  # noqa: S608 - paths go through quote_literal
        schema = [
            {"name": str(r[0]), "type": str(r[1])}
            for r in con.execute(f"DESCRIBE SELECT * FROM {_read(paths)}").fetchall()  # noqa: S608
        ]
        mark = None
        if key and any(c["name"] == key for c in schema):
            found = con.execute(f"SELECT max({duck.quote_ident(key)}) FROM {_read(paths)}").fetchone()  # noqa: S608
            mark = found[0] if found else None
        return int(count[0]) if count else 0, schema, mark
    finally:
        con.close()


def _run(db: Session, import_id: int, staging: Path) -> None:
    row = db.get(DatasetImport, import_id)
    if row is None or row.status != "queued":
        return
    dataset = db.get(Dataset, row.dataset_id)
    if dataset is None:
        return
    row.status, row.started_at = "running", clock.now()
    dataset.import_status = "running"
    db.commit()

    cfg = source.connection_config(db, dataset)
    if cfg is None:
        _fail(db, import_id, source.NO_CONNECTION)
        return
    dialect = checker.dialect_of(cfg)
    previous = db.get(DatasetImport, dataset.current_import_id) if dataset.current_import_id else None
    old_parts = source.snapshot_files(previous) if previous is not None else []
    if old_parts and not all(p.exists() for p in old_parts):
        old_parts = []
    key = dataset.import_incremental_key
    mark = _read_mark(previous.high_water_mark) if previous is not None else None
    strategy = "full"
    if row.strategy != "full" and key and old_parts and mark is not None:
        strategy = "merge" if dataset.import_key_columns else "incremental"
    row.strategy = strategy
    db.commit()

    base = f"{source.base_item(dataset, dialect)}{source.alias(source.ALIAS, dialect)}"
    where = f"{source.quote(key, dialect)} > {_literal(mark)}" if strategy != "full" and key else None
    sql = source.limited("*", base, None, dialect, where)
    writer = PartWriter(staging / "new", MAX_ROWS, MAX_BYTES)
    try:
        runner.stream(cfg, sql, dataset.schema_name, timeout_s=TIME_LIMIT_S, batch_size=BATCH_ROWS,
                      on_batch=writer.write)  # fmt: skip
    except runner.Abort as stop:
        _fail(db, import_id, str(stop))
        return
    except runner.Stopped:
        _fail(db, import_id, TIMED_OUT)
        return
    except runner.QueryFailed as failure:
        _fail(db, import_id, failure.message)
        return

    # Assemble the version: the new parts alone, or with the old snapshot (incremental), or merged.
    assembled = staging / "assembled"
    if strategy == "full" or not old_parts:
        inputs = writer.paths
    elif writer.rows == 0:
        inputs = old_parts
    elif strategy == "incremental":
        inputs = old_parts + writer.paths
    else:
        merged = staging / "merged" / "part-0001.parquet"
        _merge(old_parts, writer.paths, list(dataset.import_key_columns or []), merged)
        inputs = [merged]

    total, schema, new_mark = _describe(inputs, key)
    if total > MAX_ROWS:
        _fail(db, import_id, TOO_LARGE.format(limit=f"{MAX_ROWS:,} rows"))
        return

    if dataset.import_partition_column:
        try:
            _partition(inputs, dataset.import_partition_column, assembled)
        except runner.QueryFailed as failure:
            _fail(db, import_id, failure.message)
            return
    else:
        old_set = set(old_parts)
        _place([p for p in inputs if p in old_set], assembled / "_old", link=True)
        _place([p for p in inputs if p not in old_set], assembled / "_new", link=False)
        _flatten(assembled)

    # Schema drift (4.10): non-breaking changes are synced, breaking ones fail the import.
    fresh = [cols.from_type_name(c["name"], c["type"]) for c in schema]  # a DATE column added here is temporal
    if dataset.source_type == "sql":
        for column in fresh:
            column.source_data_type = column.data_type
    stored = [(c.column_name, c.data_type) for c in sync.stored_source_columns(db, dataset.id)]
    changes = cols.compare(stored, fresh)
    # A snapshot's types come from Parquet: a date the source sample read as text (or the other way round)
    # is the same column, so it is neither reported nor retyped.
    tolerated = {t["column_name"] for t in changes.type_changed if _date_or_text(t)}
    changes.type_changed = [t for t in changes.type_changed if t["column_name"] not in tolerated]
    changes.retyped = [c for c in changes.retyped if c.name not in tolerated]
    if changes.any:
        found = sync.report(db, dataset, changes, dry_run=True)
        if found["breaking"]:
            _fail(db, import_id, DRIFT, [found])
            return
        sync.apply(db, dataset, changes, fresh, None)

    final = source.import_dir(dataset.organization_id, dataset.id) / str(row.id)
    shutil.rmtree(final, ignore_errors=True)
    final.parent.mkdir(parents=True, exist_ok=True)
    os.replace(assembled, final)
    parts = sorted(p for p in final.rglob("*.parquet"))
    size = sum(p.stat().st_size for p in parts)

    now = clock.now()
    row.status, row.finished_at = "succeeded", now
    row.storage_path = final.relative_to(files.storage_root()).as_posix()
    row.parts = [{"path": p.relative_to(final).as_posix(), "bytes": p.stat().st_size} for p in parts]
    row.row_count, row.rows_added, row.byte_size = total, writer.rows, size
    row.schema = schema
    row.high_water_mark = json.dumps({"value": _mark_value(new_mark)}) if new_mark is not None else None
    dataset.current_import_id = row.id
    dataset.import_status, dataset.import_error, dataset.import_schema_drift = "succeeded", None, []
    dataset.imported_at = dataset.last_refreshed_at = now
    dataset.imported_row_count, dataset.imported_bytes = total, size
    db.commit()
    prune(db, dataset)
    queue_profile(dataset.organization_id, dataset.id)


def _date_or_text(change: dict[str, Any]) -> bool:
    """A change between a date-time and text kind only: how Parquet stores a date, not a real change."""
    return {cols.kind_of(change["old_type"]), cols.kind_of(change["new_type"])} == {"date", "text"}


def _flatten(assembled: Path) -> None:
    """Move `_old` and `_new` parts into one folder, numbered in order."""
    index = 0
    for sub in ("_old", "_new"):
        folder = assembled / sub
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.parquet")):
            index += 1
            path.rename(assembled / f"part-{index:04d}.parquet")
        folder.rmdir()


def prune(db: Session, dataset: Dataset) -> int:
    """Delete the files of finished imports beyond the workspace's Import Version Retention (3 unless changed;
    phase 07 guardrails). The current one always stays."""
    stored = db.scalar(
        select(WorkspaceSetting.value)
        .where(WorkspaceSetting.organization_id == dataset.organization_id, WorkspaceSetting.key == RETENTION_KEY)
        .execution_options(skip_org_scope=True)
    )
    keep = int(stored) if stored and stored.isdigit() and 1 <= int(stored) <= 50 else KEEP_VERSIONS
    done = list(
        db.scalars(
            select(DatasetImport)
            .where(DatasetImport.dataset_id == dataset.id, DatasetImport.status == "succeeded",
                   DatasetImport.storage_path.is_not(None))
            .order_by(DatasetImport.id.desc())
        )
    )  # fmt: skip
    removed = 0
    for old in done[keep:]:
        if old.id == dataset.current_import_id:
            continue
        shutil.rmtree(files.storage_root() / str(old.storage_path), ignore_errors=True)
        old.storage_path, old.parts = None, []
        removed += 1
    db.commit()
    return removed


def delete_files(organization_id: int, dataset_id: int) -> None:
    shutil.rmtree(source.import_dir(organization_id, dataset_id).parent, ignore_errors=True)


# --- Schedules (4.10) ---------------------------------------------------------------------------------------------


def _clock_time(value: Any, default: tuple[int, int] = (2, 0)) -> tuple[int, int]:
    try:
        hour, minute = str(value).split(":")[:2]
        return max(0, min(23, int(hour))), max(0, min(59, int(minute)))
    except (ValueError, AttributeError):
        return default


def next_run(refresh_schedule: str, schedule: dict[str, Any] | None, after: datetime) -> datetime | None:
    """When a scheduled dataset imports next: hourly at :00, daily at `time` (02:00), weekly on `every` (1 = Monday)."""
    spec = schedule or {}
    try:
        zone = zoneinfo.ZoneInfo(str(spec.get("timezone") or "UTC"))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        zone = zoneinfo.ZoneInfo("UTC")
    local = after.astimezone(zone)
    if refresh_schedule == "hourly":
        candidate = local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    elif refresh_schedule == "daily":
        hour, minute = _clock_time(spec.get("time"))
        candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local:
            candidate += timedelta(days=1)
    elif refresh_schedule == "weekly":
        hour, minute = _clock_time(spec.get("time"))
        try:
            day = max(1, min(7, int(spec.get("every") or 1)))
        except (TypeError, ValueError):
            day = 1
        candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        candidate += timedelta(days=(day - 1 - local.weekday()) % 7)
        if candidate <= local:
            candidate += timedelta(days=7)
    else:
        return None
    return candidate.astimezone(zoneinfo.ZoneInfo("UTC"))


def schedule_tick() -> int:
    """Beat, every minute: start every scheduled import that is due and set its next time. Returns imports started."""
    started = 0
    now = clock.now()
    with platform_session() as db:
        due = list(
            db.scalars(
                select(Dataset)
                .where(Dataset.query_mode == "import", Dataset.refresh_schedule.in_(("hourly", "daily", "weekly")),
                       Dataset.next_refresh_at.is_not(None), Dataset.next_refresh_at <= now)
                .execution_options(skip_org_scope=True)
            )
        )  # fmt: skip
        for dataset in due:
            dataset.next_refresh_at = next_run(dataset.refresh_schedule, dataset.schedule, now)
            db.commit()
            try:
                start(db, dataset, trigger="schedule", user_id=None)
                started += 1
            except ApiError:
                continue  # already running, or no longer an import: the next tick tries again
    return started


# --- Profiling (4.5) ----------------------------------------------------------------------------------------------


def queue_profile(organization_id: int, dataset_id: int) -> None:
    if not get_settings().datasets_profile:
        return
    if get_settings().jobs_runner == "thread":
        threading.Thread(target=profile, args=(organization_id, dataset_id), daemon=True).start()
        return
    from app.worker import celery_app

    celery_app.send_task("dataviz.datasets.profile", args=[organization_id, dataset_id], queue="profile")


def _stats(values: list[Any], data_type: str) -> dict[str, Any] | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    kind = cols.kind_of(data_type)
    if kind == "number":
        numbers = [float(v) for v in present if isinstance(v, (int, float)) or hasattr(v, "as_integer_ratio")]
        if not numbers:
            return None
        return {"min": json_value(min(present)), "max": json_value(max(present)), "mean": sum(numbers) / len(numbers)}
    if kind == "date":
        try:
            return {"min": json_value(min(present)), "max": json_value(max(present))}
        except TypeError:
            return None
    counts: dict[str, int] = {}
    for value in present:
        key = str(json_value(value))
        counts[key] = counts.get(key, 0) + 1
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    return {"top": [[value, count] for value, count in top]}


def profile(organization_id: int, dataset_id: int) -> None:
    """Fill distinct and null counts, 5 sample values (none for PII columns) and stats from 10,000 rows."""
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            return
        reader = source.reader(db, dataset)
        fetched = reader.run(reader.sql_for("*", PROFILE_ROWS), max_rows=PROFILE_ROWS, timeout_s=120)
        by_name = {
            c.column_name: c for c in db.scalars(select(DatasetColumn).where(DatasetColumn.dataset_id == dataset_id))
        }
        total = len(fetched.rows)
        for index, name in enumerate(cols.unique_names(fetched.names)):
            column = by_name.get(name)
            if column is None:
                continue
            values = [row[index] for row in fetched.rows]
            seen: dict[str, Any] = {}
            for value in values:
                if value is not None:
                    seen.setdefault(json.dumps(json_value(value), default=str), json_value(value))
            column.distinct_count = len(seen)
            column.null_count = sum(1 for v in values if v is None)
            column.sample_values = None if column.is_pii else list(seen.values())[:5]
            column.stats_json = _stats(values, column.data_type)
            column.is_categorical = 0 < len(seen) <= 50 and len(seen) < max(total, 1) / 2
        db.commit()
    except (ApiError, runner.Stopped, runner.QueryFailed):
        db.rollback()  # the source is unreachable or the snapshot is missing: the page still works
    except Exception:
        log.exception("profiling dataset %s failed", dataset_id)
        db.rollback()
    finally:
        db.close()
