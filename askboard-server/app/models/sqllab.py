"""SQL Lab's tables (plan 02 section 5).

- `query_jobs`: the generic background job. SQL Lab's runs (`kind = "query"`) and "Download all"
  (`kind = "export"`) are the first kinds; later phases add imports and Python Lab runs.
- `query_history`: one row per SQL Lab run attempt, refused ones included. Names are copied in, so a row
  still reads the same after the person leaves or the connection is deleted.
- `saved_queries`: SQL kept under a name, with its database and schema.
- `sql_links`: what Share hands out: a key that opens the same SQL, connection and schema.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, Integer, String, Text, false, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

JSON_LIST = text("'[]'::jsonb")


class QueryJob(OrgScoped, Base):
    __tablename__ = "query_jobs"
    __table_args__ = (
        Index("ix_query_jobs_organization_id_user_id_created_at", "organization_id", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "q_" + 32 hex characters
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))  # query, export
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    connection_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="SET NULL"))
    schema_name: Mapped[str | None] = mapped_column(String(255))
    sql_text: Mapped[str] = mapped_column(Text)
    fetch_size: Mapped[int] = mapped_column(Integer, default=500, server_default="500")
    offset: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cache_seconds: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    columns: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    row_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    has_more: Mapped[bool] = mapped_column(default=False, server_default=false())
    logs: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The page was cut by the workspace's Maximum Row Return Limit (query) / the export maximum (export).
    limited_by_workspace: Mapped[bool] = mapped_column(default=False, server_default=false())
    truncated: Mapped[bool] = mapped_column(default=False, server_default=false())
    result_key: Mapped[str | None] = mapped_column(String(255))  # Redis key (query) or storage path (export)
    history_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("query_history.id", ondelete="SET NULL"))
    celery_task_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class QueryHistory(OrgScoped, Base):
    __tablename__ = "query_history"
    __table_args__ = (
        Index("ix_query_history_organization_id_created_at", "organization_id", "created_at"),
        Index("ix_query_history_organization_id_user_id_created_at", "organization_id", "user_id", "created_at"),
        Index("ix_query_history_organization_id_status_created_at", "organization_id", "status", "created_at"),
        # Search on the SQL (plan 5.2): a trigram index, so "contains" stays fast on long histories.
        Index(
            "ix_query_history_sql_text_trgm",
            "sql_text",
            postgresql_using="gin",
            postgresql_ops={"sql_text": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    user_name: Mapped[str] = mapped_column(String(255), default="", server_default="")
    user_email: Mapped[str] = mapped_column(String(255), default="", server_default="")
    connection_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="SET NULL"))
    connection_name: Mapped[str] = mapped_column(String(255), default="", server_default="")
    schema_name: Mapped[str | None] = mapped_column(String(255))
    sql_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))  # running, success, failed, rejected, stopped
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    row_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32), default="sql_lab", server_default="sql_lab")
    created_at: Mapped[datetime] = created_at_column()
    finished_at: Mapped[datetime | None]


class SavedQuery(OrgScoped, Base):
    __tablename__ = "saved_queries"
    __table_args__ = (
        # One name per person (plan 5.3), ignoring case.
        Index(
            "uq_saved_queries_organization_id_created_by_lower_name",
            "organization_id",
            "created_by",
            func.lower(text("name")),
            unique=True,
        ),
        Index("ix_saved_queries_organization_id_updated_at", "organization_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    schema_name: Mapped[str | None] = mapped_column(String(255))
    sql_text: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class SqlLink(OrgScoped, Base):
    __tablename__ = "sql_links"

    key: Mapped[str] = mapped_column(String(22), primary_key=True)
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    schema_name: Mapped[str | None] = mapped_column(String(255))
    sql_text: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
