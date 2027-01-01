"""What AI clients see of charts and dashboards (plan 09 sections 3.20, 4.4.2 rows 8 to 10 and 4.6; task 10):
`show_chart`, `show_dashboard` and `get_dashboard_data`. MCP only, Read.

- `show_chart` and `show_dashboard` answer with the item's absolute link and a plain summary for now; the
  interactive MCP Apps view (`ui://aidv/view`, `get_view`, `get_view_data`, task 24) is attached to them later.
  Clients without MCP Apps get exactly this ("elsewhere you get a link").
- `get_dashboard_data` runs each tile the way the dashboard page does: the version the member sees (phase 05
  `shown_document`), the dashboard's own filters with their defaults (phase 05 filter compiler), and each tile's
  chart query through phase 04's `chart_service.run`, where phase 07's security hook applies the member's row
  and column rules. A filter the client gives reaches every tile whose dataset has that (visible) column and
  replaces the dashboard's own filter on it, unless that one is locked or hidden. A failing tile never fails the
  call: it comes back with an `error` sentence. At most 100 rows per tile, 20,000 characters in all.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.ai.tools.base import MAX_CHARS, MAX_ROWS, ToolContext, ToolError, ToolResult, to_json
from app.ai.tools.charts import CHARTS_READ, HIDDEN_IN_CHART, chart_for, chart_url
from app.ai.tools.core import column_named, hidden_columns, resolve, visible_columns
from app.ai.tools.dashboards import DASH_MANAGE, DASH_READ, board_for, board_out, board_url
from app.ai.tools.mcp_common import FilterIn
from app.ai.tools.registry import tool
from app.charts import configs
from app.charts import registry as chart_types
from app.charts import service as chart_service
from app.core.envelope import ApiError
from app.core.logging import get_logger
from app.dashboards import data as dashboard_data
from app.dashboards import filters as dash_filters
from app.dashboards import service as dashboards
from app.models import Chart, Dataset

log = get_logger("dataviz.ai.tools")

UNKNOWN_TILE = 'No tile has the id "{key}". get_dashboard or show_dashboard lists them.'
DATA_KINDS = ("chart", "kpi")  # text and image tiles have no data


# --- show_chart -------------------------------------------------------------------------------------------------


class ShowChartIn(BaseModel):
    chart: str = Field(description="The chart's code (ch_...)")
    filters: list[FilterIn] = Field(default_factory=list, max_length=20, description="Filters for the view")


def chart_summary(ctx: ToolContext, chart: Chart, dataset: Dataset | None, filters: list[str]) -> str:
    """One or two plain sentences: the type, the dataset and what each slot holds ("X axis: region; Y metric:
    revenue (sum)"). Nothing is said about a chart that reads a column hidden from the member."""
    chart_type = chart_types.get(chart.chart_type)
    type_name = chart_type.name if chart_type is not None else chart.chart_type
    if dataset is None:
        return f"{type_name} chart whose dataset was deleted."
    text = f'{type_name} chart on the dataset "{dataset.name}".'
    config = chart.config or {}
    if chart_type is not None:
        if configs.used_columns(chart_type, config) & hidden_columns(ctx, dataset):
            return f"{text} {HIDDEN_IN_CHART}"
        found = config.get("metricAggregations")
        aggregations: dict[str, Any] = found if isinstance(found, dict) else {}
        parts = []
        for slot in chart_type.slots:
            names = configs.values_for(config, slot.key)
            if names:
                shown = [f"{n} ({aggregations[n]})" if slot.kind == "metric" and aggregations.get(n) else n
                         for n in names]  # fmt: skip
                parts.append(f"{slot.label}: {', '.join(shown)}")
        if parts:
            text += " " + "; ".join(parts) + "."
    if chart.description:
        text += f" {chart.description.strip()}"
    if filters:
        text += f" Filtered by {', '.join(filters)}."
    return text


@tool(
    "show_chart",
    group="charts",
    description="Display a chart, as an interactive view in clients that support one.",
    input_model=ShowChartIn,
    rights=(CHARTS_READ,),
    surfaces=("mcp",),
    step_label="Opening the chart",
)
def show_chart(ctx: ToolContext, args: ShowChartIn) -> ToolResult:
    chart = chart_for(ctx, args.chart)
    dataset = ctx.db.get(Dataset, chart.dataset_id)
    filtered: list[str] = []
    if dataset is not None:
        columns = visible_columns(ctx, dataset)
        filtered = list(dict.fromkeys(column_named(ctx, dataset, f.column, columns) for f in args.filters))
    content = {
        "chart": ctx.code("chart", chart.id),
        "title": chart.name,
        "url": chart_url(ctx, chart.id),
        "summary": chart_summary(ctx, chart, dataset, filtered),
    }
    return ToolResult(content=content, summary=f'Showed the chart "{chart.name}"'[:400])


# --- show_dashboard ---------------------------------------------------------------------------------------------


class ShowDashboardIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")
    filters: list[FilterIn] = Field(default_factory=list, max_length=20, description="Filters for the view")


@tool(
    "show_dashboard",
    group="dashboards",
    description="Display a board, as an interactive view in clients that support one.",
    input_model=ShowDashboardIn,
    rights=(DASH_READ,),
    surfaces=("mcp",),
    step_label="Opening the board",
)
def show_dashboard(ctx: ToolContext, args: ShowDashboardIn) -> ToolResult:
    board = board_for(ctx, args.dashboard)
    shown = board_out(ctx, board)
    tiles = [{"id": t["id"], "title": t["title"], "kind": t["kind"], "chart": t["chart"], "tab": t["tab"]}
             for t in shown["tiles"]]  # fmt: skip
    data_tiles = sum(1 for t in tiles if t["kind"] in DATA_KINDS)
    summary = f"{len(tiles)} tile{'' if len(tiles) == 1 else 's'} ({data_tiles} with data)"
    if shown["filters"]:
        summary += f"; filters: {', '.join(f['name'] for f in shown['filters'])}"
    if args.filters:
        summary += f"; shown filtered by {', '.join(dict.fromkeys(f.column for f in args.filters))}"
    content = {
        "dashboard": shown["dashboard"],
        "title": board.name,
        "url": shown["url"],
        "status": shown["status"],
        "summary": summary + ".",
        "tiles": tiles,
    }
    return ToolResult(content=content, summary=f'Showed the board "{board.name}"'[:400])


# --- get_dashboard_data -----------------------------------------------------------------------------------------


class DashboardDataIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")
    filters: list[FilterIn] = Field(
        default_factory=list,
        max_length=20,
        description="Applied like the board's own filters: to every tile whose dataset has the column",
    )
    tiles: list[str] | None = Field(
        None, max_length=50, description="Tile ids from get_dashboard or show_dashboard; leave out for every tile"
    )


def _tile_title(spec: dict[str, Any]) -> str | None:
    item, chart = spec["item"], spec["chart"]
    meta = item.get("config") or {}
    return item.get("title_override") or (chart.name if chart is not None else meta.get("title") or meta.get("label"))


def _tile_rows(
    ctx: ToolContext, spec: dict[str, Any], dataset: Dataset | None, extra: list[dict[str, Any]]
) -> dict[str, Any]:
    """One tile through phase 04's chart query path, as the dashboard page runs it (phase 05 `data._run_one`)."""
    chart: Chart | None = spec["chart"]
    out: dict[str, Any] = {
        "id": spec["key"],
        "title": _tile_title(spec),
        "chart": ctx.code("chart", chart.id) if chart is not None else None,
    }
    if spec["kind"] == "chart" and chart is None:
        return {**out, "error": dashboard_data.CHART_MISSING}
    if dataset is None:
        return {**out, "error": dashboard_data.DATASET_MISSING}
    try:
        reply = chart_service.run(
            ctx.db,
            ctx.user_id,
            dataset,
            chart_type=chart_types.get(spec["chart_type"] or ""),
            config=dict(spec["config"] or {}),
            row_limit=None,
            chart_timeout=chart.cache_timeout if chart is not None else None,
            extra_filters=extra or None,
            history_source="dashboard",
        )
    except ApiError as err:  # the member's column rules, a broken config, a source error: this tile only
        return {**out, "error": err.message}
    except Exception:
        log.exception("ai.dashboard_tile_failed", tile=spec["key"], organization_id=ctx.organization_id)
        return {**out, "error": dashboard_data.TILE_FAILED}
    rows = reply["rows"]
    return {
        **out,
        "columns": reply["columns"],
        "rows": rows[:MAX_ROWS],
        "row_count": len(rows),
        "truncated": len(rows) > MAX_ROWS or bool(reply["summary"]["truncated"]),
    }


def fit_tiles(content: dict[str, Any]) -> dict[str, Any]:
    """Keep the reply under MAX_CHARS by halving the longest tile's rows until it fits (each cut tile says so)."""
    tiles = content["tiles"]
    while len(to_json(content)) > MAX_CHARS - 500:
        longest = max(tiles, key=lambda t: len(t.get("rows") or []), default=None)
        if longest is None or not longest.get("rows"):
            break
        longest["rows"] = longest["rows"][: len(longest["rows"]) // 2]
        longest["truncated"] = True
    return content


@tool(
    "get_dashboard_data",
    group="dashboards",
    description="The numbers on a board's tiles.",
    input_model=DashboardDataIn,
    rights=(DASH_READ,),
    surfaces=("mcp",),
    step_label="Reading the board",
)
def get_dashboard_data(ctx: ToolContext, args: DashboardDataIn) -> ToolResult:
    board = board_for(ctx, args.dashboard)
    document, _, _ = dashboards.shown_document(ctx.db, board, can_edit=ctx.can(DASH_MANAGE))
    specs = [s for s in dashboards.tile_specs(ctx.db, document) if s["kind"] in DATA_KINDS]
    wanted = set(args.tiles) if args.tiles is not None else None
    for key in args.tiles or []:
        if key not in {s["key"] for s in specs}:
            raise ToolError("not_found", UNKNOWN_TILE.format(key=key))
    # The client's filter on a column replaces the dashboard's own filter there (a locked or hidden one stays).
    given = {f.column.lower() for f in args.filters}
    native = document.get("filters") or []
    picked = {str(f["key"]): None for f in native if str(f.get("column") or "").lower() in given}
    columns = dashboards.Columns(ctx.db)
    columns.load({int(s["dataset_id"]) for s in specs if s["dataset_id"] is not None})
    compiled = dash_filters.compile_filters(native, specs, columns, picked, [])
    applied: set[str] = set()
    tiles = []
    for spec in specs:
        if wanted is not None and spec["key"] not in wanted:
            continue
        dataset = ctx.db.get(Dataset, spec["dataset_id"]) if spec["dataset_id"] is not None else None
        extra = list(compiled.tiles[spec["key"]].extra)
        if dataset is not None and args.filters:
            names = [c.column_name for c in visible_columns(ctx, dataset)]
            for given_filter in args.filters:
                found = resolve(names, given_filter.column)
                if found is not None:
                    extra.append(given_filter.condition(found))
                    applied.add(given_filter.column)
        tiles.append(_tile_rows(ctx, spec, dataset, extra))
    content: dict[str, Any] = {"dashboard": ctx.code("dashboard", board.id), "title": board.name,
                               "url": board_url(ctx, board), "tiles": tiles}  # fmt: skip
    ignored = list(dict.fromkeys(f.column for f in args.filters if f.column not in applied))
    if ignored:
        content["ignored_filters"] = ignored  # no tile's dataset has (or shows the member) these columns
    return ToolResult(content=fit_tiles(content), summary=f'Read the tiles of "{board.name}"'[:400])
