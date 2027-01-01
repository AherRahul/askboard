"""Raw SQL for Insight AI (plan 08 section 4.7): who may run it, and the one way it runs.

The workspace setting "Raw SQL access" (`insight_ai_raw_sql`) decides:

| value          | effect                                                                                    |
|----------------|-------------------------------------------------------------------------------------------|
| `off`          | never: `run_sql` isn't offered and connection-wide verified answers can't run              |
| `policy_gated` | refused on a connection where an active security rule on its datasets covers the member   |
| `always`       | allowed everywhere; it bypasses row rules, as SQL Lab does for people who may bypass them |

Under `policy_gated` the guard is phase 07's SQL Lab guard (`covers_connection`): any active rule on the
connection's datasets that covers the member, row or column, because raw SQL would read past either.

Raw SQL follows phase 02's safety rules: parsed by the SQL Lab checker (one statement, read-only, the blocked
functions), run by phase 02's runner on the connection's read-only session with the workspace query timeout
and row cap, and written to Query History. Its results are never filtered, so an answer that used it carries
the "Unfiltered query" flag.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.connections import service as connections
from app.core.envelope import ApiError
from app.governance.policies import enforce
from app.models import Connection
from app.services import workspace as ws
from app.sqllab import checker, guardrails, jobs, runner
from app.sqllab.values import dtype_of, json_value, unique_names

SETTING = "insight_ai_raw_sql"
NOT_IN_WORKSPACE = "Raw SQL isn't allowed in this workspace."
RULES_APPLY = "Raw SQL isn't allowed here because row-level security applies to you."


def mode(db: Session, organization_id: int) -> str:
    return str(ws.get_value(db, organization_id, SETTING))


def refusal(db: Session, user_id: int, raw_mode: str, connection_id: int) -> str | None:
    """Why raw SQL can't run on this connection for this member, or None when it may."""
    if raw_mode not in ("policy_gated", "always"):
        return NOT_IN_WORKSPACE
    if raw_mode == "policy_gated" and enforce.covers_connection(db, user_id, connection_id):
        return RULES_APPLY
    return None


def require_allowed(db: Session, user_id: int, raw_mode: str, connection_id: int) -> None:
    """403 `raw_sql_not_allowed` with the plan's message when raw SQL can't run here."""
    reason = refusal(db, user_id, raw_mode, connection_id)
    if reason is not None:
        raise ApiError(403, "raw_sql_not_allowed", reason)


@dataclass
class RawRun:
    columns: list[dict[str, str]]
    rows: list[list[Any]]
    row_count: int  # rows returned (at most the limit)
    truncated: bool  # the query had more rows than the limit
    sql: str  # what ran: the statement without its trailing semicolons
    duration_ms: int


def run(
    db: Session,
    *,
    organization_id: int,
    user_id: int,
    row: Connection,
    sql: str,
    limit: int,
    history_source: str,
) -> RawRun:
    """Check and run one read-only statement, keeping at most `limit` rows (and the workspace's row cap).
    Raises 400 for SQL the checker refuses, 504 `query_timeout`, or 422 `query_failed` with the database's
    message."""
    cfg = connections.config_from_row(db, row)
    checked = checker.check(sql, cfg)
    if not checked.reads_only:
        # A connection may allow DDL and DML in SQL Lab; the assistant never writes.
        raise checker.refused(checker.READ_ONLY)
    rails = guardrails.read_for(db, organization_id)
    cap = max(1, limit if rails.max_rows is None else min(limit, rails.max_rows))
    started = time.monotonic()

    def spent() -> int:
        return int((time.monotonic() - started) * 1000)

    try:
        fetched = runner.fetch_rows(cfg, checked.text, None, timeout_s=rails.timeout_seconds, max_rows=cap + 1)
    except runner.Stopped as stop:
        _history(db, organization_id, user_id, row, cfg, checked.text, "failed", history_source, "timeout",
                 duration_ms=spent())  # fmt: skip
        raise ApiError(504, "query_timeout", runner.timeout_message(rails.timeout_seconds)) from stop
    except runner.QueryFailed as failure:
        _history(db, organization_id, user_id, row, cfg, checked.text, "failed", history_source, failure.message,
                 duration_ms=spent())  # fmt: skip
        raise ApiError(422, "query_failed", failure.message) from failure
    _history(db, organization_id, user_id, row, cfg, checked.text, "success", history_source, None,
             duration_ms=fetched.duration_ms, row_count=min(len(fetched.rows), cap))  # fmt: skip
    kept = fetched.rows[:cap]
    names = unique_names(fetched.names)
    columns = [{"name": name, "type": dtype_of([r[i] for r in kept])} for i, name in enumerate(names)]
    rows = [[json_value(v) for v in r] for r in kept]
    return RawRun(columns, rows, len(rows), len(fetched.rows) > cap, checked.text, fetched.duration_ms)


def _history(
    db: Session,
    organization_id: int,
    user_id: int,
    row: Connection,
    cfg: Any,
    sql: str,
    status: str,
    source: str,
    error: str | None,
    *,
    duration_ms: int | None = None,
    row_count: int | None = None,
) -> None:
    """Raw runs are written to Query History like SQL Lab's, with how long they took, committed at once so a
    failed run is kept too."""
    jobs.write_history(db, organization_id, user_id, row, cfg, sql, None, status, source, error,
                       duration_ms=duration_ms, row_count=row_count)  # fmt: skip
    db.commit()
