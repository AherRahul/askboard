"""Row rule conditions (plan 07 sections 4.8.2 and 4.8.3): read them, check them, compile them.

A condition is a WHERE fragment in a small grammar:

- comparisons `=`, `<>`, `<`, `<=`, `>`, `>=`, `IN (...)`, `NOT IN (...)`, `LIKE`, `ILIKE`, `BETWEEN ... AND ...`,
  `IS NULL`, `IS NOT NULL`; logic `AND`, `OR`, `NOT` and parentheses;
- values: quoted text, numbers, `TRUE`, `FALSE`, `NULL` and the variables `${user.email}`, `${user.id}`,
  `${user.name}` and `${user.roles}` (the last one only directly inside `IN (...)`);
- functions `LOWER()`, `UPPER()`, `TRIM()` and `COALESCE()`;
- columns of the dataset, matched without regard to case, quoted or not.

Anything else (subqueries, other functions, casts, arithmetic, `;`, comments) is refused with 400
`invalid_condition`; a column the dataset doesn't have gets 400 `unknown_column` with the closest name as a
suggestion. The same check runs when a policy is saved and again whenever a query uses it, so a rule whose
column was removed later "lets nothing through" instead of everything.

Variables are swapped for placeholders before sqlglot reads the text (same length, so error positions still
point at what the person typed), and only replaced by values at compile time: as SQL literals built by
sqlglot, escaped for the target dialect, never pasted in as text. A variable with no value (a public link has
no email, a member may have no roles) makes the whole rule let nothing through.

No database access here, so the grammar is easy to test on its own.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

VARIABLES = ("user.email", "user.id", "user.name", "user.roles")
ROLES = "user.roles"
MAX_LENGTH = 4000
MAX_SUGGESTION_DISTANCE = 2

EMPTY = "Write a condition, or build one from a column."
ONLY_ALLOWED = "Only comparisons, AND, OR, NOT and LOWER(), UPPER(), TRIM() and COALESCE() can be used."
ROLES_IN_ONLY = "Use ${user.roles} inside IN (...)."
CANT_READ = "This condition can't be read: {message}."
UNKNOWN_COLUMN = 'There\'s no column "{name}" in this dataset.'
TOO_LONG = f"A condition can be at most {MAX_LENGTH:,} characters."

COMPARISONS = (exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE)
PLACEHOLDER_PREFIX = "__dvv"
_VARIABLE_AT = re.compile(r"\$\{\s*([^{}\s]*)\s*\}")
_BARE_NAME = re.compile(r"[^\W\d]\w*\Z")  # a letter or _, then letters, digits or _ (any alphabet)


class ConditionError(Exception):
    """A condition that can't be saved or used: `code` is invalid_condition or unknown_column."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class Parsed:
    """A checked condition: the tree (columns already spelled as the dataset stores them, variables as
    placeholder columns), the columns and variables it uses, and which placeholder stands for which variable."""

    tree: exp.Expr
    columns: list[str]
    variables: list[str]
    placeholders: dict[str, str] = field(default_factory=dict)


# --- Positions ---------------------------------------------------------------------------------------------------


def position(text: str, index: int) -> dict[str, int]:
    """1-based line and column of a character, as the editor shows them."""
    line = text.count("\n", 0, index) + 1
    start = text.rfind("\n", 0, index) + 1
    return {"line": line, "col": index - start + 1}


def _cant_read(text: str, message: str, index: int | None) -> ConditionError:
    where = position(text, index) if index is not None else None
    suffix = f" (line {where['line']}, column {where['col']})" if where else ""
    details = {"position": where} if where else {}
    return ConditionError("invalid_condition", CANT_READ.format(message=f"{message}{suffix}"), details)


# --- Reading -----------------------------------------------------------------------------------------------------


def _placeholder(number: int, length: int) -> str:
    """`__dvv0____`: an identifier as long as the `${...}` it replaces, so positions don't move."""
    name = f"{PLACEHOLDER_PREFIX}{number}"
    return name + "_" * max(0, length - len(name))


def _scan(text: str) -> tuple[str, dict[str, str]]:
    """Swap variables for placeholders, outside quotes only, and refuse `;` and comments.

    Text inside single quotes stays as typed (`'${user.email}'` is the literal text, not a variable), and
    so does a double-quoted column name. Returns the text sqlglot reads and the placeholder map.
    """
    out: list[str] = []
    placeholders: dict[str, str] = {}
    i = 0
    n = len(text)
    while i < n:
        char = text[i]
        if char in ("'", '"'):
            end = i + 1
            while True:
                end = text.find(char, end)
                if end == -1:
                    what = "a quote isn't closed" if char == "'" else "a column name's quote isn't closed"
                    raise _cant_read(text, what, i)
                if end + 1 < n and text[end + 1] == char:  # '' or "" inside the quotes
                    end += 2
                    continue
                break
            out.append(text[i : end + 1])
            i = end + 1
            continue
        if char == ";":
            raise _cant_read(text, "a condition can't contain ';'", i)
        if text.startswith("--", i) or text.startswith("/*", i):
            raise _cant_read(text, "comments aren't allowed", i)
        if text.startswith("${", i):
            found = _VARIABLE_AT.match(text, i)
            if found is None:
                raise _cant_read(text, "a variable isn't closed with }", i)
            name = found.group(1)
            if name not in VARIABLES:
                raise _cant_read(
                    text, f"${{{name}}} isn't a variable (use {', '.join('${' + v + '}' for v in VARIABLES)})", i
                )
            token = _placeholder(len(placeholders), found.end() - i)
            placeholders[token] = name
            out.append(token)
            i = found.end()
            continue
        out.append(char)
        i += 1
    return "".join(out), placeholders


def _parse_error(text: str, err: ParseError) -> ConditionError:
    first = err.errors[0] if err.errors else {}
    description = str(first.get("description") or "")
    if "Required keyword" in description or "Expected" in description:
        message = "something is missing here"
    elif "Expecting )" in description:
        message = "a bracket isn't closed"
    else:
        message = "unexpected word or symbol"
    line, col = first.get("line"), first.get("col")
    if isinstance(line, int) and isinstance(col, int):
        details = {"position": {"line": line, "col": col}}
        return ConditionError(
            "invalid_condition", CANT_READ.format(message=f"{message} (line {line}, column {col})"), details
        )
    return ConditionError("invalid_condition", CANT_READ.format(message=message))


def distance(a: str, b: str) -> int:
    """Edit distance (insert, delete, change one character), for "Did you mean"."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def suggest(name: str, available: Iterable[str]) -> str | None:
    """The closest column name, two edits or fewer away (case ignored); ties go to the first A to Z."""
    wanted = name.lower()
    scored = sorted((distance(wanted, c.lower()), c.lower(), c) for c in available)
    if scored and scored[0][0] <= MAX_SUGGESTION_DISTANCE:
        return scored[0][2]
    return None


def resolve(name: str, available: Iterable[str]) -> str | None:
    """The dataset's own spelling of a column name: exact first, then ignoring case."""
    names = list(available)
    if name in names:
        return name
    lowered = name.lower()
    return next((c for c in names if c.lower() == lowered), None)


def unknown_column(name: str, available: Iterable[str], where: dict[str, int] | None = None) -> ConditionError:
    details: dict[str, Any] = {"name": name, "suggestion": suggest(name, available)}
    if where:
        details["position"] = where
    return ConditionError("unknown_column", UNKNOWN_COLUMN.format(name=name), details)


class _Checker:
    """Walks the tree once: refuses anything outside the grammar, resolves columns, records variables."""

    def __init__(self, text: str, columns: list[str], placeholders: dict[str, str]) -> None:
        self.text = text
        self.columns = columns
        self.placeholders = placeholders
        self.used_columns: list[str] = []
        self.used_variables: list[str] = []

    @staticmethod
    def refuse() -> ConditionError:
        return ConditionError("invalid_condition", ONLY_ALLOWED)

    def only(self, node: exp.Expr, *allowed: str) -> None:
        """Refuse a node carrying parts the grammar doesn't have (TRIM(BOTH ...), LIKE ... ESCAPE ...)."""
        for key, value in node.args.items():
            if key in allowed or value in (None, False, [], ""):
                continue
            raise self.refuse()

    def predicate(self, node: exp.Expr) -> None:
        if isinstance(node, (exp.And, exp.Or)):
            self.only(node, "this", "expression")
            self.predicate(node.this)
            self.predicate(node.expression)
        elif isinstance(node, (exp.Not, exp.Paren)):
            self.only(node, "this")
            self.predicate(node.this)
        elif isinstance(node, exp.Boolean):
            return
        elif isinstance(node, COMPARISONS):
            self.only(node, "this", "expression")
            self.value(node.this)
            self.value(node.expression)
        elif isinstance(node, (exp.Like, exp.ILike)):
            self.only(node, "this", "expression", "negate")
            self.value(node.this)
            self.value(node.expression)
        elif isinstance(node, exp.Between):
            self.only(node, "this", "low", "high")
            self.value(node.this)
            self.value(node.args["low"])
            self.value(node.args["high"])
        elif isinstance(node, exp.Is):
            self.only(node, "this", "expression")
            if not isinstance(node.expression, exp.Null):
                raise self.refuse()
            self.value(node.this)
        elif isinstance(node, exp.In):
            self.only(node, "this", "expressions", "is_global")
            if not node.expressions:
                raise self.refuse()
            self.value(node.this)
            for item in node.expressions:
                self.value(item, roles_allowed=True)
        else:
            raise self.refuse()

    def value(self, node: exp.Expr, roles_allowed: bool = False) -> None:
        if isinstance(node, exp.Column):
            self.column(node, roles_allowed)
        elif isinstance(node, (exp.Literal, exp.Boolean, exp.Null)):
            return
        elif isinstance(node, exp.Neg):
            self.only(node, "this")
            if not (isinstance(node.this, exp.Literal) and not node.this.is_string):
                raise self.refuse()
        elif isinstance(node, (exp.Paren, exp.Lower, exp.Upper, exp.Trim)):
            self.only(node, "this")
            self.value(node.this)
        elif isinstance(node, exp.Coalesce):
            self.only(node, "this", "expressions")
            self.value(node.this)
            for item in node.expressions:
                self.value(item)
        else:
            raise self.refuse()

    def column(self, node: exp.Column, roles_allowed: bool) -> None:
        if node.args.get("table") or node.args.get("db") or node.args.get("catalog"):
            raise self.refuse()  # `orders.region`: a column's name alone
        identifier = node.this
        if not isinstance(identifier, exp.Identifier):
            raise self.refuse()  # `*`
        name = identifier.name
        if not identifier.quoted and not _BARE_NAME.match(name):
            raise self.refuse()  # `$1` and other bind parameters some dialects read as names
        variable = self.placeholders.get(name)
        if variable is not None:
            if variable == ROLES and not roles_allowed:
                raise ConditionError("invalid_condition", ROLES_IN_ONLY)
            if variable not in self.used_variables:
                self.used_variables.append(variable)
            return
        stored = resolve(name, self.columns)
        if stored is None:
            start = identifier.meta.get("start") if identifier.meta else None
            where = position(self.text, start) if isinstance(start, int) else None
            raise unknown_column(name, self.columns, where)
        identifier.set("this", stored)
        identifier.set("quoted", True)
        if stored not in self.used_columns:
            self.used_columns.append(stored)


def parse(text: str | None, columns: Iterable[str]) -> Parsed:
    """Check a condition against a dataset's columns. Raises ConditionError."""
    raw = (text or "").strip()
    if not raw:
        raise ConditionError("invalid_condition", EMPTY)
    if len(raw) > MAX_LENGTH:
        raise ConditionError("invalid_condition", TOO_LONG)
    scanned, placeholders = _scan(raw)
    try:
        tree = sqlglot.parse_one(scanned)
    except ParseError as err:
        raise _parse_error(raw, err) from err
    except TokenError as err:
        raise _cant_read(raw, "a word or symbol can't be read", None) from err
    if tree is None:
        raise ConditionError("invalid_condition", EMPTY)
    checker = _Checker(raw, list(columns), placeholders)
    checker.predicate(tree)
    return Parsed(tree, checker.used_columns, checker.used_variables, placeholders)


# --- Compiling ---------------------------------------------------------------------------------------------------


def literal(value: Any) -> exp.Expr:
    """One variable value as an escaped SQL literal (numbers stay numbers)."""
    if isinstance(value, bool):
        return exp.Boolean(this=value)
    if isinstance(value, int):
        return exp.Literal.number(value)
    return exp.Literal.string(str(value))


def has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    if isinstance(value, (list, tuple, set, frozenset)):
        return len(value) > 0
    return True


def compile_sql(
    parsed: Parsed,
    values: Mapping[str, Any],
    dialect: str,
    calculated: Mapping[str, str] | None = None,
) -> str | None:
    """The condition as SQL for one dialect, in parentheses, or None when a variable it uses has no value for
    this person (the rule then lets nothing through).

    Columns are quoted with the dataset's spelling; a calculated column is written out as its formula (the
    rule reads the dataset's own rows, before the calculated layer). ILIKE becomes LOWER(x) LIKE LOWER(y) so
    it works on every database.
    """
    if any(not has_value(values.get(v)) for v in parsed.variables):
        return None
    root = exp.Paren(this=parsed.tree.copy())
    for in_node in list(root.find_all(exp.In)):
        items: list[exp.Expr] = []
        for item in in_node.expressions:
            variable = parsed.placeholders.get(item.name) if isinstance(item, exp.Column) else None
            if variable == ROLES:
                items.extend(literal(v) for v in values[ROLES])
            else:
                items.append(item)
        in_node.set("expressions", items)
    for column in list(root.find_all(exp.Column)):
        variable = parsed.placeholders.get(column.name)
        if variable is not None:
            column.replace(literal(values[variable]))
        elif calculated and column.name in calculated:
            column.replace(exp.Paren(this=sqlglot.parse_one(calculated[column.name], read=dialect)))
        else:
            column.replace(exp.column(exp.to_identifier(column.name, quoted=True)))
    for like in list(root.find_all(exp.ILike)):
        like.replace(
            exp.Like(
                this=exp.Lower(this=like.this.copy()),
                expression=exp.Lower(this=like.expression.copy()),
                negate=like.args.get("negate"),
            )
        )
    return root.sql(dialect=dialect)
