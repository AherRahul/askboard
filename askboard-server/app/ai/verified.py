"""Verified answers (plan 08 sections 3.20, 3.21, 4.14, 5.13 and 6.11): a question in plain words and the SQL
that answers it. Insight AI runs a matching verified answer instead of writing its own query.

- An answer applies to one dataset or one database connection.
- SQL: one SELECT statement (phase 02's parser and rules). A **dataset answer** names its dataset as a table
  (`FROM "Orders"`); before it runs, every such name is replaced, with sqlglot, by the
  dataset's governed subquery: the dataset's own rows with the member's row rules applied and their hidden
  columns left out (phase 07's compile step, the same one charts use). A dataset answer reads nothing but its
  dataset (and its own CTEs), so it can't reach around the dataset's rules. A **connection answer** runs as
  raw SQL, only where Raw SQL access allows it for the member (`app/ai/raw_sql.py`).
- Both run through phase 02's runner with the workspace query timeout and row cap, and are written to Query
  History.
- Answers made by an AI (`create_verified_query`) start "Not verified"; only a person verifies. Changing the
  SQL or what an answer applies to clears "Verified" until someone verifies it again.
- Reading needs `saved_queries.read`; adding, editing, verifying, withdrawing and deleting need
  `saved_queries.manage`. Answers on datasets or connections outside the member's reach are left
  out of lists and answer 404.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, or_, select, true
from sqlalchemy.orm import Session
from sqlglot import exp

from app.ai import raw_sql
from app.connections import registry
from app.connections import service as connections
from app.core import audit, clock
from app.core.envelope import ApiError, not_found, validation_error
from app.datasets import source
from app.governance import reach
from app.governance.policies import enforce
from app.models import Connection, Dataset, User, VerifiedAnswer
from app.sqllab import checker, guardrails, jobs, runner
from app.sqllab.values import dtype_of, json_value, unique_names

if TYPE_CHECKING:
    from app.ai.tools.base import ToolContext
    from app.api.deps import Auth

READ = "saved_queries.read"
MANAGE = "saved_queries.manage"

QUESTION_MIN = 5
QUESTION_MAX = 300
NOTE_MAX = 1000
SQL_MAX = 100_000
RUN_ROWS = 5  # "Run SQL" in the dialog

ENTER_QUESTION = "Enter the question."
CHOOSE_TARGET = "Choose a dataset or source."
ENTER_SQL = "Enter the SQL."
ONE_SELECT = "Only a single SELECT query can be saved."
ONLY_THIS_DATASET = 'An answer on a dataset reads only that dataset. Use its name as the table: FROM "{name}".'
NOT_VERIFIED = (
    "This answer isn't verified yet, so it can't be run. Answer from the datasets, or ask someone to verify it."
)

# Stands in for the dataset in the person's SQL until the governed subquery is put in its place.
MARK = "__dv_verified_source"
_MARK_RE = re.compile(rf"(?<![A-Za-z0-9_]){MARK}(?![A-Za-z0-9_])")


# --- What an answer applies to ---------------------------------------------------------------------------------


@dataclass
class Target:
    kind: str  # dataset, connection
    id: int
    name: str
    dataset: Dataset | None = None
    connection: Connection | None = None

    @property
    def connection_id(self) -> int | None:
        return (
            self.connection.id
            if self.connection is not None
            else (self.dataset.connection_id if self.dataset else None)
        )


def target_of(db: Session, auth: Auth, dataset_id: int | None, connection_id: int | None) -> Target:
    """The dataset or connection, if the member reaches it; 404 otherwise (as a missing one)."""
    if dataset_id is not None:
        dataset = db.get(Dataset, dataset_id) if dataset_id > 0 else None
        if (
            dataset is None
            or dataset.organization_id != auth.org_id
            or not reach.reaches(db, auth, "dataset", dataset.id, dataset.created_by, "datasets.read")
        ):
            raise not_found()
        return Target("dataset", dataset.id, dataset.name, dataset=dataset)
    if connection_id is not None:
        row = connections.get_row(db, connection_id)
        if not reach.reaches(db, auth, "database", row.id, row.created_by, "databases.read"):
            raise not_found()
        return Target("connection", row.id, row.name, connection=row)
    raise validation_error({"applies_to": CHOOSE_TARGET})


def _connection_dialect(row: Connection) -> str:
    spec = registry.get_type(row.db_type)
    if spec is None:
        return "postgres"
    return spec.dialect or ("duckdb" if spec.is_file else "postgres")


def dialect_of(db: Session, target: Target) -> str:
    """The dialect the answer's SQL is written in: its database's."""
    if target.dataset is not None:
        return enforce.connection_dialect(db, target.dataset)
    assert target.connection is not None
    return _connection_dialect(target.connection)


# --- Checking the SQL ------------------------------------------------------------------------------------------


def _sql_error(code: str, message: str) -> ApiError:
    """A 400 the dialog shows under its SQL editor."""
    return ApiError(400, code, message, {"fields": {"sql": message}})


def parse_select(sql: str, dialect: str) -> exp.Expr:
    """One read-only SELECT (UNION and WITH included), or 400 with the plan's messages."""
    text = checker.strip_trailing(sql.strip())
    if not text:
        raise _sql_error("validation_error", ENTER_SQL)
    try:
        statements = checker.parse(text, dialect)
    except ApiError as err:
        raise _sql_error(err.code, err.message) from err
    if len(statements) != 1:
        raise _sql_error("sql_multiple_statements" if statements else "sql_not_select", ONE_SELECT)
    statement = statements[0]
    if not isinstance(statement, exp.Select | exp.SetOperation):
        raise _sql_error("sql_not_select", ONE_SELECT)
    for node in statement.walk():
        if isinstance(node, checker.WRITE_NODES):
            raise _sql_error("sql_not_select", ONE_SELECT)
        if isinstance(node, exp.Select) and (node.args.get("into") or node.args.get("locks")):
            raise _sql_error("sql_not_select", ONE_SELECT)
        if isinstance(node, exp.Func):
            name = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if name in checker.FILE_BLOCKED_FUNCTIONS or name in checker.SERVER_BLOCKED_FUNCTIONS:
                raise _sql_error("statement_not_allowed", f"The function {name} isn't allowed here.")
    return statement


def _dataset_names(dataset: Dataset) -> set[str]:
    """The table names that mean this dataset: its own name, and its table's name for a table dataset."""
    names = {dataset.name.strip().lower()}
    if dataset.source_type == "table" and dataset.table_name:
        names.add(dataset.table_name.lower())
    return names


def dataset_tables(tree: exp.Expr, dataset: Dataset) -> list[exp.Table]:
    """The table references that name the dataset; refuses any other table (CTEs aside)."""
    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    names = _dataset_names(dataset)
    found = []
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):  # a table function, a path...
            raise _sql_error("unknown_table", ONLY_THIS_DATASET.format(name=dataset.name))
        key = table.name.lower()
        if not table.args.get("db") and key in ctes:
            continue
        if key not in names or table.args.get("catalog"):
            raise _sql_error("unknown_table", ONLY_THIS_DATASET.format(name=dataset.name))
        found.append(table)
    return found


def check_sql(db: Session, target: Target, sql: str) -> None:
    """The checks a save runs: one SELECT, and a dataset answer reads only its dataset."""
    tree = parse_select(sql, dialect_of(db, target))
    if target.dataset is not None:
        dataset_tables(tree, target.dataset)


# --- Running ---------------------------------------------------------------------------------------------------


@dataclass
class VerifiedRun:
    """What one run of an answer gives (contract 1: the conversation tools build a result and a step from it)."""

    columns: list[dict[str, Any]]
    rows: list[list[Any] | dict[str, Any]]
    row_count: int
    sql: str  # the answer's SQL as written (How I got this shows it)
    source_type: str  # dataset or connection
    source_id: int
    source_name: str
    rls_applied: bool
    unfiltered: bool
    truncated: bool = False


@dataclass
class Governed:
    sql: str  # what runs
    reader: source.Reader
    rls_applied: bool


def governed_sql(db: Session, user_id: int, dataset: Dataset, sql: str) -> Governed:
    """The answer's SQL with each mention of its dataset replaced by the dataset's governed subquery."""
    reader = source.reader(db, dataset)
    tree = parse_select(sql, enforce.connection_dialect(db, dataset))
    tables = dataset_tables(tree, dataset)
    shield, who = enforce.shield_of(db, user_id, dataset)
    if shield is not None and who is not None and shield.hidden:
        lowered = {h.lower(): h for h in shield.hidden}
        named = {lowered[c.name.lower()] for c in tree.find_all(exp.Column) if c.name.lower() in lowered}
        if named:
            raise enforce.column_hidden(named, who)
    for table in tables:
        # Keep the name the SQL used for it (its alias, or the table name spelled as written), so qualified
        # columns such as "Orders".region still resolve.
        written_alias = table.args.get("alias")
        alias = written_alias.copy() if written_alias is not None else exp.TableAlias(this=table.this.copy())
        table.replace(exp.Table(this=exp.to_identifier(MARK), alias=alias))
    written = tree.sql(dialect=reader.dialect)
    governed = source.apply_security(db, user_id, dataset, reader.sql_for("*"))
    final = _MARK_RE.sub(lambda _m: f"({governed}\n)", written)
    rls = shield is not None and (shield.blocked or bool(shield.row_rules))
    return Governed(final, reader, rls)


def _run_dataset(db: Session, user_id: int, dataset: Dataset, sql: str, limit: int, history_source: str) -> VerifiedRun:
    governed = governed_sql(db, user_id, dataset, sql)
    reader = governed.reader
    if reader.cfg is not None and reader.snapshot is None:
        checker.check(governed.sql, reader.cfg)  # phase 02's rules on what really runs
    rails = guardrails.read_for(db, dataset.organization_id)
    cap = max(1, limit if rails.max_rows is None else min(limit, rails.max_rows))
    status, error, rows_read = "failed", None, None  # until the rows are back
    started = time.monotonic()
    try:
        fetched = reader.run(governed.sql, max_rows=cap + 1, timeout_s=rails.timeout_seconds)
        status, rows_read = "success", min(len(fetched.rows), cap)
    except runner.Stopped as stop:
        error = runner.timeout_message(rails.timeout_seconds)
        raise ApiError(504, "query_timeout", error) from stop
    except runner.QueryFailed as failure:
        error = failure.message
        raise ApiError(422, "query_failed", failure.message) from failure
    finally:
        spent = int((time.monotonic() - started) * 1000)
        _history(db, user_id, dataset, reader, governed.sql, status, history_source, error,
                 duration_ms=spent, row_count=rows_read)  # fmt: skip
    kept = fetched.rows[:cap]
    names = unique_names(fetched.names)
    columns: list[dict[str, Any]] = [{"name": n, "type": dtype_of([r[i] for r in kept])} for i, n in enumerate(names)]
    rows: list[list[Any] | dict[str, Any]] = [[json_value(v) for v in r] for r in kept]
    return VerifiedRun(
        columns=columns,
        rows=rows,
        row_count=len(rows),
        sql=sql,
        source_type="dataset",
        source_id=dataset.id,
        source_name=dataset.name,
        rls_applied=governed.rls_applied,
        unfiltered=False,
        truncated=len(fetched.rows) > cap,
    )


def _history(
    db: Session,
    user_id: int,
    dataset: Dataset,
    reader: source.Reader,
    sql: str,
    status: str,
    history_source: str,
    error: str | None,
    *,
    duration_ms: int | None = None,
    row_count: int | None = None,
) -> None:
    """Reads that reach the source database go to Query History (as dataset previews do), with how long they took;
    snapshots don't."""
    if reader.engine != "source" or reader.cfg is None or dataset.connection_id is None:
        return
    connection = db.get(Connection, dataset.connection_id)
    if connection is None:
        return
    jobs.write_history(
        db, dataset.organization_id, user_id, connection, reader.cfg, sql, reader.schema, status, history_source, error,
        duration_ms=duration_ms, row_count=row_count,
    )  # fmt: skip
    db.commit()


def run_sql(
    db: Session, auth: Auth, target: Target, sql: str, limit: int, *, history_source: str, raw_mode: str | None = None
) -> VerifiedRun:
    """Run an answer's SQL for this member: a dataset answer through its governed subquery, a connection
    answer as raw SQL where Raw SQL access allows it (403 `raw_sql_not_allowed` otherwise)."""
    if target.dataset is not None:
        if not auth.can("datasets.read"):
            raise ApiError(403, "forbidden", "You need the right Read Datasets to run an answer on a dataset.")
        return _run_dataset(db, auth.user.id, target.dataset, sql, limit, history_source)
    assert target.connection is not None
    mode = raw_mode if raw_mode is not None else raw_sql.mode(db, auth.org_id)
    raw_sql.require_allowed(db, auth.user.id, mode, target.connection.id)
    if not auth.can("sqllab.execute"):
        raise ApiError(403, "forbidden", "You need the right Run SQL to run an answer on a source.")
    ran = raw_sql.run(
        db,
        organization_id=auth.org_id,
        user_id=auth.user.id,
        row=target.connection,
        sql=sql,
        limit=limit,
        history_source=history_source,
    )
    rows: list[list[Any] | dict[str, Any]] = list(ran.rows)
    return VerifiedRun(
        columns=list(ran.columns),
        rows=rows,
        row_count=ran.row_count,
        sql=sql,
        source_type="connection",
        source_id=target.connection.id,
        source_name=target.connection.name,
        rls_applied=False,
        unfiltered=True,
        truncated=ran.truncated,
    )


def run_verified_answer(ctx: ToolContext, answer_id: int, limit: int) -> VerifiedRun:
    """Run a verified answer for the member the AI acts for (contract 1; `query_dataset` with `verified_answer`).

    Raises ToolError when it can't run: not found or out of reach, not verified, out of the chat's scope, raw
    SQL not allowed, the member's rights, or the database's own error.
    """
    from app.ai.tools.base import ToolError
    from app.ai.tools.base import not_found as tool_not_found

    db, auth = ctx.db, ctx.auth
    answer = db.get(VerifiedAnswer, answer_id)
    code = ctx.code("verified_answer", answer_id)
    if answer is None or answer.organization_id != ctx.organization_id:
        raise tool_not_found("verified_answer", code)
    if not answer.is_verified:
        raise ToolError("not_verified", NOT_VERIFIED)
    try:
        target = target_of(db, auth, answer.dataset_id, answer.connection_id)
    except ApiError:
        raise tool_not_found("verified_answer", code) from None
    ctx.check_scope(target.connection_id)
    if target.connection is not None:
        ctx.require("charts.export.raw")  # raw SQL also needs the raw export right, as run_sql does
    try:
        return run_sql(db, auth, target, answer.sql_text, limit, history_source="insight_ai", raw_mode=ctx.raw_sql)
    except ApiError as err:
        raise ToolError(err.code, err.message, "refused" if err.status < 500 else "error") from err


# --- The list and one answer -----------------------------------------------------------------------------------


def _in_reach(db: Session, auth: Auth) -> Any:
    """A WHERE clause: answers whose dataset or connection the member reaches."""
    datasets = reach.clause(db, auth, "dataset", "datasets.read")
    databases = reach.clause(db, auth, "database", "databases.read")
    return or_(
        and_(VerifiedAnswer.dataset_id.is_not(None), datasets if datasets is not None else true()),
        and_(VerifiedAnswer.connection_id.is_not(None), databases if databases is not None else true()),
    )


def _base(db: Session, auth: Auth) -> Any:
    return (
        select(VerifiedAnswer)
        .outerjoin(Dataset, Dataset.id == VerifiedAnswer.dataset_id)
        .outerjoin(Connection, Connection.id == VerifiedAnswer.connection_id)
        .where(_in_reach(db, auth))
    )


def get_row(db: Session, auth: Auth, answer_id: int) -> VerifiedAnswer:
    row = db.scalar(_base(db, auth).where(VerifiedAnswer.id == answer_id)) if answer_id > 0 else None
    if row is None:
        raise not_found()
    return row


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_rows(db: Session, auth: Auth, q: str, page: int, page_size: int) -> tuple[list[VerifiedAnswer], int, int]:
    """Newest first; `q` searches the question and the SQL, case ignored. Returns (rows, total, verified)."""
    query = _base(db, auth)
    term = q.strip()
    if term:
        like = _like(term)
        query = query.where(or_(VerifiedAnswer.question.ilike(like), VerifiedAnswer.sql_text.ilike(like)))
    counted = query.subquery()
    total = int(db.scalar(select(func.count()).select_from(counted)) or 0)
    verified = int(db.scalar(select(func.count()).select_from(counted).where(counted.c.is_verified.is_(True))) or 0)
    rows = list(
        db.scalars(
            query.order_by(VerifiedAnswer.updated_at.desc(), VerifiedAnswer.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return rows, total, verified


def _names(db: Session, rows: list[VerifiedAnswer]) -> dict[tuple[str, int], str]:
    """Dataset, connection and person names for a page of answers, in three queries."""
    found: dict[tuple[str, int], str] = {}
    dataset_ids = {r.dataset_id for r in rows if r.dataset_id}
    connection_ids = {r.connection_id for r in rows if r.connection_id}
    user_ids = {u for r in rows for u in (r.created_by, r.verified_by) if u}
    if dataset_ids:
        for item_id, name in db.execute(select(Dataset.id, Dataset.name).where(Dataset.id.in_(dataset_ids))):
            found[("dataset", item_id)] = name
    if connection_ids:
        for item_id, name in db.execute(
            select(Connection.id, Connection.name).where(Connection.id.in_(connection_ids))
        ):
            found[("connection", item_id)] = name
    if user_ids:
        query = select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(user_ids))
        for user_id, first, last, email in db.execute(query):
            found[("user", user_id)] = f"{first or ''} {last or ''}".strip() or email
    return found


def answer_out(row: VerifiedAnswer, names: dict[tuple[str, int], str]) -> dict[str, Any]:
    kind, item_id = ("dataset", row.dataset_id) if row.dataset_id else ("connection", row.connection_id)
    assert item_id is not None
    return {
        "id": row.id,
        "question": row.question,
        "sql": row.sql_text,
        "note": row.note,
        "applies_to": {"type": kind, "id": item_id, "name": names.get((kind, item_id), "")},
        "is_verified": row.is_verified,
        "verified_by": row.verified_by,
        "verified_by_name": names.get(("user", row.verified_by)) if row.verified_by else None,
        "verified_at": row.verified_at,
        "created_by": row.created_by,
        "created_by_name": names.get(("user", row.created_by)),
        "created_through": row.created_through,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def out(db: Session, row: VerifiedAnswer) -> dict[str, Any]:
    return answer_out(row, _names(db, [row]))


def outs(db: Session, rows: list[VerifiedAnswer]) -> list[dict[str, Any]]:
    names = _names(db, rows)
    return [answer_out(r, names) for r in rows]


# --- Changes ---------------------------------------------------------------------------------------------------


def _check_fields(question: str | None, note: str | None) -> dict[str, str]:
    problems: dict[str, str] = {}
    if question is not None:
        text = question.strip()
        if not (QUESTION_MIN <= len(text) <= QUESTION_MAX):
            problems["question"] = ENTER_QUESTION
    if note is not None and len(note) > NOTE_MAX:
        problems["note"] = f"Keep the note under {NOTE_MAX:,} characters."
    return problems


def _snapshot(row: VerifiedAnswer) -> dict[str, Any]:
    return {
        "question": row.question,
        "sql": row.sql_text,
        "note": row.note,
        "dataset_id": row.dataset_id,
        "connection_id": row.connection_id,
        "is_verified": row.is_verified,
    }


def _mark(row: VerifiedAnswer, verified: bool, user_id: int) -> None:
    row.is_verified = verified
    row.verified_by = user_id if verified else None
    row.verified_at = clock.now() if verified else None


def create(
    db: Session,
    auth: Auth,
    *,
    question: str,
    sql: str,
    note: str | None,
    dataset_id: int | None,
    connection_id: int | None,
    is_verified: bool,
    created_through: str = "app",
) -> VerifiedAnswer:
    """Add an answer (the caller commits). An AI's answers always start "Not verified"."""
    problems = _check_fields(question, note)
    if dataset_id is None and connection_id is None:
        problems["applies_to"] = CHOOSE_TARGET
    if not sql.strip():
        problems["sql"] = ENTER_SQL
    if problems:
        raise validation_error(problems)
    target = target_of(db, auth, dataset_id, connection_id)
    check_sql(db, target, sql)
    row = VerifiedAnswer(
        organization_id=auth.org_id,
        question=question.strip(),
        sql_text=checker.strip_trailing(sql.strip()),
        note=(note or "").strip() or None,
        dataset_id=target.id if target.kind == "dataset" else None,
        connection_id=target.id if target.kind == "connection" else None,
        created_by=auth.user.id,
        created_through=created_through,
    )
    _mark(row, is_verified and created_through == "app", auth.user.id)
    db.add(row)
    db.flush()
    audit.write(
        db,
        organization_id=auth.org_id,
        action="create",
        entity_type="verified_answer",
        entity_id=row.id,
        after=_snapshot(row),
    )
    return row


def update(db: Session, auth: Auth, row: VerifiedAnswer, body: dict[str, Any]) -> VerifiedAnswer:
    """Edit any field (the caller commits). New SQL or a new target clears "Verified" unless the same edit
    verifies it again (a person ticking "Mark as verified" in the dialog)."""
    problems = _check_fields(body.get("question"), body.get("note"))
    if "sql" in body and not str(body["sql"] or "").strip():
        problems["sql"] = ENTER_SQL
    if problems:
        raise validation_error(problems)
    before = _snapshot(row)
    dataset_id, connection_id = row.dataset_id, row.connection_id
    if "dataset_id" in body or "connection_id" in body:
        dataset_id, connection_id = body.get("dataset_id"), body.get("connection_id")
        if (dataset_id is None) == (connection_id is None):
            raise validation_error({"applies_to": CHOOSE_TARGET})
    target = target_of(db, auth, dataset_id, connection_id)
    sql = checker.strip_trailing(str(body["sql"]).strip()) if "sql" in body else row.sql_text
    changed_query = sql != row.sql_text or (dataset_id, connection_id) != (row.dataset_id, row.connection_id)
    if changed_query:
        check_sql(db, target, sql)
    if "question" in body:
        row.question = str(body["question"]).strip()
    if "note" in body:
        row.note = (body["note"] or "").strip() or None
    row.sql_text = sql
    row.dataset_id = target.id if target.kind == "dataset" else None
    row.connection_id = target.id if target.kind == "connection" else None
    if "is_verified" in body and body["is_verified"] is not None:
        if bool(body["is_verified"]) != row.is_verified or changed_query:
            _mark(row, bool(body["is_verified"]), auth.user.id)
    elif changed_query and row.is_verified:
        _mark(row, False, auth.user.id)
    row.updated_at = clock.now()
    db.flush()
    audit.write(
        db,
        organization_id=auth.org_id,
        action="update",
        entity_type="verified_answer",
        entity_id=row.id,
        before=before,
        after=_snapshot(row),
    )
    return row


def set_verified(db: Session, auth: Auth, row: VerifiedAnswer, verified: bool) -> VerifiedAnswer:
    """Verify or Withdraw (the caller commits)."""
    if row.is_verified != verified:
        before = _snapshot(row)
        _mark(row, verified, auth.user.id)
        row.updated_at = clock.now()
        db.flush()
        audit.write(
            db,
            organization_id=auth.org_id,
            action="update",
            entity_type="verified_answer",
            entity_id=row.id,
            before=before,
            after=_snapshot(row),
        )
    return row


def delete(db: Session, auth: Auth, row: VerifiedAnswer) -> None:
    audit.write(
        db,
        organization_id=auth.org_id,
        action="delete",
        entity_type="verified_answer",
        entity_id=row.id,
        before=_snapshot(row),
    )
    db.delete(row)


def verified_for_search(db: Session, auth: Auth) -> Any:
    """Verified answers in the member's reach (find_data and the Knows snapshot read these)."""
    return _base(db, auth).where(VerifiedAnswer.is_verified.is_(True))
