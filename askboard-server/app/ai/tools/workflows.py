"""Workflow tools (phase 08 4.5 group "workflows", phase 09 4.4.2 rows 12, 13 and 22), on phase 10's services.

- Read: `list_workflows`, `get_workflow`, `get_workflow_catalog`, `validate_workflow`, `get_workflow_runs`.
- Write (the workspace's "When an AI creates or changes something" rule): `create_workflow`, `update_workflow`,
  `set_workflow_schedule` (MCP only) and `cancel_workflow_run` (MCP only, can't be undone).
- `run_workflow` asks first when a step sends to anyone but the member or writes data; otherwise it follows the
  workspace rule. A dry run sends and writes nothing, so it never asks.
- `delete_workflow` (MCP only, Delete & restore) always asks first.

Steps refer to connections and datasets by code (`connection`: "conn_...", `dataset`: "ds_..."), never by id.
Workflows an AI saves carry `risk.required` when they send or write: a person approves them when publishing.
Workflow changes are recorded in AI changes but can't be undone there yet (no workflow handler in the undo).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai import approvals
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.charts import arguments_of
from app.ai.tools.core import app_url
from app.ai.tools.mcp_common import ASKING, ASKS_FIRST
from app.ai.tools.registry import tool
from app.core import clock
from app.core.envelope import ApiError
from app.models import AiApproval, Workflow, WorkflowRun
from app.schedules import service as schedules
from app.workflows import catalog, engine, graph, rights, runs, service, validation

READ = "workflows.read"
MANAGE = "workflows.manage"
DELETE_REASON = "Deletes it for everyone, with its run history. It can't be restored."
SENDS_REASON = "Sends messages to other people."
WRITES_REASON = "Writes data to a database or dataset."
CHANGED = "The automation changed after you asked, so nothing ran. Ask again to run the current version."
NOT_VALID = "The automation isn't valid yet: {message}"


# --- Codes in node settings -------------------------------------------------------------------------------------


def node_view(ctx: ToolContext, node: dict[str, Any]) -> dict[str, Any]:
    """A node as the AI sees it: connection and dataset as codes; secrets only as `secret_ref`."""
    config = dict(node.get("config") or {})
    for key, kind, name in (("connection_id", "connection", "connection"), ("dataset_id", "dataset", "dataset")):
        if key in config:
            value = config.pop(key)
            config[name] = ctx.code(kind, int(value)) if isinstance(value, int) else None
    return {**node, "config": config}


def node_input(ctx: ToolContext, raw: dict[str, Any]) -> dict[str, Any]:
    """The AI's node: codes turned back into ids (a made-up code is "not found"); raw ids are never taken."""
    if not isinstance(raw, dict):
        return raw
    config = dict(raw.get("config") or {}) if isinstance(raw.get("config"), dict) else {}
    for key, kind, name in (("connection_id", "connection", "connection"), ("dataset_id", "dataset", "dataset")):
        config.pop(key, None)
        code = config.pop(name, None)
        if code:
            config[key] = ctx.id_of(kind, code)
    config.pop("file_id", None)  # files are uploaded in the builder
    return {**raw, "config": config}


def _graph_input(
    ctx: ToolContext, nodes: list[dict[str, Any]] | None, edges: list[dict[str, Any]] | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    try:
        clean_nodes = graph.clean_nodes([node_input(ctx, n) for n in nodes or []])
        clean_edges = graph.clean_edges(edges or [], clean_nodes)
    except ApiError as error:
        fields = error.details.get("fields") or {}
        first = next(iter(fields.items()), ("nodes", error.message))
        raise ToolError("invalid_graph", f"{first[0]}: {first[1]}") from None
    return clean_nodes, clean_edges


def workflow_for(ctx: ToolContext, code: object) -> Workflow:
    workflow_id = ctx.id_of("workflow", code)
    row = ctx.db.get(Workflow, workflow_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise not_found("workflow", code)
    return row


def workflow_url(ctx: ToolContext, row: Workflow) -> str:
    return app_url(ctx, f"/app/workflows/{row.id}")


def _who(ctx: ToolContext) -> rights.Who:
    return rights.Who(auth=ctx.auth)


def _problems(checked: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"step": i["node_id"], "field": i["field"], "code": i["code"], "message": i["message"]}
            for i in checked["issues"]]  # fmt: skip


def _plain(error: ApiError) -> ToolError:
    fields = error.details.get("fields") if isinstance(error.details, dict) else None
    if fields:
        key, message = next(iter(fields.items()))
        return ToolError(error.code, f"{key}: {message}")
    return ToolError(error.code, error.message)


# --- Read ---------------------------------------------------------------------------------------------------------


class ListWorkflowsIn(BaseModel):
    q: str | None = Field(None, max_length=200, description="Matches names, descriptions and step names")
    limit: int = Field(20, ge=1, le=50)


@tool("list_workflows", group="workflows", description="List automations.", input_model=ListWorkflowsIn,
      rights=(READ,), needs_phase="10")  # fmt: skip
def list_workflows(ctx: ToolContext, args: ListWorkflowsIn) -> ToolResult:
    items, total = service.listing(ctx.db, status=None, q=args.q, sort="-updated_at", page=1, page_size=args.limit)
    found = [
        {"workflow": ctx.code("workflow", i["id"]), "name": i["name"], "status": i["status"],
         "schedule": i["schedule_description"], "last_run_status": i["last_run_status"],
         "inputs": i["inputs"], "outputs": i["outputs"]}
        for i in items
    ]  # fmt: skip
    return ToolResult(content={"workflows": found, "total": total})


class WorkflowIn(BaseModel):
    workflow: str = Field(description="The automation's code (wf_...)")


@tool("get_workflow", group="workflows", description="An automation's steps.", input_model=WorkflowIn, rights=(READ,),
      needs_phase="10")  # fmt: skip
def get_workflow(ctx: ToolContext, args: WorkflowIn) -> ToolResult:
    row = workflow_for(ctx, args.workflow)
    content = {
        "workflow": ctx.code("workflow", row.id),
        "name": row.name,
        "description": row.description,
        "status": row.status,
        "version": row.version,
        "nodes": [node_view(ctx, n) for n in row.nodes or []],
        "edges": row.edges or [],
        "schedule": service.schedule_description(row),
        "schedule_cron": row.schedule_cron,
        "timezone": row.timezone,
        "url": workflow_url(ctx, row),
    }
    return ToolResult(content=content)


class WorkflowCatalogIn(BaseModel):
    pass


@tool("get_workflow_catalog", group="workflows", description="The step types an automation can use.",
      input_model=WorkflowCatalogIn, rights=(READ,), needs_phase="10")  # fmt: skip
def get_workflow_catalog(ctx: ToolContext, args: WorkflowCatalogIn) -> ToolResult:
    steps = []
    for step in catalog.STEPS:
        settings = []
        for field in step.fields:
            if field.kind == "connection":
                key, kind = "connection", "source code (conn_...)"
            elif field.kind == "dataset":
                key, kind = "dataset", "dataset code (ds_...)"
            else:
                key, kind = field.key, field.kind
            entry: dict[str, Any] = {"key": key, "label": field.label, "kind": kind, "required": field.required}
            if field.default not in (None, "", []):
                entry["default"] = field.default
            if field.options:
                entry["options"] = [o.value for o in field.options]
            if field.show_when:
                entry["only_when"] = {k: list(v) for k, v in field.show_when.items()}
            settings.append(entry)
        steps.append({"type": step.type, "layer": step.layer, "name": step.name, "description": step.description,
                      "settings": settings})  # fmt: skip
    rules = [
        "Nodes: {id, type, name?, config, error_handling? (fail, skip, empty), retries?}. Edges: {source, target, "
        "order?}; a join's first incoming edge (order 0) is the left side.",
        "Links go input to processing, processing to processing, processing to output or input to output.",
        "A join has exactly two incoming links; every other processing step exactly one; outputs at least one.",
        "A Python Script step's script defines transform(input_df) and returns a DataFrame; it runs in the "
        "Python editor sandbox (no network) with the workspace's Python editor limits.",
    ]
    return ToolResult(content={"steps": steps, "rules": rules,
                               "template_variables": catalog.meta()["template_variables"]})  # fmt: skip


class WorkflowValidateIn(BaseModel):
    workflow: str | None = Field(None, description="A saved automation's code (wf_...)")
    nodes: list[dict[str, Any]] | None = Field(None, description="Or an unsaved graph's nodes")
    edges: list[dict[str, Any]] | None = None


@tool("validate_workflow", group="workflows", description="Check an automation before running it.",
      input_model=WorkflowValidateIn, rights=(READ,), needs_phase="10")  # fmt: skip
def validate_workflow(ctx: ToolContext, args: WorkflowValidateIn) -> ToolResult:
    if args.workflow:
        row = workflow_for(ctx, args.workflow)
        checked = validation.validate(ctx.db, row.nodes or [], row.edges or [], who=_who(ctx), workflow=row)
    else:
        nodes, edges = _graph_input(ctx, args.nodes, args.edges)
        checked = validation.validate(ctx.db, nodes, edges, who=_who(ctx))
    warnings = [w["message"] for w in checked["warnings"]]
    return ToolResult(content={"valid": checked["valid"], "problems": _problems(checked), "warnings": warnings})


class WorkflowRunsIn(BaseModel):
    workflow: str = Field(description="The automation's code (wf_...)")
    limit: int = Field(10, ge=1, le=20)


@tool("get_workflow_runs", group="workflows", description="Past runs and their results.", input_model=WorkflowRunsIn,
      rights=(READ,), needs_phase="10")  # fmt: skip
def get_workflow_runs(ctx: ToolContext, args: WorkflowRunsIn) -> ToolResult:
    row = workflow_for(ctx, args.workflow)
    items, _meta = runs.listing(ctx.db, row, limit=args.limit, cursor=None, q=None)
    found = [
        {"run": ctx.code("run", i["id"]), "number": i["number"], "status": i["status"], "trigger": i["trigger_label"],
         "started_at": i["started_at"], "finished_at": i["finished_at"], "rows_written": i["rows_written"],
         "error": i["error"]}
        for i in items
    ]  # fmt: skip
    return ToolResult(content=found)


# --- Write ---------------------------------------------------------------------------------------------------------


class CreateWorkflowIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(None, max_length=1000)
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)


@tool("create_workflow", group="workflows", description="Create an automation.", input_model=CreateWorkflowIn,
      risk="write", rights=(MANAGE,), needs_phase="10", step_label="Building the automation")  # fmt: skip
def create_workflow(ctx: ToolContext, args: CreateWorkflowIn) -> ToolResult:
    nodes, edges = _graph_input(ctx, args.nodes, args.edges)
    if approvals.needs_policy_approval(ctx):
        return approvals.request(ctx, arguments_of(args), title=f'Create the automation "{args.name}"',
                                 reasons=[approvals.STRICT_REASON],
                                 details=[{"label": "Steps", "value": str(len(nodes))}])  # fmt: skip
    body = {"name": args.name, "description": args.description, "nodes": nodes, "edges": edges}
    try:
        row = service.create(ctx.db, ctx.organization_id, ctx.user_id, body, by_ai=True)
    except ApiError as error:
        raise _plain(error) from None
    checked = validation.validate(ctx.db, row.nodes or [], row.edges or [], who=_who(ctx), workflow=row)
    summary = f'Created the automation "{row.name}"'
    change = Change("create", "workflow", row.id, row.name, summary, after={"version": row.version}, undoable=False)
    content = {"workflow": ctx.code("workflow", row.id), "valid": checked["valid"], "problems": _problems(checked),
               "url": workflow_url(ctx, row)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary)


class UpdateWorkflowIn(BaseModel):
    workflow: str = Field(description="The automation's code (wf_...)")
    name: str | None = Field(None, min_length=1, max_length=120)
    description: str | None = Field(None, max_length=1000)
    nodes: list[dict[str, Any]] | None = Field(None, description="The whole new list of steps")
    edges: list[dict[str, Any]] | None = Field(None, description="The whole new list of links")


def _cancel_waiting_runs(ctx: ToolContext, row: Workflow) -> int:
    """A run the member hasn't approved yet would run a graph that's gone: those approvals are cancelled."""
    code = ctx.code("workflow", row.id)
    waiting = ctx.db.scalars(
        select(AiApproval).where(AiApproval.organization_id == ctx.organization_id, AiApproval.tool == "run_workflow",
                                 AiApproval.status == "pending")
    )  # fmt: skip
    count = 0
    for approval in waiting:
        target = (approval.arguments or {}).get("workflow")
        if target == code or (target and _same_workflow(ctx, target, row.id)):
            approval.status, approval.decided_at = "cancelled", clock.now()
            count += 1
    return count


def _same_workflow(ctx: ToolContext, code: object, workflow_id: int) -> bool:
    try:
        return ctx.id_of("workflow", code) == workflow_id
    except ToolError:
        return False


@tool("update_workflow", group="workflows", description="Change an automation.", input_model=UpdateWorkflowIn,
      risk="write", rights=(MANAGE,), needs_phase="10", step_label="Changing the automation")  # fmt: skip
def update_workflow(ctx: ToolContext, args: UpdateWorkflowIn) -> ToolResult:
    row = workflow_for(ctx, args.workflow)
    body: dict[str, Any] = {}
    if args.name is not None:
        body["name"] = args.name
    if "description" in args.model_fields_set:
        body["description"] = args.description
    if args.nodes is not None or args.edges is not None:
        current = [node_view(ctx, n) for n in row.nodes or []]
        nodes, edges = _graph_input(ctx, args.nodes if args.nodes is not None else current,
                                    args.edges if args.edges is not None else row.edges)  # fmt: skip
        # Secrets the AI never saw stay: an API step keeps its saved token unless a new one is given.
        body["nodes"], body["edges"] = _keep_secret_refs(row, nodes), edges
    if approvals.needs_policy_approval(ctx):
        return approvals.request(ctx, arguments_of(args), title=f'Change the automation "{row.name}"',
                                 reasons=[approvals.STRICT_REASON],
                                 targets=[approvals.target(ctx.db, "workflow", row.id)])  # fmt: skip
    try:
        row = service.update(ctx.db, row, ctx.user_id, body, by_ai=True, check_version=False)
    except ApiError as error:
        raise _plain(error) from None
    cancelled = _cancel_waiting_runs(ctx, row)
    ctx.db.commit()
    checked = validation.validate(ctx.db, row.nodes or [], row.edges or [], who=_who(ctx), workflow=row)
    summary = f'Changed the automation "{row.name}"'
    change = Change("update", "workflow", row.id, row.name, summary, after={"version": row.version}, undoable=False)
    content: dict[str, Any] = {"workflow": ctx.code("workflow", row.id), "valid": checked["valid"],
                               "problems": _problems(checked), "url": workflow_url(ctx, row)}  # fmt: skip
    if cancelled:
        content["cancelled_run_requests"] = cancelled
    return ToolResult(content=content, changes=[change], summary=summary)


def _keep_secret_refs(row: Workflow, nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stored = {n["id"]: n for n in row.nodes or []}
    for node in nodes:
        before = stored.get(node["id"])
        if before is not None and (before.get("config") or {}).get("secret_ref"):
            node["config"].setdefault("secret_ref", before["config"]["secret_ref"])
    return nodes


class RunWorkflowIn(BaseModel):
    workflow: str = Field(description="The automation's code (wf_...)")
    dry_run: bool = Field(False, description="Read and process only: no API calls, writes or messages")
    version: int | None = Field(None, description="Set by the approval: the version the member approved")


def _risky(ctx: ToolContext, row: Workflow) -> tuple[list[str], list[str]]:
    """Who a run sends to besides the member, and where it writes."""
    own = (ctx.auth.user.email or "").lower()
    sends: list[str] = []
    writes: list[str] = []
    for node in row.nodes or []:
        config = node.get("config") or {}
        if node.get("type") == "email":
            others = [r for r in validation.split_list(config.get("recipients")) if r.lower() != own]
            sends.extend(others)
        elif node.get("type") == "slack":
            sends.extend(validation.split_list(config.get("channel")) or ["the Slack channel"])
        elif node.get("type") == "whatsapp":
            sends.extend(validation.split_list(config.get("phones")))
        elif node.get("type") == "store_database":
            writes.append(str(config.get("table") or node.get("name")))
    return sends, writes


@tool("run_workflow", group="workflows", description="Run an automation.", input_model=RunWorkflowIn, risk="write",
      rights=(MANAGE,), needs_phase="10", step_label="Starting the run")  # fmt: skip
def run_workflow(ctx: ToolContext, args: RunWorkflowIn) -> ToolResult:
    row = workflow_for(ctx, args.workflow)
    if args.version is not None and args.version != row.version:
        raise ToolError("approval_cancelled", CHANGED)
    checked = validation.validate(ctx.db, row.nodes or [], row.edges or [], who=_who(ctx), workflow=row)
    if not checked["valid"]:
        raise ToolError("invalid_workflow", NOT_VALID.format(message=checked["issues"][0]["message"]))
    if not args.dry_run and not ctx.approved:
        sends, writes = _risky(ctx, row)
        reasons = ([SENDS_REASON] if sends else []) + ([WRITES_REASON] if writes else [])
        if not reasons and approvals.needs_policy_approval(ctx):
            reasons = [approvals.STRICT_REASON]
        if reasons:
            details: list[dict[str, Any]] = [{"label": "Automation", "value": row.name}]
            if sends:
                details.append({"label": "Sends to", "items": sends[:20]})
            if writes:
                details.append({"label": "Writes to", "items": writes[:20]})
            return approvals.request(ctx, {**arguments_of(args), "version": row.version},
                                     title=f'Run the automation "{row.name}"', reasons=reasons, details=details,
                                     targets=[approvals.target(ctx.db, "workflow", row.id)])  # fmt: skip
    try:
        run = engine.start_run(ctx.db, row, user_id=ctx.user_id, trigger="ai", dry_run=args.dry_run)
    except ApiError as error:
        raise _plain(error) from None
    summary = f'{"Dry-ran" if args.dry_run else "Ran"} the automation "{row.name}"'
    return ToolResult(content={"run": ctx.code("run", run.id), "number": run.number, "status": run.status,
                               "url": workflow_url(ctx, row)}, summary=summary)  # fmt: skip


class WorkflowScheduleIn(BaseModel):
    workflow: str = Field(description="The automation's code (wf_...)")
    schedule: str | None = Field(
        None, max_length=200, description='Text such as "every day at 6:00", a cron, or null to remove it'
    )
    timezone: str | None = Field(None, max_length=64, description="An IANA zone; the automation's own by default")


@tool("set_workflow_schedule", group="workflows", description="Schedule an automation.", input_model=WorkflowScheduleIn,
      risk="write", rights=(MANAGE,), surfaces=("mcp",), needs_phase="10", step_label="Scheduling")  # fmt: skip
def set_workflow_schedule(ctx: ToolContext, args: WorkflowScheduleIn) -> ToolResult:
    row = workflow_for(ctx, args.workflow)
    timezone = args.timezone or row.timezone
    if args.schedule:
        try:
            resolved = schedules.resolve(args.schedule, timezone)
        except schedules.ScheduleError as error:
            raise ToolError("invalid_schedule", error.message) from None
        label = resolved.description
    else:
        label = "no schedule"
    if approvals.needs_policy_approval(ctx):
        return approvals.request(ctx, arguments_of(args), title=f'Schedule the automation "{row.name}"',
                                 reasons=[approvals.STRICT_REASON], details=[{"label": "Schedule", "value": label}],
                                 targets=[approvals.target(ctx.db, "workflow", row.id)])  # fmt: skip
    try:
        body = {"enabled": bool(args.schedule), "schedule": args.schedule, "timezone": timezone}
        row = service.set_schedule(ctx.db, row, ctx.user_id, body)
    except ApiError as error:
        raise _plain(error) from None
    summary = f'Scheduled the automation "{row.name}"' if row.schedule_cron else f'Removed the schedule of "{row.name}"'
    change = Change("schedule", "workflow", row.id, row.name, summary, after={"schedule_cron": row.schedule_cron},
                    undoable=False)  # fmt: skip
    content = {"workflow": ctx.code("workflow", row.id), "schedule": service.schedule_description(row),
               "next_run_at": service.iso(row.next_run_at)}  # fmt: skip
    if row.schedule_cron and row.status != "ready":
        content["note"] = "Drafts don't run on their schedule. Publish the automation to start it."
    return ToolResult(content=content, changes=[change], summary=summary)


class WorkflowCancelRunIn(BaseModel):
    run: str = Field(description="The run's code (run_...)")


@tool("cancel_workflow_run", group="workflows", description="Cancel a running automation.",
      input_model=WorkflowCancelRunIn, risk="write", rights=(MANAGE,), surfaces=("mcp",), needs_phase="10",
      step_label="Cancelling the run")  # fmt: skip
def cancel_workflow_run(ctx: ToolContext, args: WorkflowCancelRunIn) -> ToolResult:
    run_id = ctx.id_of("run", args.run)
    run = ctx.db.get(WorkflowRun, run_id)
    if run is None or run.organization_id != ctx.organization_id:
        raise not_found("run", args.run)
    try:
        run = engine.cancel(ctx.db, run)
    except ApiError as error:
        raise _plain(error) from None
    return ToolResult(content={"run": ctx.code("run", run.id), "status": "cancelled"},
                      summary=f"Cancelled run #{run.number}")  # fmt: skip


@tool("delete_workflow", group="manage", description="Delete an automation." + ASKS_FIRST, input_model=WorkflowIn,
      risk="asks_first", rights=(MANAGE,), surfaces=("mcp",), needs_phase="10", step_label=ASKING)  # fmt: skip
def delete_workflow(ctx: ToolContext, args: WorkflowIn) -> ToolResult:
    row = workflow_for(ctx, args.workflow)
    if not ctx.approved:
        details = [{"label": "Automation", "value": row.name},
                   {"label": "Steps", "value": str(len(row.nodes or []))}]  # fmt: skip
        return approvals.request(ctx, arguments_of(args), title=f'Delete the automation "{row.name}"',
                                 reasons=[DELETE_REASON], details=details,
                                 targets=[approvals.target(ctx.db, "workflow", row.id)])  # fmt: skip
    code, name, workflow_id = ctx.code("workflow", row.id), row.name, row.id
    before = service.export(row)
    try:
        service.delete_workflow(ctx.db, row, ctx.user_id)
    except ApiError as error:
        raise _plain(error) from None
    summary = f'Deleted the automation "{name}"'
    change = Change("delete", "workflow", workflow_id, name, summary, before=before, undoable=False)
    return ToolResult(content={"workflow": code, "name": name, "deleted": True}, changes=[change], summary=summary)
