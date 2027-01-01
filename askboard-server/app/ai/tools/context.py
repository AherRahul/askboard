"""The context tools (plan 08 section 4.6 rows 7, 18 and 42): what still needs describing, documenting a table,
and saving a verified answer. Group `context` (added with request_tools).

- `get_documentation_gaps` reads only: tables and columns of Data Context (`databases.read`), datasets,
  their columns and metrics (`datasets.read`) that have no description yet.
- `update_data_context` writes a table's description and its columns' labels and meanings (`databases.manage`),
  reading the table's columns first when they were never read. Recorded as an AI change
  (`data_context_table`, with the text before and after, so undo can put it back).
- `create_verified_query` saves a question and its SQL as "Not verified" (`saved_queries.manage`): only a
  person can mark it verified, after reviewing the SQL. Recorded as an AI change
  (`verified_answer`, undo deletes it).

Both writes are "Policy" writes: made straight away under the workspace's default write policy (phase 09 adds
"ask first").
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.ai import context, verified
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.registry import tool
from app.ai.tools.warehouse import connection_for, table_for
from app.core import audit
from app.core.envelope import ApiError
from app.governance import reach
from app.governance.policies import enforce
from app.models import Dataset, DatasetColumn, DatasetMetric

GAPS_LIMIT = 50  # items per list
GAP_CONNECTIONS = 10  # databases looked at when no connection is named
SAVE_STEP = "Saving the change"


def as_tool_error(err: ApiError) -> ToolError:
    """A service's refusal in words the model can act on: field messages instead of "Check the highlighted
    fields."."""
    fields = err.details.get("fields") if isinstance(err.details, dict) else None
    message = "; ".join(str(v) for v in fields.values()) if isinstance(fields, dict) and fields else err.message
    return ToolError(err.code, message, "refused" if err.status < 500 else "error")


# --- get_documentation_gaps -------------------------------------------------------------------------------------


class GapsIn(BaseModel):
    connection: str | None = Field(None, description="Only this source (conn_...).")
    dataset: str | None = Field(None, description="Only this dataset (ds_...).")


def _table_gaps(ctx: ToolContext, connection_code: str | None) -> dict[str, Any]:
    if connection_code is not None:
        rows = [connection_for(ctx, connection_code)]
    else:
        rows = context.reachable_connections(ctx.db, ctx.auth, ctx.caller.scope_connection_id)[:GAP_CONNECTIONS]
    tables: list[dict[str, Any]] = []
    columns: list[dict[str, Any]] = []
    for row in rows:
        listing = context.live_or_none(ctx.db, row)
        if listing is None:
            continue
        code = ctx.code("connection", row.id)
        stored = context.stored_tables(ctx.db, row.id)
        live = [stored.get((t.schema, t.table)) for t in listing.tables]
        by_table = context.stored_columns(ctx.db, [t.id for t in live if t is not None])
        for item, found in zip(listing.tables, live, strict=True):
            if not context.is_described(found):
                tables.append({"connection": code, "schema": item.schema, "table": item.table})
            for column in by_table.get(found.id, []) if found is not None else []:
                if not context.is_documented(column):
                    columns.append(
                        {"connection": code, "schema": item.schema, "table": item.table, "column": column.name}
                    )
    return {"tables": tables, "columns": columns}


def _dataset_gaps(ctx: ToolContext, dataset_code: str | None) -> dict[str, Any]:
    db, auth = ctx.db, ctx.auth
    query = select(Dataset).order_by(func.lower(Dataset.name), Dataset.id)
    if dataset_code is not None:
        query = query.where(Dataset.id == ctx.id_of("dataset", dataset_code))
    limit_clause = reach.clause(db, auth, "dataset", "datasets.read")
    if limit_clause is not None:
        query = query.where(limit_clause)
    if ctx.caller.scope_connection_id is not None:
        query = query.where(Dataset.connection_id == ctx.caller.scope_connection_id)
    found = list(db.scalars(query.limit(GAPS_LIMIT * 2)))
    if dataset_code is not None and not found:
        raise not_found("dataset", dataset_code)
    datasets: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    for dataset in found:
        code = ctx.code("dataset", dataset.id)
        hidden = {h.lower() for h in enforce.hidden_names(db, auth.user.id, dataset)}
        bare_columns = [
            str(name)
            for name, description in db.execute(
                select(DatasetColumn.column_name, DatasetColumn.description)
                .where(DatasetColumn.dataset_id == dataset.id)
                .order_by(DatasetColumn.position, DatasetColumn.id)
            )
            if not (description or "").strip() and str(name).lower() not in hidden
        ]
        if not (dataset.description or "").strip() or bare_columns:
            datasets.append(
                {
                    "dataset": code,
                    "name": dataset.name,
                    "described": bool((dataset.description or "").strip()),
                    "undescribed_columns": bare_columns[:GAPS_LIMIT],
                }
            )
        for metric in db.scalars(
            select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id, DatasetMetric.is_active.is_(True))
        ):
            if not (metric.description or "").strip():
                metrics.append({"dataset": code, "metric": metric.metric_name, "label": metric.label})
    return {"datasets": datasets, "metrics": metrics}


@tool(
    "get_documentation_gaps",
    group="context",
    input_model=GapsIn,
    any_rights=("databases.read", "datasets.read"),
    description="Which tables, columns, datasets and metrics still need describing.",
    step_label="Looking it up",
)
def get_documentation_gaps(ctx: ToolContext, args: GapsIn) -> ToolResult:
    content: dict[str, Any] = {"tables": [], "columns": [], "datasets": [], "metrics": []}
    wants_tables = args.connection is not None or args.dataset is None
    wants_datasets = args.dataset is not None or args.connection is None
    if wants_tables:
        if args.connection is not None:
            ctx.require("databases.read")
        if ctx.can("databases.read"):
            content.update(_table_gaps(ctx, args.connection))
    if wants_datasets:
        if args.dataset is not None:
            ctx.require("datasets.read")
        if ctx.can("datasets.read"):
            content.update(_dataset_gaps(ctx, args.dataset))
    totals = {key: len(value) for key, value in content.items()}
    trimmed = {key: value[:GAPS_LIMIT] for key, value in content.items()}
    return ToolResult(content={**trimmed, "totals": totals})


# --- update_data_context ---------------------------------------------------------------------------------------


class ColumnTextIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    label: str | None = Field(None, max_length=context.LABEL_MAX)
    meaning: str | None = Field(None, max_length=context.MEANING_MAX, description="What the column measures.")


class UpdateContextIn(BaseModel):
    connection: str = Field(description="The source's code (conn_...).")
    schema_name: str | None = Field(None, alias="schema", description="A schema; leave out for the default one.")
    table: str = Field(min_length=1, max_length=200)
    description: str | None = Field(
        None, max_length=context.DESCRIPTION_MAX, description="What the table holds, one row per what, its rules."
    )
    columns: list[ColumnTextIn] | None = Field(None, max_length=500)


@tool(
    "update_data_context",
    group="context",
    input_model=UpdateContextIn,
    risk="write",
    rights=("databases.manage",),
    description="Document a table in the Data glossary: its description and its columns' labels and meanings.",
    step_label=SAVE_STEP,
)
def update_data_context(ctx: ToolContext, args: UpdateContextIn) -> ToolResult:
    db, auth = ctx.db, ctx.auth
    found = connection_for(ctx, args.connection)
    try:
        row = context.connection_row(db, auth, found.id, context.MANAGE)
    except ApiError:
        raise not_found("connection", args.connection) from None
    listing, live = table_for(ctx, row, args.schema_name, args.table)
    stored = context.stored_table(db, row.id, live.schema, live.table)
    if args.columns and (stored is None or stored.columns_read_at is None):
        # Meanings attach to read columns: read them first, as "Read Columns" would.
        context.store_read(db, auth, row, live, context.read_table(db, row, listing, live))
        db.flush()
    texts = [
        context.ColumnText(
            name=c.name,
            label=c.label,
            description=c.meaning,
            sent=frozenset(k for k, v in (("label", c.label), ("description", c.meaning)) if v is not None),
        )
        for c in args.columns or []
    ]
    try:
        saved = context.apply_text(
            db,
            auth,
            row,
            live,
            description=args.description,
            description_sent=args.description is not None,
            columns=texts,
        )
    except ApiError as err:
        raise as_tool_error(err) from err
    audit.write(
        db,
        organization_id=ctx.organization_id,
        action="update",
        entity_type="data_context_table",
        entity_id=saved.row.id,
        before=saved.before,
        after=saved.after,
    )
    columns = context.stored_columns(db, [saved.row.id])[saved.row.id]
    documented = sum(1 for c in columns if context.is_documented(c))
    name = f"{live.schema}.{live.table}" if live.schema else live.table
    change = Change(
        action="update",
        entity_type="data_context_table",
        entity_id=saved.row.id,
        entity_name=name,
        summary=f'Documented the table "{name}"',
        before=saved.before or {"description": None, "columns": {}},
        after=saved.after,
    )
    content = {
        "table": live.table,
        "schema": live.schema,
        "described": context.is_described(saved.row),
        "documented_columns": documented,
        "total_columns": len(columns),
    }
    return ToolResult(content=content, changes=[change])


# --- create_verified_query -------------------------------------------------------------------------------------


class VerifiedQueryIn(BaseModel):
    question: str = Field(min_length=verified.QUESTION_MIN, max_length=verified.QUESTION_MAX)
    sql: str = Field(min_length=1, max_length=verified.SQL_MAX, description="One SELECT statement.")
    applies_to: str = Field(
        description='A dataset (ds_...; name it as the table: FROM "Orders") or a source (conn_...).'
    )
    note: str | None = Field(None, max_length=verified.NOTE_MAX)


@tool(
    "create_verified_query",
    group="context",
    input_model=VerifiedQueryIn,
    risk="write",
    rights=("saved_queries.manage",),
    description=(
        "Save a verified answer, which pairs a question with the SQL that answers it. It stays unverified "
        "until a person checks it."
    ),
    step_label=SAVE_STEP,
)
def create_verified_query(ctx: ToolContext, args: VerifiedQueryIn) -> ToolResult:
    kind, target_id = ctx.kind_and_id(args.applies_to, ("dataset", "connection"))
    if kind == "connection":
        ctx.check_scope(target_id)
    else:
        dataset = ctx.db.get(Dataset, target_id)
        if dataset is None or dataset.organization_id != ctx.organization_id:
            raise not_found(kind, args.applies_to)
        ctx.check_scope(dataset.connection_id)
    try:
        row = verified.create(
            ctx.db,
            ctx.auth,
            question=args.question,
            sql=args.sql,
            note=args.note,
            dataset_id=target_id if kind == "dataset" else None,
            connection_id=target_id if kind == "connection" else None,
            is_verified=False,
            created_through=ctx.caller.through,
        )
    except ApiError as err:
        if err.status == 404:
            raise not_found(kind, args.applies_to) from None
        raise as_tool_error(err) from err
    code = ctx.code("verified_answer", row.id)
    change = Change(
        action="create",
        entity_type="verified_answer",
        entity_id=row.id,
        entity_name=row.question,
        summary=f'Saved the verified answer "{row.question}"',
        after={"question": row.question, "sql": row.sql_text, "is_verified": False},
    )
    return ToolResult(content={"verified_answer": code, "is_verified": False}, changes=[change])
