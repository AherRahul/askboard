"""Workflows API (plan 10 section 6.3).

Read with `workflows.read`; build, publish, schedule, run and delete with `workflows.manage`. A dry run needs only
`workflows.read` (3.17: without manage only "Runs" and "Dry run" are shown). Every call answers 403
`feature_disabled` while the workspace's Workflows switch is off (phase 07). Another workspace's workflow is 404.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, ApiError, forbidden, ok, validation_error
from app.models import Workflow
from app.workflows import catalog, columns, engine, graph, rights, runs, service, uploads, validation

router = APIRouter(prefix="/workflows", tags=["workflows"], responses=ERROR_RESPONSES)

READ = "workflows.read"
MANAGE = "workflows.manage"
Payload = dict[str, Any]


def _row(db: Session, workflow_id: int) -> Workflow:
    return service.get_row(db, workflow_id)


def _object(body: Any) -> Payload:
    if body is None:
        return {}
    if not isinstance(body, dict):
        raise validation_error({"body": "Send a JSON object."})
    return body


# --- The palette, stats, list -------------------------------------------------------------------------------------


@router.get("/catalog", name="workflows_catalog")
def workflows_catalog(_: Auth = Depends(require(READ))) -> JSONResponse:
    """The 17 step types (3.21 to 3.27) with their fields; `meta` has what every node shares."""
    return ok(catalog.as_json(), meta=catalog.meta())


@router.get("/stats", name="workflows_stats")
def workflows_stats(_: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.stats(db))


@router.get("", name="workflows_list")
def workflows_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None, description="draft, ready, paused, scheduled or failed (the pills)"),
    q: str | None = Query(None, description="Matches the name, description and step names"),
    sort: str | None = Query(None, description="-updated_at (default), name, -last_run_at, next_run_at"),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    items, total = service.listing(db, status=status, q=q, sort=sort, page=page, page_size=page_size)
    return ok(items, meta={"page": page, "page_size": page_size, "total": total})


@router.post("", name="workflows_create", status_code=201)
def workflows_create(
    body: Payload = Body(default_factory=dict), auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Create, or import the JSON of "Export as JSON" (connections and datasets not in this workspace are cleared)."""
    row = service.create(db, auth.org_id, auth.user.id, _object(body))
    return ok(service.out(row), status_code=201)


@router.post("/validate", name="workflows_validate_unsaved")
def workflows_validate_unsaved(
    body: Payload = Body(default_factory=dict), auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    body = _object(body)
    nodes = graph.clean_nodes(body.get("nodes"))
    edges = graph.clean_edges(body.get("edges"), nodes)
    return ok(validation.validate(db, nodes, edges, who=rights.Who(auth=auth)))


# --- One workflow ------------------------------------------------------------------------------------------------


@router.get("/{workflow_id}", name="workflows_get")
def workflows_get(workflow_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.out(_row(db, workflow_id)))


@router.put("/{workflow_id}", name="workflows_update")
def workflows_update(
    workflow_id: int,
    body: Payload = Body(default_factory=dict),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = service.update(db, _row(db, workflow_id), auth.user.id, _object(body))
    return ok(service.out(row))


@router.delete("/{workflow_id}", name="workflows_delete")
def workflows_delete(
    workflow_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _row(db, workflow_id)
    service.delete_workflow(db, row, auth.user.id)
    return ok({"id": workflow_id, "deleted": True})


@router.post("/{workflow_id}/validate", name="workflows_validate")
def workflows_validate(
    workflow_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _row(db, workflow_id)
    return ok(validation.validate(db, row.nodes or [], row.edges or [], who=rights.Who(auth=auth), workflow=row))


@router.post("/{workflow_id}/publish", name="workflows_publish")
def workflows_publish(
    workflow_id: int,
    body: Payload = Body(default_factory=dict),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Validates first (400 with `details.issues`); 409 `approval_required` for an AI-made automation that sends
    or writes, unless `{"approve": true}` (the person confirmed its outputs)."""
    row = _row(db, workflow_id)
    checked = validation.validate(db, row.nodes or [], row.edges or [], who=rights.Who(auth=auth), workflow=row)
    approve = _object(body).get("approve") is True
    return ok(service.out(service.publish(db, row, auth.user.id, checked, approve=approve)))


@router.post("/{workflow_id}/unpublish", name="workflows_unpublish")
def workflows_unpublish(
    workflow_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.out(service.unpublish(db, _row(db, workflow_id), auth.user.id)))


@router.post("/{workflow_id}/pause", name="workflows_pause")
def workflows_pause(
    workflow_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.out(service.pause(db, _row(db, workflow_id), auth.user.id)))


@router.post("/{workflow_id}/resume", name="workflows_resume")
def workflows_resume(
    workflow_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.out(service.resume(db, _row(db, workflow_id), auth.user.id)))


@router.put("/{workflow_id}/schedule", name="workflows_schedule")
def workflows_schedule(
    workflow_id: int,
    body: Payload = Body(default_factory=dict),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """`{"enabled": true, "schedule": "0 2 * * *" or "every day at 2am", "timezone": "UTC"}`."""
    return ok(service.out(service.set_schedule(db, _row(db, workflow_id), auth.user.id, _object(body))))


@router.post("/{workflow_id}/columns", name="workflows_columns")
def workflows_columns(
    workflow_id: int,
    body: Payload = Body(default_factory=dict),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """The columns arriving at `node_id`, for the graph sent (or the saved one)."""
    row = _row(db, workflow_id)
    body = _object(body)
    node_id = str(body.get("node_id") or "")
    if not node_id:
        raise validation_error({"node_id": "This field is required."})
    nodes = graph.clean_nodes(body["nodes"]) if "nodes" in body else list(row.nodes or [])
    edges = graph.clean_edges(body["edges"], nodes) if "edges" in body else list(row.edges or [])
    return ok(columns.resolve(db, row, rights.Who(auth=auth), nodes, edges, node_id))


@router.post("/{workflow_id}/files", name="workflows_files", status_code=201)
def workflows_files(
    workflow_id: int,
    file: UploadFile = File(...),
    node_id: str = Form(""),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """A file for an Upload step: 201 `{"file_id", "file_name", "size_bytes", "columns"}`; 413 above 100 MB."""
    row = _row(db, workflow_id)
    found = uploads.upload(db, row, auth.user.id, node_id=node_id, file_name=file.filename or "",
                           content_type=file.content_type, stream=file.file, declared=file.size)  # fmt: skip
    return ok(found, status_code=201)


@router.post("/{workflow_id}/state/reset", name="workflows_reset_state")
def workflows_reset_state(
    workflow_id: int,
    body: Payload = Body(default_factory=dict),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """ "Reset incremental state" of a Database step (or every step when `node_id` is left out)."""
    row = _row(db, workflow_id)
    node_id = _object(body).get("node_id")
    return ok({"reset": service.reset_state(db, row, str(node_id) if node_id else None)})


@router.post("/{workflow_id}/duplicate", name="workflows_duplicate", status_code=201)
def workflows_duplicate(
    workflow_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.out(service.duplicate(db, _row(db, workflow_id), auth.user.id)), status_code=201)


@router.get("/{workflow_id}/export", name="workflows_export")
def workflows_export(workflow_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> Response:
    """`{name}.workflow.json`: name, description, settings, nodes, edges (no organization, secrets or files)."""
    row = _row(db, workflow_id)
    content = json.dumps(service.export(row), indent=2, default=str)
    disposition = f'attachment; filename="{service.export_name(row)}"'
    return Response(content, media_type="application/json",
                    headers={"Content-Disposition": disposition, "Cache-Control": "no-store"})  # fmt: skip


# --- Runs ----------------------------------------------------------------------------------------------------------


@router.post("/{workflow_id}/run", name="workflows_run", status_code=202)
def workflows_run(
    workflow_id: int,
    body: Payload = Body(default_factory=dict),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """`{"dry_run": false}` -> 202 `{"run_id", "number", "status"}`. A real run needs `workflows.manage`."""
    dry_run = _object(body).get("dry_run") is True
    if not dry_run and not auth.can(MANAGE):
        raise forbidden()
    row = _row(db, workflow_id)
    checked = validation.validate(db, row.nodes or [], row.edges or [], who=rights.Who(auth=auth), workflow=row)
    if not checked["valid"]:
        raise ApiError(400, "validation_error", checked["issues"][0]["message"],
                       {"issues": checked["issues"], "warnings": checked["warnings"]})  # fmt: skip
    run = engine.start_run(db, row, user_id=auth.user.id, trigger="manual", dry_run=dry_run)
    return ok({"run_id": run.id, "number": run.number, "status": run.status}, status_code=202)


@router.get("/{workflow_id}/runs", name="workflows_runs")
def workflows_runs(
    workflow_id: int,
    limit: int = Query(20, ge=1, le=100),
    cursor: int | None = Query(None, ge=1),
    q: str | None = Query(None, description="A status or trigger word"),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    items, meta = runs.listing(db, _row(db, workflow_id), limit=limit, cursor=cursor, q=q)
    return ok(items, meta=meta)


@router.get("/{workflow_id}/runs/{run_id}", name="workflows_run_get")
def workflows_run_get(
    workflow_id: int,
    run_id: int,
    include: str | None = Query(None, description="`sample` adds each step's first 100 rows"),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _row(db, workflow_id)
    run = runs.get_run(db, row, run_id)
    return ok(runs.detail(db, row, run, with_sample="sample" in (include or "").split(",")))


@router.post("/{workflow_id}/runs/{run_id}/cancel", name="workflows_run_cancel", status_code=202)
def workflows_run_cancel(
    workflow_id: int, run_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    """202 `{"status": "cancelling"}` (or `cancelled` for a run that hadn't started). Anyone who may run it; a dry
    run also by the person who started it."""
    row = _row(db, workflow_id)
    run = runs.get_run(db, row, run_id)
    if not auth.can(MANAGE) and not (run.is_dry_run and run.started_by == auth.user.id):
        raise forbidden()
    run = engine.cancel(db, run)
    return ok({"run_id": run.id, "status": run.status}, status_code=202)
