"""The connection check every MCP tool call passes inside `run_tool` (plan 09 sections 4.2 and 4.14).

The HTTP layer already refused dead tokens and switched-off workspaces before the call got here; this check runs in
the tool's own session, at the moment the tool runs, so an approval carried out later and a policy saved a second
ago are both judged on what is true now.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.core import clock
from app.mcp import grants, policy
from app.models import McpConnection

if TYPE_CHECKING:
    from app.ai.tools.base import Caller, ToolSpec
    from app.api.deps import Auth

CONNECTION_STOPPED = "This connection has stopped. Connect again or use another key."
CONNECTORS_OFF = "AI connectors are off for this workspace."


def live(row: McpConnection | None) -> bool:
    return row is not None and row.ended_at is None and row.expires_at > clock.now()


def tool_reason(db: Session, auth: Auth, caller: Caller, spec: ToolSpec) -> str | None:
    """None when this connection may call this tool now; otherwise the sentence the client gets."""
    if caller.connection_id is None:
        return grants.NOT_OFFERED
    row = db.get(McpConnection, caller.connection_id)
    if row is None or row.organization_id != caller.organization_id or row.user_id != caller.user_id:
        return grants.NOT_OFFERED
    if not live(row):
        return CONNECTION_STOPPED
    current = policy.read(db, caller.organization_id)
    if not current.enabled:
        return CONNECTORS_OFF
    found = grants.compute(current, set(auth.permissions), row.access, row.toolsets)
    if grants.tool_blocked(current, found, spec.name, spec.risk, spec.mcp_toolset, spec.surfaces):
        return grants.NOT_OFFERED
    return None
