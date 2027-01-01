"""Query history (plan 02 sections 3.16, 4.4 and API 6.15 to 6.19) and Home's query activity."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from app.core import clock
from app.db import platform_session
from app.models import QueryHistory
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_sqllab import BROKEN, DEMO, run, submit, upload_demo

HISTORY_KEYS = {
    "id", "user_id", "user_name", "user_email", "connection_id", "connection_name", "schema_name", "sql_text",
    "status", "duration_ms", "row_count", "error_message", "created_at", "source",
}  # fmt: skip


def add_history(org: Org, user_id: int, connection_id: int | None, **values: Any) -> int:
    row = QueryHistory(
        organization_id=org.id,
        user_id=user_id,
        user_name=values.pop("user_name", "Admin Bluebird"),
        user_email=values.pop("user_email", org.admin.email),
        connection_id=connection_id,
        connection_name=values.pop("connection_name", "demo sales"),
        schema_name="main",
        sql_text=values.pop("sql_text", "SELECT 1"),
        status=values.pop("status", "success"),
        **values,
    )
    with platform_session() as db:
        db.add(row)
        db.commit()
        return int(row.id)


@pytest.fixture
def sql_lab_only_member(org_a: Org) -> None:
    """The member holds a custom role with SQL Lab but not the Query History page."""
    grant(org_a, org_a.member.id, "sqllab.execute", role_name="SQL only")


def test_the_three_sample_runs(org_a: Org) -> None:
    """A refused run and two successes: 3 in 24 h, the average of the two durations, 33.3% failed."""
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    assert submit(api, connection_id, BROKEN).status_code == 400
    run(api, connection_id, DEMO)
    run(api, connection_id, DEMO)

    page = api.get("/query-history", params={"page": 1, "page_size": 25, "timeframe": "24h"}).json()
    assert page["meta"] == {"page": 1, "page_size": 25, "total": 3, "can_read_all": True, "retention_days": 90}
    rows = page["data"]
    assert set(rows[0]) == HISTORY_KEYS
    assert [r["status"] for r in rows] == ["success", "success", "rejected"]
    assert rows[2]["error_message"].endswith("(line 2, column 30).")
    assert (rows[0]["user_name"], rows[0]["user_email"]) == ("Admin Bluebird", org_a.admin.email)

    summary = data(api.get("/query-history/summary"))
    durations = [r["duration_ms"] for r in rows[:2]]
    assert summary == {
        "total_24h": 3,
        "avg_duration_ms_24h": round(sum(durations) / 2),
        "failure_rate_24h": 33.3,
    }
    assert data(api.get(f"/query-history/{rows[2]['id']}"))["sql_text"] == BROKEN


def test_summary_rounding_and_an_empty_history(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/query-history/summary")) == {
        "total_24h": 0,
        "avg_duration_ms_24h": 0,
        "failure_rate_24h": 0.0,
    }
    add_history(org_a, org_a.admin.id, None, duration_ms=95)
    add_history(org_a, org_a.admin.id, None, duration_ms=115)
    add_history(org_a, org_a.admin.id, None, status="rejected")
    assert data(api.get("/query-history/summary")) == {
        "total_24h": 3,
        "avg_duration_ms_24h": 105,
        "failure_rate_24h": 33.3,
    }


def test_filters(org_a: Org) -> None:
    api = signed_in(org_a)
    now = clock.now()
    add_history(org_a, org_a.admin.id, None, sql_text="SELECT region FROM sales", duration_ms=10)
    add_history(org_a, org_a.admin.id, None, sql_text="SELECT 100% wrong", status="failed", error_message="boom")
    add_history(org_a, org_a.admin.id, None, status="stopped", created_at=now - timedelta(days=3))
    add_history(org_a, org_a.admin.id, None, status="running", created_at=now - timedelta(days=20))
    add_history(org_a, org_a.member.id, None, user_name="Member Bluebird", connection_name="Shop (MySQL)",
                created_at=now - timedelta(days=60))  # fmt: skip

    def total(**params: Any) -> int:
        return int(api.get("/query-history", params=params).json()["meta"]["total"])

    assert [total(timeframe=t) for t in ("24h", "7d", "30d", "all")] == [2, 3, 4, 5]
    assert total(status="failed") == 2  # failed and stopped (and refused)
    assert total(status="success") == 2
    assert total(status="running") == 1
    assert total(search="region") == 1
    assert total(search="100%") == 1
    assert total(search="member bluebird") == 1  # user name
    assert total(search="mysql") == 1  # connection name
    assert total(user_id=org_a.member.id) == 1
    assert total(mine=True) == 4
    assert api.get("/query-history", params={"timeframe": "1y"}).status_code == 400
    assert api.get("/query-history", params={"status": "weird"}).status_code == 400
    assert data(api.get("/query-history/users")) == [
        {"id": org_a.admin.id, "name": "Admin Bluebird", "email": org_a.admin.email},
        {"id": org_a.member.id, "name": "Member Bluebird", "email": org_a.admin.email},
    ]


def test_without_query_history_read_only_your_own_runs(org_a: Org, sql_lab_only_member: None) -> None:
    admin = signed_in(org_a)
    member = signed_in(org_a, "member")
    theirs = add_history(org_a, org_a.admin.id, None)
    mine = add_history(org_a, org_a.member.id, None, user_name="Member Bluebird", status="failed")
    page = member.get("/query-history").json()
    assert [r["id"] for r in page["data"]] == [mine]
    assert page["meta"]["can_read_all"] is False
    assert member.get(f"/query-history/{theirs}").status_code == 404
    assert member.get("/query-history/export").status_code == 403
    assert data(member.get("/query-history/summary"))["total_24h"] == 1
    assert len(data(admin.get("/query-history"))) == 2


def test_only_failed_runs_can_be_removed(org_a: Org, sql_lab_only_member: None) -> None:
    admin = signed_in(org_a)
    member = signed_in(org_a, "member")
    success = add_history(org_a, org_a.admin.id, None)
    refused = add_history(org_a, org_a.admin.id, None, status="rejected")
    own_failure = add_history(org_a, org_a.member.id, None, status="failed")
    others_failure = add_history(org_a, org_a.admin.id, None, status="failed")

    blocked = admin.delete(f"/query-history/{success}")
    assert (blocked.status_code, error(blocked)["code"]) == (409, "cannot_delete_successful")
    assert data(admin.delete(f"/query-history/{refused}")) == {"id": refused, "deleted": True}
    assert member.delete(f"/query-history/{others_failure}").status_code == 404  # not visible to them
    assert member.delete(f"/query-history/{own_failure}").status_code == 200
    assert admin.delete(f"/query-history/{others_failure}").status_code == 200  # admins may remove anyone's


def test_export_csv_follows_the_filters(org_a: Org) -> None:
    api = signed_in(org_a)
    add_history(org_a, org_a.admin.id, None, sql_text="SELECT 1", duration_ms=12, row_count=1)
    add_history(org_a, org_a.admin.id, None, sql_text="SELECT oops", status="failed", error_message="no such column")
    response = api.get("/query-history/export", params={"status": "failed"})
    assert response.status_code == 200
    assert 'filename="query-history.csv"' in response.headers["content-disposition"]
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Status,SQL,User,Email,Source,Schema,Duration (ms),Rows,Executed at,Error"
    assert len(lines) == 2
    assert lines[1].startswith("failed,SELECT oops,Admin Bluebird,") and lines[1].endswith(",no such column")


def test_other_workspaces_never_see_the_history(org_a: Org, org_b: Org) -> None:
    row = add_history(org_a, org_a.admin.id, None)
    stranger = signed_in(org_b)
    assert data(stranger.get("/query-history")) == []
    assert stranger.get(f"/query-history/{row}").status_code == 404
    assert stranger.delete(f"/query-history/{row}").status_code == 404
    assert data(stranger.get("/query-history/summary"))["total_24h"] == 0


def test_home_shows_query_activity_and_average_run_time(org_a: Org) -> None:
    api = signed_in(org_a)
    today = clock.now()
    add_history(org_a, org_a.admin.id, None, duration_ms=100)
    add_history(org_a, org_a.admin.id, None, status="rejected")
    add_history(org_a, org_a.admin.id, None, duration_ms=200, created_at=today - timedelta(days=2))
    add_history(org_a, org_a.admin.id, None, created_at=today - timedelta(days=45))  # outside the 30 days
    stats = data(api.get("/workspace/stats"))
    assert [(d["count"], d["success"], d["failed"]) for d in stats["activity"]] == [(1, 1, 0), (2, 1, 1)]
    assert stats["success_rate"] == 66.7
    assert stats["average_response_time_ms"] == 150


def test_members_without_any_sql_permission_get_403(org_a: Org) -> None:
    member: Api = signed_in(org_a, "member")
    assert member.get("/query-history").status_code == 403
    assert member.get("/query-history/summary").status_code == 403
