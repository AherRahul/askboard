"""Data Context (plan 08 sections 3.17 to 3.19, 4.13 and 6.10): what Insight AI knows about each table.

People describe a database's tables and columns once; the assistant reads that text in its Knows snapshot,
`find_data`, `describe_table` and `inspect_columns`. One `data_context_tables` row per (connection, schema,
table) and one `data_context_columns` row per column read.

- **The tables list** is the connection's live list (phase 01 introspection, cached per connection) merged
  with the stored rows. Stored rows of tables no longer in the database are kept, but not listed.
- **Schemas**: the API says `schema: null` for the connection's default schema; a stored row keeps
  NULL there too, so a table keeps its text when the default schema is named differently later.
- **Read Columns & Sample Values** reads each column's name, type and nullability, then the first 200 rows in
  one read (phase 02's runner: the connection's read-only session and the workspace query timeout). Per
  column, up to 20 distinct values are kept, most frequent first and then first seen; past 20 only the count
  of distinct values is kept. Personal-data columns (phase 03's name rules, a dataset's own flag on the same
  table, or values that all look like email addresses) are never sampled or kept. Re-reading keeps the
  labels and meanings of columns that still exist, adds new columns and drops removed ones with their text.
- **Described** table: a non-empty description. **Documented** column: a non-empty business meaning (a label
  alone doesn't count).
- **AI readiness**, by described tables / total tables: under 50 % "Needs Context", 50 to 99 % "Partially
  Grounded", 100 % "Production Ready".

Saves and reads write the audit log (`update` on `data_context_table`).
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.connections import metadata
from app.connections import service as connections
from app.connections.config import ConnConfig
from app.core import audit, clock
from app.core.envelope import ApiError, not_found, validation_error
from app.datasets import columns as dataset_columns
from app.datasets import source
from app.governance import reach
from app.models import Connection, DataContextColumn, DataContextTable, Dataset, DatasetColumn
from app.sqllab import checker, guardrails, runner
from app.sqllab.values import json_value

if TYPE_CHECKING:
    from app.api.deps import Auth

READ = "databases.read"
MANAGE = "databases.manage"

SAMPLE_ROWS = 200  # the reply's "sampled"
MAX_VALUES = 20  # distinct values kept per column; more keeps only the count
MAX_VALUE_CHARS = 200  # one sample value is cut to this many characters

DESCRIPTION_MAX = 4000
LABEL_MAX = 120
MEANING_MAX = 1000

NO_TABLE = "There's no table called {name} in this database."
NO_COLUMN = 'There\'s no column called "{name}" in this table. Read its columns first.'
READ_FAILED = "Couldn't read the table: {reason}"

LEVELS = ("needs_context", "partially_grounded", "production_ready")


# --- The connection and its live tables ------------------------------------------------------------------------


def connection_row(db: Session, auth: Auth, connection_id: int, right: str = READ) -> Connection:
    """A connection the member reaches through `right` (edits check the manage right's reach), or 404 as a
    missing one."""
    row = connections.get_row(db, connection_id)
    if not reach.reaches(db, auth, "database", row.id, row.created_by, right):
        raise not_found()
    return row


@dataclass(frozen=True)
class LiveTable:
    schema: str | None  # None: the connection's default schema
    table: str
    kind: str  # table or view
    actual_schema: str  # the schema the database knows it under


@dataclass
class Listing:
    """A connection's live tables, as phase 01's metadata reads them (cached per connection)."""

    cfg: ConnConfig
    schemas: list[str]  # schemas that hold at least one table, by name
    default: str | None
    tables: list[LiveTable] = field(default_factory=list)

    def find(self, schema: str | None, table: str) -> LiveTable | None:
        key = schema_key(self, schema)
        return next((t for t in self.tables if t.schema == key and t.table == table), None)


def schema_key(listing: Listing, schema: str | None) -> str | None:
    """The stored form of a schema: None for the default schema, whichever way it was written."""
    if schema is None or schema == "" or schema == listing.default:
        return None
    return schema


def live_listing(db: Session, row: Connection) -> Listing:
    """Every visible schema's tables and views. Raises phase 01's 502 `connection_failed` when it can't connect."""
    cfg = connections.config_from_row(db, row)
    names, default = metadata.schemas(cfg)
    listing = Listing(cfg=cfg, schemas=[], default=default)
    for schema in names:
        found = metadata.tables(cfg, schema)
        if found:
            listing.schemas.append(schema)
        for item in found:
            listing.tables.append(
                LiveTable(
                    schema=None if schema == default else schema,
                    table=str(item["name"]),
                    kind=str(item.get("type") or "table"),
                    actual_schema=schema,
                )
            )
    listing.tables.sort(key=lambda t: ((t.schema or "").lower(), t.table.lower()))
    return listing


def require_table(listing: Listing, schema: str | None, table: str) -> LiveTable:
    found = listing.find(schema, table)
    if found is None:
        raise ApiError(404, "not_found", NO_TABLE.format(name=table))
    return found


# --- Stored rows -----------------------------------------------------------------------------------------------


def stored_tables(db: Session, connection_id: int) -> dict[tuple[str | None, str], DataContextTable]:
    rows = db.scalars(select(DataContextTable).where(DataContextTable.connection_id == connection_id))
    return {(r.schema_name, r.table_name): r for r in rows}


def stored_table(db: Session, connection_id: int, schema: str | None, table: str) -> DataContextTable | None:
    query = select(DataContextTable).where(
        DataContextTable.connection_id == connection_id,
        DataContextTable.table_name == table,
        DataContextTable.schema_name.is_(None) if schema is None else DataContextTable.schema_name == schema,
    )
    return db.scalar(query)


def stored_columns(db: Session, table_ids: list[int]) -> dict[int, list[DataContextColumn]]:
    found: dict[int, list[DataContextColumn]] = {table_id: [] for table_id in table_ids}
    if not table_ids:
        return found
    rows = db.scalars(
        select(DataContextColumn)
        .where(DataContextColumn.table_id.in_(table_ids))
        .order_by(DataContextColumn.table_id, DataContextColumn.position, DataContextColumn.id)
    )
    for column in rows:
        found[column.table_id].append(column)
    return found


def is_described(row: DataContextTable | None) -> bool:
    return bool(row is not None and (row.description or "").strip())


def is_documented(column: DataContextColumn) -> bool:
    return bool((column.description or "").strip())


def readiness(total: int, described: int) -> dict[str, Any]:
    """The AI READINESS card (thresholds: under 50 %, 50 to 99 %, 100 %)."""
    percent = round(described * 100 / total) if total else 0
    if total and described >= total:
        level = "production_ready"
    elif total and described * 2 >= total:
        level = "partially_grounded"
    else:
        level = "needs_context"
    return {
        "total": total,
        "described": described,
        "percent": percent,
        "need_context": total - described,
        "level": level,
    }


def _ensure_row(db: Session, auth: Auth, row: Connection, live: LiveTable) -> DataContextTable:
    """The stored row for a table, made on first use (a race with another save just reads the winner's row)."""
    found = stored_table(db, row.id, live.schema, live.table)
    if found is not None:
        return found
    created = DataContextTable(
        organization_id=row.organization_id,
        connection_id=row.id,
        schema_name=live.schema,
        table_name=live.table,
        updated_by=auth.user.id,
    )
    try:
        with db.begin_nested():  # a savepoint: losing the race undoes only this insert
            db.add(created)
    except IntegrityError:
        again = stored_table(db, row.id, live.schema, live.table)
        if again is None:
            raise
        return again
    return created


# --- Replies ---------------------------------------------------------------------------------------------------


def column_out(column: DataContextColumn) -> dict[str, Any]:
    """One column of the editor. `values` and `distinct_values` are exclusive; personal data has
    neither."""
    return {
        "name": column.name,
        "type": column.type,
        "nullable": column.nullable,
        "label": column.label,
        "description": column.description,
        "is_pii": column.is_pii,
        "values": None if column.is_pii else column.sample_values,
        "distinct_values": None if column.is_pii else column.distinct_values,
        "documented": is_documented(column),
    }


def tables_out(db: Session, auth: Auth, connection_id: int) -> dict[str, Any]:
    """`GET /connections/{id}/context/tables`: the live list with each table's state, and the readiness."""
    row = connection_row(db, auth, connection_id)
    listing = live_listing(db, row)
    stored = stored_tables(db, row.id)
    counts = _documented_counts(db, [r.id for r in stored.values()])
    tables = []
    for live in listing.tables:
        found = stored.get((live.schema, live.table))
        tables.append(
            {
                "table": live.table,
                "schema": live.schema,
                "type": live.kind,
                "described": is_described(found),
                "description": found.description if found is not None else None,
                "columns_read": found is not None and found.columns_read_at is not None,
                "documented_columns": counts.get(found.id, (0, 0))[0] if found is not None else 0,
                "total_columns": counts.get(found.id, (0, 0))[1] if found is not None else 0,
            }
        )
    described = sum(1 for t in tables if t["described"])
    return {
        "schemas": listing.schemas,
        "default_schema": listing.default,
        "tables": tables,
        "readiness": readiness(len(tables), described),
    }


def _documented_counts(db: Session, table_ids: list[int]) -> dict[int, tuple[int, int]]:
    """Per stored table: (documented columns, columns read)."""
    if not table_ids:
        return {}
    documented = func.count().filter(func.length(func.trim(func.coalesce(DataContextColumn.description, ""))) > 0)
    rows = db.execute(
        select(DataContextColumn.table_id, documented, func.count())
        .where(DataContextColumn.table_id.in_(table_ids))
        .group_by(DataContextColumn.table_id)
    )
    return {int(table_id): (int(done), int(total)) for table_id, done, total in rows}


def table_out(db: Session, row: Connection, live: LiveTable) -> dict[str, Any]:
    """`GET .../context/tables/{table}`: the editor's table (the editor's keys first, then the extra ones)."""
    found = stored_table(db, row.id, live.schema, live.table)
    columns = stored_columns(db, [found.id])[found.id] if found is not None else []
    return {
        "table": live.table,
        "schema": live.schema,
        "description": found.description if found is not None else None,
        "columns": [column_out(c) for c in columns],
        "documented_columns": sum(1 for c in columns if is_documented(c)),
        "columns_read_at": found.columns_read_at if found is not None else None,
        "sampled": found.sampled_rows if found is not None else None,
        "connection_id": row.id,
        "connection_name": row.name,
    }


def table_detail(db: Session, auth: Auth, connection_id: int, table: str, schema: str | None) -> dict[str, Any]:
    row = connection_row(db, auth, connection_id)
    listing = live_listing(db, row)
    return table_out(db, row, require_table(listing, schema, table))


# --- Reading columns and sample values ------------------------------------------------------------------------


@dataclass
class ColumnRead:
    """One column as read from the database."""

    name: str
    type: str
    nullable: bool | None
    is_pii: bool
    values: list[Any] | None = None
    distinct_values: int | None = None


@dataclass
class TableRead:
    columns: list[ColumnRead]
    sampled: int


def flagged_pii(db: Session, connection_id: int, live: LiveTable) -> set[str]:
    """Columns a dataset over this same table marks as personal data (phase 03's own flag)."""
    same_schema = Dataset.schema_name == live.actual_schema
    if live.schema is None:  # a dataset on the default schema may name it or leave it out
        same_schema = or_(same_schema, Dataset.schema_name.is_(None))
    datasets = select(Dataset.id).where(
        Dataset.connection_id == connection_id,
        Dataset.source_type == "table",
        Dataset.table_name == live.table,
        same_schema,
    )
    names = db.scalars(
        select(DatasetColumn.column_name).where(DatasetColumn.dataset_id.in_(datasets), DatasetColumn.is_pii.is_(True))
    )
    return {str(n).lower() for n in names}


def _hashable(value: Any) -> Any:
    try:
        hash(value)
        return value
    except TypeError:
        return json.dumps(value, sort_keys=True, default=str)


def _short(value: Any) -> Any:
    converted = json_value(value)
    if isinstance(converted, str) and len(converted) > MAX_VALUE_CHARS:
        return converted[:MAX_VALUE_CHARS] + "..."
    return converted


def summarize(values: list[Any]) -> tuple[list[Any] | None, int | None]:
    """(values, None) for up to MAX_VALUES distinct non-null values, most frequent first then first seen;
    otherwise (None, distinct count)."""
    counts: Counter[Any] = Counter()
    first: dict[Any, Any] = {}
    for value in values:
        if value is None:
            continue
        key = _hashable(value)
        counts[key] += 1
        first.setdefault(key, value)
    if len(counts) > MAX_VALUES:
        return None, len(counts)
    # most_common sorts by count and keeps insertion order among equals (sorted() is stable).
    return [_short(first[key]) for key, _ in counts.most_common()], None


def read_table(db: Session, row: Connection, listing: Listing, live: LiveTable) -> TableRead:
    """Names, types and nullability (fresh from the database), then the sample. Raises 422 `connection_error`
    or 504 `query_timeout`."""
    cfg = listing.cfg
    described = metadata.columns(cfg, live.actual_schema, live.table, refresh=True)
    flagged = flagged_pii(db, row.id, live)
    reads = [
        ColumnRead(
            name=str(c["name"]),
            type=str(c.get("type") or "")[:60] or "UNKNOWN",
            nullable=c.get("nullable"),
            is_pii=str(c["name"]).lower() in flagged or dataset_columns.pii_of(str(c["name"]), []) is not None,
        )
        for c in described
    ]
    reads.sort(key=lambda c: c.name.lower())  # the reply lists columns alphabetically
    sampled_columns = [c for c in reads if not c.is_pii]
    if not sampled_columns:
        return TableRead(reads, 0)

    dialect = checker.dialect_of(cfg)
    select_list = ", ".join(source.quote(c.name, dialect) for c in sampled_columns)
    item = source.table_item(None if cfg.spec.is_file else live.actual_schema, live.table, dialect)
    sql = source.limited(select_list, item, SAMPLE_ROWS, dialect)
    timeout = guardrails.read_for(db, row.organization_id).timeout_seconds
    schema = None if cfg.spec.is_file else live.actual_schema
    try:
        fetched = runner.fetch_rows(cfg, sql, schema, timeout_s=timeout, max_rows=SAMPLE_ROWS)
    except runner.Stopped as stop:
        raise ApiError(504, "query_timeout", runner.timeout_message(timeout)) from stop
    except runner.QueryFailed as failure:
        raise ApiError(422, "connection_error", READ_FAILED.format(reason=failure.message)) from failure

    for index, column in enumerate(sampled_columns):
        values = [r[index] for r in fetched.rows]
        if dataset_columns.pii_of(column.name, values) is not None:
            column.is_pii = True  # every value looks like an email address: keep nothing
            continue
        column.values, column.distinct_values = summarize(values)
    return TableRead(reads, len(fetched.rows))


def _snapshot(row: DataContextTable | None, columns: list[DataContextColumn]) -> dict[str, Any] | None:
    """What a table's text was, for the audit log and AI changes."""
    if row is None:
        return None
    return {
        "description": row.description,
        "columns": {c.name: {"label": c.label, "description": c.description} for c in columns},
    }


def store_read(db: Session, auth: Auth, row: Connection, live: LiveTable, read: TableRead) -> DataContextTable:
    """Write a read: keep the text of columns that still exist, add new ones, drop removed ones."""
    stored = _ensure_row(db, auth, row, live)
    existing = {c.name: c for c in stored_columns(db, [stored.id])[stored.id]}
    seen: set[str] = set()
    for position, column in enumerate(read.columns):
        seen.add(column.name)
        target = existing.get(column.name)
        if target is None:
            target = DataContextColumn(
                organization_id=row.organization_id, table_id=stored.id, name=column.name, position=position
            )
            db.add(target)
        target.type = column.type
        target.nullable = column.nullable
        target.position = position
        target.is_pii = column.is_pii
        target.sample_values = None if column.is_pii else column.values
        target.distinct_values = None if column.is_pii else column.distinct_values
    for name, gone in existing.items():
        if name not in seen:
            db.delete(gone)
    stored.columns_read_at = clock.now()
    stored.sampled_rows = read.sampled
    stored.updated_by = auth.user.id
    stored.updated_at = clock.now()
    return stored


def sync(db: Session, auth: Auth, connection_id: int, table: str, schema: str | None) -> dict[str, int]:
    """`POST .../sync`: Read Columns & Sample Values (and Re-sync Columns). Reply `{"columns", "sampled"}`."""
    row = connection_row(db, auth, connection_id, MANAGE)
    listing = live_listing(db, row)
    live = require_table(listing, schema, table)
    read = read_table(db, row, listing, live)
    stored = store_read(db, auth, row, live, read)
    db.flush()
    audit.write(
        db,
        organization_id=row.organization_id,
        action="update",
        entity_type="data_context_table",
        entity_id=stored.id,
        after={"read_columns": len(read.columns), "sampled": read.sampled, "table": _name(live)},
    )
    db.commit()
    return {"columns": len(read.columns), "sampled": read.sampled}


def _name(live: LiveTable) -> str:
    return f"{live.schema}.{live.table}" if live.schema else live.table


# --- Saving the text -------------------------------------------------------------------------------------------


@dataclass
class ColumnText:
    name: str
    label: str | None = None
    description: str | None = None
    # Which fields the caller sent (the AI may set only a meaning; a missing label stays as it is).
    sent: frozenset[str] = frozenset({"label", "description"})


def _clean(text: str | None) -> str | None:
    value = (text or "").strip()
    return value or None


def check_text(description: str | None, columns: list[ColumnText], known: set[str] | None) -> None:
    """Lengths and column names; raises 400 validation_error with one message per field."""
    problems: dict[str, str] = {}
    if description is not None and len(description) > DESCRIPTION_MAX:
        problems["description"] = f"Keep the description under {DESCRIPTION_MAX:,} characters."
    for column in columns:
        if known is not None and column.name not in known:
            problems[f"columns.{column.name}"] = NO_COLUMN.format(name=column.name)
        if column.label is not None and len(column.label) > LABEL_MAX:
            problems[f"columns.{column.name}.label"] = f"Keep the label under {LABEL_MAX} characters."
        if column.description is not None and len(column.description) > MEANING_MAX:
            problems[f"columns.{column.name}.description"] = f"Keep the meaning under {MEANING_MAX:,} characters."
    if problems:
        raise validation_error(problems)


@dataclass
class Saved:
    row: DataContextTable
    live: LiveTable
    before: dict[str, Any] | None
    after: dict[str, Any]
    created: bool


def apply_text(
    db: Session,
    auth: Auth,
    row: Connection,
    live: LiveTable,
    *,
    description: str | None,
    description_sent: bool,
    columns: list[ColumnText],
) -> Saved:
    """Write a table's description and its columns' labels and meanings (one transaction; the caller commits)."""
    existing_row = stored_table(db, row.id, live.schema, live.table)
    existing_columns = stored_columns(db, [existing_row.id])[existing_row.id] if existing_row is not None else []
    by_name = {c.name: c for c in existing_columns}
    check_text(description if description_sent else None, columns, set(by_name))
    before = _snapshot(existing_row, existing_columns)
    stored = existing_row or _ensure_row(db, auth, row, live)
    if description_sent:
        stored.description = _clean(description)
    for text in columns:
        target = by_name[text.name]
        if "label" in text.sent:
            target.label = _clean(text.label)
        if "description" in text.sent:
            target.description = _clean(text.description)
    stored.updated_by = auth.user.id
    stored.updated_at = clock.now()
    db.flush()
    after = _snapshot(stored, existing_columns) or {}
    return Saved(stored, live, before, after, created=existing_row is None)


def save(
    db: Session, auth: Auth, connection_id: int, table: str, schema: str | None, body: dict[str, Any]
) -> dict[str, Any]:
    """`PUT .../context/tables/{table}`: Save Changes (the description and every column's label and meaning)."""
    row = connection_row(db, auth, connection_id, MANAGE)
    listing = live_listing(db, row)
    live = require_table(listing, schema, table)
    columns = [
        ColumnText(name=str(c["name"]), label=c.get("label"), description=c.get("description"), sent=frozenset(c))
        for c in body.get("columns") or []
    ]
    saved = apply_text(
        db,
        auth,
        row,
        live,
        description=body.get("description"),
        description_sent="description" in body,
        columns=columns,
    )
    audit.write(
        db,
        organization_id=row.organization_id,
        action="update",
        entity_type="data_context_table",
        entity_id=saved.row.id,
        before=saved.before,
        after=saved.after,
    )
    db.commit()
    return table_out(db, row, live)


# --- What the assistant reads ----------------------------------------------------------------------------------


def reachable_connections(db: Session, auth: Auth, only: int | None = None) -> list[Connection]:
    """Connections the member reaches with `databases.read`, by name (none without the right)."""
    if not auth.can(READ):
        return []
    query = select(Connection).order_by(func.lower(Connection.name), Connection.id)
    limit = reach.clause(db, auth, "database", READ)
    if limit is not None:
        query = query.where(limit)
    if only is not None:
        query = query.where(Connection.id == only)
    return list(db.scalars(query))


def live_or_none(db: Session, row: Connection) -> Listing | None:
    """The live listing, or None when the database can't be reached right now (the stored text still counts)."""
    try:
        return live_listing(db, row)
    except ApiError:
        return None


def knows_inputs(db: Session, auth: Auth, scope_connection_id: int | None) -> dict[str, Any]:
    """What the Knows snapshot needs from Data Context (contract 2 with the conversation side).

    `{"databases": [{"connection_id", "name", "described", "total", "tables": [{"schema", "table",
    "description", "columns": [{"name", "type", "label", "meaning", "values"}]}]}], "documented_columns"}`.
    Only connections the member reaches with `databases.read`; personal-data columns carry no values. Tables
    appear when they are described or have a documented column.
    """
    databases: list[dict[str, Any]] = []
    documented_total = 0
    for row in reachable_connections(db, auth, scope_connection_id):
        stored = stored_tables(db, row.id)
        listing = live_or_none(db, row)
        if listing is not None:
            live_keys = {(t.schema, t.table) for t in listing.tables}
            stored = {key: value for key, value in stored.items() if key in live_keys}
            total = len(listing.tables)
        else:
            total = len(stored)
        columns_by_table = stored_columns(db, [t.id for t in stored.values()])
        tables = []
        described = 0
        for (schema, name), table_row in sorted(stored.items(), key=lambda kv: ((kv[0][0] or ""), kv[0][1].lower())):
            columns = columns_by_table.get(table_row.id, [])
            documented = [c for c in columns if is_documented(c)]
            documented_total += len(documented)
            if is_described(table_row):
                described += 1
            if not is_described(table_row) and not documented:
                continue
            tables.append(
                {
                    "schema": schema,
                    "table": name,
                    "description": _clean(table_row.description),
                    "columns": [
                        {
                            "name": c.name,
                            "type": c.type,
                            "label": _clean(c.label),
                            "meaning": _clean(c.description),
                            "values": None if c.is_pii else c.sample_values,
                        }
                        for c in columns
                    ],
                }
            )
        databases.append(
            {"connection_id": row.id, "name": row.name, "described": described, "total": total, "tables": tables}
        )
    return {"databases": databases, "documented_columns": documented_total}
