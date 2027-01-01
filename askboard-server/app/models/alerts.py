"""Alerts and scheduled reports (plan 10 sections 5.1 and 5.2).

- `alerts`: an alert (`type` = `alert`, delivered only when its condition holds at a check) or a report (`type` =
  `report`, delivered at every scheduled time). One table and one API resource. A row
  reads its source and posts as its owner (`created_by`).
- `alert_deliveries`: the delivery log, one row per run, test or send-now. Kept 90 days.

Integration settings (SMTP, Slack, WhatsApp) are not here: they are `workspace_settings` keys (5.3).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

ALERT_TYPES = ("alert", "report")
CHANNELS = ("email", "slack", "whatsapp", "chat")
FORMATS = ("csv", "pdf", "image", "none")
ALERT_STATUSES = ("active", "paused", "broken")
DELIVERY_STATUSES = ("sent", "failed", "not_fired", "skipped")
APPROVAL_STATUSES = ("not_needed", "pending", "approved", "rejected")
DELIVERY_TRIGGERS = ("schedule", "send_now", "test")
SKIP_REASONS = ("paused", "feature_off", "already_running", "owner_inactive")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Alert(OrgScoped, Base):
    """An alert or a report (5.1)."""

    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(_in("type", ALERT_TYPES), name="type"),
        CheckConstraint(_in("channel", CHANNELS), name="channel"),
        CheckConstraint(_in("format", FORMATS), name="format"),
        CheckConstraint(_in("status", ALERT_STATUSES), name="status"),
        CheckConstraint(_in("approval_status", APPROVAL_STATUSES), name="approval_status"),
        CheckConstraint("last_status IS NULL OR " + _in("last_status", DELIVERY_STATUSES), name="last_status"),
        CheckConstraint("NOT (dataset_id IS NOT NULL AND chart_id IS NOT NULL)", name="one_source"),
        Index("ix_alerts_org_type_updated", "organization_id", "type", text("updated_at DESC")),
        Index(
            "ix_alerts_due",
            "next_run_at",
            postgresql_where=text("active AND status = 'active' AND approval_status IN ('not_needed', 'approved')"),
        ),
        Index("ix_alerts_chart", "organization_id", "chart_id"),
        Index("ix_alerts_dataset", "organization_id", "dataset_id"),
        Index("ix_alerts_dashboard", "organization_id", "dashboard_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    type: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    dataset_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="SET NULL"))
    chart_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("charts.id", ondelete="SET NULL"))
    dashboard_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="SET NULL"))
    # {"expression": "revenue < 200000", "mode": "builder" | "text", "rows": [{join, quantifier, column, op, value}]}
    condition: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    channel: Mapped[str] = mapped_column(String(16), default="email", server_default="email")
    recipients: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    format: Mapped[str] = mapped_column(String(10), default="csv", server_default="csv")
    schedule_cron: Mapped[str] = mapped_column(String(120), default="0 9 * * *", server_default="0 9 * * *")
    timezone: Mapped[str] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    paused_reason: Mapped[str | None] = mapped_column(Text)
    broken_reason: Mapped[str | None] = mapped_column(Text)
    next_run_at: Mapped[datetime | None]
    last_run_at: Mapped[datetime | None]
    last_triggered_at: Mapped[datetime | None]
    last_status: Mapped[str | None] = mapped_column(String(16))
    last_error: Mapped[str | None] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(16), default="not_needed", server_default="not_needed")
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class AlertDelivery(OrgScoped, Base):
    """One run, test or send-now of an alert or report (5.2). A test of an unsaved alert has no `alert_id`."""

    __tablename__ = "alert_deliveries"
    __table_args__ = (
        CheckConstraint(_in("trigger", DELIVERY_TRIGGERS), name="trigger"),
        CheckConstraint(_in("status", DELIVERY_STATUSES), name="status"),
        CheckConstraint("skip_reason IS NULL OR " + _in("skip_reason", SKIP_REASONS), name="skip_reason"),
        CheckConstraint(_in("channel", CHANNELS), name="channel"),
        Index("ix_alert_deliveries_alert", "alert_id", text("started_at DESC")),
        Index("ix_alert_deliveries_started", "started_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    alert_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("alerts.id", ondelete="CASCADE"))
    trigger: Mapped[str] = mapped_column(String(16))
    is_test: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(16))
    skip_reason: Mapped[str | None] = mapped_column(String(40))
    channel: Mapped[str] = mapped_column(String(16))
    recipients: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    rows_read: Mapped[int | None] = mapped_column(Integer)
    matching_rows: Mapped[int | None] = mapped_column(Integer)
    totals: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    attachment_name: Mapped[str | None] = mapped_column(String(255))
    attachment_bytes: Mapped[int | None] = mapped_column(Integer)
    export_job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("export_jobs.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = created_at_column()
    finished_at: Mapped[datetime | None]
