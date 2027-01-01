"""Run replies (plan 10 sections 3.20 and 6.3): the Run History list with its cursor, and one run with its steps."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.envelope import not_found
from app.models import User, Workflow, WorkflowRun, WorkflowRunStep
from app.workflows.service import iso

STATUS_WORDS = {"succeeded": "Succeeded", "failed": "Failed", "running": "Running", "queued": "Queued",
                "cancelled": "Cancelled", "cancelling": "Cancelling", "skipped": "Skipped"}  # fmt: skip
SKIP_WORDS = {"overlap": "the previous run was still running", "feature_off": "feature off",
              "paused": "the automation is paused", "replaced": "a newer run replaced it"}  # fmt: skip


def _names(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.scalars(select(User).where(User.id.in_(ids)))
    return {u.id: (f"{u.first_name or ''} {u.last_name or ''}".strip() or str(u.email)) for u in rows}


def trigger_label(run: WorkflowRun, names: dict[int, str], max_retries: int) -> str:
    """ "Manual by {user}", "Schedule", "Retry {k} of {max}", "API", "Dry run by {user}" (3.20)."""
    who = names.get(run.started_by or 0) or names.get(run.run_as_user_id or 0) or "someone"
    if run.is_dry_run:
        return f"Dry run by {who}"
    if run.trigger == "manual":
        return f"Manual by {who}"
    if run.trigger == "retry":
        return f"Retry {max(1, run.attempt - 1)} of {max(max_retries, run.attempt - 1)}"
    if run.trigger == "ai":
        return f"Ask AI for {who}"
    return {"schedule": "Schedule", "api": "API"}.get(run.trigger, run.trigger.title())


def run_out(
    run: WorkflowRun, names: dict[int, str], max_retries: int, failed_step: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "id": run.id,
        "workflow_id": run.workflow_id,
        "number": run.number,
        "version": run.version,
        "trigger": run.trigger,
        "trigger_label": trigger_label(run, names, max_retries),
        "is_dry_run": run.is_dry_run,
        "status": run.status,
        "skip_reason": run.skip_reason,
        "attempt": run.attempt,
        "retry_of_run_id": run.retry_of_run_id,
        "started_by": run.started_by,
        "started_by_name": names.get(run.started_by or 0),
        "run_as_user_id": run.run_as_user_id,
        "queued_at": iso(run.queued_at),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
        "duration_ms": run.duration_ms,
        "rows_written": run.rows_written,
        "error": run.error,
        "failed_step": failed_step,
    }


def step_out(step: WorkflowRunStep, with_sample: bool) -> dict[str, Any]:
    found = {
        "id": step.id,
        "node_id": step.node_id,
        "node_name": step.node_name,
        "node_type": step.node_type,
        "status": step.status,
        "skip_reason": step.skip_reason,
        "rows_in": step.rows_in,
        "rows_out": step.rows_out,
        "started_at": iso(step.started_at),
        "finished_at": iso(step.finished_at),
        "duration_ms": step.duration_ms,
        "error": step.error,
        "has_sample": step.sample is not None,
        "python_job_id": step.python_job_id,
    }
    if with_sample:
        found["sample"] = step.sample
    return found


def _failed_steps(db: Session, run_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not run_ids:
        return {}
    found: dict[int, dict[str, Any]] = {}
    for step in db.scalars(
        select(WorkflowRunStep).where(WorkflowRunStep.run_id.in_(run_ids), WorkflowRunStep.status == "failed")
        .order_by(WorkflowRunStep.id)
    ):  # fmt: skip
        found.setdefault(step.run_id, {"node_id": step.node_id, "name": step.node_name, "error": step.error})
    return found


def listing(
    db: Session, workflow: Workflow, *, limit: int, cursor: int | None, q: str | None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    query = select(WorkflowRun).where(WorkflowRun.workflow_id == workflow.id)
    text = (q or "").strip().lower()
    if text:
        words = {w: k for k, w in STATUS_WORDS.items()}
        status = next((k for w, k in words.items() if w.lower().startswith(text)), None)
        triggers = [t for t in ("manual", "schedule", "api", "retry", "ai") if t.startswith(text)]
        conditions = []
        if status:
            conditions.append(WorkflowRun.status == status)
        if triggers:
            conditions.append(WorkflowRun.trigger.in_(triggers))
        if "dry".startswith(text) or text.startswith("dry"):
            conditions.append(WorkflowRun.is_dry_run.is_(True))
        query = query.where(or_(*conditions)) if conditions else query.where(WorkflowRun.id < 0)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    if cursor:
        query = query.where(WorkflowRun.id < cursor)
    rows = list(db.scalars(query.order_by(WorkflowRun.id.desc()).limit(limit + 1)))
    more = len(rows) > limit
    rows = rows[:limit]
    names = _names(
        db, {r.started_by for r in rows if r.started_by} | {r.run_as_user_id for r in rows if r.run_as_user_id}
    )
    failed = _failed_steps(db, [r.id for r in rows if r.status == "failed"])
    items = [run_out(r, names, workflow.max_retries, failed.get(r.id)) for r in rows]
    meta = {"next_cursor": rows[-1].id if more and rows else None, "total": total, "count": len(items)}
    return items, meta


def get_run(db: Session, workflow: Workflow, run_id: int) -> WorkflowRun:
    run = db.get(WorkflowRun, run_id) if run_id > 0 else None
    if run is None or run.workflow_id != workflow.id or run.organization_id != workflow.organization_id:
        raise not_found()
    return run


def detail(db: Session, workflow: Workflow, run: WorkflowRun, *, with_sample: bool) -> dict[str, Any]:
    steps = list(
        db.scalars(select(WorkflowRunStep).where(WorkflowRunStep.run_id == run.id).order_by(WorkflowRunStep.id))
    )
    names = _names(db, {i for i in (run.started_by, run.run_as_user_id) if i})
    first = next((s for s in steps if s.status == "failed"), None)
    failed = {"node_id": first.node_id, "name": first.node_name, "error": first.error} if first else None
    found = run_out(run, names, workflow.max_retries, failed)
    found["steps"] = [step_out(s, with_sample) for s in steps]
    return found
