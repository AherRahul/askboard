"""What every app connector shares (plan 13 section 4.10): the sync error, table and column names, rows to a typed
pandas frame, the Tabs / Sheets choice, the sync intervals and vendor HTTP errors in plain words."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

HTTP_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MAX_DOWNLOAD = 200 * 1024 * 1024  # a workbook or an upload, like the file upload limit (plan 01 4.10)
DATE_SHARE = 0.95  # a text column becomes a date when at least 95 % of its non-empty values parse (4.10)

INTERVALS: dict[str, timedelta] = {
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "12h": timedelta(hours=12),
    "1d": timedelta(days=1),
}


class SyncFailed(Exception):
    """A sync or test that couldn't read the source; `message` is shown on the card and in the test banner."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class Table:
    name: str
    frame: Any  # pandas.DataFrame; None when the reader wrote `parquet` itself
    source: str | None = None  # the tab, sheet or collection it came from
    # MongoDB streams its rows straight into a Parquet file rather than holding a million documents in one frame. The
    # sync moves the file into place and removes its folder afterwards.
    parquet: Path | None = None
    # Not every row was copied: {"reason": "limit" | "time", "total": documents in the source or None, "newest":
    # whether the newest were kept}. Kept in the sync's table list, so the card can say so.
    cut_short: dict[str, Any] | None = None


def next_sync(interval: str | None, after: datetime) -> datetime | None:
    """`next_sync_at` = the end of the last sync + the interval; "Only when I ask" never schedules (4.11)."""
    step = INTERVALS.get(interval or "")
    return after + step if step else None


# --- Names ----------------------------------------------------------------------------------------------------------


def table_name(value: str) -> str:
    """Tab, sheet or fixed names, lower-cased with other characters turned into "_" (4.10)."""
    cleaned = re.sub(r"[^a-z0-9_]", "_", value.strip().lower()).strip("_")
    return cleaned or "table"


def unique_names(names: list[str]) -> list[str]:
    """Duplicates get "_2", "_3" ... (compared ignoring case)."""
    used: set[str] = set()
    out: list[str] = []
    for name in names:
        candidate, n = name, 1
        while candidate.lower() in used:
            n += 1
            candidate = f"{name}_{n}"
        used.add(candidate.lower())
        out.append(candidate)
    return out


def column_names(header: list[Any]) -> list[str]:
    """The header row's texts, trimmed; a blank one becomes "column_3"; duplicates get "_2"."""
    raw = [str(value).strip() if value not in (None, "") else "" for value in header]
    return unique_names([name or f"column_{i + 1}" for i, name in enumerate(raw)])


def parse_names(text: Any) -> list[str]:
    """The Tabs / Sheets field: empty = all; otherwise comma-separated names."""
    if not isinstance(text, str):
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def pick(available: list[str], wanted: list[str], what: str = "tab") -> list[str]:
    """The chosen names, matched ignoring case, in the source's order; a missing one fails the test (4.10)."""
    if not wanted:
        return list(available)
    by_lower = {name.lower(): name for name in available}
    for name in wanted:
        if name.lower() not in by_lower:
            raise SyncFailed(f'There\'s no {what} called "{name}".')
    chosen = {name.lower() for name in wanted}
    return [name for name in available if name.lower() in chosen]


# --- Rows to a frame ------------------------------------------------------------------------------------------------


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


_DATE = re.compile(r"^\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}([ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?)?(Z|[+-]\d{2}:?\d{2})?\s*$")
_ISO = re.compile(r"^\s*\d{4}-\d{2}-\d{2}")


def _looks_like_date(value: str) -> bool:
    return bool(_DATE.match(value))


def typed(frame: Any) -> Any:
    """Types inferred with pandas (`convert_dtypes`): numbers stay numbers, numeric text becomes numbers, and a text
    column becomes a date when at least 95 % of its non-empty values parse as dates (4.10)."""
    import pandas as pd

    frame = frame.convert_dtypes()
    for column in frame.columns:
        series = frame[column]
        if not (pd.api.types.is_string_dtype(series) or series.dtype == object):
            continue
        present = series.dropna()
        present = present[present.map(lambda v: isinstance(v, str) and bool(v.strip()))]
        if present.empty or len(present) != len(series.dropna()):
            continue
        numbers = pd.to_numeric(present.str.replace(",", "", regex=False), errors="coerce")
        if numbers.notna().all():
            frame[column] = pd.to_numeric(series.str.replace(",", "", regex=False), errors="coerce").convert_dtypes()
            continue
        if present.map(_looks_like_date).mean() >= DATE_SHARE:
            # ISO dates (forms' timestamps) are read as written; others day first, as Indian sheets write them.
            iso = bool(present.map(lambda v: bool(_ISO.match(v))).all())
            how: dict[str, Any] = {"format": "ISO8601"} if iso else {"format": "mixed", "dayfirst": True}
            parsed = pd.to_datetime(present, errors="coerce", **how)
            if parsed.notna().mean() >= DATE_SHARE:
                frame[column] = pd.to_datetime(series, errors="coerce", **how)
    return frame


def frame_from_rows(rows: list[list[Any]], header_row: int = 1) -> Any:
    """Column names from row `header_row` (1-based), data from the rows under it; empty rows and columns with
    neither a name nor a value are dropped."""
    import pandas as pd

    if len(rows) < header_row:
        return pd.DataFrame()
    header = list(rows[header_row - 1])
    body = [list(r) for r in rows[header_row:] if any(not _blank(v) for v in r)]
    width = max([len(header), *(len(r) for r in body)]) if body or header else 0
    header += [None] * (width - len(header))
    body = [r + [None] * (width - len(r)) for r in body]
    keep = [i for i in range(width) if not _blank(header[i]) or any(not _blank(r[i]) for r in body)]
    names = column_names([header[i] for i in keep])
    data = [[None if _blank(r[i]) else r[i] for i in keep] for r in body]
    return typed(pd.DataFrame(data, columns=names, dtype=object))


def frame_from_records(records: list[dict[str, Any]], columns: list[str]) -> Any:
    """Rows already keyed by column (forms, Tally): fixed columns first, in the given order."""
    import pandas as pd

    names = unique_names(columns)
    data = [[record.get(column) for column in columns] for record in records]
    return typed(pd.DataFrame(data, columns=names, dtype=object))


# --- Vendor HTTP ----------------------------------------------------------------------------------------------------


def http_failure(vendor: str, response: httpx.Response, not_found: str, refused: str) -> SyncFailed:
    """A vendor's error reply in the words the card shows (moved, no longer shared, sign-in ended)."""
    if response.status_code == 404:
        return SyncFailed(not_found)
    if response.status_code in (401, 403):
        return SyncFailed(refused)
    if response.status_code == 429:
        return SyncFailed(f"{vendor} asked us to slow down. The next update tries again.")
    return SyncFailed(f"{vendor} answered with an error ({response.status_code}). The next update tries again.")


def unreachable(vendor: str) -> SyncFailed:
    return SyncFailed(f"Couldn't reach {vendor}. The next update tries again.")


def last_financial_year_start(today: date) -> date:
    """TallyPrime's "Vouchers from" when empty: 1 April of the previous (Indian) financial year (4.12)."""
    current = today.year if today.month >= 4 else today.year - 1
    return date(current - 1, 4, 1)
