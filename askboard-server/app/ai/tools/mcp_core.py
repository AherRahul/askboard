"""The Core toolset's MCP-only tools (plan 09 section 4.4.2 rows 1 to 4 and 7): `whoami`, `search`, `fetch`,
`get_result` and `check_action`.

They exist only for AI clients (`surfaces=("mcp",)`) and read through the same helpers as Insight AI's tools, so
role scopes, hidden columns and row rules apply the same way: anything out of the member's reach is "not found".
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.ai import results
from app.ai.tools.base import ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.charts import CHARTS_READ, ListChartsIn, chart_for, chart_out, list_charts
from app.ai.tools.core import READ as DATASETS_READ
from app.ai.tools.core import ListDatasetsIn, app_url, dataset_for, describe, list_datasets
from app.ai.tools.dashboards import DASH_READ, ListDashboardsIn, board_for, board_out, list_dashboards
from app.ai.tools.registry import tool
from app.core import clock
from app.models import AiApproval, AiResult, Dashboard, McpConnection, WorkspacePreferences

MCP_ONLY = ("mcp",)
RESULT_EXPIRED = "This result has expired. Run the query again."
RESULT_GONE = "You can no longer see the data behind this result. Run the query again."
FETCH_KINDS = ("dataset", "chart", "dashboard")


# --- whoami -----------------------------------------------------------------------------------------------------


class WhoamiIn(BaseModel):
    pass


@tool(
    "whoami",
    group="core",
    description="Who you are (name, workspace, timezone and role) and what this connection is allowed to do. "
    "Call it before any other tool.",
    input_model=WhoamiIn,
    surfaces=MCP_ONLY,
    step_label=None,
)
def whoami(ctx: ToolContext, args: WhoamiIn) -> ToolResult:
    from app.mcp import connections, policy, toolsets  # phase 09 modules; loaded when used

    user = ctx.auth.user
    org = ctx.auth.organization
    prefs = ctx.db.get(WorkspacePreferences, ctx.organization_id)
    row = ctx.db.get(McpConnection, ctx.caller.connection_id) if ctx.caller.connection_id else None
    current = policy.read(ctx.db, ctx.organization_id)
    connection = None
    if row is not None:
        connection = {
            "kind": row.kind,
            "name": row.name,
            "client": connections.client_name(ctx.db, row),
            "access": toolsets.ordered_levels(row.access),
            "toolsets": toolsets.ordered(row.toolsets),
            "expires_at": row.expires_at,
        }
    content = {
        "member": {"name": f"{user.first_name} {user.last_name}".strip(), "email": user.email},
        "workspace": {"name": org.name if org else None, "address": app_url(ctx, "")},
        "timezone": prefs.timezone if prefs is not None else "UTC",
        "roles": [r.name for r in ctx.auth.membership.roles] if ctx.auth.membership else [],
        "connection": connection,
        "limits": {
            "tool_calls_per_day": current.daily_tool_call_cap,
            "used_today": connections.used_today(ctx.db, ctx.organization_id, row.id) if row is not None else 0,
        },
        "raw_sql": ctx.raw_sql,
        "write_rule": ctx.write_policy,
    }
    return ToolResult(content=content, summary="Checked who is connected")


# --- search -----------------------------------------------------------------------------------------------------


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="Words in the name or description")
    types: list[Literal["dashboard", "chart", "dataset"]] | None = Field(
        None, description="Only these kinds; all three when left out"
    )
    limit: int = Field(10, ge=1, le=25)


@tool(
    "search",
    group="core",
    description="Find boards, charts and datasets in this workspace whose name matches the query.",
    input_model=SearchIn,
    surfaces=MCP_ONLY,
    step_label="Searching",
)
def search(ctx: ToolContext, args: SearchIn) -> ToolResult:
    """Only items the member can read; names that contain the words first, then description matches."""
    wanted = set(args.types or ("dashboard", "chart", "dataset"))
    query = {"q": args.query, "limit": args.limit}
    found: list[dict[str, Any]] = []
    if "dashboard" in wanted and ctx.can(DASH_READ):
        boards = list_dashboards(ctx, ListDashboardsIn.model_validate(query)).content["dashboards"]
        for b in boards:
            board = ctx.db.get(Dashboard, ctx.id_of("dashboard", b["dashboard"]))
            url = app_url(ctx, f"/app/dashboards/{board.slug}") if board is not None else None
            found.append({"id": b["dashboard"], "title": b["name"], "type": "dashboard", "url": url})
    if "chart" in wanted and ctx.can(CHARTS_READ):
        for c in list_charts(ctx, ListChartsIn.model_validate(query)).content["charts"]:
            url = app_url(ctx, f"/app/charts/{ctx.id_of('chart', c['chart'])}/edit")
            found.append({"id": c["chart"], "title": c["name"], "type": "chart", "url": url})
    if "dataset" in wanted and ctx.can(DATASETS_READ):
        for d in list_datasets(ctx, ListDatasetsIn.model_validate(query)).content["datasets"]:
            url = app_url(ctx, f"/app/datasets/{ctx.id_of('dataset', d['dataset'])}")
            found.append({"id": d["dataset"], "title": d["name"], "type": "dataset", "url": url})
    words = args.query.lower()
    found.sort(key=lambda item: 0 if words in str(item["title"]).lower() else 1)  # stable: kinds keep their order
    return ToolResult(content={"results": found[: args.limit]}, summary=f'Searched for "{args.query}"')


# --- fetch ------------------------------------------------------------------------------------------------------


class FetchIn(BaseModel):
    id: str = Field(min_length=1, max_length=80, description="A code from a list or search tool (ds_, ch_, dash_)")


def _lines(pairs: list[tuple[str, Any]]) -> str:
    return "\n".join(f"{label}: {value}" for label, value in pairs if value not in (None, "", [], {}))


def _dataset_text(found: dict[str, Any]) -> str:
    columns = ", ".join(f"{c.get('name')} ({c.get('type')})" for c in found.get("columns") or [] if isinstance(c, dict))
    metrics = ", ".join(str(m.get("name")) for m in found.get("metrics") or [] if isinstance(m, dict))
    return _lines(
        [
            ("Dataset", found.get("name")),
            ("Description", found.get("description")),
            ("Columns", columns),
            ("Metrics", metrics),
            ("Time range", found.get("time_range")),
        ]
    )


def _chart_text(found: dict[str, Any]) -> str:
    return _lines(
        [
            ("Chart", found.get("name")),
            ("Description", found.get("description")),
            ("Type", found.get("chart_type")),
            ("Dataset", f"{found.get('dataset_name')} ({found.get('dataset')})"),
            ("Status", found.get("status")),
            ("Settings", found.get("config")),
            ("Note", found.get("note")),
        ]
    )


def _dashboard_text(found: dict[str, Any]) -> str:
    tiles = "; ".join(
        f"{t.get('title') or t.get('kind')}" + (f" ({t['chart']})" if t.get("chart") else "")
        for t in found.get("tiles") or []
    )
    filters = ", ".join(f"{f.get('name')} on {f.get('column')}" for f in found.get("filters") or [])
    return _lines(
        [
            ("Board", found.get("name")),
            ("Description", found.get("description")),
            ("Status", found.get("status")),
            ("Tiles", tiles),
            ("Filters", filters),
        ]
    )


@tool(
    "fetch",
    group="core",
    description="Get one item by its id, for example a chart or a board.",
    input_model=FetchIn,
    surfaces=MCP_ONLY,
)
def fetch(ctx: ToolContext, args: FetchIn) -> ToolResult:
    """`text` is a plain description; the read right of the item's kind applies (no right: not found)."""
    try:
        kind, _ = ctx.kind_and_id(args.id, FETCH_KINDS)
    except ToolError:
        raise ToolError("not_found", f"Not found: {args.id}. Use a code from a list or search tool.") from None
    if kind == "dataset":
        if not ctx.can(DATASETS_READ):
            raise not_found(kind, args.id)
        dataset = dataset_for(ctx, args.id)
        found = describe(ctx, dataset)
        text, title, updated = _dataset_text(found), dataset.name, dataset.updated_at
    elif kind == "chart":
        if not ctx.can(CHARTS_READ):
            raise not_found(kind, args.id)
        chart = chart_for(ctx, args.id)
        found = chart_out(ctx, chart)
        text, title, updated = _chart_text(found), chart.name, chart.updated_at
    else:
        if not ctx.can(DASH_READ):
            raise not_found(kind, args.id)
        board = board_for(ctx, args.id)
        found = board_out(ctx, board)
        text, title, updated = _dashboard_text(found), board.name, board.updated_at
    content = {
        "id": args.id,
        "title": title,
        "text": text,
        "url": found.get("url"),
        "metadata": {"type": kind, "updated_at": updated},
    }
    return ToolResult(content=content, summary=f'Fetched "{title}"')


# --- get_result -------------------------------------------------------------------------------------------------


class GetResultIn(BaseModel):
    result: str = Field(description="A result code (res_...) from query_dataset or run_sql")
    offset: int = Field(0, ge=0)
    limit: int = Field(100, ge=1, le=500)


@tool(
    "get_result",
    group="core",
    description="Page through a large result.",
    input_model=GetResultIn,
    surfaces=MCP_ONLY,
)
def get_result(ctx: ToolContext, args: GetResultIn) -> ToolResult:
    """The member's own result, read again under their rules now; kept 24 hours for AI clients."""
    row: AiResult = results.get_own(ctx, args.result)
    if row.expires_at is not None and row.expires_at <= clock.now():
        raise ToolError("result_expired", RESULT_EXPIRED)
    view = results.reader_view(ctx.db, ctx.auth, row.id)
    if view is None:
        raise ToolError("not_found", RESULT_GONE)
    rows = list(view["rows"])
    page = rows[args.offset : args.offset + args.limit]
    content = {
        "columns": view["columns"],
        "rows": page,
        "offset": args.offset,
        "row_count": view["row_count"],
        "kept_rows": len(rows),
        "has_more": args.offset + len(page) < len(rows),
    }
    return ToolResult(content=content, summary=f"Read rows {args.offset + 1}-{args.offset + len(page)} of a result")


# --- check_action -----------------------------------------------------------------------------------------------


class CheckActionIn(BaseModel):
    approval: str = Field(description="The approval code (apr_...) from a needs_approval reply")


STATUS_MESSAGES = {
    "pending": "Waiting for your approval. Open the link to approve or reject it; nothing has happened yet.",
    "approved": "Approved and done.",
    "rejected": "The member rejected it. Nothing was changed.",
    "expired": "The request expired before the member decided. Nothing ran.",
    "cancelled": "It was cancelled because the item changed after the AI asked. Nothing ran.",
    "failed": "The member approved it, but it failed.",
}


@tool(
    "check_action",
    group="core",
    description="Look up an action that needed approval: whether it has been approved yet, and what it returned.",
    input_model=CheckActionIn,
    surfaces=MCP_ONLY,
    step_label=None,
)
def check_action(ctx: ToolContext, args: CheckActionIn) -> ToolResult:
    """Only the member's own approvals; one past its expiry reads as expired even before the sweep."""
    approval_id = ctx.id_of("approval", args.approval)
    row = ctx.db.get(AiApproval, approval_id)
    if row is None or row.user_id != ctx.user_id:
        raise not_found("approval", args.approval)
    status = row.status
    if status == "pending" and row.expires_at <= clock.now():
        status = "expired"
    message = STATUS_MESSAGES.get(status, status)
    result = row.result if isinstance(row.result, dict) else None
    if status == "approved" and result and isinstance(result.get("message"), str):
        message = f"Approved. {result['message']}"
    if status == "failed" and row.error_message:
        message = f"{STATUS_MESSAGES['failed']} {row.error_message}"
    content = {
        "approval": args.approval,
        "status": status,
        "title": row.title,
        "expires_at": row.expires_at,
        "decided_at": row.decided_at,
        "result": result,
        "message": message,
    }
    return ToolResult(content=content, summary=f'Checked the approval "{row.title}"')
