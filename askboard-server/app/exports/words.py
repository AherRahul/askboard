"""The filters as a sentence, and the "Made ..." line, for the PDF's pages (plan 06 section 4.7).

"Category is Bath & body; Order date is Last 30 days; Payment method = UPI (from Orders by payment method)":
each filter that narrows the page now, in the words its chip uses, then each cross-filter with the tile it came
from. Hidden filters are left out (viewers never see them); "No filters" when nothing narrows the page.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.dashboards import filters as dash_filters

NO_FILTERS = "No filters"
LIST_SHOWN = 10  # values written out before "and N more"

# The dashboard date popover's labels (the web app's DATE_PRESETS).
DATE_PRESETS = {
    "all_time": "All time",
    "today": "Today",
    "yesterday": "Yesterday",
    "last_7_days": "Last 7 days",
    "last_14_days": "Last 14 days",
    "last_30_days": "Last 30 days",
    "last_90_days": "Last 90 days",
    "this_week": "This week",
    "last_week": "Last week",
    "this_month": "This month",
    "last_month": "Last month",
    "this_quarter": "This quarter",
    "last_quarter": "Last quarter",
    "this_year": "This year",
    "last_year": "Last year",
    "last_12_months": "Last 12 months",
    "year_to_date": "Year to date",
}


def _dmy(iso: str) -> str:
    """ "2026-10-01" -> "01-10-2026", as the date inputs and chips write it."""
    parts = iso[:10].split("-")
    return f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else iso


def _scalar(value: Any) -> str:
    if value is None:
        return "empty"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _listed(values: Sequence[Any]) -> str:
    shown = ", ".join(_scalar(v) for v in values[:LIST_SHOWN])
    rest = len(values) - LIST_SHOWN
    return f"{shown} and {rest} more" if rest > 0 else shown


def value_words(kind: str, value: Any) -> str:
    """One filter's value as the chip would say it, written out in full."""
    if kind == "date_range":
        if "preset" in value:
            return DATE_PRESETS.get(str(value["preset"]), str(value["preset"]))
        start, end = value.get("from"), value.get("to")
        if start and end:
            return f"{_dmy(str(start))} to {_dmy(str(end))}"
        return f"from {_dmy(str(start))}" if start else f"until {_dmy(str(end))}"
    if kind == "numeric_range":
        low, high = value.get("min"), value.get("max")
        if low is not None and high is not None:
            return f"{_scalar(low)} to {_scalar(high)}"
        return f"at least {_scalar(low)}" if low is not None else f"at most {_scalar(high)}"
    if isinstance(value, list):
        return _listed(value)
    return _scalar(value)


def sentence(
    specs: Sequence[Mapping[str, Any]],
    values: Mapping[str, Any],
    cross_filters: Sequence[Mapping[str, Any]],
    tile_titles: Mapping[str, str],
) -> str:
    """The page's filters in words: the values the tiles run with (defaults where nothing was picked)."""
    parts: list[str] = []
    for spec in specs:
        if spec.get("hidden"):
            continue
        key = str(spec["key"])
        value = dash_filters.effective_value(spec, values, has_pick=key in values)
        if value is None:
            continue
        parts.append(f"{spec.get('name') or key} is {value_words(str(spec.get('kind')), value)}")
    for item in cross_filters:
        label = str(item.get("label") or item.get("column") or "")
        if not label:
            continue
        raw = item.get("value")
        shown = _listed(raw) if isinstance(raw, list) else _scalar(raw)
        source = tile_titles.get(str(item.get("source_key") or ""))
        parts.append(f"{label} = {shown} (from {source})" if source else f"{label} = {shown}")
    return "; ".join(parts) if parts else NO_FILTERS


def made_line(moment: datetime, zone: str) -> str:
    """ "Made 23-12-2026 14:05 Asia/Kolkata": when the file was made, in the requester's time zone."""
    local = moment.astimezone(ZoneInfo(zone))
    return f"Made {local:%d-%m-%Y %H:%M} {zone}"
