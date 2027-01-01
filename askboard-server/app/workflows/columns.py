"""`POST /workflows/{id}/columns` (plan 10 section 6.3): the columns arriving at a step, for the Filter, Join,
Aggregate and other column selects, before anything has run.

Inputs give their columns without reading the data where they can: a Database step's Known Columns, a dataset's
columns, an uploaded file's header. A Database step without Known Columns is read once with a one-row trial read.
API steps aren't called (that would be a real request), so their columns are unknown until a run.

Processing steps are worked out by running the step's own SQL on empty tables with the upstream columns in an
in-memory DuckDB, so a Field Mapper's renames or an Aggregate's metrics come out exactly as a run would make them.
"""

from __future__ import annotations

from typing import Any

import duckdb
from sqlalchemy.orm import Session

from app.core.envelope import validation_error
from app.datasets import source
from app.models import Workflow
from app.sqllab import checker, runner
from app.workflows import rights, sqlbuild, uploads, validation
from app.workflows.graph import Graph

TRIAL_TIMEOUT_S = 15
Cols = list[tuple[str, str | None]]


def _database(db: Session, who: rights.Who, config: dict[str, Any]) -> Cols | None:
    known = validation.split_list(config.get("known_columns"))
    if known:
        return [(name, None) for name in known]
    if not config.get("connection_id"):
        return None
    try:
        _row, cfg = rights.readable_connection(db, who, config["connection_id"])
    except rights.Refused:
        return None
    sql = str(config.get("sql") or "").strip()
    dialect = checker.dialect_of(cfg)
    if sql:
        if validation.sql_problem(sql, cfg):
            return None
        base = f"({checker.strip_trailing(sql)}){source.alias('__wf_src', dialect)}"
    elif config.get("table"):
        base = source.table_item(str(config.get("schema") or "").strip() or None, str(config["table"]), dialect)
    else:
        return None
    try:
        fetched = runner.fetch_rows(cfg, source.limited("*", base, 1, dialect), None, timeout_s=TRIAL_TIMEOUT_S,
                                    max_rows=1)  # fmt: skip
    except Exception:
        return None
    return [(name, None) for name in fetched.names]


def _dataset(db: Session, who: rights.Who, config: dict[str, Any]) -> Cols | None:
    try:
        dataset = rights.readable_dataset(db, who, config.get("dataset_id"))
    except rights.Refused:
        return None
    found = [(c.column_name, c.data_type) for c in source.dataset_columns(db, dataset.id)]
    chosen = [str(c) for c in (config.get("columns") or []) if c]
    if chosen:
        found = [c for c in found if c[0] in chosen]
    return [(name, _duck_type(kind)) for name, kind in found]


def _duck_type(pandas_type: str | None) -> str | None:
    """Phase 03 column types (pandas dtypes) as DuckDB types."""
    kind = (pandas_type or "").lower()
    if kind.startswith("int"):
        return "BIGINT"
    if kind.startswith("float"):
        return "DOUBLE"
    if kind == "bool":
        return "BOOLEAN"
    if kind.startswith("datetime"):
        return "TIMESTAMP"
    return "VARCHAR" if kind else None


def _upload(db: Session, workflow: Workflow, config: dict[str, Any]) -> Cols | None:
    stored = uploads.get_file(db, workflow, config.get("file_id"))
    if stored is None or not uploads.path_of(stored).exists():
        return None
    try:
        return [(c["name"], c["type"]) for c in uploads.columns_of(uploads.path_of(stored), config)]
    except Exception:
        return None


def _processing(con: duckdb.DuckDBPyConnection, node: dict[str, Any], upstream: list[Cols], index: int) -> Cols | None:
    if node["type"] == "python":
        return upstream[0] if upstream else None
    tables = []
    for position, columns in enumerate(upstream):
        name = f"in_{index}_{position}"
        listed = ", ".join(f"{sqlbuild.q(c)} {kind or 'VARCHAR'}" for c, kind in columns) or "empty VARCHAR"
        con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(name)} ({listed})")
        tables.append(name)
    try:
        if node["type"] == "join":
            if len(tables) != 2:
                return None
            built = sqlbuild.join(tables[0], sqlbuild.Columns(_typed(upstream[0])), tables[1],
                                  sqlbuild.Columns(_typed(upstream[1])), node["config"])  # fmt: skip
        else:
            from app.workflows.executors import BUILDERS

            built = BUILDERS[node["type"]](tables[0], sqlbuild.Columns(_typed(upstream[0])), node["config"])
        described = con.execute(f"DESCRIBE {built.sql}", built.params).fetchall()
    except (sqlbuild.StepProblem, duckdb.Error, KeyError):
        return upstream[0] if upstream else None
    return [(str(r[0]), str(r[1])) for r in described]


def _typed(columns: Cols) -> list[tuple[str, str]]:
    return [(name, kind or "VARCHAR") for name, kind in columns]


def resolve(db: Session, workflow: Workflow, who: rights.Who, nodes: list[dict[str, Any]],
            edges: list[dict[str, Any]], node_id: str) -> dict[str, Any]:  # fmt: skip
    graph = Graph(nodes, edges)
    if graph.node(node_id) is None:
        raise validation_error({"node_id": "There's no step with this id in the graph."})
    wanted = graph.reachable_from([node_id], forward=False)
    order = [n for n in (graph.order() or []) if n in wanted]
    found: dict[str, Cols | None] = {}
    con = duckdb.connect(":memory:")
    try:
        for index, current in enumerate(order):
            if current == node_id:
                break
            node = graph.by_id[current]
            config = node.get("config") or {}
            if node["type"] == "database":
                found[current] = _database(db, who, config)
            elif node["type"] == "dataset":
                found[current] = _dataset(db, who, config)
            elif node["type"] == "upload":
                found[current] = _upload(db, workflow, config)
            elif node["layer"] == "processing":
                upstream = [found.get(s) for s in graph.upstream(current)]
                if any(u is None for u in upstream) or not upstream:
                    found[current] = None
                else:
                    found[current] = _processing(con, node, [u for u in upstream if u is not None], index)
            else:
                found[current] = None
    finally:
        con.close()
    inputs = []
    for source_id in graph.upstream(node_id):
        columns = found.get(source_id)
        inputs.append({
            "node_id": source_id,
            "name": graph.name(source_id),
            "known": columns is not None,
            "columns": [{"name": n, "type": t} for n, t in (columns or [])],
        })  # fmt: skip
    first = inputs[0]["columns"] if inputs else []
    return {"node_id": node_id, "columns": first, "inputs": inputs}
