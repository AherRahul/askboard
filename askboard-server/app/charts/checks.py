"""The editor's checks, `POST /charts/validate` (plan 04 section 4.3).

Missing slots (`missing_slot`) are only the start; the checks go further (plan 9 #15 a):
every required slot is checked (Scatter's Y, the maps' longitude and "To" pair), Parallel coordinates needs
two measures, a Table needs something to show, columns must exist (`unknown_column`) and slots that need
numbers or dates say so (`wrong_kind`). An incomplete config is never an HTTP error.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.charts import configs
from app.charts.registry import ChartType, Slot

NUMERIC_PREFIXES = ("int", "uint", "float", "decimal", "double")
COUNTING = ("count", "count_distinct")
ADDING = ("sum", "avg")


@dataclass(frozen=True)
class FieldInfo:
    """One name a slot can hold: a dataset column, a dataset metric or a chart calculated field."""

    name: str
    kind: str  # number | date | text | bool | measure


def kind_of_dtype(data_type: str | None, is_temporal: bool = False) -> str:
    dtype = (data_type or "").lower()
    if is_temporal or dtype.startswith("datetime") or dtype in ("date", "timestamp"):
        return "date"
    if dtype == "bool":
        return "bool"
    if dtype.startswith(NUMERIC_PREFIXES):
        return "number"
    return "text"


def slot_name(slot: Slot) -> str:
    """ "PERIODS SINCE" -> "Periods since", for messages."""
    label = slot.label.replace(" (OPTIONAL)", "")
    return label[:1] + label[1:].lower()


def _issue(path: str, code: str, message: str) -> dict[str, str]:
    return {"path": path, "code": code, "message": message, "severity": "error"}


def _kind_problem(slot: Slot, info: FieldInfo, config: dict[str, Any], raw: bool) -> str | None:
    # Any metric slot adds up in aggregate mode: SUM and AVG need numbers, the other aggregations don't.
    adds_up = slot.kind == "metric" and not raw and slot.role is None
    if adds_up and configs.aggregation_of(config, info.name) in ADDING and info.kind not in ("number", "measure"):
        return f"{slot_name(slot)} needs a number column."
    if slot.needs == "number":
        if info.kind in ("number", "measure"):
            return None
        if slot.kind == "metric" and not raw and configs.aggregation_of(config, info.name) in COUNTING:
            return None  # counting text is a number
        return f"{slot_name(slot)} needs a number column."
    if slot.needs == "date" and info.kind in ("number", "bool", "measure"):
        return f"{slot_name(slot)} needs a date column."
    return None


def check(chart_type: ChartType, config: dict[str, Any], fields: dict[str, FieldInfo]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    slots = configs.visible_slots(chart_type, config)
    raw = configs.plan(chart_type, config).raw
    for slot in slots:
        values = configs.values_for(config, slot.key)
        if slot.required and not values and slot.message:
            issues.append(_issue(slot.path, "missing_slot", slot.message))
            continue
        for name in values:
            info = fields.get(name)
            if info is None:
                issues.append(_issue(slot.path, "unknown_column", f'Column "{name}" is not in this dataset.'))
                continue
            problem = _kind_problem(slot, info, config, raw)
            if problem:
                issues.append(_issue(slot.path, "wrong_kind", problem))

    if chart_type.min_measures and len(configs.values_for(config, "y")) == 1:
        issues.append(_issue("y", "too_few", chart_type.extra_messages["too_few"]))
    if chart_type.query_mode == "table":
        if config.get("queryMode") == "raw":
            if not configs.values_for(config, "rawColumns"):
                issues.append(_issue("rawColumns", "missing_slot", chart_type.extra_messages["table_raw"]))
        elif not configs.values_for(config, "dimensions") and not configs.values_for(config, "y"):
            issues.append(_issue("dimensions", "missing_slot", chart_type.extra_messages["table_aggregate"]))

    for item in config.get("filters") or []:
        column = item.get("column") if isinstance(item, dict) else None
        if isinstance(column, str) and column and column not in fields:
            issues.append(_issue("filters", "unknown_column", f'Column "{column}" is not in this dataset.'))
    sort = config.get("sort")
    if isinstance(sort, dict) and sort.get("column") and sort["column"] not in fields:
        issues.append(_issue("sort", "unknown_column", f'Column "{sort["column"]}" is not in this dataset.'))
    return {"valid": not issues, "issues": issues, "warnings": []}
