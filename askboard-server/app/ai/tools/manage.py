"""Delete & restore, the MCP-only toolset `manage` (plan 09 sections 4.2 and 4.4.2 rows 17 to 22; task 13).

"Remove or bring back charts, dashboards, schedules and workflows (always asks first)." Every change here asks the
member first, with the approval titles and reasons of the table under 4.4.2, and can be undone from AI changes
(`app/ai/changes.py`): a deleted dashboard comes back from phase 05's soft delete, a deleted chart is made again
from its recorded state (phase 04 deletes charts for good), and a restored version is undone by restoring the
version it replaced.

- `list_dashboard_versions` reads phase 05's version history. Phase 05 shows it to editors only (version
  documents include unpublished drafts), so the tool needs Manage Dashboards, not only Read.
- `restore_dashboard_version` is phase 05's restore: a new version with the old content, as a draft.
- `delete_chart` refuses a chart still on a dashboard (phase 04 would take it off those dashboards; an AI client
  can't force that). `delete_dashboard` is phase 05's soft delete.
- `delete_schedule` and `delete_workflow` (phase 10) live with their kind: app/ai/tools/schedules.py and workflows.py.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.ai import approvals, changes
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult
from app.ai.tools.charts import CHARTS_MANAGE, arguments_of, chart_for
from app.ai.tools.dashboards import DASH_MANAGE, board_for, board_url, status_of
from app.ai.tools.mcp_common import ASKING, ASKS_FIRST
from app.ai.tools.registry import tool
from app.charts import service as chart_service
from app.core.envelope import ApiError
from app.dashboards import service as dashboards
from app.models import Dataset

# Approval texts (4.4.2, the table under the tools).
DELETE_REASON = "Deletes it for everyone. You can restore it from AI changes."
RESTORE_REASON = "Replaces what everyone sees on this board."
NO_VERSION = "This board has no version {version}. list_dashboard_versions lists them."
ALREADY_CURRENT = "Version {version} is already the current version."
IN_USE = "This chart is used on {where}. Take it off there first, then delete it."


# --- list_dashboard_versions ------------------------------------------------------------------------------------


class ListVersionsIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")
    limit: int = Field(20, ge=1, le=50)


@tool(
    "list_dashboard_versions",
    group="manage",
    description="A board's version history.",
    input_model=ListVersionsIn,
    rights=(DASH_MANAGE,),
    surfaces=("mcp",),
)
def list_dashboard_versions(ctx: ToolContext, args: ListVersionsIn) -> ToolResult:
    board = board_for(ctx, args.dashboard, DASH_MANAGE)
    rows, total = dashboards.versions(ctx.db, board, 1, args.limit)
    versions = [
        {
            "version": v["version"],
            "saved_at": v["created_at"],
            "saved_by": (v["created_by"] or {}).get("name"),
            "summary": v["change_summary"],
            "current": v["is_current"],
            "published": v["is_published"],
        }
        for v in rows
    ]
    content = {"dashboard": ctx.code("dashboard", board.id), "name": board.name, "versions": versions,
               "total": total, "url": board_url(ctx, board)}  # fmt: skip
    return ToolResult(content=content)


# --- restore_dashboard_version ----------------------------------------------------------------------------------


class RestoreVersionIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")
    version: int = Field(ge=1, description="A version number from list_dashboard_versions")


@tool(
    "restore_dashboard_version",
    group="manage",
    description="Bring a board back to one of its earlier versions." + ASKS_FIRST,
    input_model=RestoreVersionIn,
    risk="asks_first",
    rights=(DASH_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def restore_dashboard_version(ctx: ToolContext, args: RestoreVersionIn) -> ToolResult:
    board = board_for(ctx, args.dashboard, DASH_MANAGE)
    if args.version == board.version:
        raise ToolError("already_current", ALREADY_CURRENT.format(version=args.version))
    try:
        old = dashboards.version_detail(ctx.db, board, args.version)
    except ApiError:
        raise ToolError("not_found", NO_VERSION.format(version=args.version)) from None
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Restore "{board.name}" to version {args.version}',
            summary=f"Version {args.version} becomes a new draft version; the current one ({board.version}) stays "
            "in the history.",
            reasons=[RESTORE_REASON],
            details=[{"label": "Board", "value": board.name},
                     {"label": "Version", "value": f"{args.version}: {old['change_summary'] or 'no summary'}"},
                     {"label": "Current version", "value": str(board.version)}],
            targets=[approvals.target(ctx.db, "dashboard", board.id)],
        )  # fmt: skip
    before = changes.dashboard_state(board)
    board = dashboards.restore(ctx.db, board.id, ctx.user_id, args.version, board.version)
    after = changes.dashboard_state(board)
    summary = f'Restored the board "{board.name}" to version {args.version}'
    change = Change("restore", "dashboard", board.id, board.name, summary, before, after, changes.fingerprint(after))
    content = {"dashboard": ctx.code("dashboard", board.id), "version": board.version, "restored": args.version,
               "status": status_of(board), "url": board_url(ctx, board)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary[:400])


# --- delete_chart and delete_dashboard --------------------------------------------------------------------------


class DeleteChartIn(BaseModel):
    chart: str = Field(description="The chart's code (ch_...)")


def in_use_message(deps: dict[str, Any]) -> str:
    """Where a chart is still used ("1 board", "2 boards and 1 alert"), as phase 04 counts it."""
    parts = []
    for group, noun in (("dashboards", "board"), ("alerts", "alert"), ("workflows", "automation")):
        n = int((deps.get(group) or {}).get("count") or 0)
        if n:
            parts.append(f"{n} {noun}{'' if n == 1 else 's'}")
    return IN_USE.format(where=" and ".join(parts))


@tool(
    "delete_chart",
    group="manage",
    description="Delete a chart." + ASKS_FIRST,
    input_model=DeleteChartIn,
    risk="asks_first",
    rights=(CHARTS_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def delete_chart(ctx: ToolContext, args: DeleteChartIn) -> ToolResult:
    chart = chart_for(ctx, args.chart, CHARTS_MANAGE)
    deps = chart_service.dependencies(ctx.db, chart)
    if not deps["can_delete_without_force"]:
        raise ToolError("chart_in_use", in_use_message(deps))
    if not ctx.approved:
        dataset = ctx.db.get(Dataset, chart.dataset_id)
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Delete the chart "{chart.name}"',
            reasons=[DELETE_REASON],
            details=[{"label": "Chart", "value": chart.name},
                     {"label": "Dataset", "value": dataset.name if dataset is not None else "-"}],
            targets=[approvals.target(ctx.db, "chart", chart.id)],
        )  # fmt: skip
    code, name, chart_id = ctx.code("chart", chart.id), chart.name, chart.id
    before = {**changes.chart_state(chart), "created_by": chart.created_by}  # what undo makes again
    chart_service.delete(ctx.db, chart, force=False)  # 409 chart_in_use if a dashboard took it meanwhile
    summary = f'Deleted the chart "{name}"'
    change = Change("delete", "chart", chart_id, name, summary, before=before)
    return ToolResult(content={"chart": code, "name": name, "deleted": True}, changes=[change], summary=summary)


class DeleteDashboardIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")


@tool(
    "delete_dashboard",
    group="manage",
    description="Delete a board." + ASKS_FIRST,
    input_model=DeleteDashboardIn,
    risk="asks_first",
    rights=(DASH_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def delete_dashboard(ctx: ToolContext, args: DeleteDashboardIn) -> ToolResult:
    board = board_for(ctx, args.dashboard, DASH_MANAGE)
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Delete the board "{board.name}"',
            reasons=[DELETE_REASON],
            details=[{"label": "Board", "value": board.name}, {"label": "Status", "value": status_of(board)}],
            targets=[approvals.target(ctx.db, "dashboard", board.id)],
        )
    before = changes.dashboard_state(board)
    dashboards.delete_row(ctx.db, board)  # soft delete (phase 05): purged after 30 days
    summary = f'Deleted the board "{board.name}"'
    change = Change("delete", "dashboard", board.id, board.name, summary, before=before)
    content = {"dashboard": ctx.code("dashboard", board.id), "name": board.name, "deleted": True}
    return ToolResult(content=content, changes=[change], summary=summary[:400])
