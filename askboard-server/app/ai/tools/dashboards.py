"""Insight AI's dashboard tools (plan 08 sections 4.6, 4.8 and 4.9): list and read dashboards, propose one,
edit one (operations on the phase 05 document with `base_version`), and the three that always ask first:
`build_dashboard`, `duplicate_dashboard` and `publish_dashboard`.

Everything goes through phase 05's service (`clean_document`, `save` with its version check, `patch` for
publishing, `transfer.duplicate`), so validation, versions and the dashboard's own history are the app's.
Dashboards the AI adds stay drafts (`draft-only`: hidden from readers) until someone publishes them.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.ai import approvals, changes, proposals
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.charts import (
    CHARTS_MANAGE,
    arguments_of,
    chart_for,
    chart_preview,
    chart_type_for,
    problems_of,
)
from app.ai.tools.core import READ, app_url, column_named, dataset_for, hidden_columns, next_cursor, page_of
from app.ai.tools.registry import tool
from app.charts import service as chart_service
from app.core.envelope import ApiError
from app.dashboards import layout, transfer
from app.dashboards import service as dashboards
from app.governance import reach
from app.models import Chart, Dashboard, Dataset
from app.plans import service as plans

DASH_READ = "dashboards.read"
DASH_MANAGE = "dashboards.manage"
STATUS = {"draft-only": "draft", "published": "published", "published-with-draft": "published_with_changes"}
FilterKind = Literal["single_value", "multi_value", "search", "date_range", "numeric_range"]
Theme = Literal[
    "o2f-operations", "ledger-blue", "nordic-frost", "sage-garden", "sunlit-sand", "lavender-studio",
    "copper-briefing", "rose-editorial", "mono-report", "skyline",
]  # fmt: skip
CHANGED = "This board changed since you read it (now version {version}). Read it again with get_dashboard."
ALREADY_PUBLISHED = "This board is already published."


# --- Helpers ----------------------------------------------------------------------------------------------------


def counted(n: int, noun: str) -> str:
    """'1 tile', '2 tiles', '0 filters': the approval summary's counts."""
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def board_for(ctx: ToolContext, code: object, right: str = DASH_READ) -> Dashboard:
    """The dashboard behind a code, in the member's reach through `right`; drafts only for editors."""
    board_id = ctx.id_of("dashboard", code)
    try:
        board = dashboards.get_row(ctx.db, board_id, can_edit=ctx.can(DASH_MANAGE))
    except ApiError:
        raise not_found("dashboard", code) from None
    if not reach.reaches(ctx.db, ctx.auth, "dashboard", board.id, board.created_by, right):
        raise not_found("dashboard", code)
    return board


def board_url(ctx: ToolContext, board: Dashboard) -> str:
    return app_url(ctx, f"/app/dashboards/{board.slug}")


def status_of(board: Dashboard) -> str:
    return STATUS.get(board.publish_state, board.publish_state)


# --- list_dashboards and get_dashboard ----------------------------------------------------------------------------


class ListDashboardsIn(BaseModel):
    q: str | None = Field(None, max_length=200, description="Words in the name or description")
    limit: int = Field(20, ge=1, le=50)
    cursor: str | None = Field(None, description="next_cursor from the previous page")


@tool(
    "list_dashboards",
    group="dashboards",
    description="Boards the member can see, newest change first.",
    input_model=ListDashboardsIn,
    rights=(DASH_READ,),
)
def list_dashboards(ctx: ToolContext, args: ListDashboardsIn) -> ToolResult:
    page = page_of(args.cursor)
    rows, total = dashboards.list_rows(
        ctx.db,
        ctx.user_id,
        can_edit=ctx.can(DASH_MANAGE),
        q=args.q or "",
        sort="-updated_at",
        favorites=False,
        archived=False,
        page=page,
        page_size=args.limit,
        limit=reach.clause(ctx.db, ctx.auth, "dashboard", DASH_READ),
    )
    items = [
        {
            "dashboard": ctx.code("dashboard", r["id"]),
            "name": r["name"],
            "status": STATUS.get(r["publish_state"], r["publish_state"]),
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]
    return ToolResult(content={"dashboards": items, "next_cursor": next_cursor(page, args.limit, total)})


class GetDashboardIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")


def board_out(ctx: ToolContext, board: Dashboard) -> dict[str, Any]:
    """The document as the member sees it: tiles with chart codes, filters (none on a column hidden from them)."""
    document, _, version = dashboards.shown_document(ctx.db, board, can_edit=ctx.can(DASH_MANAGE))
    charts = dashboards.charts_of(ctx.db, document)
    tiles = []
    for item in document.get("layout_items") or []:
        chart = charts.get(int(item["chart_id"])) if item.get("chart_id") else None
        tile: dict[str, Any] = {
            "id": item["item_key"],
            "kind": item.get("kind") or "chart",
            "chart": ctx.code("chart", chart.id) if chart is not None else None,
            "title": item.get("title_override") or (chart.name if chart is not None else None),
            "tab": item.get("tab"),
            **{side: item.get(side) for side in ("x", "y", "w", "h")},
        }
        if tile["kind"] == "text":
            tile["text"] = (item.get("config") or {}).get("text")
        tiles.append(tile)
    filters = []
    for f in document.get("filters") or []:
        dataset = ctx.db.get(Dataset, f["dataset_id"]) if f.get("dataset_id") else None
        if dataset is None or f.get("column") in hidden_columns(ctx, dataset):
            continue
        filters.append({"key": f["key"], "name": f["name"], "type": f["kind"], "column": f["column"],
                        "dataset": ctx.code("dataset", dataset.id), "default": f.get("default")})  # fmt: skip
    return {
        "dashboard": ctx.code("dashboard", board.id),
        "name": board.name,
        "description": board.description,
        "status": status_of(board),
        "version": version,
        "tabs": document.get("tabs") or [],
        "tiles": tiles,
        "filters": filters,
        "url": board_url(ctx, board),
    }


@tool(
    "get_dashboard",
    group="dashboards",
    description="A board's version, tabs, tiles (with chart codes and grid positions) and filters.",
    input_model=GetDashboardIn,
    rights=(DASH_READ,),
)
def get_dashboard(ctx: ToolContext, args: GetDashboardIn) -> ToolResult:
    return ToolResult(content=board_out(ctx, board_for(ctx, args.dashboard)))


# --- The plan of a new dashboard (build_dashboard, propose_dashboard) ------------------------------------------------


class NewChart(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...)")
    chart_type: str = Field(description="A chart type key from get_chart_catalog")
    config: dict[str, Any]
    title: str = Field(min_length=1, max_length=255)


class TileIn(BaseModel):
    chart: str | None = Field(None, description="An existing chart's code (ch_...)")
    new_chart: NewChart | None = Field(None, description="Or a new chart, created with the board")
    title: str | None = Field(None, max_length=255, description="A title shown instead of the chart's name")
    w: int = Field(6, ge=2, le=12, description="Width in grid columns (12 across)")
    h: int = Field(6, ge=2, le=40, description="Height in grid rows")

    @model_validator(mode="after")
    def one_chart(self) -> TileIn:
        if (self.chart is None) == (self.new_chart is None):
            raise ValueError("Give either chart or new_chart.")
        return self


class FilterIn(BaseModel):
    dataset: str = Field(description="The dataset whose column the filter reads (ds_...)")
    column: str
    type: FilterKind = "multi_value"
    name: str | None = Field(None, max_length=60)


class BuildDashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=layout.NAME_MAX)
    description: str | None = Field(None, max_length=layout.DESCRIPTION_MAX)
    tiles: list[TileIn] = Field(min_length=1, max_length=layout.LIMITS["tiles"])
    filters: list[FilterIn] = Field(default_factory=list, max_length=layout.LIMITS["filters"])
    theme: Theme | None = None


class _Planned:
    """A checked plan: what each tile and filter will be, and the problems found."""

    def __init__(self) -> None:
        self.tiles: list[dict[str, Any]] = []  # {"chart": Chart | None, "new": NewChart | None, "title", w, h, ...}
        self.filters: list[dict[str, Any]] = []
        self.problems: list[dict[str, Any]] = []


def plan_board(ctx: ToolContext, args: BuildDashboardIn) -> _Planned:
    """Check every tile and filter with the member's rights; codes they can't open are not found (raised)."""
    planned = _Planned()
    for index, tile in enumerate(args.tiles):
        if tile.chart is not None:
            chart = chart_for(ctx, tile.chart)
            planned.tiles.append({"chart": chart, "new": None, "title": tile.title or chart.name,
                                  "chart_type": chart.chart_type, "w": tile.w, "h": tile.h})  # fmt: skip
            continue
        assert tile.new_chart is not None
        spec = tile.new_chart
        dataset = dataset_for(ctx, spec.dataset)
        chart_type = chart_type_for(spec.chart_type)
        for problem in problems_of(ctx, dataset, chart_type, spec.config):
            planned.problems.append({**problem, "slot": f"tiles.{index}.{problem['slot']}"})
        planned.tiles.append({"chart": None, "new": spec, "dataset": dataset, "chart_type": chart_type.key,
                              "title": tile.title or spec.title, "w": tile.w, "h": tile.h})  # fmt: skip
    for given in args.filters:
        dataset = dataset_for(ctx, given.dataset)
        column = column_named(ctx, dataset, given.column)
        planned.filters.append({"name": given.name or column, "kind": given.type, "dataset": dataset,
                                "column": column})  # fmt: skip
    return planned


def board_preview(ctx: ToolContext, planned: _Planned) -> dict[str, Any]:
    """What the approval page and the proposal card list: tile titles and types, filters."""
    return {
        "tiles": [
            {"title": t["title"], "chart_type": t["chart_type"],
             "chart": ctx.code("chart", t["chart"].id) if t["chart"] is not None else None, "w": t["w"], "h": t["h"]}
            for t in planned.tiles
        ],
        "filters": [{"name": f["name"], "type": f["kind"], "column": f["column"], "dataset_name": f["dataset"].name}
                    for f in planned.filters],
    }  # fmt: skip


def placed(items: list[dict[str, Any]], w: int, h: int) -> tuple[int, int]:
    return layout.free_spot(items, w, h, None)


# --- build_dashboard and propose_dashboard ---------------------------------------------------------------------------


@tool(
    "build_dashboard",
    group="dashboards",
    description="Prepare a whole board (tiles of existing or new charts, filters, theme). It is added only "
    "after the member says yes on the approval page.",
    input_model=BuildDashboardIn,
    risk="asks_first",
    rights=(DASH_MANAGE,),
    step_label="Asking for your approval",
)
def build_dashboard(ctx: ToolContext, args: BuildDashboardIn) -> ToolResult:
    planned = plan_board(ctx, args)
    if any(t["new"] is not None for t in planned.tiles):
        ctx.require(CHARTS_MANAGE)
    unknown = [p for p in planned.problems if p["code"] == "unknown_column"]
    if unknown:
        message = f"{unknown[0]['slot']}: {unknown[0]['message']}"
        return ToolResult(content={"error": "invalid_chart_config", "message": message, "problems": unknown},
                          refusal=message)  # fmt: skip
    # Room in the plan for the dashboard and its new charts, before asking and before adding anything (phase 12).
    plans.check_limit(ctx.db, ctx.organization_id, "dashboards")
    plans.check_limit(ctx.db, ctx.organization_id, "charts", sum(1 for t in planned.tiles if t["new"] is not None))
    preview = board_preview(ctx, planned)
    if not ctx.approved:
        details: list[dict[str, Any]] = [{"label": "Tiles", "items": [t["title"] for t in planned.tiles]}]
        if planned.filters:
            details.append({"label": "Filters", "items": [f["name"] for f in planned.filters]})
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Add the board "{args.name}"',
            summary=f"{counted(len(planned.tiles), 'tile')}, {counted(len(planned.filters), 'filter')}. "
            "It starts as a draft.",
            reasons=[approvals.ADD_REASON],
            details=details,
            buttons="add",
            preview=preview,
        )
    made: list[Change] = []
    items: list[dict[str, Any]] = []
    for tile in planned.tiles:
        chart: Chart | None = tile["chart"]
        if chart is None:
            spec: NewChart = tile["new"]
            body = {"name": spec.title, "chart_type": tile["chart_type"], "dataset_id": tile["dataset"].id,
                    "config": spec.config}  # fmt: skip
            chart = chart_service.create(ctx.db, ctx.organization_id, ctx.user_id, body)
            state = changes.chart_state(chart)
            made.append(Change("create", "chart", chart.id, chart.name, f'Created the chart "{chart.name}"', None,
                               state, changes.fingerprint(state)))  # fmt: skip
        x, y = placed(items, tile["w"], tile["h"])
        items.append({"item_key": layout.new_key(i["item_key"] for i in items), "tab": None, "kind": "chart",
                      "chart_id": chart.id, "title_override": tile["title"] if tile["title"] != chart.name else None,
                      "x": x, "y": y, "w": tile["w"], "h": tile["h"], "config": {}})  # fmt: skip
    settings = {"theme": args.theme} if args.theme else {}
    board = dashboards.create(ctx.db, ctx.organization_id, ctx.user_id,
                              {"name": args.name, "description": args.description, "settings": settings})  # fmt: skip
    filters = [{"name": f["name"], "kind": f["kind"], "dataset_id": f["dataset"].id, "column": f["column"]}
               for f in planned.filters]  # fmt: skip
    document = {"name": board.name, "description": board.description, "settings": dict(board.settings or {}),
                "tabs": [], "layout_items": items, "filters": filters, "base_version": board.version}  # fmt: skip
    board, _ = dashboards.save(ctx.db, board.id, ctx.user_id, document)
    state = changes.dashboard_state(board)
    made.append(Change("create", "dashboard", board.id, board.name, f'Built the board "{board.name}"', None,
                       state, changes.fingerprint(state)))  # fmt: skip
    content = {"dashboard": ctx.code("dashboard", board.id), "name": board.name, "version": board.version,
               "status": status_of(board), "url": board_url(ctx, board)}  # fmt: skip
    return ToolResult(content=content, changes=made, summary=f'Built the board "{board.name}"'[:400])


class ProposeDashboardIn(BuildDashboardIn):
    reason: str | None = Field(None, max_length=300, description="Why this board, in a sentence")


@tool(
    "propose_dashboard",
    group="dashboards",
    description="Show a board proposal the member can add (adding asks for approval). Nothing is saved.",
    input_model=ProposeDashboardIn,
    rights=(READ,),
    surfaces=("insight_ai",),  # never offered to AI clients (plan 09 4.4)
    step_label="Preparing a draft",
)
def propose_dashboard(ctx: ToolContext, args: ProposeDashboardIn) -> ToolResult:
    planned = plan_board(ctx, args)
    spec = arguments_of(args)
    spec.pop("reason", None)
    row = proposals.store(ctx, "dashboard", spec)
    preview = board_preview(ctx, planned)
    # Each new chart's rows, for the card (none for a tile with problems: its config can't run yet).
    for index, (tile, shown) in enumerate(zip(planned.tiles, preview["tiles"], strict=True)):
        if tile["new"] is not None and not any(p["slot"].startswith(f"tiles.{index}.") for p in planned.problems):
            shown["preview"] = chart_preview(ctx, tile["dataset"], chart_type_for(tile["chart_type"]),
                                             tile["new"].config)  # fmt: skip
    valid = not planned.problems
    card = proposals.block(ctx, row, kind="dashboard", title=args.name, spec=spec, valid=valid,
                           problems=planned.problems, preview=preview, reason=args.reason)  # fmt: skip
    return ToolResult(content={"proposal": card["proposal"], "valid": valid, "problems": planned.problems},
                      ui_blocks=[card])  # fmt: skip


# --- duplicate_dashboard and publish_dashboard -----------------------------------------------------------------------


class DuplicateDashboardIn(BaseModel):
    dashboard: str = Field(description="The board to copy (dash_...)")
    name: str | None = Field(None, min_length=1, max_length=layout.NAME_MAX)
    copy_charts: bool = Field(False, description="Give the copy its own copies of the charts")


@tool(
    "duplicate_dashboard",
    group="dashboards",
    description="Copy a board as a new draft; it is added only after the member says yes.",
    input_model=DuplicateDashboardIn,
    risk="asks_first",
    rights=(DASH_MANAGE,),
    step_label="Asking for your approval",
)
def duplicate_dashboard(ctx: ToolContext, args: DuplicateDashboardIn) -> ToolResult:
    source = board_for(ctx, args.dashboard)
    name = args.name or f"{source.name} (copy)"
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Copy the board "{source.name}"',
            summary=f'The copy is called "{name}" and starts as a draft.',
            reasons=[approvals.ADD_REASON],
            details=[{"label": "Board", "value": source.name}, {"label": "New name", "value": name},
                     {"label": "Charts", "value": "Copied too" if args.copy_charts else "Shared with the original"}],
            buttons="add",
            targets=[approvals.target(ctx.db, "dashboard", source.id)],
        )  # fmt: skip
    before_charts = {c for c in dashboards.charts_of(ctx.db, dashboards.document_of(ctx.db, source))}
    copy = transfer.duplicate(ctx.db, source, ctx.user_id, name, args.copy_charts)
    made: list[Change] = []
    for chart_id, chart in dashboards.charts_of(ctx.db, dashboards.document_of(ctx.db, copy)).items():
        if chart_id not in before_charts:  # a chart copy made for it
            state = changes.chart_state(chart)
            made.append(Change("create", "chart", chart.id, chart.name, f'Created the chart "{chart.name}"', None,
                               state, changes.fingerprint(state)))  # fmt: skip
    state = changes.dashboard_state(copy)
    made.append(Change("create", "dashboard", copy.id, copy.name, f'Copied the board "{source.name}"', None,
                       state, changes.fingerprint(state)))  # fmt: skip
    content = {"dashboard": ctx.code("dashboard", copy.id), "name": copy.name, "status": status_of(copy),
               "url": board_url(ctx, copy)}  # fmt: skip
    return ToolResult(content=content, changes=made, summary=f'Copied the board "{source.name}"'[:400])


class PublishDashboardIn(BaseModel):
    dashboard: str = Field(description="The board to publish (dash_...)")


@tool(
    "publish_dashboard",
    group="dashboards",
    description="Publish a draft board so everyone who can open boards sees it; asks the member first.",
    input_model=PublishDashboardIn,
    risk="asks_first",
    rights=(DASH_MANAGE,),
    step_label="Asking for your approval",
)
def publish_dashboard(ctx: ToolContext, args: PublishDashboardIn) -> ToolResult:
    board = board_for(ctx, args.dashboard, DASH_MANAGE)
    if board.publish_state == "published":
        raise ToolError("already_published", ALREADY_PUBLISHED)
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Publish "{board.name}"',
            summary=f"Version {board.version} becomes the one readers see.",
            reasons=[approvals.PUBLISH_REASON],
            details=[{"label": "Board", "value": board.name}],
            targets=[approvals.target(ctx.db, "dashboard", board.id)],
        )
    before = changes.dashboard_state(board)
    board = dashboards.patch(ctx.db, board.id, ctx.user_id, {"publish": True})
    after = changes.dashboard_state(board)
    change = Change("publish", "dashboard", board.id, board.name, f'Published the board "{board.name}"', before,
                    after, changes.fingerprint(after))  # fmt: skip
    content = {"dashboard": ctx.code("dashboard", board.id), "status": status_of(board), "version": board.version,
               "url": board_url(ctx, board)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=f'Published the board "{board.name}"'[:400])


# --- edit_dashboard --------------------------------------------------------------------------------------------------


class DashboardOperation(BaseModel):
    op: Literal[
        "add_tile", "update_tile", "remove_tile", "move_tile", "add_filter", "remove_filter", "rename",
        "set_description",
    ]  # fmt: skip
    tile: str | None = Field(None, description="A tile id from get_dashboard (update, remove, move)")
    chart: str | None = Field(None, description="add_tile: the chart's code (ch_...); leave out for a text tile")
    text: str | None = Field(None, max_length=layout.TEXT_MAX, description="add_tile or update_tile: Markdown text")
    title: str | None = Field(None, max_length=255, description="add_tile or update_tile: the tile's title")
    x: int | None = Field(None, ge=0, le=11, description="Grid column, 0 to 11")
    y: int | None = Field(None, ge=0, description="Grid row")
    w: int | None = Field(None, ge=1, le=12)
    h: int | None = Field(None, ge=1, le=40)
    tab: str | None = Field(None, description="add_tile: a tab key")
    dataset: str | None = Field(None, description="add_filter: the dataset's code")
    column: str | None = Field(None, description="add_filter: the column")
    type: FilterKind | None = Field(None, description="add_filter: the filter type")
    name: str | None = Field(None, max_length=layout.NAME_MAX, description="rename, or add_filter's name")
    description: str | None = Field(None, max_length=layout.DESCRIPTION_MAX, description="set_description")
    filter: str | None = Field(None, description="remove_filter: the filter key")


class EditDashboardIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")
    base_version: int = Field(description="The version get_dashboard returned; a newer one refuses the edit")
    operations: list[DashboardOperation] = Field(min_length=1, max_length=50)


def _tile(document: dict[str, Any], key: str | None) -> dict[str, Any]:
    found = next((i for i in document["layout_items"] if i["item_key"] == key), None)
    if found is None:
        raise ToolError("not_found", f'No tile has the id "{key}". get_dashboard lists them.')
    return found


def _apply(ctx: ToolContext, document: dict[str, Any], op: DashboardOperation) -> None:
    items: list[dict[str, Any]] = document["layout_items"]
    if op.op == "rename":
        document["name"] = op.name
    elif op.op == "set_description":
        document["description"] = op.description
    elif op.op == "add_tile":
        kind = "chart" if op.chart else "text"
        chart = chart_for(ctx, op.chart) if op.chart else None
        w, h = op.w or layout.BLOCK_SIZES[kind][0], op.h or layout.BLOCK_SIZES[kind][1]
        x, y = (op.x, op.y) if op.x is not None and op.y is not None else layout.free_spot(items, w, h, op.tab)
        config = {"text": op.text or ""} if kind == "text" else {}
        items.append({"item_key": layout.new_key(i["item_key"] for i in items), "tab": op.tab, "kind": kind,
                      "chart_id": chart.id if chart is not None else None, "title_override": op.title,
                      "x": x, "y": y, "w": w, "h": h, "config": config})  # fmt: skip
    elif op.op == "update_tile":
        tile = _tile(document, op.tile)
        if op.title is not None:
            tile["title_override"] = op.title or None
        if op.text is not None and tile.get("kind") == "text":
            tile["config"] = {**(tile.get("config") or {}), "text": op.text}
        tile.update({k: v for k, v in (("w", op.w), ("h", op.h)) if v is not None})
    elif op.op == "move_tile":
        tile = _tile(document, op.tile)
        tile.update({k: v for k, v in (("x", op.x), ("y", op.y), ("w", op.w), ("h", op.h)) if v is not None})
    elif op.op == "remove_tile":
        document["layout_items"] = [i for i in items if i["item_key"] != _tile(document, op.tile)["item_key"]]
    elif op.op == "add_filter":
        if not op.dataset or not op.column:
            raise ToolError("invalid_input", "add_filter needs dataset and column.", "error")
        dataset = dataset_for(ctx, op.dataset)
        column = column_named(ctx, dataset, op.column)
        document["filters"].append({"name": op.name or column, "kind": op.type or "multi_value",
                                    "dataset_id": dataset.id, "column": column})  # fmt: skip
    elif op.op == "remove_filter":
        kept = [f for f in document["filters"] if f.get("key") != op.filter]
        if len(kept) == len(document["filters"]):
            raise ToolError("not_found", f'No filter has the key "{op.filter}". get_dashboard lists them.')
        document["filters"] = kept


@tool(
    "edit_dashboard",
    group="dashboards",
    description="Change a board with operations: add, update, move or remove tiles and filters, rename, set "
    "the description. Give the base_version get_dashboard returned.",
    input_model=EditDashboardIn,
    risk="write",
    rights=(DASH_MANAGE,),
    step_label="Saving the change",
)
def edit_dashboard(ctx: ToolContext, args: EditDashboardIn) -> ToolResult:
    board = board_for(ctx, args.dashboard, DASH_MANAGE)
    if args.base_version != board.version:
        raise ToolError("version_conflict", CHANGED.format(version=board.version))
    document = dashboards.document_of(ctx.db, board)
    for op in args.operations:
        _apply(ctx, document, op)
    recipients = approvals.scheduled_recipients(ctx.db, "dashboard", board.id, ctx.user_id)
    reasons = [approvals.SENT_REASON] if recipients else []
    if not reasons and approvals.needs_policy_approval(ctx):
        reasons = [approvals.STRICT_REASON]
    if reasons and not ctx.approved:
        details: list[dict[str, Any]] = [{"label": "Board", "value": board.name},
                                         {"label": "Changes", "items": [o.op for o in args.operations]}]  # fmt: skip
        if recipients:
            details.append({"label": "Sent to", "items": recipients})
        targets = [approvals.target(ctx.db, "dashboard", board.id)]
        return approvals.request(ctx, arguments_of(args), title=f'Change "{board.name}"', reasons=reasons,
                                 details=details, targets=targets)  # fmt: skip
    before = changes.dashboard_state(board)
    board, warnings = dashboards.save(ctx.db, board.id, ctx.user_id, {**document, "base_version": board.version})
    after = changes.dashboard_state(board)
    change = Change("update", "dashboard", board.id, board.name, f'Changed the board "{board.name}"', before,
                    after, changes.fingerprint(after))  # fmt: skip
    content: dict[str, Any] = {"dashboard": ctx.code("dashboard", board.id), "version": board.version,
                               "url": board_url(ctx, board)}  # fmt: skip
    if warnings:
        content["warnings"] = warnings
    return ToolResult(content=content, changes=[change], summary=f'Changed the board "{board.name}"'[:400])
