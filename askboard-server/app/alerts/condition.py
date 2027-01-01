"""The condition language of alerts (plan 10 section 4.3).

One text field, written by hand or compiled by the dialog's builder:

- comparisons on a column, checked row by row: `revenue > 1000`, `region = 'Europe'`, `=`, `!=` (`<>`), `<`, `<=`,
  `>`, `>=`, `in (...)`, `not in (...)`, `between a and b` (inclusive), `like 'Acme%'`, `is null`, `is not null`;
- totals, one answer for the whole result: `sum`, `avg`, `min`, `max`, `count`, `count_distinct`, `first`, `last`,
  and `row_count` (the number of rows);
- `and`, `or`, `not` and parentheses; `+ - * /` between values; numbers, text in single quotes, true, false.

The text is parsed with sqlglot (DuckDB dialect) and every node is checked against an allow-list, so nothing else
(sub-queries, other functions, casts, tables) gets through. It is then checked in an in-memory DuckDB over the rows
already read, as an Arrow table: totals once, in a `agg` row, then the condition for each row with those totals
filled in. The alert fires when at least one row makes the whole condition true; a condition with no plain column
is checked once. A missing value never matches a comparison (SQL's three-valued logic), only `is null` finds it.
The text never reaches the source database.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import duckdb
import pyarrow as pa
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, SqlglotError

MAX_LENGTH = 2000
DATASET_ROW_CAP = 500  # an alert reads at most this many rows of a dataset
TOTAL_NAMES = ("sum", "avg", "min", "max", "count", "count_distinct", "first", "last")
ROW_COUNT = "row_count"
ROW = "__row"  # the row number column added to the rows (first and last follow it)

# Issue texts (plan 4.6).
REQUIRED = "Add a condition that says when the alert fires, such as revenue < 1000."
INVALID = 'This condition can\'t be read near "{near}": {reason}.'
UNKNOWN_COLUMN = "There's no column {name} in {source}."
TOTAL_ON_DATASET = (
    "Totals need every row, and an alert reads only the first 500 rows of a dataset. Use a chart that adds it up "
    "instead."
)
NOT_CHECKABLE = "This condition can't be checked against {source}: {reason}."

# Reasons inside INVALID.
R_NOT_A_COMPARISON = "a condition compares something, for example revenue > 1000"
R_INCOMPLETE = "the comparison isn't complete"
R_PAREN = "a closing parenthesis is missing"
R_UNEXPECTED = "this isn't expected here"
R_NOT_ALLOWED = "this isn't allowed in a condition"
R_SUBQUERY = "sub-queries aren't allowed"
R_TABLE = "write column names without a table name"
R_NESTED = "a total can't be inside another total"
R_FUNCTION = "{name} isn't a total conditions can use; use sum, avg, min, max, count, count_distinct, first or last"
R_ONE_VALUE = "{name} takes one column"
R_TOO_LONG = f"keep it under {MAX_LENGTH:,} characters"
R_ROW_COUNT = "row_count is already the number of rows and takes nothing in brackets"

COMPARISONS = (exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE)
ARITHMETIC = (exp.Add, exp.Sub, exp.Mul, exp.Div)
AGGREGATES: dict[type[exp.Expr], str] = {
    exp.Sum: "sum",
    exp.Avg: "avg",
    exp.Min: "min",
    exp.Max: "max",
    exp.Count: "count",
    exp.First: "first",
    exp.Last: "last",
}
OPERATOR_WORDS = {"<": "below", "<=": "at most", ">": "above", ">=": "at least", "=": "equal to", "!=": "not"}
NEGATED_WORDS = {"<": "not below", "<=": "above", ">": "not above", ">=": "below", "=": "not", "!=": "equal to"}


class ConditionError(ValueError):
    """`code` is CONDITION_REQUIRED or CONDITION_INVALID; `message` is the sentence people see."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class MissingColumn(ValueError):
    """A name the rows don't have (UNKNOWN_COLUMN at a save, a broken alert at a scheduled check)."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


class NotCheckable(ValueError):
    """DuckDB couldn't check the condition on these rows (comparing text with a number, for example)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Total:
    key: str  # the agg column: __t0, __t1...
    kind: str  # one of TOTAL_NAMES
    label: str  # as people read it: "sum(revenue)"
    argument: exp.Expr | None  # None for count(*)


@dataclass
class Condition:
    text: str
    tree: exp.Expr
    names: list[str] = field(default_factory=list)  # plain columns, as written, once each
    total_names: list[str] = field(default_factory=list)  # columns inside totals
    totals: list[Total] = field(default_factory=list)
    uses_row_count: bool = False

    @property
    def row_wise(self) -> bool:
        """A plain column is compared: checked row by row. Otherwise checked once."""
        return bool(self.names)

    @property
    def has_totals(self) -> bool:
        return bool(self.totals) or self.uses_row_count

    @property
    def all_names(self) -> list[str]:
        return _unique([*self.names, *self.total_names])


@dataclass
class Evaluation:
    fires: bool
    rows_read: int
    matching_rows: int
    matched: list[int]  # the indexes of the matching rows, in order
    totals: dict[str, Any]  # label -> value ("sum(revenue)": 48210.0), plus "row_count" when used


def _unique(names: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for name in names:
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


# --- Parsing -------------------------------------------------------------------------------------------------------


def text_of(condition: Any) -> str:
    """The expression of a stored or sent condition: `{"expression": ...}`, a plain string, or `{}` (none)."""
    if isinstance(condition, str):
        return condition.strip()
    if isinstance(condition, dict):
        value = condition.get("expression")
        return value.strip() if isinstance(value, str) else ""
    return ""


def _near(node: exp.Expr, found: Condition) -> str:
    """The part of the text as typed: sqlglot keeps each token's position in `meta` (start and end)."""
    starts = [int(n.meta["start"]) for n in node.walk() if "start" in n.meta]
    ends = [int(n.meta["end"]) for n in node.walk() if "end" in n.meta]
    if not starts or not ends:
        return node.sql("duckdb")
    start, end = min(starts), max(ends) + 1
    rest = found.text[end:]
    if isinstance(node, exp.Func) and rest.lstrip().startswith(")"):
        end += len(rest) - len(rest.lstrip()) + 1  # the call's closing bracket
    return found.text[start:end]


def _invalid(near: str, reason: str) -> ConditionError:
    near = " ".join(near.split())
    if len(near) > 40:
        near = near[:39] + "…"
    return ConditionError("CONDITION_INVALID", INVALID.format(near=near or "the end", reason=reason))


def _parse_error(text: str, error: SqlglotError) -> ConditionError:
    details = error.errors[0] if isinstance(error, ParseError) and error.errors else {}
    description = str(details.get("description") or error)
    near = str(details.get("highlight") or "").strip() or text
    if "Expecting )" in description:
        return _invalid(near, R_PAREN)
    if "Required keyword" in description:
        return _invalid(near, R_INCOMPLETE)
    return _invalid(near, R_UNEXPECTED)


def parse(text: str) -> Condition:
    """Read a condition; raises ConditionError with the sentence for the issues box."""
    text = (text or "").strip()
    if not text:
        raise ConditionError("CONDITION_REQUIRED", REQUIRED)
    if len(text) > MAX_LENGTH:
        raise _invalid(text[:20], R_TOO_LONG)
    try:
        tree = sqlglot.parse_one(text, read="duckdb")
    except SqlglotError as error:
        raise _parse_error(text, error) from None
    if tree is None:
        raise ConditionError("CONDITION_REQUIRED", REQUIRED)
    found = Condition(text=text, tree=tree)
    _predicate(tree, found)
    found.names = _unique(found.names)
    found.total_names = _unique(found.total_names)
    return found


def _predicate(node: exp.Expr, found: Condition) -> None:
    """A part that is true or false: and / or / not, a comparison, or a parenthesised one."""
    if isinstance(node, exp.Paren):
        _predicate(node.this, found)
    elif isinstance(node, exp.And | exp.Or):
        _predicate(node.left, found)
        _predicate(node.right, found)
    elif isinstance(node, exp.Not):
        _predicate(node.this, found)
    elif isinstance(node, COMPARISONS):
        _value(node.left, found, in_total=False)
        _value(node.right, found, in_total=False)
    elif isinstance(node, exp.Like):
        if node.args.get("escape") is not None:
            raise _invalid(_near(node, found), R_NOT_ALLOWED)
        _value(node.this, found, in_total=False)
        _value(node.expression, found, in_total=False)
    elif isinstance(node, exp.Between):
        for part in (node.this, node.args.get("low"), node.args.get("high")):
            if part is None:
                raise _invalid(_near(node, found), R_INCOMPLETE)
            _value(part, found, in_total=False)
    elif isinstance(node, exp.In):
        if node.args.get("query") is not None:
            raise _invalid(_near(node, found), R_SUBQUERY)
        if node.args.get("unnest") is not None or node.args.get("field") is not None or not node.expressions:
            raise _invalid(_near(node, found), R_NOT_ALLOWED)
        _value(node.this, found, in_total=False)
        for item in node.expressions:
            _value(item, found, in_total=False)
    elif isinstance(node, exp.Is):
        if not isinstance(node.expression, exp.Null | exp.Boolean):
            raise _invalid(_near(node, found), R_NOT_ALLOWED)
        _value(node.this, found, in_total=False)
    elif isinstance(node, exp.Boolean):
        return
    elif isinstance(node, exp.Subquery | exp.Select):
        raise _invalid(_near(node, found), R_SUBQUERY)
    elif isinstance(node, exp.Column | exp.Literal | exp.Func | exp.Neg | exp.Binary):
        raise _invalid(_near(node, found), R_NOT_A_COMPARISON)
    else:
        raise _invalid(_near(node, found), R_NOT_ALLOWED)


def _value(node: exp.Expr | None, found: Condition, *, in_total: bool) -> None:
    """One side of a comparison: a column, a value, a total, or arithmetic on those."""
    if node is None:
        raise _invalid("", R_INCOMPLETE)
    if isinstance(node, exp.Paren):
        _value(node.this, found, in_total=in_total)
    elif isinstance(node, exp.Literal | exp.Boolean | exp.Null):
        return
    elif isinstance(node, exp.Neg):
        _value(node.this, found, in_total=in_total)
    elif isinstance(node, ARITHMETIC):
        _value(node.left, found, in_total=in_total)
        _value(node.right, found, in_total=in_total)
    elif isinstance(node, exp.Column):
        if node.table or node.args.get("db") or node.args.get("catalog"):
            raise _invalid(_near(node, found), R_TABLE)
        if isinstance(node.this, exp.Star):
            raise _invalid("*", R_NOT_ALLOWED)
        name = node.name
        if name.lower() == ROW_COUNT and not node.this.args.get("quoted"):
            if in_total:
                raise _invalid(_near(node, found), R_NESTED)
            found.uses_row_count = True
            return
        (found.total_names if in_total else found.names).append(name)
    elif isinstance(node, exp.Subquery | exp.Select | exp.Exists):
        raise _invalid(_near(node, found), R_SUBQUERY)
    elif _total_kind(node) is not None:
        _total(node, found, in_total=in_total)
    elif isinstance(node, exp.Anonymous) and node.name.lower() == ROW_COUNT:
        if node.expressions:
            raise _invalid(_near(node, found), R_ROW_COUNT)
        if in_total:
            raise _invalid(_near(node, found), R_NESTED)
        found.uses_row_count = True
    elif isinstance(node, exp.Anonymous):
        raise _invalid(_near(node, found), R_FUNCTION.format(name=node.name.lower()))
    elif isinstance(node, exp.Func) and not isinstance(node, exp.Cast):
        raise _invalid(_near(node, found), R_FUNCTION.format(name=node.sql_name().lower()))
    else:
        raise _invalid(_near(node, found), R_NOT_ALLOWED)


def _total_kind(node: exp.Expr) -> str | None:
    for kind_type, kind in AGGREGATES.items():
        if type(node) is kind_type:
            if kind == "count" and isinstance(node.this, exp.Distinct):
                return "count_distinct"
            return kind
    if isinstance(node, exp.Anonymous) and node.name.lower() == "count_distinct":
        return "count_distinct"
    return None


def _total(node: exp.Expr, found: Condition, *, in_total: bool) -> None:
    kind = _total_kind(node)
    assert kind is not None
    if in_total:
        raise _invalid(_near(node, found), R_NESTED)
    argument: exp.Expr | None
    if isinstance(node, exp.Anonymous):
        if len(node.expressions) != 1:
            raise _invalid(_near(node, found), R_ONE_VALUE.format(name=kind))
        argument = node.expressions[0]
    elif kind == "count_distinct":  # count(distinct x)
        inner = node.this.expressions
        if len(inner) != 1:
            raise _invalid(_near(node, found), R_ONE_VALUE.format(name="count"))
        argument = inner[0]
    else:
        if node.expressions:  # min(a, b) and the like
            raise _invalid(_near(node, found), R_ONE_VALUE.format(name=kind))
        argument = node.this
    if kind == "count" and isinstance(argument, exp.Star):
        argument = None  # count(*): the number of rows
    elif argument is None:
        raise _invalid(_near(node, found), R_ONE_VALUE.format(name=kind))
    else:
        _value(argument, found, in_total=True)
    label = f"{kind}({'*' if argument is None else argument.sql('duckdb')})"
    key = f"__t{len(found.totals)}"
    found.totals.append(Total(key=key, kind=kind, label=label, argument=argument))
    node.meta["total_key"] = key


# --- Columns ---------------------------------------------------------------------------------------------------------


def missing_column(condition: Condition, available: Sequence[str]) -> str | None:
    """The first name the condition uses that `available` lacks (names compare without case)."""
    known = {name.lower() for name in available}
    for name in condition.all_names:
        if name.lower() not in known:
            return name
    return None


def column_issue(condition: Condition, available: Sequence[str], source: str) -> str | None:
    name = missing_column(condition, available)
    return UNKNOWN_COLUMN.format(name=name, source=source) if name is not None else None


# --- Evaluating ------------------------------------------------------------------------------------------------------


def _array(values: list[Any]) -> pa.Array:
    """One column as Arrow; mixed values fall back to numbers, then to text."""
    try:
        return pa.array(values)
    except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError):
        pass
    try:
        return pa.array([None if v is None else float(v) for v in values], type=pa.float64())
    except (TypeError, ValueError):
        return pa.array([None if v is None else str(v) for v in values], type=pa.string())


def _table(columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> tuple[pa.Table, dict[str, str]]:
    """The rows as an Arrow table with a row number, and the lower-case name -> column name map."""
    names: list[str] = []
    lookup: dict[str, str] = {}
    for index, name in enumerate(columns):
        stored = name if name not in names and name != ROW else f"{name}__{index}"
        names.append(stored)
        lookup.setdefault(str(name).lower(), stored)
    arrays = [_array([row[i] if i < len(row) else None for row in rows]) for i in range(len(names))]
    arrays.append(pa.array(range(len(rows)), type=pa.int64()))
    return pa.Table.from_arrays(arrays, names=[*names, ROW]), lookup


def _bound(node: exp.Expr, lookup: dict[str, str], totals: dict[str, Total]) -> exp.Expr:
    """The tree with columns bound to `t`, totals to `agg` and row_count to `agg.__rows`."""

    def swap(part: exp.Expr) -> exp.Expr:
        key = part.meta.get("total_key")
        if key is not None and key in totals:
            return exp.column(key, table="agg")
        if isinstance(part, exp.Column):
            if part.name.lower() == ROW_COUNT and not part.this.args.get("quoted"):
                return exp.column("__rows", table="agg")
            stored = lookup.get(part.name.lower())
            if stored is None:
                raise MissingColumn(part.name)
            return exp.column(stored, table="t", quoted=True)
        if isinstance(part, exp.Anonymous) and part.name.lower() == ROW_COUNT:
            return exp.column("__rows", table="agg")
        return part

    return node.copy().transform(swap)


def _copy_meta(source: exp.Expr, target: exp.Expr) -> None:
    """`copy()` keeps meta in sqlglot, but be sure: walk both trees together."""
    for a, b in zip(source.walk(), target.walk(), strict=False):
        if a.meta.get("total_key") and not b.meta.get("total_key"):
            b.meta["total_key"] = a.meta["total_key"]


def _total_sql(total: Total, lookup: dict[str, str]) -> str:
    if total.argument is None:
        return "COUNT(*)"
    argument = _bound(total.argument, lookup, {}).sql("duckdb")
    if total.kind == "count_distinct":
        return f"COUNT(DISTINCT {argument})"
    if total.kind in ("first", "last"):
        return f"{total.kind.upper()}({argument} ORDER BY t.{ROW})"
    return f"{total.kind.upper()}({argument})"


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _reason(message: str) -> str:
    """DuckDB's message in a few plain words."""
    first = message.splitlines()[0] if message else ""
    if "Cannot compare" in first or "Could not convert" in first or "No function matches" in first:
        return "it compares text with a number; put text in single quotes, or compare a number column"
    return first.split(": ", 1)[-1].rstrip(".") or "it couldn't be checked"


def evaluate(condition: Condition, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> Evaluation:
    """Check the condition on these rows. Raises MissingColumn or NotCheckable."""
    table, lookup = _table(columns, rows)
    for name in condition.all_names:
        if name.lower() not in lookup:
            raise MissingColumn(name)
    totals = {t.key: t for t in condition.totals}
    tree = condition.tree.copy()
    _copy_meta(condition.tree, tree)
    where = _bound(tree, lookup, totals).sql("duckdb")
    agg = ", ".join(["COUNT(*) AS __rows", *(f"{_total_sql(t, lookup)} AS {t.key}" for t in condition.totals)])
    con = duckdb.connect(
        ":memory:",
        config={
            "enable_external_access": False,
            "autoload_known_extensions": False,
            "autoinstall_known_extensions": False,
            "threads": 1,
        },
    )
    # Every piece below is built from the allow-listed tree (quoted names, sqlglot literals), never raw text.
    with_agg = f"WITH agg AS (SELECT {agg} FROM t)"  # noqa: S608 - see above
    try:
        con.register("t", table)
        found = con.execute(f"SELECT {agg} FROM t").fetchone()  # noqa: S608 - see above
        values = dict(zip(["__rows", *totals], found or (), strict=False))
        if condition.row_wise:
            query = f"{with_agg} SELECT t.{ROW} FROM t, agg WHERE ({where}) ORDER BY t.{ROW}"  # noqa: S608
            matched = [int(r[0]) for r in con.execute(query).fetchall()]
            fires = bool(matched)
        else:
            answer = con.execute(f"{with_agg} SELECT ({where}) FROM agg").fetchone()  # noqa: S608
            fires = bool(answer and answer[0] is True)
            matched = list(range(len(rows))) if fires else []
    except duckdb.Error as error:
        raise NotCheckable(_reason(str(error))) from None
    finally:
        con.close()
    out = {t.label: _plain(values.get(t.key)) for t in condition.totals}
    if condition.uses_row_count:
        out[ROW_COUNT] = int(values.get("__rows") or 0)
    return Evaluation(fires=fires, rows_read=len(rows), matching_rows=len(matched), matched=matched, totals=out)


# --- Words -----------------------------------------------------------------------------------------------------------


def number_text(value: Any) -> str:
    """48210 -> "48,210"; 0.125 -> "0.13"; text as it is."""
    if isinstance(value, bool) or value is None:
        return "empty" if value is None else str(value).lower()
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if not math.isfinite(value):
            return str(value)
        if value.is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return str(value)


def rows_text(count: int) -> str:
    return f"{count:,} row{'' if count == 1 else 's'}"


def single_total(condition: Condition) -> tuple[str, str, Any] | None:
    """For "sum(revenue) < 50000" alone: (label, operator, the value compared with); else None."""
    node = condition.tree
    while isinstance(node, exp.Paren):
        node = node.this
    if not isinstance(node, COMPARISONS):
        return None
    left, right = node.left, node.right
    ops = {exp.EQ: "=", exp.NEQ: "!=", exp.LT: "<", exp.LTE: "<=", exp.GT: ">", exp.GTE: ">="}
    op = ops[type(node)]
    flipped = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "=": "=", "!=": "!="}

    def total_label(part: exp.Expr) -> str | None:
        key = part.meta.get("total_key")
        if key is not None:
            return next((t.label for t in condition.totals if t.key == key), None)
        if isinstance(part, exp.Column) and part.name.lower() == ROW_COUNT and not part.this.args.get("quoted"):
            return ROW_COUNT
        return None

    def literal(part: exp.Expr) -> Any:
        if isinstance(part, exp.Neg) and isinstance(part.this, exp.Literal) and not part.this.is_string:
            return -float(part.this.this)
        if isinstance(part, exp.Literal):
            if part.is_string:
                return part.this
            number = float(part.this)
            return int(number) if number.is_integer() else number
        return None

    label = total_label(left)
    if label is not None and literal(right) is not None:
        return label, op, literal(right)
    label = total_label(right)
    if label is not None and literal(left) is not None:
        return label, flipped[op], literal(left)
    return None


def check_sentence(condition: Condition, evaluation: Evaluation) -> str:
    """The grey box's sentence after "Check against the data" (plan 4.7)."""
    read = f"(read {rows_text(evaluation.rows_read)})"
    single = single_total(condition)
    if single is not None and (single[1] not in ("=", "!=") or not evaluation.fires):
        # "sum(revenue) is 48,210, below 50,000"; an equality that holds reads better as the condition itself.
        label, op, compared = single
        value = evaluation.totals.get(label)
        words = OPERATOR_WORDS if evaluation.fires else NEGATED_WORDS
        start = "It would fire now" if evaluation.fires else "It wouldn't fire now"
        return f"{start}: {label} is {number_text(value)}, {words[op]} {number_text(compared)} {read}."
    if evaluation.fires and condition.row_wise:
        # Checked row by row: say how many rows match, not only that some do ("2 rows have revenue > 1000").
        count = evaluation.matching_rows
        return f"It would fire now: {rows_text(count)} {'has' if count == 1 else 'have'} {condition.text} {read}."
    if evaluation.fires:
        return f"It would fire now: {condition.text} {read}."
    if condition.row_wise:
        return f"It wouldn't fire now: no row has {condition.text} {read}."
    return f"It wouldn't fire now: {condition.text} doesn't hold {read}."
