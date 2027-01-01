"""The MongoDB connector (app/connectors/mongodb.py): its tile and form, flattening and column types, the Parquet
writer that widens a column when a later value doesn't fit, the document cap and the time limit, the private network
guard on hosts and on SRV-named hosts, and, against the demo MongoDB of compose.yaml, Test connection, a full copy,
SQL over it, and a dataset, a chart, the data dictionary and Insight AI's context on a copied collection.

The first half needs no MongoDB. The live tests use the demo MongoDB (`demo-mongo`, host port 27018) with its read-only
login, and skip when it isn't reachable (DV_TEST_MONGO_HOST and DV_TEST_MONGO_PORT point them elsewhere)."""

from __future__ import annotations

import os
import socket
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest
from bson.decimal128 import Decimal128
from bson.objectid import ObjectId

from app.config import get_settings
from app.connections import guard
from app.connectors import mongodb
from tests.conftest import Api, Org, data, signed_in
from tests.test_ai_data_context import knows
from tests.test_charts import preview as chart_preview
from tests.test_connectors import create, field_errors, history, wait_sync
from tests.test_datasets import create as create_dataset
from tests.test_sqllab import results, run

MONGO_HOST = os.environ.get("DV_TEST_MONGO_HOST", "host.docker.internal")
MONGO_PORT = int(os.environ.get("DV_TEST_MONGO_PORT", "27018"))
READER = ("bluebird_reader", "Sample-Read-2026")
DATABASE = "bluebird_engage"


def mongo_form(name: str = "Engage", **options: Any) -> dict[str, Any]:
    """Host and port, with the demo's read-only login."""
    return {
        "name": name,
        "db_type": "mongodb",
        "host": MONGO_HOST,
        "port": MONGO_PORT,
        "username": READER[0],
        "password": READER[1],
        "options": {"connect_with": "host", "auth_source": DATABASE, "database": DATABASE, **options},
    }


def string_form(uri: str, name: str = "Engage", **options: Any) -> dict[str, Any]:
    return {
        "name": name,
        "db_type": "mongodb",
        "options": {"connect_with": "uri", "database": DATABASE, **options},
        "secrets": {"connection_string": uri},
    }


# --- The tile and the form --------------------------------------------------------------------------------------------


def test_mongodb_has_its_own_group_and_form(org_a: Org) -> None:
    types = data(signed_in(org_a).get("/connections/types"))
    mongo = next(t for t in types if t["db_type"] == "mongodb")
    assert mongo["category"] == "Document databases" and mongo["kind"] == "document_db"
    assert mongo["label"] == "MongoDB" and mongo["icon"] == "braces" and mongo["shows_tls"] is False
    assert mongo["default_port"] == 27017 and "mongo" in mongo["aliases"]
    fields = {f["name"]: f for f in mongo["fields"]}
    assert list(fields) == [
        "connect_with",
        "connection_string",
        "host",
        "port",
        "username",
        "password",
        "auth_source",
        "tls",
        "database",
        "collections",
        "sample_size",
        "sync_interval",
    ]
    assert fields["connect_with"]["default"] == "uri"
    assert fields["connection_string"]["kind"] == "secret"
    assert fields["connection_string"]["show_when"] == {"field": "connect_with", "equals": ["uri"]}
    assert fields["host"]["show_when"] == {"field": "connect_with", "equals": ["host"]}
    assert [o["value"] for o in fields["tls"]["options"]] == ["off", "on", "no_verify"]
    assert fields["database"]["required"] is True
    assert fields["sample_size"]["default"] == "1000" and fields["sync_interval"]["default"] == "1h"
    # The group sits right after the relational databases.
    categories = list(dict.fromkeys(t["category"] for t in types))
    assert categories.index("Document databases") == categories.index("Relational databases") + 1


def test_the_form_checks_the_string_database_and_sample(org_a: Org) -> None:
    api = signed_in(org_a)
    errors = field_errors(api.post("/connections/test", json=string_form("postgres://db.example.com/shop")))
    assert errors["connection_string"] == mongodb.NOT_A_STRING
    errors = field_errors(api.post("/connections/test", json=string_form("mongodb+srv://u:p@a.example.com:27017")))
    assert errors["connection_string"] == mongodb.SRV_ONE_HOST
    with_file = "mongodb://u:p@db.example.com/?tls=true&tlsCAFile=/etc/passwd"
    errors = field_errors(api.post("/connections/test", json=string_form(with_file)))
    assert errors["connection_string"] == mongodb.FILE_OPTION.format(name="tlsCAFile")
    aws = "mongodb://db.example.com/?authMechanism=MONGODB-AWS"
    errors = field_errors(api.post("/connections/test", json=string_form(aws)))
    assert errors["connection_string"] == mongodb.MECHANISM.format(mechanism="MONGODB-AWS")
    bad = string_form("mongodb://db.example.com", database="my shop", sample_size=50)
    errors = field_errors(api.post("/connections/test", json=bad))
    assert errors["database"] == mongodb.DATABASE_NAME and errors["sample_size"] == mongodb.SAMPLE_RANGE
    missing = string_form("")
    missing["options"].pop("database")
    errors = field_errors(api.post("/connections/test", json=missing))
    assert set(errors) == {"connection_string", "database"}


def test_the_guard_refuses_private_hosts_before_connecting(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_private_networks", False)

    def never(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("no client may be opened for a refused host")

    monkeypatch.setattr(mongodb, "MongoClient", never)
    api = signed_in(org_a)
    form = {**mongo_form(), "host": "127.0.0.1"}
    reply = data(api.post("/connections/test", json=form))
    assert reply["ok"] is False and reply["failed_step"] == "address"
    assert reply["message"] == guard.private_message("127.0.0.1")
    listed = data(api.post("/connections/test", json=string_form("mongodb://reader:pw@8.8.8.8:27017,10.0.0.7:27017")))
    assert listed["failed_step"] == "address" and "private network" in listed["message"]


def test_the_guard_checks_every_host_an_srv_record_names(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    """mongodb+srv:// is looked up in DNS by the driver's parser; the hosts it names pass the guard one by one."""
    monkeypatch.setattr(get_settings(), "allow_private_networks", False)
    looked_up: list[str] = []

    def srv_answer(uri: str, **kwargs: Any) -> dict[str, Any]:
        looked_up.append(uri)
        return {
            "nodelist": [("8.8.8.8", 27017), ("10.20.30.40", 27017)],
            "username": "reader",
            "password": "pw",
            "database": None,
            "options": {"tls": True, "authSource": "admin"},
        }

    monkeypatch.setattr(mongodb, "parse_uri", srv_answer)
    monkeypatch.setattr(mongodb, "MongoClient", lambda *a, **k: pytest.fail("no client for a refused SRV host"))
    reply = data(
        signed_in(org_a).post(
            "/connections/test", json=string_form("mongodb+srv://reader:pw@cluster0.example.mongodb.net")
        )
    )
    assert looked_up and reply["failed_step"] == "address"
    assert reply["message"] == guard.private_message("10.20.30.40")


# --- Flattening and types (no MongoDB) -------------------------------------------------------------------------------


def test_flatten_opens_objects_and_keeps_lists_and_id_whole() -> None:
    oid = ObjectId()
    doc = {
        "_id": oid,
        "customer": {"city": "Pune", "address": {"pin": "411001"}},
        "tags": ["a", "b"],
        "deep": {"a": {"b": {"c": {"d": {"e": 1}}}}},
        "empty": {},
    }
    flat = mongodb.flatten(doc)
    assert flat[("_id",)] is oid
    assert flat[("customer", "city")] == "Pune" and flat[("customer", "address", "pin")] == "411001"
    assert flat[("tags",)] == ["a", "b"]
    assert flat[("deep", "a", "b", "c", "d")] == {"e": 1}  # past MAX_DEPTH: kept whole, written as JSON
    assert not any(path[0] == "empty" for path in flat)


def test_column_types_from_the_sample() -> None:
    when = datetime(2026, 4, 16, 19, 42, 21)
    sample = [
        {"_id": ObjectId(), "n": 1, "x": 1, "price": Decimal128("12.50"), "at": when, "ok": True, "mixed": 1},
        {"_id": "custom-id", "n": 2, "x": 2.5, "price": Decimal128("3"), "at": when, "ok": False, "mixed": "one"},
        {"_id": ObjectId(), "customer": {"city": "Pune"}, "customer_city": "Kolkata", "nothing": None},
    ]
    columns = {c.name: c.kind for c in mongodb.columns_from(sample)}
    assert next(iter(columns)) == "_id" and columns["_id"] == "text"
    assert columns["n"] == "int" and columns["x"] == "double" and columns["price"] == "double"
    assert columns["at"] == "timestamp" and columns["ok"] == "bool" and columns["mixed"] == "text"
    assert columns["nothing"] == "text"
    # The joined name meets a real field of the same name: the second one gets "_2".
    assert columns["customer_city"] == "text" and columns["customer_city_2"] == "text"


def test_values_as_text_read_like_duckdb_writes_them() -> None:
    oid = ObjectId("6b2ec29e7383a154d7fadfd8")
    assert mongodb.to_text(oid) == "6b2ec29e7383a154d7fadfd8"
    assert mongodb.to_text(True) == "true" and mongodb.to_text(85.2) == "85.2" and mongodb.to_text(7) == "7"
    assert mongodb.to_text(datetime(2026, 4, 16, 19, 42, 21, 347219)) == "2026-04-16 19:42:21.347219"
    assert mongodb.to_text(datetime(2026, 4, 16, 14, 0, tzinfo=UTC)) == "2026-04-16 14:00:00"
    assert mongodb.to_text(["festive-rush", "vip"]) == '["festive-rush", "vip"]'
    assert mongodb.to_text([{"from": "agent", "text": "Sorted."}]) == '[{"from": "agent", "text": "Sorted."}]'
    assert mongodb.to_text(Decimal128("12.50")) == "12.50"
    assert mongodb.convert(Decimal128("12.50"), "double") == 12.5
    assert mongodb.convert("12", "int") is mongodb.MISFIT and mongodb.widen("int", 1.5) == "double"
    assert mongodb.widen("int", "x") == "text" and mongodb.widen("timestamp", "2026") == "text"


def test_projection_fetches_the_sampled_top_level_fields() -> None:
    columns = mongodb.columns_from([{"_id": 1, "customer": {"city": "Pune", "type": "Shop"}, "csat": 4}])
    assert mongodb.projection(columns) == {"_id": 1, "customer": 1, "csat": 1}
    dotted = mongodb.columns_from([{"_id": 1, "a.b": 2}])
    assert mongodb.projection(dotted) is None  # a dot in a name would read as a path: fetch whole documents


def read_parquet(path: Path) -> tuple[list[tuple[str, str]], list[tuple[Any, ...]]]:
    con = duckdb.connect(":memory:")
    try:
        literal = "'" + str(path).replace("'", "''") + "'"
        described = [
            (str(r[0]), str(r[1])) for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet({literal})").fetchall()
        ]
        rows = con.execute(f"SELECT * FROM read_parquet({literal})").fetchall()
        return described, rows
    finally:
        con.close()


def test_a_later_value_that_does_not_fit_widens_its_column(tmp_path: Path) -> None:
    columns = mongodb.columns_from([{"_id": 1, "qty": 1, "when": datetime(2026, 1, 1), "flag": True}])
    writer = mongodb.TableWriter(tmp_path, "orders", columns)
    writer.write([mongodb.flatten({"_id": 1, "qty": 2, "when": datetime(2026, 1, 1), "flag": True})])
    writer.write([mongodb.flatten({"_id": 2, "qty": 2.5, "when": datetime(2026, 1, 2, 9, 30), "flag": False})])
    writer.write([mongodb.flatten({"_id": 3, "qty": 4, "when": "soon", "flag": None})])
    path = writer.finish()
    described, rows = read_parquet(path)
    assert described == [("_id", "VARCHAR"), ("qty", "DOUBLE"), ("when", "VARCHAR"), ("flag", "BOOLEAN")]
    assert rows == [
        ("1", 2.0, "2026-01-01 00:00:00", True),
        ("2", 2.5, "2026-01-02 09:30:00", False),
        ("3", 4.0, "soon", None),
    ]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["orders.parquet"]  # the parts are gone


def test_an_empty_collection_still_makes_a_table(tmp_path: Path) -> None:
    path = mongodb.TableWriter(tmp_path, "empty", mongodb.columns_from([])).finish()
    assert read_parquet(path) == ([("_id", "VARCHAR")], [])


class FakeCursor:
    """Enough of pymongo's Cursor for copy_collection: sort, limit, iteration, alive and close."""

    def __init__(self, docs: list[dict[str, Any]], on_next: Any = None) -> None:
        self.docs, self.on_next = docs, on_next
        self.sorted: list[Any] | None = None
        self.limited: int | None = None
        self.projection: Any = None

    def sort(self, order: list[Any]) -> FakeCursor:
        self.sorted = order
        return self

    def limit(self, n: int) -> FakeCursor:
        self.limited = n
        return self

    def __iter__(self) -> Any:
        docs = sorted(self.docs, key=lambda d: d["_id"], reverse=True) if self.sorted else list(self.docs)
        self._left = docs[: self.limited] if self.limited else docs
        while self._left:
            if self.on_next:
                self.on_next()
            yield self._left.pop(0)

    @property
    def alive(self) -> bool:
        return bool(self._left)

    def close(self) -> None:
        pass


class FakeCollection:
    def __init__(self, docs: list[dict[str, Any]], on_next: Any = None) -> None:
        self.docs, self.on_next, self.name = docs, on_next, "events"
        self.cursors: list[FakeCursor] = []

    def find(self, query: dict[str, Any], projection: Any = None, **kwargs: Any) -> FakeCursor:
        cursor = FakeCursor(self.docs, self.on_next)
        cursor.projection = projection
        self.cursors.append(cursor)
        return cursor

    def estimated_document_count(self, **kwargs: Any) -> int:
        return len(self.docs)


def test_the_cap_keeps_the_newest_documents(tmp_path: Path) -> None:
    collection = FakeCollection([{"_id": i, "n": i} for i in range(1, 2501)])
    far = 10**9
    table = mongodb.copy_collection(collection, "collection", "events", tmp_path, sample=100, cap=2000, deadline=far)
    assert table.cut_short == {"reason": "limit", "total": 2500, "newest": True}
    assert table.source == "events" and table.parquet is not None
    _, rows = read_parquet(table.parquet)
    assert len(rows) == 2000 and rows[0] == ("2500", 2500) and rows[-1] == ("501", 501)
    full = collection.cursors[1]
    assert full.sorted == [("_id", -1)] and full.limited == 2001 and full.projection == {"_id": 1, "n": 1}


def test_running_out_of_time_stops_after_a_batch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 0.0}
    monkeypatch.setattr(mongodb.time, "monotonic", lambda: clock["now"])

    def tick() -> None:
        clock["now"] += 0.001  # a document read takes a millisecond: one batch of 1,000 takes a second

    collection = FakeCollection([{"_id": i} for i in range(1, 5001)], on_next=tick)
    table = mongodb.copy_collection(collection, "collection", "events", tmp_path, sample=100, cap=10**6, deadline=2.5)
    assert table.cut_short == {"reason": "time", "total": 5000, "newest": True}
    assert len(read_parquet(table.parquet)[1]) == 3000  # three batches: the third ended past the deadline
    views = mongodb.copy_collection(collection, "view", "events_view", tmp_path, sample=100, cap=10, deadline=10**9)
    assert views.cut_short == {"reason": "limit", "total": 5000, "newest": False}  # a view has no _id to sort by


# --- The demo MongoDB ------------------------------------------------------------------------------------------------


def _reachable() -> bool:
    try:
        with socket.create_connection((MONGO_HOST, MONGO_PORT), timeout=1):
            return True
    except OSError:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no MongoDB at {MONGO_HOST}:{MONGO_PORT}")


@pytest.fixture
def mongo_api(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> Api:
    """The demo MongoDB is on this machine, which the private network guard refuses unless allowed."""
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)
    return signed_in(org_a)


@live
def test_test_connection_reads_the_database_and_lists_its_collections(mongo_api: Api) -> None:
    reply = data(mongo_api.post("/connections/test", json=mongo_form()))
    assert reply["ok"] is True, reply["message"]
    assert reply["message"].startswith("Connected (MongoDB ")
    assert reply["message"].endswith("3 collections to copy: app_events, product_reviews and support_tickets.")
    assert reply["read_only_verified"] is True and reply["warnings"] == [] and reply["test_token"]
    uri = f"mongodb://{READER[0]}:{READER[1]}@{MONGO_HOST}:{MONGO_PORT}/{DATABASE}"
    by_string = data(mongo_api.post("/connections/test", json=string_form(uri, collections="Support_Tickets")))
    assert by_string["ok"] is True and by_string["message"].endswith("1 collection to copy: support_tickets.")


@live
def test_test_connection_says_which_step_failed(mongo_api: Api) -> None:
    wrong = {**mongo_form(), "password": "not-the-password"}
    reply = data(mongo_api.post("/connections/test", json=wrong))
    assert reply["ok"] is False and reply["failed_step"] == "sign_in"
    assert reply["message"] == "Signing in failed: the username or password (or key) was refused."
    missing = data(mongo_api.post("/connections/test", json=mongo_form(collections="orders")))
    assert missing["failed_step"] == "open" and missing["message"] == 'There\'s no collection called "orders".'
    other = data(mongo_api.post("/connections/test", json=mongo_form(database="admin_reports")))
    assert other["failed_step"] == "open"  # the login only reads bluebird_engage
    closed = data(mongo_api.post("/connections/test", json={**mongo_form(), "port": 1}))
    assert closed["failed_step"] == "reach"


@live
def test_a_copy_flattens_the_collections_and_sql_reads_them(mongo_api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "mongodb_max_documents", 5000)
    form = mongo_form(collections="support_tickets, product_reviews", sample_size=500, sync_interval="manual")
    created = create(mongo_api, form)
    row = wait_sync(mongo_api, created["id"], timeout=120)
    assert row["sync"]["status"] == "success", row["sync"]
    assert row["sync"]["table_count"] == 2 and row["sync"]["row_count"] == 5000 + 5000
    # support_tickets (about 13,000) and product_reviews (about 5,200) both stop at the 5,000 newest.
    cut = {c["table"]: c for c in row["sync"]["cut_short"]}
    tickets_cut = cut["support_tickets"]
    assert {k: v for k, v in tickets_cut.items() if k != "total"} == {
        "table": "support_tickets",
        "rows": 5000,
        "reason": "limit",
        "newest": True,
    }
    assert tickets_cut["total"] > 5000 and cut["product_reviews"]["total"] > 5000
    assert history(mongo_api, created["id"])[0]["tables"][1]["cut_short"]["total"] == tickets_cut["total"]

    detail = data(mongo_api.get(f"/connections/{created['id']}"))
    tickets = next(t for t in detail["tables"] if t["name"] == "support_tickets")
    types = {c["name"]: c["type"] for c in tickets["columns"]}
    assert types["_id"] == "VARCHAR" and types["created_at"] == "TIMESTAMP" and types["csat"] == "BIGINT"
    assert types["customer_city"] == "VARCHAR" and types["customer_id"] == "BIGINT"
    assert types["resolution_hours"] == "DOUBLE" and types["tags"] == "VARCHAR" and types["messages"] == "VARCHAR"

    job = run(
        mongo_api,
        created["id"],
        "SELECT count(*) AS n, count(DISTINCT customer_region) >= 4 AS regions, max(length(_id)) AS id_length, "
        "min(created_at) <= max(created_at) AS dated, "
        "count(tags) > 0 AND count(tags) = count(CASE WHEN tags LIKE '[%]' THEN 1 END) AS json_tags "
        "FROM support_tickets",
    )
    assert job["status"] == "succeeded", job
    rows = results(mongo_api, job["id"])["rows"]
    assert rows == [{"n": 5000, "regions": True, "id_length": 24, "dated": True, "json_tags": True}]


@live
def test_a_copied_collection_makes_datasets_charts_and_ai_context(
    org_a: Org, mongo_api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The rest of the product sees a copied collection like any synced table: a dataset on it, a chart of tickets
    per category per month, the data dictionary's table list and column reading, and Insight AI's view of it."""
    monkeypatch.setattr(get_settings(), "mongodb_max_documents", 5000)
    created = create(mongo_api, mongo_form(collections="support_tickets", sample_size=500, sync_interval="manual"))
    assert wait_sync(mongo_api, created["id"], timeout=120)["sync"]["status"] == "success"

    body = {
        "name": "Support tickets", "connection_id": created["id"], "source_type": "table", "schema_name": None,
        "table_name": "support_tickets", "query_mode": "direct_query", "cache_timeout": 0,
    }  # fmt: skip
    dataset_id = int(create_dataset(mongo_api, body)["id"])
    columns = {c["column_name"]: c for c in data(mongo_api.get(f"/datasets/{dataset_id}/columns"))}
    assert columns["created_at"]["source_data_type"] == "TIMESTAMP" and "customer_city" in columns

    config = {"x": "created_at", "series": "category", "y": ["_id"], "metricAggregations": {"_id": "count"}}
    config["timeGrains"] = {"created_at": "month"}
    reply = data(chart_preview(mongo_api, dataset_id, "bar", config))
    rows = reply["rows"]
    assert len({row["category"] for row in rows}) == 7  # Billing, Delivery delay, Returns and refunds ...
    assert all(row["created_at"][8:10] == "01" for row in rows)  # whole months
    count_key = next(key for key in rows[0] if key not in ("created_at", "category"))
    assert sum(row[count_key] for row in rows) == 5000

    # The data dictionary lists the table, reads its columns, and once described, Insight AI knows it.
    listed = data(mongo_api.get(f"/connections/{created['id']}/context/tables"))
    assert [t["table"] for t in listed["tables"]] == ["support_tickets"]
    read = mongo_api.post(f"/connections/{created['id']}/context/tables/support_tickets/sync")
    assert read.status_code == 200, read.text
    described = {"description": "Customer support tickets.", "columns": [{"name": "category", "description": "Topic"}]}
    saved = mongo_api.put(f"/connections/{created['id']}/context/tables/support_tickets", json=described)
    assert saved.status_code == 200, saved.text
    found = knows(org_a)
    [database] = [d for d in found["databases"] if d["connection_id"] == created["id"]]
    [table] = database["tables"]
    category = next(c for c in table["columns"] if c["name"] == "category")
    assert category["meaning"] == "Topic" and category["type"] == "VARCHAR" and "Billing" in category["values"]
