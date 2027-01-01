"""The SQL checks, Format and the page window (plan 02 sections 4.1, 4.2 step 3 and 4.6). No database needed."""

from __future__ import annotations

from typing import Any

import pytest

from app.connections import registry
from app.connections.config import ConnConfig
from app.core.envelope import ApiError
from app.sqllab import checker

BROKEN = (
    "SELECT region, category, SUM(revenue) AS revenue, COUNT(*) AS days\n"
    "FROM demo_salesGROUP BY region, category\nORDER BY revenue DESC"
)
DEMO = (
    "SELECT region, category, SUM(revenue) AS revenue, COUNT(*) AS days\n"
    "FROM demo_sales\nGROUP BY region, category\nORDER BY revenue DESC"
)


def cfg(db_type: str = "csv", **options: Any) -> ConnConfig:
    spec = registry.get_type(db_type)
    assert spec is not None
    return ConnConfig(spec=spec, metadata_json=dict(options))


def refusal(sql: str, config: ConnConfig) -> ApiError:
    with pytest.raises(ApiError) as caught:
        checker.check(sql, config)
    return caught.value


# --- Parsing ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("db_type", ["csv", "postgres", "mysql"])
def test_the_broken_demo_query_message(db_type: str) -> None:
    error = refusal(BROKEN, cfg(db_type))
    assert error.status == 400
    assert error.code == "invalid_query"
    assert error.message == "Couldn't read the SQL: Invalid expression / Unexpected token (line 2, column 30)."
    assert error.details == {"line": 2, "col": 30}


def test_unclosed_quote_and_internal_token_text_are_readable() -> None:
    assert refusal("SELECT 'abc", cfg()).message == "Couldn't read the SQL: a quote or quoted name isn't closed."
    message = refusal("SELECT 1 FROM", cfg()).message
    assert "<Token" not in message
    assert message.startswith("Couldn't read the SQL: Expected table name")


def test_empty_and_comment_only_sql() -> None:
    assert refusal("   ", cfg()).message == "Write a query to run."
    assert refusal("-- nothing here", cfg()).message == "Write a query to run."


def test_one_statement_at_a_time_but_a_trailing_semicolon_is_fine() -> None:
    error = refusal("SELECT 1; SELECT 2", cfg())
    assert (error.code, error.message) == ("multiple_statements", "Run one statement at a time.")
    checked = checker.check("SELECT 1 AS ready;  \n", cfg())
    assert checked.text == "SELECT 1 AS ready"
    assert checked.reads_only


# --- Read-only -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM demo_sales",
        "FROM demo_sales",
        "WITH a AS (SELECT 1 AS x) SELECT * FROM a",
        "SELECT 1 UNION ALL SELECT 2",
        "VALUES (1), (2)",
        "DESCRIBE demo_sales",
        "SHOW TABLES",
        "EXPLAIN SELECT * FROM demo_sales",
    ],
)
def test_reads_pass(sql: str) -> None:
    assert checker.check(sql, cfg()).reads_only


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM demo_sales",
        "UPDATE t SET a = 1",
        "INSERT INTO t VALUES (1)",
        "DROP TABLE t",
        "TRUNCATE t",
        "ALTER TABLE t ADD COLUMN a INT",
        "GRANT SELECT ON t TO someone",
        "WITH gone AS (DELETE FROM t RETURNING *) SELECT * FROM gone",
        "SELECT * INTO copy_of_t FROM t",
        "SELECT * FROM t FOR UPDATE",
        "EXPLAIN ANALYZE DELETE FROM t",
        "VACUUM",
    ],
)
def test_statements_that_change_things_are_refused_on_a_read_only_database(sql: str) -> None:
    error = refusal(sql, cfg("postgres"))
    assert error.code == "statement_not_allowed"
    assert error.message == checker.READ_ONLY


def test_allow_ddl_and_dml_lets_writes_through() -> None:
    checked = checker.check("DELETE FROM t WHERE id = 1", cfg("postgres", allow_ddl_dml=True))
    assert not checked.reads_only


def test_create_table_as_and_create_view_as_need_their_own_options() -> None:
    assert refusal("CREATE TABLE t2 AS SELECT 1 AS a", cfg("postgres")).message == checker.NEEDS_CTAS
    assert refusal("CREATE VIEW v AS SELECT 1 AS a", cfg("postgres")).message == checker.NEEDS_CVAS
    checker.check("CREATE TABLE t2 AS SELECT 1 AS a", cfg("postgres", allow_ctas=True))
    checker.check("SELECT * INTO t3 FROM t", cfg("postgres", allow_ctas=True))
    checker.check("CREATE VIEW v AS SELECT 1 AS a", cfg("postgres", allow_cvas=True))
    # A plain CREATE TABLE is DDL: only "Allow DDL and DML" lets it through.
    assert refusal("CREATE TABLE t4 (a INT)", cfg("postgres", allow_ctas=True)).message == checker.READ_ONLY


def test_server_functions_that_act_on_the_server_are_refused() -> None:
    error = refusal("SELECT set_config('default_transaction_read_only', 'off', false)", cfg("postgres"))
    assert error.message == "The function set_config isn't available in the SQL editor."
    assert refusal("SELECT pg_read_file('/etc/passwd')", cfg("postgres", allow_ddl_dml=True)).code == (
        "statement_not_allowed"
    )


# --- Uploaded files ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM read_parquet('/data/storage/org_2/connections/9/t.parquet')",
        "SELECT * FROM glob('/data/*')",
        "SELECT * FROM sqlite_scan('x.db', 't')",
        "SELECT * FROM query('SELECT 1')",
    ],
)
def test_file_reading_functions_are_refused_even_with_ddl_allowed(sql: str) -> None:
    error = refusal(sql, cfg("csv", allow_ddl_dml=True))
    assert (error.code, error.message) == ("statement_not_allowed", checker.FILE_FUNCTION)


def test_paths_used_as_tables_are_refused() -> None:
    assert refusal("SELECT * FROM '/etc/passwd'", cfg()).message == checker.FILE_PATH
    assert refusal("SELECT * FROM 'other.parquet'", cfg()).message == checker.FILE_PATH


@pytest.mark.parametrize(
    "sql", ["ATTACH 'x.db'", "COPY demo_sales TO 'out.csv'", "INSTALL httpfs", "LOAD httpfs", "SET threads = 64"]
)
def test_file_commands_are_refused_whatever_the_options(sql: str) -> None:
    assert refusal(sql, cfg("csv", allow_ddl_dml=True)).message == checker.FILE_COMMAND


# --- Format (4.6) -----------------------------------------------------------------------------------------------


def test_format_gives_eleven_lines() -> None:
    assert checker.format_sql(DEMO, "duckdb") == (
        "SELECT\n  region,\n  category,\n  SUM(revenue) AS revenue,\n  COUNT(*) AS days\nFROM demo_sales\n"
        "GROUP BY\n  region,\n  category\nORDER BY\n  revenue DESC"
    )


def test_format_refuses_what_does_not_parse() -> None:
    with pytest.raises(ApiError) as caught:
        checker.format_sql(BROKEN, "duckdb")
    assert caught.value.code == "invalid_query"


# --- The page window --------------------------------------------------------------------------------------------


def window(sql: str, db_type: str, offset: int, take: int) -> tuple[str, int]:
    return checker.page_sql(checker.check(sql, cfg(db_type)), offset, take)


def test_page_window_uses_limit_and_offset_where_the_dialect_has_them() -> None:
    assert window("SELECT a FROM t ORDER BY a", "postgres", 0, 501) == ("SELECT a FROM t ORDER BY a LIMIT 501", 0)
    assert window("SELECT a FROM t ORDER BY a", "postgres", 500, 501) == (
        "SELECT a FROM t ORDER BY a LIMIT 501 OFFSET 500",
        0,
    )
    # A smaller LIMIT the user wrote is kept (rows 500 on of a LIMIT 600 query: 100 left).
    assert window("SELECT a FROM t LIMIT 600", "postgres", 500, 501) == ("SELECT a FROM t LIMIT 100 OFFSET 500", 0)
    assert window("SELECT 1 UNION SELECT 2", "postgres", 0, 501) == ("SELECT 1 UNION SELECT 2 LIMIT 501", 0)


def test_page_window_on_sql_server_and_oracle_skips_rows_as_they_arrive() -> None:
    assert window("SELECT a FROM t ORDER BY a", "mssql", 500, 501) == ("SELECT TOP 1001 a FROM t ORDER BY a", 500)
    assert window("SELECT a FROM t ORDER BY a", "oracle", 0, 501) == (
        "SELECT a FROM t ORDER BY a FETCH FIRST 501 ROWS ONLY",
        0,
    )


def test_page_window_leaves_other_statements_alone() -> None:
    assert window("SHOW TABLES", "csv", 500, 501) == ("SHOW TABLES", 500)
    assert window("SELECT a FROM t LIMIT 5 OFFSET 2", "postgres", 0, 501) == ("SELECT a FROM t LIMIT 5 OFFSET 2", 0)
