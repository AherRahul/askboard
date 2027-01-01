"""Inline runs of `POST /sql/run` (phase 11 sections 3.4, 3.5, 4.9 and 6.13): Python Lab's "Preview SQL results" and
its staging check.

`inline: true` runs the statement in the request, capped at 30 seconds (and at the workspace's own query timeout
when that is lower), and answers 200 with the rows as objects instead of 202 with a job:

    {"rows": [{...}], "columns": [{name, type}], "row_count", "has_more", "duration_ms", "limited_by_workspace"}

`has_more` drives the dialog's "100+ rows". `preview: true` writes no query history row (the preview calls send
both). Everything else is SQL Lab's: the connection must be usable, the checker must pass, the workspace's row
limit applies, and a member a row or column security rule covers on the connection gets 403
`security_policy_applies` (unless they may bypass rules). The refusal names the editor the run came from: the
Python editor's (4.9) when it sent `source: "python_lab"` or the member may only run Python, else the SQL editor's.

A member may have at most `MAX_RUNNING_PER_MEMBER` inline runs going at once (a Redis counter), like jobs.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core import clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.models import Connection
from app.pylab.constants import PREVIEW_TIMEOUT_SECONDS
from app.sqllab import checker, guardrails, jobs, runner
from app.sqllab.schemas import RunIn

RUNNING_TTL = PREVIEW_TIMEOUT_SECONDS + 30
PYTHON_LAB_SOURCE = "python_lab"
PYTHON_LAB_SECURITY = (
    "An access rule covers you on {connection}, so the Python editor can't read it. Use its datasets, "
    "charts and boards instead."
)
TOO_MANY = f"You have {jobs.MAX_RUNNING_PER_MEMBER} queries running. Wait for one to finish."


def running_key(user_id: int) -> str:
    return f"sqlinline:{user_id}"


def security_refusal(connection_name: str) -> ApiError:
    """Python Lab's wording of the 4.9 refusal (Preview SQL, staging and run submission)."""
    return ApiError(403, "security_policy_applies", PYTHON_LAB_SECURITY.format(connection=connection_name))


def _usable(
    db: Session, user_id: int, can_bypass: bool, connection_id: int, *, python_editor: bool
) -> tuple[Connection, Any]:
    try:
        return jobs.usable_connection(db, user_id, can_bypass, connection_id)
    except ApiError as refusal:
        # The SQL editor's own wording stands for its own runs; only the Python editor's are reworded.
        if refusal.code != "security_policy_applies" or not python_editor:
            raise
        found = db.get(Connection, connection_id)
        raise security_refusal(found.name if found is not None else "this source") from refusal


def run(
    db: Session, organization_id: int, user_id: int, can_bypass: bool, body: RunIn, *, python_editor: bool = True
) -> dict[str, Any]:
    """One page of the statement's rows, now. Raises the Phase 02 refusals, or 400 `query_failed` / `query_timeout`.
    `python_editor` says which editor's words a refusal uses (see the module note)."""
    record = body.record_history and not body.preview
    row, cfg = _usable(db, user_id, can_bypass, body.connection_id, python_editor=python_editor)
    try:
        checked = checker.check(body.sql, cfg)
    except ApiError as refusal:
        if record:  # a refused run shows as REFUSED in History, as in the job path
            jobs.write_history(db, organization_id, user_id, row, cfg, body.sql, body.schema_name, "rejected",
                               body.source, refusal.message)  # fmt: skip
            db.commit()
        raise
    rails = guardrails.read(db)
    timeout = max(1, min(PREVIEW_TIMEOUT_SECONDS, rails.timeout_seconds))
    redis = get_redis()
    key = running_key(user_id)
    if int(redis.incr(key)) > jobs.MAX_RUNNING_PER_MEMBER:
        redis.decr(key)
        raise ApiError(429, "too_many_queries", TOO_MANY)
    redis.expire(key, RUNNING_TTL)
    history = (
        jobs.write_history(db, organization_id, user_id, row, cfg, body.sql, body.schema_name, "running", body.source)
        if record
        else None
    )
    if history is not None:
        db.commit()
    try:
        page = runner.run_page(cfg, checked, body.schema_name, offset=body.offset, fetch_size=body.fetch_size,
                               max_rows=rails.max_rows, timeout_s=timeout)  # fmt: skip
    except runner.Stopped as stop:
        _close(db, history, "failed", runner.timeout_message(timeout))
        raise ApiError(400, "query_timeout", runner.timeout_message(timeout)) from stop
    except runner.QueryFailed as failure:
        _close(db, history, "failed", failure.message)
        raise ApiError(400, "query_failed", failure.message) from failure
    finally:
        redis.decr(key)
    _close(db, history, "success", None, duration_ms=page.duration_ms, row_count=len(page.rows))
    return {
        "rows": page.rows,
        "columns": page.columns,
        "row_count": len(page.rows),
        "has_more": page.has_more,
        "duration_ms": page.duration_ms,
        "limited_by_workspace": page.limited,
    }


def _close(db: Session, history: Any, status: str, error: str | None, *, duration_ms: int | None = None,
           row_count: int = 0) -> None:  # fmt: skip
    if history is None:
        return
    history.status, history.error_message = status, error
    history.duration_ms, history.row_count, history.finished_at = duration_ms, row_count, clock.now()
    db.commit()
