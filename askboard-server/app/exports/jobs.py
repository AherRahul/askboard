"""Export jobs (plan 06 sections 4.7, 4.8, 5.3 and 6.5): PDFs, and "Dataset rows" files too big to send straight
back, made in the background on the `exports` queue (compose's worker-export, the one image with Chromium).

- A job remembers who asked (a person, or the public link a visitor used), the dashboard or chart, and the state
  they saw (app.exports.state). The file shows exactly that.
- Someone can have 3 jobs being made at once (a public link: 3 for all its visitors); a fourth is 429
  `too_many_exports`. Jobs stuck for 15 minutes (a worker that died) stop counting and are marked failed.
- Finished files are kept 24 hours under {storage_root}/org_{id}/dashboard-exports/, then the hourly clean-up
  deletes them with their job. Download links are signed and bound to who asked: the person's own session, or
  the link the job came from.
- A PDF render gets a one-time render token for the print page: 32 random bytes, stored hashed on the job, good
  for 5 minutes and only while that job runs (app.exports.printing checks it).
- In tests jobs run in a thread (setting `jobs_runner`), as SQL Lab's do.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import files
from app.core import audit, clock
from app.core.envelope import ApiError
from app.core.security import random_token, sha256
from app.db import new_session, platform_session
from app.models import ExportJob

log = logging.getLogger(__name__)

KEEP = timedelta(hours=24)
RENDER_TOKEN_TTL = timedelta(minutes=5)
RUNNING_LIMIT = 3
STUCK_AFTER = timedelta(minutes=15)
FOLDER = "dashboard-exports"  # SQL Lab's "Download all" files live in exports/ and last an hour

PDF_FAILED = "The PDF couldn't be made. Try again."
FILE_FAILED = "The file couldn't be made. Try again."
TOO_MANY = "You already have 3 downloads being made. Wait for one to finish, then try again."
NOT_FOUND = "That download doesn't exist, or it has expired."
EXPIRED = "This download has expired. Make it again."
LINK_INVALID = "This download link isn't valid."

TASKS = {"pdf": "dataviz.exports.render_pdf", "csv_rows": "dataviz.exports.write_csv"}
EXTENSIONS = {"pdf": "pdf", "csv_data": "csv", "csv_rows": "csv"}
MEDIA_TYPES = {"pdf": "application/pdf", "csv_data": "text/csv; charset=utf-8", "csv_rows": "text/csv; charset=utf-8"}
UNSAFE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


# --- Who asked ------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Requester:
    """A signed-in person, or a public link (its visitors have no identity of their own)."""

    user_id: int | None = None
    link_id: int | None = None

    @property
    def key(self) -> str:
        return f"user:{self.user_id}" if self.user_id is not None else f"link:{self.link_id}"


def requester_of(job: ExportJob) -> Requester:
    if job.requested_by is not None:
        return Requester(user_id=job.requested_by)
    return Requester(link_id=job.share_link_id)


def get_for(db: Session, job_id: int, requester: Requester) -> ExportJob:
    """The job, only for whoever asked for it (anyone else gets the same 404 as an unknown id)."""
    job = db.get(ExportJob, job_id)
    if job is None or requester_of(job) != requester:
        raise ApiError(404, "not_found", NOT_FOUND)
    return job


# --- Starting -------------------------------------------------------------------------------------------------------


def _check_running(db: Session, requester: Requester) -> None:
    who = (
        ExportJob.requested_by == requester.user_id
        if requester.user_id is not None
        else ExportJob.share_link_id == requester.link_id
    )
    busy = db.scalar(
        select(func.count(ExportJob.id)).where(
            who, ExportJob.status.in_(("queued", "running")), ExportJob.created_at >= clock.now() - STUCK_AFTER
        )
    )
    if int(busy or 0) >= RUNNING_LIMIT:
        raise ApiError(429, "too_many_exports", TOO_MANY)


def start(
    db: Session,
    *,
    organization_id: int,
    kind: str,
    requester: Requester,
    options: dict[str, Any],
    file_name: str,
    dashboard_id: int | None = None,
    chart_id: int | None = None,
) -> ExportJob:
    """Queue a job (`pdf` or `csv_rows`) and hand it to the worker."""
    _check_running(db, requester)
    job = ExportJob(
        organization_id=organization_id,
        kind=kind,
        dashboard_id=dashboard_id,
        chart_id=chart_id,
        requested_by=requester.user_id,
        share_link_id=requester.link_id,
        options=options,
        status="queued",
        file_name=file_name,
    )
    db.add(job)
    db.commit()
    dispatch(job)
    return job


def dispatch(job: ExportJob) -> None:
    runner: Callable[[int], None] = run_pdf if job.kind == "pdf" else run_csv
    if get_settings().jobs_runner == "thread":
        threading.Thread(target=runner, args=(job.id,), daemon=True, name=f"export-{job.id}").start()
        return
    from app.worker import celery_app

    celery_app.send_task(TASKS[job.kind], args=[job.id], queue="exports")


# --- Files and names ------------------------------------------------------------------------------------------------


def safe_name(text: str, fallback: str) -> str:
    """A file name people can save on any system: no path or reserved characters, at most 120 characters."""
    cleaned = " ".join(UNSAFE_NAME.sub(" ", text or "").split())[:120].strip(" .")
    return cleaned or fallback


def pdf_name(dashboard_name: str, moment: datetime, zone: str) -> str:
    """ "Sales 2026 - 2026-12-21.pdf": the dashboard's name and the requester's date (3.12)."""
    day = moment.astimezone(ZoneInfo(zone)).date().isoformat()
    return f"{safe_name(dashboard_name, 'Board')} - {day}.pdf"


def file_key(job: ExportJob) -> str:
    return f"org_{job.organization_id}/{FOLDER}/{job.id}.{EXTENSIONS[job.kind]}"


def write_file(job: ExportJob, writer: Callable[[Path], object]) -> str:
    """Write the job's file next to where it will live, then move it into place, so a half-written file is never
    served. Returns its storage key."""
    key = file_key(job)
    path = files.path_of(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    try:
        writer(partial)
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
    return key


# --- Signed downloads -----------------------------------------------------------------------------------------------


def _signature(job: ExportJob, expires: int) -> str:
    message = f"export:{job.id}:{requester_of(job).key}:{expires}"
    digest = hmac.new(get_settings().secret_key.encode(), message.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def download_url(job: ExportJob, base: str) -> str | None:
    """`{base}/{id}/file?expires=...&sig=...` once the file is ready; the signature names who asked."""
    if job.status != "done" or job.expires_at is None:
        return None
    expires = int(job.expires_at.timestamp())
    return f"{base}/{job.id}/file?expires={expires}&sig={_signature(job, expires)}"


def file_for(job: ExportJob, expires: int, sig: str) -> Path:
    """The file behind a signed link, or 403 (a wrong or edited link) / 410 (past its 24 hours)."""
    if job.status != "done" or job.expires_at is None or not job.file_path:
        raise ApiError(404, "not_found", NOT_FOUND)
    if expires != int(job.expires_at.timestamp()) or not hmac.compare_digest(sig or "", _signature(job, expires)):
        raise ApiError(403, "download_link_invalid", LINK_INVALID)
    path = files.path_of(job.file_path)
    if job.expires_at <= clock.now() or not path.exists():
        raise ApiError(410, "export_expired", EXPIRED)
    return path


def job_out(job: ExportJob, base: str) -> dict[str, Any]:
    result = (job.options or {}).get("result") or {}
    return {
        "job_id": job.id,
        "kind": job.kind,
        "status": job.status,
        "file_name": job.file_name,
        "row_count": job.row_count,
        "page_count": job.page_count,
        "truncated": bool(result.get("truncated")),
        "error": job.error,
        "download_url": download_url(job, base),
        "created_at": job.created_at,
        "finished_at": job.finished_at,
        "expires_at": job.expires_at,
    }


# --- Running (the worker, or a thread in tests) ---------------------------------------------------------------------


def _claim(job_id: int) -> Session | None:
    """A session scoped to the job's workspace, or None when the job is gone or already taken."""
    with platform_session() as platform:
        found = platform.get(ExportJob, job_id)
        if found is None or found.status != "queued":
            return None
        organization_id = found.organization_id
    db = new_session()
    db.info["organization_id"] = organization_id
    return db


def _fail(db: Session, job_id: int, message: str) -> None:
    job = db.get(ExportJob, job_id)
    if job is None:
        return
    job.status, job.error, job.finished_at, job.render_token_hash = "failed", message, clock.now(), None
    db.commit()


def _finish(db: Session, job: ExportJob, key: str, **counts: Any) -> None:
    now = clock.now()
    job.status, job.file_path, job.finished_at, job.expires_at = "done", key, now, now + KEEP
    job.render_token_hash = None  # the print page's token ends with the render
    for name, value in counts.items():
        setattr(job, name, value)
    db.commit()


def begin_render(db: Session, job: ExportJob) -> str:
    """Mark the job running and give it a fresh render token (only its hash is kept)."""
    token = random_token(32)
    job.status, job.started_at, job.render_token_hash = "running", clock.now(), sha256(token)
    db.commit()
    return token


def run_pdf(job_id: int) -> None:
    from app.exports import pdf, printing

    db = _claim(job_id)
    if db is None:
        return
    try:
        job = db.get(ExportJob, job_id)
        assert job is not None
        token = begin_render(db, job)
        options = job.options or {}
        rendered = pdf.render(
            printing.print_url(job, token),
            paper=str(options.get("paper") or "a4"),
            orientation=str(options.get("orientation") or "landscape"),
        )
        key = write_file(job, lambda path: path.write_bytes(rendered.pdf))
        _finish(db, job, key, page_count=rendered.pages)
        audit.record(
            "export.pdf",
            organization_id=job.organization_id,
            actor_id=job.requested_by,
            dashboard_id=job.dashboard_id,
            share_link_id=job.share_link_id,
            job_id=job.id,
            page_count=rendered.pages,
        )
    except Exception:
        log.exception("PDF export %s failed", job_id)
        db.rollback()
        _fail(db, job_id, PDF_FAILED)
    finally:
        db.close()


def run_csv(job_id: int) -> None:
    from app.exports import csv_export

    db = _claim(job_id)
    if db is None:
        return
    try:
        job = db.get(ExportJob, job_id)
        assert job is not None
        job.status, job.started_at = "running", clock.now()
        db.commit()
        table = csv_export.rows_for_job(db, job)
        key = write_file(job, lambda path: csv_export.write_file(path, table))
        job.options = {**(job.options or {}), "result": {"truncated": table.truncated}}
        _finish(db, job, key, row_count=table.count)
        audit.record(
            "export.csv_rows",
            organization_id=job.organization_id,
            actor_id=job.requested_by,
            chart_id=job.chart_id,
            dashboard_id=job.dashboard_id,
            job_id=job.id,
            row_count=table.count,
        )
    except ApiError as err:
        db.rollback()
        _fail(db, job_id, err.message)
    except Exception:
        log.exception("CSV export %s failed", job_id)
        db.rollback()
        _fail(db, job_id, FILE_FAILED)
    finally:
        db.close()


# --- Housekeeping (worker beat, every hour) -------------------------------------------------------------------------


def cleanup() -> int:
    """Delete files past their 24 hours (with their jobs), fail jobs stuck for 15 minutes, and sweep stray files.
    Returns the number of jobs deleted."""
    now = clock.now()
    deleted = 0
    with platform_session() as db:
        expired = db.scalars(
            select(ExportJob).where(
                or_(
                    ExportJob.expires_at < now,
                    and_(ExportJob.expires_at.is_(None), ExportJob.created_at < now - KEEP),
                )
            )
        ).all()
        for job in expired:
            if job.file_path:
                files.path_of(job.file_path).unlink(missing_ok=True)
            db.delete(job)
            deleted += 1
        stuck = db.scalars(
            select(ExportJob).where(
                ExportJob.status.in_(("queued", "running")), ExportJob.created_at < now - STUCK_AFTER
            )
        ).all()
        for job in stuck:
            job.status, job.finished_at, job.render_token_hash = "failed", now, None
            job.error = PDF_FAILED if job.kind == "pdf" else FILE_FAILED
        db.commit()
    oldest = (now - KEEP).timestamp()
    for path in files.storage_root().glob(f"org_*/{FOLDER}/*"):
        try:
            if path.stat().st_mtime < oldest:
                path.unlink(missing_ok=True)
        except OSError:
            continue
    return deleted
