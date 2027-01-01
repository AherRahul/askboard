"""Workflows without the API (plan 10 sections 4.12 to 4.17): the palette, the graph, the validation rules, the SQL
each processing step builds (run on DuckDB) and the message templates."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import duckdb
import pytest

from app.core.envelope import ApiError
from app.workflows import catalog, executors, graph, sqlbuild, validation
from app.workflows.graph import Graph


def node(node_id: str, step_type: str, **config: Any) -> dict[str, Any]:
    return {"id": node_id, "type": step_type, "position": {"x": 0, "y": 0}, "config": config}


def link(source: str, target: str, **extra: Any) -> dict[str, Any]:
    return {"id": f"{source}-{target}", "source": source, "target": target, **extra}


def cleaned(raw_nodes: list[dict[str, Any]], raw_edges: list[dict[str, Any]]) -> tuple[list[Any], list[Any]]:
    nodes = graph.clean_nodes(raw_nodes)
    return nodes, graph.clean_edges(raw_edges, nodes)


def check(raw_nodes: list[dict[str, Any]], raw_edges: list[dict[str, Any]]) -> dict[str, Any]:
    nodes, edges = cleaned(raw_nodes, raw_edges)
    return validation.validate(None, nodes, edges, check_refs=False)


def codes(result: dict[str, Any]) -> list[str]:
    return [i["code"] for i in result["issues"]]


def messages(result: dict[str, Any]) -> list[str]:
    return [i["message"] for i in result["issues"]]


def step_name(step_type: str) -> str:
    found = catalog.get(step_type)
    assert found is not None
    return found.name


SIMPLE = [
    node("in", "upload", file_id=1),
    node("agg", "aggregate", group_by=["region"], metrics=[{"fn": "sum", "column": "amount", "as": "total"}]),
    node("out", "email", recipients="team@example.com"),
]
SIMPLE_LINKS = [link("in", "agg"), link("agg", "out")]


# --- The palette ---------------------------------------------------------------------------------------------------


def test_catalogue_has_seventeen_steps_in_three_layers() -> None:
    steps = catalog.as_json()
    assert len(steps) == 17
    layers: dict[str, list[str]] = {}
    for step in steps:
        layers.setdefault(step["layer"], []).append(step["type"])
        assert set(step) >= {"type", "layer", "name", "description", "icon", "fields", "has_error_handling", "defaults"}
        for field in step["fields"]:
            assert list(field)[:7] == ["key", "label", "kind", "required", "placeholder", "default", "options"]
    assert layers["input"] == ["api", "upload", "database", "dataset"]
    assert len(layers["processing"]) == 9
    assert layers["output"] == ["email", "slack", "whatsapp", "store_database"]
    assert set(catalog.meta()) == {"layers", "node_fields", "error_handling", "template_variables"}


def test_no_dashes_or_old_names_in_palette_text() -> None:
    text = str(catalog.as_json()) + str(catalog.meta())
    for bad in ("\u2014", "\u2013", "Zema", "DataViz AI", "phase"):
        assert bad not in text


# --- Cleaning a graph ----------------------------------------------------------------------------------------------


def test_clean_nodes_fills_defaults_and_forces_fail_on_inputs() -> None:
    first, second = graph.clean_nodes([
        {"id": "a", "type": "upload", "error_handling": "skip", "retries": 9, "config": {"file_id": 3, "junk": 1}},
        {"id": "b", "type": "sort", "name": "  My   sort ", "error_handling": "empty"},
    ])  # fmt: skip
    assert first["name"] == step_name("upload")
    assert first["error_handling"] == "fail"
    assert first["retries"] == graph.MAX_RETRIES
    assert "junk" not in first["config"] and first["config"]["file_id"] == 3
    assert first["config"]["header_row"] is True
    assert second["name"] == "My sort" and second["error_handling"] == "empty"
    assert second["layer"] == "processing" and second["position"] == {"x": 0.0, "y": 0.0}


@pytest.mark.parametrize(
    ("raw", "field", "message"),
    [
        ([{"id": "a b", "type": "sort"}], "nodes.0.id", graph.BAD_ID),
        ([{"id": "a", "type": "sort"}, {"id": "a", "type": "sort"}], "nodes.1.id", "Two steps have the id a."),
        ([{"id": "a", "type": "teleport"}], "nodes.0.type", graph.UNKNOWN_TYPE),
        ([{"id": "a", "type": "sort", "name": "x" * 81}], "nodes.0.name", graph.NAME_TOO_LONG),
        ([{"id": f"n{i}", "type": "sort"} for i in range(51)], "nodes", graph.TOO_MANY),
        ("nope", "nodes", graph.NOT_A_LIST),
    ],
)
def test_clean_nodes_refuses(raw: Any, field: str, message: str) -> None:
    with pytest.raises(ApiError) as caught:
        graph.clean_nodes(raw)
    assert caught.value.status == 400
    assert caught.value.details["fields"][field] == message


def test_clean_edges_refuses_unknown_steps_and_numbers_orders() -> None:
    nodes = graph.clean_nodes([node("a", "upload"), node("b", "upload"), node("j", "join")])
    with pytest.raises(ApiError) as caught:
        graph.clean_edges([link("a", "zz")], nodes)
    assert caught.value.details["fields"]["edges.0.target"] == "There's no step with the id zz."
    edges = graph.clean_edges([link("a", "j"), {"source": "b", "target": "j"}], nodes)
    assert [e["order"] for e in edges] == [0, 1]
    assert edges[1]["id"]


def test_graph_order_follows_links_and_list_position() -> None:
    nodes, edges = cleaned(
        [node("out", "email"), node("s", "sort"), node("b", "upload"), node("a", "upload"), node("j", "join")],
        [link("a", "j", order=0), link("b", "j", order=1), link("j", "s"), link("s", "out")],
    )
    g = Graph(nodes, edges)
    assert g.order() == ["b", "a", "j", "s", "out"]
    assert g.upstream("j") == ["a", "b"]
    assert g.loop() is None
    looped = Graph(nodes, [*edges, {"id": "back", "source": "out", "target": "s", "order": 1}])
    assert looped.order() is None
    assert looped.loop() is not None


# --- Validation ----------------------------------------------------------------------------------------------------


def test_a_complete_graph_is_valid() -> None:
    assert check(SIMPLE, SIMPLE_LINKS) == {"valid": True, "issues": [], "warnings": []}


def test_empty_graph_needs_an_input_and_an_output() -> None:
    result = check([], [])
    assert result["valid"] is False
    assert messages(result) == ["An automation needs at least one input step and one output step"]


def test_inputs_must_reach_an_output() -> None:
    result = check([*SIMPLE, node("lonely", "upload", file_id=2)], SIMPLE_LINKS)
    assert result["issues"][0]["node_id"] == "lonely"
    assert codes(result) == ["LEADS_NOWHERE"]
    assert messages(result) == [f"Connect every input to an output: {step_name('upload')} leads nowhere"]


def test_links_into_inputs_out_of_outputs_and_loops() -> None:
    raw = [node("in", "upload", file_id=1), node("s1", "sort", keys=[{"column": "a"}]),
           node("s2", "sort", keys=[{"column": "a"}]), node("out", "email", recipients="a@b.co")]  # fmt: skip
    edges = [link("in", "s1"), link("s1", "s2"), link("s2", "s1"), link("s2", "out"), link("out", "in")]
    result = check(raw, edges)
    assert "LOOP" in codes(result) and "BAD_LINK" in codes(result)
    assert any(m.startswith("The automation has a loop between") for m in messages(result))


def test_join_needs_two_links() -> None:
    raw = [node("in", "upload", file_id=1), node("j", "join", left_key="id", right_key="id"),
           node("out", "email", recipients="a@b.co")]  # fmt: skip
    result = check(raw, [link("in", "j"), link("j", "out")])
    assert codes(result) == ["LINK_COUNT"]
    assert messages(result) == [f"{step_name('join')} needs exactly two incoming links"]


def test_required_fields_and_bad_values_name_the_step() -> None:
    raw = [
        node("in", "upload"),
        node("f", "filter", conditions=[{"field": "a", "op": "=", "value": "1"}]),
        node("out", "email", recipients="not-an-email"),
        node("wa", "whatsapp", phones="12345"),
    ]
    result = check(raw, [link("in", "f"), link("f", "out"), link("f", "wa")])
    by_field = {(i["node_id"], i["field"]): i for i in result["issues"]}
    assert by_field[("in", "file_id")]["code"] == "FIELD_REQUIRED"
    assert by_field[("in", "file_id")]["message"].startswith(f"{step_name('upload')}: ")
    assert by_field[("out", "recipients")]["message"].endswith("not-an-email isn't an email address.")
    assert "12345 isn't a phone number" in by_field[("wa", "phones")]["message"]


def test_secret_fields_count_when_stored() -> None:
    api = node("in", "api", url="https://api.example.com/items", auth_type="bearer")
    out = node("out", "email", recipients="a@b.co")
    result = check([api, out], [link("in", "out")])
    assert ("in", "bearer_token") in {(i["node_id"], i["field"]) for i in result["issues"]}
    api["config"]["secret_ref"] = {"configured": True}
    assert check([api, out], [link("in", "out")])["valid"] is True


def test_api_urls_must_be_https() -> None:
    api = node("in", "api", url="ftp://api.example.com/items")
    result = check([api, node("out", "email", recipients="a@b.co")], [link("in", "out")])
    assert any(m.endswith("Use an https:// address.") for m in messages(result))


def test_python_step_is_valid_without_a_warning() -> None:
    raw = [node("in", "upload", file_id=1), node("py", "python"), node("out", "email", recipients="a@b.co")]
    result = check(raw, [link("in", "py"), link("py", "out")])
    assert result["valid"] is True
    assert result["warnings"] == []
    assert graph.clean_nodes([node("py", "python")])[0]["config"]["runtime"] == "python-3.12"


def test_a_python_step_saved_with_python_3_11_still_validates_and_reads_as_3_12() -> None:
    # A workflow stored before the runtime named the sandbox's Python (3.12) keeps "python-3.11" in its config.
    stored = graph.clean_nodes(
        [node("in", "upload", file_id=1), node("py", "python"), node("out", "email", recipients="a@b.co")]
    )
    stored[1]["config"]["runtime"] = "python-3.11"
    edges = graph.clean_edges([link("in", "py"), link("py", "out")], stored)
    result = validation.validate(None, stored, edges, check_refs=False)
    assert result["valid"] is True and result["issues"] == []
    assert graph.current_nodes(stored)[1]["config"]["runtime"] == "python-3.12"
    assert stored[1]["config"]["runtime"] == "python-3.11"  # replies change, the stored graph waits for a save
    assert graph.clean_nodes(stored)[1]["config"]["runtime"] == "python-3.12"
    other = node("py", "python", runtime="python-2.7")
    assert graph.current_nodes([other]) == [other]


def test_visual_transform_expression_is_read_at_validation() -> None:
    raw = [node("in", "upload", file_id=1), node("vt", "visual_transform", operation="limit", expression="ten"),
           node("out", "email", recipients="a@b.co")]  # fmt: skip
    result = check(raw, [link("in", "vt"), link("vt", "out")])
    assert any('We couldn\'t read "ten"' in m for m in messages(result))


def test_store_database_table_name_shape() -> None:
    raw = [node("in", "upload", file_id=1),
           node("out", "store_database", connection_id=1, table='bad"name', write_mode="append")]  # fmt: skip
    result = check(raw, [link("in", "out")])
    assert any("Write the table as table or schema.table" in m for m in messages(result))


# --- The processing steps on DuckDB --------------------------------------------------------------------------------


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    connection = duckdb.connect(":memory:")
    connection.execute(
        "CREATE TABLE src AS SELECT * FROM (VALUES "
        "('North', 10, DATE '2026-01-01', 'a'), ('South', 20, DATE '2026-01-02', NULL), "
        "('North', 30, DATE '2026-01-03', 'c'), ('East', NULL, DATE '2026-01-04', 'd'), "
        "('North', 10, DATE '2026-01-01', 'a')) t(region, amount, day, note)"
    )
    connection.execute("CREATE TABLE people AS SELECT * FROM (VALUES ('North', 'Asha'), ('North', 'Ravi'), "
                       "('West', 'Mia')) t(region, owner)")  # fmt: skip
    yield connection
    connection.close()


def rows(con: duckdb.DuckDBPyConnection, built: sqlbuild.Built) -> list[tuple[Any, ...]]:
    return con.execute(built.sql, built.params).fetchall()


def cols(con: duckdb.DuckDBPyConnection, table: str = "src") -> sqlbuild.Columns:
    return executors.columns_of(con, table)


def test_filter_all_and_any(con: duckdb.DuckDBPyConnection) -> None:
    conditions = [{"field": "region", "op": "=", "value": "North"}, {"field": "amount", "op": ">", "value": "15"}]
    assert len(rows(con, sqlbuild.filter_step("src", cols(con), {"match": "all", "conditions": conditions}))) == 1
    assert len(rows(con, sqlbuild.filter_step("src", cols(con), {"match": "any", "conditions": conditions}))) == 4
    empty = sqlbuild.filter_step("src", cols(con), {"conditions": [{"field": "NOTE", "op": "is_empty"}]})
    assert [r[0] for r in rows(con, empty)] == ["South"]
    with pytest.raises(sqlbuild.StepProblem) as caught:
        sqlbuild.filter_step("src", cols(con), {"conditions": [{"field": "colour", "op": "=", "value": "x"}]})
    assert caught.value.message == "colour isn't in the data that arrives at this step."


def test_filter_values_are_parameters(con: duckdb.DuckDBPyConnection) -> None:
    sneaky = "x' OR 1=1 --"
    built = sqlbuild.filter_step("src", cols(con), {"conditions": [{"field": "region", "op": "=", "value": sneaky}]})
    assert sneaky not in built.sql
    assert rows(con, built) == []


def test_visual_transform_operations(con: duckdb.DuckDBPyConnection) -> None:
    def vt(operation: str, expression: str) -> list[tuple[Any, ...]]:
        config = {"operation": operation, "expression": expression}
        return rows(con, sqlbuild.visual_transform("src", cols(con), config))

    assert len(vt("filter", "region = North and amount >= 10")) == 3
    assert len(vt("filter", "region = South or region = East")) == 2
    assert vt("select", "region, amount")[0] == ("North", 10)
    assert vt("aggregate", "region, sum(amount) as total, count(*)") == [
        ("East", None, 1), ("North", 50, 3), ("South", 20, 1)]  # fmt: skip
    assert vt("sort", "amount desc")[0][1] == 30
    assert len(vt("limit", "2")) == 2
    with pytest.raises(sqlbuild.StepProblem):
        vt("select", "region, region")


def test_aggregate_counts_and_refuses_sum_of_text(con: duckdb.DuckDBPyConnection) -> None:
    metrics = [{"fn": "count_distinct", "column": "region"}]
    assert rows(con, sqlbuild.aggregate("src", cols(con), {"group_by": [], "metrics": metrics})) == [(3,)]
    with pytest.raises(sqlbuild.StepProblem) as caught:
        sqlbuild.aggregate("src", cols(con), {"metrics": [{"fn": "sum", "column": "region"}]})
    assert "isn't a number column" in caught.value.message


def test_sort_nulls_first_and_last(con: duckdb.DuckDBPyConnection) -> None:
    last = rows(con, sqlbuild.sort("src", cols(con), {"keys": [{"column": "amount", "direction": "asc"}]}))
    assert last[-1][1] is None
    first = rows(con, sqlbuild.sort("src", cols(con), {"keys": [{"column": "amount"}], "nulls": "first"}))
    assert first[0][1] is None


def test_deduplicate_keeps_first_or_last(con: duckdb.DuckDBPyConnection) -> None:
    assert len(rows(con, sqlbuild.deduplicate("src", cols(con), {}))) == 4
    by_region = rows(con, sqlbuild.deduplicate("src", cols(con), {"keys": ["region"], "keep": "first"}))
    assert [(r[0], r[1]) for r in by_region] == [("North", 10), ("South", 20), ("East", None)]
    config = {"keys": ["region"], "keep": "last", "order_by": "day"}
    latest = rows(con, sqlbuild.deduplicate("src", cols(con), config))
    assert ("North", 30) in [(r[0], r[1]) for r in latest]


def test_field_mapper_renames_drops_and_passes_new_columns(con: duckdb.DuckDBPyConnection) -> None:
    config = {"fields": [{"name": "region", "rename": "area"}, {"name": "note", "keep": False}]}
    built = sqlbuild.field_mapper("src", cols(con), config)
    con.execute(f"CREATE TABLE mapped AS {built.sql}")
    assert cols(con, "mapped").names == ["area", "amount", "day"]
    with pytest.raises(sqlbuild.StepProblem):
        sqlbuild.field_mapper("src", cols(con), {"fields": [{"name": "region", "rename": "amount"}]})


def test_clean_na_actions(con: duckdb.DuckDBPyConnection) -> None:
    assert len(rows(con, sqlbuild.clean_na("src", cols(con), {"action": "drop"}))) == 3
    config = {"columns": ["amount"], "action": "fill_value", "fill_value": "0"}
    assert [r[1] for r in rows(con, sqlbuild.clean_na("src", cols(con), config))] == [10, 20, 30, 0, 10]
    mean = rows(con, sqlbuild.clean_na("src", cols(con), {"columns": ["amount"], "action": "fill_mean"}))
    assert mean[3][1] == 18  # the average is 17.5, kept as an integer column
    previous = rows(con, sqlbuild.clean_na("src", cols(con), {"columns": ["note"], "action": "fill_previous"}))
    assert [r[3] for r in previous] == ["a", "a", "c", "d", "a"]


def test_join_types(con: duckdb.DuckDBPyConnection) -> None:
    left, right = cols(con), cols(con, "people")

    def joined(join_type: str) -> list[tuple[Any, ...]]:
        config = {"join_type": join_type, "left_key": "region", "right_key": "region"}
        return sorted(rows(con, sqlbuild.join("src", left, "people", right, config)), key=str)

    assert len(joined("inner")) == 6  # three North rows times two owners
    assert len(joined("left")) == 8
    assert len(joined("full")) == 9
    assert {r[0] for r in joined("right")} == {"North", "West"}
    lookup = joined("lookup")
    assert len(lookup) == 5 and {r[4] for r in lookup if r[0] == "North"} == {"Asha"}
    assert len(rows(con, sqlbuild.join("src", left, "people", right, {"join_type": "union"}))) == 8


def test_join_names_clashing_right_columns(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("CREATE TABLE other AS SELECT 'North' AS area, 'x' AS note")
    config = {"join_type": "inner", "left_key": "region", "right_key": "area"}
    built = sqlbuild.join("src", cols(con), "other", cols(con, "other"), config)
    con.execute(f"CREATE TABLE joined AS {built.sql}", built.params)
    assert cols(con, "joined").names == ["region", "amount", "day", "note", "area", "note_right"]


# --- Message templates ---------------------------------------------------------------------------------------------


def test_fill_replaces_known_names_only() -> None:
    values = {"workflow_name": "Daily <b>", "row_count": "1,200"}
    assert executors.fill("{{workflow_name}} sent {{ row_count }} rows {{unknown}}", values) == (
        "Daily <b> sent 1,200 rows {{unknown}}"
    )


@pytest.mark.parametrize(
    ("ms", "text"),
    [(900, "0 s"), (59_000, "59 s"), (60_000, "1 min"), (61_000, "1 min 1 s"), (3_600_000, "1 h"),
     (3_780_000, "1 h 3 min")],
)  # fmt: skip
def test_duration_text(ms: int, text: str) -> None:
    assert executors.duration_text(ms) == text
