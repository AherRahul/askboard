"""Datasets (plan 03 sections 4 and 6, Tests).

Uploaded "demo sales" (648 rows) is the trial's data; the Postgres tests read a small schema made in the
test database itself. Imports run in a thread of the test process (`DV_JOBS_RUNNER=thread`).
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text

from app.config import get_settings
from app.core.redis import get_redis
from app.datasets import imports, service, source, sync
from app.db import get_engine, platform_session
from app.models import Dataset, DatasetImport
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_connection_tests import pg_form
from tests.test_sqllab import DEMO, upload_demo

DETAIL_KEYS = {
    "id",
    "name",
    "description",
    "connection_id",
    "database_id",
    "connection_name",
    "connection_status",
    "source_type",
    "schema_name",
    "table_name",
    "sql_text",
    "query_mode",
    "refresh_schedule",
    "schedule",
    "last_refreshed_at",
    "cache_timeout",
    "column_count",
    "charts_count",
    "created_at",
    "created_by",
    "updated_at",
    "import_status",
    "import_error",
    "imported_at",
    "imported_row_count",
    "imported_bytes",
    "import_schema_drift",
    "import_incremental_key",
    "import_key_columns",
    "import_partition_column",
    "default_url",
    "autocomplete_filters",
    "autocomplete_query_predicate",
    "hours_offset",
    "template_params",
    "normalize_columns",
    "always_filter_main_datetime",
    "next_refresh_at",
    "incremental_key",
    "key_columns",
    "extra_json",
    "columns",
    "metrics",
    "relationships",
    "latest_import",
    "updated_by",
    "freshness",
    "workspace_freshness_seconds",
    "import_id",
}
SYNC_KEYS = {
    "dry_run",
    "added",
    "removed",
    "type_changed",
    "used_by_charts",
    "calculated_columns",
    "security_policies",
    "dashboards",
    "breaking",
}


def sql_body(connection_id: int, **extra: Any) -> dict[str, Any]:
    """The request SQL Lab's Save Dataset sends (6.3)."""
    body = {
        "name": "Revenue by region and category",
        "description": "Demo sales: revenue totals and day counts by region and product category.",
        "connection_id": connection_id,
        "source_type": "sql",
        "schema_name": "demo_sales",
        "table_name": None,
        "sql_text": DEMO,
        "query_mode": "direct_query",
        "cache_timeout": 0,
    }
    body.update(extra)
    return body


def create(api: Api, body: dict[str, Any]) -> dict[str, Any]:
    response = api.post("/datasets", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def wait_import(api: Api, dataset_id: int, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        detail = data(api.get(f"/datasets/{dataset_id}"))
        if detail["import_status"] in ("succeeded", "failed"):
            return dict(detail)
        assert time.monotonic() < deadline, detail
        time.sleep(0.1)


@pytest.fixture
def private_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)


@pytest.fixture
def warehouse() -> Iterator[None]:
    """A `ds_src` schema in the test database: orders (120,000 rows) and a small sales table."""
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS ds_src CASCADE"))
        conn.execute(text("CREATE SCHEMA ds_src"))
        conn.execute(
            text(
                "CREATE TABLE ds_src.orders AS SELECT g AS id, (g % 7) AS store, "
                "timestamp '2026-01-01' + (g || ' minutes')::interval AS updated_at, (g % 100)::float AS amount "
                "FROM generate_series(1, 120000) AS g"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE ds_src.sales (region text, quantity int, returned_qty int, revenue float, days int); "
                "INSERT INTO ds_src.sales VALUES ('Europe', 10, 1, 100.0, 3), ('Asia', 30, 2, 300.5, 4), "
                "('Africa', 0, 0, 0, 5)"
            )
        )
    yield
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS ds_src CASCADE"))


@pytest.fixture
def pg(org_a: Org, private_allowed: None, warehouse: None) -> tuple[Api, int]:
    api = signed_in(org_a)
    response = api.post("/connections", json=pg_form())
    assert response.status_code == 201, response.text
    return api, int(data(response)["id"])


# --- Create from SQL Lab -------------------------------------------------------------------------------------------


def test_save_dataset_from_sql_lab_reply(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    created = create(api, sql_body(connection_id))
    assert set(created) >= DETAIL_KEYS
    assert created["column_count"] == 4 and created["import_id"] is None
    assert (created["database_id"], created["connection_name"]) == (connection_id, "demo sales")
    assert created["sql_text"] == DEMO
    assert created["schedule"] == {
        "type": "manual",
        "every": None,
        "unit": None,
        "time": None,
        "expression": None,
        "timezone": "UTC",
    }
    assert created["freshness"] == {"seconds": 0, "source": "dataset", "label": "Always fresh"}
    assert created["charts_count"] == 0 and created["latest_import"] is None

    columns = data(api.get(f"/datasets/{created['id']}/columns"))
    assert [(c["column_name"], c["data_type"], c["is_dimension"]) for c in columns] == [
        ("category", "object", True),
        ("days", "int64", False),
        ("region", "object", True),
        ("revenue", "float64", False),
    ]
    assert all(c["is_filterable"] and not c["is_temporal"] and not c["is_categorical"] for c in columns)
    assert all(c["source_data_type"] == c["data_type"] and c["protected_by"] == [] for c in columns)

    report = data(
        api.post(f"/datasets/{created['id']}/columns/sync", json={"dry_run": False, "confirm_breaking": False})
    )
    assert set(report) >= SYNC_KEYS
    assert report["breaking"] is False and report["applied"] is True
    assert all(report[key] == [] for key in SYNC_KEYS - {"dry_run", "breaking"})

    assert data(api.get("/datasets/stats")) == {"total": 1, "table": 0, "sql": 1, "import": 0}
    listed = api.get("/datasets?page=1&page_size=10&sort=-updated_at")
    assert listed.json()["meta"] == {"page": 1, "page_size": 10, "total": 1}
    assert data(listed)[0]["name"] == "Revenue by region and category"
    assert data(api.get("/datasets?q=SAL&page_size=5"))[0]["id"] == created["id"]  # matches the description
    assert data(api.get("/datasets?source_type=table")) == []


def test_names_are_unique_per_workspace_ignoring_case(org_a: Org, org_b: Org) -> None:
    a, b = signed_in(org_a), signed_in(org_b)
    create(a, sql_body(upload_demo(a)))
    taken = a.post("/datasets", json=sql_body(upload_demo(a, "demo two"), name="  REVENUE by region and category "))
    assert taken.status_code == 409
    assert error(taken)["code"] == "name_taken" and error(taken)["message"] == service.NAME_TAKEN
    create(b, sql_body(upload_demo(b)))  # another workspace may use the same name


def test_only_queries_that_return_rows_are_datasets(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    for sql in ("DELETE FROM demo_sales", "SHOW TABLES", "DESCRIBE demo_sales"):
        response = api.post("/datasets", json=sql_body(connection_id, sql_text=sql))
        assert response.status_code == 400, sql
        assert error(response)["code"] in ("invalid_query", "statement_not_allowed"), sql
    created = create(api, sql_body(connection_id, sql_text="SELECT region FROM demo_sales;  \n"))
    assert created["sql_text"] == "SELECT region FROM demo_sales"
    broken = api.post("/datasets", json=sql_body(connection_id, name="x", sql_text="SELECT nope FROM demo_sales"))
    assert broken.status_code == 400 and error(broken)["code"] == "query_failed"


def test_the_source_wrapper_and_freshness(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    created = create(api, sql_body(connection_id))
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        dataset = db.get(Dataset, created["id"])
        assert dataset is not None
        reader = source.reader(db, dataset)
        assert reader.sql_for("*", 501) == f"SELECT * FROM ({DEMO}\n) AS __source_sub LIMIT 501"
        assert reader.engine == "source"

    inherit = create(api, sql_body(connection_id, name="Inherit", cache_timeout=None))
    assert inherit["freshness"] == {
        "seconds": 300,
        "source": "workspace",
        "label": "workspace default (Standard, 5 min)",
    }
    assert inherit["workspace_freshness_seconds"] == 300


def test_validate_reads_columns_or_reports_the_parse_error(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    ok_ = data(api.post("/datasets/validate", json={"connection_id": connection_id, "sql_text": DEMO}))
    assert ok_["valid"] is True and ok_["suggested_name"] == "demo_sales"
    assert [c["name"] for c in ok_["columns"]] == ["region", "category", "revenue", "days"]
    bad = data(api.post("/datasets/validate", json={"connection_id": connection_id, "sql_text": "SELECT FROM WHERE"}))
    assert bad["valid"] is False and bad["error"]["code"] == "invalid_query"
    table = data(
        api.post(
            "/datasets/validate",
            json={
                "connection_id": connection_id,
                "schema_name": "demo_sales",
                "table_name": "demo_sales",
                "import_incremental_key": "nope",
            },
        )
    )
    assert table["valid"] is False and table["error"]["fields"] == {"import_incremental_key": service.NOT_A_COLUMN}


# --- Table datasets, preview, calculated columns and metrics ---------------------------------------------------------


def test_table_dataset_preview_and_calculated_column(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    created = create(
        api,
        {
            "name": "Sales",
            "connection_id": connection_id,
            "source_type": "table",
            "schema_name": "ds_src",
            "table_name": "sales",
        },
    )
    assert created["freshness"]["source"] == "workspace"
    columns = data(api.get(f"/datasets/{created['id']}/columns"))
    by_name = {c["column_name"]: c for c in columns}
    assert by_name["quantity"]["data_type"] == "int64" and by_name["quantity"]["source_data_type"] == "INTEGER"
    assert by_name["revenue"]["data_type"] == "float64"

    added = api.post(
        f"/datasets/{created['id']}/columns", json={"label": "Gross margin", "expression": "[revenue] - [days]"}
    )
    assert added.status_code == 201, added.text
    column = data(added)
    assert (column["column_name"], column["is_calculated"], column["data_type"]) == ("gross_margin", True, "float64")
    assert column["label"] == "Gross margin" and column["expression"] == "[revenue] - [days]"

    unknown = api.post(f"/datasets/{created['id']}/columns", json={"label": "Bad", "expression": "[cost] * 2"})
    assert unknown.status_code == 400 and error(unknown)["code"] == "invalid_formula"
    assert error(unknown)["message"].startswith("Unknown column [cost]. Columns: days, gross_margin, quantity")
    aggregate = api.post(f"/datasets/{created['id']}/columns", json={"label": "Total", "expression": "SUM([revenue])"})
    assert error(aggregate)["message"] == "Use a metric for totals and averages."
    clash = api.post(f"/datasets/{created['id']}/columns", json={"label": "gross margin", "expression": "1"})
    assert clash.status_code == 409

    preview = data(api.get(f"/datasets/{created['id']}/preview?limit=2"))
    assert [c["name"] for c in preview["columns"]] == [
        "region",
        "quantity",
        "returned_qty",
        "revenue",
        "days",
        "gross_margin",
    ]
    assert preview["rows"][0] == ["Europe", 10, 1, 100.0, 3, 97.0]
    assert (preview["row_count"], preview["has_more"], preview["engine"]) == (2, True, "source")

    api.patch(f"/datasets/{created['id']}", json={"extra_json": {"preview_row_limit": 1}})
    assert data(api.get(f"/datasets/{created['id']}/preview?limit=50"))["row_count"] == 1
    history = data(api.get("/query-history"))
    assert history and history[0]["source"] == "dataset_preview"


def test_metrics_return_rate_and_keys(pg: tuple[Api, int], org_a: Org) -> None:
    api, connection_id = pg
    created = create(
        api,
        {
            "name": "Sales",
            "connection_id": connection_id,
            "source_type": "table",
            "schema_name": "ds_src",
            "table_name": "sales",
        },
    )
    dataset_id = created["id"]
    first = api.post(
        f"/datasets/{dataset_id}/metrics",
        json={"metric_name": "new_metric", "label": "COUNT(*)", "expression": "COUNT(*)"},
    )
    assert first.status_code == 201 and data(first)["metric_name"] == "new_metric"
    assert data(first)["metric_type"] == "custom" and data(first)["is_active"] is True
    second = api.post(
        f"/datasets/{dataset_id}/metrics",
        json={"metric_name": "new_metric", "label": "COUNT(*)", "expression": "COUNT(*)"},
    )
    assert data(second)["metric_name"] == "new_metric_2"

    bad_key = api.patch(f"/datasets/{dataset_id}/metrics/{data(first)['id']}", json={"metric_name": "Return Rate"})
    assert bad_key.status_code == 400 and error(bad_key)["message"] == service.KEY_RULE
    taken = api.patch(f"/datasets/{dataset_id}/metrics/{data(first)['id']}", json={"metric_name": "new_metric_2"})
    assert taken.status_code == 409 and error(taken)["message"] == service.KEY_TAKEN
    no_aggregate = api.patch(f"/datasets/{dataset_id}/metrics/{data(first)['id']}", json={"expression": "[quantity]"})
    assert no_aggregate.status_code == 400 and "add something up" in error(no_aggregate)["message"]

    updated = api.patch(
        f"/datasets/{dataset_id}/metrics/{data(first)['id']}",
        json={
            "metric_name": "return_rate",
            "label": "Return rate",
            "expression": "DIVIDE(SUM([returned_qty]), SUM([quantity]))",
        },
    )
    assert updated.status_code == 200, updated.text
    assert [m["metric_name"] for m in data(api.get(f"/datasets/{dataset_id}/metrics"))] == [
        "return_rate",
        "new_metric_2",
    ]

    # The OVERVIEW done-when: the metric works through the reader charts use.
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        dataset = db.get(Dataset, dataset_id)
        assert dataset is not None
        reader = source.reader(db, dataset)
        metric_sql = service.check_metric(db, dataset, "DIVIDE(SUM([returned_qty]), SUM([quantity]))")
        fetched = reader.run(reader.sql_for(f'{metric_sql} AS "return_rate"', 501), max_rows=501, timeout_s=10)
    assert fetched.rows[0][0] == pytest.approx(3 / 40)

    deleted = api.delete(f"/datasets/{dataset_id}/metrics/{data(second)['id']}")
    assert data(deleted) == {"id": data(second)["id"], "deleted": True}


# --- Sync and breaking changes ----------------------------------------------------------------------------------------


def test_source_changes_check_for_breaking_changes(pg: tuple[Api, int], monkeypatch: pytest.MonkeyPatch) -> None:
    api, connection_id = pg
    created = create(
        api,
        {
            "name": "Sales SQL",
            "connection_id": connection_id,
            "source_type": "sql",
            "schema_name": "ds_src",
            "sql_text": "SELECT region, quantity, revenue, days FROM ds_src.sales",
        },
    )
    dataset_id = created["id"]
    region = next(c for c in data(api.get(f"/datasets/{dataset_id}/columns")) if c["column_name"] == "region")
    api.patch(f"/datasets/{dataset_id}/columns/{region['id']}", json={"label": "Region", "description": "Sales region"})

    # A chart uses `days` (phase 04 registers the real finder; this stands in for it).
    chart = {"id": 92, "name": "Untitled Bar", "columns": ["days"]}
    monkeypatch.setitem(sync.FINDERS, "charts", [lambda _db, ds: [chart] if ds == dataset_id else []])
    monkeypatch.setitem(
        sync.FINDERS,
        "dashboards",
        [lambda _db, ds: [{"id": 15, "name": "Untitled Dashboard", "charts": ["Untitled Bar"], "chart_ids": [92]}]],
    )

    dropped = "SELECT region, quantity, revenue FROM ds_src.sales"
    response = api.patch(f"/datasets/{dataset_id}", json={"sql_text": dropped})
    assert response.status_code == 409
    failure = error(response)
    assert (failure["code"], failure["message"]) == ("breaking_change", "This change would break 1 chart.")
    assert failure["details"]["removed"] == [{"column_name": "days", "data_type": "int64"}]
    assert failure["details"]["used_by_charts"] == [{"id": 92, "name": "Untitled Bar", "columns": ["days"]}]
    assert failure["details"]["dashboards"] == [{"id": 15, "name": "Untitled Dashboard"}]
    assert data(api.get(f"/datasets/{dataset_id}"))["sql_text"].endswith("FROM ds_src.sales")  # nothing saved
    assert "days" in {c["column_name"] for c in data(api.get(f"/datasets/{dataset_id}/columns"))}

    saved = api.patch(f"/datasets/{dataset_id}", json={"sql_text": dropped, "confirm_breaking": True})
    assert saved.status_code == 200, saved.text
    assert data(saved)["sync"]["applied"] is True and data(saved)["version"] == 2
    columns = {c["column_name"]: c for c in data(api.get(f"/datasets/{dataset_id}/columns"))}
    assert "days" not in columns
    assert (columns["region"]["label"], columns["region"]["description"]) == ("Region", "Sales region")

    # An unused removal is applied at once; int64 to float64 is not a breaking change.
    monkeypatch.setitem(sync.FINDERS, "charts", [])
    monkeypatch.setitem(sync.FINDERS, "dashboards", [])
    quiet = api.patch(
        f"/datasets/{dataset_id}", json={"sql_text": "SELECT region, quantity::float AS quantity FROM ds_src.sales"}
    )
    assert quiet.status_code == 200, quiet.text
    report = data(quiet)["sync"]
    assert report["removed"] == [{"column_name": "revenue", "data_type": "float64"}]
    assert report["type_changed"] == [] and report["breaking"] is False
    columns = {c["column_name"]: c for c in data(api.get(f"/datasets/{dataset_id}/columns"))}
    assert columns["quantity"]["data_type"] == "float64" and columns["region"]["description"] == "Sales region"


def test_a_formula_using_a_removed_column_makes_the_change_breaking(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    created = create(
        api,
        {
            "name": "Sales SQL",
            "connection_id": connection_id,
            "source_type": "sql",
            "schema_name": "ds_src",
            "sql_text": "SELECT region, quantity, returned_qty FROM ds_src.sales",
        },
    )
    dataset_id = created["id"]
    api.post(
        f"/datasets/{dataset_id}/metrics",
        json={
            "metric_name": "return_rate",
            "label": "Return rate",
            "expression": "DIVIDE(SUM([returned_qty]), SUM([quantity]))",
        },
    )
    response = api.patch(f"/datasets/{dataset_id}", json={"sql_text": "SELECT region, quantity FROM ds_src.sales"})
    assert response.status_code == 409
    assert error(response)["details"]["calculated_columns"] == [
        {"id": 1, "name": "Return rate", "kind": "metric", "columns": ["returned_qty"]}
    ]
    dry = data(api.post(f"/datasets/{dataset_id}/columns/sync", json={"dry_run": True}))
    assert dry["added"] == [] and dry["breaking"] is False and dry["applied"] is False


# --- Imports ---------------------------------------------------------------------------------------------------------


def test_full_incremental_and_failed_imports(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    created = create(
        api,
        {
            "name": "Orders",
            "connection_id": connection_id,
            "source_type": "table",
            "schema_name": "ds_src",
            "table_name": "orders",
            "query_mode": "import",
            "refresh_schedule": "manual",
            "import_incremental_key": "id",
        },
    )
    assert created["import_id"] is not None and created["import_status"] == "queued"
    dataset_id = created["id"]
    done = wait_import(api, dataset_id)
    assert done["import_status"] == "succeeded", done["import_error"]
    assert done["imported_row_count"] == 120_000 and done["imported_bytes"] > 0
    first = done["latest_import"]
    assert (first["strategy"], first["row_count"], first["trigger"]) == ("full", 120_000, "create")
    with platform_session() as db:
        row = db.get(DatasetImport, first["id"])
        assert row is not None and len(row.parts) == 3  # 50,000-row batches
        assert all((Path(get_settings().storage_root) / row.storage_path / p["path"]).exists() for p in row.parts)

    preview = data(api.get(f"/datasets/{dataset_id}/preview?limit=5"))
    assert preview["engine"] == "duckdb" and preview["has_more"] is True

    # Incremental: only rows past the high-water mark are read.
    with get_engine().begin() as conn:
        conn.execute(text("INSERT INTO ds_src.orders SELECT g, 1, now(), 5 FROM generate_series(120001, 120010) g"))
    started = api.post(f"/datasets/{dataset_id}/refresh", json={"strategy": "auto"})
    assert started.status_code == 202 and data(started)["status"] == "queued"
    again = wait_import(api, dataset_id)
    assert again["imported_row_count"] == 120_010
    assert (again["latest_import"]["strategy"], again["latest_import"]["rows_added"]) == ("incremental", 10)

    # One import at a time.
    get_redis().set(imports.lock_key(dataset_id), "999")
    busy = api.post(f"/datasets/{dataset_id}/refresh", json={})
    assert busy.status_code == 409 and error(busy)["code"] == "import_running"
    get_redis().delete(imports.lock_key(dataset_id))

    # A failed import keeps the previous snapshot in use.
    with get_engine().begin() as conn:
        conn.execute(text("ALTER TABLE ds_src.orders RENAME TO orders_gone"))
    api.post(f"/datasets/{dataset_id}/refresh", json={"strategy": "full"})
    failed = wait_import(api, dataset_id)
    assert failed["import_status"] == "failed" and failed["import_error"]
    assert failed["imported_row_count"] == 120_010
    assert data(api.get(f"/datasets/{dataset_id}/preview?limit=5"))["row_count"] == 5
    listed = api.get(f"/datasets/{dataset_id}/imports")
    assert [i["status"] for i in data(listed)] == ["failed", "succeeded", "succeeded"]


def test_merge_and_partition_imports(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE ds_src.stock AS SELECT g AS sku, g * 10 AS qty, g AS version, "
                "date '2026-01-01' + (g % 3) AS day FROM generate_series(1, 5) g"
            )
        )
    created = create(
        api,
        {
            "name": "Stock",
            "connection_id": connection_id,
            "source_type": "table",
            "schema_name": "ds_src",
            "table_name": "stock",
            "query_mode": "import",
            "import_incremental_key": "version",
            "import_key_columns": ["sku"],
            "import_partition_column": "day",
        },
    )
    done = wait_import(api, created["id"])
    assert done["import_status"] == "succeeded", done["import_error"]
    with platform_session() as db:
        row = db.get(DatasetImport, done["latest_import"]["id"])
        assert row is not None
        assert sorted({p["path"].split("/")[0] for p in row.parts}) == [
            "day=2026-01-01",
            "day=2026-01-02",
            "day=2026-01-03",
        ]

    with get_engine().begin() as conn:  # sku 2 changes, sku 6 is new
        conn.execute(text("UPDATE ds_src.stock SET qty = 999, version = 10 WHERE sku = 2"))
        conn.execute(text("INSERT INTO ds_src.stock VALUES (6, 60, 11, date '2026-01-02')"))
    api.post(f"/datasets/{created['id']}/refresh", json={})
    merged = wait_import(api, created["id"])
    assert merged["import_status"] == "succeeded", merged["import_error"]
    assert merged["latest_import"]["strategy"] == "merge" and merged["imported_row_count"] == 6
    preview = data(api.get(f"/datasets/{created['id']}/preview?limit=100&refresh=true"))
    names = [c["name"] for c in preview["columns"]]
    rows = {r[names.index("sku")]: r[names.index("qty")] for r in preview["rows"]}
    assert rows == {1: 10, 2: 999, 3: 30, 4: 40, 5: 50, 6: 60}


def test_scheduled_imports(pg: tuple[Api, int]) -> None:
    after = datetime(2026, 3, 10, 15, 30, tzinfo=UTC)
    assert imports.next_run("daily", {"time": "02:00", "timezone": "UTC"}, after) == datetime(
        2026, 3, 11, 2, 0, tzinfo=UTC
    )
    assert imports.next_run("daily", {"timezone": "Asia/Kolkata"}, after) == datetime(2026, 3, 10, 20, 30, tzinfo=UTC)
    assert imports.next_run("hourly", {}, after) == datetime(2026, 3, 10, 16, 0, tzinfo=UTC)
    assert imports.next_run("weekly", {"every": 1, "time": "09:00"}, after) == datetime(2026, 3, 16, 9, 0, tzinfo=UTC)
    assert imports.next_run("manual", {}, after) is None

    api, connection_id = pg
    created = create(
        api,
        {
            "name": "Sales",
            "connection_id": connection_id,
            "source_type": "table",
            "schema_name": "ds_src",
            "table_name": "sales",
            "query_mode": "import",
            "refresh_schedule": "daily",
        },
    )
    assert created["next_refresh_at"] is not None and created["schedule"]["time"] == "02:00"
    wait_import(api, created["id"])
    with platform_session() as db:
        dataset = db.get(Dataset, created["id"])
        assert dataset is not None
        dataset.next_refresh_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert imports.schedule_tick() == 1
    time.sleep(0.2)
    done = wait_import(api, created["id"])
    assert done["latest_import"]["trigger"] == "schedule"
    assert datetime.fromisoformat(done["next_refresh_at"].replace("Z", "+00:00")) > datetime.now(UTC)


# --- Dependencies, delete, permissions -------------------------------------------------------------------------------


def test_dependencies_and_delete(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    created = create(api, sql_body(connection_id))
    dataset_id = created["id"]
    free = data(api.get(f"/datasets/{dataset_id}/dependencies"))
    assert (free["can_delete"], free["can_delete_with_force"], free["can_delete_with_cascade"]) == (True, False, False)
    assert free["charts"] == {"count": 0, "items": []}

    deleted_charts: list[int] = []
    monkeypatch.setitem(sync.FINDERS, "charts", [lambda _db, _ds: [{"id": 92, "name": "Untitled Bar", "columns": []}]])
    monkeypatch.setitem(
        sync.FINDERS,
        "dashboards",
        [lambda _db, _ds: [{"id": 15, "name": "Untitled Dashboard", "charts": [{"id": 92, "name": "Untitled Bar"}]}]],
    )
    monkeypatch.setattr(service, "CASCADE_HOOKS", [lambda _db, ds: deleted_charts.append(ds) or 1])
    used = data(api.get(f"/datasets/{dataset_id}/dependencies"))
    assert (used["can_delete"], used["can_delete_with_force"], used["can_delete_with_cascade"]) == (False, False, True)
    assert used["dashboards"]["items"] == [
        {"id": 15, "name": "Untitled Dashboard", "charts": [{"id": 92, "name": "Untitled Bar"}]}
    ]

    blocked = api.delete(f"/datasets/{dataset_id}")
    assert blocked.status_code == 409 and error(blocked)["code"] == "dataset_in_use"
    gone = api.delete(f"/datasets/{dataset_id}?cascade=true")
    assert data(gone) == {"id": dataset_id, "deleted": True, "charts_deleted": 1}
    assert deleted_charts == [dataset_id]
    assert api.get(f"/datasets/{dataset_id}").status_code == 404
    # The connection's dataset count follows.
    assert data(api.get(f"/connections/{connection_id}"))["datasets_count"] == 0


def test_permissions_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    created = create(admin, sql_body(upload_demo(admin)))
    member = signed_in(org_a, "member")
    for method, path in (
        ("POST", "/datasets"),
        ("PATCH", f"/datasets/{created['id']}"),
        ("DELETE", f"/datasets/{created['id']}"),
        ("POST", f"/datasets/{created['id']}/metrics"),
        ("POST", f"/datasets/{created['id']}/refresh"),
    ):
        response = member.request(method, path, json={} if method != "DELETE" else None)
        assert response.status_code == 403, f"{method} {path}"
    other = signed_in(org_b)
    for path in ("", "/columns", "/metrics", "/preview", "/dependencies"):
        assert other.get(f"/datasets/{created['id']}{path}").status_code == 404, path
