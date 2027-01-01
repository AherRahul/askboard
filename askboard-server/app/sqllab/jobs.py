"""Background query jobs (plan 02 sections 4.2 and 5.1).

`submit` checks the statement, writes the history row and the job, and hands the job to a runner:
the Celery `sql` queue in the app, a thread in tests (setting `jobs_runner`). `run_job` is what the
runner calls. The browser polls `GET /jobs/{id}` and then fetches `GET /jobs/{id}/results` once.

Statuses: queued -> running -> succeeded | failed | cancelled. History mirrors them as
running -> success | failed | stopped; a statement the checks refuse never becomes a job and is written
to history as `rejected`.

One page of results is kept in Redis for an hour (`sqlres:{job_id}`, gzip JSON). "Download all" writes a
CSV under `{storage_root}/org_{org}/exports/{job_id}.csv`, removed after an hour.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import threading
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import files, registry
from app.connections import service as connections
from app.connections.config import ConnConfig
from app.core import clock
from app.core.envelope import ApiError, not_found
from app.core.redis import get_redis, get_redis_bytes
from app.db import new_session, platform_session
from app.models import Connection, Organization, QueryHistory, QueryJob, User
from app.sqllab import checker, guardrails, runner
from app.sqllab.checker import Checked

log = logging.getLogger(__name__)

RESULTS_TTL = 3600
RESULTS_MAX_BYTES = 50 * 1024 * 1024
EXPORT_TTL = timedelta(hours=1)
JOB_DAYS = 7
MAX_RUNNING_PER_MEMBER = 3
MAX_RUNNING_PER_WORKSPACE = 10
DONE = {"succeeded", "failed", "cancelled"}
HISTORY_STATUS = {"succeeded": "success", "failed": "failed", "cancelled": "stopped"}

NOT_SHOWN = "This source isn't shown in the SQL editor."
SECURITY_POLICY = (
    "An access rule covers you on this source, so the SQL editor can't query it. Use its "
    "datasets, charts and boards instead."
)
TOO_LARGE = "This page of results is too large. Select fewer columns or rows."
GONE = "This source was deleted."
NOT_STARTED = "The query didn't start in time. Try again."
UNEXPECTED = "Something went wrong running this query. Try again."

# Phase 07 registers who row or column security covers on a connection: (db, user_id, connection_id).
SECURITY_POLICY_COVERS: list[Any] = []


def results_key(job_id: str) -> str:
    return f"sqlres:{job_id}"


def cancel_key(job_id: str) -> str:
    return f"sqlcancel:{job_id}"


def export_key(organization_id: int, job_id: str) -> str:
    return f"org_{organization_id}/exports/{job_id}.csv"


# --- Who may query what --------------------------------------------------------------------------------------


def usable_connection(db: Session, user_id: int, can_bypass: bool, connection_id: int) -> tuple[Connection, ConnConfig]:
    """The connection, if this person may query it in SQL Lab (4.1, the last two rows)."""
    row = connections.get_row(db, connection_id)
    if not (row.metadata_json or {}).get("expose_in_sqllab", True):
        raise ApiError(403, "forbidden", NOT_SHOWN)
    if not can_bypass and any(covers(db, user_id, row.id) for covers in SECURITY_POLICY_COVERS):
        raise ApiError(403, "security_policy_applies", SECURITY_POLICY)
    return row, connections.config_from_row(db, row)


def sqllab_connections(db: Session) -> list[dict[str, Any]]:
    """The DATABASE list (3.2): connections shown in SQL Lab, sorted by name, with the options the page needs."""
    out = []
    for row in db.scalars(select(Connection).order_by(func.lower(Connection.name), Connection.id)):
        meta = row.metadata_json or {}
        spec = registry.get_type(row.db_type)
        if spec is None or not meta.get("expose_in_sqllab", True):
            continue
        out.append(
            {
                "id": row.id,
                "name": row.name,
                "db_type": row.db_type,
                "engine": row.engine,
                "is_file": spec.is_file,
                "cancel_query_on_window_unload": bool(meta.get("cancel_query_on_window_unload")),
                "disable_sql_lab_preview_queries": bool(meta.get("disable_sql_lab_preview_queries")),
            }
        )
    return out


def _person(db: Session, user_id: int) -> tuple[str, str]:
    user = db.get(User, user_id)
    if user is None:
        return "", ""
    name = f"{user.first_name} {user.last_name}".strip() or user.email
    return name, user.email


def history_schema(cfg: ConnConfig, schema: str | None) -> str | None:
    """The schema the session really used: DuckDB's `main` for uploaded files."""
    return "main" if cfg.spec.is_file else schema


def write_history(
    db: Session,
    organization_id: int,
    user_id: int,
    row: Connection,
    cfg: ConnConfig,
    sql: str,
    schema: str | None,
    status: str,
    source: str,
    error: str | None = None,
    *,
    duration_ms: int | None = None,
    row_count: int | None = None,
) -> QueryHistory:
    """One Run history row. A run that is already over (a chart, a board tile, an alert, Ask AI) passes how long it
    took and how many rows it read, so Run history and the Home page's "Time per query" count it."""
    name, email = _person(db, user_id)
    history = QueryHistory(
        organization_id=organization_id,
        user_id=user_id,
        user_name=name,
        user_email=email,
        connection_id=row.id,
        connection_name=row.name,
        schema_name=history_schema(cfg, schema),
        sql_text=sql,
        status=status,
        error_message=error,
        source=source,
        finished_at=clock.now() if status != "running" else None,
    )
    if duration_ms is not None:
        history.duration_ms = max(0, int(duration_ms))
    if row_count is not None:
        history.row_count = max(0, int(row_count))
    db.add(history)
    db.flush()
    return history


# --- Submitting ------------------------------------------------------------------------------------------------


def _new_id() -> str:
    return "q_" + uuid.uuid4().hex


def _running_counts(db: Session, user_id: int, timeout_s: int) -> tuple[int, int]:
    # A job stuck past its time limit (a worker that died) stops counting.
    since = clock.now() - timedelta(seconds=timeout_s + 120)
    live = (
        select(func.count())
        .select_from(QueryJob)
        .where(QueryJob.status.in_(("queued", "running")), QueryJob.created_at >= since)
    )
    mine = int(db.scalar(live.where(QueryJob.user_id == user_id)) or 0)
    everyone = int(db.scalar(live) or 0)
    return mine, everyone


def check_running_limits(db: Session, user_id: int, timeout_s: int) -> None:
    mine, everyone = _running_counts(db, user_id, timeout_s)
    if mine >= MAX_RUNNING_PER_MEMBER:
        raise ApiError(
            429,
            "too_many_queries",
            f"You have {MAX_RUNNING_PER_MEMBER} queries running. Wait for one to finish or stop it.",
        )
    if everyone >= MAX_RUNNING_PER_WORKSPACE:
        raise ApiError(
            429,
            "too_many_queries",
            f"Your workspace has {MAX_RUNNING_PER_WORKSPACE} queries running. Wait for one to finish.",
        )


def _cache_key(cfg: ConnConfig, sql: str, schema: str | None, offset: int, fetch_size: int) -> str:
    digest = hashlib.sha256(json.dumps([schema, offset, fetch_size, sql]).encode()).hexdigest()
    return f"sqlcache:{cfg.organization_id}:{cfg.connection_id}:{cfg.config_version}:{digest}"


def cached_job(
    db: Session, cfg: ConnConfig, sql: str, schema: str | None, offset: int, fetch_size: int
) -> QueryJob | None:
    """A recent identical page (callers that pass `cache_seconds`, such as phase 03 previews)."""
    job_id = get_redis().get(_cache_key(cfg, sql, schema, offset, fetch_size))
    if not job_id:
        return None
    job = db.get(QueryJob, job_id.decode() if isinstance(job_id, bytes) else str(job_id))
    if job is None or job.status != "succeeded" or not get_redis().exists(results_key(job.id)):
        return None
    return job


def create_job(
    db: Session,
    *,
    organization_id: int,
    user_id: int,
    kind: str,
    row: Connection,
    sql: str,
    schema: str | None,
    fetch_size: int = 500,
    offset: int = 0,
    cache_seconds: int = 0,
    history: QueryHistory | None = None,
) -> QueryJob:
    job = QueryJob(
        id=_new_id(),
        organization_id=organization_id,
        user_id=user_id,
        kind=kind,
        status="queued",
        connection_id=row.id,
        schema_name=schema,
        sql_text=sql,
        fetch_size=fetch_size,
        offset=offset,
        cache_seconds=cache_seconds,
        history_id=history.id if history else None,
    )
    db.add(job)
    db.commit()
    dispatch(db, job)
    return job


def dispatch(db: Session, job: QueryJob) -> None:
    if get_settings().jobs_runner == "thread":
        threading.Thread(target=run_job, args=(job.id,), daemon=True, name=f"job-{job.id}").start()
        return
    from app.worker import celery_app

    result = celery_app.send_task("dataviz.sql.run_job", args=[job.id], queue="sql")
    job.celery_task_id = result.id
    db.commit()


# --- Reading and stopping -------------------------------------------------------------------------------------


def get_job(db: Session, user_id: int, job_id: str) -> QueryJob:
    """The caller's own job in this workspace; anything else is 404."""
    job = db.get(QueryJob, job_id) if job_id.startswith("q_") and len(job_id) <= 40 else None
    if job is None or job.organization_id != db.info.get("organization_id") or job.user_id != user_id:
        raise not_found()
    _expire_if_stuck(db, job)
    return job


def _expire_if_stuck(db: Session, job: QueryJob) -> None:
    """The backstop (4.2 step 9): a job past its limit plus 15 s, or never picked up, is closed off here."""
    if job.status not in ("queued", "running"):
        return
    rails = guardrails.read(db)
    now = clock.now()
    if (
        job.status == "running"
        and job.started_at
        and now - job.started_at > timedelta(seconds=rails.timeout_seconds + 15)
    ):
        get_redis().setex(cancel_key(job.id), RESULTS_TTL, "1")
        _finish(db, job, "failed", error=runner.timeout_message(rails.timeout_seconds))
    elif job.status == "queued" and now - job.created_at > timedelta(seconds=rails.timeout_seconds + 60):
        _finish(db, job, "failed", error=NOT_STARTED)


def _finish(db: Session, job: QueryJob, status: str, *, error: str | None = None) -> None:
    job.status = status
    job.error = error
    job.finished_at = clock.now()
    if job.history_id:
        history = db.get(QueryHistory, job.history_id)
        if history is not None and history.status == "running":
            history.status = HISTORY_STATUS[status]
            history.error_message = error
            history.duration_ms = job.duration_ms
            history.row_count = job.row_count
            history.finished_at = job.finished_at
    db.commit()


def cancel(db: Session, job: QueryJob) -> QueryJob:
    """Stop: flag it for the runner's watcher and close the job now, so the page doesn't wait."""
    if job.status in DONE:
        return job
    job.cancel_requested = True
    get_redis().setex(cancel_key(job.id), RESULTS_TTL, "1")
    if job.status == "queued" and job.celery_task_id:
        from app.worker import celery_app

        celery_app.control.revoke(job.celery_task_id)
    _finish(db, job, "cancelled")
    return job


def load_results(job: QueryJob) -> dict[str, Any]:
    if job.status not in DONE:
        raise ApiError(409, "job_not_finished", "This query is still running.")
    if job.status != "succeeded" or job.kind != "query":
        return {"columns": [], "rows": []}
    body = get_redis_bytes().get(results_key(job.id))
    if not isinstance(body, bytes):
        raise ApiError(410, "results_expired", "These results have expired. Run the query again.")
    return dict(json.loads(gzip.decompress(body)))


def export_path(job: QueryJob) -> Path | None:
    if job.kind != "export" or job.status != "succeeded" or not job.result_key:
        return None
    path = files.path_of(job.result_key)
    return path if path.exists() else None


# --- Running (the worker or a test thread) --------------------------------------------------------------------


def run_job(job_id: str) -> None:
    with platform_session() as platform:
        found = platform.get(QueryJob, job_id)
        if found is None or found.status != "queued":
            return
        organization_id = found.organization_id
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        _run(db, job_id)
    except Exception:
        log.exception("query job %s failed unexpectedly", job_id)
        db.rollback()
        job = db.get(QueryJob, job_id)
        if job is not None and job.status not in DONE:
            _finish(db, job, "failed", error=UNEXPECTED)
    finally:
        db.close()


def _still_running(db: Session, job: QueryJob) -> bool:
    """False when Stop or the backstop closed the job while it ran: its outcome is then dropped."""
    db.refresh(job)
    return job.status == "running"


def _run(db: Session, job_id: str) -> None:
    job = db.get(QueryJob, job_id)
    if job is None or job.status != "queued":
        return
    if job.cancel_requested or get_redis().exists(cancel_key(job.id)):
        _finish(db, job, "cancelled")
        return
    job.status = "running"
    job.started_at = clock.now()
    db.commit()

    row = db.get(Connection, job.connection_id) if job.connection_id else None
    if row is None:
        _finish(db, job, "failed", error=GONE)
        return
    try:
        cfg = connections.config_from_row(db, row)
        checked = checker.check(job.sql_text, cfg)  # again: the connection's options may have changed
    except ApiError as err:
        _finish(db, job, "failed", error=err.message)
        return
    rails = guardrails.read(db)
    try:
        if job.kind == "export":
            _run_export(db, job, cfg, checked, rails)
        else:
            _run_query(db, job, cfg, checked, rails)
    except runner.Stopped as stop:
        if not _still_running(db, job):
            return
        if stop.reason == "cancelled":
            _finish(db, job, "cancelled")
        else:
            _finish(db, job, "failed", error=runner.timeout_message(rails.timeout_seconds))
    except runner.QueryFailed as failure:
        if _still_running(db, job):
            _finish(db, job, "failed", error=failure.message)


def _run_query(db: Session, job: QueryJob, cfg: ConnConfig, checked: Checked, rails: guardrails.Guardrails) -> None:
    page = runner.run_page(
        cfg,
        checked,
        job.schema_name,
        offset=job.offset,
        fetch_size=job.fetch_size,
        max_rows=rails.max_rows,
        timeout_s=rails.timeout_seconds,
        cancel_key=cancel_key(job.id),
    )
    body = json.dumps({"columns": page.columns, "rows": page.rows}, separators=(",", ":")).encode()
    if not _still_running(db, job):
        return
    job.duration_ms = page.duration_ms
    if len(body) > RESULTS_MAX_BYTES:
        _finish(db, job, "failed", error=TOO_LARGE)
        return
    get_redis_bytes().setex(results_key(job.id), RESULTS_TTL, gzip.compress(body))
    if job.cache_seconds > 0:
        get_redis().setex(
            _cache_key(cfg, job.sql_text, job.schema_name, job.offset, job.fetch_size), job.cache_seconds, job.id
        )
    job.result_key = results_key(job.id)
    job.columns = page.columns
    job.row_count = len(page.rows)
    job.has_more = page.has_more
    job.limited_by_workspace = page.limited
    job.logs = page.logs
    _finish(db, job, "succeeded")


def _run_export(db: Session, job: QueryJob, cfg: ConnConfig, checked: Checked, rails: guardrails.Guardrails) -> None:
    key = export_key(job.organization_id, job.id)
    written, truncated, duration_ms = runner.export_csv(
        cfg,
        checked,
        job.schema_name,
        files.path_of(key),
        max_rows=get_settings().sqllab_export_max_rows,
        timeout_s=rails.timeout_seconds,
        cancel_key=cancel_key(job.id),
    )
    if not _still_running(db, job):
        files.path_of(key).unlink(missing_ok=True)
        return
    job.result_key = key
    job.row_count = written
    job.truncated = truncated
    job.duration_ms = duration_ms
    _finish(db, job, "succeeded")


# --- Housekeeping (worker beat) ---------------------------------------------------------------------------------


def cleanup() -> int:
    """Delete jobs older than 7 days and "Download all" files older than an hour. Returns jobs deleted."""
    cutoff = clock.now() - timedelta(days=JOB_DAYS)
    with platform_session() as db:
        result = db.execute(delete(QueryJob).where(QueryJob.created_at < cutoff).execution_options(skip_org_scope=True))
        db.commit()
    oldest = (clock.now() - EXPORT_TTL).timestamp()
    for path in files.storage_root().glob("org_*/exports/*.csv"):
        try:
            if path.stat().st_mtime < oldest:
                path.unlink(missing_ok=True)
        except OSError:
            continue
    return int(getattr(result, "rowcount", 0) or 0)


def retention() -> int:
    """Delete history older than each workspace's Query History Retention (days). Returns rows deleted."""
    deleted = 0
    with platform_session() as platform:
        organization_ids = list(platform.scalars(select(Organization.id)))
    for organization_id in organization_ids:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            days = guardrails.read(db).retention_days
            result = db.execute(
                delete(QueryHistory).where(QueryHistory.created_at < clock.now() - timedelta(days=days))
            )
            db.commit()
            deleted += int(getattr(result, "rowcount", 0) or 0)
        finally:
            db.close()
    return deleted
