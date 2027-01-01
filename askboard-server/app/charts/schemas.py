"""Request and reply shapes of the charts API (plan 04 section 6).

Field names follow the replies of 6.1 to 6.13. The config stays an open object: its common keys
are listed in plan 4.2, and each type adds its own (3.13).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# --- Requests ---------------------------------------------------------------------------------------------------


class ChartIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    chart_type: str = Field(max_length=32)
    dataset_id: int
    config: dict[str, Any] = Field(default_factory=dict)
    cache_timeout: int | None = Field(default=None, ge=-1, le=2_592_000)


class ChartPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    chart_type: str | None = Field(default=None, max_length=32)
    dataset_id: int | None = None
    config: dict[str, Any] | None = None
    cache_timeout: int | None = Field(default=None, ge=-1, le=2_592_000)


class DuplicateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=255)


class CertifyIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    note: str | None = Field(default=None, max_length=2000)


class ChartValidateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dataset_id: int
    chart_type: str = Field(max_length=32)
    config: dict[str, Any] = Field(default_factory=dict)


class ChartPreviewIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dataset_id: int
    chart_type: str | None = Field(default=None, max_length=32)
    mode: str = Field(default="aggregate", max_length=16)
    config: dict[str, Any] = Field(default_factory=dict)
    source_limit: int | None = Field(default=None, ge=1)
    row_limit: int | None = Field(default=None, ge=1)
    cache_timeout: int | None = Field(default=None, ge=-1, le=2_592_000)
    force_refresh: bool = False


class DataIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dashboard_filters: list[dict[str, Any]] = Field(default_factory=list)
    include_chart: bool = False
    currency: str | None = Field(
        default=None, description="Show amounts in this currency (wins over the chart's own currencyCode)."
    )
    force_refresh: bool = False
    nodes: dict[str, Any] | None = None


class FormulaCheckIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dataset_id: int
    name: str | None = Field(default=None, max_length=255)
    data_type: str | None = Field(default=None, max_length=32)
    formula: str = Field(default="", max_length=10_000)


class SuggestIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dataset_id: int
    config: dict[str, Any] = Field(default_factory=dict)


# --- Replies ----------------------------------------------------------------------------------------------------


class Freshness(BaseModel):
    seconds: int
    source: str
    label: str


class ChartItem(BaseModel):
    id: int
    name: str
    description: str | None
    chart_type: str
    dataset_id: int
    dataset_name: str | None
    cache_timeout: int | None
    is_certified: bool
    certified_by: int | None
    is_favorite: bool
    dashboards_count: int
    alerts_count: int
    created_by: int | None
    created_at: str
    updated_at: str


class ChartDetail(ChartItem):
    config: dict[str, Any]
    config_version: int
    effective_cache_timeout: int | None
    freshness: Freshness | None
    certification_details: dict[str, Any] | None
    updated_by: int | None


class ChartStats(BaseModel):
    total: int
    mine: int
    favorites: int
    certified: int


class ChartDependencyItem(BaseModel):
    id: int
    name: str
    charts: list[dict[str, Any]] | None = None


class ChartDependencyGroup(BaseModel):
    count: int
    items: list[ChartDependencyItem]


class ChartDependencies(BaseModel):
    dashboards: ChartDependencyGroup
    alerts: ChartDependencyGroup
    workflows: ChartDependencyGroup
    favorites_count: int
    can_delete_without_force: bool


class ChartDeleted(BaseModel):
    id: int
    deleted: bool


class FavoriteOut(BaseModel):
    is_favorite: bool


class Issue(BaseModel):
    path: str
    code: str
    message: str
    severity: str


class ChartValidateOut(BaseModel):
    valid: bool
    issues: list[Issue]
    warnings: list[dict[str, Any]]


class RunSummary(BaseModel):
    source_rows: int
    prepared_rows: int
    returned_rows: int
    mode: str
    cached: bool
    chart_cached: bool
    duration_ms: int
    generated_sql: str
    truncated: bool
    row_limit: int
    engine: str
    computed_at: str
    data_as_of: str | None
    stale: bool
    freshness_seconds: int


class FxInfo(BaseModel):
    """How a reply's money columns were converted (currencies and exchange rates)."""

    model_config = ConfigDict(populate_by_name=True)

    to: str = Field(description="The currency every amount is in now.")
    from_: list[str] = Field(
        alias="from", description="The fixed currencies converted from (each row's own when `per_row`)."
    )
    per_row: bool = Field(description="True when a column takes each row's currency from another column.")
    mode: str = Field(description="row_date (each row at its month's average rate) or latest.")
    as_of: str | None = Field(description="The newest rate used (YYYY-MM-DD).")
    missing: list[str] = Field(description="Codes without a rate: those amounts are empty.")
    note: str = Field(description='One sentence, e.g. "Converted from USD to EUR at each month\'s average rate."')


class CurrencyChoice(BaseModel):
    """A currency a viewer can show a board in."""

    code: str
    name: str
    symbol: str


class ChartPreviewOut(BaseModel):
    rows: list[dict[str, Any]]
    columns: list[str]
    metricFormats: dict[str, str]
    periodToDate: dict[str, Any] | None = Field(
        default=None,
        description="Big Number only: when its latest period is part-way through (data up to 25 December), "
        "`through` (the latest day), `from` and `to` (the same days of the period before, end included) and "
        "`previous` (its value), for a like-for-like comparison. Null otherwise.",
    )
    notAdditive: list[str] = Field(
        default_factory=list,
        description="Measures (reply columns) whose values can't be added across groups: averages, ratios, "
        'distinct counts, smallest and largest values. A chart never sums them into "Other".',
    )
    labels: dict[str, str] = Field(
        description="Reply column name -> the dataset's friendly name (column or metric label). Names without a "
        "label are left out.",
    )
    currency: str | None = Field(
        default=None,
        description="When the dataset's money columns carry a currency: the currency every amount in this reply is "
        "in (converted where needed). Null: nothing is tagged, so amounts are as stored.",
    )
    fx: FxInfo | None = Field(default=None, description="What was converted. Null when nothing needed converting.")
    summary: RunSummary


class DataOut(ChartPreviewOut):
    freshness: Freshness
    chart_type: str
    chart: ChartDetail | None = None


class FormulaCheckOut(BaseModel):
    valid: bool
    kind: str | None = None
    sql: str | None = None
    message: str | None = None


class Suggestion(BaseModel):
    chart_type: str
    score: float
    reason: str


class SuggestOut(BaseModel):
    suggestions: list[Suggestion]


class SlotOut(BaseModel):
    key: str
    path: str
    label: str
    kind: str
    required: bool
    multiple: bool
    message: str | None
    noun: str
    needs: str | None
    role: str | None
    aria: str
    placeholder: str
    helper: str
    helper_filled: str
    max_items: int | None
    mode: str | None
    shown_after: str | None


class ChartTypeOut(BaseModel):
    key: str
    name: str
    category: str
    description: str
    row_limit: int
    batch: str
    slots: list[SlotOut]
    hint: str
    initial: dict[str, Any]
    featured: bool
    query_mode: str
    day_grain: bool
    min_measures: int
    extra_messages: dict[str, str]
