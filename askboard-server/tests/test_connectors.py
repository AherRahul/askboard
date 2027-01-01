"""App connectors (plan 13 part C, sections 3.13 to 3.15, 4.10 to 4.12, 5.9, 6.12 and the Connectors tests of 7.3):
the five types in the picker and their forms, each type's test and copy (Google Sheets, Google Forms, Excel in
OneDrive or SharePoint, tally.so, TallyPrime through the program and on a private network), failures that keep the
last copy, "Update now", the every-minute beat, the Tally program's key and upload, "Your own account" sign-in,
SQL over the copy, rights and isolation between workspaces.

No test reaches the internet: respx answers every vendor call with the recorded replies in tests/fixtures/connectors
(see the README there: they follow the vendors' public references and must be checked against current docs)."""

from __future__ import annotations

import base64
import gzip
import importlib.util
import io
import json
import re
import time
import zipfile
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import openpyxl
import pandas as pd
import pytest
import respx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from sqlalchemy import delete, select

from app.api import connectors as connectors_api
from app.config import get_settings
from app.connectors import common, forms, google, microsoft, oauth, sync, tallyprime
from app.core import clock
from app.core.envelope import REQUIRED
from app.core.redis import get_redis
from app.db import platform_session
from app.models import AuditEntry, Connection, ConnectorAgentKey, Membership, MembershipRole, OAuthGrant
from app.plans import service as plans_service
from tests.conftest import Api, Org, browser, data, error, grant, signed_in
from tests.test_connections import POSTGRES_FORM
from tests.test_sqllab import results, run

FIXTURES = Path(__file__).parent / "fixtures" / "connectors"
SHEET_ID = "1AbCdEfGhIjKlMnOpQrStUv"
SHEET_LINK = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid=0"
FORM_ID = "1FaIpQLSdTestFormId0001"
FORM_LINK = f"https://docs.google.com/forms/d/{FORM_ID}/edit"
EXCEL_LINK = "https://bluebird.sharepoint.com/:x:/s/finance/EaBcDeFgHiJkLmNoPq?e=a1b2c3"
TENANT = "11111111-2222-3333-4444-555555555555"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def tally_xml(name: str) -> str:
    return (FIXTURES / f"tallyprime_{name}.xml").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@lru_cache(maxsize=1)
def service_account_json() -> str:
    pem = (
        rsa_key()
        .private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        .decode()
    )
    return json.dumps(
        {
            "type": "service_account",
            "client_email": "dataviz-reader@bluebird-test.iam.gserviceaccount.com",
            "private_key_id": "key-1",
            "private_key": pem,
            "token_uri": google.TOKEN_URL,
        }
    )


def sheets_form(name: str = "Sales sheet", **options: Any) -> dict[str, Any]:
    return {
        "name": name,
        "db_type": "google_sheets",
        "options": {"link": SHEET_LINK, "auth": "service_account", **options},
        "secrets": {"service_account_json": service_account_json()},
    }


def mock_google_token(mock: respx.MockRouter) -> respx.Route:
    return mock.post(google.TOKEN_URL).respond(200, json=fixture("google_token.json"))


def mock_sheets(mock: respx.MockRouter, *, status: int = 200, token: bool = True) -> respx.Route:
    """Google's token endpoint (unless the test answers it itself) and the Sheets API; returns batchGet's route."""
    if token:
        mock_google_token(mock)
    host = "sheets.googleapis.com"
    mock.route(method="GET", host=host, path=f"/v4/spreadsheets/{SHEET_ID}").respond(
        status, json=fixture("sheets_spreadsheet.json") if status == 200 else {"error": {"code": status}}
    )
    return mock.route(method="GET", host=host, path=f"/v4/spreadsheets/{SHEET_ID}/values:batchGet").respond(
        200, json=fixture("sheets_values.json")
    )


def connection(api: Api, connection_id: int) -> dict[str, Any]:
    return dict(data(api.get(f"/connections/{connection_id}")))


def wait_sync(api: Api, connection_id: int, timeout: float = 20.0) -> dict[str, Any]:
    """Until the copy's sync has finished and let go of its lock (syncs run in a thread in tests)."""
    deadline = time.monotonic() + timeout
    while True:
        row = connection(api, connection_id)
        if row["sync"]["status"] != "running" and not sync.is_running(connection_id):
            return row
        assert time.monotonic() < deadline, row["sync"]
        time.sleep(0.05)


def create(api: Api, body: dict[str, Any]) -> dict[str, Any]:
    response = api.post("/connections", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def history(api: Api, connection_id: int) -> list[dict[str, Any]]:
    return list(data(api.get(f"/connections/{connection_id}/syncs")))


def field_errors(response: httpx.Response) -> dict[str, str]:
    assert response.status_code == 400, response.text
    return dict(error(response)["details"]["fields"])


# --- The picker and the forms (3.13, 4.10, 4.11) ----------------------------------------------------------------------


def test_the_five_app_types_are_offered_with_their_forms(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    types = {t["db_type"]: t for t in data(api.get("/connections/types"))}
    for key in ("google_sheets", "google_forms", "excel_online", "tallyprime", "tally_forms"):
        assert types[key]["available"] is True and types[key]["kind"] == "app", key
        assert types[key]["category"] == "Apps & spreadsheets" and types[key]["shows_tls"] is False
    sheets = {f["name"]: f for f in types["google_sheets"]["fields"]}
    # "Your own account" appears only when sign-in is set up for the installation (4.10).
    assert [o["value"] for o in sheets["auth"]["options"]] == ["service_account", "open_link"]
    assert sheets["auth"]["default"] == "service_account"
    assert (
        sheets["open_link_note"]["kind"] == "note"
        and "readable by anyone with the link" in sheets["open_link_note"]["help"]
    )
    intervals = sheets["sync_interval"]["options"]
    assert len(intervals) == 8 and intervals[0] == {"value": "5m", "label": "Every 5 minutes"}
    assert (
        intervals[-1] == {"value": "manual", "label": "Only when I ask"} and sheets["sync_interval"]["default"] == "15m"
    )
    tally = {f["name"]: f for f in types["tallyprime"]["fields"]}
    assert [o["value"] for o in tally["reach"]["options"]] == ["program"]  # private networks are off
    assert tally["sync_interval"]["default"] == "1h" and types["tallyprime"]["default_port"] == 9000

    monkeypatch.setattr(get_settings(), "google_oauth_client_id", "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)
    types = {t["db_type"]: t for t in data(api.get("/connections/types"))}
    sheets = {f["name"]: f for f in types["google_sheets"]["fields"]}
    excel = {f["name"]: f for f in types["excel_online"]["fields"]}
    tally = {f["name"]: f for f in types["tallyprime"]["fields"]}
    assert [o["value"] for o in sheets["auth"]["options"]] == ["oauth", "service_account", "open_link"]
    assert "oauth" not in [o["value"] for o in excel["auth"]["options"]]  # Microsoft isn't set up
    assert [o["value"] for o in tally["reach"]["options"]] == ["program", "direct"]


def test_the_forms_check_links_keys_rows_and_dates(org_a: Org) -> None:
    api = signed_in(org_a)
    assert field_errors(api.post("/connections", json=sheets_form(link="https://example.com/sheet")))["link"] == (
        forms.NOT_A_SHEET
    )
    bad_key = {**sheets_form(), "secrets": {"service_account_json": '{"type": "service_account"}'}}
    assert field_errors(api.post("/connections", json=bad_key))["service_account_json"] == forms.NOT_A_KEY
    assert field_errors(api.post("/connections", json=sheets_form(header_row=0)))["header_row"] == forms.ROW_NUMBER
    not_offered = sheets_form(auth="oauth", oauth_grant_id="1")
    assert field_errors(api.post("/connections", json=not_offered))["auth"] == "Choose one of the options."
    responder = {
        "name": "Feedback",
        "db_type": "google_forms",
        "options": {"link": "https://docs.google.com/forms/d/e/1FAIpQLSdAbc/viewform"},
        "secrets": {"service_account_json": service_account_json()},
    }
    assert field_errors(api.post("/connections", json=responder))["link"] == forms.RESPONDER
    excel = {"name": "Book", "db_type": "excel_online", "options": {"link": "https://example.com/a.xlsx"}}
    assert field_errors(api.post("/connections", json=excel))["link"] == forms.NOT_EXCEL
    tally = {"name": "Tally", "db_type": "tallyprime", "options": {"vouchers_from": "2025-04-01"}}
    assert field_errors(api.post("/connections", json=tally))["vouchers_from"] == forms.DATE_FORMAT
    direct = {"name": "Tally", "db_type": "tallyprime", "host": "10.0.0.5", "options": {"reach": "direct"}}
    assert field_errors(api.post("/connections", json=direct))["reach"] == "Choose one of the options."
    signups = {"name": "Signups", "db_type": "tally_forms", "options": {"link": "https://tally.so/r/w2Ez1a"}}
    assert field_errors(api.post("/connections", json=signups))["api_key"] == REQUIRED
    with platform_session() as db:
        assert db.scalar(select(Connection.id).execution_options(skip_org_scope=True)) is None


# --- Building blocks (4.10, 4.12) -------------------------------------------------------------------------------------


def test_a_service_account_signs_its_own_jwt() -> None:
    key = json.loads(service_account_json())
    assertion = google.service_account_assertion(key, google.SHEETS_SCOPE, now=1_766_000_000)
    header, claims, signature = assertion.split(".")

    def decoded(part: str) -> Any:
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))

    assert decoded(header) == {"alg": "RS256", "typ": "JWT", "kid": "key-1"}
    assert decoded(claims) == {
        "iss": key["client_email"],
        "scope": google.SHEETS_SCOPE,
        "aud": google.TOKEN_URL,
        "iat": 1_766_000_000,
        "exp": 1_766_003_600,
    }
    raw = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
    rsa_key().public_key().verify(raw, f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())


def test_rows_become_named_typed_columns() -> None:
    rows: list[list[Any]] = [
        ["Monthly sales"],
        ["Region", "Sale date", "Amount", "", "Amount", "Paid on"],
        ["North", "05/01/2026", "1,250.50", None, 3, "2026-12-01T10:00:00.123Z"],
        [],
        ["South", "28/02/2026", "980", None, 4, "2026-12-02T08:15:00.000Z"],
    ]
    frame = common.frame_from_rows(rows, header_row=2)
    assert list(frame.columns) == ["Region", "Sale date", "Amount", "Amount_2", "Paid on"]
    assert len(frame) == 2  # the empty row is skipped
    assert frame["Sale date"].tolist() == [pd.Timestamp(2026, 1, 5), pd.Timestamp(2026, 2, 28)]  # day first
    assert frame["Amount"].tolist() == [1250.5, 980.0] and str(frame["Amount_2"].dtype) == "Int64"
    assert frame["Paid on"].iloc[0] == pd.Timestamp("2026-12-01T10:00:00.123Z")  # ISO read as written
    assert common.unique_names([common.table_name(t) for t in ["Orders", "orders", "Q1 / Q2"]]) == [
        "orders",
        "orders_2",
        "q1___q2",
    ]
    with pytest.raises(common.SyncFailed, match=re.escape('There\'s no tab called "Refunds".')):
        common.pick(["Orders", "Returns"], ["orders", "Refunds"])
    assert common.pick(["Orders", "Returns"], ["returns"]) == ["Returns"]


def test_vouchers_start_with_the_last_financial_year() -> None:
    assert common.last_financial_year_start(date(2026, 12, 21)) == date(2025, 4, 1)
    assert common.last_financial_year_start(date(2027, 2, 1)) == date(2025, 4, 1)
    assert common.last_financial_year_start(date(2027, 4, 1)) == date(2026, 4, 1)


def test_tally_replies_become_six_tables() -> None:
    replies = {
        "ledgers": tally_xml("ledgers"),
        "ledger_groups": tally_xml("groups"),
        "stock_items": tally_xml("stock_items"),
        "vouchers": tally_xml("vouchers"),
    }
    tables = {t.name: t.frame for t in tallyprime.tables_from_replies(replies)}
    assert list(tables) == ["ledgers", "ledger_groups", "stock_items", "vouchers", "voucher_entries", "voucher_items"]
    ledgers = tables["ledgers"]
    assert ledgers["name"].tolist() == ["Cash", "Sales", "Mehta Stores"]  # Tally's stray control character dropped
    assert ledgers["opening_balance"].tolist()[0] == -5000.0 and pd.isna(ledgers["opening_balance"].tolist()[1])
    assert tables["stock_items"].iloc[0]["closing_quantity"] == 80.0
    vouchers = tables["vouchers"]
    assert vouchers["date"].tolist() == [pd.Timestamp(2026, 4, 5), pd.Timestamp(2026, 4, 10)]
    assert vouchers["voucher_type"].tolist() == ["Sales", "Receipt"]
    assert len(tables["voucher_entries"]) == 5 and tables["voucher_entries"]["amount"].sum() == 0
    item = tables["voucher_items"].iloc[0]
    assert (item["stock_item"], item["quantity"], item["unit"], item["rate"]) == ("Steel bottle", 20.0, "Nos", 500.0)
    with pytest.raises(common.SyncFailed):  # no DTDs or entities, ever
        tallyprime.tables_from_replies({**replies, "ledgers": '<!DOCTYPE x [<!ENTITY a "b">]><ENVELOPE/>'})
    request = tallyprime.request_xml("vouchers", "Mehta & Sons", date(2025, 4, 1), tallyprime.TO_DATE)
    assert "<SVCURRENTCOMPANY>Mehta &amp; Sons</SVCURRENTCOMPANY>" in request
    assert "<SVFROMDATE>20250401</SVFROMDATE><SVTODATE>{TO_DATE}</SVTODATE>" in request


# --- Google Sheets: test, connect, copy, SQL, edit, failure (3.13, 3.14, 4.10, 4.11) ---------------------------------


def test_google_sheets_is_copied_tab_by_tab_and_read_with_sql(org_a: Org) -> None:
    api = signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock)
        tested = data(api.post("/connections/test", json=sheets_form()))
        assert tested["ok"] is True, tested
        assert tested["message"] == 'Opened the spreadsheet and read 3 rows from the tab "Orders".'
        assert [s["step"] for s in tested["steps"]] == ["source"]
        created = create(api, {**sheets_form(), "test_token": tested["test_token"]})
        assert (
            created["status"] == "connected" and created["sync"]["status"] == "running"
        )  # the first copy starts at once
        assert created["sync"]["interval"] == "15m"
        done = wait_sync(api, created["id"])
    copy = done["sync"]
    assert copy["status"] == "success" and copy["error"] is None
    assert (copy["table_count"], copy["row_count"]) == (2, 4)
    synced = datetime.fromisoformat(copy["synced_at"].replace("Z", "+00:00"))
    assert datetime.fromisoformat(copy["next_at"].replace("Z", "+00:00")) == synced + timedelta(minutes=15)
    assert [(t["name"], t["row_count"]) for t in done["tables"]] == [("orders", 3), ("returns", 1)]
    assert [c["name"] for c in done["tables"][0]["columns"]] == ["Order ID", "Order date", "Region", "Amount"]
    assert done["metadata_json"]["table_name"] == "Sales_sheet"  # the schema the copy shows
    assert done["secrets_set"] == ["service_account_json"] and "private_key" not in json.dumps(done)
    runs = history(api, created["id"])
    assert len(runs) == 1 and runs[0]["trigger"] == "initial" and runs[0]["status"] == "success"
    assert runs[0]["tables"] == [{"name": "orders", "rows": 3}, {"name": "returns", "rows": 1}]
    assert runs[0]["rows_total"] == 4

    # SQL Lab reads the copy with DuckDB, like a file connection (4.10).
    job = run(
        api, created["id"], 'SELECT count(*) AS orders, sum("Amount") AS total FROM orders WHERE "Region" = \'North\''
    )
    assert job["status"] == "succeeded", job
    assert results(api, job["id"])["rows"] == [{"orders": 2, "total": 2750.5}]

    # The list's card carries the copy's status line (3.14).
    item = next(c for c in data(api.get("/connections")) if c["id"] == created["id"])
    assert item["sync"]["table_count"] == 2 and item["sync"]["program"] is None


def test_an_edit_that_changes_what_is_read_starts_a_new_copy(org_a: Org) -> None:
    api = signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock)
        created = create(api, sheets_form())
        wait_sync(api, created["id"])
        # Only how often: no new copy, the next time moves.
        response = api.patch(
            f"/connections/{created['id']}", json={"options": {**sheets_form()["options"], "sync_interval": "1h"}}
        )
        assert response.status_code == 200, response.text
        assert data(response)["sync"]["status"] == "success" and data(response)["sync"]["interval"] == "1h"
        assert len(history(api, created["id"])) == 1
        # Tabs changed: a new copy with only that tab (3.14).
        options = {**sheets_form()["options"], "sync_interval": "1h", "tabs": "orders"}
        assert api.patch(f"/connections/{created['id']}", json={"options": options}).status_code == 200
        done = wait_sync(api, created["id"])
    assert [t["name"] for t in done["tables"]] == ["orders"]
    assert [r["trigger"] for r in history(api, created["id"])] == ["initial", "initial"]
    assert done["secrets_set"] == ["service_account_json"]  # a blank secret keeps the saved one


def test_a_failed_update_keeps_the_last_copy_and_is_audited(org_a: Org) -> None:
    api = signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock)
        created = create(api, sheets_form())
        wait_sync(api, created["id"])
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock, status=404)
        started = api.post(f"/connections/{created['id']}/sync")
        assert started.status_code == 202, started.text
        assert data(started)["status"] == "running" and data(started)["sync_id"] > 0
        done = wait_sync(api, created["id"])
    assert done["sync"]["status"] == "failed" and done["sync"]["error"] == google.SHEET_GONE
    assert done["sync"]["table_count"] == 2 and [t["name"] for t in done["tables"]] == ["orders", "returns"]
    runs = history(api, created["id"])
    assert [(r["trigger"], r["status"]) for r in runs] == [("manual", "failed"), ("initial", "success")]
    assert runs[0]["error"] == google.SHEET_GONE
    job = run(api, created["id"], "SELECT count(*) AS n FROM orders")  # the last good copy still answers
    assert results(api, job["id"])["rows"] == [{"n": 3}]
    with platform_session() as db:
        entry = db.scalar(
            select(AuditEntry)
            .where(AuditEntry.entity_type == "connection", AuditEntry.action == "sync_failed")
            .execution_options(skip_org_scope=True)
        )
        assert entry is not None and entry.after == {"error": google.SHEET_GONE, "trigger": "manual"}


def test_update_now_is_refused_while_one_runs_and_for_other_connections(org_a: Org) -> None:
    api = signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock)
        created = create(api, sheets_form())
        wait_sync(api, created["id"])
    get_redis().set(sync.lock_key(created["id"]), "1", ex=60)
    refused = api.post(f"/connections/{created['id']}/sync")
    assert refused.status_code == 409 and error(refused)["code"] == "sync_running"
    assert error(refused)["message"] == "An update is already running."
    get_redis().delete(sync.lock_key(created["id"]))
    server = create(api, POSTGRES_FORM)
    not_app = api.post(f"/connections/{server['id']}/sync")
    assert not_app.status_code == 400 and error(not_app)["code"] == "not_an_app_connection"
    assert server.get("sync") is None


def test_an_open_link_sheet_reads_the_csv_export(org_a: Org) -> None:
    api = signed_in(org_a)
    body = {"name": "Public prices", "db_type": "google_sheets", "options": {"link": SHEET_LINK, "auth": "open_link"}}
    with respx.mock(assert_all_called=False) as mock:
        export = mock.route(method="GET", host="docs.google.com", path=f"/spreadsheets/d/{SHEET_ID}/export").respond(
            200, text="Item,Price\nTea,20\nCoffee,35\n", headers={"content-type": "text/csv; charset=utf-8"}
        )
        created = create(api, body)
        done = wait_sync(api, created["id"])
        assert export.called
    assert done["sync"]["status"] == "success" and [t["name"] for t in done["tables"]] == ["sheet1"]
    assert done["tables"][0]["row_count"] == 2 and done["secrets_set"] == []


def test_a_tab_that_isnt_there_fails_the_test(org_a: Org) -> None:
    api = signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock)
        tested = data(api.post("/connections/test", json=sheets_form(tabs="Orders, Refunds")))
    assert tested["ok"] is False and tested["message"] == 'There\'s no tab called "Refunds".'
    assert tested["failed_step"] == "source" and tested["test_token"] is None


# --- Google Forms, Excel, tally.so (4.12) ---------------------------------------------------------------------------


def test_google_forms_answers_become_one_responses_table(org_a: Org) -> None:
    api = signed_in(org_a)
    body = {
        "name": "Event feedback",
        "db_type": "google_forms",
        "options": {"link": FORM_LINK, "sync_interval": "1d"},
        "secrets": {"service_account_json": service_account_json()},
    }

    def responses(request: httpx.Request) -> httpx.Response:
        second = request.url.params.get("pageToken") == "page-2"
        return httpx.Response(200, json=fixture("forms_responses_2.json" if second else "forms_responses_1.json"))

    with respx.mock(assert_all_called=False) as mock:
        token = mock_google_token(mock)
        mock.route(method="GET", host="forms.googleapis.com", path=f"/v1/forms/{FORM_ID}").respond(
            200, json=fixture("forms_form.json")
        )
        mock.route(method="GET", host="forms.googleapis.com", path=f"/v1/forms/{FORM_ID}/responses").mock(
            side_effect=responses
        )
        tested = data(api.post("/connections/test", json=body))
        assert tested["message"] == "Opened the form: 4 questions, and its answers can be read."
        created = create(api, body)
        done = wait_sync(api, created["id"])
        assertion = parse_qs(token.calls.last.request.content.decode())["assertion"][0]
        claims = json.loads(base64.urlsafe_b64decode(assertion.split(".")[1] + "=="))
        assert claims["scope"] == google.FORMS_SCOPE  # read-only scopes only (4.10)
    assert done["sync"]["status"] == "success" and done["sync"]["interval"] == "1d"
    table = done["tables"][0]
    assert table["name"] == "responses" and table["row_count"] == 2
    assert [c["name"] for c in table["columns"]] == [
        "response_id",
        "submitted_at",
        "respondent_email",
        "Your name",
        "Sessions attended",
        "Rate the venue [Food]",
        "Rate the venue [Seating]",
    ]
    job = run(api, created["id"], 'SELECT "Your name", "Sessions attended" FROM responses ORDER BY response_id')
    assert results(api, job["id"])["rows"] == [
        {"Your name": "Neha", "Sessions attended": "Keynote, Workshop"},
        {"Your name": "Arjun", "Sessions attended": None},
    ]


def workbook() -> bytes:
    book = openpyxl.Workbook()
    sales = book.active
    assert sales is not None
    sales.title = "Sales"
    sales.append(["Month", "Units", "Revenue"])
    sales.append(["Apr", 120, 60000])
    sales.append(["May", 95, 47500])
    targets = book.create_sheet("Targets")
    targets.append(["Month", "Target"])
    targets.append(["Apr", 100])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_an_excel_workbook_is_read_sheet_by_sheet(org_a: Org) -> None:
    api = signed_in(org_a)
    body = {
        "name": "Sales workbook",
        "db_type": "excel_online",
        "options": {"link": EXCEL_LINK, "auth": "app", "tenant_id": TENANT, "client_id": "app-1", "tabs": "sales"},
        "secrets": {"client_secret": "s3cret-Value-42"},
    }
    item_path = f"/v1.0/shares/{microsoft.share_id(EXCEL_LINK)}/driveItem"
    with respx.mock(assert_all_called=False) as mock:
        login = mock.route(
            method="POST", host="login.microsoftonline.com", path=f"/{TENANT}/oauth2/v2.0/token"
        ).respond(200, json=fixture("microsoft_token.json"))
        mock.route(method="GET", host="graph.microsoft.com", path=item_path).respond(
            200, json=fixture("graph_drive_item.json")
        )
        mock.route(method="GET", host="graph.microsoft.com", path=f"{item_path}/content").respond(
            200, content=workbook()
        )
        tested = data(api.post("/connections/test", json=body))
        assert tested["ok"] is True and tested["message"] == "Opened the workbook: 1 sheet to copy."
        assert parse_qs(login.calls.last.request.content.decode())["scope"] == [microsoft.GRAPH_SCOPE]
        created = create(api, body)
        done = wait_sync(api, created["id"])
    assert done["sync"]["status"] == "success"
    assert [(t["name"], t["row_count"]) for t in done["tables"]] == [("sales", 2)]
    assert "s3cret-Value-42" not in json.dumps(done)
    job = run(api, created["id"], 'SELECT sum("Revenue") AS revenue FROM sales')
    assert results(api, job["id"])["rows"] == [{"revenue": 107500}]


def test_tally_forms_submissions_are_paged_into_one_table(org_a: Org) -> None:
    api = signed_in(org_a)
    body = {
        "name": "Workshop sign-ups",
        "db_type": "tally_forms",
        "options": {"link": "https://tally.so/r/w2Ez1a"},
        "secrets": {"api_key": "tly-test-key"},
    }

    def pages(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer tly-test-key"
        page = request.url.params.get("page")
        return httpx.Response(200, json=fixture(f"tally_so_submissions_{page}.json"))

    with respx.mock(assert_all_called=False) as mock:
        mock.route(method="GET", host="api.tally.so", path="/forms/w2Ez1a").respond(
            200, json=fixture("tally_so_form.json")
        )
        mock.route(method="GET", host="api.tally.so", path="/forms/w2Ez1a/submissions").mock(side_effect=pages)
        tested = data(api.post("/connections/test", json=body))
        assert tested["message"] == 'The API key works and the form "Workshop sign-up" can be read.'
        created = create(api, body)
        done = wait_sync(api, created["id"])
    table = done["tables"][0]
    assert table["name"] == "submissions" and table["row_count"] == 2
    assert [c["name"] for c in table["columns"]] == ["submission_id", "submitted_at", "Full name", "Topics", "Seats"]
    job = run(api, created["id"], 'SELECT "Full name", "Topics", "Seats" FROM submissions ORDER BY submission_id')
    assert results(api, job["id"])["rows"] == [
        {"Full name": "Priya", "Topics": "SQL, Charts", "Seats": 2},
        {"Full name": "Rohan", "Topics": None, "Seats": 1},
    ]


def test_tally_forms_refuses_a_wrong_key(org_a: Org) -> None:
    api = signed_in(org_a)
    body = {
        "name": "Workshop sign-ups",
        "db_type": "tally_forms",
        "options": {"link": "https://tally.so/r/w2Ez1a"},
        "secrets": {"api_key": "wrong"},
    }
    with respx.mock(assert_all_called=False) as mock:
        mock.route(method="GET", host="api.tally.so", path="/forms/w2Ez1a").respond(
            401, json={"message": "Unauthorized"}
        )
        tested = data(api.post("/connections/test", json=body))
    assert (
        tested["ok"] is False
        and tested["message"]
        == "tally.so turned down the API key. Check the key under Settings > API keys in tally.so."
    )


# --- The beat (4.11) --------------------------------------------------------------------------------------------------


def test_the_beat_starts_due_copies_and_skips_paused_workspaces(
    org_a: Org, org_b: Org, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = signed_in(org_a), signed_in(org_b)
    with respx.mock(assert_all_called=False) as mock:
        mock_sheets(mock)
        due_one = create(a, sheets_form())
        manual = create(a, sheets_form("Asked only", sync_interval="manual"))
        paused = create(b, sheets_form())
        for api, row in ((a, due_one), (a, manual), (b, paused)):
            wait_sync(api, row["id"])
        assert connection(a, manual["id"])["sync"]["next_at"] is None  # "Only when I ask" never schedules
        with platform_session() as db:
            for row in db.scalars(select(Connection).execution_options(skip_org_scope=True)):
                row.next_sync_at = clock.now() - timedelta(minutes=1)
            db.commit()
        monkeypatch.setattr(plans_service, "jobs_paused", lambda db, org, feature=None: org == org_b.id)
        assert sync.due() == 1
        wait_sync(a, due_one["id"])
    assert [r["trigger"] for r in history(a, due_one["id"])] == ["schedule", "initial"]
    assert len(history(a, manual["id"])) == 1 and len(history(b, paused["id"])) == 1


# --- TallyPrime through the program (3.15, 4.12) ----------------------------------------------------------------------


def load_program() -> ModuleType:
    path = Path(__file__).parents[1] / "app" / "connectors" / "tally_program" / "askboard_tally.py"
    spec = importlib.util.spec_from_file_location("askboard_tally_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def program_upload(config: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> tuple[bytes, dict[str, str], list[str]]:
    """Run the real program once against a fake Tally; returns what it would send (body, headers) and its asks."""
    program = load_program()
    fixtures = {"ledgers": "ledgers", "ledger_groups": "groups", "stock_items": "stock_items", "vouchers": "vouchers"}
    asked: list[str] = []
    sent: dict[str, Any] = {}

    def ask_tally(url: str, body: str) -> str:
        asked.append(body)
        name = next(n for n in fixtures if f"<ID>DV{n.title().replace('_', '')}</ID>" in body)
        return tally_xml(fixtures[name])

    def urlopen(request: Any, timeout: int = 0) -> io.BytesIO:
        sent["body"], sent["headers"], sent["url"] = request.data, dict(request.header_items()), request.full_url
        return io.BytesIO(b'{"success": true}')

    monkeypatch.setattr(program, "ask_tally", ask_tally)
    monkeypatch.setattr(program.urllib.request, "urlopen", urlopen)
    assert program.send_once(config) == 15 * 60
    assert sent["url"] == config["server"]
    return sent["body"], sent["headers"], asked


def ingest(body: bytes, key: str, org: Org) -> httpx.Response:
    return browser(org).post(
        "/connectors/tally/ingest",
        content=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/gzip"},
    )


def test_the_tally_program_downloads_with_a_key_and_its_uploads_become_the_copy(
    org_a: Org, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    created = create(api, {"name": "Mehta books", "db_type": "tallyprime", "options": {"company": "Mehta Traders"}})
    assert created["sync"]["status"] is None and created["sync"]["interval"] == "manual"  # the program sends
    assert created["sync"]["program"] == {"has_key": False, "last_seen_at": None}
    tested = data(api.post(f"/connections/{created['id']}/test"))
    assert tested["ok"] is True and tested["message"] == "Waiting for the Tally program."
    refused = api.post(f"/connections/{created['id']}/sync")
    assert refused.status_code == 400 and error(refused)["code"] == "sent_by_program"

    download = api.post(f"/connections/{created['id']}/tally-program")
    assert download.status_code == 200 and download.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(download.content))
    assert sorted(archive.namelist()) == [
        "AskboardTally/README.txt",
        "AskboardTally/askboard_tally.py",
        "AskboardTally/config.json",
    ]
    config = json.loads(archive.read("AskboardTally/config.json"))
    assert config["server"] == f"http://{org_a.slug}.localhost:5173/api/v2/connectors/tally/ingest"
    assert config["connection_id"] == created["id"] and config["tally"] == "http://localhost:9000"
    assert sorted(config["requests"]) == ["ledger_groups", "ledgers", "stock_items", "vouchers"]
    assert "<SVFROMDATE>" in config["requests"]["vouchers"] and "{TO_DATE}" in config["requests"]["vouchers"]
    key = config["key"]
    with platform_session() as db:
        stored = db.scalar(select(ConnectorAgentKey).execution_options(skip_org_scope=True))
        assert stored is not None and stored.key_hash != key and len(stored.key_hash) == 64
        assert db.scalar(
            select(AuditEntry.id)
            .where(AuditEntry.entity_type == "tally_program", AuditEntry.action == "key_reset")
            .execution_options(skip_org_scope=True)
        )

    body, headers, asked = program_upload(config, monkeypatch)
    assert headers["Authorization"] == f"Bearer {key}" and headers["Content-type"] == "application/gzip"
    assert all("{TO_DATE}" not in b for b in asked) and f"{date.today():%Y%m%d}" in asked[-1]
    lines = [json.loads(line) for line in gzip.decompress(body).decode().splitlines()]
    assert [line["request"] for line in lines] == ["ledgers", "ledger_groups", "stock_items", "vouchers"]

    # Too large first (no upload has been accepted yet), then the real one.
    monkeypatch.setattr(connectors_api, "MAX_UPLOAD", 10)
    too_large = ingest(body, key, org_a)
    assert too_large.status_code == 413 and error(too_large)["code"] == "too_large"
    monkeypatch.undo()
    accepted = ingest(body, key, org_a)
    assert accepted.status_code == 202, accepted.text
    assert data(accepted)["accepted"] is True and data(accepted)["next_after"].endswith("Z")
    soon = ingest(body, key, org_a)  # "no more often than every 15 minutes"
    assert soon.status_code == 429 and error(soon)["code"] == "too_soon" and error(soon)["details"]["retry_after"] > 0
    done = wait_sync(api, created["id"])
    assert done["sync"]["status"] == "success", done["sync"]
    assert [(t["name"], t["row_count"]) for t in done["tables"]] == [
        ("ledgers", 3),
        ("ledger_groups", 2),
        ("stock_items", 1),
        ("vouchers", 2),
        ("voucher_entries", 5),
        ("voucher_items", 1),
    ]
    assert done["sync"]["program"]["has_key"] is True and done["sync"]["program"]["last_seen_at"]
    assert history(api, created["id"])[0]["trigger"] == "agent"
    tested = data(api.post(f"/connections/{created['id']}/test"))
    assert tested["message"] == "The Tally program last sent data just now."
    job = run(api, created["id"], "SELECT sum(amount) AS total FROM voucher_entries WHERE ledger = 'Sales'")
    assert results(api, job["id"])["rows"] == [{"total": 10000.0}]

    # A second download issues a fresh key and revokes the earlier one.
    again = zipfile.ZipFile(io.BytesIO(api.post(f"/connections/{created['id']}/tally-program").content))
    new_key = json.loads(again.read("AskboardTally/config.json"))["key"]
    assert new_key != key
    old = ingest(body, key, org_a)
    assert old.status_code == 401 and error(old)["code"] == "invalid_key"
    assert ingest(b"", "not-a-key", org_a).status_code == 401


def test_tally_on_a_private_network(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)
    api = signed_in(org_a)
    replies = {
        "Company": "companies",
        "Ledger": "ledgers",
        "Group": "groups",
        "StockItem": "stock_items",
        "Voucher": "vouchers",
    }

    def tally(request: httpx.Request) -> httpx.Response:
        body = request.content.decode()
        kind = next(k for k in replies if f"<TYPE>{k}</TYPE>" in body)
        return httpx.Response(200, text=tally_xml(replies[kind]))

    body = {
        "name": "Mehta books",
        "db_type": "tallyprime",
        "host": "127.0.0.1",
        "options": {"reach": "direct", "company": "Mehta Traders", "vouchers_from": "01-04-2026"},
    }
    with respx.mock(assert_all_called=False) as mock:
        mock.route(method="POST", host="127.0.0.1", port=9000).mock(side_effect=tally)
        tested = data(api.post("/connections/test", json=body))
        assert tested["ok"] is True and tested["message"] == "Tally answered with 1 company open."
        wrong = data(api.post("/connections/test", json={**body, "options": {**body["options"], "company": "Nobody"}}))
        assert wrong["ok"] is False and wrong["message"] == 'Tally has no company called "Nobody".'
        created = create(api, body)
        assert created["sync"]["interval"] == "1h" and created["sync"]["program"] is None
        done = wait_sync(api, created["id"])
    assert done["sync"]["status"] == "success" and done["sync"]["table_count"] == 6


# --- "Your own account" (4.10) ----------------------------------------------------------------------------------------


def id_token(email: str) -> str:
    def part(value: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256'})}.{part({'email': email, 'sub': '1077'})}.c2lnbmF0dXJl"


def google_token_endpoint(request: httpx.Request) -> httpx.Response:
    form = parse_qs(request.content.decode())
    if form["grant_type"] == ["authorization_code"]:
        return httpx.Response(
            200,
            json={
                "access_token": "ya29.first",
                "refresh_token": "1//refresh-token-77",
                "id_token": id_token("vikram.sheets@example.com"),
                "scope": "openid email https://www.googleapis.com/auth/spreadsheets.readonly",
            },
        )
    if form["grant_type"] == ["refresh_token"]:
        assert form["refresh_token"] == ["1//refresh-token-77"]
        return httpx.Response(200, json={"access_token": "ya29.from-refresh", "expires_in": 3599})
    return httpx.Response(200, json=fixture("google_token.json"))


def sign_in(api: Api) -> dict[str, Any]:
    start = api.get("/connectors/oauth/google/start", follow_redirects=False)
    assert start.status_code == 302, start.text
    location = urlparse(start.headers["location"])
    query = parse_qs(location.query)
    assert f"{location.scheme}://{location.netloc}{location.path}" == "https://accounts.google.com/o/oauth2/v2/auth"
    assert query["redirect_uri"] == ["http://app.localhost:5173/api/v2/connectors/oauth/google/callback"]
    assert query["access_type"] == ["offline"] and "spreadsheets.readonly" in query["scope"][0]
    state = query["state"][0]
    page = browser_without_session().get(f"/connectors/oauth/google/callback?code=code-1&state={state}")
    assert page.status_code == 200, page.text
    assert "script-src 'nonce-" in page.headers["content-security-policy"]
    again = browser_without_session().get(f"/connectors/oauth/google/callback?code=code-1&state={state}")
    assert again.status_code == 400 and "This sign-in expired." in again.text
    payload = json.loads(page.text.split("var reply = ", 1)[1].split(";\n", 1)[0])
    assert payload["type"] == "connector-oauth" and payload["account_email"] == "vikram.sheets@example.com"
    return dict(payload)


def browser_without_session() -> Api:
    return Api("app.localhost")


def test_your_own_account_signs_in_once_and_only_its_owner_uses_it(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "google_oauth_client_id", "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(get_settings(), "google_oauth_client_secret", "test-client-secret")
    grant(org_a, org_a.member.id, "databases.read", "databases.manage")
    vikram, asha = signed_in(org_a, "member"), signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        mock.post(google.TOKEN_URL).mock(side_effect=google_token_endpoint)
        batch = mock_sheets(mock, token=False)
        signed = sign_in(vikram)
        grant_row = data(vikram.get(f"/connectors/oauth/grants/{signed['grant_id']}"))
        assert grant_row == {
            "id": signed["grant_id"],
            "provider": "google",
            "account_email": "vikram.sheets@example.com",
            "mine": True,
            "revoked": False,
        }
        form = sheets_form(auth="oauth", oauth_grant_id=str(signed["grant_id"]))
        form["secrets"] = {}
        # Only the person who signed in may use the sign-in for a connection.
        assert field_errors(asha.post("/connections", json=form))["oauth_grant_id"] == oauth.CANT_USE
        created = create(vikram, form)
        done = wait_sync(vikram, created["id"])
        assert done["sync"]["status"] == "success", done["sync"]
        assert batch.calls.last.request.headers["authorization"] == "Bearer ya29.from-refresh"
    with platform_session() as db:
        stored = db.scalar(select(OAuthGrant).execution_options(skip_org_scope=True))
        assert stored is not None and b"refresh-token-77" not in stored.refresh_token_ct

    # Vikram leaves the workspace: the next update fails and says why.
    with platform_session() as db:
        membership = db.scalar(
            select(Membership)
            .where(Membership.organization_id == org_a.id, Membership.user_id == org_a.member.id)
            .execution_options(skip_org_scope=True)
        )
        assert membership is not None
        db.execute(
            delete(MembershipRole)
            .where(MembershipRole.membership_id == membership.id)
            .execution_options(skip_org_scope=True)
        )
        db.delete(membership)
        db.commit()
    with respx.mock(assert_all_called=False) as mock:
        mock.post(google.TOKEN_URL).mock(side_effect=google_token_endpoint)
        assert asha.post(f"/connections/{created['id']}/sync").status_code == 202
        done = wait_sync(asha, created["id"])
    assert done["sync"]["status"] == "failed" and done["sync"]["error"] == oauth.LEFT


def test_sign_in_is_not_offered_unless_set_up(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.get("/connectors/oauth/google/start", follow_redirects=False)
    assert response.status_code == 404


# --- Rights and isolation (6.12) ------------------------------------------------------------------------------------


def test_rights_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    body = {"name": "Mehta books", "db_type": "tallyprime", "options": {}}
    created = create(api, body)
    member = signed_in(org_a, "member")
    assert member.post(f"/connections/{created['id']}/sync").status_code == 403
    assert member.get(f"/connections/{created['id']}/syncs").status_code == 403
    assert member.post(f"/connections/{created['id']}/tally-program").status_code == 403
    grant(org_a, org_a.member.id, "databases.read")
    reader = signed_in(org_a, "member")
    assert reader.get(f"/connections/{created['id']}/syncs").status_code == 200
    assert reader.post(f"/connections/{created['id']}/tally-program").status_code == 403
    other = signed_in(org_b)
    for method, path in (
        ("POST", f"/connections/{created['id']}/sync"),
        ("GET", f"/connections/{created['id']}/syncs"),
        ("POST", f"/connections/{created['id']}/tally-program"),
    ):
        response = other.request(method, path)
        assert response.status_code == 404, (method, path, response.text)
    with platform_session() as db:
        grant_row = OAuthGrant(
            organization_id=org_a.id,
            user_id=org_a.admin.id,
            provider="google",
            account_email="asha@example.com",
            refresh_token_ct=b"x",
            key_version=1,
        )
        db.add(grant_row)
        db.commit()
        grant_id = grant_row.id
    assert other.get(f"/connectors/oauth/grants/{grant_id}").status_code == 404
    assert api.get(f"/connectors/oauth/grants/{grant_id}").status_code == 200
