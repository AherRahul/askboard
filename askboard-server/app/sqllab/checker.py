"""The checks before a query runs, Format, and the page window (plan 02 sections 4.1, 4.2 step 3 and 4.6).

Every statement is parsed with sqlglot in the connection's dialect (phase 01's registry) before it goes
anywhere near a database:

- it must parse (the message gives sqlglot's line and column);
- exactly one statement (a trailing `;` is fine);
- read-only unless the connection allows it: SELECT, WITH ... SELECT, UNION and friends, VALUES, SHOW,
  DESCRIBE and EXPLAIN of those. CREATE TABLE AS needs "Allow CREATE TABLE AS", CREATE VIEW AS needs
  "Allow CREATE VIEW AS", anything else that changes data or tables needs "Allow DDL and DML";
- uploaded files never reach the disk or the network: file-reading functions, paths used as tables,
  ATTACH, COPY, INSTALL, LOAD, SET, PRAGMA and friends are refused whatever the options (DuckDB's own
  external access is off too, phase 01);
- on databases, a short list of functions that act on the server rather than read data is refused.

The database's own read-only session (phase 01's engines) stays on underneath, so these checks are the
friendly message, not the only lock.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

from app.connections.config import ConnConfig
from app.core.envelope import ApiError

# sqlglot logs a warning for every statement it keeps as a raw Command (EXPLAIN, LOAD...); that is expected.
logging.getLogger("sqlglot").setLevel(logging.ERROR)

EMPTY = "Write a query to run."
MULTIPLE = "Run one statement at a time."
READ_ONLY = (
    "The SQL editor only runs queries that read data here. Statements that change data or tables need "
    '"Allow DDL and DML" on the source.'
)
NEEDS_CTAS = (
    'The SQL editor only runs queries that read data here. CREATE TABLE AS needs "Allow CREATE TABLE AS" on the source.'
)
NEEDS_CVAS = (
    'The SQL editor only runs queries that read data here. CREATE VIEW AS needs "Allow CREATE VIEW AS" on the source.'
)
FILE_FUNCTION = "This function isn't available on uploaded files."
FILE_COMMAND = "This command isn't available on uploaded files."
FILE_PATH = "Only this source's tables can be queried here."

# Uploaded files: functions that read files, other databases or run SQL text (DuckDB names).
FILE_BLOCKED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "parquet_scan", "parquet_metadata", "parquet_schema",
    "parquet_file_metadata", "parquet_kv_metadata", "read_json", "read_json_auto", "read_json_objects",
    "read_json_objects_auto", "read_ndjson", "read_ndjson_auto", "read_ndjson_objects", "read_text",
    "read_blob", "read_xlsx", "glob", "sqlite_scan", "sqlite_attach", "postgres_scan", "postgres_attach",
    "postgres_query", "mysql_scan", "mysql_query", "iceberg_scan", "delta_scan", "st_read", "query",
    "query_table", "getenv", "duckdb_secrets", "duckdb_extensions", "install", "load",
}  # fmt: skip
# Uploaded files: statements refused whatever the connection allows.
FILE_BLOCKED_STATEMENTS: tuple[type[exp.Expression], ...] = (
    exp.Attach, exp.Detach, exp.Copy, exp.Install, exp.Pragma, exp.Set, exp.Use,
)  # fmt: skip
FILE_BLOCKED_COMMANDS = {
    "ATTACH", "DETACH", "COPY", "INSTALL", "LOAD", "SET", "RESET", "PRAGMA", "CALL", "EXPORT", "IMPORT",
    "CHECKPOINT", "FORCE", "USE", "VACUUM",
}  # fmt: skip
# Databases: functions that read the server's files, change settings or stop other sessions.
SERVER_BLOCKED_FUNCTIONS = {
    "set_config", "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file", "lo_import",
    "lo_export", "lo_from_bytea", "lo_put", "dblink", "dblink_exec", "dblink_connect", "pg_terminate_backend",
    "pg_cancel_backend", "pg_reload_conf", "pg_rotate_logfile", "pg_promote", "pg_switch_wal",
    "pg_create_restore_point", "load_file", "sys_exec", "sys_eval", "xp_cmdshell",
}  # fmt: skip

READ_STATEMENTS: tuple[type[exp.Expression], ...] = (
    exp.Select, exp.SetOperation, exp.Values, exp.Show, exp.Describe, exp.Summarize, exp.Pivot,
)  # fmt: skip
READ_COMMANDS = {"SHOW", "DESCRIBE", "DESC"}
WRITE_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.TruncateTable,
    exp.Grant, exp.Revoke, exp.Comment, exp.Copy, exp.Attach, exp.Detach, exp.Install, exp.Pragma, exp.Set,
    exp.Use, exp.Command,
)  # fmt: skip
# What EXPLAIN may carry before the statement it explains.
EXPLAIN_OPTIONS = re.compile(
    r"^\s*(ANALY[SZ]E|VERBOSE|COSTS|BUFFERS|SETTINGS|WAL|TIMING|SUMMARY|FORMAT\s*=?\s*\w+|USING\s+\w+"
    r"|\([^)]*\)|QUERY\s+PLAN|PLAN|PIPELINE|SYNTAX|AST|ESTIMATE|EXTENDED|QUERYTREE)\b\s*",
    re.IGNORECASE,
)
PATH_LIKE = re.compile(
    r"[/\\]|://|\.(csv|tsv|txt|parquet|json|jsonl|ndjson|xlsx?|db|sqlite3?|duckdb|gz|zst|arrow)$", re.IGNORECASE
)


@dataclass(frozen=True)
class Checked:
    statement: exp.Expr
    text: str  # what runs: the user's SQL without the trailing semicolons
    reads_only: bool
    dialect: str


def invalid(message: str, details: dict[str, int] | None = None) -> ApiError:
    return ApiError(400, "invalid_query", message, details)


def refused(message: str, code: str = "statement_not_allowed") -> ApiError:
    return ApiError(400, code, message)


def dialect_of(cfg: ConnConfig) -> str:
    return cfg.spec.dialect or ("duckdb" if cfg.spec.is_file else "postgres")


def strip_trailing(sql: str) -> str:
    """The SQL without trailing whitespace and semicolons (drivers such as Oracle's refuse them)."""
    return re.sub(r"[\s;]+$", "", sql)


def parse(sql: str, dialect: str) -> list[exp.Expr]:
    """All statements in the text; raises the plan's `invalid_query` when sqlglot can't read it."""
    try:
        return [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except ParseError as err:
        first = err.errors[0] if err.errors else {}
        description = re.sub(r"\s*but got <Token.*$", "", str(first.get("description") or "Invalid SQL"), flags=re.S)
        line, col = first.get("line"), first.get("col")
        if line and col:
            return _raise(invalid(f"Couldn't read the SQL: {description} (line {line}, column {col}).",
                                  {"line": int(line), "col": int(col)}))  # fmt: skip
        return _raise(invalid(f"Couldn't read the SQL: {description}."))
    except TokenError:
        return _raise(invalid("Couldn't read the SQL: a quote or quoted name isn't closed."))


def _raise(error: ApiError) -> list[exp.Expr]:
    raise error


def _function_name(node: exp.Func) -> str:
    return (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()


def _explained(statement: exp.Expr, dialect: str) -> exp.Expr | None:
    """The statement inside `EXPLAIN [options] <statement>`, or None when it can't be read."""
    rest = statement.expression
    text = rest.this if isinstance(rest, exp.Literal) else str(rest or "")
    previous = None
    while previous != text:
        previous, text = text, EXPLAIN_OPTIONS.sub("", text, count=1)
    try:
        inner = [s for s in sqlglot.parse(text, read=dialect) if s is not None]
    except (ParseError, TokenError):
        return None
    return inner[0] if len(inner) == 1 else None


def _command_name(statement: exp.Expr) -> str:
    return str(statement.this).upper() if isinstance(statement, exp.Command) else ""


def _is_read(statement: exp.Expr, dialect: str) -> bool:
    """Reads data and changes nothing, anywhere in the tree."""
    command = _command_name(statement)
    if command == "EXPLAIN":
        inner = _explained(statement, dialect)
        return inner is not None and _is_read(inner, dialect)
    if command:
        return command in READ_COMMANDS
    if not isinstance(statement, READ_STATEMENTS):
        return False
    for node in statement.walk():
        if isinstance(node, WRITE_NODES):
            return False
        if isinstance(node, exp.Select) and (node.args.get("into") or node.args.get("locks")):
            return False  # SELECT ... INTO makes a table; FOR UPDATE takes locks
    return True


def _check_files(statement: exp.Expr) -> None:
    if isinstance(statement, FILE_BLOCKED_STATEMENTS) or _command_name(statement) in FILE_BLOCKED_COMMANDS:
        raise refused(FILE_COMMAND)
    for node in statement.walk():
        if isinstance(node, FILE_BLOCKED_STATEMENTS):
            raise refused(FILE_COMMAND)
        if isinstance(node, exp.Func) and _function_name(node) in FILE_BLOCKED_FUNCTIONS:
            raise refused(FILE_FUNCTION)
        if isinstance(node, exp.Table) and isinstance(node.this, exp.Identifier) and PATH_LIKE.search(node.name):
            raise refused(FILE_PATH)


def _check_server_functions(statement: exp.Expr) -> None:
    for node in statement.find_all(exp.Func):
        name = _function_name(node)
        if name in SERVER_BLOCKED_FUNCTIONS:
            raise refused(f"The function {name} isn't available in the SQL editor.")


def check(sql: str, cfg: ConnConfig) -> Checked:
    """Parse and check one statement for this connection; raises 400 with the plan's messages."""
    dialect = dialect_of(cfg)
    statements = parse(sql, dialect)
    if not statements:
        raise invalid(EMPTY)
    if len(statements) > 1:
        raise refused(MULTIPLE, "multiple_statements")
    statement = statements[0]

    if cfg.spec.is_file:
        _check_files(statement)
    else:
        _check_server_functions(statement)

    reads_only = _is_read(statement, dialect)
    if not reads_only:
        options = cfg.metadata_json
        allowed = bool(options.get("allow_ddl_dml"))
        if isinstance(statement, exp.Create) and not allowed:
            kind = str(statement.args.get("kind") or "").upper()
            if kind == "TABLE" and statement.expression is not None:
                if not options.get("allow_ctas"):
                    raise refused(NEEDS_CTAS)
                allowed = True
            elif kind == "VIEW":
                if not options.get("allow_cvas"):
                    raise refused(NEEDS_CVAS)
                allowed = True
        if isinstance(statement, exp.Select) and statement.args.get("into") and options.get("allow_ctas"):
            allowed = True
        if not allowed:
            raise refused(READ_ONLY)
    return Checked(statement=statement, text=strip_trailing(sql), reads_only=reads_only, dialect=dialect)


# --- Format (4.6) ----------------------------------------------------------------------------------------


def format_sql(sql: str, dialect: str) -> str:
    """sqlglot's pretty layout: 2-space indent, keywords upper case, comments kept."""
    statements = parse(sql, dialect)
    if not statements:
        return sql
    return ";\n\n".join(s.sql(dialect=dialect, pretty=True) for s in statements)


# --- The page window (4.2 step 3) --------------------------------------------------------------------------

# T-SQL and Oracle need an ORDER BY for OFFSET, so there only the row count goes into the SQL and the rows
# before the page are skipped as they arrive.
NO_NATIVE_OFFSET = {"tsql", "oracle"}


UNKNOWN = -1  # a LIMIT or OFFSET that is an expression, not a number we can reason about


def _literal_int(node: exp.Expr | None) -> int | None:
    """The number of a literal LIMIT / OFFSET, None when there is none, UNKNOWN for an expression."""
    if node is None:
        return None
    if isinstance(node, exp.Literal) and node.is_int:
        return int(node.this)
    return UNKNOWN


def _limit_and_offset(statement: exp.Query) -> tuple[int | None, int | None]:
    limit = statement.args.get("limit")
    if isinstance(limit, exp.Fetch):
        count = _literal_int(limit.args.get("count"))
    elif isinstance(limit, exp.Limit):
        count = _literal_int(limit.expression)
    else:
        count = None if limit is None else UNKNOWN
    offset = statement.args.get("offset")
    return count, (None if offset is None else _literal_int(offset.expression))


def page_sql(checked: Checked, offset: int, take: int) -> tuple[str, int]:
    """The SQL that returns rows [offset, offset + take) of the query, and how many leading rows to skip.

    A LIMIT the user wrote is kept when it is smaller. Anything that isn't a plain query (SHOW, DESCRIBE,
    writes) runs as written and is read row by row instead.
    """
    statement = checked.statement
    if not isinstance(statement, (exp.Select, exp.SetOperation)) or statement.args.get("into"):
        return checked.text, offset
    count, own_offset = _limit_and_offset(statement)
    if UNKNOWN in (count, own_offset):
        return checked.text, offset
    try:
        if own_offset is None and checked.dialect not in NO_NATIVE_OFFSET:
            want = take if count is None else max(0, min(take, count - offset))
            query = statement.copy().limit(want)
            if offset:
                query = query.offset(offset)
            return query.sql(dialect=checked.dialect), 0
        need = offset + take
        if count is not None and count <= need:
            return checked.text, offset
        return statement.copy().limit(need).sql(dialect=checked.dialect), offset
    except Exception:
        return checked.text, offset
