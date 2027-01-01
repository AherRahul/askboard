"""The calculated column and metric formula language (plan 03 sections 4.6 and 4.7, Tests).

DIVIDE is run for real on DuckDB and on the test Postgres; MySQL is checked by its SQL text.
"""

from __future__ import annotations

import duckdb
import pytest
from sqlalchemy import text

from app.datasets import formula
from app.datasets.formula import ColumnInfo, FormulaError, translate
from app.db import get_engine

COLUMNS = {
    name: ColumnInfo(name)
    for name in ("profit", "revenue", "quantity", "region", "net_amount", "cost", "returned_qty", "customer_id")
}


def sql(text_: str, dialect: str = "postgres", kind: str = "column", **extra: ColumnInfo) -> str:
    return translate(text_, {**COLUMNS, **extra}, dialect, kind=kind).sql


def refused(text_: str, kind: str = "column", **extra: ColumnInfo) -> str:
    with pytest.raises(FormulaError) as caught:
        translate(text_, {**COLUMNS, **extra}, "postgres", kind=kind)
    return caught.value.message


@pytest.mark.parametrize(
    ("dialect", "expected"),
    [
        ("postgres", 'CAST(SUM("profit") AS DOUBLE PRECISION) / NULLIF(SUM("revenue"), 0)'),
        ("duckdb", 'CAST(SUM("profit") AS DOUBLE) / NULLIF(SUM("revenue"), 0)'),
        ("mysql", "CAST(SUM(`profit`) AS DOUBLE) / NULLIF(SUM(`revenue`), 0)"),
    ],
)
def test_divide_becomes_a_safe_division_in_each_dialect(dialect: str, expected: str) -> None:
    assert sql("DIVIDE(SUM([profit]), SUM([revenue]))", dialect, kind="metric") == expected


def test_divide_by_zero_revenue_is_null_on_duckdb_and_postgres() -> None:
    query = "SELECT {expr} AS m FROM (SELECT 5 AS profit, 0 AS revenue) AS t"
    duck = duckdb.connect(":memory:")
    try:
        result = duck.execute(query.format(expr=sql("DIVIDE(SUM([profit]), SUM([revenue]))", "duckdb", "metric")))
        assert result.fetchone() == (None,)
        alt = sql("DIVIDE(SUM([profit]), SUM([revenue]), 0)", "duckdb", "metric")
        assert duck.execute(query.format(expr=alt)).fetchone() == (0,)
    finally:
        duck.close()
    with get_engine().connect() as conn:
        expr = sql("DIVIDE(SUM([profit]), SUM([revenue]))", "postgres", "metric")
        assert conn.execute(text(query.format(expr=expr))).scalar() is None
        expr = sql("DIVIDE(SUM([profit]), SUM([revenue]))", "postgres", "metric")
        five_halves = query.replace("0 AS revenue", "2 AS revenue").format(expr=expr)
        assert conn.execute(text(five_halves)).scalar() == 2.5


def test_if_becomes_case_and_case_stays() -> None:
    assert sql("IF([quantity] > 10, 'Bulk', 'Single')") == "CASE WHEN \"quantity\" > 10 THEN 'Bulk' ELSE 'Single' END"
    assert sql("CASE WHEN [region] = 'Europe' THEN 1 ELSE 0 END") == (
        "CASE WHEN \"region\" = 'Europe' THEN 1 ELSE 0 END"
    )


def test_power_bi_aggregations_translate() -> None:
    assert sql("COUNTROWS()", kind="metric") == "COUNT(*)"
    assert sql("DISTINCTCOUNT([customer_id])", kind="metric") == 'COUNT(DISTINCT "customer_id")'
    assert sql("AVERAGE([revenue])", kind="metric") == 'AVG("revenue")'
    assert sql("SUM(revenue)", kind="metric") == 'SUM("revenue")'  # plain SQL names work too


def test_unknown_columns_name_the_known_ones() -> None:
    assert refused("[cost] - [tax]") == (
        "Unknown column [tax]. Columns: cost, customer_id, net_amount, profit, quantity, region, returned_qty, revenue."
    )


def test_calculated_columns_inline_and_cycles_are_refused() -> None:
    margin = ColumnInfo("margin", is_calculated=True, expression="[net_amount] - [cost]")
    assert sql("IF([margin] > 0, [margin], NULL)", margin=margin) == (
        'CASE WHEN ("net_amount" - "cost") > 0 THEN ("net_amount" - "cost") ELSE NULL END'
    )
    a = ColumnInfo("a", is_calculated=True, expression="[b] + 1")
    b = ColumnInfo("b", is_calculated=True, expression="[a] + 1")
    with pytest.raises(FormulaError) as caught:
        translate("[b] * 2", {**COLUMNS, "a": a, "b": b}, "postgres", kind="column", self_name="a")
    assert caught.value.message == formula.SELF_REFERENCE


def test_aggregates_are_refused_in_columns_and_required_in_metrics() -> None:
    assert refused("SUM([revenue])") == formula.AGGREGATE_IN_COLUMN
    assert refused("[revenue] * 2", kind="metric") == formula.NEEDS_AGGREGATE


def test_queries_windows_and_broken_text_are_refused() -> None:
    assert refused("1 FROM x") == formula.NO_QUERIES
    assert refused("(SELECT 1)") == formula.NO_QUERIES
    assert "OVER" in refused("SUM([revenue]) OVER ()", kind="metric")
    assert refused("[cost] +").startswith("The formula couldn't be read")
    assert refused("'abc") == "The formula couldn't be read: a quote isn't closed."


def test_names_used_and_safe_names() -> None:
    assert formula.names_used("DIVIDE(SUM([returned_qty]), SUM([quantity]))") == {"returned_qty", "quantity"}
    assert formula.safe_column_name("Gross margin") == "gross_margin"
    assert formula.safe_column_name("3 day avg!") == "c_3_day_avg"
