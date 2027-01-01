"""Reading a chart config: slot values, the query plan and the saved shape (plan 04 sections 4.2 and 6.12).

The browser sends one shape everywhere, the slot state (`x`, `y`, `series` and the named keys of the
registry). The server works out the rest (plan 9 #15 h):

- `plan()` says which columns are grouped, which are measured and how, or which rows are read raw;
- `normalize()` fills the derived keys a saved config carries (`dimensions`, `metrics`, `metricAggregations`,
  `queryMode`), so every stored config has the same shape, and drops client-only keys.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.charts import registry
from app.charts.registry import ChartType, Slot

AGGREGATIONS = ("sum", "avg", "count", "count_distinct", "min", "max", "first", "last")
GRAINS = ("day", "week", "month", "quarter", "year")
# Keys the editor adds for the preview that a saved chart doesn't keep (3.11).
CLIENT_ONLY = ("rawColumns", "showSummaryRow", "drillthroughColumns")


def values_for(config: dict[str, Any], key: str) -> list[str]:
    """The column names placed in one slot, in order, without blanks."""
    if key in ("y.0", "y.1"):
        y = config.get("y") or []
        index = int(key[-1])
        item = y[index] if isinstance(y, list) and len(y) > index else None
        return [item] if isinstance(item, str) and item else []
    value = config.get(key)
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str) and v]
    return []


def visible_slots(chart_type: ChartType, config: dict[str, Any]) -> list[Slot]:
    """The slots the DATA tab shows for this config (Table's mode, Gauge's target once a value is set)."""
    mode = "raw" if config.get("queryMode") == "raw" else "aggregate"
    out = []
    for slot in chart_type.slots:
        if slot.mode and slot.mode != mode:
            continue
        if slot.shown_after and not values_for(config, slot.shown_after):
            continue
        out.append(slot)
    return out


def aggregation_of(config: dict[str, Any], column: str) -> str:
    chosen = (config.get("metricAggregations") or {}).get(column) or config.get("aggregation") or "sum"
    return chosen if chosen in AGGREGATIONS else "sum"


@dataclass(frozen=True)
class Measure:
    column: str
    aggregation: str  # one of AGGREGATIONS, or "max" for a freshness column
    alias: str


@dataclass
class Plan:
    raw: bool
    dimensions: list[str] = field(default_factory=list)
    measures: list[Measure] = field(default_factory=list)
    raw_columns: list[str] = field(default_factory=list)
    time_grains: dict[str, str] = field(default_factory=dict)

    @property
    def output_columns(self) -> list[str]:
        if self.raw:
            return list(self.raw_columns)
        return [*self.dimensions, *(m.alias for m in self.measures)]

    @property
    def first_measure(self) -> Measure | None:
        return self.measures[0] if self.measures else None


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def plan(chart_type: ChartType, config: dict[str, Any]) -> Plan:
    """What the query reads for this config (4.4 steps 3 and 5)."""
    slots = [s for s in visible_slots(chart_type, config) if s.key != "drillthroughColumns"]
    if registry.is_raw(chart_type, config):
        columns: list[str] = []
        for slot in slots:
            columns.extend(values_for(config, slot.key))
        return Plan(raw=True, raw_columns=_unique(columns))

    dimensions: list[str] = []
    measured: list[tuple[str, str]] = []
    for slot in slots:
        values = values_for(config, slot.key)
        if slot.role == "max":
            measured.extend((v, "max") for v in values)
        elif slot.kind == "dimension":
            dimensions.extend(values)
        else:
            measured.extend((v, aggregation_of(config, v)) for v in values)
    dimensions = _unique(dimensions)
    measures: list[Measure] = []
    taken = set(dimensions)
    for column, aggregation in measured:
        if any(m.column == column for m in measures):
            continue
        alias = column if column not in taken else f"{column}__{aggregation}"
        taken.add(alias)
        measures.append(Measure(column, aggregation, alias))

    grains: dict[str, str] = {}
    given = config.get("timeGrains") or {}
    for column in dimensions:
        grain = given.get(column) if isinstance(given, dict) else None
        if grain in GRAINS:
            grains[column] = grain
    if chart_type.day_grain:
        for column in values_for(config, "x"):
            grains[column] = "day"
    return Plan(raw=False, dimensions=dimensions, measures=measures, time_grains=grains)


def used_columns(chart_type: ChartType, config: dict[str, Any]) -> set[str]:
    """Every column name this chart reads: slots, filters, sort (for "what uses this column", plan 03 4.9)."""
    names: set[str] = set()
    for slot in chart_type.slots:
        names.update(values_for(config, slot.key))
    for item in config.get("filters") or []:
        if isinstance(item, dict) and isinstance(item.get("column"), str):
            names.add(item["column"])
    sort = config.get("sort")
    if isinstance(sort, dict) and isinstance(sort.get("column"), str):
        names.add(sort["column"])
    return {n for n in names if n}


def is_empty_filter(item: dict[str, Any]) -> bool:
    """A card showing "No filter applied" or "Any value" filters nothing (3.6)."""
    if item.get("op") in ("is_null", "is_not_null"):
        return False
    value = item.get("value")
    if value is None or value == "" or value == []:
        return True
    if isinstance(value, dict):
        return not (value.get("preset") or value.get("start") or value.get("end"))
    if isinstance(value, list):
        return all(v in (None, "") for v in value)
    return False


def applied_filters(config: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        f
        for f in config.get("filters") or []
        if isinstance(f, dict) and isinstance(f.get("column"), str) and not is_empty_filter(f)
    ]


def normalize(chart_type: ChartType, config: dict[str, Any]) -> dict[str, Any]:
    """The config as it is stored: the type's initial keys under the given ones, derived keys filled in."""
    out = {**chart_type.initial, **config}
    built = plan(chart_type, out)
    out["queryMode"] = "raw" if built.raw else "aggregate"
    if chart_type.query_mode == "table":
        out["queryMode"] = "raw" if config.get("queryMode") == "raw" else "aggregate"
    if built.raw:
        out["dimensions"] = list(built.raw_columns) if chart_type.query_mode != "table" else out.get("dimensions", [])
    else:
        out["dimensions"] = list(built.dimensions)
        out["metrics"] = [m.column for m in built.measures if m.aggregation != "max"]
        out["metricAggregations"] = {m.column: m.aggregation for m in built.measures if m.aggregation != "max"}
    out["timeGrains"] = dict(built.time_grains)
    filters = out.get("filters")
    if not filters:
        out.pop("filters", None)
    for key in CLIENT_ONLY:
        if key == "rawColumns" and chart_type.query_mode == "table" and out.get("queryMode") == "raw":
            continue
        if key == "drillthroughColumns" and chart_type.key == "table" and out.get(key):
            continue
        if key == "showSummaryRow" and chart_type.key == "table":
            continue
        out.pop(key, None)
    return out
