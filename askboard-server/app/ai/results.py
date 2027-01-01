"""AI results (plan 08 sections 4.10, 4.12 and 5.6): the rows behind a chart or table in a chat, code `res_`.

A data tool (`query_dataset`, a verified answer, phase 08's `run_sql`) stores what it read here: at most 1,000
rows, the spec to run it again, and the security fingerprint of the member it ran for. Two things read them back:

- `render_chart`, which draws a chart from the very rows the numbers came from (same `res_`);
- a shared chat (4.12, agent A's sharing): `fingerprint_for` is the security context of a reader for one source,
  and when it differs from the asker's, `reader_view` runs the stored spec again under the reader's own rules.

The fingerprint plays the part of phase 04's security context hash: it is a SHA-256 over what the reader's
covering row and column rules do to the source (the hidden columns and the compiled row filter, with the
reader's own variable values in it). Two people the rules treat the same way get the same fingerprint, so they
see the same rows; anyone else gets a different one.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.ai.codes import signer_for
from app.ai.tools.base import MAX_BLOCK_ROWS, Caller, ToolContext, ToolError
from app.charts import registry as chart_types
from app.charts import service as chart_service
from app.core import clock
from app.core.envelope import ApiError
from app.datasets import source
from app.governance import reach
from app.governance.policies import enforce
from app.models import AiResult, Connection, Dataset
from app.sqllab import jobs

if TYPE_CHECKING:
    from app.api.deps import Auth

# AI client results (phase 09) are kept a day, then the nightly job deletes them.
CLIENT_RESULT_TTL = timedelta(hours=24)
# What query history calls the AI's own reads.
HISTORY_SOURCE = "insight_ai"
BYPASS = "security_policies.bypass"


# --- Security fingerprints ---------------------------------------------------------------------------------------


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def dataset_fingerprint(db: Session, user_id: int, dataset: Dataset) -> str:
    """What the member's covering rules do to one dataset, hashed. No covering rule: the open fingerprint."""
    shield, who = enforce.shield_of(db, user_id, dataset)
    payload: dict[str, Any] = {"source": f"dataset:{dataset.id}"}
    if shield is not None and who is not None:
        dialect = enforce.connection_dialect(db, dataset)
        where = enforce.where_sql(shield, who, dialect, source.calculated_sql(shield.columns, dialect))
        payload.update(hidden=sorted(shield.hidden), where=where, blocked=shield.blocked)
    return _digest(payload)


def covered_on_connection(db: Session, user_id: int, connection_id: int) -> bool:
    """Whether an active row or column rule on any of the connection's datasets covers the member (phase 07's
    raw-access guard, the same test SQL Lab uses)."""
    return any(covers(db, user_id, connection_id) for covers in jobs.SECURITY_POLICY_COVERS)


def fingerprint_for(db: Session, auth: Auth, source_type: str, source_id: int | None) -> str:
    """The security fingerprint of `auth`'s member for one source (brief contract 4).

    - `dataset`: the covering rules' effect (hidden columns, compiled row filter);
    - `connection` and `table` (raw SQL, verified answers on a connection): whether any rule covers the member on
      that connection, since raw reads bypass the rules and a covered member must not see them;
    - `python` (phase 11): the same for everyone who may run it.
    """
    if source_type == "dataset" and source_id is not None:
        dataset = db.get(Dataset, source_id)
        if dataset is None:
            return _digest({"source": f"dataset:{source_id}", "gone": True})
        return dataset_fingerprint(db, auth.user.id, dataset)
    if source_type in ("connection", "table") and source_id is not None:
        # Members who may bypass the rules read raw data like SQL Lab lets them; everyone else is "covered" or not.
        covered = not auth.can(BYPASS) and covered_on_connection(db, auth.user.id, source_id)
        return _digest({"source": f"connection:{source_id}", "covered": covered})
    return _digest({"source": source_type})


# --- Storing -----------------------------------------------------------------------------------------------------


def store(
    ctx: ToolContext,
    *,
    source_type: str,
    source_id: int | None,
    query_spec: dict[str, Any],
    columns: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    row_count: int,
    fingerprint: str,
) -> AiResult:
    """Keep a result for the chat (flushed, so its id and code are known; the runner commits). `rows` are dicts
    keyed by column name, as the chart renderer reads them; only the first 1,000 are kept."""
    through_mcp = ctx.caller.through == "mcp"
    row = AiResult(
        organization_id=ctx.organization_id,
        message_id=ctx.caller.message_id,
        user_id=ctx.user_id,
        connection_id=ctx.caller.connection_id,
        expires_at=clock.now() + CLIENT_RESULT_TTL if through_mcp else None,
        source_type=source_type,
        source_id=source_id,
        query_spec=query_spec,
        columns=columns,
        rows=rows[:MAX_BLOCK_ROWS],
        row_count=row_count,
        security_fingerprint=fingerprint,
    )
    ctx.db.add(row)
    ctx.db.flush()
    return row


def get_own(ctx: ToolContext, code: object) -> AiResult:
    """A result of this member's (render_chart, Python inputs); anyone else's is not found."""
    result_id = ctx.id_of("result", code)
    row = ctx.db.get(AiResult, result_id)
    if row is None or row.user_id != ctx.user_id:
        raise ToolError("not_found", f'No result has the code "{code}".')
    return row


# --- Running a dataset query --------------------------------------------------------------------------------------


@dataclass
class Ran:
    """One run of a dataset spec through phase 04's chart query path."""

    columns: list[str]
    rows: list[dict[str, Any]]
    truncated: bool
    cached: bool


def run_dataset_spec(db: Session, user_id: int, dataset: Dataset, spec: dict[str, Any]) -> Ran:
    """Run `{"chart_type", "config", "limit"}` on the dataset for `user_id`: the phase 04 query path, with that
    member's row and column rules applied by the security hook (phase 07). Raises ApiError as the path does."""
    key = spec.get("chart_type")
    chart_type = chart_types.get(str(key)) if key else None
    reply = chart_service.run(
        db,
        user_id,
        dataset,
        chart_type=chart_type,
        config=dict(spec.get("config") or {}),
        row_limit=int(spec.get("limit") or MAX_BLOCK_ROWS),
        history_source=HISTORY_SOURCE,
    )
    summary = reply["summary"]
    return Ran(list(reply["columns"]), list(reply["rows"]), bool(summary["truncated"]), bool(summary["cached"]))


# --- Another reader (4.12) ----------------------------------------------------------------------------------------


def can_see_source(db: Session, auth: Auth, source_type: str, source_id: int | None) -> bool:
    """Whether the reader may read the source at all: the read right and the role scopes (phase 07)."""
    if source_id is None:
        return False
    if source_type == "dataset":
        dataset = db.get(Dataset, source_id)
        return (
            dataset is not None
            and auth.can("datasets.read")
            and reach.reaches(db, auth, "dataset", dataset.id, dataset.created_by, "datasets.read")
        )
    if source_type in ("connection", "table"):
        connection = db.get(Connection, source_id)
        return (
            connection is not None
            and auth.can("databases.read")
            and reach.reaches(db, auth, "database", connection.id, connection.created_by, "databases.read")
        )
    return False


def _stored_view(row: AiResult) -> dict[str, Any]:
    return {"columns": row.columns, "rows": row.rows, "row_count": row.row_count}


def _reader_context(db: Session, auth: Auth) -> ToolContext:
    """A tool context for the reader, to run a verified answer under their rules."""
    from app.ai.tools import registry
    from app.ai.tools.runner import raw_sql_mode, write_policy

    spec = registry.get("query_dataset")
    if spec is None:  # the core tools always load; this keeps mypy and a broken build honest
        raise ToolError("tool_failed", "The query tool isn't available.", "error")
    caller = Caller(organization_id=auth.org_id, user_id=auth.user.id)
    return ToolContext(
        db=db,
        auth=auth,
        caller=caller,
        signer=signer_for(auth.org_id),
        spec=spec,
        raw_sql=raw_sql_mode(db, auth.org_id),
        write_policy=write_policy(db, auth.org_id),
    )


def reader_view(db: Session, auth: Auth, result_id: int) -> dict[str, Any] | None:
    """The result as `auth`'s member may see it (brief contract 4): `{"columns", "rows", "row_count"}`, or None
    when they can't see the source (no right, out of reach, a hidden column, raw SQL their rules forbid).

    The same fingerprint means the same rows, so the stored ones are returned; otherwise the stored spec runs
    again with the reader's rules. Raw SQL and Python results are never re-run for someone else.
    `db` must be scoped to the reader's workspace (`db.info["organization_id"]`).
    """
    row = db.get(AiResult, result_id)
    if row is None or not can_see_source(db, auth, row.source_type, row.source_id):
        return None
    if fingerprint_for(db, auth, row.source_type, row.source_id) == row.security_fingerprint:
        return _stored_view(row)
    spec = row.query_spec or {}
    try:
        if spec.get("kind") == "dataset" and row.source_type == "dataset" and row.source_id is not None:
            dataset = db.get(Dataset, row.source_id)
            if dataset is None:
                return None
            ran = run_dataset_spec(db, auth.user.id, dataset, spec)
            columns = [c for c in row.columns if c.get("name") in ran.columns] or [{"name": n} for n in ran.columns]
            return {"columns": columns, "rows": ran.rows[:MAX_BLOCK_ROWS], "row_count": len(ran.rows)}
        if spec.get("kind") == "verified_answer":
            from app.ai.verified import run_verified_answer  # agent C's module (brief contract 1)

            run = run_verified_answer(_reader_context(db, auth), int(spec["answer_id"]), int(spec.get("limit") or 100))
            _, dict_rows = normalize_rows(run.columns, run.rows)
            return {"columns": run.columns, "rows": dict_rows[:MAX_BLOCK_ROWS], "row_count": run.row_count}
    except (ApiError, ToolError):
        return None
    return None


def normalize_rows(columns: list[dict[str, Any]], rows: list[Any]) -> tuple[list[str], list[dict[str, Any]]]:
    """Column names, and rows as dicts keyed by them (a verified answer may return lists)."""
    names = [str(c.get("name")) for c in columns]
    out: list[dict[str, Any]] = []
    for item in rows:
        if isinstance(item, dict):
            out.append({n: item.get(n) for n in names})
        else:
            out.append(dict(zip(names, item, strict=False)))
    return names, out
