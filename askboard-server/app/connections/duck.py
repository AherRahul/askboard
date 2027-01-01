"""DuckDB over a file connection's Parquet files (plan 01 section 4.10, "Querying").

Each call opens an in-memory DuckDB, makes one view per stored table over `read_parquet`, then locks the
database down: only those exact files may be read (`allowed_paths`), nothing else on disk or the network
(`enable_external_access = false`), no extensions, and the settings can't be changed back
(`lock_configuration`). An exact path list, not a folder: a folder allow-list would let SQL write files
into it (checked against DuckDB 2.0).

Phase 02's query runner uses the same `open_files`. Phase 03 also makes each view reachable through the
connection's one schema (`<schema>.<table>`), because a table dataset names its table that way.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

from app.connections.config import ConnConfig, StoredTable


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def file_schema(cfg: ConnConfig) -> str:
    """The one schema a file connection shows: its own table name (plan 01 section 4.10)."""
    return str(cfg.metadata_json.get("table_name") or (cfg.tables[0].table_name if cfg.tables else "main"))


@contextmanager
def open_files(
    tables: list[StoredTable], memory_limit: str = "1GB", threads: int = 2, schema: str | None = None
) -> Iterator[duckdb.DuckDBPyConnection]:
    con = duckdb.connect(":memory:", config={"memory_limit": memory_limit, "threads": threads})
    try:
        # `main` is DuckDB's own schema; any other name gets a schema of its own holding the same views.
        extra = schema if schema and schema != "main" else None
        if extra:
            con.execute(f"CREATE SCHEMA {quote_ident(extra)}")
        for table in tables:
            source = f"read_parquet({quote_literal(str(table.path))})"
            con.execute(f"CREATE VIEW {quote_ident(table.table_name)} AS SELECT * FROM {source}")  # noqa: S608 - names and paths go through quote_ident / quote_literal
            if extra:
                con.execute(
                    f"CREATE VIEW {quote_ident(extra)}.{quote_ident(table.table_name)} AS SELECT * FROM {source}"  # noqa: S608 - names and paths go through quote_ident / quote_literal
                )
        paths = ", ".join(quote_literal(str(t.path)) for t in tables)
        con.execute(f"SET allowed_paths = [{paths}]")
        con.execute("SET autoinstall_known_extensions = false")
        con.execute("SET autoload_known_extensions = false")
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        yield con
    finally:
        con.close()


def describe_parquet(path: Path) -> tuple[list[dict[str, str]], int]:
    """The columns ([{name, type}] in DuckDB's type names) and row count of one Parquet file."""
    con = duckdb.connect(":memory:")
    try:
        literal = quote_literal(str(path))
        columns = [
            {"name": str(row[0]), "type": str(row[1])}
            for row in con.execute(f"DESCRIBE SELECT * FROM read_parquet({literal})").fetchall()  # noqa: S608 - names and paths go through quote_ident / quote_literal
        ]
        count = con.execute(f"SELECT count(*) FROM read_parquet({literal})").fetchone()  # noqa: S608 - names and paths go through quote_ident / quote_literal
        return columns, int(count[0]) if count else 0
    finally:
        con.close()


def version() -> str:
    return str(duckdb.__version__)
