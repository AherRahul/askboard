"""What an alert or report reads (plan 10 section 4.2).

- **Chart**: the saved chart's query through phase 04's chart data path, as the person given (the owner for
  scheduled runs), with `force_refresh` so an alert never sees a cached answer. The rows are the chart's result:
  its group-by columns and measures.
- **Dataset**: the dataset's rows through phase 03's reader with the person's row and column rules (phase 07
  `SECURITY_HOOKS`). An alert reads the first 500 rows; a CSV report reads up to its row cap.
- **Dashboard**: only named and counted here (PDF reports print it through phase 06's export jobs).

Reading never sends condition text to the source: conditions run in DuckDB over the rows read here
(`app.alerts.condition`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.charts import configs, registry
from app.charts import service as chart_service
from app.core.envelope import ApiError
from app.datasets import columns as cols
from app.datasets import service as dataset_service
from app.datasets import source
from app.governance.policies import enforce
from app.models import Chart, Dashboard, Dataset
from app.models.dashboards import DashboardTab
from app.sqllab import runner
from app.sqllab.values import json_value

READ_TIMEOUT_S = 60
CSV_ROW_CAP = 100_000  # a CSV report reads at most this many dataset rows (phase 06's rows export cap)

KIND_LABEL = {"chart": "the chart", "dataset": "the dataset", "dashboard": "the board"}


@dataclass(frozen=True)
class SourceRef:
    """The chart, dataset or dashboard an alert or report names."""

    kind: str  # chart, dataset, dashboard
    id: int
    name: str
    created_by: int | None
    path: str  # the page in the app
    exists: bool = True

    @property
    def label(self) -> str:
        """How messages name it: the chart "Revenue by region"."""
        return f'{KIND_LABEL[self.kind]} "{self.name}"' if self.exists else KIND_LABEL[self.kind]

    def as_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "id": self.id, "name": self.name}


@dataclass
class Rows:
    """What a read returned: column names (in order), their kinds (number, text, boolean, date) and the rows."""

    columns: list[str]
    kinds: dict[str, str]
    rows: list[dict[str, Any]] = field(default_factory=list)
    truncated: bool = False  # more rows existed than were read

    @property
    def count(self) -> int:
        return len(self.rows)


class ReadFailed(Exception):
    """The source couldn't be read; `reason` is the sentence after "Couldn't read {source}: "."""

    def __init__(self, reason: str, code: str = "read_failed") -> None:
        super().__init__(reason)
        self.reason = reason
        self.code = code


# --- Naming ---------------------------------------------------------------------------------------------------------


def chart_ref(db: Session, chart_id: int) -> SourceRef:
    chart = db.get(Chart, chart_id)
    if chart is None:
        return SourceRef("chart", chart_id, "", None, f"/app/charts/{chart_id}/edit", exists=False)
    return SourceRef("chart", chart.id, chart.name, chart.created_by, f"/app/charts/{chart.id}/edit")


def dataset_ref(db: Session, dataset_id: int) -> SourceRef:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        return SourceRef("dataset", dataset_id, "", None, f"/app/datasets/{dataset_id}", exists=False)
    return SourceRef("dataset", dataset.id, dataset_name(dataset), dataset.created_by, f"/app/datasets/{dataset.id}")


def dashboard_ref(db: Session, dashboard_id: int) -> SourceRef:
    board = db.get(Dashboard, dashboard_id)
    if board is None or board.deleted_at is not None:
        return SourceRef("dashboard", dashboard_id, "", None, "/app/dashboards", exists=False)
    return SourceRef("dashboard", board.id, board.name, board.created_by, f"/app/dashboards/{board.slug}")


def dataset_name(dataset: Dataset) -> str:
    return dataset.name or f"Dataset {dataset.id}"


def data_source(db: Session, chart_id: int | None, dataset_id: int | None) -> SourceRef | None:
    """The source rows come from: the chart when one is set, else the dataset."""
    if chart_id:
        return chart_ref(db, chart_id)
    if dataset_id:
        return dataset_ref(db, dataset_id)
    return None


def tab_count(db: Session, dashboard_id: int) -> int:
    found = db.scalar(select(func.count(DashboardTab.id)).where(DashboardTab.dashboard_id == dashboard_id))
    return max(1, int(found or 0))


# --- Columns --------------------------------------------------------------------------------------------------------


def dataset_columns(db: Session, user_id: int, dataset: Dataset) -> list[dict[str, str]]:
    """The dataset's columns this person may see (hidden columns of the column rules left out), A to Z."""
    hidden = enforce.hidden_names(db, user_id, dataset)
    found = [
        {"name": c.column_name, "kind": cols.kind_of(c.data_type)}
        for c in source.dataset_columns(db, dataset.id)
        if c.column_name not in hidden
    ]
    return sorted(found, key=lambda c: c["name"].lower())


def chart_columns(db: Session, user_id: int, chart: Chart) -> list[dict[str, str]]:
    """The chart's result columns (group-by columns, then measures) without running it. A chart whose config
    can't run yet has none."""
    chart_type = registry.get(chart.chart_type or "")
    if chart_type is None:
        return []
    try:
        built = configs.plan(chart_type, dict(chart.config or {}))
    except (ApiError, KeyError, TypeError, ValueError):
        return []
    dataset = db.get(Dataset, chart.dataset_id) if chart.dataset_id else None
    kinds: dict[str, str] = {}
    if dataset is not None:
        kinds = {c.column_name: cols.kind_of(c.data_type) for c in source.dataset_columns(db, dataset.id)}
    out: list[dict[str, str]] = []
    if built.raw:
        for name in built.output_columns:
            out.append({"name": name, "kind": kinds.get(name, "text")})
        return out
    for name in built.dimensions:
        out.append({"name": name, "kind": kinds.get(name, "text")})
    for measure in built.measures:
        out.append({"name": measure.alias, "kind": "number"})
    return out


def available_columns(db: Session, user_id: int, ref: SourceRef) -> list[str]:
    """The column names a condition may use on this source."""
    if ref.kind == "chart":
        chart = db.get(Chart, ref.id)
        return [c["name"] for c in chart_columns(db, user_id, chart)] if chart is not None else []
    dataset = db.get(Dataset, ref.id)
    return [c["name"] for c in dataset_columns(db, user_id, dataset)] if dataset is not None else []


# --- Reading rows ---------------------------------------------------------------------------------------------------


def _kinds_from_rows(columns: list[str], rows: list[dict[str, Any]]) -> dict[str, str]:
    kinds: dict[str, str] = {}
    for name in columns:
        kind = "text"
        for row in rows:
            value = row.get(name)
            if value is None:
                continue
            if isinstance(value, bool):
                kind = "boolean"
            elif isinstance(value, int | float):
                kind = "number"
            break
        kinds[name] = kind
    return kinds


def read_chart(db: Session, user_id: int, chart: Chart) -> Rows:
    """The chart's rows as this person sees them, fresh (no answer cache)."""
    try:
        reply = chart_service.data(db, user_id, chart, {"force_refresh": True})
    except ApiError as error:
        raise ReadFailed(_reason(error.message), error.code) from error
    names = [str(n) for n in reply.get("columns") or []]
    rows = [dict(r) for r in reply.get("rows") or []]
    known = {c["name"]: c["kind"] for c in chart_columns(db, user_id, chart)}
    kinds = _kinds_from_rows(names, rows)
    for name in names:
        if known.get(name) in ("date", "boolean"):
            kinds[name] = known[name]
    summary = reply.get("summary") or {}
    return Rows(columns=names, kinds=kinds, rows=rows, truncated=bool(summary.get("truncated")))


def read_dataset(db: Session, user_id: int, dataset: Dataset, *, max_rows: int) -> Rows:
    """The dataset's first `max_rows` rows with this person's row and column rules."""
    try:
        reader = source.reader(db, dataset)
    except ApiError as error:
        raise ReadFailed(_reason(error.message), error.code) from error
    sql = source.apply_security(db, user_id, dataset, reader.sql_for("*", max_rows + 1))
    timeout = min(READ_TIMEOUT_S, dataset_service.query_timeout(dataset))
    try:
        fetched = reader.run(sql, max_rows=max_rows + 1, timeout_s=timeout)
    except runner.Stopped as stop:
        raise ReadFailed(runner.timeout_message(timeout).rstrip("."), "query_timeout") from stop
    except runner.QueryFailed as failure:
        raise ReadFailed(failure.message.rstrip("."), "query_failed") from failure
    names = cols.unique_names(list(fetched.names))
    hidden = enforce.hidden_names(db, user_id, dataset)
    keep = [i for i, name in enumerate(names) if name not in hidden]
    columns = [names[i] for i in keep]
    rows = [{names[i]: json_value(row[i]) for i in keep} for row in fetched.rows[:max_rows]]
    declared = {c.column_name: cols.kind_of(c.data_type) for c in reader.columns}
    kinds = _kinds_from_rows(columns, rows)
    for name in columns:
        if name in declared:
            kinds[name] = declared[name]
    return Rows(columns=columns, kinds=kinds, rows=rows, truncated=len(fetched.rows) > max_rows)


def read(db: Session, user_id: int, ref: SourceRef, *, max_rows: int) -> Rows:
    """Rows of a chart or dataset source; ReadFailed with the reason when it can't be read."""
    if not ref.exists:
        raise ReadFailed(f"{KIND_LABEL[ref.kind]} was deleted".capitalize(), "missing")
    if ref.kind == "chart":
        chart = db.get(Chart, ref.id)
        if chart is None:
            raise ReadFailed("The chart was deleted", "missing")
        return read_chart(db, user_id, chart)
    dataset = db.get(Dataset, ref.id)
    if dataset is None:
        raise ReadFailed("The dataset was deleted", "missing")
    return read_dataset(db, user_id, dataset, max_rows=max_rows)


def _reason(message: str) -> str:
    return (message or "it couldn't be read").strip().rstrip(".")
