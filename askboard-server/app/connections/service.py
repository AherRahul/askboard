"""Connections: the rules behind the API (plan 01 sections 4.2 to 4.13).

Every function takes a database session already scoped to the workspace (phase 00's org scoping), so a
connection id from another workspace is simply not found.
"""

from __future__ import annotations

import logging
import secrets as token_bytes
import shutil
from collections.abc import Callable
from datetime import datetime
from typing import IO, Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.connections import engines, files, metadata, registry, tester
from app.connections import secrets as secret_store
from app.connections.config import (
    NAME_TAKEN,
    ConnConfig,
    FormErrors,
    StoredTable,
    fingerprint,
    json_object,
    parse_extra,
    parse_form,
    parse_metadata,
    table_name_for,
)
from app.connections.schemas import (
    ConnectionDetail,
    ConnectionOut,
    ConnectionSyncState,
    CutShortTable,
    StoredTableOut,
    TallyProgramState,
    TestResultOut,
    TestStep,
)
from app.core import clock
from app.core.envelope import REQUIRED, ApiError, not_found
from app.core.redis import get_redis
from app.models import Connection, ConnectionFile, ConnectionSync, ConnectionTest
from app.plans import service as plans
from app.services.workspace import forget_stats, register_count

log = logging.getLogger(__name__)

TEST_TOKEN_SECONDS = 10 * 60
FAILURES_BEFORE_ERROR = 3

# --- Hooks for later phases -------------------------------------------------------------------------
# Phase 03 registers how many datasets use each connection, and phase 02 the saved queries, so the list's
# DATASETS column, the delete check and "Delete anyway" all see them. Until then both are empty.

DependencyCounter = Callable[[Session, list[int]], dict[int, list[tuple[int, str]]]]
DATASET_SOURCE: list[DependencyCounter] = []
SAVED_QUERY_SOURCE: list[DependencyCounter] = []
# Called with (db, connection_id) before a forced delete, to detach datasets and drop saved queries.
ON_DELETE: list[Callable[[Session, int], None]] = []
# Called with (db, connection) after a file connection's data was replaced (4.10): phase 03 syncs the datasets
# on it, or marks the ones the new columns would break.
ON_REPLACED: list[Callable[[Session, Connection], None]] = []


def _dependents(sources: list[DependencyCounter], db: Session, ids: list[int]) -> dict[int, list[tuple[int, str]]]:
    found: dict[int, list[tuple[int, str]]] = {}
    for source in sources:
        for connection_id, items in source(db, ids).items():
            found.setdefault(connection_id, []).extend(items)
    return found


def _count_connections(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Connection)) or 0)


register_count("databases", _count_connections)


# --- Reading ---------------------------------------------------------------------------------------------


def get_row(db: Session, connection_id: int) -> Connection:
    row = db.get(Connection, connection_id) if connection_id > 0 else None
    # db.get skips the org scope when the row is already in the session, so check it again.
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


def stored_tables(db: Session, connection_id: int) -> list[ConnectionFile]:
    return list(
        db.scalars(
            select(ConnectionFile).where(ConnectionFile.connection_id == connection_id).order_by(ConnectionFile.id)
        )
    )


def config_from_row(db: Session, row: Connection) -> ConnConfig:
    spec = registry.get_type(row.db_type)
    if spec is None:
        raise ApiError(400, "unknown_type", "This source's type is no longer offered.")
    tables = [
        StoredTable(f.table_name, files.path_of(f.storage_key), list(f.columns), int(f.row_count))
        for f in stored_tables(db, row.id)
    ]
    return ConnConfig(
        spec=spec,
        host=row.host,
        port=row.port,
        database_name=row.database_name if not spec.is_file else None,
        username=row.username,
        options=dict(row.options or {}),
        secrets=secret_store.read(db, row.organization_id, row.id),
        tls_enabled=row.tls_enabled,
        tls_mode=row.tls_mode,
        metadata_json=dict(row.metadata_json or {}),
        extra_json=dict(row.extra_json or {}),
        connection_id=row.id,
        organization_id=row.organization_id,
        config_version=row.config_version,
        file_name=row.file_name,
        tables=tables,
    )


def _kinds(*kinds: str) -> list[str]:
    return [t.db_type for t in registry.TYPES if t.kind in kinds]


# The Servers chip: everything with a database server behind it, MongoDB too (though its data is a synced copy).
SERVER_KINDS = ("server", "warehouse", "query_engine", "analytical", "document_db")

GROUPS: dict[str, Any] = {
    "servers": lambda: Connection.db_type.in_(_kinds(*SERVER_KINDS)),
    "apps_files": lambda: Connection.db_type.in_(_kinds("file", "app")),
    "errors": lambda: Connection.status == "error",
}

SORTS: dict[str, list[Any]] = {
    "name": [func.lower(Connection.name), Connection.id],
    "-name": [func.lower(Connection.name).desc(), Connection.id.desc()],
    "created_at": [Connection.created_at, Connection.id],
    "-created_at": [Connection.created_at.desc(), Connection.id.desc()],
    "-last_tested_at": [Connection.last_tested_at.desc().nulls_last(), func.lower(Connection.name)],
    "-datasets_count": [func.lower(Connection.name)],  # re-sorted in Python once datasets exist
}


def list_rows(
    db: Session,
    *,
    search: str,
    group: str | None,
    sort: str,
    page: int,
    page_size: int,
    limit: ColumnElement[bool] | None = None,
) -> tuple[list[Connection], int]:
    """`limit` is the role-scope clause (app/governance/reach.py) when the person's reach is limited."""
    query = select(Connection)
    if limit is not None:
        query = query.where(limit)
    if group:
        query = query.where(GROUPS[group]())
    text_value = search.strip()
    if text_value:
        like = f"%{text_value}%"
        labels = [t.db_type for t in registry.TYPES if text_value.lower() in t.label.lower()]
        query = query.where(
            or_(Connection.name.ilike(like), Connection.file_name.ilike(like), Connection.db_type.in_(labels))
        )
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = list(db.scalars(query.order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)))
    return rows, total


def _sync_state(
    row: Connection, program: tuple[bool, datetime | None] | None, cut_short: list[CutShortTable] | None = None
) -> ConnectionSyncState | None:
    """Phase 13 (plan 13 3.14): the copy's status line on an app connection's card."""
    spec = registry.get_type(row.db_type)
    if spec is None or not spec.is_app:
        return None
    program_state = None
    if row.db_type == "tallyprime" and (row.options or {}).get("reach") != "direct":
        has_key, seen = program or (False, None)
        program_state = TallyProgramState(has_key=has_key, last_seen_at=seen)
    return ConnectionSyncState(
        interval=row.sync_interval,
        status=row.last_sync_status,
        error=row.last_sync_error,
        synced_at=row.last_synced_at,
        next_at=row.next_sync_at,
        table_count=row.table_count,
        row_count=row.row_count,
        program=program_state,
        cut_short=cut_short or [],
    )


def _program_states(db: Session, rows: list[Connection]) -> dict[int, tuple[bool, datetime | None]]:
    from app.connectors.agent import program_states

    return program_states(db, [r.id for r in rows if r.db_type == "tallyprime"])


def _cut_short(db: Session, rows: list[Connection]) -> dict[int, list[CutShortTable]]:
    """The tables each connection's last successful copy cut short (MongoDB's limits), read from its sync record."""
    ids = [r.id for r in rows if r.last_sync_status == "success" and r.db_type == "mongodb"]
    if not ids:
        return {}
    # The newest successful sync of each (ids only grow), without reading the whole history.
    newest = (
        select(func.max(ConnectionSync.id).label("id"))
        .where(ConnectionSync.connection_id.in_(ids), ConnectionSync.status == "success")
        .group_by(ConnectionSync.connection_id)
        .subquery()
    )
    latest = select(ConnectionSync.connection_id, ConnectionSync.tables).join(newest, ConnectionSync.id == newest.c.id)
    found: dict[int, list[CutShortTable]] = {}
    for connection_id, tables in db.execute(latest):
        notes = [
            CutShortTable(
                table=str(item.get("name")),
                rows=int(item.get("rows") or 0),
                total=item["cut_short"].get("total"),
                reason=str(item["cut_short"].get("reason") or "limit"),
                newest=bool(item["cut_short"].get("newest")),
            )
            for item in tables or []
            if isinstance(item, dict) and isinstance(item.get("cut_short"), dict)
        ]
        if notes:
            found[connection_id] = notes
    return found


def to_out(
    row: Connection,
    fields_set: list[str],
    datasets_count: int,
    program: tuple[bool, datetime | None] | None = None,
    cut_short: list[CutShortTable] | None = None,
) -> ConnectionOut:
    return ConnectionOut(
        id=row.id,
        name=row.name,
        db_type=row.db_type,
        engine=row.engine,
        host=None,
        port=None,
        database_name=None,
        username=None,
        details_hidden=True,
        file_name=row.file_name,
        has_password="password" in fields_set,
        last_tested_at=row.last_tested_at,
        last_test_status=row.last_test_status,
        last_test_error=row.last_test_error,
        read_only_verified=row.read_only_verified,
        last_test_warnings=list(row.last_test_warnings or []),
        status=row.status,
        datasets_count=datasets_count,
        created_at=row.created_at,
        created_by=row.created_by,
        updated_at=row.updated_at,
        sync=_sync_state(row, program, cut_short),
    )


def list_out(db: Session, rows: list[Connection]) -> list[ConnectionOut]:
    ids = [r.id for r in rows]
    names = secret_store.fields_set_for(db, ids)
    datasets = _dependents(DATASET_SOURCE, db, ids)
    programs = _program_states(db, rows)
    cut = _cut_short(db, rows)
    return [
        to_out(r, names.get(r.id, []), len(datasets.get(r.id, [])), programs.get(r.id), cut.get(r.id)) for r in rows
    ]


def detail(db: Session, row: Connection, can_manage: bool) -> ConnectionDetail:
    fields_set = secret_store.fields_set(db, row.id)
    datasets = _dependents(DATASET_SOURCE, db, [row.id]).get(row.id, [])
    cut = _cut_short(db, [row]).get(row.id)
    base = to_out(row, fields_set, len(datasets), _program_states(db, [row]).get(row.id), cut).model_dump()
    if can_manage:
        base.update(
            host=row.host,
            port=row.port,
            database_name=row.database_name,
            username=row.username,
            details_hidden=False,
        )
    tables = stored_tables(db, row.id)
    return ConnectionDetail(
        **base,
        options=dict(row.options or {}) if can_manage else {},
        tls_enabled=row.tls_enabled,
        tls_mode=row.tls_mode,
        extra_json=dict(row.extra_json or {}),
        metadata_json=dict(row.metadata_json or {}),
        secrets_set=[n for n in fields_set if n != secret_store.SECURE_EXTRA] if can_manage else [],
        server_version=row.server_version,
        updated_by=row.updated_by,
        metadata_sync_job_id=row.metadata_sync_job_id,
        tables=[StoredTableOut(name=t.table_name, row_count=t.row_count, columns=list(t.columns)) for t in tables],
    )


# --- Names --------------------------------------------------------------------------------------------------


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    query = select(Connection.id).where(func.lower(Connection.name) == name.lower())
    if exclude_id is not None:
        query = query.where(Connection.id != exclude_id)
    return db.scalar(query) is not None


def _check_name(db: Session, name: str, exclude_id: int | None = None) -> None:
    if _name_taken(db, name, exclude_id):
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})


def copy_name(db: Session, name: str) -> str:
    """ "Orders" -> "Orders (copy)", then "Orders (copy 2)", "Orders (copy 3)"..."""
    candidate = f"{name} (copy)"
    number = 2
    while _name_taken(db, candidate):
        candidate = f"{name} (copy {number})"
        number += 1
    return candidate[:255]


# --- Tests ---------------------------------------------------------------------------------------------------


def _test_key(token: str) -> str:
    return f"conntest:{token}"


def issue_test_token(organization_id: int, cfg: ConnConfig, outcome: tester.Outcome) -> str:
    """A passed form test is remembered for 10 minutes, so Connect or Save can store it as tested."""
    import json

    token = "ct_" + token_bytes.token_urlsafe(24)
    get_redis().setex(
        _test_key(token),
        TEST_TOKEN_SECONDS,
        json.dumps(
            {
                "organization_id": organization_id,
                "fingerprint": fingerprint(cfg),
                "tested_at": clock.now().isoformat(),
                "server_version": outcome.server_version,
                "warnings": outcome.warnings,
                "read_only_verified": outcome.read_only_verified,
            }
        ),
    )
    return token


def _apply_test_token(row: Connection, cfg: ConnConfig, token: Any) -> bool:
    import json

    if not isinstance(token, str) or not token.startswith("ct_"):
        return False
    raw = get_redis().get(_test_key(token))
    if raw is None:
        return False
    saved = json.loads(raw)
    if saved.get("organization_id") != cfg.organization_id or saved.get("fingerprint") != fingerprint(cfg):
        return False
    row.status, row.last_test_status = "connected", "success"
    row.last_tested_at = datetime.fromisoformat(saved["tested_at"])
    row.last_test_error = None
    row.last_test_warnings = list(saved.get("warnings") or [])
    row.read_only_verified = saved.get("read_only_verified")
    row.server_version = saved.get("server_version")
    row.failures_in_row = 0
    return True


def _record(
    db: Session,
    organization_id: int,
    connection_id: int | None,
    cfg: ConnConfig,
    outcome: tester.Outcome,
    trigger: str,
    user_id: int | None,
) -> None:
    db.add(
        ConnectionTest(
            organization_id=organization_id,
            connection_id=connection_id,
            config_fingerprint=fingerprint(cfg),
            trigger=trigger,
            status="success" if outcome.ok else "failed",
            failed_step=outcome.failed_step,
            message=outcome.message,
            warnings=outcome.warnings,
            server_version=outcome.server_version,
            duration_ms=outcome.duration_ms,
            created_by=user_id,
        )
    )


def apply_outcome(row: Connection, outcome: tester.Outcome, trigger: str) -> None:
    """Health fields after a test of a saved connection (plan 4.2)."""
    row.last_tested_at = clock.now()
    if outcome.ok:
        row.status, row.last_test_status = "connected", "success"
        row.last_test_error = None
        row.last_test_warnings = outcome.warnings
        row.read_only_verified = outcome.read_only_verified
        row.server_version = outcome.server_version or row.server_version
        row.failures_in_row = 0
        return
    row.last_test_status = "failed"
    row.last_test_error = outcome.message
    row.failures_in_row = min(row.failures_in_row + 1, 100)
    # A person's test shows the failure at once; the background check waits for three in a row.
    if trigger != "health" or row.failures_in_row >= FAILURES_BEFORE_ERROR:
        row.status = "error"


def result_out(outcome: tester.Outcome, token: str | None, connection: ConnectionOut | None = None) -> TestResultOut:
    return TestResultOut(
        ok=outcome.ok,
        message=outcome.message,
        server_version=outcome.server_version,
        duration_ms=outcome.duration_ms,
        failed_step=outcome.failed_step,
        steps=[TestStep(step=s.step, ok=s.ok, ms=s.ms) for s in outcome.steps],
        warnings=outcome.warnings,
        read_only_verified=outcome.read_only_verified,
        test_token=token,
        connection=connection,
    )


def test_form(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> TestResultOut:
    """POST /connections/test: an unsaved form, or an edit form with `connection_id` (blank secrets kept)."""
    saved_id = body.get("connection_id")
    if saved_id is not None:
        row = get_row(db, int(saved_id))
        _, cfg = parse_form({**body, "db_type": row.db_type}, require_name=False, partial=True)
        saved = config_from_row(db, row)
        cfg.secrets = secret_store.merge(saved.secrets, cfg.secrets)
        _require_secrets(cfg)
        cfg.connection_id, cfg.tables, cfg.file_name = row.id, saved.tables, row.file_name
    else:
        _, cfg = parse_form(body, require_name=False)
    cfg.organization_id = organization_id
    if cfg.spec.is_upload and not cfg.tables:
        raise ApiError(400, "validation_error", "Check the highlighted fields.", {"fields": {"file": "Choose a file."}})
    outcome = tester.run(cfg)
    _record(db, organization_id, None, cfg, outcome, "form", user_id)
    db.commit()
    token = issue_test_token(organization_id, cfg, outcome) if outcome.ok else None
    return result_out(outcome, token)


def test_saved(db: Session, row: Connection, user_id: int | None, trigger: str = "manual") -> tester.Outcome:
    cfg = config_from_row(db, row)
    outcome = tester.run(cfg)
    apply_outcome(row, outcome, trigger)
    _record(db, row.organization_id, row.id, cfg, outcome, trigger, user_id)
    db.commit()
    return outcome


# --- Create and edit --------------------------------------------------------------------------------------------


def _require_secrets(cfg: ConnConfig) -> None:
    """After merging with the saved secrets, every required, visible secret must be there."""
    missing: dict[str, str] = {}
    for f in cfg.spec.secret_fields():
        if not f.required:
            continue
        controller = cfg.spec.field(f.show_when.field) if f.show_when else None
        if f.show_when is not None:
            current = cfg.options.get(f.show_when.field) or (controller.default if controller else None)
            if current not in f.show_when.equals:
                continue
        if not cfg.secrets.get(f.name):
            missing[f.name] = REQUIRED
    if missing:
        raise FormErrors(missing)


def _apply_config(row: Connection, cfg: ConnConfig) -> None:
    row.host, row.port = cfg.host, cfg.port
    row.database_name, row.username = cfg.database_name, cfg.username
    row.options = cfg.options
    row.tls_enabled, row.tls_mode = cfg.tls_enabled, cfg.tls_mode
    row.metadata_json = cfg.metadata_json
    row.extra_json = cfg.extra_json


def _commit_unique(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from exc


def create(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> Connection:
    name, cfg = parse_form(body, require_name=True)
    assert name is not None
    if cfg.spec.is_upload:
        raise ApiError(400, "upload_required", "Upload the file with POST /connections/upload.")
    _check_name(db, name)
    plans.check_limit(db, organization_id, "databases")  # phase 12
    cfg.organization_id = organization_id
    if cfg.spec.is_app:  # phase 13: the copy shows as one schema named after the connection, like a file
        _check_grant(db, cfg, None, user_id)
        cfg.metadata_json = {**cfg.metadata_json, "table_name": table_name_for(name)}
    row = Connection(
        organization_id=organization_id,
        name=name,
        db_type=cfg.db_type,
        engine=cfg.spec.engine,
        created_by=user_id,
        updated_by=user_id,
    )
    _apply_config(row, cfg)
    _apply_test_token(row, cfg, body.get("test_token"))
    if cfg.spec.is_app:
        _apply_app_schedule(row)
    db.add(row)
    db.flush()
    secret_store.write(db, organization_id, row.id, cfg.secrets)
    _commit_unique(db)
    forget_stats(organization_id)
    if cfg.spec.is_app:
        _first_copy(db, row)
    return row


def update(db: Session, row: Connection, user_id: int, body: dict[str, Any]) -> Connection:
    """PATCH: the edit form. Blank secrets keep the saved ones; a change to how to connect bumps the config
    version and resets the status to NOT TESTED, unless the dialog's own test passed (plan 3.20)."""
    saved = config_from_row(db, row)
    name = body.get("name")
    if isinstance(name, str) and name.strip():
        name = name.strip()
        if len(name) > 255:
            raise FormErrors({"name": "Use at most 255 characters."})
        if name.lower() != row.name.lower():
            _check_name(db, name, row.id)
        row.name = name
    elif "name" in body:
        raise FormErrors({"name": REQUIRED})

    if row.db_type in {t.db_type for t in registry.TYPES if t.is_upload}:
        fields: dict[str, str] = {}
        if "metadata_json" in body:
            metadata_json = parse_metadata(body["metadata_json"], fields)
            metadata_json["table_name"] = (row.metadata_json or {}).get("table_name")
            row.metadata_json = metadata_json
        if "extra_json" in body:
            extra = parse_extra(body["extra_json"], fields)
            extra["source_filename"] = (row.extra_json or {}).get("source_filename")
            row.extra_json = extra
        if fields:
            raise FormErrors(fields)
        merged = secret_store.merge(saved.secrets, {secret_store.SECURE_EXTRA: body.get(secret_store.SECURE_EXTRA)})
        secret_store.write(db, row.organization_id, row.id, merged)
        row.updated_by = user_id
        _commit_unique(db)
        return row

    form = {**body, "db_type": row.db_type}
    for key in ("metadata_json", "extra_json"):
        if key not in form:
            form[key] = getattr(row, key)
    _, cfg = parse_form(form, require_name=False, partial=True)
    cfg.secrets = secret_store.merge(saved.secrets, cfg.secrets)
    _require_secrets(cfg)
    cfg.organization_id, cfg.connection_id = row.organization_id, row.id
    if cfg.spec.is_app:  # phase 13: keep the schema name; a new sign-in must be the editor's own
        _check_grant(db, cfg, saved, user_id)
        cfg.metadata_json = {**cfg.metadata_json, "table_name": (row.metadata_json or {}).get("table_name")}
    changed = fingerprint(cfg) != fingerprint(saved)
    new_copy = cfg.spec.is_app and _source_changed(saved, cfg)
    _apply_config(row, cfg)
    secret_store.write(db, row.organization_id, row.id, cfg.secrets)
    if changed:
        row.config_version += 1
        if not _apply_test_token(row, cfg, body.get("test_token")):
            row.status, row.last_test_status = "untested", "never_tested"
            row.last_tested_at, row.last_test_error = None, None
            row.last_test_warnings, row.read_only_verified = [], None
            row.failures_in_row = 0
        engines.forget(row.id)
    if cfg.spec.is_app:
        _apply_app_schedule(row)
    metadata.forget(row.organization_id, row.id)
    row.updated_by = user_id
    _commit_unique(db)
    if new_copy:  # "changing the link, tabs or header row starts a new copy" (plan 13 3.14)
        _first_copy(db, row)
    return row


# --- App connections (phase 13, plan 13 sections 4.10 and 4.11) -----------------------------------------------------


def _check_grant(db: Session, cfg: ConnConfig, saved: ConnConfig | None, user_id: int) -> None:
    """Phase 13 "Your own account": only the person who signed in may use the grant for a connection (4.10)."""
    if cfg.options.get("auth") != "oauth":
        return
    grant_id = cfg.options.get("oauth_grant_id")
    if saved is not None and saved.options.get("oauth_grant_id") == grant_id:
        return  # unchanged on edit: the grant stays with whoever signed in
    from app.connectors import oauth

    oauth.check_use(db, grant_id, registry.OAUTH_PROVIDER.get(cfg.db_type, ""), user_id)


def _source_changed(old: ConnConfig, new: ConnConfig) -> bool:
    """What the copy reads changed (link, tabs, header row, sign-in ...), not only how often."""

    def what(c: ConnConfig) -> Any:
        options = {k: v for k, v in c.options.items() if k != "sync_interval"}
        return (options, c.secrets, c.host, c.port)

    return bool(what(old) != what(new))


def _apply_app_schedule(row: Connection) -> None:
    from app.connectors import sync

    sync.apply_schedule(row)


def _first_copy(db: Session, row: Connection) -> None:
    """The first copy starts as soon as Connect succeeds (3.14); the Tally program sends its own."""
    from app.connectors import sync

    if sync.waits_for_program(row) or plans.jobs_paused(db, row.organization_id):
        return
    try:
        sync.start(db, row, "initial")
    except ApiError:  # one is already running: it reads the new settings when it starts
        db.rollback()


# --- Files ----------------------------------------------------------------------------------------------------------


def _store_tables(
    db: Session, row: Connection, converted: list[files.Converted], received: files.Received, user_id: int
) -> None:
    for table in converted:
        db.add(
            ConnectionFile(
                organization_id=row.organization_id,
                connection_id=row.id,
                table_name=table.table_name,
                source_sheet=table.source_sheet,
                storage_key=files.storage_key(row.organization_id, row.id, table.table_name),
                row_count=table.row_count,
                size_bytes=table.size_bytes,
                columns=table.columns,
                source_file_name=received.name,
                source_size_bytes=received.size,
                source_sha256=received.sha256,
                created_by=user_id,
            )
        )


def create_from_upload(
    db: Session,
    organization_id: int,
    user_id: int,
    *,
    name: str,
    db_type: str,
    stream: IO[bytes],
    file_name: str,
    declared_size: int | None,
    metadata_json: Any,
    extra_json: Any,
    secure_extra: Any,
) -> Connection:
    spec = registry.get_type(db_type)
    if spec is None or not spec.is_upload:
        raise FormErrors({"db_type": "Choose a file type."})
    name = name.strip()
    fields: dict[str, str] = {}
    if not name:
        fields["name"] = REQUIRED
    elif len(name) > 255:
        fields["name"] = "Use at most 255 characters."
    metadata_values = parse_metadata(metadata_json, fields)
    extra_values = parse_extra(extra_json, fields)
    secure: dict[str, Any] = {}
    if secure_extra not in (None, ""):
        secure = json_object(secure_extra, fields, secret_store.SECURE_EXTRA)
    if fields:
        raise FormErrors(fields)
    _check_name(db, name)
    plans.check_limit(db, organization_id, "databases")  # phase 12

    received = files.receive(stream, file_name, spec, declared_size)
    staging = files.new_staging()
    try:
        table = table_name_for(name)
        converted = files.convert(spec, received, table, staging)
        row = Connection(
            organization_id=organization_id,
            name=name,
            db_type=spec.db_type,
            engine=spec.engine,
            database_name=received.name,
            file_name=received.name,
            metadata_json={**metadata_values, "table_name": table},
            extra_json={"source_filename": received.name, **extra_values},
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(row)
        db.flush()
        _store_tables(db, row, converted, received, user_id)
        secret_store.write(db, organization_id, row.id, {secret_store.SECURE_EXTRA: secure})
        files.move_into_place(staging, organization_id, row.id)
        try:
            _commit_unique(db)
        except ApiError:
            files.remove_connection_files(organization_id, row.id)
            raise
    finally:
        received.path.unlink(missing_ok=True)
        shutil.rmtree(staging, ignore_errors=True)
    forget_stats(organization_id)
    return row


def replace_file(
    db: Session, row: Connection, user_id: int, *, stream: IO[bytes], file_name: str, declared_size: int | None
) -> dict[str, Any]:
    spec = registry.get_type(row.db_type)
    if spec is None or not spec.is_upload:
        raise ApiError(400, "not_a_file_connection", "Only file sources take a new file.")
    old_tables = stored_tables(db, row.id)
    # Read before the rows are deleted below: the first table's name and columns for the column check, and
    # each sheet's table, which a sheet in the new workbook keeps (datasets and saved SQL name these tables).
    first_name = old_tables[0].table_name if old_tables else None
    old_columns = old_tables[0].columns if old_tables else []
    keep = {t.source_sheet: t.table_name for t in old_tables if t.source_sheet is not None}
    received = files.receive(stream, file_name, spec, declared_size)
    staging = files.new_staging()
    try:
        table = str((row.metadata_json or {}).get("table_name") or table_name_for(row.name))
        converted = files.convert(spec, received, table, staging, keep=keep)
        for old in old_tables:
            db.delete(old)
        db.flush()
        _store_tables(db, row, converted, received, user_id)
        row.file_name = row.database_name = received.name
        row.extra_json = {**(row.extra_json or {}), "source_filename": received.name}
        row.config_version += 1
        row.status, row.last_test_status = "untested", "never_tested"
        row.last_tested_at, row.last_test_error, row.last_test_warnings = None, None, []
        row.updated_by = user_id
        files.move_into_place(staging, row.organization_id, row.id)
        db.commit()
    finally:
        received.path.unlink(missing_ok=True)
        shutil.rmtree(staging, ignore_errors=True)
    metadata.forget(row.organization_id, row.id)
    for hook in ON_REPLACED:
        try:
            hook(db, row)
        except Exception:  # the file is replaced either way; a dataset that can't be read now is synced later
            log.exception("after replacing the file of connection %s", row.id)
            db.rollback()
    # Compare the old first table with its own replacement, the new table of the same name: an Excel sheet
    # keeps its table but need not be the new workbook's first sheet. When no new table has that name (its
    # sheet is gone), every one of its columns is gone too.
    if first_name is None:
        same: files.Converted | None = converted[0]
    else:
        same = next((c for c in converted if c.table_name == first_name), None)
    return files.column_changes(list(old_columns), same.columns if same is not None else [])


# --- Duplicate and delete ------------------------------------------------------------------------------------------


def duplicate(db: Session, row: Connection, user_id: int) -> Connection:
    plans.check_limit(db, row.organization_id, "databases")  # phase 12
    copy = Connection(
        organization_id=row.organization_id,
        name=copy_name(db, row.name),
        db_type=row.db_type,
        engine=row.engine,
        host=row.host,
        port=row.port,
        database_name=row.database_name,
        username=row.username,
        options=dict(row.options or {}),
        tls_enabled=row.tls_enabled,
        tls_mode=row.tls_mode,
        file_name=row.file_name,
        extra_json=dict(row.extra_json or {}),
        metadata_json=dict(row.metadata_json or {}),
        created_by=user_id,
        updated_by=user_id,
    )
    if row.sync_interval is not None:  # phase 13: an app connection's copy comes along and keeps its schedule
        copy.sync_interval, copy.next_sync_at = row.sync_interval, row.next_sync_at
        copy.last_synced_at = row.last_synced_at
        copy.last_sync_status = None if row.last_sync_status == "running" else row.last_sync_status
        copy.last_sync_error, copy.table_count, copy.row_count = row.last_sync_error, row.table_count, row.row_count
    db.add(copy)
    db.flush()
    secret_store.write(db, row.organization_id, copy.id, secret_store.read(db, row.organization_id, row.id))
    for table in stored_tables(db, row.id):
        db.add(
            ConnectionFile(
                organization_id=row.organization_id,
                connection_id=copy.id,
                table_name=table.table_name,
                source_sheet=table.source_sheet,
                storage_key=files.storage_key(row.organization_id, copy.id, table.table_name),
                row_count=table.row_count,
                size_bytes=table.size_bytes,
                columns=list(table.columns),
                source_file_name=table.source_file_name,
                source_size_bytes=table.source_size_bytes,
                source_sha256=table.source_sha256,
                created_by=user_id,
            )
        )
    files.copy_connection_files(row.organization_id, row.id, copy.id)
    try:
        _commit_unique(db)
    except ApiError:
        files.remove_connection_files(row.organization_id, copy.id)
        raise
    forget_stats(row.organization_id)
    return copy


def dependencies(db: Session, row: Connection) -> dict[str, Any]:
    datasets = _dependents(DATASET_SOURCE, db, [row.id]).get(row.id, [])
    queries = _dependents(SAVED_QUERY_SOURCE, db, [row.id]).get(row.id, [])

    def group(items: list[tuple[int, str]]) -> dict[str, Any]:
        return {"count": len(items), "items": [{"id": i, "name": n} for i, n in items[:5]]}

    return {
        "datasets": group(datasets),
        "saved_queries": group(queries),
        "can_delete": not datasets,
        "can_delete_with_force": True,
    }


def delete(db: Session, row: Connection, force: bool) -> None:
    deps = dependencies(db, row)
    if not deps["can_delete"] and not force:
        count = deps["datasets"]["count"]
        noun = "dataset still reads" if count == 1 else "datasets still read"
        raise ApiError(409, "connection_in_use", f"{count} {noun} from this source.", {"datasets_count": count})
    for hook in ON_DELETE:
        hook(db, row.id)
    organization_id, connection_id = row.organization_id, row.id
    db.delete(row)
    db.commit()
    files.remove_connection_files(organization_id, connection_id)
    metadata.forget(organization_id, connection_id)
    engines.forget(connection_id)
    forget_stats(organization_id)


# --- Health --------------------------------------------------------------------------------------------------------


def health(db: Session, row: Connection) -> list[ConnectionTest]:
    return list(
        db.scalars(
            select(ConnectionTest)
            .where(ConnectionTest.connection_id == row.id)
            .order_by(ConnectionTest.created_at.desc(), ConnectionTest.id.desc())
            .limit(20)
        )
    )


def test_upload(
    db: Session,
    organization_id: int,
    user_id: int,
    *,
    db_type: str,
    stream: IO[bytes],
    file_name: str,
    declared_size: int | None,
) -> TestResultOut:
    """Test a chosen file before it is saved: convert it in a staging folder, read it, throw it away."""
    spec = registry.get_type(db_type)
    if spec is None or not spec.is_upload:
        raise FormErrors({"db_type": "Choose a file type."})
    staging = files.new_staging()
    received: files.Received | None = None
    start = clock.now()
    try:
        received = files.receive(stream, file_name, spec, declared_size)
        converted = files.convert(spec, received, table_name_for(received.name.rsplit(".", 1)[0]), staging)
        cfg = ConnConfig(
            spec=spec,
            organization_id=organization_id,
            file_name=received.name,
            tables=[StoredTable(c.table_name, c.path, c.columns, c.row_count) for c in converted],
        )
        outcome = tester.run(cfg)
    except ApiError as exc:
        if exc.status == 413:
            raise
        elapsed = int((clock.now() - start).total_seconds() * 1000)
        cfg = ConnConfig(spec=spec, organization_id=organization_id, file_name=file_name)
        outcome = tester.Outcome(
            False, exc.message, elapsed, failed_step="file", steps=[tester.StepResult("file", False, elapsed)]
        )
    finally:
        if received is not None:
            received.path.unlink(missing_ok=True)
        shutil.rmtree(staging, ignore_errors=True)
    _record(db, organization_id, None, cfg, outcome, "form", user_id)
    db.commit()
    return result_out(outcome, None)
