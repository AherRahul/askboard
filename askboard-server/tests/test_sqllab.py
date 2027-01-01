"""SQL Lab's runs, jobs, explain, format, downloads and share links (plan 02 sections 4 and 6, Tests).

Jobs run in a thread of the test process (`DV_JOBS_RUNNER=thread`). The uploaded "demo sales" file is
648 rows: 12 days x 6 regions x 9 categories, so the plan's demo query returns 54 rows. Database tests run
against the test Postgres this suite already uses.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, text

from app.config import get_settings
from app.core.passwords import hash_password
from app.core.redis import get_redis_bytes
from app.db import get_engine, platform_session
from app.models import Connection, QueryHistory, QueryJob, User
from app.services.accounts import add_member
from app.sqllab import checker, jobs, runner
from tests.conftest import PASSWORD, Api, Org, data, error, signed_in
from tests.test_connection_tests import pg_form

REGIONS = ["North America", "Europe", "Asia Pacific", "Latin America", "Middle East", "Africa"]
CATEGORIES = ["Laptops", "Phones", "Tablets", "Monitors", "Audio", "Cameras", "Wearables", "Printers", "Storage"]
DEMO = (
    "SELECT region, category, SUM(revenue) AS revenue, COUNT(*) AS days\n"
    "FROM demo_sales\nGROUP BY region, category\nORDER BY revenue DESC"
)
BROKEN = (
    "SELECT region, category, SUM(revenue) AS revenue, COUNT(*) AS days\n"
    "FROM demo_salesGROUP BY region, category\nORDER BY revenue DESC"
)
JOB_KEYS = {
    "id", "kind", "status", "columns", "logs", "error", "duration_ms", "row_count", "cancel_requested", "has_more",
    "offset", "fetch_size", "created_at", "started_at", "finished_at", "connection_id", "done", "warnings",
}  # fmt: skip


def demo_csv() -> bytes:
    lines = ["id,sold_on,region,category,revenue"]
    row_id = 0
    for day in range(12):
        sold_on = date(2026, 1, 1) + timedelta(days=day)
        for r, region in enumerate(REGIONS):
            for c, category in enumerate(CATEGORIES):
                row_id += 1
                lines.append(f"{row_id},{sold_on.isoformat()},{region},{category},{1000 + r * 97.5 + c * 13.25 + day}")
    return ("\n".join(lines) + "\n").encode()


def upload_demo(api: Api, name: str = "demo sales") -> int:
    response = api.post(
        "/connections/upload",
        data={"name": name, "db_type": "csv"},
        files={"file": ("demo_sales.csv", demo_csv(), "text/csv")},
    )
    assert response.status_code == 201, response.text
    return int(data(response)["id"])


def submit(api: Api, connection_id: int, sql: str, **extra: Any) -> Any:
    body = {"connection_id": connection_id, "sql": sql, "cache_seconds": 0, "fetch_size": 500, "offset": 0, **extra}
    return api.post("/sql/run", json=body)


def wait(api: Api, job_id: str, timeout: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        job = data(api.get(f"/jobs/{job_id}"))
        if job["done"]:
            return dict(job)
        assert time.monotonic() < deadline, job
        time.sleep(0.05)


def wait_for_status(api: Api, job_id: str, status: str, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while data(api.get(f"/jobs/{job_id}"))["status"] != status:
        assert time.monotonic() < deadline
        time.sleep(0.05)


def run(api: Api, connection_id: int, sql: str, **extra: Any) -> dict[str, Any]:
    response = submit(api, connection_id, sql, **extra)
    assert response.status_code == 202, response.text
    return wait(api, data(response)["id"])


def results(api: Api, job_id: str) -> dict[str, Any]:
    return dict(data(api.get(f"/jobs/{job_id}/results")))


def set_guardrail(api: Api, key: str, value: str) -> None:
    response = api.put("/workspace/settings", json=[{"key": key, "value": value}])
    assert response.status_code == 200, response.text


def set_metadata(connection_id: int, **values: Any) -> None:
    with platform_session() as db:
        row = db.get(Connection, connection_id)
        assert row is not None
        row.metadata_json = {**row.metadata_json, **values}
        db.commit()


@pytest.fixture
def private_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)


@pytest.fixture
def pg(org_a: Org, private_allowed: None) -> Iterator[tuple[Api, int]]:
    """Org A's admin and a connection to the test Postgres; every job is stopped at the end."""
    api = signed_in(org_a)
    response = api.post("/connections", json=pg_form())
    assert response.status_code == 201, response.text
    yield api, int(data(response)["id"])
    with platform_session() as db:
        running = list(db.scalars(select(QueryJob.id).where(QueryJob.status.in_(("queued", "running")))))
    for job_id in running:
        api.post(f"/jobs/{job_id}/cancel")


def active_sleeps(seconds: int) -> int:
    with get_engine().connect() as conn:
        return int(
            conn.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE state = 'active' AND pid <> pg_backend_pid() "
                    "AND query ILIKE :pattern"
                ),
                {"pattern": f"%pg_sleep({seconds})%"},
            )
            or 0
        )


# --- The demo query on an uploaded file ------------------------------------------------------------------------------


def test_the_demo_query_runs_as_a_job_and_returns_54_rows(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    response = submit(api, connection_id, DEMO)
    assert response.status_code == 202
    queued = data(response)
    assert set(queued) >= JOB_KEYS
    assert queued["id"].startswith("q_") and len(queued["id"]) == 34
    assert (queued["kind"], queued["status"], queued["done"]) == ("query", "queued", False)

    job = wait(api, queued["id"])
    assert job["status"] == "succeeded", job
    assert (job["row_count"], job["has_more"], job["error"]) == (54, False, None)
    assert job["columns"] == [
        {"name": "region", "type": "object"},
        {"name": "category", "type": "object"},
        {"name": "revenue", "type": "float64"},
        {"name": "days", "type": "int64"},
    ]
    assert job["duration_ms"] is not None and job["started_at"] and job["finished_at"]

    rows = results(api, job["id"])["rows"]
    assert len(rows) == 54
    assert rows[0]["region"] == "Africa" and rows[0]["category"] == "Storage" and rows[0]["days"] == 12
    assert rows[0]["revenue"] >= rows[1]["revenue"]

    history = data(api.get("/query-history"))[0]
    assert history["status"] == "success"
    assert (history["connection_name"], history["schema_name"], history["row_count"]) == ("demo sales", "main", 54)
    assert history["duration_ms"] == job["duration_ms"]
    assert history["source"] == "sql_lab"


def test_refused_runs_are_written_to_history_and_make_no_job(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)

    broken = error(submit(api, connection_id, BROKEN))
    assert broken["code"] == "invalid_query"
    assert broken["message"] == "Couldn't read the SQL: Invalid expression / Unexpected token (line 2, column 30)."
    assert broken["details"] == {"line": 2, "col": 30}

    response = submit(api, connection_id, "DELETE FROM demo_sales")
    assert response.status_code == 400
    assert error(response)["code"] == "statement_not_allowed"
    assert error(response)["message"] == checker.READ_ONLY

    rows = data(api.get("/query-history"))
    assert [r["status"] for r in rows] == ["rejected", "rejected"]
    assert rows[1]["error_message"] == broken["message"]
    assert all(r["duration_ms"] is None for r in rows)
    with platform_session() as db:
        assert db.scalar(select(func.count()).select_from(QueryJob)) == 0


def test_next_pages_are_not_recorded_again(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    job = run(api, connection_id, "SELECT * FROM demo_sales ORDER BY id", record_history=False, offset=500)
    assert job["status"] == "succeeded"
    assert (job["row_count"], job["has_more"], job["offset"]) == (148, False, 500)
    assert results(api, job["id"])["rows"][0]["id"] == 501
    assert data(api.get("/query-history")) == []


def test_results_before_the_end_and_after_they_expire(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    job = run(api, connection_id, "SELECT 1 AS ready")
    get_redis_bytes().delete(jobs.results_key(job["id"]))
    gone = api.get(f"/jobs/{job['id']}/results")
    assert gone.status_code == 410
    assert error(gone)["message"] == "These results have expired. Run the query again."


def test_a_database_hidden_from_sql_lab_is_refused(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    set_metadata(connection_id, expose_in_sqllab=False)
    response = submit(api, connection_id, "SELECT 1")
    assert response.status_code == 403
    assert error(response)["message"] == "This source isn't shown in the SQL editor."


def test_the_database_list_holds_only_connections_shown_in_sql_lab(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    second = upload_demo(api, "a first file")
    first = upload_demo(api)
    set_metadata(first, cancel_query_on_window_unload=True)
    listed = data(api.get("/sql/connections"))
    assert [item["name"] for item in listed] == ["a first file", "demo sales"]
    assert listed[1] == {
        "id": first,
        "name": "demo sales",
        "db_type": "csv",
        "engine": "csv",
        "is_file": True,
        "cancel_query_on_window_unload": True,
        "disable_sql_lab_preview_queries": False,
    }
    set_metadata(second, expose_in_sqllab=False)
    assert [item["id"] for item in data(api.get("/sql/connections"))] == [first]
    assert data(signed_in(org_b).get("/sql/connections")) == []
    assert signed_in(org_a, "member").get("/sql/connections").status_code == 403


def test_members_without_sql_lab_get_403(org_a: Org) -> None:
    connection_id = upload_demo(signed_in(org_a))
    member = signed_in(org_a, "member")
    assert submit(member, connection_id, "SELECT 1").status_code == 403
    assert member.post("/sql/format", json={"connection_id": connection_id, "sql": "SELECT 1"}).status_code == 403


def test_a_job_is_only_visible_to_the_person_who_started_it(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    job = run(api, connection_id, "SELECT 1 AS ready")
    with platform_session() as db:
        other = User(email="second-admin@bluebird.example", first_name="Second", last_name="Admin",
                     password_hash=hash_password(PASSWORD), is_email_verified=True)  # fmt: skip
        db.add(other)
        db.flush()
        from app.models import Organization

        organization = db.get(Organization, org_a.id)
        assert organization is not None
        add_member(db, organization, other, "admin")
        db.commit()
    colleague = Api(org_a.host)
    assert colleague.login("second-admin@bluebird.example").status_code == 200
    for path in (f"/jobs/{job['id']}", f"/jobs/{job['id']}/results"):
        assert colleague.get(path).status_code == 404
        assert signed_in(org_b).get(path).status_code == 404
    assert colleague.post(f"/jobs/{job['id']}/cancel").status_code == 404


# --- Explain, Format ----------------------------------------------------------------------------------------------


def test_explain_on_an_uploaded_file_shows_the_duckdb_plan(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    plan = data(api.post("/sql/explain", json={"connection_id": connection_id, "sql": DEMO}))["plan"]
    # DuckDB 2.0 draws "Hash Group By" and "Read Parquet" boxes (older DuckDB versions: HASH_GROUP_BY).
    assert "READ_PARQUET" in plan
    assert "Hash Group By" in plan and "Order By: revenue DESC" in plan
    refused = api.post("/sql/explain", json={"connection_id": connection_id, "sql": "DELETE FROM demo_sales"})
    assert error(refused)["code"] == "statement_not_allowed"
    assert data(api.get("/query-history")) == []  # explain isn't recorded


def test_format_endpoint(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    formatted = data(api.post("/sql/format", json={"connection_id": connection_id, "sql": DEMO}))["sql"]
    assert formatted.count("\n") == 10
    assert formatted.startswith("SELECT\n  region,\n  category,")
    broken = api.post("/sql/format", json={"connection_id": connection_id, "sql": BROKEN})
    assert error(broken)["code"] == "invalid_query"


# --- Download all -------------------------------------------------------------------------------------------------


def test_download_all_writes_every_row_to_a_csv(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    response = api.post(
        "/sql/export", json={"connection_id": connection_id, "sql": "SELECT * FROM demo_sales ORDER BY id"}
    )
    assert response.status_code == 202
    job = wait(api, data(response)["id"])
    assert (job["kind"], job["status"], job["row_count"], job["truncated"]) == ("export", "succeeded", 648, False)
    download = api.get(f"/jobs/{job['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    assert 'filename="query-results.csv"' in download.headers["content-disposition"]
    body = download.content.decode("utf-8-sig").splitlines()
    assert body[0] == "id,sold_on,region,category,revenue"
    assert body[1].startswith("1,2026-01-01,North America,Laptops,")
    assert len(body) == 649
    assert data(api.get("/query-history")) == []  # Download all isn't recorded again

    monkeypatch.setattr(get_settings(), "sqllab_export_max_rows", 10)
    capped = wait(
        api,
        data(api.post("/sql/export", json={"connection_id": connection_id, "sql": "SELECT * FROM demo_sales"}))["id"],
    )
    assert (capped["row_count"], capped["truncated"]) == (10, True)
    assert len(api.get(f"/jobs/{capped['id']}/download").content.decode("utf-8-sig").splitlines()) == 11


def test_a_query_job_has_no_download(org_a: Org) -> None:
    api = signed_in(org_a)
    job = run(api, upload_demo(api), "SELECT 1")
    assert api.get(f"/jobs/{job['id']}/download").status_code == 404


# --- Share links --------------------------------------------------------------------------------------------------


def test_share_links_open_the_same_query(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    body = {"connection_id": connection_id, "schema": "demo_sales", "sql": DEMO}
    created = api.post("/sql/links", json=body)
    assert created.status_code == 201
    link = data(created)
    assert len(link["key"]) == 22 and link["url"] == f"/app/sqllab?link={link['key']}"
    opened = data(api.get(f"/sql/links/{link['key']}"))
    assert opened == {
        "connection_id": connection_id,
        "connection_name": "demo sales",
        "schema": "demo_sales",
        "sql": DEMO,
    }

    assert signed_in(org_b).get(f"/sql/links/{link['key']}").status_code == 404
    set_metadata(connection_id, expose_in_sqllab=False)
    hidden = api.get(f"/sql/links/{link['key']}")
    assert hidden.status_code == 403
    assert error(hidden)["message"] == "You don't have access to this source."


# --- Databases (the test Postgres) ---------------------------------------------------------------------------------


def test_postgres_values_come_back_as_the_plan_describes(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    job = run(
        api,
        connection_id,
        "SELECT TIMESTAMPTZ '2025-12-01 00:00:00+00' AT TIME ZONE 'UTC' AT TIME ZONE 'UTC' AS at, "
        "116798.05::numeric AS amount, 5::numeric AS units, DATE '2025-12-01' AS day, NULL::int AS nothing, "
        "true AS flag, 'x'::bytea AS raw, 1 AS n, 2 AS n",
    )
    assert job["status"] == "succeeded", job
    row = results(api, job["id"])["rows"][0]
    assert row["at"].startswith("2025-12-01T") and row["at"][19:] in ("+00:00", "")
    assert (row["amount"], row["units"], row["day"], row["nothing"], row["flag"]) == (
        116798.05,
        5,
        "2025-12-01",
        None,
        True,
    )
    assert row["raw"] == "<binary 1 bytes>"
    assert (row["n"], row["n_1"]) == (1, 2)
    types = {c["name"]: c["type"] for c in job["columns"]}
    assert types["amount"] == "float64" and types["day"] == "object" and types["flag"] == "bool"
    assert types["at"].startswith("datetime64[ns")


def test_postgres_timestamps_with_a_zone_keep_the_offset(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    job = run(api, connection_id, "SELECT TIMESTAMPTZ '2025-12-01 00:00:00+00' AS at")
    row = results(api, job["id"])["rows"][0]
    assert row["at"].endswith("+00:00")
    assert job["columns"] == [{"name": "at", "type": "datetime64[ns, UTC]"}]


def test_a_long_postgres_query_can_be_stopped(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    queued = data(submit(api, connection_id, "SELECT pg_sleep(30)"))
    wait_for_status(api, queued["id"], "running")
    time.sleep(0.3)
    assert active_sleeps(30) == 1
    early = api.get(f"/jobs/{queued['id']}/results")
    assert (early.status_code, error(early)["code"]) == (409, "job_not_finished")

    stopped = data(api.post(f"/jobs/{queued['id']}/cancel"))
    assert (stopped["status"], stopped["done"], stopped["cancel_requested"]) == ("cancelled", True, True)
    deadline = time.monotonic() + 2
    while active_sleeps(30):
        assert time.monotonic() < deadline, "the statement was still running 2 s after Stop"
        time.sleep(0.1)
    assert data(api.get("/query-history"))[0]["status"] == "stopped"
    # Stopping again changes nothing.
    assert data(api.post(f"/jobs/{queued['id']}/cancel"))["status"] == "cancelled"


def test_the_workspace_statement_timeout_stops_a_query(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    set_guardrail(api, "query_timeout_seconds", "2")
    job = run(api, connection_id, "SELECT pg_sleep(5)")
    assert job["status"] == "failed"
    assert job["error"] == "The query ran longer than the workspace's limit of 2 seconds and was stopped."
    assert data(api.get("/query-history"))[0]["status"] == "failed"


def test_paging_and_the_workspace_row_limit(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    sql = "SELECT g FROM generate_series(1, 1200) AS g ORDER BY g"
    pages = [run(api, connection_id, sql, offset=offset, record_history=False) for offset in (0, 500, 1000)]
    assert [(p["row_count"], p["has_more"], p["limited_by_workspace"]) for p in pages] == [
        (500, True, False),
        (500, True, False),
        (200, False, False),
    ]
    assert results(api, pages[1]["id"])["rows"][0] == {"g": 501}

    set_guardrail(api, "max_rows_enabled", "true")
    set_guardrail(api, "max_rows", "700")
    first = run(api, connection_id, sql, record_history=False)
    assert (first["row_count"], first["has_more"], first["limited_by_workspace"]) == (500, True, False)
    second = run(api, connection_id, sql, offset=500, record_history=False)
    assert (second["row_count"], second["has_more"], second["limited_by_workspace"]) == (200, False, True)


def test_postgres_explain_database_errors_and_schema(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    plan = data(
        api.post("/sql/explain", json={"connection_id": connection_id, "sql": "SELECT * FROM generate_series(1, 10)"})
    )["plan"]
    assert "Function Scan" in plan and "cost=" in plan

    failed = run(api, connection_id, "SELECT 1 / 0")
    assert failed["status"] == "failed"
    assert "division by zero" in failed["error"]
    assert data(api.get("/query-history"))[0]["error_message"] == failed["error"]

    # The selected schema is where unqualified names resolve.
    found = run(api, connection_id, "SELECT count(*) AS n FROM tables", schema="information_schema")
    assert found["status"] == "succeeded", found
    assert results(api, found["id"])["rows"][0]["n"] > 0
    assert data(api.get("/query-history"))[0]["schema_name"] == "information_schema"


def test_too_many_running_queries(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    started = [data(submit(api, connection_id, f"SELECT pg_sleep(20) AS s{i}"))["id"] for i in range(3)]
    fourth = submit(api, connection_id, "SELECT 1")
    assert fourth.status_code == 429
    assert error(fourth)["message"] == "You have 3 queries running. Wait for one to finish or stop it."
    for job_id in started:
        api.post(f"/jobs/{job_id}/cancel")
    assert submit(api, connection_id, "SELECT 1").status_code == 202


# --- The backstop and housekeeping ---------------------------------------------------------------------------------


def test_a_job_past_its_limit_is_closed_off_when_polled(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    with platform_session() as db:
        db.add(QueryJob(id="q_" + "0" * 32, organization_id=org_a.id, user_id=org_a.admin.id, kind="query",
                        status="running", connection_id=connection_id, sql_text="SELECT 1",
                        started_at=jobs.clock.now() - timedelta(seconds=60)))  # fmt: skip
        db.commit()
    job = data(api.get("/jobs/q_" + "0" * 32))
    assert job["status"] == "failed"
    assert job["error"] == runner.timeout_message(30)


def test_cleanup_and_retention(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    run(api, connection_id, "SELECT 1")
    with platform_session() as db:
        old = jobs.clock.now() - timedelta(days=100)
        db.execute(text("UPDATE query_jobs SET created_at = :old"), {"old": old})
        db.execute(text("UPDATE query_history SET created_at = :old"), {"old": old})
        db.commit()
    assert jobs.cleanup() == 1
    assert jobs.retention() == 1
    with platform_session() as db:
        assert db.scalar(select(func.count()).select_from(QueryHistory)) == 0
