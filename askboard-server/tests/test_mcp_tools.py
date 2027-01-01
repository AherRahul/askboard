"""The MCP-only tools (plan 09 sections 4.4.2, 4.12 and 3.19; tasks 10 to 15): views and tile data, sharing, dataset
refresh, Delete & restore, and Workspace admin, each called the way an AI client calls it (the phase 08 runner with
an MCP caller). Covers each tool's happy path and main refusals, the approval round trip (the `apr_` code, the
connection label on the approval page, approve runs and reject doesn't), what a read-only connection and the admin
tool switches keep out, codes from another workspace, and undo of deletes, restores and admin changes.

The Insight AI model stays the fake one: nothing here calls a paid API.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select, update

from app.ai.codes import CodeSigner
from app.ai.tools.runner import ToolOutcome
from app.config import get_settings
from app.core.mail import MemoryMailer
from app.datasets import imports
from app.db import platform_session
from app.governance import catalogue
from app.models import (
    Chart,
    Dashboard,
    Dataset,
    DatasetImport,
    Invitation,
    Membership,
    MembershipRole,
    Role,
    RolePermission,
    RoleScope,
    SecurityPolicy,
    Share,
)
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.mcp_support import call_as_client, enable_connectors, make_key
from tests.test_charts import new_chart, rows_dataset
from tests.test_dashboards import two_chart_board

NOT_OFFERED = "This tool isn't available to this connection."
FULL_TOOLSETS = ("core", "charts", "dashboards", "schedules", "semantic", "manage", "admin")
FULL_ACCESS = ("read", "write", "admin")
LABEL = "Test client · Test key"
AI_ADMIN = ("mcp.execute", "mcp.toolsets.use_admin", "mcp.toolsets.use_manage", "mcp.toolsets.use_dashboards",
            "mcp.scopes.allow_write", "mcp.scopes.allow_admin")  # fmt: skip


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


# --- Helpers -------------------------------------------------------------------------------------------------------


def connect(
    org: Org,
    who: str = "admin",
    *,
    access: tuple[str, ...] = FULL_ACCESS,
    toolsets: tuple[str, ...] = FULL_TOOLSETS,
    admin_tools: bool = True,
) -> int:
    """Connectors on (admin tools too, unless told otherwise) and a personal key for `who`."""
    enable_connectors(org, admin_tools_enabled=admin_tools)
    connection_id, _ = make_key(org, who, access=access, toolsets=toolsets)
    return connection_id


def ai_member(org: Org, *codes: str) -> int:
    """The member with AI admin access and these rights (no admin role): a connection of theirs."""
    grant(org, org.member.id, *AI_ADMIN, *codes, role_name="AI helper")
    return connect(org, "member")


class Client:
    """One AI client of one member."""

    def __init__(self, org: Org, connection_id: int, who: str = "admin") -> None:
        self.org, self.connection_id, self.who = org, connection_id, who

    def call(self, tool: str, args: dict[str, Any]) -> ToolOutcome:
        return call_as_client(self.org, self.connection_id, tool, args, who=self.who)

    def ok(self, tool: str, args: dict[str, Any]) -> Any:
        done = self.call(tool, args)
        assert done.outcome == "ok", done.content
        return json.loads(done.content)

    def refused(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        done = self.call(tool, args)
        assert done.outcome in ("refused", "error"), done.content
        return dict(json.loads(done.content))

    def asks(self, tool: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """The approval token and the reply the client got."""
        done = self.call(tool, args)
        assert done.outcome == "needs_approval", done.content
        [block] = [b for b in done.blocks if b["type"] == "approval"]
        return str(block["token"]), dict(json.loads(done.content))


def code(org: Org, kind: str, item_id: int) -> str:
    return CodeSigner(org.id).encode(kind, item_id)


def approved_change(api: Api, token: str) -> dict[str, Any]:
    """Approve on the web page; the one change it made."""
    done = data(api.post(f"/ai/approvals/{token}/approve"))
    assert done["status"] == "approved", done
    [change] = done["result"]["changes"]
    return dict(change)


def undo(api: Api, change: dict[str, Any]) -> dict[str, Any]:
    return dict(data(api.post(f"/ai/changes/{change['change_id']}/undo")))


def chart_id(org: Org, name: str) -> int:
    with platform_session() as db:
        found = db.scalar(select(Chart.id).where(Chart.organization_id == org.id, Chart.name == name))
        assert found is not None
        return int(found)


def role_id(org: Org, name: str) -> int:
    with platform_session() as db:
        found = db.scalar(select(Role.id).where(Role.organization_id == org.id, Role.name == name))
        assert found is not None
        return int(found)


def role_names_of(org: Org, user_id: int) -> list[str]:
    with platform_session() as db:
        return sorted(
            db.scalars(
                select(Role.name)
                .join(MembershipRole, MembershipRole.role_id == Role.id)
                .join(Membership, Membership.id == MembershipRole.membership_id)
                .where(Membership.organization_id == org.id, Membership.user_id == user_id)
            )
        )


def rights_of(org: Org, name: str) -> set[str]:
    """A role's rights as catalogue keys."""
    with platform_session() as db:
        ids = db.scalars(select(RolePermission.permission_id).where(RolePermission.role_id == role_id(org, name)))
        return {p.key for i in ids if (p := catalogue.by_id(i)) is not None}


# --- Views and tile data (Charts, Dashboards) ----------------------------------------------------------------------


def test_show_chart_show_dashboard_and_tile_data(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    client = Client(org_a, connect(org_a))
    bar = code(org_a, "chart", chart_id(org_a, "Revenue by region"))
    dash = code(org_a, "dashboard", board_id)

    shown = client.ok("show_chart", {"chart": bar, "filters": [{"column": "REGION", "value": "North"}]})
    assert (shown["chart"], shown["title"]) == (bar, "Revenue by region")
    assert shown["url"].endswith(f"/app/charts/{chart_id(org_a, 'Revenue by region')}/edit")
    assert "region" in shown["summary"] and shown["summary"].endswith("Filtered by region.")
    assert client.refused("show_chart", {"chart": bar, "filters": [{"column": "colour", "value": "x"}]})

    board = client.ok("show_dashboard", {"dashboard": dash})
    assert (board["dashboard"], board["title"], board["status"]) == (dash, "Sales overview", "draft")
    assert [t["id"] for t in board["tiles"]] == ["a", "b"] and board["summary"].startswith("2 tiles (2 with data)")

    tiles = client.ok("get_dashboard_data", {"dashboard": dash})["tiles"]
    assert [t["id"] for t in tiles] == ["a", "b"]
    assert all(t["row_count"] > 0 and t["rows"] and t["columns"] and t["chart"].startswith("ch_") for t in tiles)
    assert tiles[0]["title"] == "Revenue by region"

    # A client filter applies to every tile whose dataset has the column; others are reported back.
    only_a = client.ok("get_dashboard_data", {"dashboard": dash, "tiles": ["a"],
                                               "filters": [{"column": "region", "operator": "in", "value": ["Nowhere"]},
                                                           {"column": "colour", "value": "red"}]})  # fmt: skip
    assert [t["id"] for t in only_a["tiles"]] == ["a"] and only_a["tiles"][0]["row_count"] == 0
    assert only_a["ignored_filters"] == ["colour"]
    assert client.refused("get_dashboard_data", {"dashboard": dash, "tiles": ["zz"]})["error"] == "not_found"
    no_value = client.refused("get_dashboard_data", {"dashboard": dash, "filters": [{"column": "region"}]})
    assert no_value["error"] == "invalid_input"


# --- share_dashboard: the approval round trip ----------------------------------------------------------------------


def test_share_dashboard_asks_first_and_runs_only_when_approved(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    dash = code(org_a, "dashboard", board_id)
    grant(org_a, org_a.member.id, "dashboards.read", role_name="Viewer")
    client = Client(org_a, connect(org_a))
    person = {"email": org_a.member.email, "access": "view"}

    draft = client.refused("share_dashboard", {"dashboard": dash, "people": [person]})
    assert draft == {"error": "not_published", "message": "Publish the board before sharing it."}
    data(admin.patch(f"/dashboards/{board_id}", json={"version": 2, "publish": True}))
    stranger = client.refused("share_dashboard", {"dashboard": dash, "people": [{"email": "nobody@else.example"}]})
    assert stranger["message"] == "nobody@else.example isn't a member of this workspace."
    owner = client.refused("share_dashboard", {"dashboard": dash, "people": [{"email": org_a.admin.email}]})
    assert owner["error"] == "is_owner"

    token, reply = client.asks("share_dashboard", {"dashboard": dash, "people": [person]})
    assert reply["status"] == "needs_approval" and reply["approval"].startswith("apr_")
    assert reply["approval_url"].endswith(token) and "nothing has happened yet" in reply["message"]
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == ('Share "Sales overview"', ["Gives other people access to it."])
    assert page["summary"] == "Each person sees only the data their own rights allow."
    assert page["requested_by"]["through"] == "mcp" and page["requested_by"]["connection_label"] == LABEL
    with platform_session() as db:
        assert db.scalar(select(Share).where(Share.object_id == board_id)) is None  # nothing yet

    change = approved_change(admin, token)
    assert (change["action"], change["undo_label"]) == ("share", None)  # not undoable
    with platform_session() as db:
        share = db.scalar(select(Share).where(Share.object_id == board_id))
        assert share is not None and (share.user_id, share.level) == (org_a.member.id, "view")

    # Phase 06's rule: edit access needs a role that edits dashboards. And a rejected request changes nothing.
    editor = {**person, "access": "edit"}
    assert client.refused("share_dashboard", {"dashboard": dash, "people": [editor]})["error"] == "role_cannot_edit"
    grant(org_a, org_a.member.id, "dashboards.read", "dashboards.manage", role_name="Editor")
    token, _ = client.asks("share_dashboard", {"dashboard": dash, "people": [editor]})
    assert data(admin.post(f"/ai/approvals/{token}/reject"))["status"] == "rejected"
    with platform_session() as db:
        share = db.scalar(select(Share).where(Share.object_id == board_id))
        assert share is not None and share.level == "view"


# --- refresh_dataset ------------------------------------------------------------------------------------------------


def test_refresh_dataset_queues_an_import_of_imported_datasets_only(org_a: Org, monkeypatch: Any) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    client = Client(org_a, connect(org_a))
    refused = client.refused("refresh_dataset", {"dataset": ds})
    assert refused == {"error": "not_imported", "message": "Only imported datasets can be refreshed."}

    monkeypatch.setattr(imports, "_dispatch", lambda db, row: None)  # no import actually runs
    with platform_session() as db:
        db.execute(update(Dataset).where(Dataset.id == dataset_id).values(query_mode="import"))
        db.commit()
    done = client.call("refresh_dataset", {"dataset": ds})
    assert done.outcome == "ok", done.content
    assert json.loads(done.content)["refresh"] == "queued"
    [change] = [b for b in done.blocks if b["type"] == "change"]
    assert (change["action"], change["undoable"]) == ("refresh", False)
    with platform_session() as db:
        queued = db.scalar(select(DatasetImport).where(DatasetImport.dataset_id == dataset_id))
        assert queued is not None and (queued.status, queued.trigger) == ("queued", "manual")


# --- What a connection may call --------------------------------------------------------------------------------------


def test_a_read_only_connection_gets_read_tools_only(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    dash = code(org_a, "dashboard", board_id)
    client = Client(org_a, connect(org_a, access=("read",)))
    assert client.ok("show_dashboard", {"dashboard": dash})["dashboard"] == dash
    assert client.ok("list_dashboard_versions", {"dashboard": dash})["total"] == 2
    for tool, args in (
        ("share_dashboard", {"dashboard": dash, "people": [{"email": org_a.member.email}]}),
        ("refresh_dataset", {"dataset": code(org_a, "dataset", 1)}),
        ("delete_dashboard", {"dashboard": dash}),
        ("restore_dashboard_version", {"dashboard": dash, "version": 1}),
        ("list_members", {}),
    ):
        assert client.refused(tool, args) == {"error": "forbidden", "message": NOT_OFFERED}, tool


def test_admin_tools_need_the_switch_the_level_the_toolset_and_the_right(org_a: Org) -> None:
    off = Client(org_a, connect(org_a, admin_tools=False))
    assert off.refused("list_members", {})["message"] == NOT_OFFERED
    enable_connectors(org_a, admin_tools_enabled=True)
    assert Client(org_a, off.connection_id).ok("list_members", {})["total"] == 2  # the switch is read per call

    no_level = Client(org_a, make_key(org_a, access=("read", "write"), toolsets=FULL_TOOLSETS)[0])
    assert no_level.refused("list_roles", {})["message"] == NOT_OFFERED
    no_toolset = Client(org_a, make_key(org_a, access=FULL_ACCESS, toolsets=("core", "dashboards"))[0])
    assert no_toolset.refused("query_audit_log", {})["message"] == NOT_OFFERED

    # The member's AI access lets the tool through; their role still lacks Read Members.
    member = Client(org_a, ai_member(org_a), "member")
    lacking = member.refused("list_members", {})
    assert lacking["error"] == "forbidden" and lacking["message"].startswith("You need the right")


def test_codes_from_another_workspace_are_not_found(org_a: Org, org_b: Org) -> None:
    theirs = signed_in(org_b)
    board_id, _, _, rows = two_chart_board(theirs)
    their_chart = chart_id(org_b, "Revenue by region")
    client = Client(org_a, connect(org_a))
    for kind, item_id, tool, field in (
        ("dashboard", board_id, "show_dashboard", "dashboard"),
        ("dashboard", board_id, "get_dashboard_data", "dashboard"),
        ("dashboard", board_id, "list_dashboard_versions", "dashboard"),
        ("dashboard", board_id, "delete_dashboard", "dashboard"),
        ("chart", their_chart, "show_chart", "chart"),
        ("chart", their_chart, "delete_chart", "chart"),
        ("dataset", rows, "refresh_dataset", "dataset"),
        ("dataset", rows, "list_security_policies", "dataset"),
        ("member", org_b.admin.id, "remove_member", "member"),
    ):
        for signer in (org_b, org_a):  # their own code, and our code with their id
            refused = client.refused(tool, {field: code(signer, kind, item_id)})
            assert refused["error"] == "not_found", (tool, signer.name, refused)


# --- Delete & restore ----------------------------------------------------------------------------------------------


def test_versions_restore_and_undo_puts_the_previous_version_back(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    dash = code(org_a, "dashboard", board_id)
    client = Client(org_a, connect(org_a))

    listed = client.ok("list_dashboard_versions", {"dashboard": dash})
    assert [(v["version"], v["current"]) for v in listed["versions"]] == [(2, True), (1, False)]
    assert listed["versions"][0]["saved_by"].startswith("Admin")
    assert client.ok("list_dashboard_versions", {"dashboard": dash, "limit": 1})["versions"][0]["version"] == 2
    assert client.refused("restore_dashboard_version", {"dashboard": dash, "version": 2})["error"] == "already_current"
    assert client.refused("restore_dashboard_version", {"dashboard": dash, "version": 9})["error"] == "not_found"

    token, _ = client.asks("restore_dashboard_version", {"dashboard": dash, "version": 1})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Restore "Sales overview" to version 1'
    assert page["reasons"] == ["Replaces what everyone sees on this board."]
    change = approved_change(admin, token)
    assert (change["action"], change["undo_label"]) == ("restore", "Put it back")
    restored = client.ok("get_dashboard", {"dashboard": dash})
    assert (restored["version"], restored["tiles"]) == (3, [])

    undo(admin, change)
    back = client.ok("get_dashboard", {"dashboard": dash})
    assert back["version"] == 4 and [t["id"] for t in back["tiles"]] == ["a", "b"]


def test_delete_dashboard_asks_and_undo_restores_it(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    dash = code(org_a, "dashboard", board_id)
    client = Client(org_a, connect(org_a))

    token, _ = client.asks("delete_dashboard", {"dashboard": dash})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Delete the board "Sales overview"'
    assert page["reasons"] == ["Deletes it for everyone. You can restore it from AI changes."]
    change = approved_change(admin, token)
    assert (change["action"], change["undo_label"]) == ("delete", "Restore it")
    assert client.refused("show_dashboard", {"dashboard": dash})["error"] == "not_found"

    assert undo(admin, change)["message"] == 'Restored the board "Sales overview".'
    with platform_session() as db:
        board = db.get(Dashboard, board_id)
        assert board is not None and board.deleted_at is None
    again = admin.post(f"/ai/changes/{change['change_id']}/undo")
    assert again.status_code == 409 and error(again)["code"] == "already_undone"


def test_delete_chart_refuses_charts_in_use_and_undo_makes_it_again(org_a: Org) -> None:
    admin = signed_in(org_a)
    _, _, _, rows = two_chart_board(admin)
    client = Client(org_a, connect(org_a))
    used = client.refused("delete_chart", {"chart": code(org_a, "chart", chart_id(org_a, "Daily revenue"))})
    assert used["error"] == "chart_in_use" and "1 board" in used["message"]

    spare = new_chart(admin, rows, name="Spare")["id"]
    token, _ = client.asks("delete_chart", {"chart": code(org_a, "chart", spare)})
    assert data(admin.get(f"/ai/approvals/{token}"))["title"] == 'Delete the chart "Spare"'
    change = approved_change(admin, token)
    with platform_session() as db:
        assert db.get(Chart, spare) is None
    undo(admin, change)
    with platform_session() as db:
        remade = db.scalar(select(Chart).where(Chart.organization_id == org_a.id, Chart.name == "Spare"))
        assert remade is not None and remade.id != spare and remade.dataset_id == rows
        assert remade.created_by == org_a.admin.id


# --- Workspace admin: reading --------------------------------------------------------------------------------------


def test_list_members_roles_policies_and_the_audit_log(org_a: Org) -> None:
    grant(org_a, org_a.member.id, "dashboards.read", role_name="Analyst")
    client = Client(org_a, connect(org_a))
    members = client.ok("list_members", {})
    assert members["total"] == 2 and all(m["member"].startswith("mem_") for m in members["members"])
    me = next(m for m in members["members"] if m["email"] == org_a.admin.email)
    assert me["is_owner"] and [r["name"] for r in me["roles"]] == ["admin"]
    analysts = client.ok("list_members", {"role": "analyst"})["members"]
    assert [m["email"] for m in analysts] == [org_a.member.email]
    assert client.ok("list_members", {"q": "vikram"})["total"] == 1
    assert client.refused("list_members", {"role": "Nobody"})["error"] == "not_found"

    roles = client.ok("list_roles", {"rights": True})["roles"]
    by_name = {r["name"]: r for r in roles}
    assert by_name["admin"]["rights"] == "everything" and by_name["admin"]["is_system"]
    assert by_name["Analyst"]["rights"] == ["dashboards.dashboards.read"] and by_name["Analyst"]["members"] == 1
    assert "rights" not in client.ok("list_roles", {})["roles"][0]

    assert client.ok("list_security_policies", {})["policies"] == []

    events = client.ok("query_audit_log", {"limit": 5})
    assert 1 <= len(events["events"]) <= 5 and events["total"] >= len(events["events"])
    first = events["events"][0]
    assert {"at", "actor", "action", "entity", "summary"} <= set(first)
    mine = client.ok("query_audit_log", {"actor": code(org_a, "member", org_a.admin.id), "from": "2000-01-01"})
    assert all(e["actor"]["member"] == code(org_a, "member", org_a.admin.id) for e in mine["events"])
    assert client.ok("query_audit_log", {"from": "2999-01-01"})["events"] == []


# --- Workspace admin: members ----------------------------------------------------------------------------------------


def test_invite_member_asks_then_invites_and_undo_cancels(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    client = Client(org_a, connect(org_a))
    two = client.refused("invite_member", {"email": "new@bluebird.example", "roles": ["member", "admin"]})
    assert two["error"] == "one_role"
    member = client.refused("invite_member", {"email": org_a.member.email, "roles": ["member"]})
    assert member["error"] == "already_member"
    bad = client.refused("invite_member", {"email": "not-an-email", "roles": ["member"]})
    assert bad == {"error": "invalid_input", "message": "email: Enter a valid email address."}

    token, _ = client.asks("invite_member", {"email": "New@Bluebird.example", "roles": ["member"]})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == ("Invite new@bluebird.example", ["Changes who can use this workspace."])
    sent_before = len(mailer.outbox)
    change = approved_change(admin, token)
    assert change["action"] == "create" and change["undo_label"] == "Delete it"
    assert len(mailer.outbox) == sent_before + 1
    with platform_session() as db:
        invitation = db.scalar(select(Invitation).where(Invitation.organization_id == org_a.id))
        assert invitation is not None and (invitation.email, invitation.status) == ("new@bluebird.example", "pending")
    again = client.refused("invite_member", {"email": "new@bluebird.example", "roles": ["member"]})
    assert again["error"] == "invite_exists"

    assert undo(admin, change)["message"] == "Cancelled the invitation to new@bluebird.example."
    with platform_session() as db:
        assert db.scalar(select(Invitation.status).where(Invitation.organization_id == org_a.id)) == "cancelled"


def test_remove_member_rules_and_undo_brings_them_back(org_a: Org) -> None:
    admin = signed_in(org_a)
    grant(org_a, org_a.member.id, "dashboards.read", role_name="Analyst")
    client = Client(org_a, connect(org_a))
    me = code(org_a, "member", org_a.admin.id)
    assert client.refused("remove_member", {"member": me})["error"] == "cannot_remove_self"
    helper = Client(org_a, ai_member(org_a, "members.manage"), "member")
    assert helper.refused("remove_member", {"member": me})["error"] == "cannot_remove_owner"

    them = code(org_a, "member", org_a.member.id)
    token, _ = client.asks("remove_member", {"member": them})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == "Remove Member Bluebird from the workspace"
    change = approved_change(admin, token)
    assert (change["action"], change["undo_label"]) == ("delete", "Restore it")
    with platform_session() as db:
        membership = db.scalar(
            select(Membership).where(Membership.organization_id == org_a.id, Membership.user_id == org_a.member.id)
        )
        assert membership is not None and membership.removed_at is not None
    assert client.refused("remove_member", {"member": them})["error"] == "not_found"

    assert undo(admin, change)["message"] == "Brought Member Bluebird back to the workspace."
    assert role_names_of(org_a, org_a.member.id) == ["AI helper", "Analyst", "member"]


def test_set_member_role_follows_the_granting_rule_and_undo_puts_roles_back(org_a: Org) -> None:
    admin = signed_in(org_a)
    grant(org_a, org_a.member.id, "dashboards.read", role_name="Analyst")
    client = Client(org_a, connect(org_a))
    them = code(org_a, "member", org_a.member.id)
    me = code(org_a, "member", org_a.admin.id)
    assert client.refused("set_member_role", {"member": me, "roles": ["member"]})["error"] == "cannot_change_owner"
    same = client.refused("set_member_role", {"member": them, "roles": ["member", "Analyst"]})
    assert same["error"] == "no_change"

    token, _ = client.asks("set_member_role", {"member": them, "roles": ["member"]})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == (
        "Change Member Bluebird's roles",
        ["Changes what people can do in this workspace."],
    )
    change = approved_change(admin, token)
    assert role_names_of(org_a, org_a.member.id) == ["member"]
    undo(admin, change)
    assert role_names_of(org_a, org_a.member.id) == ["Analyst", "member"]

    # Nobody gives a role with rights they don't hold.
    helper = Client(org_a, ai_member(org_a, "members.manage"), "member")
    refused = helper.refused("set_member_role", {"member": them, "roles": ["member", "admin"]})
    assert refused["error"] == "cannot_grant"


# --- Workspace admin: roles ------------------------------------------------------------------------------------------


def test_upsert_role_creates_and_changes_with_undo(org_a: Org) -> None:
    admin = signed_in(org_a)
    client = Client(org_a, connect(org_a))
    rights = ["dashboards.dashboards.read", "charts.read"]
    assert client.refused("upsert_role", {"name": "x", "rights": rights})["error"] == "invalid_input"
    assert client.refused("upsert_role", {"name": "Admin", "rights": rights})["error"] == "role_name_taken"
    assert client.refused("upsert_role", {"name": "Analyst", "rights": ["flying"]})["error"] == "unknown_right"
    assert (
        client.refused("upsert_role", {"role": "member", "name": "Members", "rights": []})["error"] == "role_is_system"
    )

    token, _ = client.asks("upsert_role", {"name": "Analyst", "description": "Reads things", "rights": rights})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Create the role "Analyst"' and page["details"][-1]["label"] == "Rights"
    created = approved_change(admin, token)
    assert rights_of(org_a, "Analyst") == {"dashboards.dashboards.read", "charts.charts.read"}

    role = code(org_a, "role", role_id(org_a, "Analyst"))
    token, _ = client.asks("upsert_role", {"role": role, "name": "Analysts", "rights": ["dashboards.dashboards.read"]})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Change the role "Analyst"'
    assert {d["label"] for d in page["details"]} == {"Name", "Rights taken away"}
    changed = approved_change(admin, token)
    assert rights_of(org_a, "Analysts") == {"dashboards.dashboards.read"}

    undo(admin, changed)
    assert rights_of(org_a, "Analyst") == {"dashboards.dashboards.read", "charts.charts.read"}
    undo(admin, created)
    with platform_session() as db:
        assert db.scalar(select(Role).where(Role.organization_id == org_a.id, Role.name == "Analyst")) is None

    # The granting rule: a helper without Read Charts can't put it in a role.
    helper = Client(org_a, ai_member(org_a, "roles.manage"), "member")
    assert helper.refused("upsert_role", {"name": "Viewers", "rights": ["charts.read"]})["error"] == "cannot_grant"


def test_set_role_scope_and_grant_ai_access_with_undo(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    analyst = grant(org_a, org_a.member.id, "dashboards.read", role_name="Analyst")
    client = Client(org_a, connect(org_a))
    role = code(org_a, "role", analyst)

    empty = client.refused("set_role_scope", {"role": role, "scope": {"dashboards": []}})
    assert empty["error"] == "invalid_input"
    assert client.refused("set_role_scope", {"role": role, "scope": "all"})["error"] == "no_change"
    token, _ = client.asks(
        "set_role_scope", {"role": role, "scope": {"dashboards": [code(org_a, "dashboard", board_id)]}}
    )
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Limit the role "Analyst"'
    assert page["details"] == [{"label": "Only these", "items": ["Board: Sales overview"]}]
    scoped = approved_change(admin, token)
    with platform_session() as db:
        found = list(
            db.execute(select(RoleScope.resource_type, RoleScope.resource_id).where(RoleScope.role_id == analyst))
        )
        assert [tuple(r) for r in found] == [("dashboard", board_id)]
    assert client.ok("list_roles", {})["roles"][-1]["scope"] == {"dashboard": 1}
    undo(admin, scoped)
    with platform_session() as db:
        assert db.scalar(select(RoleScope.role_id).where(RoleScope.role_id == analyst)) is None

    token, _ = client.asks("grant_ai_access", {"role": "Analyst", "toolsets": ["charts"], "write": True})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert page["title"] == 'Let the role "Analyst" use AI connections'
    assert page["details"] == [{"label": "Toolsets", "items": ["Core", "Charts"]},
                               {"label": "Access", "items": ["Read", "Write"]}]  # fmt: skip
    granted = approved_change(admin, token)
    assert rights_of(org_a, "Analyst") == {"dashboards.dashboards.read", "mcp.mcp.execute",
                                           "mcp.toolsets.use_charts", "mcp.scopes.allow_write"}  # fmt: skip
    undo(admin, granted)
    assert rights_of(org_a, "Analyst") == {"dashboards.dashboards.read"}


# --- Workspace admin: security policies ----------------------------------------------------------------------------


def test_security_policies_add_change_delete_and_undo(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    client = Client(org_a, connect(org_a))
    north = {"dataset": ds, "name": "Only North", "kind": "row",
             "rule": [{"column": "region", "value": "North"}, {"column": "revenue", "operator": ">", "value": 0}],
             "applies_to": {"roles": ["member"]}}  # fmt: skip

    assert client.refused("upsert_security_policy", {**north, "applies_to": None})["error"] == "invalid_input"
    unknown = client.refused("upsert_security_policy", {**north, "rule": [{"column": "colour", "value": "red"}]})
    assert unknown["error"] == "unknown_column"
    shape = client.refused("upsert_security_policy", {**north, "kind": "column"})
    assert shape["error"] == "invalid_input"

    token, _ = client.asks("upsert_security_policy", north)
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert (page["title"], page["reasons"]) == (
        'Add the access rule "Only North"',
        ["Changes which rows and columns people can see."],
    )
    assert {"label": "Rule", "value": '"region" = \'North\' AND "revenue" > 0'} in page["details"]
    assert {"label": "Applies to", "items": ["member"]} in page["details"]
    created = approved_change(admin, token)
    [listed] = client.ok("list_security_policies", {"dataset": ds})["policies"]
    assert (listed["name"], listed["kind"], listed["is_active"]) == ("Only North", "row", True)
    assert [r["name"] for r in listed["applies_to"]["roles"]] == ["member"] and not listed["applies_to"]["everyone"]
    assert client.refused("upsert_security_policy", north)["error"] == "policy_name_taken"

    policy = listed["policy"]
    token, _ = client.asks("upsert_security_policy", {"policy": policy, "name": "Only North", "kind": "column",
                                                     "rule": ["revenue"]})  # fmt: skip
    assert data(admin.get(f"/ai/approvals/{token}"))["title"] == 'Change the access rule "Only North"'
    changed = approved_change(admin, token)
    with platform_session() as db:
        row = db.scalar(select(SecurityPolicy).where(SecurityPolicy.organization_id == org_a.id))
        assert row is not None and (row.policy_type, row.hidden_columns) == ("cls", ["revenue"])
    undo(admin, changed)
    with platform_session() as db:
        row = db.scalar(select(SecurityPolicy).where(SecurityPolicy.organization_id == org_a.id))
        assert row is not None and row.policy_type == "rls" and row.condition.startswith('"region" = ')

    # Variables go in as they are, not as quoted text.
    own = [{"column": "region", "value": "${user.email}"}]
    token, _ = client.asks("upsert_security_policy", {**north, "name": "Own rows", "status": "draft", "rule": own})
    page = data(admin.get(f"/ai/approvals/{token}"))
    assert {"label": "Rule", "value": '"region" = ${user.email}'} in page["details"]

    token, _ = client.asks("delete_security_policy", {"policy": policy})
    assert data(admin.get(f"/ai/approvals/{token}"))["title"] == 'Delete the access rule "Only North"'
    deleted = approved_change(admin, token)
    assert client.ok("list_security_policies", {})["policies"] == []
    assert undo(admin, deleted)["message"] == 'Restored the access rule "Only North".'
    assert [p["name"] for p in client.ok("list_security_policies", {})["policies"]] == ["Only North"]
    # The policy came back under a new id, so undoing the first "add" finds nothing to delete.
    gone = admin.post(f"/ai/changes/{created['change_id']}/undo")
    assert gone.status_code == 409 and error(gone)["code"] == "already_gone"
