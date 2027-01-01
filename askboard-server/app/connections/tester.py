"""Testing a connection (plan 01 sections 4.6 to 4.8).

The same routine runs for an unsaved form and for a saved connection. It stops at the first step that fails
and says which one:

    1 address   the host is valid, resolves, and passes the private network guard
    2 reach     a TCP connection to host:port opens within 5 s
    3 encrypt   TLS works as the SSL box asks
    4 sign_in   the login is accepted
    5 open      the database / warehouse / project opens
    6 schema    the schema can be read; the server version is read
    7 read-only a check of whether the login can change data (never fails, may add a warning)

Success message: "Connected ({label} {version}, {sign-in ms} ms)", then each warning. The time
appears once.
File connections: the stored Parquet files are opened with DuckDB and counted.
"""

from __future__ import annotations

import re
import socket
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection as SAConnection

from app.connections import duck, files
from app.connections.config import ConnConfig
from app.connections.engines import VENDOR_TYPES, build_engine
from app.connections.guard import AddressRefused, resolve

TOTAL_LIMIT_SECONDS = 20
REACH_TIMEOUT = 5

UNENCRYPTED = "The connection to this server isn't encrypted. Turn on SSL in the connection if the server supports it."
CAN_WRITE = "This login can change data. Use a login that can only read."
NOT_VERIFIED = "The server's certificate wasn't verified."
NEEDS_TLS = 'The server needs an encrypted connection. Tick "Encrypt the connection (SSL/TLS)".'
NO_TLS = "The server doesn't support encrypted connections."
BAD_CERT = "The server's certificate couldn't be verified."
SIGN_IN_FAILED = "Signing in failed: the username or password (or key) was refused."


@dataclass
class StepResult:
    step: str
    ok: bool
    ms: int


@dataclass
class Outcome:
    ok: bool
    message: str
    duration_ms: int
    failed_step: str | None = None
    server_version: str | None = None
    warnings: list[str] = field(default_factory=list)
    read_only_verified: bool | None = None
    steps: list[StepResult] = field(default_factory=list)


class StepFailed(Exception):
    def __init__(self, step: str, message: str) -> None:
        super().__init__(message)
        self.step = step
        self.message = message


def _ms(start: float) -> int:
    return max(0, round((time.perf_counter() - start) * 1000))


def reach_message(host: str, port: int | None) -> str:
    return (
        f"Couldn't reach {host} on port {port}. Check the port and that the server accepts connections from this app."
    )


def open_message(database: str | None) -> str:
    name = database or "(default)"
    return f'Signed in, but couldn\'t open database "{name}". Check the name and that this login may use it.'


def _first_line(exc: BaseException) -> str:
    original = getattr(exc, "orig", None) or exc
    text_value = str(original).strip()
    line = text_value.splitlines()[0] if text_value else type(original).__name__
    return line[:300]


def classify(cfg: ConnConfig, exc: BaseException) -> StepFailed:
    """Map a driver error to the step it belongs to, with the plan's message."""
    original = getattr(exc, "orig", None) or exc
    message = str(original).lower()
    code = original.args[0] if getattr(original, "args", None) and isinstance(original.args[0], int) else None

    # MySQL / MariaDB error numbers.
    if code in (1045, 1698):
        return StepFailed("sign_in", SIGN_IN_FAILED)
    if code in (1044, 1049):
        return StepFailed("open", open_message(cfg.database_name))
    if code == 3159 or "insecure transport" in message:
        return StepFailed("encrypt", NEEDS_TLS)
    if code in (2003, 2005, 2013):
        return StepFailed("reach", reach_message(cfg.host or "", cfg.port_or_default))

    if "does not support ssl" in message or "server does not support ssl" in message or "ssl is not enabled" in message:
        return StepFailed("encrypt", NO_TLS)
    if (
        "certificate verify failed" in message
        or "root certificate" in message
        or ("certificate" in message and ("verify" in message or "invalid" in message))
    ):
        return StepFailed("encrypt", BAD_CERT)
    if ("no encryption" in message and "pg_hba" in message) or "ssl required" in message or "requires ssl" in message:
        return StepFailed("encrypt", NEEDS_TLS)
    if re.search(
        r"database .* does not exist|unknown database|cannot open database|not authorized .* database", message
    ):
        return StepFailed("open", open_message(cfg.database_name))
    if "permission denied for database" in message or "not allowed to access database" in message:
        return StepFailed("open", open_message(cfg.database_name))
    if re.search(
        r"password|authentication failed|login failed|access denied|role .* does not exist|invalid username|"
        r"incorrect username|jwt|private key|invalid credentials|unauthorized|security token|signature",
        message,
    ):
        return StepFailed("sign_in", SIGN_IN_FAILED)
    if "timeout" in message or "timed out" in message or "connection refused" in message:
        return StepFailed("reach", reach_message(cfg.host or "", cfg.port_or_default))
    return StepFailed("sign_in", f"Couldn't sign in: {_first_line(exc)}")


# --- Probes per engine ------------------------------------------------------------------------------


def _scalar(conn: SAConnection, sql: str) -> Any:
    return conn.execute(text(sql)).scalar()


def is_encrypted(cfg: ConnConfig, conn: SAConnection) -> bool | None:
    """Whether this session is really encrypted; None when the engine can't say."""
    try:
        if cfg.db_type == "postgres":
            return bool(_scalar(conn, "SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()"))
        if cfg.db_type in ("mysql", "mariadb"):
            row = conn.execute(text("SHOW SESSION STATUS LIKE 'Ssl_cipher'")).first()
            return bool(row and row[1])
        if cfg.db_type == "mssql":
            value = _scalar(conn, "SELECT encrypt_option FROM sys.dm_exec_connections WHERE session_id = @@SPID")
            return str(value).upper() == "TRUE"
    except Exception:
        return None
    if cfg.db_type in ("clickhouse", "oracle", "redshift"):
        return cfg.tls_enabled
    return None


def _mysql_grants_read_only(conn: SAConnection) -> bool:
    allowed = {"SELECT", "SHOW VIEW", "USAGE", "SHOW DATABASES", "PROCESS", "REPLICATION CLIENT", "EXECUTE"}
    for row in conn.execute(text("SHOW GRANTS")):
        grant = str(row[0]).upper()
        match = re.match(r"GRANT (.+?) ON ", grant)
        if not match:
            continue  # role grants ("GRANT `role` TO ...")
        privileges = {p.strip() for p in match.group(1).split(",")}
        if "ALL PRIVILEGES" in privileges or not privileges <= allowed:
            return False
    return True


PG_READ_ONLY = """
SELECT
  (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) AS is_super,
  coalesce((SELECT 'default_transaction_read_only=on' = ANY (rolconfig) FROM pg_roles
            WHERE rolname = current_user), false) AS role_read_only,
  EXISTS (
    SELECT 1 FROM information_schema.tables t
    WHERE t.table_schema NOT IN ('pg_catalog', 'information_schema')
      AND (has_table_privilege(quote_ident(t.table_schema) || '.' || quote_ident(t.table_name), 'INSERT')
        OR has_table_privilege(quote_ident(t.table_schema) || '.' || quote_ident(t.table_name), 'UPDATE')
        OR has_table_privilege(quote_ident(t.table_schema) || '.' || quote_ident(t.table_name), 'DELETE'))
  ) OR EXISTS (
    SELECT 1 FROM pg_namespace n
    WHERE n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
      AND has_schema_privilege(n.oid, 'CREATE')
  ) AS can_write
"""


def read_only_check(cfg: ConnConfig, conn: SAConnection) -> bool | None:
    """True: the login can only read. False: it can change data. None: not checked on this engine (4.8)."""
    try:
        if cfg.db_type == "postgres":
            row = conn.execute(text(PG_READ_ONLY)).one()
            if row.is_super:
                return False
            if row.role_read_only:
                return True
            return not row.can_write
        if cfg.db_type in ("mysql", "mariadb"):
            return _mysql_grants_read_only(conn)
        if cfg.db_type == "mssql":
            count = _scalar(
                conn,
                "SELECT COUNT(*) FROM fn_my_permissions(NULL, 'DATABASE') "
                "WHERE permission_name IN ('INSERT', 'UPDATE', 'DELETE', 'ALTER')",
            )
            return int(count or 0) == 0
        if cfg.db_type == "clickhouse":
            return int(_scalar(conn, "SELECT getSetting('readonly')") or 0) > 0
    except Exception:
        return None
    return None


def server_version(cfg: ConnConfig, conn: SAConnection) -> str | None:
    if cfg.db_type == "bigquery":
        return None
    query = cfg.spec.version_query
    if not query:
        return None
    try:
        value = str(_scalar(conn, query) or "").strip()
    except Exception:
        return None
    if cfg.db_type == "postgres":
        value = value.split(" ")[0]  # "16.6 (Debian 16.6-1.pgdg120+1)" -> "16.6"
    if cfg.db_type in ("mysql", "mariadb"):
        value = value.split("-")[0] if cfg.db_type == "mysql" else value.split("-MariaDB")[0]
    if cfg.db_type == "redshift":
        match = re.search(r"Redshift ([\d.]+)", value)
        value = match.group(1) if match else value[:40]
    return value[:64] or None


# --- The routine --------------------------------------------------------------------------------------


def success_message(cfg: ConnConfig, version: str | None, sign_in_ms: int, warnings: list[str]) -> str:
    label = cfg.spec.label if not version else f"{cfg.spec.label} {version}"
    message = f"Connected ({label}, {sign_in_ms} ms)"
    if warnings:
        message += ". " + " ".join(warnings)
    return message


def test_files(cfg: ConnConfig) -> Outcome:
    start = time.perf_counter()
    try:
        with duck.open_files(cfg.tables) as con:
            totals = []
            for table in cfg.tables:
                count = con.execute(f"SELECT count(*) FROM {duck.quote_ident(table.table_name)}").fetchone()  # noqa: S608 - names and paths go through quote_ident / quote_literal
                columns = con.execute(f"DESCRIBE {duck.quote_ident(table.table_name)}").fetchall()
                totals.append((int(count[0]) if count else 0, len(columns)))
    except Exception as exc:
        message = f"The stored data couldn't be read: {_first_line(exc)}"
        return Outcome(
            False, message, _ms(start), failed_step="schema", steps=[StepResult("schema", False, _ms(start))]
        )
    rows = sum(t[0] for t in totals)
    name = cfg.file_name or files.file_label(cfg.spec)
    if len(totals) == 1:
        message = f"Read {rows:,} rows and {totals[0][1]} columns from {name}."
    else:
        message = f"Read {len(totals)} tables and {rows:,} rows from {name}."
    return Outcome(
        True,
        message,
        _ms(start),
        server_version=f"DuckDB {duck.version()}",
        read_only_verified=None,
        steps=[StepResult("schema", True, _ms(start))],
    )


def run(cfg: ConnConfig) -> Outcome:
    if cfg.spec.is_app:  # phase 13: each app connector checks its own source (plan 13 4.12)
        from app.connectors import readers

        return readers.test(cfg)
    if cfg.spec.is_file:
        return test_files(cfg)
    start = time.perf_counter()
    steps: list[StepResult] = []
    try:
        return _run_server(cfg, start, steps)
    except StepFailed as failed:
        steps.append(StepResult(failed.step, False, _ms(start)))
        return Outcome(False, failed.message, _ms(start), failed_step=failed.step, steps=steps)


def _run_server(cfg: ConnConfig, start: float, steps: list[StepResult]) -> Outcome:
    address: str | None = None
    port = cfg.port_or_default
    if cfg.db_type not in VENDOR_TYPES:
        # 1. Address
        step_start = time.perf_counter()
        try:
            address = resolve(cfg.host or "", port).address
        except AddressRefused as refused:
            raise StepFailed("address", refused.message) from refused
        steps.append(StepResult("address", True, _ms(step_start)))
        # 2. Reach
        step_start = time.perf_counter()
        try:
            with socket.create_connection((address, port or 0), timeout=REACH_TIMEOUT):
                pass
        except OSError as exc:
            raise StepFailed("reach", reach_message(cfg.host or "", port)) from exc
        steps.append(StepResult("reach", True, _ms(step_start)))

    # 3-5. Encrypt, sign in, open: one connect call; the driver's error says which step failed.
    engine = build_engine(cfg, address, pooled=False)
    try:
        step_start = time.perf_counter()
        try:
            conn = engine.connect()
        except Exception as exc:
            raise classify(cfg, exc) from exc
        sign_in_ms = _ms(step_start)
        steps.append(StepResult("sign_in", True, sign_in_ms))
        with conn:
            warnings: list[str] = []
            encrypted = is_encrypted(cfg, conn)
            if cfg.tls_enabled and encrypted is False:
                raise StepFailed("encrypt", NO_TLS)
            # 6. Schema and version.
            step_start = time.perf_counter()
            version = server_version(cfg, conn)
            try:
                inspect(conn).get_schema_names()
            except Exception as exc:
                raise StepFailed("schema", f"Signed in, but couldn't read the schema: {_first_line(exc)}") from exc
            steps.append(StepResult("schema", True, _ms(step_start)))
            if time.perf_counter() - start > TOTAL_LIMIT_SECONDS:
                raise StepFailed(
                    "schema", "The test took longer than 20 seconds. Try again, or check the server's load."
                )
            # 7. Read-only, then the warnings.
            read_only = read_only_check(cfg, conn)
            if cfg.spec.has_host and encrypted is False:
                warnings.append(UNENCRYPTED)
            if cfg.tls_enabled and cfg.tls_mode == "require" and encrypted:
                warnings.append(NOT_VERIFIED)
            if read_only is False:
                warnings.append(CAN_WRITE)
    finally:
        engine.dispose()
    return Outcome(
        True,
        success_message(cfg, version, sign_in_ms, warnings),
        _ms(start),
        server_version=version,
        warnings=warnings,
        read_only_verified=read_only,
        steps=steps,
    )
