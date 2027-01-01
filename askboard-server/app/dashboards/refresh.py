"""Refreshing a dashboard, now or on a schedule (plan 05 sections 3.19, 4.8, 6.10 and 6.11).

"Refresh data" starts an import for every imported dataset the dashboard reads (live datasets have nothing
to import) and the page then re-runs its tiles with `force_refresh`. A refresh schedule is a 5-field cron
(minute, hour, day of month, month, day of week) in a time zone, at most every 15 minutes; the worker's
beat runs due dashboards every minute and warms their tiles' cache with the default filters.
"""

from __future__ import annotations

import logging
import zoneinfo
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.envelope import ApiError, validation_error
from app.dashboards.service import document_of, tile_specs
from app.datasets import imports
from app.db import new_session, platform_session
from app.models import Dashboard, DashboardRefreshRun, Dataset, DatasetImport
from app.plans import service as plans

log = logging.getLogger(__name__)

MIN_MINUTES = 15
RUNNING_GRACE = timedelta(seconds=30)
RUN_EXPIRES = timedelta(hours=2)
CRON_INVALID = "Write the schedule as five fields: minute, hour, day of month, month, day of week."
TOO_OFTEN = f"Refresh at most every {MIN_MINUTES} minutes."
ALREADY_RUNNING = "A refresh started a moment ago. Wait for it to finish."

FIELDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


# --- Cron -----------------------------------------------------------------------------------------------------------


class CronError(ValueError):
    pass


def _field(text: str, low: int, high: int) -> set[int]:
    values: set[int] = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, raw_step = part.split("/", 1)
            if not raw_step.isdigit() or int(raw_step) < 1:
                raise CronError(CRON_INVALID)
            step = int(raw_step)
        if part == "*":
            start, end = low, high
        elif "-" in part:
            a, b = part.split("-", 1)
            if not (a.isdigit() and b.isdigit()):
                raise CronError(CRON_INVALID)
            start, end = int(a), int(b)
        elif part.isdigit():
            start = int(part)
            end = high if step > 1 else start
        else:
            raise CronError(CRON_INVALID)
        if start < low or end > high or start > end:
            raise CronError(CRON_INVALID)
        values.update(range(start, end + 1, step))
    return values


class Cron:
    def __init__(self, text: str) -> None:
        parts = text.split()
        if len(parts) != 5:
            raise CronError(CRON_INVALID)
        sets = [_field(p, lo, hi) for p, (lo, hi) in zip(parts, FIELDS, strict=True)]
        self.minutes = sorted(sets[0])
        self.hours = sorted(sets[1])
        self.days = sets[2]
        self.months = sets[3]
        self.weekdays = {d % 7 for d in sets[4]}  # 0 and 7 are Sunday
        self.any_day = parts[2] == "*"
        self.any_weekday = parts[4] == "*"

    def day_matches(self, day: date) -> bool:
        if day.month not in self.months:
            return False
        weekday = (day.weekday() + 1) % 7  # cron: 0 = Sunday
        in_month = day.day in self.days
        in_week = weekday in self.weekdays
        if self.any_day and self.any_weekday:
            return True
        if self.any_day:
            return in_week
        if self.any_weekday:
            return in_month
        return in_month or in_week  # cron's rule when both are restricted

    def next_after(self, after: datetime, zone: zoneinfo.ZoneInfo) -> datetime | None:
        """The first run strictly after `after`, in UTC (None if none within two years)."""
        local = after.astimezone(zone).replace(second=0, microsecond=0)
        day = local.date()
        for _ in range(366 * 2):
            if self.day_matches(day):
                for hour in self.hours:
                    for minute in self.minutes:
                        candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
                        if candidate > after:
                            return candidate.astimezone(UTC)
            day += timedelta(days=1)
        return None


def _zone(name: str | None) -> zoneinfo.ZoneInfo:
    try:
        return zoneinfo.ZoneInfo(str(name or "UTC"))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        raise validation_error({"timezone": "Pick a time zone from the list."}) from None


def check_schedule(cron_text: str, zone: zoneinfo.ZoneInfo, now: datetime) -> datetime:
    """The next run, after checking the cron reads and never runs closer than 15 minutes apart."""
    try:
        cron = Cron(cron_text)
    except CronError as err:
        raise ApiError(422, "cron_invalid", str(err)) from err
    first = cron.next_after(now, zone)
    if first is None:
        raise ApiError(422, "cron_invalid", "This schedule never runs.")
    previous = first
    for _ in range(60):
        following = cron.next_after(previous, zone)
        if following is None:
            break
        if following - previous < timedelta(minutes=MIN_MINUTES):
            raise ApiError(422, "interval_too_short", TOO_OFTEN, {"min_minutes": MIN_MINUTES})
        previous = following
    return first


def set_schedule(db: Session, row: Dashboard, user_id: int, body: dict[str, Any]) -> Dashboard:
    zone = _zone(body.get("timezone"))
    cron_text = " ".join(str(body.get("cron") or "").split())
    enabled = bool(body.get("enabled"))
    if enabled:
        row.next_refresh_at = check_schedule(cron_text, zone, clock.now())
    else:
        if cron_text:
            check_schedule(cron_text, zone, clock.now())
        row.next_refresh_at = None
    row.refresh_schedule = {"enabled": enabled, "cron": cron_text or None, "timezone": zone.key}
    row.updated_by = user_id
    db.commit()
    return row


# --- Refreshing -----------------------------------------------------------------------------------------------------


def _imported_datasets(db: Session, row: Dashboard) -> list[Dataset]:
    specs = tile_specs(db, document_of(db, row))
    ids = {int(s["dataset_id"]) for s in specs if s["dataset_id"] is not None}
    if not ids:
        return []
    return list(db.scalars(select(Dataset).where(Dataset.id.in_(ids), Dataset.query_mode == "import")))


def start_refresh(db: Session, row: Dashboard, user_id: int | None, trigger: str = "manual") -> DashboardRefreshRun:
    now = clock.now()
    recent = db.scalar(
        select(DashboardRefreshRun).where(
            DashboardRefreshRun.dashboard_id == row.id,
            DashboardRefreshRun.status == "running",
            DashboardRefreshRun.started_at > now - RUNNING_GRACE,
        )
    )
    if recent is not None and trigger == "manual":
        raise ApiError(409, "refresh_running", ALREADY_RUNNING)
    job_ids: list[int] = []
    for dataset in _imported_datasets(db, row):
        try:
            job_ids.append(imports.start(db, dataset, trigger=trigger, user_id=user_id).id)
        except ApiError:
            continue  # already importing: that import brings the new rows anyway
    run = DashboardRefreshRun(
        organization_id=row.organization_id,
        dashboard_id=row.id,
        trigger=trigger,
        status="running" if job_ids else "success",
        job_ids=job_ids,
        started_at=now,
        finished_at=None if job_ids else now,
        created_by=user_id,
    )
    db.add(run)
    if not job_ids:
        row.last_refreshed_at = now
        row.last_refresh_status = "success"
    else:
        row.last_refresh_status = "running"
    db.commit()
    return run


def finish_runs(db: Session) -> int:
    """Close running refreshes whose imports ended (platform session). Returns runs closed."""
    closed = 0
    now = clock.now()
    running = list(
        db.scalars(
            select(DashboardRefreshRun)
            .where(DashboardRefreshRun.status == "running")
            .execution_options(skip_org_scope=True)
        )
    )
    for run in running:
        statuses = list(
            db.scalars(
                select(DatasetImport.status)
                .where(DatasetImport.id.in_(run.job_ids or [-1]))
                .execution_options(skip_org_scope=True)
            )
        )
        expired = run.started_at < now - RUN_EXPIRES
        if not expired and any(s in imports.ACTIVE for s in statuses):
            continue
        failed = expired or any(s == "failed" for s in statuses)
        run.status = "failed" if failed else "success"
        run.finished_at = now
        run.error = "An import didn't finish." if failed else None
        dashboard = db.get(Dashboard, run.dashboard_id, execution_options={"skip_org_scope": True})
        if dashboard is not None:
            dashboard.last_refreshed_at = now
            dashboard.last_refresh_status = run.status
        closed += 1
    db.commit()
    return closed


def _warm(organization_id: int, dashboard_id: int) -> None:
    """Run every tile with the default filters, so the first viewer after a scheduled refresh waits less."""
    from app.dashboards.data import run_tiles

    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        row = db.get(Dashboard, dashboard_id)
        if row is None or row.deleted_at is not None:
            return
        user_id = row.created_by or row.updated_by
        if user_id is None:
            return
        run_tiles(db, user_id, document_of(db, row), values={}, cross_filters=[], tile_keys=None,
                  force_refresh=True, tz=None, detail=False)  # fmt: skip
    finally:
        db.close()


def schedule_tick() -> int:
    """Beat, every minute: refresh every dashboard whose schedule is due, then close finished runs."""
    started = 0
    now = clock.now()
    with platform_session() as db:
        due = [
            (dashboard_id, organization_id)
            for dashboard_id, organization_id in db.execute(
                select(Dashboard.id, Dashboard.organization_id)
                .where(Dashboard.deleted_at.is_(None), Dashboard.next_refresh_at.is_not(None),
                       Dashboard.next_refresh_at <= now)
                .execution_options(skip_org_scope=True)
            )
        ]  # fmt: skip
        finish_runs(db)
    for dashboard_id, organization_id in due:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            row = db.get(Dashboard, dashboard_id)
            if row is None:
                continue
            schedule = row.refresh_schedule or {}
            try:
                cron = Cron(str(schedule.get("cron") or ""))
                row.next_refresh_at = cron.next_after(now, _zone(schedule.get("timezone")))
            except (CronError, ApiError):
                row.next_refresh_at = None  # a broken schedule stops instead of failing every minute
            db.commit()
            if not schedule.get("enabled"):
                continue
            if plans.is_locked(db, organization_id):  # phase 12: the schedule keeps its next time, nothing runs
                continue
            start_refresh(db, row, None, trigger="schedule")
            started += 1
        except Exception:
            log.exception("scheduled refresh of dashboard %s failed", dashboard_id)
            db.rollback()
            continue
        finally:
            db.close()
        try:
            _warm(organization_id, dashboard_id)
        except Exception:
            log.exception("warming dashboard %s failed", dashboard_id)
    return started
