"""Running one checked statement on a connection (plan 02 sections 4.2, 4.7 and 4.9).

The runner talks to the driver's own cursor (not SQLAlchemy's `text()`, which would read `:name` and
`::cast` as parameters): uploaded files through phase 01's locked-down DuckDB, databases through the
connection's pooled engine, whose sessions are already read-only unless "Allow DDL and DML" is ticked.

Per run it sets the workspace's statement timeout and the selected schema where the engine has a way
to, runs the statement, reads at most one row more than the page (to learn `has_more`), and ends the
transaction: rolled back, or committed for an allowed write.

A watcher thread runs beside the statement. It stops the statement when Stop is pressed (a Redis flag
set by `POST /jobs/{id}/cancel`) or when the time limit passes, using the driver's own cancel:
psycopg's `cancel()`, DuckDB's `interrupt()`, `KILL QUERY` for MySQL, `pg_cancel_backend` for Redshift,
the cursor's or connection's `cancel()` elsewhere. Engines without one finish in the background; the job
is marked stopped either way.
"""

from __future__ import annotations

import csv
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.connections import duck
from app.connections.config import ConnConfig
from app.connections.engines import engine_for
from app.connections.guard import AddressRefused
from app.connections.tester import classify
from app.core.redis import get_redis
from app.sqllab.checker import Checked, page_sql
from app.sqllab.values import columns_and_rows, csv_value, unique_names

EXPLAIN_TIMEOUT = 30
FETCH_CHUNK = 1000


def timeout_message(seconds: int) -> str:
    return f"The query ran longer than the workspace's limit of {seconds} seconds and was stopped."


class Stopped(Exception):
    """Stop was pressed (`cancelled`) or the time limit passed (`timeout`)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class QueryFailed(Exception):
    """The database refused or failed the statement; `message` is safe to show and store."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class Page:
    columns: list[dict[str, str]] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    has_more: bool = False
    limited: bool = False
    duration_ms: int = 0
    logs: list[str] = field(default_factory=list)


# --- Errors ---------------------------------------------------------------------------------------------

SERVER_TIMEOUTS = (
    "canceling statement due to statement timeout",  # PostgreSQL, Redshift
    "maximum statement execution time exceeded",  # MySQL 3024
    "max_statement_time exceeded",  # MariaDB 1969
    "statement reached its statement or warehouse timeout",  # Snowflake 000630
)


def clean_error(cfg: ConnConfig, exc: BaseException) -> str:
    """The driver's message, unchanged except that connection URLs and secrets are hidden (4.3)."""
    message = str(getattr(exc, "orig", None) or exc).strip() or type(exc).__name__
    message = re.sub(r"\b[a-z][a-z0-9+.-]*://\S+", "[hidden]", message, flags=re.I)
    message = re.sub(r"(password\s*[=:]\s*)\S+", r"\1[hidden]", message, flags=re.I)
    for value in cfg.secrets.values():
        if isinstance(value, str) and len(value) >= 4:
            message = message.replace(value, "[hidden]")
    return message


def _is_server_timeout(exc: BaseException) -> bool:
    message = str(exc).lower()
    return any(marker in message for marker in SERVER_TIMEOUTS)


# --- Sessions -----------------------------------------------------------------------------------------------


def _quote(name: str, quote: str = '"') -> str:
    return quote + name.replace(quote, quote * 2) + quote


def _bare_or_quoted(name: str) -> str:
    """Snowflake and Oracle fold unquoted names to upper case; keep simple names unquoted so they match."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", name) else _quote(name)


def _setup_sql(cfg: ConnConfig, schema: str | None, timeout_s: int) -> list[str]:
    """Per-run session settings: the statement timeout and the schema unqualified names resolve in."""
    ms = timeout_s * 1000
    db_type = cfg.db_type
    statements: list[str] = []
    if db_type == "postgres":
        statements.append(f"SET LOCAL statement_timeout = {ms}")
        if schema:
            path = _quote(schema) if schema == "public" else f"{_quote(schema)}, public"
            statements.append(f"SET LOCAL search_path TO {path}")
    elif db_type == "redshift":
        statements.append(f"SET statement_timeout TO {ms}")
        if schema:
            statements.append(f"SET search_path TO {_quote(schema)}")
    elif db_type == "mysql":
        statements.append(f"SET SESSION MAX_EXECUTION_TIME = {ms}")
    elif db_type == "mariadb":
        statements.append(f"SET SESSION max_statement_time = {timeout_s}")
    elif db_type == "snowflake":
        statements.append(f"ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = {timeout_s}")
        if schema:
            statements.append(f"USE SCHEMA {_bare_or_quoted(schema)}")
    elif db_type == "oracle" and schema:
        statements.append(f"ALTER SESSION SET CURRENT_SCHEMA = {_bare_or_quoted(schema)}")
    if db_type in ("mysql", "mariadb"):
        database = schema or cfg.database_name
        if database:
            statements.append(f"USE {_quote(database, '`')}")
    return statements


@dataclass
class Session:
    cursor: Any
    cancel: Callable[[], None]
    finish: Callable[[bool], None]  # True = commit
    execute: Callable[[str], None]


def _canceller(cfg: ConnConfig, raw: Any, cursor: Any) -> Callable[[], None]:
    db_type = cfg.db_type
    driver = getattr(raw, "driver_connection", None) or raw
    if db_type in ("mysql", "mariadb", "redshift"):
        probe = "SELECT CONNECTION_ID()" if db_type != "redshift" else "SELECT pg_backend_pid()"
        cursor.execute(probe)
        row = cursor.fetchone()
        session_id = int(row[0]) if row else None

        def kill() -> None:
            if session_id is None:
                return
            sql = f"KILL QUERY {session_id}" if db_type != "redshift" else f"SELECT pg_cancel_backend({session_id})"
            with engine_for(cfg).connect() as other:
                other.exec_driver_sql(sql)
                other.commit()

        return kill
    if hasattr(driver, "cancel_safe"):
        return lambda: driver.cancel_safe()
    for target in (cursor, driver):
        cancel = getattr(target, "cancel", None)
        if callable(cancel):
            return lambda: cancel()
    return lambda: None


@contextmanager
def open_session(cfg: ConnConfig, schema: str | None, timeout_s: int) -> Iterator[Session]:
    """A cursor on the connection with this run's settings applied; QueryFailed when it can't connect."""
    if cfg.spec.is_file:
        with ExitStack() as stack:
            try:
                con = stack.enter_context(duck.open_files(cfg.tables, schema=duck.file_schema(cfg)))
            except Exception as exc:
                raise QueryFailed(clean_error(cfg, exc)) from exc

            def run(sql: str) -> None:
                con.execute(sql)

            yield Session(cursor=con, cancel=con.interrupt, finish=lambda _commit: None, execute=run)
        return

    try:
        raw = engine_for(cfg).raw_connection()
    except AddressRefused as exc:
        raise QueryFailed(exc.message) from exc
    except Exception as exc:
        raise QueryFailed(classify(cfg, exc).message) from exc
    try:
        cursor = raw.cursor()
        for statement in _setup_sql(cfg, schema, timeout_s):
            cursor.execute(statement)
        cancel = _canceller(cfg, raw, cursor)

        def finish(commit: bool) -> None:
            (raw.commit if commit else raw.rollback)()

        yield Session(cursor=cursor, cancel=cancel, finish=finish, execute=lambda sql: _execute(cfg, cursor, sql))
    finally:
        with suppress(Exception):  # a broken connection is closed below either way
            raw.rollback()
        raw.close()


def _execute(cfg: ConnConfig, cursor: Any, sql: str) -> None:
    if cfg.db_type == "bigquery":
        cap = cfg.options.get("maximum_bytes_billed_gb")
        if cap:
            from google.cloud import bigquery

            config = bigquery.QueryJobConfig(maximum_bytes_billed=int(float(cap) * 1024**3))
            cursor.execute(sql, job_config=config)
            return
    cursor.execute(sql)


# --- The watcher -----------------------------------------------------------------------------------------------


class Watch:
    """Stops the statement on Stop (a Redis flag) or when the time limit passes."""

    def __init__(self, cancel: Callable[[], None], timeout_s: float, cancel_key: str | None) -> None:
        self.cancel = cancel
        self.timeout_s = timeout_s
        self.cancel_key = cancel_key
        self.reason: str | None = None
        self._done = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.started = time.monotonic()

    def _run(self) -> None:
        redis = get_redis() if self.cancel_key else None
        while not self._done.wait(0.2):
            if redis is not None and self.cancel_key and redis.exists(self.cancel_key):
                self.reason = "cancelled"
            elif time.monotonic() - self.started > self.timeout_s:
                self.reason = "timeout"
            if self.reason:
                with suppress(Exception):  # best effort: the job is marked stopped regardless
                    self.cancel()
                return

    def __enter__(self) -> Watch:
        self.started = time.monotonic()
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._done.set()
        self._thread.join(timeout=2)

    def elapsed_ms(self) -> int:
        return int((time.monotonic() - self.started) * 1000)


def _fetch(cursor: Any, count: int) -> list[Sequence[Any]]:
    """Up to `count` rows; some drivers hand back short batches before the end, so keep asking."""
    rows: list[Sequence[Any]] = []
    while len(rows) < count:
        batch = cursor.fetchmany(min(FETCH_CHUNK, count - len(rows)))
        if not batch:
            break
        rows.extend(batch)
    return rows


def _skip(cursor: Any, count: int) -> None:
    while count > 0:
        batch = cursor.fetchmany(min(FETCH_CHUNK, count))
        if not batch:
            return
        count -= len(batch)


def _names(cursor: Any) -> list[str]:
    return [str(d[0]) for d in cursor.description or []]


# --- Public ------------------------------------------------------------------------------------------------------


def run_page(
    cfg: ConnConfig,
    checked: Checked,
    schema: str | None,
    *,
    offset: int,
    fetch_size: int,
    max_rows: int | None,
    timeout_s: int,
    cancel_key: str | None = None,
) -> Page:
    """One page of results. Raises Stopped or QueryFailed."""
    page_size = fetch_size
    limited = False
    if max_rows is not None:
        page_size = max(0, min(fetch_size, max_rows - offset))
        limited = page_size < fetch_size
    sql, skip = page_sql(checked, offset, page_size + 1)
    page = Page()
    with open_session(cfg, schema, timeout_s) as session, Watch(session.cancel, timeout_s, cancel_key) as watch:
        try:
            session.execute(sql)
            if session.cursor.description is None:
                affected = getattr(session.cursor, "rowcount", -1)
                if isinstance(affected, int) and affected >= 0:
                    page.logs.append(f"{affected} rows affected.")
                raw_rows: list[Sequence[Any]] = []
                names: list[str] = []
            else:
                names = _names(session.cursor)
                _skip(session.cursor, skip)
                raw_rows = _fetch(session.cursor, page_size + 1)
            page.duration_ms = watch.elapsed_ms()
            session.finish(not checked.reads_only)
        except Exception as exc:
            if watch.reason:
                raise Stopped(watch.reason) from exc
            if _is_server_timeout(exc):
                raise Stopped("timeout") from exc
            raise QueryFailed(clean_error(cfg, exc)) from exc
        if watch.reason:
            raise Stopped(watch.reason)
    page.has_more = len(raw_rows) > page_size
    if page.has_more and max_rows is not None and offset + page_size >= max_rows:
        page.has_more = False  # the workspace's ceiling: no page after this one
        limited = True
    page.limited = limited
    page.columns, page.rows = columns_and_rows(names, raw_rows[:page_size])
    return page


def export_csv(
    cfg: ConnConfig,
    checked: Checked,
    schema: str | None,
    path: Path,
    *,
    max_rows: int,
    timeout_s: int,
    cancel_key: str | None = None,
) -> tuple[int, bool, int]:
    """Every row (up to `max_rows`) into a CSV file: (rows written, truncated, duration in ms)."""
    sql, skip = page_sql(checked, 0, max_rows + 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    truncated = False
    with open_session(cfg, schema, timeout_s) as session, Watch(session.cancel, timeout_s, cancel_key) as watch:
        try:
            session.execute(sql)
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                if session.cursor.description is not None:
                    writer.writerow(unique_names(_names(session.cursor)))
                    _skip(session.cursor, skip)
                    while True:
                        batch = session.cursor.fetchmany(FETCH_CHUNK)
                        if not batch:
                            break
                        for row in batch:
                            if written >= max_rows:
                                truncated = True
                                break
                            writer.writerow([csv_value(v) for v in row])
                            written += 1
                        if truncated:
                            break
            session.finish(not checked.reads_only)
        except Exception as exc:
            path.unlink(missing_ok=True)
            if watch.reason:
                raise Stopped(watch.reason) from exc
            if _is_server_timeout(exc):
                raise Stopped("timeout") from exc
            raise QueryFailed(clean_error(cfg, exc)) from exc
        if watch.reason:
            path.unlink(missing_ok=True)
            raise Stopped(watch.reason)
        return written, truncated, watch.elapsed_ms()


# --- Plain reads for datasets (plan 03 sections 4.2, 4.8 and 4.10) ---------------------------------------------


class Abort(Exception):
    """Raised by a `stream` callback to stop reading (an import past its size limit); passed through as is."""


@dataclass
class Fetched:
    names: list[str]
    types: list[Any]  # the driver's type codes, for columns whose sample is all NULL
    rows: list[Sequence[Any]]
    duration_ms: int


def fetch_rows(cfg: ConnConfig, sql: str, schema: str | None, *, timeout_s: int, max_rows: int) -> Fetched:
    """Run one read and keep at most `max_rows` rows. Raises Stopped (time limit) or QueryFailed."""
    with open_session(cfg, schema, timeout_s) as session, Watch(session.cancel, timeout_s, None) as watch:
        try:
            session.execute(sql)
            names = _names(session.cursor)
            types = [d[1] for d in session.cursor.description or []]
            rows = _fetch(session.cursor, max_rows) if session.cursor.description is not None else []
            duration = watch.elapsed_ms()
        except Exception as exc:
            if watch.reason or _is_server_timeout(exc):
                raise Stopped("timeout") from exc
            raise QueryFailed(clean_error(cfg, exc)) from exc
        if watch.reason:
            raise Stopped(watch.reason)
    return Fetched(names, types, rows, duration)


def stream(
    cfg: ConnConfig,
    sql: str,
    schema: str | None,
    *,
    timeout_s: int,
    batch_size: int,
    on_batch: Callable[[list[str], list[Any], list[Sequence[Any]]], None],
) -> int:
    """Read every row in batches, handing each to `on_batch(names, types, rows)`; returns the duration in ms.

    Raises Stopped, QueryFailed, or the callback's own Abort.
    """
    with open_session(cfg, schema, timeout_s) as session, Watch(session.cancel, timeout_s, None) as watch:
        try:
            session.execute(sql)
            names = _names(session.cursor)
            types = [d[1] for d in session.cursor.description or []]
            sent = False
            while True:
                batch = session.cursor.fetchmany(batch_size)
                if not batch and sent:
                    break
                on_batch(names, types, list(batch))
                sent = True
                if not batch:
                    break
        except Abort:
            raise
        except Exception as exc:
            if watch.reason or _is_server_timeout(exc):
                raise Stopped("timeout") from exc
            raise QueryFailed(clean_error(cfg, exc)) from exc
        if watch.reason:
            raise Stopped(watch.reason)
        return watch.elapsed_ms()


# --- Explain (4.7) ----------------------------------------------------------------------------------------------


def _explain_statements(cfg: ConnConfig, sql: str) -> tuple[list[str], str, list[str]]:
    """(statements before, the statement whose rows are the plan, statements after)."""
    db_type = cfg.db_type
    if db_type == "mysql":
        return [], f"EXPLAIN FORMAT=TREE {sql}", []
    if db_type == "mssql":
        return ["SET SHOWPLAN_TEXT ON"], sql, ["SET SHOWPLAN_TEXT OFF"]
    if db_type == "oracle":
        return [f"EXPLAIN PLAN FOR {sql}"], "SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY())", []
    if db_type == "snowflake":
        return [], f"EXPLAIN USING TEXT {sql}", []
    return [], f"EXPLAIN {sql}", []


def _plan_text(cfg: ConnConfig, names: list[str], rows: Sequence[Sequence[Any]]) -> str:
    if not rows:
        return ""
    if cfg.spec.is_file or (len(names) == 2 and names[0].lower() == "explain_key"):
        return "\n".join(str(row[-1]) for row in rows)  # DuckDB: (explain_key, explain_value)
    if len(names) == 1:
        return "\n".join("" if row[0] is None else str(row[0]) for row in rows)
    header = " | ".join(names)
    lines = [" | ".join("" if v is None else str(v) for v in row) for row in rows]
    return "\n".join([header, "-" * len(header), *lines])


def _bigquery_estimate(cfg: ConnConfig, sql: str) -> str:
    from google.cloud import bigquery

    raw = engine_for(cfg).raw_connection()
    try:
        client = raw.driver_connection._client  # type: ignore[union-attr]
        job = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
        return f"This query will process {_bytes(int(job.total_bytes_processed or 0))} when run."
    finally:
        raw.close()


def _bytes(size: int) -> str:
    value = float(size)
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} bytes" if unit == "bytes" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} bytes"


def explain(cfg: ConnConfig, checked: Checked, schema: str | None) -> str:
    """The database's plan for the statement, which itself never runs. Raises Stopped or QueryFailed."""
    if cfg.db_type == "bigquery":
        try:
            return _bigquery_estimate(cfg, checked.text)
        except Exception as exc:
            raise QueryFailed(clean_error(cfg, exc)) from exc
    before, main, after = _explain_statements(cfg, checked.text)
    with open_session(cfg, schema, EXPLAIN_TIMEOUT) as session, Watch(session.cancel, EXPLAIN_TIMEOUT, None) as watch:
        try:
            for statement in before:
                session.execute(statement)
            session.execute(main)
            names = _names(session.cursor)
            rows = _fetch(session.cursor, 10_000)
            if cfg.db_type == "mssql":  # SHOWPLAN_TEXT answers with one result set per plan part
                while session.cursor.nextset():
                    rows.extend(_fetch(session.cursor, 10_000))
            for statement in after:
                session.execute(statement)
        except Exception as exc:
            if watch.reason or _is_server_timeout(exc):
                raise Stopped("timeout") from exc
            raise QueryFailed(clean_error(cfg, exc)) from exc
    return _plan_text(cfg, names, rows)
