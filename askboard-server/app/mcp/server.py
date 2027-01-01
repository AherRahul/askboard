"""The MCP server behind /mcp (plan 09 sections 4.3 to 4.6 and 4.13): the SDK's low-level `Server`, because the tool
list differs per connection.

- `tools/list`: the registry's tools on the `mcp` surface that this connection may use now (the member's rights,
  the connection's levels and toolsets, the workspace policy), ordered by toolset then name.
- `tools/call`: phase 08's `run_tool` with `through="mcp"`, in a worker thread. A tool that isn't offered, or a
  connection over its daily cap, gets a plain-sentence `isError` result and a refused AI Activity row; the result's
  JSON is both `structuredContent` and one text block.
- `prompts/*`: the six prompts of 4.5, listed only when the tools they use are offered.
- `resources/*`: the chart catalogue, the dashboard themes and a dataset's description by code.

The caller (workspace, member, connection) was checked by `app/mcp/transport.py` and is read from the request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import anyio
import mcp_types as types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel.server import Server
from mcp.shared.exceptions import MCPError
from sqlalchemy.orm import Session

from app.ai import activity
from app.ai.tools import registry
from app.ai.tools.base import ToolSpec
from app.ai.tools.runner import ToolOutcome, build_auth, offer_context, org_session, run_tool
from app.config import get_settings
from app.core import audit
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.mcp import connections, gate, grants, policy
from app.mcp.transport import McpIdentity, identity_of
from app.models import McpConnection

log = get_logger("dataviz.mcp")

VERSION = "0.1.0"
INSTRUCTIONS = (
    "Call whoami first. Datasets, charts, boards and people have codes such as ds_...; use them, never numbers. "
    "A board is Askboard's dashboard: its tools and codes still say dashboard (dash_...). "
    "Say what you want to know and Askboard writes the SQL. When a tool returns an approval link, the "
    "member must open it; nothing happens until they approve."
)
DAILY_CAP = "This connection reached its daily limit of {n} tool calls. It starts again at midnight."
WRITE_NOTE = "Creates a private draft unless your workspace asks first."
# Write tools that make no draft get their own note (a refresh reloads data; it creates nothing).
WRITE_NOTES = {"refresh_dataset": "Runs at once unless your workspace asks first."}
ASKS_NOTE = "Returns an approval link; nothing happens until the member approves."
DESTRUCTIVE = {"remove_member", "delete_security_policy", "restore_dashboard_version"}
# Short titles where the name alone reads badly; the rest are the name in words ("query_dataset": "Query dataset").
TITLES = {
    "whoami": "Who am I",
    "fetch": "Fetch an item",
    "get_result": "Page through a result",
    "check_action": "Check an approval",
    "find_data": "Find data for a question",
    "query_dataset": "Query a dataset",
    "run_sql": "Run read-only SQL",
    "update_data_context": "Update the Data glossary",
    "upsert_security_policy": "Add or change an access rule",
}
# Tool names keep their first words; titles use Askboard's names for those things ("build_dashboard": "Build board").
TITLE_WORDS = (
    ("security policies", "access rules"),
    ("security policy", "access rule"),
    ("dashboard", "board"),
    ("workflow", "automation"),
    ("report", "digest"),
    ("connections", "sources"),
)


# --- What this connection may use ---------------------------------------------------------------------------


@dataclass
class Offer:
    specs: list[ToolSpec]
    names: set[str]


def offered(identity: McpIdentity) -> Offer:
    """The tools this connection may be offered now. Sync: run it in a worker thread."""
    with org_session(identity.organization_id) as db:
        caller = identity.caller()
        auth, _ = build_auth(db, caller)
        row = db.get(McpConnection, identity.connection_id)
        if auth is None or not gate.live(row):
            return Offer([], set())
        assert row is not None
        db.info["auth"] = auth
        current = policy.read(db, identity.organization_id)
        if not current.enabled:
            return Offer([], set())
        found = grants.compute(current, set(auth.permissions), row.access, row.toolsets)
        offer = offer_context(db, auth, "mcp")
        specs = [
            spec
            for spec in registry.load_tools().values()
            if "mcp" in spec.surfaces
            and registry.offer_reason(spec, offer) is None
            and not grants.tool_blocked(current, found, spec.name, spec.risk, spec.mcp_toolset, spec.surfaces)
        ]
        db.commit()
    specs.sort(key=registry.mcp_order)
    return Offer(specs, {s.name for s in specs})


def title_of(spec: ToolSpec) -> str:
    found = TITLES.get(spec.name)
    if found:
        return found
    title = spec.name.replace("_", " ")
    for old, new in TITLE_WORDS:
        title = title.replace(old, new)
    return title.capitalize()


def tool_definition(spec: ToolSpec) -> types.Tool:
    """4.4's mapping: name, title, description (with the write or approval note), input schema, annotations."""
    description = spec.description.strip()
    note = {"write": WRITE_NOTES.get(spec.name, WRITE_NOTE), "asks_first": ASKS_NOTE}.get(spec.risk)
    if note and note not in description:  # MCP-only tools may carry it already
        description = f"{description} {note}"
    read = spec.risk == "read"
    title = title_of(spec)
    annotations = types.ToolAnnotations(
        title=title,
        read_only_hint=read,
        destructive_hint=(not read) and (spec.name.startswith("delete_") or spec.name in DESTRUCTIVE),
        idempotent_hint=read,
        open_world_hint=False,
    )
    return types.Tool(
        name=spec.name,
        title=title,
        description=description,
        input_schema=registry.input_schema(spec),
        annotations=annotations,
    )


# --- tools/call ---------------------------------------------------------------------------------------------------


def _refuse(db: Session, identity: McpIdentity, name: str, arguments: dict[str, Any], reason: str) -> None:
    """A refused call that never reached `run_tool`: the same AI Activity and audit rows it would write."""
    row = activity.record(
        db,
        organization_id=identity.organization_id,
        kind="tool_call",
        result="refused",
        summary=f"Called {name}",
        through="mcp",
        user_id=identity.user_id,
        tool=name[:60],
        arguments=arguments,
        reason=reason,
        connection_id=identity.connection_id,
        client_label=identity.client_label,
    )
    audit.write(
        db,
        organization_id=identity.organization_id,
        action="ai.tool_call",
        entity_type="ai_tool_call",
        entity_id=row.id,
        after={"tool": name[:60], "result": "refused", "through": "mcp"},
        actor=(audit.actor_for(db, identity.user_id) or {}) | {"actor_type": "ai"},
    )
    db.commit()


def count_call(db: Session, identity: McpIdentity) -> int:
    """Add one to today's counter (whoami's `used_today` reads it too); 0 when Redis is down."""
    key = connections.calls_key(db, identity.organization_id, identity.connection_id)
    try:
        client = get_redis()
        used = int(client.incr(key))
        if used == 1:
            client.expire(key, 2 * 24 * 3600)
    except Exception:
        return 0  # Redis down: don't block the member's work over a counter
    return used


def precheck(identity: McpIdentity, name: str, arguments: dict[str, Any]) -> str | None:
    """Why the call stops before the tool runs (not an MCP tool, the daily cap), else None. Counts the call."""
    with org_session(identity.organization_id) as db:
        spec = registry.get(name)
        if spec is None or "mcp" not in spec.surfaces:
            _refuse(db, identity, name, arguments, grants.NOT_OFFERED)
            return grants.NOT_OFFERED
        cap = policy.read(db, identity.organization_id).daily_tool_call_cap
        used = count_call(db, identity)
        if cap > 0 and used > cap:
            message = DAILY_CAP.format(n=f"{cap:,}")
            _refuse(db, identity, name, arguments, message)
            return message
        db.commit()
    return None


def _text(value: str) -> list[types.ContentBlock]:
    return [types.TextContent(type="text", text=value)]


def error_message(outcome: ToolOutcome) -> str:
    """The one plain sentence of a refused or failed call."""
    try:
        data = json.loads(outcome.content)
    except ValueError:
        return outcome.content
    message = data.get("message") if isinstance(data, dict) else None
    return message if isinstance(message, str) and message else outcome.content


def to_result(outcome: ToolOutcome) -> types.CallToolResult:
    """The tool's JSON as `structuredContent` and one compact text block; errors as one plain sentence."""
    try:
        data: Any = json.loads(outcome.content)
    except ValueError:
        data = None
    structured = data if isinstance(data, dict) else ({"result": data} if data is not None else None)
    if outcome.is_error:
        return types.CallToolResult(content=_text(error_message(outcome)), structured_content=structured, is_error=True)
    return types.CallToolResult(content=_text(outcome.content), structured_content=structured, is_error=False)


def refused(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=_text(message), structured_content={"error": "refused", "message": message}, is_error=True
    )


# --- Prompts (4.5) ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PromptSpec:
    name: str
    title: str
    arguments: tuple[tuple[str, str, bool], ...]  # (name, description, required)
    needs: tuple[str, ...]  # tools that must be offered


PROMPTS = (
    PromptSpec(
        "explore_dataset",
        "Explore a dataset",
        (("dataset", "A dataset's name or code (ds_...)", True),),
        ("describe_dataset", "query_dataset"),
    ),
    PromptSpec(
        "answer_question",
        "Answer a data question",
        (("question", "The business question", True),),
        ("find_data", "query_dataset"),
    ),
    PromptSpec(
        "choose_charts",
        "Choose charts",
        (("dataset", "A dataset's name or code (ds_...)", True), ("goal", "What the charts should show", True)),
        ("recommend_charts", "validate_chart"),
    ),
    PromptSpec(
        "build_dashboard",
        "Build a board",
        (("requirements", "What the board is for and what it shows", True), ("dataset", "A dataset", False)),
        ("build_dashboard",),
    ),
    PromptSpec(
        "schedule_report",
        "Schedule a digest",
        (("what", "The board or chart to send", True), ("when", "When to send it", True), ("to", "Who", False)),
        ("preview_schedule", "create_report"),
    ),
    PromptSpec(
        "document_dataset",
        "Document a dataset",
        (("dataset", "A dataset's name or code (ds_...)", True),),
        ("get_documentation_gaps", "update_dataset_semantics", "update_data_context"),
    ),
)
PROMPT_BY_NAME = {p.name: p for p in PROMPTS}


def prompt_text(name: str, args: dict[str, str]) -> str:
    a = {k: v.strip() for k, v in args.items() if isinstance(v, str)}
    if name == "explore_dataset":
        return (
            f"Explore the dataset {a['dataset']} in Askboard. Call describe_dataset, then answer the three "
            "to five most useful first questions about it with query_dataset, and say which filters and period "
            "each answer used."
        )
    if name == "answer_question":
        return (
            f"Answer this business question from my Askboard data: {a['question']}. Start with "
            "find_data, use a verified answer when one fits, query with query_dataset, and say which dataset, "
            "filters and period you used."
        )
    if name == "choose_charts":
        return (
            f"Pick chart types and settings in Askboard for this goal: {a['goal']}, using {a['dataset']}. "
            "Call recommend_charts, then validate_chart for each one you suggest, and explain the choice."
        )
    if name == "build_dashboard":
        use = f" Use the dataset {a['dataset']}." if a.get("dataset") else ""
        return (
            f"Turn these requirements into a complete board in Askboard: {a['requirements']}.{use} "
            "Plan the tiles and filters, show me the plan, then call build_dashboard; it asks me before adding "
            "anything."
        )
    if name == "schedule_report":
        to = f" to {a['to']}" if a.get("to") else ""
        return (
            f"Schedule {a['what']} to be sent {a['when']}{to}. Use preview_schedule to confirm the next send times, "
            "then create_report. Sending to anyone but me waits for my approval."
        )
    return (
        f"Describe the columns and metrics of the dataset {a['dataset']}. Use get_documentation_gaps, then "
        "update_dataset_semantics and update_data_context. Keep each description to one sentence."
    )


def prompt_definition(spec: PromptSpec) -> types.Prompt:
    return types.Prompt(
        name=spec.name,
        title=spec.title,
        description=spec.title,
        arguments=[types.PromptArgument(name=n, description=d, required=r) for n, d, r in spec.arguments],
    )


# --- Resources (4.6) ----------------------------------------------------------------------------------------------

CATALOG_URI = "aidv://chart-catalog"
THEMES_URI = "aidv://dashboard-themes"
WORKFLOW_NODES_URI = "aidv://workflow-node-types"
DATASET_PREFIX = "aidv://datasets/"


def resources_for(names: set[str]) -> list[types.Resource]:
    found: list[types.Resource] = []
    if "get_chart_catalog" in names:
        found.append(
            types.Resource(
                name="chart-catalog",
                title="Chart catalogue",
                uri=CATALOG_URI,
                description="Every chart type and its settings.",
                mime_type="application/json",
            )
        )
    if "get_dashboard" in names:
        found.append(
            types.Resource(
                name="dashboard-themes",
                title="Board themes",
                uri=THEMES_URI,
                description="The themes a board can use.",
                mime_type="application/json",
            )
        )
    if "get_workflow_catalog" in names:  # phase 10: only while the Workflows tools are offered
        found.append(
            types.Resource(
                name="workflow-node-types",
                title="Automation node types",
                uri=WORKFLOW_NODES_URI,
                description="The steps an automation can contain.",
                mime_type="application/json",
            )
        )
    return found


def dataset_markdown(found: dict[str, Any]) -> str:
    """`describe_dataset`'s reply as Markdown (hidden columns are already left out)."""
    lines = [f"# {found.get('name')}", ""]
    if found.get("description"):
        lines += [str(found["description"]), ""]
    lines += [f"Code: {found.get('dataset')}", f"Open: {found.get('url')}", ""]
    time_range = found.get("time_range")
    if time_range:
        lines += [f"Time range: {json.dumps(time_range, default=str)}", ""]
    lines.append("## Columns")
    for col in found.get("columns") or []:
        if isinstance(col, dict):
            label = f" - {col['label']}" if col.get("label") and col.get("label") != col.get("name") else ""
            about = f": {col['description']}" if col.get("description") else ""
            lines.append(f"- `{col.get('name')}` ({col.get('type')}){label}{about}")
    metrics = found.get("metrics") or []
    if metrics:
        lines += ["", "## Metrics"]
        for m in metrics:
            if isinstance(m, dict):
                about = f": {m['description']}" if m.get("description") else ""
                lines.append(f"- `{m.get('name')}` = `{m.get('expression')}`{about}")
    return "\n".join(lines) + "\n"


def read_resource(identity: McpIdentity, uri: str, names: set[str]) -> types.ReadResourceResult:
    """Sync: run it in a worker thread."""
    if uri == CATALOG_URI and "get_chart_catalog" in names:
        from app.ai.tools.charts import catalog_items

        text = json.dumps({"chart_types": catalog_items()}, ensure_ascii=False)
        return types.ReadResourceResult(
            contents=[types.TextResourceContents(uri=uri, mime_type="application/json", text=text)]
        )
    if uri == THEMES_URI and "get_dashboard" in names:
        from app.dashboards.service import THEMES

        text = json.dumps({"themes": [{"key": t} for t in THEMES]})
        return types.ReadResourceResult(
            contents=[types.TextResourceContents(uri=uri, mime_type="application/json", text=text)]
        )
    if uri == WORKFLOW_NODES_URI and "get_workflow_catalog" in names:
        from app.workflows import catalog as workflow_catalog

        text = json.dumps({"node_types": workflow_catalog.as_json()}, ensure_ascii=False, default=str)
        return types.ReadResourceResult(
            contents=[types.TextResourceContents(uri=uri, mime_type="application/json", text=text)]
        )
    if uri.startswith(DATASET_PREFIX) and "describe_dataset" in names:
        code = uri.removeprefix(DATASET_PREFIX).strip("/")
        outcome = run_tool(identity.caller(), "describe_dataset", {"dataset": code})
        if outcome.is_error:
            raise MCPError(types.INVALID_PARAMS, error_message(outcome))
        found = json.loads(outcome.content)
        return types.ReadResourceResult(
            contents=[types.TextResourceContents(uri=uri, mime_type="text/markdown", text=dataset_markdown(found))]
        )
    raise MCPError(types.INVALID_PARAMS, f"Unknown resource: {uri}")


# --- Handlers -----------------------------------------------------------------------------------------------------


def _identity(ctx: ServerRequestContext[Any, Any]) -> McpIdentity:
    return identity_of(ctx.request)


async def on_list_tools(
    ctx: ServerRequestContext[Any, Any], params: types.PaginatedRequestParams | None
) -> types.ListToolsResult:
    found = await anyio.to_thread.run_sync(offered, _identity(ctx))
    return types.ListToolsResult(tools=[tool_definition(s) for s in found.specs])


async def on_call_tool(
    ctx: ServerRequestContext[Any, Any], params: types.CallToolRequestParams
) -> types.CallToolResult:
    identity = _identity(ctx)
    arguments: dict[str, Any] = dict(params.arguments or {})
    stop = await anyio.to_thread.run_sync(precheck, identity, params.name, arguments)
    if stop is not None:
        return refused(stop)
    outcome = await anyio.to_thread.run_sync(run_tool, identity.caller(), params.name, arguments)
    return to_result(outcome)


async def on_list_prompts(
    ctx: ServerRequestContext[Any, Any], params: types.PaginatedRequestParams | None
) -> types.ListPromptsResult:
    found = await anyio.to_thread.run_sync(offered, _identity(ctx))
    shown = [prompt_definition(p) for p in PROMPTS if set(p.needs) <= found.names]
    return types.ListPromptsResult(prompts=shown)


async def on_get_prompt(
    ctx: ServerRequestContext[Any, Any], params: types.GetPromptRequestParams
) -> types.GetPromptResult:
    spec = PROMPT_BY_NAME.get(params.name)
    found = await anyio.to_thread.run_sync(offered, _identity(ctx))
    if spec is None or not set(spec.needs) <= found.names:
        raise MCPError(types.INVALID_PARAMS, f"Unknown prompt: {params.name}")
    args = {k: str(v) for k, v in (params.arguments or {}).items()}
    for name, _, required in spec.arguments:
        if required and not args.get(name, "").strip():
            raise MCPError(types.INVALID_PARAMS, f"{name}: required")
    message = types.PromptMessage(
        role="user", content=types.TextContent(type="text", text=prompt_text(spec.name, args))
    )
    return types.GetPromptResult(description=spec.title, messages=[message])


async def on_list_resources(
    ctx: ServerRequestContext[Any, Any], params: types.PaginatedRequestParams | None
) -> types.ListResourcesResult:
    found = await anyio.to_thread.run_sync(offered, _identity(ctx))
    return types.ListResourcesResult(resources=resources_for(found.names))


async def on_list_resource_templates(
    ctx: ServerRequestContext[Any, Any], params: types.PaginatedRequestParams | None
) -> types.ListResourceTemplatesResult:
    found = await anyio.to_thread.run_sync(offered, _identity(ctx))
    templates = []
    if "describe_dataset" in found.names:
        templates.append(
            types.ResourceTemplate(
                name="dataset",
                title="Dataset description",
                uri_template=DATASET_PREFIX + "{dataset}",
                description="Any dataset's description, by code (ds_...).",
                mime_type="text/markdown",
            )
        )
    return types.ListResourceTemplatesResult(resource_templates=templates)


async def on_read_resource(
    ctx: ServerRequestContext[Any, Any], params: types.ReadResourceRequestParams
) -> types.ReadResourceResult:
    identity = _identity(ctx)
    found = await anyio.to_thread.run_sync(offered, identity)
    result: types.ReadResourceResult = await anyio.to_thread.run_sync(
        read_resource, identity, str(params.uri), found.names
    )
    return result


SERVER: Server[Any] = Server(
    get_settings().brand_name,
    version=VERSION,
    title=get_settings().brand_name,
    instructions=INSTRUCTIONS,
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
    on_list_prompts=on_list_prompts,
    on_get_prompt=on_get_prompt,
    on_list_resources=on_list_resources,
    on_list_resource_templates=on_list_resource_templates,
    on_read_resource=on_read_resource,
)
