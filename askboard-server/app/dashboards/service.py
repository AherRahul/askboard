"""Dashboards: the list, create, the document (load and save), what a reader sees, publishing, versions,
saved views, favourites and lineage (plan 05 sections 3 to 6).

The document is saved whole with `PUT /dashboards/{id}/document` and a `base_version`; a stale base gives
409 `version_conflict` and nothing is merged. Every save writes a `dashboard_versions` row. Publishing marks
one version as the one readers see: editors always see the latest; readers see the published version, and
never a dashboard that was not published.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from datetime import UTC, timedelta
from typing import Any

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.orm import Session

from app.charts import service as chart_service
from app.core import clock
from app.core.envelope import ApiError, validation_error
from app.core.slug import slugify
from app.dashboards import filters as dash_filters
from app.dashboards import layout
from app.dashboards import parameters as what_if
from app.data import currencies
from app.datasets import service as datasets
from app.datasets import sync
from app.models import (
    Chart,
    Connection,
    Dashboard,
    DashboardFavorite,
    DashboardFilter,
    DashboardItem,
    DashboardTab,
    DashboardVersion,
    Dataset,
    DatasetColumn,
    SavedView,
    User,
)
from app.plans import service as plans
from app.services.workspace import forget_stats, register_count

READ = "dashboards.read"
MANAGE = "dashboards.manage"
EXPORT_PDF = "dashboards.export.pdf"

UNTITLED = "Untitled board"
NOT_FOUND = "This board doesn't exist, or you can't open it."
NAME_REQUIRED = "Give the board a name."
CONFLICT = "This board changed while you were editing."
VERSION_NOT_FOUND = "That version isn't kept any more."
VIEW_NOT_FOUND = "That saved view doesn't exist."
NAME_TAKEN = "A view with this name already exists."
PUBLISHED_SUMMARY = "Published board"
UNPUBLISHED_SUMMARY = "Unpublished board"
KEEP_VERSIONS = 100
PURGE_AFTER = timedelta(days=30)

THEMES = (
    "o2f-operations", "ledger-blue", "nordic-frost", "sage-garden", "sunlit-sand",
    "lavender-studio", "copper-briefing", "rose-editorial", "mono-report", "skyline",
)  # fmt: skip
KEY_PATTERN = re.compile(r"^[a-z0-9_-]{1,64}$")

SORTS: dict[str, list[Any]] = {
    "-updated_at": [Dashboard.updated_at.desc(), Dashboard.id.desc()],
    "updated_at": [Dashboard.updated_at, Dashboard.id],
    "-created_at": [Dashboard.created_at.desc(), Dashboard.id.desc()],
    "name": [func.lower(Dashboard.name), Dashboard.id],
    "-name": [func.lower(Dashboard.name).desc(), Dashboard.id.desc()],
}

Can = Callable[[str], bool]


# --- Permissions --------------------------------------------------------------------------------------------------


def can_for(can: Can) -> dict[str, bool]:
    """The reply's `can` object (4.16). Editing rights stand for every change; reading for refresh."""
    edit = can(MANAGE)
    return {
        "edit": edit,
        "delete": edit,
        "refresh": can(READ),
        "export": can(EXPORT_PDF),
        "share": edit,
        "usage": edit,
    }


# --- Rows ---------------------------------------------------------------------------------------------------------


def _live(stmt: Any) -> Any:
    return stmt.where(Dashboard.deleted_at.is_(None))


def get_row(db: Session, dashboard_id: int, *, can_edit: bool = True) -> Dashboard:
    row = db.get(Dashboard, dashboard_id)
    if row is None or row.deleted_at is not None or (not can_edit and row.publish_state == "draft-only"):
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


def get_by_slug(db: Session, slug: str, *, can_edit: bool = True) -> Dashboard:
    """404 (never 403) for unknown slugs and drafts the reader may not open, so slugs don't leak."""
    row = db.scalar(_live(select(Dashboard).where(Dashboard.slug == slug)))
    if row is None or (not can_edit and row.publish_state == "draft-only"):
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


def people(db: Session, ids: Iterable[int | None]) -> dict[int, dict[str, Any]]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    out: dict[int, dict[str, Any]] = {}
    for user_id, first, last, email in db.execute(
        select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(wanted))
    ):
        name = f"{first} {last}".strip() or email
        initials = "".join(part[0] for part in name.split()[:2]).upper() or "?"
        out[user_id] = {"id": user_id, "name": name, "initials": initials}
    return out


def dashboard_out(row: Dashboard, persons: dict[int, dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "slug": row.slug,
        "description": row.description,
        "is_archived": row.is_archived,
        "is_published": row.is_published,
        "publish_state": row.publish_state,
        "published_version": row.published_version,
        "version": row.version,
        "refresh_schedule": row.refresh_schedule or {},
        "next_refresh_at": row.next_refresh_at,
        "last_refreshed_at": row.last_refreshed_at,
        "last_refresh_status": row.last_refresh_status,
        "settings": row.settings or {},
        "created_at": row.created_at,
        "created_by": row.created_by,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
        "created_by_user": persons.get(row.created_by) if row.created_by else None,
    }


def _favorites(db: Session, user_id: int, ids: list[int]) -> set[int]:
    if not ids:
        return set()
    return set(
        db.scalars(
            select(DashboardFavorite.dashboard_id).where(
                DashboardFavorite.user_id == user_id, DashboardFavorite.dashboard_id.in_(ids)
            )
        )
    )


def is_favorite(db: Session, row: Dashboard, user_id: int) -> bool:
    return row.id in _favorites(db, user_id, [row.id])


# --- The list (6.1) -------------------------------------------------------------------------------------------------


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def list_rows(
    db: Session,
    user_id: int,
    *,
    can_edit: bool,
    q: str,
    sort: str,
    favorites: bool,
    archived: bool,
    page: int,
    page_size: int,
    limit: ColumnElement[bool] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """`limit` is the role-scope clause (app/governance/reach.py) when the person's reach is limited."""
    stmt = _live(select(Dashboard)).where(Dashboard.is_archived.is_(archived))
    if limit is not None:
        stmt = stmt.where(limit)
    if not can_edit:
        stmt = stmt.where(Dashboard.publish_state != "draft-only")
    if favorites:
        stmt = stmt.where(
            Dashboard.id.in_(select(DashboardFavorite.dashboard_id).where(DashboardFavorite.user_id == user_id))
        )
    text = q.strip()
    if text:
        pattern = _like(text)
        stmt = stmt.where(or_(Dashboard.name.ilike(pattern), Dashboard.description.ilike(pattern)))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(db.scalars(stmt.order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)))
    ids = [r.id for r in rows]
    charts: dict[int, int] = {}
    filters: dict[int, int] = {}
    if ids:
        charts = dict(
            db.execute(
                select(DashboardItem.dashboard_id, func.count())
                .where(DashboardItem.dashboard_id.in_(ids), DashboardItem.kind == "chart")
                .group_by(DashboardItem.dashboard_id)
            ).all()
        )
        filters = dict(
            db.execute(
                select(DashboardFilter.dashboard_id, func.count())
                .where(DashboardFilter.dashboard_id.in_(ids))
                .group_by(DashboardFilter.dashboard_id)
            ).all()
        )
    starred = _favorites(db, user_id, ids)
    persons = people(db, (r.created_by for r in rows))
    out = []
    for row in rows:
        item = dashboard_out(row, persons)
        item.update(
            chart_count=int(charts.get(row.id, 0)),
            filter_count=int(filters.get(row.id, 0)),
            is_favorite=row.id in starred,
        )
        out.append(item)
    return out, total


# --- Create (6.2) ---------------------------------------------------------------------------------------------------


def untitled_name(db: Session) -> str:
    """The first free "Untitled Dashboard", "Untitled Dashboard 2", ... among live dashboards."""
    names = {n.lower() for n in db.scalars(_live(select(Dashboard.name).where(Dashboard.name.ilike(f"{UNTITLED}%"))))}
    if UNTITLED.lower() not in names:
        return UNTITLED
    n = 2
    while f"{UNTITLED} {n}".lower() in names:
        n += 1
    return f"{UNTITLED} {n}"


# Addresses under /app/dashboards/ that are pages, not dashboards (the TV screens page, plan 06 3.16, and the
# workspace's dashboard usage, plan 13 3.16).
RESERVED_SLUGS = frozenset({"tv", "usage"})


def unique_slug(db: Session, name: str) -> str:
    """The name as a slug, unique among live dashboards with "-2", "-3"; fixed for the dashboard's life."""
    base = slugify(name) or "dashboard"
    taken = set(db.scalars(_live(select(Dashboard.slug).where(Dashboard.slug.like(f"{base}%"))))) | RESERVED_SLUGS
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


def clean_name(raw: str | None) -> str:
    name = (raw or "").strip()
    if not name:
        raise validation_error({"name": NAME_REQUIRED})
    if len(name) > layout.NAME_MAX:
        raise validation_error({"name": f"Keep the name under {layout.NAME_MAX} characters."})
    return name


def clean_description(raw: str | None) -> str | None:
    text = (raw or "").strip()
    if len(text) > layout.DESCRIPTION_MAX:
        raise validation_error({"description": f"Keep the description under {layout.DESCRIPTION_MAX} characters."})
    return text or None


def clean_settings(raw: Any) -> dict[str, Any]:
    settings = dict(raw) if isinstance(raw, dict) else {}
    theme = settings.get("theme")
    if theme is not None and theme not in THEMES:
        raise validation_error({"settings.theme": "Pick one of the board themes."})
    if "story" in settings:
        settings["story"] = _clean_story(settings.get("story"))
    if "parameters" in settings:
        settings["parameters"] = what_if.clean_definitions(settings.get("parameters"))
    if "currency" in settings:
        # The board's default currency for amounts (empty: each chart's own, then the workspace currency).
        code = str(settings.get("currency") or "").strip().upper()
        if not code:
            settings.pop("currency")
        elif not currencies.known(code):
            raise validation_error({"settings.currency": "Choose a currency from the list."})
        else:
            settings["currency"] = code
    return settings


SLIDE_TITLE_MAX = 80
NARRATIVE_MAX = 2000


def _clean_story(raw: Any) -> dict[str, Any]:
    """Story Deck slides (plan 05 4.14): `{id, title, tab, filters, cross_filters, parameters, narrative}` each,
    at most 50; a slide keeps the tab, filter values, cross-filters and what-if values it captured."""
    story = dict(raw) if isinstance(raw, dict) else {}
    slides = story.get("slides") or []
    if not isinstance(slides, list):
        raise validation_error({"settings.story": "Slides are a list."})
    if len(slides) > layout.LIMITS["slides"]:
        raise validation_error({"settings.story": f"A story can have up to {layout.LIMITS['slides']} slides."})
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, slide in enumerate(slides):
        where = f"settings.story.slides.{i}"
        if not isinstance(slide, dict):
            raise validation_error({where: "Each slide is an object."})
        slide_id = str(slide.get("id") or "").strip()
        if not slide_id or len(slide_id) > 16 or slide_id in seen:
            raise validation_error({f"{where}.id": "Each slide needs its own id (up to 16 characters)."})
        seen.add(slide_id)
        title = str(slide.get("title") or "").strip()
        if len(title) > SLIDE_TITLE_MAX:
            raise validation_error({f"{where}.title": f"Keep the title under {SLIDE_TITLE_MAX} characters."})
        raw_narrative = slide.get("narrative")
        narrative = raw_narrative if isinstance(raw_narrative, str) else ""
        if len(narrative) > NARRATIVE_MAX:
            raise validation_error({f"{where}.narrative": f"Keep the narrative under {NARRATIVE_MAX:,} characters."})
        tab = slide.get("tab")
        out.append(
            {
                "id": slide_id,
                "title": title,
                "tab": tab if isinstance(tab, str) else None,
                "filters": slide.get("filters") if isinstance(slide.get("filters"), dict) else {},
                "cross_filters": slide.get("cross_filters") if isinstance(slide.get("cross_filters"), list) else [],
                "parameters": slide.get("parameters") if isinstance(slide.get("parameters"), dict) else {},
                "narrative": narrative,
            }
        )
    story["slides"] = out
    return story


def _workspace_zone(db: Session) -> str:
    return chart_service.time_prefs(db)[0]


def create(db: Session, org_id: int, user_id: int, body: dict[str, Any]) -> Dashboard:
    name = clean_name(body.get("name")) if body.get("name") else untitled_name(db)
    plans.check_limit(db, org_id, "dashboards")  # phase 12, held until the commit below
    row = Dashboard(
        organization_id=org_id,
        name=name,
        slug=unique_slug(db, name),
        description=clean_description(body.get("description")),
        settings=clean_settings(body.get("settings")),
        refresh_schedule={"enabled": False, "cron": None, "timezone": _workspace_zone(db)},
        version=1,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(row)
    db.flush()
    db.add(_version_row(row, document_of(db, row), "Created board", user_id, published=False))
    db.commit()
    forget_stats(org_id)
    return row


# --- The document ---------------------------------------------------------------------------------------------------


def item_dict(item: DashboardItem) -> dict[str, Any]:
    return {
        "item_key": item.item_key,
        "tab": item.tab,
        "kind": item.kind,
        "chart_id": item.chart_id,
        "title_override": item.title_override,
        "x": item.x,
        "y": item.y,
        "w": item.w,
        "h": item.h,
        "config": item.config or {},
    }


def filter_dict(f: DashboardFilter) -> dict[str, Any]:
    return {
        "key": f.key,
        "name": f.name,
        "kind": f.kind,
        "ui_type": f.ui_type,
        "dataset_id": f.dataset_id,
        "column": f.column,
        "default": f.default,
        "required": f.required,
        "hidden": f.hidden,
        "locked": f.locked,
        "editable": f.editable,
        "options": f.options or [],
        "searchable": f.searchable,
        "dependency": f.dependency,
        "targets": list(f.targets or []),
        "applies_to": f.applies_to,
    }


def document_of(db: Session, row: Dashboard) -> dict[str, Any]:
    """The latest document, from the normalized tables."""
    tabs = db.scalars(select(DashboardTab).where(DashboardTab.dashboard_id == row.id).order_by(DashboardTab.sort_order))
    items = db.scalars(
        select(DashboardItem)
        .where(DashboardItem.dashboard_id == row.id)
        .order_by(DashboardItem.sort_order, DashboardItem.id)
    )
    found = db.scalars(
        select(DashboardFilter).where(DashboardFilter.dashboard_id == row.id).order_by(DashboardFilter.sort_order)
    )
    return {
        "name": row.name,
        "description": row.description,
        "settings": row.settings or {},
        "tabs": [{"key": t.key, "name": t.name} for t in tabs],
        "layout_items": [item_dict(i) for i in items],
        "filters": [filter_dict(f) for f in found],
    }


def version_document(db: Session, row: Dashboard, version: int) -> dict[str, Any]:
    document = db.scalar(
        select(DashboardVersion.document).where(
            DashboardVersion.dashboard_id == row.id, DashboardVersion.version == version
        )
    )
    if document is None:
        raise ApiError(404, "not_found", VERSION_NOT_FOUND)
    return dict(document)


def shown_document(
    db: Session, row: Dashboard, *, can_edit: bool, draft: bool | None = None, version: int | None = None
) -> tuple[dict[str, Any], str, int]:
    """(document, "latest" | "published" | "version", version number) as this person sees the dashboard."""
    if version is not None and can_edit:
        return version_document(db, row, version), "version", version
    published = row.published_version
    if published is None or (can_edit and draft is not False) or published == row.version:
        if published is None and not can_edit:
            raise ApiError(404, "not_found", NOT_FOUND)
        return document_of(db, row), ("published" if published == row.version else "latest"), row.version
    return version_document(db, row, published), "published", published


def public_document(db: Session, row: Dashboard) -> tuple[dict[str, Any], int]:
    """Public links show the published version; a dashboard never published shows its latest (4.9)."""
    if row.published_version is None or row.published_version == row.version:
        return document_of(db, row), row.version
    return version_document(db, row, row.published_version), row.published_version


def _grid_number(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def preview_document(raw: dict[str, Any]) -> dict[str, Any]:
    """An editor's unsaved document, for the data and filter-option calls: the editor draws a tile as soon as it
    is added, before any save. Only the fields that running tiles reads are kept, in their stored shapes. Charts
    and datasets are read through the workspace-scoped session, so an id from another workspace finds nothing."""
    items = []
    for item in raw.get("layout_items") or []:
        if not isinstance(item, dict) or not item.get("item_key"):
            continue
        chart_id = item.get("chart_id", item.get("ref_id"))
        config = item.get("config")
        items.append(
            {
                "item_key": str(item["item_key"]),
                "tab": item.get("tab") if isinstance(item.get("tab"), str) else None,
                "kind": str(item.get("kind") or "chart"),
                "chart_id": _grid_number(chart_id) or None,
                "title_override": item.get("title_override") if isinstance(item.get("title_override"), str) else None,
                **{side: _grid_number(item.get(side)) for side in ("x", "y", "w", "h")},
                "config": config if isinstance(config, dict) else {},
            }
        )
    found = []
    for f in raw.get("filters") or []:
        if not isinstance(f, dict) or not f.get("key") or not f.get("column") or not _grid_number(f.get("dataset_id")):
            continue
        kind = str(f.get("kind") or "multi_value")
        if kind not in dash_filters.KINDS:
            continue
        found.append(
            {
                "key": str(f["key"]),
                "name": str(f.get("name") or f["key"]),
                "kind": kind,
                "ui_type": dash_filters.KINDS[kind],
                "dataset_id": f["dataset_id"],
                "column": str(f["column"]),
                "default": f.get("default"),
                "required": bool(f.get("required")),
                "hidden": bool(f.get("hidden")),
                "locked": bool(f.get("locked")),
                "editable": f.get("editable") is not False,
                "options": _scalar_list(f.get("options")),
                "searchable": f.get("searchable") is not False,
                "dependency": f.get("dependency") if isinstance(f.get("dependency"), str) else None,
                "targets": [str(t) for t in f.get("targets") or [] if isinstance(t, str)],
                "applies_to": "dashboard",
            }
        )
    raw_settings = raw.get("settings") if isinstance(raw.get("settings"), dict) else {}
    return {
        "name": str(raw.get("name") or ""),
        "description": None,
        # Only the what-if parameters matter for running tiles; broken ones are left out, never refused here.
        "settings": {"parameters": what_if.definitions(raw_settings)},
        "tabs": [],
        "layout_items": items[: layout.LIMITS["tiles"]],
        "filters": found[: layout.LIMITS["filters"]],
    }


# --- Columns and charts used by a document --------------------------------------------------------------------------


class Columns:
    """Dataset column names, loaded once per request."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.cache: dict[int, set[str]] = {}

    def load(self, ids: Iterable[int]) -> None:
        wanted = {i for i in ids if i not in self.cache}
        if not wanted:
            return
        for dataset_id in wanted:
            self.cache[dataset_id] = set()
        for dataset_id, name in self.db.execute(
            select(DatasetColumn.dataset_id, DatasetColumn.column_name).where(DatasetColumn.dataset_id.in_(wanted))
        ):
            self.cache[dataset_id].add(name)

    def __call__(self, dataset_id: int) -> set[str]:
        if dataset_id not in self.cache:
            self.load([dataset_id])
        return self.cache[dataset_id]


def charts_of(db: Session, document: dict[str, Any]) -> dict[int, Chart]:
    ids = {int(i["chart_id"]) for i in document.get("layout_items") or [] if i.get("chart_id")}
    if not ids:
        return {}
    return {c.id: c for c in db.scalars(select(Chart).where(Chart.id.in_(ids)))}


def tile_specs(db: Session, document: dict[str, Any]) -> list[dict[str, Any]]:
    """Every tile with the data a reply needs: chart, dataset, type and config."""
    charts = charts_of(db, document)
    out = []
    for item in document.get("layout_items") or []:
        kind = item.get("kind") or "chart"
        config = item.get("config") or {}
        spec: dict[str, Any] = {
            "key": item["item_key"],
            "tab": item.get("tab"),
            "kind": kind,
            "item": item,
            "chart": None,
            "chart_id": item.get("chart_id"),
            "dataset_id": None,
            "chart_type": None,
            "config": {},
            "missing": False,
        }
        if kind == "chart":
            chart = charts.get(int(item["chart_id"])) if item.get("chart_id") else None
            spec["missing"] = chart is None
            if chart is not None:
                spec.update(chart=chart, dataset_id=chart.dataset_id, chart_type=chart.chart_type, config=chart.config)
        elif kind == "kpi":
            dataset_id = config.get("dataset_id")
            if isinstance(dataset_id, int):
                spec.update(dataset_id=dataset_id, chart_type="big_number", config=dict(config.get("chart") or {}))
        out.append(spec)
    return out


def tile_out(spec: dict[str, Any]) -> dict[str, Any]:
    item = spec["item"]
    chart: Chart | None = spec["chart"]
    meta = item.get("config") or {}
    if spec["kind"] == "chart":
        title = item.get("title_override") or (chart.name if chart else None)
        description = meta.get("description") or (chart.description if chart else None)
    else:
        title = meta.get("title") or meta.get("label")
        description = meta.get("description")
    return {
        "key": spec["key"],
        "tab": spec["tab"],
        "x": item["x"],
        "y": item["y"],
        "w": item["w"],
        "h": item["h"],
        "kind": spec["kind"],
        "chart_id": spec["chart_id"],
        "title": title,
        "description": description,
        "chart_type": spec["chart_type"],
        "dataset_id": spec["dataset_id"],
        "config": spec["config"] or {},
        "meta": meta,
        "forbidden": False,  # per-chart access arrives with phase 07's roles
        "missing": spec["missing"],
    }


def filters_out(document: dict[str, Any], specs: list[dict[str, Any]], columns: Columns) -> list[dict[str, Any]]:
    data_tiles = [s for s in specs if s["dataset_id"] is not None]
    columns.load({int(s["dataset_id"]) for s in data_tiles})
    out = []
    for f in document.get("filters") or []:
        entry = dict(f)
        entry["resolved_targets"] = dash_filters.resolved_targets(f, data_tiles, columns)
        out.append(entry)
    return out


# --- Validating a document before it is saved (4.2) -----------------------------------------------------------------


def _scalar_list(values: Any, limit: int = 500) -> list[Any]:
    if not isinstance(values, list):
        return []
    return [v for v in values[:limit] if isinstance(v, str | int | float | bool) and v != ""]


def _filter_key(column: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9_]+", "_", column.lower()).strip("_")[:56] or "filter"
    key = base
    n = 2
    while key in taken:
        key = f"{base}_{n}"
        n += 1
    return key


def _has_cycle(parents: dict[str, str | None]) -> bool:
    for start in parents:
        seen = {start}
        node = parents.get(start)
        while node is not None:
            if node in seen:
                return True
            seen.add(node)
            node = parents.get(node)
    return False


def clean_document(db: Session, body: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The document as it will be stored, and warnings (unknown filter targets dropped)."""
    warnings: list[str] = []
    name = clean_name(body.get("name"))
    description = clean_description(body.get("description"))
    settings = clean_settings(body.get("settings"))

    tabs: list[dict[str, Any]] = []
    tab_keys: set[str] = set()
    for tab in body.get("tabs") or []:
        key = str(tab.get("key") or "")
        tab_name = str(tab.get("name") or "").strip()
        if not KEY_PATTERN.match(key) or key in tab_keys:
            raise validation_error({"tabs": "Each tab needs its own key."})
        if not tab_name or len(tab_name) > layout.TAB_NAME_MAX:
            raise validation_error({"tabs": f"Tab names are 1 to {layout.TAB_NAME_MAX} characters."})
        tab_keys.add(key)
        tabs.append({"key": key, "name": tab_name})
    if len(tabs) > layout.LIMITS["tabs"]:
        raise validation_error({"tabs": f"A board can have up to {layout.LIMITS['tabs']} tabs."})

    raw_items = body.get("layout_items") or []
    if len(raw_items) > layout.LIMITS["tiles"]:
        raise ApiError(422, "too_many_tiles", f"A board can have up to {layout.LIMITS['tiles']} tiles.")
    given_keys = {str(i.get("item_key")) for i in raw_items if i.get("item_key")}
    items: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    chart_ids: set[int] = set()
    for raw in raw_items:
        kind = str(raw.get("kind") or "chart")
        if kind not in layout.KINDS:
            raise validation_error({"layout_items": f'"{kind}" isn\'t a tile kind.'})
        key = str(raw.get("item_key") or "") or layout.new_key(given_keys | seen_keys)
        if not KEY_PATTERN.match(key) or key in seen_keys:
            raise validation_error({"layout_items": "Each tile needs its own key."})
        seen_keys.add(key)
        tab = raw.get("tab") or None
        if tab is not None and tab not in tab_keys:
            tab = None  # a tile whose tab was removed lands on the first tab
        chart_id = raw.get("ref_id") or raw.get("chart_id")
        if kind == "chart":
            if not isinstance(chart_id, int):
                raise ApiError(422, "chart_not_found", "Choose a chart for every chart tile.", {"item_key": key})
            chart_ids.add(chart_id)
        else:
            chart_id = None
        config = raw.get("config") if isinstance(raw.get("config"), dict) else {}
        if kind == "text" and len(str(config.get("text") or "")) > layout.TEXT_MAX:
            raise validation_error({"layout_items": f"Text blocks hold up to {layout.TEXT_MAX:,} characters."})
        item = {
            "item_key": key,
            "tab": tab,
            "kind": kind,
            "chart_id": chart_id,
            "title_override": (str(raw.get("title_override")).strip() or None) if raw.get("title_override") else None,
            "x": int(raw.get("x", 0)),
            "y": int(raw.get("y", 0)),
            "w": int(raw.get("w", 1)),
            "h": int(raw.get("h", 1)),
            "config": config,
        }
        problem = layout.bounds_problem(item)
        if problem:
            raise ApiError(422, "layout_out_of_bounds", problem, {"item_key": key})
        items.append(item)
    pairs = layout.overlapping(items)
    if pairs:
        raise ApiError(422, "layout_overlap", "Two tiles overlap. Move one of them.", {"pairs": pairs})
    if chart_ids:
        found = set(db.scalars(select(Chart.id).where(Chart.id.in_(chart_ids))))
        missing = sorted(chart_ids - found)
        if missing:
            raise ApiError(422, "chart_not_found", "A chart on this board was deleted.", {"chart_ids": missing})

    raw_filters = body.get("filters") or []
    if len(raw_filters) > layout.LIMITS["filters"]:
        raise ApiError(422, "too_many_filters", f"A board can have up to {layout.LIMITS['filters']} filters.")
    columns = Columns(db)
    dataset_ids = {int(f["dataset_id"]) for f in raw_filters if isinstance(f.get("dataset_id"), int)}
    known = set(db.scalars(select(Dataset.id).where(Dataset.id.in_(dataset_ids)))) if dataset_ids else set()
    columns.load(known)
    filters: list[dict[str, Any]] = []
    taken: set[str] = {str(f["key"]) for f in raw_filters if f.get("key")}
    used: set[str] = set()
    for raw in raw_filters:
        kind = str(raw.get("kind") or "multi_value")
        if kind not in dash_filters.KINDS:
            raise validation_error({"filters": f'"{kind}" isn\'t a filter type.'})
        filter_name = str(raw.get("name") or "").strip()
        if not filter_name:
            raise validation_error({"filters": "Give the filter a name."})
        dataset_id = raw.get("dataset_id")
        column = str(raw.get("column") or "")
        if dataset_id not in known:
            raise ApiError(422, "filter_dataset_missing", f'The dataset of "{filter_name}" was deleted.')
        if column not in columns(int(dataset_id)):
            raise ApiError(
                422,
                "filter_column_missing",
                f'"{column}" isn\'t a column of the dataset "{filter_name}" uses.',
                {"filter": filter_name, "column": column},
            )
        key = str(raw.get("key") or "") or _filter_key(column, taken | used)
        if not KEY_PATTERN.match(key) or key in used:
            raise validation_error({"filters": "Each filter needs its own key."})
        used.add(key)
        default = dash_filters.clean_value(kind, raw.get("default"))
        preset_problem = dash_filters.check_preset(default)
        if preset_problem:
            raise validation_error({"filters": preset_problem})
        if raw.get("required") and default is None:
            raise ApiError(422, "filter_default_required", "A required filter needs a default value.", {"key": key})
        targets = sorted({str(t) for t in raw.get("targets") or []})
        unknown = [t for t in targets if t not in seen_keys]
        if unknown:
            warnings.append(f'"{filter_name}" no longer reaches {len(unknown)} removed tile(s).')
            targets = [t for t in targets if t in seen_keys]
        filters.append(
            {
                "key": key,
                "name": filter_name[:60],
                "kind": kind,
                "ui_type": dash_filters.KINDS[kind],
                "dataset_id": int(dataset_id),
                "column": column,
                "default": default,
                "required": bool(raw.get("required")),
                "hidden": bool(raw.get("hidden")),
                "locked": bool(raw.get("locked")),
                "editable": bool(raw.get("editable", True)) and not raw.get("locked"),
                "options": _scalar_list(raw.get("options")),
                "searchable": bool(raw.get("searchable", True)),
                "dependency": raw.get("dependency") or None,
                "targets": targets,
                "applies_to": "tab" if raw.get("applies_to") == "tab" else "dashboard",
            }
        )
    parents: dict[str, str | None] = {}
    for f in filters:
        parent = f["dependency"]
        if parent is not None and (parent == f["key"] or parent not in used):
            raise ApiError(422, "filter_dependency_invalid", f'"{f["name"]}" depends on a filter that isn\'t here.')
        parents[f["key"]] = parent
    if _has_cycle(parents):
        raise ApiError(422, "filter_dependency_cycle", "Two filters depend on each other. Remove one dependency.")

    document = {
        "name": name,
        "description": description,
        "settings": settings,
        "tabs": tabs,
        "layout_items": items,
        "filters": filters,
    }
    if len(json.dumps(document, default=str)) > layout.LIMITS["document_bytes"]:
        raise ApiError(422, "document_too_large", "This board is too large to save. Remove some tiles or text.")
    return document, warnings


# --- Saving (6.4) -------------------------------------------------------------------------------------------------


def _version_row(
    row: Dashboard, document: dict[str, Any], summary: str, user_id: int | None, *, published: bool
) -> DashboardVersion:
    return DashboardVersion(
        organization_id=row.organization_id,
        dashboard_id=row.id,
        version=row.version,
        document=document,
        change_summary=summary,
        was_published=published,
        created_by=user_id,
    )


def _write_normalized(db: Session, row: Dashboard, document: dict[str, Any]) -> None:
    for model in (DashboardTab, DashboardItem, DashboardFilter):
        db.execute(delete(model).where(model.dashboard_id == row.id))
    org = row.organization_id
    for index, tab in enumerate(document["tabs"]):
        db.add(DashboardTab(organization_id=org, dashboard_id=row.id, key=tab["key"], name=tab["name"],
                            sort_order=index))  # fmt: skip
    order = [None, *[t["key"] for t in document["tabs"]]]
    for index, item in enumerate(layout.reading_order(document["layout_items"], order)):
        db.add(DashboardItem(organization_id=org, dashboard_id=row.id, sort_order=index, **item))
    for index, f in enumerate(document["filters"]):
        db.add(DashboardFilter(organization_id=org, dashboard_id=row.id, sort_order=index, **f))


def _prune_versions(db: Session, row: Dashboard) -> None:
    """Keep the last 100 versions and every version that was ever published."""
    cutoff = row.version - KEEP_VERSIONS
    if cutoff > 0:
        db.execute(
            delete(DashboardVersion).where(
                DashboardVersion.dashboard_id == row.id,
                DashboardVersion.version <= cutoff,
                DashboardVersion.was_published.is_(False),
            )
        )


def _lifecycle(row: Dashboard, settings: dict[str, Any], summary: str, *, published: bool) -> dict[str, Any]:
    now = clock.now().astimezone(UTC).isoformat()
    lifecycle = dict(settings.get("lifecycle") or {}) if isinstance(settings.get("lifecycle"), dict) else {}
    lifecycle["lastSavedAt"] = now
    lifecycle["changeSummary"] = summary
    lifecycle["publishState"] = row.publish_state
    lifecycle["state"] = "published" if row.publish_state != "draft-only" else "draft"
    if published:
        lifecycle["lastPublishedAt"] = now
    return {**settings, "lifecycle": lifecycle}


def _conflict(db: Session, row: Dashboard) -> ApiError:
    who = people(db, [row.updated_by]).get(row.updated_by) if row.updated_by else None
    details = {
        "current_version": row.version,
        "updated_by": {"id": who["id"], "name": who["name"]} if who else None,
        "updated_at": row.updated_at.astimezone(UTC).isoformat(),
    }
    return ApiError(409, "version_conflict", CONFLICT, details)


def _lock(db: Session, dashboard_id: int) -> Dashboard:
    row = db.scalar(select(Dashboard).where(Dashboard.id == dashboard_id).with_for_update())
    if row is None or row.deleted_at is not None:
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


def _store(
    db: Session,
    row: Dashboard,
    document: dict[str, Any],
    user_id: int | None,
    summary: str,
    *,
    publish: bool | None,
) -> None:
    """Write a new version: normalized rows, the snapshot and the lifecycle fields. Flushes, never commits."""
    _write_normalized(db, row, document)
    row.version += 1
    row.name = document["name"]
    row.description = document["description"]
    if publish:
        row.publish_state = "published"
        row.is_published = True
        row.published_version = row.version
        summary = summary if summary == PUBLISHED_SUMMARY else f"{summary}; published"
    elif row.published_version is not None:
        row.publish_state = "published-with-draft"
    row.settings = _lifecycle(row, document["settings"], summary, published=bool(publish))
    document = {**document, "settings": row.settings}
    row.updated_by = user_id
    row.updated_at = clock.now()
    db.add(_version_row(row, document, summary, user_id, published=bool(publish)))
    _prune_versions(db, row)
    db.flush()


def save(db: Session, dashboard_id: int, user_id: int, body: dict[str, Any]) -> tuple[Dashboard, list[str]]:
    row = _lock(db, dashboard_id)
    if int(body["base_version"]) != row.version:
        raise _conflict(db, row)
    document, warnings = clean_document(db, body)
    before = document_of(db, row)
    summary = layout.change_summary(before, document)
    _store(db, row, document, user_id, summary, publish=body.get("publish") is True)
    db.commit()
    return row, warnings


def replace_document(db: Session, row: Dashboard, document: dict[str, Any], summary: str) -> None:
    """A server-side change (a chart or dataset was deleted): a new version, no base check, not committed."""
    _store(db, row, document, None, summary, publish=False)


# --- Lifecycle: publish, archive, delete (6.12) -----------------------------------------------------------------------


def _publish_wish(body: dict[str, Any]) -> bool | None:
    if body.get("publish") is not None:
        return bool(body["publish"])
    settings = body.get("settings")
    lifecycle = settings.get("lifecycle") if isinstance(settings, dict) else None
    if isinstance(lifecycle, dict):
        state = lifecycle.get("publishState") or lifecycle.get("state")
        if state == "published":
            return True
        if state in ("draft-only", "draft"):
            return False
    return None


def patch(db: Session, dashboard_id: int, user_id: int, body: dict[str, Any]) -> Dashboard:
    row = _lock(db, dashboard_id)
    if body.get("version") is not None and int(body["version"]) != row.version:
        raise _conflict(db, row)
    wish = _publish_wish(body)
    if wish is True and row.publish_state != "published":
        document = document_of(db, row)
        _store(db, row, document, user_id, PUBLISHED_SUMMARY, publish=True)
    elif wish is False and row.publish_state != "draft-only":
        document = document_of(db, row)
        row.published_version = None
        row.is_published = False
        row.publish_state = "draft-only"
        _store(db, row, document, user_id, UNPUBLISHED_SUMMARY, publish=False)
    if body.get("is_archived") is not None:
        archived = bool(body["is_archived"])
        if archived != row.is_archived:
            row.is_archived = archived
            row.archived_at = clock.now() if archived else None
            row.updated_by = user_id
    db.commit()
    return row


# Phase 10 pauses the PDF reports that print the dashboard here: (db, dashboard_id), before the commit.
DELETE_HOOKS: list[Callable[[Session, int], None]] = []


def delete_row(db: Session, row: Dashboard) -> None:
    """Soft delete: gone from every list and address now, purged with its versions after 30 days."""
    row.deleted_at = clock.now()
    for hook in DELETE_HOOKS:
        hook(db, row.id)
    db.commit()
    forget_stats(row.organization_id)


def purge_deleted(db: Session) -> int:
    """Remove dashboards deleted more than 30 days ago (platform session, every organization)."""
    cutoff = clock.now() - PURGE_AFTER
    rows = list(
        db.scalars(
            select(Dashboard).where(Dashboard.deleted_at.is_not(None), Dashboard.deleted_at < cutoff),
            execution_options={"skip_org_scope": True},
        )
    )
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)


def set_favorite(db: Session, row: Dashboard, user_id: int, on: bool) -> bool:
    current = db.get(DashboardFavorite, (row.id, user_id))
    if on and current is None:
        db.add(DashboardFavorite(organization_id=row.organization_id, dashboard_id=row.id, user_id=user_id))
    elif not on and current is not None:
        db.delete(current)
    db.commit()
    return on


# --- Loading for the editor (6.3) and for reading (6.5) -----------------------------------------------------------


def document_out(db: Session, row: Dashboard, user_id: int, can: Can) -> dict[str, Any]:
    document = document_of(db, row)
    charts = charts_of(db, document)
    names = {
        d.id: d.name for d in db.scalars(select(Dataset).where(Dataset.id.in_({c.dataset_id for c in charts.values()})))
    }
    specs = tile_specs(db, document)
    return {
        "dashboard": dashboard_out(row, people(db, [row.created_by])),
        "settings": row.settings or {},
        "tabs": document["tabs"],
        "layout_items": document["layout_items"],
        "filters": filters_out(document, specs, Columns(db)),
        "charts": {
            str(c.id): {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "chart_type": c.chart_type,
                "dataset_id": c.dataset_id,
                "dataset_name": names.get(c.dataset_id),
                "config": c.config or {},
            }
            for c in charts.values()
        },
        "is_favorite": is_favorite(db, row, user_id),
        "can": can_for(can),
    }


def view_info(document: dict[str, Any], version: int) -> dict[str, Any]:
    return {
        "name": document.get("name") or "",
        "description": document.get("description"),
        "version": version,
        "tabs": document.get("tabs") or [],
        "settings": document.get("settings") or {},
    }


def view_out(
    db: Session, row: Dashboard, user_id: int, can: Can, *, draft: bool | None = None, version: int | None = None
) -> dict[str, Any]:
    rights = can_for(can)
    document, showing, number = shown_document(db, row, can_edit=rights["edit"], draft=draft, version=version)
    specs = tile_specs(db, document)
    persons = people(db, [row.created_by])
    return {
        "id": row.id,
        "slug": row.slug,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
        "owner": persons.get(row.created_by) if row.created_by else None,
        "is_favorite": is_favorite(db, row, user_id),
        "can": rights,
        "count_opens": False,
        "publish_state": row.publish_state,
        "is_published": row.is_published,
        "published_version": row.published_version,
        "showing": showing,
        "last_refreshed_at": row.last_refreshed_at,
        "dashboard": view_info(document, number),
        "tiles": [tile_out(s) for s in specs],
        "filters": filters_out(document, specs, Columns(db)),
    }


# --- Lineage (6.12) ---------------------------------------------------------------------------------------------


def dependencies(db: Session, row: Dashboard, *, can_edit: bool) -> dict[str, Any]:
    document, _, _ = shown_document(db, row, can_edit=can_edit)
    specs = tile_specs(db, document)
    charts = {s["chart"].id: s["chart"] for s in specs if s["chart"] is not None}
    dataset_ids = {c.dataset_id for c in charts.values()}
    dataset_ids |= {int(s["dataset_id"]) for s in specs if s["kind"] == "kpi" and s["dataset_id"] is not None}
    dataset_ids |= {int(f["dataset_id"]) for f in document.get("filters") or []}
    found = (
        list(db.scalars(select(Dataset).where(Dataset.id.in_(dataset_ids)).order_by(Dataset.name)))
        if dataset_ids
        else []
    )
    connection_ids = {d.connection_id for d in found if d.connection_id is not None}
    connections = (
        list(db.scalars(select(Connection).where(Connection.id.in_(connection_ids)).order_by(Connection.name)))
        if connection_ids
        else []
    )
    return {
        "charts": [
            {"id": c.id, "name": c.name, "dataset_id": c.dataset_id, "chart_type": c.chart_type}
            for c in sorted(charts.values(), key=lambda c: c.name.lower())
        ],
        "restricted_charts": 0,
        "datasets": [{"id": d.id, "name": d.name, "connection_id": d.connection_id} for d in found],
        "connections": [{"id": c.id, "name": c.name, "db_type": c.db_type} for c in connections],
    }


# --- Versions (6.13) ----------------------------------------------------------------------------------------------


def versions(db: Session, row: Dashboard, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    stmt = select(DashboardVersion).where(DashboardVersion.dashboard_id == row.id)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    found = list(
        db.scalars(stmt.order_by(DashboardVersion.version.desc()).offset((page - 1) * page_size).limit(page_size))
    )
    persons = people(db, (v.created_by for v in found))
    return [
        {
            "version": v.version,
            "created_at": v.created_at,
            "created_by": persons.get(v.created_by) if v.created_by else None,
            "change_summary": v.change_summary,
            "was_published": v.was_published,
            "is_current": v.version == row.version,
            "is_published": v.version == row.published_version,
        }
        for v in found
    ], total


def version_detail(db: Session, row: Dashboard, version: int) -> dict[str, Any]:
    found = db.scalar(
        select(DashboardVersion).where(DashboardVersion.dashboard_id == row.id, DashboardVersion.version == version)
    )
    if found is None:
        raise ApiError(404, "not_found", VERSION_NOT_FOUND)
    persons = people(db, [found.created_by])
    return {
        "version": found.version,
        "created_at": found.created_at,
        "created_by": persons.get(found.created_by) if found.created_by else None,
        "change_summary": found.change_summary,
        "document": found.document,
    }


def _without_missing(db: Session, document: dict[str, Any]) -> dict[str, Any]:
    """An old document with tiles of deleted charts and filters of deleted datasets left out."""
    chart_ids = {int(i["chart_id"]) for i in document.get("layout_items") or [] if i.get("chart_id")}
    alive = set(db.scalars(select(Chart.id).where(Chart.id.in_(chart_ids)))) if chart_ids else set()
    items = [i for i in document.get("layout_items") or [] if i.get("kind") != "chart" or i.get("chart_id") in alive]
    dataset_ids = {int(f["dataset_id"]) for f in document.get("filters") or []}
    datasets_alive = set(db.scalars(select(Dataset.id).where(Dataset.id.in_(dataset_ids)))) if dataset_ids else set()
    filters = [f for f in document.get("filters") or [] if f.get("dataset_id") in datasets_alive]
    return {**document, "layout_items": items, "filters": filters}


def restore(db: Session, dashboard_id: int, user_id: int, version: int, base_version: int) -> Dashboard:
    row = _lock(db, dashboard_id)
    if base_version != row.version:
        raise _conflict(db, row)
    old = _without_missing(db, version_document(db, row, version))
    document, _ = clean_document(db, {**old, "settings": old.get("settings") or {}})
    _store(db, row, document, user_id, f"Restored version {version}", publish=False)
    db.commit()
    return row


# --- Saved views (6.14) -------------------------------------------------------------------------------------------


def view_dict(view: SavedView) -> dict[str, Any]:
    return {
        "id": view.id,
        "name": view.name,
        "state": view.state or {},
        "is_default": view.is_default,
        "created_by": view.created_by,
        "updated_at": view.updated_at,
    }


def saved_views(db: Session, row: Dashboard) -> list[dict[str, Any]]:
    found = db.scalars(
        select(SavedView).where(SavedView.dashboard_id == row.id).order_by(func.lower(SavedView.name), SavedView.id)
    )
    return [view_dict(v) for v in found]


def _view_name(raw: str | None) -> str:
    name = (raw or "").strip()
    if not name:
        raise validation_error({"name": "Give the view a name."})
    return name[:80]


def _name_taken(db: Session, row: Dashboard, name: str, except_id: int | None = None) -> bool:
    stmt = select(SavedView.id).where(SavedView.dashboard_id == row.id, func.lower(SavedView.name) == name.lower())
    if except_id is not None:
        stmt = stmt.where(SavedView.id != except_id)
    return db.scalar(stmt) is not None


def _clear_default(db: Session, row: Dashboard) -> None:
    for view in db.scalars(select(SavedView).where(SavedView.dashboard_id == row.id, SavedView.is_default.is_(True))):
        view.is_default = False
    db.flush()


def create_view(db: Session, row: Dashboard, user_id: int, body: dict[str, Any]) -> dict[str, Any]:
    name = _view_name(body.get("name"))
    count = int(db.scalar(select(func.count()).where(SavedView.dashboard_id == row.id)) or 0)
    if count >= layout.LIMITS["saved_views"]:
        raise ApiError(422, "too_many_views", f"A board can keep up to {layout.LIMITS['saved_views']} views.")
    if _name_taken(db, row, name):
        raise ApiError(409, "name_taken", NAME_TAKEN)
    if body.get("is_default"):
        _clear_default(db, row)
    view = SavedView(
        organization_id=row.organization_id,
        dashboard_id=row.id,
        name=name,
        state=body.get("state") or {},
        is_default=bool(body.get("is_default")),
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(view)
    db.commit()
    return view_dict(view)


def _get_view(db: Session, row: Dashboard, view_id: int) -> SavedView:
    view = db.get(SavedView, view_id)
    if view is None or view.dashboard_id != row.id:
        raise ApiError(404, "not_found", VIEW_NOT_FOUND)
    return view


def update_view(db: Session, row: Dashboard, view_id: int, user_id: int, body: dict[str, Any]) -> dict[str, Any]:
    view = _get_view(db, row, view_id)
    if "name" in body and body["name"] is not None:
        name = _view_name(body["name"])
        if _name_taken(db, row, name, view.id):
            raise ApiError(409, "name_taken", NAME_TAKEN)
        view.name = name
    if body.get("state") is not None:
        view.state = body["state"]
    if body.get("is_default") is not None:
        if body["is_default"]:
            _clear_default(db, row)
        view.is_default = bool(body["is_default"])
    view.updated_by = user_id
    db.commit()
    return view_dict(view)


def delete_view(db: Session, row: Dashboard, view_id: int) -> None:
    db.delete(_get_view(db, row, view_id))
    db.commit()


# --- Hooks into charts and datasets ---------------------------------------------------------------------------------


def _dashboards_with_chart(db: Session, chart_id: int) -> list[Dashboard]:
    ids = select(DashboardItem.dashboard_id).where(DashboardItem.chart_id == chart_id)
    return list(db.scalars(_live(select(Dashboard).where(Dashboard.id.in_(ids))).order_by(Dashboard.name)))


def _chart_usage(db: Session, chart_id: int) -> list[dict[str, Any]]:
    """Where a chart is used (phase 04's usage dialog and delete check)."""
    out = []
    for row in _dashboards_with_chart(db, chart_id):
        out.append({"id": row.id, "name": row.name, "slug": row.slug})
    return out


def _remove_chart_tiles(db: Session, chart_id: int) -> None:
    """A forced chart delete takes its tiles off every dashboard, as a new version."""
    for row in _dashboards_with_chart(db, chart_id):
        document = document_of(db, row)
        keys = {i["item_key"] for i in document["layout_items"] if i.get("chart_id") == chart_id}
        document["layout_items"] = [i for i in document["layout_items"] if i["item_key"] not in keys]
        for f in document["filters"]:
            f["targets"] = [t for t in f["targets"] if t not in keys]
        replace_document(db, row, document, "Removed a deleted chart")


def _dataset_usage(db: Session, dataset_id: int) -> list[dict[str, Any]]:
    """Dashboards that read a dataset through a chart, a KPI card or a filter (phase 03's dependencies)."""
    chart_rows = list(db.execute(select(Chart.id, Chart.name).where(Chart.dataset_id == dataset_id)))
    chart_names = {cid: name for cid, name in chart_rows}
    by_chart = select(DashboardItem.dashboard_id).where(DashboardItem.chart_id.in_(list(chart_names) or [-1]))
    by_filter = select(DashboardFilter.dashboard_id).where(DashboardFilter.dataset_id == dataset_id)
    by_kpi = select(DashboardItem.dashboard_id).where(
        DashboardItem.kind == "kpi", DashboardItem.config["dataset_id"].as_integer() == dataset_id
    )
    rows = db.scalars(
        _live(
            select(Dashboard).where(
                or_(Dashboard.id.in_(by_chart), Dashboard.id.in_(by_filter), Dashboard.id.in_(by_kpi))
            )
        ).order_by(Dashboard.name)
    )
    out = []
    for row in rows:
        items = db.scalars(select(DashboardItem).where(DashboardItem.dashboard_id == row.id))
        chart_ids = sorted({i.chart_id for i in items if i.chart_id in chart_names})
        charts = sorted({chart_names[chart_id] for chart_id in chart_ids})
        columns = sorted(
            set(
                db.scalars(
                    select(DashboardFilter.column).where(
                        DashboardFilter.dashboard_id == row.id, DashboardFilter.dataset_id == dataset_id
                    )
                )
            )
        )
        # `charts` holds names (the dependencies list shows them); `chart_ids` lets a breaking-change report
        # match the charts it found.
        out.append({"id": row.id, "name": row.name, "charts": charts, "chart_ids": chart_ids, "columns": columns})
    return out


def _on_dataset_deleted(db: Session, dataset_id: int) -> int:
    """A dataset deleted with its charts: KPI cards and filters on it go too, as a new version."""
    rows = [r for r in _dataset_usage(db, dataset_id)]
    for found in rows:
        row = db.get(Dashboard, found["id"])
        if row is None:
            continue
        document = document_of(db, row)
        keys = {
            i["item_key"]
            for i in document["layout_items"]
            if i["kind"] == "kpi" and (i.get("config") or {}).get("dataset_id") == dataset_id
        }
        document["layout_items"] = [i for i in document["layout_items"] if i["item_key"] not in keys]
        document["filters"] = [f for f in document["filters"] if f["dataset_id"] != dataset_id]
        for f in document["filters"]:
            f["targets"] = [t for t in f["targets"] if t not in keys]
        replace_document(db, row, document, "Removed a deleted dataset")
    return len(rows)


def _count_dashboards(db: Session) -> int:
    return int(db.scalar(_live(select(func.count()).select_from(Dashboard))) or 0)


chart_service.register_usage("dashboards", _chart_usage)
chart_service.FORCE_DELETE_HOOKS.append(_remove_chart_tiles)
sync.register_finder("dashboards", _dataset_usage)
datasets.CASCADE_HOOKS.append(_on_dataset_deleted)
register_count("dashboards", _count_dashboards)
