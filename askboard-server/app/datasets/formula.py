"""Calculated column and metric formulas, written "like Power BI" (plan 03 sections 4.6 and 4.7).

The language: column names in [brackets]; + - * / and ( ); = <> < > <= >=; AND, OR, NOT; IF(c, a, b);
DIVIDE(a, b[, alt]); COALESCE, ROUND, ABS, UPPER, LOWER; CASE WHEN ... END; 'text' in single quotes; and
the database's own functions, passed through. Metrics add the aggregations SUM, AVG (or AVERAGE), MIN,
MAX, COUNT, COUNT(*), COUNTROWS() and DISTINCTCOUNT([x]); plain SQL such as SUM(sales) works too.

Translation, done again every time a query is built (so a newer sqlglot needs no migration):

    [net_amount]        -> "net_amount" (the dialect's quoting)
    IF(c, a, b)         -> CASE WHEN c THEN a ELSE b END
    DIVIDE(a, b)        -> CAST(a AS DOUBLE) / NULLIF(b, 0)        (NULL when b is 0, like Power BI's blank)
    DIVIDE(a, b, alt)   -> COALESCE(CAST(a AS DOUBLE) / NULLIF(b, 0), alt)
    COUNTROWS()         -> COUNT(*)
    DISTINCTCOUNT(x)    -> COUNT(DISTINCT x)
    AVERAGE(x)          -> AVG(x)

A calculated column may use another calculated column (its formula is put in its place, in brackets),
but never itself, directly or through others.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

PLACEHOLDER = "__dvcol_{}__"
PLACEHOLDER_RE = re.compile(r"^__dvcol_(\d+)__$")

NOT_CLOSED = "The formula couldn't be read: a [ isn't closed."
EMPTY = "Write a formula."
ONE_FORMULA = "The formula couldn't be read: write one formula, without commas between parts."
NO_QUERIES = "A formula can't contain a query. Use the dataset's columns and functions."
NO_WINDOWS = "Window functions (OVER) can't be used in a formula."
NO_STAR = "Use COUNT(*) or COUNTROWS() to count rows."
AGGREGATE_IN_COLUMN = "Use a metric for totals and averages."
NEEDS_AGGREGATE = "A metric has to add something up, such as SUM([sales]) or COUNT(*)."
SELF_REFERENCE = "A calculated column can't use itself, directly or through other columns."


class FormulaError(Exception):
    """A formula the dataset can't use; `message` is shown under the Formula field."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    is_calculated: bool = False
    expression: str | None = None


@dataclass
class Translated:
    sql: str
    references: set[str] = field(default_factory=set)  # columns named in this formula
    source_columns: set[str] = field(default_factory=set)  # underlying source columns, calculated ones expanded
    has_aggregate: bool = False


# --- [brackets] -------------------------------------------------------------------------------------------------


def _placeholders(formula: str) -> tuple[str, dict[str, str]]:
    """The formula with each [name] swapped for a plain identifier, and the names they stand for.

    Brackets inside 'text' or "quoted names" are left alone.
    """
    out: list[str] = []
    names: dict[str, str] = {}
    i = 0
    while i < len(formula):
        char = formula[i]
        if char in ("'", '"'):
            end = i + 1
            while end < len(formula):
                if formula[end] == char:
                    if end + 1 < len(formula) and formula[end + 1] == char:  # '' inside text
                        end += 2
                        continue
                    break
                end += 1
            out.append(formula[i : end + 1])
            i = end + 1
            continue
        if char == "[":
            close = formula.find("]", i + 1)
            if close == -1:
                raise FormulaError(NOT_CLOSED)
            placeholder = PLACEHOLDER.format(len(names))
            names[placeholder] = formula[i + 1 : close].strip()
            out.append(placeholder)
            i = close + 1
            continue
        out.append(char)
        i += 1
    return "".join(out), names


def _parse(text: str) -> exp.Expression:
    try:
        statement = sqlglot.parse_one(f"SELECT {text}")
    except ParseError as err:
        first = err.errors[0] if err.errors else {}
        detail = str(first.get("description") or "")
        if not detail or "Required keyword" in detail:
            detail = "it looks unfinished, so check the operators and brackets"
        detail = re.sub(r"\s*but got <Token.*$", "", detail, flags=re.S).strip().rstrip(".")
        raise FormulaError(f"The formula couldn't be read: {detail}.") from err
    except TokenError as err:
        raise FormulaError("The formula couldn't be read: a quote isn't closed.") from err
    # Only the select list may be set: FROM, WHERE, DISTINCT and the rest mean this is a query, not a formula.
    if not isinstance(statement, exp.Select) or any(
        value for key, value in statement.args.items() if key != "expressions"
    ):
        raise FormulaError(NO_QUERIES)
    if len(statement.expressions) != 1:
        raise FormulaError(ONE_FORMULA)
    node = statement.expressions[0]
    return node.this if isinstance(node, exp.Alias) else node


# --- Translation ------------------------------------------------------------------------------------------------


def _function(node: exp.Expression) -> exp.Expression:
    """The Power BI functions turned into SQL; anything else unchanged."""
    # IF(c, a, b) parses as exp.If; the WHEN branches of a CASE are exp.If too (under "ifs"): those stay.
    if isinstance(node, exp.If) and node.arg_key != "ifs":
        case = exp.Case(ifs=[exp.If(this=node.this, true=node.args.get("true"))])
        if node.args.get("false") is not None:
            case.set("default", node.args["false"])
        return case
    if not isinstance(node, exp.Anonymous):
        return node
    name = node.name.upper()
    args = list(node.expressions)
    if name == "DIVIDE" and len(args) in (2, 3):
        division = exp.Div(
            this=exp.Cast(this=args[0], to=exp.DataType.build("DOUBLE")),
            expression=exp.Nullif(this=args[1], expression=exp.Literal.number(0)),
        )
        return exp.Coalesce(this=division, expressions=[args[2]]) if len(args) == 3 else division
    if name == "COUNTROWS" and not args:
        return exp.Count(this=exp.Star())
    if name == "DISTINCTCOUNT" and len(args) == 1:
        return exp.Count(this=exp.Distinct(expressions=[args[0]]))
    if name == "AVERAGE" and len(args) == 1:
        return exp.Avg(this=args[0])
    return node


def _lookup(name: str, columns: Mapping[str, ColumnInfo]) -> ColumnInfo | None:
    if name in columns:
        return columns[name]
    folded = [c for key, c in columns.items() if key.lower() == name.lower()]
    return folded[0] if len(folded) == 1 else None


def _unknown(name: str, columns: Mapping[str, ColumnInfo]) -> FormulaError:
    listed = ", ".join(sorted(columns, key=str.lower))
    return FormulaError(f"Unknown column [{name}]. Columns: {listed}.")


def _translate_tree(
    formula: str,
    columns: Mapping[str, ColumnInfo],
    dialect: str,
    stack: tuple[str, ...],
    references: set[str] | None,
    sources: set[str],
) -> exp.Expression:
    """The formula's tree in SQL terms. Direct references go into `references` (None for formulas reached
    through a calculated column); every underlying source column goes into `sources`."""
    if not formula or not formula.strip():
        raise FormulaError(EMPTY)
    text, names = _placeholders(formula)
    tree = _parse(text)

    for node in tree.walk():
        if isinstance(node, (exp.Select, exp.Subquery, exp.Query)):
            raise FormulaError(NO_QUERIES)
        if isinstance(node, exp.Window):
            raise FormulaError(NO_WINDOWS)
        if isinstance(node, exp.Star) and not isinstance(node.parent, exp.Count):
            raise FormulaError(NO_STAR)

    def rewrite(node: exp.Expression) -> exp.Expression:
        """Children first, then the node, so a replaced function still has its arguments translated."""
        for key, value in list(node.args.items()):
            if isinstance(value, exp.Expression):
                node.set(key, rewrite(value))
            elif isinstance(value, list):
                node.set(key, [rewrite(item) if isinstance(item, exp.Expression) else item for item in value])
        return swap(node)

    def swap(node: exp.Expression) -> exp.Expression:
        if isinstance(node, exp.Column):
            if node.table:
                raise _unknown(node.sql(), columns)
            raw = node.name
            name = names.get(raw, raw) if PLACEHOLDER_RE.match(raw) else raw
            info = _lookup(name, columns)
            if info is None:
                raise _unknown(name, columns)
            if references is not None:
                references.add(info.name)
            if info.is_calculated:
                if info.name in stack:
                    raise FormulaError(SELF_REFERENCE)
                inner = _translate_tree(info.expression or "", columns, dialect, (*stack, info.name), None, sources)
                return exp.Paren(this=inner)
            sources.add(info.name)
            return exp.column(info.name, quoted=True)
        return _function(node)

    return rewrite(tree)


def translate(
    formula: str,
    columns: Mapping[str, ColumnInfo],
    dialect: str,
    *,
    kind: str,
    self_name: str | None = None,
) -> Translated:
    """SQL for one formula in a dialect. `kind` is "column" (no aggregates) or "metric" (needs one).

    `self_name` is the calculated column being written, so a formula that uses it is refused.
    """
    result = Translated(sql="")
    tree = _translate_tree(formula, columns, dialect, (self_name,) if self_name else (), result.references,
                           result.source_columns)  # fmt: skip
    result.has_aggregate = any(isinstance(node, exp.AggFunc) for node in tree.walk())
    if kind == "column" and result.has_aggregate:
        raise FormulaError(AGGREGATE_IN_COLUMN)
    if kind == "metric" and not result.has_aggregate:
        raise FormulaError(NEEDS_AGGREGATE)
    try:
        result.sql = tree.sql(dialect=dialect)
    except Exception as err:  # a function the dialect can't write
        raise FormulaError(f"The formula couldn't be read: {err}.") from err
    return result


def names_used(formula: str | None) -> set[str]:
    """The [bracketed] and bare column names a formula mentions, without checking them (for sync reports)."""
    if not formula:
        return set()
    try:
        text, names = _placeholders(formula)
        tree = _parse(text)
    except FormulaError:
        return set(re.findall(r"\[([^\]]+)\]", formula))
    found: set[str] = set()
    for node in tree.find_all(exp.Column):
        raw = node.name
        found.add(names.get(raw, raw) if PLACEHOLDER_RE.match(raw) else raw)
    return found


def safe_column_name(label: str) -> str:
    """A calculated column's name from its Name: lowercase, other characters to _, no leading digit."""
    name = re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")
    if name and name[0].isdigit():
        name = f"c_{name}"
    return name[:255]
