"""What-if parameters and Story Deck slides (plan 05 4.12 and 4.14, built in plan 13 part E).

Parameters: definitions are checked on save; a data call's values are checked against them (defaults fill in,
sliders clamp, dropdowns only take their options); `{{param.key}}` in a chart's calculated field becomes a literal
the formula language parses, so a value can never become SQL; tokens without a value become NULL. Slides keep the
state they captured and are checked on save.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.core.envelope import ApiError
from app.dashboards import parameters as what_if
from app.exports import state as export_state
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_charts import new_chart
from tests.test_dashboards import datasets, new_dashboard, save, saved, tile
from tests.test_exports import csv_rows
from tests.test_sharing import create, token_of

DISCOUNT = {
    "key": "discount",
    "label": "Discount",
    "control": "slider",
    "type": "number",
    "default": 0.5,
    "min": 0,
    "max": 0.9,
    "step": 0.1,
}
REGION = {
    "key": "region",
    "label": "Region",
    "control": "dropdown",
    "type": "text",
    "default": "Europe",
    "options": ["Europe", "Asia Pacific", "North America"],
}


# --- The module -----------------------------------------------------------------------------------------------------


def test_definitions_are_checked() -> None:
    assert what_if.clean_definitions(None) == []
    clean = what_if.clean_definitions([DISCOUNT, REGION, {"key": "note", "label": "Note", "control": "input",
                                                          "type": "text", "default": "hi"}])  # fmt: skip
    assert [p["key"] for p in clean] == ["discount", "region", "note"]
    assert clean[0]["default"] == 0.5 and clean[0]["min"] == 0

    def refused(item: dict[str, Any]) -> str:
        with pytest.raises(ApiError) as caught:
            what_if.clean_definitions([item])
        return str(caught.value.details)

    assert "key" in refused({**DISCOUNT, "key": "9 lives"})
    assert "more than the minimum" in refused({**DISCOUNT, "min": 1, "max": 1})
    assert "step" in refused({**DISCOUNT, "step": 0})
    assert "A slider needs a number" in refused({**DISCOUNT, "type": "text"})
    assert "options" in refused({**REGION, "options": []})
    assert "default" in refused({**REGION, "default": "Mars"})
    with pytest.raises(ApiError):
        what_if.clean_definitions([DISCOUNT, {**DISCOUNT, "key": "Discount"}])  # keys are unique, any case


def test_values_fit_their_parameter() -> None:
    defs = what_if.clean_definitions([DISCOUNT, REGION])
    assert what_if.resolve(defs, {}) == {"discount": 0.5, "region": "Europe"}
    assert what_if.resolve(defs, {"discount": "0.2", "region": "Asia Pacific"}) == {
        "discount": 0.2,
        "region": "Asia Pacific",
    }
    # Out of range clamps; not a number or not an option falls back to the default.
    assert what_if.resolve(defs, {"discount": 7, "region": "Mars"}) == {"discount": 0.9, "region": "Europe"}
    assert what_if.resolve(defs, {"discount": "lots"})["discount"] == 0.5


def test_tokens_become_literals_the_formula_parses() -> None:
    assert what_if.substitute("SUM([revenue]) * (1 - {{param.discount}})", {"discount": 0.25}) == (
        "SUM([revenue]) * (1 - (0.25))"
    )
    assert what_if.substitute("{{ param.who }}", {"who": "O'Brien [x]"}) == "'O''Brien x'"
    assert what_if.substitute("{{param.gone}} + 1", {}) == "NULL + 1"
    assert what_if.literal(-3) == "(-3)" and what_if.literal(2.0) == "(2)"
    config = {"x": "region", "calculatedFields": [{"name": "n", "formula": "{{param.d}}"}]}
    assert what_if.apply(config, {"d": 1})["calculatedFields"][0]["formula"] == "(1)"
    assert config["calculatedFields"][0]["formula"] == "{{param.d}}"  # the stored config is untouched
    assert what_if.used_keys(config) == {"d"}


# --- On a dashboard -------------------------------------------------------------------------------------------------


def what_if_board(api: Api) -> tuple[int, int]:
    """A published dashboard whose bar shows revenue after the discount per "chosen region or other"."""
    grouped, _ = datasets(api)
    fields = [
        {"name": "net", "formula": "SUM([revenue]) * (1 - {{param.discount}})"},
        {"name": "side", "formula": "IF([region] = {{param.region}}, 'chosen', 'other')", "data_type": "text"},
    ]
    chart = new_chart(api, grouped, name="Net revenue", config={"x": "side", "y": ["net"], "calculatedFields": fields})
    board = new_dashboard(api, name="What if")
    saved(
        api, board["id"], board["version"], name="What if", publish=True,
        layout_items=[tile("a", chart["id"])], settings={"parameters": [DISCOUNT, REGION]},
    )  # fmt: skip
    return int(board["id"]), int(chart["id"])


def net_by_side(reply: dict[str, Any]) -> dict[str, float]:
    tile_rows = {t["key"]: t for t in reply["tiles"]}["a"]
    assert tile_rows["status"] == "ok", tile_rows
    return {r["side"]: round(float(r["net"]), 2) for r in tile_rows["rows"]}


def test_parameters_change_what_the_charts_show(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, chart_id = what_if_board(api)

    def run(parameters: dict[str, Any] | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"filters": {}}
        if parameters is not None:
            body["parameters"] = parameters
        response = api.post(f"/dashboards/{board_id}/data", json=body)
        assert response.status_code == 200, response.text
        return dict(data(response))

    defaults = run()
    assert defaults["parameters"] == {"discount": 0.5, "region": "Europe"}
    half = net_by_side(defaults)
    full = net_by_side(run({"discount": 0}))
    assert set(half) == {"chosen", "other"}
    assert half["chosen"] == pytest.approx(full["chosen"] / 2, rel=1e-6)
    assert net_by_side(run({"discount": 5}))["chosen"] == pytest.approx(full["chosen"] * 0.1, rel=1e-6)  # clamped

    # A text value is a quoted literal: quotes and brackets can't turn into SQL or columns.
    hostile = run({"region": "Europe' OR 1=1 --"})
    assert hostile["parameters"]["region"] == "Europe"  # not an option of the dropdown: the default
    assert net_by_side(hostile) == half

    # Outside the dashboard (the chart's own data), tokens are NULL and the chart still runs.
    preview = api.post(f"/charts/{chart_id}/data", json={})
    assert preview.status_code == 200, preview.text

    # Public visitors change the values too.
    token = token_of(create(api, board_id))
    visitor = Api("app.localhost")
    public = data(visitor.post(f"/public/dashboards/{token}/data", json={"filters": {}, "parameters": {"discount": 0}}))
    assert net_by_side(public) == full


def test_exports_follow_the_what_if_values_on_screen(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, chart_id = what_if_board(api)

    def csv_net(parameters: dict[str, Any] | None) -> dict[str, float]:
        body: dict[str, Any] = {"kind": "data", "dashboard_id": board_id, "item_key": "a"}
        if parameters is not None:
            body["parameters"] = parameters
        response = api.post(f"/charts/{chart_id}/exports/csv", json=body)
        assert response.status_code == 200, response.text
        return {row[0]: float(row[1]) for row in csv_rows(response.content)[1:]}

    half, full = csv_net(None), csv_net({"discount": 0})
    assert set(half) == {"chosen", "other"}
    assert half["chosen"] == pytest.approx(full["chosen"] / 2, rel=1e-6)

    # A PDF job keeps the values in its stored state (scalars only, at most 20).
    kept = export_state.clean({"parameters": {"discount": 0, "nested": {"a": 1}, "list": [1]}})
    assert kept["parameters"] == {"discount": 0}
    assert export_state.clean({"parameters": "nope"})["parameters"] == {}


def test_bad_parameter_definitions_are_refused_on_save(org_a: Org) -> None:
    api = signed_in(org_a)
    board = new_dashboard(api)
    reply = save(api, board["id"], board["version"], settings={"parameters": [{**DISCOUNT, "max": -1}]})
    assert reply.status_code == 400
    assert "settings.parameters.0.max" in error(reply)["details"]["fields"]


# --- Story Deck -----------------------------------------------------------------------------------------------------


def slide(slide_id: str, **extra: Any) -> dict[str, Any]:
    return {"id": slide_id, "title": "Regions", "tab": None, "filters": {"region": ["Europe"]},
            "cross_filters": [], "parameters": {"discount": 0.2}, "narrative": "Europe leads.", **extra}  # fmt: skip


def test_story_slides_keep_their_state_and_are_checked(org_a: Org) -> None:
    api = signed_in(org_a)
    board = new_dashboard(api)
    kept = saved(api, board["id"], board["version"], settings={"story": {"slides": [slide("s1"), slide("s2")]}})
    slides = kept["settings"]["story"]["slides"]
    assert [s["id"] for s in slides] == ["s1", "s2"]
    assert slides[0]["filters"] == {"region": ["Europe"]} and slides[0]["parameters"] == {"discount": 0.2}

    version = kept["dashboard"]["version"]
    too_long = save(api, board["id"], version, settings={"story": {"slides": [slide("s1", narrative="x" * 2001)]}})
    assert too_long.status_code == 400 and "narrative" in str(error(too_long))
    twice = save(api, board["id"], version, settings={"story": {"slides": [slide("s1"), slide("s1")]}})
    assert twice.status_code == 400
    many = save(api, board["id"], version, settings={"story": {"slides": [slide(f"s{i}") for i in range(51)]}})
    assert many.status_code == 400 and "50 slides" in str(error(many))
