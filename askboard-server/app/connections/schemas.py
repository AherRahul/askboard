"""Reply shapes of the connections API (plan 01 section 6). Field names follow the plan's replies."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.schemas import UtcDatetime


class FieldOption(BaseModel):
    value: str
    label: str


class ShowWhenOut(BaseModel):
    field: str
    equals: list[str]


class TypeFieldOut(BaseModel):
    name: str
    label: str
    kind: str
    required: bool
    width: str
    placeholder: str | None = None
    help: str | None = None
    default: str | None = None
    rows: int | None = None
    options: list[FieldOption] | None = None
    show_when: ShowWhenOut | None = None


class ConnectionTypeOut(BaseModel):
    db_type: str
    label: str
    category: str
    description: str
    family: str
    kind: str
    icon: str
    default_port: int | None
    tls_port: int | None
    tls_modes: list[str]
    tls_default: bool
    shows_tls: bool
    setup: str | None
    fields: list[TypeFieldOut]
    extensions: list[str]
    aliases: list[str]
    offered: bool
    available: bool


class TallyProgramState(BaseModel):
    """Phase 13 (plan 13 3.15): whether the Tally program was downloaded, and when it last sent data."""

    has_key: bool
    last_seen_at: UtcDatetime | None


class CutShortTable(BaseModel):
    """A table the last copy didn't hold in full (MongoDB): it stopped at the most documents one update copies
    (`limit`) or when the update's time ran out (`time`)."""

    table: str
    rows: int  # how many were copied
    total: int | None  # how many the source holds, when it can say
    reason: str  # limit, time
    newest: bool  # the newest documents were kept (a collection read by _id), rather than the first ones


class ConnectionSyncState(BaseModel):
    """Phase 13 (plan 13 3.14 and 5.9): an app connection's copy, for the card's status line."""

    interval: str | None
    status: str | None  # running, success, failed; None before the first sync
    error: str | None
    synced_at: UtcDatetime | None
    next_at: UtcDatetime | None
    table_count: int | None
    row_count: int | None
    program: TallyProgramState | None = None  # TallyPrime through the program only
    # From the last successful copy: the tables it cut short, for a note under the status line.
    cut_short: list[CutShortTable] = []


class ConnectionOut(BaseModel):
    """A list item (6.2). Where data lives (host, port, database, username) is hidden in lists."""

    id: int
    name: str
    db_type: str
    engine: str
    host: str | None
    port: int | None
    database_name: str | None
    username: str | None
    details_hidden: bool
    file_name: str | None
    has_password: bool
    last_tested_at: UtcDatetime | None
    last_test_status: str
    last_test_error: str | None
    read_only_verified: bool | None
    last_test_warnings: list[str]
    status: str
    datasets_count: int
    created_at: UtcDatetime
    created_by: int | None
    updated_at: UtcDatetime
    sync: ConnectionSyncState | None = None  # phase 13: app connections only


class StoredTableOut(BaseModel):
    name: str
    row_count: int
    columns: list[dict[str, str]]


class ConnectionDetail(ConnectionOut):
    """One connection (6.4, 6.5): the list item plus its settings, never a secret."""

    options: dict[str, Any]
    tls_enabled: bool
    tls_mode: str | None
    extra_json: dict[str, Any]
    metadata_json: dict[str, Any]
    secrets_set: list[str]
    server_version: str | None
    updated_by: int | None
    metadata_sync_job_id: str | None
    tables: list[StoredTableOut]


class TestStep(BaseModel):
    step: str
    ok: bool
    ms: int


class TestResultOut(BaseModel):
    ok: bool
    message: str
    server_version: str | None
    duration_ms: int
    failed_step: str | None
    steps: list[TestStep]
    warnings: list[str]
    read_only_verified: bool | None
    test_token: str | None
    connection: ConnectionOut | None = None


class ColumnChanges(BaseModel):
    added: list[str]
    removed: list[str]
    type_changed: list[dict[str, str]]
    breaking: bool


class ReplaceFileOut(BaseModel):
    connection: ConnectionDetail
    column_changes: ColumnChanges


class DependencyItem(BaseModel):
    id: int
    name: str


class DependencyGroup(BaseModel):
    count: int
    items: list[DependencyItem]


class DependenciesOut(BaseModel):
    datasets: DependencyGroup
    saved_queries: DependencyGroup
    can_delete: bool
    can_delete_with_force: bool


class DeletedOut(BaseModel):
    id: int
    deleted: bool


class ColumnOut(BaseModel):
    name: str
    type: str
    nullable: bool
    primary_key: bool
    foreign_key: bool
    default: str | None


class TableOut(BaseModel):
    name: str
    type: str


class HealthEntry(BaseModel):
    created_at: UtcDatetime
    trigger: str
    status: str
    failed_step: str | None
    message: str
    duration_ms: int
