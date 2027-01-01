"""Charts: listing, saving, deleting, checking and running them (plan 04 sections 4.1 to 4.10 and 6).

The routes in `app/api/charts.py` are thin; the rules live here. Every query runs in a session scoped to
the caller's workspace, so another workspace's chart is simply not found (404).

Preview (an unsaved config) and data (a saved chart) share one pipeline, `run()`:
config -> plan (slots to dimensions and measures) -> SQL (app/charts/query.py) -> security hook -> cache
-> the dataset's reader (source database, or DuckDB over an imported snapshot) -> rows and a summary.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.charts import checks, configs, period, query, registry
from app.charts.configs import Measure, Plan
from app.charts.registry import ChartType
from app.core import clock
from app.core.envelope import ApiError, validation_error
from app.dashboards import parameters as what_if
from app.data import currencies
from app.datasets import formula, source, sync
from app.datasets import service as datasets
from app.models import Chart, ChartFavorite, Connection, Dataset, DatasetColumn, DatasetMetric, WorkspacePreferences
from app.plans import service as plans
from app.services.workspace import forget_stats, register_count
from app.sqllab import jobs, runner
from app.sqllab.values import json_value

NAME_REQUIRED = "Give the chart a name."
UNKNOWN_TYPE = "Pick one of the chart types."
DATASET_MISSING = "This chart's dataset was deleted. Pick another source."
NOTHING_TO_RUN = "Add a field to see the chart."
FIX_FIRST = "Fix the chart's fields first."
CACHE_SKIP_LABEL = "Skips the cache"
NEVER_EXPIRES = 30 * 86_400  # a connection's "0 never expires"; the dataset version in the key still ends it
DEFAULT_SOURCE_LIMIT = 10_000

SORTS: dict[str, list[Any]] = {
    "-updated_at": [Chart.updated_at.desc(), Chart.id.desc()],
    "updated_at": [Chart.updated_at, Chart.id],
    "-created_at": [Chart.created_at.desc(), Chart.id.desc()],
    "created_at": [Chart.created_at, Chart.id],
    "name": [func.lower(Chart.name), Chart.id],
    "-name": [func.lower(Chart.name).desc(), Chart.id.desc()],
}
SCOPES = ("mine", "favorites", "certified")

# Where a chart is used. Phase 05 adds dashboards, phase 10 alerts and workflows: (db, chart_id) -> items,
# each `{"id", "name"}` (dashboards also `charts`). Until then the groups are empty.
USAGE_GROUPS = ("dashboards", "alerts", "workflows")
UsageFinder = Callable[[Session, int], list[dict[str, Any]]]
USAGE_FINDERS: dict[str, list[UsageFinder]] = {group: [] for group in USAGE_GROUPS}
# A forced delete: phase 05 removes the chart's tiles (a new dashboard version), phase 10 disables alerts.
FORCE_DELETE_HOOKS: list[Callable[[Session, int], None]] = []


def register_usage(group: str, finder: UsageFinder) -> None:
    USAGE_FINDERS[group].append(finder)


def usage(db: Session, group: str, chart_id: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for finder in USAGE_FINDERS[group]:
        found.extend(finder(db, chart_id))
    return found


# --- Reading rows --------------------------------------------------------------------------------------------------


def get_row(db: Session, chart_id: int) -> Chart:
    row = db.get(Chart, chart_id)
    if row is None:
        raise ApiError(404, "not_found", "Chart not found.")
    return row


def chart_type_of(key: str | None) -> ChartType:
    found = registry.get(key or "")
    if found is None:
        raise validation_error({"chart_type": UNKNOWN_TYPE})
    return found


def dataset_of(db: Session, dataset_id: int | None) -> Dataset:
    row = db.get(Dataset, dataset_id) if dataset_id else None
    if row is None:
        raise ApiError(404, "dataset_not_found", "Dataset not found.")
    return row


def _favorites(db: Session, user_id: int, ids: list[int] | None = None) -> set[int]:
    stmt = select(ChartFavorite.chart_id).where(ChartFavorite.user_id == user_id)
    if ids is not None:
        stmt = stmt.where(ChartFavorite.chart_id.in_(ids))
    return set(db.scalars(stmt))


def _dataset_names(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    return {row.id: row.name for row in db.execute(select(Dataset.id, Dataset.name).where(Dataset.id.in_(ids)))}


# --- Freshness and cache time (4.10) -------------------------------------------------------------------------------


def _connection_timeout(db: Session, dataset: Dataset) -> int | None:
    if dataset.connection_id is None or dataset.query_mode == "import":
        return None
    connection = db.get(Connection, dataset.connection_id)
    value = (connection.metadata_json or {}).get("chart_cache_timeout") if connection is not None else None
    try:
        return int(value) if value is not None and str(value).strip() != "" else None
    except (TypeError, ValueError):
        return None


def freshness(db: Session, chart_timeout: int | None, dataset: Dataset) -> dict[str, Any]:
    """`{seconds, source, label}`, first that is set: the chart, the dataset, the connection, the workspace.

    0 on a chart or dataset means "run every time"; on the connection 0 means "never expires" and -1
    "skip the cache" (the connection form's own wording). The two meanings stay apart here.
    """
    if chart_timeout is not None:
        return {"seconds": chart_timeout, "source": "chart", "label": datasets.freshness_label(chart_timeout)}
    if dataset.cache_timeout is not None:
        return datasets.freshness(dataset, 0)
    connection = _connection_timeout(db, dataset)
    if connection is not None:
        if connection < 0:
            return {"seconds": 0, "source": "connection", "label": CACHE_SKIP_LABEL}
        if connection == 0:
            return {"seconds": NEVER_EXPIRES, "source": "connection", "label": "Until the data changes"}
        return {"seconds": connection, "source": "connection", "label": datasets.freshness_label(connection)}
    return datasets.freshness(dataset, datasets.workspace_freshness(db))


# --- Replies -------------------------------------------------------------------------------------------------------


def item_out(chart: Chart, dataset_name: str | None, is_favorite: bool, used: dict[str, int]) -> dict[str, Any]:
    return {
        "id": chart.id,
        "name": chart.name,
        "description": chart.description,
        "chart_type": chart.chart_type,
        "dataset_id": chart.dataset_id,
        "dataset_name": dataset_name,
        "cache_timeout": chart.cache_timeout,
        "is_certified": chart.is_certified,
        "certified_by": chart.certified_by,
        "is_favorite": is_favorite,
        "dashboards_count": used.get("dashboards", 0),
        "alerts_count": used.get("alerts", 0),
        "created_by": chart.created_by,
        "created_at": chart.created_at,
        "updated_at": chart.updated_at,
    }


def _usage_counts(db: Session, chart_id: int) -> dict[str, int]:
    return {group: len(usage(db, group, chart_id)) for group in USAGE_GROUPS}


def detail_out(db: Session, chart: Chart, user_id: int) -> dict[str, Any]:
    dataset = db.get(Dataset, chart.dataset_id)
    is_favorite = chart.id in _favorites(db, user_id, [chart.id])
    out = item_out(chart, dataset.name if dataset else None, is_favorite, _usage_counts(db, chart.id))
    fresh = freshness(db, chart.cache_timeout, dataset) if dataset else None
    out.update(
        {
            "config": chart.config,
            "config_version": chart.config_version,
            "effective_cache_timeout": fresh["seconds"] if fresh else None,
            "freshness": fresh,
            "certification_details": chart.certification_details,
            "updated_by": chart.updated_by,
        }
    )
    return out


# --- List and numbers (6.1, 6.2) ---------------------------------------------------------------------------------


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def list_rows(
    db: Session,
    user_id: int,
    *,
    search: str,
    chart_type: str | None,
    dataset_id: int | None,
    scope: str | None,
    sort: str,
    page: int,
    page_size: int,
    limit: ColumnElement[bool] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """`limit` is the role-scope clause (app/governance/reach.py) when the person's reach is limited."""
    stmt = select(Chart)
    if limit is not None:
        stmt = stmt.where(limit)
    if search.strip():
        pattern = _like(search.strip())
        stmt = stmt.where(or_(Chart.name.ilike(pattern, escape="\\"), Chart.description.ilike(pattern, escape="\\")))
    if chart_type:
        stmt = stmt.where(Chart.chart_type == chart_type)
    if dataset_id:
        stmt = stmt.where(Chart.dataset_id == dataset_id)
    if scope == "mine":
        stmt = stmt.where(Chart.created_by == user_id)
    elif scope == "favorites":
        stmt = stmt.where(Chart.id.in_(select(ChartFavorite.chart_id).where(ChartFavorite.user_id == user_id)))
    elif scope == "certified":
        stmt = stmt.where(Chart.is_certified.is_(True))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(db.scalars(stmt.order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)))
    names = _dataset_names(db, {r.dataset_id for r in rows})
    favorites = _favorites(db, user_id, [r.id for r in rows])
    items = [item_out(r, names.get(r.dataset_id), r.id in favorites, _usage_counts(db, r.id)) for r in rows]
    return items, total


def stats(db: Session, user_id: int) -> dict[str, int]:
    def count(*where: Any) -> int:
        return int(db.scalar(select(func.count()).select_from(Chart).where(*where)) or 0)

    favorites = int(
        db.scalar(
            select(func.count())
            .select_from(ChartFavorite)
            .join(Chart, Chart.id == ChartFavorite.chart_id)
            .where(ChartFavorite.user_id == user_id)
        )
        or 0
    )
    return {
        "total": count(),
        "mine": count(Chart.created_by == user_id),
        "favorites": favorites,
        "certified": count(Chart.is_certified.is_(True)),
    }


# --- Save (6.5, 6.6, 6.8) ------------------------------------------------------------------------------------------


def _clean_name(raw: str | None) -> str:
    name = (raw or "").strip()
    if not name:
        raise validation_error({"name": NAME_REQUIRED})
    return name[:255]


def _cache_timeout(value: int | None) -> int | None:
    """`-1` (and nothing) means "use the dataset's freshness" and is stored as null (6.5)."""
    if value is None or value < 0:
        return None
    return value


def _check_saveable(db: Session, chart_type: ChartType, dataset: Dataset, config: dict[str, Any]) -> None:
    """A save is refused only for columns that don't exist; missing slots are saved ("N to fix" stays)."""
    result = checks.check(chart_type, config, field_infos(db, dataset, config))
    bad = [i for i in result["issues"] if i["code"] == "unknown_column"]
    if bad:
        raise ApiError(422, "invalid_chart_config", bad[0]["message"], {"issues": result["issues"]})


def create(db: Session, org_id: int, user_id: int, body: dict[str, Any]) -> Chart:
    chart_type = chart_type_of(body.get("chart_type"))
    dataset = dataset_of(db, body.get("dataset_id"))
    config = configs.normalize(chart_type, dict(body.get("config") or {}))
    _check_saveable(db, chart_type, dataset, config)
    name = body.get("name")
    chart = Chart(
        organization_id=org_id,
        name=_clean_name(name if name is not None else f"Untitled {chart_type.name}"),
        description=(body.get("description") or "").strip() or None,
        chart_type=chart_type.key,
        dataset_id=dataset.id,
        config=config,
        cache_timeout=_cache_timeout(body.get("cache_timeout")),
        created_by=user_id,
        updated_by=user_id,
    )
    plans.check_limit(db, org_id, "charts")  # phase 12, held until the commit below
    db.add(chart)
    db.commit()
    forget_stats(org_id)
    return chart


def update(db: Session, chart: Chart, user_id: int, body: dict[str, Any]) -> Chart:
    """Last save wins (4.1). Changing the type or dataset re-reads the config against them."""
    if "name" in body:
        chart.name = _clean_name(body["name"])
    if "description" in body:
        chart.description = (body["description"] or "").strip() or None
    if "cache_timeout" in body:
        chart.cache_timeout = _cache_timeout(body["cache_timeout"])
    if "chart_type" in body and body["chart_type"] is not None:
        chart.chart_type = chart_type_of(body["chart_type"]).key
    if "dataset_id" in body and body["dataset_id"] is not None:
        chart.dataset_id = dataset_of(db, body["dataset_id"]).id
    if {"config", "chart_type", "dataset_id"} & body.keys():
        chart_type = chart_type_of(chart.chart_type)
        raw = body["config"] if body.get("config") is not None else chart.config
        config = configs.normalize(chart_type, dict(raw or {}))
        _check_saveable(db, chart_type, dataset_of(db, chart.dataset_id), config)
        chart.config = config
    chart.updated_by = user_id
    chart.updated_at = clock.now()
    db.commit()
    return chart


def duplicate(db: Session, chart: Chart, user_id: int, name: str | None) -> Chart:
    """A copy of name, type, dataset and config; not favorites, certification or usage (6.8)."""
    plans.check_limit(db, chart.organization_id, "charts")  # phase 12
    copy = Chart(
        organization_id=chart.organization_id,
        name=_clean_name(name if name is not None else f"Copy of {chart.name}"),
        description=chart.description,
        chart_type=chart.chart_type,
        dataset_id=chart.dataset_id,
        config=dict(chart.config or {}),
        config_version=chart.config_version,
        cache_timeout=chart.cache_timeout,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(copy)
    db.commit()
    forget_stats(chart.organization_id)
    return copy


# --- Favorites and certification (6.9, 6.10) -----------------------------------------------------------------------


def set_favorite(db: Session, chart: Chart, user_id: int, on: bool) -> bool:
    found = db.get(ChartFavorite, (chart.id, user_id))
    if on and found is None:
        db.add(ChartFavorite(organization_id=chart.organization_id, chart_id=chart.id, user_id=user_id))
    elif not on and found is not None:
        db.delete(found)
    db.commit()
    return on


def certify(db: Session, chart: Chart, user_id: int, note: str | None) -> Chart:
    chart.is_certified = True
    chart.certified_by = user_id
    chart.certification_details = {"note": (note or "").strip() or None, "certified_at": clock.now().isoformat()}
    db.commit()
    return chart


def uncertify(db: Session, chart: Chart) -> Chart:
    chart.is_certified = False
    chart.certified_by = None
    chart.certification_details = None
    db.commit()
    return chart


# --- Dependencies and delete (6.4, 6.7) ------------------------------------------------------------------------------


def dependencies(db: Session, chart: Chart) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for group in USAGE_GROUPS:
        items = []
        for item in usage(db, group, chart.id):
            entry = {"id": item["id"], "name": item["name"]}
            if group == "dashboards":
                entry["charts"] = item.get("charts", [])
            items.append(entry)
        out[group] = {"count": len(items), "items": items}
    out["favorites_count"] = int(
        db.scalar(select(func.count()).select_from(ChartFavorite).where(ChartFavorite.chart_id == chart.id)) or 0
    )
    out["can_delete_without_force"] = not any(out[g]["count"] for g in USAGE_GROUPS)
    return out


def _in_use_message(deps: dict[str, Any]) -> str:
    parts = []
    for group, noun in (("dashboards", "board"), ("alerts", "alert"), ("workflows", "automation")):
        n = deps[group]["count"]
        if n:
            parts.append(f"{n} {noun}{'' if n == 1 else 's'}")
    there = "there" if len(parts) == 1 else "those"
    return f"This chart is used on {' and '.join(parts)}. Delete it anyway to remove it from {there} too."


def delete(db: Session, chart: Chart, *, force: bool) -> None:
    deps = dependencies(db, chart)
    if not deps["can_delete_without_force"]:
        if not force:
            raise ApiError(409, "chart_in_use", _in_use_message(deps), deps)
        for hook in FORCE_DELETE_HOOKS:
            hook(db, chart.id)
    organization_id = chart.organization_id
    db.delete(chart)
    db.commit()
    forget_stats(organization_id)


# --- Phase 03 hooks: what uses a dataset, and deleting a dataset's charts ------------------------------------------


def _charts_on_dataset(db: Session, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.scalars(select(Chart).where(Chart.dataset_id == dataset_id).order_by(Chart.id))
    out = []
    for chart in rows:
        chart_type = registry.get(chart.chart_type)
        used = sorted(configs.used_columns(chart_type, chart.config or {})) if chart_type else []
        out.append({"id": chart.id, "name": chart.name, "columns": used})
    return out


def _delete_dataset_charts(db: Session, dataset_id: int) -> int:
    rows = list(db.scalars(select(Chart).where(Chart.dataset_id == dataset_id)))
    for chart in rows:
        for hook in FORCE_DELETE_HOOKS:
            hook(db, chart.id)
        db.delete(chart)
    db.flush()
    return len(rows)


def _count_charts(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Chart)) or 0)


register_count("charts", _count_charts)
sync.register_finder("charts", _charts_on_dataset)
datasets.CASCADE_HOOKS.append(_delete_dataset_charts)


# --- Fields: what names mean in a chart ------------------------------------------------------------------------------


def _calculated_fields(config: dict[str, Any]) -> list[dict[str, Any]]:
    """The chart's own f(x) fields: `calculatedFields: [{"name", "formula", "data_type"?}]` (4.9)."""
    items = config.get("calculatedFields") or []
    return [f for f in items if isinstance(f, dict) and isinstance(f.get("name"), str) and f.get("name")]


def translate_field(text: str, infos: dict[str, formula.ColumnInfo], dialect: str) -> formula.Translated:
    """A formula as a measure when it adds something up, else as a one-value-per-row column.

    What-if tokens (`{{param.key}}`, plan 05 4.12) a dashboard didn't fill in first become NULL here, so the
    chart still runs in the chart editor and after a parameter is deleted."""
    text = what_if.substitute(text, {})
    try:
        return formula.translate(text, infos, dialect, kind="metric")
    except formula.FormulaError as err:
        if err.message != formula.NEEDS_AGGREGATE:
            raise
    return formula.translate(text, infos, dialect, kind="column")


def _infos(db: Session, dataset: Dataset) -> dict[str, formula.ColumnInfo]:
    return {
        c.column_name: formula.ColumnInfo(name=c.column_name, is_calculated=c.is_calculated, expression=c.expression)
        for c in source.dataset_columns(db, dataset.id)
    }


def _metrics(db: Session, dataset: Dataset) -> list[DatasetMetric]:
    return list(
        db.scalars(
            select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id, DatasetMetric.is_active.is_(True))
        )
    )


def field_infos(db: Session, dataset: Dataset, config: dict[str, Any]) -> dict[str, checks.FieldInfo]:
    """Every name a slot may hold, with its kind, for the checks."""
    fields = {
        c.column_name: checks.FieldInfo(c.column_name, checks.kind_of_dtype(c.data_type, c.is_temporal))
        for c in source.dataset_columns(db, dataset.id)
    }
    for metric in _metrics(db, dataset):
        fields.setdefault(metric.metric_name, checks.FieldInfo(metric.metric_name, "measure"))
    infos = _infos(db, dataset)
    for item in _calculated_fields(config):
        name = item["name"]
        try:
            translated = translate_field(str(item.get("formula") or ""), infos, "duckdb")
        except formula.FormulaError:
            fields[name] = checks.FieldInfo(name, "text")
            continue
        if translated.has_aggregate:
            fields[name] = checks.FieldInfo(name, "measure")
        else:
            given = str(item.get("data_type") or "")
            kind = {"number": "number", "date": "date", "boolean": "bool", "bool": "bool"}.get(given, "text")
            fields[name] = checks.FieldInfo(name, kind)
    return fields


def _sources(
    db: Session, dataset: Dataset, reader: source.Reader, config: dict[str, Any], built: Plan
) -> query.Sources:
    columns = {c.column_name for c in reader.columns}
    found = query.Sources(
        dialect=reader.dialect,
        columns=columns,
        calculated={c.column_name for c in reader.columns if c.is_calculated},
    )
    infos = {
        c.column_name: formula.ColumnInfo(name=c.column_name, is_calculated=c.is_calculated, expression=c.expression)
        for c in reader.columns
    }
    for item in _calculated_fields(config):
        try:
            translated = translate_field(str(item.get("formula") or ""), infos, reader.dialect)
        except formula.FormulaError as err:
            raise ApiError(422, "invalid_formula", f"{item['name']}: {err.message}") from err
        target = found.measure_sql if translated.has_aggregate else found.field_sql
        target[item["name"]] = translated.sql
    wanted = {m.column for m in built.measures} - columns - set(found.measure_sql) - set(found.field_sql)
    if wanted:
        for metric in _metrics(db, dataset):
            if metric.metric_name not in wanted:
                continue
            try:
                translated = formula.translate(metric.expression, infos, reader.dialect, kind="metric")
            except formula.FormulaError as err:
                raise ApiError(422, "invalid_formula", f"{metric.label}: {err.message}") from err
            found.metric_sql[metric.metric_name] = translated.sql
    return found


def _metric_formats(metrics: list[DatasetMetric], built: Plan) -> dict[str, str]:
    used = {m.column for m in built.measures}
    return {m.metric_name: m.format_pattern for m in metrics if m.metric_name in used and m.format_pattern}


_TOTAL_CALL = re.compile(r"\s*(SUM|COUNT)\s*\(", re.IGNORECASE)
_TOTALS = frozenset({"sum", "count"})


def _adds_up(expression: str) -> bool:
    """A metric whose whole formula is one SUM(...) or COUNT(...), not of DISTINCT values: two groups' values
    add up to the value of both. "SUM([a]) / SUM([b])", AVG, MIN, MAX and COUNT(DISTINCT ...) do not."""
    found = _TOTAL_CALL.match(expression)
    text = expression.rstrip()
    if not found or not text.endswith(")"):
        return False
    inner = text[found.end() : -1]
    depth = 0
    for char in inner:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth < 0:  # the first call closed before the end
            return False
    return depth == 0 and not inner.lstrip().upper().startswith("DISTINCT")


def _not_additive(metrics: list[DatasetMetric], built: Plan) -> list[str]:
    """The measures (reply columns) whose values can't be added across groups, so a chart never sums them into
    "Other": averages, ratios, distinct counts, smallest and largest values."""
    formulas = {m.metric_name: m.expression for m in metrics}
    out = []
    for measure in built.measures:
        formula_text = formulas.get(measure.column)
        adds = _adds_up(formula_text) if formula_text is not None else measure.aggregation in _TOTALS
        if not adds:
            out.append(measure.alias)
    return out


def _labels(
    columns: list[DatasetColumn],
    metrics: list[DatasetMetric],
    built: Plan,
    config: dict[str, Any],
    reply_columns: list[str],
) -> dict[str, str]:
    """The friendly name of each reply column, for the axis titles, legends and headers a chart shows.

    A metric key reads the metric's label and a column its column label. A measure aliased
    `<column>__<aggregation>` (its column is also grouped, so the chart holds it twice) reads "<label> (avg)".
    A name without a label, or with a label equal to the name, is left out; the browser then shows the name.
    The chart's own calculated fields are named by the user already. When the reply's names differ from the
    plan's (a source that answers in upper case), both spellings are given.
    """
    column_labels = {c.column_name: (c.label or "").strip() for c in columns}
    metric_labels = {m.metric_name: (m.label or "").strip() for m in metrics}
    own = {item["name"] for item in _calculated_fields(config)}

    def label_of(name: str) -> str:
        if name in own:
            return ""
        return metric_labels.get(name) or column_labels.get(name) or ""

    planned: list[tuple[str, str]] = []
    if built.raw:
        planned = [(name, label_of(name)) for name in built.raw_columns]
    else:
        planned = [(name, label_of(name)) for name in built.dimensions]
        for measure in built.measures:
            label = label_of(measure.column)
            if label and measure.alias != measure.column:
                label = f"{label} ({measure.aggregation.replace('_', ' ')})"
            planned.append((measure.alias, label))
    same_order = len(reply_columns) == len(planned)
    out: dict[str, str] = {}
    for index, (name, label) in enumerate(planned):
        if not label or label == name:
            continue
        out[name] = label
        if same_order and reply_columns[index] != name:
            out[reply_columns[index]] = label
    return out


# --- Checks (6.11) -------------------------------------------------------------------------------------------------


def validate(db: Session, body: dict[str, Any]) -> dict[str, Any]:
    chart_type = chart_type_of(body.get("chart_type"))
    dataset = dataset_of(db, body.get("dataset_id"))
    config = dict(body.get("config") or {})
    return checks.check(chart_type, config, field_infos(db, dataset, config))


def check_formula(db: Session, body: dict[str, Any]) -> dict[str, Any]:
    """`POST /charts/calculated-fields/check` (6.16): translate, then run it once on no rows."""
    dataset = dataset_of(db, body.get("dataset_id"))
    text = str(body.get("formula") or "").strip()
    if not text:
        return {"valid": False, "message": formula.EMPTY}
    try:
        reader = source.reader(db, dataset)
    except ApiError:
        reader = source.reader(db, dataset, from_source=True)
    infos = {
        c.column_name: formula.ColumnInfo(name=c.column_name, is_calculated=c.is_calculated, expression=c.expression)
        for c in reader.columns
    }
    try:
        translated = translate_field(text, infos, reader.dialect)
    except formula.FormulaError as err:
        return {"valid": False, "message": err.message}
    select_list = f"{translated.sql} AS {source.quote('f', reader.dialect)}"
    sql = source.limited(select_list, reader.from_clause(needed=set()), 1, reader.dialect, where="1 = 0")
    try:
        reader.run(sql, max_rows=1, timeout_s=min(datasets.CHECK_TIMEOUT_S, datasets.query_timeout(dataset)))
    except runner.Stopped:
        return {"valid": False, "message": runner.timeout_message(datasets.CHECK_TIMEOUT_S)}
    except runner.QueryFailed as failure:
        return {"valid": False, "message": datasets.REJECTED.format(message=failure.message)}
    kind = "measure" if translated.has_aggregate else "column"
    return {"valid": True, "kind": kind, "sql": translated.sql, "message": None}


# --- Suggestions (4.15) ---------------------------------------------------------------------------------------------


def suggest(db: Session, body: dict[str, Any]) -> dict[str, Any]:
    """Chart types that fit the columns placed so far, best first."""
    dataset = dataset_of(db, body.get("dataset_id"))
    config = dict(body.get("config") or {})
    fields = field_infos(db, dataset, config)
    placed: list[str] = []
    for key in ("x", "series", "y", "size", "dimensions", "scatterPointColumn"):
        for name in configs.values_for(config, key):
            if name not in placed:
                placed.append(name)
    kinds = [fields[n].kind for n in placed if n in fields]
    dates = kinds.count("date")
    measures = kinds.count("number") + kinds.count("measure")
    texts = len(kinds) - dates - measures
    names = {n.lower() for n in placed}

    rules: list[tuple[bool, list[str], str]] = [
        ({"latitude", "longitude"} <= names or {"lat", "lon"} <= names, ["geo_bubble", "geo_density"],
         "Latitude and longitude"),
        (dates == 1 and measures == 1 and texts == 0, ["line", "bar", "big_number", "calendar_heatmap"],
         "One date and one measure"),
        (dates == 1 and measures == 1 and texts == 1, ["line", "stream", "bump", "bar"],
         "One date, one measure and one category"),
        (texts == 1 and measures == 1 and dates == 0, ["bar", "pie", "dot_plot", "waffle", "funnel", "table"],
         "One category and one measure"),
        (texts == 2 and measures == 1, ["pivot", "bar", "marimekko", "chord", "circle_pack"],
         "Two categories and one measure"),
        (measures == 2, ["scatter", "dot_plot", "table"], "Two measures"),
        (measures >= 3, ["bubble", "parallel"], "Three measures"),
        (measures == 1 and texts == 0 and dates == 0, ["big_number", "gauge"], "One measure"),
    ]  # fmt: skip
    out: list[dict[str, Any]] = []
    for matched, keys, reason in rules:
        if not matched:
            continue
        for rank, key in enumerate(keys):
            if registry.get(key) and all(s["chart_type"] != key for s in out):
                out.append({"chart_type": key, "score": round(0.95 - 0.05 * rank, 2), "reason": reason})
    return {"suggestions": out}


# --- The query pipeline (4.4) ---------------------------------------------------------------------------------------


def plan_from_keys(config: dict[str, Any]) -> Plan:
    """A preview body without `chart_type` runs its derived keys as given (6.12)."""
    if config.get("queryMode") == "raw":
        raw = configs.values_for(config, "rawColumns") or configs.values_for(config, "dimensions")
        return Plan(raw=True, raw_columns=list(dict.fromkeys(raw)))
    dimensions = list(dict.fromkeys(configs.values_for(config, "dimensions")))
    measures: list[Measure] = []
    for column in dict.fromkeys(configs.values_for(config, "metrics") or configs.values_for(config, "y")):
        alias = column if column not in dimensions else f"{column}__{configs.aggregation_of(config, column)}"
        measures.append(Measure(column, configs.aggregation_of(config, column), alias))
    given = config.get("timeGrains") or {}
    grains = (
        {c: g for c, g in given.items() if c in dimensions and g in configs.GRAINS} if isinstance(given, dict) else {}
    )
    return Plan(raw=False, dimensions=dimensions, measures=measures, time_grains=grains)


def time_prefs(db: Session) -> tuple[str, int]:
    """The workspace time zone and week start (0 = Monday), for date presets and time grains."""
    row = db.execute(select(WorkspacePreferences.timezone, WorkspacePreferences.week_start)).first()
    return (row[0] or "UTC", int(row[1] or 0)) if row else ("UTC", 0)


def display_currency(db: Session, config: dict[str, Any], asked: str | None = None) -> str:
    """The currency a chart shows amounts in: the one asked for (a board's switcher or default), else the chart's
    own `currencyCode`, else the workspace currency. Unknown codes are skipped."""
    for code in (asked, config.get("currencyCode")):
        if isinstance(code, str) and currencies.known(code.strip().upper()):
            return code.strip().upper()
    found = db.scalar(select(WorkspacePreferences.currency))
    return found if found and currencies.known(found) else "USD"


# A name in a calculated column's formula ([Net amount]) or a metric's SQL (SUM(net_amount)).
_NAMES = re.compile(r"\[([^\]]+)\]|([A-Za-z_][A-Za-z0-9_]*)")
ROW_CODES_LIMIT = 200


def _money_used(
    reader: source.Reader, metrics: list[DatasetMetric], chart_type: ChartType | None, config: dict[str, Any]
) -> set[str] | None:
    """The tagged money columns a chart reads: in a slot, filter or sort, or inside a calculated column or saved
    metric it uses. None (all of them) for the helper runs that have no chart type."""
    if chart_type is None or reader.conversion is None:
        return None
    tagged = set(reader.conversion.fixed) | set(reader.conversion.per_row)
    texts = {c.column_name: c.expression or "" for c in reader.columns if c.is_calculated}
    texts.update({m.metric_name: m.expression or "" for m in metrics})
    seen: set[str] = set()
    todo = list(configs.used_columns(chart_type, config))
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo.extend(bracketed or word for bracketed, word in _NAMES.findall(texts.get(name, "")))
    return seen & tagged


def _row_codes(
    db: Session, user_id: int, dataset: Dataset, reader: source.Reader, builder: query.Builder, sources: query.Sources,
    columns: set[str], ttl: int, refresh: bool, timeout: int,
) -> set[str] | None:  # fmt: skip
    """The currency codes the per-row money columns' code columns hold (upper case), read under the person's row
    rules and cached like the chart, so the note can name each currency and the ones without a rate. None when the
    read fails (the note then speaks of "each row's currency")."""
    found: set[str] = set()
    for name in sorted(columns):
        col = builder.column(name)
        sql = (
            f"SELECT UPPER({col}) AS {builder.quote('code')}\nFROM {reader.from_clause(sources.needed({name}))}"
            f"\nGROUP BY UPPER({col})"
        )
        sql = source.apply_security(db, user_id, dataset, query._limit_sql(sql, ROW_CODES_LIMIT, builder.dialect))

        def compute(sql: str = sql) -> dict[str, Any]:
            fetched = reader.run(sql, max_rows=ROW_CODES_LIMIT, timeout_s=timeout)
            return {"codes": [str(row[0]) for row in fetched.rows if row and row[0] is not None]}

        try:
            reply, _ = source.cached(source.cache_key(dataset, sql, "fxcodes"), ttl, refresh, compute)
        except (runner.Stopped, runner.QueryFailed, ApiError):
            return None
        found |= {code.strip().upper() for code in reply["codes"] if code.strip()}
    return found


def row_limit_for(dataset: Dataset, chart_type: ChartType | None, asked: int | None) -> int:
    """The type's limit (4.5), or the one asked for, never above the dataset's chart row limit nor the workspace's
    maximum row limit when it is switched on (phase 07 guardrails)."""
    cap = datasets.chart_row_limit(dataset)
    guard = datasets.workspace_guardrails(dataset)
    if guard is not None and guard.max_rows is not None:
        cap = min(cap, guard.max_rows)
    wanted = asked if asked and asked > 0 else (chart_type.row_limit if chart_type else 1000)
    return max(1, min(wanted, cap))


def _iso(moment: datetime | None) -> str | None:
    return moment.astimezone(UTC).isoformat() if moment else None


def run(
    db: Session,
    user_id: int,
    dataset: Dataset,
    *,
    chart_type: ChartType | None,
    config: dict[str, Any],
    row_limit: int | None,
    mode: str = "aggregate",
    force_refresh: bool = False,
    chart_timeout: int | None = None,
    extra_filters: list[dict[str, Any]] | None = None,
    history_source: str = "chart",
    tz: str | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    """Rows and a summary for one config (6.12). Raises 422 for a config that can't run yet.

    Money columns tagged with a currency come back in `currency` (else the chart's or the workspace's), and the
    reply says so in `currency` and `fx` (app/fx/convert.py)."""
    if chart_type is not None:
        result = checks.check(chart_type, config, field_infos(db, dataset, config))
        if not result["valid"]:
            first = result["issues"][0]["message"]
            raise ApiError(422, "invalid_chart_config", first, {"issues": result["issues"]})
        built = configs.plan(chart_type, config)
    else:
        built = plan_from_keys(config)
    if not built.output_columns:
        raise ApiError(422, "invalid_chart_config", NOTHING_TO_RUN, {"issues": []})

    limit = row_limit_for(dataset, chart_type, row_limit)
    reader = source.reader(db, dataset, currency=display_currency(db, config, currency), user_id=user_id)
    zone, week_start = time_prefs(db)
    sources = _sources(db, dataset, reader, config, built)
    builder = query.Builder(sources, reader, week_start)
    sql = query.build(builder, built, config, row_limit=limit, tz=tz or zone, extra_filters=extra_filters)
    sql = source.apply_security(db, user_id, dataset, sql)
    fresh = freshness(db, chart_timeout, dataset)
    timeout = datasets.query_timeout(dataset)
    ran = False

    def compute() -> dict[str, Any]:
        nonlocal ran
        ran = True
        try:
            fetched = reader.run(sql, max_rows=limit + 1, timeout_s=timeout)
        except runner.Stopped as stop:
            raise ApiError(504, "query_timeout", runner.timeout_message(timeout)) from stop
        except runner.QueryFailed as failure:
            raise ApiError(502, "query_failed", failure.message, {"database_message": failure.message}) from failure
        names = list(built.output_columns)
        if len(fetched.names) == len(names):
            names = [str(n) for n in fetched.names]
        rows = [{name: json_value(v) for name, v in zip(names, row, strict=False)} for row in fetched.rows[:limit]]
        now = clock.now()
        as_of = dataset.imported_at if reader.engine == "duckdb" and dataset.imported_at else now
        return {
            "rows": rows,
            "columns": names,
            "source_rows": len(fetched.rows[:limit]),
            "truncated": len(fetched.rows) > limit,
            "duration_ms": fetched.duration_ms,
            "computed_at": _iso(now),
            "data_as_of": _iso(as_of),
        }

    ttl = int(fresh["seconds"])
    if reader.engine == "duckdb" and fresh["source"] in ("workspace", "dataset") and ttl > 0:
        ttl = max(ttl, 3600)  # a snapshot only changes on refresh, and a refresh changes the key
    started = time.monotonic()
    try:
        reply, from_cache = source.cached(source.cache_key(dataset, sql, "chart"), ttl, force_refresh, compute)
    except ApiError as err:
        # How long the failed read took, so a timeout shows its real length in Run history.
        spent = int((time.monotonic() - started) * 1000)
        _history(db, user_id, dataset, reader, sql, "failed", err.message, history_source, duration_ms=spent)
        raise
    if ran:
        _history(db, user_id, dataset, reader, sql, "success", None, history_source,
                 duration_ms=reply["duration_ms"], row_count=reply["source_rows"])  # fmt: skip
    count = len(reply["rows"])
    metrics = _metrics(db, dataset)
    # The conversion note covers only the money columns this chart reads, and names each row's currency.
    fx = None
    if reader.conversion is not None:
        used = _money_used(reader, metrics, chart_type, config)
        code_columns = reader.conversion.code_columns(used)
        codes = (
            _row_codes(db, user_id, dataset, reader, builder, sources, code_columns, ttl, force_refresh, timeout)
            if code_columns
            else None
        )
        fx = reader.conversion.describe(used, codes)
    # A Big Number whose latest period is part-way through compares with the same days before it.
    to_date = None
    if chart_type is not None and chart_type.key == "big_number":

        def run_one(helper: dict[str, Any]) -> dict[str, Any]:
            return run(db, user_id, dataset, chart_type=None, config=helper, row_limit=1,
                       force_refresh=force_refresh, chart_timeout=chart_timeout, extra_filters=extra_filters,
                       history_source=history_source, tz=tz,
                       currency=display_currency(db, config, currency))  # fmt: skip

        to_date = period.period_to_date(config, reply["rows"], run_one)
    return {
        "rows": reply["rows"],
        "columns": reply["columns"],
        "metricFormats": _metric_formats(metrics, built),
        "notAdditive": _not_additive(metrics, built),
        "periodToDate": to_date,
        # Friendly names, so a chart shows "Margin %" where the rows say `margin_pct` (read live, not cached:
        # renaming a column changes the chart's words at once).
        "labels": _labels(reader.columns, metrics, built, config, reply["columns"]),
        "currency": reader.currency,
        "fx": fx,
        "summary": {
            "source_rows": reply["source_rows"],
            "prepared_rows": count,
            "returned_rows": count,
            "mode": mode,
            "cached": from_cache,
            "chart_cached": False,
            "duration_ms": reply["duration_ms"],
            "generated_sql": sql,
            "truncated": reply["truncated"],
            "row_limit": limit,
            "engine": reader.engine,
            "computed_at": reply["computed_at"],
            "data_as_of": reply["data_as_of"],
            "stale": False,
            "freshness_seconds": fresh["seconds"],
        },
        "_freshness": fresh,
    }


def _history(db: Session, user_id: int, dataset: Dataset, reader: source.Reader, sql: str, status: str,
             error: str | None, history_source: str, *, duration_ms: int | None = None,
             row_count: int | None = None) -> None:  # fmt: skip
    """Chart queries on the source database are written to query history with source `chart` (5.4), with how
    long they took and the rows they read. Runs with nobody behind them (user 0: the example dashboards' public
    links) aren't anyone's history."""
    if not user_id or reader.engine != "source" or reader.cfg is None or dataset.connection_id is None:
        return
    connection = db.get(Connection, dataset.connection_id)
    if connection is None:
        return
    jobs.write_history(db, dataset.organization_id, user_id, connection, reader.cfg, sql, reader.schema, status,
                       history_source, error, duration_ms=duration_ms, row_count=row_count)  # fmt: skip
    db.commit()


def preview(db: Session, user_id: int, body: dict[str, Any]) -> dict[str, Any]:
    dataset = dataset_of(db, body.get("dataset_id"))
    key = body.get("chart_type")
    chart_type = chart_type_of(key) if key else None
    config = dict(body.get("config") or {})
    reply = run(
        db,
        user_id,
        dataset,
        chart_type=chart_type,
        config=config,
        row_limit=body.get("row_limit"),
        mode=str(body.get("mode") or "aggregate"),
        force_refresh=bool(body.get("force_refresh")),
        chart_timeout=_cache_timeout(body.get("cache_timeout")),
    )
    reply.pop("_freshness", None)
    return reply


def data(db: Session, user_id: int, chart: Chart, body: dict[str, Any]) -> dict[str, Any]:
    """A saved chart's rows (6.13); dashboard filters are added on top of the chart's own (4.8)."""
    dataset = db.get(Dataset, chart.dataset_id)
    if dataset is None:
        raise ApiError(409, "dataset_missing", DATASET_MISSING)
    chart_type = chart_type_of(chart.chart_type)
    extra = [f for f in body.get("dashboard_filters") or [] if isinstance(f, dict) and not configs.is_empty_filter(f)]
    reply = run(
        db,
        user_id,
        dataset,
        chart_type=chart_type,
        config=dict(chart.config or {}),
        row_limit=None,
        force_refresh=bool(body.get("force_refresh")),
        chart_timeout=chart.cache_timeout,
        extra_filters=extra,
        currency=body.get("currency"),
    )
    reply["freshness"] = reply.pop("_freshness")
    reply["chart_type"] = chart.chart_type
    if body.get("include_chart"):
        reply["chart"] = detail_out(db, chart, user_id)
    return reply
