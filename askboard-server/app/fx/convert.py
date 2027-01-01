"""Money columns converted inside the dataset's own query, so every chart, filter and total reads converted amounts.

A dataset column carries a currency when it is tagged: `currency_code` (every row in one currency) or
`currency_column` (another column holds each row's code). When a chart shows amounts in currency D, the reader puts
one layer between the dataset and everything above it (app/datasets/source.py):

    (SELECT __s."id", __s."region", (__s."revenue" * <factor>) AS "revenue", ... FROM <dataset> AS __s)

`<factor>` is D's rate over the column currency's rate:

- rate mode `latest` (or a dataset with no main date column): one number;
- rate mode `row_date`: each row's month average, `CASE WHEN <row's date> >= <month start> THEN <factor> ...`, with
  months whose factor didn't change merged, and rows without a date at the latest rate;
- a per-row currency: `CASE UPPER(<code column>) WHEN 'USD' THEN <factor> ... ELSE NULL END`.

A currency without any rate converts to NULL (the amount reads as empty) and is listed in the reply's `fx.missing`.
Untagged columns are left alone, so a dataset nobody tagged reads exactly as before.

The layer lists every visible physical column (columns hidden from the reader by a column rule are left out, and a
hidden currency or date column is not used), and keeps the dataset's FROM item as `<base> AS __s`, which is what
the row and column rules look for (app/governance/policies/enforce.py) when they wrap the dataset in their filter.
The cache key is a hash of the SQL, so a changed rate changes the key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.data import currencies
from app.fx import rates
from app.models import DatasetColumn

LATEST = "latest"
ROW_DATE = "row_date"


@dataclass
class Conversion:
    """What the reader needs (the currency amounts end up in, each converted column's SQL) and what the reply's note
    is made from: each tagged column's currency or code column. `describe` writes the note for the columns a chart
    reads, so a chart that only shows untouched amounts gets none."""

    to: str
    expressions: dict[str, str] = field(default_factory=dict)  # column name -> SQL over `__s`
    fixed: dict[str, str] = field(default_factory=dict)  # tagged column -> the currency all its rows are in
    per_row: dict[str, str | None] = field(default_factory=dict)  # tagged column -> its code column (None: hidden)
    mode: str = LATEST
    book: rates.RateBook | None = None

    def code_columns(self, used: set[str] | None = None) -> set[str]:
        """The (visible) columns holding each row's currency, for the per-row columns among `used` (None: all)."""
        return {code for name, code in self.per_row.items() if code and (used is None or name in used)}

    def describe(self, used: set[str] | None = None, row_codes: set[str] | None = None) -> dict[str, Any] | None:
        """The reply's `fx` for the tagged columns among `used` (None: every one), or None when none of them needed
        converting. `row_codes`: the codes the per-row columns hold (upper case), when they were looked up; without
        them a per-row column counts as converted and `from` lists the fixed currencies only."""
        book = self.book or rates.RateBook(base=None, mode=self.mode)
        fixed = {code for name, code in self.fixed.items() if used is None or name in used}
        rows = {name: code for name, code in self.per_row.items() if used is None or name in used}
        found = set(row_codes or ()) if rows else set()
        hidden_code = any(code is None for code in rows.values())
        moved = (fixed | found) - {self.to}
        if not moved and not hidden_code and not (rows and row_codes is None):
            return None
        missing = {code for code in moved if not (currencies.known(code) and book.has(code))}
        if (moved or (rows and row_codes is None)) and not book.has(self.to):
            missing.add(self.to)
        per_row = bool(rows)
        return {
            "to": self.to,
            "from": sorted(moved),
            "per_row": per_row,
            "mode": self.mode,
            "as_of": _as_of(book, moved | {self.to}, per_row and row_codes is None),
            "missing": sorted(missing),
            "note": note(self.to, sorted(moved), per_row, self.mode, sorted(missing), book, hidden_code),
        }


def quote(name: str, dialect: str) -> str:
    from app.datasets.source import quote as source_quote

    return source_quote(name, dialect)


def number(value: float) -> str:
    """A factor as a plain decimal literal (no exponent: every dialect reads it as an exact number)."""
    text = f"{value:.12f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _months(first: date, last: date) -> list[date]:
    out = []
    year, month = first.year, first.month
    while (year, month) <= (last.year, last.month):
        out.append(date(year, month, 1))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def factor_sql(book: rates.RateBook, source: str, target: str, mode: str, stamp: str | None, dialect: str) -> str:
    """SQL for "one `source` is this many `target`" (NULL when either has no rate)."""
    if source == target:
        return "1"
    if not book.has(source) or not book.has(target):
        return "NULL"
    latest = (book.rate_on(target) or 0.0) / (book.rate_on(source) or 1.0)
    if mode != ROW_DATE or stamp is None:
        return number(latest)
    first = book.first_day({source, target})
    if first is None:  # both are the base: cannot happen once source != target, kept for safety
        return number(latest)
    last = max(book.last_day({source, target}) or first, date.today())
    steps: list[tuple[date, float]] = []
    for start in _months(first, last):
        to_rate = book.month_average(target, start.year, start.month) or 0.0
        from_rate = book.month_average(source, start.year, start.month) or 1.0
        value = round(to_rate / from_rate, 12)
        if not steps or steps[-1][1] != value:
            steps.append((start, value))
    if len(steps) == 1:
        return number(steps[0][1])
    from app.charts.query import in_dialect

    whens = [f"WHEN {stamp} IS NULL THEN {number(latest)}"]
    for start, value in reversed(steps[1:]):
        bound = in_dialect(f"CAST('{start.isoformat()} 00:00:00' AS TIMESTAMP)", dialect)
        whens.append(f"WHEN {stamp} >= {bound} THEN {number(value)}")
    return f"CASE {' '.join(whens)} ELSE {number(steps[0][1])} END"


def plan(
    db: Session,
    organization_id: int,
    columns: list[DatasetColumn],
    dialect: str,
    target: str,
    hidden: set[str] | None = None,
) -> Conversion | None:
    """The conversion for one read into `target`, or None when the dataset has no tagged (visible) column."""
    hidden = hidden or set()
    physical = {c.column_name: c for c in columns if not c.is_calculated}
    tagged = [
        c for c in physical.values()
        if (c.currency_code or c.currency_column) and c.column_name not in hidden
    ]  # fmt: skip
    if not tagged:
        return None
    book = rates.book(db, organization_id)
    dated = next(
        (c for c in physical.values() if c.default_datetime and c.column_name not in hidden),
        None,
    )
    mode = book.mode if dated is not None else LATEST
    stamp = None
    if dated is not None and mode == ROW_DATE:
        from app.charts.query import in_dialect

        stamp = in_dialect("TRY_CAST({c} AS TIMESTAMP)", dialect, c=f"__s.{quote(dated.column_name, dialect)}")
    out = Conversion(to=target, mode=mode, book=book)
    for column in tagged:
        name = quote(column.column_name, dialect)
        if column.currency_code:
            code = column.currency_code
            out.fixed[column.column_name] = code
            if code == target:
                continue
            factor = factor_sql(book, code, target, mode, stamp, dialect)
        else:
            code_column = column.currency_column or ""
            if code_column not in physical or code_column in hidden:
                out.per_row[column.column_name] = None
                factor = "NULL"  # the code column is gone or hidden from this reader: the amount can't be placed
            else:
                out.per_row[column.column_name] = code_column
                codes = sorted(book.codes() | {target})
                arms = " ".join(
                    f"WHEN '{code}' THEN {factor_sql(book, code, target, mode, stamp, dialect)}"
                    for code in codes
                    if currencies.known(code)
                )
                factor = f"CASE UPPER(__s.{quote(code_column, dialect)}) {arms} ELSE NULL END"
        out.expressions[column.column_name] = f"(__s.{name} * {factor})"
    return out


def _as_of(book: rates.RateBook, codes: set[str], per_row: bool) -> str | None:
    newest = book.last_day(set(book.series) if per_row else codes)
    return newest.isoformat() if newest else None


def note(target: str, sources: list[str], per_row: bool, mode: str, missing: list[str], book: rates.RateBook,
         hidden_code: bool = False) -> str:  # fmt: skip
    """One sentence for the chart's info line (two when something couldn't be converted)."""
    if per_row:
        origin = "each row's currency" + (f" ({', '.join(sources)})" if sources else "")
    else:
        origin = ", ".join(sources) if sources else "their currency"
    if mode == ROW_DATE:
        how = "at each month's average rate"
    else:
        newest = book.last_day(set(book.series))
        how = f"at the latest rate ({newest.day} {newest.strftime('%b %Y')})" if newest else "at the latest rate"
    text = f"Converted from {origin} to {target} {how}."
    if missing:
        text += f" No rate for {', '.join(missing)}, so those amounts are empty."
    if hidden_code:
        text += " The column with each row's currency is hidden from you, so those amounts are empty."
    return text


def converted_item(base: str, columns: list[DatasetColumn], conversion: Conversion, dialect: str,
                   hidden: set[str] | None = None) -> str:  # fmt: skip
    """`(SELECT <every visible physical column, converted where tagged> FROM <base> AS __s)`."""
    from app.datasets.source import INNER, alias

    hidden = hidden or set()
    parts = []
    for column in columns:
        if column.is_calculated or column.column_name in hidden:
            continue
        name = quote(column.column_name, dialect)
        sql = conversion.expressions.get(column.column_name)
        parts.append(f"{sql} AS {name}" if sql else f"__s.{name}")
    return f"(SELECT {', '.join(parts)} FROM {base}{alias(INNER, dialect)})"  # noqa: S608 - built from quoted names
