"""Seeding and refreshing the example dashboards (plan 05 section 4.13; the dashboards are section 3.37).

`seed()` creates what is missing and brings the rest up to date, so it can run any number of times:

1. the organization "AlgoInsight Examples" (slug `algoinsight-examples`, the one the public example links
   resolve in) with no members, so nobody can sign in to it, and preferences with the en-IN number locale;
2. per example, one file connection holding the CSV that generate.py makes for the last full month. When
   the month rolls over (or the generator changes) the file is replaced, every dataset on it gets a new
   version and its cached results are dropped;
3. the SQL datasets and their metrics, one chart per tile, and the dashboard, saved and published;
4. last, every tile runs once with the default filters, so the public pages load from the cache.

Rows are found again by name: connections and datasets by name (unique in a workspace), metrics by key,
charts by name within their dataset, dashboards by slug. Anything that already matches its definition is
left alone, so a second run in the same month writes nothing (no new dashboard versions either).

Nobody made the examples, so `created_by` and `updated_by` stay empty. The services take the saver's id as
an int; their columns are nullable, so `NOBODY` (None, typed Any) is passed. Tiles run as user 0, like the
public routes do for a dashboard without a creator.

The worker's beat calls `refresh()` on the 1st of every month (app/worker.py), which rolls the dates forward
on installs where the examples were seeded; `python -m app.cli seed-examples` seeds them the first time.
"""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.charts import configs, registry
from app.charts import service as chart_service
from app.connections import service as connections
from app.core import clock
from app.core.permissions import ADMIN_ROLE, MEMBER_ROLE
from app.core.redis import get_redis
from app.dashboards import data as dashboard_data
from app.dashboards import service as dashboards
from app.datasets import service as datasets
from app.datasets import source
from app.db import new_session, platform_session
from app.examples import generate
from app.examples.specs import EXAMPLES, DatasetDef, Example, Metric, Tile
from app.models import (
    Chart,
    Connection,
    ConnectionFile,
    Dashboard,
    Dataset,
    DatasetMetric,
    Membership,
    Organization,
    Role,
    ShareLink,
    WorkspacePreferences,
)
from app.plans import service as plans
from app.sharing import tokens as link_tokens

log = logging.getLogger(__name__)

ORG_NAME = "AlgoInsight Examples"
EXAMPLES_PLAN = "enterprise"
LOCALE = "en-IN"  # "₹12,42,156" and "US$461,055" (4.13); each chart sets its own currency, the time zone stays UTC
LOCK = "dataviz:examples:seed"
LOCK_SECONDS = 1800
NOBODY: Any = None  # see the module docstring
PUBLIC_USER = 0  # what the public routes pass for a dashboard without a creator
EXAMPLES_ORG_SLUG = "algoinsight-examples"

# Fixed public link tokens, so the website's example links never change (4.13). Token -> dashboard slug.
EXAMPLE_LINK_TOKENS: dict[str, str] = {
    "ex-sales-pipeline-q7w2k9": "sales-pipeline-sample",
    "ex-saas-metrics-m4p8z1": "saas-metrics-sample",
    "ex-online-store-r3n6t5": "online-store-sample",
    "ex-budget-actual-c9v2h7": "budget-vs-actual-sample",
    "ex-marketing-k5x1d3": "marketing-campaigns-sample",
    "ex-support-f8b4n2": "customer-support-sample",
    "ex-inventory-w6j3s8": "inventory-and-stock-sample",
}
TOKENS = {slug: token for token, slug in EXAMPLE_LINK_TOKENS.items()}


class ExamplesError(RuntimeError):
    """The examples can't be seeded as asked (a clash with a real workspace, a slug that moved)."""


@dataclass
class ExampleResult:
    name: str
    slug: str
    token: str
    rows: int
    changes: list[str] = field(default_factory=list)  # what this run created or updated; empty = unchanged


@dataclass
class SeedResult:
    organization_id: int
    end_month: date
    examples: list[ExampleResult]
    tiles_ok: int = 0
    tile_errors: list[str] = field(default_factory=list)


def seed(*, today: date | None = None, scale: float = 1.0, create: bool = True, warm: bool = True) -> SeedResult | None:
    """Create or refresh the examples for the month before `today` (default: today, UTC).

    `create=False` only refreshes: it returns None when the examples workspace doesn't exist yet.
    """
    end_month = generate.last_full_month(today or clock.now().date())
    # One seed at a time: the monthly beat and a manual run must not both create the same rows.
    with get_redis().lock(LOCK, timeout=LOCK_SECONDS, blocking_timeout=LOCK_SECONDS):
        org_id = _organization(create)
        if org_id is None:
            return None
        result = SeedResult(org_id, end_month, [])
        db = new_session()
        db.info["organization_id"] = org_id
        try:
            for example in EXAMPLES:
                result.examples.append(_seed_example(db, org_id, example, end_month, scale))
            if warm:
                result.tiles_ok, result.tile_errors = warm_cache(db)
        finally:
            db.close()
    return result


def refresh() -> dict[str, Any] | None:
    """The monthly beat task: roll the examples forward if this install has them. JSON for Celery."""
    result = seed(create=False)
    if result is None:
        return None
    changed = [e.name for e in result.examples if e.changes]
    log.info("examples refreshed for %s: %s changed", result.end_month, len(changed))
    return {"end_month": result.end_month.isoformat(), "changed": changed, "tile_errors": result.tile_errors}


# --- The workspace ------------------------------------------------------------------------------------------------


def _organization(create: bool) -> int | None:
    """The examples workspace's id, made with the two system roles and no members if it is missing."""
    with platform_session() as db:
        org = db.scalar(select(Organization).where(Organization.slug == EXAMPLES_ORG_SLUG))
        if org is None:
            if not create:
                return None
            org = Organization(name=ORG_NAME, slug=EXAMPLES_ORG_SLUG)
            db.add(org)
            db.flush()
            # The roles sign-up makes, so the workspace looks like any other if someone is ever added.
            db.add_all([
                Role(organization_id=org.id, name=ADMIN_ROLE, description="System admin role", is_system=True),
                Role(organization_id=org.id, name=MEMBER_ROLE, description="System member role", is_system=True),
            ])  # fmt: skip
        members = db.scalar(select(func.count()).select_from(Membership).where(Membership.organization_id == org.id))
        if members:
            # A real workspace took the slug: never write example rows into it.
            raise ExamplesError(f'The workspace "{EXAMPLES_ORG_SLUG}" has members, so it isn\'t the examples one.')
        prefs = db.get(WorkspacePreferences, org.id)
        if prefs is None:
            prefs = WorkspacePreferences(organization_id=org.id)
            db.add(prefs)
        prefs.locale = LOCALE
        # Enterprise with no end, so the website's example links never lock (plan 12 4.13).
        sub = plans.subscription_of(db, org.id)
        if sub is None or sub.plan_key != EXAMPLES_PLAN or sub.current_period_end is not None:
            plans.assign_plan(db, org.id, EXAMPLES_PLAN)
        db.commit()
        return org.id


# --- One example --------------------------------------------------------------------------------------------------


def _seed_example(db: Session, org_id: int, example: Example, end_month: date, scale: float) -> ExampleResult:
    token = TOKENS.get(example.slug)
    if token is None:
        raise ExamplesError(f'"{example.name}" makes the slug "{example.slug}", which no example link points at.')
    table = example.make(end_month, scale)
    result = ExampleResult(example.name, example.slug, token, len(table.rows))
    connection, replaced = _connection(db, org_id, example, table.csv_bytes(), result.changes)
    found = {spec.name: _dataset(db, org_id, connection, spec, replaced, result.changes) for spec in example.datasets}
    charts = {tile.key: _chart(db, org_id, found[tile.dataset], tile, result.changes) for tile in example.tiles}
    row = _dashboard(db, org_id, example, charts, found, result.changes)
    _link(db, org_id, row, token, result.changes)
    return result


def _connection(
    db: Session, org_id: int, example: Example, content: bytes, changes: list[str]
) -> tuple[Connection, bool]:
    """The example's file connection with this month's file. Returns it and whether its file was replaced."""
    row = db.scalar(select(Connection).where(func.lower(Connection.name) == example.connection.lower()))
    if row is None:
        row = connections.create_from_upload(
            db, org_id, NOBODY, name=example.connection, db_type="csv", stream=io.BytesIO(content),
            file_name=example.file_name, declared_size=len(content),
            # 0 on a connection: cached results never expire (the cache key changes when the data does).
            metadata_json={"chart_cache_timeout": 0}, extra_json=None, secure_extra=None,
        )  # fmt: skip
        changes.append("source created")
        return row, False
    if (row.metadata_json or {}).get("chart_cache_timeout") != 0:
        row.metadata_json = {**(row.metadata_json or {}), "chart_cache_timeout": 0}
        db.commit()
    # The upload's own hash is kept with the stored file: the same bytes mean the same month, so nothing to do.
    stored = db.scalar(select(ConnectionFile.source_sha256).where(ConnectionFile.connection_id == row.id))
    if stored == hashlib.sha256(content).hexdigest():
        return row, False
    connections.replace_file(
        db, row, NOBODY, stream=io.BytesIO(content), file_name=example.file_name, declared_size=len(content)
    )
    changes.append("file replaced")
    return row, True


def _dataset(
    db: Session, org_id: int, connection: Connection, spec: DatasetDef, replaced: bool, changes: list[str]
) -> Dataset:
    row = db.scalar(select(Dataset).where(func.lower(Dataset.name) == spec.name.lower()))
    if row is None:
        body = {"name": spec.name, "description": spec.description, "connection_id": connection.id,
                "source_type": "sql", "sql_text": spec.sql, "query_mode": "direct_query"}  # fmt: skip
        row, _ = datasets.create(db, org_id, NOBODY, True, body)
        changes.append(f"dataset {spec.name} created")
    else:
        patch: dict[str, Any] = {}
        # Compare with the SQL as the dataset stores it (checked and trimmed), so an unchanged query isn't saved.
        if row.sql_text != datasets.check_sql(spec.sql, connections.config_from_row(db, connection)):
            patch["sql_text"] = spec.sql
            patch["confirm_breaking"] = True
        if row.description != spec.description:
            patch["description"] = spec.description
        if patch:
            datasets.update(db, row, NOBODY, True, patch)
            changes.append(f"dataset {spec.name} updated")
        if replaced:
            # New rows under the same query: a new version, so no cached result of the old month is served.
            row.version += 1
            db.commit()
            source.forget(org_id, row.id)
    for metric in spec.metrics:
        _metric(db, row, metric, changes)
    return row


def _metric(db: Session, dataset: Dataset, spec: Metric, changes: list[str]) -> None:
    row = db.scalar(
        select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id, DatasetMetric.metric_name == spec.key)
    )
    body = {"label": spec.label, "expression": spec.expression, "format_pattern": spec.format_pattern}
    if row is None:
        datasets.create_metric(db, dataset, NOBODY, {"metric_name": spec.key, **body})
        changes.append(f"metric {spec.key} created")
    elif (row.label, row.expression, row.format_pattern) != (spec.label, spec.expression, spec.format_pattern):
        datasets.update_metric(db, dataset, row, body)
        changes.append(f"metric {spec.key} updated")


def _chart(db: Session, org_id: int, dataset: Dataset, tile: Tile, changes: list[str]) -> Chart:
    chart_type = registry.get(tile.chart_type)
    if chart_type is None:
        raise ExamplesError(f'"{tile.chart_type}" isn\'t a chart type.')
    row = db.scalar(
        select(Chart).where(Chart.dataset_id == dataset.id, Chart.name == tile.title).order_by(Chart.id).limit(1)
    )
    body = {"name": tile.title, "chart_type": tile.chart_type, "dataset_id": dataset.id, "config": tile.config}
    if row is None:
        changes.append(f"chart {tile.key} created")
        return chart_service.create(db, org_id, NOBODY, body)
    if row.chart_type != tile.chart_type or row.config != configs.normalize(chart_type, dict(tile.config)):
        chart_service.update(db, row, NOBODY, {"chart_type": tile.chart_type, "config": tile.config})
        changes.append(f"chart {tile.key} updated")
    return row


def _dashboard(
    db: Session, org_id: int, example: Example, charts: dict[str, Chart], found: dict[str, Dataset],
    changes: list[str],
) -> Dashboard:  # fmt: skip
    """The dashboard, saved with this layout and published; untouched when it already is exactly that."""
    row = db.scalar(select(Dashboard).where(Dashboard.slug == example.slug, Dashboard.deleted_at.is_(None)))
    if row is None:
        row = dashboards.create(db, org_id, NOBODY, {"name": example.name, "description": example.description})
        changes.append("board created")
        if row.slug != example.slug:  # the public token resolves the slug: it must be exactly this one
            raise ExamplesError(f'"{example.name}" was saved as "{row.slug}", not "{example.slug}".')
    if row.is_archived:
        dashboards.patch(db, row.id, NOBODY, {"is_archived": False})
    keys = sorted(t.key for t in example.tiles)
    tiles = [
        {"item_key": t.key, "kind": "chart", "chart_id": charts[t.key].id, "x": t.box[0], "y": t.box[1],
         "w": t.box[2], "h": t.box[3], "config": {}}
        for t in example.tiles
    ]  # fmt: skip
    # Every filter reaches every tile, by column name across the example's datasets (4.4).
    filters = [
        {"key": f.key, "name": f.name, "kind": f.kind, "dataset_id": found[f.dataset].id, "column": f.column,
         "targets": keys}
        for f in example.filters
    ]  # fmt: skip
    # The default theme, no cover page, no tabs.
    body = {"name": example.name, "description": example.description, "settings": {}, "tabs": [],
            "layout_items": tiles, "filters": filters}  # fmt: skip
    document, _ = dashboards.clean_document(db, body)
    if row.publish_state == "published" and _same(document, dashboards.document_of(db, row)):
        return row
    dashboards.save(db, row.id, NOBODY, {**body, "base_version": row.version, "publish": True})
    changes.append("board saved and published")
    return row


def _link(db: Session, org_id: int, row: Dashboard, token: str, changes: list[str]) -> None:
    """The example's public link with its fixed token (plan 06, 5.2): the admin role, filters visitors can
    change, no password or expiry, and opens not counted (the website links here, 4.5)."""
    sealed = link_tokens.seal(token)
    link = db.scalar(select(ShareLink).where(ShareLink.token_hash == sealed.token_hash))
    if link is None:
        role = db.scalar(select(Role).where(Role.name == ADMIN_ROLE, Role.is_system.is_(True)))
        if role is None:
            raise ExamplesError("The examples workspace has no admin role.")
        db.add(
            ShareLink(
                organization_id=org_id, dashboard_id=row.id, kind="public", name="Example link",
                token_hash=sealed.token_hash, token_encrypted=sealed.encrypted, token_key_version=sealed.key_version,
                role_id=role.id, count_opens=False,
            )
        )  # fmt: skip
        db.commit()
        changes.append("public link created")
    elif link.dashboard_id != row.id or not link.is_enabled or link.count_opens or link.expires_at is not None:
        link.dashboard_id, link.is_enabled, link.count_opens, link.expires_at = row.id, True, False, None
        db.commit()
        changes.append("public link updated")


def _same(wanted: dict[str, Any], current: dict[str, Any]) -> bool:
    """Whether two documents match, ignoring the lifecycle notes saving adds and the tiles' stored order."""

    def comparable(document: dict[str, Any]) -> dict[str, Any]:
        settings = {k: v for k, v in (document.get("settings") or {}).items() if k != "lifecycle"}
        items = sorted(document.get("layout_items") or [], key=lambda i: str(i["item_key"]))
        return {**document, "settings": settings, "layout_items": items}

    return comparable(wanted) == comparable(current)


# --- Cache warming ------------------------------------------------------------------------------------------------


def warm_cache(db: Session) -> tuple[int, list[str]]:
    """Run every example tile once with the default filters, as the public page asks for them (4.13: the
    first screen loads from the cache). Returns the tiles that ran and the ones that failed."""
    ok = 0
    errors: list[str] = []
    for example in EXAMPLES:
        row = dashboards.get_by_slug(db, example.slug)
        document, _ = dashboards.public_document(db, row)
        reply = dashboard_data.run_tiles(db, PUBLIC_USER, document, values={}, cross_filters=[], tile_keys=None,
                                         force_refresh=True, tz=None, detail=False)  # fmt: skip
        for tile in reply["tiles"]:
            if tile["status"] == "ok":
                ok += 1
            else:
                errors.append(f"{example.name} / {tile['key']}: {tile['error']['message']}")
    return ok, errors
