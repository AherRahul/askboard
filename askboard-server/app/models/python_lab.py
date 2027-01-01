"""Python Lab (plan 11 section 5): runtime environments, jobs and their log lines, the outputs (artifacts) a job
made, and saved scripts with their versions.

- `python_lab_environments`: a pinned Python and package set plus resource limits; one "Default" per workspace.
- `python_lab_jobs`: one run of a script in the sandbox. Ids are `job_` + 16 hex characters.
- `python_lab_job_logs`: stdout and stderr, one row per line, numbered by `seq`.
- `python_lab_artifacts`: each `lab.output(...)`, stored as a file (Parquet, PNG, JSON or text) for 30 days.
- `python_lab_scripts` and `python_lab_script_versions`: saved scripts; every save of an existing one is a version.
"""

from __future__ import annotations

import secrets
import uuid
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
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

ENVIRONMENT_STATUSES = ("building", "ready", "failed")
JOB_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
JOB_SOURCES = ("lab", "workflow", "insight_ai")
ARTIFACT_KINDS = ("dataframe", "image", "plotly", "text", "json")
LOG_STREAMS = ("stdout", "stderr")

DEFAULT_ENVIRONMENT_NAME = "Default"
DEFAULT_ENVIRONMENT_DESCRIPTION = "Used by every run that doesn't name another environment."
# The Default environment's limits (6.2). The workspace guardrails cap timeout and memory below these.
DEFAULT_RESOURCE_LIMITS: dict[str, Any] = {"cpu": 1.0, "memory_mb": 512, "timeout_seconds": 600, "max_output_mb": 200}


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def new_job_id() -> str:
    """`job_` + 16 hex characters (`job_38470117fce14cca`)."""
    return f"job_{secrets.token_hex(8)}"


class PythonLabEnvironment(OrgScoped, Base):
    """A runtime environment (5.1). `packages` empty means the base image's package set."""

    __tablename__ = "python_lab_environments"
    __table_args__ = (
        CheckConstraint(_in("status", ENVIRONMENT_STATUSES), name="status"),
        # One default per workspace.
        Index(
            "uq_python_lab_environments_default",
            "organization_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
        Index("uq_python_lab_environments_name", "organization_id", func.lower(text("name")), unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    python_version: Mapped[str] = mapped_column(String(10), default="3.12", server_default="3.12")
    packages: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    resource_limits: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: dict(DEFAULT_RESOURCE_LIMITS),
        server_default=text("""'{"cpu": 1.0, "memory_mb": 512, "timeout_seconds": 600, "max_output_mb": 200}'"""),
    )
    network_policy: Mapped[str] = mapped_column(String(16), default="none", server_default="none")
    allowed_hosts: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    status: Mapped[str] = mapped_column(String(16), default="ready", server_default="ready")
    image_tag: Mapped[str | None] = mapped_column(String(255))
    build_log: Mapped[str | None] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    built_at: Mapped[datetime | None]
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class PythonLabScript(OrgScoped, Base):
    """A saved script (5.5); `code`, `inputs` and `environment_id` are the current version's."""

    __tablename__ = "python_lab_scripts"
    __table_args__ = (
        Index("uq_python_lab_scripts_name", "organization_id", func.lower(text("name")), unique=True),
        Index("ix_python_lab_scripts_org_updated", "organization_id", text("updated_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    environment_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("python_lab_environments.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(Text)
    inputs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class PythonLabScriptVersion(OrgScoped, Base):
    """One saved version of a script (5.6)."""

    __tablename__ = "python_lab_script_versions"
    __table_args__ = (UniqueConstraint("script_id", "version", name="uq_python_lab_script_versions_version"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    script_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("python_lab_scripts.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(Text)
    inputs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    environment_id: Mapped[int | None] = mapped_column(BigInteger)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class PythonLabJob(OrgScoped, Base):
    """One run in the sandbox (5.2)."""

    __tablename__ = "python_lab_jobs"
    __table_args__ = (
        CheckConstraint(_in("status", JOB_STATUSES), name="status"),
        CheckConstraint(_in("source", JOB_SOURCES), name="source"),
        Index("ix_python_lab_jobs_org_user_created", "organization_id", "user_id", text("created_at DESC")),
        # Queue positions and the per-member limit look only at unfinished jobs.
        Index(
            "ix_python_lab_jobs_active",
            "organization_id",
            "created_at",
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(24), primary_key=True, default=new_job_id)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    source: Mapped[str] = mapped_column(String(16), default="lab", server_default="lab")
    script_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("python_lab_scripts.id", ondelete="SET NULL"))
    script_name: Mapped[str | None] = mapped_column(String(255))
    script_version: Mapped[int | None] = mapped_column(Integer)
    environment_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("python_lab_environments.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(Text)
    inputs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # The limits the run was given (timeout_seconds, memory_mb, cpu, max_output_mb, ...), fixed at submit time.
    limits: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    error_message: Mapped[str | None] = mapped_column(Text)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    artifact_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    resource_usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    cancelled_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    log_bytes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    log_truncated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    celery_task_id: Mapped[str | None] = mapped_column(String(80))
    container_id: Mapped[str | None] = mapped_column(String(80))
    expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class PythonLabJobLog(OrgScoped, Base):
    """One line of a job's output (5.3)."""

    __tablename__ = "python_lab_job_logs"
    __table_args__ = (
        CheckConstraint(_in("stream", LOG_STREAMS), name="stream"),
        UniqueConstraint("job_id", "seq", name="uq_python_lab_job_logs_seq"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(24), ForeignKey("python_lab_jobs.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)
    ts: Mapped[datetime]
    stream: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    cell_id: Mapped[str | None] = mapped_column(String(64))


class PythonLabArtifact(OrgScoped, Base):
    """One output of a job (5.4). The file lives in storage (see app/pylab/storage.py)."""

    __tablename__ = "python_lab_artifacts"
    __table_args__ = (
        CheckConstraint(_in("kind", ARTIFACT_KINDS), name="kind"),
        Index("ix_python_lab_artifacts_job", "job_id", "position"),
        Index("ix_python_lab_artifacts_expires", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[str] = mapped_column(String(24), ForeignKey("python_lab_jobs.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(100))
    mime_type: Mapped[str] = mapped_column(String(100))
    byte_size: Mapped[int] = mapped_column(BigInteger)
    row_count: Mapped[int | None] = mapped_column(BigInteger)
    schema: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    preview: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    storage_path: Mapped[str] = mapped_column(Text)
    contains_pii: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = created_at_column()
    expires_at: Mapped[datetime | None]
