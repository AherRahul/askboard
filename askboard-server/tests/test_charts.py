"""Charts (plan 04 sections 4 and 6, Tests).

The datasets read the uploaded "demo sales" file (648 rows: 12 days, 6 regions, 9 categories) through
DuckDB, like the trial's demo connection; the Postgres tests read a small schema in the test database.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from app.charts import configs, query, registry
from app.charts import service as charts
from tests import test_datasets
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_sqllab import DEMO, upload_demo

WRAPPED = f"FROM ({DEMO}\n) AS __source_sub"
ITEM_KEYS = {
    "id", "name", "description", "chart_type", "dataset_id", "dataset_name", "cache_timeout", "is_certified",
    "certified_by", "is_favorite", "dashboards_count", "alerts_count", "created_by", "created_at", "updated_at",
}  # fmt: skip
DETAIL_KEYS = ITEM_KEYS | {
    "config", "config_version", "effective_cache_timeout", "freshness", "certification_details", "updated_by",
}  # fmt: skip
SUMMARY_KEYS = {
    "source_rows", "prepared_rows", "returned_rows", "mode", "cached", "chart_cached", "duration_ms",
    "generated_sql", "truncated", "row_limit", "engine", "computed_at", "data_as_of", "stale", "freshness_seconds",
}  # fmt: skip
BAR = {"x": "region", "y": ["revenue"], "metricAggregations": {"revenue": "sum"}}

# The Postgres source of the dataset tests (a `ds_src` schema in the test database).
private_allowed = test_datasets.private_allowed
warehouse = test_datasets.warehouse
pg = test_datasets.pg


def demo_dataset(api: Api, **extra: Any) -> int:
    """The trial's first dataset: revenue and days per region and category (54 rows)."""
    return int(create_dataset(api, sql_body(upload_demo(api), **extra))["id"])


def rows_dataset(api: Api, **extra: Any) -> int:
    """Every row of the demo file: id, sold_on, region, category, revenue."""
    body = sql_body(upload_demo(api), name="Demo rows", sql_text="SELECT * FROM demo_sales", **extra)
    return int(create_dataset(api, body)["id"])


def preview(api: Api, dataset_id: int, chart_type: str | None, config: dict[str, Any], **extra: Any) -> Any:
    body = {"dataset_id": dataset_id, "mode": "aggregate", "config": config, "source_limit": 10000, **extra}
    if chart_type:
        body["chart_type"] = chart_type
    return api.post("/charts/preview", json=body)


def sql_of(api: Api, dataset_id: int, chart_type: str, config: dict[str, Any], **extra: Any) -> str:
    response = preview(api, dataset_id, chart_type, config, **extra)
    assert response.status_code == 200, response.text
    return str(data(response)["summary"]["generated_sql"])


def new_chart(api: Api, dataset_id: int, **extra: Any) -> dict[str, Any]:
    body = {"name": "Untitled Bar", "chart_type": "bar", "dataset_id": dataset_id, "config": BAR, "cache_timeout": -1}
    body.update(extra)
    response = api.post("/charts", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


# --- The registry and the checks ------------------------------------------------------------------------------------


def test_the_registry_holds_the_35_types_in_picker_order(org_a: Org) -> None:
    types = data(signed_in(org_a).get("/charts/types"))
    assert len(types) == 35 and [t["key"] for t in types] == list(registry.KEYS)
    by_category: dict[str, int] = {}
    for item in types:
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1
    assert by_category == {
        "Evolution": 7, "Distribution": 2, "Correlation": 4, "Flow": 2, "KPI": 3, "Map": 4, "Part of a Whole": 6,
        "Ranking": 4, "Other": 3,
    }  # fmt: skip
    bar = next(t for t in types if t["key"] == "bar")
    assert bar["row_limit"] == 500 and [s["path"] for s in bar["slots"]] == ["x", "y", "series"]
    gauge = next(t for t in types if t["key"] == "gauge")
    assert [s["key"] for s in gauge["slots"]] == ["y.0", "y.1"] and gauge["slots"][1]["shown_after"] == "y.0"
    # Parallel coordinates colour their lines by series, so a new one starts with its legend showing.
    assert registry.BY_KEY["parallel"].initial["legendPosition"] == "bottom"


@pytest.mark.parametrize(
    ("chart_type", "messages"),
    [
        ("line", ["X axis is required for a Line chart.", "Values is required for a Line chart."]),
        ("bar", ["Category is required for a Bar chart.", "Values is required for a Bar chart."]),
        ("pie", ["Category is required for a Pie chart.", "Value is required for a Pie chart."]),
        ("gauge", ["Value, then target is required for a Gauge chart."]),
        ("big_number", ["Metric is required for a Big Number chart."]),
        ("control", ["Time is required for a Control chart.", "Measure is required for a Control chart."]),
        ("table", ["Add a dimension or a metric for a Table chart."]),
        ("scatter", ["X is required for a Scatter chart.", "Y is required for a Scatter chart."]),
    ],
)
def test_an_empty_config_lists_its_missing_slots(org_a: Org, chart_type: str, messages: list[str]) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    initial = registry.BY_KEY[chart_type].initial
    reply = data(
        api.post("/charts/validate", json={"dataset_id": dataset_id, "chart_type": chart_type, "config": initial})
    )
    assert reply["valid"] is False and reply["warnings"] == []
    assert [i["message"] for i in reply["issues"]] == messages
    assert {(i["code"], i["severity"]) for i in reply["issues"]} == {("missing_slot", "error")}


def test_our_checks_close_the_original_gaps(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)

    def issues(chart_type: str, config: dict[str, Any]) -> list[tuple[str, str]]:
        body = {"dataset_id": dataset_id, "chart_type": chart_type, "config": config}
        return [(i["code"], i["message"]) for i in data(api.post("/charts/validate", json=body))["issues"]]

    assert issues("bar", BAR) == []
    # Scatter with X alone is incomplete: Y is required too.
    assert issues("scatter", {"x": "revenue", "y": []}) == [("missing_slot", "Y is required for a Scatter chart.")]
    assert issues("bar", {"x": "nope", "y": ["revenue"]}) == [
        ("unknown_column", 'Column "nope" is not in this dataset.')
    ]
    assert issues("bar", {"x": "region", "y": ["category"]}) == [("wrong_kind", "Y metrics needs a number column.")]
    # Counting text is a number.
    assert issues("bar", {"x": "region", "y": ["category"], "metricAggregations": {"category": "count"}}) == []
    assert issues("calendar_heatmap", {"x": "days", "y": ["revenue"]}) == [("wrong_kind", "Date needs a date column.")]
    assert issues("parallel", {"y": ["revenue"]})[0][0] == "too_few"
    filtered = {**BAR, "filters": [{"column": "gone", "op": "=", "value": "x"}]}
    assert issues("bar", filtered) == [("unknown_column", 'Column "gone" is not in this dataset.')]


# --- The SQL (4.6) --------------------------------------------------------------------------------------------------


def test_the_generated_sql_shapes(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)

    assert sql_of(api, dataset_id, "bar", BAR) == (
        f'SELECT\n  "region" AS "region",\n  SUM("revenue") AS "revenue"\n{WRAPPED}\n'
        'GROUP BY "region"\nORDER BY "region" ASC\nLIMIT 501'
    )
    assert sql_of(api, dataset_id, "gauge", {"y": ["revenue"]}) == (
        f'SELECT\n  SUM("revenue") AS "revenue"\n{WRAPPED}\nLIMIT 11'
    )
    grain = "DATE_TRUNC('day', TRY_CAST(\"region\" AS TIMESTAMP))"
    assert sql_of(api, dataset_id, "calendar_heatmap", {"x": "region", "y": ["revenue"]}) == (
        f'SELECT\n  {grain} AS "region",\n  SUM("revenue") AS "revenue"\n{WRAPPED}\n'
        f'GROUP BY {grain}\nORDER BY "region" ASC\nLIMIT 10001'
    )
    marimekko = sql_of(api, dataset_id, "marimekko", {"x": "region", "series": "category", "y": ["revenue"]})
    assert marimekko.endswith('GROUP BY "region", "category"\nORDER BY "region" ASC, "category" ASC\nLIMIT 2001')


def test_aggregations_sort_and_top_n(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    aggs = {"revenue": "avg", "days": "count_distinct"}
    sql = sql_of(api, dataset_id, "bar", {"x": "region", "y": ["revenue", "days"], "metricAggregations": aggs})
    assert 'AVG("revenue") AS "revenue",\n  COUNT(DISTINCT "days") AS "days"' in sql
    assert 'FIRST("revenue")' in sql_of(api, dataset_id, "bar", {**BAR, "metricAggregations": {"revenue": "first"}})

    top = data(preview(api, dataset_id, "bar", {**BAR, "topN": 2}))
    assert top["summary"]["generated_sql"].endswith('ORDER BY "revenue" DESC NULLS LAST\nLIMIT 2')
    assert [r["region"] for r in top["rows"]] == ["North America", "Europe"] or len(top["rows"]) == 2
    totals = {r["region"]: r["revenue"] for r in data(preview(api, dataset_id, "bar", BAR))["rows"]}
    assert [r["region"] for r in top["rows"]] == sorted(totals, key=lambda k: -totals[k])[:2]

    by_series = data(preview(api, dataset_id, "bar", {**BAR, "series": "category", "topN": 2}))
    assert "IN (SELECT __key FROM (SELECT" in by_series["summary"]["generated_sql"]
    assert {r["region"] for r in by_series["rows"]} == {r["region"] for r in top["rows"]}
    assert len(by_series["rows"]) == 18

    ascending = data(preview(api, dataset_id, "bar", {**BAR, "sort": {"column": "revenue", "dir": "asc"}}))
    values = [r["revenue"] for r in ascending["rows"]]
    assert values == sorted(values) and 'ORDER BY "revenue" ASC' in ascending["summary"]["generated_sql"]


def test_raw_mode_reads_every_row_without_group_by(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    reply = data(preview(api, dataset_id, "ridgeline", {"x": "region", "y": ["revenue"]}))
    assert "GROUP BY" not in reply["summary"]["generated_sql"]
    assert reply["columns"] == ["region", "revenue"] and len(reply["rows"]) == 648
    # Equal rows stay apart (raw mode has no GROUP BY to merge them): one column of 6 regions reads 648 rows.
    regions = data(preview(api, dataset_id, "table", {"queryMode": "raw", "rawColumns": ["region"]}))
    assert len(regions["rows"]) == 648 and "GROUP BY" not in regions["summary"]["generated_sql"]


def test_the_preview_reply(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    reply = data(preview(api, dataset_id, "bar", BAR, row_limit=500))
    assert set(reply) == {
        "rows", "columns", "metricFormats", "notAdditive", "labels", "periodToDate", "currency", "fx", "summary"
    }  # fmt: skip
    assert (reply["currency"], reply["fx"]) == (None, None)  # nothing tagged: amounts as stored, no note
    assert reply["periodToDate"] is None  # only a Big Number with a trend compares the same days of a period
    assert set(reply["summary"]) == SUMMARY_KEYS
    assert reply["columns"] == ["region", "revenue"] and reply["metricFormats"] == {} and reply["labels"] == {}
    assert reply["notAdditive"] == []
    assert [r["region"] for r in reply["rows"]] == sorted(r["region"] for r in reply["rows"])
    assert all(isinstance(r["revenue"], float) for r in reply["rows"])
    summary = reply["summary"]
    assert (summary["source_rows"], summary["prepared_rows"], summary["returned_rows"]) == (6, 6, 6)
    assert (summary["mode"], summary["truncated"], summary["row_limit"], summary["engine"]) == (
        "aggregate", False, 500, "source",
    )  # fmt: skip
    assert summary["cached"] is False and summary["stale"] is False and summary["freshness_seconds"] == 0

    cut = data(preview(api, dataset_id, "bar", BAR, row_limit=4))
    assert cut["summary"]["truncated"] is True and len(cut["rows"]) == 4
    assert cut["summary"]["generated_sql"].endswith("LIMIT 5")


def test_the_reply_names_columns_and_metrics_by_their_labels(org_a: Org) -> None:
    """`labels` carries the dataset's friendly names, so charts show "Sales region", not `region`."""
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    region = next(c for c in data(api.get(f"/datasets/{dataset_id}/columns")) if c["column_name"] == "region")
    api.patch(f"/datasets/{dataset_id}/columns/{region['id']}", json={"label": "Sales region"})
    metric = api.post(
        f"/datasets/{dataset_id}/metrics",
        json={"metric_name": "total_revenue", "label": "Total revenue", "expression": "SUM([revenue])"},
    )
    assert metric.status_code == 201, metric.text

    # A labelled column and a metric are named; `days` has no label, so the browser shows its name.
    reply = data(preview(api, dataset_id, "bar", {"x": "region", "y": ["total_revenue", "days"]}))
    assert reply["columns"] == ["region", "total_revenue", "days"]
    assert reply["labels"] == {"region": "Sales region", "total_revenue": "Total revenue"}
    # A column grouped and measured at once: the measure's name says how it was added up.
    twice = {"x": "region", "y": ["region"], "metricAggregations": {"region": "count"}}
    assert data(preview(api, dataset_id, "bar", twice))["labels"] == {
        "region": "Sales region", "region__count": "Sales region (count)",
    }  # fmt: skip
    # A saved chart's data carries them too.
    chart = new_chart(api, dataset_id)
    assert data(api.post(f"/charts/{chart['id']}/data", json={}))["labels"] == {"region": "Sales region"}


def test_the_reply_names_the_measures_that_do_not_add_up(org_a: Org) -> None:
    """A rate or an average summed into "Other" would read 185%: the reply says which measures can't be added."""
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    for name, expression in [
        ("total_revenue", "SUM([revenue])"),
        ("rows_counted", "count(*)"),
        ("positive_days", "SUM(CASE WHEN ([revenue] > 0) THEN 1 ELSE 0 END)"),
        ("revenue_per_day", "SUM([revenue]) / NULLIF(SUM([days]), 0)"),
        ("average_revenue", "AVG([revenue])"),
        ("regions_seen", "COUNT(DISTINCT [region])"),
    ]:
        made = api.post(
            f"/datasets/{dataset_id}/metrics", json={"metric_name": name, "label": name, "expression": expression}
        )
        assert made.status_code == 201, made.text
    y = ["total_revenue", "rows_counted", "positive_days", "revenue_per_day", "average_revenue", "regions_seen"]
    reply = data(preview(api, dataset_id, "bar", {"x": "category", "series": "region", "y": y}))
    assert reply["notAdditive"] == ["revenue_per_day", "average_revenue", "regions_seen"]
    # Columns measured as they are: a sum or a count adds up, an average or a largest value does not.
    raw = {"x": "region", "y": ["revenue", "days"], "metricAggregations": {"revenue": "avg", "days": "sum"}}
    assert data(preview(api, dataset_id, "bar", raw))["notAdditive"] == ["revenue"]
    assert charts._adds_up("SUM([a]) - SUM([b])") is False and charts._adds_up("SUM(([a]))") is True


def test_an_incomplete_config_does_not_run(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    response = preview(api, dataset_id, "bar", {"x": "region"})
    assert response.status_code == 422 and error(response)["code"] == "invalid_chart_config"
    assert error(response)["message"] == "Values is required for a Bar chart."
    # A preview body without chart_type runs its derived keys as given.
    original = {"queryMode": "aggregate", "dimensions": ["region"], "metrics": ["revenue"], "timeGrains": {}}
    assert len(data(preview(api, dataset_id, None, original))["rows"]) == 6


# --- Filters (4.8) --------------------------------------------------------------------------------------------------


def test_filters(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)

    def regions(*filters: dict[str, Any]) -> list[str]:
        reply = data(preview(api, dataset_id, "bar", {**BAR, "filters": list(filters)}))
        return [r["region"] for r in reply["rows"]]

    assert regions({"column": "region", "op": "=", "value": "Europe"}) == ["Europe"]
    assert regions({"column": "region", "op": "in", "value": ["Africa", "Europe"]}) == ["Africa", "Europe"]
    assert "Europe" not in regions({"column": "region", "op": "!=", "value": "Europe"})
    assert regions({"column": "region", "op": "contains", "value": "AMER"}) == ["Latin America", "North America"]
    assert regions({"column": "region", "op": "starts_with", "value": "a"}) == ["Africa", "Asia Pacific"]
    assert len(regions({"column": "region", "op": "=", "value": ""})) == 6  # an empty card filters nothing
    assert regions({"column": "region", "op": "=", "value": "O'Brien"}) == []  # quotes are literals
    assert regions({"column": "revenue", "op": ">", "value": 1_000_000}) == []

    def days(*filters: dict[str, Any]) -> int:
        config = {"x": "sold_on", "y": ["revenue"], "timeGrains": {"sold_on": "day"}, "filters": list(filters)}
        return len(data(preview(api, dataset_id, "line", config))["rows"])

    assert days() == 12
    assert days({"column": "sold_on", "op": "date_range", "value": {"start": "2026-01-03", "end": "2026-01-05"}}) == 3
    assert days({"column": "sold_on", "op": "date_range", "value": {"preset": "last_7_days"}}) in range(0, 13)


def test_date_presets_are_whole_days() -> None:
    today = date(2026, 12, 22)
    assert query.preset_bounds("today", today) == (today, date(2026, 12, 23))
    assert query.preset_bounds("last_7_days", today) == (date(2026, 12, 16), date(2026, 12, 23))
    assert query.preset_bounds("last_month", today) == (date(2026, 11, 1), date(2026, 12, 1))
    assert query.preset_bounds("this_quarter", today) == (date(2026, 10, 1), date(2027, 1, 1))
    assert query.preset_bounds("last_year", today) == (date(2025, 1, 1), date(2026, 1, 1))


def test_time_grains_follow_the_editor(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    config = {"x": "sold_on", "y": ["revenue"], "timeGrains": {"sold_on": "month"}}
    reply = data(preview(api, dataset_id, "line", config))
    assert reply["rows"][0]["sold_on"].startswith("2026-01-01T00:00:00") and len(reply["rows"]) == 1
    assert "DATE_TRUNC('month', TRY_CAST(\"sold_on\" AS TIMESTAMP))" in reply["summary"]["generated_sql"]


# --- Calculated fields (4.9) ----------------------------------------------------------------------------------------


def test_calculated_fields(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    check = data(
        api.post(
            "/charts/calculated-fields/check",
            json={"dataset_id": dataset_id, "name": "Per day", "formula": "DIVIDE(SUM([revenue]), SUM([days]))"},
        )
    )
    assert check["valid"] is True and check["kind"] == "measure"
    bad = data(api.post("/charts/calculated-fields/check", json={"dataset_id": dataset_id, "formula": "[pricee] * 2"}))
    assert bad["valid"] is False and bad["message"].startswith("Unknown column [pricee].")

    fields = [
        {"name": "per_day", "formula": "DIVIDE(SUM([revenue]), SUM([days]))"},
        {"name": "big", "formula": "IF([revenue] > 30000, 'big', 'small')", "data_type": "text"},
    ]
    config = {"x": "big", "y": ["per_day"], "calculatedFields": fields}
    reply = data(preview(api, dataset_id, "bar", config))
    assert {r["big"] for r in reply["rows"]} <= {"big", "small"} and all(r["per_day"] > 0 for r in reply["rows"])


# --- Saving, the list and the rest (6.1 to 6.10) --------------------------------------------------------------------


def test_most_used_puts_the_datasets_with_most_charts_first(org_a: Org) -> None:
    api = signed_in(org_a)
    connection = upload_demo(api)
    many = int(create_dataset(api, sql_body(connection, name="Many charts"))["id"])
    few = int(create_dataset(api, sql_body(connection, name="Few charts"))["id"])
    unused = int(create_dataset(api, sql_body(connection, name="No charts"))["id"])
    new_chart(api, many)
    new_chart(api, many)
    new_chart(api, few)
    listed = data(api.get("/datasets?page=1&page_size=10&sort=-charts_count"))
    assert [(d["id"], d["charts_count"]) for d in listed] == [(many, 2), (few, 1), (unused, 0)]


def test_create_get_list_and_stats(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    created = new_chart(api, dataset_id)
    assert set(created) == DETAIL_KEYS
    assert created["cache_timeout"] is None and created["dataset_name"] == "Revenue by region and category"
    assert created["config"]["dimensions"] == ["region"] and created["config"]["metrics"] == ["revenue"]
    assert created["config"]["queryMode"] == "aggregate" and created["config"]["barWidth"] == 0.7
    assert "rawColumns" not in created["config"] and "filters" not in created["config"]
    assert created["freshness"] == {"seconds": 0, "source": "dataset", "label": "Always fresh"}
    assert created["effective_cache_timeout"] == 0

    got = data(api.get(f"/charts/{created['id']}"))
    assert got["config"] == created["config"]
    listed = api.get("/charts?page=1&page_size=10&sort=-updated_at")
    assert listed.json()["meta"] == {"page": 1, "page_size": 10, "total": 1}
    assert set(data(listed)[0]) == ITEM_KEYS
    assert data(api.get("/charts/stats")) == {"total": 1, "mine": 1, "favorites": 0, "certified": 0}
    assert data(api.get("/charts?search=untitled"))[0]["id"] == created["id"]
    assert data(api.get("/charts?q=untitled"))[0]["id"] == created["id"]  # the quick launcher's name for it
    assert data(api.get("/charts?q=nothing-like-this")) == []
    assert data(api.get("/charts?chart_type=line")) == []
    assert data(api.get(f"/datasets/{dataset_id}"))["charts_count"] == 1

    unnamed = api.post("/charts", json={"chart_type": "line", "dataset_id": dataset_id, "config": {}})
    assert data(unnamed)["name"] == "Untitled Line"
    blank = api.post("/charts", json={"name": "  ", "chart_type": "bar", "dataset_id": dataset_id})
    assert blank.status_code == 400 and error(blank)["details"]["fields"]["name"] == charts.NAME_REQUIRED
    unknown = api.post("/charts", json={"name": "x", "chart_type": "nope", "dataset_id": dataset_id})
    assert unknown.status_code == 400
    missing_column = api.post("/charts", json={"name": "x", "chart_type": "bar", "dataset_id": dataset_id,
                                                "config": {"x": "gone", "y": ["revenue"]}})  # fmt: skip
    assert missing_column.status_code == 422 and error(missing_column)["code"] == "invalid_chart_config"


def test_update_favorite_duplicate_certify_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    chart = new_chart(api, dataset_id)
    path = f"/charts/{chart['id']}"

    updated = data(api.put(path, json={"name": "Revenue by region", "config": {**BAR, "x": "category"}}))
    assert updated["name"] == "Revenue by region" and updated["config"]["dimensions"] == ["category"]
    assert data(api.put(path, json={"cache_timeout": 3600}))["freshness"] == {
        "seconds": 3600, "source": "chart", "label": "Hourly",
    }  # fmt: skip

    assert data(api.put(f"{path}/favorite")) == {"is_favorite": True}
    assert data(api.get(path))["is_favorite"] is True
    assert data(api.get("/charts?scope=favorites"))[0]["id"] == chart["id"]
    assert data(api.get("/charts/stats"))["favorites"] == 1
    assert data(api.delete(f"{path}/favorite")) == {"is_favorite": False}

    copy = data(api.post(f"{path}/duplicate"))
    assert copy["name"] == "Copy of Revenue by region" and copy["is_favorite"] is False
    assert copy["config"] == data(api.get(path))["config"] and copy["id"] != chart["id"]

    certified = data(api.put(f"{path}/certification", json={"note": "Checked"}))
    assert certified["is_certified"] is True and certified["certification_details"]["note"] == "Checked"
    assert data(api.get("/charts/stats"))["certified"] == 1
    assert data(api.delete(f"{path}/certification"))["is_certified"] is False

    deps = data(api.get(f"{path}/dependencies"))
    assert deps == {
        "dashboards": {"count": 0, "items": []},
        "alerts": {"count": 0, "items": []},
        "workflows": {"count": 0, "items": []},
        "favorites_count": 0,
        "can_delete_without_force": True,
    }
    assert data(api.delete(path)) == {"id": chart["id"], "deleted": True}
    assert api.get(path).status_code == 404


def test_a_chart_in_use_needs_force(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    chart = new_chart(api, demo_dataset(api))
    removed: list[int] = []
    groups = {g: list(v) for g, v in charts.USAGE_FINDERS.items()}
    groups["dashboards"] = [lambda db, chart_id: [{"id": 15, "name": "Sales", "charts": [{"id": chart_id}]}]]
    monkeypatch.setattr(charts, "USAGE_FINDERS", groups)
    monkeypatch.setattr(charts, "FORCE_DELETE_HOOKS", [lambda db, chart_id: removed.append(chart_id)])

    assert data(api.get("/charts"))[0]["dashboards_count"] == 1
    blocked = api.delete(f"/charts/{chart['id']}")
    assert blocked.status_code == 409 and error(blocked)["code"] == "chart_in_use"
    assert error(blocked)["message"] == "This chart is used on 1 board. Delete it anyway to remove it from there too."
    assert error(blocked)["details"]["can_delete_without_force"] is False
    assert api.delete(f"/charts/{chart['id']}?force=true").status_code == 200 and removed == [chart["id"]]


def test_deleting_a_dataset_deletes_its_charts(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    chart = new_chart(api, dataset_id)
    deps = data(api.get(f"/datasets/{dataset_id}/dependencies"))
    assert deps["charts"] == {"count": 1, "items": [{"id": chart["id"], "name": "Untitled Bar"}]}
    assert api.delete(f"/datasets/{dataset_id}").status_code == 409
    gone = data(api.delete(f"/datasets/{dataset_id}?cascade=true"))
    assert gone["charts_deleted"] == 1 and api.get(f"/charts/{chart['id']}").status_code == 404


# --- Saved charts' data and the cache (6.13, 4.10) ------------------------------------------------------------------


def test_the_data_endpoint_and_the_cache(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api, cache_timeout=None)  # inherits the workspace's 5 minutes
    chart = new_chart(api, dataset_id)
    path = f"/charts/{chart['id']}/data"

    first = data(api.post(path, json={"dashboard_filters": [], "include_chart": True, "force_refresh": False}))
    assert first["chart_type"] == "bar" and first["chart"]["id"] == chart["id"]
    assert first["freshness"]["seconds"] == 300 and first["freshness"]["source"] == "workspace"
    assert first["summary"]["cached"] is False and len(first["rows"]) == 6
    second = data(api.post(path, json={}))
    assert second["summary"]["cached"] is True and "chart" not in second
    assert data(api.post(path, json={"force_refresh": True}))["summary"]["cached"] is False

    europe = [{"column": "region", "op": "=", "value": "Europe"}]
    filtered = data(api.post(path, json={"dashboard_filters": europe}))
    assert [r["region"] for r in filtered["rows"]] == ["Europe"]

    # A chart's own 0 ("Always fresh") never reuses an answer.
    api.put(f"/charts/{chart['id']}", json={"cache_timeout": 0})
    assert data(api.post(path, json={}))["summary"]["cached"] is False
    assert data(api.post(path, json={}))["summary"]["cached"] is False


def test_a_new_file_with_the_same_columns_is_read_at_once(org_a: Org) -> None:
    """The dataset keeps its version when a file comes back with the same columns, so its cached answers go."""
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    dataset_id = int(create_dataset(api, sql_body(connection_id, cache_timeout=None))["id"])
    path = f"/charts/{new_chart(api, dataset_id)['id']}/data"
    assert len(data(api.post(path, json={}))["rows"]) == 6
    assert data(api.post(path, json={}))["summary"]["cached"] is True

    new_file = "id,sold_on,region,category,revenue\n1,2026-01-01,Europe,Tea,5.5\n"
    replaced = api.post(
        f"/connections/{connection_id}/upload", files={"file": ("demo_sales.csv", new_file.encode(), "text/csv")}
    )
    assert data(replaced)["column_changes"]["breaking"] is False
    after = data(api.post(path, json={}))
    assert after["summary"]["cached"] is False
    assert after["rows"] == [{"region": "Europe", "revenue": 5.5}]


def test_suggestions(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = demo_dataset(api)
    reply = data(api.post("/charts/suggest", json={"dataset_id": dataset_id, "config": BAR}))
    assert [s["chart_type"] for s in reply["suggestions"]][:3] == ["bar", "pie", "dot_plot"]


# --- Permissions and workspaces --------------------------------------------------------------------------------------


def test_members_without_chart_permissions_are_refused(org_a: Org) -> None:
    admin = signed_in(org_a)
    chart = new_chart(admin, demo_dataset(admin))
    member = signed_in(org_a, "member")
    calls = [
        ("GET", "/charts"), ("GET", "/charts/stats"), ("GET", "/charts/types"), ("GET", f"/charts/{chart['id']}"),
        ("POST", "/charts"), ("PUT", f"/charts/{chart['id']}"), ("DELETE", f"/charts/{chart['id']}"),
        ("POST", "/charts/validate"), ("POST", "/charts/preview"), ("POST", f"/charts/{chart['id']}/data"),
    ]  # fmt: skip
    for method, path in calls:
        response = member.request(method, path, json={} if method in ("POST", "PUT") else None)
        assert response.status_code == 403, (method, path)


def test_another_workspace_sees_no_charts(org_a: Org, org_b: Org) -> None:
    a, b = signed_in(org_a), signed_in(org_b)
    chart = new_chart(a, demo_dataset(a))
    assert b.get(f"/charts/{chart['id']}").status_code == 404
    assert data(b.get("/charts")) == [] and data(b.get("/charts/stats"))["total"] == 0
    other = b.post("/charts/preview", json={"dataset_id": chart["dataset_id"], "chart_type": "bar", "config": BAR})
    assert other.status_code == 404


# --- Postgres sources ------------------------------------------------------------------------------------------------


def test_postgres_sources_get_their_own_dialect(pg: tuple[Api, int]) -> None:
    api, connection_id = pg
    body = {
        "name": "Orders", "connection_id": connection_id, "source_type": "table", "schema_name": "ds_src",
        "table_name": "orders", "query_mode": "direct_query", "cache_timeout": 0,
    }  # fmt: skip
    dataset_id = int(create_dataset(api, body)["id"])
    config = {"x": "updated_at", "y": ["amount"], "timeGrains": {"updated_at": "month"}}
    reply = data(preview(api, dataset_id, "line", config))
    assert [r["updated_at"][:7] for r in reply["rows"]] == ["2026-01", "2026-02", "2026-03"]
    assert "DATE_TRUNC('MONTH', CAST(\"updated_at\" AS TIMESTAMP))" in reply["summary"]["generated_sql"]
    first = data(preview(api, dataset_id, "bar", {"x": "store", "y": ["amount"], "metricAggregations":
                                                   {"amount": "first"}}))  # fmt: skip
    assert 'MIN("amount")' in first["summary"]["generated_sql"] and len(first["rows"]) == 7
    contains = {"x": "store", "y": ["amount"], "filters": [{"column": "store", "op": "contains", "value": "3"}]}
    assert [r["store"] for r in data(preview(api, dataset_id, "bar", contains))["rows"]] == [3]


def test_largest_first_puts_empty_values_last_on_postgres(pg: tuple[Api, int]) -> None:
    # Postgres sorts NULL first in a DESC order: a Top 2 by revenue must not pick the region that has none.
    api, connection_id = pg
    body = {
        "name": "Sales with a gap", "connection_id": connection_id, "source_type": "sql", "schema_name": "ds_src",
        "sql_text": "SELECT region, days, CASE WHEN region = 'Africa' THEN NULL ELSE revenue END AS revenue "
                    "FROM ds_src.sales",
        "query_mode": "direct_query", "cache_timeout": 0,
    }  # fmt: skip
    dataset_id = int(create_dataset(api, body)["id"])
    top = data(preview(api, dataset_id, "bar", {**BAR, "topN": 2}))
    assert [r["region"] for r in top["rows"]] == ["Asia", "Europe"]
    assert 'ORDER BY "revenue" DESC NULLS LAST' in top["summary"]["generated_sql"]
    by_series = data(preview(api, dataset_id, "bar", {**BAR, "series": "days", "topN": 2}))
    assert {r["region"] for r in by_series["rows"]} == {"Asia", "Europe"}
    table = {"x": "region", "y": ["revenue"], "sort": {"column": "revenue", "dir": "desc"}}
    assert [r["region"] for r in data(preview(api, dataset_id, "bar", table))["rows"]] == ["Asia", "Europe", "Africa"]


def test_config_helpers() -> None:
    gauge = registry.BY_KEY["gauge"]
    assert [s.key for s in configs.visible_slots(gauge, {})] == ["y.0"]
    assert [s.key for s in configs.visible_slots(gauge, {"y": ["revenue"]})] == ["y.0", "y.1"]
    plan = configs.plan(registry.BY_KEY["bar"], {"x": "region", "y": ["region"], "metricAggregations": {}})
    assert plan.output_columns == ["region", "region__sum"]
    saved = configs.normalize(registry.BY_KEY["table"], {"queryMode": "raw", "rawColumns": ["region"]})
    assert saved["rawColumns"] == ["region"] and saved["queryMode"] == "raw"
