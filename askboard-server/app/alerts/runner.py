"""The scheduled side of alerts and reports (plan 10 sections 4.5, 4.8 and 5.2). The Celery tasks in `app/worker.py`
(`dataviz.alerts.schedule_tick`, `dataviz.alerts.run` on the `alerts` queue, `dataviz.alerts.cleanup`) call the
three functions at the bottom.

- **Tick** (every minute): active, runnable rows with `next_run_at <= now` are picked `FOR UPDATE SKIP LOCKED`,
  their `next_run_at` moves to the next time after now in the same transaction (a missed time runs once), and a
  run is queued for each.
- **Run**: skipped with a logged reason when the feature is off, the row is paused or broken (scheduled runs), the
  owner left (the row is paused "Paused: the owner left the workspace") or the same alert is already running.
  Otherwise it reads, checks and sends as the owner (`app.alerts.delivery`). One delivery row per run; a failed
  scheduled send is tried again 1 and 5 minutes later on the same row. A column the source no longer has marks
  the alert broken and tells the owner by email.
- **Clean-up** (nightly): delivery rows older than 90 days.

Send-now promises its delivery id before the run: the id is taken from the table's sequence and the row is
written with it when the run ends (`GET /alerts/{id}/deliveries` shows it then).
"""

from __future__ import annotations

import html
import logging
import threading
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.ai.tools.base import Caller
from app.ai.tools.runner import build_auth
from app.alerts import checks, delivery, messages, sources
from app.alerts import service as alerts
from app.config import get_settings
from app.core import clock
from app.core.mail import Mail, get_mailer
from app.core.redis import get_redis
from app.db import new_session, platform_session
from app.models import Alert, AlertDelivery, User
from app.plans import service as plans
from app.schedules import service as schedules

log = logging.getLogger("dataviz.alerts")

TICK_BATCH = 500
RETRY_DELAYS_S = (60, 300)  # a failed scheduled send is tried again 1 and 5 minutes later (plan 4.8)
LOCK_SECONDS = 15 * 60
KEEP_DAYS = 90
OWNER_CANT_READ = "The owner can no longer read {source}."
SCHEDULE_BROKEN = "The schedule can't be used any more: {reason}"
BROKEN_SUBJECT = "Your alert {name} stopped"
BROKEN_TEXT = "{name} stopped because {reason}\n\nFix the condition and save to turn it back on:\n{link}\n\nAskboard"


# --- Queueing -------------------------------------------------------------------------------------------------------


def dispatch(payload: dict[str, Any], countdown: int = 0) -> None:
    """Hand one run to the worker (a thread in tests, which also skip the retry delays)."""
    if get_settings().jobs_runner == "thread":
        if countdown:
            return
        threading.Thread(target=run_task, args=(payload,), daemon=True, name=f"alert-{payload['alert_id']}").start()
        return
    from app.worker import celery_app

    celery_app.send_task("dataviz.alerts.run", args=[payload], queue="alerts", countdown=countdown or None)


def allocate_delivery_id(db: Session) -> int:
    """The id the run's delivery row will have (the identity column takes explicit values)."""
    return int(db.scalar(text("SELECT nextval(pg_get_serial_sequence('alert_deliveries', 'id'))")) or 0)


def _lock(alert_id: int) -> bool:
    return bool(get_redis().set(f"alerts:running:{alert_id}", "1", nx=True, ex=LOCK_SECONDS))


def _unlock(alert_id: int) -> None:
    get_redis().delete(f"alerts:running:{alert_id}")


# --- One run --------------------------------------------------------------------------------------------------------


def _skip(db: Session, row: Alert, payload: dict[str, Any], reason: str, started_at: datetime | None = None) -> None:
    alerts.log_delivery(
        db,
        organization_id=row.organization_id,
        alert_id=row.id,
        trigger=str(payload.get("trigger") or "schedule"),
        channel=row.channel,
        status="skipped",
        skip_reason=reason,
        recipients=list(row.recipients or []),
        created_by=payload.get("requested_by"),
        delivery_id=payload.get("delivery_id"),
        started_at=started_at,
    )
    db.commit()


def _tell_owner(db: Session, row: Alert, reason: str) -> None:
    """The owner hears that their alert stopped (plan 4.3 rule 6), from the platform mail."""
    owner = db.get(User, row.created_by)
    if owner is None or not owner.email:
        return
    link = messages.link_for(db, row.organization_id, alerts_page())
    body = BROKEN_TEXT.format(name=row.name, reason=reason, link=link)
    try:
        get_mailer().send(
            Mail(
                to=owner.email,
                subject=BROKEN_SUBJECT.format(name=row.name),
                text=body,
                html=f'<pre style="font-family:Arial,Helvetica,sans-serif">{html.escape(body)}</pre>',
                meta={"kind": "alert_broken", "alert_id": str(row.id)},
            )
        )
    except Exception:  # the alert is marked broken either way
        log.warning("alerts.owner_mail_failed", extra={"alert_id": row.id})


def alerts_page() -> str:
    return delivery.ALERTS_PAGE


def _keep_edit_time(row: Alert) -> None:
    """A run isn't an edit: keep `updated_at` ("Last modified", an approval's "the target changed") as it was.
    Naming the column in the UPDATE stops its `onupdate` from stamping the run's time."""
    flag_modified(row, "updated_at")


def _finish(
    db: Session, row: Alert, payload: dict[str, Any], outcome: delivery.Outcome, started_at: datetime | None = None
) -> AlertDelivery:
    trigger = str(payload.get("trigger") or "schedule")
    entry = alerts.log_delivery(
        db,
        organization_id=row.organization_id,
        alert_id=row.id,
        trigger=trigger,
        channel=row.channel,
        outcome=outcome,
        created_by=payload.get("requested_by"),
        delivery_id=payload.get("delivery_id"),
        started_at=started_at,
    )
    now = clock.now()
    _keep_edit_time(row)
    row.last_run_at = now
    row.last_status = outcome.status
    row.last_error = outcome.error if outcome.status == "failed" else None
    if outcome.status == "sent":
        row.last_triggered_at = now
    if outcome.broken_reason and row.status == "active":
        row.status = "broken"
        row.broken_reason = outcome.broken_reason
        row.next_run_at = None
        _tell_owner(db, row, outcome.broken_reason)
    db.commit()
    return entry


def run_task(payload: dict[str, Any]) -> None:
    """One run, send-now or retry of an alert or report."""
    alert_id = int(payload["alert_id"])
    organization_id = int(payload["organization_id"])
    trigger = str(payload.get("trigger") or "schedule")
    attempt = int(payload.get("attempt") or 1)
    started = clock.now()  # the delivery row's start: it is written when the run ends
    db = new_session()
    db.info["organization_id"] = organization_id
    locked = False
    try:
        row = db.get(Alert, alert_id)
        if row is None:
            return
        locked = _lock(alert_id)
        if not locked:
            _skip(db, row, payload, "already_running", started)
            return
        if checks.feature_off(db, organization_id):
            _skip(db, row, payload, "feature_off", started)
            return
        # Phase 12: a locked workspace runs nothing; a channel, PDF or reports the plan leaves out skip the run.
        if plans.is_locked(db, organization_id):
            _skip(db, row, payload, "paused", started)
            return
        if checks.plan_blocks(db, organization_id, checks.draft_of(row)):
            _skip(db, row, payload, "feature_off", started)
            return
        if trigger == "schedule" and (not row.active or row.status != "active"):
            _skip(db, row, payload, "paused", started)
            return
        owner, _ = build_auth(db, Caller(organization_id=organization_id, user_id=row.created_by))
        if owner is None:
            row.active, row.status, row.paused_reason, row.next_run_at = False, "paused", alerts.OWNER_LEFT, None
            _skip(db, row, payload, "owner_inactive", started)
            return
        draft = checks.draft_of(row)
        outcome = _owner_cannot_read(db, owner, draft)
        if outcome is None:
            outcome = delivery.perform(
                db, organization_id=organization_id, reader_id=row.created_by, draft=draft, test=False,
                alert_id=row.id,
            )  # fmt: skip
        entry = _finish(db, row, payload, outcome, started)
        retry = outcome.status == "failed" and trigger == "schedule" and not outcome.broken_reason
        if retry and attempt <= len(RETRY_DELAYS_S):
            dispatch({**payload, "delivery_id": entry.id, "attempt": attempt + 1}, RETRY_DELAYS_S[attempt - 1])
    except Exception:
        log.exception("alerts.run_failed", extra={"alert_id": alert_id})
        db.rollback()
        _log_crash(db, payload, started)
    finally:
        if locked:
            _unlock(alert_id)
        db.close()


def _owner_cannot_read(db: Session, owner: Any, draft: checks.Draft) -> delivery.Outcome | None:
    """A failed outcome when the owner lost access to the source or dashboard (the alert itself is unchanged)."""
    refs = []
    source = sources.data_source(db, draft.chart_id, draft.dataset_id)
    if source is not None:
        refs.append(source)
    if draft.format == "pdf" and draft.dashboard_id and draft.channel == "email":
        refs.append(sources.dashboard_ref(db, draft.dashboard_id))
    for ref in refs:
        if not ref.exists:
            reason = f"{sources.KIND_LABEL[ref.kind]} was deleted".capitalize() + "."
            return delivery.Outcome(status="failed", recipients=checks.recipients_for_delivery(draft), error=reason)
        if not checks.can_read(db, owner, ref):
            return delivery.Outcome(
                status="failed",
                recipients=checks.recipients_for_delivery(draft),
                error=OWNER_CANT_READ.format(source=ref.label),
            )
    return None


def _log_crash(db: Session, payload: dict[str, Any], started_at: datetime | None = None) -> None:
    """A run that crashed still leaves a failed row (send-now promised one)."""
    try:
        row = db.get(Alert, int(payload["alert_id"]))
        if row is None:
            return
        failed = delivery.Outcome(
            status="failed", recipients=list(row.recipients or []), error="The run stopped unexpectedly."
        )
        _finish(db, row, payload, failed, started_at)
    except Exception:
        db.rollback()
        log.exception("alerts.crash_log_failed")


# --- The Celery tasks -----------------------------------------------------------------------------------------------


def schedule_tick() -> int:
    """Every minute: queue the alerts and reports that are due. Returns how many were queued."""
    now = clock.now()
    queued: list[dict[str, Any]] = []
    with platform_session() as db:
        rows = list(
            db.scalars(
                select(Alert)
                .where(
                    Alert.active.is_(True),
                    Alert.status == "active",
                    Alert.approval_status.in_(alerts.RUNNABLE_APPROVALS),
                    Alert.next_run_at.is_not(None),
                    Alert.next_run_at <= now,
                )
                .order_by(Alert.next_run_at)
                .limit(TICK_BATCH)
                .with_for_update(skip_locked=True)
                .execution_options(skip_org_scope=True)
            )
        )
        for row in rows:
            _keep_edit_time(row)
            try:
                row.next_run_at = schedules.next_run_at(row.schedule_cron, row.timezone, after=now)
            except schedules.ScheduleError as error:
                row.status = "broken"
                row.broken_reason = SCHEDULE_BROKEN.format(reason=error.message)
                row.next_run_at = None
                continue
            # Phase 12: a locked workspace's schedules keep their next time but queue nothing.
            if plans.is_locked(db, row.organization_id):
                continue
            queued.append(
                {
                    "alert_id": row.id,
                    "organization_id": row.organization_id,
                    "trigger": "schedule",
                    "delivery_id": None,
                    "attempt": 1,
                }
            )
        db.commit()
    for payload in queued:
        dispatch(payload)
    return len(queued)


def cleanup() -> int:
    """Nightly: delivery log rows older than 90 days. Returns how many were deleted."""
    cutoff = clock.now() - timedelta(days=KEEP_DAYS)
    with platform_session() as db:
        result = db.execute(
            delete(AlertDelivery)
            .where(AlertDelivery.started_at < cutoff)
            .execution_options(skip_org_scope=True, synchronize_session=False)
        )
        db.commit()
        return int(getattr(result, "rowcount", 0) or 0)
