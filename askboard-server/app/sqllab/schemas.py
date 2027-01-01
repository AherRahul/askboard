"""Request and reply shapes of SQL Lab, saved queries and query history (plan 02 section 6).

Field names follow the plan's replies; the additions (`warnings`, `limited_by_workspace`,
`truncated`, the parse error's `line` / `col`) are noted in the plan.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import UtcDatetime

MAX_SQL = 100_000


# --- Requests ---------------------------------------------------------------------------------------------


class RunIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    connection_id: int
    sql: str = Field(max_length=MAX_SQL)
    schema_name: str | None = Field(default=None, alias="schema", max_length=255)
    cache_seconds: int = Field(default=0, ge=0, le=86_400)
    fetch_size: int = Field(default=500, ge=1, le=1000)
    offset: int = Field(default=0, ge=0, le=10_000_000)
    source: str = Field(default="sql_lab", max_length=32)
    record_history: bool = True
    # Phase 11 (6.13): `inline` runs in the request and answers 200 with the rows (SqlInlineOut); `preview` writes
    # no history row. Python Lab's "Preview SQL results" and staging check send both.
    inline: bool = False
    preview: bool = False


class SqlIn(BaseModel):
    """Explain, Format, Download all and Share."""

    model_config = ConfigDict(extra="ignore")

    connection_id: int
    sql: str = Field(max_length=MAX_SQL)
    schema_name: str | None = Field(default=None, alias="schema", max_length=255)


class SavedQueryIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(max_length=255)
    connection_id: int
    schema_name: str | None = Field(default=None, max_length=255)
    sql_text: str = Field(max_length=MAX_SQL)


class SavedQueryPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=255)
    connection_id: int | None = None
    schema_name: str | None = Field(default=None, max_length=255)
    sql_text: str | None = Field(default=None, max_length=MAX_SQL)


# --- Replies -----------------------------------------------------------------------------------------------


class SqlConnectionOut(BaseModel):
    """A source in the SQL editor's list of sources (3.2), with the SQL editor options the page acts on."""

    id: int
    name: str
    db_type: str
    engine: str
    is_file: bool
    cancel_query_on_window_unload: bool
    disable_sql_lab_preview_queries: bool


class ColumnInfo(BaseModel):
    name: str
    type: str


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    columns: list[ColumnInfo]
    logs: list[str]
    error: str | None
    duration_ms: int | None
    row_count: int
    cancel_requested: bool
    has_more: bool
    offset: int
    fetch_size: int
    created_at: UtcDatetime
    started_at: UtcDatetime | None
    finished_at: UtcDatetime | None
    connection_id: int | None
    done: bool
    warnings: list[str]
    limited_by_workspace: bool
    truncated: bool
    history_id: int | None


class SqlInlineOut(BaseModel):
    """`POST /sql/run` with `inline: true` (phase 11 6.13): the rows as objects, no job."""

    rows: list[dict[str, Any]]
    columns: list[ColumnInfo]
    row_count: int
    has_more: bool
    duration_ms: int
    limited_by_workspace: bool


class ResultsOut(BaseModel):
    id: str
    status: str
    columns: list[ColumnInfo]
    rows: list[dict[str, Any]]


class ExplainOut(BaseModel):
    plan: str


class FormatOut(BaseModel):
    sql: str


class LinkOut(BaseModel):
    key: str
    url: str


class LinkDetail(BaseModel):
    connection_id: int
    connection_name: str
    schema_name: str | None = Field(serialization_alias="schema")
    sql: str


class SavedQueryOut(BaseModel):
    id: int
    name: str
    connection_id: int
    connection_name: str
    schema_name: str | None
    created_by: int | None
    created_by_name: str
    updated_by: int | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    sql_text: str


class SavedQueryItem(BaseModel):
    """A row of the list: `sql_preview` (the first 500 characters) instead of the SQL."""

    id: int
    name: str
    connection_id: int
    connection_name: str
    schema_name: str | None
    created_by: int | None
    created_by_name: str
    created_at: UtcDatetime
    updated_at: UtcDatetime
    sql_preview: str


class HistoryOut(BaseModel):
    id: int
    user_id: int | None
    user_name: str
    user_email: str
    connection_id: int | None
    connection_name: str
    schema_name: str | None
    sql_text: str
    status: str
    duration_ms: int | None
    row_count: int
    error_message: str | None
    source: str
    created_at: UtcDatetime


class HistoryMeta(BaseModel):
    page: int
    page_size: int
    total: int
    can_read_all: bool
    retention_days: int


class HistoryPage(BaseModel):
    success: bool = True
    data: list[HistoryOut]
    meta: HistoryMeta


class HistorySummary(BaseModel):
    total_24h: int
    avg_duration_ms_24h: int
    failure_rate_24h: float


class HistoryUser(BaseModel):
    id: int
    name: str
    email: str


class Deleted(BaseModel):
    id: int
    deleted: bool
