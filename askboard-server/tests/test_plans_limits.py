"""Plan count limits on every create path (plan 12 sections 4.3 and 7.4).

Each limit is set with a workspace override (the operator's `set_limit`), so the tests don't depend on the trial's
placeholder numbers. A full limit refuses with 403 `plan_limit_reached` and its `details`; removing one makes room;
lowering a limit below what the workspace has deletes nothing.
"""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select

from app.ai.tools.base import Caller
from app.ai.tools.runner import ToolOutcome, run_tool
from app.config import get_settings
from app.core.envelope import ApiError
from app.dashboards import service as dashboard_service
from app.db import new_session, platform_session
from app.models import Chart, Dashboard, Dataset, Organization
from app.plans import operator
from tests.conftest import Api, Org, data, error, signed_in
from tests.mcp_support import call_as_client, enable_connectors, make_key
from tests.test_ai_chart_tools import code
from tests.test_charts import BAR, new_chart, rows_dataset
from tests.test_connections import POSTGRES_FORM
from tests.test_dashboards import datasets, new_dashboard, two_chart_board
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_members import role_id
from tests.test_pylab_lab import STAGED, make_output, monthly_growth
from tests.test_sqllab import upload_demo


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


def set_limit(org: Org, key: str, maximum: int | None) -> None:
    with platform_session() as db:
        organization = db.get(Organization, org.id)
        assert organization is not None
        operator.set_limit(db, organization, key, maximum)
        db.commit()


def refused(response: httpx.Response, key: str) -> dict[str, Any]:
    assert response.status_code == 403, response.text
    body = error(response)
    assert body["code"] == "plan_limit_reached" and body["details"]["limit"] == key, body
    return body


def tool_refused(done: ToolOutcome, key: str) -> None:
    assert done.outcome == "refused", done.content
    assert json.loads(done.content)["error"] == "plan_limit_reached", done.content


def ai(org: Org, name: str, args: dict[str, Any]) -> ToolOutcome:
    return run_tool(Caller(organization_id=org.id, user_id=org.admin.id), name, args, tool_use_id="t1")


def used(api: Api, key: str) -> int | None:
    return next(t["used"] for t in data(api.get("/workspace/plan"))["limits"] if t["key"] == key)


def count(model: Any, org: Org) -> int:
    with platform_session() as db:
        return int(db.scalar(select(func.count()).select_from(model).where(model.organization_id == org.id)) or 0)


# --- Members, invitations and roles (Phase 07) ----------------------------------------------------------------------


def test_members_and_invitations_share_the_members_limit(org_a: Org) -> None:
    admin = signed_in(org_a)
    member_role = role_id(admin, "member")
    set_limit(org_a, "members", 3)
    invite = data(admin.post("/invitations", json={"email": "sam@bluebird.example", "role_id": member_role}))
    assert used(admin, "members") == 3  # two members and the pending invite

    full = refused(admin.post("/members", json={"full_name": "Jo Lee", "email": "jo@bluebird.example",
                                                "role_id": member_role}), "members")  # fmt: skip
    assert full["message"] == "You've reached your plan's limit for members (3). Upgrade to add more."
    assert full["details"] == {"limit": "members", "name": "Members", "used": 3, "max": 3}
    refused(admin.post("/invitations", json={"email": "kim@bluebird.example", "role_id": member_role}), "members")

    # Cancelling the invite frees its place.
    data(admin.delete(f"/invitations/{invite['id']}"))
    made = admin.post("/members", json={"full_name": "Jo Lee", "email": "jo@bluebird.example", "role_id": member_role})
    assert made.status_code == 201, made.text

    # Sign-in off frees a place; switching it back on needs one.
    data(admin.patch(f"/members/{org_a.member.id}", json={"is_active": False}))
    data(admin.post("/invitations", json={"email": "kim@bluebird.example", "role_id": member_role}))
    refused(admin.patch(f"/members/{org_a.member.id}", json={"is_active": True}), "members")


def test_custom_roles(org_a: Org) -> None:
    admin = signed_in(org_a)
    set_limit(org_a, "roles", 1)
    made = admin.post("/roles", json={"name": "Auditors"})
    assert made.status_code == 201, made.text
    body = refused(admin.post("/roles", json={"name": "Editors"}), "roles")
    assert body["message"] == (
        "You've reached your plan's limit for custom roles (1). Remove one, or upgrade to a bigger plan."
    )
    data(admin.delete(f"/roles/{data(made)['id']}"))
    assert admin.post("/roles", json={"name": "Editors"}).status_code == 201


# --- Connections, datasets, charts and dashboards --------------------------------------------------------------------


def test_connections_upload_and_duplicate(org_a: Org) -> None:
    admin = signed_in(org_a)
    connection_id = upload_demo(admin)
    set_limit(org_a, "databases", 1)
    refused(admin.post(f"/connections/{connection_id}/duplicate"), "databases")
    files = {"file": ("more.csv", b"a,b\n1,2\n", "text/csv")}
    refused(admin.post("/connections/upload", data={"name": "more", "db_type": "csv"}, files=files), "databases")
    refused(admin.post("/connections", json=POSTGRES_FORM), "databases")
    set_limit(org_a, "databases", 2)
    assert admin.post(f"/connections/{connection_id}/duplicate").status_code == 201


def test_datasets_from_sql_lab(org_a: Org) -> None:
    admin = signed_in(org_a)
    connection_id = upload_demo(admin)
    create_dataset(admin, sql_body(connection_id))
    set_limit(org_a, "datasets", 1)
    refused(admin.post("/datasets", json=sql_body(connection_id, name="Second")), "datasets")
    assert count(Dataset, org_a) == 1


def test_datasets_from_python_lab(org_a: Org) -> None:
    admin = signed_in(org_a)
    connection_id = upload_demo(admin)
    set_limit(org_a, "datasets", 0)
    table, dtypes = monthly_growth()
    artifact_id = make_output(org_a, org_a.admin.id, table, dtypes=dtypes,
                              inputs=[{**STAGED, "connection_id": connection_id}])  # fmt: skip
    refused(admin.post(f"/python-lab/artifacts/{artifact_id}/dataset", json={"name": "Growth"}), "datasets")
    set_limit(org_a, "datasets", None)
    assert admin.post(f"/python-lab/artifacts/{artifact_id}/dataset", json={"name": "Growth"}).status_code == 201


def test_charts_and_chart_copies(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    chart = new_chart(admin, dataset_id)
    set_limit(org_a, "charts", 1)
    refused(admin.post("/charts", json={"name": "x", "chart_type": "bar", "dataset_id": dataset_id, "config": BAR}),
            "charts")  # fmt: skip
    refused(admin.post(f"/charts/{chart['id']}/duplicate", json={}), "charts")
    assert count(Chart, org_a) == 1


def test_dashboards_create_duplicate_and_import(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(admin)
    set_limit(org_a, "dashboards", 1)
    full = refused(admin.post("/dashboards", json={"name": "Second"}), "dashboards")
    assert full["message"] == (
        "You've reached your plan's limit for boards (1). Remove one, or upgrade to a bigger plan."
    )
    refused(admin.post(f"/dashboards/{board_id}/duplicate", json={}), "dashboards")

    # A copy with its own charts needs room for every chart before anything is copied.
    set_limit(org_a, "dashboards", None)
    set_limit(org_a, "charts", 3)
    refused(admin.post(f"/dashboards/{board_id}/duplicate", json={"copy_charts": True}), "charts")
    assert (count(Dashboard, org_a), count(Chart, org_a)) == (1, 2)

    # An import into a full workspace makes nothing (Phase 05's 402 is now this 403).
    exported = admin.get(f"/dashboards/{board_id}/export")
    other = signed_in(org_b)
    grouped_b, rows_b = datasets(other)
    order = [grouped_b if d["name"] != "Demo rows" else rows_b for d in exported.json()["datasets"]]
    mapping = json.dumps({str(i): dataset_id for i, dataset_id in enumerate(order)})
    upload = {"file": ("board.json", exported.content, "application/json")}
    set_limit(org_b, "charts", 1)
    refused(other.post("/dashboards/import", files=upload, data={"dataset_map": mapping}), "charts")
    assert (count(Dashboard, org_b), count(Chart, org_b)) == (0, 0)
    set_limit(org_b, "charts", None)
    set_limit(org_b, "dashboards", 0)
    refused(other.post("/dashboards/import", files=upload, data={"dataset_map": mapping}), "dashboards")
    set_limit(org_b, "dashboards", 1)
    assert other.post("/dashboards/import", files=upload, data={"dataset_map": mapping}).status_code == 201


def test_deleting_frees_a_place_and_a_lower_limit_deletes_nothing(org_a: Org) -> None:
    admin = signed_in(org_a)
    boards = [new_dashboard(admin, name=f"Board {i}") for i in range(3)]
    set_limit(org_a, "dashboards", 1)  # below what the workspace has
    tile = next(t for t in data(admin.get("/workspace/plan"))["limits"] if t["key"] == "dashboards")
    assert (tile["used"], tile["max"]) == (3, 1)
    assert count(Dashboard, org_a) == 3  # nothing was removed
    refused(admin.post("/dashboards", json={"name": "Fourth"}), "dashboards")
    for board in boards[:2]:
        data(admin.delete(f"/dashboards/{board['id']}"))
    refused(admin.post("/dashboards", json={"name": "Fourth"}), "dashboards")  # 1 used, 1 allowed
    data(admin.delete(f"/dashboards/{boards[2]['id']}"))
    assert admin.post("/dashboards", json={"name": "Fourth"}).status_code == 201


def test_ten_creates_at_max_minus_one_let_exactly_one_through(org_a: Org) -> None:
    set_limit(org_a, "dashboards", 1)
    barrier = threading.Barrier(10)
    outcomes: list[str] = []

    def attempt(index: int) -> None:
        db = new_session()
        db.info["organization_id"] = org_a.id
        try:
            barrier.wait()
            dashboard_service.create(db, org_a.id, org_a.admin.id, {"name": f"Board {index}"})
            outcomes.append("created")
        except ApiError as exc:
            db.rollback()
            outcomes.append(exc.code)
        finally:
            db.close()

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["created"] + ["plan_limit_reached"] * 9
    assert count(Dashboard, org_a) == 1


# --- Insight AI and the MCP server (Phases 08 and 09) ---------------------------------------------------------------


def test_insight_ai_create_tools(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    ds = code(org_a, "dataset", dataset_id)
    set_limit(org_a, "charts", 0)
    tool_refused(ai(org_a, "create_chart", {"dataset": ds, "chart_type": "bar", "name": "AI", "config": BAR}), "charts")

    set_limit(org_a, "datasets", 1)
    connection = code(org_a, "connection", upload_demo(admin, name="other sales"))
    tool_refused(ai(org_a, "create_dataset", {"connection": connection, "name": "Copy",
                                              "table": {"table": "other_sales"}}), "datasets")  # fmt: skip

    # build_dashboard checks before it asks for approval: the dashboard and its new charts.
    set_limit(org_a, "charts", None)
    set_limit(org_a, "dashboards", 0)
    tiles = [{"new_chart": {"dataset": ds, "chart_type": "bar", "config": BAR, "title": "Revenue"}}]
    tool_refused(ai(org_a, "build_dashboard", {"name": "AI board", "tiles": tiles}), "dashboards")
    assert (count(Chart, org_a), count(Dashboard, org_a)) == (0, 0)


def test_mcp_create_tools(org_a: Org) -> None:
    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    enable_connectors(org_a)
    connection_id, _ = make_key(org_a)
    set_limit(org_a, "charts", 0)
    args = {"dataset": code(org_a, "dataset", dataset_id), "chart_type": "bar", "name": "From a client", "config": BAR}
    tool_refused(call_as_client(org_a, connection_id, "create_chart", args), "charts")
    set_limit(org_a, "charts", 1)
    assert call_as_client(org_a, connection_id, "create_chart", args).outcome == "ok"
