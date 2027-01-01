"""Request and reply shapes of the dashboards API (plan 05 section 6).

Field names follow the replies of 6.1 to 6.12. Class names carry a Dashboard prefix so FastAPI never
has to rename a clash with another module's schema in the OpenAPI document.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.charts.schemas import CurrencyChoice, Freshness, FxInfo, RunSummary

# --- Requests ---------------------------------------------------------------------------------------------------


class DashboardCreateIn(BaseModel):
    name: str | None = Field(None, description="Left out: the first free 'Untitled board', '... 2' and so on.")
    description: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    refresh_schedule: dict[str, Any] | None = None


class DashboardTabIn(BaseModel):
    key: str = Field(..., max_length=16)
    name: str = Field(..., max_length=40)


class DashboardItemIn(BaseModel):
    item_key: str | None = Field(None, max_length=16, description="Left out on a new tile: the server makes one.")
    tab: str | None = Field(None, max_length=16, description="Tab key; null = the first tab.")
    kind: str = "chart"
    ref_id: int | None = Field(None, description="The chart of a chart tile (the name the save call uses).")
    chart_id: int | None = Field(None, description="The same as ref_id.")
    title_override: str | None = None
    x: int
    y: int
    w: int
    h: int
    config: dict[str, Any] = Field(default_factory=dict)


class DashboardFilterIn(BaseModel):
    key: str | None = Field(None, max_length=64, description="Left out: made from the column name.")
    name: str = Field(..., max_length=60)
    kind: str = "multi_value"
    ui_type: str | None = None
    dataset_id: int
    column: str
    default: Any = None
    required: bool = False
    hidden: bool = False
    locked: bool = False
    editable: bool = True
    options: list[Any] = Field(default_factory=list)
    searchable: bool = True
    dependency: str | None = None
    targets: list[str] = Field(default_factory=list, description="Tile keys; empty = every tile with the column.")
    applies_to: str = "dashboard"


class DashboardDocumentIn(BaseModel):
    base_version: int = Field(..., description="The version the editor loaded; a newer one gives 409.")
    name: str
    description: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    tabs: list[DashboardTabIn] = Field(default_factory=list)
    layout_items: list[DashboardItemIn] = Field(default_factory=list)
    filters: list[DashboardFilterIn] = Field(default_factory=list)
    publish: bool | None = Field(
        None, description="True publishes this save; otherwise readers keep seeing the published version."
    )


class DashboardPatchIn(BaseModel):
    version: int | None = Field(None, description="The version the client saw; a newer one gives 409.")
    settings: dict[str, Any] | None = Field(
        None, description="The publish call: settings.lifecycle.publishState 'published' or 'draft-only'."
    )
    publish: bool | None = None
    is_archived: bool | None = None


class DashboardDataIn(BaseModel):
    filters: dict[str, Any] = Field(default_factory=dict, description="Filter key -> value (null = All).")
    cross_filters: list[dict[str, Any]] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="What-if parameter key -> value (plan 05 4.12); left out or not fitting: the default.",
    )
    tile_keys: list[str] | None = Field(None, description="Left out: every tile of every tab.")
    force_refresh: bool = False
    tz: str | None = None
    version: int | None = Field(None, description="Editors: read an older version's tiles.")
    draft: bool | None = Field(None, description="Editors: false reads the published version.")
    document: dict[str, Any] | None = Field(
        None, description="Editors: the unsaved document (layout_items, filters), so new tiles draw before a save."
    )
    currency: str | None = Field(
        None,
        description="Show amounts in this currency: wins over the board's default (settings.currency), each "
        "chart's own and the workspace currency. Converts money columns tagged with a currency.",
    )


class DashboardFilterOptionsIn(BaseModel):
    q: str = ""
    values: dict[str, Any] = Field(default_factory=dict, description="The other filters' current values.")
    cross_filters: list[dict[str, Any]] = Field(default_factory=list)
    limit: int = Field(100, ge=1, le=500)
    show_all: bool = Field(False, description="Count under no other filters, so values with no rows still show.")
    tz: str | None = None
    document: dict[str, Any] | None = Field(None, description="Editors: the unsaved document, as in the data call.")
    currency: str | None = Field(None, description="The viewer's currency, as in the data call.")


class DashboardScheduleIn(BaseModel):
    enabled: bool
    cron: str | None = None
    timezone: str = "UTC"


class SavedViewIn(BaseModel):
    name: str = Field(..., max_length=80)
    state: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class SavedViewPatch(BaseModel):
    name: str | None = Field(None, max_length=80)
    state: dict[str, Any] | None = None
    is_default: bool | None = None


class DashboardDuplicateIn(BaseModel):
    name: str | None = None
    copy_charts: bool = False


class DashboardRestoreIn(BaseModel):
    base_version: int


# --- Replies ----------------------------------------------------------------------------------------------------


class DashboardPerson(BaseModel):
    id: int
    name: str
    initials: str


class DashboardOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None
    is_archived: bool
    is_published: bool
    publish_state: str
    published_version: int | None
    version: int
    refresh_schedule: dict[str, Any]
    next_refresh_at: datetime | None
    last_refreshed_at: datetime | None
    last_refresh_status: str | None
    settings: dict[str, Any]
    created_at: datetime
    created_by: int | None
    updated_at: datetime
    updated_by: int | None
    created_by_user: DashboardPerson | None


class DashboardListItem(DashboardOut):
    chart_count: int
    filter_count: int
    is_favorite: bool


class DashboardCan(BaseModel):
    edit: bool
    delete: bool
    refresh: bool
    export: bool
    share: bool
    usage: bool


class DashboardTabOut(BaseModel):
    key: str
    name: str


class DashboardItemOut(BaseModel):
    item_key: str
    tab: str | None
    kind: str
    chart_id: int | None
    title_override: str | None
    x: int
    y: int
    w: int
    h: int
    config: dict[str, Any]


class DashboardFilterOut(BaseModel):
    key: str
    name: str
    kind: str
    ui_type: str
    dataset_id: int
    column: str
    default: Any
    required: bool
    hidden: bool
    locked: bool
    editable: bool
    options: list[Any]
    searchable: bool
    dependency: str | None
    targets: list[str]
    applies_to: str
    resolved_targets: list[str] = Field(default_factory=list, description="The tiles it reaches now.")


class DashboardChartSummary(BaseModel):
    id: int
    name: str
    description: str | None
    chart_type: str
    dataset_id: int
    dataset_name: str | None
    config: dict[str, Any]


class DashboardDocumentOut(BaseModel):
    dashboard: DashboardOut
    settings: dict[str, Any]
    tabs: list[DashboardTabOut]
    layout_items: list[DashboardItemOut]
    filters: list[DashboardFilterOut]
    charts: dict[str, DashboardChartSummary]
    is_favorite: bool
    can: DashboardCan


class DashboardTileOut(BaseModel):
    key: str
    tab: str | None
    x: int
    y: int
    w: int
    h: int
    kind: str
    chart_id: int | None
    title: str | None
    description: str | None
    chart_type: str | None
    dataset_id: int | None
    config: dict[str, Any] = Field(description="The chart's config (KPI cards: the card's own).")
    meta: dict[str, Any] = Field(description="The tile's own settings from the Selected panel.")
    forbidden: bool = False
    missing: bool = Field(False, description="The chart was deleted.")


class DashboardViewInfo(BaseModel):
    name: str
    description: str | None
    version: int
    tabs: list[DashboardTabOut]
    settings: dict[str, Any]


class DashboardViewOut(BaseModel):
    id: int
    slug: str
    updated_at: datetime
    updated_by: int | None
    owner: DashboardPerson | None
    is_favorite: bool
    can: DashboardCan
    count_opens: bool
    publish_state: str
    is_published: bool
    published_version: int | None
    showing: str = Field(description="'latest' or 'published': which version this reply shows.")
    last_refreshed_at: datetime | None
    dashboard: DashboardViewInfo
    tiles: list[DashboardTileOut]
    filters: list[DashboardFilterOut]


class DashboardTileError(BaseModel):
    code: str
    message: str


class DashboardTileData(BaseModel):
    key: str
    chart_id: int | None
    tab: str | None
    dataset_id: int | None
    chart_type: str | None
    status: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    metricFormats: dict[str, str] = Field(default_factory=dict)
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
        default_factory=dict,
        description="Reply column name -> the dataset's friendly name (column or metric label). Names without a "
        "label are left out.",
    )
    currency: str | None = Field(
        default=None,
        description="When the dataset's money columns carry a currency: the currency every amount in this reply is "
        "in (converted where needed). Null: nothing is tagged, so amounts are as stored.",
    )
    fx: FxInfo | None = Field(default=None, description="What was converted. Null when nothing needed converting.")
    row_count: int = 0
    truncated: bool = False
    cached: bool = False
    filtered: bool = False
    summary: RunSummary | None = None
    freshness: Freshness | None = None
    error: DashboardTileError | None = None


class DashboardIgnoredFilter(BaseModel):
    filter: str
    tile: str


class DashboardDataOut(BaseModel):
    applied_filters: dict[str, Any]
    ignored_filters: list[DashboardIgnoredFilter]
    tz: str
    parameters: dict[str, Any] = Field(
        default_factory=dict, description="Every what-if parameter's value this call ran with (plan 05 4.12)."
    )
    generated_at: datetime
    currency: str | None = Field(None, description="The currency asked for (the call's or the board default).")
    tiles: list[DashboardTileData]


class DashboardFilterOption(BaseModel):
    value: Any
    count: int


class DashboardFilterOptionsOut(BaseModel):
    options: list[DashboardFilterOption]
    total: int
    truncated: bool


class LineageChart(BaseModel):
    id: int
    name: str
    dataset_id: int
    chart_type: str


class LineageDataset(BaseModel):
    id: int
    name: str
    connection_id: int | None


class LineageConnection(BaseModel):
    id: int
    name: str
    db_type: str


class DashboardDependencies(BaseModel):
    charts: list[LineageChart]
    restricted_charts: int
    datasets: list[LineageDataset]
    connections: list[LineageConnection]


class DashboardRefreshOut(BaseModel):
    status: str
    started_at: datetime
    job_ids: list[Any]


class DashboardVersionItem(BaseModel):
    version: int
    created_at: datetime
    created_by: DashboardPerson | None
    change_summary: str | None
    was_published: bool
    is_current: bool
    is_published: bool


class DashboardVersionDetail(BaseModel):
    version: int
    created_at: datetime
    created_by: DashboardPerson | None
    change_summary: str | None
    document: dict[str, Any]


class SavedViewOut(BaseModel):
    id: int
    name: str
    state: dict[str, Any]
    is_default: bool
    created_by: int | None
    updated_at: datetime


class DashboardDeleted(BaseModel):
    id: int
    deleted: bool


class DashboardFavoriteOut(BaseModel):
    is_favorite: bool


class DashboardShareInfo(BaseModel):
    id: int | None
    allow_download: bool
    expires_at: datetime | None


class PublicEmbedInfo(BaseModel):
    viewer_rows: bool = Field(description="Each call needs X-Viewer-Token (a JWT from the host site's server).")
    filters_fixed: bool
    trusted_origins: list[str] = Field(description="The sites the page may talk to through postMessage.")


class PublicDashboardOut(BaseModel):
    requires_password: bool
    kind: str = Field(description="public (a /s/ link) or embed.")
    share: DashboardShareInfo
    count_opens: bool
    filters_mode: str = Field(description="editable, locked or fixed.")
    fixed_values: dict[str, Any] = Field(description="Filter values the visitor can't change.")
    embed: PublicEmbedInfo | None
    locale: str = Field(description="The workspace's number and date format, e.g. en-IN.")
    currency: str
    currencies: list[CurrencyChoice] = Field(
        default_factory=list, description="The currency switcher's choices; empty when the workspace has no rates."
    )
    default_currency: str | None = Field(None, description="The board's default currency, else the workspace's.")
    dashboard: DashboardViewInfo
    tiles: list[DashboardTileOut]
    filters: list[DashboardFilterOut]


class PublicUnlockIn(BaseModel):
    password: str = Field(max_length=200)


class PublicUnlockOut(BaseModel):
    unlocked: bool


class PublicOpenIn(BaseModel):
    visitor_id: str = Field(max_length=64, description="A random id the page keeps for this link.")
    tab_key: str | None = Field(
        None,
        max_length=16,
        description='The page shown for 3 seconds (plan 13 4.13): "" is the first tab, a key is a tab, null is '
        "a cover page or the board as a whole.",
    )


class PublicOpenOut(BaseModel):
    counted: bool


class PublicFramePolicyOut(BaseModel):
    policy: str = Field(description="The Content-Security-Policy value for the page: frame-ancestors ...")
