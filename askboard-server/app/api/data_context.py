"""Data Context (plan 08, 6.10): what Insight AI knows about each table, edited by people.

Read with `databases.read`; Read Columns & Sample Values and Save Changes need `databases.manage`.
Connections outside the member's reach answer 404, like missing ones. The service is `app/ai/context.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.ai import context
from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, Envelope, ok
from app.schemas import UtcDatetime

router = APIRouter(tags=["data glossary"], responses=ERROR_RESPONSES)


# --- Shapes (names prefixed: schema names are unique across the whole server) ---------------------------------


class DataContextReadinessOut(BaseModel):
    total: int
    described: int
    percent: int
    need_context: int
    level: str  # needs_context, partially_grounded, production_ready


class DataContextTableItem(BaseModel):
    table: str
    schema_name: str | None = Field(alias="schema")
    type: str
    described: bool
    description: str | None
    columns_read: bool
    documented_columns: int
    total_columns: int


class DataContextTablesOut(BaseModel):
    schemas: list[str]
    default_schema: str | None
    tables: list[DataContextTableItem]
    readiness: DataContextReadinessOut


class DataContextColumnOut(BaseModel):
    name: str
    type: str
    nullable: bool | None
    label: str | None
    description: str | None
    is_pii: bool
    values: list[Any] | None
    distinct_values: int | None
    documented: bool


class DataContextTableOut(BaseModel):
    table: str
    schema_name: str | None = Field(alias="schema")
    description: str | None
    columns: list[DataContextColumnOut]
    documented_columns: int
    columns_read_at: UtcDatetime | None
    sampled: int | None
    connection_id: int
    connection_name: str


class DataContextSyncOut(BaseModel):
    columns: int
    sampled: int


class DataContextColumnIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    label: str | None = None
    description: str | None = None


class DataContextSaveIn(BaseModel):
    """Save Changes: the description and the columns' labels and meanings. Lengths are checked by the service
    with the plan's messages."""

    model_config = ConfigDict(extra="ignore")

    schema_name: str | None = Field(default=None, alias="schema", max_length=200)
    description: str | None = None
    columns: list[DataContextColumnIn] = Field(default_factory=list, max_length=2000)


# --- Routes ---------------------------------------------------------------------------------------------------


@router.get(
    "/connections/{connection_id}/context/tables",
    name="data_context_tables",
    response_model=Envelope[DataContextTablesOut],
)
def data_context_tables(
    connection_id: int, auth: Auth = Depends(require(context.READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(DataContextTablesOut.model_validate(context.tables_out(db, auth, connection_id)))


@router.get(
    "/connections/{connection_id}/context/tables/{table}",
    name="data_context_table",
    response_model=Envelope[DataContextTableOut],
)
def data_context_table(
    connection_id: int,
    table: str,
    schema: str | None = Query(None),
    auth: Auth = Depends(require(context.READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return ok(DataContextTableOut.model_validate(context.table_detail(db, auth, connection_id, table, schema)))


@router.post(
    "/connections/{connection_id}/context/tables/{table}/sync",
    name="data_context_sync",
    response_model=Envelope[DataContextSyncOut],
)
def data_context_sync(
    connection_id: int,
    table: str,
    schema: str | None = Query(None),
    auth: Auth = Depends(require(context.MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return ok(context.sync(db, auth, connection_id, table, schema))


@router.put(
    "/connections/{connection_id}/context/tables/{table}",
    name="data_context_save",
    response_model=Envelope[DataContextTableOut],
)
def data_context_save(
    connection_id: int,
    table: str,
    body: DataContextSaveIn,
    schema: str | None = Query(None),
    auth: Auth = Depends(require(context.MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    payload = body.model_dump(exclude_unset=True, by_alias=True)
    payload["columns"] = [c.model_dump(exclude_unset=True) for c in body.columns]
    # The query string's `?schema=` and the body's `schema` mean the same; the body wins when both are given.
    wanted = body.schema_name if "schema_name" in body.model_fields_set else schema
    return ok(DataContextTableOut.model_validate(context.save(db, auth, connection_id, table, wanted, payload)))
