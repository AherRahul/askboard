"""The SQL of the processing steps (plan 10 section 4.16): Visual Transform, Filter, Join, Aggregate, Deduplicate,
Field Mapper, Clean NA and Sort Rows, run by DuckDB over the upstream steps' tables.

Nothing a person types becomes SQL text. Column names are checked against the columns that arrive and quoted
by sqlglot; values travel as parameters (`?`) cast to the column's type; functions, operators and directions
come from fixed lists. A Visual Transform expression ("status = Done", "sum(revenue) as total") is read with a
small grammar, not parsed as SQL.

Each builder returns a `Built(sql, params)` whose SQL selects from the upstream table name(s) it was given.
Errors are `StepProblem` with a sentence for the run panel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlglot import exp

from app.workflows import catalog

DIALECT = "duckdb"
MAX_LIMIT = 5_000_000

NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
           "UHUGEINT", "FLOAT", "REAL", "DOUBLE", "DECIMAL", "NUMERIC")  # fmt: skip
WHOLE = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "UTINYINT", "USMALLINT", "UINTEGER")
TEMPORAL = ("DATE", "TIMESTAMP", "TIME")

UNKNOWN_COLUMN = "{column} isn't in the data that arrives at this step."
PICK_COLUMN = "Pick a column."
BAD_NUMBER = "{value} isn't a number."
DUPLICATE_NAME = "Two columns would be called {name}."
EMPTY_EXPRESSION = "Write an expression."
UNREADABLE = 'We couldn\'t read "{text}". {hint}'
NO_COLUMNS_LEFT = "Keep at least one column."
NO_METRICS = "Add at least one metric."
NO_SORT_KEYS = "Add at least one sort key."
NO_CONDITIONS = "Add at least one condition."
NEEDS_TWO = "A join needs two inputs."
NOT_NUMERIC = "{column} isn't a number column, so it can't be summed or averaged."


class StepProblem(ValueError):
    """A step's settings that can't run on the data that arrives. `field` points at the setting."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


@dataclass
class Built:
    sql: str
    params: list[Any] = field(default_factory=list)


# --- Names and types -----------------------------------------------------------------------------------------------


def q(name: str) -> str:
    """A quoted identifier, written by sqlglot (inner quotes doubled)."""
    return exp.to_identifier(str(name), quoted=True).sql(dialect=DIALECT)


def base_type(type_name: str) -> str:
    return str(type_name or "").upper().split("(")[0].strip()


def is_numeric(type_name: str) -> bool:
    return base_type(type_name) in NUMERIC


def is_temporal(type_name: str) -> bool:
    return base_type(type_name).startswith(TEMPORAL)


def is_text(type_name: str) -> bool:
    return base_type(type_name) in ("VARCHAR", "TEXT", "STRING", "CHAR", "BPCHAR")


class Columns:
    """The columns that arrive at a step, by name (exact first, then without case)."""

    def __init__(self, columns: list[tuple[str, str]] | dict[str, str]) -> None:
        pairs = list(columns.items()) if isinstance(columns, dict) else list(columns)
        self.pairs = [(str(n), str(t)) for n, t in pairs]
        self.types = dict(self.pairs)
        self.lower: dict[str, str] = {}
        for name, _ in self.pairs:
            self.lower.setdefault(name.lower(), name)

    @property
    def names(self) -> list[str]:
        return [n for n, _ in self.pairs]

    def resolve(self, name: Any, field_name: str | None = None) -> str:
        text = str(name or "").strip()
        if not text:
            raise StepProblem(PICK_COLUMN, field_name)
        if text in self.types:
            return text
        found = self.lower.get(text.lower())
        if found is None:
            raise StepProblem(UNKNOWN_COLUMN.format(column=text), field_name)
        return found

    def type_of(self, name: str) -> str:
        return self.types.get(name, "VARCHAR")


def typed_param(type_name: str) -> str:
    """`?` cast to a column's type, so "100" compares as a number with a number column."""
    if is_text(type_name) or not type_name:
        return "?"
    try:
        target = exp.DataType.build(type_name, dialect=DIALECT)
    except Exception:  # a nested type sqlglot can't read: compare as text
        return "?"
    return exp.Cast(this=exp.Placeholder(), to=target).sql(dialect=DIALECT)


def _type_sql(type_name: str) -> str:
    try:
        return exp.DataType.build(type_name, dialect=DIALECT).sql(dialect=DIALECT)
    except Exception:
        return "VARCHAR"


def _value(raw: Any) -> Any:
    """A value as typed: quotes taken off. Numbers stay text; DuckDB casts them to the column's type."""
    if isinstance(raw, bool) or raw is None:
        return raw
    text = str(raw).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


# --- Conditions (Filter and Visual Transform's Filter) --------------------------------------------------------------

COMPARE = {"=": "=", "!=": "<>", ">": ">", ">=": ">=", "<": "<", "<=": "<="}


def condition(columns: Columns, item: dict[str, Any], where: str = "conditions") -> tuple[str, list[Any]]:
    column = columns.resolve(item.get("field"), where)
    op = str(item.get("op") or "=")
    col = q(column)
    type_name = columns.type_of(column)
    value = item.get("value")
    if op in COMPARE:
        return f"{col} {COMPARE[op]} {typed_param(type_name)}", [_value(value)]
    if op == "contains":
        return f"contains(lower(CAST({col} AS VARCHAR)), lower(?))", [str(_value(value) or "")]
    if op == "starts_with":
        return f"starts_with(lower(CAST({col} AS VARCHAR)), lower(?))", [str(_value(value) or "")]
    if op == "is_empty":
        return f"({col} IS NULL OR CAST({col} AS VARCHAR) = '')", []
    if op == "is_not_empty":
        return f"({col} IS NOT NULL AND CAST({col} AS VARCHAR) <> '')", []
    if op == "in_last_days":
        days = _whole(value, where)
        return (
            f"CAST({col} AS TIMESTAMP) >= CAST(current_timestamp AS TIMESTAMP) - to_days(CAST(? AS INTEGER))",
            [days],
        )
    raise StepProblem(f"Pick an operator for {column}.", where)


def _whole(value: Any, where: str | None) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise StepProblem(BAD_NUMBER.format(value=value), where) from None
    if number < 0:
        raise StepProblem(BAD_NUMBER.format(value=value), where)
    return number


def where_clause(columns: Columns, items: list[dict[str, Any]], match: str) -> tuple[str, list[Any]]:
    parts: list[str] = []
    params: list[Any] = []
    for item in items:
        sql, values = condition(columns, item)
        parts.append(f"({sql})")
        params.extend(values)
    if not parts:
        raise StepProblem(NO_CONDITIONS, "conditions")
    return f" {'OR' if match == 'any' else 'AND'} ".join(parts), params


def filter_step(source: str, columns: Columns, config: dict[str, Any]) -> Built:
    items = [c for c in (config.get("conditions") or []) if isinstance(c, dict)]
    where, params = where_clause(columns, items, str(config.get("match") or "all"))
    return Built(f"SELECT * FROM {q(source)} WHERE {where}", params)  # noqa: S608 - quoted names, values as params


# --- Visual Transform ---------------------------------------------------------------------------------------------

_FILTER_PART = re.compile(
    r"^\s*(?P<col>.+?)\s*(?P<op>!=|<>|>=|<=|=|>|<|\bnot\s+contains\b|\bcontains\b|\bstarts\s+with\b|"
    r"\bis\s+not\s+empty\b|\bis\s+empty\b)\s*(?P<val>.*?)\s*$",
    re.IGNORECASE,
)
_SPLIT_AND = re.compile(r"\s+and\s+", re.IGNORECASE)
_SPLIT_OR = re.compile(r"\s+or\s+", re.IGNORECASE)
_METRIC = re.compile(
    r"^\s*(?P<fn>sum|avg|average|mean|min|max|count|count_distinct)\s*\(\s*(?P<distinct>distinct\s+)?"
    r"(?P<col>[^()]*?)\s*\)\s*(?:as\s+(?P<alias>.+?))?\s*$",
    re.IGNORECASE,
)
_SORT_ITEM = re.compile(r"^\s*(?P<col>.+?)(?:\s+(?P<dir>asc|desc|ascending|descending))?\s*$", re.IGNORECASE)
_OP_WORDS = {"<>": "!=", "contains": "contains", "starts with": "starts_with", "is empty": "is_empty",
             "is not empty": "is_not_empty"}  # fmt: skip


def _strip_name(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "`", "'"):
        return text[1:-1]
    return text


def parse_filter(expression: str) -> tuple[str, list[dict[str, Any]]]:
    """ "status = Done and amount > 100" -> ("all", [{field, op, value}, ...])."""
    text = (expression or "").strip()
    if not text:
        raise StepProblem(EMPTY_EXPRESSION, "expression")
    match = "all"
    parts = _SPLIT_AND.split(text)
    if len(parts) == 1 and len(_SPLIT_OR.split(text)) > 1:
        match, parts = "any", _SPLIT_OR.split(text)
    items = []
    for part in parts:
        found = _FILTER_PART.match(part)
        if not found or not found.group("col").strip():
            raise StepProblem(UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS["filter"] + "."), "expression")
        op = " ".join(found.group("op").lower().split())
        if op == "not contains":
            raise StepProblem(UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS["filter"] + "."),
                              "expression")  # fmt: skip
        op = _OP_WORDS.get(op, op)
        value = found.group("val")
        if op not in catalog.NO_VALUE_OPS and value == "":
            raise StepProblem(UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS["filter"] + "."), "expression")
        items.append({"field": _strip_name(found.group("col")), "op": op, "value": value})
    return match, items


def _names_list(expression: str, operation: str) -> list[str]:
    names = [_strip_name(p) for p in (expression or "").split(",")]
    names = [n for n in names if n]
    if not names:
        raise StepProblem(
            UNREADABLE.format(text=expression or "", hint=catalog.VT_HINTS[operation] + "."), "expression"
        )
    return names


def parse_items(expression: str, operation: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Group by and Aggregate: plain names are grouped by, `fn(column) as name` are metrics."""
    text = (expression or "").strip()
    if not text:
        raise StepProblem(EMPTY_EXPRESSION, "expression")
    groups: list[str] = []
    metrics: list[dict[str, Any]] = []
    for part in [p for p in _split_top(text) if p.strip()]:
        found = _METRIC.match(part)
        if found:
            fn = found.group("fn").lower()
            fn = {"average": "avg", "mean": "avg"}.get(fn, fn)
            if found.group("distinct"):
                if fn != "count":
                    raise StepProblem(UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS[operation] + "."),
                                      "expression")  # fmt: skip
                fn = "count_distinct"
            column = _strip_name(found.group("col"))
            column_or_none = None if column in ("", "*") else column
            if column_or_none is None and fn != "count":
                raise StepProblem(UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS[operation] + "."),
                                  "expression")  # fmt: skip
            alias = _strip_name(found.group("alias") or "") or (f"{fn}_{column}" if column_or_none else fn)
            metrics.append({"fn": fn, "column": column_or_none, "as": alias})
        elif "(" in part or ")" in part:
            raise StepProblem(
                UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS[operation] + "."), "expression"
            )
        else:
            groups.append(_strip_name(part))
    return groups, metrics


def _split_top(text: str) -> list[str]:
    """Split on commas outside brackets."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    return parts


def parse_sort(expression: str) -> list[dict[str, Any]]:
    keys = []
    for part in [p for p in (expression or "").split(",") if p.strip()]:
        found = _SORT_ITEM.match(part)
        if not found:
            raise StepProblem(UNREADABLE.format(text=part.strip(), hint=catalog.VT_HINTS["sort"] + "."), "expression")
        direction = (found.group("dir") or "asc").lower()
        keys.append(
            {"column": _strip_name(found.group("col")), "direction": "desc" if direction.startswith("desc") else "asc"}
        )
    if not keys:
        raise StepProblem(EMPTY_EXPRESSION, "expression")
    return keys


def parse_limit(expression: str) -> int:
    text = (expression or "").strip()
    if not text.isdigit() or int(text) > MAX_LIMIT:
        raise StepProblem(UNREADABLE.format(text=text, hint=catalog.VT_HINTS["limit"] + "."), "expression")
    return int(text)


def check_expression(operation: str, expression: str) -> None:
    """Validation (4.15): the expression reads, before any column is known."""
    if operation == "filter":
        parse_filter(expression)
    elif operation == "select":
        _names_list(expression, "select")
    elif operation in ("group_by", "aggregate"):
        parse_items(expression, operation)
    elif operation == "sort":
        parse_sort(expression)
    elif operation == "limit":
        parse_limit(expression)
    else:
        raise StepProblem("Pick an operation.", "operation")


def visual_transform(source: str, columns: Columns, config: dict[str, Any]) -> Built:
    operation = str(config.get("operation") or "filter")
    expression = str(config.get("expression") or "")
    if operation == "filter":
        match, items = parse_filter(expression)
        return filter_step(source, columns, {"match": match, "conditions": items})
    if operation == "select":
        names = [columns.resolve(n, "expression") for n in _names_list(expression, "select")]
        _unique(names)
        return Built(f"SELECT {', '.join(q(n) for n in names)} FROM {q(source)}")  # noqa: S608
    if operation in ("group_by", "aggregate"):
        groups, metrics = parse_items(expression, operation)
        if not metrics:
            metrics = [{"fn": "count", "column": None, "as": "count"}]
        return aggregate(source, columns, {"group_by": groups, "metrics": metrics}, where="expression")
    if operation == "sort":
        return sort(source, columns, {"keys": parse_sort(expression), "nulls": "last"}, where="expression")
    if operation == "limit":
        return Built(f"SELECT * FROM {q(source)} LIMIT {parse_limit(expression)}")  # noqa: S608 - a checked integer
    raise StepProblem("Pick an operation.", "operation")


def _unique(names: list[str]) -> None:
    seen: set[str] = set()
    for name in names:
        if name.lower() in seen:
            raise StepProblem(DUPLICATE_NAME.format(name=name), "expression")
        seen.add(name.lower())


# --- Aggregate, Sort Rows -------------------------------------------------------------------------------------------

AGG_SQL = {"sum": "sum({c})", "avg": "avg({c})", "min": "min({c})", "max": "max({c})", "count": "count({c})",
           "count_distinct": "count(DISTINCT {c})"}  # fmt: skip


def aggregate(source: str, columns: Columns, config: dict[str, Any], where: str | None = None) -> Built:
    groups = [columns.resolve(g, where or "group_by") for g in (config.get("group_by") or [])]
    metrics = [m for m in (config.get("metrics") or []) if isinstance(m, dict)]
    if not metrics:
        raise StepProblem(NO_METRICS, where or "metrics")
    select = [q(g) for g in groups]
    names = list(groups)
    for metric in metrics:
        fn = str(metric.get("fn") or "count")
        if fn not in AGG_SQL:
            raise StepProblem("Pick a function for each metric.", where or "metrics")
        raw = metric.get("column")
        if raw in (None, "", "*"):
            if fn != "count":
                raise StepProblem(PICK_COLUMN, where or "metrics")
            inner = "*"
            default_name = "count"
        else:
            column = columns.resolve(raw, where or "metrics")
            if fn in ("sum", "avg") and not is_numeric(columns.type_of(column)):
                raise StepProblem(NOT_NUMERIC.format(column=column), where or "metrics")
            inner = q(column)
            default_name = f"{fn}_{column}"
        alias = str(metric.get("as") or "").strip() or default_name
        names.append(alias)
        expression = AGG_SQL[fn].format(c=inner)
        if fn == "sum" and inner != "*" and base_type(columns.type_of(column)) in WHOLE:
            # DuckDB sums whole numbers as a 128-bit integer, which files and pandas show as 40.0.
            expression = f"CAST({expression} AS BIGINT)"
        select.append(f"{expression} AS {q(alias)}")
    _unique(names)
    sql = f"SELECT {', '.join(select)} FROM {q(source)}"  # noqa: S608 - quoted names from the column list
    if groups:
        listed = ", ".join(q(g) for g in groups)
        sql += f" GROUP BY {listed} ORDER BY {', '.join(f'{q(g)} NULLS LAST' for g in groups)}"
    return Built(sql)


def sort(source: str, columns: Columns, config: dict[str, Any], where: str | None = None) -> Built:
    keys = [k for k in (config.get("keys") or []) if isinstance(k, dict) and k.get("column")]
    if not keys:
        raise StepProblem(NO_SORT_KEYS, where or "keys")
    nulls = "FIRST" if config.get("nulls") == "first" else "LAST"
    order = []
    for key in keys:
        column = columns.resolve(key.get("column"), where or "keys")
        direction = "DESC" if key.get("direction") == "desc" else "ASC"
        order.append(f"{q(column)} {direction} NULLS {nulls}")
    return Built(f"SELECT * FROM {q(source)} ORDER BY {', '.join(order)}")  # noqa: S608


# --- Deduplicate, Field Mapper, Clean NA ----------------------------------------------------------------------------


def _listed(columns: Columns) -> str:
    return ", ".join(q(n) for n in columns.names)


def deduplicate(source: str, columns: Columns, config: dict[str, Any]) -> Built:
    keys = [columns.resolve(k, "keys") for k in (config.get("keys") or [])] or columns.names
    order_by = config.get("order_by")
    order = q(columns.resolve(order_by, "order_by")) if order_by else "__wf_rid"
    direction = "DESC" if config.get("keep") == "last" else "ASC"
    partition = ", ".join(q(k) for k in keys)
    inner = (
        f"SELECT *, rowid AS __wf_rid, row_number() OVER (PARTITION BY {partition} "  # noqa: S608
        f"ORDER BY {order} {direction} NULLS LAST, rowid {direction}) AS __wf_rn FROM {q(source)}"
    )
    return Built(f"SELECT {_listed(columns)} FROM ({inner}) WHERE __wf_rn = 1 ORDER BY __wf_rid")  # noqa: S608


def field_mapper(source: str, columns: Columns, config: dict[str, Any]) -> Built:
    listed = [f for f in (config.get("fields") or []) if isinstance(f, dict) and f.get("name")]
    seen: set[str] = set()
    select: list[str] = []
    names: list[str] = []
    for item in listed:
        column = columns.resolve(item.get("name"), "fields")
        seen.add(column)
        if item.get("keep") is False:
            continue
        rename = str(item.get("rename") or "").strip() or column
        select.append(q(column) if rename == column else f"{q(column)} AS {q(rename)}")
        names.append(rename)
    # Columns that arrived after the list was made pass through at the end.
    for column in columns.names:
        if column not in seen:
            select.append(q(column))
            names.append(column)
    if not select:
        raise StepProblem(NO_COLUMNS_LEFT, "fields")
    seen_names: set[str] = set()
    for name in names:
        if name.lower() in seen_names:
            raise StepProblem(DUPLICATE_NAME.format(name=name), "fields")
        seen_names.add(name.lower())
    return Built(f"SELECT {', '.join(select)} FROM {q(source)}")  # noqa: S608


def clean_na(source: str, columns: Columns, config: dict[str, Any]) -> Built:
    chosen = [columns.resolve(c, "columns") for c in (config.get("columns") or [])] or columns.names
    action = str(config.get("action") or "drop")
    if action == "drop":
        where = " AND ".join(f"{q(c)} IS NOT NULL" for c in chosen)
        return Built(f"SELECT * FROM {q(source)} WHERE {where}")  # noqa: S608
    params: list[Any] = []
    select: list[str] = []
    for column in columns.names:
        col, type_name = q(column), columns.type_of(column)
        if column not in chosen:
            select.append(col)
            continue
        if action == "fill_value":
            select.append(f"COALESCE({col}, TRY_CAST(? AS {_type_sql(type_name)})) AS {col}")
            params.append(_value(config.get("fill_value")))
        elif action in ("fill_mean", "fill_median") and is_numeric(type_name):
            fn = "avg" if action == "fill_mean" else "median"
            select.append(f"COALESCE({col}, CAST({fn}({col}) OVER () AS {_type_sql(type_name)})) AS {col}")
        elif action == "fill_previous":
            select.append(
                f"COALESCE({col}, last_value({col} IGNORE NULLS) OVER (ORDER BY rowid "
                f"ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)) AS {col}"
            )
        else:
            select.append(col)
    return Built(f"SELECT {', '.join(select)} FROM {q(source)} ORDER BY rowid", params)  # noqa: S608


# --- Join ------------------------------------------------------------------------------------------------------------


def join(left: str, left_columns: Columns, right: str, right_columns: Columns, config: dict[str, Any]) -> Built:
    join_type = str(config.get("join_type") or "inner")
    if join_type == "union":
        return Built(f"SELECT * FROM {q(left)} UNION ALL BY NAME SELECT * FROM {q(right)}")  # noqa: S608
    left_key = left_columns.resolve(config.get("left_key"), "left_key")
    right_key = right_columns.resolve(config.get("right_key"), "right_key")
    same_key = left_key == right_key
    select: list[str] = []
    taken = {n.lower() for n in left_columns.names}
    for column in left_columns.names:
        if column == left_key and same_key and join_type in ("right", "full"):
            select.append(f"COALESCE(l.{q(column)}, r.{q(column)}) AS {q(column)}")
        else:
            select.append(f"l.{q(column)}")
    for column in right_columns.names:
        if column == right_key and same_key:
            continue
        name = column
        if name.lower() in taken:
            name, n = f"{column}_right", 2
            while name.lower() in taken:
                name, n = f"{column}_right{n}", n + 1
        taken.add(name.lower())
        select.append(f"r.{q(column)}" if name == column else f"r.{q(column)} AS {q(name)}")
    right_source = q(right)
    sql_type = {"inner": "INNER", "left": "LEFT", "right": "RIGHT", "full": "FULL OUTER", "lookup": "LEFT"}[join_type]
    if join_type == "lookup":
        # The first matching row of the right input, in the order it arrived.
        right_source = (
            f"(SELECT * FROM {q(right)} QUALIFY row_number() OVER (PARTITION BY {q(right_key)} ORDER BY rowid) = 1)"  # noqa: S608
        )
    on = f"l.{q(left_key)} = r.{q(right_key)}"
    return Built(f"SELECT {', '.join(select)} FROM {q(left)} AS l {sql_type} JOIN {right_source} AS r ON {on}")  # noqa: S608
