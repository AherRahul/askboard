"""The Databases page's API (plan 01 section 6): connection types, connections, tests, uploads, metadata.

Permissions: `databases.read` to see connections, test saved ones and read their metadata (SQL Lab's
`sqllab.execute` also reads metadata); `databases.manage` to connect, edit, duplicate and delete.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.config import get_settings
from app.connections import metadata, registry, service
from app.connections.config import FormErrors, json_object
from app.connections.schemas import (
    ColumnOut,
    ConnectionDetail,
    ConnectionOut,
    ConnectionTypeOut,
    DeletedOut,
    DependenciesOut,
    HealthEntry,
    ReplaceFileOut,
    TableOut,
    TestResultOut,
)
from app.core import ratelimit
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, forbidden, not_found, ok, validation_error
from app.governance import reach
from app.models import Connection
from app.plans.service import require_plan_feature

router = APIRouter(tags=["connections"], responses=ERROR_RESPONSES)

READ = "databases.read"
MANAGE = "databases.manage"


def _get_row(db: Session, connection_id: int) -> Connection:
    """A connection in the person's reach: outside their role's scopes it answers 404, like a missing one."""
    row = service.get_row(db, connection_id=connection_id)
    if not reach.in_reach(db, "database", row.id, row.created_by):
        raise not_found()
    return row


def require_any(*permissions: str) -> Callable[[Auth], Auth]:
    def check(auth: Auth = Depends(workspace_auth)) -> Auth:
        if not any(auth.can(p) for p in permissions):
            raise forbidden()
        return auth

    return check


class ConnectionForm(BaseModel):
    """The connector form (6.3). Loose on purpose: the registry checks each field with the plan's messages."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    db_type: str | None = None
    host: str | None = None
    port: int | str | None = None
    database_name: str | None = None
    username: str | None = None
    password: str | None = None
    options: dict[str, Any] | None = None
    secrets: dict[str, Any] | None = None
    tls_enabled: bool | None = None
    tls_mode: str | None = None
    metadata_json: dict[str, Any] | None = None
    extra_json: dict[str, Any] | None = None
    secure_extra: dict[str, Any] | str | None = None
    test_token: str | None = None
    connection_id: int | None = None

    def body(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


def _form(call: Callable[[], Any]) -> Any:
    """Run a service call, turning field errors into the 400 validation envelope."""
    try:
        return call()
    except FormErrors as errors:
        raise errors.as_api_error() from errors


def _size(upload: UploadFile) -> int | None:
    return upload.size


# --- Types and the list -------------------------------------------------------------------------------


@router.get("/connections/types", name="connection_types", response_model=Envelope[list[ConnectionTypeOut]])
def connection_types(_: Auth = Depends(require(READ))) -> JSONResponse:
    return ok(registry.public_types(get_settings().later_connectors_visible))


@router.get("/connections", name="connections_list", response_model=PagedEnvelope[ConnectionOut])
def connections_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=100),
    search: str = "",
    group: str | None = None,
    sort: str = "name",
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if sort not in service.SORTS:
        raise validation_error({"sort": f"Sort by one of: {', '.join(service.SORTS)}."})
    if group is not None and group not in service.GROUPS:
        raise validation_error({"group": f"Filter by one of: {', '.join(service.GROUPS)}."})
    rows, total = service.list_rows(
        db, search=search, group=group, sort=sort, page=page, page_size=page_size, limit=reach.limit(db, "database")
    )
    return ok(service.list_out(db, rows), meta={"page": page, "page_size": page_size, "total": total})


# --- Create, test, upload --------------------------------------------------------------------------------


@router.post("/connections", name="connections_create", response_model=Envelope[ConnectionDetail], status_code=201)
def connections_create(
    form: ConnectionForm, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _form(lambda: service.create(db, auth.org_id, auth.user.id, form.body()))
    return ok(service.detail(db, row, can_manage=True), status_code=201)


@router.post("/connections/test", name="connections_test_form", response_model=Envelope[TestResultOut])
def connections_test_form(
    form: ConnectionForm, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    ratelimit.hit("connection_test", str(auth.user.id))
    return ok(_form(lambda: service.test_form(db, auth.org_id, auth.user.id, form.body())))


# File uploads need the plan's `service.file_uploads` (phase 12); uploaded connections already made keep working.
UPLOADS = [Depends(require_plan_feature("service.file_uploads"))]


@router.post(
    "/connections/test/upload",
    name="connections_test_upload",
    response_model=Envelope[TestResultOut],
    dependencies=UPLOADS,
)
def connections_test_upload(
    file: UploadFile = File(...),
    db_type: str = Form(...),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    ratelimit.hit("connection_test", str(auth.user.id))
    result = _form(
        lambda: service.test_upload(
            db, auth.org_id, auth.user.id, db_type=db_type, stream=file.file, file_name=file.filename or "",
            declared_size=_size(file),
        )
    )  # fmt: skip
    return ok(result)


@router.post(
    "/connections/upload",
    name="connections_upload",
    response_model=Envelope[ConnectionDetail],
    status_code=201,
    dependencies=UPLOADS,
)
def connections_upload(
    file: UploadFile = File(...),
    name: str = Form(""),
    db_type: str = Form(...),
    metadata_json: str | None = Form(None),
    extra_json: str | None = Form(None),
    secure_extra: str | None = Form(None),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    fields: dict[str, str] = {}
    metadata_values = json_object(metadata_json, fields, "metadata_json")
    extra_values = json_object(extra_json, fields, "extra_json")
    if fields:
        raise validation_error(fields)
    row = _form(
        lambda: service.create_from_upload(
            db,
            auth.org_id,
            auth.user.id,
            name=name,
            db_type=db_type,
            stream=file.file,
            file_name=file.filename or "",
            declared_size=_size(file),
            metadata_json=metadata_values,
            extra_json=extra_values,
            secure_extra=secure_extra,
        )
    )
    return ok(service.detail(db, row, can_manage=True), status_code=201)


# --- One connection ---------------------------------------------------------------------------------------


@router.get("/connections/{connection_id}", name="connections_get", response_model=Envelope[ConnectionDetail])
def connections_get(
    connection_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _get_row(db, connection_id=connection_id)
    return ok(service.detail(db, row, can_manage=auth.can(MANAGE)))


@router.patch("/connections/{connection_id}", name="connections_update", response_model=Envelope[ConnectionDetail])
def connections_update(
    connection_id: int, form: ConnectionForm, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _get_row(db, connection_id=connection_id)
    body = form.body()
    body.pop("db_type", None)
    row = _form(lambda: service.update(db, row, auth.user.id, body))
    return ok(service.detail(db, row, can_manage=True))


@router.post(
    "/connections/{connection_id}/upload",
    name="connections_replace_file",
    response_model=Envelope[ReplaceFileOut],
    dependencies=UPLOADS,
)
def connections_replace_file(
    connection_id: int,
    file: UploadFile = File(...),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _get_row(db, connection_id=connection_id)
    changes = service.replace_file(
        db, row, auth.user.id, stream=file.file, file_name=file.filename or "", declared_size=_size(file)
    )
    return ok({"connection": service.detail(db, row, can_manage=True), "column_changes": changes})


@router.post("/connections/{connection_id}/test", name="connections_test_saved", response_model=Envelope[TestResultOut])
def connections_test_saved(
    connection_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    ratelimit.hit("connection_test", str(auth.user.id))
    row = _get_row(db, connection_id=connection_id)
    outcome = service.test_saved(db, row, auth.user.id)
    connection = service.list_out(db, [row])[0]
    return ok(service.result_out(outcome, None, connection))


@router.post(
    "/connections/{connection_id}/duplicate",
    name="connections_duplicate",
    response_model=Envelope[ConnectionDetail],
    status_code=201,
)
def connections_duplicate(
    connection_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _get_row(db, connection_id=connection_id)
    copy = service.duplicate(db, row, auth.user.id)
    return ok(service.detail(db, copy, can_manage=True), status_code=201)


@router.get(
    "/connections/{connection_id}/dependencies",
    name="connections_dependencies",
    response_model=Envelope[DependenciesOut],
)
def connections_dependencies(
    connection_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.dependencies(db, _get_row(db, connection_id)))


@router.delete("/connections/{connection_id}", name="connections_delete", response_model=Envelope[DeletedOut])
def connections_delete(
    connection_id: int, force: bool = False, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _get_row(db, connection_id=connection_id)
    service.delete(db, row, force)
    return ok({"id": connection_id, "deleted": True})


@router.get(
    "/connections/{connection_id}/health", name="connections_health", response_model=Envelope[list[HealthEntry]]
)
def connections_health(
    connection_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    tests = service.health(db, _get_row(db, connection_id))
    return ok([HealthEntry.model_validate(t, from_attributes=True) for t in tests])


# --- Metadata ------------------------------------------------------------------------------------------------

METADATA_READERS = require_any(READ, "sqllab.execute")


@router.get("/connections/{connection_id}/schemas", name="connections_schemas", response_model=Envelope[list[str]])
def connections_schemas(
    connection_id: int, refresh: bool = False, _: Auth = Depends(METADATA_READERS), db: Session = Depends(get_db)
) -> JSONResponse:
    cfg = service.config_from_row(db, _get_row(db, connection_id))
    names, default = metadata.schemas(cfg, refresh)
    return ok(names, meta={"default_schema": default})


@router.get("/connections/{connection_id}/tables", name="connections_tables", response_model=Envelope[list[TableOut]])
def connections_tables(
    connection_id: int,
    schema: str = Query(..., min_length=1),
    refresh: bool = False,
    _: Auth = Depends(METADATA_READERS),
    db: Session = Depends(get_db),
) -> JSONResponse:
    cfg = service.config_from_row(db, _get_row(db, connection_id))
    return ok(metadata.tables(cfg, schema, refresh))


@router.get(
    "/connections/{connection_id}/columns", name="connections_columns", response_model=Envelope[list[ColumnOut]]
)
def connections_columns(
    connection_id: int,
    schema: str = Query(..., min_length=1),
    table: str = Query(..., min_length=1),
    refresh: bool = False,
    _: Auth = Depends(METADATA_READERS),
    db: Session = Depends(get_db),
) -> JSONResponse:
    cfg = service.config_from_row(db, _get_row(db, connection_id))
    return ok(metadata.columns(cfg, schema, table, refresh))


# Documents for Insight AI (`/documents/...`) are served by app/api/documents.py (phase 13 part B).
