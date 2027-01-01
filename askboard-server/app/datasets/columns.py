"""Reading a dataset's columns and deciding what they are (plan 03 sections 4.4 and 4.9).

Types are pandas dtype names (`object`, `int64`, `float64`, `bool`,
`datetime64[ns]`, `datetime64[ns, UTC]`). They come from a sample of up to 1,000 rows; a column whose
sample is empty or all NULL falls back to the driver's own type code. Semantic flags (dimension,
temporal, PII, default date) follow the rules of 4.4. pandas has no date-only dtype, so a DATE column is
`object` (as its sampled `datetime.date` values are) and temporal by its type (`temporal_type`), whatever
its sample holds. `compare` is the column sync of 4.9: added, removed, and type changes that change the
kind (number, text, boolean, date).
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.sqllab.values import dtype_of, unique_names

SAMPLE_ROWS = 1000


@dataclass
class SourceColumn:
    name: str
    data_type: str
    source_data_type: str | None
    is_nullable: bool = True
    is_temporal: bool = False


# --- Types -----------------------------------------------------------------------------------------------

# Postgres type OIDs psycopg reports in `cursor.description` (used only when the sample has no values).
PG_OIDS = {
    16: "bool",
    20: "int64",
    21: "int64",
    23: "int64",
    700: "float64",
    701: "float64",
    1700: "float64",
    1114: "datetime64[ns]",
    1184: "datetime64[ns, UTC]",
}


# Postgres `date`: pandas has no date-only dtype, so it stays `object` above, but it is temporal by its type.
PG_DATE_OID = 1082


def dtype_from_type_code(code: Any) -> str:
    """A pandas dtype from a driver's type code: a Postgres OID, or a type name such as DuckDB's `BIGINT`."""
    if isinstance(code, int) and not isinstance(code, bool):
        return PG_OIDS.get(code, "object")
    return dtype_from_name(str(code or ""))


# A calendar date by its type name: DATE (most databases, DuckDB's DESCRIBE and its cursor types), and Date
# or Date32, also inside Nullable(...) (ClickHouse). Like a sampled `datetime.date`, its dtype is `object`.
DATE_NAME = re.compile(r"^(?:NULLABLE\()?DATE(?:32)?\)?$")
# Lists, arrays and records of dates hold dates but aren't one: DATE[], ARRAY(DATE), STRUCT(d DATE) ...
CONTAINER_NAME = re.compile(r"\[|^(?:ARRAY|LIST|MAP|STRUCT|ROW|TUPLE|UNION)\b")


def temporal_type(code: Any) -> bool:
    """Whether a column's type alone makes it temporal, whatever its sample holds (4.4).

    `code` is a driver's type code (a Postgres OID, DuckDB's type) or a type name a table declares (`DATE`,
    `TIMESTAMP WITH TIME ZONE`, `datetime2` ...). Dates and date-times are temporal; a time of day is not.
    A DATE column's dtype stays `object` (see DATE_NAME), so this flag is what makes charts and time
    grains treat it as a date.
    """
    if isinstance(code, int) and not isinstance(code, bool):
        return code == PG_DATE_OID or PG_OIDS.get(code, "").startswith("datetime")
    name = str(code or "").strip().upper()
    if not name or CONTAINER_NAME.search(name):
        return False
    return bool(DATE_NAME.match(name)) or dtype_from_name(name).startswith("datetime")


def dtype_from_name(name: str) -> str:
    """A pandas dtype from a database type name (`VARCHAR`, `DOUBLE`, `TIMESTAMP WITH TIME ZONE` ...)."""
    upper = name.upper()
    if not upper:
        return "object"
    if "BOOL" in upper:
        return "bool"
    if "TIMESTAMP" in upper or "DATETIME" in upper:
        return "datetime64[ns, UTC]" if ("TIME ZONE" in upper or "TZ" in upper) else "datetime64[ns]"
    if re.search(r"\b(TINYINT|SMALLINT|MEDIUMINT|INTEGER|INT\d*|BIGINT|HUGEINT|UBIGINT|UINTEGER|USMALLINT|"
                 r"UTINYINT|UHUGEINT|SERIAL|BIGSERIAL|LONG|NUMBER\(\d+\)|NUMBER\(\d+,\s*0\))", upper):  # fmt: skip
        return "int64"
    if re.search(r"(DOUBLE|FLOAT|REAL|DECIMAL|NUMERIC|NUMBER|MONEY)", upper):
        return "float64"
    return "object"


def _all_whole(values: Sequence[Any]) -> bool:
    """Every present value is a Python int (not a bool), so the column is int64 even with NULLs in it."""
    present = [v for v in values if v is not None]
    if not present:
        return False
    for value in present:
        if isinstance(value, bool):
            return False
        if isinstance(value, int):
            continue
        return False
    return True


def sample_dtype(values: Sequence[Any], type_code: Any = None) -> str:
    """The pandas dtype of a sampled column; a nullable integer column stays int64 (4.4)."""
    present = [v for v in values if v is not None]
    if not present:
        return dtype_from_type_code(type_code) if type_code is not None else "object"
    if _all_whole(present):
        return "int64"
    if all(isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) for v in present):
        return "float64"
    return dtype_of(list(values))


def kind_of(data_type: str | None) -> str:
    """number, text, boolean or date: only a change of kind is a breaking type change (4.9)."""
    value = (data_type or "").lower()
    if value.startswith(("int", "uint", "float")):
        return "number"
    if value.startswith("bool"):
        return "boolean"
    if value.startswith("datetime"):
        return "date"
    return "text"


# --- Semantics --------------------------------------------------------------------------------------------

DATE_TEXT = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$")


def _looks_temporal(data_type: str, values: Sequence[Any]) -> bool:
    if data_type.startswith("datetime"):
        return True
    if data_type != "object":
        return False
    present = [v for v in values if v is not None]
    if not present:
        return False
    for value in present:
        if isinstance(value, (dt.date, dt.datetime)):
            continue
        if isinstance(value, str) and DATE_TEXT.match(value.strip()):
            try:
                dt.date.fromisoformat(value.strip()[:10])
            except ValueError:
                return False
            continue
        return False
    return True


# Name rules for personal data (4.4). Checked on the column name split into words, in this order.
PII_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"(^|_)(e_?mail|email_address)($|_)")),
    ("phone", re.compile(r"(^|_)(phone|mobile|cell|telephone|tel|phone_number)($|_)")),
    ("date_of_birth", re.compile(r"(^|_)(dob|date_of_birth|birth_date|birthdate|birthday)($|_)")),
    ("national_id", re.compile(r"(^|_)(ssn|national_id|passport|passport_number|aadhaar|pan_number|tax_id)($|_)")),
    ("card_number", re.compile(r"(^|_)(card_number|credit_card|cc_number|card_no|iban)($|_)")),
    ("ip_address", re.compile(r"(^|_)(ip|ip_address|ipv4|ipv6)($|_)")),
    ("address", re.compile(r"(^|_)(address|street|street_address|postcode|postal_code|zip|zip_code)($|_)")),
    ("name", re.compile(r"(^|_)(first_name|last_name|full_name|surname|given_name|customer_name|contact_name)($|_)")),
]
EMAIL_VALUE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def _snake(name: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-z0-9]+", "_", spaced.lower()).strip("_")


def pii_of(name: str, values: Sequence[Any]) -> str | None:
    """The kind of personal data a column holds, from its name and then its sample values."""
    words = _snake(name)
    for kind, pattern in PII_RULES:
        if pattern.search(words):
            return kind
    present = [v for v in values if isinstance(v, str) and v.strip()]
    if present and all(EMAIL_VALUE.match(v.strip()) for v in present[:50]):
        return "email"
    return None


def semantics(column: SourceColumn, values: Sequence[Any]) -> dict[str, Any]:
    """The flags a new column starts with (4.4); profiling fills the counts later."""
    temporal = column.is_temporal or _looks_temporal(column.data_type, values)
    pii = pii_of(column.name, values)
    return {
        "is_dimension": column.data_type in ("object", "bool") or temporal,
        "is_temporal": temporal,
        "is_filterable": True,
        "is_categorical": False,
        "is_pii": pii is not None,
        "pii_type": pii,
    }


# --- Reading a sample ---------------------------------------------------------------------------------------


@dataclass
class Sample:
    columns: list[SourceColumn]
    rows: list[Sequence[Any]]

    def values(self, index: int) -> list[Any]:
        return [row[index] for row in self.rows]


def from_rows(names: Sequence[str], type_codes: Sequence[Any], rows: Sequence[Sequence[Any]]) -> Sample:
    """Columns of a sampled read, in source order, with their dtypes.

    A column is temporal when its values look like dates or when the driver types it as a date or date-time:
    a DATE column whose sample is empty or all NULL (a SQL dataset with no rows yet, a column that is filled
    in only further down the table) is a date all the same.
    """
    keys = unique_names(list(names))
    columns = []
    for index, key in enumerate(keys):
        values = [row[index] for row in rows]
        code = type_codes[index] if index < len(type_codes) else None
        data_type = sample_dtype(values, code)
        temporal = _looks_temporal(data_type, values) or temporal_type(code)
        columns.append(SourceColumn(name=key, data_type=data_type, source_data_type=data_type, is_temporal=temporal))
    return Sample(columns=columns, rows=list(rows))


def from_type_name(name: str, type_name: str) -> SourceColumn:
    """A column known only by its database type name (an imported snapshot's Parquet schema), with no sample."""
    temporal = temporal_type(type_name)
    return SourceColumn(
        name=name, data_type=dtype_from_name(type_name), source_data_type=type_name, is_temporal=temporal
    )


def with_table_types(sample: Sample, described: list[dict[str, Any]]) -> Sample:
    """A table dataset keeps the database's own type names in `source_data_type` (4.4); a declared date or
    date-time type makes the column temporal, as the driver's type code does in `from_rows`."""
    by_name = {str(c["name"]): c for c in described}
    for column in sample.columns:
        found = by_name.get(column.name)
        if found is None:
            continue
        declared = str(found.get("type") or "")
        column.source_data_type = declared or column.source_data_type
        column.is_nullable = bool(found.get("nullable", True))
        if not any(v is not None for v in sample.values(sample.columns.index(column))):
            column.data_type = dtype_from_name(declared)
        column.is_temporal = column.is_temporal or temporal_type(declared)
    return sample


# --- Sync (4.9) ---------------------------------------------------------------------------------------------


@dataclass
class Changes:
    added: list[SourceColumn]
    removed: list[dict[str, Any]]  # {column_name, data_type}
    type_changed: list[dict[str, Any]]  # {column_name, old_type, new_type}: kind changed
    retyped: list[SourceColumn]  # same kind, new dtype: applied without being listed

    @property
    def any(self) -> bool:
        return bool(self.added or self.removed or self.type_changed or self.retyped)


def compare(stored: list[tuple[str, str]], fresh: list[SourceColumn]) -> Changes:
    """`stored` is the dataset's non-calculated columns as (name, data_type), compared by exact name."""
    before = dict(stored)
    after = {c.name: c for c in fresh}
    added = [c for c in fresh if c.name not in before]
    removed = [{"column_name": n, "data_type": t} for n, t in stored if n not in after]
    type_changed: list[dict[str, Any]] = []
    retyped: list[SourceColumn] = []
    for name, old_type in stored:
        column = after.get(name)
        if column is None or column.data_type == old_type:
            continue
        if kind_of(old_type) != kind_of(column.data_type):
            type_changed.append({"column_name": name, "old_type": old_type, "new_type": column.data_type})
        retyped.append(column)
    return Changes(added=added, removed=removed, type_changed=type_changed, retyped=retyped)
