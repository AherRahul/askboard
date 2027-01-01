"""Connections, their secrets, stored files and test history (plan 01 section 5).

Revision ID: 0003_connections
Revises: 0002_auth_workspace
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003_connections"
down_revision = "0002_auth_workspace"
branch_labels = None
depends_on = None


def _ts(name: str, nullable: bool = False, default_now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default_now else None,
        nullable=nullable,
    )


def _org_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["organization_id"],
        ["organizations.id"],
        name=op.f(f"fk_{table}_organization_id_organizations"),
        ondelete="CASCADE",
    )


def _user_fk(table: str, column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], ["users.id"], name=op.f(f"fk_{table}_{column}_users"), ondelete="SET NULL")


def _connection_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["connection_id"],
        ["connections.id"],
        name=op.f(f"fk_{table}_connection_id_connections"),
        ondelete="CASCADE",
    )


JSON_OBJECT = sa.text("'{}'::jsonb")
JSON_LIST = sa.text("'[]'::jsonb")


def upgrade() -> None:
    op.create_table(
        "connections",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("db_type", sa.String(length=32), nullable=False),
        sa.Column("engine", sa.String(length=32), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=True),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("database_name", sa.String(length=255), nullable=True),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_OBJECT, nullable=False),
        sa.Column("tls_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("tls_mode", sa.String(length=16), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("extra_json", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_OBJECT, nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_OBJECT, nullable=False),
        sa.Column("status", sa.String(length=16), server_default="untested", nullable=False),
        sa.Column("last_test_status", sa.String(length=16), server_default="never_tested", nullable=False),
        _ts("last_tested_at", nullable=True),
        sa.Column("last_test_error", sa.Text(), nullable=True),
        sa.Column(
            "last_test_warnings", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_LIST, nullable=False
        ),
        sa.Column("read_only_verified", sa.Boolean(), nullable=True),
        sa.Column("server_version", sa.String(length=64), nullable=True),
        sa.Column("failures_in_row", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("config_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("metadata_sync_job_id", sa.String(length=64), nullable=True),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        _org_fk("connections"),
        _user_fk("connections", "created_by"),
        _user_fk("connections", "updated_by"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connections")),
    )
    op.create_index("ix_connections_organization_id", "connections", ["organization_id"], unique=False)
    op.create_index(
        "uq_connections_organization_id_lower_name",
        "connections",
        ["organization_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "connection_secrets",
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("key_version", sa.SmallInteger(), nullable=False),
        sa.Column("fields_set", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        _ts("updated_at", default_now=True),
        _connection_fk("connection_secrets"),
        _org_fk("connection_secrets"),
        sa.PrimaryKeyConstraint("connection_id", name=op.f("pk_connection_secrets")),
    )

    op.create_table(
        "connection_files",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("table_name", sa.String(length=255), nullable=False),
        sa.Column("source_sheet", sa.String(length=255), nullable=True),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column("row_count", sa.BigInteger(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_file_name", sa.String(length=255), nullable=False),
        sa.Column("source_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        _ts("created_at", default_now=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _connection_fk("connection_files"),
        _org_fk("connection_files"),
        _user_fk("connection_files", "created_by"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connection_files")),
    )
    op.create_index("ix_connection_files_connection_id", "connection_files", ["connection_id"], unique=False)

    op.create_table(
        "connection_tests",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=True),
        sa.Column("config_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("trigger", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("failed_step", sa.String(length=16), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_LIST, nullable=False),
        sa.Column("server_version", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        _ts("created_at", default_now=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _connection_fk("connection_tests"),
        _org_fk("connection_tests"),
        _user_fk("connection_tests", "created_by"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connection_tests")),
    )
    op.create_index(
        "ix_connection_tests_connection_id_created_at",
        "connection_tests",
        ["connection_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("connection_tests")
    op.drop_table("connection_files")
    op.drop_table("connection_secrets")
    op.drop_index("uq_connections_organization_id_lower_name", table_name="connections")
    op.drop_index("ix_connections_organization_id", table_name="connections")
    op.drop_table("connections")
