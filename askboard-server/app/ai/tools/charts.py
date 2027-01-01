"""Insight AI's chart tools (plan 08 sections 3.8, 3.9, 4.6 and 4.8): the catalog, recommendations and checks,
reading charts, drawing a chart in the answer, and creating, changing and proposing charts and datasets.

Reads and checks go through phase 04's chart service (`checks.check`, `suggest`, `list_rows`) with the member's
reach; a column a rule hides from the member counts as unknown everywhere. Writes call the same service
functions as the REST endpoints and record a `Change` (4.9) with the state before and after.

Drafts (4.8) - the gap: phases 03 and 04 have no draft status and no owner-only visibility for charts and
datasets. A chart or dataset the AI creates is a normal one owned by the member (`created_by`, so it is in
their "Mine" list and always in their reach), visible to whoever may open charts or datasets. The tools say
`"status": "saved"`, not "draft", so nothing claims a privacy the app doesn't give.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, select

from app.ai import approvals, changes, proposals, results
from app.ai.tools.base import MAX_BLOCK_ROWS, Change, ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.core import (
    DATABASES_READ,
    READ,
    UNKNOWN_COLUMN,
    app_url,
    dataset_for,
    hidden_columns,
    next_cursor,
    page_of,
    resolve,
    visible_columns,
    visible_metrics,
)
from app.ai.tools.registry import tool
from app.charts import checks, configs, query
from app.charts import registry as chart_types
from app.charts import service as chart_service
from app.charts.registry import ChartType
from app.connections import service as connections
from app.core.envelope import ApiError
from app.datasets import formula, source
from app.datasets import service as datasets
from app.governance import reach
from app.models import Chart, Connection, Dataset
from app.sqllab import checker

CHARTS_READ = "charts.read"
CHARTS_MANAGE = "charts.manage"
DATASETS_MANAGE = "datasets.manage"
BATCH_A = ("line", "scatter", "bubble", "funnel", "big_number", "gauge", "geo", "pie", "waterfall", "bar", "table",
           "pivot")  # fmt: skip
UNKNOWN_TYPE = '"{key}" isn\'t a chart type. get_chart_catalog lists them.'
HIDDEN_IN_CHART = "This chart uses a column you can't see, so its settings aren't shown."
PROTECTED = "A new dataset can't be made from protected data: access rules apply to you on this source."
SAVED_NOTE = "Saved to the workspace and owned by the member; anyone who may open {things} can see it."


# --- Helpers ----------------------------------------------------------------------------------------------------


def chart_type_for(key: str) -> ChartType:
    found = chart_types.get(key)
    if found is None:
        raise ToolError("unknown_chart_type", UNKNOWN_TYPE.format(key=key))
    return found


def chart_for(ctx: ToolContext, code: object, right: str = CHARTS_READ) -> Chart:
    """The chart behind a code, in the member's reach through `right` and the chat's database scope."""
    chart_id = ctx.id_of("chart", code)
    chart = ctx.db.get(Chart, chart_id)
    if chart is None or not reach.reaches(ctx.db, ctx.auth, "chart", chart.id, chart.created_by, right):
        raise not_found("chart", code)
    dataset = ctx.db.get(Dataset, chart.dataset_id)
    ctx.check_scope(dataset.connection_id if dataset is not None else None)
    return chart


def connection_for(ctx: ToolContext, code: object) -> Connection:
    """A database connection the member reaches through `databases.read`, in the chat's scope."""
    connection_id = ctx.id_of("connection", code)
    try:
        row = connections.get_row(ctx.db, connection_id)
    except ApiError:
        raise not_found("connection", code) from None
    if not reach.reaches(ctx.db, ctx.auth, "database", row.id, row.created_by, DATABASES_READ):
        raise not_found("connection", code)
    ctx.check_scope(row.id)
    return row


def problems_of(
    ctx: ToolContext, dataset: Dataset, chart_type: ChartType, config: dict[str, Any]
) -> list[dict[str, Any]]:
    """Phase 04's checks (6.11 messages) as `[{slot, code, message}]`, with hidden columns and the metrics or
    chart fields built on them treated as unknown."""
    hidden = hidden_columns(ctx, dataset)
    fields = chart_service.field_infos(ctx.db, dataset, config)
    shown_metrics = {m.metric_name for m in visible_metrics(ctx, dataset)}
    for name in list(fields):
        if name in hidden or (
            fields[name].kind == "measure" and name not in shown_metrics and _is_metric(ctx, dataset, name)
        ):
            fields.pop(name)
    found = checks.check(chart_type, config, fields)
    problems = [{"slot": i["path"], "code": i["code"], "message": i["message"]} for i in found["issues"]]
    lowered = {h.lower() for h in hidden}
    for item in config.get("calculatedFields") or []:
        if not isinstance(item, dict):
            continue
        used = [n for n in formula.names_used(str(item.get("formula") or "")) if n.lower() in lowered]
        if used:
            problems.append({"slot": "calculatedFields", "code": "unknown_column",
                             "message": UNKNOWN_COLUMN.format(name=used[0])})  # fmt: skip
    return problems


def _is_metric(ctx: ToolContext, dataset: Dataset, name: str) -> bool:
    return any(m.metric_name == name for m in datasets.list_metrics(ctx.db, dataset))


def refused_config(problems: list[dict[str, Any]]) -> ToolResult:
    """A save refused for columns that don't exist (phase 04 saves missing slots, never unknown columns)."""
    message = problems[0]["message"]
    return ToolResult(
        content={"error": "invalid_chart_config", "message": message, "problems": problems}, refusal=message
    )


def chart_url(ctx: ToolContext, chart_id: int) -> str:
    return app_url(ctx, f"/app/charts/{chart_id}/edit")


def arguments_of(args: BaseModel) -> dict[str, Any]:
    """The call's input as given, for an approval's "Exact request" and its re-run."""
    return args.model_dump(mode="json", exclude_unset=True, by_alias=True)


# --- get_chart_catalog ------------------------------------------------------------------------------------------


class ChartCatalogIn(BaseModel):
    category: str | None = Field(None, description="Only this category, such as Evolution or Ranking")


@tool(
    "get_chart_catalog",
    group="charts",
    description="The chart types (keys for chart_type), their categories and the config slots each one fills.",
    input_model=ChartCatalogIn,
    step_label="Choosing a chart",
)
def get_chart_catalog(ctx: ToolContext, args: ChartCatalogIn) -> ToolResult:
    return ToolResult(content={"chart_types": catalog_items(args.category)})


def catalog_items(category: str | None = None) -> list[dict[str, Any]]:
    """Every chart type (of one category) with its slots: `get_chart_catalog` and MCP's aidv://chart-catalog."""
    wanted = (category or "").strip().lower()
    items = []
    for t in chart_types.TYPES:
        if wanted and t.category.lower() != wanted:
            continue
        slots = []
        for s in t.slots:
            tags = [s.kind] + (["required"] if s.required else []) + (["list"] if s.multiple else [])
            tags += [f"{s.mode} mode"] if s.mode else []
            slots.append(f"{s.key} ({', '.join(tags)})")
        items.append({"key": t.key, "name": t.name, "category": t.category, "slots": slots, "notes": t.description})
    return items


# --- recommend_charts -------------------------------------------------------------------------------------------


class RecommendChartsIn(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...)")
    goal: str = Field(max_length=500, description="What the chart should show, in a sentence")
    columns: list[str] = Field(default_factory=list, max_length=8, description="Columns to use, if known")


def starter_config(chart_type: ChartType, dims: list[str], measures: list[str]) -> dict[str, Any]:
    """A first config for a type: dimensions into its dimension slots, measures into its metric slots."""
    config: dict[str, Any] = {}
    dims_left, measures_left = list(dims), list(measures)
    for slot in configs.visible_slots(chart_type, {}):
        pool = dims_left if slot.kind == "dimension" else measures_left
        if not pool:
            continue
        key = slot.key.split(".")[0]
        if slot.multiple:
            config[key] = list(pool)
            pool.clear()
        elif key == "y" and slot.key.startswith("y."):
            config.setdefault("y", []).append(pool.pop(0))
        else:
            config[key] = pool.pop(0)
    if measures:
        config["metricAggregations"] = {m: "sum" for m in measures}
    return config


@tool(
    "recommend_charts",
    group="charts",
    description="Given a dataset and what the chart should show, recommend chart types ranked best first, each "
    "with a config to start from.",
    input_model=RecommendChartsIn,
    rights=(READ,),
    step_label="Choosing a chart",
)
def recommend_charts(ctx: ToolContext, args: RecommendChartsIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset)
    columns = visible_columns(ctx, dataset)
    names = [c.column_name for c in columns]
    picked = []
    for wanted in args.columns:
        found = resolve(names, wanted)
        if found is None:
            raise ToolError("unknown_column", UNKNOWN_COLUMN.format(name=wanted))
        picked.append(found)
    if not picked:  # the columns the goal names, else the first date or text column and the first number
        goal = args.goal.lower()
        picked = [n for n in names if n.lower() in goal]
    by_name = {c.column_name: c for c in columns}
    measures = [n for n in picked if by_name[n].data_type in ("int64", "float64", "number")]
    dims = [n for n in picked if n not in measures]
    if not measures:
        measures = [c.column_name for c in columns if c.data_type in ("int64", "float64", "number")][:1]
    if not dims:
        dims = [c.column_name for c in columns if c.is_temporal][:1] or [
            c.column_name for c in columns if c.data_type not in ("int64", "float64", "number")
        ][:1]
    placed: dict[str, Any] = {"x": dims[0]} if dims else {}
    if len(dims) > 1:
        placed["series"] = dims[1]
    if measures:
        placed["y"] = measures
    found = chart_service.suggest(ctx.db, {"dataset_id": dataset.id, "config": placed})["suggestions"]
    out = []
    for item in found[:6]:
        chart_type = chart_types.get(item["chart_type"])
        if chart_type is None:
            continue
        config = starter_config(chart_type, dims, measures)
        out.append({**item, "config": config, "valid": not problems_of(ctx, dataset, chart_type, config)})
    return ToolResult(content={"recommendations": out})


# --- validate_chart ---------------------------------------------------------------------------------------------


class ValidateChartIn(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...)")
    chart_type: str = Field(description="A chart type key from get_chart_catalog")
    config: dict[str, Any] = Field(description="The chart config: slot keys to column names, filters, sort")


@tool(
    "validate_chart",
    group="charts",
    description="Check a chart's type and config against a dataset before creating or proposing it.",
    input_model=ValidateChartIn,
    rights=(READ,),
    step_label="Choosing a chart",
)
def validate_chart(ctx: ToolContext, args: ValidateChartIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset)
    problems = problems_of(ctx, dataset, chart_type_for(args.chart_type), args.config)
    return ToolResult(content={"valid": not problems, "problems": problems})


# --- list_charts and get_chart ----------------------------------------------------------------------------------


class ListChartsIn(BaseModel):
    q: str | None = Field(None, max_length=200, description="Words in the name or description")
    dataset: str | None = Field(None, description="Only charts on this dataset (ds_...)")
    limit: int = Field(20, ge=1, le=50)
    cursor: str | None = Field(None, description="next_cursor from the previous page")


@tool(
    "list_charts",
    group="charts",
    description="Charts the member can see, newest change first.",
    input_model=ListChartsIn,
    rights=(CHARTS_READ,),
)
def list_charts(ctx: ToolContext, args: ListChartsIn) -> ToolResult:
    dataset_id = dataset_for(ctx, args.dataset).id if args.dataset else None
    page = page_of(args.cursor)
    parts = [c for c in (reach.clause(ctx.db, ctx.auth, "chart", CHARTS_READ),) if c is not None]
    scope = ctx.caller.scope_connection_id
    if scope is not None:
        parts.append(Chart.dataset_id.in_(select(Dataset.id).where(Dataset.connection_id == scope)))
    rows, total = chart_service.list_rows(
        ctx.db,
        ctx.user_id,
        search=args.q or "",
        chart_type=None,
        dataset_id=dataset_id,
        scope=None,
        sort="-updated_at",
        page=page,
        page_size=args.limit,
        limit=and_(*parts) if parts else None,
    )
    items = [
        {
            "chart": ctx.code("chart", r["id"]),
            "name": r["name"],
            "chart_type": r["chart_type"],
            "dataset": ctx.code("dataset", r["dataset_id"]),
            "dataset_name": r["dataset_name"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]
    return ToolResult(content={"charts": items, "next_cursor": next_cursor(page, args.limit, total)})


class GetChartIn(BaseModel):
    chart: str = Field(description="The chart's code (ch_...)")


def chart_out(ctx: ToolContext, chart: Chart) -> dict[str, Any]:
    dataset = ctx.db.get(Dataset, chart.dataset_id)
    out: dict[str, Any] = {
        "chart": ctx.code("chart", chart.id),
        "name": chart.name,
        "description": chart.description,
        "chart_type": chart.chart_type,
        "dataset": ctx.code("dataset", chart.dataset_id),
        "dataset_name": dataset.name if dataset is not None else None,
        "status": "certified" if chart.is_certified else "saved",
        "url": chart_url(ctx, chart.id),
        "updated_at": chart.updated_at,
    }
    chart_type = chart_types.get(chart.chart_type)
    used = configs.used_columns(chart_type, chart.config or {}) if chart_type is not None else set()
    if dataset is not None and used & hidden_columns(ctx, dataset):
        out["note"] = HIDDEN_IN_CHART  # its config would name the hidden column
    else:
        out["config"] = chart.config
    return out


@tool(
    "get_chart",
    group="charts",
    description="A chart's type, dataset and config.",
    input_model=GetChartIn,
    rights=(CHARTS_READ,),
)
def get_chart(ctx: ToolContext, args: GetChartIn) -> ToolResult:
    return ToolResult(content=chart_out(ctx, chart_for(ctx, args.chart)))


# --- render_chart -----------------------------------------------------------------------------------------------


class RenderChartIn(BaseModel):
    result: str = Field(description="A result code (res_...) from query_dataset")
    chart_type: Literal[
        "line", "scatter", "bubble", "funnel", "big_number", "gauge", "geo", "pie", "waterfall", "bar", "table",
        "pivot",
    ]  # fmt: skip
    x: str | None = Field(None, description="The result column on the x axis or the categories")
    y: list[str] = Field(min_length=1, max_length=8, description="Result columns with the values")
    series: str | None = Field(None, description="A result column that splits the values into series")
    title: str = Field(max_length=120, description="A short title")
    # Without it a rate of 0.15 is drawn as "0.15" on the axis and in the labels, not "15%".
    y_format: Literal["number", "compact", "currency", "percent"] | None = Field(
        None,
        description="How the values are written: percent when they are ratios (0.15 is shown as 15%), currency "
        "for money in the workspace currency, compact for large counts (12.3K). Leave it out for plain numbers.",
    )


def block_config(
    chart_type: str, x: str | None, y: list[str], series: str | None, y_format: str | None = None
) -> dict[str, Any]:
    """The phase 04 config the chat's renderer draws the result rows with (no aggregation: the rows are final)."""
    if chart_type == "table":
        config: dict[str, Any] = {"dimensions": [c for c in (x, series) if c], "y": y}
    elif chart_type == "pivot":
        config = {"pivotRows": [x] if x else [], "pivotColumns": [series] if series else [], "y": y}
    elif chart_type == "gauge":
        config = {"y": y[:2]}
    elif chart_type in ("pie", "geo", "waterfall", "big_number"):
        config = {k: v for k, v in (("x", x), ("y", y[:1])) if v}
    else:
        config = {k: v for k, v in (("x", x), ("y", y), ("series", series)) if v}
    if y_format:
        config["yFormat"] = y_format  # the same key a saved chart's Customize tab sets
    return config


@tool(
    "render_chart",
    group="charts",
    description="Draw a chart in the answer from a query result, using the very rows the numbers came from. "
    "Nothing is saved.",
    input_model=RenderChartIn,
    surfaces=("insight_ai",),  # never offered to AI clients (plan 09 4.4)
    step_label="Drawing a chart",
)
def render_chart(ctx: ToolContext, args: RenderChartIn) -> ToolResult:
    row = results.get_own(ctx, args.result)
    names = [str(c.get("name")) for c in row.columns]
    needs_x = args.chart_type not in ("big_number", "gauge", "table")
    if needs_x and not args.x:
        raise ToolError("invalid_input", f"A {args.chart_type} chart needs x.", "error")
    for given in [args.x, args.series, *args.y]:
        if given is not None and given not in names:
            raise ToolError("unknown_column", f'The result has no column "{given}". It has: {", ".join(names)}.')
    block = {
        "type": "chart",
        "result": ctx.code("result", row.id),
        "chart_type": args.chart_type,
        "title": args.title,
        "x": args.x,
        "y": list(args.y),
        "series": args.series,
        "config": block_config(args.chart_type, args.x, list(args.y), args.series, args.y_format),
        "columns": row.columns,
        "rows": list(row.rows)[:MAX_BLOCK_ROWS],
    }
    return ToolResult(content={"rendered": True}, ui_blocks=[block])


# --- create_chart, update_chart, propose_chart ------------------------------------------------------------------


class CreateChartIn(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...)")
    chart_type: str = Field(description="A chart type key from get_chart_catalog")
    name: str = Field(min_length=1, max_length=255)
    config: dict[str, Any] = Field(description="The chart config: slot keys to column names, filters, sort")
    description: str | None = Field(None, max_length=2000)


@tool(
    "create_chart",
    group="charts",
    description="Create a chart owned by the member (saved to the workspace's charts). Validate it first.",
    input_model=CreateChartIn,
    risk="write",
    rights=(CHARTS_MANAGE, READ),
    step_label="Saving the change",
)
def create_chart(ctx: ToolContext, args: CreateChartIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset)
    chart_type = chart_type_for(args.chart_type)
    problems = [p for p in problems_of(ctx, dataset, chart_type, args.config) if p["code"] == "unknown_column"]
    if problems:
        return refused_config(problems)
    if approvals.needs_policy_approval(ctx):
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Create the chart "{args.name}"',
            reasons=[approvals.STRICT_REASON],
            details=[{"label": "Dataset", "value": dataset.name}, {"label": "Chart type", "value": chart_type.name}],
        )
    body = {
        "name": args.name,
        "description": args.description,
        "chart_type": chart_type.key,
        "dataset_id": dataset.id,
        "config": args.config,
    }
    chart = chart_service.create(ctx.db, ctx.organization_id, ctx.user_id, body)
    state = changes.chart_state(chart)
    change = Change(
        "create", "chart", chart.id, chart.name, f'Created the chart "{chart.name}"', None, state,
        changes.fingerprint(state),
    )  # fmt: skip
    content = {
        "chart": ctx.code("chart", chart.id),
        "name": chart.name,
        "status": "saved",
        "url": chart_url(ctx, chart.id),
        "note": SAVED_NOTE.format(things="charts"),
    }
    return ToolResult(content=content, changes=[change], summary=f'Created the chart "{chart.name}"'[:400])


class UpdateChartIn(BaseModel):
    chart: str = Field(description="The chart's code (ch_...)")
    name: str | None = Field(None, min_length=1, max_length=255)
    chart_type: str | None = Field(None, description="A new chart type key")
    config: dict[str, Any] | None = Field(None, description="Keys to change; merged into the current config")
    description: str | None = Field(None, max_length=2000)


@tool(
    "update_chart",
    group="charts",
    description="Change a chart: name, type, description, or config keys (merged into its config).",
    input_model=UpdateChartIn,
    risk="write",
    rights=(CHARTS_MANAGE,),
    step_label="Saving the change",
)
def update_chart(ctx: ToolContext, args: UpdateChartIn) -> ToolResult:
    chart = chart_for(ctx, args.chart, CHARTS_MANAGE)
    dataset = chart_service.dataset_of(ctx.db, chart.dataset_id)
    chart_type = chart_type_for(args.chart_type or chart.chart_type)
    config = {**(chart.config or {}), **(args.config or {})}
    problems = [p for p in problems_of(ctx, dataset, chart_type, config) if p["code"] == "unknown_column"]
    if problems:
        return refused_config(problems)
    recipients = approvals.scheduled_recipients(ctx.db, "chart", chart.id, ctx.user_id)
    reasons = [approvals.SENT_REASON] if recipients else []
    if not reasons and approvals.needs_policy_approval(ctx):
        reasons = [approvals.STRICT_REASON]
    if reasons and not ctx.approved:
        details: list[dict[str, Any]] = [{"label": "Chart", "value": chart.name}]
        if recipients:
            details.append({"label": "Sent to", "items": recipients})
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Change "{chart.name}"',
            reasons=reasons,
            details=details,
            targets=[approvals.target(ctx.db, "chart", chart.id)],
        )
    before = changes.chart_state(chart)
    body: dict[str, Any] = {k: v for k, v in (("name", args.name), ("description", args.description)) if v is not None}
    if args.chart_type is not None:
        body["chart_type"] = chart_type.key
    if args.config is not None:
        body["config"] = config
    chart_service.update(ctx.db, chart, ctx.user_id, body)
    after = changes.chart_state(chart)
    change = Change(
        "update", "chart", chart.id, chart.name, f'Changed the chart "{chart.name}"', before, after,
        changes.fingerprint(after),
    )  # fmt: skip
    content = {"chart": ctx.code("chart", chart.id), "url": chart_url(ctx, chart.id)}
    return ToolResult(content=content, changes=[change], summary=f'Changed the chart "{chart.name}"'[:400])


class ProposeChartIn(CreateChartIn):
    reason: str | None = Field(None, max_length=300, description="Why this chart, in a sentence")


def chart_preview(
    ctx: ToolContext, dataset: Dataset, chart_type: ChartType, config: dict[str, Any]
) -> dict[str, Any] | None:
    """The proposal's rows, read with the member's rules (None when the config can't run yet)."""
    try:
        reply = chart_service.run(
            ctx.db, ctx.user_id, dataset, chart_type=chart_type, config=dict(config), row_limit=None,
            history_source=results.HISTORY_SOURCE,
        )  # fmt: skip
    except ApiError:
        return None
    return {
        "columns": reply["columns"],
        "rows": reply["rows"][:MAX_BLOCK_ROWS],
        "truncated": reply["summary"]["truncated"],
    }


@tool(
    "propose_chart",
    group="charts",
    description="Show a chart the member can save with one click. Nothing is saved.",
    input_model=ProposeChartIn,
    rights=(READ,),
    surfaces=("insight_ai",),  # never offered to AI clients (plan 09 4.4)
    step_label="Preparing a draft",
)
def propose_chart(ctx: ToolContext, args: ProposeChartIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset)
    chart_type = chart_type_for(args.chart_type)
    problems = problems_of(ctx, dataset, chart_type, args.config)
    spec = arguments_of(args)
    spec.pop("reason", None)
    row = proposals.store(ctx, "chart", spec)
    preview = chart_preview(ctx, dataset, chart_type, args.config) if not problems else None
    card = proposals.block(
        ctx, row, kind="chart", title=args.name, spec=spec, valid=not problems, problems=problems, preview=preview,
        chart_type=chart_type.key, dataset_id=dataset.id, dataset_name=dataset.name, config=args.config,
        reason=args.reason,
    )  # fmt: skip
    content = {"proposal": card["proposal"], "valid": not problems, "problems": problems}
    return ToolResult(content=content, ui_blocks=[card])


# --- create_dataset and propose_dataset ---------------------------------------------------------------------------


class TableRef(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    schema_name: str | None = Field(None, alias="schema", description="Leave out for the default schema")
    table: str
    alias: str | None = Field(None, max_length=60, description="A short name to refer to it in joins")


class JoinRef(BaseModel):
    left: str = Field(description='A column of an earlier table, "alias.column"')
    right: str = Field(description='The matching column of the joined table, "alias.column"')
    type: Literal["inner", "left"] = "inner"


class BuildFilter(BaseModel):
    column: str = Field(description='"alias.column", or "column" with one table')
    operator: Literal["=", "!=", ">", ">=", "<", "<=", "in", "not_in", "contains", "is_null", "is_not_null", "between"]
    value: Any = None


class BuildMeasure(BaseModel):
    column: str | None = Field(None, description="Leave out with count to count rows")
    aggregate: Literal["sum", "avg", "min", "max", "count", "count_distinct"] = "sum"
    name: str = Field(min_length=1, max_length=60, description="The result column's name")


class DatasetDescription(BaseModel):
    tables: list[TableRef] = Field(min_length=1, max_length=6)
    joins: list[JoinRef] = Field(
        default_factory=list, description="One per extra table, in order: joins[i] joins tables[i + 1]"
    )
    filters: list[BuildFilter] = Field(default_factory=list)
    group_by: list[str] = Field(default_factory=list, description='Columns to group by, "alias.column"')
    measures: list[BuildMeasure] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list, description="Plain columns when there is no grouping")

    @model_validator(mode="after")
    def joins_match(self) -> DatasetDescription:
        if len(self.joins) != len(self.tables) - 1:
            raise ValueError("Give one join for each table after the first.")
        return self


class CreateDatasetIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    connection: str = Field(description="The source's code (conn_...)")
    name: str = Field(min_length=1, max_length=255)
    table: TableRef | None = Field(None, description="Make it from one table, as it is")
    description: DatasetDescription | None = Field(
        None, description="Or describe it: tables, joins, filters, group_by, measures; the server writes the SQL"
    )

    @model_validator(mode="after")
    def one_source(self) -> CreateDatasetIn:
        if (self.table is None) == (self.description is None):
            raise ValueError("Give either table or description.")
        return self


AGG_SQL = {"sum": "SUM", "avg": "AVG", "min": "MIN", "max": "MAX", "count": "COUNT"}


def _ref(text: str, aliases: dict[str, str], dialect: str) -> str:
    """`alias.column` or `column` as quoted SQL; the alias must be one of the described tables."""
    head, dot, tail = text.partition(".")
    if not dot:
        return source.quote(text, dialect)
    if head not in aliases:
        raise ToolError("invalid_input", f'"{head}" isn\'t one of the tables. Use a table name or its alias.', "error")
    return f"{source.quote(aliases[head], dialect)}.{source.quote(tail, dialect)}"


def _filter_sql(item: BuildFilter, aliases: dict[str, str], dialect: str) -> str:
    col = _ref(item.column, aliases, dialect)
    op, value = item.operator, item.value
    if op == "is_null":
        return f"{col} IS NULL"
    if op == "is_not_null":
        return f"{col} IS NOT NULL"
    if op == "contains":
        lowered = query.in_dialect("LOWER(CAST({c} AS VARCHAR))", dialect, c=col)
        return f"{lowered} LIKE {query.literal('%' + str(value).lower() + '%', dialect)}"
    if op == "between":
        if not isinstance(value, list) or len(value) != 2:
            raise ToolError("invalid_input", "between takes [low, high].", "error")
        return f"{col} BETWEEN {query.literal(value[0], dialect)} AND {query.literal(value[1], dialect)}"
    if op in ("in", "not_in"):
        values = value if isinstance(value, list) else [value]
        listed = ", ".join(query.literal(v, dialect) for v in values)
        return f"{col} {'NOT IN' if op == 'not_in' else 'IN'} ({listed})"
    return f"{col} {'<>' if op == '!=' else op} {query.literal(value, dialect)}"


def sql_from_description(spec: DatasetDescription, dialect: str, is_file: bool) -> str:
    """Our SQL writer (4.6 `create_dataset`): every name quoted, every value a literal, so the text the model
    gave can't change the statement's shape. Phase 02's checker reads it again when the dataset is saved."""
    aliases: dict[str, str] = {}
    froms: list[str] = []
    for index, ref in enumerate(spec.tables):
        alias = ref.alias or ref.table
        if alias in aliases:
            raise ToolError("invalid_input", f'Two tables are called "{alias}". Give one an alias.', "error")
        aliases[alias] = alias
        item = source.table_item(None if is_file else ref.schema_name, ref.table, dialect)
        named = f"{item} AS {source.quote(alias, dialect)}"
        if index == 0:
            froms.append(named)
        else:
            join = spec.joins[index - 1]
            on = f"{_ref(join.left, aliases, dialect)} = {_ref(join.right, aliases, dialect)}"
            froms.append(f"{'LEFT JOIN' if join.type == 'left' else 'JOIN'} {named} ON {on}")
    plain = spec.group_by or ([] if spec.measures else spec.columns)
    items = [f"{_ref(c, aliases, dialect)} AS {source.quote(c.rpartition('.')[2], dialect)}" for c in plain]
    for measure in spec.measures:
        if measure.column is None:
            if measure.aggregate != "count":
                raise ToolError("invalid_input", f"{measure.aggregate} needs a column.", "error")
            expression = "COUNT(*)"
        elif measure.aggregate == "count_distinct":
            expression = f"COUNT(DISTINCT {_ref(measure.column, aliases, dialect)})"
        else:
            expression = f"{AGG_SQL[measure.aggregate]}({_ref(measure.column, aliases, dialect)})"
        items.append(f"{expression} AS {source.quote(measure.name, dialect)}")
    sql = f"SELECT {', '.join(items) or '*'}\nFROM {' '.join(froms)}"
    where = [_filter_sql(f, aliases, dialect) for f in spec.filters]
    if where:
        sql += "\nWHERE " + " AND ".join(where)
    if spec.measures and spec.group_by:
        sql += "\nGROUP BY " + ", ".join(_ref(c, aliases, dialect) for c in spec.group_by)
    return sql


def dataset_source(ctx: ToolContext, connection: Connection, args: CreateDatasetIn) -> dict[str, Any]:
    """The dataset service's body for this source, refused for a member any rule covers on this database (the
    "new dataset from protected data" rule)."""
    if not ctx.can(datasets.BYPASS) and results.covered_on_connection(ctx.db, ctx.user_id, connection.id):
        raise ToolError("protected_data", PROTECTED)
    cfg = connections.config_from_row(ctx.db, connection)
    dialect = checker.dialect_of(cfg)
    if args.table is not None:
        item = source.table_item(None if cfg.spec.is_file else args.table.schema_name, args.table.table, dialect)
        return {
            "connection_id": connection.id,
            "source_type": "table",
            "schema_name": args.table.schema_name,
            "table_name": args.table.table,
            "sql_text": None,
            "shown_sql": f"SELECT * FROM {item}",  # noqa: S608 - a quoted table name
        }
    assert args.description is not None
    sql = sql_from_description(args.description, dialect, cfg.spec.is_file)
    return {"connection_id": connection.id, "source_type": "sql", "schema_name": None, "table_name": None,
            "sql_text": sql, "shown_sql": sql}  # fmt: skip


@tool(
    "create_dataset",
    group="charts",
    description="Create a dataset owned by the member from one table, or from a description of tables, joins, "
    "filters and totals (the server writes the SQL).",
    input_model=CreateDatasetIn,
    risk="write",
    rights=(DATASETS_MANAGE, DATABASES_READ),
    step_label="Saving the change",
)
def create_dataset(ctx: ToolContext, args: CreateDatasetIn) -> ToolResult:
    connection = connection_for(ctx, args.connection)
    body = dataset_source(ctx, connection, args)
    if approvals.needs_policy_approval(ctx):
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Create the dataset "{args.name}"',
            reasons=[approvals.STRICT_REASON],
            details=[{"label": "Source", "value": connection.name}, {"label": "SQL", "value": body["shown_sql"]}],
        )
    body.pop("shown_sql")
    dataset, _ = datasets.create(
        ctx.db, ctx.organization_id, ctx.user_id, ctx.can(datasets.BYPASS), {**body, "name": args.name}
    )
    state = changes.dataset_state(dataset)
    change = Change(
        "create", "dataset", dataset.id, dataset.name, f'Created the dataset "{dataset.name}"', None, state,
        changes.fingerprint(state),
    )  # fmt: skip
    content = {
        "dataset": ctx.code("dataset", dataset.id),
        "name": dataset.name,
        "columns": [c.column_name for c in source.dataset_columns(ctx.db, dataset.id)],
        "status": "saved",
        "url": app_url(ctx, f"/app/datasets/{dataset.id}"),
        "note": SAVED_NOTE.format(things="datasets"),
    }
    return ToolResult(content=content, changes=[change], summary=f'Created the dataset "{dataset.name}"'[:400])


class ProposeDatasetIn(CreateDatasetIn):
    reason: str | None = Field(None, max_length=300, description="Why this dataset, in a sentence")


@tool(
    "propose_dataset",
    group="charts",
    description="Show a dataset proposal with the SQL the server would use and its columns. Nothing is saved.",
    input_model=ProposeDatasetIn,
    rights=(DATABASES_READ,),
    surfaces=("insight_ai",),  # never offered to AI clients (plan 09 4.4)
    step_label="Preparing a draft",
)
def propose_dataset(ctx: ToolContext, args: ProposeDatasetIn) -> ToolResult:
    connection = connection_for(ctx, args.connection)
    body = dataset_source(ctx, connection, args)
    checked = datasets.validate(ctx.db, ctx.user_id, ctx.can(datasets.BYPASS), dict(body))
    columns = [c["name"] for c in checked["columns"]]
    problems = [] if checked["valid"] else [{"slot": "source", "code": checked["error"]["code"],
                                              "message": checked["error"]["message"]}]  # fmt: skip
    spec = arguments_of(args)
    spec.pop("reason", None)
    row = proposals.store(ctx, "dataset", spec)
    preview = {"sql": body["shown_sql"], "columns": columns, "source": "table" if args.table else "description"}
    card = proposals.block(
        ctx, row, kind="dataset", title=args.name, spec=spec, valid=not problems, problems=problems,
        preview=preview, connection_name=connection.name, reason=args.reason,
    )  # fmt: skip
    content = {"proposal": card["proposal"], "sql": body["shown_sql"], "columns": columns, "valid": not problems,
               "problems": problems}  # fmt: skip
    return ToolResult(content=content, ui_blocks=[card])
