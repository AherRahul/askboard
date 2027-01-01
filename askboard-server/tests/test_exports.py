"""Exports (plan 06 sections 3.12, 3.13, 4.7, 4.8 and 6.5, Tests).

Chromium is not in the api image, so `app.exports.pdf.render` is replaced by a stand-in that does what the
print page does: it reads the job's document and tile data through the two print calls with the render token,
then returns a small PDF. Jobs are taken off the queue (`jobs.dispatch`) and run in the test itself, so each
step can be checked in turn. The real Chromium render is covered by the Playwright spec (e2e/exports.spec.ts).

The board is the dashboards tests' one: tile "a" is a bar per region on the grouped dataset, tile "b" a daily
line on every row of "demo sales" (648 rows: 12 days, 6 regions, 9 categories).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from app.core import audit, clock
from app.datasets import source
from app.exports import csv_export, jobs, pdf, words
from app.exports.printing import TOKEN_REFUSED
from tests.conftest import Api, Org, browser, data, error, signed_in
from tests.test_charts import BAR, new_chart
from tests.test_dashboards import LINE, datasets, new_dashboard, region_filter, saved, tile

EUROPE = {"region": ["Europe"]}
PDF_BODY = {"paper": "letter", "orientation": "portrait", "colors": "light", "filters_in_words": True}
PRINT_HOST = "host.docker.internal"  # where the worker's Chromium opens the print page


# --- Helpers --------------------------------------------------------------------------------------------------------


def board(api: Api, aliases: dict[str, str] | None = None) -> tuple[int, int, int]:
    """The two-tile board; returns (dashboard id, bar chart id, line chart id)."""
    grouped, rows = datasets(api)
    bar_config = {**BAR, "columnAliases": aliases} if aliases else BAR
    bar = new_chart(api, grouped, name="Revenue by region", config=bar_config)["id"]
    line = new_chart(api, rows, name="Daily revenue", chart_type="line", config=LINE)["id"]
    made = new_dashboard(api, name="Sales overview")
    saved(
        api, made["id"], made["version"],
        layout_items=[tile("a", bar), tile("b", line, x=6)],
        filters=[region_filter(grouped)],
    )  # fmt: skip
    return int(made["id"]), int(bar), int(line)


@dataclass
class Queue:
    """Jobs taken off the queue instead of being handed to the worker."""

    ids: list[int] = field(default_factory=list)

    def __call__(self, job: Any) -> None:
        self.ids.append(int(job.id))


@pytest.fixture
def queue(monkeypatch: pytest.MonkeyPatch) -> Queue:
    taken = Queue()
    monkeypatch.setattr(jobs, "dispatch", taken)
    return taken


@pytest.fixture
def audited(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    seen: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(audit, "record", lambda event, **fields: seen.append((event, fields)))
    return seen


def fake_pdf(pages: int, text: str) -> bytes:
    page = b"<< /Type /Page /MediaBox [0 0 612 792] >>\n"
    return b"%PDF-1.7\n" + page * pages + text.encode() + b"\n%%EOF\n"


@dataclass
class Printed:
    url: str
    paper: str
    orientation: str
    document: dict[str, Any]
    tiles: dict[str, dict[str, Any]]


class Chromium:
    """Stands in for app.exports.pdf.render: opens the print page's two calls with the token, as the page does."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.printed: list[Printed] = []
        self.tokens: list[tuple[str, str]] = []  # (print path, token), to try again once the job is over

    def __call__(self, url: str, *, paper: str, orientation: str) -> pdf.Rendered:
        if self.fail:
            raise pdf.RenderFailed("Chromium crashed")
        parts = urlsplit(url)
        assert parts.fragment.startswith("token=")
        token = parts.fragment.removeprefix("token=")
        job = parse_qs(parts.query)["job"][0]
        page = Api(PRINT_HOST)
        sent = {"X-Render-Token": token}
        document = data(page.get(f"{parts.path}?job={job}", headers=sent))
        reply = data(page.post(f"{parts.path}/data?job={job}", json={}, headers=sent))
        self.tokens.append((f"{parts.path}?job={job}", token))
        self.printed.append(Printed(url, paper, orientation, document, {t["key"]: t for t in reply["tiles"]}))
        return pdf.Rendered(fake_pdf(2, document["filters_text"]), 2)


def run(job_id: int, monkeypatch: pytest.MonkeyPatch, chromium: Chromium) -> None:
    monkeypatch.setattr(pdf, "render", chromium)
    jobs.run_pdf(job_id)


def file_of(api: Api, url: str) -> Any:
    return api.client.get(url, headers={"X-CSRF-Token": api.csrf or ""})


def csv_rows(body: bytes) -> list[list[str]]:
    assert body.startswith("\ufeff".encode())
    text = body.decode("utf-8-sig")
    assert "\r\n" in text and "\n" not in text.replace("\r\n", "")
    return list(csv.reader(io.StringIO(text)))


def share_link(api: Api, dashboard_id: int, **body: Any) -> tuple[int, str]:
    """A public link on the board (published first); returns (link id, token)."""
    role = int(data(api.get(f"/dashboards/{dashboard_id}/share-options"))["default_role_id"])
    response = api.post(f"/dashboards/{dashboard_id}/share-links", json={"kind": "public", "role_id": role, **body})
    assert response.status_code == 201, response.text
    link = data(response)
    return int(link["id"]), str(link["url"]).rsplit("/", 1)[1]


def published(api: Api) -> int:
    board_id, _, _ = board(api)
    data(api.patch(f"/dashboards/{board_id}", json={"version": 2, "publish": True}))
    return board_id


# --- PDF from the app -----------------------------------------------------------------------------------------------


def test_a_pdf_prints_what_the_requester_saw_and_downloads_once_ready(
    org_a: Org, queue: Queue, audited: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    state = {"tab": None, "filters": EUROPE, "cross_filters": [], "tz": "Asia/Kolkata"}
    response = api.post(f"/dashboards/{board_id}/exports/pdf", json={**PDF_BODY, "state": state})
    assert response.status_code == 202, response.text
    started = data(response)
    assert started["status"] == "queued" and queue.ids == [started["job_id"]]
    job_id = started["job_id"]

    waiting = data(api.get(f"/exports/{job_id}"))
    assert waiting["status"] == "queued" and waiting["download_url"] is None

    chromium = Chromium()
    run(job_id, monkeypatch, chromium)
    [printed] = chromium.printed
    assert (printed.paper, printed.orientation) == ("letter", "portrait")
    assert printed.url.startswith(f"http://localhost:5173/print/dashboards/{board_id}?job={job_id}#token=")
    document = printed.document
    assert document["dashboard"]["name"] == "Sales overview"
    assert [t["key"] for t in document["tiles"]] == ["a", "b"]
    assert document["options"] == {
        "paper": "letter", "orientation": "portrait", "colors": "light", "cover": False, "filters_in_words": True,
    }  # fmt: skip
    assert document["filters_text"] == "Region is Europe"
    assert document["made"].startswith("Made ") and document["made"].endswith(" Asia/Kolkata")
    # The tiles ran under the requester's filters, as on screen.
    assert [r["region"] for r in printed.tiles["a"]["rows"]] == ["Europe"]
    assert printed.tiles["b"]["status"] == "ok" and printed.tiles["b"]["filtered"] is True

    done = data(api.get(f"/exports/{job_id}"))
    assert done["status"] == "done" and done["page_count"] == 2 and done["error"] is None
    assert re.fullmatch(r"Sales overview - \d{4}-\d{2}-\d{2}\.pdf", done["file_name"])
    assert done["download_url"].startswith(f"/api/v2/exports/{job_id}/file?expires=")

    got = file_of(api, done["download_url"])
    assert got.status_code == 200, got.text
    assert got.headers["content-type"] == "application/pdf"
    assert got.content.startswith(b"%PDF") and b"Region is Europe" in got.content
    assert quote(done["file_name"]) in got.headers["content-disposition"]
    assert ("export.pdf", 2) in [(event, fields.get("page_count")) for event, fields in audited]

    # The render token ended with the render.
    path, token = chromium.tokens[0]
    late = Api(PRINT_HOST).get(path, headers={"X-Render-Token": token})
    assert late.status_code == 401
    assert (error(late)["code"], error(late)["message"]) == ("render_token_invalid", TOKEN_REFUSED)


def test_the_download_is_only_for_the_person_who_asked(
    org_a: Org, org_b: Org, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    job_id = data(api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY))["job_id"]
    run(job_id, monkeypatch, Chromium())
    url = data(api.get(f"/exports/{job_id}"))["download_url"]

    member = signed_in(org_a, "member")
    assert member.get(f"/exports/{job_id}").status_code == 404
    assert file_of(member, url).status_code == 404
    stranger = signed_in(org_b)
    assert stranger.get(f"/exports/{job_id}").status_code == 404
    assert file_of(browser(org_a), url).status_code == 401  # no session

    edited = url.replace("sig=", "sig=x")
    assert file_of(api, edited).status_code == 403
    assert error(file_of(api, edited))["code"] == "download_link_invalid"
    later = url.replace("expires=", "expires=1")
    assert file_of(api, later).status_code == 403


def test_the_print_calls_need_the_running_jobs_token(org_a: Org, queue: Queue, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    other_id = new_dashboard(api, name="Another board")["id"]
    job_id = data(api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY))["job_id"]
    page = Api(PRINT_HOST)

    # Before the render starts there is no token at all.
    assert page.get(f"/print/dashboards/{board_id}?job={job_id}").status_code == 401
    seen: list[int] = []

    def chromium(url: str, *, paper: str, orientation: str) -> pdf.Rendered:
        token = urlsplit(url).fragment.removeprefix("token=")
        good, wrong = {"X-Render-Token": token}, {"X-Render-Token": "x" + token}
        seen.append(page.get(f"/print/dashboards/{board_id}?job={job_id}", headers=good).status_code)
        seen.append(page.get(f"/print/dashboards/{board_id}?job={job_id}", headers=wrong).status_code)
        seen.append(page.get(f"/print/dashboards/{other_id}?job={job_id}", headers=good).status_code)
        seen.append(page.get(f"/print/dashboards/{board_id}?job={job_id + 1}", headers=good).status_code)
        # Five minutes on, the token no longer works even though the job still runs.
        clock.freeze(datetime.now(UTC) + timedelta(minutes=6))
        seen.append(page.get(f"/print/dashboards/{board_id}?job={job_id}", headers=good).status_code)
        clock.reset()
        return pdf.Rendered(fake_pdf(1, "ok"), 1)

    monkeypatch.setattr(pdf, "render", chromium)
    jobs.run_pdf(job_id)
    assert seen == [200, 401, 401, 401, 401]


def test_a_failed_render_says_so(org_a: Org, queue: Queue, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    job_id = data(api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY))["job_id"]
    run(job_id, monkeypatch, Chromium(fail=True))
    failed = data(api.get(f"/exports/{job_id}"))
    assert failed["status"] == "failed" and failed["error"] == "The PDF couldn't be made. Try again."
    assert failed["download_url"] is None


def test_pdf_permission_dashboard_access_and_the_running_limit(org_a: Org, org_b: Org, queue: Queue) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    member = signed_in(org_a, "member")
    assert member.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY).status_code == 403
    assert signed_in(org_b).post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY).status_code == 404
    assert api.post("/dashboards/999999/exports/pdf", json=PDF_BODY).status_code == 404
    bad = api.post(f"/dashboards/{board_id}/exports/pdf", json={**PDF_BODY, "paper": "a3"})
    assert bad.status_code == 400 and error(bad)["code"] == "validation_error"

    for _ in range(3):
        assert api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY).status_code == 202
    fourth = api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY)
    assert fourth.status_code == 429 and error(fourth)["code"] == "too_many_exports"
    assert error(fourth)["message"] == jobs.TOO_MANY
    assert len(queue.ids) == 3


def test_files_last_24_hours_then_the_cleanup_deletes_them(
    org_a: Org, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    job_id = data(api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY))["job_id"]
    run(job_id, monkeypatch, Chromium())
    done = data(api.get(f"/exports/{job_id}"))
    assert file_of(api, done["download_url"]).status_code == 200
    assert jobs.cleanup() == 0  # nothing is old yet

    clock.freeze(datetime.now(UTC) + timedelta(hours=25))
    api = signed_in(org_a)  # a new session a day later: the link is bound to the person, not the session
    gone = file_of(api, done["download_url"])
    assert gone.status_code == 410 and error(gone)["code"] == "export_expired"
    assert jobs.cleanup() == 1
    assert api.get(f"/exports/{job_id}").status_code == 404


def test_a_job_stuck_for_15_minutes_is_failed_and_stops_counting(org_a: Org, queue: Queue) -> None:
    api = signed_in(org_a)
    board_id, _, _ = board(api)
    for _ in range(3):
        data(api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY))
    clock.freeze(datetime.now(UTC) + timedelta(minutes=16))
    jobs.cleanup()
    api = signed_in(org_a)
    stuck = data(api.get(f"/exports/{queue.ids[0]}"))
    assert stuck["status"] == "failed" and stuck["error"] == jobs.PDF_FAILED
    assert api.post(f"/dashboards/{board_id}/exports/pdf", json=PDF_BODY).status_code == 202


# --- PDF from a public page -----------------------------------------------------------------------------------------


def test_a_public_pdf_needs_the_links_download_switch_and_stays_with_the_link(
    org_a: Org, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id = published(api)
    _, no_download = share_link(api, board_id)
    link_id, token = share_link(api, board_id, filters_mode="locked", filter_state=EUROPE, allow_download=True)
    visitor = Api("localhost")

    refused = visitor.post(f"/public/dashboards/{no_download}/exports/pdf", json=PDF_BODY)
    assert refused.status_code == 403 and error(refused)["code"] == "download_not_allowed"
    assert visitor.post("/public/dashboards/not-a-token/exports/pdf", json=PDF_BODY).status_code == 404

    # The visitor asks for Asia, but the link's locked filter wins, as on its page; no cover page.
    asked = {"filters": {"region": ["Asia Pacific"]}, "cross_filters": [], "tab": None}
    response = visitor.post(f"/public/dashboards/{token}/exports/pdf", json={**PDF_BODY, "cover": True, "state": asked})
    assert response.status_code == 202, response.text
    job_id = data(response)["job_id"]
    chromium = Chromium()
    run(job_id, monkeypatch, chromium)
    [printed] = chromium.printed
    assert printed.document["options"]["cover"] is False
    assert printed.document["filters_text"] == "Region is Europe"
    assert [r["region"] for r in printed.tiles["a"]["rows"]] == ["Europe"]
    assert "summary" not in printed.tiles["a"] or not printed.tiles["a"]["summary"].get("generated_sql")

    done = data(visitor.get(f"/public/dashboards/{token}/exports/{job_id}"))
    assert done["status"] == "done"
    assert done["download_url"].startswith(f"/api/v2/public/dashboards/{token}/exports/{job_id}/file?")
    got = Api("localhost").client.get(done["download_url"])
    assert got.status_code == 200 and got.content.startswith(b"%PDF")

    # The job belongs to the link: not to another link, nor to anyone's session.
    assert visitor.get(f"/public/dashboards/{no_download}/exports/{job_id}").status_code == 403
    _, other = share_link(api, board_id, allow_download=True)
    assert visitor.get(f"/public/dashboards/{other}/exports/{job_id}").status_code == 404
    assert api.get(f"/exports/{job_id}").status_code == 404

    # Turning the switch off stops the polls and the downloads at once.
    data(api.patch(f"/share-links/{link_id}", json={"allow_download": False}))
    assert Api("localhost").client.get(done["download_url"]).status_code == 403


# --- CSV ------------------------------------------------------------------------------------------------------------


def test_chart_data_is_the_tiles_rows_under_the_page_filters(org_a: Org, audited: list[Any]) -> None:
    api = signed_in(org_a)
    board_id, bar, line = board(api, aliases={"region": "Sales region"})
    body = {"kind": "data", "dashboard_id": board_id, "item_key": "a", "filters": EUROPE}
    response = api.post(f"/charts/{bar}/exports/csv", json=body)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["x-export-rows"] == "1" and response.headers["x-export-truncated"] == "false"
    assert "filename*=UTF-8''Revenue%20by%20region%20-%20chart%20data.csv" in response.headers["content-disposition"]
    rows = csv_rows(response.content)
    assert rows[0][0] == "Sales region" and len(rows) == 2 and rows[1][0] == "Europe"
    assert float(rows[1][1]) > 0 and "," not in rows[1][1]  # unformatted
    assert ("export.csv_data", 1) in [(event, fields.get("row_count")) for event, fields in audited]

    # A day grain is written as plain dates; every region gives 12 days.
    daily = csv_rows(
        api.post(
            f"/charts/{line}/exports/csv", json={"kind": "data", "dashboard_id": board_id, "item_key": "b"}
        ).content
    )
    assert len(daily) == 13 and daily[1][0] == "2026-01-01"

    # The tile must show that chart, and the dashboard must be one the person can open.
    wrong = api.post(f"/charts/{line}/exports/csv", json={**body, "item_key": "a"})
    assert wrong.status_code == 404
    no_key = api.post(f"/charts/{bar}/exports/csv", json={"kind": "data", "dashboard_id": board_id})
    assert no_key.status_code == 400 and error(no_key)["details"]["fields"] == {
        "item_key": "Say which tile on the board."
    }


def test_chart_data_from_the_chart_editor_is_the_saved_chart(org_a: Org) -> None:
    api = signed_in(org_a)
    _, bar, _ = board(api)
    response = api.post(f"/charts/{bar}/exports/csv", json={"kind": "data"})
    assert response.status_code == 200, response.text
    rows = csv_rows(response.content)
    assert rows[0][0] == "region" and len(rows) == 1 + 6  # a bar per region, no dashboard filters


def test_dataset_rows_follow_the_filters_and_the_row_rules(
    org_a: Org, audited: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id, _, line = board(api)
    body = {"kind": "rows", "dashboard_id": board_id, "item_key": "b", "filters": EUROPE}
    response = api.post(f"/charts/{line}/exports/csv", json=body)
    assert response.status_code == 200, response.text
    assert "Daily%20revenue%20-%20rows.csv" in response.headers["content-disposition"]
    rows = csv_rows(response.content)
    header = rows[0]
    assert {"id", "sold_on", "region", "category", "revenue"} <= set(header)
    assert len(rows) == 1 + 12 * 9  # Europe: 12 days of 9 categories
    region = header.index("region")
    assert {r[region] for r in rows[1:]} == {"Europe"}
    assert ("export.csv_rows", 108) in [(event, fields.get("row_count")) for event, fields in audited]

    # A row rule (phase 07 plugs its rules in here) applies to the download too.
    def asia_only(db: Any, user_id: int, dataset: Any, sql: str) -> str:
        return f"SELECT * FROM ({sql}) AS secured WHERE region = 'Asia Pacific'"

    monkeypatch.setattr(source, "SECURITY_HOOKS", [asia_only])
    everything = csv_rows(api.post(f"/charts/{line}/exports/csv", json={**body, "filters": {}}).content)
    assert {r[region] for r in everything[1:]} == {"Asia Pacific"}


def test_large_dataset_rows_are_made_in_the_background_and_stop_at_the_cap(
    org_a: Org, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id, _, line = board(api)
    monkeypatch.setattr(csv_export, "DIRECT_ROWS", 100)
    monkeypatch.setattr(csv_export, "ROWS_CAP", 500)
    response = api.post(f"/charts/{line}/exports/csv", json={"kind": "rows", "dashboard_id": board_id, "item_key": "b"})
    assert response.status_code == 202, response.text
    job_id = data(response)["job_id"]
    assert queue.ids == [job_id]

    jobs.run_csv(job_id)
    done = data(api.get(f"/exports/{job_id}"))
    assert done["status"] == "done" and done["kind"] == "csv_rows"
    assert done["row_count"] == 500 and done["truncated"] is True
    assert done["file_name"] == "Daily revenue - rows.csv"
    got = file_of(api, done["download_url"])
    assert got.status_code == 200 and got.headers["content-type"].startswith("text/csv")
    assert len(csv_rows(got.content)) == 501


def test_csv_permissions(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    board_id, bar, _ = board(api)
    member = signed_in(org_a, "member")
    assert member.post(f"/charts/{bar}/exports/csv", json={"kind": "data"}).status_code == 403
    assert member.post(f"/charts/{bar}/exports/csv", json={"kind": "rows"}).status_code == 403
    on_board = {"kind": "data", "dashboard_id": board_id, "item_key": "a"}
    assert member.post(f"/charts/{bar}/exports/csv", json=on_board).status_code == 403
    assert signed_in(org_b).post(f"/charts/{bar}/exports/csv", json={"kind": "data"}).status_code == 404
    assert api.post(f"/charts/{bar}/exports/csv", json={**on_board, "dashboard_id": 999999}).status_code == 404
    assert api.post(f"/charts/{bar}/exports/csv", json={"kind": "everything"}).status_code == 400


# --- The pieces -----------------------------------------------------------------------------------------------------


def test_cells_are_plain_and_safe() -> None:
    cell = csv_export.cell
    assert [cell(None), cell(True), cell(1234567), cell(0.1 + 0.2), cell(1e21), cell(2.50)] == [
        "", "true", "1234567", "0.30000000000000004", "1000000000000000000000", "2.5",
    ]  # fmt: skip
    assert cell("2026-01-05T00:00:00") == "2026-01-05 00:00:00"
    assert cell("2026-01-05T00:00:00", date_only=True) == "2026-01-05"
    assert cell(datetime(2026, 1, 5, 14, 30, 5)) == "2026-01-05 14:30:05"
    assert cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and cell("-12.5") == "-12.5" and cell("@me") == "'@me"
    table = csv_export.Table(["Name", "Note"], [["Asha, R", 'said "hi"'], ["₹ 100", "line\nbreak"]])
    raw = csv_export.to_bytes(table)
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig") == 'Name,Note\r\n"Asha, R","said ""hi"""\r\n₹ 100,"line\nbreak"\r\n'


def test_filters_in_words() -> None:
    specs = [
        {"key": "category", "name": "Category", "kind": "single_value"},
        {"key": "day", "name": "Order date", "kind": "date_range"},
        {"key": "amount", "name": "Amount", "kind": "numeric_range"},
        {"key": "secret", "name": "Secret", "kind": "single_value", "hidden": True},
    ]
    values = {
        "category": "Bath & body",
        "day": {"preset": "last_30_days"},
        "amount": {"min": 10.0, "max": None},
        "secret": "x",
    }
    cross = [{"source_key": "p", "column": "method", "label": "Payment method", "value": "UPI"}]
    said = words.sentence(specs, values, cross, {"p": "Orders by payment method"})
    assert said == (
        "Category is Bath & body; Order date is Last 30 days; Amount is at least 10; "
        "Payment method = UPI (from Orders by payment method)"
    )
    assert words.sentence(specs, {}, [], {}) == "No filters"
    assert words.value_words("date_range", {"from": "2026-10-01", "to": "2026-12-31"}) == "01-10-2026 to 31-12-2026"
    assert words.value_words("multi_value", list("abcdefghijkl")) == "a, b, c, d, e, f, g, h, i, j and 2 more"
    moment = datetime(2026, 12, 23, 8, 35, tzinfo=UTC)
    assert words.made_line(moment, "Asia/Kolkata") == "Made 23-12-2026 14:05 Asia/Kolkata"


def test_file_names_and_page_counts() -> None:
    moment = datetime(2026, 12, 21, 20, 0, tzinfo=UTC)
    assert jobs.pdf_name("Sales 2026", moment, "Asia/Kolkata") == "Sales 2026 - 2026-12-22.pdf"
    assert jobs.pdf_name('Q4: "North/South"?', moment, "UTC") == "Q4 North South - 2026-12-21.pdf"
    assert jobs.pdf_name("   ", moment, "UTC") == "Board - 2026-12-21.pdf"
    assert pdf.count_pages(fake_pdf(3, "x") + b"<< /Type /Pages /Count 3 >>") == 3
    assert pdf.sheet_mm("letter", "landscape") == (279.4, 215.9)
