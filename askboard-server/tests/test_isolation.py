"""Workspace isolation (plan 7.3 item 12): nothing of one workspace is reachable from another.

The route walker fails when a new route is added without being listed here, so every route is either
public on purpose or checked for "no session = 401" and "another workspace's session = 401".
"""

from __future__ import annotations

from typing import Any

from app.main import app
from tests.conftest import Api, Org, browser, data, signed_in

PREFIX = "/api/v2"

# Routes anyone may call (sign-in pages, public status, docs).
PUBLIC = {
    ("GET", "/public/status"),
    ("GET", "/auth/signup/status"),
    ("GET", "/workspaces/address"),
    ("GET", "/auth/workspace"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/signup"),
    ("POST", "/auth/signup/verify"),
    ("POST", "/auth/signup/resend"),
    ("POST", "/auth/login"),
    ("POST", "/auth/handoff/redeem"),
    ("POST", "/auth/logout"),
    ("POST", "/auth/password/forgot"),
    ("POST", "/auth/password/reset"),
    ("POST", "/auth/magic-link"),
    ("POST", "/auth/magic-link/redeem"),
    ("POST", "/auth/find-workspaces"),
    # Two-step sign-in (phase 07, 6.10): before the session exists; the challenge token is the credential.
    ("POST", "/auth/two-step/verify"),
    ("POST", "/auth/two-step/setup"),
    ("POST", "/auth/two-step/enable"),
    # Invitations (phase 07, 6.4): before the session exists; the invite token is the credential.
    ("POST", "/auth/invitations/inspect"),
    ("POST", "/auth/invitations/accept"),
    # The view-only page of public links and the example dashboards (phase 05, 3.36).
    ("GET", "/public/dashboards/{token}"),
    ("POST", "/public/dashboards/{token}/data"),
    ("POST", "/public/dashboards/{token}/filters/{key}/options"),
    # Public links and embeds (phase 06, 3.10 and 3.11): the password, open counts, and the embed page's
    # frame-ancestors policy, which the page server asks for before it sends the page.
    ("POST", "/public/dashboards/{token}/unlock"),
    ("POST", "/public/dashboards/{token}/opens"),
    ("GET", "/public/embeds/{token}/frame-policy"),
    # PDFs from a public page (phase 06, 6.5): the link must allow downloads; jobs are bound to the link.
    ("POST", "/public/dashboards/{token}/exports/pdf"),
    ("GET", "/public/dashboards/{token}/exports/{job_id}"),
    ("GET", "/public/dashboards/{token}/exports/{job_id}/file"),
    # The PDF print page (phase 06, 4.7): no session; the job's one-time render token is checked instead.
    ("GET", "/print/dashboards/{dashboard_id}"),
    ("POST", "/print/dashboards/{dashboard_id}/data"),
    # TV screens (phase 06, 6.6): the /tv page's code and claim, then the TV's calls with its device token.
    ("POST", "/public/tv/code"),
    ("POST", "/public/tv/claim"),
    ("GET", "/public/tv/playlist"),
    ("POST", "/public/tv/dashboards/{dashboard_id}/data"),
    # The public website (phase 12, 6.5 and 6.6): the plans for the pricing page and the product-updates list.
    ("GET", "/public/plans"),
    ("POST", "/public/newsletter"),
    ("POST", "/public/newsletter/confirm"),
    ("POST", "/public/newsletter/unsubscribe"),
    # The Tally program's upload (phase 13, 6.12): no session; its connection key (Bearer) is the credential.
    ("POST", "/connectors/tally/ingest"),
}
# Staff-only routes (phase 12, 6.7): everyone but platform staff on the root app host gets 404, not 401, so they
# can't be found. `test_staff_routes_are_hidden` checks them instead of the 401 tests.
STAFF_PREFIX = "/platform/"

# Bodies for routes that need a session; path parameters get an id from the other workspace.
BODIES: dict[tuple[str, str], Any] = {
    ("PATCH", "/me"): {"first_name": "Mallory"},
    ("POST", "/me/password"): {"current_password": "x", "new_password": "Mallory-Pass-99"},
    ("POST", "/auth/handoff"): {"next": "/app"},
    ("PUT", "/workspace/preferences"): {"currency": "INR"},
    ("PUT", "/workspace/settings"): [{"key": "chat_setup_done", "value": "true"}],
}
# Path parameters get an id that is not in the caller's workspace.
PATH_PARAMS: dict[str, str] = {
    "{connection_id}": "connection",
    "{job_id}": "query job",
    "{key}": "share link",
    "{saved_query_id}": "saved query",
    "{history_id}": "run history row",
    "{dataset_id}": "dataset",
    "{column_id}": "dataset column",
    "{metric_id}": "dataset metric",
    "{chart_id}": "chart",
    "{dashboard_id}": "dashboard",
    "{slug}": "dashboard address",
    "{version}": "dashboard version",
    "{view_id}": "saved view",
    "{token}": "public link",
    "{user_id}": "workspace member",
    "{link_id}": "public link or embed",
    "{screen_id}": "TV screen",
    "{session_id}": "signed-in device",
    "{policy_id}": "security policy",
    "{invitation_id}": "invitation",
    "{role_id}": "role",
    # Phase 08 (Insight AI). "{token}" above also covers an AI approval request's token.
    "{conversation_id}": "AI conversation",
    "{message_id}": "AI message",
    "{attachment_id}": "AI attachment",
    "{proposal_id}": "AI proposal",
    "{change_id}": "AI change",
    "{answer_id}": "verified answer",
    "{table}": "Data glossary table",
    # Phase 09 (AI connectors). "{connection_id}" above is a database connection; AI connections are these.
    "{mcp_connection_id}": "AI connection (key or signed-in app)",
    "{oauth_client_id}": "OAuth client",
    "{request_id}": "AI sign-in request",
    # Phase 10 (alerts, reports and workflows).
    "{alert_id}": "alert or report",
    "{workflow_id}": "workflow",
    "{run_id}": "workflow run",
    # Phase 11 (Python Lab). "{job_id}" above also covers a Python Lab job.
    "{environment_id}": "Python editor runtime environment",
    "{script_id}": "saved Python script",
    "{artifact_id}": "Python editor output",
    # Currencies and exchange rates.
    "{rate_id}": "exchange rate",
    # Phase 12 (staff endpoints). "{key}" above also covers a plan limit or feature key.
    "{organization_id}": "workspace",
    # Phase 13 (Documents for Insight AI and app connectors).
    "{collection_id}": "document collection",
    "{file_id}": "document file",
    "{grant_id}": "app connector sign-in",
}

STREAMING = {("GET", "/chat/stream")}


def _routes() -> list[tuple[str, str]]:
    """Every published route, read from the OpenAPI document (included routers are nested in app.routes)."""
    found = []
    for path, operations in app.openapi()["paths"].items():
        if path.startswith(PREFIX):
            found.extend((method.upper(), path.removeprefix(PREFIX)) for method in operations)
    return sorted(found)


def _protected() -> list[tuple[str, str]]:
    return [r for r in _routes() if r not in PUBLIC and not r[1].startswith(STAFF_PREFIX)]


def _staff_only() -> list[tuple[str, str]]:
    return [r for r in _routes() if r[1].startswith(STAFF_PREFIX)]


def _call(api: Api, method: str, path: str) -> Any:
    for name in PATH_PARAMS:
        path = path.replace(name, "999999")
    body = BODIES.get((method, path))
    return api.request(method, path, json=body) if body is not None else api.request(method, path)


def test_every_route_is_classified() -> None:
    for method, path in _routes():
        for part in path.split("/"):
            if part.startswith("{"):
                assert part in PATH_PARAMS, f"{method} {path}: add {part} to PATH_PARAMS"
    assert set(_routes()) >= PUBLIC, PUBLIC - set(_routes())
    assert len(_protected()) >= 15


def test_no_session_means_401_everywhere(org_a: Org) -> None:
    api = browser(org_a)
    for method, path in _protected():
        response = _call(api, method, path)
        assert response.status_code == 401, f"{method} {path} -> {response.status_code}"
        assert response.json()["error"]["code"] == "not_authenticated"


def test_another_workspaces_cookie_is_401_everywhere(org_a: Org, org_b: Org) -> None:
    a = signed_in(org_a)
    access = a.cookie("dv_access")
    refresh = a.cookie("dv_refresh")
    assert access and refresh
    intruder = browser(org_b)
    intruder.client.cookies.set("dv_access", access, domain=org_b.host, path="/")
    intruder.client.cookies.set("dv_refresh", refresh, domain=org_b.host, path="/api/v2/auth")
    intruder.csrf = a.csrf
    for method, path in _protected():
        if (method, path) == ("POST", "/auth/handoff"):
            continue  # the root-to-workspace step; covered below
        response = _call(intruder, method, path)
        assert response.status_code == 401, f"{method} {path} -> {response.status_code}"
    assert intruder.post("/auth/refresh").status_code == 401
    # A's own session is untouched by the attempt.
    assert a.get("/me").status_code == 200


def test_staff_routes_are_hidden(org_a: Org) -> None:
    """No session, or a workspace admin's session on the root host or the workspace host: 404 every time."""
    assert len(_staff_only()) >= 10

    def hidden(api: Api) -> None:
        for method, path in _staff_only():
            response = _call(api, method, path)
            assert response.status_code == 404, f"{method} {path} -> {response.status_code}"
            assert response.json()["error"]["code"] == "not_found"

    hidden(browser(org_a))
    on_root = Api("app.localhost")
    data(on_root.login(org_a.admin.email))
    hidden(on_root)
    assert on_root.get("/me").status_code == 200  # the session was good; the routes are just not for it
    hidden(signed_in(org_a))


def test_streaming_route_also_refuses_strangers(org_a: Org) -> None:
    for method, path in STREAMING:
        assert _call(browser(org_a), method, path).status_code == 401


def test_lists_show_only_this_workspace(org_a: Org, org_b: Org) -> None:
    a = signed_in(org_a)
    b = signed_in(org_b)
    data(a.put("/workspace/preferences", json={"currency": "INR"}))
    data(a.put("/workspace/settings", json=[{"key": "chat_setup_done", "value": "true"}]))

    b_members = b.get("/members").text
    assert org_a.admin.email not in b_members and org_a.member.email not in b_members
    assert data(b.get("/workspace/preferences"))["currency"] == "USD"
    # Phase 07 lists every setting with its default; A's value must not show up as set in B.
    b_settings = {s["key"]: s for s in data(b.get("/workspace/settings"))}
    assert not b_settings.get("chat_setup_done", {}).get("is_set")
    assert data(b.get("/workspace/stats"))["stats"]["members"] == 2
    assert data(b.get("/me"))["organization"]["slug"] == org_b.slug


def test_a_session_from_the_root_address_does_not_work_on_a_workspace_address(org_a: Org) -> None:
    root = Api("app.localhost")
    data(root.login(org_a.admin.email))
    workspace = browser(org_a)
    workspace.client.cookies.set("dv_access", root.cookie("dv_access") or "", domain=org_a.host, path="/")
    workspace.csrf = root.csrf
    assert workspace.get("/me").status_code == 401


def test_handoff_to_a_workspace_you_are_not_in_is_refused(org_a: Org, org_b: Org) -> None:
    root = Api("app.localhost")
    data(root.login(org_a.admin.email))
    response = root.post("/auth/handoff", json={"next": "/app", "organization_id": org_b.id})
    assert response.status_code == 403
