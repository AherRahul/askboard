"""The workflow run engine (plan 10 section 4.16). The Celery tasks in `app/worker.py`
(`dataviz.workflows.schedule_tick`, `dataviz.workflows.run` on the `workflows` queue, `dataviz.workflows.cleanup`)
call `schedule_tick`, `run_task` and `cleanup` below.

A run:

1. `start_run` numbers it ("Run #n"), records who it runs as (the starter; for a scheduled run the person who
   last published the workflow) and queues the task.
2. The task checks the feature switch, the overlap policy and the cancel flag, rebuilds the person's rights,
   validates the graph as that person and makes one step row per node in topological order.
3. Inputs and processing steps run first, one after another, into tables of the run's DuckDB database (a file
   in `runs/{organization_id}/{run_id}/`, so DuckDB spills to disk; the folder is removed when the run ends).
   Each failure is handled by the step's Error Handling (fail, skip, empty output), after the step's retries.
4. Outputs run last: those with Trigger "On success" when nothing failed, "On failure" when something did, and
   "Always" either way. An output that succeeded in an earlier try of the same run is not repeated.
5. The run's end updates the workflow (last run, failures in a row, auto-pause), saves incremental watermarks
   (only when the run succeeded and wasn't a dry run) and queues a retry when tries are left.

Cancel sets Redis `wf:run:{id}:cancel`; the run stops before its next step (and interrupts DuckDB). The whole
run stops at `timeout_seconds` ("Stopped after 60 minutes.").
"""

from __future__ import annotations

import contextlib
import html
import logging
import shutil
import threading
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.config import get_settings
from app.connections import files as connection_files
from app.core import clock
from app.core.envelope import ApiError
from app.core.mail import Mail, send_mail
from app.core.redis import get_redis
from app.db import new_session, platform_session
from app.governance import access
from app.models import Organization, User, Workflow, WorkflowNodeState, WorkflowRun, WorkflowRunStep
from app.plans import service as plan_service
from app.workflows import executors, rights, validation
from app.workflows.executors import Context, Outcome, StepFailed, StepSkipped
from app.workflows.graph import Graph

log = logging.getLogger(__name__)

FEATURE_PLACE = "workflows.workflows"
LOCKED_SKIP = "workspace_locked"  # the skip reason while the workspace is locked (phase 12)
RUNS_KEPT = 200
RUN_DAYS = 90
QUEUE_WAIT_SECONDS = 30
DUCKDB_MEMORY = "1GB"
ACTIVE = ("queued", "running", "cancelling")
DONE = ("succeeded", "failed", "cancelled", "skipped")

ALREADY_RUNNING = "This automation is already running. Wait for that run to finish or cancel it."
RUN_FINISHED = "This run has already finished."
NOT_VALID = "The automation isn't valid: {message}"
NO_LONGER_MEMBER = "The person this automation runs for can no longer use this workspace."
CANCELLED = "Cancelled"
EARLIER_FAILED = "Not run: an earlier step failed"
FAILED_SKIPPED = "Failed and skipped"
SUCCESS_ONLY = "Runs on success only"
FAILURE_ONLY = "Runs on failure only"
ALREADY_SENT = "Already sent in try {k}"
UNEXPECTED = "Something went wrong running this step."
AUTO_PAUSED = "Paused after {n} failed runs in a row."
FAILED_SUBJECT = 'Your automation "{name}" failed'
FAILED_TEXT = "Run #{number} of {name} failed, after its retries: {error}\n\nOpen the automation: {link}"
TRIGGER_LABELS = {"manual": "Manual", "schedule": "Schedule", "api": "API", "retry": "Retry", "ai": "AI"}


def stopped_after(seconds: int) -> str:
    if seconds % 60 == 0:
        minutes = seconds // 60
        return f"Stopped after {minutes} minute{'s' if minutes != 1 else ''}."
    return f"Stopped after {seconds} seconds."


def cancel_key(run_id: int) -> str:
    return f"wf:run:{run_id}:cancel"


def settings_of(workflow: Workflow) -> dict[str, Any]:
    from app.workflows.service import full_settings

    return full_settings(workflow)


def keep_edit_time(workflow: Workflow) -> None:
    """A run isn't an edit: keep `updated_at` ("Last modified") as it was. Naming the column in the UPDATE stops its
    `onupdate` from stamping the run's time."""
    flag_modified(workflow, "updated_at")


def _tell_owner(db: Session, workflow: Workflow, run: WorkflowRun) -> None:
    """Failure policy "notify the owner" (plan 3.23): one email once a run has failed for good (no retry left)."""
    owner = db.get(User, workflow.created_by) if workflow.created_by else None
    if owner is None or not owner.email:
        return
    organization = db.get(Organization, workflow.organization_id)
    link = f"{get_settings().workspace_url(organization.slug if organization else '')}/app/workflows/{workflow.id}"
    text = FAILED_TEXT.format(name=workflow.name, number=run.number, error=run.error or UNEXPECTED, link=link)
    send_mail(
        Mail(
            to=owner.email,
            subject=FAILED_SUBJECT.format(name=workflow.name),
            text=text,
            html=f'<pre style="font-family:Arial,Helvetica,sans-serif">{html.escape(text)}</pre>',
            meta={"kind": "workflow_failed", "workflow_id": str(workflow.id), "run_id": str(run.id)},
        )
    )


# --- Starting -----------------------------------------------------------------------------------------------------


def _next_number(db: Session, workflow_id: int) -> int:
    found = db.scalar(select(func.max(WorkflowRun.number)).where(WorkflowRun.workflow_id == workflow_id))
    return int(found or 0) + 1


def _lock(db: Session, workflow_id: int) -> Workflow | None:
    return db.scalar(
        select(Workflow).where(Workflow.id == workflow_id).with_for_update().execution_options(skip_org_scope=True)
    )


def _active(db: Session, workflow_id: int, exclude: int | None = None) -> WorkflowRun | None:
    query = select(WorkflowRun).where(
        WorkflowRun.workflow_id == workflow_id, WorkflowRun.status.in_(ACTIVE), WorkflowRun.is_dry_run.is_(False)
    )
    if exclude is not None:
        query = query.where(WorkflowRun.id != exclude)
    return db.scalar(query.execution_options(skip_org_scope=True).order_by(WorkflowRun.id).limit(1))


def _replace_waiting_retries(db: Session, workflow_id: int) -> None:
    """Someone runs the workflow while a retry waits for its turn: the new run replaces that retry (recorded as
    skipped, `replaced`), so a failed run doesn't block "Run now" for the retry interval."""
    now = clock.now()
    for waiting in db.scalars(
        select(WorkflowRun).where(WorkflowRun.workflow_id == workflow_id, WorkflowRun.status == "queued",
                                  WorkflowRun.trigger == "retry", WorkflowRun.started_at.is_(None))
        .execution_options(skip_org_scope=True)
    ):  # fmt: skip
        waiting.status, waiting.skip_reason, waiting.finished_at, waiting.duration_ms = "skipped", "replaced", now, 0
    db.flush()


def start_run(
    db: Session,
    workflow: Workflow,
    *,
    user_id: int | None,
    trigger: str,
    dry_run: bool = False,
    retry_of: WorkflowRun | None = None,
    countdown: float = 0,
    status: str = "queued",
    skip_reason: str | None = None,
) -> WorkflowRun:
    """Record a run and queue it. A manual real run while another runs and the policy is `skip` is refused with
    409 `workflow_running`; a scheduled one is recorded as skipped (the caller passes `status="skipped"`)."""
    locked = _lock(db, workflow.id) or workflow
    policy = settings_of(locked).get("overlap_policy", "skip")
    if not dry_run and status == "queued" and trigger not in ("retry", "schedule"):
        _replace_waiting_retries(db, locked.id)
    if not dry_run and status == "queued" and trigger != "retry" and policy == "skip" and _active(db, workflow.id):
        db.rollback()
        raise ApiError(409, "workflow_running", ALREADY_RUNNING)
    run_as = user_id
    if trigger in ("schedule", "retry"):
        run_as = retry_of.run_as_user_id if retry_of is not None else (locked.published_by or locked.created_by)
    run = WorkflowRun(
        organization_id=locked.organization_id,
        workflow_id=locked.id,
        number=_next_number(db, locked.id),
        version=locked.version,
        trigger=trigger,
        is_dry_run=dry_run,
        status=status,
        skip_reason=skip_reason,
        attempt=(retry_of.attempt + 1) if retry_of is not None else 1,
        retry_of_run_id=retry_of.id if retry_of is not None else None,
        run_as_user_id=run_as,
        started_by=None if trigger in ("schedule", "retry") else user_id,
    )
    if status == "skipped":
        run.finished_at = clock.now()
        run.duration_ms = 0
    db.add(run)
    db.commit()
    db.refresh(run)
    if status == "queued":
        dispatch(db, run, countdown)
    return run


def dispatch(db: Session, run: WorkflowRun, countdown: float = 0) -> None:
    payload = {"run_id": run.id}
    if get_settings().jobs_runner == "thread":
        timer = threading.Timer(max(0.0, countdown), run_task, args=(payload,))
        timer.daemon = True
        timer.name = f"workflow-run-{run.id}"
        timer.start()
        return
    from app.worker import celery_app

    result = celery_app.send_task("dataviz.workflows.run", args=[payload], queue="workflows",
                                  countdown=max(0, int(countdown)))  # fmt: skip
    run.celery_task_id = result.id
    db.commit()


def cancel(db: Session, run: WorkflowRun) -> WorkflowRun:
    if run.status in DONE:
        raise ApiError(409, "run_finished", RUN_FINISHED)
    if run.status == "queued":
        run.status = "cancelled"
        run.finished_at = clock.now()
        run.error = None
        db.commit()
        return run
    get_redis().set(cancel_key(run.id), "1", ex=24 * 3600)
    run.status = "cancelling"
    db.commit()
    return run


# --- The task ---------------------------------------------------------------------------------------------------


def run_task(payload: dict[str, Any]) -> None:
    """One run, dry run or retry of a workflow."""
    run_id = int(payload.get("run_id") or 0)
    with platform_session() as platform:
        found = platform.get(WorkflowRun, run_id)
        if found is None:
            return
        organization_id = found.organization_id
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        if plan_service.is_locked(db, organization_id):  # phase 12: a retry or queued run of a locked workspace
            run = db.get(WorkflowRun, run_id)
            if run is not None and run.status == "queued":
                run.status, run.skip_reason, run.finished_at = "skipped", LOCKED_SKIP, clock.now()
                db.commit()
            return
        Run(db, run_id).execute()
    except Exception:
        log.exception("workflow run %s failed unexpectedly", run_id)
        db.rollback()
        run = db.get(WorkflowRun, run_id)
        if run is not None and run.status in ("queued", "running", "cancelling"):
            run.status, run.error, run.finished_at = "failed", UNEXPECTED, clock.now()
            db.commit()
    finally:
        db.close()


class Stop(Exception):
    """Cancel or timeout: the run ends now."""

    def __init__(self, status: str, message: str | None) -> None:
        super().__init__(message or status)
        self.status = status
        self.message = message


class Run:
    def __init__(self, db: Session, run_id: int) -> None:
        self.db = db
        self.run_id = run_id
        self.steps: dict[str, WorkflowRunStep] = {}
        self.ctx: Context | None = None
        self.deadline = 0.0
        self.timeout_seconds = 3600
        self.stop_reason: Stop | None = None
        self._watch_stop = threading.Event()

    # --- Guards --------------------------------------------------------------------------------------------------

    def remaining(self) -> float:
        return self.deadline - time.monotonic()

    def cancelled(self) -> bool:
        """Whether someone cancelled the run (for steps that wait on something else, like a Python Lab job)."""
        return bool(get_redis().get(cancel_key(self.run_id)))

    def check(self) -> None:
        if self.stop_reason is not None:
            raise self.stop_reason
        if get_redis().get(cancel_key(self.run_id)):
            self.stop_reason = Stop("cancelled", None)
            raise self.stop_reason
        if self.remaining() <= 0:
            self.stop_reason = Stop("failed", stopped_after(self.timeout_seconds))
            raise self.stop_reason

    def _watch(self, con: duckdb.DuckDBPyConnection) -> None:
        """Interrupt DuckDB when the run is cancelled or out of time (checked every half second)."""
        redis = get_redis()
        while not self._watch_stop.wait(0.5):
            if self.remaining() <= 0 or redis.get(cancel_key(self.run_id)):
                with contextlib.suppress(Exception):  # the connection may already be closed
                    con.interrupt()

    # --- The run -------------------------------------------------------------------------------------------------

    def execute(self) -> None:
        db = self.db
        run = db.get(WorkflowRun, self.run_id)
        if run is None or run.status != "queued":
            return
        workflow = db.get(Workflow, run.workflow_id)
        if workflow is None:
            return
        if get_redis().get(cancel_key(run.id)):
            self._finish_without_steps(run, "cancelled", None)
            return
        if FEATURE_PLACE in access.switched_off(db, workflow.organization_id):
            self._finish_without_steps(run, "skipped", None, "feature_off")
            return
        if run.trigger == "schedule" and workflow.status != "ready":
            self._finish_without_steps(run, "skipped", None, "paused")
            return
        if not run.is_dry_run:
            other = _active(db, workflow.id, exclude=run.id)
            if other is not None and other.id < run.id:
                policy = settings_of(workflow).get("overlap_policy", "skip")
                if policy == "queue":
                    dispatch(db, run, QUEUE_WAIT_SECONDS)
                    return
                if policy == "skip" and run.trigger != "retry":
                    self._finish_without_steps(run, "skipped", None, "overlap")
                    return

        self.timeout_seconds = int(settings_of(workflow).get("timeout_seconds") or 3600)
        self.deadline = time.monotonic() + self.timeout_seconds
        run.status, run.started_at = "running", clock.now()
        db.commit()

        user = db.get(User, run.run_as_user_id) if run.run_as_user_id else None
        auth = None
        if user is not None:
            from app.ai.tools.base import Caller
            from app.ai.tools.runner import build_auth

            auth, _reason = build_auth(db, Caller(organization_id=workflow.organization_id, user_id=user.id))
        if auth is None:
            self._end(run, workflow, "failed", NO_LONGER_MEMBER)
            return
        who = rights.Who.for_run(auth, user)
        nodes, edges = list(workflow.nodes or []), list(workflow.edges or [])
        checked = validation.validate(db, nodes, edges, who=who, workflow=workflow)
        if not checked["valid"]:
            self._end(run, workflow, "failed", NOT_VALID.format(message=checked["issues"][0]["message"]))
            return
        graph = Graph(nodes, edges)
        order = graph.order() or [n["id"] for n in nodes]
        for node_id in order:
            node = graph.by_id[node_id]
            step = WorkflowRunStep(
                organization_id=workflow.organization_id, run_id=run.id, node_id=node_id,
                node_name=str(node["name"])[:120], node_type=node["type"], status="pending",
            )  # fmt: skip
            db.add(step)
            self.steps[node_id] = step
        db.commit()

        folder = connection_files.storage_root() / "runs" / str(workflow.organization_id) / str(run.id)
        folder.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(str(folder / "run.duckdb"),
                             config={"memory_limit": DUCKDB_MEMORY, "threads": 2,
                                     "temp_directory": str(folder / "spill")})  # fmt: skip
        watcher = threading.Thread(target=self._watch, args=(con,), daemon=True, name=f"workflow-watch-{run.id}")
        watcher.start()
        self.ctx = Context(db=db, run=run, workflow=workflow, graph=graph, con=con, folder=folder, who=who, user=user,
                           dry=run.is_dry_run, remaining=self.remaining, cancelled=self.cancelled)  # fmt: skip
        self.ctx.attempts_sent = self._sent_before(run)
        try:
            self._steps(order)
            status = "failed" if self.ctx.run_failed else "succeeded"
            self._end(run, workflow, status, self.ctx.first_error)
        except Stop as stop:
            self._stopped(stop)
            self._end(run, workflow, stop.status, stop.message)
        finally:
            self._watch_stop.set()
            with contextlib.suppress(Exception):
                con.close()
            shutil.rmtree(folder, ignore_errors=True)

    def _sent_before(self, run: WorkflowRun) -> dict[str, int]:
        """Outputs that succeeded in an earlier try of this run: node id -> that try's number."""
        found: dict[str, int] = {}
        current = run.retry_of_run_id
        seen = 0
        while current is not None and seen < 20:
            seen += 1
            earlier = self.db.get(WorkflowRun, current)
            if earlier is None:
                break
            for step in self.db.scalars(
                select(WorkflowRunStep).where(WorkflowRunStep.run_id == earlier.id,
                                              WorkflowRunStep.status == "succeeded")
            ):  # fmt: skip
                if step.node_type in ("email", "slack", "whatsapp", "store_database"):
                    found.setdefault(step.node_id, earlier.attempt)
            current = earlier.retry_of_run_id
        return found

    # --- Steps ---------------------------------------------------------------------------------------------------

    def _steps(self, order: list[str]) -> None:
        ctx = self.ctx
        assert ctx is not None
        outputs = [n for n in order if ctx.graph.by_id[n]["layer"] == "output"]
        for node_id in order:
            if node_id in outputs:
                continue
            self.check()
            if ctx.run_failed:
                self._skip(node_id, EARLIER_FAILED)
                continue
            self._one(node_id)
        deferred: list[str] = []
        for node_id in outputs:
            self.check()
            trigger = str(ctx.graph.by_id[node_id]["config"].get("trigger") or "success")
            if ctx.run_failed:
                if trigger == "success":
                    self._skip(node_id, SUCCESS_ONLY)
                else:
                    self._one(node_id)
            elif trigger == "failure":
                deferred.append(node_id)
            else:
                self._one(node_id)
        for node_id in deferred:
            self.check()
            if ctx.run_failed:
                self._one(node_id)
            else:
                self._skip(node_id, FAILURE_ONLY)

    def _skip(self, node_id: str, reason: str, error: str | None = None) -> None:
        step = self.steps[node_id]
        step.status, step.skip_reason, step.error = "skipped", reason[:80], error
        step.finished_at = clock.now()
        self.db.commit()

    def _upstream(self, node_id: str) -> tuple[list[str], bool]:
        """The upstream tables, and whether one is missing (skipped or failed upstream)."""
        ctx = self.ctx
        assert ctx is not None
        tables: list[str] = []
        missing = False
        for source in ctx.graph.upstream(node_id):
            table = ctx.tables.get(source)
            if table is None:
                missing = True
            else:
                tables.append(table)
        return tables, missing

    def _one(self, node_id: str) -> None:
        ctx = self.ctx
        assert ctx is not None
        node = ctx.graph.by_id[node_id]
        step = self.steps[node_id]
        layer = node["layer"]
        tables, missing = self._upstream(node_id)
        if layer == "output" and node_id in ctx.attempts_sent and not ctx.dry:
            self._skip(node_id, ALREADY_SENT.format(k=ctx.attempts_sent[node_id]))
            return
        if layer == "processing" and missing:
            self._skip(node_id, executors.UPSTREAM_SKIPPED)
            return
        if layer == "output" and missing and not ctx.run_failed:
            self._skip(node_id, executors.UPSTREAM_SKIPPED)
            return
        step.status, step.started_at = "running", clock.now()
        self.db.commit()
        started = time.monotonic()
        retries = node.get("retries")
        if retries is None:
            retries = settings_of(ctx.workflow).get("default_node_retries") or 0
        handling = node.get("error_handling") or "fail"
        attempt = 0
        while True:
            try:
                outcome = self._execute(node, tables)
                break
            except StepSkipped as skipped:
                step.duration_ms = int((time.monotonic() - started) * 1000)
                if ctx.dry and layer == "output" and tables:
                    # What this output would have sent, so a dry run can say how many rows reach the outputs.
                    step.rows_in = sum(executors.count_rows(ctx.con, t) for t in tables)
                self._skip(node_id, skipped.reason)
                return
            except StepFailed as failed:
                attempt += 1
                if attempt <= int(retries) and self.remaining() > 0 and self.stop_reason is None:
                    self.check()
                    executors.pause_briefly(attempt)
                    continue
                self._failed(node, step, failed.message, tables, handling, started)
                return
            except duckdb.InterruptException:
                self.check()
                self._failed(node, step, UNEXPECTED, tables, handling, started)
                return
            except Stop:
                raise
            except Exception:
                log.exception("workflow step %s of run %s failed unexpectedly", node_id, self.run_id)
                self.db.rollback()
                self.check()
                self._failed(node, step, UNEXPECTED, tables, handling, started)
                return
        if outcome.table is not None:
            ctx.tables[node_id] = outcome.table
            if ctx.dry:
                step.sample = executors.sample(ctx.con, outcome.table)
        step.status = "succeeded"
        step.rows_in = outcome.rows_in if outcome.rows_in is not None else (
            sum(executors.count_rows(ctx.con, t) for t in tables) if tables else None)  # fmt: skip
        step.rows_out = outcome.rows_out
        step.python_job_id = ctx.python_jobs.get(node_id)
        step.finished_at = clock.now()
        step.duration_ms = int((time.monotonic() - started) * 1000)
        if outcome.written:
            ctx.run.rows_written = (ctx.run.rows_written or 0) + outcome.written
        self.db.commit()

    def _execute(self, node: dict[str, Any], tables: list[str]) -> Outcome:
        ctx = self.ctx
        assert ctx is not None
        kind = node["type"]
        if kind == "api":
            return executors.run_api(ctx, node)
        if kind == "upload":
            return executors.run_upload(ctx, node)
        if kind == "database":
            return executors.run_database(ctx, node)
        if kind == "dataset":
            return executors.run_dataset(ctx, node)
        if node["layer"] == "processing":
            return executors.run_processing(ctx, node, tables)
        table = tables[0] if tables else None
        if kind == "store_database":
            return executors.run_store_database(ctx, node, table)
        return executors.run_message(ctx, node, table)

    def _failed(self, node: dict[str, Any], step: WorkflowRunStep, message: str, tables: list[str], handling: str,
                started: float) -> None:  # fmt: skip
        ctx = self.ctx
        assert ctx is not None
        self.db.rollback()
        step.error = message
        step.python_job_id = ctx.python_jobs.get(node["id"])
        step.finished_at = clock.now()
        step.duration_ms = int((time.monotonic() - started) * 1000)
        if tables:
            try:
                step.sample = executors.sample(ctx.con, tables[0])
            except duckdb.Error:
                step.sample = None
        if handling == "skip" and node["layer"] != "input":
            step.status, step.skip_reason = "skipped", FAILED_SKIPPED
        elif handling == "empty" and node["layer"] != "input":
            step.status, step.rows_out = "succeeded", 0
            ctx.tables[node["id"]] = executors.empty_like(ctx, node["id"], tables[0] if tables else None)
        else:
            step.status = "failed"
            ctx.run_failed = True
            if ctx.first_error is None:
                ctx.first_error = f"{node['name']}: {message}"
        self.db.commit()

    def _stopped(self, stop: Stop) -> None:
        for step in self.steps.values():
            if step.status in ("pending", "running"):
                step.status = "skipped" if step.status == "pending" else "failed"
                step.skip_reason = CANCELLED if stop.status == "cancelled" else None
                if step.status == "failed":
                    step.error = stop.message or CANCELLED
                step.finished_at = clock.now()
        self.db.commit()

    # --- The end -------------------------------------------------------------------------------------------------

    def _finish_without_steps(self, run: WorkflowRun, status: str, error: str | None,
                              skip_reason: str | None = None) -> None:  # fmt: skip
        run.status, run.error, run.skip_reason = status, error, skip_reason
        run.finished_at = clock.now()
        run.duration_ms = 0
        self.db.commit()
        get_redis().delete(cancel_key(run.id))

    def _end(self, run: WorkflowRun, workflow: Workflow, status: str, error: str | None) -> None:
        db = self.db
        db.rollback()
        run = db.get(WorkflowRun, run.id) or run
        now = clock.now()
        run.status = status
        run.error = error if status != "succeeded" else None
        run.finished_at = now
        run.duration_ms = int((now - (run.started_at or now)).total_seconds() * 1000)
        ctx = self.ctx
        if ctx is not None and status == "succeeded" and not run.is_dry_run:
            for node_id, (value, kind) in ctx.marks.items():
                state = db.get(WorkflowNodeState, (workflow.id, node_id))
                if state is None:
                    state = WorkflowNodeState(organization_id=workflow.organization_id, workflow_id=workflow.id,
                                              node_id=node_id)  # fmt: skip
                    db.add(state)
                state.watermark_value, state.watermark_type, state.updated_by_run_id = value, kind, run.id
        retry = False
        if not run.is_dry_run:
            workflow = db.get(Workflow, workflow.id) or workflow
            keep_edit_time(workflow)
            workflow.last_run_at = run.started_at or now
            workflow.last_run_status = status
            if status == "failed":
                workflow.consecutive_failures = (workflow.consecutive_failures or 0) + 1
                limit = int(settings_of(workflow).get("auto_disable_after_failures") or 0)
                if limit and workflow.consecutive_failures >= limit and workflow.status == "ready":
                    workflow.status = "paused"
                    workflow.paused_reason = AUTO_PAUSED.format(n=workflow.consecutive_failures)
                    workflow.next_run_at = None
                retry = run.attempt <= (workflow.max_retries or 0) and error != NO_LONGER_MEMBER
            elif status == "succeeded":
                workflow.consecutive_failures = 0
        db.commit()
        get_redis().delete(cancel_key(run.id))
        if retry:
            try:
                start_run(db, workflow, user_id=run.run_as_user_id, trigger="retry", retry_of=run,
                          countdown=workflow.retry_interval_seconds)  # fmt: skip
            except ApiError:
                log.info("retry of workflow run %s not queued", run.id)
        elif status == "failed" and not run.is_dry_run and settings_of(workflow).get("on_failure") == "notify_owner":
            _tell_owner(db, workflow, run)


# --- Beat: due workflows (4.5) -----------------------------------------------------------------------------------


def schedule_tick() -> int:
    """Every minute: queue the published, scheduled workflows that are due. Returns how many were queued."""
    from app.schedules import service as schedules

    queued = 0
    now = clock.now()
    with platform_session() as db:
        due = list(
            db.scalars(
                select(Workflow)
                .where(Workflow.status == "ready", Workflow.schedule_cron.is_not(None),
                       Workflow.next_run_at.is_not(None), Workflow.next_run_at <= now)
                .with_for_update(skip_locked=True)
                .execution_options(skip_org_scope=True)
            )
        )  # fmt: skip
        plans: list[tuple[int, int, str | None]] = []
        for workflow in due:
            keep_edit_time(workflow)
            try:
                workflow.next_run_at = schedules.next_run_at(str(workflow.schedule_cron), workflow.timezone, now)
            except schedules.ScheduleError:
                workflow.next_run_at = None
            skip: str | None = None
            if FEATURE_PLACE in access.switched_off(db, workflow.organization_id):
                skip = "feature_off"
            elif plan_service.is_locked(db, workflow.organization_id):  # phase 12: logged as skipped, nothing runs
                skip = LOCKED_SKIP
            elif settings_of(workflow).get("overlap_policy", "skip") == "skip" and _active(db, workflow.id):
                skip = "overlap"
            plans.append((workflow.organization_id, workflow.id, skip))
        db.commit()
    for organization_id, workflow_id, skip in plans:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            found = db.get(Workflow, workflow_id)
            if found is None:
                continue
            start_run(db, found, user_id=None, trigger="schedule",
                      status="skipped" if skip else "queued", skip_reason=skip)  # fmt: skip
            queued += 0 if skip else 1
        except Exception:
            log.exception("scheduled run of workflow %s not queued", workflow_id)
            db.rollback()
        finally:
            db.close()
    return queued


# --- Nightly clean-up --------------------------------------------------------------------------------------------


def cleanup() -> int:
    """Nightly: runs beyond 200 per workflow or older than 90 days, runs a dead worker left running, and left-over
    run folders. Returns how many runs were deleted."""
    removed = 0
    now = clock.now()
    with platform_session() as db:
        # Runs left running past their timeout (a worker that died) are failed.
        for run in db.scalars(
            select(WorkflowRun).where(WorkflowRun.status.in_(("running", "cancelling")))
            .execution_options(skip_org_scope=True)
        ):  # fmt: skip
            workflow = db.get(Workflow, run.workflow_id)
            limit = int(settings_of(workflow).get("timeout_seconds") or 3600) if workflow else 3600
            if run.started_at and run.started_at < now - timedelta(seconds=limit + 900):
                run.status, run.error, run.finished_at = "failed", stopped_after(limit), now
        db.commit()
        old = db.execute(
            delete(WorkflowRun)
            .where(WorkflowRun.queued_at < now - timedelta(days=RUN_DAYS), WorkflowRun.status.in_(DONE))
            .execution_options(skip_org_scope=True)
        )  # fmt: skip
        removed += int(getattr(old, "rowcount", 0) or 0)
        ranked = (
            select(WorkflowRun.id, func.row_number().over(partition_by=WorkflowRun.workflow_id,
                                                          order_by=WorkflowRun.id.desc()).label("rank"))
            .where(WorkflowRun.status.in_(DONE))
            .subquery()
        )  # fmt: skip
        beyond = list(db.scalars(select(ranked.c.id).where(ranked.c.rank > RUNS_KEPT)))
        if beyond:
            result = db.execute(
                delete(WorkflowRun).where(WorkflowRun.id.in_(beyond)).execution_options(skip_org_scope=True)
            )
            removed += int(getattr(result, "rowcount", 0) or 0)
        db.commit()
        still = select(WorkflowRun).where(WorkflowRun.status.in_(ACTIVE)).execution_options(skip_org_scope=True)
        active = {(r.organization_id, r.id) for r in db.scalars(still)}
    runs_root = connection_files.storage_root() / "runs"
    if runs_root.exists():
        for org_dir in runs_root.iterdir():
            for run_dir in org_dir.iterdir() if org_dir.is_dir() else []:
                try:
                    key = (int(org_dir.name), int(run_dir.name))
                except ValueError:
                    continue
                if key not in active and _older_than(run_dir, hours=1):
                    shutil.rmtree(run_dir, ignore_errors=True)
    return removed


def _older_than(path: Path, hours: int) -> bool:
    try:
        return time.time() - path.stat().st_mtime > hours * 3600
    except OSError:
        return False
