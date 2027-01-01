"""Big Number: a period still in progress is compared with the same days of the period before (charts/period.py)."""

from datetime import date
from typing import Any

from app.charts import period
from app.core.envelope import ApiError

CONFIG: dict[str, Any] = {
    "x": "order_date",
    "y": ["orders"],
    "dimensions": ["order_date"],
    "metrics": ["orders"],
    "timeGrains": {"order_date": "month"},
    "filters": [{"column": "region", "op": "=", "value": "North"}],
    "bigNumberComparisonMode": "previous_period",
}
ROWS = [{"order_date": "2026-11-01T00:00:00", "orders": 4211}, {"order_date": "2026-12-01T00:00:00", "orders": 2952}]


class FakeRun:
    """Answers the two helper queries: the latest day, then the value over the matching days."""

    def __init__(self, latest: str | None, previous: float | None = 3493.0) -> None:
        self.latest = latest
        self.previous = previous
        self.asked: list[dict[str, Any]] = []

    def __call__(self, config: dict[str, Any]) -> dict[str, Any]:
        self.asked.append(config)
        if len(self.asked) == 1:
            return {"columns": ["order_date"], "rows": [{"order_date": self.latest}] if self.latest else []}
        return {"columns": ["orders"], "rows": [{"orders": self.previous}]}


def test_a_month_part_way_through_compares_with_the_same_days_before() -> None:
    run = FakeRun("2026-12-25 18:04:00")
    assert period.period_to_date(CONFIG, ROWS, run) == {
        "through": "2026-12-25",
        "from": "2026-11-01",
        "to": "2026-11-25",
        "previous": 3493.0,
    }
    latest, earlier = run.asked
    # The card's own grouping keys are gone; its filters stay, and the second query adds the day range.
    assert latest["y"] == latest["metrics"] == ["order_date"]
    assert latest["metricAggregations"] == {"order_date": "max"}
    assert "dimensions" not in latest and "x" not in latest and "timeGrains" not in latest
    assert earlier["metrics"] == ["orders"]
    assert earlier["filters"] == [
        CONFIG["filters"][0],
        {"column": "order_date", "op": "date_range", "value": {"start": "2026-11-01", "end": "2026-11-25"}},
    ]


def test_a_complete_period_or_another_comparison_is_left_alone() -> None:
    assert period.period_to_date(CONFIG, ROWS, FakeRun("2026-12-31")) is None
    assert period.period_to_date({**CONFIG, "bigNumberComparisonMode": "first"}, ROWS, FakeRun("2026-12-25")) is None
    assert period.period_to_date({**CONFIG, "bigNumberShowDelta": False}, ROWS, FakeRun("2026-12-25")) is None
    assert period.period_to_date({**CONFIG, "timeGrains": {"order_date": "day"}}, ROWS, FakeRun("2026-12-25")) is None
    assert period.period_to_date(CONFIG, ROWS[-1:], FakeRun("2026-12-25")) is None
    assert period.period_to_date(CONFIG, ROWS, FakeRun(None)) is None
    assert period.period_to_date(CONFIG, ROWS, FakeRun("2026-12-25", previous=None)) is None


def test_one_row_a_period_compares_whole_periods() -> None:
    # A monthly snapshot dated the 1st: "the same days" of November are the whole of November, so the card keeps
    # comparing whole months ("vs Nov 2026") rather than naming one day.
    assert period.period_to_date(CONFIG, ROWS, FakeRun("2026-12-01", previous=4211.0)) is None
    assert period.period_to_date(CONFIG, ROWS, FakeRun("2026-12-01", previous=1200.0)) is not None


def test_the_matching_days_never_run_past_the_period_before() -> None:
    rows = [{"order_date": "2026-02-01", "orders": 1}, {"order_date": "2026-03-01", "orders": 1}]
    found = period.period_to_date(CONFIG, rows, FakeRun("2026-03-30"))
    assert found is not None and (found["from"], found["to"]) == ("2026-02-01", "2026-02-28")


def test_weeks_quarters_and_years_step_back_one_period() -> None:
    assert period.bounds(date(2026, 12, 21), "week") == (date(2026, 12, 14), date(2026, 12, 28))
    assert period.bounds(date(2026, 10, 1), "quarter") == (date(2026, 7, 1), date(2027, 1, 1))
    assert period.bounds(date(2026, 1, 1), "year") == (date(2025, 1, 1), date(2027, 1, 1))
    weekly = {**CONFIG, "timeGrains": {"order_date": "week"}}
    rows = [{"order_date": "2026-12-14", "orders": 1}, {"order_date": "2026-12-21", "orders": 1}]
    found = period.period_to_date(weekly, rows, FakeRun("2026-12-23"))
    assert found is not None and (found["from"], found["to"]) == ("2026-12-14", "2026-12-16")


def test_a_failing_helper_query_leaves_the_card_as_it_was() -> None:
    def failing(config: dict[str, Any]) -> dict[str, Any]:
        raise ApiError(502, "query_failed", "boom")

    assert period.period_to_date(CONFIG, ROWS, failing) is None
