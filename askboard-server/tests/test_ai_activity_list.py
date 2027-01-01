"""AI Activity (plan 08 sections 3.22, 4.16 and 6.9): GET /ai/activity with its filters, paging and meta, who
may read it, whose arguments they see, and other workspaces."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from app.ai import activity
from app.ai.tools import registry
from app.ai.tools.base import Caller
from app.ai.tools.runner import run_tool
from app.config import get_settings
from app.core import clock
from app.db import platform_session
from app.models import AiActivity
from tests.conftest import Api, Org, data, error, grant, signed_in


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


def tool_call(org: Org, name: str, args: dict[str, Any], who: str = "admin") -> None:
    run_tool(Caller(organization_id=org.id, user_id=getattr(org, who).id), name, args, tool_use_id="t1")


def record(org: Org, **row: Any) -> int:
    with platform_session() as db:
        found = activity.record(db, organization_id=org.id, **row)
        db.commit()
        return found.id


def listed(api: Api, **params: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    response = api.get("/ai/activity", params=params)
    assert response.status_code == 200, response.text
    return list(data(response)), dict(response.json()["meta"])


def seed(org: Org) -> dict[str, int]:
    """Three tool calls (two ok, one refused), a settings change and an AI client's call."""
    grant(org, org.member.id, "insight_ai.use", "databases.read", role_name="Asker")
    tool_call(org, "list_connections", {})
    tool_call(org, "list_connections", {}, who="member")
    tool_call(org, "run_sql", {"connection": "conn_x", "sql": "SELECT 1"})  # Raw SQL is Off: refused
    settings = record(org, kind="settings", result="ok", summary="Turned on Ask AI", actor_user_id=org.admin.id)
    client = record(
        org,
        kind="tool_call",
        result="error",
        summary="Called find_data",
        through="mcp",
        client_label="Claude Desktop",
        user_id=org.member.id,
        tool="find_data",
        arguments={"question": "revenue"},
    )
    return {"settings": settings, "client": client}


def test_the_list_newest_first_with_meta(org_a: Org) -> None:
    ids = seed(org_a)
    rows, meta = listed(signed_in(org_a))
    assert [r["id"] for r in rows][:2] == [ids["client"], ids["settings"]]
    assert len(rows) == 5
    assert meta["total"] == 5 and meta["page"] == 1 and meta["page_size"] == 25
    assert meta["can_see_arguments"] is True
    assert meta["kinds"] == list(activity.KINDS) and meta["results"] == list(activity.RESULTS)
    assert meta["tools"] == registry.all_tool_names() and "run_sql" in meta["tools"]
    assert {m["email"] for m in meta["members"]} == {org_a.admin.email, org_a.member.email}

    client = rows[0]
    assert client["through"] == {"type": "mcp", "label": "Claude Desktop"}
    assert client["user"] == {"id": org_a.member.id, "name": "Member Bluebird", "email": org_a.member.email}
    assert client["arguments"] == {"question": "revenue"} and client["created_at"].endswith("Z")
    settings = rows[1]
    assert settings["kind"] == "settings" and settings["user"] is None
    assert settings["actor"]["email"] == org_a.admin.email
    assert settings["through"] == {"type": "insight_ai", "label": "Ask AI"}

    refused = next(r for r in rows if r["result"] == "refused")
    assert refused["tool"] == "run_sql" and refused["reason"] and refused["summary"] == "Called run_sql"
    assert refused["arguments"] == {"connection": "conn_x", "sql": "SELECT 1"}


def test_filters_and_paging(org_a: Org) -> None:
    ids = seed(org_a)
    api = signed_in(org_a)

    def ids_of(**params: Any) -> list[int]:
        return [r["id"] for r in listed(api, **params)[0]]

    assert ids_of(kind="settings") == [ids["settings"]]
    assert len(ids_of(kind="tool_call")) == 4
    assert len(ids_of(result="refused")) == 1
    assert ids_of(result="error") == [ids["client"]]
    assert ids_of(through="mcp") == [ids["client"]]
    assert len(ids_of(through="insight_ai")) == 4
    assert len(ids_of(tool="list_connections")) == 2
    assert len(ids_of(user_id=org_a.member.id)) == 2  # their Insight AI call and the AI client's
    assert len(ids_of(tool="list_connections", user_id=org_a.member.id)) == 1

    now = clock.now()
    assert len(ids_of(**{"from": (now - timedelta(hours=1)).isoformat()})) == 5
    assert ids_of(**{"to": (now - timedelta(hours=1)).isoformat()}) == []
    with platform_session() as db:
        old = db.get(AiActivity, ids["settings"])
        assert old is not None
        old.created_at = now - timedelta(days=10)
        db.commit()
    window = {"from": (now - timedelta(days=11)).isoformat(), "to": (now - timedelta(days=9)).isoformat()}
    assert ids_of(**window) == [ids["settings"]]

    first, meta = listed(api, page_size=2)
    second, _ = listed(api, page_size=2, page=2)
    third, _ = listed(api, page_size=2, page=3)
    assert meta["total"] == 5 and len(first) == 2 and len(second) == 2 and len(third) == 1
    assert len({r["id"] for r in first + second + third}) == 5

    for bad in ({"kind": "nope"}, {"result": "nope"}, {"through": "email"}):
        response = api.get("/ai/activity", params=bad)
        assert response.status_code == 400 and error(response)["code"] == "validation_error"
    backwards = api.get("/ai/activity", params={"from": now.isoformat(), "to": (now - timedelta(days=1)).isoformat()})
    assert backwards.status_code == 400


def test_who_may_read_it_and_whose_arguments_they_see(org_a: Org) -> None:
    seed(org_a)
    grant(org_a, org_a.member.id, "datasets.read", role_name="Reader")
    assert signed_in(org_a, "member").get("/ai/activity").status_code == 403

    grant(org_a, org_a.member.id, "audit_logs.read", role_name="Auditor")
    rows, meta = listed(signed_in(org_a, "member"))
    assert len(rows) == 5 and meta["can_see_arguments"] is False
    assert len(meta["members"]) == 2  # the member filter works without the right to list members
    for row in rows:
        own = row["user"] is not None and row["user"]["id"] == org_a.member.id
        assert (row["arguments"] is not None) == own, row

    grant(org_a, org_a.member.id, "mcp.manage", role_name="Connector admin")
    rows, meta = listed(signed_in(org_a, "member"))
    assert meta["can_see_arguments"] is True
    assert all(r["arguments"] is not None for r in rows if r["kind"] == "tool_call")


def test_other_workspaces_rows_are_never_listed(org_a: Org, org_b: Org) -> None:
    seed(org_b)
    rows, meta = listed(signed_in(org_a))
    assert rows == [] and meta["total"] == 0
    assert {m["email"] for m in meta["members"]} == {org_a.admin.email, org_a.member.email}
    assert listed(signed_in(org_a), user_id=org_b.member.id)[0] == []
