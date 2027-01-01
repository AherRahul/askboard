"""Datasets: datasets, their columns, metrics and imports (plan 03 section 5).

Revision ID: 0005_datasets
Revises: 0004_sql_lab
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0005_datasets"
down_revision = "0004_sql_lab"
branch_labels = None
depends_on = None

JSON_LIST = sa.text("'[]'::jsonb")
JSON_OBJECT = sa.text("'{}'::jsonb")
FALSE = sa.text("false")
TRUE = sa.text("true")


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


def _jsonb(name: str, default: sa.TextClause | None = None, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.JSONB(astext_type=sa.Text()), server_default=default, nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("connection_id", sa.BigInteger(), nullable=True),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("schema_name", sa.String(length=255), nullable=True),
        sa.Column("table_name", sa.String(length=255), nullable=True),
        sa.Column("sql_text", sa.Text(), nullable=True),
        sa.Column("query_mode", sa.String(length=16), server_default="direct_query", nullable=False),
        sa.Column("refresh_schedule", sa.String(length=16), server_default="manual", nullable=False),
        _jsonb("schedule", JSON_OBJECT),
        _ts("next_refresh_at", nullable=True),
        _ts("last_refreshed_at", nullable=True),
        sa.Column("cache_timeout", sa.Integer(), nullable=True),
        sa.Column("import_incremental_key", sa.String(length=255), nullable=True),
        _jsonb("import_key_columns", nullable=True),
        sa.Column("import_partition_column", sa.String(length=255), nullable=True),
        sa.Column("current_import_id", sa.BigInteger(), nullable=True),
        sa.Column("import_status", sa.String(length=16), nullable=True),
        sa.Column("import_error", sa.Text(), nullable=True),
        _ts("imported_at", nullable=True),
        sa.Column("imported_row_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("imported_bytes", sa.BigInteger(), server_default="0", nullable=False),
        _jsonb("import_schema_drift", JSON_LIST),
        sa.Column("python_artifact_id", sa.String(length=64), nullable=True),
        sa.Column("python_script_id", sa.BigInteger(), nullable=True),
        _jsonb("extra_json", JSON_OBJECT),
        sa.Column("default_url", sa.Text(), nullable=True),
        sa.Column("autocomplete_filters", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("autocomplete_query_predicate", sa.Text(), nullable=True),
        sa.Column("hours_offset", sa.Integer(), server_default="0", nullable=False),
        _jsonb("template_params", nullable=True),
        sa.Column("normalize_columns", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("always_filter_main_datetime", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        _fk("datasets", "organization_id", "organizations.id", "CASCADE"),
        _fk("datasets", "connection_id", "connections.id", "SET NULL"),
        _fk("datasets", "created_by", "users.id", "SET NULL"),
        _fk("datasets", "updated_by", "users.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datasets")),
    )
    op.create_index(
        "uq_datasets_organization_id_lower_name", "datasets", ["organization_id", sa.text("lower(name)")], unique=True
    )
    op.create_index("ix_datasets_organization_id_updated_at", "datasets", ["organization_id", "updated_at"])
    op.create_index("ix_datasets_organization_id_connection_id", "datasets", ["organization_id", "connection_id"])
    op.create_index(
        "ix_datasets_name_description_trgm",
        "datasets",
        ["name", "description"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops", "description": "gin_trgm_ops"},
    )

    op.create_table(
        "dataset_imports",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("trigger", sa.String(length=16), nullable=False),
        sa.Column("strategy", sa.String(length=16), server_default="full", nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=True),
        _jsonb("parts", JSON_LIST),
        sa.Column("high_water_mark", sa.Text(), nullable=True),
        sa.Column("row_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("rows_added", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("byte_size", sa.BigInteger(), server_default="0", nullable=False),
        _jsonb("schema", JSON_LIST),
        _jsonb("schema_drift", JSON_LIST),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _ts("created_at", default_now=True),
        _ts("started_at", nullable=True),
        _ts("finished_at", nullable=True),
        _fk("dataset_imports", "organization_id", "organizations.id", "CASCADE"),
        _fk("dataset_imports", "dataset_id", "datasets.id", "CASCADE"),
        _fk("dataset_imports", "created_by", "users.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_imports")),
    )
    op.create_index("ix_dataset_imports_dataset_id_created_at", "dataset_imports", ["dataset_id", "created_at"])
    # The snapshot charts read; added after both tables exist (the two tables point at each other).
    op.create_foreign_key(
        op.f("fk_datasets_current_import_id_dataset_imports"),
        "datasets",
        "dataset_imports",
        ["current_import_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "dataset_columns",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("column_name", sa.String(length=255), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("data_type", sa.String(length=64), server_default="object", nullable=False),
        sa.Column("source_data_type", sa.String(length=64), nullable=True),
        sa.Column("is_nullable", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.Column("is_calculated", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("expression", sa.Text(), nullable=True),
        sa.Column("is_dimension", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("is_temporal", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("is_filterable", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.Column("is_categorical", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("is_pii", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("pii_type", sa.String(length=32), nullable=True),
        sa.Column("default_datetime", sa.Boolean(), nullable=True),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("distinct_count", sa.BigInteger(), nullable=True),
        sa.Column("null_count", sa.BigInteger(), nullable=True),
        _jsonb("sample_values", nullable=True),
        _jsonb("stats_json", nullable=True),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        _fk("dataset_columns", "organization_id", "organizations.id", "CASCADE"),
        _fk("dataset_columns", "dataset_id", "datasets.id", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_columns")),
    )
    op.create_index(
        "uq_dataset_columns_dataset_id_column_name", "dataset_columns", ["dataset_id", "column_name"], unique=True
    )

    op.create_table(
        "dataset_metrics",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("metric_name", sa.String(length=63), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("expression", sa.Text(), nullable=False),
        sa.Column("metric_type", sa.String(length=32), server_default="custom", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("format_pattern", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        _fk("dataset_metrics", "organization_id", "organizations.id", "CASCADE"),
        _fk("dataset_metrics", "dataset_id", "datasets.id", "CASCADE"),
        _fk("dataset_metrics", "created_by", "users.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_metrics")),
    )
    op.create_index(
        "uq_dataset_metrics_dataset_id_metric_name", "dataset_metrics", ["dataset_id", "metric_name"], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_dataset_metrics_dataset_id_metric_name", table_name="dataset_metrics")
    op.drop_table("dataset_metrics")
    op.drop_index("uq_dataset_columns_dataset_id_column_name", table_name="dataset_columns")
    op.drop_table("dataset_columns")
    op.drop_constraint(op.f("fk_datasets_current_import_id_dataset_imports"), "datasets", type_="foreignkey")
    op.drop_index("ix_dataset_imports_dataset_id_created_at", table_name="dataset_imports")
    op.drop_table("dataset_imports")
    op.drop_index("ix_datasets_name_description_trgm", table_name="datasets")
    op.drop_index("ix_datasets_organization_id_connection_id", table_name="datasets")
    op.drop_index("ix_datasets_organization_id_updated_at", table_name="datasets")
    op.drop_index("uq_datasets_organization_id_lower_name", table_name="datasets")
    op.drop_table("datasets")
