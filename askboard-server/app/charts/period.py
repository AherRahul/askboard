"""Big Number: a period still in progress, compared with the same days of the period before.

A Big Number with a trend by week, month, quarter or year compares its latest period with the one before
it. When the data stops part way through the latest period (December up to the 25th), the whole of November
against 25 days of December reads as a fall that isn't there. For that case this works out the period
before over the same days (1 to 25 November); the card compares with it instead and says so
("vs 1-25 Nov"). A period that is complete, or a card set to compare with anything else, is left alone.

Two small queries do it, through the same `run` as the chart (same filters, row rules and cache): the latest
date in the chart's rows, then the value over the matching days. Anything that goes wrong leaves the card
as it was, comparing whole periods: this never stops the chart itself from drawing.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from app.charts import configs
from app.core.envelope import ApiError

log = logging.getLogger(__name__)

# The grains a period can be part-way through (a day is always whole).
GRAINS = ("week", "month", "quarter", "year")
# Settings of the card itself that don't belong in the two helper queries (a saved config also carries the
# derived `dimensions` and `metrics` keys, which a query without a chart type reads first).
CARD_ONLY = ("x", "secondaryMetric", "freshnessColumn", "timeGrains", "sort", "series", "dimensions", "metrics")

RunOne = Callable[[dict[str, Any]], dict[str, Any]]


def _day(value: Any) -> date | None:
    """The day of a date, timestamp or ISO text ("2026-12-01", "2026-12-25T18:04:00"), or None."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        return None


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def bounds(start: date, grain: str) -> tuple[date, date]:
    """The start of the period before `start`'s, and the start of the one after it."""
    if grain == "week":
        return start - timedelta(days=7), start + timedelta(days=7)
    step = {"month": 1, "quarter": 3, "year": 12}[grain]
    return _add_months(start, -step), _add_months(start, step)


def _cell(row: dict[str, Any], name: str) -> Any:
    """A row's value by column name, case ignored (databases may change a name's case)."""
    if name in row:
        return row[name]
    lower = name.lower()
    return next((value for key, value in row.items() if key.lower() == lower), None)


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN is not a number to compare with


def period_to_date(config: dict[str, Any], rows: list[dict[str, Any]], run_one: RunOne) -> dict[str, Any] | None:
    """`{"through", "from", "to", "previous"}` when the card's latest period is part-way through, else None.

    `through` is the latest day in the data; `from` and `to` are the same days of the period before (the end
    day included) and `previous` its value. `run_one(config)` runs a config without a chart type.
    """
    x = config.get("x")
    given = config.get("timeGrains")
    grains: dict[str, Any] = given if isinstance(given, dict) else {}
    grain = grains.get(x) if isinstance(x, str) else None
    if not isinstance(x, str) or not x or grain not in GRAINS or len(rows) < 2:
        return None
    if config.get("bigNumberComparisonMode", "previous_period") != "previous_period":
        return None
    if config.get("bigNumberShowDelta") is False:
        return None
    measures = configs.values_for(config, "y")
    start = _day(_cell(rows[-1], x))
    if not measures or start is None:
        return None

    base = {key: value for key, value in config.items() if key not in CARD_ONLY}
    chosen = config.get("metricAggregations")
    aggregations: dict[str, Any] = chosen if isinstance(chosen, dict) else {}
    try:
        # The latest day the data reaches, under the card's own filters.
        latest = run_one({**base, "y": [x], "metrics": [x], "metricAggregations": {**aggregations, x: "max"}})
        through = _day(_cell(latest["rows"][0], latest["columns"][0])) if latest["rows"] else None
        before, after = bounds(start, grain)
        if through is None or through < start or through >= after - timedelta(days=1):
            return None  # no data in the period, or the period is complete
        # The same days of the period before, never past its own end (30 March against February's 28).
        end = min(before + (through - start), start - timedelta(days=1))
        span = {"start": before.isoformat(), "end": end.isoformat()}
        filters = [*(config.get("filters") or []), {"column": x, "op": "date_range", "value": span}]
        earlier = run_one({**base, "y": [measures[0]], "metrics": [measures[0]], "filters": filters})
    except ApiError as err:
        log.info("period to date skipped: %s", err.message)
        return None
    previous = _number(_cell(earlier["rows"][0], earlier["columns"][0])) if earlier["rows"] else None
    if previous is None:
        return None
    # Data with one row a period (a snapshot on the 1st) gives the same value for "the same days" as for the whole
    # period before: then whole periods are what's compared, and the card says "vs Nov 2026", not "vs 1 Nov".
    whole = _number(_cell(rows[-2], measures[0]))
    if whole is not None and abs(whole - previous) <= 1e-9 * max(1.0, abs(whole)):
        return None
    return {"through": through.isoformat(), "from": before.isoformat(), "to": end.isoformat(), "previous": previous}
