"""Currencies and exchange rates (app/fx): the rates API, CSV in and out, re-basing, the daily feed (stubbed, never the
network), money column tags, and amounts converted in charts, boards and under row and column rules."""

from __future__ import annotations

from typing import Any

import pytest

from app.config import get_settings
from app.data import currencies
from app.fx import feed
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_charts import new_chart
from tests.test_charts import preview as chart_preview
from tests.test_dashboards import new_dashboard, save, saved, tile
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_security_policies import analyst, role
from tests.test_security_policies import make as make_rule
from tests.test_sqllab import upload_demo

BY_REGION = {"x": "region", "y": ["revenue"], "metricAggregations": {"revenue": "sum"}}
TWO_CURRENCIES = "SELECT *, CASE WHEN region = 'Europe' THEN 'eur' ELSE 'USD' END AS cur FROM demo_sales"


def add_rate(api: Api, code: str, rate: float, day: str) -> dict[str, Any]:
    response = api.post("/fx/rates", json={"currency": code, "rate": rate, "effective_on": day})
    assert response.status_code == 201, response.text
    return dict(data(response))


def column(api: Api, dataset_id: int, name: str) -> dict[str, Any]:
    return next(c for c in data(api.get(f"/datasets/{dataset_id}/columns")) if c["column_name"] == name)


def patch_column(api: Api, dataset_id: int, name: str, **body: Any) -> Any:
    return api.patch(f"/datasets/{dataset_id}/columns/{column(api, dataset_id, name)['id']}", json=body)


def sums(reply: dict[str, Any]) -> dict[str, float | None]:
    return {r["region"]: (round(r["revenue"], 4) if r["revenue"] is not None else None) for r in reply["rows"]}


def two_currency_dataset(api: Api) -> int:
    """Demo sales with a `cur` column: Europe's rows say "eur" (lower case on purpose), the rest "USD"."""
    body = sql_body(upload_demo(api), name="Sales in two currencies", sql_text=TWO_CURRENCIES)
    dataset_id = int(create_dataset(api, body)["id"])
    assert patch_column(api, dataset_id, "sold_on", default_datetime=True).status_code == 200
    return dataset_id


# --- The list of currencies -------------------------------------------------------------------------------------------


def test_every_active_currency_is_offered_and_retired_ones_are_not(org_a: Org) -> None:
    options = data(signed_in(org_a).get("/workspace/preferences/options"))["currencies"]
    codes = {o["code"] for o in options}
    assert len(codes) == len(options) >= 150
    assert {"USD", "EUR", "INR", "JPY", "KWD", "XOF", "XCG", "ZWG", "SLE", "VES"} <= codes
    assert not codes & {"HRK", "CUC", "SLL", "ANG", "ZWL", "BGN", "XAU", "XTS", "XXX", "BOV"}
    by_code = {o["code"]: o for o in options}
    assert (by_code["JPY"]["minor_units"], by_code["KWD"]["minor_units"], by_code["EUR"]["minor_units"]) == (0, 3, 2)
    assert by_code["INR"]["label"] == "INR (₹ - Indian Rupee)"
    assert all(len(code) == 3 and code.isupper() for code in codes)
    assert currencies.known("EUR") and not currencies.known("eur") and not currencies.known("HRK")


# --- Rates ------------------------------------------------------------------------------------------------------------


def test_rates_are_added_checked_changed_and_removed(org_a: Org) -> None:
    api = signed_in(org_a)
    first = data(api.get("/fx"))
    assert (first["base"], first["currencies"], first["can_manage"]) == (None, [], True)
    assert first["feed"]["available"] is False and first["rate_mode"] == "row_date"
    workspace = first["workspace_currency"]

    eur = add_rate(api, "EUR", 0.9, "2026-01-01")
    assert (eur["currency"], eur["rate"], eur["effective_on"], eur["source"]) == ("EUR", 0.9, "2026-01-01", "manual")
    assert eur["updated_by_name"]
    overview = data(api.get("/fx"))
    assert overview["base"] == workspace  # the first rate fixes the base: the workspace currency at that moment
    [line] = overview["currencies"]
    assert (line["code"], line["latest_rate"], line["rate_count"], line["name"]) == ("EUR", 0.9, 1, "Euro")

    again = api.post("/fx/rates", json={"currency": "EUR", "rate": 0.91, "effective_on": "2026-01-01"})
    assert again.status_code == 409 and error(again)["code"] == "rate_exists"
    assert "1 Jan 2026" in error(again)["message"]
    bad = api.post("/fx/rates", json={"currency": workspace, "rate": 0, "effective_on": "soon"})
    assert bad.status_code == 400
    assert set(error(bad)["details"]["fields"]) == {"currency", "rate", "effective_on"}
    unknown = api.post("/fx/rates", json={"currency": "HRK", "rate": 7.5, "effective_on": "2026-01-01"})
    assert unknown.status_code == 400

    changed = data(api.put(f"/fx/rates/{eur['id']}", json={"rate": "0.92"}))
    assert changed["rate"] == 0.92
    add_rate(api, "EUR", 0.95, "2026-02-01")
    page = data(api.get("/fx/rates", params={"currency": "eur"}))
    assert page["total"] == 2 and [r["effective_on"] for r in page["items"]] == ["2026-02-01", "2026-01-01"]
    clash = api.put(f"/fx/rates/{eur['id']}", json={"effective_on": "2026-02-01"})
    assert clash.status_code == 409

    member = signed_in(org_a, "member")
    assert data(member.get("/fx"))["can_manage"] is False  # anyone reads (the board switcher lists them)
    gbp = {"currency": "GBP", "rate": 0.8, "effective_on": "2026-01-01"}
    assert member.post("/fx/rates", json=gbp).status_code == 403
    assert member.delete(f"/fx/rates/{eur['id']}").status_code == 403

    assert data(api.delete(f"/fx/rates/{eur['id']}"))["deleted"] is True
    assert api.delete(f"/fx/rates/{eur['id']}").status_code == 404
    assert data(api.get("/fx/rates"))["total"] == 1


def test_csv_import_checks_every_line_then_writes_and_exports(org_a: Org) -> None:
    api = signed_in(org_a)

    def send(text: str, dry_run: bool = False) -> Any:
        files = {"file": ("rates.csv", text.encode(), "text/csv")}
        return api.post("/fx/rates/import", files=files, data={"dry_run": str(dry_run).lower()})

    good = "Currency,Rate,Date\nEUR,0.9,2026-01-01\nINR,83.25,2026-01-01\nEUR,0.95,2026-02-01\n"
    dry = data(send(good, dry_run=True))
    assert (dry["written"], dry["added"], dry["errors"]) == (False, 3, [])
    assert data(api.get("/fx/rates"))["total"] == 0

    faulty = good + "XYZ,1,2026-01-01\nGBP,-2,2026-01-01\nEUR,0.99,2026-01-01\n"
    refused = data(send(faulty))
    assert refused["written"] is False
    assert [e["line"] for e in refused["errors"]] == [5, 6, 7]
    assert data(api.get("/fx/rates"))["total"] == 0  # one bad line writes nothing

    done = data(send(good))
    assert (done["written"], done["added"], done["updated"]) == (True, 3, 0)
    twice = data(send(good.replace("0.95", "0.96")))
    assert (twice["added"], twice["updated"], twice["unchanged"]) == (0, 1, 2)
    assert send("currency;rate\nEUR;1\n").status_code == 400  # no usable header

    exported = api.get("/fx/rates/export")
    assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/csv")
    lines = exported.text.strip().splitlines()
    assert lines[0] == "currency,rate,effective_on,source"
    assert "EUR,0.96,2026-02-01,import" in lines and "INR,83.25,2026-01-01,import" in lines


def test_changing_the_base_keeps_every_cross_rate(org_a: Org) -> None:
    api = signed_in(org_a)
    base = data(api.get("/fx"))["workspace_currency"]
    assert base == "USD"
    add_rate(api, "EUR", 0.8, "2026-01-01")
    add_rate(api, "INR", 80, "2026-01-01")
    add_rate(api, "EUR", 0.5, "2026-02-01")

    def rate(source: str, target: str, on: str) -> float:
        reply = data(api.get("/fx/convert", params={"amount": 1, "from": source, "to": target, "on": on}))
        assert reply["missing"] == [], reply
        return round(reply["converted"], 6)

    before = {pair: rate(*pair) for pair in [("EUR", "INR", "2026-01-15"), ("EUR", "INR", "2026-02-15"),
                                             ("USD", "EUR", "2026-02-15"), ("INR", "USD", "2026-01-15")]}  # fmt: skip
    assert before[("EUR", "INR", "2026-02-15")] == 160.0
    refused = api.put("/fx/settings", json={"base": "GBP"})
    assert refused.status_code == 400 and "base" in error(refused)["details"]["fields"]

    moved = data(api.put("/fx/settings", json={"base": "EUR"}))
    assert moved["base"] == "EUR"
    assert {c["code"] for c in moved["currencies"]} == {"USD", "INR"}
    assert {pair: rate(*pair) for pair in before} == before

    missing = data(api.get("/fx/convert", params={"amount": 5, "from": "GBP", "to": "EUR"}))
    assert (missing["converted"], missing["missing"]) == (None, ["GBP"])
    same = data(api.get("/fx/convert", params={"amount": 5, "from": "GBP", "to": "GBP"}))
    assert same["converted"] == 5
    assert data(api.put("/fx/settings", json={"rate_mode": "latest"}))["rate_mode"] == "latest"
    assert api.put("/fx/settings", json={"rate_mode": "weekly"}).status_code == 400

    # Back to USD: the typed rates come back exactly, and the history says who re-based.
    data(api.put("/fx/settings", json={"base": "USD"}))
    rows = {(r["currency"], r["effective_on"]): r for r in data(api.get("/fx/rates", params={"limit": 50}))["items"]}
    assert (rows[("INR", "2026-01-01")]["rate"], rows[("EUR", "2026-02-01")]["rate"]) == (80, 0.5)
    assert all(r["updated_by_name"] for r in rows.values())


# --- The daily feed (stubbed) -----------------------------------------------------------------------------------------

ECB = b"""<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
  xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
  <gesmes:subject>Reference rates</gesmes:subject>
  <Cube>
    <Cube time="2026-12-23"><Cube currency="USD" rate="1.0400"/><Cube currency="INR" rate="88.40"/>
      <Cube currency="GBP" rate="0.8320"/><Cube currency="HRK" rate="7.5"/></Cube>
    <Cube time="2026-12-24"><Cube currency="USD" rate="1.0500"/><Cube currency="INR" rate="89.25"/>
      <Cube currency="GBP" rate="0.8400"/></Cube>
  </Cube>
</gesmes:Envelope>"""


def test_the_feed_is_off_unless_the_server_sets_it_and_never_overwrites_people(
    org_a: Org, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    off = api.post("/fx/feed/run")
    assert off.status_code == 409 and error(off)["code"] == "feed_unavailable"
    assert api.put("/fx/settings", json={"feed_enabled": True}).status_code == 400

    monkeypatch.setattr(get_settings(), "fx_feed_url", "https://www.ecb.europa.eu/stats/eurofxref/test.xml")
    calls: list[int] = []

    def fetch() -> bytes:
        calls.append(1)
        return ECB

    monkeypatch.setattr(feed, "fetch", fetch)
    add_rate(api, "INR", 84, "2026-12-24")  # a person's own rate for that day stays
    card = data(api.put("/fx/settings", json={"feed_enabled": True}))["feed"]
    assert (card["available"], card["enabled"], card["source"]) == (True, True, "European Central Bank")

    run = data(api.post("/fx/feed/run"))
    # 2 days x 3 codes, less INR on the 24th (a manual rate there is kept)
    assert (run["added"], run["updated"], run["as_of"]) == (5, 0, "2026-12-24")
    page = {(r["currency"], r["effective_on"]): r for r in data(api.get("/fx/rates", params={"limit": 50}))["items"]}
    assert page[("INR", "2026-12-24")]["rate"] == 84 and page[("INR", "2026-12-24")]["source"] == "manual"
    assert page[("INR", "2026-12-23")]["rate"] == 85.0  # 88.40 / 1.04: re-quoted against the workspace's USD
    assert round(page[("EUR", "2026-12-24")]["rate"], 6) == round(1 / 1.05, 6)
    assert round(page[("GBP", "2026-12-24")]["rate"], 6) == 0.8
    assert ("HRK", "2026-12-23") not in page  # retired codes are skipped
    assert data(api.get("/fx"))["feed"]["last_error"] is None

    assert feed.nightly() == 1 and len(calls) == 2  # the beat: one fetch for every workspace that switched it on
    assert data(api.post("/fx/feed/run"))["added"] == 0

    def broken() -> bytes:
        raise ValueError("The rate feed sent more than 2 MB.")

    monkeypatch.setattr(feed, "fetch", broken)
    failed = api.post("/fx/feed/run")
    assert failed.status_code == 502
    assert "more than 2 MB" in data(api.get("/fx"))["feed"]["last_error"]


# --- Tagging money columns --------------------------------------------------------------------------------------------


def test_only_number_columns_from_the_source_carry_a_currency(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = two_currency_dataset(api)
    text = patch_column(api, dataset_id, "region", currency_code="EUR")
    assert text.status_code == 400 and "currency_code" in error(text)["details"]["fields"]
    assert patch_column(api, dataset_id, "revenue", currency_code="HRK").status_code == 400
    assert patch_column(api, dataset_id, "revenue", currency_column="nope").status_code == 400
    assert patch_column(api, dataset_id, "revenue", currency_column="revenue").status_code == 400

    tagged = data(patch_column(api, dataset_id, "revenue", currency_code="eur"))
    assert (tagged["currency_code"], tagged["currency_column"]) == ("EUR", None)
    per_row = data(patch_column(api, dataset_id, "revenue", currency_column="cur"))
    assert (per_row["currency_code"], per_row["currency_column"]) == (None, "cur")  # one clears the other
    cleared = data(patch_column(api, dataset_id, "revenue", currency_column=""))
    assert (cleared["currency_code"], cleared["currency_column"]) == (None, None)


# --- Converted amounts ------------------------------------------------------------------------------------------------


def test_charts_convert_tagged_money_at_each_months_rate(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = two_currency_dataset(api)
    stored = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    raw = sums(stored)
    assert stored["currency"] is None and stored["fx"] is None  # nothing tagged yet

    patch_column(api, dataset_id, "revenue", currency_code="EUR")
    no_rate = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    assert no_rate["currency"] == "USD" and set(sums(no_rate).values()) == {None}
    assert no_rate["fx"]["missing"] == ["EUR"] and "No rate for EUR" in no_rate["fx"]["note"]

    add_rate(api, "EUR", 0.8, "2025-12-01")  # 1 USD = 0.8 EUR, so 1 EUR = 1.25 USD
    one = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    assert sums(one) == {k: round(v * 1.25, 4) for k, v in raw.items()}
    assert one["fx"]["from"] == ["EUR"] and one["fx"]["mode"] == "row_date"
    assert one["fx"]["note"] == "Converted from EUR to USD at each month's average rate."

    # From 6 Jan the rate is 0.5: January's average weighs 5 days at 0.8 and 26 at 0.5.
    add_rate(api, "EUR", 0.5, "2026-01-06")
    monthly = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    assert sums(monthly) == {k: round(v * 31 / 17, 4) for k, v in raw.items()}
    assert "CASE WHEN" in monthly["summary"]["generated_sql"]

    api.put("/fx/settings", json={"rate_mode": "latest"})
    latest = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    assert sums(latest) == {k: round(v * 2, 4) for k, v in raw.items()}
    assert latest["fx"]["mode"] == "latest" and "latest rate (6 Jan 2026)" in latest["fx"]["note"]

    # "Show amounts in" the column's own currency: nothing to convert, but the reply names the currency.
    in_eur = data(chart_preview(api, dataset_id, "bar", {**BY_REGION, "currencyCode": "EUR"}))
    assert sums(in_eur) == raw and (in_eur["currency"], in_eur["fx"]) == ("EUR", None)
    in_inr = data(chart_preview(api, dataset_id, "bar", {**BY_REGION, "currencyCode": "INR"}))
    assert in_inr["currency"] == "INR" and in_inr["fx"]["missing"] == ["INR"]


def test_each_rows_own_currency_and_boards(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = two_currency_dataset(api)
    raw = sums(data(chart_preview(api, dataset_id, "bar", BY_REGION)))
    add_rate(api, "EUR", 0.5, "2025-12-01")
    add_rate(api, "INR", 80, "2025-12-01")
    patch_column(api, dataset_id, "revenue", currency_column="cur")

    mixed = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    expected = {k: round(v * 2, 4) if k == "Europe" else v for k, v in raw.items()}
    assert sums(mixed) == expected
    assert mixed["fx"]["per_row"] is True and mixed["fx"]["from"] == ["EUR"]  # the codes the rows hold, read
    assert mixed["fx"]["note"].startswith("Converted from each row's currency (EUR) to USD")

    chart_id = new_chart(api, dataset_id, name="Revenue by region", config=BY_REGION)["id"]
    board = new_dashboard(api, name="Sales in any currency")
    document = saved(api, board["id"], board["version"], layout_items=[tile("a", chart_id)])
    in_inr = data(api.post(f"/dashboards/{board['id']}/data", json={"currency": "INR"}))
    [shown] = in_inr["tiles"]
    assert (in_inr["currency"], shown["currency"]) == ("INR", "INR")
    assert sums(shown) == {k: round(v * 80, 4) for k, v in expected.items()}
    asked = data(api.post(f"/charts/{chart_id}/data", json={"currency": "EUR"}))
    assert sums(asked) == {k: round(v * 0.5, 4) for k, v in expected.items()}

    # A board default applies when the viewer picks nothing; a code the app doesn't know is refused on save.
    version, items = document["dashboard"]["version"], [tile("a", chart_id)]
    bad = save(api, board["id"], version, layout_items=items, settings={"currency": "HRK"})
    assert bad.status_code == 400 and "settings.currency" in error(bad)["details"]["fields"]
    saved(api, board["id"], version, layout_items=items, settings={"currency": "eur"})
    by_default = data(api.post(f"/dashboards/{board['id']}/data", json={}))
    assert by_default["currency"] == "EUR" and by_default["tiles"][0]["currency"] == "EUR"
    assert data(api.post(f"/dashboards/{board['id']}/data", json={"currency": "XYZ"}))["currency"] == "EUR"
    # A real code the switcher doesn't offer (no rate) falls back to the default too, not to empty amounts.
    assert data(api.post(f"/dashboards/{board['id']}/data", json={"currency": "JPY"}))["currency"] == "EUR"


def test_the_note_covers_only_what_the_chart_shows(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = two_currency_dataset(api)
    add_rate(api, "INR", 80, "2025-12-01")  # no EUR rate
    patch_column(api, dataset_id, "revenue", currency_column="cur")
    reply = data(chart_preview(api, dataset_id, "bar", BY_REGION))
    europe = sums(reply)
    assert europe["Europe"] is None and all(v is not None for k, v in europe.items() if k != "Europe")
    assert (reply["fx"]["from"], reply["fx"]["missing"]) == (["EUR"], ["EUR"])
    assert "No rate for EUR, so those amounts are empty." in reply["fx"]["note"]

    # A chart that reads no money column, or only amounts already in the shown currency, gets no note.
    by_count = {"x": "region", "y": ["id"], "metricAggregations": {"id": "count"}}
    counted = data(chart_preview(api, dataset_id, "bar", by_count))
    assert counted["currency"] == "USD" and counted["fx"] is None
    patch_column(api, dataset_id, "revenue", currency_code="USD")
    assert data(chart_preview(api, dataset_id, "bar", BY_REGION))["fx"] is None


def test_rules_still_apply_and_hidden_columns_stay_out(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = two_currency_dataset(api)
    add_rate(api, "EUR", 0.5, "2025-12-01")
    patch_column(api, dataset_id, "revenue", currency_column="cur")
    everyone = sums(data(chart_preview(api, dataset_id, "bar", BY_REGION)))

    member, role_id = analyst(org_a)
    make_rule(api, dataset_id, targets=role(role_id))  # Europe only, for the member's role
    europe = data(chart_preview(member, dataset_id, "bar", BY_REGION))
    assert sums(europe) == {"Europe": everyone["Europe"]}  # filtered and still converted

    make_rule(api, dataset_id, name="No categories", policy_type="cls", condition=None, hidden_columns=["category"],
              targets=role(role_id))  # fmt: skip
    hidden_other = chart_preview(member, dataset_id, "bar", BY_REGION)
    assert hidden_other.status_code == 200, hidden_other.text  # an unrelated hidden column doesn't break the layer
    assert sums(data(hidden_other)) == {"Europe": everyone["Europe"]}

    make_rule(api, dataset_id, name="No currency", policy_type="cls", condition=None, hidden_columns=["cur"],
              targets=role(role_id))  # fmt: skip
    no_code = chart_preview(member, dataset_id, "bar", BY_REGION)
    assert no_code.status_code == 200, no_code.text
    assert sums(data(no_code)) == {"Europe": None}  # the row's currency is hidden: its amount can't be placed
    hidden_note = data(no_code)["fx"]
    assert hidden_note["missing"] == [] and "each row's currency is hidden from you" in hidden_note["note"]
