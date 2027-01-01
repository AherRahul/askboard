"""Request and reply shapes of the datasets API (plan 03 section 6).

Field names follow the replies of 6.1 to 6.17; additions are noted in the plan.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import UtcDatetime

MAX_SQL = 100_000
SourceType = Literal["table", "sql"]
QueryMode = Literal["direct_query", "import"]
RefreshSchedule = Literal["manual", "hourly", "daily", "weekly"]


# --- Requests ---------------------------------------------------------------------------------------------------


class ScheduleIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: RefreshSchedule | None = None
    every: int | None = Field(default=None, ge=1, le=7)
    unit: str | None = Field(default=None, max_length=16)
    time: str | None = Field(default=None, pattern=r"^\d{1,2}:\d{2}$")
    expression: str | None = Field(default=None, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)


class DatasetIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    connection_id: int
    source_type: SourceType = "sql"
    schema_name: str | None = Field(default=None, max_length=255)
    table_name: str | None = Field(default=None, max_length=255)
    sql_text: str | None = Field(default=None, max_length=MAX_SQL)
    query_mode: QueryMode = "direct_query"
    cache_timeout: int | None = Field(default=None, ge=0, le=86_400)
    refresh_schedule: RefreshSchedule | None = None
    schedule: ScheduleIn | None = None
    import_incremental_key: str | None = Field(default=None, max_length=255)
    import_key_columns: list[str] | None = None
    import_partition_column: str | None = Field(default=None, max_length=255)
    extra_json: dict[str, Any] | None = None


class DatasetPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    sql_text: str | None = Field(default=None, max_length=MAX_SQL)
    query_mode: QueryMode | None = None
    cache_timeout: int | None = Field(default=None, ge=0, le=86_400)
    refresh_schedule: RefreshSchedule | None = None
    schedule: ScheduleIn | None = None
    import_incremental_key: str | None = Field(default=None, max_length=255)
    import_key_columns: list[str] | None = None
    import_partition_column: str | None = Field(default=None, max_length=255)
    autocomplete_filters: bool | None = None
    autocomplete_query_predicate: str | None = Field(default=None, max_length=10_000)
    extra_json: dict[str, Any] | None = None
    confirm_breaking: bool = False


class ColumnIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: str = Field(max_length=255)
    expression: str = Field(max_length=10_000)
    description: str | None = Field(default=None, max_length=5000)


class ColumnPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    expression: str | None = Field(default=None, max_length=10_000)
    is_dimension: bool | None = None
    is_temporal: bool | None = None
    is_filterable: bool | None = None
    is_categorical: bool | None = None
    is_pii: bool | None = None
    pii_type: str | None = Field(default=None, max_length=32)
    default_datetime: bool | None = None
    # A money column's currency: one code for every row, or the column holding each row's code ("" clears).
    currency_code: str | None = Field(default=None, max_length=3)
    currency_column: str | None = Field(default=None, max_length=255)


class SyncIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dry_run: bool = False
    confirm_breaking: bool = False


class MetricIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    metric_name: str = Field(default="new_metric", max_length=255)
    label: str = Field(default="COUNT(*)", max_length=255)
    expression: str = Field(default="COUNT(*)", max_length=10_000)
    description: str | None = Field(default=None, max_length=5000)
    format_pattern: str | None = Field(default=None, max_length=64)
    metric_type: str = Field(default="custom", max_length=32)
    is_active: bool = True


class MetricPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    metric_name: str | None = Field(default=None, max_length=255)
    label: str | None = Field(default=None, max_length=255)
    expression: str | None = Field(default=None, max_length=10_000)
    description: str | None = Field(default=None, max_length=5000)
    format_pattern: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class RefreshIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    strategy: Literal["auto", "full"] = "auto"


class ValidateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    connection_id: int
    schema_name: str | None = Field(default=None, max_length=255)
    table_name: str | None = Field(default=None, max_length=255)
    sql_text: str | None = Field(default=None, max_length=MAX_SQL)
    import_incremental_key: str | None = Field(default=None, max_length=255)
    import_partition_column: str | None = Field(default=None, max_length=255)


# --- Replies -----------------------------------------------------------------------------------------------------


class DatasetStatsOut(BaseModel):
    total: int
    table: int
    sql: int
    import_: int = Field(serialization_alias="import", validation_alias="import")

    model_config = ConfigDict(populate_by_name=True)


class Freshness(BaseModel):
    seconds: int
    source: str  # chart, dataset or workspace
    label: str


class ScheduleOut(BaseModel):
    type: str
    every: int | None = None
    unit: str | None = None
    time: str | None = None
    expression: str | None = None
    timezone: str = "UTC"


class ImportOut(BaseModel):
    id: int
    status: str
    trigger: str
    strategy: str
    row_count: int
    rows_added: int
    byte_size: int
    error: str | None = None
    schema_drift: list[Any] = []
    created_at: UtcDatetime
    started_at: UtcDatetime | None = None
    finished_at: UtcDatetime | None = None


class DatasetItem(BaseModel):
    id: int
    name: str
    description: str | None
    connection_id: int | None
    database_id: int | None
    connection_name: str | None
    connection_status: str | None
    connection_db_type: str | None = None
    source_type: str
    schema_name: str | None
    table_name: str | None
    sql_text: str | None
    query_mode: str
    refresh_schedule: str
    schedule: ScheduleOut
    last_refreshed_at: UtcDatetime | None
    cache_timeout: int | None
    column_count: int
    charts_count: int
    created_at: UtcDatetime
    created_by: int | None
    updated_at: UtcDatetime
    import_status: str | None
    import_error: str | None
    imported_at: UtcDatetime | None
    imported_row_count: int
    imported_bytes: int
    import_schema_drift: list[Any]
    import_incremental_key: str | None
    import_key_columns: list[str] | None
    import_partition_column: str | None
    default_url: str | None
    autocomplete_filters: bool
    autocomplete_query_predicate: str | None
    hours_offset: int
    template_params: dict[str, Any] | None
    normalize_columns: bool
    always_filter_main_datetime: bool
    freshness: Freshness
    certification: str


class DatasetDetail(DatasetItem):
    next_refresh_at: UtcDatetime | None
    incremental_key: str | None
    key_columns: list[str] | None
    extra_json: dict[str, Any]
    columns: None = None
    metrics: None = None
    relationships: None = None
    latest_import: ImportOut | None
    updated_by: int | None
    workspace_freshness_seconds: int
    version: int
    import_id: int | None = None
    used_by_count: int = 0
    sync: dict[str, Any] | None = None


class DatasetColumnOut(BaseModel):
    id: int
    dataset_id: int
    column_name: str
    position: int
    data_type: str
    source_data_type: str | None
    is_nullable: bool
    is_calculated: bool
    expression: str | None
    is_dimension: bool
    is_temporal: bool
    is_filterable: bool
    label: str | None
    description: str | None
    distinct_count: int | None
    null_count: int | None
    is_categorical: bool
    sample_values: list[Any] | None
    stats_json: dict[str, Any] | None
    is_pii: bool
    pii_type: str | None
    default_datetime: bool | None
    currency_code: str | None = None
    currency_column: str | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    protected_by: list[dict[str, Any]] = []
    formula_error: str | None = None


class MetricOut(BaseModel):
    id: int
    dataset_id: int
    metric_name: str
    label: str
    expression: str
    metric_type: str
    description: str | None
    format_pattern: str | None
    is_active: bool
    created_at: UtcDatetime
    updated_at: UtcDatetime


class SyncReport(BaseModel):
    dry_run: bool
    added: list[dict[str, Any]]
    removed: list[dict[str, Any]]
    type_changed: list[dict[str, Any]]
    used_by_charts: list[dict[str, Any]]
    calculated_columns: list[dict[str, Any]]
    security_policies: list[dict[str, Any]]
    dashboards: list[dict[str, Any]]
    breaking: bool
    applied: bool = True


class DatasetDependencyGroup(BaseModel):
    count: int
    items: list[dict[str, Any]]


class Dependencies(BaseModel):
    charts: DatasetDependencyGroup
    dashboards: DatasetDependencyGroup
    alerts: DatasetDependencyGroup
    workflows: DatasetDependencyGroup
    security_policies: DatasetDependencyGroup
    verified_queries: DatasetDependencyGroup
    relationships: DatasetDependencyGroup
    can_delete: bool
    can_delete_with_force: bool
    can_delete_with_cascade: bool


class PreviewColumn(BaseModel):
    name: str
    data_type: str
    masked: bool = False


class PreviewOut(BaseModel):
    columns: list[PreviewColumn]
    rows: list[list[Any]]
    row_count: int
    has_more: bool
    duration_ms: int
    engine: str
    cached: bool = False


class ValidateColumn(BaseModel):
    name: str
    data_type: str


class ValidateError(BaseModel):
    code: str
    message: str
    line: int | None = None
    col: int | None = None


class ValidateOut(BaseModel):
    valid: bool
    columns: list[ValidateColumn] = []
    suggested_name: str | None = None
    error: ValidateError | None = None


class DatasetRefreshOut(BaseModel):
    import_id: int
    status: str


class DatasetDeleted(BaseModel):
    id: int
    deleted: bool
    charts_deleted: int = 0


class Deleted(BaseModel):
    id: int
    deleted: bool
