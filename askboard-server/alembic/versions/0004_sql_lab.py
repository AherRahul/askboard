"""SQL Lab: query jobs, query history, saved queries and share links (plan 02 section 5).

Revision ID: 0004_sql_lab
Revises: 0003_connections
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_sql_lab"
down_revision = "0003_connections"
branch_labels = None
depends_on = None

JSON_LIST = sa.text("'[]'::jsonb")


def _ts(name: str, nullable: bool = False, default_now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default_now else None,
        nullable=nullable,
    )


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    target_table = target.split(".")[0]
    return sa.ForeignKeyConstraint(
        [column], [target], name=op.f(f"fk_{table}_{column}_{target_table}"), ondelete=ondelete
    )


def upgrade() -> None:
    # Trigram search on query history's SQL (a trusted extension: the database owner may create it).
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "query_history",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("user_name", sa.String(length=255), server_default="", nullable=False),
        sa.Column("user_email", sa.String(length=255), server_default="", nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=True),
        sa.Column("connection_name", sa.String(length=255), server_default="", nullable=False),
        sa.Column("schema_name", sa.String(length=255), nullable=True),
        sa.Column("sql_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("row_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=32), server_default="sql_lab", nullable=False),
        _ts("created_at", default_now=True),
        _ts("finished_at", nullable=True),
        _fk("query_history", "organization_id", "organizations.id", "CASCADE"),
        _fk("query_history", "user_id", "users.id", "SET NULL"),
        _fk("query_history", "connection_id", "connections.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_query_history")),
    )
    op.create_index("ix_query_history_organization_id_created_at", "query_history", ["organization_id", "created_at"])
    op.create_index(
        "ix_query_history_organization_id_user_id_created_at",
        "query_history",
        ["organization_id", "user_id", "created_at"],
    )
    op.create_index(
        "ix_query_history_organization_id_status_created_at",
        "query_history",
        ["organization_id", "status", "created_at"],
    )
    op.create_index(
        "ix_query_history_sql_text_trgm",
        "query_history",
        ["sql_text"],
        postgresql_using="gin",
        postgresql_ops={"sql_text": "gin_trgm_ops"},
    )

    op.create_table(
        "query_jobs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=True),
        sa.Column("schema_name", sa.String(length=255), nullable=True),
        sa.Column("sql_text", sa.Text(), nullable=False),
        sa.Column("fetch_size", sa.Integer(), server_default="500", nullable=False),
        sa.Column("offset", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cache_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_LIST, nullable=False),
        sa.Column("row_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("has_more", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("logs", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_LIST, nullable=False),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_LIST, nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("limited_by_workspace", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("truncated", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("result_key", sa.String(length=255), nullable=True),
        sa.Column("history_id", sa.BigInteger(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=64), nullable=True),
        _ts("created_at", default_now=True),
        _ts("started_at", nullable=True),
        _ts("finished_at", nullable=True),
        _fk("query_jobs", "organization_id", "organizations.id", "CASCADE"),
        _fk("query_jobs", "user_id", "users.id", "CASCADE"),
        _fk("query_jobs", "connection_id", "connections.id", "SET NULL"),
        _fk("query_jobs", "history_id", "query_history.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_query_jobs")),
    )
    op.create_index(
        "ix_query_jobs_organization_id_user_id_created_at",
        "query_jobs",
        ["organization_id", "user_id", "created_at"],
    )

    op.create_table(
        "saved_queries",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("schema_name", sa.String(length=255), nullable=True),
        sa.Column("sql_text", sa.Text(), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        _fk("saved_queries", "organization_id", "organizations.id", "CASCADE"),
        _fk("saved_queries", "connection_id", "connections.id", "CASCADE"),
        _fk("saved_queries", "created_by", "users.id", "SET NULL"),
        _fk("saved_queries", "updated_by", "users.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_queries")),
    )
    op.create_index(
        "uq_saved_queries_organization_id_created_by_lower_name",
        "saved_queries",
        ["organization_id", "created_by", sa.text("lower(name)")],
        unique=True,
    )
    op.create_index("ix_saved_queries_organization_id_updated_at", "saved_queries", ["organization_id", "updated_at"])

    op.create_table(
        "sql_links",
        sa.Column("key", sa.String(length=22), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("schema_name", sa.String(length=255), nullable=True),
        sa.Column("sql_text", sa.Text(), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _ts("created_at", default_now=True),
        _fk("sql_links", "organization_id", "organizations.id", "CASCADE"),
        _fk("sql_links", "connection_id", "connections.id", "CASCADE"),
        _fk("sql_links", "created_by", "users.id", "SET NULL"),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_sql_links")),
    )


def downgrade() -> None:
    op.drop_table("sql_links")
    op.drop_index("ix_saved_queries_organization_id_updated_at", table_name="saved_queries")
    op.drop_index("uq_saved_queries_organization_id_created_by_lower_name", table_name="saved_queries")
    op.drop_table("saved_queries")
    op.drop_index("ix_query_jobs_organization_id_user_id_created_at", table_name="query_jobs")
    op.drop_table("query_jobs")
    op.drop_index("ix_query_history_sql_text_trgm", table_name="query_history")
    op.drop_index("ix_query_history_organization_id_status_created_at", table_name="query_history")
    op.drop_index("ix_query_history_organization_id_user_id_created_at", table_name="query_history")
    op.drop_index("ix_query_history_organization_id_created_at", table_name="query_history")
    op.drop_table("query_history")
