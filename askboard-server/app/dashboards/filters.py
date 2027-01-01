"""Dashboard filters and cross-filters, turned into each tile's extra conditions (plan 05 sections 4.4 and 4.5).

A filter is defined on one dataset column. It reaches every tile it targets (an empty `targets` list means
every tile) whose dataset has a column with the same name; a tile without that column is skipped and the
reply lists the pair in `ignored_filters`. Values combine with AND, on top of the chart's own filters.

Value shapes per kind (empty or null means "All", no condition):

- multi_value, search: a list of values -> `column IN (...)`
- single_value: one value -> `column = value`
- numeric_range: `{"min": 10, "max": null}` -> `>= min` and/or `<= max`
- date_range: `{"preset": "last_30_days"}` or `{"from": "2026-10-01", "to": "2026-12-31"}` (either side may
  be empty; `to` takes the whole day), resolved in the request's time zone.

Hidden and locked filters always use their default; a required filter falls back to its default when the
viewer clears it. A cross-filter `{column, value, source_key}` names the column as the source tile shows it
(`columnAliases`), so it is mapped back to the real column, then applied to every other tile with that column.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from app.charts import query

KINDS: dict[str, str] = {
    "single_value": "select",
    "multi_value": "multi-select",
    "search": "search",
    "date_range": "date-range",
    "numeric_range": "number-range",
}
LIST_KINDS = ("multi_value", "search")
MAX_VALUES = 1000
GRAIN_MONTHS = {"month": 1, "quarter": 3, "year": 12}

Scalar = str | int | float | bool


@dataclass
class TilePlan:
    """What one tile runs with."""

    extra: list[dict[str, Any]] = field(default_factory=list)
    filtered: bool = False  # a filter or cross-filter narrows it now ("Filtered" badge)


@dataclass
class Compiled:
    tiles: dict[str, TilePlan]
    applied: dict[str, Any]  # filter key -> the value used (None = All)
    ignored: list[dict[str, str]]  # {"filter", "tile"}: targeted, but the tile's dataset lacks the column


# --- Values --------------------------------------------------------------------------------------------------------


def _scalar(value: Any) -> Scalar | None:
    if isinstance(value, bool | int | float | str):
        return value
    return None


def clean_value(kind: str, value: Any) -> Any:
    """A request value in the kind's shape, or None for "All" (bad shapes count as All)."""
    if value is None:
        return None
    if kind in LIST_KINDS:
        items = value if isinstance(value, list) else [value]
        kept = [v for v in (_scalar(i) for i in items[:MAX_VALUES]) if v is not None and v != ""]
        return kept or None
    if kind == "single_value":
        if isinstance(value, list):
            value = value[0] if value else None
        scalar = _scalar(value)
        return None if scalar is None or scalar == "" else scalar
    if kind == "numeric_range":
        if not isinstance(value, dict):
            return None
        out = {}
        for side in ("min", "max"):
            raw = value.get(side)
            if isinstance(raw, int | float) and not isinstance(raw, bool):
                out[side] = raw
        return out or None
    if kind == "date_range":
        if isinstance(value, str):
            value = {"preset": value}
        if not isinstance(value, dict):
            return None
        preset = value.get("preset")
        if isinstance(preset, str) and preset:
            return None if preset == "all_time" else {"preset": preset}
        days = {side: str(value[side])[:10] for side in ("from", "to") if value.get(side)}
        return days or None
    return None


def effective_value(spec: Mapping[str, Any], picked: Mapping[str, Any], *, has_pick: bool) -> Any:
    """The value a filter applies: the default when hidden or locked, or when nothing (or nothing valid) is
    picked and the filter is required; otherwise the viewer's pick, or the default when they picked nothing."""
    kind = str(spec.get("kind"))
    default = clean_value(kind, spec.get("default"))
    if spec.get("hidden") or spec.get("locked") or not spec.get("editable", True):
        return default
    if not has_pick:
        return default
    value = clean_value(kind, picked.get(str(spec["key"])))
    if value is None and spec.get("required"):
        return default
    return value


def conditions(kind: str, column: str, value: Any) -> list[dict[str, Any]]:
    """The chart filter items (app/charts/query.py `condition`) for one filter value."""
    if value is None:
        return []
    if kind in LIST_KINDS:
        return [{"column": column, "op": "in", "value": list(value)}]
    if kind == "single_value":
        return [{"column": column, "op": "=", "value": value}]
    if kind == "numeric_range":
        out = []
        if "min" in value:
            out.append({"column": column, "op": ">=", "value": value["min"]})
        if "max" in value:
            out.append({"column": column, "op": "<=", "value": value["max"]})
        return out
    if kind == "date_range":
        if "preset" in value:
            return [{"column": column, "op": "date_range", "value": {"preset": value["preset"]}}]
        return [{"column": column, "op": "date_range", "value": {"start": value.get("from"), "end": value.get("to")}}]
    return []


# --- Cross-filters --------------------------------------------------------------------------------------------------


def _grain_range(raw: Any, grain: str) -> dict[str, Any] | None:
    """A clicked time value as the whole period of its grain, e.g. March 2026 -> 1 to 31 March."""
    try:
        start = datetime.fromisoformat(str(raw)[:19]).date()
    except ValueError:
        return None
    if grain == "day":
        end = start
    elif grain == "week":
        end = start + timedelta(days=6)
    elif grain in GRAIN_MONTHS:
        index = start.year * 12 + start.month - 1 + GRAIN_MONTHS[grain]
        end = date(index // 12, index % 12 + 1, 1) - timedelta(days=1)
    else:
        return None
    return {"start": start.isoformat(), "end": end.isoformat()}


def real_column(display: str, aliases: Any) -> str:
    """The dataset column behind a display name in a tile's `columnAliases` (real -> shown)."""
    if isinstance(aliases, dict):
        for real, shown in aliases.items():
            if shown == display:
                return str(real)
    return display


def cross_conditions(item: Mapping[str, Any], column: str) -> list[dict[str, Any]]:
    value = item.get("value")
    grain = item.get("grain")
    if isinstance(grain, str) and grain and not isinstance(value, list):
        bounds = _grain_range(value, grain)
        if bounds:
            return [{"column": column, "op": "date_range", "value": bounds}]
    if isinstance(value, list):
        values = [v for v in (_scalar(i) for i in value[:MAX_VALUES]) if v is not None]
        return [{"column": column, "op": "in", "value": values}] if values else []
    scalar = _scalar(value)
    if scalar is None:
        return [{"column": column, "op": "is_null"}]
    return [{"column": column, "op": "=", "value": scalar}]


# --- The compiler -------------------------------------------------------------------------------------------------


def compile_filters(
    specs: Sequence[Mapping[str, Any]],
    tiles: Sequence[Mapping[str, Any]],
    columns_of: Callable[[int], set[str]],
    picked: Mapping[str, Any] | None = None,
    cross_filters: Sequence[Mapping[str, Any]] | None = None,
    *,
    skip_filter: str | None = None,
) -> Compiled:
    """Each tile's extra conditions. `tiles` are `{key, dataset_id, config}` (chart config, for aliases).

    `skip_filter` leaves one filter out (its own options are counted under the others)."""
    picked = picked or {}
    plans = {str(t["key"]): TilePlan() for t in tiles}
    applied: dict[str, Any] = {}
    ignored: list[dict[str, str]] = []
    by_key = {str(t["key"]): t for t in tiles}

    for spec in specs:
        key = str(spec["key"])
        value = effective_value(spec, picked, has_pick=key in picked)
        applied[key] = value
        if key == skip_filter or value is None:
            continue
        column = str(spec["column"])
        targets = [str(k) for k in spec.get("targets") or []]
        explicit = bool(targets)
        for tile_key in targets or list(by_key):
            tile = by_key.get(tile_key)
            if tile is None or tile.get("dataset_id") is None:
                continue
            if column not in columns_of(int(tile["dataset_id"])):
                if explicit:
                    ignored.append({"filter": key, "tile": tile_key})
                continue
            plans[tile_key].extra.extend(conditions(str(spec["kind"]), column, value))
            plans[tile_key].filtered = True

    for item in cross_filters or []:
        source_key = str(item.get("source_key") or "")
        source = by_key.get(source_key)
        aliases = (source.get("config") or {}).get("columnAliases") if source else None
        column = real_column(str(item.get("column") or ""), aliases)
        if not column:
            continue
        for tile_key, tile in by_key.items():
            if tile_key == source_key or tile.get("dataset_id") is None:
                continue  # a chart never filters itself
            if column not in columns_of(int(tile["dataset_id"])):
                continue
            plans[tile_key].extra.extend(cross_conditions(item, column))
            plans[tile_key].filtered = True

    return Compiled(tiles=plans, applied=applied, ignored=ignored)


def resolved_targets(
    spec: Mapping[str, Any], tiles: Sequence[Mapping[str, Any]], columns_of: Callable[[int], set[str]]
) -> list[str]:
    """The tile keys a filter reaches ("Affects N charts")."""
    column = str(spec["column"])
    wanted = {str(k) for k in spec.get("targets") or []}
    out = []
    for tile in tiles:
        if wanted and str(tile["key"]) not in wanted:
            continue
        if tile.get("dataset_id") is not None and column in columns_of(int(tile["dataset_id"])):
            out.append(str(tile["key"]))
    return sorted(out)


def check_preset(value: Any) -> str | None:
    """A message when a date filter's default names an unknown preset."""
    if isinstance(value, dict) and value.get("preset") and value["preset"] not in query.PRESETS:
        return f'"{value["preset"]}" isn\'t a date range.'
    return None
