"""The permission catalogue, effective access and roles (plan 07 sections 4.1 to 4.5, 6.2 and 6.5)."""

from __future__ import annotations

from sqlalchemy import select, text

from app.db import platform_session
from app.governance import catalogue
from app.models import (
    AuditEntry,
    PermissionModule,
    PermissionRow,
    PermissionSubmodule,
    Share,
    TvScreen,
    WorkspaceFeatureSwitch,
)
from tests.conftest import Api, Org, data, error, grant, signed_in

# The role editor's counters, group by group (3.7 / acceptance checklist).
COUNTERS = [3, 5, 2, 2, 4, 18, 2, 2, 2, 5, 14, 2, 7, 1, 2]


def ids_of(*codes: str) -> list[int]:
    found = [catalogue.by_code(catalogue.code_for(c)) for c in codes]
    assert all(found), codes
    return [p.id for p in found if p is not None]


def audit_rows(org: Org, entity_type: str) -> list[AuditEntry]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(AuditEntry)
                .where(AuditEntry.organization_id == org.id, AuditEntry.entity_type == entity_type)
                .order_by(AuditEntry.id)
            )
        )


def me_codes(api: Api) -> list[str]:
    return list(data(api.get("/me"))["permissions"])


# --- The catalogue -------------------------------------------------------------------------------------------------


def test_the_seeded_catalogue_equals_the_code() -> None:
    with platform_session() as db:
        modules = {m.id: m for m in db.scalars(select(PermissionModule))}
        parts = {s.id: s for s in db.scalars(select(PermissionSubmodule))}
        rights = {p.id: p for p in db.scalars(select(PermissionRow))}
    assert (len(modules), len(parts), len(rights)) == (15, 24, 71)
    for m in catalogue.MODULES:
        row = modules[m.id]
        assert (row.key, row.name, row.icon, row.editor_title, row.place, row.essential) == (
            m.key, m.name, m.icon, m.editor_title, m.place, m.essential,
        )  # fmt: skip
    by_place = catalogue.submodules_by_place()
    for s in catalogue.SUBMODULES:
        row = parts[s.id]
        assert (modules[row.module_id].key, row.key, row.name, row.essential, row.place) == (
            s.module, s.key, s.name, s.essential, s.place,
        )  # fmt: skip
    for p in catalogue.PERMISSIONS:
        row = rights[p.id]
        part = parts[row.submodule_id]
        assert f"{modules[part.module_id].key}.{part.key}" == p.submodule
        assert (row.action, row.key, row.code, row.name, row.description) == (
            p.action, p.key, p.code, p.name, p.description,
        )  # fmt: skip
        assert by_place[p.submodule] is not None
    # Every right's two spellings map to each other.
    for p in catalogue.PERMISSIONS:
        assert catalogue.code_for(p.key) == p.code == catalogue.code_for(p.code)


def test_any_member_reads_the_catalogue_in_editor_order(org_a: Org) -> None:
    reply = data(signed_in(org_a, "member").get("/permissions"))
    modules = reply["modules"]
    assert [m["key"] for m in modules][:2] == ["dashboards", "charts"]
    assert [sum(len(s["permissions"]) for s in m["submodules"]) for m in modules] == COUNTERS
    first = modules[0]["submodules"][0]["permissions"][0]
    assert first == {
        "id": 17,
        "action": "read",
        "key": "dashboards.dashboards.read",
        "code": "dashboards.read",
        "name": "Read Boards",
        "description": "Open and view boards",
        "editor_label": "Boards (read)",
        "editor_description": "read permission for Boards",
        "workspace_off": False,
        "plan_off": False,
    }
    chat = next(m for m in modules if m["key"] == "chat")
    assert chat["editor_title"] == "Team chat"
    assert chat["submodules"][0]["permissions"][0]["editor_label"] == "Read Team chat"


# --- Effective access (4.3) ----------------------------------------------------------------------------------------


def test_effective_access_matrix(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert len(me_codes(admin)) == 71  # the owner and admins hold every right
    member = signed_in(org_a, "member")
    assert me_codes(member) == []  # members hold nothing until a role says so
    role_a = grant(org_a, org_a.member.id, "charts.read", role_name="Chart reader")
    grant(org_a, org_a.member.id, "datasets.read", "charts.read", role_name="Data reader")
    assert me_codes(member) == ["charts.read", "datasets.read"]  # two roles add up
    # A switched-off role gives nothing; its holders keep the assignment.
    data(admin.patch(f"/roles/{role_a}", json={"is_active": False}))
    assert me_codes(member) == ["charts.read", "datasets.read"]  # the other role still gives both
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="charts.charts", is_on=False))
        db.commit()
    # A switched-off part leaves everyone's set, admins included, and its API says so.
    assert "charts.read" not in me_codes(member)
    assert "charts.read" not in me_codes(admin)
    blocked = admin.get("/charts")
    assert blocked.status_code == 403 and error(blocked)["code"] == "feature_disabled"
    assert error(blocked)["message"] == "An admin has switched Charts off for this workspace."


# --- Roles: list and read ------------------------------------------------------------------------------------------


def test_the_role_list_puts_built_in_roles_first_with_counts_for_readers(org_a: Org) -> None:
    admin = signed_in(org_a)
    grant(org_a, org_a.member.id, "charts.read", role_name="Analyst")
    listed = data(admin.get("/roles"))
    assert [(r["name"], r["is_system"], r["user_count"]) for r in listed] == [
        ("admin", True, 1),
        ("member", True, 1),
        ("Analyst", False, 1),
    ]
    assert listed[2]["permission_count"] == 1 and listed[2]["warnings"] == []
    # Anyone may list roles; only readers of roles or members see the counts.
    plain = data(signed_in(org_a, "member").get("/roles"))
    assert {r["user_count"] for r in plain} == {None}
    assert signed_in(org_a, "member").get(f"/roles/{listed[0]['id']}").status_code == 403


def test_built_in_roles_store_no_rights_and_cant_change(org_a: Org) -> None:
    admin = signed_in(org_a)
    admin_role = data(admin.get("/roles"))[0]
    assert data(admin.get(f"/roles/{admin_role['id']}/permissions")) == {"permission_ids": [], "permissions": []}
    for response in (
        admin.patch(f"/roles/{admin_role['id']}", json={"name": "boss"}),
        admin.put(f"/roles/{admin_role['id']}/permissions", json={"permission_ids": [17]}),
        admin.delete(f"/roles/{admin_role['id']}"),
        admin.put(f"/roles/{admin_role['id']}/scopes", json={"mode": "all"}),
    ):
        assert response.status_code == 400
        assert error(response) == error(response) | {
            "code": "role_is_system",
            "message": "A built-in role can be given to members, not changed.",
        }


# --- Roles: writes -------------------------------------------------------------------------------------------------


def test_create_a_role_with_checks_and_one_audit_entry(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert error(admin.post("/roles", json={"name": " "}))["details"]["fields"] == {"name": "This field is required."}
    for reserved in ("Admin", "member"):
        taken = admin.post("/roles", json={"name": reserved})
        assert taken.status_code == 409 and error(taken)["code"] == "role_name_taken"
    unknown = admin.post("/roles", json={"name": "Analyst", "permission_ids": [999]})
    assert error(unknown)["details"]["fields"] == {"permission_ids": "Pick rights from the list."}

    made = admin.post(
        "/roles", json={"name": "Regional analyst", "description": "Reads sales", "permission_ids": [17, 12, 10]}
    )
    assert made.status_code == 201, made.text
    role = data(made)
    assert role["permission_ids"] == [10, 12, 17] and role["holders"] == [] and role["used_by_links"] == 0
    assert role["created_by"]["id"] == org_a.admin.id
    clash = admin.post("/roles", json={"name": "REGIONAL ANALYST"})
    assert clash.status_code == 409 and error(clash)["message"] == "A role with this name already exists."

    entries = audit_rows(org_a, "role")
    assert len(entries) == 1
    assert entries[0].action == "create" and entries[0].before is None
    assert entries[0].after["permissions"] == [
        "datasets.datasets.read",
        "charts.charts.read",
        "dashboards.dashboards.read",
    ]


def test_edit_rights_name_and_switch(org_a: Org) -> None:
    admin = signed_in(org_a)
    role = data(admin.post("/roles", json={"name": "Editors", "permission_ids": ids_of("charts.read")}))
    saved = data(admin.patch(f"/roles/{role['id']}", json={"name": "Chart editors", "is_active": False}))
    assert (saved["name"], saved["is_active"]) == ("Chart editors", False)
    rights = data(admin.put(f"/roles/{role['id']}/permissions", json={"permission_ids": ids_of("charts.manage")}))
    assert rights["permissions"] == [
        {"id": 13, "key": "charts.charts.manage", "action": "manage", "name": "Manage Charts"}
    ]
    assert [e.action for e in audit_rows(org_a, "role")] == ["create", "update", "update"]


def test_the_granting_rule(org_a: Org) -> None:
    """Only a member who holds every right in a role may hand out that role, or any right in it (4.4)."""
    grant(org_a, org_a.member.id, "roles.read", "roles.manage", "charts.read", role_name="Role keeper")
    keeper = signed_in(org_a, "member")
    ok_role = keeper.post("/roles", json={"name": "Chart readers", "permission_ids": ids_of("charts.read")})
    assert ok_role.status_code == 201
    refused = keeper.post(
        "/roles", json={"name": "Data readers", "permission_ids": ids_of("charts.read", "datasets.read")}
    )
    assert refused.status_code == 403
    assert error(refused)["code"] == "cannot_grant"
    assert error(refused)["message"] == "You can only give rights you hold yourself."
    assert error(refused)["details"]["permissions"] == ["datasets.datasets.read"]
    # Taking rights away needs nothing more; adding one they don't hold is refused.
    role_id = data(ok_role)["id"]
    assert keeper.put(f"/roles/{role_id}/permissions", json={"permission_ids": []}).status_code == 200
    adding = keeper.put(f"/roles/{role_id}/permissions", json={"permission_ids": ids_of("datasets.read")})
    assert error(adding)["code"] == "cannot_grant"


def test_a_role_screens_see_as_cant_be_deleted(org_a: Org) -> None:
    admin = signed_in(org_a)
    role = data(admin.post("/roles", json={"name": "Wall screens"}))
    with platform_session() as db:
        db.add(TvScreen(organization_id=org_a.id, name="Lobby", role_id=role["id"]))
        db.commit()
    blocked = admin.delete(f"/roles/{role['id']}")
    assert blocked.status_code == 409 and error(blocked)["code"] == "role_in_use"
    assert error(blocked)["details"] == {"links": 1}
    with platform_session() as db:
        db.execute(text("DELETE FROM tv_screens"))
        db.commit()
    assert admin.delete(f"/roles/{role['id']}").status_code == 200
    assert admin.get(f"/roles/{role['id']}").status_code == 404
    assert [e.action for e in audit_rows(org_a, "role")][-1] == "delete"


def test_deleting_a_role_keeps_its_holders_other_roles(org_a: Org) -> None:
    admin = signed_in(org_a)
    analyst = grant(org_a, org_a.member.id, "charts.read", role_name="Analyst")
    grant(org_a, org_a.member.id, "datasets.read", role_name="Data")
    assert admin.delete(f"/roles/{analyst}").status_code == 200
    member = data(admin.get(f"/members/{org_a.member.id}"))
    assert [r["name"] for r in member["roles"]] == ["member", "Data"]
    assert me_codes(signed_in(org_a, "member")) == ["datasets.read"]


def test_switched_off_parts_show_as_role_warnings(org_a: Org) -> None:
    admin = signed_in(org_a)
    grant(org_a, org_a.member.id, "python_lab.script.view", role_name="Scripters")
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="python_lab.script", is_on=False))
        db.commit()
    scripters = data(admin.get("/roles"))[-1]
    assert scripters["warnings"] == ["Gives rights the workspace has switched off: Python editor."]


# --- Scopes and reach (4.5) ----------------------------------------------------------------------------------------


def _board(api: Api) -> tuple[int, int, int]:
    """(dashboard, grouped dataset, rows dataset): two charts on one uploaded connection."""
    from tests.test_dashboards import two_chart_board

    board_id, _document, grouped, rows = two_chart_board(api)
    return board_id, grouped, rows


def only(*items: tuple[str, int]) -> dict[str, object]:
    return {"mode": "only", "items": [{"resource_type": kind, "resource_id": item_id} for kind, item_id in items]}


def test_scopes_are_saved_checked_and_flow_down(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, grouped, _ = _board(admin)
    role = data(admin.post("/roles", json={"name": "Scoped"}))
    assert data(admin.get(f"/roles/{role['id']}/scopes")) == {"mode": "all", "items": [], "reached_through": []}
    missing = admin.put(f"/roles/{role['id']}/scopes", json=only(("dataset", 999)))
    assert error(missing)["details"]["fields"] == {"items": "Pick items that exist in this workspace."}
    empty = admin.put(f"/roles/{role['id']}/scopes", json={"mode": "only", "items": []})
    assert error(empty)["details"]["fields"] == {"items": "Pick at least one item, or choose Everything."}

    with platform_session() as db:
        connection_id = db.scalar(text("SELECT connection_id FROM datasets WHERE id = :d"), {"d": grouped})
    saved = data(admin.put(f"/roles/{role['id']}/scopes", json=only(("database", connection_id))))
    assert saved["mode"] == "only" and saved["items"][0]["resource_id"] == connection_id
    via = {(r["resource_type"], r["resource_id"]): r["via"] for r in saved["reached_through"]}
    assert via[("dataset", grouped)] == f"database:{connection_id}"
    assert via[("dashboard", board_id)] == f"database:{connection_id}"
    assert data(admin.get("/roles"))[-1]["scope_summary"] == {"database": 1}


def test_a_deleted_scoped_item_narrows_the_role_and_warns(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _ = _board(admin)
    role = data(admin.post("/roles", json={"name": "Board only"}))
    data(admin.put(f"/roles/{role['id']}/scopes", json=only(("dashboard", board_id))))
    with platform_session() as db:
        db.execute(text("UPDATE dashboards SET deleted_at = now() WHERE id = :b"), {"b": board_id})
        db.commit()
    listed = next(r for r in data(admin.get("/roles")) if r["id"] == role["id"])
    assert listed["warnings"] == ["A scoped item was deleted; this role now reaches fewer items."]
    assert listed["scope_summary"] == {"dashboard": 1}  # still scoped: never widens to everything
    scopes = data(admin.get(f"/roles/{role['id']}/scopes"))
    assert scopes["items"][0]["missing"] is True


def ids(api: Api, path: str) -> list[int]:
    return sorted(item["id"] for item in data(api.get(path)))


def test_a_scoped_role_limits_what_lists_and_opens_show(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id, grouped, rows = _board(admin)
    elsewhere = data(admin.post("/dashboards", json={"name": "Elsewhere"}))["id"]
    charts = {c["name"]: c["id"] for c in data(admin.get("/charts"))}
    rights = ("dashboards.read", "dashboards.manage", "charts.read", "datasets.read", "databases.read")
    role_id = grant(org_a, org_a.member.id, *rights, role_name="Board team")

    # A dashboard reaches itself only: none of the charts, datasets or databases behind it on their own.
    data(admin.put(f"/roles/{role_id}/scopes", json=only(("dashboard", board_id))))
    member = signed_in(org_a, "member")
    assert ids(member, "/dashboards") == [board_id]
    assert member.get(f"/dashboards/{board_id}/view").status_code == 200
    hidden = member.get(f"/dashboards/{elsewhere}/view")
    assert hidden.status_code == 404 and error(hidden)["code"] == "not_found"
    assert ids(member, "/charts") == [] and ids(member, "/datasets") == [] and ids(member, "/connections") == []
    assert member.get(f"/charts/{charts['Revenue by region']}").status_code == 404
    assert member.patch(f"/dashboards/{elsewhere}", json={"name": "Taken"}).status_code == 404

    # A dataset reaches its charts and the dashboards showing them; never the database above it.
    data(admin.put(f"/roles/{role_id}/scopes", json=only(("dataset", grouped))))
    assert ids(member, "/datasets") == [grouped]
    assert member.get(f"/datasets/{rows}").status_code == 404
    assert [c["name"] for c in data(member.get("/charts"))] == ["Revenue by region"]
    assert member.get(f"/charts/{charts['Daily revenue']}").status_code == 404
    assert ids(member, "/dashboards") == [board_id]
    assert ids(member, "/connections") == []

    # What the person made, and dashboards shared with them, are always in reach.
    mine = data(member.post("/dashboards", json={"name": "My board"}))["id"]
    with platform_session() as db:
        shared = Share(organization_id=org_a.id, object_id=elsewhere, user_id=org_a.member.id, level="view")
        db.add(shared)
        db.commit()
    assert ids(member, "/dashboards") == sorted([board_id, elsewhere, mine])

    # Admins and unscoped roles reach everything.
    assert ids(admin, "/datasets") == sorted([grouped, rows])
    data(admin.put(f"/roles/{role_id}/scopes", json={"mode": "all", "items": []}))
    assert ids(member, "/charts") == sorted(charts.values())


# --- Organisation isolation ----------------------------------------------------------------------------------------


def test_other_workspaces_never_see_these_roles(org_a: Org, org_b: Org) -> None:
    role = data(signed_in(org_a).post("/roles", json={"name": "Private"}))
    stranger = signed_in(org_b)
    assert stranger.get(f"/roles/{role['id']}").status_code == 404
    assert stranger.patch(f"/roles/{role['id']}", json={"name": "Mine"}).status_code == 404
    assert stranger.delete(f"/roles/{role['id']}").status_code == 404
    assert "Private" not in [r["name"] for r in data(stranger.get("/roles"))]
