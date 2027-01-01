"""Turning driver rows into the JSON SQL Lab sends (plan 02 section 4.2 step 4).

Column types are pandas dtype strings in their pandas 2 spelling (`object`, `int64`, `float64`,
`bool`, `datetime64[ns]`, `datetime64[ns, UTC]`). Values: numbers stay numbers (Decimal included),
NaN and None become null, date-times are ISO 8601 (with the offset when they carry a time zone), dates
`YYYY-MM-DD`, bytes `"<binary {n} bytes>"`, anything else its text.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import pandas as pd


def unique_names(names: Sequence[str]) -> list[str]:
    """Duplicate column names get `_1`, `_2` suffixes (two `count` columns become count and count_1)."""
    seen: dict[str, int] = {}
    out: list[str] = []
    taken = set(names)
    for raw in names:
        name = str(raw) if raw not in (None, "") else "?column?"
        if name not in seen:
            seen[name] = 0
            out.append(name)
            continue
        while True:
            seen[name] += 1
            candidate = f"{name}_{seen[name]}"
            if candidate not in taken:
                break
        taken.add(candidate)
        out.append(candidate)
    return out


def json_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return int(value) if value == value.to_integral_value() and abs(value) < 2**53 else float(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, dt.timedelta):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary {len(bytes(value))} bytes>"
    if isinstance(value, (list, tuple)):
        return [json_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): json_value(v) for k, v in value.items()}
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


def _for_dtype(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


def dtype_of(values: Sequence[Any]) -> str:
    """The pandas dtype of one column, in its pandas 2 spelling."""
    present = [v for v in values if v is not None]
    if not present:
        return "object"
    if all(isinstance(v, dt.datetime) for v in present):
        aware = all(v.tzinfo is not None for v in present)
        return "datetime64[ns, UTC]" if aware else "datetime64[ns]"
    try:
        dtype = str(pd.Series([_for_dtype(v) for v in values]).infer_objects().dtype)
    except Exception:
        return "object"
    if dtype in ("str", "string") or dtype.startswith("string"):
        return "object"  # pandas 3 names text "str"; pandas 2 said "object", which the API keeps
    return re.sub(r"datetime64\[\w+", "datetime64[ns", dtype)


def columns_and_rows(
    names: Sequence[str], raw_rows: Sequence[Sequence[Any]]
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    keys = unique_names(list(names))
    columns = [{"name": key, "type": dtype_of([row[i] for row in raw_rows])} for i, key in enumerate(keys)]
    rows = [{key: json_value(row[i]) for i, key in enumerate(keys)} for row in raw_rows]
    return columns, rows


def csv_value(value: Any) -> str:
    """One CSV cell: empty for null, `true`/`false`, ISO dates, numbers as written."""
    converted = json_value(value)
    if converted is None:
        return ""
    if isinstance(converted, bool):
        return "true" if converted else "false"
    if isinstance(converted, (list, dict)):
        return json.dumps(converted)
    return str(converted)
