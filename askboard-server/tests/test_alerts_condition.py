"""The alert condition language (plan 10 sections 4.3 and 4.7): every docs example, the refusals, the sentences.

Pure unit tests: the condition is parsed with sqlglot and checked in DuckDB over rows in memory.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.alerts import condition as c

COLUMNS = ["region", "revenue", "discount", "status", "amount", "name"]
ROWS: list[list[Any]] = [
    ["Europe", 1200.0, 0.2, "ok", 15, "Acme Ltd"],
    ["Asia", 300000, None, "failed", 5, "Zen"],
    ["NA", 900, 0.7, "error", 20, "Acme"],
]


def run(text: str, columns: list[str] = COLUMNS, rows: list[list[Any]] = ROWS) -> c.Evaluation:
    return c.evaluate(c.parse(text), columns, rows)


@pytest.mark.parametrize(
    ("text", "fires", "matched"),
    [
        ("revenue > 1000", True, [0, 1]),
        ("region = 'Europe'", True, [0]),
        ("revenue != 900", True, [0, 1]),
        ("revenue <> 900", True, [0, 1]),
        ("revenue <= 900", True, [2]),
        ("revenue >= 300000", True, [1]),
        ("status in ('failed', 'error')", True, [1, 2]),
        ("status not in ('failed', 'error')", True, [0]),
        ("amount between 10 and 20", True, [0, 2]),
        ("name like 'Acme%'", True, [0, 2]),
        ("name like 'Ze_'", True, [1]),
        ("discount is null", True, [1]),
        ("discount is not null", True, [0, 2]),
        ("discount is null or discount > 0.5", True, [1, 2]),
        ("discount > 0.5", True, [2]),  # a missing discount never matches a comparison
        ("Revenue > 1000 AND not region = 'Asia'", True, [0]),  # names ignore case
        ("\"Region\" = 'Europe'", True, [0]),
        ("revenue - 100 > 1000", True, [0, 1]),
        ("-revenue < -1000", True, [0, 1]),
        ("revenue > 1000 and (region = 'Asia' or region = 'NA')", True, [1]),
        ("revenue > 1000000", False, []),
    ],
)
def test_row_conditions_fire_when_some_row_holds(text: str, fires: bool, matched: list[int]) -> None:
    found = run(text)
    assert (found.fires, found.matched, found.rows_read) == (fires, matched, 3)
    assert found.matching_rows == len(matched)


@pytest.mark.parametrize(
    ("text", "fires", "totals"),
    [
        ("sum(revenue) < 50000", False, {"sum(revenue)": 302100.0}),
        ("sum(revenue) > 50000", True, {"sum(revenue)": 302100.0}),
        ("avg(discount) > 0.1", True, {"avg(discount)": pytest.approx(0.45)}),
        ("min(revenue) < 1000", True, {"min(revenue)": 900}),
        ("max(amount) = 20", True, {"max(amount)": 20}),
        ("count(discount) = 2", True, {"count(discount)": 2}),
        ("count_distinct(region) = 3", True, {"count_distinct(region)": 3}),
        ("count(distinct region) > 1", True, {"count_distinct(region)": 3}),
        ("first(region) = 'Europe'", True, {"first(region)": "Europe"}),
        ("last(region) = 'NA'", True, {"last(region)": "NA"}),
        ("count(*) = 3", True, {"count(*)": 3}),
        ("row_count > 2", True, {"row_count": 3}),
        ("row_count = 0", False, {"row_count": 3}),
    ],
)
def test_totals_are_worked_out_once_over_the_whole_result(text: str, fires: bool, totals: dict[str, Any]) -> None:
    found = run(text)
    assert found.fires is fires
    assert found.totals == totals


def test_totals_and_rows_mix_row_by_row() -> None:
    found = run("avg(discount) > 0.1 and region = 'Europe'")
    assert (found.fires, found.matched) == (True, [0])


def test_row_count_zero_fires_on_an_empty_result() -> None:
    condition = c.parse("row_count = 0")
    found = c.evaluate(condition, ["x"], [])
    assert found.fires is True
    assert c.check_sentence(condition, found) == "It would fire now: row_count = 0 (read 0 rows)."


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "foo(x) > 1",
            "This condition can't be read near \"foo(x)\": foo isn't a total conditions can use; use sum, avg, min, "
            "max, count, count_distinct, first or last.",
        ),
        ("x in (select 1)", "This condition can't be read near \"x in (select 1\": sub-queries aren't allowed."),
        ("t.x > 1", 'This condition can\'t be read near "t.x": write column names without a table name.'),
        (
            "sum(sum(revenue)) > 1",
            "This condition can't be read near \"sum(revenue)\": a total can't be inside another total.",
        ),
        (
            "revenue",
            'This condition can\'t be read near "revenue": a condition compares something, for example revenue > 1000.',
        ),
        ("revenue >", "This condition can't be read near \">\": the comparison isn't complete."),
        ("(revenue > 1", 'This condition can\'t be read near "1": a closing parenthesis is missing.'),
        (
            "a > 1; drop table t",
            "This condition can't be read near \"a > 1; drop table t\": this isn't allowed in a condition.",
        ),
        ("revenue::int > 1", "This condition can't be read near \"revenue\": this isn't allowed in a condition."),
    ],
)
def test_anything_outside_the_language_is_refused_with_where(text: str, message: str) -> None:
    with pytest.raises(c.ConditionError) as raised:
        c.parse(text)
    assert raised.value.code == "CONDITION_INVALID"
    assert raised.value.message == message


def test_an_empty_condition_is_required() -> None:
    with pytest.raises(c.ConditionError) as raised:
        c.parse("  ")
    assert raised.value.code == "CONDITION_REQUIRED"
    assert raised.value.message == "Add a condition that says when the alert fires, such as revenue < 1000."


def test_a_missing_column_is_named() -> None:
    with pytest.raises(c.MissingColumn) as raised:
        run("missing > 1")
    assert raised.value.name == "missing"
    condition = c.parse("profit > 1 and revenue > 2")
    assert c.column_issue(condition, ["revenue"], "Revenue by region") == (
        "There's no column profit in Revenue by region."
    )
    assert c.column_issue(condition, ["REVENUE", "Profit"], "Revenue by region") is None


def test_text_compared_with_a_number_says_why() -> None:
    with pytest.raises(c.NotCheckable) as raised:
        run("region > 1000")
    assert "put text in single quotes" in raised.value.reason


@pytest.mark.parametrize(
    ("text", "sentence"),
    [
        ("revenue > 1000", "It would fire now: 2 rows have revenue > 1000 (read 3 rows)."),
        ("revenue > 150000", "It would fire now: 1 row has revenue > 150000 (read 3 rows)."),
        ("revenue > 1000000", "It wouldn't fire now: no row has revenue > 1000000 (read 3 rows)."),
        ("sum(revenue) > 50000", "It would fire now: sum(revenue) is 302,100, above 50,000 (read 3 rows)."),
        ("sum(revenue) < 50000", "It wouldn't fire now: sum(revenue) is 302,100, not below 50,000 (read 3 rows)."),
        ("row_count = 0", "It wouldn't fire now: row_count is 3, not 0 (read 3 rows)."),
    ],
)
def test_the_check_sentences(text: str, sentence: str) -> None:
    condition = c.parse(text)
    assert c.check_sentence(condition, c.evaluate(condition, COLUMNS, ROWS)) == sentence


def test_stored_condition_shapes() -> None:
    assert c.text_of({}) == ""
    assert c.text_of({"expression": " revenue < 1 ", "mode": "text"}) == "revenue < 1"
    assert c.text_of("revenue < 1") == "revenue < 1"
