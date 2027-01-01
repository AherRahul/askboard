"""Connections to databases and uploaded files (plan 01 section 5).

- `connections`: one row per database or file a workspace connects to, with its health fields.
- `connection_secrets`: every secret of a connection (password, keys, SECURE EXTRA) as one encrypted
  JSON blob; replies only ever learn which secrets are set (`fields_set`).
- `connection_files`: one row per table a file connection stores as Parquet.
- `connection_tests`: the history of tests, for the health check and support.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column


class Connection(OrgScoped, Base):
    __tablename__ = "connections"
    __table_args__ = (
        # Names are unique per workspace, ignoring case ("Sales" and "sales" clash).
        Index("uq_connections_organization_id_lower_name", "organization_id", func.lower(text("name")), unique=True),
        Index("ix_connections_organization_id", "organization_id"),
        # App connections the every-minute beat may start a sync for (plan 13 section 5.9).
        Index("ix_connections_next_sync_at", "next_sync_at", postgresql_where=text("sync_interval <> 'manual'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    db_type: Mapped[str] = mapped_column(String(32))  # registry key: postgres, csv, ...
    engine: Mapped[str] = mapped_column(String(32))  # driver family: postgresql, mysql, csv, ...
    host: Mapped[str | None] = mapped_column(String(255))
    port: Mapped[int | None] = mapped_column(Integer)  # None = the type's default port
    # Database, Oracle service name or Athena database; for files the original file name.
    database_name: Mapped[str | None] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(255))
    # Type-specific fields that aren't secret (Snowflake account, BigQuery project, Athena region...).
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    tls_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    tls_mode: Mapped[str | None] = mapped_column(String(16))
    file_name: Mapped[str | None] = mapped_column(String(255))
    extra_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))

    status: Mapped[str] = mapped_column(String(16), default="untested", server_default="untested")
    last_test_status: Mapped[str] = mapped_column(String(16), default="never_tested", server_default="never_tested")
    last_tested_at: Mapped[datetime | None]
    last_test_error: Mapped[str | None] = mapped_column(Text)
    last_test_warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    read_only_verified: Mapped[bool | None]
    server_version: Mapped[str | None] = mapped_column(String(64))
    # Failed tests in a row, so the health check knows when a connection keeps failing (4.2).
    failures_in_row: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    # Bumped whenever how to connect changes, so pooled engines and cached metadata are dropped (4.9).
    config_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    metadata_sync_job_id: Mapped[str | None] = mapped_column(String(64))
    # App connections only (plan 13 sections 4.11 and 5.9): how often the copy is updated ('5m' ... '1d', 'manual'),
    # when the next update is due, how the last one went, and what the copy holds.
    sync_interval: Mapped[str | None] = mapped_column(String(10))
    next_sync_at: Mapped[datetime | None]
    last_synced_at: Mapped[datetime | None]
    last_sync_status: Mapped[str | None] = mapped_column(String(10))  # running, success, failed
    last_sync_error: Mapped[str | None] = mapped_column(Text)
    table_count: Mapped[int | None] = mapped_column(Integer)
    row_count: Mapped[int | None] = mapped_column(BigInteger)

    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))


class ConnectionSecret(OrgScoped, Base):
    __tablename__ = "connection_secrets"

    connection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("connections.id", ondelete="CASCADE"), primary_key=True
    )
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger)
    data_key_version: Mapped[int | None] = mapped_column(SmallInteger)  # NULL: sealed by the key ring directly
    fields_set: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=text("'{}'"))
    updated_at: Mapped[datetime] = updated_at_column()


class ConnectionFile(OrgScoped, Base):
    __tablename__ = "connection_files"
    __table_args__ = (Index("ix_connection_files_connection_id", "connection_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    table_name: Mapped[str] = mapped_column(String(255))
    source_sheet: Mapped[str | None] = mapped_column(String(255))  # Excel sheet or SQLite table
    storage_key: Mapped[str] = mapped_column(String(1024))  # path under the storage root
    row_count: Mapped[int] = mapped_column(BigInteger)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    columns: Mapped[list[dict[str, str]]] = mapped_column(JSONB)  # [{name, type}] as DuckDB reports them
    source_file_name: Mapped[str] = mapped_column(String(255))
    source_size_bytes: Mapped[int] = mapped_column(BigInteger)
    source_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at_column()
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))


class ConnectionTest(OrgScoped, Base):
    __tablename__ = "connection_tests"
    __table_args__ = (Index("ix_connection_tests_connection_id_created_at", "connection_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    connection_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    config_fingerprint: Mapped[str] = mapped_column(String(64))
    trigger: Mapped[str] = mapped_column(String(16))  # form, manual, health
    status: Mapped[str] = mapped_column(String(16))  # success, failed
    failed_step: Mapped[str | None] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    server_version: Mapped[str | None] = mapped_column(String(64))
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_column()
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
