"""Column sync, breaking changes and what depends on a dataset (plan 03 sections 4.9, 4.13 and 6.17).

Later phases register finders here: charts (phase 04), dashboards (05), alerts and workflows (10), security
rules (07), verified queries and relationships (08). A finder is `(db, dataset_id) -> [item]`; each item
has `id` and `name`, and charts, dashboards and rules also say which columns they use (`columns`), and
dashboards which charts they show (`charts`). Until a phase adds its finder, its group is empty.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datasets import columns as cols
from app.datasets import formula
from app.models import Dataset, DatasetColumn, DatasetMetric

Finder = Callable[[Session, int], list[dict[str, Any]]]

GROUPS = ("charts", "dashboards", "alerts", "workflows", "security_policies", "verified_queries", "relationships")
FINDERS: dict[str, list[Finder]] = {group: [] for group in GROUPS}


def register_finder(group: str, finder: Finder) -> None:
    FINDERS[group].append(finder)


def find(db: Session, group: str, dataset_id: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for finder in FINDERS[group]:
        found.extend(finder(db, dataset_id))
    return found


# --- Dependencies (6.17) -----------------------------------------------------------------------------------------


def dependencies(db: Session, dataset_id: int) -> dict[str, Any]:
    """What uses this dataset, and how it may be deleted (4.13)."""
    groups = {group: find(db, group, dataset_id) for group in GROUPS}
    out: dict[str, Any] = {}
    for group, items in groups.items():
        shown = []
        for item in items:
            entry = {"id": item["id"], "name": item["name"]}
            if group == "dashboards":
                entry["charts"] = item.get("charts", [])
            shown.append(entry)
        out[group] = {"count": len(shown), "items": shown}
    cascades = groups["charts"] or groups["dashboards"] or groups["alerts"]
    survives = groups["verified_queries"] or groups["relationships"]
    blocks = groups["workflows"] or groups["security_policies"]
    nothing = not (cascades or survives or blocks)
    out["can_delete"] = nothing
    out["can_delete_with_force"] = bool(survives) and not cascades and not blocks
    out["can_delete_with_cascade"] = bool(cascades) and not blocks
    return out


# --- Reports (4.9) ---------------------------------------------------------------------------------------------


def stored_source_columns(db: Session, dataset_id: int) -> list[DatasetColumn]:
    return list(
        db.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.dataset_id == dataset_id, DatasetColumn.is_calculated.is_(False))
            .order_by(DatasetColumn.position, DatasetColumn.id)
        )
    )


def formula_users(db: Session, dataset_id: int, names: set[str]) -> list[dict[str, Any]]:
    """Calculated columns and metrics whose formula names one of `names`."""
    if not names:
        return []
    found: list[dict[str, Any]] = []
    calculated = db.scalars(
        select(DatasetColumn).where(DatasetColumn.dataset_id == dataset_id, DatasetColumn.is_calculated.is_(True))
    )
    for column in calculated:
        used = sorted(formula.names_used(column.expression) & names)
        if used:
            found.append({"id": column.id, "name": column.label or column.column_name, "kind": "column",
                          "columns": used})  # fmt: skip
    for metric in db.scalars(select(DatasetMetric).where(DatasetMetric.dataset_id == dataset_id)):
        used = sorted(formula.names_used(metric.expression) & names)
        if used:
            found.append({"id": metric.id, "name": metric.label or metric.metric_name, "kind": "metric",
                          "columns": used})  # fmt: skip
    return found


def _using(items: list[dict[str, Any]], names: set[str]) -> list[dict[str, Any]]:
    out = []
    for item in items:
        used = sorted(set(item.get("columns") or []) & names)
        if used:
            out.append({"id": item["id"], "name": item["name"], "columns": used})
    return out


def impact(db: Session, dataset_id: int, names: set[str]) -> dict[str, Any]:
    """Who uses these columns: the report's four lists and `breaking` (4.9 steps 3 and 4)."""
    charts = _using(find(db, "charts", dataset_id), names)
    chart_ids = {c["id"] for c in charts}
    dashboards = [
        {"id": d["id"], "name": d["name"]}
        for d in find(db, "dashboards", dataset_id)
        if chart_ids & set(d.get("chart_ids") or []) or set(d.get("columns") or []) & names
    ]
    calculated = formula_users(db, dataset_id, names)
    policies = _using(find(db, "security_policies", dataset_id), names)
    return {
        "used_by_charts": charts,
        "calculated_columns": calculated,
        "security_policies": policies,
        "dashboards": dashboards,
        "breaking": bool(charts or calculated or policies or dashboards),
    }


def report(db: Session, dataset: Dataset, changes: cols.Changes, *, dry_run: bool) -> dict[str, Any]:
    """The sync reply (6.11) for these changes."""
    affected = {r["column_name"] for r in changes.removed} | {t["column_name"] for t in changes.type_changed}
    return {
        "dry_run": dry_run,
        "added": [{"column_name": c.name, "data_type": c.data_type} for c in changes.added],
        "removed": changes.removed,
        "type_changed": changes.type_changed,
        **impact(db, dataset.id, affected),
    }


def breaking_message(report_: dict[str, Any]) -> str:
    """ "This change would break 1 chart." and its variants (6.5)."""
    charts = len(report_["used_by_charts"])
    if charts:
        return f"This change would break {charts} chart{'s' if charts != 1 else ''}."
    formulas = len(report_["calculated_columns"])
    if formulas:
        return f"This change would break {formulas} formula{'s' if formulas != 1 else ''} on this dataset."
    return "This change would break things that use this dataset."


# --- Applying (4.9 step 6) ----------------------------------------------------------------------------------------


def apply(
    db: Session, dataset: Dataset, changes: cols.Changes, fresh: Sequence[cols.SourceColumn], sample: cols.Sample | None
) -> None:
    """Insert added columns, delete removed ones, update types, keep documentation; bumps `version`."""
    stored = {c.column_name: c for c in stored_source_columns(db, dataset.id)}
    removed = {r["column_name"] for r in changes.removed}
    for name in removed:
        row = stored.pop(name, None)
        if row is not None:
            db.delete(row)
    db.flush()  # free the names before inserting, in case of a case-only rename

    for column in changes.retyped:
        row = stored.get(column.name)
        if row is None:
            continue
        old_kind = cols.kind_of(row.data_type)
        row.data_type = column.data_type
        row.source_data_type = column.source_data_type
        if old_kind != cols.kind_of(column.data_type):
            flags = cols.semantics(column, _values(sample, column.name))
            row.is_dimension, row.is_temporal = flags["is_dimension"], flags["is_temporal"]

    positions = {c.name: i for i, c in enumerate(fresh)}
    for column in changes.added:
        flags = cols.semantics(column, _values(sample, column.name))
        row = DatasetColumn(
            organization_id=dataset.organization_id,
            dataset_id=dataset.id,
            column_name=column.name,
            data_type=column.data_type,
            source_data_type=column.source_data_type,
            is_nullable=column.is_nullable,
            position=positions.get(column.name, 0),
            **flags,
        )
        db.add(row)
        stored[column.name] = row
    for name, row in stored.items():
        row.position = positions.get(name, row.position)
    db.flush()
    ensure_default_datetime(db, dataset.id)
    dataset.version += 1


def _values(sample: cols.Sample | None, name: str) -> list[Any]:
    if sample is None:
        return []
    for index, column in enumerate(sample.columns):
        if column.name == name:
            return sample.values(index)
    return []


def ensure_default_datetime(db: Session, dataset_id: int) -> None:
    """The first temporal column is the default date when no column is (4.4)."""
    rows = list(
        db.scalars(select(DatasetColumn).where(DatasetColumn.dataset_id == dataset_id).order_by(DatasetColumn.position))
    )
    if any(r.default_datetime for r in rows if r.is_temporal):
        return
    for row in rows:
        if row.default_datetime and not row.is_temporal:
            row.default_datetime = None
    first = next((r for r in rows if r.is_temporal and not r.is_calculated), None)
    if first is not None:
        first.default_datetime = True
