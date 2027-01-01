"""The /mcp endpoint and MCP server (plan 09 sections 4.3 to 4.6, 4.13, 4.14 and 6.8), spoken as plain JSON-RPC over
Streamable HTTP, the way any MCP client sends it.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.tools.runner import org_session
from app.core import clock
from app.main import app
from app.mcp import grants, server, transport
from app.mcp.connections import expire_due
from app.models import AiActivity, McpConnection
from tests.conftest import Org, data, grant, signed_in
from tests.mcp_support import enable_connectors, make_key

VERSION = "2025-11-25"


def mcp(
    org: Org,
    key: str | None,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    host: str | None = None,
    http: str = "POST",
    version: str = VERSION,
    extra: dict[str, str] | None = None,
) -> httpx.Response:
    client = TestClient(app, base_url=f"http://{host or org.host}", raise_server_exceptions=False)
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": version,
        **(extra or {}),
    }
    if key:
        headers["Authorization"] = f"Bearer {key}"
    body: dict[str, Any] = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    if http != "POST":
        return client.request(http, "/mcp", headers=headers)
    return client.post("/mcp", json=body, headers=headers)


def result(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    body = response.json()
    assert "error" not in body, body
    return dict(body["result"])


def call(org: Org, key: str, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return result(mcp(org, key, "tools/call", {"name": name, "arguments": arguments or {}}))


def tool_names(org: Org, key: str) -> list[str]:
    return [t["name"] for t in result(mcp(org, key, "tools/list"))["tools"]]


def activity_rows(org: Org) -> list[AiActivity]:
    with org_session(org.id) as db:
        return list(db.scalars(select(AiActivity).order_by(AiActivity.id)))


# --- The HTTP layer -------------------------------------------------------------------------------------------


def test_the_root_host_has_no_mcp_endpoint(org_a: Org) -> None:
    response = mcp(org_a, None, "initialize", host="app.localhost")
    assert response.status_code == 404


def test_no_token_points_oauth_clients_at_sign_in(org_a: Org) -> None:
    response = mcp(org_a, None, "initialize")
    assert response.status_code == 401
    challenge = response.headers["www-authenticate"]
    assert challenge.startswith("Bearer resource_metadata=")
    assert f"http://{org_a.host}/.well-known/oauth-protected-resource/mcp" in challenge
    assert "invalid_token" not in challenge


def test_unknown_and_other_workspace_keys_are_401(org_a: Org, org_b: Org) -> None:
    enable_connectors(org_a)
    enable_connectors(org_b)
    response = mcp(org_a, "aidv_pat_" + "x" * 40, "tools/list")
    assert response.status_code == 401
    assert 'error="invalid_token"' in response.headers["www-authenticate"]
    _, other = make_key(org_b)
    assert mcp(org_a, other, "tools/list").status_code == 401  # a key works only on its own workspace's host
    assert mcp(org_b, other, "tools/list").status_code == 200


def test_kill_switch_and_module_off_pause_without_ending(org_a: Org) -> None:
    connection_id, key = make_key(org_a)
    response = mcp(org_a, key, "tools/list")
    assert response.status_code == 403
    assert response.json() == {
        "error": "connectors_off",
        "error_description": "AI connectors are off for this workspace.",
    }
    enable_connectors(org_a)
    assert mcp(org_a, key, "tools/list").status_code == 200
    enable_connectors(org_a, enabled=False)
    assert mcp(org_a, key, "tools/list").status_code == 403
    enable_connectors(org_a)
    assert mcp(org_a, key, "tools/list").status_code == 200  # nothing was ended
    with org_session(org_a.id) as db:
        row = db.get(McpConnection, connection_id)
        assert row is not None and row.ended_at is None


def test_a_member_needs_connect_ai_clients(org_a: Org) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a, "member", access=("read",), toolsets=("core",))
    response = mcp(org_a, key, "tools/list")
    assert response.status_code == 403
    assert response.json()["error"] == "insufficient_scope"
    grant(org_a, org_a.member.id, "mcp.execute", "datasets.read")
    assert mcp(org_a, key, "tools/list").status_code == 200


def test_get_and_delete_are_405(org_a: Org) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a)
    assert mcp(org_a, key, "", http="GET").status_code == 405
    assert mcp(org_a, key, "", http="DELETE").status_code == 405


def test_rate_limit_answers_429_with_retry_after(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a)
    monkeypatch.setattr(transport, "PER_MINUTE", 2)
    assert mcp(org_a, key, "ping").status_code == 200
    assert mcp(org_a, key, "ping").status_code == 200
    response = mcp(org_a, key, "ping")
    assert response.status_code == 429
    assert 1 <= int(response.headers["retry-after"]) <= 60


def test_revoked_and_expired_keys_stop_at_the_next_call(org_a: Org) -> None:
    enable_connectors(org_a)
    revoked_id, revoked = make_key(org_a, name="Old laptop")
    _, expiring = make_key(org_a, name="Short", days=7)
    api = signed_in(org_a)
    assert data(api.delete(f"/mcp/connections/{revoked_id}"))["ended"] is True
    response = mcp(org_a, revoked, "tools/list")
    assert response.status_code == 401
    assert response.json()["error_description"] == transport.REVOKED
    clock.freeze(clock.now() + timedelta(days=8))
    response = mcp(org_a, expiring, "tools/list")
    assert response.status_code == 401
    assert response.json()["error_description"] == transport.KEY_EXPIRED
    with org_session(org_a.id) as db:
        db.info["platform"] = True
        assert expire_due(db) == 1
        row = db.scalar(select(McpConnection).where(McpConnection.name == "Short"))
        assert row is not None and row.ended_reason == "expired"


# --- initialize, tools/list ------------------------------------------------------------------------------------


def test_initialize_names_the_server_and_remembers_the_client(org_a: Org) -> None:
    enable_connectors(org_a)
    connection_id, key = make_key(org_a, name="Laptop")
    params = {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": {"name": "Claude Code", "version": "2.1"}}
    found = result(mcp(org_a, key, "initialize", params))
    assert found["serverInfo"]["name"] == "Askboard"
    assert found["instructions"].startswith("Call whoami first.")
    assert {"tools", "prompts", "resources"} <= set(found["capabilities"])
    call(org_a, key, "whoami")
    rows = activity_rows(org_a)
    assert rows[-1].client_label == "Claude Code · Laptop"
    assert rows[-1].connection_id == connection_id
    assert rows[-1].through == "mcp"


def test_tools_list_follows_the_connections_choices(org_a: Org) -> None:
    enable_connectors(org_a)
    _, read_core = make_key(org_a, access=("read",), toolsets=("core",))
    names = tool_names(org_a, read_core)
    assert {"whoami", "search", "fetch", "find_data", "query_dataset"} <= set(names)
    assert "list_charts" not in names  # Charts not chosen
    assert "create_dataset" not in names  # a Write tool with Read only
    for insight_only in ("render_chart", "propose_chart", "propose_dashboard", "propose_dataset", "ask_user"):
        assert insight_only not in names

    _, writer = make_key(org_a, access=("read", "write"), toolsets=("core", "charts"))
    tools = {t["name"]: t for t in result(mcp(org_a, writer, "tools/list"))["tools"]}
    assert "create_chart" in tools and "list_charts" in tools
    names = list(tools)
    assert names.index("whoami") < names.index("list_charts")  # Core first, then Charts
    assert tools["create_chart"]["description"].endswith(server.WRITE_NOTE)
    assert tools["create_chart"]["annotations"]["readOnlyHint"] is False
    assert tools["list_charts"]["annotations"] == {
        "title": "List charts",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
    assert tools["create_chart"]["inputSchema"]["type"] == "object"


def test_a_disabled_tool_is_never_listed_or_run(org_a: Org) -> None:
    enable_connectors(org_a, disabled_tools=["search"])
    _, key = make_key(org_a)
    assert "search" not in tool_names(org_a, key)
    found = call(org_a, key, "search", {"query": "sales"})
    assert found["isError"] is True
    assert found["content"][0]["text"] == grants.NOT_OFFERED


# --- tools/call --------------------------------------------------------------------------------------------------


def test_whoami_says_who_and_what_the_connection_may_do(org_a: Org) -> None:
    enable_connectors(org_a, daily_tool_call_cap=50)
    _, key = make_key(org_a, name="Laptop", access=("read", "write"), toolsets=("core", "charts"))
    found = call(org_a, key, "whoami")
    assert found["isError"] is False
    me = found["structuredContent"]
    assert me["member"]["email"] == org_a.admin.email
    assert me["workspace"]["name"] == org_a.name
    assert me["connection"]["name"] == "Laptop"
    assert me["connection"]["access"] == ["read", "write"]
    assert me["connection"]["toolsets"] == ["core", "charts"]
    assert me["limits"] == {"tool_calls_per_day": 50, "used_today": 1}
    assert me["raw_sql"] == "off"
    assert me["write_rule"] == "drafts_direct"
    assert found["content"][0]["type"] == "text"  # the same JSON for clients that ignore structured content


def test_a_tool_not_offered_is_refused_and_recorded(org_a: Org) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a, access=("read",), toolsets=("core", "charts"))
    for name in ("render_chart", "create_chart", "no_such_tool"):
        found = call(org_a, key, name, {})
        assert found["isError"] is True
        assert found["content"][0]["text"] == grants.NOT_OFFERED, name
    rows = [r for r in activity_rows(org_a) if r.kind == "tool_call"]
    assert [r.result for r in rows] == ["refused", "refused", "refused"]
    assert all(r.reason == grants.NOT_OFFERED for r in rows)


def test_the_daily_cap_stops_calls_until_midnight(org_a: Org) -> None:
    enable_connectors(org_a, daily_tool_call_cap=2)
    _, key = make_key(org_a)
    assert call(org_a, key, "whoami")["isError"] is False
    assert call(org_a, key, "whoami")["isError"] is False
    found = call(org_a, key, "whoami")
    assert found["isError"] is True
    assert found["content"][0]["text"] == server.DAILY_CAP.format(n="2")
    assert activity_rows(org_a)[-1].result == "refused"


def test_search_fetch_and_check_action_refuse_unknown_codes(org_a: Org) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a)
    found = call(org_a, key, "search", {"query": "nothing like this"})
    assert found["structuredContent"] == {"results": []}
    found = call(org_a, key, "fetch", {"id": "ch_made_up"})
    assert found["isError"] is True
    found = call(org_a, key, "check_action", {"approval": "apr_made_up"})
    assert found["isError"] is True


def test_last_used_is_written_at_most_once_a_minute(org_a: Org) -> None:
    enable_connectors(org_a)
    connection_id, key = make_key(org_a)
    mcp(org_a, key, "ping")
    with org_session(org_a.id) as db:
        row = db.get(McpConnection, connection_id)
        assert row is not None and row.last_used_at is not None
        first = row.last_used_at
    clock.freeze(clock.now() + timedelta(seconds=20))
    mcp(org_a, key, "ping")
    with org_session(org_a.id) as db:
        row = db.get(McpConnection, connection_id)
        assert row is not None and row.last_used_at == first


# --- Prompts and resources -------------------------------------------------------------------------------------


def test_prompts_follow_the_offered_tools(org_a: Org) -> None:
    enable_connectors(org_a)
    _, core_only = make_key(org_a, access=("read",), toolsets=("core",))
    names = [p["name"] for p in result(mcp(org_a, core_only, "prompts/list"))["prompts"]]
    assert names == ["explore_dataset", "answer_question"]
    _, charts = make_key(org_a, access=("read", "write"), toolsets=("core", "charts"))
    names = [p["name"] for p in result(mcp(org_a, charts, "prompts/list"))["prompts"]]
    assert "choose_charts" in names and "schedule_report" not in names  # schedules wait for phase 10
    found = result(mcp(org_a, charts, "prompts/get", {"name": "answer_question", "arguments": {"question": "Q3?"}}))
    assert "Answer this business question from my Askboard data: Q3?" in found["messages"][0]["content"]["text"]
    response = mcp(org_a, core_only, "prompts/get", {"name": "choose_charts", "arguments": {}})
    assert "error" in response.json()


def test_resources_list_and_read(org_a: Org) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a, access=("read",), toolsets=("core", "charts", "dashboards"))
    uris = [r["uri"] for r in result(mcp(org_a, key, "resources/list"))["resources"]]
    assert uris == ["aidv://chart-catalog", "aidv://dashboard-themes"]
    templates = result(mcp(org_a, key, "resources/templates/list"))["resourceTemplates"]
    assert templates[0]["uriTemplate"] == "aidv://datasets/{dataset}"
    found = result(mcp(org_a, key, "resources/read", {"uri": "aidv://chart-catalog"}))
    assert '"chart_types"' in found["contents"][0]["text"]
    response = mcp(org_a, key, "resources/read", {"uri": "aidv://datasets/ds_made_up"})
    assert "error" in response.json()
    # The workflow step list only comes with the Workflows toolset.
    assert "error" in mcp(org_a, key, "resources/read", {"uri": "aidv://workflow-node-types"}).json()
    _, builder = make_key(org_a, access=("read",), toolsets=("core", "workflows"))
    uris = [r["uri"] for r in result(mcp(org_a, builder, "resources/list"))["resources"]]
    assert uris == ["aidv://workflow-node-types"]
    found = result(mcp(org_a, builder, "resources/read", {"uri": "aidv://workflow-node-types"}))
    steps = json.loads(found["contents"][0]["text"])["node_types"]
    assert len(steps) == 17 and steps[0]["type"] == "api"


# --- Signed-in apps ----------------------------------------------------------------------------------------------


def test_an_oauth_access_token_works_until_the_app_is_disconnected(org_a: Org) -> None:
    from tests.test_mcp_oauth import ai_client, connect, registered

    enable_connectors(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    signed = connect(org_a, ai, api, registered(ai, "Claude"), access=("read",), toolsets=("core",))
    found = call(org_a, signed.access, "whoami")
    assert found["structuredContent"]["connection"]["kind"] == "oauth"
    assert found["structuredContent"]["connection"]["client"] == "Claude"
    assert activity_rows(org_a)[-1].client_label.startswith("Claude")
    assert data(api.delete(f"/mcp/connections/{signed.connection_id}"))["message"] == (
        "Disconnected Claude. It's signed out now."
    )
    assert mcp(org_a, signed.access, "tools/list").status_code == 401


def test_a_client_on_the_newest_protocol_version_is_served(org_a: Org) -> None:
    enable_connectors(org_a)
    _, key = make_key(org_a)
    envelope = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    response = mcp(
        org_a, key, "tools/list", {"_meta": envelope}, version="2026-07-28", extra={"Mcp-Method": "tools/list"}
    )
    assert response.status_code == 200, response.text
    assert "whoami" in [t["name"] for t in result(response)["tools"]]
