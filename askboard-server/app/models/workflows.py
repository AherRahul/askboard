"""Workflows (plan 10 sections 5.4 to 5.10): a three-layer graph (inputs, processing, outputs) that is drawn,
validated, dry-run, published, scheduled and run.

- `workflows`: the current graph (`nodes`, `edges`), its settings, publication and schedule.
- `workflow_versions`: every save of the graph (the last 50 kept).
- `workflow_runs` and `workflow_run_steps`: each run and each step's status, rows and sample.
- `workflow_node_state`: the watermark an incremental Database step has read up to.
- `workflow_files`: files uploaded for Upload steps.
- `workflow_secrets`: API-step tokens and passwords, encrypted; nodes point at them with `secret_ref`.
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
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

WORKFLOW_STATUSES = ("draft", "ready", "paused")
RUN_TRIGGERS = ("manual", "schedule", "api", "retry", "ai")
RUN_STATUSES = ("queued", "running", "succeeded", "failed", "cancelling", "cancelled", "skipped")
STEP_STATUSES = ("pending", "running", "succeeded", "failed", "skipped")
DEFAULT_RISK = {"items": [], "required": False, "approved": True}
DEFAULT_SETTINGS = {
    "on_failure": None,
    "overlap_policy": "skip",
    "timeout_seconds": 3600,
    "default_node_retries": None,
    "auto_disable_after_failures": 0,
}


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Workflow(OrgScoped, Base):
    """A workflow and its current graph (5.4)."""

    __tablename__ = "workflows"
    __table_args__ = (
        CheckConstraint(_in("status", WORKFLOW_STATUSES), name="status"),
        Index("ix_workflows_org_updated", "organization_id", text("updated_at DESC")),
        Index(
            "ix_workflows_due",
            "next_run_at",
            postgresql_where=text("status = 'ready' AND schedule_cron IS NOT NULL"),
        ),
        # The dependency queries of phases 01, 03 and 04 search the nodes for dataset_id and connection_id.
        Index("ix_workflows_nodes", "nodes", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="draft", server_default="draft")
    paused_reason: Mapped[str | None] = mapped_column(Text)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    published_at: Mapped[datetime | None]
    published_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    published_version: Mapped[int | None] = mapped_column(Integer)
    risk: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: dict(DEFAULT_RISK),
        server_default=text("""'{"items": [], "required": false, "approved": true}'"""),
    )
    max_retries: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    retry_interval_seconds: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    schedule_cron: Mapped[str | None] = mapped_column(String(120))
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    next_run_at: Mapped[datetime | None]
    last_run_at: Mapped[datetime | None]
    last_run_status: Mapped[str | None] = mapped_column(String(16))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    nodes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    edges: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    # overlap_policy, timeout_seconds, default_node_retries, auto_disable_after_failures, on_failure; the rest of
    # the reply's `settings` is built from the columns.
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: dict(DEFAULT_SETTINGS),
        server_default=text(
            """'{"on_failure": null, "overlap_policy": "skip", "timeout_seconds": 3600, """
            """"default_node_retries": null, "auto_disable_after_failures": 0}'"""
        ),
    )
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class WorkflowVersion(OrgScoped, Base):
    """One saved graph (5.5)."""

    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "version", name="uq_workflow_versions_version"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    workflow_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("workflows.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    nodes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    edges: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class WorkflowRun(OrgScoped, Base):
    """One run, dry run or retry (5.6). "Run #n" is `number`, counted per workflow."""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        CheckConstraint(_in("trigger", RUN_TRIGGERS), name="trigger"),
        CheckConstraint(_in("status", RUN_STATUSES), name="status"),
        UniqueConstraint("workflow_id", "number", name="uq_workflow_runs_number"),
        Index("ix_workflow_runs_workflow", "workflow_id", text("id DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    workflow_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("workflows.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    trigger: Mapped[str] = mapped_column(String(16))
    is_dry_run: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    skip_reason: Mapped[str | None] = mapped_column(String(40))
    attempt: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    retry_of_run_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("workflow_runs.id", ondelete="SET NULL"))
    run_as_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    started_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    queued_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    rows_written: Mapped[int | None] = mapped_column(BigInteger)
    error: Mapped[str | None] = mapped_column(Text)
    celery_task_id: Mapped[str | None] = mapped_column(String(64))


class WorkflowRunStep(OrgScoped, Base):
    """One step of a run (5.7). `sample` (first 100 rows) is kept for dry runs and failed steps only."""

    __tablename__ = "workflow_run_steps"
    __table_args__ = (
        CheckConstraint(_in("status", STEP_STATUSES), name="status"),
        Index("ix_workflow_run_steps_run", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("workflow_runs.id", ondelete="CASCADE"))
    node_id: Mapped[str] = mapped_column(String(32))
    node_name: Mapped[str] = mapped_column(String(120))
    node_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    skip_reason: Mapped[str | None] = mapped_column(String(80))
    rows_in: Mapped[int | None] = mapped_column(BigInteger)
    rows_out: Mapped[int | None] = mapped_column(BigInteger)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    sample: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # {"columns": [...], "rows": [[...]]}
    python_job_id: Mapped[str | None] = mapped_column(String(24))  # a python_lab_jobs id (phase 11), no FK


class WorkflowNodeState(OrgScoped, Base):
    """How far an incremental Database step has read (5.8). Written only when its run succeeds."""

    __tablename__ = "workflow_node_state"

    workflow_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workflows.id", ondelete="CASCADE"), primary_key=True
    )
    node_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    watermark_value: Mapped[str | None] = mapped_column(Text)
    watermark_type: Mapped[str | None] = mapped_column(String(16))
    updated_by_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("workflow_runs.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = updated_at_column()


class WorkflowFile(OrgScoped, Base):
    """A file uploaded for an Upload step (5.9), stored under `workflows/{organization_id}/{workflow_id}/`."""

    __tablename__ = "workflow_files"
    __table_args__ = (Index("ix_workflow_files_workflow", "workflow_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    workflow_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("workflows.id", ondelete="CASCADE"))
    node_id: Mapped[str] = mapped_column(String(32))
    file_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class WorkflowSecret(OrgScoped, Base):
    """An API step's token or password (5.10), sealed with the workspace data key. Never returned by the API."""

    __tablename__ = "workflow_secrets"
    __table_args__ = (UniqueConstraint("workflow_id", "node_id", "name", name="uq_workflow_secrets_name"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    workflow_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("workflows.id", ondelete="CASCADE"))
    node_id: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(32))  # bearer_token, api_key, basic_password
    value_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    updated_at: Mapped[datetime] = updated_at_column()
