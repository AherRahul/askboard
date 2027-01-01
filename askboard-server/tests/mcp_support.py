"""Shared helpers for the AI connectors (MCP) tests (plan 09 section 5.8): turn connectors on with a policy, make a
personal key, and call a tool as an AI client.

Not a test module (no `test_` prefix); import what you need.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.ai.tools.base import Caller
from app.ai.tools.runner import ToolOutcome, org_session, run_tool
from app.core import clock
from app.mcp import policy as mcp_policy
from app.mcp import secrets
from app.models import McpConnection
from tests.conftest import Org

ALL_TOOLSETS = ["core", "charts", "dashboards", "schedules", "workflows", "semantic", "context", "warehouse", "raw"]


def enable_connectors(org: Org, **changes: Any) -> None:
    """Connectors on (plus any other policy fields, e.g. admin_tools_enabled=True, raw_sql_mode="policy_gated")."""
    with org_session(org.id) as db:
        mcp_policy.update(db, org.id, org.admin.id, {"enabled": True, **changes}, tool_names=_tool_names())
        db.commit()


def _tool_names() -> set[str]:
    from app.ai.tools import registry

    return set(registry.load_tools())


def make_key(
    org: Org,
    who: str = "admin",
    *,
    access: tuple[str, ...] = ("read", "write"),
    toolsets: tuple[str, ...] = ("core", "charts", "dashboards", "schedules"),
    name: str = "Test key",
    days: int = 30,
) -> tuple[int, str]:
    """A personal key row straight in the database (no code step): its id and the key itself."""
    key = secrets.new_secret(secrets.PAT_PREFIX)
    with org_session(org.id) as db:
        row = McpConnection(
            organization_id=org.id,
            user_id=getattr(org, who).id,
            kind="personal_key",
            name=name,
            key_prefix=secrets.display_prefix(key),
            key_hash=secrets.fingerprint(key),
            access=list(access),
            toolsets=list(toolsets),
            expires_at=clock.now() + timedelta(days=days),
        )
        db.add(row)
        db.commit()
        return row.id, key


def call_as_client(
    org: Org, connection_id: int, name: str, args: dict[str, Any], who: str = "admin", **extra: Any
) -> ToolOutcome:
    """Run one tool the way the MCP server does: through the phase 08 runner, as an AI client."""
    caller = Caller(
        organization_id=org.id,
        user_id=getattr(org, who).id,
        through="mcp",
        connection_id=connection_id,
        client_label="Test client · Test key",
        **extra,
    )
    return run_tool(caller, name, args, tool_use_id=None)
