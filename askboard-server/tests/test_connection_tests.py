"""The private network guard and the connection test routine (plan 01 sections 4.5 to 4.8).

The routine runs against the test Postgres this suite already uses (reached through host.docker.internal,
a private address, so these tests switch the guard's allow setting on for themselves). A throw-away
read-only role checks the read-only probe both ways.
"""

from __future__ import annotations

import ipaddress
import os
import re
import socket
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.config import get_settings
from app.connections.guard import AddressRefused, is_private, resolve
from app.db import get_engine
from tests.conftest import Api, Org, data, error, signed_in

DB_URL = make_url(os.environ["DV_DATABASE_URL"])
READER = "dv_test_reader"
READER_PASSWORD = "Reader-Pass-2026"


def pg_form(**overrides: Any) -> dict[str, Any]:
    form = {
        "name": "Local Postgres",
        "db_type": "postgres",
        "host": DB_URL.host,
        "port": DB_URL.port,
        "database_name": DB_URL.database,
        "username": DB_URL.username,
        "password": DB_URL.password,
    }
    form.update(overrides)
    return form


@pytest.fixture
def private_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)


@pytest.fixture
def reader() -> Iterator[str]:
    """A login that can only read the test database."""
    with get_engine().begin() as conn:
        conn.execute(
            text(
                f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{READER}') THEN "
                f"CREATE ROLE {READER} LOGIN PASSWORD '{READER_PASSWORD}'; END IF; END $$"
            )
        )
        conn.execute(text(f'GRANT CONNECT ON DATABASE "{DB_URL.database}" TO {READER}'))
        conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {READER}"))
        conn.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READER}"))
    yield READER
    with get_engine().begin() as conn:
        conn.execute(text(f"DROP OWNED BY {READER}"))
        conn.execute(text(f'REVOKE ALL ON DATABASE "{DB_URL.database}" FROM {READER}'))
        conn.execute(text(f"DROP ROLE IF EXISTS {READER}"))


# --- The guard ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.9",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",  # noqa: S104 - an address under test, not a bind
        "224.0.0.1",
        "240.0.0.1",
        "::1",
        "fc00::1",
        "fe80::1",
        "::ffff:10.0.0.1",
    ],
)
def test_private_and_reserved_ranges_are_refused(address: str) -> None:
    assert is_private(ipaddress.ip_address(address))


@pytest.mark.parametrize("address", ["8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_pass(address: str) -> None:
    assert not is_private(ipaddress.ip_address(address))


def test_a_name_that_resolves_to_a_private_address_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(host: str, port: Any, **_: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 5432))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    with pytest.raises(AddressRefused) as refused:
        resolve("db.example.com", 5432)
    assert refused.value.message == (
        "db.example.com is on a private network, and private addresses aren't allowed here. "
        "Ask your administrator to allow them."
    )


def test_the_allow_setting_turns_the_guard_off(private_allowed: None) -> None:
    assert resolve("127.0.0.1", 5432).address == "127.0.0.1"


def test_an_unknown_host_says_so() -> None:
    with pytest.raises(AddressRefused) as refused:
        resolve("no-such-host.invalid", 5432)
    assert refused.value.message == "Couldn't find no-such-host.invalid. Check the host name."


# --- The routine against Postgres ----------------------------------------------------------------------


def test_the_local_postgres_is_refused_while_private_addresses_are_off(org_a: Org) -> None:
    result = data(signed_in(org_a).post("/connections/test", json=pg_form()))
    assert result["ok"] is False and result["failed_step"] == "address"
    assert "is on a private network" in result["message"]


def test_a_passing_test_reports_version_timing_and_warnings(org_a: Org, private_allowed: None) -> None:
    result = data(signed_in(org_a).post("/connections/test", json=pg_form()))
    assert result["ok"] is True, result
    # "Connected (PostgreSQL 18.6, 4 ms). <warnings>": the time appears once.
    assert re.match(r"^Connected \(PostgreSQL \d+(\.\d+)*, \d+ ms\)\. ", result["message"]), result["message"]
    assert "The connection to this server isn't encrypted." in result["message"]
    # The suite's own login owns the database, so it can change data.
    assert result["read_only_verified"] is False
    assert "This login can change data. Use a login that can only read." in result["warnings"]
    assert [s["step"] for s in result["steps"]] == ["address", "reach", "sign_in", "schema"]
    assert result["test_token"].startswith("ct_")


def test_a_read_only_login_passes_without_the_write_warning(org_a: Org, private_allowed: None, reader: str) -> None:
    result = data(signed_in(org_a).post("/connections/test", json=pg_form(username=reader, password=READER_PASSWORD)))
    assert result["ok"] is True, result
    assert result["read_only_verified"] is True
    assert result["warnings"] == [
        "The connection to this server isn't encrypted. Turn on SSL in the connection if the server supports it."
    ]


@pytest.mark.parametrize(
    ("overrides", "step", "message"),
    [
        (
            {"password": "wrong-password"},
            "sign_in",
            "Signing in failed: the username or password (or key) was refused.",
        ),
        ({"port": 1}, "reach", None),
        ({"database_name": "no_such_db"}, "open", 'Signed in, but couldn\'t open database "no_such_db".'),
        ({"host": "no-such-host.invalid"}, "address", "Couldn't find no-such-host.invalid. Check the host name."),
        ({"tls_enabled": True}, "encrypt", "The server doesn't support encrypted connections."),
    ],
)
def test_a_failing_test_names_the_step(
    org_a: Org, private_allowed: None, overrides: dict[str, Any], step: str, message: str | None
) -> None:
    result = data(signed_in(org_a).post("/connections/test", json=pg_form(**overrides)))
    assert result["ok"] is False
    assert result["failed_step"] == step, result
    if message:
        assert result["message"].startswith(message), result["message"]
    if step == "reach":
        assert result["message"] == (
            f"Couldn't reach {DB_URL.host} on port 1. "
            "Check the port and that the server accepts connections from this app."
        )


def test_a_form_test_token_makes_the_new_connection_tested(org_a: Org, private_allowed: None) -> None:
    api = signed_in(org_a)
    token = data(api.post("/connections/test", json=pg_form()))["test_token"]
    created = data(api.post("/connections", json={**pg_form(), "test_token": token}))
    assert created["status"] == "connected" and created["last_tested_at"] is not None
    # A token doesn't carry over to other values.
    other = data(api.post("/connections", json={**pg_form(name="Other", username="someone"), "test_token": token}))
    assert other["status"] == "untested"


def test_a_saved_connection_test_updates_its_health(org_a: Org, private_allowed: None) -> None:
    api = signed_in(org_a)
    created = data(api.post("/connections", json=pg_form()))
    passed = data(api.post(f"/connections/{created['id']}/test"))
    assert passed["ok"] is True
    assert passed["connection"]["status"] == "connected"
    assert passed["connection"]["read_only_verified"] is False
    data(api.patch(f"/connections/{created['id']}", json={**pg_form(), "password": "wrong-password"}))
    failed = data(api.post(f"/connections/{created['id']}/test"))
    assert failed["connection"]["status"] == "error"
    assert failed["connection"]["last_test_error"].startswith("Signing in failed")
    history = data(api.get(f"/connections/{created['id']}/health"))
    assert [h["status"] for h in history] == ["failed", "success"]


def test_postgres_metadata(org_a: Org, private_allowed: None) -> None:
    api = signed_in(org_a)
    created = data(api.post("/connections", json=pg_form()))
    reply = api.get(f"/connections/{created['id']}/schemas").json()
    assert "public" in reply["data"]
    assert "pg_catalog" not in reply["data"] and "information_schema" not in reply["data"]
    assert reply["meta"]["default_schema"] == "public"
    tables = data(api.get(f"/connections/{created['id']}/tables?schema=public"))
    assert {"name": "connections", "type": "table"} in tables
    columns = data(api.get(f"/connections/{created['id']}/columns?schema=public&table=connections"))
    by_name = {c["name"]: c for c in columns}
    assert by_name["id"]["primary_key"] is True and by_name["id"]["nullable"] is False
    assert by_name["organization_id"]["foreign_key"] is True


def test_metadata_of_an_unreachable_server_is_a_502(org_a: Org, private_allowed: None) -> None:
    api = signed_in(org_a)
    created = data(api.post("/connections", json=pg_form(password="wrong-password")))
    response = api.get(f"/connections/{created['id']}/schemas")
    assert response.status_code == 502
    assert error(response)["code"] == "connection_failed"


def test_tests_are_rate_limited(org_a: Org) -> None:
    api: Api = signed_in(org_a)
    for _ in range(10):
        api.post("/connections/test", json=pg_form())
    assert api.post("/connections/test", json=pg_form()).status_code == 429
