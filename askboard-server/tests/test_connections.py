"""Connections API (plan 01 sections 6 and 7, Tests): types, list, create, edit, secrets, duplicate, delete."""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest

from app.config import get_settings
from app.connections import secrets as secret_store
from app.core.crypto import KeyRing, get_keyring
from app.db import new_session
from app.governance import keys
from app.models import Connection, ConnectionSecret, WorkspaceDataKey
from tests.conftest import Api, Org, data, error, signed_in

CSV = b"id,region,category,sold_on,revenue\n1,North,Tea,2026-01-05,120.5\n2,South,Coffee,2026-01-06,98\n"

POSTGRES_FORM: dict[str, Any] = {
    "name": "Shop (PostgreSQL)",
    "db_type": "postgres",
    "host": "db.example.com",
    "port": 5432,
    "database_name": "shop",
    "username": "dataviz_reader",
    "password": "s3cret-Value-91",
}


def upload_csv(api: Api, name: str = "demo sales", body: bytes = CSV, file_name: str = "sales.csv") -> Any:
    return api.post(
        "/connections/upload",
        data={"name": name, "db_type": "csv"},
        files={"file": (file_name, body, "text/csv")},
    )


# --- Types ----------------------------------------------------------------------------------------------


def test_types_list_22_tiles_in_8_groups_in_the_original_order(org_a: Org) -> None:
    types = data(signed_in(org_a).get("/connections/types"))
    assert len(types) == 22
    groups: list[str] = []
    for t in types:
        if not groups or groups[-1] != t["category"]:
            groups.append(t["category"])
    assert groups == [
        "For Ask AI",
        "Apps & spreadsheets",
        "Relational databases",
        "Document databases",
        "Cloud data warehouses",
        "Query engines",
        "Analytical databases",
        "Files",
    ]
    labels = [t["label"] for t in types]
    assert labels[6:] == [
        "PostgreSQL",
        "MySQL",
        "MariaDB",
        "Microsoft SQL Server",
        "Oracle Database",
        "MongoDB",
        "Snowflake",
        "Google BigQuery",
        "Amazon Redshift",
        "Amazon Athena",
        "ClickHouse",
        "SQLite",
        "CSV file",
        "Excel file",
        "JSON file",
        "Parquet file",
    ]
    assert all(t["available"] for t in types)  # phase 13 shipped the six it once marked for later


def test_postgres_type_reply(org_a: Org) -> None:
    pg = next(t for t in data(signed_in(org_a).get("/connections/types")) if t["db_type"] == "postgres")
    assert pg["description"] == "The open-source relational database."
    assert pg["default_port"] == 5432
    assert pg["tls_modes"] == ["require", "verify-ca", "verify-full"]
    assert pg["tls_default"] is False
    assert pg["setup"] == (
        "Connect with a read-only login: GRANT SELECT on the schemas you want to share and no other rights."
    )
    assert [
        (f["name"], f["label"], f["kind"], f["required"], f["width"], f.get("placeholder")) for f in pg["fields"]
    ] == [
        ("host", "Host", "text", True, "half", "db.example.com"),
        ("port", "Port", "port", False, "half", None),
        ("database_name", "Database", "text", False, "half", "analytics"),
        ("username", "Username", "text", False, "half", "readonly"),
        ("password", "Password", "secret", False, "full", "Stored encrypted"),
    ]


def test_connector_texts(org_a: Org) -> None:
    by_type = {t["db_type"]: t for t in data(signed_in(org_a).get("/connections/types"))}
    assert by_type["mssql"]["setup"] == "Connect with a login whose only role is db_datareader."
    assert by_type["oracle"]["fields"][2]["label"] == "Service name"
    assert by_type["clickhouse"]["default_port"] == 8123
    snowflake = {f["name"]: f for f in by_type["snowflake"]["fields"]}
    assert snowflake["auth_method"]["options"][0] == {"value": "key_pair", "label": "Key pair (recommended)"}
    assert snowflake["private_key"]["show_when"] == {"field": "auth_method", "equals": ["key_pair"]}
    assert [snowflake[n]["width"] for n in ("warehouse", "role", "schema")] == ["third"] * 3
    assert by_type["bigquery"]["fields"][4]["label"] == "Most a query may bill (optional) (GB)"
    assert by_type["athena"]["shows_tls"] is False and by_type["postgres"]["shows_tls"] is True
    assert by_type["excel"]["description"] == "An Excel workbook you upload, with one table per sheet."
    assert by_type["csv"]["extensions"] == [".csv"]


def test_later_connectors_can_be_hidden(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "later_connectors_visible", False)
    types = data(signed_in(org_a).get("/connections/types"))
    # Phase 13 shipped the app connectors and Documents, so nothing is left to hide.
    assert len(types) == 22 and all(t["available"] for t in types)


# --- Permissions ----------------------------------------------------------------------------------------------


def test_members_without_the_databases_permissions_are_refused(org_a: Org) -> None:
    member = signed_in(org_a, "member")
    assert member.get("/connections").status_code == 403
    assert member.post("/connections", json=POSTGRES_FORM).status_code == 403
    assert error(member.get("/connections/types"))["code"] == "forbidden"


# --- Create, list, read ----------------------------------------------------------------------------------------


def test_create_a_server_connection_and_list_it(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.post("/connections", json=POSTGRES_FORM)
    assert response.status_code == 201, response.text
    created = data(response)
    assert created["details_hidden"] is False
    assert created["host"] == "db.example.com" and created["username"] == "dataviz_reader"
    assert created["status"] == "untested" and created["last_test_status"] == "never_tested"
    assert created["has_password"] is True and created["secrets_set"] == ["password"]
    assert created["metadata_json"]["expose_in_sqllab"] is True
    assert created["metadata_json"]["enable_query_cost_estimation"] is True
    assert created["engine"] == "postgresql"

    listed = api.get("/connections?page=1&page_size=100").json()
    assert listed["meta"] == {"page": 1, "page_size": 100, "total": 1}
    item = listed["data"][0]
    # Lists never say where data lives (4.4).
    assert item["details_hidden"] is True
    assert item["host"] is None and item["username"] is None and item["database_name"] is None
    assert item["datasets_count"] == 0
    assert item["created_at"].endswith("Z")
    assert data(api.get("/workspace/stats"))["stats"]["databases"] == 1


def test_required_fields_and_ports_are_checked(org_a: Org) -> None:
    api = signed_in(org_a)
    body = error(api.post("/connections", json={"db_type": "postgres", "port": 70000}))
    assert body["code"] == "validation_error"
    assert body["details"]["fields"] == {
        "name": "This field is required.",
        "host": "This field is required.",
        "port": "Enter a port between 1 and 65535.",
    }
    body = error(api.post("/connections", json={**POSTGRES_FORM, "metadata_json": {"chart_cache_timeout": "-2"}}))
    assert body["details"]["fields"] == {"metadata_json.chart_cache_timeout": "Enter a whole number of seconds."}
    body = error(api.post("/connections", json={**POSTGRES_FORM, "secure_extra": "{nope"}))
    assert body["details"]["fields"] == {"secure_extra": "Enter valid JSON."}


def test_engine_parameters_outside_the_allow_list_are_refused(org_a: Org) -> None:
    api = signed_in(org_a)
    body = error(api.post("/connections", json={**POSTGRES_FORM, "extra_json": {"engine_params": {"creator": "x"}}}))
    assert body == {
        **body,
        "code": "engine_param_not_allowed",
        "message": "This engine parameter isn't allowed: creator",
    }
    ok = api.post("/connections", json={**POSTGRES_FORM, "extra_json": {"engine_params": {"pool_size": 3}}})
    assert ok.status_code == 201


def test_names_are_unique_ignoring_case(org_a: Org) -> None:
    api = signed_in(org_a)
    assert api.post("/connections", json=POSTGRES_FORM).status_code == 201
    response = api.post("/connections", json={**POSTGRES_FORM, "name": "shop (postgresql)"})
    assert response.status_code == 409
    assert error(response)["message"] == "A source with this name already exists."


def test_type_rules_snowflake_bigquery_athena(org_a: Org) -> None:
    api = signed_in(org_a)
    snowflake = {
        "name": "Warehouse",
        "db_type": "snowflake",
        "database_name": "ANALYTICS",
        "username": "READER",
        "options": {"account": "https://myorg-myaccount.snowflakecomputing.com/", "auth_method": "key_pair"},
        "secrets": {"private_key": "not a key"},
    }
    fields = error(api.post("/connections", json=snowflake))["details"]["fields"]
    assert fields == {"private_key": "This isn't a PKCS#8 private key (.p8)."}
    snowflake["options"]["auth_method"] = "password"
    snowflake["secrets"] = {"password": "pw-1234567"}
    created = data(api.post("/connections", json=snowflake))
    assert created["options"]["account"] == "myorg-myaccount"

    bigquery = {
        "name": "BQ",
        "db_type": "bigquery",
        "options": {"project_id": "p-1"},
        "secrets": {"service_account_json": json.dumps({"type": "authorized_user"})},
    }
    fields = error(api.post("/connections", json=bigquery))["details"]["fields"]
    assert fields == {"service_account_json": "Only service account keys are accepted."}

    athena = {
        "name": "Lake",
        "db_type": "athena",
        "options": {"region": "us-east-1", "access_key_id": "ASIAXYZ", "s3_staging_dir": "bucket/x"},
        "secrets": {"secret_access_key": "abc"},
    }
    fields = error(api.post("/connections", json=athena))["details"]["fields"]
    assert fields == {
        "access_key_id": "Temporary keys (ASIA…) expire. Use an IAM user's long-term key (AKIA…).",
        "s3_staging_dir": "The results location must start with s3://.",
    }


def test_documents_are_not_a_connection(org_a: Org) -> None:
    # Phase 13: the Documents tile opens the Documents dialog; it is never saved as a connection.
    body = error(signed_in(org_a).post("/connections", json={"name": "Docs", "db_type": "documents"}))
    assert body["code"] == "not_a_connection_type"


# --- Secrets --------------------------------------------------------------------------------------------------


def test_secrets_never_leave_the_server(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(
        api.post("/connections", json={**POSTGRES_FORM, "secure_extra": {"connect_args": {"sslrootcert": "ca-9"}}})
    )
    replies = [
        api.get(f"/connections/{created['id']}").text,
        api.get("/connections").text,
        api.patch(f"/connections/{created['id']}", json={"name": "Shop"}).text,
    ]
    for reply in replies:
        assert "s3cret-Value-91" not in reply and "ca-9" not in reply
    with new_session() as db:
        stored = db.query(ConnectionSecret).execution_options(skip_org_scope=True).one()
        assert b"s3cret" not in stored.ciphertext
        assert sorted(stored.fields_set) == ["password", "secure_extra"]


def test_editing_with_a_blank_password_keeps_the_saved_one(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(api.post("/connections", json=POSTGRES_FORM))
    form = {**POSTGRES_FORM, "password": "", "username": "dataviz_reader"}
    updated = data(api.patch(f"/connections/{created['id']}", json=form))
    assert updated["secrets_set"] == ["password"]
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        assert secret_store.read(db, org_a.id, created["id"])["password"] == "s3cret-Value-91"
    data(api.patch(f"/connections/{created['id']}", json={**form, "password": "new-Value-22"}))
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        assert secret_store.read(db, org_a.id, created["id"])["password"] == "new-Value-22"


def test_a_connection_change_resets_the_status_but_a_rename_does_not(org_a: Org) -> None:
    api = signed_in(org_a)
    created = data(api.post("/connections", json=POSTGRES_FORM))
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        row = db.get(Connection, created["id"])
        assert row is not None
        row.status, row.last_test_status = "connected", "success"
        db.commit()
    renamed = data(api.patch(f"/connections/{created['id']}", json={**POSTGRES_FORM, "name": "Shop 2", "password": ""}))
    assert renamed["status"] == "connected"
    moved = data(
        api.patch(f"/connections/{created['id']}", json={**POSTGRES_FORM, "host": "db2.example.com", "password": ""})
    )
    assert moved["status"] == "untested"


def test_key_rotation_still_decrypts(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    created = data(api.post("/connections", json=POSTGRES_FORM))
    old_spec = get_settings().keys
    new_spec = old_spec + ",2:" + base64.b64encode(bytes(range(32, 64))).decode()
    monkeypatch.setattr(get_settings(), "keys", new_spec)
    get_keyring.cache_clear()
    try:
        assert get_keyring().current_version == 2
        with new_session() as db:
            db.info["platform"] = True
            # Phase 07: the secret is sealed by the workspace data key, so the key ring re-wraps that key.
            assert secret_store.rotate(db) == 0
            assert keys.rewrap_all(db) == 1
            db.commit()
            row = db.query(ConnectionSecret).execution_options(skip_org_scope=True).one()
            assert row.data_key_version == 1
            data_key = db.query(WorkspaceDataKey).execution_options(skip_org_scope=True).one()
            assert data_key.master_key_version == 2
        with new_session() as db:
            db.info["organization_id"] = org_a.id
            assert secret_store.read(db, org_a.id, created["id"])["password"] == "s3cret-Value-91"
        assert KeyRing(new_spec).versions == [1, 2]
    finally:
        monkeypatch.setattr(get_settings(), "keys", old_spec)
        get_keyring.cache_clear()


# --- Duplicate, dependencies, delete -----------------------------------------------------------------------------


def test_duplicate_copies_settings_secrets_and_files(org_a: Org) -> None:
    api = signed_in(org_a)
    server = data(api.post("/connections", json=POSTGRES_FORM))
    copy = data(api.post(f"/connections/{server['id']}/duplicate"))
    assert copy["name"] == "Shop (PostgreSQL) (copy)"
    assert copy["host"] == "db.example.com" and copy["has_password"] is True and copy["status"] == "untested"
    again = data(api.post(f"/connections/{server['id']}/duplicate"))
    assert again["name"] == "Shop (PostgreSQL) (copy 2)"

    csv = data(upload_csv(api))
    csv_copy = data(api.post(f"/connections/{csv['id']}/duplicate"))
    assert csv_copy["metadata_json"]["table_name"] == "demo_sales"
    columns = data(api.get(f"/connections/{csv_copy['id']}/columns?schema=demo_sales&table=demo_sales"))
    assert [c["name"] for c in columns] == ["id", "region", "category", "sold_on", "revenue"]
    assert api.post(f"/connections/{csv_copy['id']}/test").json()["data"]["ok"] is True


def test_dependencies_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    csv = data(upload_csv(api))
    deps = data(api.get(f"/connections/{csv['id']}/dependencies"))
    assert deps == {
        "datasets": {"count": 0, "items": []},
        "saved_queries": {"count": 0, "items": []},
        "can_delete": True,
        "can_delete_with_force": True,
    }
    assert data(api.delete(f"/connections/{csv['id']}")) == {"id": csv["id"], "deleted": True}
    assert api.get(f"/connections/{csv['id']}").status_code == 404
    assert data(api.get("/connections")) == []
    from app.connections.files import connection_dir

    assert not connection_dir(org_a.id, csv["id"]).exists()


def test_another_workspaces_connection_is_not_found(org_a: Org, org_b: Org) -> None:
    created = data(signed_in(org_a).post("/connections", json=POSTGRES_FORM))
    b = signed_in(org_b)
    cid = created["id"]
    for method, path in [
        ("GET", f"/connections/{cid}"),
        ("PATCH", f"/connections/{cid}"),
        ("POST", f"/connections/{cid}/test"),
        ("POST", f"/connections/{cid}/duplicate"),
        ("GET", f"/connections/{cid}/dependencies"),
        ("GET", f"/connections/{cid}/health"),
        ("GET", f"/connections/{cid}/schemas"),
        ("GET", f"/connections/{cid}/tables?schema=public"),
        ("GET", f"/connections/{cid}/columns?schema=public&table=x"),
        ("DELETE", f"/connections/{cid}"),
    ]:
        kwargs: dict[str, Any] = {"json": {"name": "x"}} if method == "PATCH" else {}
        response = b.request(method, path, **kwargs)
        assert response.status_code == 404, f"{method} {path} -> {response.status_code}"
    assert data(b.get("/connections")) == []
    assert data(signed_in(org_a).get(f"/connections/{cid}"))["name"] == "Shop (PostgreSQL)"


def test_documents_collections_is_an_empty_list(org_a: Org) -> None:
    assert data(signed_in(org_a).get("/documents/collections")) == []
