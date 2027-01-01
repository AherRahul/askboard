"""The step executors of a run (plan 10 section 4.16, the "Step engines" table).

Every step's output is a table in the run's DuckDB database (a file in the run folder, so DuckDB spills to disk
past its memory limit). Inputs fill their table from outside; processing steps run sqlglot-built SQL over their
upstream tables; outputs read their upstream table and send or write it.

An executor raises `StepFailed` with a sentence for the run panel, or `StepSkipped` with a reason.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import logging
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import duckdb
import httpx
import pandas as pd
from sqlalchemy import BigInteger as SaBigInteger
from sqlalchemy import Boolean, Column, Date, DateTime, Float, Integer, MetaData, Numeric, Table, Text, inspect, select
from sqlalchemy import delete as sa_delete
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import engines, guard
from app.connections import files as connection_files
from app.core import clock
from app.core.envelope import ApiError
from app.datasets import columns as cols
from app.datasets import imports, source, sync
from app.datasets import service as datasets_service
from app.governance import access
from app.integrations import senders
from app.models import (
    Dataset,
    DatasetImport,
    Organization,
    PythonLabArtifact,
    PythonLabJob,
    User,
    Workflow,
    WorkflowNodeState,
    WorkflowRun,
)
from app.plans import service as plans
from app.pylab import jobs as pylab_jobs
from app.pylab import runner as pylab_runner
from app.pylab import storage as pylab_storage
from app.pylab.constants import START_ALLOWANCE_SECONDS
from app.sqllab import checker, guardrails, runner
from app.sqllab.values import json_value
from app.workflows import rights, service, sqlbuild, uploads, validation
from app.workflows.graph import Graph

log = logging.getLogger(__name__)

MAX_ROWS = 5_000_000  # 4.12: rows between steps
DRY_RUN_ROWS = 10_000  # 4.16: what a dry run reads from a database or dataset
SAMPLE_ROWS = 100
BATCH_ROWS = 50_000
WRITE_BATCH = 5_000
API_MAX_BYTES = 50 * 1024 * 1024
API_PAGE_LIMIT = 50
CSV_ATTACHMENT_BYTES = 10 * 1024 * 1024

DRY_SKIPPED = "Skipped in a dry run"
UPSTREAM_SKIPPED = "Upstream step skipped"
TOO_MANY_ROWS = f"This step's output has more than {MAX_ROWS:,} rows, the most an automation step can pass on."
PYTHON_ONE_INPUT = "A Python Script step takes exactly one input: connect one step to it."
PYTHON_NOT_A_TABLE = "transform(input_df) must return a DataFrame."
PYTHON_FAILED = "The Python script failed."
PYTHON_OFF = "The Python editor is switched off in this workspace, so Python Script steps can't run."
PYTHON_PLACE = "python_lab.run"  # the access catalogue part whose switch also stops this step
PYTHON_TOO_SLOW = "The Python script didn't finish within {seconds} seconds."
# Appended to the member's script (after it, so the line numbers of their own code stay as they wrote them).
PYTHON_CALL = '\n\nlab.output("result", transform(input_df))\n'
# How long a step waits for the Python Lab queue on top of its own timeout.
PYTHON_QUEUE_ALLOWANCE = 60
PYTHON_POLL_SECONDS = 0.5
NO_TABLE = "The table {table} doesn't exist. Choose Create if missing to make it."
NO_COLUMN = "The table {table} has no column {column}."
NO_PRIMARY_KEY = "{column} isn't in the data that arrives at this step, so it can't be the primary key."
API_STATUS = "The API answered {status}{reason}."
API_REDIRECT = "The API answered with a redirect to {location}. Use that address instead."
API_NOT_JSON = "The API's reply isn't JSON."
API_NO_RECORDS = "There's no list of records at {path} in the API's reply."
API_TOO_LARGE = "The API's reply is larger than 50 MB."
API_TIMEOUT = "The API didn't answer within {seconds} seconds."
API_SCHEME = "Use an https:// address."
API_UNREACHABLE = "We couldn't reach the API: {reason}"


class StepFailed(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class StepSkipped(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class Outcome:
    table: str | None = None
    rows_in: int | None = None
    rows_out: int | None = None
    written: int = 0


@dataclass
class Context:
    db: Session
    run: WorkflowRun
    workflow: Workflow
    graph: Graph
    con: duckdb.DuckDBPyConnection
    folder: Path
    who: rights.Who
    user: User | None
    dry: bool
    remaining: Callable[[], float]
    cancelled: Callable[[], bool] = lambda: False  # the run's cancel flag (the engine's Redis key)
    tables: dict[str, str] = field(default_factory=dict)  # node id -> its output table
    marks: dict[str, tuple[str, str]] = field(default_factory=dict)  # incremental steps: (value, type) to keep
    run_failed: bool = False
    first_error: str | None = None
    attempts_sent: dict[str, int] = field(default_factory=dict)  # output node id -> the try it succeeded in
    python_jobs: dict[str, str] = field(default_factory=dict)  # Python Script node id -> its last sandbox job

    def table_name(self, node_id: str) -> str:
        return f"step_{list(self.graph.by_id).index(node_id) + 1}"

    def timeout(self, own: int) -> int:
        return max(1, min(own, int(self.remaining())))


# --- Tables in the run database ------------------------------------------------------------------------------------


def columns_of(con: duckdb.DuckDBPyConnection, table: str) -> sqlbuild.Columns:
    rows = con.execute(f"DESCRIBE {sqlbuild.q(table)}").fetchall()
    return sqlbuild.Columns([(str(r[0]), str(r[1])) for r in rows])


def count_rows(con: duckdb.DuckDBPyConnection, table: str) -> int:
    found = con.execute(f"SELECT count(*) FROM {sqlbuild.q(table)}").fetchone()  # noqa: S608 - a quoted name
    return int(found[0]) if found else 0


def sample(con: duckdb.DuckDBPyConnection, table: str, limit: int = SAMPLE_ROWS) -> dict[str, Any]:
    result = con.execute(f"SELECT * FROM {sqlbuild.q(table)} LIMIT {int(limit)}")  # noqa: S608
    names = [str(d[0]) for d in result.description or []]
    return {"columns": names, "rows": [[json_value(v) for v in row] for row in result.fetchall()]}


def _check_size(con: duckdb.DuckDBPyConnection, table: str) -> int:
    rows = count_rows(con, table)
    if rows > MAX_ROWS:
        raise StepFailed(TOO_MANY_ROWS)
    return rows


def create_from(ctx: Context, node_id: str, built: sqlbuild.Built) -> Outcome:
    table = ctx.table_name(node_id)
    ctx.con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(table)} AS {built.sql}", built.params)
    return Outcome(table=table, rows_out=_check_size(ctx.con, table))


def empty_like(ctx: Context, node_id: str, upstream: str | None) -> str:
    """An empty output with the upstream's columns ("Continue with empty output")."""
    table = ctx.table_name(node_id)
    if upstream:
        ctx.con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(table)} AS SELECT * FROM {sqlbuild.q(upstream)} LIMIT 0")  # noqa: S608
    else:
        ctx.con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(table)} (empty VARCHAR)")
    return table


class BatchLoader:
    """Appends batches of rows (from a database read) to one run table, within the row limit."""

    def __init__(self, con: duckdb.DuckDBPyConnection, table: str, limit: int) -> None:
        self.con, self.table, self.limit = con, table, limit
        self.rows = 0
        self.created = False

    def __call__(self, names: list[str], types: list[Any], rows: list[Any]) -> None:
        if self.created and not rows:
            return
        arrow = imports.arrow_table(names, types, rows)
        self.con.register("__wf_batch", arrow)
        try:
            if not self.created:
                self.con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(self.table)} AS SELECT * FROM __wf_batch")  # noqa: S608
                self.created = True
            else:
                self.con.execute(f"INSERT INTO {sqlbuild.q(self.table)} SELECT * FROM __wf_batch")  # noqa: S608
        finally:
            self.con.unregister("__wf_batch")
        self.rows += len(rows)
        if self.rows > self.limit:
            raise runner.Abort(TOO_MANY_ROWS)


def load_frame(ctx: Context, table: str, frame: pd.DataFrame) -> None:
    ctx.con.register("__wf_frame", frame)
    try:
        ctx.con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(table)} AS SELECT * FROM __wf_frame")  # noqa: S608
    finally:
        ctx.con.unregister("__wf_frame")


# --- Inputs ----------------------------------------------------------------------------------------------------------


def _literal(value: Any) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def _mark_of(value: Any) -> tuple[str, str]:
    if isinstance(value, bool):
        return json.dumps(value), "bool"
    if isinstance(value, (int, float)):
        return json.dumps(value), "number"
    if isinstance(value, datetime):
        return value.isoformat(sep=" "), "timestamp"
    return str(value), "text"


def _stored_mark(db: Session, workflow_id: int, node_id: str) -> Any:
    state = db.get(WorkflowNodeState, (workflow_id, node_id))
    if state is None or state.watermark_value is None or state.watermark_type == "dataset":
        return None
    if state.watermark_type in ("number", "bool"):
        return json.loads(state.watermark_value)
    return state.watermark_value


def run_database(ctx: Context, node: dict[str, Any]) -> Outcome:
    config = node["config"]
    try:
        _row, cfg = rights.readable_connection(ctx.db, ctx.who, config.get("connection_id"))
    except rights.Refused as error:
        raise StepFailed(error.message) from None
    sql = str(config.get("sql") or "").strip()
    dialect = checker.dialect_of(cfg)
    if sql:
        problem = validation.sql_problem(sql, cfg)
        if problem:
            raise StepFailed(problem)
        base = f"({checker.strip_trailing(sql)}){source.alias('__wf_src', dialect)}"
    else:
        schema = str(config.get("schema") or "").strip() or None
        table = str(config.get("table") or "").strip()
        base = source.table_item(schema, table, dialect)
    where = None
    incremental = config.get("read_mode") == "incremental" and config.get("watermark_column")
    mark_column = str(config.get("watermark_column") or "")
    if incremental:
        last = _stored_mark(ctx.db, ctx.workflow.id, node["id"])
        if last is not None:
            where = f"{source.quote(mark_column, dialect)} > {_literal(last)}"
    limit = DRY_RUN_ROWS if ctx.dry else None
    query = source.limited("*", base, limit, dialect, where)
    table = ctx.table_name(node["id"])
    loader = BatchLoader(ctx.con, table, MAX_ROWS)
    timeout = ctx.timeout(guardrails.read_for(ctx.db, ctx.workflow.organization_id).timeout_seconds)
    try:
        runner.stream(cfg, query, None if sql else (str(config.get("schema") or "").strip() or None),
                      timeout_s=timeout, batch_size=BATCH_ROWS, on_batch=loader)  # fmt: skip
    except guard.AddressRefused as refused:
        raise StepFailed(refused.message) from None
    except runner.Abort as stop:
        raise StepFailed(str(stop)) from None
    except runner.Stopped:
        raise StepFailed(runner.timeout_message(timeout)) from None
    except runner.QueryFailed as failure:
        raise StepFailed(failure.message) from None
    rows = loader.rows
    if incremental and rows:
        columns = columns_of(ctx.con, table)
        try:
            name = columns.resolve(mark_column)
        except sqlbuild.StepProblem:
            raise StepFailed(f"The watermark column {mark_column} isn't in the rows this query reads.") from None
        found = ctx.con.execute(f"SELECT max({sqlbuild.q(name)}) FROM {sqlbuild.q(table)}").fetchone()  # noqa: S608
        if found and found[0] is not None:
            ctx.marks[node["id"]] = _mark_of(found[0])
    return Outcome(table=table, rows_out=rows)


def run_dataset(ctx: Context, node: dict[str, Any]) -> Outcome:
    config = node["config"]
    try:
        dataset = rights.readable_dataset(ctx.db, ctx.who, config.get("dataset_id"))
    except rights.Refused as error:
        raise StepFailed(error.message) from None
    try:
        reader = source.reader(ctx.db, dataset)
    except Exception as error:  # an import that hasn't run, or a missing snapshot
        raise StepFailed(getattr(error, "message", "This dataset can't be read right now.")) from None
    chosen = [str(c) for c in (config.get("columns") or []) if c]
    known = {c.column_name for c in reader.columns}
    for name in chosen:
        if known and name not in known:
            raise StepFailed(f"The dataset has no column {name}.")
    select_list = ", ".join(source.quote(c, reader.dialect) for c in chosen) if chosen else "*"
    limit = config.get("row_limit")
    cap = DRY_RUN_ROWS if ctx.dry else MAX_ROWS + 1
    if isinstance(limit, int) or (isinstance(limit, str) and limit.strip().isdigit()):
        cap = min(cap, max(1, int(limit)))
    user_id = ctx.user.id if ctx.user is not None else ctx.workflow.created_by or 0
    sql = source.apply_security(ctx.db, user_id, dataset, reader.sql_for(select_list, cap))
    timeout = ctx.timeout(datasets_service.query_timeout(dataset))
    try:
        fetched = reader.run(sql, max_rows=cap, timeout_s=timeout)
    except runner.Stopped:
        raise StepFailed(runner.timeout_message(timeout)) from None
    except runner.QueryFailed as failure:
        raise StepFailed(failure.message) from None
    if len(fetched.rows) > MAX_ROWS:
        raise StepFailed(TOO_MANY_ROWS)
    table = ctx.table_name(node["id"])
    loader = BatchLoader(ctx.con, table, MAX_ROWS)
    loader(list(fetched.names), list(fetched.types), list(fetched.rows))
    return Outcome(table=table, rows_out=loader.rows)


def run_upload(ctx: Context, node: dict[str, Any]) -> Outcome:
    config = node["config"]
    stored = uploads.get_file(ctx.db, ctx.workflow, config.get("file_id"))
    if stored is None or not uploads.path_of(stored).exists():
        raise StepFailed(uploads.FILE_GONE)
    table = ctx.table_name(node["id"])
    try:
        uploads.load(ctx.con, uploads.path_of(stored), config, sqlbuild.q(table), DRY_RUN_ROWS if ctx.dry else None)
    except duckdb.Error as error:
        raise StepFailed(uploads.UNREADABLE.format(detail=str(error).split("\n")[0][:200])) from None
    except ValueError as error:  # pandas: no such sheet, unreadable workbook
        raise StepFailed(uploads.UNREADABLE.format(detail=str(error)[:200])) from None
    return Outcome(table=table, rows_out=_check_size(ctx.con, table))


# API


def dig(data: Any, path: str | None) -> Any:
    """`data.items` or `results.0.rows` in a JSON reply; None when it isn't there."""
    if not path:
        return data
    current = data
    for part in str(path).strip().split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return None
    return current


def _pinned(url: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    """Check the address (phase 01's SSRF guard) and connect to the checked IP: (url, headers, extensions)."""
    parts = urlsplit(url)
    allowed = ("https", "http") if get_settings().allow_private_networks else ("https",)
    if parts.scheme not in allowed or not parts.hostname:
        raise StepFailed(API_SCHEME)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        resolved = guard.resolve(parts.hostname, port)
    except guard.AddressRefused as refused:
        raise StepFailed(refused.message) from None
    address = f"[{resolved.address}]" if ":" in resolved.address else resolved.address
    netloc = f"{address}:{parts.port}" if parts.port else address
    host_header = parts.hostname if not parts.port else f"{parts.hostname}:{parts.port}"
    extensions = {"sni_hostname": parts.hostname} if parts.scheme == "https" else {}
    return (
        urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment)),
        {"Host": host_header},
        extensions,
    )


def _auth(ctx: Context, node: dict[str, Any]) -> tuple[dict[str, str], tuple[str, str] | None]:
    config = node["config"]
    kind = str(config.get("auth_type") or "none")
    name = service.catalog.AUTH_SECRET.get(kind)
    if name is None:
        return {}, None
    secret = service.read_secret(ctx.db, ctx.workflow, node["id"], name)
    if not secret:
        raise StepFailed("This step's secret isn't set. Type it again in the step's settings and save.")
    if kind == "bearer":
        return {"Authorization": f"Bearer {secret}"}, None
    if kind == "api_key":
        return {str(config.get("api_key_header") or "X-API-Key"): secret}, None
    return {}, (str(config.get("basic_user") or ""), secret)


def _fetch(client: httpx.Client, method: str, url: str, *, headers: dict[str, str], params: dict[str, Any],
           body: Any, auth: tuple[str, str] | None, timeout: float) -> Any:  # fmt: skip
    target, host, extensions = _pinned(url)
    sent = {**headers, **host}
    if auth is not None:
        sent["Authorization"] = "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
    request = client.build_request(method, target, headers=sent, params=params or None,
                                   json=body if method == "POST" and body is not None else None,
                                   timeout=timeout, extensions=extensions)  # fmt: skip
    try:
        response = client.send(request, stream=True)
    except httpx.TimeoutException:
        raise StepFailed(API_TIMEOUT.format(seconds=int(timeout))) from None
    except httpx.HTTPError as error:
        raise StepFailed(API_UNREACHABLE.format(reason=str(error) or type(error).__name__)) from None
    try:
        if 300 <= response.status_code < 400:
            raise StepFailed(API_REDIRECT.format(location=response.headers.get("location", "another address")))
        if response.status_code >= 400:
            reason = f" {response.reason_phrase}" if response.reason_phrase else ""
            raise StepFailed(API_STATUS.format(status=response.status_code, reason=reason))
        chunks = io.BytesIO()
        for chunk in response.iter_bytes():
            chunks.write(chunk)
            if chunks.tell() > API_MAX_BYTES:
                raise StepFailed(API_TOO_LARGE)
    finally:
        response.close()
    try:
        return json.loads(chunks.getvalue() or b"null")
    except ValueError:
        raise StepFailed(API_NOT_JSON) from None


def _records(reply: Any, path: str | None) -> list[Any]:
    found = dig(reply, path)
    if isinstance(found, dict):
        return [found]
    if not isinstance(found, list):
        if found is None and not path:
            return []
        raise StepFailed(API_NO_RECORDS.format(path=path or "the top"))
    return found


def run_api(ctx: Context, node: dict[str, Any]) -> Outcome:
    if ctx.dry:
        raise StepSkipped(DRY_SKIPPED)
    config = node["config"]
    try:
        headers = validation.parse_json_field(config.get("headers")) or {}
        params = dict(validation.parse_json_field(config.get("query")) or {})
        body = validation.parse_json_field(config.get("body"))
    except ValueError:
        raise StepFailed("A JSON field of this step isn't valid JSON.") from None
    auth_headers, basic = _auth(ctx, node)
    headers = {str(k): str(v) for k, v in dict(headers).items()} | auth_headers
    method = "POST" if config.get("method") == "POST" else "GET"
    timeout = float(ctx.timeout(int(config.get("timeout_seconds") or 30)))
    pagination = str(config.get("pagination") or "none")
    max_pages = max(1, min(API_PAGE_LIMIT, int(config.get("max_pages") or 10))) if pagination != "none" else 1
    url = str(config.get("url") or "").strip()
    records: list[Any] = []
    with httpx.Client(follow_redirects=False) as client:
        page_number = 1
        for _ in range(max_pages):
            page_params = dict(params)
            if pagination == "page":
                page_params[str(config.get("page_param") or "page")] = page_number
            reply = _fetch(client, method, url, headers=headers, params=page_params, body=body, auth=basic,
                           timeout=timeout)  # fmt: skip
            found = _records(reply, config.get("records_path"))
            records.extend(found)
            if len(records) > MAX_ROWS:
                raise StepFailed(TOO_MANY_ROWS)
            if pagination == "next_link":
                following = dig(reply, config.get("next_link_path"))
                if not following or not isinstance(following, str):
                    break
                url, params = urljoin(url, following), {}
            elif pagination == "page":
                if not found:
                    break
                page_number += 1
            elif pagination == "cursor":
                cursor = dig(reply, config.get("cursor_path"))
                if cursor in (None, "") or not found:
                    break
                params = {**params, str(config.get("cursor_param") or "cursor"): cursor}
            else:
                break
    table = ctx.table_name(node["id"])
    if not records:
        return Outcome(table=empty_like(ctx, node["id"], None), rows_out=0)
    frame = pd.json_normalize([r if isinstance(r, dict) else {"value": r} for r in records])
    for column in frame.columns:
        if frame[column].map(lambda v: isinstance(v, (list, dict))).any():
            frame[column] = frame[column].map(lambda v: json.dumps(v) if isinstance(v, (list, dict)) else v)
    frame.columns = [str(c) for c in frame.columns]
    load_frame(ctx, table, frame)
    return Outcome(table=table, rows_out=len(frame))


# --- Processing --------------------------------------------------------------------------------------------------

BUILDERS: dict[str, Callable[[str, sqlbuild.Columns, dict[str, Any]], sqlbuild.Built]] = {
    "visual_transform": sqlbuild.visual_transform,
    "filter": sqlbuild.filter_step,
    "aggregate": sqlbuild.aggregate,
    "deduplicate": sqlbuild.deduplicate,
    "field_mapper": sqlbuild.field_mapper,
    "clean_na": sqlbuild.clean_na,
    "sort": sqlbuild.sort,
}


def run_processing(ctx: Context, node: dict[str, Any], upstream: list[str]) -> Outcome:
    config = node["config"]
    if node["type"] == "python":
        return run_python(ctx, node, upstream)
    rows_in = sum(count_rows(ctx.con, t) for t in upstream)
    try:
        if node["type"] == "join":
            if len(upstream) != 2:
                raise StepFailed(sqlbuild.NEEDS_TWO)
            built = sqlbuild.join(upstream[0], columns_of(ctx.con, upstream[0]), upstream[1],
                                  columns_of(ctx.con, upstream[1]), config)  # fmt: skip
        else:
            builder = BUILDERS[node["type"]]
            built = builder(upstream[0], columns_of(ctx.con, upstream[0]), config)
        outcome = create_from(ctx, node["id"], built)
    except sqlbuild.StepProblem as problem:
        raise StepFailed(problem.message) from None
    except duckdb.InterruptException:
        raise
    except duckdb.Error as error:
        raise StepFailed(_duck_message(error)) from None
    outcome.rows_in = rows_in
    return outcome


def _duck_message(error: Exception) -> str:
    text = str(error).split("\n")[0]
    text = re.sub(r"^[A-Za-z ]+Error: ", "", text)
    return text[:300] or "This step couldn't run."


# --- The Python Script step (runs in the phase 11 sandbox) ---------------------------------------------------------


def _api_message(error: ApiError) -> str:
    """A refused submit as one sentence: the field's own message when it was a validation error."""
    fields = error.details.get("fields") if isinstance(error.details, dict) else None
    if isinstance(fields, dict) and fields:
        return str(next(iter(fields.values())))
    return error.message


def run_python(ctx: Context, node: dict[str, Any], upstream: list[str]) -> Outcome:
    """Run the step's script as a Python Lab job (plan 10, the Python Script row; plan 11 section 4).

    Python never runs in this worker: the upstream table is written to storage as Parquet, a job is queued for the
    sandbox with it staged as `input_df`, and this step waits for the job. The script's `transform(input_df)` is
    called by a line appended after it, and its DataFrame comes back as the job's "result" output, which becomes
    this step's table. The job shows in Python Lab's history (source "workflow") and the run step links it.
    """
    if len(upstream) != 1:
        raise StepFailed(PYTHON_ONE_INPUT)
    if PYTHON_PLACE in access.switched_off(ctx.db, ctx.workflow.organization_id):
        raise StepFailed(PYTHON_OFF)
    config = node["config"]
    own = int(config.get("timeout_seconds") or 60)
    organization_id = ctx.workflow.organization_id
    rows_in = count_rows(ctx.con, upstream[0])
    safe_node = re.sub(r"[^A-Za-z0-9_-]", "_", str(node["id"]))[:60]
    relpath = f"org_{organization_id}/workflows/runs/{ctx.run.id}/{safe_node}.parquet"
    path = connection_files.storage_root() / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        target = str(path).replace("'", "''")
        ctx.con.execute(f"COPY {sqlbuild.q(upstream[0])} TO '{target}' (FORMAT parquet)")
        job = _submit_python(ctx, node, str(config.get("script") or ""), relpath)
        ctx.python_jobs[node["id"]] = job.id
        _wait_for_python(ctx, job, own)
        table = ctx.table_name(node["id"])
        _load_result(ctx, job, table)
    finally:
        path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            path.parent.rmdir()  # only when no other Python step of this run still has its file there
    return Outcome(table=table, rows_in=rows_in, rows_out=_check_size(ctx.con, table))


def _submit_python(ctx: Context, node: dict[str, Any], script: str, relpath: str) -> PythonLabJob:
    try:
        return pylab_jobs.submit(
            ctx.db,
            organization_id=ctx.workflow.organization_id,
            user_id=ctx.user.id if ctx.user else None,
            code=script + PYTHON_CALL,
            inputs=[{"alias": "input_df", "type": "parquet", "path": relpath}],
            source="workflow",
            parameters={"workflow_id": ctx.workflow.id, "run_id": ctx.run.id, "node_id": node["id"]},
            script_name=f"{ctx.workflow.name} - {node.get('name') or 'Python Script'}"[:255],
        )
    except ApiError as error:
        raise StepFailed(_api_message(error)) from None


def _wait_for_python(ctx: Context, job: PythonLabJob, own: int) -> None:
    """Poll the job until it finishes. It may wait in the queue for PYTHON_QUEUE_ALLOWANCE seconds, then has the
    step's own timeout once it runs. A cancelled or timed-out run stops the job and interrupts like DuckDB does,
    so the engine closes the run as it would for any other step."""
    started = time.monotonic()
    running_since: float | None = None
    while True:
        ctx.db.refresh(job)
        if job.status in pylab_runner.DONE:
            return
        now = time.monotonic()
        if job.status == "running" and running_since is None:
            running_since = now
        if ctx.remaining() <= 0 or ctx.cancelled():
            _stop_python(ctx, job)
            raise duckdb.InterruptException("The run was stopped.")
        limit = running_since + own + START_ALLOWANCE_SECONDS if running_since else started + PYTHON_QUEUE_ALLOWANCE
        if now > limit:
            _stop_python(ctx, job)
            raise StepFailed(PYTHON_TOO_SLOW.format(seconds=own))
        time.sleep(PYTHON_POLL_SECONDS)


def _stop_python(ctx: Context, job: PythonLabJob) -> None:
    with contextlib.suppress(ApiError):  # it finished in the meantime
        pylab_jobs.cancel(ctx.db, job, ctx.user.id if ctx.user else None)


def _load_result(ctx: Context, job: PythonLabJob, table: str) -> None:
    if job.status != "succeeded":
        raise StepFailed((job.error_message or PYTHON_FAILED)[:500])
    found = ctx.db.scalars(
        select(PythonLabArtifact).where(PythonLabArtifact.job_id == job.id, PythonLabArtifact.name == "result")
    ).first()
    if found is None or found.kind != "dataframe" or not found.storage_path:
        raise StepFailed(PYTHON_NOT_A_TABLE)
    source_path = str(pylab_storage.path_of(found.storage_path)).replace("'", "''")
    ctx.con.execute(f"CREATE OR REPLACE TABLE {sqlbuild.q(table)} AS SELECT * FROM read_parquet('{source_path}')")  # noqa: S608


# --- Outputs -----------------------------------------------------------------------------------------------------


def duration_text(ms: int) -> str:
    seconds = max(0, ms // 1000)
    if seconds < 60:
        return f"{seconds} s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {seconds} s" if seconds else f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if minutes else f"{hours} h"


def run_url(ctx: Context) -> str:
    organization = ctx.db.get(Organization, ctx.workflow.organization_id)
    slug = organization.slug if organization is not None else ""
    return f"{get_settings().workspace_url(slug)}/app/workflows/{ctx.workflow.id}?run={ctx.run.id}"


def fill(template: str, values: dict[str, str]) -> str:
    """`{{name}}` replaced by plain text; unknown names stay as they are (no template engine runs code, 4.17)."""
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values.get(m.group(1), m.group(0)), template or "")


def template_values(ctx: Context, rows: int) -> dict[str, str]:
    started = ctx.run.started_at or clock.now()
    elapsed = int((clock.now() - started).total_seconds() * 1000)
    return {
        "workflow_name": ctx.workflow.name,
        "status": "failed" if ctx.run_failed else "succeeded",
        "row_count": f"{rows:,}",
        "duration": duration_text(elapsed),
        "run_url": run_url(ctx),
        "started_at": started.strftime("%Y-%m-%d %H:%M UTC"),
        "error": ctx.first_error or "",
    }


def _attachment(ctx: Context, table: str | None, kind: str) -> list[senders.Attachment]:
    if kind not in ("csv", "xlsx") or table is None:
        return []
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", ctx.workflow.name).strip("-") or "workflow"
    if kind == "csv":
        # DuckDB writes the CSV itself: whole numbers stay whole even next to an empty cell (pandas would say 40.0).
        path = ctx.folder / f"attachment-{table}.csv"
        ctx.con.execute(f"COPY (SELECT * FROM {sqlbuild.q(table)} LIMIT 1000000) TO {_path_literal(path)} "  # noqa: S608
                        "(FORMAT csv, HEADER true)")  # fmt: skip
        data = path.read_bytes()
        path.unlink(missing_ok=True)
        if len(data) > CSV_ATTACHMENT_BYTES:
            data = data[:CSV_ATTACHMENT_BYTES]
            data = data[: data.rfind(b"\n") + 1]
        return [senders.Attachment(f"{base}.csv", data, "text/csv")]
    frame = ctx.con.execute(f"SELECT * FROM {sqlbuild.q(table)} LIMIT 1000000").df()  # noqa: S608
    buffer = io.BytesIO()
    for column in frame.columns:  # Excel can't hold time zones
        if isinstance(frame[column].dtype, pd.DatetimeTZDtype):
            frame[column] = frame[column].dt.tz_localize(None)
    frame.head(1_000_000).to_excel(buffer, index=False, engine="openpyxl")
    return [senders.Attachment(f"{base}.xlsx", buffer.getvalue(),
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")]  # fmt: skip


def run_message(ctx: Context, node: dict[str, Any], table: str | None) -> Outcome:
    if ctx.dry:
        raise StepSkipped(DRY_SKIPPED)
    config = node["config"]
    rows = count_rows(ctx.con, table) if table else 0
    values = template_values(ctx, rows)
    org = ctx.workflow.organization_id
    if node["type"] == "email":
        text = fill(
            str(config.get("template") or "Automation {{workflow_name}} {{status}}: {{row_count}} rows."), values
        )
        subject = fill(str(config.get("subject") or "{{workflow_name}}: {{status}}"), values)
        attached = _attachment(ctx, table, str(config.get("attachment") or "none"))
        recipients = validation.split_list(config.get("recipients"))
        body = f"{text}\n\n{values['run_url']}"
        result = senders.send_email(
            ctx.db, org, recipients=recipients, subject=subject, text=body, attachments=attached
        )
    elif node["type"] == "slack":
        text = fill(str(config.get("template") or ""), values)
        if config.get("include_link", True) is not False:
            text = f"{text}\n{values['run_url']}"
        result = senders.send_slack(ctx.db, org, recipients=validation.split_list(config.get("channel")), text=text)
    else:
        text = fill(str(config.get("template") or ""), values)
        result = senders.send_whatsapp(ctx.db, org, recipients=validation.split_list(config.get("phones")), text=text)
    if not result.ok:
        raise StepFailed(result.error or "The message couldn't be sent.")
    return Outcome(rows_in=rows, rows_out=rows)


# Store to Database


def _sa_type(type_name: str) -> Any:
    base = sqlbuild.base_type(type_name)
    if base in ("TINYINT", "SMALLINT", "INTEGER", "UTINYINT", "USMALLINT"):
        return Integer()
    if base in ("BIGINT", "UINTEGER", "UBIGINT", "HUGEINT"):
        return SaBigInteger()
    if base in ("FLOAT", "REAL", "DOUBLE"):
        return Float()
    if base in ("DECIMAL", "NUMERIC"):
        found = re.search(r"\((\d+)\s*,\s*(\d+)\)", type_name)
        return Numeric(int(found.group(1)), int(found.group(2))) if found else Numeric()
    if base == "BOOLEAN":
        return Boolean()
    if base == "DATE":
        return Date()
    if base.startswith("TIMESTAMP"):
        return DateTime(timezone="TIME ZONE" in type_name.upper() or base == "TIMESTAMPTZ")
    return Text()


def _target_names(config: dict[str, Any]) -> tuple[str | None, str]:
    schema, table = validation.split_table(str(config.get("table") or "").strip())
    if schema is None:
        schema = str(config.get("schema") or "").strip() or None
    return schema, table


def run_store_database(ctx: Context, node: dict[str, Any], table: str | None) -> Outcome:
    if ctx.dry:
        raise StepSkipped(DRY_SKIPPED)
    if table is None:
        raise StepSkipped(UPSTREAM_SKIPPED)
    config = node["config"]
    if config.get("target") == "dataset":
        return store_dataset(ctx, node, table)
    try:
        _row, cfg = rights.writable_connection(ctx.db, ctx.who, config.get("connection_id"))
    except rights.Refused as error:
        raise StepFailed(error.message) from None
    schema, name = _target_names(config)
    mode = str(config.get("write_mode") or "append")
    columns = columns_of(ctx.con, table)
    keys = [k.strip() for k in str(config.get("primary_key") or "").split(",") if k.strip()]
    if mode == "upsert":
        if not keys:
            raise StepFailed("Upsert needs a primary key.")
        for key in keys:
            if key not in columns.types:
                raise StepFailed(NO_PRIMARY_KEY.format(column=key))
    label = f"{schema}.{name}" if schema else name
    try:
        engine = engines.engine_for(cfg)
    except guard.AddressRefused as refused:
        raise StepFailed(refused.message) from None
    written = 0
    try:
        with engine.begin() as conn:
            exists = inspect(conn).has_table(name, schema=schema)
            metadata = MetaData()
            if not exists:
                if mode != "create":
                    raise StepFailed(NO_TABLE.format(table=label))
                target = Table(name, metadata, *[Column(n, _sa_type(t), primary_key=n in keys)
                                                 for n, t in columns.pairs], schema=schema)  # fmt: skip
                target.create(conn)
            else:
                target = Table(name, metadata, schema=schema, autoload_with=conn)
                for column in columns.names:
                    if column not in target.c:
                        raise StepFailed(NO_COLUMN.format(table=label, column=column))
            if mode == "replace":
                conn.execute(sa_delete(target))
            statement: Any = target.insert()
            if mode == "upsert":
                updates = [c for c in columns.names if c not in keys]
                if cfg.db_type == "postgres":
                    pg = pg_insert(target)
                    changed = {c: pg.excluded[c] for c in updates}
                    statement = (pg.on_conflict_do_update(index_elements=keys, set_=changed)
                                 if updates else pg.on_conflict_do_nothing(index_elements=keys))  # fmt: skip
                else:
                    my = mysql_insert(target)
                    statement = my.on_duplicate_key_update({c: my.inserted[c] for c in updates or keys[:1]})
            listed = ", ".join(sqlbuild.q(c) for c in columns.names)
            result = ctx.con.execute(f"SELECT {listed} FROM {sqlbuild.q(table)}")  # noqa: S608 - quoted names
            while True:
                if ctx.remaining() <= 0:
                    raise StepFailed("The run ran out of time while writing.")
                batch = result.fetchmany(WRITE_BATCH)
                if not batch:
                    break
                conn.execute(statement, [dict(zip(columns.names, row, strict=True)) for row in batch])
                written += len(batch)
    except StepFailed:
        raise
    except Exception as error:  # the database's own refusal: a missing unique key for upsert, a type clash
        message = runner.clean_error(cfg, error)
        raise StepFailed(message.split("\n")[0][:300]) from None
    return Outcome(rows_in=written, rows_out=written, written=written)


# The workspace dataset (Parquet) target


def _unique_dataset_name(db: Session, wanted: str) -> str:
    from sqlalchemy import func, select

    base = (wanted or "Automation output").strip()[:240]
    name, n = base, 2
    while db.scalar(select(Dataset.id).where(func.lower(Dataset.name) == name.lower())) is not None:
        name, n = f"{base} ({n})", n + 1
    return name


def store_dataset(ctx: Context, node: dict[str, Any], table: str) -> Outcome:
    config = node["config"]
    db = ctx.db
    state = db.get(WorkflowNodeState, (ctx.workflow.id, node["id"]))
    wanted = config.get("dataset_id")
    if wanted in (None, "") and state is not None and state.watermark_type == "dataset":
        wanted = state.watermark_value
        if db.get(Dataset, int(str(wanted))) is None:
            wanted = None
    try:
        dataset = rights.dataset_target(db, ctx.who, wanted)
    except rights.Refused as error:
        raise StepFailed(error.message) from None
    columns = columns_of(ctx.con, table)
    mode = str(config.get("write_mode") or "append")
    if dataset is None:
        try:  # phase 12: a new dataset needs room in the plan
            plans.check_limit(db, ctx.workflow.organization_id, "datasets")
        except ApiError as error:
            raise StepFailed(error.message) from None
        dataset = Dataset(organization_id=ctx.workflow.organization_id,
                          name=_unique_dataset_name(db, str(config.get("table") or ctx.workflow.name)),
                          description=f"Written by the automation {ctx.workflow.name}.", source_type="python",
                          query_mode="import", created_by=ctx.user.id if ctx.user else None,
                          updated_by=ctx.user.id if ctx.user else None)  # fmt: skip
        db.add(dataset)
        db.flush()
        if state is None:
            state = WorkflowNodeState(organization_id=ctx.workflow.organization_id, workflow_id=ctx.workflow.id,
                                      node_id=node["id"])  # fmt: skip
            db.add(state)
        state.watermark_value, state.watermark_type, state.updated_by_run_id = str(dataset.id), "dataset", ctx.run.id
        db.commit()
    record = DatasetImport(organization_id=dataset.organization_id, dataset_id=dataset.id, trigger="workflow",
                           strategy="full", status="running", created_by=ctx.user.id if ctx.user else None,
                           started_at=clock.now())  # fmt: skip
    db.add(record)
    db.commit()
    staging = ctx.folder / f"dataset-{dataset.id}"
    staging.mkdir(parents=True, exist_ok=True)
    new_part = staging / "new.parquet"
    copy_sql = f"COPY (SELECT * FROM {sqlbuild.q(table)}) TO {_path_literal(new_part)}"  # noqa: S608 - quoted
    ctx.con.execute(f"{copy_sql} (FORMAT PARQUET, COMPRESSION ZSTD)")
    previous = db.get(DatasetImport, dataset.current_import_id) if dataset.current_import_id else None
    old_parts = [p for p in source.snapshot_files(previous) if p.exists()] if previous is not None else []
    assembled = staging / "assembled"
    assembled.mkdir(parents=True, exist_ok=True)
    keys = [k.strip() for k in str(config.get("primary_key") or "").split(",") if k.strip()]
    try:
        if mode == "append" and old_parts:
            for index, part in enumerate(old_parts, start=1):
                shutil.copy2(part, assembled / f"part-{index:04d}.parquet")
            shutil.move(str(new_part), assembled / f"part-{len(old_parts) + 1:04d}.parquet")
        elif mode == "upsert" and old_parts:
            for key in keys:
                if key not in columns.types:
                    raise StepFailed(NO_PRIMARY_KEY.format(column=key))
            imports._merge(old_parts, [new_part], keys, assembled / "part-0001.parquet")
        else:
            shutil.move(str(new_part), assembled / "part-0001.parquet")
        parts = sorted(assembled.glob("*.parquet"))
        total, schema, _mark = imports._describe(parts, None)
        fresh = [cols.from_type_name(c["name"], c["type"]) for c in schema]  # a DATE column added here is temporal
        stored = [(c.column_name, c.data_type) for c in sync.stored_source_columns(db, dataset.id)]
        changes = cols.compare(stored, fresh)
        if changes.any:
            sync.apply(db, dataset, changes, fresh, None)
        final = source.import_dir(dataset.organization_id, dataset.id) / str(record.id)
        shutil.rmtree(final, ignore_errors=True)
        final.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(assembled), str(final))
        files = sorted(final.rglob("*.parquet"))
        size = sum(p.stat().st_size for p in files)
        now = clock.now()
        record.status, record.finished_at = "succeeded", now
        record.storage_path = final.relative_to(connection_files.storage_root()).as_posix()
        record.parts = [{"path": p.relative_to(final).as_posix(), "bytes": p.stat().st_size} for p in files]
        record.row_count, record.rows_added, record.byte_size, record.schema = (
            total,
            count_rows(ctx.con, table),
            size,
            schema,
        )
        dataset.current_import_id = record.id
        dataset.import_status, dataset.import_error = "succeeded", None
        dataset.imported_at = dataset.last_refreshed_at = now
        dataset.imported_row_count, dataset.imported_bytes = total, size
        db.commit()
    except StepFailed:
        db.rollback()
        _fail_import(db, record.id)
        raise
    except Exception as error:
        db.rollback()
        log.exception("automation dataset write failed")
        _fail_import(db, record.id)
        raise StepFailed(_duck_message(error)) from None
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    imports.prune(db, dataset)
    source.forget(dataset.organization_id, dataset.id)
    written = count_rows(ctx.con, table)
    return Outcome(rows_in=written, rows_out=written, written=written)


def _fail_import(db: Session, import_id: int) -> None:
    record = db.get(DatasetImport, import_id)
    if record is not None:
        record.status, record.finished_at = "failed", clock.now()
        record.error = "The automation couldn't write this dataset."
        db.commit()


def _path_literal(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def pause_briefly(attempt: int) -> None:
    time.sleep(min(0.5 * attempt, 5))
