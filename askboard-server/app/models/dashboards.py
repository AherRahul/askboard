"""Dashboards (plan 05 section 5).

The editable state of a dashboard is one document (name, description, settings, tabs, layout items and
filters). It is kept twice: normalized in `dashboard_tabs`, `dashboard_items` and `dashboard_filters`, so
filters, chart usage and data calls can query it, and whole in `dashboard_versions` on every save, so
versions and restore are exact and viewers can keep seeing the published version while editors save drafts.

- `dashboards`: name, slug (fixed at creation), lifecycle (`publish_state`, `published_version`, `version`),
  settings (theme, cover page, auto-arrange, story slides, what-if parameters, lifecycle notes) and the
  refresh schedule. Deletes are soft (`deleted_at`) and purged after 30 days.
- `dashboard_tabs`: the tabs after the first one (tiles with `tab` null are on the first tab, "Dashboard").
- `dashboard_items`: chart tiles and blocks on a 12-column grid, each with a stable `item_key`.
- `dashboard_filters`: filters bound to one dataset column; they reach other datasets by column name.
- `dashboard_versions`: every saved document, with a change summary.
- `saved_views`: named bookmarks of a tab, filter values and cross-filters; one may be the default.
- `dashboard_favorites`: the dashboards each member starred.
- `dashboard_refresh_runs`: manual and scheduled refreshes.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, Integer, SmallInteger, String, Text, false, text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

JSON_OBJECT = text("'{}'::jsonb")
JSON_ARRAY = text("'[]'::jsonb")
NO_SCHEDULE = text("""'{"enabled": false, "cron": null, "timezone": "UTC"}'::jsonb""")


class Dashboard(OrgScoped, Base):
    __tablename__ = "dashboards"
    __table_args__ = (
        Index("ix_dashboards_organization_id_updated_at", "organization_id", "updated_at"),
        Index(
            "uq_dashboards_organization_id_slug",
            "organization_id",
            "slug",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        # "Search dashboards..." matches name and description.
        Index(
            "ix_dashboards_name_description_trgm",
            "name",
            "description",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops", "description": "gin_trgm_ops"},
        ),
        Index("ix_dashboards_next_refresh_at", "next_refresh_at", postgresql_where=text("next_refresh_at IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(140))
    description: Mapped[str | None] = mapped_column(Text)
    is_archived: Mapped[bool] = mapped_column(default=False, server_default=false())
    archived_at: Mapped[datetime | None]
    # draft-only (never published), published (latest = published), published-with-draft (newer saves).
    publish_state: Mapped[str] = mapped_column(String(24), default="draft-only", server_default="draft-only")
    is_published: Mapped[bool] = mapped_column(default=False, server_default=false())
    published_version: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    refresh_schedule: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=NO_SCHEDULE)
    next_refresh_at: Mapped[datetime | None]
    last_refreshed_at: Mapped[datetime | None]
    last_refresh_status: Mapped[str | None] = mapped_column(String(16))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    deleted_at: Mapped[datetime | None]


class DashboardTab(OrgScoped, Base):
    __tablename__ = "dashboard_tabs"
    __table_args__ = (Index("uq_dashboard_tabs_dashboard_id_key", "dashboard_id", "key", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(40))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class DashboardItem(OrgScoped, Base):
    __tablename__ = "dashboard_items"
    __table_args__ = (
        Index("uq_dashboard_items_dashboard_id_item_key", "dashboard_id", "item_key", unique=True),
        Index("ix_dashboard_items_dashboard_id_tab", "dashboard_id", "tab"),
        Index("ix_dashboard_items_chart_id", "chart_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    item_key: Mapped[str] = mapped_column(String(16))
    tab: Mapped[str | None] = mapped_column(String(16))  # null = the first tab
    kind: Mapped[str] = mapped_column(String(16))  # chart, header, text, section, kpi, divider, spacer
    # SET NULL is a safety net: a forced chart delete removes its tiles first (a new dashboard version).
    chart_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("charts.id", ondelete="SET NULL"))
    title_override: Mapped[str | None] = mapped_column(Text)
    x: Mapped[int] = mapped_column(SmallInteger)
    y: Mapped[int] = mapped_column(SmallInteger)
    w: Mapped[int] = mapped_column(SmallInteger)
    h: Mapped[int] = mapped_column(SmallInteger)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class DashboardFilter(OrgScoped, Base):
    __tablename__ = "dashboard_filters"
    __table_args__ = (
        Index("uq_dashboard_filters_dashboard_id_key", "dashboard_id", "key", unique=True),
        Index("ix_dashboard_filters_dataset_id", "dataset_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(24))  # single_value, multi_value, search, date_range, numeric_range
    ui_type: Mapped[str] = mapped_column(String(24))  # select, multi-select, search, date-range, number-range
    dataset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="CASCADE"))
    column: Mapped[str] = mapped_column(String(255))
    default: Mapped[Any | None] = mapped_column(JSONB)
    required: Mapped[bool] = mapped_column(default=False, server_default=false())
    hidden: Mapped[bool] = mapped_column(default=False, server_default=false())
    locked: Mapped[bool] = mapped_column(default=False, server_default=false())
    editable: Mapped[bool] = mapped_column(default=True, server_default=true())
    options: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=JSON_ARRAY)
    searchable: Mapped[bool] = mapped_column(default=True, server_default=true())
    dependency: Mapped[str | None] = mapped_column(String(64))  # the parent filter's key
    targets: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=JSON_ARRAY)  # [] = every tile
    applies_to: Mapped[str] = mapped_column(String(16), default="dashboard", server_default="dashboard")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class DashboardVersion(OrgScoped, Base):
    __tablename__ = "dashboard_versions"
    __table_args__ = (Index("uq_dashboard_versions_dashboard_id_version", "dashboard_id", "version", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    change_summary: Mapped[str | None] = mapped_column(Text)
    was_published: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class SavedView(OrgScoped, Base):
    __tablename__ = "saved_views"
    __table_args__ = (
        Index("uq_saved_views_dashboard_id_name", "dashboard_id", text("lower(name)"), unique=True),
        Index(
            "uq_saved_views_dashboard_id_default",
            "dashboard_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    is_default: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class DashboardFavorite(OrgScoped, Base):
    __tablename__ = "dashboard_favorites"
    __table_args__ = (Index("ix_dashboard_favorites_organization_id_user_id", "organization_id", "user_id"),)

    dashboard_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_at_column()


class DashboardRefreshRun(OrgScoped, Base):
    __tablename__ = "dashboard_refresh_runs"
    __table_args__ = (Index("ix_dashboard_refresh_runs_dashboard_id_started_at", "dashboard_id", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    trigger: Mapped[str] = mapped_column(String(16))  # manual, schedule
    status: Mapped[str] = mapped_column(String(16))  # running, success, failed
    job_ids: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=JSON_ARRAY)
    started_at: Mapped[datetime] = created_at_column()
    finished_at: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
