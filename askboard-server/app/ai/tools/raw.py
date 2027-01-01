"""`run_sql` (plan 08 sections 4.6 "Extra tools in the raw group" and 4.7): one read-only SQL query on a
connection. Group `raw` (added with request_tools).

- Offered only when the workspace's Raw SQL access isn't "Off", and to members who hold `sqllab.execute` and
  `charts.export.raw` (raw rows are an export of the data, so export rights apply).
- Under "Allow, except where row-level security applies" it is refused on a connection where an active
  security rule covers the member: "Raw SQL isn't allowed here because row-level security applies to you."
- Phase 02's safety: one statement, read-only, blocked functions, the workspace query timeout and row cap.
- The result is kept like `query_dataset`'s (a `res_` code render_chart can draw), the step shows the SQL,
  and the answer is flagged "Unfiltered query".
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.ai import raw_sql
from app.ai.tools.base import MAX_BLOCK_ROWS, OfferContext, ToolContext, ToolError, ToolResult, rows_payload
from app.ai.tools.registry import tool
from app.ai.tools.warehouse import connection_for
from app.core.envelope import ApiError


def raw_sql_on(offer: OfferContext) -> str | None:
    """The offering condition: Raw SQL access isn't Off."""
    return raw_sql.NOT_IN_WORKSPACE if offer.raw_sql not in ("policy_gated", "always") else None


class RunSqlIn(BaseModel):
    connection: str = Field(description="The source's code (conn_...).")
    sql: str = Field(min_length=1, max_length=100_000, description="One read-only SELECT statement.")


@tool(
    "run_sql",
    group="raw",
    input_model=RunSqlIn,
    rights=("sqllab.execute", "charts.export.raw"),
    description=(
        "Run one read-only SQL query on a source. Results are not filtered by row rules; prefer "
        "datasets and verified answers."
    ),
    step_label="Running SQL",
    condition=raw_sql_on,
)
def run_sql(ctx: ToolContext, args: RunSqlIn) -> ToolResult:
    from app.ai import results  # the result store and fingerprints (another module; loaded when used)

    row = connection_for(ctx, args.connection)
    reason = raw_sql.refusal(ctx.db, ctx.user_id, ctx.raw_sql, row.id)
    if reason is not None:
        raise ToolError("raw_sql_not_allowed", reason)
    try:
        ran = raw_sql.run(
            ctx.db,
            organization_id=ctx.organization_id,
            user_id=ctx.user_id,
            row=row,
            sql=args.sql,
            limit=MAX_BLOCK_ROWS,
            history_source="insight_ai",
        )
    except ApiError as err:
        raise ToolError(err.code, err.message, "refused" if err.status < 500 else "error") from err
    names, rows = results.normalize_rows(ran.columns, ran.rows)
    fingerprint = results.fingerprint_for(ctx.db, ctx.auth, "connection", row.id)
    stored = results.store(
        ctx,
        source_type="connection",
        source_id=row.id,
        query_spec={"kind": "sql", "connection_id": row.id, "sql": ran.sql},
        columns=ran.columns,
        rows=rows,
        row_count=ran.row_count,
        fingerprint=fingerprint,
    )
    code = ctx.code("result", stored.id)
    step = {
        "tool": "run_sql",
        "source_type": "connection",
        "source_id": row.id,
        "source_name": row.name,
        "row_count": ran.row_count,
        "rls_applied": False,
        "unfiltered": True,
        "fingerprint": fingerprint,
        "code": ran.sql,
        "verified": False,
        "result": code,
    }
    content = rows_payload(
        names,
        [[r.get(n) for n in names] for r in rows],
        ran.row_count,
        result=code,
        rls_applied=False,
        unfiltered=True,
        sql=ran.sql,
    )
    if ran.truncated:
        content["truncated"] = True
    return ToolResult(content=content, steps=[step], unfiltered=True)
