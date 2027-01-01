"""Tile data and filter options (plan 05 sections 4.4, 4.7, 6.6, 6.7 and 6.9).

One request runs many tiles: each tile's chart query (phase 04) with the dashboard's filters and cross-filters
added on top. A failing tile never fails the call: it comes back with `status: "error"` and a message, and
the other tiles still draw. Results are cached per chart, filter state and dataset version (phase 04 cache);
`force_refresh` skips the cache.

Embeds that limit rows by viewer (plan 06, 4.4) pass `viewer_rows`: every tile and filter list gets
`column IN (values)` for each limited column, on top of everything else. A tile whose dataset lacks one of
those columns returns no rows (`status: "no_viewer_column"`), so nobody sees rows that aren't theirs.
The conditions are part of the SQL, so the cache keeps each viewer's results apart.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.charts import query, registry
from app.charts import service as chart_service
from app.charts.configs import Plan
from app.core import clock
from app.core.envelope import ApiError
from app.dashboards import filters as dash_filters
from app.dashboards import parameters as what_if
from app.dashboards.service import Columns, tile_specs
from app.data import currencies
from app.datasets import service as datasets
from app.datasets import source
from app.fx import rates
from app.models import Dataset
from app.sqllab import runner
from app.sqllab.values import json_value

log = logging.getLogger(__name__)

CHART_MISSING = "This chart was deleted."
DATASET_MISSING = "This tile's dataset was deleted."
TILE_FAILED = "This chart couldn't load."
FILTER_NOT_FOUND = "That filter isn't on this board."
NO_VIEWER_COLUMN = "This chart has no column to limit each viewer's rows by, so it shows nothing here."
OPTIONS_TTL = 300


def valid_zone(tz: str | None) -> str | None:
    """The browser's time zone when it is a real one, else None (the workspace's applies)."""
    if not tz:
        return None
    try:
        ZoneInfo(tz)
    except (KeyError, ValueError):
        return None
    return tz


def _error(spec: dict[str, Any], code: str, message: str) -> dict[str, Any]:
    return {
        "key": spec["key"],
        "chart_id": spec["chart_id"],
        "tab": spec["tab"],
        "dataset_id": spec["dataset_id"],
        "chart_type": spec["chart_type"],
        "status": "error",
        "error": {"code": code, "message": message},
    }


def run_tiles(
    db: Session,
    user_id: int,
    document: dict[str, Any],
    *,
    values: dict[str, Any],
    cross_filters: Sequence[dict[str, Any]],
    tile_keys: Sequence[str] | None,
    force_refresh: bool,
    tz: str | None,
    detail: bool,
    viewer_rows: dict[str, list[Any]] | None = None,
    parameters: dict[str, Any] | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    """Rows for the asked tiles. `detail` adds the run summary and freshness (signed-in pages only).

    `parameters` are the viewer's what-if values (plan 05 4.12): checked against the document's definitions,
    defaults filling in the rest, then written into the charts' calculated fields.

    `currency` is the viewer's switcher; without it the board's default (`settings.currency`) applies, then each
    chart's own, then the workspace currency. Tagged money columns are converted into it."""
    specs = tile_specs(db, document)
    data_specs = [s for s in specs if s["kind"] in ("chart", "kpi")]
    columns = Columns(db)
    columns.load({int(s["dataset_id"]) for s in data_specs if s["dataset_id"] is not None})
    compiled = dash_filters.compile_filters(document.get("filters") or [], data_specs, columns, values, cross_filters)
    wanted = set(tile_keys) if tile_keys is not None else None
    values_in = what_if.resolve(what_if.definitions(document.get("settings")), parameters)
    zone = valid_zone(tz)
    shown_in = board_currency(document, currency, offered_currencies(db))
    out = []
    for spec in data_specs:
        if wanted is not None and spec["key"] not in wanted:
            continue
        dataset_id = spec["dataset_id"]
        if viewer_rows and dataset_id is not None and not set(viewer_rows) <= columns(int(dataset_id)):
            out.append(_no_viewer_column(spec))
            continue
        out.append(
            _run_one(
                db, user_id, spec, compiled, force_refresh=force_refresh, tz=zone, detail=detail,
                viewer_rows=viewer_rows, parameters=values_in, currency=shown_in,
            )
        )  # fmt: skip
    return {
        "applied_filters": compiled.applied,
        "ignored_filters": compiled.ignored,
        "tz": zone or chart_service.time_prefs(db)[0],
        "parameters": values_in,
        "generated_at": clock.now(),
        "currency": shown_in,
        "tiles": out,
    }


def board_currency(document: dict[str, Any], asked: str | None, offered: set[str] | None = None) -> str | None:
    """The viewer's choice when it is a known code (and, given `offered`, one of the switcher's choices), else the
    board's default, else None (each chart decides). A typed-in `?currency=JPY` without rates falls back."""
    settings = document.get("settings") if isinstance(document.get("settings"), dict) else {}
    viewer = asked.strip().upper() if isinstance(asked, str) else None
    if viewer and currencies.known(viewer) and (offered is None or viewer in offered):
        return viewer
    code = (settings or {}).get("currency")
    if isinstance(code, str) and currencies.known(code.strip().upper()):
        return code.strip().upper()
    return None


def offered_currencies(db: Session) -> set[str] | None:
    """The codes the board switcher offers in this workspace (none without rates); None outside a workspace."""
    organization_id = db.info.get("organization_id")
    if not organization_id:
        return None
    return {choice["code"] for choice in rates.switch_choices(db, int(organization_id))}


def _viewer_conditions(viewer_rows: dict[str, list[Any]] | None) -> list[dict[str, Any]]:
    return [{"column": column, "op": "in", "value": values} for column, values in (viewer_rows or {}).items()]


def _no_viewer_column(spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": spec["key"],
        "chart_id": spec["chart_id"],
        "tab": spec["tab"],
        "dataset_id": spec["dataset_id"],
        "chart_type": spec["chart_type"],
        "status": "no_viewer_column",
        "columns": [],
        "rows": [],
        "error": {"code": "no_viewer_column", "message": NO_VIEWER_COLUMN},
    }


def _run_one(
    db: Session,
    user_id: int,
    spec: dict[str, Any],
    compiled: dash_filters.Compiled,
    *,
    force_refresh: bool,
    tz: str | None,
    detail: bool,
    viewer_rows: dict[str, list[Any]] | None = None,
    parameters: dict[str, Any] | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    if spec["kind"] == "chart" and spec["chart"] is None:
        return _error(spec, "chart_missing", CHART_MISSING)
    dataset = db.get(Dataset, spec["dataset_id"]) if spec["dataset_id"] is not None else None
    if dataset is None:
        return _error(spec, "dataset_missing", DATASET_MISSING)
    chart_type = registry.get(spec["chart_type"] or "")
    plan = compiled.tiles.get(spec["key"])
    extra = [*(plan.extra if plan else []), *_viewer_conditions(viewer_rows)]
    try:
        reply = chart_service.run(
            db,
            user_id,
            dataset,
            chart_type=chart_type,
            config=what_if.apply(dict(spec["config"] or {}), parameters or {}),
            row_limit=None,
            force_refresh=force_refresh,
            chart_timeout=spec["chart"].cache_timeout if spec["chart"] is not None else None,
            extra_filters=extra or None,
            history_source="dashboard",
            tz=tz,
            currency=currency,
        )
    except ApiError as err:
        return _error(spec, err.code, err.message)
    except Exception:  # one tile's surprise must not break the others
        log.exception("dashboard tile %s failed", spec["key"])
        return _error(spec, "tile_failed", TILE_FAILED)
    summary = reply["summary"]
    tile = {
        "key": spec["key"],
        "chart_id": spec["chart_id"],
        "tab": spec["tab"],
        "dataset_id": spec["dataset_id"],
        "chart_type": spec["chart_type"],
        "status": "ok",
        "columns": reply["columns"],
        "rows": reply["rows"],
        "metricFormats": reply["metricFormats"],
        "notAdditive": reply["notAdditive"],
        "periodToDate": reply["periodToDate"],
        "labels": reply["labels"],
        "currency": reply["currency"],
        "fx": reply["fx"],
        "row_count": summary["returned_rows"],
        "truncated": summary["truncated"],
        "cached": summary["cached"],
        "filtered": bool(plan and plan.filtered),
    }
    if detail:
        tile["summary"] = summary
        tile["freshness"] = reply["_freshness"]
    return tile


# --- Filter options (6.7) ---------------------------------------------------------------------------------------


def filter_options(
    db: Session,
    user_id: int,
    document: dict[str, Any],
    key: str,
    body: dict[str, Any],
    viewer_rows: dict[str, list[Any]] | None = None,
) -> dict[str, Any]:
    """A filter's values with their row counts under the other filters (all of them with `show_all`)."""
    specs = document.get("filters") or []
    spec = next((f for f in specs if f["key"] == key), None)
    if spec is None:
        raise ApiError(404, "not_found", FILTER_NOT_FOUND)
    dataset = db.get(Dataset, spec["dataset_id"])
    if dataset is None:
        raise ApiError(409, "dataset_missing", DATASET_MISSING)
    column = str(spec["column"])
    limit = int(body.get("limit") or 100)
    if viewer_rows and not set(viewer_rows) <= Columns(db)(dataset.id):
        return {"options": [], "total": 0, "truncated": False}
    zone = valid_zone(body.get("tz"))

    extra: list[dict[str, Any]] = []
    if not body.get("show_all"):
        # The other filters reach this filter's dataset by column name, whatever tiles they target.
        others = [{**f, "targets": []} for f in specs if f["key"] != key]
        pseudo = [{"key": "__self", "dataset_id": dataset.id, "config": {}}]
        compiled = dash_filters.compile_filters(
            others, pseudo, Columns(db), body.get("values") or {}, body.get("cross_filters") or []
        )
        extra = compiled.tiles["__self"].extra
    extra = [*extra, *_viewer_conditions(viewer_rows)]
    allowed = [v for v in spec.get("options") or [] if v is not None]

    # Amounts in the other filters' conditions mean what the tiles show: the same currency as the tiles.
    asked = board_currency(document, body.get("currency"), offered_currencies(db))
    shown_in = chart_service.display_currency(db, {}, asked)
    reader = source.reader(db, dataset, currency=shown_in, user_id=user_id)
    zone_name, week_start = chart_service.time_prefs(db)
    sources = chart_service._sources(db, dataset, reader, {}, Plan(raw=True))
    builder = query.Builder(sources, reader, week_start)
    col = builder.column(column)
    where = [builder.condition(f, zone or zone_name) for f in extra]
    text = str(body.get("q") or "").strip()
    if text:
        where.append(builder.condition({"column": column, "op": "contains", "value": text}, zone or zone_name))
    if allowed:
        where.append(builder.condition({"column": column, "op": "in", "value": allowed}, zone or zone_name))
    from_clause = reader.from_clause(sources.needed({column, *(str(f.get("column")) for f in extra)}))
    where_sql = ("\nWHERE " + " AND ".join(f"({w})" for w in where)) if where else ""
    sql = (
        f"SELECT\n  {col} AS {builder.quote('value')},\n  COUNT(*) AS {builder.quote('count')}\nFROM {from_clause}"
        f"{where_sql}\nGROUP BY {col}\nORDER BY {col} ASC"
    )
    sql = query._limit_sql(sql, limit + 1, builder.dialect)
    sql = source.apply_security(db, user_id, dataset, sql)
    timeout = datasets.query_timeout(dataset)

    def compute() -> dict[str, Any]:
        try:
            fetched = reader.run(sql, max_rows=limit + 1, timeout_s=timeout)
        except runner.Stopped as stop:
            raise ApiError(504, "query_timeout", runner.timeout_message(timeout)) from stop
        except runner.QueryFailed as failure:
            raise ApiError(502, "query_failed", failure.message) from failure
        rows = [[json_value(v) for v in row] for row in fetched.rows]
        return {"rows": rows}

    reply, _ = source.cached(source.cache_key(dataset, sql, "options"), OPTIONS_TTL, False, compute)
    rows = reply["rows"]
    truncated = len(rows) > limit
    options = [{"value": r[0], "count": int(r[1] or 0)} for r in rows[:limit]]
    if allowed and not text:
        counted = {o["value"] for o in options}
        options += [{"value": v, "count": 0} for v in allowed if v not in counted]
        order = {v: i for i, v in enumerate(allowed)}
        options.sort(key=lambda o: order.get(o["value"], len(order)))
    # More values than the limit: the popover asks the server as the viewer types ("100+").
    return {"options": options, "total": len(options), "truncated": truncated}
