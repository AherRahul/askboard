"""Datasets (plan 03 section 5).

- `datasets`: a table or a SQL query named once, so every chart, dashboard, alert and AI answer reads the
  same definition. Direct-query datasets read the connection each time; imported ones read their current
  Parquet snapshot (`current_import_id`) with DuckDB.
- `dataset_columns`: one row per column, in source order (`position`), with its documentation, type and
  semantic flags. Calculated columns are rows too (`is_calculated`, `expression` holds the formula).
- `dataset_metrics`: named aggregations ("Power BI style" formulas) charts can use by key.
- `dataset_imports`: one row per import run: its strategy, where its Parquet parts are, row and byte counts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, Integer, String, Text, false, func, text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

JSON_LIST = text("'[]'::jsonb")
JSON_OBJECT = text("'{}'::jsonb")


class Dataset(OrgScoped, Base):
    __tablename__ = "datasets"
    __table_args__ = (
        # A dataset name is unique in its workspace, ignoring case (plan 4.2 step 2).
        Index("uq_datasets_organization_id_lower_name", "organization_id", func.lower(text("name")), unique=True),
        Index("ix_datasets_organization_id_updated_at", "organization_id", "updated_at"),
        Index("ix_datasets_organization_id_connection_id", "organization_id", "connection_id"),
        # "Search datasets..." matches name and description (a trigram index keeps "contains" fast).
        Index(
            "ix_datasets_name_description_trgm",
            "name",
            "description",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops", "description": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    connection_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="SET NULL"))
    source_type: Mapped[str] = mapped_column(String(16))  # table, sql, python
    schema_name: Mapped[str | None] = mapped_column(String(255))
    table_name: Mapped[str | None] = mapped_column(String(255))
    sql_text: Mapped[str | None] = mapped_column(Text)
    query_mode: Mapped[str] = mapped_column(String(16), default="direct_query", server_default="direct_query")
    refresh_schedule: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    schedule: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    next_refresh_at: Mapped[datetime | None]
    last_refreshed_at: Mapped[datetime | None]
    cache_timeout: Mapped[int | None] = mapped_column(Integer)  # None = inherit the workspace's freshness
    import_incremental_key: Mapped[str | None] = mapped_column(String(255))
    import_key_columns: Mapped[list[str] | None] = mapped_column(JSONB)
    import_partition_column: Mapped[str | None] = mapped_column(String(255))
    current_import_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("dataset_imports.id", ondelete="SET NULL", use_alter=True)
    )
    # Copied from the latest import, so lists don't need a join.
    import_status: Mapped[str | None] = mapped_column(String(16))
    import_error: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime | None]
    imported_row_count: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    imported_bytes: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    import_schema_drift: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    python_artifact_id: Mapped[str | None] = mapped_column(String(64))
    python_script_id: Mapped[int | None] = mapped_column(BigInteger)
    extra_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    default_url: Mapped[str | None] = mapped_column(Text)
    autocomplete_filters: Mapped[bool] = mapped_column(default=False, server_default=false())
    autocomplete_query_predicate: Mapped[str | None] = mapped_column(Text)
    hours_offset: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    template_params: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    normalize_columns: Mapped[bool] = mapped_column(default=False, server_default=false())
    always_filter_main_datetime: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Bumped on every source or column change: part of the result cache key, so old answers are dropped.
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class DatasetColumn(OrgScoped, Base):
    __tablename__ = "dataset_columns"
    __table_args__ = (Index("uq_dataset_columns_dataset_id_column_name", "dataset_id", "column_name", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="CASCADE"))
    column_name: Mapped[str] = mapped_column(String(255))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    data_type: Mapped[str] = mapped_column(String(64), default="object", server_default="object")
    source_data_type: Mapped[str | None] = mapped_column(String(64))
    is_nullable: Mapped[bool] = mapped_column(default=True, server_default=true())
    is_calculated: Mapped[bool] = mapped_column(default=False, server_default=false())
    expression: Mapped[str | None] = mapped_column(Text)
    is_dimension: Mapped[bool] = mapped_column(default=False, server_default=false())
    is_temporal: Mapped[bool] = mapped_column(default=False, server_default=false())
    is_filterable: Mapped[bool] = mapped_column(default=True, server_default=true())
    is_categorical: Mapped[bool] = mapped_column(default=False, server_default=false())
    is_pii: Mapped[bool] = mapped_column(default=False, server_default=false())
    pii_type: Mapped[str | None] = mapped_column(String(32))
    default_datetime: Mapped[bool | None]
    # A money column's currency: one code for every row, or the name of the column holding each row's code. Only
    # tagged columns are converted into the currency a chart shows (app/fx/convert.py).
    currency_code: Mapped[str | None] = mapped_column(String(3))
    currency_column: Mapped[str | None] = mapped_column(String(255))
    label: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    distinct_count: Mapped[int | None] = mapped_column(BigInteger)
    null_count: Mapped[int | None] = mapped_column(BigInteger)
    sample_values: Mapped[list[Any] | None] = mapped_column(JSONB)
    stats_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class DatasetMetric(OrgScoped, Base):
    __tablename__ = "dataset_metrics"
    __table_args__ = (Index("uq_dataset_metrics_dataset_id_metric_name", "dataset_id", "metric_name", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="CASCADE"))
    metric_name: Mapped[str] = mapped_column(String(63))
    label: Mapped[str] = mapped_column(String(255))
    expression: Mapped[str] = mapped_column(Text)
    metric_type: Mapped[str] = mapped_column(String(32), default="custom", server_default="custom")
    description: Mapped[str | None] = mapped_column(Text)
    format_pattern: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class DatasetImport(OrgScoped, Base):
    __tablename__ = "dataset_imports"
    __table_args__ = (Index("ix_dataset_imports_dataset_id_created_at", "dataset_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    trigger: Mapped[str] = mapped_column(String(16))  # create, manual, schedule, mode_change, python
    strategy: Mapped[str] = mapped_column(String(16), default="full", server_default="full")  # full, incremental, merge
    storage_path: Mapped[str | None] = mapped_column(Text)  # the version folder, relative to the storage root
    parts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    high_water_mark: Mapped[str | None] = mapped_column(Text)  # JSON: the largest incremental key value
    row_count: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    rows_added: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    byte_size: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    schema: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    schema_drift: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=JSON_LIST)
    error: Mapped[str | None] = mapped_column(Text)
    celery_task_id: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
