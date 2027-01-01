"""Dashboards (plan 05 sections 4 to 6, Tests).

The charts read the uploaded "demo sales" file (648 rows: 12 days from 1 January 2026, 6 regions, 9
categories) through two datasets: the trial's grouped one (region, category, revenue, days) and every row
(id, sold_on, region, category, revenue). Members hold no permissions until phase 07, so the reader side is
checked through the public page and `?draft=false`.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.charts import query
from app.core import clock
from app.core.envelope import ApiError
from app.dashboards import data as dashboard_data
from app.dashboards import filters, layout, refresh
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_charts import new_chart
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_sqllab import upload_demo

ROWS_SQL = "SELECT * FROM demo_sales"
LINE = {"x": "sold_on", "y": ["revenue"], "metricAggregations": {"revenue": "sum"}, "timeGrain": "day"}


def datasets(api: Api) -> tuple[int, int]:
    """The grouped dataset and the every-row dataset, on one uploaded connection."""
    connection_id = upload_demo(api)
    grouped = int(create_dataset(api, sql_body(connection_id))["id"])
    rows = int(create_dataset(api, sql_body(connection_id, name="Demo rows", sql_text=ROWS_SQL))["id"])
    return grouped, rows


def new_dashboard(api: Api, **body: Any) -> dict[str, Any]:
    response = api.post("/dashboards", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def tile(
    key: str, chart_id: int | None, x: int = 0, y: int = 0, w: int = 6, h: int = 6, **extra: Any
) -> dict[str, Any]:
    return {"item_key": key, "kind": "chart", "ref_id": chart_id, "x": x, "y": y, "w": w, "h": h, **extra}


def region_filter(dataset_id: int, **extra: Any) -> dict[str, Any]:
    return {"key": "region", "name": "Region", "kind": "multi_value", "dataset_id": dataset_id, "column": "region",
            **extra}  # fmt: skip


def save(api: Api, dashboard_id: int, base_version: int, **body: Any) -> Any:
    payload = {"base_version": base_version, "name": "Sales overview", "tabs": [], "layout_items": [], "filters": []}
    payload.update(body)
    return api.put(f"/dashboards/{dashboard_id}/document", json=payload)


def saved(api: Api, dashboard_id: int, base_version: int, **body: Any) -> dict[str, Any]:
    response = save(api, dashboard_id, base_version, **body)
    assert response.status_code == 200, response.text
    return dict(data(response))


def two_chart_board(api: Api) -> tuple[int, dict[str, Any], int, int]:
    """A dashboard with a bar per region on the grouped dataset (tile "a") and a daily line on the rows (tile "b")."""
    grouped, rows = datasets(api)
    bar = new_chart(api, grouped, name="Revenue by region")["id"]
    line = new_chart(api, rows, name="Daily revenue", chart_type="line", config=LINE)["id"]
    board = new_dashboard(api, name="Sales overview")
    document = saved(
        api, board["id"], board["version"],
        layout_items=[tile("a", bar), tile("b", line, x=6)],
        filters=[region_filter(grouped)],
    )  # fmt: skip
    return board["id"], document, grouped, rows


# --- Create, list and the document ----------------------------------------------------------------------------------


def test_create_names_untitled_dashboards_in_turn_and_lists_them(org_a: Org) -> None:
    api = signed_in(org_a)
    first = new_dashboard(api)
    second = new_dashboard(api)
    assert (first["name"], second["name"]) == ("Untitled board", "Untitled board 2")
    assert first["slug"] != second["slug"]
    assert (first["version"], first["publish_state"], first["is_published"]) == (1, "draft-only", False)
    assert first["created_by_user"]["name"].startswith("Admin")
    named = new_dashboard(api, name="  Sales overview ", description="Weekly numbers")
    assert (named["name"], named["slug"]) == ("Sales overview", "sales-overview")

    listed = api.get("/dashboards?page_size=2")
    assert listed.json()["meta"]["total"] == 3 and len(data(listed)) == 2
    found = data(api.get("/dashboards?q=weekly"))
    assert [d["name"] for d in found] == ["Sales overview"]
    assert {"chart_count", "filter_count", "is_favorite"} <= set(found[0])
    bad_sort = api.get("/dashboards?sort=colour")
    assert bad_sort.status_code == 400

    blank = api.post("/dashboards", json={"name": "   "})
    assert blank.status_code == 400
    assert api.post("/dashboards", json={"settings": {"theme": "neon"}}).status_code == 400


def test_save_and_load_the_document(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, document, grouped, _ = two_chart_board(api)
    assert document["dashboard"]["version"] == 2
    assert [(i["item_key"], i["kind"]) for i in document["layout_items"]] == [("a", "chart"), ("b", "chart")]
    assert {c["name"] for c in document["charts"].values()} == {"Revenue by region", "Daily revenue"}
    # An empty target list reaches every tile whose dataset has the column.
    assert document["filters"][0]["resolved_targets"] == ["a", "b"]
    assert document["filters"][0]["ui_type"] == "multi-select"
    assert document["can"]["edit"] is True

    loaded = data(api.get(f"/dashboards/{board_id}/document"))
    assert loaded["layout_items"] == document["layout_items"]
    by_slug = data(api.get(f"/dashboards/by-slug/{loaded['dashboard']['slug']}/document"))
    assert by_slug["dashboard"]["id"] == board_id
    listed = data(api.get("/dashboards"))[0]
    assert (listed["chart_count"], listed["filter_count"]) == (2, 1)

    # Blocks need no chart, and a tile left without a key gets one.
    blocks = [
        {"kind": "header", "x": 0, "y": 0, "w": 12, "h": 2, "config": {"text": "Revenue"}},
        {"item_key": "t1", "kind": "text", "x": 0, "y": 2, "w": 6, "h": 3, "config": {"markdown": "**Notes**"}},
    ]
    again = saved(api, board_id, 2, layout_items=blocks, filters=[region_filter(grouped)])
    keys = [i["item_key"] for i in again["layout_items"]]
    assert keys[1] == "t1" and keys[0] and keys[0] != "t1"
    assert again["filters"][0]["resolved_targets"] == []


def test_a_stale_save_is_refused_with_who_saved_last(org_a: Org) -> None:
    api = signed_in(org_a)
    board = new_dashboard(api)
    saved(api, board["id"], 1, name="First")
    stale = save(api, board["id"], 1, name="Second")
    assert stale.status_code == 409
    problem = error(stale)
    assert problem["code"] == "version_conflict"
    assert problem["details"]["current_version"] == 2 and problem["details"]["updated_by"]


def test_layout_and_filter_checks(org_a: Org) -> None:
    api = signed_in(org_a)
    grouped, rows = datasets(api)
    chart = new_chart(api, grouped)["id"]
    board_id = new_dashboard(api)["id"]

    def code(**body: Any) -> str:
        response = save(api, board_id, 1, **body)
        assert response.status_code == 422, response.text
        return str(error(response)["code"])

    assert code(layout_items=[tile("a", chart), tile("b", chart, x=3)]) == "layout_overlap"
    assert code(layout_items=[tile("a", chart, x=10)]) == "layout_out_of_bounds"
    assert code(layout_items=[tile("a", chart, w=1)]) == "layout_out_of_bounds"
    assert code(layout_items=[tile("a", None)]) == "chart_not_found"
    assert code(layout_items=[tile("a", 99999)]) == "chart_not_found"
    many = [tile(f"t{i}", chart, x=(i % 2) * 6, y=(i // 2) * 2, h=2) for i in range(101)]
    assert code(layout_items=many) == "too_many_tiles"
    assert code(filters=[region_filter(grouped, column="sold_on")]) == "filter_column_missing"
    assert code(filters=[region_filter(grouped, required=True)]) == "filter_default_required"
    cycle = [
        region_filter(grouped, dependency="category"),
        {"key": "category", "name": "Category", "dataset_id": grouped, "column": "category", "dependency": "region"},
    ]
    assert code(filters=cycle) == "filter_dependency_cycle"
    assert code(filters=[region_filter(grouped, dependency="nope")]) == "filter_dependency_invalid"
    bad_preset = {"key": "day", "name": "Day", "kind": "date_range", "dataset_id": rows, "column": "sold_on",
                  "default": {"preset": "next_century"}}  # fmt: skip
    assert save(api, board_id, 1, filters=[bad_preset]).status_code == 400
    # The same tiles on different tabs don't overlap.
    tabs = [{"key": "t1", "name": "One"}, {"key": "t2", "name": "Two"}]
    ok = saved(api, board_id, 1, tabs=tabs, layout_items=[tile("a", chart, tab="t1"), tile("b", chart, tab="t2")])
    assert [i["tab"] for i in ok["layout_items"]] == ["t1", "t2"]


# --- Publishing, versions and restore -------------------------------------------------------------------------------


def test_publish_keeps_readers_on_the_published_version(org_a: Org) -> None:
    api = signed_in(org_a)
    board = new_dashboard(api, name="Plan")
    board_id = board["id"]
    first = saved(api, board_id, 1, name="Plan v1", publish=True)["dashboard"]
    assert (first["publish_state"], first["is_published"], first["published_version"]) == ("published", True, 2)

    draft = saved(api, board_id, 2, name="Plan v2")["dashboard"]
    assert (draft["publish_state"], draft["published_version"], draft["version"]) == ("published-with-draft", 2, 3)
    latest = data(api.get(f"/dashboards/{board_id}/view"))
    assert (latest["showing"], latest["dashboard"]["name"]) == ("latest", "Plan v2")
    published = data(api.get(f"/dashboards/{board_id}/view?draft=false"))
    assert (published["showing"], published["dashboard"]["name"]) == ("published", "Plan v1")

    # Publishing from the card, without a save, publishes the latest version as a new one.
    out = data(api.patch(f"/dashboards/{board_id}", json={"version": 3, "publish": True}))
    assert (out["publish_state"], out["published_version"], out["version"]) == ("published", 4, 4)
    off = data(api.patch(f"/dashboards/{board_id}", json={"version": 4, "publish": False}))
    assert (off["is_published"], off["published_version"]) == (False, None)
    assert data(api.get(f"/dashboards/{board_id}/view?draft=false"))["showing"] == "latest"
    stale = api.patch(f"/dashboards/{board_id}", json={"version": 1, "publish": True})
    assert stale.status_code == 409


def test_versions_list_details_and_restore(org_a: Org) -> None:
    api = signed_in(org_a)
    grouped, _ = datasets(api)
    chart = new_chart(api, grouped)["id"]
    board_id = new_dashboard(api, name="History")["id"]
    saved(api, board_id, 1, name="History", layout_items=[tile("a", chart), tile("b", chart, x=6)])
    saved(api, board_id, 2, name="History", layout_items=[tile("a", chart)], filters=[region_filter(grouped)])

    versions = api.get(f"/dashboards/{board_id}/versions")
    assert versions.json()["meta"]["total"] == 3
    items = data(versions)
    assert [v["version"] for v in items] == [3, 2, 1]
    assert [v["change_summary"] for v in items] == [
        "Removed 1 tile, added 1 filter",
        "Added 2 tiles",
        "Created board",
    ]
    assert items[0]["is_current"] is True and items[1]["is_current"] is False
    detail = data(api.get(f"/dashboards/{board_id}/versions/2"))
    assert len(detail["document"]["layout_items"]) == 2
    assert api.get(f"/dashboards/{board_id}/versions/9").status_code == 404

    restored = data(api.post(f"/dashboards/{board_id}/versions/2/restore", json={"base_version": 3}))
    assert restored["version"] == 4
    document = data(api.get(f"/dashboards/{board_id}/document"))
    assert len(document["layout_items"]) == 2 and document["filters"] == []
    assert data(api.get(f"/dashboards/{board_id}/versions"))[0]["change_summary"].startswith("Restored version 2")
    stale = api.post(f"/dashboards/{board_id}/versions/1/restore", json={"base_version": 3})
    assert stale.status_code == 409


def test_old_versions_are_pruned_to_the_last_hundred(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = new_dashboard(api)["id"]
    for version in range(1, 106):
        saved(api, board_id, version, name=f"Name {version}")
    listed = api.get(f"/dashboards/{board_id}/versions?page_size=100")
    assert listed.json()["meta"]["total"] == 100
    assert data(listed)[-1]["version"] == 7


# --- Favourites, archive, delete, duplicate -------------------------------------------------------------------------


def test_favorites_archive_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    keep = new_dashboard(api, name="Keep")["id"]
    other = new_dashboard(api, name="Other")["id"]
    assert data(api.put(f"/dashboards/{keep}/favorite")) == {"is_favorite": True}
    assert [d["id"] for d in data(api.get("/dashboards?favorites=true"))] == [keep]
    assert data(api.delete(f"/dashboards/{keep}/favorite")) == {"is_favorite": False}
    assert data(api.get("/dashboards?favorites=true")) == []

    archived = data(api.patch(f"/dashboards/{other}", json={"is_archived": True}))
    assert archived["is_archived"] is True
    assert [d["id"] for d in data(api.get("/dashboards"))] == [keep]
    assert [d["id"] for d in data(api.get("/dashboards?archived=true"))] == [other]

    assert data(api.delete(f"/dashboards/{keep}")) == {"id": keep, "deleted": True}
    assert api.get(f"/dashboards/{keep}/view").status_code == 404
    # A deleted name is free again.
    assert new_dashboard(api, name="Keep")["slug"] == "keep"


def test_deleted_dashboards_are_purged_after_30_days(org_a: Org) -> None:
    from app.dashboards import service
    from app.db import platform_session
    from app.models import Dashboard

    api = signed_in(org_a)
    board_id = new_dashboard(api)["id"]
    api.delete(f"/dashboards/{board_id}")
    with platform_session() as db:
        assert service.purge_deleted(db) == 0
    clock.freeze(datetime.now(UTC) + timedelta(days=31))
    with platform_session() as db:
        assert service.purge_deleted(db) == 1
        assert db.get(Dashboard, board_id) is None


def test_duplicate_with_and_without_chart_copies(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(api)
    plain = data(api.post(f"/dashboards/{board_id}/duplicate", json={}))
    assert plain["name"] == "Sales overview (copy)" and plain["publish_state"] == "draft-only"
    same = data(api.get(f"/dashboards/{plain['id']}/document"))
    original = data(api.get(f"/dashboards/{board_id}/document"))
    assert set(same["charts"]) == set(original["charts"])
    assert len(same["filters"]) == 1

    deep = data(api.post(f"/dashboards/{board_id}/duplicate", json={"name": "Deep copy", "copy_charts": True}))
    copied = data(api.get(f"/dashboards/{deep['id']}/document"))
    assert not set(copied["charts"]) & set(original["charts"])
    assert len(copied["charts"]) == 2


# --- Saved views ----------------------------------------------------------------------------------------------------


def test_saved_views_keep_one_default_and_unique_names(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = new_dashboard(api)["id"]
    state = {"filters": {"region": ["Europe"]}, "tab": None}
    europe = api.post(
        f"/dashboards/{board_id}/saved-views", json={"name": "Europe", "state": state, "is_default": True}
    )
    assert europe.status_code == 201
    europe_id = data(europe)["id"]
    taken = api.post(f"/dashboards/{board_id}/saved-views", json={"name": "EUROPE"})
    assert taken.status_code == 409 and error(taken)["code"] == "name_taken"
    asia = data(api.post(f"/dashboards/{board_id}/saved-views", json={"name": "Asia", "is_default": True}))
    views = {v["name"]: v["is_default"] for v in data(api.get(f"/dashboards/{board_id}/saved-views"))}
    assert views == {"Europe": False, "Asia": True}

    renamed = data(api.patch(f"/dashboards/{board_id}/saved-views/{europe_id}", json={"name": "EU"}))
    assert renamed["name"] == "EU" and renamed["state"] == state
    clash = api.patch(f"/dashboards/{board_id}/saved-views/{europe_id}", json={"name": "asia"})
    assert clash.status_code == 409
    assert data(api.delete(f"/dashboards/{board_id}/saved-views/{asia['id']}"))["deleted"] is True
    assert [v["name"] for v in data(api.get(f"/dashboards/{board_id}/saved-views"))] == ["EU"]


# --- Tile data ------------------------------------------------------------------------------------------------------


def test_one_call_runs_every_tile_with_the_filters(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(api)
    everything = data(api.post(f"/dashboards/{board_id}/data", json={}))
    by_key = {t["key"]: t for t in everything["tiles"]}
    assert {t["status"] for t in everything["tiles"]} == {"ok"}
    assert len(by_key["a"]["rows"]) == 6 and len(by_key["b"]["rows"]) == 12
    assert (by_key["a"]["filtered"], everything["applied_filters"]) == (False, {"region": None})
    assert by_key["a"]["summary"]["generated_sql"]

    europe = data(api.post(f"/dashboards/{board_id}/data", json={"filters": {"region": ["Europe"]}}))
    tiles = {t["key"]: t for t in europe["tiles"]}
    assert [r["region"] for r in tiles["a"]["rows"]] == ["Europe"]
    assert tiles["a"]["filtered"] is True and tiles["b"]["filtered"] is True
    # Each day of the line now adds up only Europe's 9 categories.
    europe_day = tiles["b"]["rows"][0]["revenue"]
    all_day = {t["key"]: t for t in everything["tiles"]}["b"]["rows"][0]["revenue"]
    assert europe_day < all_day

    one = data(api.post(f"/dashboards/{board_id}/data", json={"tile_keys": ["b"]}))
    assert [t["key"] for t in one["tiles"]] == ["b"]


def test_a_failing_tile_does_not_stop_the_others(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    board_id, _, _, rows = two_chart_board(api)
    real_run = dashboard_data.chart_service.run

    def run(db: Any, user_id: int, dataset: Any, **kwargs: Any) -> Any:
        if dataset.id == rows:  # only tile "b" reads the every-row dataset
            raise ApiError(422, "query_failed", "The database said no.")
        return real_run(db, user_id, dataset, **kwargs)

    monkeypatch.setattr(dashboard_data.chart_service, "run", run)
    reply = data(api.post(f"/dashboards/{board_id}/data", json={}))
    tiles = {t["key"]: t for t in reply["tiles"]}
    assert tiles["a"]["status"] == "ok" and tiles["a"]["rows"]
    assert tiles["b"]["status"] == "error"
    assert tiles["b"]["error"] == {"code": "query_failed", "message": "The database said no."}


def test_cross_filters_and_ignored_filters(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, document, grouped, rows = two_chart_board(api)
    clicked = {"source_key": "a", "column": "region", "value": "Asia Pacific"}
    reply = data(api.post(f"/dashboards/{board_id}/data", json={"cross_filters": [clicked]}))
    tiles = {t["key"]: t for t in reply["tiles"]}
    assert tiles["a"]["filtered"] is False and len(tiles["a"]["rows"]) == 6  # a chart never filters itself
    assert tiles["b"]["filtered"] is True

    # A date filter aimed at both tiles: the grouped dataset has no sold_on, so that pair is reported.
    day = {"key": "day", "name": "Day", "kind": "date_range", "dataset_id": rows, "column": "sold_on",
           "targets": ["a", "b"]}  # fmt: skip
    items = [{**i, "ref_id": i["chart_id"]} for i in document["layout_items"]]
    saved(api, board_id, 2, layout_items=items, filters=[region_filter(grouped), day])
    picked = {"day": {"from": "2026-01-03", "to": "2026-01-04"}}
    reply = data(api.post(f"/dashboards/{board_id}/data", json={"filters": picked}))
    assert reply["ignored_filters"] == [{"filter": "day", "tile": "a"}]
    line = {t["key"]: t for t in reply["tiles"]}["b"]
    assert len(line["rows"]) == 2  # the end day is included


def test_editors_draw_unsaved_tiles(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    board_id, document, grouped, _ = two_chart_board(api)
    bar = next(i["chart_id"] for i in document["layout_items"] if i["item_key"] == "a")
    unsaved = {"layout_items": [tile("new", bar)], "filters": [region_filter(grouped)]}
    body = {"document": unsaved, "filters": {"region": ["Europe"]}}
    reply = data(api.post(f"/dashboards/{board_id}/data", json=body))
    assert [t["key"] for t in reply["tiles"]] == ["new"]
    assert [r["region"] for r in reply["tiles"][0]["rows"]] == ["Europe"]
    options = data(api.post(f"/dashboards/{board_id}/filters/region/options", json={"document": unsaved}))
    assert options["total"] == 6
    # Another workspace's chart id finds nothing here.
    other = signed_in(org_b)
    other_board = new_dashboard(other)["id"]
    stolen = data(other.post(f"/dashboards/{other_board}/data", json={"document": unsaved}))
    assert stolen["tiles"][0]["status"] == "error"


def test_filter_options_count_rows_under_the_other_filters(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, document, grouped, _ = two_chart_board(api)
    items = [{**i, "ref_id": i["chart_id"]} for i in document["layout_items"]]
    category = {"key": "category", "name": "Category", "dataset_id": grouped, "column": "category"}
    saved(api, board_id, 2, layout_items=items, filters=[region_filter(grouped), category])

    regions = data(api.post(f"/dashboards/{board_id}/filters/region/options", json={}))
    assert regions["total"] == 6 and regions["truncated"] is False
    assert {o["count"] for o in regions["options"]} == {9}
    narrowed = data(
        api.post(f"/dashboards/{board_id}/filters/category/options", json={"values": {"region": ["Europe"]}})
    )
    assert narrowed["total"] == 9 and {o["count"] for o in narrowed["options"]} == {1}
    found = data(api.post(f"/dashboards/{board_id}/filters/category/options", json={"q": "pho"}))
    assert [o["value"] for o in found["options"]] == ["Phones"]
    cut = data(api.post(f"/dashboards/{board_id}/filters/category/options", json={"limit": 3}))
    assert len(cut["options"]) == 3 and cut["truncated"] is True
    assert api.post(f"/dashboards/{board_id}/filters/nope/options", json={}).status_code == 404


# --- The filter compiler --------------------------------------------------------------------------------------------

COLUMNS = {1: {"region", "category", "revenue"}, 2: {"region", "sold_on", "revenue"}}
TILES = [
    {"key": "a", "dataset_id": 1, "config": {"columnAliases": {"region": "Area"}}},
    {"key": "b", "dataset_id": 2, "config": {}},
]


def compiled(specs: list[dict[str, Any]], picked: dict[str, Any] | None = None, **extra: Any) -> filters.Compiled:
    return filters.compile_filters(specs, TILES, lambda d: COLUMNS[d], picked, **extra)


def spec(key: str, kind: str, column: str, **extra: Any) -> dict[str, Any]:
    return {"key": key, "kind": kind, "column": column, "targets": [], **extra}


def test_values_become_conditions_per_kind() -> None:
    assert filters.conditions("multi_value", "region", ["Europe"]) == [
        {"column": "region", "op": "in", "value": ["Europe"]}
    ]
    assert filters.conditions("single_value", "region", "Europe") == [
        {"column": "region", "op": "=", "value": "Europe"}
    ]
    assert filters.conditions("numeric_range", "revenue", {"min": 10}) == [
        {"column": "revenue", "op": ">=", "value": 10}
    ]
    assert filters.conditions("date_range", "sold_on", {"preset": "last_7_days"}) == [
        {"column": "sold_on", "op": "date_range", "value": {"preset": "last_7_days"}}
    ]
    assert filters.clean_value("multi_value", ["", None, "A", {"x": 1}]) == ["A"]
    assert filters.clean_value("single_value", ["B", "C"]) == "B"
    assert filters.clean_value("numeric_range", {"min": True, "max": 5}) == {"max": 5}
    assert filters.clean_value("date_range", "all_time") is None
    assert filters.clean_value("date_range", {"from": "2026-01-03T10:00:00", "to": ""}) == {"from": "2026-01-03"}


def test_the_compiler_follows_the_column_targets_and_defaults() -> None:
    region = spec("region", "multi_value", "region")
    category = spec("category", "multi_value", "category", targets=["a", "b"])
    result = compiled([region, category], {"region": ["Europe"], "category": ["Audio"]})
    assert result.applied == {"region": ["Europe"], "category": ["Audio"]}
    assert [c["column"] for c in result.tiles["a"].extra] == ["region", "category"]
    assert [c["column"] for c in result.tiles["b"].extra] == ["region"]
    assert result.ignored == [{"filter": "category", "tile": "b"}]
    # An empty target list skips tiles without the column quietly.
    quiet = compiled([spec("category", "multi_value", "category")], {"category": ["Audio"]})
    assert quiet.ignored == [] and quiet.tiles["b"].filtered is False

    locked = spec("region", "single_value", "region", default="Asia Pacific", locked=True)
    assert compiled([locked], {"region": "Europe"}).applied == {"region": "Asia Pacific"}
    required = spec("region", "single_value", "region", default="Africa", required=True)
    assert compiled([required], {"region": None}).applied == {"region": "Africa"}
    optional = spec("region", "single_value", "region", default="Africa")
    assert compiled([optional], {"region": None}).applied == {"region": None}
    assert compiled([optional]).applied == {"region": "Africa"}
    assert compiled([region], {"region": ["Europe"]}, skip_filter="region").tiles["a"].extra == []


def test_cross_filters_map_aliases_and_grains() -> None:
    by_alias = compiled([], cross_filters=[{"source_key": "a", "column": "Area", "value": "Europe"}])
    assert by_alias.tiles["a"].extra == []
    assert by_alias.tiles["b"].extra == [{"column": "region", "op": "=", "value": "Europe"}]
    month = filters.cross_conditions({"value": "2026-02-01T00:00:00", "grain": "month"}, "sold_on")
    assert month == [{"column": "sold_on", "op": "date_range", "value": {"start": "2026-02-01", "end": "2026-02-28"}}]
    quarter = filters.cross_conditions({"value": "2026-10-01", "grain": "quarter"}, "sold_on")
    assert quarter[0]["value"] == {"start": "2026-10-01", "end": "2026-12-31"}
    assert filters.cross_conditions({"value": None}, "region") == [{"column": "region", "op": "is_null"}]
    assert filters.cross_conditions({"value": ["A", "B"]}, "region")[0]["op"] == "in"
    assert filters.resolved_targets(spec("x", "multi_value", "sold_on"), TILES, lambda d: COLUMNS[d]) == ["b"]


def test_the_new_date_presets() -> None:
    today = date(2026, 12, 23)  # a Wednesday
    assert query.preset_bounds("this_week", today) == (date(2026, 12, 21), date(2026, 12, 28))
    assert query.preset_bounds("this_week", today, week_start=6) == (date(2026, 12, 20), date(2026, 12, 27))
    assert query.preset_bounds("last_week", today) == (date(2026, 12, 14), date(2026, 12, 21))
    assert query.preset_bounds("last_14_days", today) == (date(2026, 12, 10), date(2026, 12, 24))
    assert query.preset_bounds("last_quarter", today) == (date(2026, 7, 1), date(2026, 10, 1))
    assert query.preset_bounds("last_12_months", today) == (date(2026, 1, 1), date(2027, 1, 1))
    assert query.preset_bounds("year_to_date", today) == (date(2026, 1, 1), date(2026, 12, 24))
    assert query.date_bounds({"preset": "all_time"}, "UTC") == (None, None)


# --- Layout helpers -------------------------------------------------------------------------------------------------


def test_layout_helpers() -> None:
    items = [{"item_key": "a", "tab": None, "x": 0, "y": 0, "w": 6, "h": 6},
             {"item_key": "b", "tab": None, "x": 6, "y": 0, "w": 6, "h": 6}]  # fmt: skip
    assert layout.overlapping(items) == []
    assert layout.overlapping([*items, {"item_key": "c", "tab": None, "x": 4, "y": 2, "w": 4, "h": 2}]) == [
        ["a", "c"],
        ["b", "c"],
    ]
    assert layout.free_spot(items, 6, 6) == (0, 6)
    assert layout.min_size("divider") == (1, 1) and layout.min_size("chart") == (2, 2)
    assert layout.bounds_problem({"kind": "chart", "x": 8, "y": 0, "w": 6, "h": 6})
    assert layout.change_summary(None, {"layout_items": [], "filters": [], "tabs": []}) == "Created board"


# --- Refresh and schedules ------------------------------------------------------------------------------------------


def test_cron_next_times_and_the_shortest_interval() -> None:
    zone = ZoneInfo("Asia/Kolkata")
    weekdays = refresh.Cron("0 9 * * 1-5")
    friday = datetime(2026, 12, 25, 10, 0, tzinfo=zone)
    assert weekdays.next_after(friday, zone) == datetime(2026, 12, 28, 9, 0, tzinfo=zone)
    # Day of month and day of week together match either (the usual cron rule).
    either = refresh.Cron("0 0 1 * 0")
    assert either.next_after(datetime(2026, 12, 23, tzinfo=UTC), ZoneInfo("UTC")) == datetime(2026, 12, 27, tzinfo=UTC)
    now = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
    with pytest.raises(ApiError) as short:
        refresh.check_schedule("*/5 * * * *", ZoneInfo("UTC"), now)
    assert short.value.code == "interval_too_short"
    with pytest.raises(ApiError) as bad:
        refresh.check_schedule("61 * * * *", ZoneInfo("UTC"), now)
    assert bad.value.code == "cron_invalid"
    assert refresh.check_schedule("*/15 * * * *", ZoneInfo("UTC"), now) == datetime(2026, 12, 23, 12, 15, tzinfo=UTC)


def test_schedule_and_manual_refresh(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = new_dashboard(api)["id"]
    body = {"enabled": True, "cron": "0 6 * * *", "timezone": "Asia/Kolkata"}
    scheduled = data(api.put(f"/dashboards/{board_id}/refresh-schedule", json=body))
    assert scheduled["refresh_schedule"] == body and scheduled["next_refresh_at"]
    too_often = api.put(f"/dashboards/{board_id}/refresh-schedule", json={**body, "cron": "*/5 * * * *"})
    assert too_often.status_code == 422 and error(too_often)["code"] == "interval_too_short"
    off = data(api.put(f"/dashboards/{board_id}/refresh-schedule", json={"enabled": False}))
    assert off["next_refresh_at"] is None

    # Nothing on this dashboard is imported, so a refresh just re-runs the tiles.
    run = data(api.post(f"/dashboards/{board_id}/refresh"))
    assert (run["status"], run["job_ids"]) == ("success", [])
    assert data(api.get("/dashboards"))[0]["last_refresh_status"] == "success"


# --- Lineage, export and import -------------------------------------------------------------------------------------


def test_dependencies_list_charts_datasets_and_connections(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, _, grouped, rows = two_chart_board(api)
    lineage = data(api.get(f"/dashboards/{board_id}/dependencies"))
    assert {c["name"] for c in lineage["charts"]} == {"Revenue by region", "Daily revenue"}
    assert {d["id"] for d in lineage["datasets"]} == {grouped, rows}
    assert [c["name"] for c in lineage["connections"]] == ["demo sales"]
    assert lineage["restricted_charts"] == 0


def test_export_then_import_into_another_workspace(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(api)
    exported = api.get(f"/dashboards/{board_id}/export")
    assert exported.status_code == 200
    assert exported.headers["content-disposition"] == 'attachment; filename="sales-overview.dashboard.json"'
    file = exported.json()
    assert file["format"] == "algoinsight-dashboard" and len(file["charts"]) == 2 and len(file["datasets"]) == 2

    other = signed_in(org_b)
    grouped_b, rows_b = datasets(other)
    order = [grouped_b if d["name"] != "Demo rows" else rows_b for d in file["datasets"]]
    mapping = json.dumps({str(i): dataset_id for i, dataset_id in enumerate(order)})
    upload = {"file": ("board.json", exported.content, "application/json")}
    imported = other.post("/dashboards/import", files=upload, data={"dataset_map": mapping})
    assert imported.status_code == 201, imported.text
    board = data(imported)
    assert board["name"] == "Sales overview" and board["publish_state"] == "draft-only"
    document = data(other.get(f"/dashboards/{board['id']}/document"))
    assert len(document["layout_items"]) == 2 and document["filters"][0]["dataset_id"] == grouped_b
    assert {c["dataset_id"] for c in document["charts"].values()} == {grouped_b, rows_b}

    # Mapping the line chart onto the grouped dataset fails before anything is created.
    wrong = json.dumps({"0": grouped_b, "1": grouped_b})
    refused = other.post("/dashboards/import", files=upload, data={"dataset_map": wrong})
    assert refused.status_code == 422 and error(refused)["code"] == "dataset_mismatch"
    assert len(data(other.get("/dashboards"))) == 1
    junk = other.post("/dashboards/import", files={"file": ("x.json", b"{nope", "application/json")})
    assert junk.status_code == 422 and error(junk)["code"] == "import_invalid"


# --- Hooks from charts and datasets ---------------------------------------------------------------------------------


def test_deleting_a_chart_with_force_takes_its_tiles_off(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, document, _, _ = two_chart_board(api)
    bar = next(i["chart_id"] for i in document["layout_items"] if i["item_key"] == "a")
    assert data(api.get(f"/charts/{bar}"))["dashboards_count"] == 1
    blocked = api.delete(f"/charts/{bar}")
    assert blocked.status_code == 409 and error(blocked)["code"] == "chart_in_use"
    assert api.delete(f"/charts/{bar}?force=true").status_code == 200
    after = data(api.get(f"/dashboards/{board_id}/document"))
    assert [i["item_key"] for i in after["layout_items"]] == ["b"]
    assert data(api.get(f"/dashboards/{board_id}/versions"))[0]["version"] == after["dashboard"]["version"]


def test_a_dataset_lists_its_dashboards_and_cascades_to_them(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, _, grouped, _ = two_chart_board(api)
    deps = data(api.get(f"/datasets/{grouped}/dependencies"))
    assert [d["id"] for d in deps["dashboards"]["items"]] == [board_id]
    assert api.delete(f"/datasets/{grouped}?cascade=true").status_code == 200
    after = data(api.get(f"/dashboards/{board_id}/document"))
    assert [i["item_key"] for i in after["layout_items"]] == ["b"]
    assert after["filters"] == []


def test_a_breaking_dataset_change_names_the_dashboards_it_reaches(org_a: Org) -> None:
    # The real finders: the bar on tile "a" reads `revenue`, so dropping it breaks that chart and its board.
    api = signed_in(org_a)
    board_id, _, grouped, _ = two_chart_board(api)
    dropped = "SELECT region, category, COUNT(*) AS days FROM demo_sales GROUP BY region, category"
    refused = api.patch(f"/datasets/{grouped}", json={"sql_text": dropped})
    assert refused.status_code == 409, refused.text
    details = error(refused)["details"]
    assert [c["name"] for c in details["used_by_charts"]] == ["Revenue by region"]
    assert details["dashboards"] == [{"id": board_id, "name": "Sales overview"}]
    assert api.patch(f"/datasets/{grouped}", json={"sql_text": dropped, "confirm_breaking": True}).status_code == 200


# --- Public pages and permissions -----------------------------------------------------------------------------------


def test_a_public_link_opens_without_signing_in(org_a: Org) -> None:
    """A public link made from the Share dialog (phase 06) opens the published dashboard for anyone. The
    examples' fixed links are covered in test_examples.py."""
    api = signed_in(org_a)
    board_id, _, _, _ = two_chart_board(api)
    board = data(api.patch(f"/dashboards/{board_id}", json={"version": 2, "publish": True}))
    saved(api, board_id, board["version"], name="Sales Pipeline Sample")
    role_id = data(api.get(f"/dashboards/{board_id}/share-options"))["default_role_id"]
    link = data(api.post(f"/dashboards/{board_id}/share-links", json={"kind": "public", "role_id": role_id}))
    token = link["url"].rsplit("/", 1)[1]

    visitor = Api("app.localhost")
    page = visitor.get(f"/public/dashboards/{token}")
    assert page.status_code == 200, page.text
    shown = data(page)
    # Public links show the published version, not the later draft.
    assert shown["dashboard"]["name"] == "Sales overview"
    assert len(shown["tiles"]) == 2 and shown["requires_password"] is False
    tiles = data(visitor.post(f"/public/dashboards/{token}/data", json={}))["tiles"]
    assert {t["status"] for t in tiles} == {"ok"} and all(t.get("summary") is None for t in tiles)
    options = data(visitor.post(f"/public/dashboards/{token}/filters/region/options", json={}))
    assert options["total"] == 6
    missing = visitor.get("/public/dashboards/ex-nothing")
    assert missing.status_code == 404 and error(missing)["code"] == "link_not_found"


def test_members_and_other_workspaces_are_kept_out(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    board_id = new_dashboard(admin)["id"]
    member = signed_in(org_a, "member")
    assert member.get("/dashboards").status_code == 403  # no dashboard permissions until phase 07
    outsider = signed_in(org_b)
    assert outsider.get(f"/dashboards/{board_id}/view").status_code == 404
    assert outsider.put(f"/dashboards/{board_id}/document", json={"base_version": 1, "name": "x"}).status_code == 404
    assert data(outsider.get("/dashboards")) == []


def test_the_workspace_counts_dashboards(org_a: Org) -> None:
    api = signed_in(org_a)
    new_dashboard(api)
    new_dashboard(api)
    stats = data(api.get("/workspace/stats"))
    assert stats["stats"]["dashboards"] == 2
