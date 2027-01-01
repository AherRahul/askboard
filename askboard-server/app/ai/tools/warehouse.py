"""The warehouse tools (plan 08 section 4.6 rows 10, 22, 23 and 25): database connections, their schemas and
tables, and table structure with the Data Context text. Group `warehouse` (added with request_tools); every
tool needs `databases.read` and sees only connections in the member's reach and in the chat's scope.

Personal-data columns never carry sample values (4.7).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import context
from app.ai.tools.base import ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.registry import tool
from app.connections import metadata
from app.core.envelope import ApiError
from app.models import Connection, DataContextColumn

STEP = "Reading the table structure"
RIGHTS = ("databases.read",)
MAX_TABLES = 500  # inspect_schema lists at most this many tables
PII_NOTE = "Personal data: not sampled."


# --- Shared by the context and raw tools -----------------------------------------------------------------------


def connection_for(ctx: ToolContext, code: str) -> Connection:
    """The connection behind a `conn_` code, if the member reaches it and the chat's scope allows it."""
    connection_id = ctx.id_of("connection", code)
    ctx.check_scope(connection_id)
    try:
        return context.connection_row(ctx.db, ctx.auth, connection_id)
    except ApiError:
        raise not_found("connection", code) from None


def table_for(
    ctx: ToolContext, row: Connection, schema: str | None, table: str
) -> tuple[context.Listing, context.LiveTable]:
    listing = context.live_listing(ctx.db, row)
    found = listing.find(schema, table)
    if found is None:
        raise ToolError("not_found", context.NO_TABLE.format(name=table))
    return listing, found


def described_counts(db: Session, row: Connection) -> tuple[int, int | None]:
    """(described tables, total tables); total is None when the database can't be reached right now."""
    listing = context.live_or_none(db, row)
    stored = context.stored_tables(db, row.id)
    if listing is None:
        return sum(1 for t in stored.values() if context.is_described(t)), None
    live = {(t.schema, t.table) for t in listing.tables}
    described = sum(1 for key, t in stored.items() if key in live and context.is_described(t))
    return described, len(listing.tables)


def _column_values(column: DataContextColumn | context.ColumnRead) -> dict[str, Any]:
    if column.is_pii:
        return {"is_pii": True, "note": PII_NOTE}
    values = column.sample_values if isinstance(column, DataContextColumn) else column.values
    if values is not None:
        return {"values": values}
    return {"distinct_values": column.distinct_values}


class SchemaIn(BaseModel):
    connection: str = Field(description="The source's code (conn_...).")
    schema_name: str | None = Field(None, alias="schema", description="A schema; leave out for the default one.")


class TableIn(SchemaIn):
    table: str = Field(min_length=1, max_length=200)


class ColumnsIn(TableIn):
    columns: list[str] | None = Field(None, max_length=200, description="Only these columns.")


# --- Tools -----------------------------------------------------------------------------------------------------


class NoInput(BaseModel):
    pass


@tool(
    "list_connections",
    group="warehouse",
    input_model=NoInput,
    rights=RIGHTS,
    description="Sources the member can use, with how many of their tables are described.",
    step_label=STEP,
)
def list_connections(ctx: ToolContext, args: NoInput) -> ToolResult:
    rows = context.reachable_connections(ctx.db, ctx.auth, ctx.caller.scope_connection_id)
    out = []
    for row in rows:
        described, total = described_counts(ctx.db, row)
        out.append(
            {
                "connection": ctx.code("connection", row.id),
                "name": row.name,
                "engine": row.db_type,
                "described_tables": described,
                "total_tables": total,
            }
        )
    return ToolResult(content={"connections": out})


@tool(
    "inspect_schema",
    group="warehouse",
    input_model=SchemaIn,
    rights=RIGHTS,
    description="A source's schemas and tables, and which tables are described in the Data glossary.",
    step_label=STEP,
)
def inspect_schema(ctx: ToolContext, args: SchemaIn) -> ToolResult:
    row = connection_for(ctx, args.connection)
    listing = context.live_listing(ctx.db, row)
    stored = context.stored_tables(ctx.db, row.id)
    tables = listing.tables
    if args.schema_name:
        key = context.schema_key(listing, args.schema_name)
        tables = [t for t in tables if t.schema == key]
    shown = [
        {
            "schema": t.schema,
            "table": t.table,
            "type": t.kind,
            "described": context.is_described(stored.get((t.schema, t.table))),
        }
        for t in tables[:MAX_TABLES]
    ]
    content = {
        "schemas": listing.schemas,
        "default_schema": listing.default,
        "tables": shown,
        "total_tables": len(tables),
        "truncated": len(tables) > MAX_TABLES,
    }
    return ToolResult(content=content)


@tool(
    "describe_table",
    group="warehouse",
    input_model=TableIn,
    rights=RIGHTS,
    description="A table's columns and types, with the Data glossary description, labels and meanings.",
    step_label=STEP,
)
def describe_table(ctx: ToolContext, args: TableIn) -> ToolResult:
    row = connection_for(ctx, args.connection)
    listing, live = table_for(ctx, row, args.schema_name, args.table)
    stored = context.stored_table(ctx.db, row.id, live.schema, live.table)
    columns: list[dict[str, Any]]
    if stored is not None and stored.columns_read_at is not None:
        columns = [
            {"name": c.name, "type": c.type, "nullable": c.nullable, "label": c.label, "meaning": c.description}
            for c in context.stored_columns(ctx.db, [stored.id])[stored.id]
        ]
    else:
        columns = [
            {"name": c["name"], "type": c.get("type"), "nullable": c.get("nullable"), "label": None, "meaning": None}
            for c in metadata.columns(listing.cfg, live.actual_schema, live.table)
        ]
    content = {
        "connection": args.connection,
        "schema": live.schema,
        "table": live.table,
        "description": stored.description if stored is not None else None,
        "columns": columns,
    }
    return ToolResult(content=content)


@tool(
    "inspect_columns",
    group="warehouse",
    input_model=ColumnsIn,
    rights=RIGHTS,
    description=(
        "Column details and sample values (up to 20 distinct values, or how many there are). Personal data is "
        "never sampled."
    ),
    step_label=STEP,
)
def inspect_columns(ctx: ToolContext, args: ColumnsIn) -> ToolResult:
    row = connection_for(ctx, args.connection)
    listing, live = table_for(ctx, row, args.schema_name, args.table)
    stored = context.stored_table(ctx.db, row.id, live.schema, live.table)
    found: list[DataContextColumn | context.ColumnRead]
    if stored is not None and stored.columns_read_at is not None:
        found = list(context.stored_columns(ctx.db, [stored.id])[stored.id])
        source = "data_context"
    else:
        # Never read: read live now, without storing anything (Read Columns in Data Context stores it).
        found = list(context.read_table(ctx.db, row, listing, live).columns)
        source = "live"
    wanted = {c.lower() for c in args.columns} if args.columns else None
    columns = [
        {"name": c.name, "type": c.type, "nullable": c.nullable, **_column_values(c)}
        for c in found
        if wanted is None or c.name.lower() in wanted
    ]
    return ToolResult(content={"table": live.table, "schema": live.schema, "source": source, "columns": columns})
