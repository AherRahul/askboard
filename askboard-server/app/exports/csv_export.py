"""CSV downloads (plan 06 sections 3.13 and 4.8): "Chart data" and "Dataset rows".

Both go through the tile's own query path, never a separate one, so row rules, column rules and every filter
apply exactly as they do on screen:

- "Chart data" is the tile's reply itself (app.dashboards.data.run_tiles with the page's filters and
  cross-filters), or the saved chart's (app.charts.service.data) from the chart editor: the rows the chart
  drew, headed by the names the chart shows them under (`columnAliases`).
- "Dataset rows" are the chart's dataset rows, every column, in raw mode through the chart query builder: the
  chart's saved filters, the dashboard's filter and cross-filter conditions for that tile (the same compiler
  the tiles use) and the security hook of app.datasets.source; at most 100,000 rows.

The format: UTF-8 with a byte-order mark (so Excel reads ₹ and names right), commas, CRLF line ends, a header
row, quotes only where needed; numbers unformatted, dates `YYYY-MM-DD`, date-times `YYYY-MM-DD HH:MM:SS`.
Text a spreadsheet would run as a formula (starting with =, +, -, @) gets a leading apostrophe.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, TextIO

import numpy as np
from sqlalchemy.orm import Session

from app.charts import query
from app.charts import service as chart_service
from app.charts.configs import Plan
from app.core.envelope import ApiError
from app.dashboards import data
from app.dashboards import filters as dash_filters
from app.dashboards import service as dashboards
from app.datasets import service as datasets
from app.datasets import source
from app.exports import state
from app.governance.policies import enforce
from app.models import Chart, Dashboard, Dataset, ExportJob
from app.sqllab import runner
from app.sqllab.values import json_value

ROWS_CAP = 100_000  # plan 06, 4.10
DIRECT_ROWS = 10_000  # "Dataset rows" past this many become a background job
TILE_NOT_FOUND = "That tile isn't on this board any more."
CHART_MISSING = "This chart was deleted."
DATASET_MISSING = "This chart's dataset was deleted."

ISO_DATETIME = re.compile(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
NUMBER = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]
    truncated: bool = False

    @property
    def count(self) -> int:
        return len(self.rows)


@dataclass
class TileScope:
    """A tile on a dashboard, with the page state its data runs under."""

    document: dict[str, Any]
    item_key: str
    values: dict[str, Any]
    cross_filters: list[dict[str, Any]]
    parameters: dict[str, Any] = field(default_factory=dict)  # what-if values (plan 05 4.12)
    currency: str | None = None  # the currency switcher's choice (Chart data only: Dataset rows stay as stored)


# --- Cells ----------------------------------------------------------------------------------------------------------


def _guard(text: str) -> str:
    """A leading apostrophe on text a spreadsheet would treat as a formula (numbers like -12 are left alone)."""
    if text.startswith(FORMULA_START) and not NUMBER.match(text):
        return "'" + text
    return text


def _text(text: str, date_only: bool = False) -> str:
    match = ISO_DATETIME.match(text)
    if match:
        return match.group(1) if date_only else f"{match.group(1)} {match.group(2)}"
    return _guard(text)


def cell(value: Any, date_only: bool = False) -> str:
    """One value as CSV text: empty for null, true/false, numbers as they are, ISO dates."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return np.format_float_positional(value, trim="-") if math.isfinite(value) else ""
    if isinstance(value, Decimal):
        return format(value, "f") if value.is_finite() else ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, bytes | bytearray | memoryview):
        return f"<binary {len(bytes(value))} bytes>"
    if isinstance(value, list | tuple | dict):
        return _guard(json.dumps(json_value(value)))
    return _text(str(value), date_only)


def _date_only_columns(columns: Sequence[str], rows: Sequence[dict[str, Any]]) -> set[str]:
    """Columns whose date-times all fall at midnight (a month or day grain): written as plain dates."""
    out = set()
    for column in columns:
        seen = False
        for row in rows:
            value = row.get(column)
            if value is None:
                continue
            match = ISO_DATETIME.match(value) if isinstance(value, str) else None
            if not match or match.group(2) != "00:00:00" or (match.group(3) and set(match.group(3)[1:]) != {"0"}):
                break
            seen = True
        else:
            if seen:
                out.add(column)
    return out


# --- Writing --------------------------------------------------------------------------------------------------------


def write(handle: TextIO, table: Table) -> None:
    writer = csv.writer(handle, lineterminator="\r\n")
    writer.writerow([_guard(h) for h in table.header])
    writer.writerows(table.rows)


def to_bytes(table: Table) -> bytes:
    buffer = io.StringIO()
    write(buffer, table)
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def write_file(path: Path, table: Table) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        write(handle, table)


# --- The tile behind a download -------------------------------------------------------------------------------------


def tile_spec(db: Session, document: dict[str, Any], item_key: str, chart: Chart) -> dict[str, Any]:
    """The tile, which must show this chart (a dashboard can't be used to read another chart's rows)."""
    spec = next((s for s in dashboards.tile_specs(db, document) if s["key"] == item_key), None)
    if spec is None or spec["kind"] != "chart" or spec["chart_id"] is None or int(spec["chart_id"]) != chart.id:
        raise ApiError(404, "not_found", TILE_NOT_FOUND)
    return spec


def tile_title(spec: dict[str, Any], chart: Chart) -> str:
    return str(spec["item"].get("title_override") or chart.name or "Chart")


def _tile_conditions(db: Session, scope: TileScope, chart: Chart) -> list[dict[str, Any]]:
    """The tile's filter and cross-filter conditions, from the compiler the tiles themselves use."""
    tile_spec(db, scope.document, scope.item_key, chart)
    specs = [s for s in dashboards.tile_specs(db, scope.document) if s["kind"] in ("chart", "kpi")]
    columns = dashboards.Columns(db)
    columns.load({int(s["dataset_id"]) for s in specs if s["dataset_id"] is not None})
    compiled = dash_filters.compile_filters(
        scope.document.get("filters") or [], specs, columns, scope.values, scope.cross_filters
    )
    plan = compiled.tiles.get(scope.item_key)
    return list(plan.extra) if plan else []


# --- Chart data -----------------------------------------------------------------------------------------------------


def chart_data(
    db: Session, user_id: int, chart: Chart, scope: TileScope | None, tz: str | None, *, currency: str | None = None
) -> Table:
    """The rows the chart drew, under the names it shows (amounts in the currency on screen)."""
    if scope is None:
        reply = chart_service.data(db, user_id, chart, {"currency": currency})
        columns, rows = list(reply["columns"]), list(reply["rows"])
    else:
        tile_spec(db, scope.document, scope.item_key, chart)
        reply = data.run_tiles(
            db,
            user_id,
            scope.document,
            values=scope.values,
            cross_filters=scope.cross_filters,
            tile_keys=[scope.item_key],
            force_refresh=False,
            tz=tz,
            detail=False,
            parameters=scope.parameters,
            currency=scope.currency,
        )
        tile = next(iter(reply["tiles"]), None)
        if tile is None:
            raise ApiError(404, "not_found", TILE_NOT_FOUND)
        if tile["status"] != "ok":
            error = tile.get("error") or {}
            raise ApiError(409, str(error.get("code") or "tile_failed"), str(error.get("message") or data.TILE_FAILED))
        columns, rows = list(tile["columns"]), list(tile["rows"])
    aliases = (chart.config or {}).get("columnAliases")
    aliases = aliases if isinstance(aliases, dict) else {}
    header = [str(aliases.get(c) or c).strip() or c for c in columns]
    dates = _date_only_columns(columns, rows)
    body = [[cell(row.get(c), c in dates) for c in columns] for row in rows]
    return Table(header, body)


# --- Dataset rows ---------------------------------------------------------------------------------------------------


def dataset_rows(db: Session, user_id: int, chart: Chart, scope: TileScope | None, tz: str | None, limit: int) -> Table:
    """The chart's dataset rows under its saved filters and the page's filters, every column, up to `limit`."""
    dataset = db.get(Dataset, chart.dataset_id)
    if dataset is None:
        raise ApiError(409, "dataset_missing", DATASET_MISSING)
    config = dict(chart.config or {})
    extra = _tile_conditions(db, scope, chart) if scope is not None else []
    reader = source.reader(db, dataset)
    zone, week_start = chart_service.time_prefs(db)
    # Columns a column rule hides from this person are left out of the file rather than failing it (phase 07).
    hidden = enforce.hidden_names(db, user_id, dataset)
    names = [c.column_name for c in reader.columns if c.column_name not in hidden]
    built = Plan(raw=True, raw_columns=names)
    builder = query.Builder(chart_service._sources(db, dataset, reader, config, built), reader, week_start)
    sql = query.build(
        builder, built, config, row_limit=limit, tz=data.valid_zone(tz) or zone, extra_filters=extra or None
    )
    sql = source.apply_security(db, user_id, dataset, sql)
    timeout = datasets.query_timeout(dataset)
    try:
        fetched = reader.run(sql, max_rows=limit + 1, timeout_s=timeout)
    except runner.Stopped as stop:
        raise ApiError(504, "query_timeout", runner.timeout_message(timeout)) from stop
    except runner.QueryFailed as failure:
        raise ApiError(502, "query_failed", failure.message) from failure
    header = [str(n) for n in fetched.names] if len(fetched.names) == len(names) else names
    rows = [[cell(v) for v in row] for row in fetched.rows[:limit]]
    return Table(header, rows, truncated=len(fetched.rows) > limit)


def rows_for_job(db: Session, job: ExportJob) -> Table:
    """A background "Dataset rows" job: the same query, as the person who asked, up to the 100,000 cap."""
    chart = db.get(Chart, job.chart_id) if job.chart_id is not None else None
    if chart is None:
        raise ApiError(409, "chart_missing", CHART_MISSING)
    options = job.options or {}
    saved = state.clean(options.get("state"))
    scope = None
    if job.dashboard_id is not None and options.get("item_key"):
        row = db.get(Dashboard, job.dashboard_id)
        if row is None or row.deleted_at is not None:
            raise ApiError(404, "not_found", dashboards.NOT_FOUND)
        document = state.document_at(db, row, int(options.get("version") or row.version))
        scope = TileScope(
            document, str(options["item_key"]), saved["filters"], saved["cross_filters"], saved["parameters"]
        )
    return dataset_rows(db, job.requested_by or 0, chart, scope, saved["tz"], ROWS_CAP)
