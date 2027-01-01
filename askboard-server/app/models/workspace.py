"""Workspace preferences and settings, announcements and the platform status (plan 5.10 to 5.12)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column


class WorkspacePreferences(OrgScoped, Base):
    """Regional standards: timezone, week start, fiscal year, currency, number locale (plan 4.10)."""

    __tablename__ = "workspace_preferences"
    __table_args__ = (
        CheckConstraint("week_start BETWEEN 0 AND 6", name="week_start"),
        CheckConstraint("fiscal_start BETWEEN 1 AND 12", name="fiscal_start"),
    )

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    week_start: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # 0 = Monday
    fiscal_start: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")  # 1 = January
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")
    locale: Mapped[str] = mapped_column(String(16), default="en-US", server_default="en-US")
    default_dataset_mode: Mapped[str] = mapped_column(String(20), default="direct_query", server_default="direct_query")
    brand_logo_url: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Exchange rates (app/fx): the currency every stored rate is quoted against ("1 <base> = rate <code>"), set
    # with the first rate; how rows convert (row_date: the row's month average, latest: the newest rate); and the
    # optional daily rate feed, which only runs when the server configures one (settings.fx_feed_url).
    fx_base: Mapped[str | None] = mapped_column(String(3))
    fx_rate_mode: Mapped[str] = mapped_column(String(16), default="row_date", server_default="row_date")
    fx_feed_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    fx_feed_last_run_at: Mapped[datetime | None]
    fx_feed_last_error: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = updated_at_column()
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))


class WorkspaceSetting(OrgScoped, Base):
    """Small key/value switches; secret ones are encrypted (plan 5.11)."""

    __tablename__ = "workspace_settings"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)
    is_secret: Mapped[bool] = mapped_column(default=False, server_default=false())
    value_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    key_version: Mapped[int | None] = mapped_column(SmallInteger)
    data_key_version: Mapped[int | None] = mapped_column(SmallInteger)  # NULL: sealed by the key ring directly
    updated_at: Mapped[datetime] = updated_at_column()
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))


class Announcement(Base):
    """A banner above the app. organization_id NULL means every workspace, so this table is filtered by
    hand (current organization or NULL) instead of through OrgScoped."""

    __tablename__ = "announcements"
    __table_args__ = (Index("ix_announcements_organization_id_starts_at", "organization_id", "starts_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"))
    level: Mapped[str] = mapped_column(String(10), default="info", server_default="info")  # 'info', 'warning'
    message: Mapped[str] = mapped_column(Text)
    link_url: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = created_at_column()
    ends_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()


class PlatformStatus(Base):
    """One row: the maintenance switch every page checks (GET /public/status)."""

    __tablename__ = "platform_status"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False, default=1)
    maintenance_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    maintenance_message: Mapped[str | None] = mapped_column(Text)
    maintenance_until: Mapped[datetime | None]
    updated_at: Mapped[datetime] = updated_at_column()
