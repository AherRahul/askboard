"""File uploads become Parquet tables queried with DuckDB (plan 01 sections 4.10 and 6.4, 6.13 to 6.15), and
their date columns become temporal dataset columns (plan 03 section 4.4)."""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import httpx
import pandas as pd
import pytest

from app.config import get_settings
from app.connections import duck, files
from app.connections.config import StoredTable
from app.datasets import columns as cols
from app.db import get_engine
from tests.conftest import Api, Org, data, error, signed_in

ROWS = [
    {"id": 1, "region": "North", "category": "Tea", "sold_on": "2026-01-05", "revenue": 120.5},
    {"id": 2, "region": "South", "category": "Coffee", "sold_on": "2026-01-06", "revenue": 98.0},
    {"id": 3, "region": "East", "category": "Tea", "sold_on": "2026-01-07", "revenue": 75.25},
]
CSV = "id,region,category,sold_on,revenue\n" + "".join(
    f"{r['id']},{r['region']},{r['category']},{r['sold_on']},{r['revenue']}\n" for r in ROWS
)


def upload(api: Api, db_type: str, file_name: str, body: bytes, name: str = "demo sales") -> httpx.Response:
    return api.post(
        "/connections/upload",
        data={"name": name, "db_type": db_type},
        files={"file": (file_name, body, "application/octet-stream")},
    )


def columns_of(api: Api, created: dict[str, Any], table: str | None = None) -> list[tuple[str, str]]:
    schema = created["metadata_json"]["table_name"]
    table = table or schema
    reply = data(api.get(f"/connections/{created['id']}/columns?schema={schema}&table={table}"))
    return [(c["name"], c["type"]) for c in reply]


def test_csv_upload_replies(org_a: Org) -> None:
    api = signed_in(org_a)
    response = upload(api, "csv", "sales.csv", CSV.encode())
    assert response.status_code == 201, response.text
    created = data(response)
    assert created["db_type"] == "csv" and created["engine"] == "csv"
    assert created["file_name"] == "sales.csv" and created["database_name"] == "sales.csv"
    assert created["metadata_json"]["table_name"] == "demo_sales"
    assert created["extra_json"]["source_filename"] == "sales.csv"
    assert created["status"] == "untested" and created["has_password"] is False

    schemas = api.get(f"/connections/{created['id']}/schemas").json()
    assert schemas == {"success": True, "data": ["demo_sales"], "meta": {"default_schema": "demo_sales"}}
    assert data(api.get(f"/connections/{created['id']}/tables?schema=demo_sales")) == [
        {"name": "demo_sales", "type": "table"}
    ]
    columns = data(api.get(f"/connections/{created['id']}/columns?schema=demo_sales&table=demo_sales"))
    assert columns[0] == {
        "name": "id",
        "type": "BIGINT",
        "nullable": True,
        "primary_key": False,
        "foreign_key": False,
        "default": None,
    }
    assert [(c["name"], c["type"]) for c in columns] == [
        ("id", "BIGINT"),
        ("region", "VARCHAR"),
        ("category", "VARCHAR"),
        ("sold_on", "DATE"),
        ("revenue", "DOUBLE"),
    ]

    tested = data(api.post(f"/connections/{created['id']}/test"))
    assert tested["ok"] is True
    assert tested["message"] == "Read 3 rows and 5 columns from sales.csv."
    assert tested["connection"]["status"] == "connected"
    assert tested["connection"]["last_test_status"] == "success"


@pytest.mark.parametrize(
    ("label", "body"),
    [
        ("tab separated", CSV.replace(",", "\t").encode()),
        ("UTF-8 with BOM", b"\xef\xbb\xbf" + CSV.encode()),
        ("UTF-16", CSV.encode("utf-16")),
        ("Windows cp1252", CSV.replace("North", "Nörth").encode("cp1252")),
    ],
)
def test_csv_encodings_and_separators(org_a: Org, label: str, body: bytes) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "csv", "sales.csv", body))
    assert [n for n, _ in columns_of(api, created)] == ["id", "region", "category", "sold_on", "revenue"], label
    assert created["tables"][0]["row_count"] == 3


def test_cp1252_text_reads_back_correctly(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "csv", "sales.csv", CSV.replace("North", "Nörth").encode("cp1252")))
    path = Path(get_settings().storage_root) / f"org_{org_a.id}/connections/{created['id']}/demo_sales.parquet"
    with duck.open_files([StoredTable("demo_sales", path)]) as con:
        assert con.execute("SELECT region FROM demo_sales ORDER BY id LIMIT 1").fetchone() == ("Nörth",)


def test_json_array_and_json_lines(org_a: Org) -> None:
    api = signed_in(org_a)
    array = data(upload(api, "json", "sales.json", json.dumps(ROWS).encode(), name="array"))
    lines = data(upload(api, "json", "sales.jsonl", "\n".join(json.dumps(r) for r in ROWS).encode(), name="lines"))
    for created in (array, lines):
        assert created["tables"][0]["row_count"] == 3
        assert [n for n, _ in columns_of(api, created)] == ["id", "region", "category", "sold_on", "revenue"]


TARGETS = [{"region": "North", "target": 100}]


def workbook(*sheets: tuple[str, list[dict[str, Any]]]) -> bytes:
    """An .xlsx file with these sheets, in this order; an empty row list makes an empty sheet."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet, rows in sheets:
            pd.DataFrame(rows).to_excel(writer, sheet_name=sheet, index=False)
    return buffer.getvalue()


def replace(api: Api, connection_id: int, file_name: str, body: bytes) -> dict[str, Any]:
    response = api.post(f"/connections/{connection_id}/upload", files={"file": (file_name, body, "x")})
    assert response.status_code == 200, response.text
    return dict(data(response))


def test_excel_makes_one_table_per_sheet_named_after_it(org_a: Org) -> None:
    body = workbook(("Orders", ROWS), ("Targets 2026", TARGETS), ("Empty", []))
    api = signed_in(org_a)
    created = data(upload(api, "excel", "book.xlsx", body, name="Sales Data"))
    assert created["metadata_json"]["table_name"] == "Sales_Data"
    # Every table of a workbook with several sheets says which sheet it holds, the first one included.
    assert [t["name"] for t in created["tables"]] == ["Sales_Data_Orders", "Sales_Data_Targets_2026"]
    assert data(api.get(f"/connections/{created['id']}/tables?schema=Sales_Data")) == [
        {"name": "Sales_Data_Orders", "type": "table"},
        {"name": "Sales_Data_Targets_2026", "type": "table"},
    ]
    assert columns_of(api, created, "Sales_Data_Targets_2026") == [("region", "VARCHAR"), ("target", "BIGINT")]
    tested = data(api.post(f"/connections/{created['id']}/test"))
    assert tested["message"] == "Read 2 tables and 4 rows from book.xlsx."


def test_a_workbook_with_one_sheet_of_data_keeps_the_plain_table_name(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "excel", "book.xlsx", workbook(("Orders", ROWS), ("Empty", [])), name="Sales Data"))
    assert [t["name"] for t in created["tables"]] == ["Sales_Data"]
    assert [n for n, _ in columns_of(api, created)] == ["id", "region", "category", "sold_on", "revenue"]


def test_replacing_a_workbook_keeps_each_sheets_table_and_names_new_sheets_after_them(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "excel", "book.xlsx", workbook(("Orders", ROWS)), name="Sales Data"))
    assert [t["name"] for t in created["tables"]] == ["Sales_Data"]

    # Orders keeps the table it had (datasets and saved SQL name it), though it is no longer the first
    # sheet; Targets 2026 is new to the connection, so it is named the new way.
    reply = replace(api, created["id"], "book-v2.xlsx", workbook(("Targets 2026", TARGETS), ("Orders", ROWS)))
    tables = reply["connection"]["tables"]
    assert [t["name"] for t in tables] == ["Sales_Data_Targets_2026", "Sales_Data"]
    assert [t["row_count"] for t in tables] == [1, 3]
    # The column check compares Orders with Orders, not with the new first sheet.
    assert reply["column_changes"] == {"added": [], "removed": [], "type_changed": [], "breaking": False}
    assert [n for n, _ in columns_of(api, reply["connection"], "Sales_Data")][:2] == ["id", "region"]

    # Back to Orders alone: it keeps its table, and the sheet that is gone takes its table with it. That was
    # the connection's first table now, so the column check reports all of its columns removed.
    again = replace(api, created["id"], "book-v3.xlsx", workbook(("Orders", ROWS)))
    assert [t["name"] for t in again["connection"]["tables"]] == ["Sales_Data"]
    assert again["column_changes"] == {
        "added": [],
        "removed": ["region", "target"],
        "type_changed": [],
        "breaking": True,
    }


def test_sheet_tables_keeps_names_from_before_the_sheet_rule() -> None:
    # A workbook uploaded before every table carried its sheet's name: its first sheet has the plain name.
    keep = {"Budget": "fin", "Actuals": "fin_Actuals"}
    assert files.sheet_tables("fin", ["Budget", "Actuals", "Profit and loss"], keep) == {
        "Budget": "fin",
        "Actuals": "fin_Actuals",
        "Profit and loss": "fin_Profit_and_loss",
    }
    # A kept name is never given to a new sheet: the new sheet gets "_2", as two sheets that clean to the
    # same name do.
    assert files.sheet_tables("fin", ["A", "B"], {"B": "fin_A"}) == {"A": "fin_A_2", "B": "fin_A"}
    assert files.sheet_tables("fin", ["Sales 2026", "Sales_2026"], {}) == {
        "Sales 2026": "fin_Sales_2026",
        "Sales_2026": "fin_Sales_2026_2",
    }
    # One sheet: the plain name, unless the sheet already has a table of its own.
    assert files.sheet_tables("fin", ["Only"], {}) == {"Only": "fin"}
    assert files.sheet_tables("fin", ["Actuals"], keep) == {"Actuals": "fin_Actuals"}


def test_parquet_is_stored_as_is(org_a: Org) -> None:
    path = Path(tempfile.mkdtemp()) / "x.parquet"
    pd.DataFrame(ROWS).to_parquet(path, index=False)
    api = signed_in(org_a)
    created = data(upload(api, "parquet", "sales.parquet", path.read_bytes()))
    assert created["tables"][0]["row_count"] == 3
    assert ("revenue", "DOUBLE") in columns_of(api, created)


def test_sqlite_keeps_every_table(org_a: Org) -> None:
    path = Path(tempfile.mkdtemp()) / "shop.db"
    con = sqlite3.connect(path)
    con.executescript(
        "CREATE TABLE orders (id INTEGER, total REAL); INSERT INTO orders VALUES (1, 9.5), (2, 3);"
        'CREATE TABLE "order items" (order_id INTEGER, sku TEXT); INSERT INTO "order items" VALUES (1, \'A\');'
        "CREATE VIEW big AS SELECT * FROM orders WHERE total > 5;"
    )
    con.commit()
    con.close()
    api = signed_in(org_a)
    created = data(upload(api, "sqlite", "shop.db", path.read_bytes(), name="shop"))
    assert sorted(t["name"] for t in created["tables"]) == ["order_items", "orders"]


@pytest.mark.parametrize(
    ("db_type", "file_name", "body", "code", "message"),
    [
        ("csv", "sales.txt", b"a,b\n1,2\n", "wrong_extension", "Choose a .csv file."),
        ("excel", "sales.csv", b"a,b\n1,2\n", "wrong_extension", "Choose a .xlsx or .xls file."),
        (
            "parquet",
            "sales.parquet",
            b"not parquet at all",
            "file_type_mismatch",
            "This file isn't a valid Parquet file.",
        ),
        ("sqlite", "shop.db", b"plain text", "file_type_mismatch", "This file isn't a valid SQLite file."),
        ("csv", "sales.csv", b"PAR1fakeparquetPAR1", "file_type_mismatch", "This file isn't a valid CSV file."),
        ("csv", "sales.csv", b"", "file_empty", "This file has no rows."),
        ("csv", "sales.csv", b"id,name\n", "file_empty", "This file has no rows."),
        ("json", "sales.json", b"id,name\n1,x\n", "file_type_mismatch", "This file isn't a valid JSON file."),
    ],
)
def test_bad_files_are_refused(org_a: Org, db_type: str, file_name: str, body: bytes, code: str, message: str) -> None:
    response = upload(signed_in(org_a), db_type, file_name, body)
    assert response.status_code == 400, response.text
    assert error(response) == {**error(response), "code": code, "message": message}


def test_a_file_over_the_limit_is_refused(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "upload_max_mb", 1)
    response = upload(signed_in(org_a), "csv", "big.csv", b"a\n" + b"1\n" * 700_000)
    assert response.status_code == 413
    assert error(response)["message"] == "This file is 1 MB. The most you can upload is 1 MB."


def test_replacing_the_file_reports_column_changes(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "csv", "sales.csv", CSV.encode()))
    new_csv = "id,region,sold_on,discount\n1,North,soon,0.1\n"
    response = api.post(
        f"/connections/{created['id']}/upload", files={"file": ("sales-v2.csv", new_csv.encode(), "text/csv")}
    )
    reply = data(response)
    assert reply["column_changes"] == {
        "added": ["discount"],
        "removed": ["category", "revenue"],
        "type_changed": [{"name": "sold_on", "from": "DATE", "to": "VARCHAR"}],
        "breaking": True,
    }
    assert reply["connection"]["file_name"] == "sales-v2.csv"
    assert reply["connection"]["metadata_json"]["table_name"] == "demo_sales"
    assert [n for n, _ in columns_of(api, reply["connection"])] == ["id", "region", "sold_on", "discount"]


def test_a_file_can_be_tested_before_it_is_saved(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.post(
        "/connections/test/upload", data={"db_type": "csv"}, files={"file": ("sales.csv", CSV.encode(), "text/csv")}
    )
    assert data(response)["message"] == "Read 3 rows and 5 columns from sales.csv."
    bad = api.post("/connections/test/upload", data={"db_type": "parquet"}, files={"file": ("x.parquet", b"no", "x")})
    assert data(bad) == {
        **data(bad),
        "ok": False,
        "failed_step": "file",
        "message": "This file isn't a valid Parquet file.",
    }
    assert data(api.get("/connections")) == []  # nothing was kept


def test_duckdb_cannot_read_other_files(tmp_path: Path) -> None:
    stored = tmp_path / "t.parquet"
    pd.DataFrame(ROWS).to_parquet(stored, index=False)
    other = tmp_path / "other.parquet"
    pd.DataFrame(ROWS).to_parquet(other, index=False)
    with duck.open_files([StoredTable("t", stored)]) as con:
        assert con.execute("SELECT count(*) FROM t").fetchone() == (3,)
        for sql in [
            "SELECT * FROM read_csv('/etc/passwd')",
            f"SELECT * FROM read_parquet('{other}')",
            f"COPY t TO '{stored}' (FORMAT parquet)",
            "SET enable_external_access = true",
            "INSTALL httpfs",
        ]:
            with pytest.raises(duckdb.Error):
                con.execute(sql)


# --- Date columns (plan 03 section 4.4) -----------------------------------------------------------------------------


def dated_csv(blank: int = 1001) -> bytes:
    """id, sold_on (a date on every row) and closed_on, empty on the first `blank` rows. With more blank rows
    than a dataset's 1,000-row sample, the sample holds no closed_on value at all, while DuckDB, which reads
    further down the file, still types the column DATE."""
    lines = ["id,sold_on,closed_on"]
    for i in range(blank + 20):
        day = (date(2026, 1, 1) + timedelta(days=i % 300)).isoformat()
        lines.append(f"{i},{day},{'' if i < blank else day}")
    return ("\n".join(lines) + "\n").encode()


def new_dataset(api: Api, body: dict[str, Any]) -> dict[str, Any]:
    response = api.post("/datasets", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def table_dataset(api: Api, connection: dict[str, Any], table: str) -> dict[str, Any]:
    schema = connection["metadata_json"]["table_name"]
    return new_dataset(
        api,
        {"name": table, "connection_id": connection["id"], "source_type": "table", "schema_name": schema,
         "table_name": table},
    )  # fmt: skip


def column_flags(api: Api, dataset_id: int) -> dict[str, tuple[str, bool, bool | None]]:
    """Each column's (data_type, is_temporal, default_datetime)."""
    rows = data(api.get(f"/datasets/{dataset_id}/columns"))
    return {c["column_name"]: (c["data_type"], c["is_temporal"], c["default_datetime"]) for c in rows}


def test_csv_date_columns_are_temporal_even_when_the_sample_has_no_dates(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "csv", "orders.csv", dated_csv(), name="orders"))
    assert columns_of(api, created) == [("id", "BIGINT"), ("sold_on", "DATE"), ("closed_on", "DATE")]
    # closed_on is empty in the first 1,000 rows, but its type is DATE. pandas has no date-only dtype, so both
    # date columns are `object`, the type a sampled date has always had; the flag makes them dates.
    table = table_dataset(api, created, "orders")
    assert column_flags(api, table["id"]) == {
        "id": ("int64", False, None),
        "sold_on": ("object", True, True),
        "closed_on": ("object", True, None),
    }
    # A SQL dataset whose query has no rows yet: only the driver's column types say what the columns are.
    empty = new_dataset(
        api,
        {"name": "No orders yet", "connection_id": created["id"], "source_type": "sql", "schema_name": "orders",
         "sql_text": "SELECT id, sold_on, CAST(sold_on AS TIMESTAMP) AS sold_at FROM orders WHERE id < 0",
         "query_mode": "direct_query"},
    )  # fmt: skip
    assert column_flags(api, empty["id"]) == {
        "id": ("int64", False, None),
        "sold_on": ("object", True, True),
        "sold_at": ("datetime64[ns]", True, None),
    }


def test_excel_date_columns_are_temporal(org_a: Org) -> None:
    days = [datetime(2026, 1, 1) + timedelta(days=i % 300) for i in range(1020)]
    rows = [{"id": i, "booked_on": day, "paid_on": None if i < 1001 else day} for i, day in enumerate(days)]
    api = signed_in(org_a)
    created = data(upload(api, "excel", "bookings.xlsx", workbook(("Bookings", rows)), name="bookings"))
    # Excel keeps a date as a date-time, so these are TIMESTAMP columns, temporal with or without a sampled value.
    assert columns_of(api, created) == [("id", "BIGINT"), ("booked_on", "TIMESTAMP"), ("paid_on", "TIMESTAMP")]
    dataset = table_dataset(api, created, "bookings")
    assert column_flags(api, dataset["id"]) == {
        "id": ("int64", False, None),
        "booked_on": ("datetime64[ns]", True, True),
        "paid_on": ("datetime64[ns]", True, None),
    }


def test_a_date_column_keeps_its_type_when_its_sample_fills_in(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(upload(api, "csv", "orders.csv", dated_csv(), name="orders"))
    dataset = table_dataset(api, created, "orders")
    # As a dataset made before a DATE type counted on its own has it: closed_on not marked as a date.
    closed = next(c for c in data(api.get(f"/datasets/{dataset['id']}/columns")) if c["column_name"] == "closed_on")
    patched = api.patch(f"/datasets/{dataset['id']}/columns/{closed['id']}", json={"is_temporal": False})
    assert patched.status_code == 200, patched.text

    # The new file has closed_on dates from the first row, so the sample now reads dates: still `object`, so no
    # column changed type, the sync after the replace applies nothing, and the dataset's own flags stay.
    reply = replace(api, created["id"], "orders-v2.csv", dated_csv(blank=0))
    assert reply["column_changes"] == {"added": [], "removed": [], "type_changed": [], "breaking": False}
    assert data(api.get(f"/datasets/{dataset['id']}"))["import_schema_drift"] == []
    report = data(
        api.post(f"/datasets/{dataset['id']}/columns/sync", json={"dry_run": False, "confirm_breaking": False})
    )
    assert (report["added"], report["removed"], report["type_changed"], report["breaking"]) == ([], [], [], False)
    assert column_flags(api, dataset["id"]) == {
        "id": ("int64", False, None),
        "sold_on": ("object", True, True),
        "closed_on": ("object", False, None),
    }


@pytest.mark.parametrize(
    ("code", "temporal"),
    [
        ("DATE", True),
        ("date", True),
        ("Nullable(Date)", True),
        ("Date32", True),
        ("TIMESTAMP", True),
        ("TIMESTAMP WITH TIME ZONE", True),
        ("TIMESTAMP_NS", True),
        ("datetime2", True),
        ("DateTime64(3, 'UTC')", True),
        (1082, True),  # Postgres date
        (1114, True),
        (1184, True),
        ("TIME", False),
        ("INTERVAL", False),
        ("VARCHAR", False),
        ("DATE[]", False),
        ("ARRAY(DATE)", False),
        ("DATERANGE", False),
        ("", False),
        (None, False),
        (25, False),  # Postgres text
        (True, False),
    ],
)
def test_which_types_are_temporal(code: Any, temporal: bool) -> None:
    assert cols.temporal_type(code) is temporal


def test_sampled_columns_take_the_temporal_flag_from_their_type(tmp_path: Path) -> None:
    stored = tmp_path / "t.parquet"
    pd.DataFrame({"id": [1, 2], "day": [date(2026, 1, 5), None]}).to_parquet(stored, index=False)
    with duck.open_files([StoredTable("t", stored)]) as con:
        con.execute("SELECT id, day FROM t WHERE day IS NULL")
        names, types, rows = [d[0] for d in con.description], [d[1] for d in con.description], con.fetchall()
    # DuckDB's own type says DATE; the one sampled value is NULL.
    sample = cols.from_rows(names, types, rows)
    assert [(c.name, c.data_type, c.is_temporal) for c in sample.columns] == [
        ("id", "int64", False),
        ("day", "object", True),
    ]
    # psycopg gives Postgres type OIDs: a date column is 1082.
    with get_engine().connect() as conn:
        cursor = conn.exec_driver_sql("SELECT CAST(NULL AS date) AS day").cursor
        assert cursor is not None
        assert cols.from_rows(["day"], [cursor.description[0][1]], [(None,)]).columns[0].is_temporal is True
    # A table's declared type (SQLAlchemy's name for it, as for Postgres or MySQL) counts the same way.
    declared = cols.with_table_types(
        cols.from_rows(["day", "at"], [None, None], [(None, None)]),
        [{"name": "day", "type": "DATE"}, {"name": "at", "type": "TIME"}],
    )
    assert [(c.data_type, c.source_data_type, c.is_temporal) for c in declared.columns] == [
        ("object", "DATE", True),
        ("object", "TIME", False),
    ]
    # The dtype of a DATE column is the same with or without sampled values, so a sync sees no change.
    filled = cols.from_rows(["day"], ["DATE"], [(date(2026, 1, 5),)])
    assert not cols.compare([("day", sample.columns[1].data_type)], filled.columns).any
