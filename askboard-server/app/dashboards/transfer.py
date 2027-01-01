"""Copying a dashboard, and moving one between workspaces as a file (plan 05 sections 3.5 and 6.12).

The export file holds the document, its charts and the datasets they read (by name and columns). Importing
maps each dataset in the file to a dataset here (the same name is matched for you), checks every chart
against its new dataset before anything is created, then creates the charts and a draft dashboard.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.charts import service as chart_service
from app.core import clock
from app.core.envelope import ApiError
from app.dashboards import service
from app.models import Dashboard, Dataset, DatasetColumn
from app.plans import service as plans

FORMAT = "algoinsight-dashboard"
FORMAT_VERSION = 1
MAX_FILE_BYTES = 2_000_000
NOT_AN_EXPORT = "This file isn't a board export."
CHOOSE_DATASETS = "Choose a dataset for every one in the file."


# --- Duplicate ------------------------------------------------------------------------------------------------------


def duplicate(db: Session, row: Dashboard, user_id: int, name: str | None, copy_charts: bool) -> Dashboard:
    """A new draft with the same tiles, tabs and filters; with `copy_charts`, its own copies of the charts. The plan's
    room for the dashboard and every chart copy is checked first, so a refusal leaves no stray copies (phase 12)."""
    document = service.document_of(db, row)
    plans.check_limit(db, row.organization_id, "dashboards")
    if copy_charts:
        charts = service.charts_of(db, document)
        plans.check_limit(db, row.organization_id, "charts", len(charts))
        copies = {cid: chart_service.duplicate(db, chart, user_id, chart.name).id for cid, chart in charts.items()}
        for item in document["layout_items"]:
            if item.get("chart_id") in copies:
                item["chart_id"] = copies[item["chart_id"]]
    settings = {k: v for k, v in (row.settings or {}).items() if k != "lifecycle"}
    copy = service.create(
        db,
        row.organization_id,
        user_id,
        {"name": name or f"{row.name} (copy)", "description": row.description, "settings": settings},
    )
    document.update(name=copy.name, settings=settings)
    clean, _ = service.clean_document(db, document)
    service.replace_document(db, copy, clean, f'Copied from "{row.name}"')
    copy.updated_by = user_id
    db.commit()
    return copy


# --- Export ---------------------------------------------------------------------------------------------------------


def export(db: Session, row: Dashboard, *, can_edit: bool) -> dict[str, Any]:
    document, _, _ = service.shown_document(db, row, can_edit=can_edit)
    charts = service.charts_of(db, document)
    dataset_ids: list[int] = []

    def dataset_index(dataset_id: int) -> int:
        if dataset_id not in dataset_ids:
            dataset_ids.append(dataset_id)
        return dataset_ids.index(dataset_id)

    chart_list: list[dict[str, Any]] = []
    chart_index: dict[int, int] = {}
    for chart in sorted(charts.values(), key=lambda c: c.id):
        chart_index[chart.id] = len(chart_list)
        chart_list.append(
            {
                "name": chart.name,
                "description": chart.description,
                "chart_type": chart.chart_type,
                "config": chart.config or {},
                "dataset_index": dataset_index(chart.dataset_id),
            }
        )
    items = []
    for item in document.get("layout_items") or []:
        out = {k: v for k, v in item.items() if k != "chart_id"}
        if item.get("chart_id") in chart_index:
            out["chart_index"] = chart_index[item["chart_id"]]
        config = dict(item.get("config") or {})
        if item.get("kind") == "kpi" and isinstance(config.get("dataset_id"), int):
            config["dataset_index"] = dataset_index(config.pop("dataset_id"))
        out["config"] = config
        items.append(out)
    filters = []
    for f in document.get("filters") or []:
        out = {k: v for k, v in f.items() if k != "dataset_id"}
        out["dataset_index"] = dataset_index(int(f["dataset_id"]))
        filters.append(out)
    found = {d.id: d for d in db.scalars(select(Dataset).where(Dataset.id.in_(dataset_ids)))} if dataset_ids else {}
    columns: dict[int, list[str]] = {i: [] for i in dataset_ids}
    if dataset_ids:
        for dataset_id, name in db.execute(
            select(DatasetColumn.dataset_id, DatasetColumn.column_name)
            .where(DatasetColumn.dataset_id.in_(dataset_ids))
            .order_by(DatasetColumn.position)
        ):
            columns[dataset_id].append(name)
    settings = {k: v for k, v in (document.get("settings") or {}).items() if k != "lifecycle"}
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "exported_at": clock.now().isoformat(),
        "dashboard": {
            "name": document.get("name"),
            "description": document.get("description"),
            "settings": settings,
            "tabs": document.get("tabs") or [],
            "layout_items": items,
            "filters": filters,
        },
        "charts": chart_list,
        "datasets": [{"name": found[i].name if i in found else "", "columns": columns.get(i, [])} for i in dataset_ids],
    }


# --- Import ---------------------------------------------------------------------------------------------------------


def read_file(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_FILE_BYTES:
        raise ApiError(422, "import_invalid", "This file is too large for a board export.")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ApiError(422, "import_invalid", NOT_AN_EXPORT) from None
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("dashboard"), dict):
        raise ApiError(422, "import_invalid", NOT_AN_EXPORT)
    if int(data.get("format_version") or 0) > FORMAT_VERSION:
        raise ApiError(422, "import_invalid", "This export comes from a newer version of Askboard.")
    return data


def import_file(
    db: Session, org_id: int, user_id: int, raw: bytes, name: str | None, dataset_map: dict[str, Any]
) -> Dashboard:
    data = read_file(raw)
    sources = data.get("datasets") or []
    local = {d.name.lower(): d.id for d in db.scalars(select(Dataset))}
    mapping: dict[int, int] = {}
    for index, entry in enumerate(sources):
        chosen = dataset_map.get(str(index))
        if chosen is None:
            chosen = local.get(str(entry.get("name") or "").lower())
        if not isinstance(chosen, int) or db.get(Dataset, chosen) is None:
            raise ApiError(422, "import_dataset_missing", CHOOSE_DATASETS, {"dataset_index": index})
        mapping[index] = chosen

    charts = data.get("charts") or []
    missing: dict[str, list[str]] = {}
    for index, chart in enumerate(charts):
        dataset_id = mapping.get(int(chart.get("dataset_index", -1)))
        if dataset_id is None:
            raise ApiError(422, "import_dataset_missing", CHOOSE_DATASETS, {"chart_index": index})
        check = chart_service.validate(
            db, {"chart_type": chart.get("chart_type"), "dataset_id": dataset_id, "config": chart.get("config") or {}}
        )
        if not check["valid"]:
            missing[str(chart.get("name") or f"Chart {index + 1}")] = [i["message"] for i in check["issues"]]
    if missing:
        raise ApiError(
            422,
            "dataset_mismatch",
            "Some charts don't fit the datasets you chose. Pick datasets with the same columns.",
            {"charts": missing},
        )

    # Room for the dashboard and all its charts, before any is made (phase 12).
    plans.check_limit(db, org_id, "dashboards")
    plans.check_limit(db, org_id, "charts", len(charts))
    created: dict[int, int] = {}
    for index, chart in enumerate(charts):
        row = chart_service.create(
            db,
            org_id,
            user_id,
            {
                "name": chart.get("name") or f"Chart {index + 1}",
                "description": chart.get("description"),
                "chart_type": chart.get("chart_type"),
                "dataset_id": mapping[int(chart["dataset_index"])],
                "config": chart.get("config") or {},
            },
        )
        created[index] = row.id

    source = data["dashboard"]
    items = []
    for item in source.get("layout_items") or []:
        out = {k: v for k, v in item.items() if k != "chart_index"}
        if item.get("kind") == "chart":
            out["chart_id"] = created.get(int(item.get("chart_index", -1)))
        config = dict(item.get("config") or {})
        if "dataset_index" in config:
            config["dataset_id"] = mapping.get(int(config.pop("dataset_index")))
        out["config"] = config
        items.append(out)
    filters = []
    for f in source.get("filters") or []:
        out = {k: v for k, v in f.items() if k != "dataset_index"}
        out["dataset_id"] = mapping.get(int(f.get("dataset_index", -1)))
        filters.append(out)
    title = (name or "").strip() or str(source.get("name") or "Imported board")
    dashboard = service.create(
        db,
        org_id,
        user_id,
        {
            "name": title[:120],
            "description": source.get("description"),
            "settings": source.get("settings") or {},
        },
    )
    document, _ = service.clean_document(
        db,
        {
            "name": dashboard.name,
            "description": dashboard.description,
            "settings": source.get("settings") or {},
            "tabs": source.get("tabs") or [],
            "layout_items": items,
            "filters": filters,
        },
    )
    service.replace_document(db, dashboard, document, "Imported board")
    dashboard.updated_by = user_id
    db.commit()
    return dashboard
