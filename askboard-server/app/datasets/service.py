"""Datasets: creating, listing, changing, previewing and deleting them (plan 03 sections 4.1 to 4.15).

The routes in `app/api/datasets.py` are thin; the rules live here. Every query runs in a session scoped to
the caller's workspace, so another workspace's dataset is simply not found (404).
"""

from __future__ import annotations

import re
import shutil
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlglot
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

from app.connections import duck, metadata
from app.connections import files as connection_files
from app.connections import service as connections
from app.connections.config import ConnConfig
from app.core import clock
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.data import currencies
from app.datasets import columns as cols
from app.datasets import formula, imports, source, sync
from app.governance.settings import FRESHNESS_SECONDS
from app.models import Chart, Connection, Dataset, DatasetColumn, DatasetImport, DatasetMetric, WorkspaceSetting
from app.plans import service as plans
from app.services.workspace import forget_stats, register_count
from app.sqllab import checker, guardrails, jobs, runner
from app.sqllab.values import json_value

NAME_TAKEN = "A dataset with this name already exists."
ROWS_ONLY = "A dataset needs a query that returns rows, such as a SELECT."
NOT_A_COLUMN = "Pick a column from this table or query."
NO_CONNECTION = "This dataset's source was deleted. Pick another source on the Source tab."
IN_USE_BLOCKED = "Remove this dataset from its automations and access rules first."
IN_USE = "Things are built on this dataset. Delete it with them, or remove them first."
NOT_CALCULATED = "Source columns change when the source does. Sync from source instead."
KEY_RULE = "Start with a lowercase letter, then use only lowercase letters, digits and underscores."
KEY_TAKEN = "Another metric already uses this key."
LABEL_REQUIRED = "Give the metric a label."
REJECTED = "The database rejected the formula: {message}"
BYPASS = "security_policies.bypass"

KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

SAMPLE_TIMEOUT_S = 120
PREVIEW_TIMEOUT_S = 30
CHECK_TIMEOUT_S = 30
MAX_STATEMENT_TIMEOUT_S = 3600
MAX_CHART_ROWS = 1_000_000

# --- Workspace settings and counts --------------------------------------------------------------------------------

# Registered in app/governance/settings.py as an enum (realtime, standard, hourly, daily, always_fresh).
FRESHNESS_KEY = "default_freshness"
DEFAULT_FRESHNESS = FRESHNESS_SECONDS["standard"]

FRESHNESS_LABELS = {0: "Always fresh", 60: "Real-time", 300: "Standard (5 min)", 3600: "Hourly", 86_400: "Daily"}

EXTRA_DEFAULTS: dict[str, Any] = {
    "certification": "draft",
    "preview_row_limit": 100,
    "chart_row_limit": 10_000,
    "query_timeout_seconds": 120,
}
CERTIFICATIONS = ("draft", "certified", "experimental", "deprecated")


def _count_datasets(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Dataset)) or 0)


register_count("datasets", _count_datasets)


def _datasets_by_connection(db: Session, ids: list[int]) -> dict[int, list[tuple[int, str]]]:
    """Phase 01's hook: which datasets read from each connection (the DATASETS column, the delete check)."""
    found: dict[int, list[tuple[int, str]]] = {}
    if not ids:
        return found
    for row in db.execute(
        select(Dataset.connection_id, Dataset.id, Dataset.name).where(Dataset.connection_id.in_(ids))
    ):
        found.setdefault(int(row.connection_id), []).append((int(row.id), str(row.name)))
    return found


connections.DATASET_SOURCE.append(_datasets_by_connection)


def workspace_freshness(db: Session) -> int:
    """The workspace's default answer-cache time in seconds; an unknown stored choice gives Standard."""
    value = db.scalar(select(WorkspaceSetting.value).where(WorkspaceSetting.key == FRESHNESS_KEY))
    return FRESHNESS_SECONDS.get(str(value).strip(), DEFAULT_FRESHNESS) if value is not None else DEFAULT_FRESHNESS


def freshness_label(seconds: int) -> str:
    if seconds in FRESHNESS_LABELS:
        return FRESHNESS_LABELS[seconds]
    if seconds % 3600 == 0:
        return f"Every {seconds // 3600} hours"
    if seconds % 60 == 0:
        return f"{seconds // 60} min"
    return f"{seconds} s"


def freshness(dataset: Dataset, workspace_seconds: int) -> dict[str, Any]:
    """`{seconds, source, label}` (4.11): the dataset's own setting, or the workspace default when it inherits."""
    if dataset.cache_timeout is None:
        inner = freshness_label(workspace_seconds).replace(" (", ", ").rstrip(")")
        return {"seconds": workspace_seconds, "source": "workspace", "label": f"workspace default ({inner})"}
    return {"seconds": dataset.cache_timeout, "source": "dataset", "label": freshness_label(dataset.cache_timeout)}


def extra(dataset: Dataset, key: str) -> Any:
    return (dataset.extra_json or {}).get(key, EXTRA_DEFAULTS.get(key))


def workspace_guardrails(dataset: Dataset) -> guardrails.Guardrails | None:
    """The dataset's workspace guardrails (phase 07, 3.17), read through the session that loaded it."""
    db = object_session(dataset)
    return guardrails.read_for(db, dataset.organization_id) if db is not None else None


def query_timeout(dataset: Dataset) -> int:
    """The dataset's own timeout, never above the workspace's statement timeout (phase 07 guardrails)."""
    try:
        own = max(1, min(MAX_STATEMENT_TIMEOUT_S, int(extra(dataset, "query_timeout_seconds"))))
    except (TypeError, ValueError):
        own = EXTRA_DEFAULTS["query_timeout_seconds"]
    guard = workspace_guardrails(dataset)
    return min(own, guard.timeout_seconds) if guard is not None else own


def preview_limit(dataset: Dataset) -> int:
    try:
        return max(1, min(1000, int(extra(dataset, "preview_row_limit"))))
    except (TypeError, ValueError):
        return EXTRA_DEFAULTS["preview_row_limit"]


def chart_row_limit(dataset: Dataset) -> int:
    """Phase 04 reads at most this many rows per chart (and asks for one more)."""
    try:
        return max(1, min(MAX_CHART_ROWS, int(extra(dataset, "chart_row_limit"))))
    except (TypeError, ValueError):
        return EXTRA_DEFAULTS["chart_row_limit"]


# --- Reading rows -------------------------------------------------------------------------------------------------


def get_row(db: Session, dataset_id: int) -> Dataset:
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise not_found()
    return row


def _config(db: Session, connection_id: int | None) -> tuple[Connection, ConnConfig]:
    if connection_id is None:
        raise ApiError(400, "no_connection", NO_CONNECTION)
    row = connections.get_row(db, connection_id)
    return row, connections.config_from_row(db, row)


def _schema_for(cfg: ConnConfig, schema: str | None) -> str | None:
    """File connections have one schema: their table name (plan 01 4.10)."""
    if cfg.spec.is_file:
        return duck.file_schema(cfg)
    return schema or None


def check_sql(sql: str | None, cfg: ConnConfig) -> str:
    """Phase 02's checks plus the rows-only rule (4.2 step 4); returns the SQL without trailing semicolons."""
    if not sql or not sql.strip():
        raise ApiError(400, "invalid_query", checker.EMPTY)
    try:
        checked = checker.check(sql, cfg)
    except ApiError as err:
        if err.message in (checker.READ_ONLY, checker.NEEDS_CTAS, checker.NEEDS_CVAS):
            raise ApiError(400, "invalid_query", ROWS_ONLY) from err
        raise
    if not checked.reads_only or not isinstance(checked.statement, (exp.Query, exp.Values)):
        raise ApiError(400, "invalid_query", ROWS_ONLY)
    return checked.text


def _check_policy(db: Session, user_id: int, can_bypass: bool, connection_id: int) -> None:
    if not can_bypass and any(covers(db, user_id, connection_id) for covers in jobs.SECURITY_POLICY_COVERS):
        raise ApiError(403, "security_policy_applies", jobs.SECURITY_POLICY)


def read_source(
    cfg: ConnConfig, *, source_type: str, schema: str | None, table: str | None, sql: str | None, timeout_s: int
) -> cols.Sample:
    """The source's columns from a 1,000-row sample (4.2 step 6). Database errors are 400 `query_failed`."""
    dialect = checker.dialect_of(cfg)
    if source_type == "table":
        base = source.table_item(schema, table or "", dialect)
    else:
        base = f"({checker.strip_trailing(sql or '')}\n)"
    statement = source.limited("*", f"{base}{source.alias(source.ALIAS, dialect)}", cols.SAMPLE_ROWS, dialect)
    try:
        fetched = runner.fetch_rows(cfg, statement, schema, timeout_s=timeout_s, max_rows=cols.SAMPLE_ROWS)
    except runner.Stopped as stop:
        raise ApiError(400, "query_failed", runner.timeout_message(timeout_s)) from stop
    except runner.QueryFailed as failure:
        raise ApiError(400, "query_failed", failure.message) from failure
    sample = cols.from_rows(fetched.names, fetched.types, fetched.rows)
    if source_type == "table":
        try:
            described = metadata.columns(cfg, schema or "", table or "")
        except ApiError:
            described = []
        cols.with_table_types(sample, described)
    return sample


def _read_dataset_source(db: Session, dataset: Dataset, sql: str | None = None) -> cols.Sample:
    _, cfg = _config(db, dataset.connection_id)
    return read_source(
        cfg,
        source_type=dataset.source_type,
        schema=_schema_for(cfg, dataset.schema_name),
        table=dataset.table_name,
        sql=sql if sql is not None else dataset.sql_text,
        timeout_s=min(SAMPLE_TIMEOUT_S, query_timeout(dataset)),
    )


# --- Settings checks ----------------------------------------------------------------------------------------------


def _clean_extra(current: dict[str, Any], patch: dict[str, Any], chart_max: int) -> dict[str, Any]:
    """Merge `extra_json` keys (4.12), checking the ones the Settings tab edits."""
    out = dict(current or {})
    errors: dict[str, str] = {}
    for key, value in (patch or {}).items():
        if key in ("preview_row_limit", "chart_row_limit", "query_timeout_seconds"):
            high = {"preview_row_limit": 1000, "chart_row_limit": chart_max,
                    "query_timeout_seconds": MAX_STATEMENT_TIMEOUT_S}[key]  # fmt: skip
            if value is None or value == "":
                out.pop(key, None)
                continue
            try:
                number = int(value)
            except (TypeError, ValueError):
                errors[key] = f"Enter a whole number from 1 to {high:,}."
                continue
            if not 1 <= number <= high:
                errors[key] = f"Enter a whole number from 1 to {high:,}."
                continue
            out[key] = number
        elif key == "certification":
            if value not in CERTIFICATIONS:
                errors[key] = "Pick Draft, Certified, Experimental or Deprecated."
                continue
            out[key] = value
        elif key == "documentation_url":
            text = str(value or "").strip()
            if text and not re.match(r"^https?://\S+\.\S+", text):
                errors[key] = "Enter a full link starting with https://"
                continue
            out[key] = text or None
        elif key == "tags":
            raw = value if isinstance(value, list) else str(value or "").split(",")
            tags: list[str] = []
            for tag in raw:
                cleaned = str(tag).strip().lower()[:50]
                if cleaned and cleaned not in tags:
                    tags.append(cleaned)
            out[key] = tags[:20]
        elif key == "business_owner":
            out[key] = (str(value).strip()[:255] or None) if value is not None else None
        else:
            out[key] = value
    if errors:
        raise validation_error({f"extra_json.{k}": v for k, v in errors.items()})
    return out


def _check_predicate(predicate: str | None) -> str | None:
    text = (predicate or "").strip()
    if not text:
        return None
    try:
        sqlglot.parse_one(f"SELECT 1 WHERE {text}")
    except (ParseError, TokenError) as err:
        first = err.errors[0] if isinstance(err, ParseError) and err.errors else {}
        detail = str(first.get("description") or err).split("\n")[0]
        raise validation_error({"autocomplete_query_predicate": f"This condition couldn't be read: {detail}."}) from err
    return text


def _schedule(refresh: str, raw: dict[str, Any] | None) -> dict[str, Any]:
    spec = dict(raw or {})
    return {
        "type": refresh,
        "every": spec.get("every"),
        "unit": spec.get("unit"),
        "time": spec.get("time") or ("02:00" if refresh in ("daily", "weekly") else None),
        "expression": spec.get("expression"),
        "timezone": spec.get("timezone") or "UTC",
    }


def _check_import_columns(
    names: set[str], key: str | None, key_columns: list[str] | None, partition: str | None
) -> None:
    errors: dict[str, str] = {}
    if key and key not in names:
        errors["import_incremental_key"] = NOT_A_COLUMN
    if partition and partition not in names:
        errors["import_partition_column"] = NOT_A_COLUMN
    if key_columns and any(c not in names for c in key_columns):
        errors["import_key_columns"] = NOT_A_COLUMN
    if errors:
        raise validation_error(errors)


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(Dataset.id).where(func.lower(Dataset.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Dataset.id != exclude_id)
    return db.scalar(stmt) is not None


def _clean_name(db: Session, raw: str | None, exclude_id: int | None = None) -> str:
    name = (raw or "").strip()
    if not name:
        raise validation_error({"name": REQUIRED})
    if _name_taken(db, name, exclude_id):
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
    return name


# --- Create (4.2) -------------------------------------------------------------------------------------------------


def _add_columns(db: Session, dataset: Dataset, sample: cols.Sample) -> None:
    for position, column in enumerate(sample.columns):
        db.add(
            DatasetColumn(
                organization_id=dataset.organization_id,
                dataset_id=dataset.id,
                column_name=column.name,
                position=position,
                data_type=column.data_type,
                source_data_type=column.source_data_type,
                is_nullable=column.is_nullable,
                **cols.semantics(column, sample.values(position)),
            )
        )
    db.flush()
    sync.ensure_default_datetime(db, dataset.id)


def create(
    db: Session, organization_id: int, user_id: int, can_bypass: bool, body: dict[str, Any]
) -> tuple[Dataset, int | None]:
    name = _clean_name(db, body.get("name"))
    connection, cfg = _config(db, body["connection_id"])
    source_type = body.get("source_type") or "sql"
    schema = _schema_for(cfg, body.get("schema_name"))
    table = (body.get("table_name") or "").strip() or None
    sql_text: str | None = None
    if source_type == "table":
        if not table:
            raise validation_error({"table_name": REQUIRED})
    else:
        sql_text = check_sql(body.get("sql_text"), cfg)
        _check_policy(db, user_id, can_bypass, connection.id)
        table = None

    mode = body.get("query_mode") or "direct_query"
    if mode == "import":  # phase 12: imported datasets are a plan feature
        plans.check_feature(db, organization_id, imports.IMPORTED_FEATURE)
    refresh = body.get("refresh_schedule") or ((body.get("schedule") or {}).get("type")) or "manual"
    extra_json = _clean_extra({}, body.get("extra_json") or {}, MAX_CHART_ROWS)
    sample = read_source(cfg, source_type=source_type, schema=schema, table=table, sql=sql_text,
                         timeout_s=SAMPLE_TIMEOUT_S)  # fmt: skip
    key = (body.get("import_incremental_key") or "").strip() or None
    key_columns = [c for c in (body.get("import_key_columns") or []) if c] or None
    partition = (body.get("import_partition_column") or "").strip() or None
    _check_import_columns({c.name for c in sample.columns}, key, key_columns, partition)

    schedule = _schedule(refresh, body.get("schedule"))
    dataset = Dataset(
        organization_id=organization_id,
        name=name,
        description=(body.get("description") or "").strip() or None,
        connection_id=connection.id,
        source_type=source_type,
        schema_name=body.get("schema_name") if not cfg.spec.is_file else schema,
        table_name=table,
        sql_text=sql_text,
        query_mode=mode,
        refresh_schedule=refresh,
        schedule=schedule,
        next_refresh_at=imports.next_run(refresh, schedule, datetime.now(UTC)) if mode == "import" else None,
        cache_timeout=body.get("cache_timeout"),
        import_incremental_key=key,
        import_key_columns=key_columns,
        import_partition_column=partition,
        extra_json=extra_json,
        created_by=user_id,
        updated_by=user_id,
    )
    plans.check_limit(db, organization_id, "datasets")  # phase 12, held until the commit below
    db.add(dataset)
    try:
        db.flush()
        _add_columns(db, dataset, sample)
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from err
    forget_stats(organization_id)
    import_id = None
    if mode == "import":
        import_id = imports.start(db, dataset, trigger="create", user_id=user_id).id
    else:
        imports.queue_profile(organization_id, dataset.id)
    return dataset, import_id


# --- A Python Lab output saved as a dataset (phase 11 section 4.10) ------------------------------------------------

ARTIFACT_UNREADABLE = "This output's file couldn't be read. Run the script once more, then save the fresh output."


def _pandas_dtype(name: Any) -> str | None:
    """A Python Lab artifact's pandas dtype (`float64`, `Int64`, `datetime64[us, UTC]`...) as a dataset column type;
    None for kinds the sample should decide (timedelta, period...)."""
    text = str(name or "").strip().lower()
    if not text:
        return None
    if text.startswith("datetime64"):
        return "datetime64[ns, UTC]" if "," in text else "datetime64[ns]"
    if text in ("bool", "boolean"):
        return "bool"
    if text.startswith(("int", "uint")):
        return "int64"
    if text.startswith("float"):
        return "float64"
    if text in ("object", "str", "category") or text.startswith("string"):
        return "object"
    return None


def create_from_artifact(
    db: Session,
    organization_id: int,
    user_id: int,
    *,
    name: Any,
    description: Any,
    parquet: Path,
    schema: list[dict[str, Any]] | None,
    artifact_id: str,
    script_id: int | None,
    job_id: str | None,
    connection_id: int | None,
) -> Dataset:
    """A dataset holding a copy of a Python Lab table output: `source_type` "python", imported, refreshed only by
    hand (a run of the script, or a workflow's Python step). The Parquet file is copied into the dataset's import
    storage as import 1 (`.../datasets/{id}/imports/{import_id}/part-0001.parquet`), so the dataset outlives the
    artifact's 30 days. Columns take the artifact's pandas dtypes, and the semantic flags of 4.4 from a sample.
    Raises 409 `name_taken` (the 4.2 rule) and 400 `artifact_unreadable`."""
    clean = _clean_name(db, name)
    plans.check_feature(db, organization_id, imports.IMPORTED_FEATURE)  # phase 12: a Python Lab dataset is imported
    try:
        total, described, _ = imports._describe([parquet], None)
        sql = f"SELECT * FROM {source.SNAPSHOT_VIEW} LIMIT {cols.SAMPLE_ROWS}"  # noqa: S608 - constants only
        fetched = source.run_snapshot([parquet], sql, timeout_s=PREVIEW_TIMEOUT_S, max_rows=cols.SAMPLE_ROWS)
    except Exception as err:  # a damaged or missing file: DuckDB's own errors and the runner's
        raise ApiError(400, "artifact_unreadable", ARTIFACT_UNREADABLE) from err
    sample = cols.from_rows(fetched.names, [c["type"] for c in described], fetched.rows)
    stated = {str(c.get("name")): c.get("type") for c in schema or [] if isinstance(c, dict)}
    for column in sample.columns:
        dtype = _pandas_dtype(stated.get(column.name))
        if dtype is not None:
            column.data_type = dtype
            column.is_temporal = column.is_temporal or dtype.startswith("datetime")
        column.source_data_type = str(stated.get(column.name) or column.data_type)
    if connection_id is not None:  # the first input's connection, when it still exists in this workspace
        found = db.get(Connection, connection_id)
        connection_id = found.id if found is not None and found.organization_id == organization_id else None

    now = clock.now()
    dataset = Dataset(
        organization_id=organization_id,
        name=clean,
        description=(str(description or "").strip() or None),
        connection_id=connection_id,
        source_type="python",
        query_mode="import",
        refresh_schedule="manual",
        schedule=_schedule("manual", None),
        python_artifact_id=artifact_id,
        python_script_id=script_id,
        extra_json={"python_job_id": job_id} if job_id else {},
        created_by=user_id,
        updated_by=user_id,
    )
    folder: Path | None = None
    plans.check_limit(db, organization_id, "datasets")  # phase 12
    db.add(dataset)
    try:
        db.flush()
        _add_columns(db, dataset, sample)
        record = DatasetImport(organization_id=organization_id, dataset_id=dataset.id, trigger="python",
                               strategy="full", status="running", created_by=user_id, started_at=now)  # fmt: skip
        db.add(record)
        db.flush()
        folder = source.import_dir(organization_id, dataset.id).parent
        final = source.import_dir(organization_id, dataset.id) / str(record.id)
        final.mkdir(parents=True, exist_ok=True)
        target = final / "part-0001.parquet"
        shutil.copyfile(parquet, target)
        size = target.stat().st_size
        record.status, record.finished_at = "succeeded", clock.now()
        record.storage_path = final.relative_to(connection_files.storage_root()).as_posix()
        record.parts = [{"path": target.name, "bytes": size}]
        record.row_count = record.rows_added = total
        record.byte_size, record.schema = size, described
        dataset.current_import_id = record.id
        dataset.import_status, dataset.import_error = "succeeded", None
        dataset.imported_at = dataset.last_refreshed_at = record.finished_at
        dataset.imported_row_count, dataset.imported_bytes = total, size
        db.commit()
    except IntegrityError as err:
        db.rollback()
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from err
    except Exception:
        db.rollback()
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    forget_stats(organization_id)
    imports.queue_profile(organization_id, dataset.id)
    return dataset


# --- Replies ------------------------------------------------------------------------------------------------------


def _column_counts(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(
        select(DatasetColumn.dataset_id, func.count())
        .where(DatasetColumn.dataset_id.in_(ids))
        .group_by(DatasetColumn.dataset_id)
    )
    return {int(r[0]): int(r[1]) for r in rows}


def _connections(db: Session, ids: set[int]) -> dict[int, Connection]:
    if not ids:
        return {}
    return {c.id: c for c in db.scalars(select(Connection).where(Connection.id.in_(ids)))}


def item_out(dataset: Dataset, connection: Connection | None, column_count: int, charts_count: int,
             workspace_seconds: int) -> dict[str, Any]:  # fmt: skip
    schedule = {**_schedule(dataset.refresh_schedule, None), **(dataset.schedule or {})}
    return {
        "id": dataset.id,
        "name": dataset.name,
        "description": dataset.description,
        "connection_id": dataset.connection_id,
        "database_id": dataset.connection_id,
        "connection_name": connection.name if connection else None,
        "connection_status": ("active" if connection.status != "error" else "error") if connection else None,
        "connection_db_type": connection.db_type if connection else None,
        "source_type": dataset.source_type,
        "schema_name": dataset.schema_name,
        "table_name": dataset.table_name,
        "sql_text": dataset.sql_text,
        "query_mode": dataset.query_mode,
        "refresh_schedule": dataset.refresh_schedule,
        "schedule": schedule,
        "last_refreshed_at": dataset.last_refreshed_at,
        "cache_timeout": dataset.cache_timeout,
        "column_count": column_count,
        "charts_count": charts_count,
        "created_at": dataset.created_at,
        "created_by": dataset.created_by,
        "updated_at": dataset.updated_at,
        "import_status": dataset.import_status,
        "import_error": dataset.import_error,
        "imported_at": dataset.imported_at,
        "imported_row_count": dataset.imported_row_count,
        "imported_bytes": dataset.imported_bytes,
        "import_schema_drift": dataset.import_schema_drift or [],
        "import_incremental_key": dataset.import_incremental_key,
        "import_key_columns": dataset.import_key_columns,
        "import_partition_column": dataset.import_partition_column,
        "default_url": dataset.default_url,
        "autocomplete_filters": dataset.autocomplete_filters,
        "autocomplete_query_predicate": dataset.autocomplete_query_predicate,
        "hours_offset": dataset.hours_offset,
        "template_params": dataset.template_params,
        "normalize_columns": dataset.normalize_columns,
        "always_filter_main_datetime": dataset.always_filter_main_datetime,
        "freshness": freshness(dataset, workspace_seconds),
        "certification": extra(dataset, "certification"),
    }


def import_out(row: DatasetImport) -> dict[str, Any]:
    return {
        "id": row.id,
        "status": row.status,
        "trigger": row.trigger,
        "strategy": row.strategy,
        "row_count": row.row_count,
        "rows_added": row.rows_added,
        "byte_size": row.byte_size,
        "error": row.error,
        "schema_drift": row.schema_drift or [],
        "created_at": row.created_at,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
    }


def detail_out(db: Session, dataset: Dataset, *, import_id: int | None = None,
               sync_report: dict[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    connection = _connections(db, {dataset.connection_id} if dataset.connection_id else set()).get(
        dataset.connection_id or 0
    )
    charts = sync.find(db, "charts", dataset.id)
    used_by = sum(len(sync.find(db, group, dataset.id)) for group in ("charts", "dashboards", "alerts", "workflows"))
    latest = db.scalar(
        select(DatasetImport).where(DatasetImport.dataset_id == dataset.id).order_by(DatasetImport.id.desc()).limit(1)
    )
    ws = workspace_freshness(db)
    out = item_out(dataset, connection, _column_counts(db, [dataset.id]).get(dataset.id, 0), len(charts), ws)
    out.update(
        {
            "next_refresh_at": dataset.next_refresh_at,
            "incremental_key": dataset.import_incremental_key,
            "key_columns": dataset.import_key_columns,
            "extra_json": {**EXTRA_DEFAULTS, **(dataset.extra_json or {})},
            "columns": None,
            "metrics": None,
            "relationships": None,
            "latest_import": import_out(latest) if latest is not None else None,
            "updated_by": dataset.updated_by,
            "workspace_freshness_seconds": ws,
            "version": dataset.version,
            "import_id": import_id,
            "used_by_count": used_by,
            "sync": sync_report,
        }
    )
    return out


# --- Lists (6.1 and 6.2) ------------------------------------------------------------------------------------------

# How many charts are built on each dataset, for "Most used".
_CHART_COUNT = select(func.count(Chart.id)).where(Chart.dataset_id == Dataset.id).correlate(Dataset).scalar_subquery()

SORTS: dict[str, list[Any]] = {
    "-updated_at": [Dataset.updated_at.desc(), Dataset.id.desc()],
    "updated_at": [Dataset.updated_at, Dataset.id],
    "-created_at": [Dataset.created_at.desc(), Dataset.id.desc()],
    "created_at": [Dataset.created_at, Dataset.id],
    "name": [func.lower(Dataset.name), Dataset.id],
    "-name": [func.lower(Dataset.name).desc(), Dataset.id.desc()],
    # "Most used": the datasets with the most charts first, then the newest change.
    "-charts_count": [_CHART_COUNT.desc(), Dataset.updated_at.desc(), Dataset.id.desc()],
}


def stats(db: Session) -> dict[str, int]:
    def count(*where: Any) -> int:
        return int(db.scalar(select(func.count()).select_from(Dataset).where(*where)) or 0)

    return {
        "total": count(),
        "table": count(Dataset.source_type == "table"),
        "sql": count(Dataset.source_type == "sql"),
        "import": count(Dataset.query_mode == "import"),
    }


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def list_rows(
    db: Session,
    *,
    q: str,
    source_type: str | None,
    query_mode: str | None,
    connection_id: int | None,
    certification: str | None,
    sort: str,
    page: int,
    page_size: int,
    limit: ColumnElement[bool] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """`limit` is the role-scope clause (app/governance/reach.py) when the person's reach is limited."""
    stmt = select(Dataset)
    if limit is not None:
        stmt = stmt.where(limit)
    if q.strip():
        pattern = _like(q.strip())
        stmt = stmt.where(
            or_(Dataset.name.ilike(pattern, escape="\\"), Dataset.description.ilike(pattern, escape="\\"))
        )
    if source_type:
        stmt = stmt.where(Dataset.source_type == source_type)
    if query_mode:
        stmt = stmt.where(Dataset.query_mode == query_mode)
    if connection_id:
        stmt = stmt.where(Dataset.connection_id == connection_id)
    if certification:
        stmt = stmt.where(func.coalesce(Dataset.extra_json["certification"].astext, "draft") == certification)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(db.scalars(stmt.order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)))
    counts = _column_counts(db, [r.id for r in rows])
    conns = _connections(db, {r.connection_id for r in rows if r.connection_id})
    ws = workspace_freshness(db)
    items = [
        item_out(r, conns.get(r.connection_id or 0), counts.get(r.id, 0), len(sync.find(db, "charts", r.id)), ws)
        for r in rows
    ]
    return items, total


# --- Change (4.12) ------------------------------------------------------------------------------------------------


def update(
    db: Session, dataset: Dataset, user_id: int, can_bypass: bool, body: dict[str, Any]
) -> dict[str, Any] | None:
    """Apply a PATCH. Returns the sync report when the source changed. Raises 409 `breaking_change` unless confirmed."""
    confirm = bool(body.pop("confirm_breaking", False))
    start_import = False
    drop_snapshots = False

    if "name" in body:
        dataset.name = _clean_name(db, body["name"], dataset.id)
    if "description" in body:
        dataset.description = (body["description"] or "").strip() or None
    if "cache_timeout" in body:
        dataset.cache_timeout = body["cache_timeout"]
    if "autocomplete_filters" in body and body["autocomplete_filters"] is not None:
        dataset.autocomplete_filters = bool(body["autocomplete_filters"])
    if "autocomplete_query_predicate" in body:
        dataset.autocomplete_query_predicate = _check_predicate(body["autocomplete_query_predicate"])
    if "extra_json" in body and body["extra_json"] is not None:
        dataset.extra_json = _clean_extra(dataset.extra_json or {}, body["extra_json"], MAX_CHART_ROWS)

    report: dict[str, Any] | None = None
    sample: cols.Sample | None = None
    new_sql = body.get("sql_text")
    if dataset.source_type == "sql" and new_sql is not None and new_sql != dataset.sql_text:
        _, cfg = _config(db, dataset.connection_id)
        cleaned = check_sql(new_sql, cfg)
        _check_policy(db, user_id, can_bypass, dataset.connection_id or 0)
        sample = _read_dataset_source(db, dataset, cleaned)
        stored = [(c.column_name, c.data_type) for c in sync.stored_source_columns(db, dataset.id)]
        changes = cols.compare(stored, sample.columns)
        report = sync.report(db, dataset, changes, dry_run=False)
        if report["breaking"] and not confirm:
            db.rollback()
            details = {**report, "dry_run": True, "applied": False}
            raise ApiError(409, "breaking_change", sync.breaking_message(report), details)
        dataset.sql_text = cleaned
        if changes.any:
            sync.apply(db, dataset, changes, sample.columns, sample)
        else:
            dataset.version += 1
        dataset.import_schema_drift = []
        report["applied"] = True
        start_import = dataset.query_mode == "import"

    names = {c.column_name for c in sync.stored_source_columns(db, dataset.id)}
    if sample is not None:
        names = {c.name for c in sample.columns}
    import_fields = ("import_incremental_key", "import_key_columns", "import_partition_column")
    if any(f in body for f in import_fields):
        key = (body.get("import_incremental_key", dataset.import_incremental_key) or "") or None
        key_columns = body.get("import_key_columns", dataset.import_key_columns) or None
        partition = (body.get("import_partition_column", dataset.import_partition_column) or "") or None
        _check_import_columns(names, key, key_columns, partition)
        if (key, key_columns, partition) != (dataset.import_incremental_key, dataset.import_key_columns,
                                             dataset.import_partition_column):  # fmt: skip
            dataset.import_incremental_key, dataset.import_key_columns = key, key_columns
            dataset.import_partition_column = partition
            start_import = start_import or dataset.query_mode == "import"

    if "query_mode" in body and body["query_mode"] and body["query_mode"] != dataset.query_mode:
        if dataset.source_type == "python":
            raise validation_error({"query_mode": "A Python editor dataset is always imported."})
        if body["query_mode"] == "import":  # phase 12
            plans.check_feature(db, dataset.organization_id, imports.IMPORTED_FEATURE)
        dataset.query_mode = body["query_mode"]
        dataset.version += 1
        if dataset.query_mode == "import":
            start_import = True
        else:
            drop_snapshots = True
            dataset.current_import_id = None
            dataset.import_status = dataset.import_error = None
            dataset.imported_at = None
            dataset.imported_row_count = dataset.imported_bytes = 0
            dataset.next_refresh_at = None

    if "refresh_schedule" in body or "schedule" in body:
        refresh = body.get("refresh_schedule") or (body.get("schedule") or {}).get("type") or dataset.refresh_schedule
        merged = {
            **(dataset.schedule or {}),
            **{k: v for k, v in (body.get("schedule") or {}).items() if v is not None},
        }
        dataset.refresh_schedule = refresh
        dataset.schedule = _schedule(refresh, merged)
    if dataset.query_mode == "import":
        dataset.next_refresh_at = imports.next_run(dataset.refresh_schedule, dataset.schedule, datetime.now(UTC))

    dataset.updated_by = user_id
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from err

    if drop_snapshots:
        for row in db.scalars(select(DatasetImport).where(DatasetImport.dataset_id == dataset.id)):
            db.delete(row)
        db.commit()
        imports.delete_files(dataset.organization_id, dataset.id)
    if start_import:
        try:
            imports.start(db, dataset, trigger="mode_change", user_id=user_id)
        except ApiError as err:
            # The change is saved; a locked workspace or a plan without imports just keeps the last copy (phase 12).
            if err.code not in ("import_running", "plan_feature", "workspace_locked"):
                raise
    if report is not None:
        imports.queue_profile(dataset.organization_id, dataset.id)
    return report


# --- Delete (4.13) ------------------------------------------------------------------------------------------------

# Phase 04 deletes the dataset's charts (and through them alerts and dashboard tiles) here; returns charts deleted.
CASCADE_HOOKS: list[Callable[[Session, int], int]] = []
# Phases 07 and 08 drop verified queries, relationships and rules pointing at the dataset here.
FORCE_HOOKS: list[Callable[[Session, int], None]] = []


def delete(db: Session, dataset: Dataset, *, cascade: bool, force: bool) -> int:
    deps = sync.dependencies(db, dataset.id)
    charts_deleted = 0
    if not deps["can_delete"]:
        blocked = deps["workflows"]["count"] or deps["security_policies"]["count"]
        if blocked:
            raise ApiError(409, "dataset_in_use", IN_USE_BLOCKED, deps)
        allowed = (
            (cascade and deps["can_delete_with_cascade"])
            or (force and deps["can_delete_with_force"])
            or (cascade and force)
        )
        if not allowed:
            raise ApiError(409, "dataset_in_use", IN_USE, deps)
        for hook in CASCADE_HOOKS:
            charts_deleted += hook(db, dataset.id)
        for hook_ in FORCE_HOOKS:
            hook_(db, dataset.id)
    organization_id, dataset_id = dataset.organization_id, dataset.id
    dataset.current_import_id = None
    db.flush()
    db.delete(dataset)
    db.commit()
    imports.delete_files(organization_id, dataset_id)
    source.forget(organization_id, dataset_id)
    forget_stats(organization_id)
    return charts_deleted


# --- Columns (4.4 to 4.6) -----------------------------------------------------------------------------------------


def _infos(rows: list[DatasetColumn]) -> dict[str, formula.ColumnInfo]:
    return {c.column_name: formula.ColumnInfo(name=c.column_name, is_calculated=c.is_calculated,
                                              expression=c.expression) for c in rows}  # fmt: skip


def column_out(column: DatasetColumn, error: str | None = None) -> dict[str, Any]:
    return {
        "id": column.id,
        "dataset_id": column.dataset_id,
        "column_name": column.column_name,
        "position": column.position,
        "data_type": column.data_type,
        "source_data_type": column.source_data_type,
        "is_nullable": column.is_nullable,
        "is_calculated": column.is_calculated,
        "expression": column.expression,
        "is_dimension": column.is_dimension,
        "is_temporal": column.is_temporal,
        "is_filterable": column.is_filterable,
        "label": column.label,
        "description": column.description,
        "distinct_count": column.distinct_count,
        "null_count": column.null_count,
        "is_categorical": column.is_categorical,
        "sample_values": column.sample_values,
        "stats_json": column.stats_json,
        "is_pii": column.is_pii,
        "pii_type": column.pii_type,
        "default_datetime": column.default_datetime,
        "currency_code": column.currency_code,
        "currency_column": column.currency_column,
        "created_at": column.created_at,
        "updated_at": column.updated_at,
        "protected_by": [],
        "formula_error": error,
    }


def list_columns(db: Session, dataset: Dataset) -> list[dict[str, Any]]:
    """Sorted by column name; a calculated column whose formula broke says why."""
    rows = source.dataset_columns(db, dataset.id)
    infos = _infos(rows)
    out = []
    for row in sorted(rows, key=lambda c: c.column_name):
        error = None
        if row.is_calculated and row.expression:
            missing = sorted(n for n in formula.names_used(row.expression) if n not in infos)
            if missing:
                error = f"This formula uses a column that no longer exists: [{missing[0]}]."
        out.append(column_out(row, error))
    return out


def get_column(db: Session, dataset: Dataset, column_id: int) -> DatasetColumn:
    row = db.get(DatasetColumn, column_id)
    if row is None or row.dataset_id != dataset.id:
        raise not_found()
    return row


def _formula_reader(db: Session, dataset: Dataset) -> source.Reader:
    """Formulas are checked where charts will read: the snapshot when there is one, else the source."""
    try:
        return source.reader(db, dataset)
    except ApiError:
        return source.reader(db, dataset, from_source=True)


def _test_run(reader: source.Reader, select_list: str) -> runner.Fetched:
    sql = source.limited(select_list, reader.from_clause(needed=set()), 1, reader.dialect)
    try:
        return reader.run(sql, max_rows=1, timeout_s=min(CHECK_TIMEOUT_S, query_timeout(reader.dataset)))
    except runner.Stopped as stop:
        raise ApiError(
            400, "invalid_formula", REJECTED.format(message=runner.timeout_message(CHECK_TIMEOUT_S))
        ) from stop
    except runner.QueryFailed as failure:
        raise ApiError(400, "invalid_formula", REJECTED.format(message=failure.message)) from failure


def _check_calculated(db: Session, dataset: Dataset, name: str, expression: str,
                      rows: list[DatasetColumn]) -> tuple[str, dict[str, Any]]:  # fmt: skip
    """Translate, test-run and type a calculated column; returns (data_type, semantic flags)."""
    reader = _formula_reader(db, dataset)
    existing = any(r.column_name == name for r in rows)
    infos = _infos([r for r in rows if r.column_name != name])
    if existing:  # an edit: other calculated columns may use this one, so it stays in the graph for the cycle check
        infos[name] = formula.ColumnInfo(name=name, is_calculated=True, expression=expression)
    elif name in formula.names_used(expression):
        raise ApiError(
            400, "invalid_formula", formula.SELF_REFERENCE, {"fields": {"expression": formula.SELF_REFERENCE}}
        )
    try:
        translated = formula.translate(expression, infos, reader.dialect, kind="column", self_name=name)
    except formula.FormulaError as err:
        raise ApiError(400, "invalid_formula", err.message, {"fields": {"expression": err.message}}) from err
    fetched = _test_run(reader, f"({translated.sql}) AS {source.quote(name, reader.dialect)}")
    values = [row[0] for row in fetched.rows]
    code = fetched.types[0] if fetched.types else None
    data_type = cols.sample_dtype(values, code)
    # A formula that gives a DATE is temporal by its type, even when the test rows give it no value.
    temporal = cols.temporal_type(code)
    column = cols.SourceColumn(name=name, data_type=data_type, source_data_type=None, is_temporal=temporal)
    flags = cols.semantics(column, values)
    flags["is_pii"], flags["pii_type"] = False, None
    return data_type, flags


def create_column(db: Session, dataset: Dataset, body: dict[str, Any]) -> DatasetColumn:
    label = (body.get("label") or "").strip()
    expression = (body.get("expression") or "").strip()
    errors = {}
    if not label:
        errors["label"] = REQUIRED
    if not expression:
        errors["expression"] = REQUIRED
    if errors:
        raise validation_error(errors)
    name = formula.safe_column_name(label)
    if not name:
        raise validation_error({"label": "Use letters or digits in the name."})
    rows = source.dataset_columns(db, dataset.id)
    if any(r.column_name == name for r in rows):
        message = f"A column called {name} already exists."
        raise ApiError(409, "name_taken", message, {"fields": {"label": message}})
    data_type, flags = _check_calculated(db, dataset, name, expression, rows)
    row = DatasetColumn(
        organization_id=dataset.organization_id,
        dataset_id=dataset.id,
        column_name=name,
        position=max((r.position for r in rows), default=-1) + 1,
        data_type=data_type,
        source_data_type=None,
        is_calculated=True,
        expression=expression,
        label=label,
        description=(body.get("description") or "").strip() or None,
        **flags,
    )
    db.add(row)
    dataset.version += 1
    db.commit()
    return row


SEMANTIC_FLAGS = ("is_dimension", "is_temporal", "is_filterable", "is_categorical", "is_pii")

NOT_MONEY = "Only number columns from the source can carry a currency."
NO_SUCH_COLUMN = "Pick a column of this dataset."
UNKNOWN_CURRENCY = "Choose a currency from the list."


def _set_currency(db: Session, dataset: Dataset, column: DatasetColumn, body: dict[str, Any]) -> None:
    """Tag (or untag) a money column: a fixed code, or the column holding each row's code. One clears the other.
    The dataset's version moves on, so cached chart results made before the change are not reused."""
    code = str(body.get("currency_code") or "").strip().upper()
    holder = str(body.get("currency_column") or "").strip()
    field = "currency_code" if code or "currency_column" not in body else "currency_column"
    if (code or holder) and (column.is_calculated or cols.kind_of(column.data_type) != "number"):
        raise validation_error({field: NOT_MONEY})
    if code and not currencies.known(code):
        raise validation_error({"currency_code": UNKNOWN_CURRENCY})
    if holder:
        names = {c.column_name for c in source.dataset_columns(db, dataset.id) if not c.is_calculated}
        if holder not in names or holder == column.column_name:
            raise validation_error({"currency_column": NO_SUCH_COLUMN})
    before = (column.currency_code, column.currency_column)
    if code:
        column.currency_code, column.currency_column = code, None
    elif holder:
        column.currency_code, column.currency_column = None, holder
    else:
        column.currency_code, column.currency_column = None, None
    if (column.currency_code, column.currency_column) != before:
        dataset.version += 1


def update_column(db: Session, dataset: Dataset, column: DatasetColumn, body: dict[str, Any]) -> DatasetColumn:
    if "label" in body:
        column.label = (body["label"] or "").strip() or None
        if column.is_calculated and not column.label:
            raise validation_error({"label": REQUIRED})
    if "description" in body:
        column.description = (body["description"] or "").strip() or None
    for flag in SEMANTIC_FLAGS:
        if flag in body and body[flag] is not None:
            setattr(column, flag, bool(body[flag]))
    if "pii_type" in body:
        column.pii_type = (body["pii_type"] or "").strip() or None
    if "default_datetime" in body:
        if body["default_datetime"]:
            for other in source.dataset_columns(db, dataset.id):
                if other.id != column.id and other.default_datetime:
                    other.default_datetime = None
            column.default_datetime = True
        else:
            column.default_datetime = None
    if "currency_code" in body or "currency_column" in body:
        _set_currency(db, dataset, column, body)
    if "expression" in body and body["expression"] is not None:
        if not column.is_calculated:
            raise ApiError(400, "not_calculated", NOT_CALCULATED)
        expression = body["expression"].strip()
        if not expression:
            raise validation_error({"expression": REQUIRED})
        if expression != column.expression:
            rows = source.dataset_columns(db, dataset.id)
            column.data_type, flags = _check_calculated(db, dataset, column.column_name, expression, rows)
            column.is_dimension, column.is_temporal = flags["is_dimension"], flags["is_temporal"]
            column.expression = expression
            dataset.version += 1
    db.commit()
    return column


def delete_column(db: Session, dataset: Dataset, column: DatasetColumn, confirm: bool) -> None:
    if not column.is_calculated:
        raise ApiError(400, "not_calculated", NOT_CALCULATED)
    found = sync.impact(db, dataset.id, {column.column_name})
    found["calculated_columns"] = [
        c for c in found["calculated_columns"] if not (c["kind"] == "column" and c["id"] == column.id)
    ]
    found["breaking"] = bool(found["used_by_charts"] or found["calculated_columns"] or found["security_policies"]
                             or found["dashboards"])  # fmt: skip
    if found["breaking"] and not confirm:
        report = {"dry_run": True, "added": [], "type_changed": [], "applied": False,
                  "removed": [{"column_name": column.column_name, "data_type": column.data_type}], **found}  # fmt: skip
        raise ApiError(409, "breaking_change", sync.breaking_message(report), report)
    db.delete(column)
    dataset.version += 1
    db.commit()


# --- Metrics (4.7) ------------------------------------------------------------------------------------------------


def metric_out(metric: DatasetMetric) -> dict[str, Any]:
    return {
        "id": metric.id,
        "dataset_id": metric.dataset_id,
        "metric_name": metric.metric_name,
        "label": metric.label,
        "expression": metric.expression,
        "metric_type": metric.metric_type,
        "description": metric.description,
        "format_pattern": metric.format_pattern,
        "is_active": metric.is_active,
        "created_at": metric.created_at,
        "updated_at": metric.updated_at,
    }


def list_metrics(db: Session, dataset: Dataset) -> list[DatasetMetric]:
    return list(
        db.scalars(select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id).order_by(DatasetMetric.id))
    )


def get_metric(db: Session, dataset: Dataset, metric_id: int) -> DatasetMetric:
    row = db.get(DatasetMetric, metric_id)
    if row is None or row.dataset_id != dataset.id:
        raise not_found()
    return row


def _metric_key(db: Session, dataset: Dataset, raw: str | None, exclude_id: int | None = None) -> str:
    key = (raw or "").strip()
    if not KEY_RE.match(key):
        raise ApiError(400, "invalid_metric", KEY_RULE, {"fields": {"metric_name": KEY_RULE}})
    stmt = select(DatasetMetric.id).where(DatasetMetric.dataset_id == dataset.id, DatasetMetric.metric_name == key)
    if exclude_id is not None:
        stmt = stmt.where(DatasetMetric.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise ApiError(409, "name_taken", KEY_TAKEN, {"fields": {"metric_name": KEY_TAKEN}})
    return key


def _free_key(db: Session, dataset: Dataset, base: str) -> str:
    taken = set(db.scalars(select(DatasetMetric.metric_name).where(DatasetMetric.dataset_id == dataset.id)))
    if base not in taken:
        return base
    suffix = 2
    while f"{base}_{suffix}" in taken:
        suffix += 1
    return f"{base}_{suffix}"


def check_metric(db: Session, dataset: Dataset, expression: str) -> str:
    """Translate and test-run a metric formula (4.7); returns the SQL for the reader's dialect."""
    text = (expression or "").strip()
    if not text:
        raise ApiError(400, "invalid_metric", formula.EMPTY, {"fields": {"expression": formula.EMPTY}})
    reader = _formula_reader(db, dataset)
    try:
        translated = formula.translate(text, _infos(reader.columns), reader.dialect, kind="metric")
    except formula.FormulaError as err:
        raise ApiError(400, "invalid_metric", err.message, {"fields": {"expression": err.message}}) from err
    try:
        _test_run(reader, f"{translated.sql} AS {source.quote('m', reader.dialect)}")
    except ApiError as err:
        raise ApiError(400, "invalid_metric", err.message, {"fields": {"expression": err.message}}) from err
    return translated.sql


def create_metric(db: Session, dataset: Dataset, user_id: int, body: dict[str, Any]) -> DatasetMetric:
    raw = (body.get("metric_name") or "new_metric").strip()
    key = _free_key(db, dataset, raw) if raw == "new_metric" else _metric_key(db, dataset, raw)
    if not KEY_RE.match(key):
        raise ApiError(400, "invalid_metric", KEY_RULE, {"fields": {"metric_name": KEY_RULE}})
    label = (body.get("label") or "").strip()
    if not label:
        raise ApiError(400, "invalid_metric", LABEL_REQUIRED, {"fields": {"label": LABEL_REQUIRED}})
    expression = (body.get("expression") or "").strip()
    check_metric(db, dataset, expression)
    row = DatasetMetric(
        organization_id=dataset.organization_id,
        dataset_id=dataset.id,
        metric_name=key,
        label=label,
        expression=expression,
        metric_type=body.get("metric_type") or "custom",
        description=(body.get("description") or "").strip() or None,
        format_pattern=(body.get("format_pattern") or "").strip() or None,
        is_active=bool(body.get("is_active", True)),
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    return row


def update_metric(db: Session, dataset: Dataset, metric: DatasetMetric, body: dict[str, Any]) -> DatasetMetric:
    if "metric_name" in body and body["metric_name"] is not None:
        metric.metric_name = _metric_key(db, dataset, body["metric_name"], metric.id)
    if "label" in body and body["label"] is not None:
        label = body["label"].strip()
        if not label:
            raise ApiError(400, "invalid_metric", LABEL_REQUIRED, {"fields": {"label": LABEL_REQUIRED}})
        metric.label = label
    if "expression" in body and body["expression"] is not None and body["expression"].strip() != metric.expression:
        check_metric(db, dataset, body["expression"])
        metric.expression = body["expression"].strip()
    if "description" in body:
        metric.description = (body["description"] or "").strip() or None
    if "format_pattern" in body:
        metric.format_pattern = (body["format_pattern"] or "").strip() or None
    if "is_active" in body and body["is_active"] is not None:
        metric.is_active = bool(body["is_active"])
    db.commit()
    return metric


# --- Sync (4.9) ---------------------------------------------------------------------------------------------------


def sync_columns(db: Session, dataset: Dataset, *, dry_run: bool, confirm: bool) -> dict[str, Any]:
    if dataset.source_type == "python":
        empty = cols.Changes(added=[], removed=[], type_changed=[], retyped=[])
        return {**sync.report(db, dataset, empty, dry_run=dry_run), "applied": not dry_run}
    sample = _read_dataset_source(db, dataset)
    stored = [(c.column_name, c.data_type) for c in sync.stored_source_columns(db, dataset.id)]
    changes = cols.compare(stored, sample.columns)
    report = sync.report(db, dataset, changes, dry_run=dry_run)
    if dry_run or (report["breaking"] and not confirm):
        report["applied"] = False
        return report
    if changes.any:
        sync.apply(db, dataset, changes, sample.columns, sample)
    dataset.import_schema_drift = []
    db.commit()
    if changes.any:
        imports.queue_profile(dataset.organization_id, dataset.id)
    report["applied"] = True
    return report


def on_file_replaced(db: Session, connection: Connection) -> None:
    """Phase 01's file replacement: sync each dataset on the connection, or flag the ones it would break."""
    for dataset in list(db.scalars(select(Dataset).where(Dataset.connection_id == connection.id))):
        # A file with the same columns keeps the dataset's version, so its cached results (charts, previews)
        # would go on showing the old file's numbers until they expire.
        source.forget(dataset.organization_id, dataset.id)
        try:
            sample = _read_dataset_source(db, dataset)
        except ApiError:
            continue
        stored = [(c.column_name, c.data_type) for c in sync.stored_source_columns(db, dataset.id)]
        changes = cols.compare(stored, sample.columns)
        if not changes.any:
            continue
        report = sync.report(db, dataset, changes, dry_run=True)
        if report["breaking"]:
            dataset.import_schema_drift = [report]
        else:
            sync.apply(db, dataset, changes, sample.columns, sample)
        db.commit()


connections.ON_REPLACED.append(on_file_replaced)


# --- Validate (6.20) ----------------------------------------------------------------------------------------------


def validate(db: Session, user_id: int, can_bypass: bool, body: dict[str, Any]) -> dict[str, Any]:
    """Check a source before the dialog's Next: `{valid, columns, suggested_name}` or `{valid: false, error}`."""
    connection, cfg = _config(db, body["connection_id"])
    schema = _schema_for(cfg, body.get("schema_name"))
    table = (body.get("table_name") or "").strip() or None
    sql = body.get("sql_text")
    try:
        if table:
            source_type, suggested = "table", table
        else:
            source_type = "sql"
            sql = check_sql(sql, cfg)
            _check_policy(db, user_id, can_bypass, connection.id)
            found = next(iter(checker.parse(sql, checker.dialect_of(cfg))[0].find_all(exp.Table)), None)
            suggested = found.name if found is not None else None
        sample = read_source(
            cfg, source_type=source_type, schema=schema, table=table, sql=sql, timeout_s=SAMPLE_TIMEOUT_S
        )
        names = {c.name for c in sample.columns}
        _check_import_columns(names, body.get("import_incremental_key") or None, None,
                              body.get("import_partition_column") or None)  # fmt: skip
    except ApiError as err:
        if err.status not in (400, 403):
            raise
        details = err.details or {}
        return {
            "valid": False,
            "columns": [],
            "suggested_name": None,
            "error": {
                "code": err.code,
                "message": err.message,
                "line": details.get("line"),
                "col": details.get("col"),
                "fields": details.get("fields"),
            },
        }
    return {
        "valid": True,
        "columns": [{"name": c.name, "data_type": c.data_type} for c in sample.columns],
        "suggested_name": suggested,
        "error": None,
    }


# --- Preview (4.8) ------------------------------------------------------------------------------------------------


def preview(db: Session, user_id: int, dataset: Dataset, limit: int, refresh: bool) -> dict[str, Any]:
    cap = preview_limit(dataset)
    limit = max(1, min(limit, cap))
    reader = source.reader(db, dataset)
    sql = source.apply_security(db, user_id, dataset, reader.sql_for("*", limit + 1))
    types = {c.column_name: c.data_type for c in reader.columns}
    timeout = min(PREVIEW_TIMEOUT_S, query_timeout(dataset))
    ran = False

    def compute() -> dict[str, Any]:
        nonlocal ran
        ran = True
        try:
            fetched = reader.run(sql, max_rows=limit + 1, timeout_s=timeout)
        except runner.Stopped as stop:
            raise ApiError(400, "query_timeout", runner.timeout_message(timeout)) from stop
        except runner.QueryFailed as failure:
            raise ApiError(400, "query_failed", failure.message) from failure
        names = cols.unique_names(fetched.names)
        rows = fetched.rows[:limit]
        columns = []
        for index, name in enumerate(names):
            code = fetched.types[index] if index < len(fetched.types) else None
            data_type = types.get(name) or cols.sample_dtype([r[index] for r in rows], code)
            columns.append({"name": name, "data_type": data_type, "masked": False})
        return {
            "columns": columns,
            "rows": [[json_value(v) for v in row] for row in rows],
            "row_count": len(rows),
            "has_more": len(fetched.rows) > limit,
            "duration_ms": fetched.duration_ms,
            "engine": reader.engine,
        }

    ttl = 3600 if reader.engine == "duckdb" else int(freshness(dataset, workspace_freshness(db))["seconds"])
    started = time.monotonic()
    try:
        reply, from_cache = source.cached(source.cache_key(dataset, sql), ttl, refresh, compute)
    except ApiError as err:
        spent = int((time.monotonic() - started) * 1000)
        _history(db, user_id, dataset, reader, sql, "failed", err.message, duration_ms=spent)
        raise
    if ran:
        _history(db, user_id, dataset, reader, sql, "success", None, duration_ms=reply["duration_ms"],
                 row_count=reply["row_count"])  # fmt: skip
    return {**reply, "cached": from_cache}


def _history(db: Session, user_id: int, dataset: Dataset, reader: source.Reader, sql: str, status: str,
             error: str | None, *, duration_ms: int | None = None, row_count: int | None = None) -> None:  # fmt: skip
    """Direct-query previews are written to query history with source `dataset_preview` (4.8), with how long
    they took and the rows they read."""
    if reader.engine != "source" or reader.cfg is None or dataset.connection_id is None:
        return
    connection = db.get(Connection, dataset.connection_id)
    if connection is None:
        return
    jobs.write_history(db, dataset.organization_id, user_id, connection, reader.cfg, sql, reader.schema, status,
                       "dataset_preview", error, duration_ms=duration_ms, row_count=row_count)  # fmt: skip
    db.commit()
