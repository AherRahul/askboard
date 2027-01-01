"""Insight AI's core data tools (plan 08 sections 4.6, 4.7 and 4.10): `list_datasets`, `describe_dataset`,
`find_values` and `query_dataset`.

Everything here reads through the app's own paths with the member's rights at the moment of the call:

- datasets are opened through the role scopes (phase 07 reach), so one out of reach is "not found";
- columns a column rule hides from the member are left out of every reply, and naming one is refused as an
  unknown column (4.7 "Hidden columns never appear in tool output");
- rows go through phase 04's chart query path (`chart_service.run`), where phase 07's security hook applies the
  member's row rules, so a covered member never gets hidden rows (`rls_applied` says when rules applied).

The helpers at the top (`dataset_for`, `visible_columns`, `rules_applied`, `app_url`, cursors) are shared by the
chart, dashboard and semantic tools.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.ai import results
from app.ai.tools.base import ToolContext, ToolError, ToolResult, not_found, rows_payload
from app.ai.tools.registry import tool
from app.charts import query
from app.config import get_settings
from app.connections import metadata
from app.core.envelope import ApiError
from app.datasets import columns as dataset_columns
from app.datasets import formula, source
from app.datasets import service as datasets
from app.governance import reach
from app.governance.policies import enforce
from app.models import DataContextColumn, Dataset, DatasetColumn, DatasetMetric
from app.sqllab import checker, guardrails, jobs, runner
from app.sqllab.values import json_value

READ = "datasets.read"
DATABASES_READ = "databases.read"
PII_REFUSED = "This column holds personal data, so its values aren't shared."
UNKNOWN_COLUMN = 'Column "{name}" is not in this dataset.'
NO_TABLE_COLUMN = 'There\'s no column called "{name}" in this table.'
BAD_CURSOR = "That cursor isn't one this tool gave out. Leave it out to start from the first page."
MORE_ROWS = "More rows exist than the limit. Ask for fewer rows (filters, a top N) or a higher limit."

# The formula function behind each aggregate the model may ask for (phase 03's formula language).
FORMULA_OF = {
    "sum": "SUM", "avg": "AVG", "min": "MIN", "max": "MAX", "count": "COUNT", "count_distinct": "DISTINCTCOUNT",
}  # fmt: skip
Operator = Literal[
    "=", "!=", "in", "not_in", "contains", "not_contains", "starts_with", ">", ">=", "<", "<=", "is_null",
    "is_not_null", "between", "date_range",
]  # fmt: skip


# --- Shared helpers -------------------------------------------------------------------------------------------------


def app_url(ctx: ToolContext, path: str) -> str:
    """A full link into the member's workspace (what "Open ↗" and the tool outputs' `url` carry)."""
    organization = ctx.auth.organization
    slug = organization.slug if organization is not None else ""
    return f"{get_settings().workspace_url(slug)}{path}"


def dataset_for(ctx: ToolContext, code: object, right: str = READ) -> Dataset:
    """The dataset behind a code, if the member reaches it through `right` (role scopes, phase 07) and the chat's
    database scope allows it. Anything else is "not found", like a made-up code."""
    dataset_id = ctx.id_of("dataset", code)
    dataset = ctx.db.get(Dataset, dataset_id)
    if dataset is None or not reach.reaches(ctx.db, ctx.auth, "dataset", dataset.id, dataset.created_by, right):
        raise not_found("dataset", code)
    ctx.check_scope(dataset.connection_id)
    return dataset


def hidden_columns(ctx: ToolContext, dataset: Dataset) -> set[str]:
    return enforce.hidden_names(ctx.db, ctx.user_id, dataset)


def visible_columns(ctx: ToolContext, dataset: Dataset) -> list[DatasetColumn]:
    """The dataset's columns without those a column rule hides from the member (calculated ones built on them
    included)."""
    hidden = hidden_columns(ctx, dataset)
    return [c for c in source.dataset_columns(ctx.db, dataset.id) if c.column_name not in hidden]


def visible_metrics(ctx: ToolContext, dataset: Dataset) -> list[DatasetMetric]:
    """Active dataset metrics whose formula reads no hidden column (the formula would name it)."""
    hidden = {h.lower() for h in hidden_columns(ctx, dataset)}
    found = ctx.db.scalars(
        select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id, DatasetMetric.is_active.is_(True))
    )
    return [m for m in found if not {n.lower() for n in formula.names_used(m.expression)} & hidden]


def rules_applied(ctx: ToolContext, dataset: Dataset) -> bool:
    """Whether a row rule covers the member on this dataset (the "Row-level security" badge, 3.8)."""
    shield, _ = enforce.shield_of(ctx.db, ctx.user_id, dataset)
    return shield is not None and (bool(shield.row_rules) or shield.blocked)


def resolve(names: list[str], wanted: str) -> str | None:
    """A column name as stored: exact, else the one name equal to it ignoring case."""
    if wanted in names:
        return wanted
    lowered = [n for n in names if n.lower() == wanted.lower()]
    return lowered[0] if len(lowered) == 1 else None


def column_named(ctx: ToolContext, dataset: Dataset, wanted: str, columns: list[DatasetColumn] | None = None) -> str:
    """A visible column's stored name, or the unknown-column refusal (hidden columns get the same answer)."""
    names = [c.column_name for c in (columns if columns is not None else visible_columns(ctx, dataset))]
    found = resolve(names, wanted)
    if found is None:
        raise ToolError("unknown_column", UNKNOWN_COLUMN.format(name=wanted))
    return found


def page_of(cursor: str | None) -> int:
    """Cursors are page numbers as text; anything else is refused."""
    if cursor is None:
        return 1
    if not cursor.isdigit() or int(cursor) < 1:
        raise ToolError("invalid_cursor", BAD_CURSOR, "error")
    return int(cursor)


def next_cursor(page: int, page_size: int, total: int) -> str | None:
    return str(page + 1) if page * page_size < total else None


def dataset_step(
    ctx: ToolContext, tool_name: str, dataset: Dataset, row_count: int, rls: bool, fingerprint: str
) -> dict[str, Any]:
    """A How I got this entry for a read of a dataset (brief contract 5; dataset reads show no code)."""
    return {
        "tool": tool_name,
        "source_type": "dataset",
        "source_id": dataset.id,
        "source_name": dataset.name,
        "row_count": row_count,
        "rls_applied": rls,
        "unfiltered": False,
        "fingerprint": fingerprint,
        "verified": False,
    }


# --- list_datasets ---------------------------------------------------------------------------------------------------


class ListDatasetsIn(BaseModel):
    q: str | None = Field(None, max_length=200, description="Words in the name or description")
    connection: str | None = Field(None, description="Only datasets on this source (conn_ code)")
    limit: int = Field(20, ge=1, le=50, description="How many to return")
    cursor: str | None = Field(None, description="next_cursor from the previous page")


@tool(
    "list_datasets",
    group="core",
    description="List the datasets the member can use, with their codes. Search by name with q.",
    input_model=ListDatasetsIn,
    rights=(READ,),
    step_label="Reading the dataset",
)
def list_datasets(ctx: ToolContext, args: ListDatasetsIn) -> ToolResult:
    connection_id = ctx.id_of("connection", args.connection) if args.connection else None
    ctx.check_scope(connection_id)
    connection_id = connection_id or ctx.caller.scope_connection_id
    page = page_of(args.cursor)
    rows, total = datasets.list_rows(
        ctx.db,
        q=args.q or "",
        source_type=None,
        query_mode=None,
        connection_id=connection_id,
        certification=None,
        sort="name",
        page=page,
        page_size=args.limit,
        limit=reach.clause(ctx.db, ctx.auth, "dataset", READ),
    )
    items = [
        {
            "dataset": ctx.code("dataset", r["id"]),
            "name": r["name"],
            "description": r["description"],
            "source_type": r["source_type"],
            "connection": ctx.code("connection", r["connection_id"]) if r["connection_id"] else None,
            "connection_name": r["connection_name"],
        }
        for r in rows
    ]
    return ToolResult(content={"datasets": items, "next_cursor": next_cursor(page, args.limit, total)})


# --- describe_dataset ------------------------------------------------------------------------------------------------


class DescribeDatasetIn(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...)")


def column_entry(column: DatasetColumn) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "name": column.column_name,
        "label": column.label,
        "type": column.data_type,
        "description": column.description,
        "is_temporal": bool(column.is_temporal),
    }
    if column.is_pii:
        entry["personal_data"] = True  # find_values refuses it; queries may still show it
    return entry


def metric_entry(metric: DatasetMetric) -> dict[str, Any]:
    return {
        "name": metric.metric_name,
        "label": metric.label,
        "expression": metric.expression,
        "format": metric.format_pattern,
        "description": metric.description,
    }


def time_range(ctx: ToolContext, dataset: Dataset, columns: list[DatasetColumn]) -> dict[str, Any] | None:
    """The first and last date of the main date column, read with the member's row rules (so it can't hint at
    rows they don't see). None when there is no date column or the read fails."""
    temporal = [c for c in columns if c.is_temporal]
    if not temporal:
        return None
    main = next((c for c in temporal if c.default_datetime), temporal[0])
    name = main.column_name
    spec = {
        "chart_type": None,
        "limit": 1,
        "config": {
            "metrics": ["first_date", "last_date"],
            "calculatedFields": [
                {"name": "first_date", "formula": f"MIN([{name}])"},
                {"name": "last_date", "formula": f"MAX([{name}])"},
            ],
        },
    }
    try:
        ran = results.run_dataset_spec(ctx.db, ctx.user_id, dataset, spec)
    except ApiError:  # a source that can't be read still describes; the dates are a nice-to-have
        return None
    first = ran.rows[0] if ran.rows else {}
    return {"column": name, "min": first.get("first_date"), "max": first.get("last_date")}


def describe(ctx: ToolContext, dataset: Dataset) -> dict[str, Any]:
    """What `describe_dataset` returns (also `update_dataset_semantics`' reply)."""
    columns = sorted(visible_columns(ctx, dataset), key=lambda c: c.position)
    return {
        "dataset": ctx.code("dataset", dataset.id),
        "name": dataset.name,
        "description": dataset.description,
        "columns": [column_entry(c) for c in columns],
        "metrics": [metric_entry(m) for m in visible_metrics(ctx, dataset)],
        "time_range": time_range(ctx, dataset, columns),
        "url": app_url(ctx, f"/app/datasets/{dataset.id}"),
    }


@tool(
    "describe_dataset",
    group="core",
    description="A dataset's columns (name, label, type, description), metrics and date range. Read it before "
    "querying a dataset for the first time.",
    input_model=DescribeDatasetIn,
    rights=(READ,),
    step_label="Reading the dataset",
)
def describe_dataset(ctx: ToolContext, args: DescribeDatasetIn) -> ToolResult:
    return ToolResult(content=describe(ctx, dataset_for(ctx, args.dataset)))


# --- find_values -----------------------------------------------------------------------------------------------------


class FindValuesIn(BaseModel):
    dataset: str | None = Field(None, description="The dataset's code (ds_...); or give connection and table")
    connection: str | None = Field(None, description="A source's code (conn_...), with table")
    schema_name: str | None = Field(None, alias="schema", description="The table's schema, if not the default")
    table: str | None = Field(None, description="A table name, with connection")
    column: str = Field(description="The column whose values you want")
    search: str | None = Field(None, max_length=200, description="Only values containing this text")
    limit: int = Field(20, ge=1, le=50, description="How many values to return")

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def one_source(self) -> FindValuesIn:
        if (self.dataset is None) == (self.connection is None):
            raise ValueError("Give either dataset, or connection and table.")
        if self.connection is not None and not self.table:
            raise ValueError("Give the table with the connection.")
        return self


def _values_from_dataset(ctx: ToolContext, args: FindValuesIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset)
    columns = visible_columns(ctx, dataset)
    name = column_named(ctx, dataset, args.column, columns)
    found = next(c for c in columns if c.column_name == name)
    if found.is_pii or dataset_columns.pii_of(name, []) is not None:
        raise ToolError("personal_data", PII_REFUSED)
    filters = [{"column": name, "op": "contains", "value": args.search}] if args.search else []
    # The values, most frequent first: one group per value, counted (the query path sorts a column by its measure).
    values_spec = {
        "chart_type": None,
        "limit": args.limit,
        "config": {
            "dimensions": [name],
            "metrics": [name],
            "metricAggregations": {name: "count"},
            "sort": {"column": name, "dir": "desc"},
            "filters": filters,
        },
    }
    ran = results.run_dataset_spec(ctx.db, ctx.user_id, dataset, values_spec)
    values = [row.get(name) for row in ran.rows if row.get(name) is not None]
    count_spec = {
        "chart_type": None,
        "limit": 1,
        "config": {"metrics": [name], "metricAggregations": {name: "count_distinct"}, "filters": filters},
    }
    counted = results.run_dataset_spec(ctx.db, ctx.user_id, dataset, count_spec)
    distinct = counted.rows[0].get(name) if counted.rows else len(values)
    fingerprint = results.dataset_fingerprint(ctx.db, ctx.user_id, dataset)
    step = dataset_step(ctx, "find_values", dataset, len(values), rules_applied(ctx, dataset), fingerprint)
    content = {"values": values, "distinct_count": distinct, "truncated": ran.truncated}
    return ToolResult(content=content, steps=[step])


def _values_from_table(ctx: ToolContext, args: FindValuesIn) -> ToolResult:
    """A documented table (no dataset): raw reads, so a member any row rule covers on this connection is refused
    exactly as in SQL Lab (phase 07's raw-access guard)."""
    from app.ai import context  # agent C's Data Context module: the live table list and personal-data flags

    ctx.require(DATABASES_READ)
    connection_id = ctx.id_of("connection", args.connection)
    ctx.check_scope(connection_id)
    row = context.connection_row(ctx.db, ctx.auth, connection_id)
    _, cfg = jobs.usable_connection(ctx.db, ctx.user_id, ctx.can(datasets.BYPASS), row.id)
    listing = context.live_listing(ctx.db, row)
    live = context.require_table(listing, args.schema_name, args.table or "")
    described = metadata.columns(cfg, live.actual_schema, live.table)
    names = [str(c["name"]) for c in described]
    name = resolve(names, args.column)
    if name is None:
        raise ToolError("unknown_column", NO_TABLE_COLUMN.format(name=args.column))
    stored = context.stored_table(ctx.db, row.id, live.schema, live.table)
    flagged = context.flagged_pii(ctx.db, row.id, live)
    if stored is not None:
        flagged |= {
            str(n).lower()
            for n in ctx.db.scalars(
                select(DataContextColumn.name).where(
                    DataContextColumn.table_id == stored.id, DataContextColumn.is_pii.is_(True)
                )
            )
        }
    if name.lower() in flagged or dataset_columns.pii_of(name, []) is not None:
        raise ToolError("personal_data", PII_REFUSED)

    dialect = checker.dialect_of(cfg)
    quoted = source.quote(name, dialect)
    item = source.table_item(None if cfg.spec.is_file else live.actual_schema, live.table, dialect)
    where = f"{quoted} IS NOT NULL"
    if args.search:
        lowered = query.in_dialect("LOWER(CAST({c} AS VARCHAR))", dialect, c=quoted)
        pattern = query.literal("%" + args.search.lower().replace("%", "").replace("_", "") + "%", dialect)
        where += f" AND {lowered} LIKE {pattern}"
    schema = None if cfg.spec.is_file else live.actual_schema
    timeout = guardrails.read_for(ctx.db, ctx.organization_id).timeout_seconds
    distinct_sql = source.limited(f"DISTINCT {quoted}", item, args.limit + 1, dialect, where)
    count_sql = source.limited(f"COUNT(DISTINCT {quoted})", item, None, dialect, where)
    try:
        fetched = runner.fetch_rows(cfg, distinct_sql, schema, timeout_s=timeout, max_rows=args.limit + 1)
        counted = runner.fetch_rows(cfg, count_sql, schema, timeout_s=timeout, max_rows=1)
    except runner.Stopped as stop:
        raise ToolError("query_timeout", runner.timeout_message(timeout), "error") from stop
    except runner.QueryFailed as failure:
        raise ToolError("query_failed", failure.message, "error") from failure
    values = [json_value(r[0]) for r in fetched.rows[: args.limit]]
    distinct = json_value(counted.rows[0][0]) if counted.rows else len(values)
    step = {
        "tool": "find_values",
        "source_type": "table",
        "source_id": row.id,
        "source_name": live.table,
        "row_count": len(values),
        "rls_applied": False,
        "unfiltered": False,
        "fingerprint": results.fingerprint_for(ctx.db, ctx.auth, "table", row.id),
        "verified": False,
    }
    content = {"values": values, "distinct_count": distinct, "truncated": len(fetched.rows) > args.limit}
    return ToolResult(content=content, steps=[step])


@tool(
    "find_values",
    group="core",
    description="The real values in a column (most frequent first), so filters match what exists. Give a dataset, "
    "or a connection and table.",
    input_model=FindValuesIn,
    rights=(READ,),
    step_label="Checking the values",
)
def find_values(ctx: ToolContext, args: FindValuesIn) -> ToolResult:
    if args.dataset is not None:
        return _values_from_dataset(ctx, args)
    return _values_from_table(ctx, args)


# --- query_dataset ---------------------------------------------------------------------------------------------------


class QueryMetric(BaseModel):
    column: str | None = Field(None, description="The column to aggregate; leave out with count to count rows")
    aggregate: Literal["sum", "avg", "min", "max", "count", "count_distinct"] = Field("sum")
    name: str | None = Field(None, max_length=60, description="Name of the result column")


class QueryFilter(BaseModel):
    column: str
    operator: Operator = Field("=", description="in/not_in take a list; between takes [low, high]")
    value: Any = Field(None, description='date_range takes a preset such as "last_30_days" or {start, end}')


class QueryTime(BaseModel):
    column: str = Field(description="A date column")
    grain: Literal["day", "week", "month", "quarter", "year"] | None = Field(None, description="Group by this grain")
    range: str | dict[str, str] | None = Field(
        None, description='A preset ("last_30_days", "this_year", ...) or {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}'
    )


class QuerySort(BaseModel):
    column: str = Field(description="A dimension or a result column name")
    direction: Literal["asc", "desc"] = "desc"


class QueryDatasetIn(BaseModel):
    dataset: str | None = Field(None, description="The dataset's code (ds_...)")
    verified_answer: str | None = Field(None, description="Run this verified answer (va_...) instead")
    metrics: list[str | QueryMetric] = Field(
        default_factory=list, description="Metric names, column names (summed) or {column, aggregate, name}"
    )
    dimensions: list[str] = Field(default_factory=list, description="Columns to group by")
    filters: list[QueryFilter] = Field(default_factory=list)
    time: QueryTime | None = None
    sort: list[QuerySort] = Field(default_factory=list, max_length=1, description="At most one sort")
    limit: int = Field(100, ge=1, le=1000, description="Rows to return")

    @model_validator(mode="after")
    def one_source(self) -> QueryDatasetIn:
        if (self.dataset is None) == (self.verified_answer is None):
            raise ValueError("Give either dataset or verified_answer.")
        if self.dataset is not None and not (self.metrics or self.dimensions or (self.time and self.time.grain)):
            raise ValueError("Ask for at least one metric or dimension.")
        return self


_AGGREGATE_WORDS = {
    "avg": "Average",
    "min": "Lowest",
    "max": "Highest",
    "count": "Count of",
    "count_distinct": "Unique",
}


def _metric_label(name: str | None, aggregate: str, column: DatasetColumn) -> str:
    """The heading of an aggregated result column, which chart legends show. A name the model wrote in words
    ("Orders shipped") is kept; an alias ("gmv_ly") reads as code in a legend, so the column's own label stands in,
    with the aggregate in words when it isn't a sum ("Average GMV")."""
    if name and " " in name.strip():
        return name
    label = column.label or column.column_name
    return label if aggregate == "sum" else f"{_AGGREGATE_WORDS[aggregate]} {label}"


class _Plan:
    """The chart-path config a query_dataset call becomes, and the result's column list."""

    def __init__(self) -> None:
        self.config: dict[str, Any] = {"dimensions": [], "metrics": [], "metricAggregations": {}}
        self.calculated: list[dict[str, str]] = []
        self.columns: list[dict[str, Any]] = []
        self.outputs: set[str] = set()

    def output(self, name: str, kind: str, label: str | None) -> None:
        if name in self.outputs:
            raise ToolError("invalid_input", f'Two result columns are called "{name}". Give one another name.', "error")
        self.outputs.add(name)
        self.columns.append({"name": name, "type": kind, "label": label or name})


def _build(ctx: ToolContext, dataset: Dataset, args: QueryDatasetIn) -> _Plan:
    columns = visible_columns(ctx, dataset)
    by_name = {c.column_name: c for c in columns}
    metrics = {m.metric_name: m for m in visible_metrics(ctx, dataset)}
    plan = _Plan()
    config = plan.config

    def col(wanted: str) -> DatasetColumn:
        return by_name[column_named(ctx, dataset, wanted, columns)]

    dimensions = [col(d).column_name for d in args.dimensions]
    if args.time is not None:
        time_column = col(args.time.column).column_name
        if args.time.grain:
            if time_column not in dimensions:
                dimensions.append(time_column)
            config["timeGrains"] = {time_column: args.time.grain}
        if args.time.range:
            range_value: Any = args.time.range
            config.setdefault("filters", []).append({"column": time_column, "op": "date_range", "value": range_value})
    for name in dict.fromkeys(dimensions):
        config["dimensions"].append(name)
        plan.output(name, by_name[name].data_type, by_name[name].label)

    for item in args.metrics:
        if isinstance(item, str):
            if item in metrics:  # a dataset metric: its formula, its label
                config["metrics"].append(item)
                plan.output(item, "number", metrics[item].label)
                continue
            if resolve(list(by_name), item) is None:
                raise ToolError("unknown_column", UNKNOWN_COLUMN.format(name=item))
            item = QueryMetric(column=item, aggregate="sum", name=None)
        if item.column is None:
            if item.aggregate != "count":
                raise ToolError("invalid_input", f"{item.aggregate} needs a column.", "error")
            name = item.name or "row_count"
            plan.calculated.append({"name": name, "formula": "COUNTROWS()"})
            config["metrics"].append(name)
            plan.output(name, "number", "Rows")
            continue
        column = col(item.column)
        native = (
            item.name is None
            and column.column_name not in config["dimensions"]
            and column.column_name not in config["metrics"]
        )
        kind = column.data_type if item.aggregate in ("min", "max") else "number"
        if native:  # the plain path: the column itself, aggregated as asked
            config["metrics"].append(column.column_name)
            config["metricAggregations"][column.column_name] = item.aggregate
            plan.output(column.column_name, kind, column.label)
            continue
        name = item.name or f"{column.column_name}_{item.aggregate}"
        function = FORMULA_OF[item.aggregate]
        plan.calculated.append({"name": name, "formula": f"{function}([{column.column_name}])"})
        config["metrics"].append(name)
        plan.output(name, kind, _metric_label(item.name, item.aggregate, column))

    for given in args.filters:
        name = col(given.column).column_name
        config.setdefault("filters", []).append({"column": name, "op": given.operator, "value": given.value})
    if args.sort:
        wanted = args.sort[0].column
        target = wanted if wanted in plan.outputs else col(wanted).column_name
        config["sort"] = {"column": target, "dir": args.sort[0].direction}
    if plan.calculated:
        config["calculatedFields"] = plan.calculated
    return plan


def _query_verified(ctx: ToolContext, args: QueryDatasetIn) -> ToolResult:
    """Run a verified answer (brief contract 1: agent C's module checks rights, scope and rules)."""
    from app.ai.verified import run_verified_answer

    answer_id = ctx.id_of("verified_answer", args.verified_answer)
    run = run_verified_answer(ctx, answer_id, args.limit)
    names, rows = results.normalize_rows(run.columns, run.rows)
    fingerprint = results.fingerprint_for(ctx.db, ctx.auth, run.source_type, run.source_id)
    stored = results.store(
        ctx,
        source_type=run.source_type,
        source_id=run.source_id,
        query_spec={"kind": "verified_answer", "answer_id": answer_id, "limit": args.limit},
        columns=run.columns,
        rows=rows,
        row_count=run.row_count,
        fingerprint=fingerprint,
    )
    code = ctx.code("result", stored.id)
    step = {
        "tool": "query_dataset",
        "source_type": run.source_type,
        "source_id": run.source_id,
        "source_name": run.source_name,
        "row_count": run.row_count,
        "rls_applied": run.rls_applied,
        "unfiltered": run.unfiltered,
        "fingerprint": fingerprint,
        "code": run.sql,
        "verified": True,
        "result": code,
    }
    content = rows_payload(
        names,
        [[r.get(n) for n in names] for r in rows],
        run.row_count,
        result=code,
        rls_applied=run.rls_applied,
        cached=False,
        verified=True,
    )
    return ToolResult(content=content, steps=[step], unfiltered=run.unfiltered)


@tool(
    "query_dataset",
    group="core",
    description="Query a dataset: metrics, dimensions, filters, a time grain or range, sort and limit, with the "
    "member's row and column rules. Or run a verified answer. Returns a result code for render_chart.",
    input_model=QueryDatasetIn,
    rights=(READ,),
    step_label="Querying your data",
)
def query_dataset(ctx: ToolContext, args: QueryDatasetIn) -> ToolResult:
    if args.verified_answer is not None:
        return _query_verified(ctx, args)
    dataset = dataset_for(ctx, args.dataset)
    plan = _build(ctx, dataset, args)
    spec = {"kind": "dataset", "dataset_id": dataset.id, "chart_type": None, "config": plan.config, "limit": args.limit}
    ran = results.run_dataset_spec(ctx.db, ctx.user_id, dataset, spec)
    names = [c["name"] for c in plan.columns]
    rows = [{n: row.get(n) for n in names} for row in ran.rows]
    fingerprint = results.dataset_fingerprint(ctx.db, ctx.user_id, dataset)
    rls = rules_applied(ctx, dataset)
    stored = results.store(
        ctx,
        source_type="dataset",
        source_id=dataset.id,
        query_spec=spec,
        columns=plan.columns,
        rows=rows,
        row_count=len(rows),
        fingerprint=fingerprint,
    )
    code = ctx.code("result", stored.id)
    step = {**dataset_step(ctx, "query_dataset", dataset, len(rows), rls, fingerprint), "result": code}
    content = rows_payload(
        names, [[r[n] for n in names] for r in rows], len(rows), result=code, rls_applied=rls, cached=ran.cached
    )
    if ran.truncated:
        content["truncated"] = True
        content["note"] = MORE_ROWS
    return ToolResult(content=content, steps=[step])
