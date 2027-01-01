"""The chart SQL builder (plan 04 sections 4.6 and 4.8).

The query wraps the dataset as `__source_sub` (app/datasets/source.py) and reads it like this:

    SELECT
      "region" AS "region",
      SUM("revenue") AS "revenue"
    FROM (<dataset sql>
    ) AS __source_sub
    GROUP BY "region"
    ORDER BY "region" ASC
    LIMIT 501

Pieces are written in DuckDB SQL (for example `DATE_TRUNC('day', TRY_CAST(...))`) and translated
with sqlglot for other databases. Filter values are written as escaped literals by sqlglot, never pasted.
Three further rules (plan 9 #15): a text X is ordered (so bars don't reshuffle between runs),
raw mode is a plain SELECT with no GROUP BY (so equal rows aren't merged), and the shown time grain is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import sqlglot
from sqlglot import exp
from sqlglot.errors import ErrorLevel

from app.charts import configs
from app.charts.configs import Measure, Plan
from app.core.envelope import ApiError
from app.datasets import source

PLACEHOLDER = "__dvslot__"
TOP_ALIAS = "__top"
TOP_KEY = "__key"
LIKE_ESCAPE = "\\"

TEXT_OPS = ("=", "!=", "in", "not_in", "contains", "not_contains", "starts_with")
COMPARE_OPS = {">": ">", ">=": ">=", "<": "<", "<=": "<="}
NULL_OPS = {"is_null": "IS NULL", "is_not_null": "IS NOT NULL"}
OPERATORS = (*TEXT_OPS, *COMPARE_OPS, *NULL_OPS, "between", "date_range")

PRESETS = (
    "today", "yesterday", "last_7_days", "last_30_days", "last_90_days", "this_month", "last_month",
    "this_quarter", "this_year", "last_year",
    # The dashboard date popover's longer list (plan 05 3.25).
    "all_time", "last_14_days", "this_week", "last_week", "last_quarter", "last_12_months", "year_to_date",
)  # fmt: skip


class ChartQueryError(ApiError):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(422, code, message, details)


@dataclass
class Sources:
    """What names mean in this chart: dataset columns, dataset metrics and the chart's own fields.

    Formulas (dataset metrics, chart fields) come translated, with any calculated column they use written
    out in place, so only a dataset calculated column named directly needs the middle layer.
    """

    dialect: str
    columns: set[str]
    calculated: set[str] = field(default_factory=set)  # dataset calculated columns
    metric_sql: dict[str, str] = field(default_factory=dict)  # dataset metric key -> aggregate SQL
    field_sql: dict[str, str] = field(default_factory=dict)  # chart field (one value per row) -> SQL
    measure_sql: dict[str, str] = field(default_factory=dict)  # chart field that adds up -> SQL

    def needed(self, names: set[str]) -> set[str]:
        """The dataset calculated columns these names use, for the middle layer."""
        return {n for n in names if n in self.calculated and n not in self.field_sql}


# --- SQL pieces --------------------------------------------------------------------------------------------------


def in_dialect(duck_sql: str, dialect: str, **slots: str) -> str:
    """A DuckDB template in the target dialect, with `{name}` slots filled by SQL already in that dialect."""
    text = duck_sql
    marks = {name: f"{PLACEHOLDER}{i}" for i, name in enumerate(slots)}
    for name, mark in marks.items():
        text = text.replace("{" + name + "}", mark)
    if dialect != "duckdb":
        text = sqlglot.transpile(text, read="duckdb", write=dialect, unsupported_level=ErrorLevel.IGNORE)[0]
    for name, mark in marks.items():
        text = text.replace(mark, slots[name])
    return text


def literal(value: Any, dialect: str) -> str:
    """One filter value as a safe SQL literal."""
    if isinstance(value, bool):
        return exp.Boolean(this=value).sql(dialect=dialect)
    if isinstance(value, int | float):
        if isinstance(value, float) and not math.isfinite(value):
            raise ChartQueryError("invalid_filter", "A filter value isn't a number.")
        return exp.Literal.number(value).sql(dialect=dialect)
    return exp.Literal.string(str(value)).sql(dialect=dialect)


def _like_literal(text: str, dialect: str, *, prefix: bool) -> str:
    escaped = text.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2).replace("%", "\\%").replace("_", "\\_")
    pattern = f"{escaped}%" if prefix else f"%{escaped}%"
    return literal(pattern.lower(), dialect)


class Builder:
    def __init__(self, sources: Sources, reader: source.Reader, week_start: int = 0) -> None:
        self.sources = sources
        self.reader = reader
        self.dialect = sources.dialect
        self.week_start = week_start  # for "This week" and "Last week"

    def quote(self, name: str) -> str:
        return source.quote(name, self.dialect)

    def column(self, name: str) -> str:
        """A row-level reference: a column, or a chart field's formula."""
        if name in self.sources.field_sql:
            return f"({self.sources.field_sql[name]})"
        if name in self.sources.columns:
            return self.quote(name)
        if name in self.sources.metric_sql or name in self.sources.measure_sql:
            raise ChartQueryError("wrong_kind", f'"{name}" adds rows up, so it can\'t be used here.')
        raise ChartQueryError("unknown_column", f'Column "{name}" is not in this dataset.', {"column": name})

    def grained(self, name: str, grain: str | None) -> str:
        col = self.column(name)
        if not grain:
            return col
        return in_dialect(f"DATE_TRUNC('{grain}', TRY_CAST({{c}} AS TIMESTAMP))", self.dialect, c=col)

    def measure(self, m: Measure) -> str:
        if m.column in self.sources.metric_sql:
            return self.sources.metric_sql[m.column]
        if m.column in self.sources.measure_sql:
            return self.sources.measure_sql[m.column]
        col = self.column(m.column)
        agg = m.aggregation
        if agg == "count_distinct":
            return f"COUNT(DISTINCT {col})"
        if agg in ("first", "last"):
            if self.dialect == "duckdb":
                return f"{agg.upper()}({col})"
            return f"{'MIN' if agg == 'first' else 'MAX'}({col})"
        return f"{agg.upper()}({col})"

    # --- filters (4.8) -------------------------------------------------------------------------------------

    def condition(self, item: dict[str, Any], tz: str) -> str:
        column = str(item.get("column") or "")
        op = str(item.get("op") or "=")
        value = item.get("value")
        if op not in OPERATORS:
            raise ChartQueryError("invalid_filter", f'"{op}" isn\'t a filter operator.')
        col = self.column(column)
        d = self.dialect
        if op in NULL_OPS:
            return f"{col} {NULL_OPS[op]}"
        if op == "date_range":
            start, end = date_bounds(value, tz, self.week_start)
            parts = []
            stamp = in_dialect("TRY_CAST({c} AS TIMESTAMP)", d, c=col)
            if start is not None:
                parts.append(f"{stamp} >= " + in_dialect(f"CAST('{start.isoformat()} 00:00:00' AS TIMESTAMP)", d))
            if end is not None:
                parts.append(f"{stamp} < " + in_dialect(f"CAST('{end.isoformat()} 00:00:00' AS TIMESTAMP)", d))
            return " AND ".join(parts) if parts else "1 = 1"
        if op in ("contains", "not_contains", "starts_with"):
            text = in_dialect("LOWER(CAST({c} AS VARCHAR))", d, c=col)
            like = _like_literal(str(value), d, prefix=op == "starts_with")
            negate = "NOT " if op == "not_contains" else ""
            return f"{text} {negate}LIKE {like} ESCAPE {literal(LIKE_ESCAPE, d)}"
        if op == "between":
            if not isinstance(value, list) or len(value) != 2:
                raise ChartQueryError("invalid_filter", "Between needs two values.")
            return f"{col} BETWEEN {literal(value[0], d)} AND {literal(value[1], d)}"
        if op in COMPARE_OPS:
            return f"{col} {COMPARE_OPS[op]} {literal(value, d)}"
        values = value if isinstance(value, list) else [value]
        listed = ", ".join(literal(v, d) for v in values)
        if op in ("in", "not_in") or len(values) > 1:
            negate = "NOT " if op in ("not_in", "!=") else ""
            return f"{col} {negate}IN ({listed})"
        return f"{col} {'<>' if op == '!=' else '='} {listed}"


def _start_of_quarter(day: date) -> date:
    return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def preset_bounds(preset: str, today: date, week_start: int = 0) -> tuple[date, date]:
    """[start, end) of a date preset, in whole days. `week_start` 0 is Monday (workspace preferences)."""
    tomorrow = today + timedelta(days=1)
    month = today.replace(day=1)
    week = today - timedelta(days=(today.weekday() - week_start) % 7)
    match preset:
        case "today":
            return today, tomorrow
        case "yesterday":
            return today - timedelta(days=1), today
        case "last_7_days" | "last_14_days" | "last_30_days" | "last_90_days":
            days = int(preset.split("_")[1])
            return tomorrow - timedelta(days=days), tomorrow
        case "this_week":
            return week, week + timedelta(days=7)
        case "last_week":
            return week - timedelta(days=7), week
        case "last_quarter":
            quarter = _start_of_quarter(today)
            return _add_months(quarter, -3), quarter
        case "last_12_months":
            return _add_months(month, -11), _add_months(month, 1)
        case "year_to_date":
            return date(today.year, 1, 1), tomorrow
        case "this_month":
            return month, _add_months(month, 1)
        case "last_month":
            return _add_months(month, -1), month
        case "this_quarter":
            quarter = _start_of_quarter(today)
            return quarter, _add_months(quarter, 3)
        case "this_year":
            return date(today.year, 1, 1), date(today.year + 1, 1, 1)
        case "last_year":
            return date(today.year - 1, 1, 1), date(today.year, 1, 1)
    raise ChartQueryError("invalid_filter", f'"{preset}" isn\'t a date range.')


def _parse_day(raw: Any) -> date | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw)[:10]).date()
    except ValueError as err:
        raise ChartQueryError("invalid_filter", f'"{raw}" isn\'t a date.') from err


def date_bounds(value: Any, tz: str, week_start: int = 0) -> tuple[date | None, date | None]:
    """A date filter's [start, end) days: a preset in the workspace time zone, or start and end dates
    (the end day included). "All time" has no bounds."""
    if isinstance(value, str):
        value = {"preset": value}
    if not isinstance(value, dict):
        return None, None
    preset = value.get("preset")
    if preset == "all_time":
        return None, None
    if preset:
        try:
            today = datetime.now(ZoneInfo(tz)).date()
        except (KeyError, ValueError):
            today = datetime.now(ZoneInfo("UTC")).date()
        return preset_bounds(str(preset), today, week_start)
    start = _parse_day(value.get("start"))
    end = _parse_day(value.get("end"))
    return start, (end + timedelta(days=1)) if end else None


# --- The query ---------------------------------------------------------------------------------------------------


def _limit_sql(select_body: str, limit: int, dialect: str) -> str:
    if dialect == "tsql":
        return select_body.replace("SELECT\n", f"SELECT TOP {int(limit)}\n", 1)
    if dialect == "oracle":
        return f"{select_body}\nFETCH FIRST {int(limit)} ROWS ONLY"
    return f"{select_body}\nLIMIT {int(limit)}"


# Dialects whose ORDER BY takes NULLS LAST. MySQL and SQL Server have no such clause, and they already put an
# empty value last in a DESC order.
_NULLS_LAST = frozenset({"athena", "bigquery", "clickhouse", "duckdb", "oracle", "postgres", "redshift", "snowflake"})


def _desc(expr: str, dialect: str) -> str:
    """Largest first, empty values last: Postgres puts NULL first in a DESC order, so a Top N of customers by
    revenue would pick the ones with no orders."""
    return f"{expr} DESC NULLS LAST" if dialect in _NULLS_LAST else f"{expr} DESC"


def build(
    builder: Builder,
    built: Plan,
    config: dict[str, Any],
    *,
    row_limit: int,
    tz: str,
    extra_filters: list[dict[str, Any]] | None = None,
) -> str:
    """The chart's SQL, reading at most `row_limit + 1` rows so a cut-off can be noticed."""
    d = builder.dialect
    filters = [*configs.applied_filters(config), *(extra_filters or [])]
    names = set(built.output_columns) | {m.column for m in built.measures} | set(built.dimensions)
    names |= {str(f.get("column")) for f in filters}
    from_clause = builder.reader.from_clause(builder.sources.needed(names))

    where = [builder.condition(f, tz) for f in filters]
    order: list[str] = []
    group: list[str] = []
    items: list[str] = []
    limit = row_limit + 1

    if built.raw:
        items = [f"{builder.column(c)} AS {builder.quote(c)}" for c in built.raw_columns]
    else:
        dim_sql = {c: builder.grained(c, built.time_grains.get(c)) for c in built.dimensions}
        items = [f"{dim_sql[c]} AS {builder.quote(c)}" for c in built.dimensions]
        items += [f"{builder.measure(m)} AS {builder.quote(m.alias)}" for m in built.measures]
        group = [dim_sql[c] for c in built.dimensions]

        top_n = config.get("topN")
        first = built.first_measure
        sort = config.get("sort")
        sorted_by_user = isinstance(sort, dict) and bool(sort.get("column"))
        if isinstance(top_n, int) and not isinstance(top_n, bool) and top_n > 0 and first and built.dimensions:
            if len(built.dimensions) == 1 and not sorted_by_user:
                limit = min(limit, top_n)
                order = [_desc(builder.quote(first.alias), d)]
            else:
                # Keep the top N values of the first dimension, then group as usual (4.6 Top N).
                key = dim_sql[built.dimensions[0]]
                inner_where = f"\nWHERE {' AND '.join(where)}" if where else ""
                ranked = _limit_sql(
                    f"SELECT\n  {key} AS {TOP_KEY}\nFROM {from_clause}{inner_where}\nGROUP BY {key}\n"
                    f"ORDER BY {_desc(builder.measure(first), d)}",
                    top_n,
                    d,
                )
                where.append(f"{key} IN (SELECT {TOP_KEY} FROM ({ranked}) {TOP_ALIAS})")  # noqa: S608 - built here

    sort = config.get("sort")
    if isinstance(sort, dict) and sort.get("column"):
        target = str(sort["column"])
        alias = next((m.alias for m in built.measures if m.column == target), target)
        if alias in built.output_columns:
            quoted = builder.quote(alias)
            ascending = str(sort.get("dir", "desc")).lower() == "asc"
            order = [f"{quoted} ASC" if ascending else _desc(quoted, d)]
    if not order and not built.raw and built.dimensions:
        order = [f"{builder.quote(c)} ASC" for c in built.dimensions]

    body = "SELECT\n  " + ",\n  ".join(items) + f"\nFROM {from_clause}"
    if where:
        body += "\nWHERE " + " AND ".join(f"({w})" if " OR " in w else w for w in where)
    if group:
        body += "\nGROUP BY " + ", ".join(group)
    if order:
        body += "\nORDER BY " + ", ".join(order)
    return _limit_sql(body, limit, d)
