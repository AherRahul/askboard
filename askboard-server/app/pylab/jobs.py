"""Python Lab jobs: submitting a run, reading it, stopping and deleting it, its log lines (plan 11 sections 4.1, 4.3,
4.5, 6.6 to 6.9 and 6.16).

`submit_run` is POST /python-lab/run: the checks of 4.3 in order (code size, syntax, environment, inputs and their
SQL, row and column rules, the per-member limit), then a `queued` job and its task on the `python` queue (or a thread
with PYLAB_RUNNER=inline). `submit` is the same without HTTP, for phase 10's workflow Python step (it also takes
`parquet` inputs: a stored table file).

Who sees a job: its member (with `python_lab.run.execute` or `.view`), or anyone with `python_lab.run.view_all`.
Anything else, in this workspace or another, is 404.
"""

from __future__ import annotations

import ast
import keyword
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import service as connections
from app.core import clock
from app.core.envelope import ApiError, not_found, validation_error
from app.core.redis import get_redis
from app.models import Connection
from app.models.python_lab import PythonLabArtifact, PythonLabEnvironment, PythonLabJob, PythonLabJobLog
from app.pylab import artifacts as artifact_files
from app.pylab import constants as c
from app.pylab import limits as pylab_limits
from app.pylab import runner
from app.pylab.defaults import default_environment
from app.sqllab import checker
from app.sqllab import jobs as sql_jobs

ACTIVE = ("queued", "running")
INPUT_TYPES = ("sql", "dataset", "saved_query", "artifact")
# Inputs only the server's own callers send (a workflow's table file).
INTERNAL_INPUT_TYPES = ("parquet",)

CODE_TOO_LARGE = f"The script is longer than {c.MAX_CODE_BYTES:,} bytes."
TOO_MANY_RUNS = f"You already have {c.MAX_QUEUED_PER_MEMBER} runs waiting. Wait for one to finish or stop it."
NOT_SUPPORTED = "Only SQL DataFrames can be staged in the Python editor for now."
BAD_ALIAS = "Start with a letter, then use only letters, digits and underscores."
FINISHED = "This run has already finished."
STILL_RUNNING = "This run is still going. Stop it first."


def _builtin_names() -> frozenset[str]:
    import builtins

    return frozenset(dir(builtins))


# --- Checks (4.3) --------------------------------------------------------------------------------------------------


def check_code(code: str) -> None:
    if len(code.encode("utf-8")) > c.MAX_CODE_BYTES:
        raise ApiError(400, "code_too_large", CODE_TOO_LARGE)
    try:
        ast.parse(code)
    except SyntaxError as err:
        line = err.lineno or 1
        raise ApiError(400, "invalid_code", f"Line {line}: {err.msg}", {"line": line, "col": err.offset}) from err


def environment_for(db: Session, organization_id: int, environment_id: int | None) -> PythonLabEnvironment:
    """The named environment (404 when it isn't this workspace's), or the default; 409 unless it is ready."""
    if environment_id is None:
        env = default_environment(db, organization_id)
    else:
        found = db.get(PythonLabEnvironment, environment_id) if environment_id > 0 else None
        if found is None or found.organization_id != organization_id:
            raise not_found()
        env = found
    if env.status == "building":
        raise ApiError(409, "environment_not_ready", f"The {env.name} environment is still being built.")
    if env.status != "ready":
        raise ApiError(
            409, "environment_not_ready", f"The {env.name} environment didn't build. Fix it or pick another."
        )
    return env


def _alias_problem(alias: Any, taken: set[str]) -> str | None:
    if not isinstance(alias, str) or not alias.isidentifier() or not alias[0].isalpha():
        return BAD_ALIAS
    if keyword.iskeyword(alias) or alias in c.RESERVED_ALIASES or alias in _builtin_names():
        return f"{alias} is a name the Python editor already uses. Pick another name."
    if alias in taken:
        return f"{alias} is already staged. Pick another name or edit it below."
    return None


def _connection(db: Session, organization_id: int, connection_id: int) -> Connection:
    row = db.get(Connection, connection_id) if connection_id > 0 else None
    if row is None or row.organization_id != organization_id:
        raise not_found()
    return row


def clean_inputs(
    db: Session,
    organization_id: int,
    user_id: int | None,
    inputs: Sequence[dict[str, Any]],
    *,
    max_rows: int,
    can_bypass: bool,
    internal: bool = False,
) -> list[dict[str, Any]]:
    """Check every input (4.3, rows "Inputs" and "Row and column security") and return them as the job keeps them
    (the 6.7 item shape)."""
    if len(inputs) > c.MAX_INPUTS:
        raise validation_error({"inputs": f"A run can read at most {c.MAX_INPUTS} DataFrames."})
    allowed = INPUT_TYPES + (INTERNAL_INPUT_TYPES if internal else ())
    taken: set[str] = set()
    out: list[dict[str, Any]] = []
    for index, item in enumerate(inputs):
        alias = item.get("alias")
        problem = _alias_problem(alias, taken)
        if problem:
            raise validation_error({f"inputs.{index}.alias": problem})
        taken.add(str(alias))
        kind = item.get("type") or "sql"
        if kind not in allowed:
            raise validation_error({f"inputs.{index}.type": "Pick sql, dataset, saved_query or artifact."})
        if kind in ("dataset", "saved_query", "artifact"):
            raise ApiError(400, "not_supported", NOT_SUPPORTED)
        row_limit = item.get("row_limit", c.DEFAULT_ROW_LIMIT)
        if isinstance(row_limit, bool) or not isinstance(row_limit, int) or not 1 <= row_limit <= max_rows:
            raise validation_error({f"inputs.{index}.row_limit": f"Enter a number from 1 to {max_rows:,}."})
        record: dict[str, Any] = {
            "alias": alias, "type": kind, "dataset_id": None, "columns": None, "connection_id": None, "schema": None,
            "sql": None, "saved_query_id": None, "params": None, "artifact_id": None, "row_limit": row_limit,
        }  # fmt: skip
        if kind == "parquet":
            path = item.get("path")
            if not isinstance(path, str) or not path.startswith(f"org_{organization_id}/") or ".." in path:
                raise validation_error({f"inputs.{index}.path": "Give a stored table of this workspace."})
            record["path"] = path
            out.append(record)
            continue
        connection_id, sql, schema = item.get("connection_id"), item.get("sql"), item.get("schema")
        if isinstance(connection_id, bool) or not isinstance(connection_id, int):
            raise validation_error({f"inputs.{index}.connection_id": "This field is required."})
        if not isinstance(sql, str) or not sql.strip():
            raise validation_error({f"inputs.{index}.sql": "This field is required."})
        if schema is not None and not isinstance(schema, str):
            raise validation_error({f"inputs.{index}.schema": "Enter a schema name."})
        row = _connection(db, organization_id, connection_id)
        _check_sql(db, row, str(alias), sql, user_id, can_bypass)
        record.update(connection_id=connection_id, schema=schema, sql=sql)
        out.append(record)
    return out


def _check_sql(db: Session, row: Connection, alias: str, sql: str, user_id: int | None, can_bypass: bool) -> None:
    """The connection's own options, the row and column rule check (4.9) and SQL Lab's checker (4.3)."""
    if not (row.metadata_json or {}).get("expose_in_sqllab", True):
        raise ApiError(403, "forbidden", sql_jobs.NOT_SHOWN)
    if not can_bypass and user_id is not None:
        import app.governance.policies.enforce  # noqa: F401 - registers who row and column rules cover

        if any(covers(db, user_id, row.id) for covers in sql_jobs.SECURITY_POLICY_COVERS):
            raise ApiError(403, "security_policy_applies", runner.SECURITY.format(connection=row.name))
    try:
        cfg = connections.config_from_row(db, row)
        checked = checker.check(sql, cfg)
    except ApiError as err:
        raise ApiError(err.status, err.code, f"{alias}: {err.message}", err.details) from err
    if not checked.reads_only:
        raise ApiError(400, "statement_not_allowed", f"{alias}: {runner.READS_ONLY}")


def active_count(db: Session, organization_id: int, user_id: int) -> int:
    """The member's queued and running jobs (closed off first when their worker is gone)."""
    rows = list(
        db.scalars(
            select(PythonLabJob)
            .where(
                PythonLabJob.organization_id == organization_id,
                PythonLabJob.user_id == user_id,
                PythonLabJob.status.in_(ACTIVE),
            )
            .execution_options(skip_org_scope=True)
        )
    )
    for job in rows:
        runner.expire_stuck(db, job)
    return sum(1 for job in rows if job.status in ACTIVE)


# --- Submitting --------------------------------------------------------------------------------------------------


def submit(
    db: Session,
    *,
    organization_id: int,
    user_id: int | None,
    code: str,
    inputs: Sequence[dict[str, Any]] = (),
    source: str = "workflow",
    parameters: dict[str, Any] | None = None,
    environment_id: int | None = None,
    script_id: int | None = None,
    script_name: str | None = None,
    script_version: int | None = None,
    can_bypass: bool = False,
    can_manage_environments: bool = False,
) -> PythonLabJob:
    """Make a queued job and start it. Raises ApiError with the 4.3 replies.

    For the server's own callers (phase 10's workflow Python step) as well as the route: an input may be
    `{"alias": "orders", "type": "parquet", "path": "org_7/..."}`, a Parquet file in storage, besides `sql` inputs.
    The per-member limit (10 waiting or running) applies to runs from the lab only.
    """
    check_code(code)
    env = environment_for(db, organization_id, environment_id)
    limits = pylab_limits.effective(db, organization_id, env, can_manage_environments=can_manage_environments)
    cleaned = clean_inputs(db, organization_id, user_id, list(inputs), max_rows=limits.max_input_rows,
                           can_bypass=can_bypass, internal=source != "lab")  # fmt: skip
    member_limited = source == "lab" and user_id is not None
    if member_limited and active_count(db, organization_id, int(user_id or 0)) >= c.MAX_QUEUED_PER_MEMBER:
        raise ApiError(429, "too_many_runs", TOO_MANY_RUNS)
    settings = get_settings()
    job = PythonLabJob(
        organization_id=organization_id,
        user_id=user_id,
        status="queued",
        source=source,
        script_id=script_id,
        script_name=script_name,
        script_version=script_version,
        environment_id=env.id,
        code=code,
        inputs=cleaned,
        parameters=dict(parameters or {}),
        limits={
            **limits.for_job(),
            "max_concurrent_jobs": c.MAX_CONCURRENT_JOBS,
            "image": env.image_tag or settings.pylab_image,
        },
        created_at=clock.now(),
    )
    db.add(job)
    db.commit()
    dispatch(db, job)
    return job


def dispatch(db: Session, job: PythonLabJob) -> None:
    if get_settings().pylab_runner == "inline":
        runner.start_inline(job.id)
        return
    from app.worker import celery_app

    result = celery_app.send_task("dataviz.pylab.run", args=[job.id], queue="python")
    job.celery_task_id = str(result.id)
    db.commit()


def queue_position(db: Session, job: PythonLabJob) -> int | None:
    """1 for the first job waiting in the workspace, 2 for the next, ... (None once it runs)."""
    if job.status != "queued":
        return None
    ahead = db.scalar(
        select(func.count())
        .select_from(PythonLabJob)
        .where(
            PythonLabJob.organization_id == job.organization_id,
            PythonLabJob.status == "queued",
            (PythonLabJob.created_at < job.created_at)
            | ((PythonLabJob.created_at == job.created_at) & (PythonLabJob.id < job.id)),
        )
        .execution_options(skip_org_scope=True)
    )
    return int(ahead or 0) + 1


# --- Reading -----------------------------------------------------------------------------------------------------


def get_job(db: Session, job_id: str, user_id: int, *, view_all: bool) -> PythonLabJob:
    """The job if this person may see it; 404 otherwise. Stuck jobs are closed off on the way (the backstop)."""
    job = db.get(PythonLabJob, job_id) if isinstance(job_id, str) and len(job_id) <= 24 else None
    if job is None or job.organization_id != db.info.get("organization_id"):
        raise not_found()
    if job.user_id != user_id and not view_all:
        raise not_found()
    runner.expire_stuck(db, job)
    return job


def out(db: Session, job: PythonLabJob, *, include_code: bool = False) -> dict[str, Any]:
    """The 6.7 reply, keys in the plan's order, plus `queue_position` while queued."""
    return {
        "id": job.id,
        "status": job.status,
        "user_id": job.user_id,
        "script_id": job.script_id,
        "script_name": job.script_name,
        "environment_id": job.environment_id,
        "error_message": job.error_message,
        "duration_ms": job.duration_ms,
        "cancel_requested": job.cancel_requested,
        "created_at": artifact_files.iso(job.created_at),
        "started_at": artifact_files.iso(job.started_at),
        "finished_at": artifact_files.iso(job.finished_at),
        "script_version": job.script_version,
        "parameters": job.parameters or {},
        "inputs": [{k: v for k, v in item.items() if k != "path"} for item in job.inputs or []],
        "code": job.code if include_code else None,
        "error": job.error,
        "result": job.result,
        "artifact_count": job.artifact_count,
        "resource_usage": job.resource_usage,
        "expires_at": artifact_files.iso(job.expires_at),
        "queue_position": queue_position(db, job),
    }


def listing(
    db: Session, user_id: int, *, everyone: bool, status: str | None, page: int, page_size: int
) -> tuple[list[dict[str, Any]], int]:
    """GET /python-lab/jobs: newest first, without code (6.16)."""
    query = select(PythonLabJob)
    if not everyone:
        query = query.where(PythonLabJob.user_id == user_id)
    if status:
        query = query.where(PythonLabJob.status == status)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.scalars(
        query.order_by(PythonLabJob.created_at.desc(), PythonLabJob.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [out(db, row) for row in rows], total


def logs(db: Session, job: PythonLabJob, *, after: int, limit: int) -> dict[str, Any]:
    """6.9: lines with seq > after, `next_after` the last seq returned (or `after`), `finished` once the job ended."""
    rows = list(
        db.scalars(
            select(PythonLabJobLog)
            .where(PythonLabJobLog.job_id == job.id, PythonLabJobLog.seq > after)
            .order_by(PythonLabJobLog.seq)
            .limit(limit)
        )
    )
    return {
        "items": [
            {"ts": artifact_files.iso(row.ts), "stream": row.stream, "text": row.text, "cell_id": row.cell_id}
            for row in rows
        ],
        "next_after": rows[-1].seq if rows else after,
        "finished": job.status in runner.DONE,
        "truncated": job.log_truncated,
    }


# --- Stopping and deleting ---------------------------------------------------------------------------------------


def cancel(db: Session, job: PythonLabJob, user_id: int | None) -> PythonLabJob:
    """Stop (6.8): a queued job is closed now and its task revoked; a running one is flagged, and its watchdog
    kills the container within half a second and closes the job as `cancelled`. 409 once it has finished."""
    if job.status in runner.DONE:
        raise ApiError(409, "job_finished", FINISHED)
    job.cancel_requested = True
    job.cancelled_by = user_id
    db.commit()
    get_redis().setex(runner.cancel_key(job.id), 3600, "1")
    if job.status == "queued":
        if job.celery_task_id:
            from app.worker import celery_app

            celery_app.control.revoke(job.celery_task_id)
        name = runner.person_name(db, user_id)
        if runner.finish(db, job, status="cancelled", failure=runner.stopped_failure(db, job), only_if=("queued",)):
            logs_writer = runner.Logs(db, job)
            logs_writer.system(runner.STOPPED.format(name=name).rstrip("."))
            db.commit()
    db.refresh(job)
    return job


def delete_job(db: Session, job: PythonLabJob) -> None:
    """DELETE /jobs/{id} (6.16): the job, its log lines and outputs (rows and files). 409 while it runs."""
    if job.status not in runner.DONE:
        raise ApiError(409, "job_not_finished", STILL_RUNNING)
    artifact_files.delete_files(db.scalars(select(PythonLabArtifact).where(PythonLabArtifact.job_id == job.id)))
    db.delete(job)
    db.commit()


def artifacts_of(db: Session, job: PythonLabJob) -> list[PythonLabArtifact]:
    """The job's outputs that haven't expired, in `lab.output` order."""
    now = clock.now()
    rows = db.scalars(
        select(PythonLabArtifact).where(PythonLabArtifact.job_id == job.id).order_by(PythonLabArtifact.position)
    )
    return [row for row in rows if not artifact_files.is_expired(row, now)]


def get_artifact(db: Session, artifact_id: str, user_id: int, *, view_all: bool) -> PythonLabArtifact:
    """An output of a job this person may see; 404 otherwise (bad ids included)."""
    import uuid

    try:
        key = uuid.UUID(artifact_id)
    except ValueError as err:
        raise not_found() from err
    row = db.get(PythonLabArtifact, key)
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    job = db.get(PythonLabJob, row.job_id)
    if job is None or (job.user_id != user_id and not view_all):
        raise not_found()
    return row
