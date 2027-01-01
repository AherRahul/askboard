"""One Python Lab run, from the queue to its stored outputs (plan 11 section 4.4, steps 1 to 9; section 4.5).

`run_job(job_id)` is what the `python` queue's task (compose's `pyrunner`) or, with `PYLAB_RUNNER=inline`, a thread
of the API process calls:

1. Wait for a slot in the workspace's Redis semaphore `pylab:running:{org}` (`max_concurrent_jobs` runs at once;
   the job stays `queued` meanwhile), then mark the job `running`.
2. Make the work folder `{PYLAB_WORK}/{job_id}/in` and `/out` (out/ owned by the sandbox user).
3. Load every input OUTSIDE the sandbox: SQL through SQL Lab's own path (the connection, the row and column rule
   check, the SQL checker, a read-only session with the workspace's statement timeout, the row limit as the page
   window), or a stored Parquet file (a workflow's Python step). Each becomes `in/{alias}.parquet` and the line
   "[system] Loaded table '{alias}' ({n} rows)".
4. Write `in/spec.json` (code, aliases, parameters, the limits).
5. Run the container (app/pylab/sandbox.py) under the watchdog; log lines are read from `out/log.jsonl` as they come.
6. Collect: the manifest and every file it names are checked again (kind, name, path, type, size: the script could
   have written any of them), outputs are copied to artifact storage with their row count, schema, preview and
   personal-data flag, and the job gets its status, duration, error and usage.
7. Remove the work folder and give the slot back.

Errors use the texts of the 4.4 table ("TimeoutError: The run took longer than 10 s and was stopped.", ...).
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import shutil
import stat
import threading
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import files as connection_files
from app.connections import service as connections
from app.core import clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.db import new_session, platform_session
from app.models import Connection, User
from app.models.python_lab import ARTIFACT_KINDS, LOG_STREAMS, PythonLabArtifact, PythonLabJob, PythonLabJobLog
from app.pylab import artifacts as artifact_files
from app.pylab import constants as c
from app.pylab import sandbox, storage
from app.sqllab import checker, guardrails
from app.sqllab import jobs as sql_jobs
from app.sqllab import runner as sql_runner
from app.sqllab.values import unique_names

log = logging.getLogger(__name__)

DONE = frozenset({"succeeded", "failed", "cancelled"})
MB = 1024 * 1024

# --- Texts (plan 11 section 4.4, "Error texts") -----------------------------------------------------------------------

TIMEOUT = "The run took longer than {seconds} s and was stopped."
MEMORY = "The run used more than {mb} MB of memory and was stopped."
OUTPUT_BYTES = "Outputs went over {mb} MB."
OUTPUT_COUNT = "A run can make at most {count} outputs."
SANDBOX = "The sandbox couldn't start. Try again."
NO_RESULTS = "The run ended without reporting its results."
BAD_OUTPUT = 'The output "{name}" couldn\'t be read.'
STOPPED = "Stopped by {name}."
GONE = "This source was deleted."
READS_ONLY = "The Python editor only stages queries that read data."
SECURITY = (
    "An access rule covers you on {connection}, so the Python editor can't read it. Use its datasets, "
    "charts and boards instead."
)
NO_FILE = "This table's file is missing."

# --- Timing -----------------------------------------------------------------------------------------------------------

SLOT_POLL_SECONDS = 0.5
# A job waiting longer than this for a slot gives up (the GET backstop closes queued jobs at the same age).
QUEUE_WAIT_SECONDS = 30 * 60
# A held slot lapses this long after its last refresh, so a worker that died frees it on its own.
SLOT_HOLD_SECONDS = 120
LOG_TICK_SECONDS = 1.0
# The GET backstop: a running job this far past its time limit has lost its worker.
STUCK_AFTER_SECONDS = 15 * 60

# --- Log lines read back from the sandbox -----------------------------------------------------------------------------

MAX_LINE_CHARS = 10_000
# The harness writes its own "[system]" lines and the traceback past the byte cap; this much is allowed for them.
LOG_SLACK_BYTES = 64 * 1024
READ_CHUNK = 256 * 1024
MAX_MANIFEST_BYTES = 1 * MB
MAX_ERROR_BYTES = 64 * 1024
OUTPUT_FILE = re.compile(r"^artifacts/(\d{1,3})\.(parquet|png|json|txt)$")


def slot_key(organization_id: int) -> str:
    return f"pylab:running:{organization_id}"


def cancel_key(job_id: str) -> str:
    return f"pylab:cancel:{job_id}"


def person_name(db: Session, user_id: int | None) -> str:
    user = db.get(User, user_id) if user_id else None
    if user is None:
        return "an admin"
    return f"{user.first_name} {user.last_name}".strip() or user.email


# --- The workspace's slots (Redis) ------------------------------------------------------------------------------------

_ACQUIRE = """
local key, member = KEYS[1], ARGV[1]
local size, now, hold = tonumber(ARGV[2]), tonumber(ARGV[3]), tonumber(ARGV[4])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
if redis.call('ZSCORE', key, member) or redis.call('ZCARD', key) < size then
  redis.call('ZADD', key, now + hold, member)
  redis.call('EXPIRE', key, 86400)
  return 1
end
return 0
"""


class Slot:
    """One of the workspace's `max_concurrent_jobs` places (a sorted set of job ids scored by when they lapse)."""

    def __init__(self, organization_id: int, job_id: str, size: int) -> None:
        self.key = slot_key(organization_id)
        self.job_id = job_id
        self.size = size
        self.held = False

    def acquire(self, hold: int = SLOT_HOLD_SECONDS) -> bool:
        got = get_redis().eval(_ACQUIRE, 1, self.key, self.job_id, self.size, time.time(), hold)
        self.held = bool(got)
        return self.held

    def hold(self, seconds: int = SLOT_HOLD_SECONDS) -> None:
        """Push the lapse time on (input loading and the watchdog call this as they go)."""
        if self.held:
            get_redis().zadd(self.key, {self.job_id: time.time() + seconds}, xx=True)

    def release(self) -> None:
        if self.held:
            get_redis().zrem(self.key, self.job_id)
            self.held = False


def running_slots(organization_id: int) -> int:
    redis = get_redis()
    redis.zremrangebyscore(slot_key(organization_id), "-inf", time.time())
    return int(redis.zcard(slot_key(organization_id)))


# --- Log rows ---------------------------------------------------------------------------------------------------------


class Logs:
    """Writes `python_lab_job_logs` rows (seq 1, 2, ...) for one job."""

    def __init__(self, db: Session, job: PythonLabJob) -> None:
        self.db = db
        self.job = job
        self.seq = int(
            db.scalar(select(func.coalesce(func.max(PythonLabJobLog.seq), 0)).where(PythonLabJobLog.job_id == job.id))
            or 0
        )

    def add(self, stream: str, text: str, ts: datetime | None = None) -> None:
        self.seq += 1
        self.db.add(
            PythonLabJobLog(
                organization_id=self.job.organization_id,
                job_id=self.job.id,
                seq=self.seq,
                ts=ts or clock.now(),
                stream=stream,
                text=text,
            )
        )

    def system(self, text: str) -> None:
        self.add("stdout", f"[system] {text}")


class LogTail:
    """Reads `out/log.jsonl` as the harness writes it. The file is the script's to write too, so every record is
    checked, lines are cut at MAX_LINE_CHARS, and the byte cap is applied again (with room for the harness's own
    system and traceback lines)."""

    def __init__(self, path: Path, cap: int) -> None:
        self.path = path
        self.cap = cap
        self.offset = 0
        self.pending = b""
        self.used = 0
        self.truncated = False
        self.full = False

    def read(self) -> list[tuple[datetime, str, str]]:
        if self.full:
            return []
        try:
            with self.path.open("rb") as handle:
                handle.seek(self.offset)
                chunk = handle.read(READ_CHUNK)
        except OSError:
            return []
        self.offset += len(chunk)
        data = self.pending + chunk
        *complete, self.pending = data.split(b"\n")
        if len(self.pending) > READ_CHUNK:
            self.pending = b""  # no line is this long: not the harness's writing
        lines: list[tuple[datetime, str, str]] = []
        for raw in complete:
            record = _record(raw)
            if record is None:
                continue
            if record.get("truncated") is True:
                self.truncated = True
                continue
            stream, text = record.get("stream"), record.get("text")
            if stream not in LOG_STREAMS or not isinstance(text, str):
                continue
            text = text[:MAX_LINE_CHARS]
            size = len(text.encode("utf-8", "replace")) + 1
            if self.used + size > self.cap + LOG_SLACK_BYTES:
                self.truncated = True
                self.full = True
                break
            self.used += size
            lines.append((_timestamp(record.get("ts")), stream, text))
        return lines

    def drain(self) -> list[tuple[datetime, str, str]]:
        """Everything left (the run has ended)."""
        out: list[tuple[datetime, str, str]] = []
        while not self.full:
            before = self.offset
            out += self.read()
            if self.offset == before:
                break
        return out


def _record(raw: bytes) -> dict[str, Any] | None:
    try:
        record = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    return record if isinstance(record, dict) else None


def _timestamp(value: Any) -> datetime:
    now = clock.now()
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return now
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        if abs((moment - now).total_seconds()) < 3600:
            return moment
    return now


# --- Outcomes ---------------------------------------------------------------------------------------------------------


@dataclass
class Failure(Exception):
    """How a run failed: `type` and `message` as the job's `error`, `text` as its `error_message`."""

    type: str
    message: str
    line: int | None = None
    text: str = ""

    def __post_init__(self) -> None:
        super().__init__(self.message)
        if not self.text:
            self.text = f"{self.type}: {self.message}" if self.message else self.type


def script_failure(kind: str, message: str, line: int | None) -> Failure:
    """'{Type}: {message} (line {n})', the job's error_message."""
    text = f"{kind}: {message}" if message else kind
    if line is not None:
        text += f" (line {line})"
    return Failure(kind, message, line, text)


@dataclass
class Collected:
    status: str = "succeeded"
    failure: Failure | None = None
    duration_ms: int | None = None
    usage: dict[str, Any] | None = None
    artifacts: list[PythonLabArtifact] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)


# --- Running ----------------------------------------------------------------------------------------------------------


def run_job(job_id: str) -> None:
    """The task: run one queued job to its end. Never raises."""
    with platform_session() as platform:
        found = platform.get(PythonLabJob, job_id)
        if found is None or found.status != "queued":
            return
        organization_id = found.organization_id
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        _run(db, job_id)
    except Exception:
        log.exception("python lab job %s failed unexpectedly", job_id)
        db.rollback()
        job = db.get(PythonLabJob, job_id)
        if job is not None and job.status not in DONE:
            finish(db, job, failure=Failure("SandboxError", SANDBOX))
    finally:
        db.close()


def _cancel_requested(job_id: str) -> bool:
    return bool(get_redis().exists(cancel_key(job_id)))


def _wait_for_slot(db: Session, job: PythonLabJob, slot: Slot) -> bool:
    """True once the job holds a slot; False when it was stopped or closed while waiting."""
    waited_since = time.monotonic()
    while not slot.acquire():
        db.refresh(job)
        if job.status != "queued":
            return False
        if job.cancel_requested or _cancel_requested(job.id):
            finish(db, job, status="cancelled", failure=stopped_failure(db, job))
            return False
        if time.monotonic() - waited_since > QUEUE_WAIT_SECONDS:
            finish(db, job, failure=Failure("SandboxError", SANDBOX))
            return False
        time.sleep(SLOT_POLL_SECONDS)
    return True


def stopped_failure(db: Session, job: PythonLabJob) -> Failure:
    """Stopped by {name}. (the status is `cancelled`; no type prefix in the message)"""
    text = STOPPED.format(name=person_name(db, job.cancelled_by or job.user_id))
    return Failure("Cancelled", text, None, text)


def _run(db: Session, job_id: str) -> None:
    job = db.get(PythonLabJob, job_id)
    if job is None or job.status != "queued":
        return
    limits = dict(job.limits or {})
    slot = Slot(job.organization_id, job.id, int(limits.get("max_concurrent_jobs") or c.MAX_CONCURRENT_JOBS))
    if not _wait_for_slot(db, job, slot):
        return
    try:
        started = db.execute(
            update(PythonLabJob)
            .where(PythonLabJob.id == job.id, PythonLabJob.status == "queued")
            .values(status="running", started_at=clock.now())
        )
        db.commit()
        if not getattr(started, "rowcount", 0):
            return  # stopped in the meantime
        db.refresh(job)
        work = WorkFolder(job.id)
        try:
            _run_in(db, job, limits, slot, work)
        finally:
            work.remove()
    finally:
        slot.release()


def _run_in(db: Session, job: PythonLabJob, limits: dict[str, Any], slot: Slot, work: WorkFolder) -> None:
    logs = Logs(db, job)
    work.make()
    try:
        aliases = load_inputs(db, job, limits, work.in_dir, logs, slot)
    except Failure as failure:
        db.commit()
        finish(db, job, failure=failure)
        return
    if _cancel_requested(job.id):
        finish(db, job, status="cancelled", failure=stopped_failure(db, job))
        return

    backend = sandbox.get_backend()
    in_dir, out_dir = (work.in_dir, work.out_dir) if backend.local_paths else (Path("/job/in"), Path("/job/out"))
    max_output_bytes = int(limits.get("max_output_mb") or 200) * MB
    spec: dict[str, Any] = {
        "code": job.code,
        "aliases": aliases,
        "params": job.parameters or {},
        "timeout_seconds": int(limits.get("timeout_seconds") or 10),
        "memory_mb": int(limits.get("memory_mb") or 512),
        "max_log_bytes": int(limits.get("max_log_bytes") or c.MAX_LOG_BYTES),
        "max_artifacts": int(limits.get("max_artifacts") or c.MAX_ARTIFACTS_PER_JOB),
        "max_output_bytes": max_output_bytes,
        "max_table_rows": int(limits.get("max_input_rows") or c.MAX_INPUT_ROWS),
        "in_dir": str(in_dir),
        "out_dir": str(out_dir),
    }
    work.write_spec(spec)

    tail = LogTail(work.out_dir / "log.jsonl", spec["max_log_bytes"])
    ticks = {"last": time.monotonic()}

    def on_tick() -> None:
        slot.hold()
        if time.monotonic() - ticks["last"] < LOG_TICK_SECONDS:
            return
        ticks["last"] = time.monotonic()
        for ts, stream, text in tail.read():
            logs.add(stream, text, ts)
        db.commit()

    def on_start(container_id: str) -> None:
        job.container_id = container_id[:80]
        db.commit()

    container = sandbox.ContainerSpec(
        job_id=job.id,
        image=str(limits.get("image") or get_settings().pylab_image),
        memory_mb=spec["memory_mb"],
        cpu=float(limits.get("cpu") or 1.0),
        timeout_seconds=spec["timeout_seconds"],
        in_dir=work.in_dir,
        out_dir=work.out_dir,
    )
    try:
        outcome = sandbox.run(
            backend,
            container,
            max_output_bytes=max_output_bytes,
            cancelled=lambda: _cancel_requested(job.id),
            on_tick=on_tick,
            on_start=on_start,
        )
    except sandbox.SandboxUnavailable as exc:
        log.error("python lab job %s: the sandbox couldn't start: %s", job.id, exc)
        db.commit()
        finish(db, job, failure=Failure("SandboxError", SANDBOX))
        return
    for ts, stream, text in tail.drain():
        logs.add(stream, text, ts)
    db.commit()
    collected = collect(db, job, limits, outcome, work.out_dir, tail)
    if collected.status == "cancelled":
        logs.system(STOPPED.format(name=person_name(db, job.cancelled_by or job.user_id)).rstrip("."))
    db.commit()
    try:
        finish(db, job, status=collected.status, failure=collected.failure, duration_ms=collected.duration_ms,
               usage=collected.usage, artifacts=collected.artifacts, log_bytes=tail.used,
               log_truncated=tail.truncated)  # fmt: skip
    except Exception:
        for path in collected.files:
            path.unlink(missing_ok=True)
        raise


# --- The work folder --------------------------------------------------------------------------------------------------


class WorkFolder:
    """`{PYLAB_WORK}/{job_id}/in` (read by the sandbox only) and `/out` (owned by the sandbox user)."""

    def __init__(self, job_id: str) -> None:
        self.root = Path(get_settings().pylab_work) / job_id
        self.in_dir = self.root / "in"
        self.out_dir = self.root / "out"

    def make(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
        self.in_dir.mkdir(parents=True, mode=0o755)
        self.out_dir.mkdir(mode=0o755)
        # The sandbox user (10001) reads in/ and owns out/; nothing in either is secret from it.
        os.chmod(self.root, 0o755)  # noqa: S103
        os.chmod(self.in_dir, 0o755)  # noqa: S103
        with contextlib.suppress(PermissionError):  # not root (a local stand-in): the harness runs as this user then
            os.chown(self.out_dir, sandbox.SANDBOX_UID, sandbox.SANDBOX_UID)

    def write_spec(self, spec: dict[str, Any]) -> None:
        path = self.in_dir / "spec.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        os.chmod(path, 0o644)

    def remove(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


# --- Inputs (step 3) --------------------------------------------------------------------------------------------------


def _covered(db: Session, user_id: int | None, connection_id: int) -> bool:
    import app.governance.policies.enforce  # noqa: F401 - registers who row and column rules cover

    return user_id is not None and any(covers(db, user_id, connection_id) for covers in sql_jobs.SECURITY_POLICY_COVERS)


def _can_bypass(db: Session, job: PythonLabJob) -> bool:
    """The job's member holds the bypass right now (checked again here, not only when the run was submitted)."""
    if job.user_id is None:
        return False
    from app.services.accounts import access_for, membership_in

    info = membership_in(db, job.user_id, job.organization_id)
    return info is not None and access_for(db, info).can("security_policies.bypass")


def load_inputs(
    db: Session, job: PythonLabJob, limits: dict[str, Any], in_dir: Path, logs: Logs, slot: Slot | None = None
) -> list[str]:
    """Write `in/{alias}.parquet` for every input and log "[system] Loaded table ...". Raises Failure (InputError)."""
    aliases: list[str] = []
    items = list(job.inputs or [])
    if not items:
        return aliases
    max_rows = int(limits.get("max_input_rows") or c.MAX_INPUT_ROWS)
    timeout_s = guardrails.read(db).timeout_seconds
    bypass = _can_bypass(db, job) if any(i.get("type") == "sql" for i in items) else True
    for item in items:
        alias = str(item.get("alias") or "")
        if not alias.isidentifier():
            raise Failure("InputError", f"{alias}: not a valid name")
        if slot is not None:
            slot.hold(timeout_s + SLOT_HOLD_SECONDS)
        target = in_dir / f"{alias}.parquet"
        if item.get("type") == "parquet":
            count, cut = _copy_parquet(job.organization_id, str(item.get("path") or ""), target, alias)
        else:
            count, cut = _load_sql(db, job, item, target, bypass, min(int(item.get("row_limit") or 0), max_rows),
                                   timeout_s)  # fmt: skip
        os.chmod(target, 0o644)
        logs.system(f"Loaded table '{alias}' ({count:,} rows{', cut at the row limit' if cut else ''})")
        db.commit()  # shown while the run goes on
        aliases.append(alias)
        if _cancel_requested(job.id):
            break
    return aliases


def _input_error(alias: str, message: str) -> Failure:
    return Failure("InputError", f"{alias}: {message}")


def _load_sql(
    db: Session, job: PythonLabJob, item: dict[str, Any], target: Path, bypass: bool, limit: int, timeout_s: int
) -> tuple[int, bool]:
    alias = str(item["alias"])
    row = db.get(Connection, int(item.get("connection_id") or 0))
    if row is None or row.organization_id != job.organization_id:
        raise _input_error(alias, GONE)
    if not bypass and _covered(db, job.user_id, row.id):
        raise _input_error(alias, SECURITY.format(connection=row.name))
    try:
        cfg = connections.config_from_row(db, row)
        checked = checker.check(str(item.get("sql") or ""), cfg)
    except ApiError as err:
        raise _input_error(alias, err.message) from err
    if not checked.reads_only:
        raise _input_error(alias, READS_ONLY)
    limit = max(1, limit)
    sql, skip = checker.page_sql(checked, 0, limit + 1)
    try:
        fetched = sql_runner.fetch_rows(cfg, sql, item.get("schema"), timeout_s=timeout_s, max_rows=skip + limit + 1)
    except sql_runner.Stopped as stop:
        raise _input_error(alias, sql_runner.timeout_message(timeout_s)) from stop
    except sql_runner.QueryFailed as failure:
        raise _input_error(alias, failure.message) from failure
    rows = fetched.rows[skip:]
    cut = len(rows) > limit
    rows = rows[:limit]
    write_rows(fetched.names, rows, target)
    return len(rows), cut


def write_rows(names: Sequence[str], rows: Sequence[Sequence[Any]], target: Path) -> None:
    """Driver rows as a Parquet file. Decimals become floats (SQL Lab reports them as float64); a column pyarrow
    can't type (UUIDs, mixed values, JSON objects) becomes text."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    keys = unique_names(list(names))
    arrays = []
    for index in range(len(keys)):
        values = [_plain(row[index]) for row in rows]
        try:
            arrays.append(pa.array(values, from_pandas=True))
        except (pa.ArrowInvalid, pa.ArrowTypeError, pa.ArrowNotImplementedError, TypeError, ValueError, OverflowError):
            arrays.append(pa.array([None if v is None else str(v) for v in values], type=pa.string()))
    pq.write_table(pa.Table.from_arrays(arrays, names=keys), target, compression="snappy")


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, memoryview):
        return bytes(value)
    return value


def _copy_parquet(organization_id: int, relpath: str, target: Path, alias: str) -> tuple[int, bool]:
    """A workflow's table, already in storage (`org_{org}/...`): copied in as it is."""
    import pyarrow.parquet as pq

    root = (connection_files.storage_root() / f"org_{organization_id}").resolve()
    source = (connection_files.storage_root() / relpath).resolve()
    if not relpath.startswith(f"org_{organization_id}/") or root not in source.parents or not source.is_file():
        raise _input_error(alias, NO_FILE)
    shutil.copyfile(source, target)
    try:
        count = int(pq.ParquetFile(target).metadata.num_rows)
    except Exception as exc:
        raise _input_error(alias, NO_FILE) from exc
    return count, False


# --- Collect (step 8) -------------------------------------------------------------------------------------------------


def _read_json(path: Path, limit: int) -> Any:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _usage(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    out: dict[str, Any] = {}
    for key in ("max_memory_mb", "cpu_seconds"):
        number = value.get(key)
        out[key] = None
        if isinstance(number, (int, float)) and not isinstance(number, bool):
            out[key] = round(float(number), 3)
    return out


def collect(
    db: Session, job: PythonLabJob, limits: dict[str, Any], outcome: sandbox.Outcome, out_dir: Path, tail: LogTail
) -> Collected:
    """How the run ended, and its outputs when it succeeded."""
    timeout = int(limits.get("timeout_seconds") or 10)
    memory = int(limits.get("memory_mb") or 512)
    max_mb = int(limits.get("max_output_mb") or 200)
    manifest = _read_json(out_dir / "manifest.json", MAX_MANIFEST_BYTES)
    manifest = manifest if isinstance(manifest, dict) else {}
    error = _read_json(out_dir / "error.json", MAX_ERROR_BYTES)
    error = error if isinstance(error, dict) else None
    duration = _int(manifest.get("duration_ms"))
    result = Collected(duration_ms=duration if duration is not None else outcome.elapsed_ms,
                       usage=_usage(manifest.get("usage")))  # fmt: skip
    if manifest.get("truncated") is True:
        tail.truncated = True

    if outcome.stopped == "cancelled":
        result.status = "cancelled"
        db.refresh(job)
        result.failure = stopped_failure(db, job)
        return result
    if outcome.stopped == "timeout":
        result.failure = Failure("TimeoutError", TIMEOUT.format(seconds=timeout))
    elif outcome.stopped == "output":
        result.failure = Failure("OutputLimitError", OUTPUT_BYTES.format(mb=max_mb))
    elif outcome.oom_killed or (outcome.exit_code == 137 and error is None):
        result.failure = Failure("MemoryError", MEMORY.format(mb=memory))
        result.usage = {"max_memory_mb": float(memory), "cpu_seconds": None}
    elif error is not None:
        result.failure = _from_error(error, timeout, memory)
    elif outcome.exit_code != 0 or manifest.get("status") != "succeeded":
        log.warning("python lab job %s ended with exit code %s and no results; container output:\n%s",
                    job.id, outcome.exit_code, outcome.raw_logs)  # fmt: skip
        result.failure = Failure("SandboxError", SANDBOX if outcome.exit_code not in (0, 1) else NO_RESULTS)
    if result.failure is not None:
        result.status = "failed"
        return result
    try:
        _store_outputs(job, limits, manifest.get("outputs"), out_dir, result)
    except Failure as failure:
        for path in result.files:
            path.unlink(missing_ok=True)
        result.files, result.artifacts = [], []
        result.status, result.failure = "failed", failure
    return result


def _from_error(error: dict[str, Any], timeout: int, memory: int) -> Failure:
    kind = str(error.get("type") or "Exception")[:100]
    message = str(error.get("message") or "")[:2000]
    line = _int(error.get("line"))
    if kind == "SandboxError":
        return Failure("SandboxError", SANDBOX)
    if kind == "TimeoutError" and error.get("timed_out") is True:
        return Failure("TimeoutError", TIMEOUT.format(seconds=timeout), line)
    if kind == "MemoryError":
        return Failure("MemoryError", MEMORY.format(mb=memory), line)
    if kind == "OutputLimitError":
        return Failure("OutputLimitError", message, line)
    return script_failure(kind, message, line)


def _store_outputs(job: PythonLabJob, limits: dict[str, Any], entries: Any, out_dir: Path, result: Collected) -> None:
    """Check every output the manifest lists and copy it to artifact storage. Raises Failure."""
    max_count = int(limits.get("max_artifacts") or c.MAX_ARTIFACTS_PER_JOB)
    max_mb = int(limits.get("max_output_mb") or 200)
    entries = entries if isinstance(entries, list) else []
    if len(entries) > max_count:
        raise Failure("OutputLimitError", OUTPUT_COUNT.format(count=max_count))
    total = 0
    names: set[str] = set()
    positions: set[int] = set()
    now = clock.now()
    expires = now + timedelta(days=c.ARTIFACT_RETENTION_DAYS)
    for entry in entries:
        if not isinstance(entry, dict):
            raise Failure("OutputError", BAD_OUTPUT.format(name="?"))
        name, kind, file = entry.get("name"), entry.get("kind"), entry.get("file")
        if not isinstance(name, str) or not 1 <= len(name) <= 100 or name in names:
            raise Failure("OutputError", BAD_OUTPUT.format(name=str(name)[:100]))
        matched = OUTPUT_FILE.match(file) if isinstance(file, str) else None
        if kind not in ARTIFACT_KINDS or matched is None or matched.group(2) != storage.EXTENSIONS[str(kind)]:
            raise Failure("OutputError", BAD_OUTPUT.format(name=name))
        position = int(matched.group(1))
        if position >= max_count or position in positions:
            raise Failure("OutputError", BAD_OUTPUT.format(name=name))
        names.add(name)
        positions.add(position)
        source = out_dir / str(file)
        try:
            info = source.lstat()
        except OSError as exc:
            raise Failure("OutputError", BAD_OUTPUT.format(name=name)) from exc
        if not stat.S_ISREG(info.st_mode):  # a link could point anywhere this worker can read
            raise Failure("OutputError", BAD_OUTPUT.format(name=name))
        total += info.st_size
        if total > max_mb * MB:
            raise Failure("OutputLimitError", OUTPUT_BYTES.format(mb=max_mb))
        artifact_id = uuid.uuid4()
        relpath = storage.artifact_relpath(job.organization_id, artifact_id, str(kind))
        target = storage.path_of(relpath)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        result.files.append(target)
        try:
            meta = artifact_files.describe(target, str(kind))
        except artifact_files.Unreadable as exc:
            raise Failure("OutputError", BAD_OUTPUT.format(name=name)) from exc
        result.artifacts.append(
            PythonLabArtifact(
                id=artifact_id,
                organization_id=job.organization_id,
                job_id=job.id,
                position=position,
                kind=str(kind),
                name=name,
                mime_type=artifact_files.MIME[str(kind)],
                byte_size=info.st_size,
                row_count=meta.row_count,
                schema=meta.schema,
                preview=meta.preview,
                storage_path=relpath,
                contains_pii=meta.contains_pii,
                created_at=now,
                expires_at=expires,
            )
        )
    result.artifacts.sort(key=lambda a: a.position)


# --- Finishing --------------------------------------------------------------------------------------------------------


def finish(
    db: Session,
    job: PythonLabJob,
    *,
    status: str = "failed",
    failure: Failure | None = None,
    duration_ms: int | None = None,
    usage: dict[str, Any] | None = None,
    artifacts: Sequence[PythonLabArtifact] = (),
    log_bytes: int | None = None,
    log_truncated: bool | None = None,
    only_if: tuple[str, ...] | None = None,
) -> bool:
    """Close the job (once: a job already closed by Stop or the backstop keeps its first outcome). The row is locked
    from the check to the commit, so two closers can't both write."""
    db.refresh(job, with_for_update=True)
    if job.status in DONE or (only_if is not None and job.status not in only_if):
        db.commit()  # lets the row lock go
        return False
    if failure is not None and status == "succeeded":
        status = "failed"
    error = None
    if failure is not None:
        error = {"type": failure.type, "message": failure.message, "line": failure.line, "cell_id": None,
                 "traceback": None}  # fmt: skip
    for artifact in artifacts:
        db.add(artifact)
    job.status = status
    job.finished_at = clock.now()
    job.duration_ms = duration_ms
    job.error = error
    job.error_message = failure.text if failure is not None else None
    job.artifact_count = len(artifacts)
    job.resource_usage = usage
    job.result = {
        "error": None if failure is None else {"line": failure.line, "type": failure.type, "message": failure.message},
        "status": status,
        "duration_ms": duration_ms,
        "artifacts_count": len(artifacts),
    }
    if log_bytes is not None:
        job.log_bytes = log_bytes
    if log_truncated is not None:
        job.log_truncated = log_truncated
    db.commit()
    get_redis().delete(cancel_key(job.id))
    return True


# --- Housekeeping -----------------------------------------------------------------------------------------------------


def expire_stuck(db: Session, job: PythonLabJob) -> None:
    """The backstop (as SQL Lab's): a running job long past its limit, or a queued one never picked up, lost its
    worker. Closed here so the page and the per-member limit don't wait for it forever."""
    if job.status not in ("queued", "running"):
        return
    now = clock.now()
    timeout = int((job.limits or {}).get("timeout_seconds") or 10)
    lost = (
        job.status == "running"
        and job.started_at is not None
        and (now - job.started_at > timedelta(seconds=timeout + c.START_ALLOWANCE_SECONDS + STUCK_AFTER_SECONDS))
    )
    never_started = job.status == "queued" and now - job.created_at > timedelta(seconds=QUEUE_WAIT_SECONDS + 60)
    if lost or never_started:
        finish(db, job, failure=Failure("SandboxError", SANDBOX))


def abandon(job_id: str | None) -> None:
    """Celery's on_failure: remove the job's container and close the job."""
    if not job_id:
        return
    try:
        sandbox.get_backend().remove_job(job_id)
    except Exception:
        log.warning("python lab job %s: its container couldn't be removed", job_id, exc_info=True)
    with platform_session() as platform:
        found = platform.get(PythonLabJob, job_id)
        organization_id = found.organization_id if found else None
    if organization_id is None:
        return
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        job = db.get(PythonLabJob, job_id)
        if job is not None:
            finish(db, job, failure=Failure("SandboxError", SANDBOX))
    finally:
        db.close()
    get_redis().zrem(slot_key(organization_id), job_id)


def sweep() -> int:
    """Leftover sandbox containers (the `python` worker at start and every 10 minutes), then jobs whose worker died."""
    removed = 0
    try:
        removed = sandbox.get_backend().sweep()
    except Exception:
        log.warning("python lab: the leftover sweep couldn't reach Docker", exc_info=True)
    if removed:
        log.info("python lab: the sweep removed %s leftover container(s)", removed)
    with platform_session() as platform:
        ids = list(platform.scalars(select(PythonLabJob.id).where(PythonLabJob.status.in_(("queued", "running")))))
        for job_id in ids:
            job = platform.get(PythonLabJob, job_id)
            if job is not None:
                expire_stuck(platform, job)
    return removed


def cleanup() -> dict[str, int]:
    """Nightly: outputs past their 30 days (rows and files), and jobs older than JOB_RETENTION_DAYS with their logs
    and outputs (plan 11 section 4.8, "Retention")."""
    now = clock.now()
    cutoff = now - timedelta(days=c.JOB_RETENTION_DAYS)
    with platform_session() as db:
        old_jobs = select(PythonLabJob.id).where(PythonLabJob.created_at < cutoff).scalar_subquery()
        doomed = list(
            db.execute(
                select(PythonLabArtifact.id, PythonLabArtifact.storage_path).where(
                    (PythonLabArtifact.expires_at < now) | PythonLabArtifact.job_id.in_(old_jobs)
                )
            )
        )
        for _, relpath in doomed:
            storage.path_of(relpath).unlink(missing_ok=True)
        if doomed:
            db.execute(delete(PythonLabArtifact).where(PythonLabArtifact.id.in_([a for a, _ in doomed])))
        jobs = db.execute(delete(PythonLabJob).where(PythonLabJob.created_at < cutoff))
        db.commit()
    return {"artifacts": len(doomed), "jobs": int(getattr(jobs, "rowcount", 0) or 0)}


def start_inline(job_id: str) -> None:
    """PYLAB_RUNNER=inline: run in a thread of this process (tests)."""
    threading.Thread(target=run_job, args=(job_id,), daemon=True, name=f"pylab-{job_id}").start()
