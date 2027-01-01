"""Python Lab runs (plan 11 sections 4.1 to 4.5, 4.8 and 6.6 to 6.11, 6.16, 6.17): submit a run, follow the job,
read its log lines and outputs, stop it, delete it.

- `POST /python-lab/run` (202), `GET /python-lab/jobs`, `GET /python-lab/jobs/{job_id}`,
  `POST /python-lab/jobs/{job_id}/cancel`, `GET /python-lab/jobs/{job_id}/logs`, `DELETE /python-lab/jobs/{job_id}`.
- `GET /python-lab/jobs/{job_id}/artifacts`, `GET /python-lab/artifacts/{artifact_id}/data`,
  `GET /python-lab/artifacts/{artifact_id}/download`, `DELETE /python-lab/artifacts/{artifact_id}`.

Permissions (4.13): running needs `python_lab.run.execute`; one's own jobs and logs need `.run.execute` or
`.run.view`, everyone's `.run.view_all`; stopping someone else's run `.run.cancel`; deleting runs `.run.delete`;
outputs `python_lab.artifact.view`, `.download`, `.delete`. `require()` also answers 403 `feature_disabled` while the
part is switched off. Another member's job without view_all, or another workspace's, is 404.

The other Python Lab routes (limits, environments, validate, format, scripts, saving an output as a dataset) are in
app/api/python_lab.py.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import Auth, check_permission, get_db, require, require_any
from app.core import clock
from app.core.envelope import ERROR_RESPONSES, ApiError, ok
from app.pylab import artifacts as artifact_files
from app.pylab import constants as c
from app.pylab import jobs

router = APIRouter(prefix="/python-lab", tags=["python editor"], responses=ERROR_RESPONSES)

EXECUTE = "python_lab.run.execute"
VIEW = "python_lab.run.view"
VIEW_ALL = "python_lab.run.view_all"
CANCEL = "python_lab.run.cancel"
DELETE = "python_lab.run.delete"
ARTIFACT_VIEW = "python_lab.artifact.view"
ARTIFACT_DOWNLOAD = "python_lab.artifact.download"
ARTIFACT_DELETE = "python_lab.artifact.delete"
BYPASS = "security_policies.bypass"
MANAGE_ENVIRONMENTS = ("python_lab.environment.create", "python_lab.environment.edit")
JOB_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")


class PyLabInputIn(BaseModel):
    """A staged DataFrame (4.2). Only `sql` runs in this phase; the other types are accepted here and refused with
    400 `not_supported` (phases 08 and 10 add them)."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    alias: str | None = Field(default=None, max_length=64)
    type: Literal["sql", "dataset", "saved_query", "artifact"] = "sql"
    connection_id: int | None = None
    schema_name: str | None = Field(default=None, alias="schema", max_length=255)
    sql: str | None = Field(default=None, max_length=100_000)
    row_limit: int = c.DEFAULT_ROW_LIMIT
    dataset_id: int | None = None
    columns: list[str] | None = None
    saved_query_id: int | None = None
    params: dict[str, Any] | None = None
    artifact_id: str | None = None


class PyLabRunIn(BaseModel):
    """POST /python-lab/run (6.6). The starter run sends no `inputs` at all."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(max_length=200_000)
    environment_id: int | None = None
    inputs: list[PyLabInputIn] = Field(default_factory=list, max_length=100)
    script_id: int | None = None
    script_name: str | None = Field(default=None, max_length=255)
    script_version: int | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class PyLabRunOut(BaseModel):
    job_id: str
    status: str
    queue_position: int | None


def _input(item: PyLabInputIn) -> dict[str, Any]:
    return {
        "alias": item.alias, "type": item.type, "connection_id": item.connection_id, "schema": item.schema_name,
        "sql": item.sql, "row_limit": item.row_limit,
    }  # fmt: skip


# --- Run ---------------------------------------------------------------------------------------------------------


@router.post("/run", name="python_lab_run", status_code=202)
def python_lab_run(
    body: PyLabRunIn, auth: Auth = Depends(require(EXECUTE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Queue a run (4.1, 4.3). Reply 202 `{job_id, status: "queued", queue_position}`."""
    job = jobs.submit(
        db,
        organization_id=auth.org_id,
        user_id=auth.user.id,
        code=body.code,
        inputs=[_input(item) for item in body.inputs],
        source="lab",
        parameters=body.parameters,
        environment_id=body.environment_id,
        script_id=body.script_id,
        script_name=body.script_name,
        script_version=body.script_version,
        can_bypass=auth.can(BYPASS),
        can_manage_environments=any(auth.can(p) for p in MANAGE_ENVIRONMENTS),
    )
    reply = PyLabRunOut(job_id=job.id, status="queued", queue_position=jobs.queue_position(db, job) or 1)
    return ok(reply.model_dump(), status_code=202)


# --- Jobs --------------------------------------------------------------------------------------------------------


def _view_all(auth: Auth) -> bool:
    return auth.can(VIEW_ALL)


@router.get("/jobs", name="python_lab_jobs")
def python_lab_jobs(
    all: bool = Query(False, description="Everyone's runs (needs python_lab.run.view_all)"),
    status: str | None = Query(None, description="queued, running, succeeded, failed or cancelled"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: Auth = Depends(require_any(VIEW, EXECUTE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """The member's runs, newest first, without code (6.16)."""
    if all:
        check_permission(auth, VIEW_ALL)
    if status is not None and status not in JOB_STATUSES:
        raise ApiError(400, "validation_error", "Check the highlighted fields.",
                       {"fields": {"status": "Pick queued, running, succeeded, failed or cancelled."}})  # fmt: skip
    items, total = jobs.listing(db, auth.user.id, everyone=all, status=status, page=page, page_size=page_size)
    return ok(items, meta={"page": page, "page_size": page_size, "total": total})


@router.get("/jobs/{job_id}", name="python_lab_job")
def python_lab_job(
    job_id: str,
    include: str | None = Query(None, description="`code` to include the script"),
    auth: Auth = Depends(require_any(VIEW, EXECUTE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """6.7: `code` is null unless `?include=code`; `queue_position` while queued."""
    job = jobs.get_job(db, job_id, auth.user.id, view_all=_view_all(auth))
    return ok(jobs.out(db, job, include_code=include == "code"))


@router.post("/jobs/{job_id}/cancel", name="python_lab_job_cancel")
def python_lab_job_cancel(
    job_id: str, auth: Auth = Depends(require_any(EXECUTE, CANCEL)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Stop (6.8). Own runs need only run.execute; someone else's need run.cancel. 409 `job_finished` once done."""
    job = jobs.get_job(db, job_id, auth.user.id, view_all=_view_all(auth) or auth.can(CANCEL))
    if job.user_id != auth.user.id:
        check_permission(auth, CANCEL)
    else:
        check_permission(auth, EXECUTE)
    return ok(jobs.out(db, jobs.cancel(db, job, auth.user.id)))


@router.get("/jobs/{job_id}/logs", name="python_lab_job_logs")
def python_lab_job_logs(
    job_id: str,
    limit: int = Query(5000, ge=1, le=5000),
    after: int = Query(0, ge=0, description="Lines after this seq (next_after of the last call)"),
    auth: Auth = Depends(require_any(VIEW, EXECUTE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    job = jobs.get_job(db, job_id, auth.user.id, view_all=_view_all(auth))
    return ok(jobs.logs(db, job, after=after, limit=limit))


@router.delete("/jobs/{job_id}", name="python_lab_job_delete")
def python_lab_job_delete(
    job_id: str, auth: Auth = Depends(require(DELETE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """The run, its log lines and its outputs (6.16)."""
    job = jobs.get_job(db, job_id, auth.user.id, view_all=_view_all(auth))
    jobs.delete_job(db, job)
    return ok({"id": job_id, "deleted": True})


# --- Outputs -----------------------------------------------------------------------------------------------------


@router.get("/jobs/{job_id}/artifacts", name="python_lab_job_artifacts")
def python_lab_job_artifacts(
    job_id: str, auth: Auth = Depends(require(ARTIFACT_VIEW)), db: Session = Depends(get_db)
) -> JSONResponse:
    """6.10: the run's outputs in `lab.output` order."""
    job = jobs.get_job(db, job_id, auth.user.id, view_all=_view_all(auth))
    return ok([artifact_files.out(row) for row in jobs.artifacts_of(db, job)])


@router.get("/artifacts/{artifact_id}/data", name="python_lab_artifact_data")
def python_lab_artifact_data(
    artifact_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(c.DATA_PAGE, ge=1, le=c.DATA_PAGE_MAX),
    auth: Auth = Depends(require(ARTIFACT_VIEW)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """6.11: rows of a table output as arrays, NaN as null, `masked_columns` [] in this phase."""
    row = jobs.get_artifact(db, artifact_id, auth.user.id, view_all=_view_all(auth))
    path = artifact_files.file_of(row, clock.now())
    return ok(artifact_files.data_page(row, path, offset, limit))


@router.get("/artifacts/{artifact_id}/download", name="python_lab_artifact_download", response_model=None)
def python_lab_artifact_download(
    artifact_id: str,
    format: str | None = Query(None, description="`parquet` for a table's own file instead of CSV"),
    auth: Auth = Depends(require(ARTIFACT_DOWNLOAD)),
    db: Session = Depends(get_db),
) -> Response:
    """6.17: tables as CSV (`?format=parquet` for the Parquet file), images as PNG, JSON and text as they are, a
    Plotly figure as an HTML page that draws it."""
    row = jobs.get_artifact(db, artifact_id, auth.user.id, view_all=_view_all(auth))
    path = artifact_files.file_of(row, clock.now())
    name = artifact_files.safe_name(row.name)
    if row.kind == "dataframe" and format != "parquet":
        return StreamingResponse(
            artifact_files.csv_lines(path),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
        )
    if row.kind == "plotly":
        page = artifact_files.plotly_page(row.name, path.read_text(encoding="utf-8"))
        return Response(page, media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.html"'})  # fmt: skip
    extension = {"dataframe": "parquet", "image": "png", "json": "json", "text": "txt"}[row.kind]
    return FileResponse(path, media_type=row.mime_type, filename=f"{name}.{extension}")


@router.delete("/artifacts/{artifact_id}", name="python_lab_artifact_delete")
def python_lab_artifact_delete(
    artifact_id: str, auth: Auth = Depends(require(ARTIFACT_DELETE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = jobs.get_artifact(db, artifact_id, auth.user.id, view_all=_view_all(auth))
    artifact_files.delete_files([row])
    db.delete(row)
    db.commit()
    return ok({"id": artifact_id, "deleted": True})
