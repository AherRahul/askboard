"""How previews, charts and imports read a dataset (plan 03 sections 4.3, 4.8 and 4.10).

The dataset becomes one FROM item called `__source_sub`:

- a SQL dataset: `(<sql_text>\n) AS __source_sub`;
- a table dataset: `"schema"."table" AS __source_sub`;
- an imported dataset with a snapshot: its Parquet parts, read by DuckDB as `__snapshot`.

Calculated columns sit in a middle layer, `(SELECT __s.*, (<expr>) AS "<name>" FROM <base> AS __s)`, and
only the ones a query uses are added. Phase 04's chart builder calls `reader(...)`, `Reader.sql_for` and
`Reader.run`; `apply_security` is the hook phase 07 fills with row and column rules.

A reader asked for a currency (`reader(..., currency="EUR")`) also converts the dataset's tagged money columns:
the base becomes `(SELECT <columns, money ones converted> FROM <base> AS __s)`, under the calculated layer, so
calculated columns, metrics and filters all see converted amounts (app/fx/convert.py).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlglot import exp

from app.connections import duck, files
from app.connections import service as connections
from app.connections.config import ConnConfig
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.datasets import formula
from app.fx import convert
from app.models import Dataset, DatasetColumn, DatasetImport
from app.sqllab import checker, runner
from app.sqllab.runner import Fetched

ALIAS = "__source_sub"
INNER = "__s"
SNAPSHOT_VIEW = "__snapshot"

NO_CONNECTION = "This dataset's source was deleted. Pick another source on the Source tab."
NOT_IMPORTED_YET = "This dataset's first import hasn't finished yet. Try again in a moment."
SNAPSHOT_MISSING = "This dataset's imported data is missing. Refresh the import."

# Phase 07 adds row filters, hidden columns and masks here: (db, user_id, dataset, sql) -> sql.
SECURITY_HOOKS: list[Callable[[Session, int, Dataset, str], str]] = []


def apply_security(db: Session, user_id: int, dataset: Dataset, sql: str) -> str:
    for hook in SECURITY_HOOKS:
        sql = hook(db, user_id, dataset, sql)
    return sql


# --- SQL text ------------------------------------------------------------------------------------------------


def quote(name: str, dialect: str) -> str:
    return exp.to_identifier(name, quoted=True).sql(dialect=dialect)


def alias(name: str, dialect: str) -> str:
    """` AS name`; Oracle takes no AS before a table alias and no unquoted leading underscore."""
    return f" {quote(name, dialect)}" if dialect == "oracle" else f" AS {name}"


def table_item(schema: str | None, table: str, dialect: str) -> str:
    return f"{quote(schema, dialect)}.{quote(table, dialect)}" if schema else quote(table, dialect)


def limited(select_list: str, from_clause: str, limit: int | None, dialect: str, where: str | None = None) -> str:
    """`SELECT <list> FROM <from> [WHERE ...]` with the dialect's row limit.

    Every piece is built by this module (quoted identifiers, a checked query, a translated formula), never
    raw user text, hence the S608 notes below.
    """
    tail = f" WHERE {where}" if where else ""
    if limit is None:
        return f"SELECT {select_list} FROM {from_clause}{tail}"  # noqa: S608
    if dialect == "tsql":
        return f"SELECT TOP {int(limit)} {select_list} FROM {from_clause}{tail}"  # noqa: S608
    if dialect == "oracle":
        return f"SELECT {select_list} FROM {from_clause}{tail} FETCH FIRST {int(limit)} ROWS ONLY"  # noqa: S608
    return f"SELECT {select_list} FROM {from_clause}{tail} LIMIT {int(limit)}"  # noqa: S608


def base_item(dataset: Dataset, dialect: str) -> str:
    """The dataset's own rows, before calculated columns: a table name or the parenthesised query."""
    if dataset.source_type == "table":
        return table_item(dataset.schema_name, dataset.table_name or "", dialect)
    return f"({checker.strip_trailing(dataset.sql_text or '')}\n)"


def calculated_sql(columns: list[DatasetColumn], dialect: str) -> dict[str, str]:
    """Each calculated column's SQL; a formula that no longer translates (a removed column) reads as NULL."""
    infos = {
        c.column_name: formula.ColumnInfo(name=c.column_name, is_calculated=c.is_calculated, expression=c.expression)
        for c in columns
    }
    out: dict[str, str] = {}
    for column in columns:
        if not column.is_calculated or not column.expression:
            continue
        try:
            out[column.column_name] = formula.translate(
                column.expression, infos, dialect, kind="column", self_name=column.column_name
            ).sql
        except formula.FormulaError:
            out[column.column_name] = "NULL"
    return out


def from_clause(base: str, calculated: dict[str, str], dialect: str, needed: set[str] | None = None) -> str:
    """`<base> AS __source_sub`, with the middle layer when calculated columns are used."""
    chosen = {name: sql for name, sql in calculated.items() if needed is None or name in needed}
    if not chosen:
        return f"{base}{alias(ALIAS, dialect)}"
    parts = ", ".join(f"({sql}) AS {quote(name, dialect)}" for name, sql in chosen.items())
    return f"(SELECT {INNER}.*, {parts} FROM {base}{alias(INNER, dialect)}){alias(ALIAS, dialect)}"  # noqa: S608


# --- Snapshots ---------------------------------------------------------------------------------------------------


def import_dir(organization_id: int, dataset_id: int) -> Path:
    return files.storage_root() / f"org_{organization_id}" / "datasets" / str(dataset_id) / "imports"


def snapshot_files(row: DatasetImport) -> list[Path]:
    """The Parquet parts of one finished import, as absolute paths."""
    if not row.storage_path:
        return []
    root = files.storage_root() / row.storage_path
    return [root / str(part["path"]) for part in (row.parts or [])]


@contextmanager
def open_snapshot(
    paths: list[Path], memory_limit: str = "1GB", threads: int = 2
) -> Iterator[duckdb.DuckDBPyConnection]:
    """An in-memory DuckDB with `__snapshot` over the parts, locked down like a file connection (plan 01 4.10)."""
    con = duckdb.connect(":memory:", config={"memory_limit": memory_limit, "threads": threads})
    try:
        listed = ", ".join(duck.quote_literal(str(p)) for p in paths)
        reader = f"read_parquet([{listed}], union_by_name = true, hive_partitioning = false)"
        con.execute(f"CREATE VIEW {SNAPSHOT_VIEW} AS SELECT * FROM {reader}")  # noqa: S608 - paths are quoted literals
        con.execute(f"SET allowed_paths = [{listed}]")
        con.execute("SET autoinstall_known_extensions = false")
        con.execute("SET autoload_known_extensions = false")
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        yield con
    finally:
        con.close()


def run_snapshot(paths: list[Path], sql: str, *, timeout_s: int, max_rows: int) -> Fetched:
    with open_snapshot(paths) as con, runner.Watch(con.interrupt, timeout_s, None) as watch:
        try:
            con.execute(sql)
            names = [str(d[0]) for d in con.description or []]
            types = [d[1] for d in con.description or []]
            rows: list[Sequence[Any]] = [r for r in con.fetchmany(max_rows)] if con.description is not None else []
        except Exception as exc:
            if watch.reason:
                raise runner.Stopped(watch.reason) from exc
            raise runner.QueryFailed(str(exc).split("\n")[0]) from exc
        if watch.reason:
            raise runner.Stopped(watch.reason)
        return Fetched(names, types, rows, watch.elapsed_ms())


# --- The reader ------------------------------------------------------------------------------------------------


@dataclass
class Reader:
    dataset: Dataset
    columns: list[DatasetColumn]
    cfg: ConnConfig | None
    snapshot: list[Path] | None = None  # set when the dataset is imported and has a current snapshot
    conversion: convert.Conversion | None = None  # money columns converted into a currency (charts and boards)
    hidden: frozenset[str] = frozenset()  # columns a column rule hides from this reader (left out of the layer)
    _calculated: dict[str, str] | None = field(default=None, repr=False)

    @property
    def engine(self) -> str:
        return "duckdb" if self.snapshot is not None else "source"

    @property
    def dialect(self) -> str:
        if self.snapshot is not None or self.cfg is None:
            return "duckdb"
        return checker.dialect_of(self.cfg)

    @property
    def schema(self) -> str | None:
        return None if self.snapshot is not None else self.dataset.schema_name

    def calculated(self) -> dict[str, str]:
        if self._calculated is None:
            self._calculated = calculated_sql(self.columns, self.dialect)
        return self._calculated

    def from_clause(self, needed: set[str] | None = None) -> str:
        base = SNAPSHOT_VIEW if self.snapshot is not None else base_item(self.dataset, self.dialect)
        if self.conversion is not None and self.conversion.expressions:
            base = convert.converted_item(base, self.columns, self.conversion, self.dialect, set(self.hidden))
        return from_clause(base, self.calculated(), self.dialect, needed)

    @property
    def currency(self) -> str | None:
        """The currency this reader's amounts are in, when the dataset has tagged money columns (else None)."""
        return self.conversion.to if self.conversion is not None else None

    @property
    def fx(self) -> dict[str, Any] | None:
        """The reply's `fx` note: what was converted, how, and which currencies had no rate."""
        return self.conversion.describe() if self.conversion is not None else None

    def sql_for(self, select_list: str = "*", limit: int | None = None, needed: set[str] | None = None) -> str:
        """`SELECT <list> FROM <dataset> AS __source_sub` with a row limit (charts ask for one row more)."""
        return limited(select_list, self.from_clause(needed), limit, self.dialect)

    def run(self, sql: str, *, max_rows: int, timeout_s: int) -> Fetched:
        """Run one read on the snapshot or the source. Raises runner.Stopped or runner.QueryFailed."""
        if self.snapshot is not None:
            return run_snapshot(self.snapshot, sql, timeout_s=timeout_s, max_rows=max_rows)
        if self.cfg is None:
            raise runner.QueryFailed(NO_CONNECTION)
        return runner.fetch_rows(self.cfg, sql, self.schema, timeout_s=timeout_s, max_rows=max_rows)


def dataset_columns(db: Session, dataset_id: int) -> list[DatasetColumn]:
    return list(
        db.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.dataset_id == dataset_id)
            .order_by(DatasetColumn.position, DatasetColumn.id)
        )
    )


def connection_config(db: Session, dataset: Dataset) -> ConnConfig | None:
    if dataset.connection_id is None:
        return None
    try:
        row = connections.get_row(db, dataset.connection_id)
    except ApiError:
        return None
    return connections.config_from_row(db, row)


def reader(
    db: Session,
    dataset: Dataset,
    *,
    from_source: bool = False,
    currency: str | None = None,
    user_id: int | None = None,
) -> Reader:
    """How to read this dataset now. Imported datasets read their snapshot unless `from_source` is set.

    `currency` converts tagged money columns into it (charts, boards, alerts); without it amounts read as stored
    (previews, imports, exports of rows). `user_id` is who reads, so columns hidden from them stay out."""
    columns = dataset_columns(db, dataset.id)
    if dataset.query_mode == "import" and not from_source:
        if dataset.current_import_id is None:
            raise ApiError(409, "import_pending", NOT_IMPORTED_YET)
        current = db.get(DatasetImport, dataset.current_import_id)
        paths = snapshot_files(current) if current is not None else []
        if not paths or not all(p.exists() for p in paths):
            raise ApiError(409, "snapshot_missing", SNAPSHOT_MISSING)
        found = Reader(dataset=dataset, columns=columns, cfg=None, snapshot=paths)
    else:
        found = Reader(dataset=dataset, columns=columns, cfg=connection_config(db, dataset))
    if currency and any((c.currency_code or c.currency_column) and not c.is_calculated for c in columns):
        hidden = _enforce.hidden_names(db, user_id or 0, dataset)
        found.hidden = frozenset(hidden)
        found.conversion = convert.plan(db, dataset.organization_id, columns, found.dialect, currency, hidden)
    return found


# --- Result cache (4.3) ------------------------------------------------------------------------------------------


def cache_key(dataset: Dataset, sql: str, rules: str = "") -> str:
    digest = hashlib.sha256(f"{sql}\x00{rules}".encode()).hexdigest()[:40]
    snapshot = dataset.current_import_id or 0
    return f"dsres:{dataset.organization_id}:{dataset.id}:{dataset.version}:{snapshot}:{digest}"


def cached(key: str, ttl: int, refresh: bool, compute: Callable[[], dict[str, Any]]) -> tuple[dict[str, Any], bool]:
    """A reply from Redis when fresh enough; `ttl` 0 means never cached. Returns (reply, came_from_cache)."""
    redis = get_redis()
    if ttl > 0 and not refresh:
        raw = redis.get(key)
        if raw:
            return json.loads(raw), True
    reply = compute()
    if ttl > 0:
        redis.set(key, json.dumps(reply, default=str), ex=ttl)
    return reply, False


def forget(organization_id: int, dataset_id: int) -> None:
    """Drop every cached result of one dataset: on delete, and when its file is replaced (a new version or
    snapshot changes the key anyway)."""
    redis = get_redis()
    for key in redis.scan_iter(f"dsres:{organization_id}:{dataset_id}:*", count=500):
        redis.delete(key)


# Phase 07: row and column rules register themselves in SECURITY_HOOKS (and SQL Lab's raw-access guard) when
# this module loads, so every process that reads a dataset (the API and every worker) applies them.
from app.governance.policies import enforce as _enforce  # noqa: E402
