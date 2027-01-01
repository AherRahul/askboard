"""SQL Lab's API (plan 02 sections 6.1 to 6.9): run, jobs, explain, format, download all, share links.

Permissions: `sqllab.execute` for everything here; an inline run (`POST /sql/run` with `inline: true`, phase 11
6.13) also answers to `python_lab.run.execute`. A job belongs to the person who started it: anyone
else, in this workspace or another, gets 404.
"""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, check_permission, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, not_found, ok
from app.models import QueryJob, SqlLink
from app.sqllab import checker, guardrails, inline, jobs, runner
from app.sqllab.schemas import (
    ExplainOut,
    FormatOut,
    JobOut,
    LinkDetail,
    LinkOut,
    ResultsOut,
    RunIn,
    SqlConnectionOut,
    SqlIn,
)

router = APIRouter(tags=["sql editor"], responses=ERROR_RESPONSES)

EXECUTE = "sqllab.execute"
PYLAB_EXECUTE = "python_lab.run.execute"
BYPASS = "security_policies.bypass"
NO_ACCESS = "You don't have access to this source."


def job_out(job: QueryJob) -> dict[str, Any]:
    return JobOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        columns=job.columns or [],  # type: ignore[arg-type]
        logs=job.logs or [],
        error=job.error,
        duration_ms=job.duration_ms,
        row_count=job.row_count,
        cancel_requested=job.cancel_requested,
        has_more=job.has_more,
        offset=job.offset,
        fetch_size=job.fetch_size,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        connection_id=job.connection_id,
        done=job.status in jobs.DONE,
        warnings=job.warnings or [],
        limited_by_workspace=job.limited_by_workspace,
        truncated=job.truncated,
        history_id=job.history_id,
    ).model_dump(mode="json")


# --- The DATABASE list ----------------------------------------------------------------------------------------


@router.get("/sql/connections", name="sql_connections", response_model=Envelope[list[SqlConnectionOut]])
def sql_connections(_: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    """The SQL editor's own list, so a member who may run SQL but not open Sources still sees what to query."""
    return ok(jobs.sqllab_connections(db))


# --- Run ------------------------------------------------------------------------------------------------------


@router.post(
    "/sql/run",
    name="sql_run",
    response_model=Envelope[JobOut],
    status_code=202,
    # `inline: true` answers 200 with SqlInlineOut instead. It isn't listed as a second response model: the web's
    # generated client can't type one call with two success shapes (Python Lab reads the inline reply itself).
)
def sql_run(body: RunIn, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """202 with a job; with `inline: true`, 200 with the rows (phase 11 6.13), which Python editor members may ask for
    too (`python_lab.run.execute`). `preview: true` writes no history row."""
    if body.inline:
        if not (auth.can(EXECUTE) or auth.can(PYLAB_EXECUTE)):
            check_permission(auth, EXECUTE)
        # A refusal speaks of the editor the run came from: the Python editor says so, and a member who may only
        # run Python can only be there.
        python_editor = body.source == inline.PYTHON_LAB_SOURCE or not auth.can(EXECUTE)
        return ok(inline.run(db, auth.org_id, auth.user.id, auth.can(BYPASS), body, python_editor=python_editor))
    check_permission(auth, EXECUTE)
    db.info["reach_right"] = EXECUTE
    record = body.record_history and not body.preview
    row, cfg = jobs.usable_connection(db, auth.user.id, auth.can(BYPASS), body.connection_id)
    try:
        checker.check(body.sql, cfg)
    except ApiError as refusal:
        # A refused run is still a run attempt: it shows as REFUSED in History (4.1).
        if record:
            jobs.write_history(
                db, auth.org_id, auth.user.id, row, cfg, body.sql, body.schema_name, "rejected", body.source,
                refusal.message,
            )  # fmt: skip
            db.commit()
        raise
    if body.cache_seconds > 0:
        cached = jobs.cached_job(db, cfg, body.sql, body.schema_name, body.offset, body.fetch_size)
        if cached is not None:
            return ok(job_out(cached), status_code=202)
    jobs.check_running_limits(db, auth.user.id, guardrails.read(db).timeout_seconds)
    history = None
    if record:
        history = jobs.write_history(
            db, auth.org_id, auth.user.id, row, cfg, body.sql, body.schema_name, "running", body.source
        )
    job = jobs.create_job(
        db,
        organization_id=auth.org_id,
        user_id=auth.user.id,
        kind="query",
        row=row,
        sql=body.sql,
        schema=body.schema_name,
        fetch_size=body.fetch_size,
        offset=body.offset,
        cache_seconds=body.cache_seconds,
        history=history,
    )
    return ok(job_out(job), status_code=202)


@router.post("/sql/export", name="sql_export", response_model=Envelope[JobOut], status_code=202)
def sql_export(body: SqlIn, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    """Download all (4.9): every row into a CSV file, as a job of kind `export`. Not recorded in history."""
    row, cfg = jobs.usable_connection(db, auth.user.id, auth.can(BYPASS), body.connection_id)
    checker.check(body.sql, cfg)
    jobs.check_running_limits(db, auth.user.id, guardrails.read(db).timeout_seconds)
    job = jobs.create_job(
        db, organization_id=auth.org_id, user_id=auth.user.id, kind="export", row=row, sql=body.sql,
        schema=body.schema_name,
    )  # fmt: skip
    return ok(job_out(job), status_code=202)


# --- Jobs ---------------------------------------------------------------------------------------------------


@router.get("/jobs/{job_id}", name="jobs_get", response_model=Envelope[JobOut])
def jobs_get(job_id: str, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(job_out(jobs.get_job(db, auth.user.id, job_id)))


@router.get("/jobs/{job_id}/results", name="jobs_results", response_model=Envelope[ResultsOut])
def jobs_results(job_id: str, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    job = jobs.get_job(db, auth.user.id, job_id)
    stored = jobs.load_results(job)
    return ok({"id": job.id, "status": job.status, "columns": stored["columns"], "rows": stored["rows"]})


@router.post("/jobs/{job_id}/cancel", name="jobs_cancel", response_model=Envelope[JobOut])
def jobs_cancel(job_id: str, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(job_out(jobs.cancel(db, jobs.get_job(db, auth.user.id, job_id))))


@router.get("/jobs/{job_id}/download", name="jobs_download", response_class=FileResponse)
def jobs_download(job_id: str, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> FileResponse:
    path = jobs.export_path(jobs.get_job(db, auth.user.id, job_id))
    if path is None:
        raise not_found()
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename="query-results.csv")


# --- Explain and Format -------------------------------------------------------------------------------------


@router.post("/sql/explain", name="sql_explain", response_model=Envelope[ExplainOut])
def sql_explain(body: SqlIn, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    _, cfg = jobs.usable_connection(db, auth.user.id, auth.can(BYPASS), body.connection_id)
    checked = checker.check(body.sql, cfg)
    try:
        plan = runner.explain(cfg, checked, body.schema_name)
    except runner.Stopped as stop:
        raise ApiError(400, "query_timeout", "Explain ran longer than 30 seconds and was stopped.") from stop
    except runner.QueryFailed as failure:
        raise ApiError(400, "query_failed", failure.message) from failure
    return ok({"plan": plan})


@router.post("/sql/format", name="sql_format", response_model=Envelope[FormatOut])
def sql_format(body: SqlIn, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    _, cfg = jobs.usable_connection(db, auth.user.id, auth.can(BYPASS), body.connection_id)
    return ok({"sql": checker.format_sql(body.sql, checker.dialect_of(cfg))})


# --- Share links (6.9) -----------------------------------------------------------------------------------------


@router.post("/sql/links", name="sql_links_create", response_model=Envelope[LinkOut], status_code=201)
def sql_links_create(
    body: SqlIn, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row, _ = jobs.usable_connection(db, auth.user.id, auth.can(BYPASS), body.connection_id)
    link = SqlLink(
        key=secrets.token_urlsafe(16),
        organization_id=auth.org_id,
        connection_id=row.id,
        schema_name=body.schema_name,
        sql_text=body.sql,
        created_by=auth.user.id,
    )
    db.add(link)
    db.commit()
    return ok({"key": link.key, "url": f"/app/sqllab?link={link.key}"}, status_code=201)


@router.get("/sql/links/{key}", name="sql_links_get", response_model=Envelope[LinkDetail])
def sql_links_get(key: str, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)) -> JSONResponse:
    link = db.get(SqlLink, key) if len(key) <= 22 else None
    if link is None or link.organization_id != auth.org_id:
        raise not_found()
    try:
        row, _ = jobs.usable_connection(db, auth.user.id, auth.can(BYPASS), link.connection_id)
    except ApiError as err:
        if err.status == 403:
            raise ApiError(403, "forbidden", NO_ACCESS) from err
        raise
    return ok({"connection_id": row.id, "connection_name": row.name, "schema": link.schema_name, "sql": link.sql_text})
