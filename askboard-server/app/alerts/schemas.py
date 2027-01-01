"""Request and reply shapes of `/alerts` (plan 10 section 6.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AlertType = Literal["alert", "report"]
Channel = Literal["email", "slack", "whatsapp", "chat"]
Format = Literal["csv", "pdf", "image", "none"]


class AlertFields(BaseModel):
    """The alert object the dialog sends (also the body of `POST /alerts/test`), plus `description`."""

    model_config = ConfigDict(extra="ignore")

    id: int | None = Field(default=None, description="Set when testing a saved alert, so the test shows in its log.")
    name: str = Field(default="", max_length=120)
    type: AlertType = "alert"
    description: str | None = Field(default=None, max_length=2000)
    dataset_id: int | None = None
    chart_id: int | None = None
    dashboard_id: int | None = None
    condition: dict[str, Any] = Field(
        default_factory=dict, description='{"expression": "revenue < 200000", "mode": "builder" | "text", "rows": []}'
    )
    channel: Channel = "email"
    recipients: list[str] = Field(default_factory=list, max_length=200)
    format: Format = "csv"
    schedule_cron: str = Field(default="0 9 * * *", max_length=120)
    timezone: str | None = Field(default=None, max_length=64, description="IANA zone; the workspace's when left out.")


class AlertCreateIn(AlertFields):
    active: bool = True


class AlertPatchIn(BaseModel):
    """Any field of the item; `active` alone pauses or resumes."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=120)
    type: AlertType | None = None
    description: str | None = Field(default=None, max_length=2000)
    dataset_id: int | None = None
    chart_id: int | None = None
    dashboard_id: int | None = None
    condition: dict[str, Any] | None = None
    channel: Channel | None = None
    recipients: list[str] | None = Field(default=None, max_length=200)
    format: Format | None = None
    schedule_cron: str | None = Field(default=None, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)
    active: bool | None = None


class AlertTestIn(BaseModel):
    mode: Literal["validate", "check", "send"] = "validate"
    alert: AlertFields = Field(default_factory=lambda: AlertFields())


class IssueOut(BaseModel):
    path: str
    code: str
    message: str


class CheckOut(BaseModel):
    fires: bool | None
    rows_read: int | None
    matching_rows: int | None
    totals: dict[str, Any]
    message: str


class AlertTestOut(BaseModel):
    valid: bool
    issues: list[IssueOut]
    warnings: list[IssueOut]
    channel_ready: bool
    test_message_sent: bool
    check: CheckOut | None = None
    delivery_id: int | None = None


class SourceOut(BaseModel):
    kind: str
    id: int
    name: str


class AlertOut(BaseModel):
    id: int
    type: str
    name: str
    description: str | None
    dataset_id: int | None
    chart_id: int | None
    dashboard_id: int | None
    source: SourceOut | None
    dashboard: SourceOut | None
    condition: dict[str, Any]
    channel: str
    recipients: list[str]
    format: str
    schedule_cron: str
    timezone: str
    schedule_description: str | None
    active: bool
    status: str
    paused_reason: str | None
    broken_reason: str | None
    next_run_at: datetime | None
    last_run_at: datetime | None
    last_triggered_at: datetime | None
    last_status: str | None
    last_error: str | None
    approval_status: str
    created_by: int
    owner_name: str | None
    can_edit: bool
    created_at: datetime
    updated_at: datetime


class AlertStatsOut(BaseModel):
    alerts: int
    active: int
    paused: int
    reports: int


class ChannelOut(BaseModel):
    channel: str
    configured: bool
    missing_keys: list[str]
    recipient_format: str
    max_recipients: int
    formats: list[str]


class ChatChannelOut(BaseModel):
    id: str
    name: str
    is_private: bool


class AlertColumnOut(BaseModel):
    name: str
    kind: str


class DeliveryOut(BaseModel):
    id: int
    alert_id: int | None
    trigger: str
    is_test: bool
    status: str
    skip_reason: str | None
    channel: str
    recipients: list[str]
    rows_read: int | None
    matching_rows: int | None
    totals: dict[str, Any] | None
    attachment_name: str | None
    attachment_bytes: int | None
    error: str | None
    created_by: int | None
    started_at: datetime
    finished_at: datetime | None


class DeliveryStarted(BaseModel):
    delivery_id: int


class AlertDeleted(BaseModel):
    deleted: bool
