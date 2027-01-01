"""Saved queries (plan 02 sections 3.15, 4.5 and API 6.10 to 6.14)."""

from __future__ import annotations

from typing import Any

from tests.conftest import Api, Org, data, error, signed_in
from tests.test_sqllab import DEMO, upload_demo

SAVED_KEYS = {
    "id", "name", "connection_id", "connection_name", "schema_name", "created_by", "created_by_name", "created_at",
    "updated_at", "sql_text", "updated_by",
}  # fmt: skip


def save(api: Api, connection_id: int, name: str = "Revenue by region and category", **extra: Any) -> Any:
    body = {"name": name, "connection_id": connection_id, "schema_name": "demo_sales", "sql_text": DEMO, **extra}
    return api.post("/saved-queries", json=body)


def test_save_and_read_back(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    created = save(api, connection_id)
    assert created.status_code == 201
    saved = data(created)
    assert set(saved) == SAVED_KEYS
    assert (saved["connection_name"], saved["schema_name"], saved["created_by_name"]) == (
        "demo sales",
        "demo_sales",
        "Admin Bluebird",
    )
    assert saved["created_by"] == saved["updated_by"] == org_a.admin.id
    assert data(api.get(f"/saved-queries/{saved['id']}")) == saved

    listed = api.get("/saved-queries", params={"page": 1, "page_size": 15, "sort": "-updated_at"}).json()
    assert listed["meta"] == {"page": 1, "page_size": 15, "total": 1}
    item = listed["data"][0]
    assert "sql_text" not in item and item["sql_preview"] == DEMO


def test_names_are_unique_per_person_ignoring_case(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    assert save(api, connection_id, "Monthly revenue").status_code == 201
    taken = save(api, connection_id, "  monthly REVENUE ")
    assert taken.status_code == 409
    assert error(taken)["code"] == "name_taken"
    assert error(taken)["details"]["fields"]["name"] == "You already have a saved query with this name."
    blank = save(api, connection_id, "   ")
    assert error(blank)["details"]["fields"]["name"] == "This field is required."
    assert error(save(api, connection_id, "No SQL", sql_text="  "))["details"]["fields"]["sql_text"] == (
        "Write a query to save."
    )
    assert save(api, 999_999, "Elsewhere").status_code == 404


def test_search_mine_sort_and_preview(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    save(api, connection_id, "Beta", sql_text="SELECT 2 AS beta")
    save(api, connection_id, "alpha", sql_text="SELECT 1 AS alpha -- " + "x" * 600)
    save(api, connection_id, "Gamma 100%", sql_text="SELECT 3")

    def names(**params: Any) -> list[str]:
        return [r["name"] for r in data(api.get("/saved-queries", params=params))]

    assert names() == ["Gamma 100%", "alpha", "Beta"]  # recently changed first
    assert names(sort="name") == ["alpha", "Beta", "Gamma 100%"]
    assert names(sort="-created_at") == ["Gamma 100%", "alpha", "Beta"]
    assert names(search="beta") == ["Beta"]  # SQL text matches too
    assert names(search="100%") == ["Gamma 100%"]  # % is literal
    assert names(mine=True) == names()
    long = next(r for r in data(api.get("/saved-queries")) if r["name"] == "alpha")
    assert len(long["sql_preview"]) == 500
    assert api.get("/saved-queries", params={"sort": "size"}).status_code == 400


def test_edit_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    saved = data(save(api, connection_id))
    save(api, connection_id, "Other")
    edited = data(api.patch(f"/saved-queries/{saved['id']}", json={"name": "Renamed", "sql_text": "SELECT 1"}))
    assert (edited["name"], edited["sql_text"], edited["schema_name"]) == ("Renamed", "SELECT 1", "demo_sales")
    assert api.patch(f"/saved-queries/{saved['id']}", json={"name": "other"}).status_code == 409
    deleted = api.delete(f"/saved-queries/{saved['id']}")
    assert data(deleted) == {"id": saved["id"], "deleted": True}
    assert api.get(f"/saved-queries/{saved['id']}").status_code == 404


def test_members_without_permission_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    saved = data(save(api, upload_demo(api)))
    member = signed_in(org_a, "member")
    assert member.get("/saved-queries").status_code == 403
    assert save(member, saved["connection_id"]).status_code == 403
    stranger = signed_in(org_b)
    assert data(stranger.get("/saved-queries")) == []
    for method in ("GET", "PATCH", "DELETE"):
        assert stranger.request(method, f"/saved-queries/{saved['id']}", json={}).status_code == 404


def test_the_connection_delete_check_lists_saved_queries_and_deleting_cascades(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    save(api, connection_id, "One")
    save(api, connection_id, "Two")
    dependencies = data(api.get(f"/connections/{connection_id}/dependencies"))
    assert dependencies["saved_queries"]["count"] == 2
    assert [i["name"] for i in dependencies["saved_queries"]["items"]] == ["One", "Two"]
    assert api.delete(f"/connections/{connection_id}").status_code == 200
    assert data(api.get("/saved-queries")) == []


def test_home_counts_saved_queries(org_a: Org) -> None:
    api = signed_in(org_a)
    save(api, upload_demo(api))
    assert data(api.get("/workspace/stats"))["stats"]["saved_queries"] == 1
