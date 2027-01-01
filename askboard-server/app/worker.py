"""The Celery worker and its schedule.

Phase 01: every 6 hours, re-test each connection that datasets read from (the "health" part of the
Databases page), and every night delete connection tests older than 90 days.

Phase 02: SQL Lab's query jobs run on their own `sql` queue, served by a worker with a thread pool
(compose's `worker-sql`), so one long query never holds up the others or the scheduled jobs. Every
15 minutes old jobs and "Download all" files are cleared, and every night query history older than the
workspace's retention is deleted.

Phase 03: dataset imports and column profiling run on the `imports` and `profile` queues (compose's
`worker-data`), and every minute the beat starts the scheduled imports that are due. Later phases add
alerts and reports (10).

Phase 05: on the 1st of every month the example dashboards' made-up data is written again for the month
that just ended, so their dates roll forward (plan 05 section 4.13; `python -m app.cli seed-examples`
seeds them the first time).

Phase 06: PDFs and large "Dataset rows" files are made on the `exports` queue, served by compose's
`worker-export` (its own image, with Chromium); every hour files older than 24 hours are deleted
(plan 06 sections 4.7, 4.8 and 4.11).

Phase 08: every minute, Insight AI approval requests past their 30 minutes are marked expired (plan 08
section 4.8; reads treat past-due requests as expired too, so the minute's gap never shows).

Phase 11: Python Lab runs go to the `python` queue, served only by compose's `pyrunner` (the one worker that can
reach Docker, through the socket proxy). When that worker starts, and every 10 minutes on the same queue, leftover
sandbox containers are removed; every night outputs past their 30 days and jobs past 90 days are deleted (plan 11
sections 4.4 and 4.8).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from celery import Celery, Task
from celery.schedules import crontab
from celery.signals import worker_ready

from app.config import get_settings

celery_app = Celery("dataviz", broker=get_settings().redis_url, backend=get_settings().redis_url)
celery_app.conf.update(
    task_default_queue="default",
    task_routes={
        "dataviz.sql.run_job": {"queue": "sql"},
        "dataviz.datasets.run_import": {"queue": "imports"},
        "dataviz.datasets.profile": {"queue": "profile"},
        "dataviz.exports.render_pdf": {"queue": "exports"},
        "dataviz.exports.write_csv": {"queue": "exports"},
        # Phase 10: compose's `worker-auto` takes both queues.
        "dataviz.alerts.run": {"queue": "alerts"},
        "dataviz.workflows.run": {"queue": "workflows"},
        # Phase 11: Python Lab runs, served by compose's `pyrunner` (the only worker with Docker access).
        "dataviz.pylab.run": {"queue": "python"},
        "dataviz.pylab.sweep": {"queue": "python"},
        # Phase 13: document indexing, served by compose's `worker-data`.
        "dataviz.documents.index_file": {"queue": "documents"},
        # Phase 13 app connectors: copies of sheets, forms, workbooks and Tally, also on `worker-data`.
        "dataviz.connectors.sync": {"queue": "sync"},
        "dataviz.connectors.due": {"queue": "sync"},
        # Phase 13 Team chat: the delayed mention emails ride with alerts on `worker-auto`.
        "dataviz.chat.email": {"queue": "alerts"},
    },
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "connections-health": {"task": "dataviz.connections.health_check", "schedule": timedelta(hours=6)},
        "connections-tests-cleanup": {
            "task": "dataviz.connections.cleanup_tests",
            "schedule": crontab(hour=3, minute=15),
        },
        "sql-cleanup": {"task": "dataviz.sql.cleanup", "schedule": timedelta(minutes=15)},
        "sql-history-retention": {"task": "dataviz.sql.history_retention", "schedule": crontab(hour=3, minute=30)},
        "datasets-schedules": {"task": "dataviz.datasets.schedule_tick", "schedule": timedelta(minutes=1)},
        "dashboards-schedules": {"task": "dataviz.dashboards.schedule_tick", "schedule": timedelta(minutes=1)},
        "dashboards-purge": {"task": "dataviz.dashboards.purge", "schedule": crontab(hour=3, minute=45)},
        # Phase 13 part D: dashboard usage keeps 400 days (plan 13 4.13).
        "usage-cleanup": {"task": "dataviz.usage.cleanup", "schedule": crontab(hour=3, minute=50)},
        "exports-cleanup": {"task": "dataviz.exports.cleanup", "schedule": timedelta(hours=1)},
        # Phase 07: audit retention per workspace (4.10) and invitations past their 7 days.
        "audit-retention": {"task": "dataviz.governance.audit_retention", "schedule": crontab(hour=4, minute=0)},
        "invitations-expire": {"task": "dataviz.governance.expire_invitations", "schedule": crontab(hour=4, minute=10)},
        "keys-rotate-due": {"task": "dataviz.governance.rotate_due_keys", "schedule": crontab(hour=4, minute=20)},
        # Phase 08: AI approval requests past their 30 minutes (4.8).
        "ai-approvals-expire": {"task": "dataviz.ai.expire_approvals", "schedule": timedelta(minutes=1)},
        # Phase 08: Insight AI uploads never sent with a question, after 24 hours (4.17).
        "ai-attachments-cleanup": {"task": "dataviz.ai.cleanup_attachments", "schedule": timedelta(hours=1)},
        # Phase 09: AI connections past their expiry end (4.14); nightly tidy-up of sign-in rows, old ended
        # connections and AI client results past their 24 hours.
        "mcp-expire": {"task": "dataviz.mcp.expire_connections", "schedule": timedelta(minutes=10)},
        "mcp-cleanup": {"task": "dataviz.mcp.cleanup", "schedule": crontab(hour=4, minute=30)},
        # Phase 10: due alerts, reports and workflows every minute (4.5); delivery logs past 90 days, and runs
        # beyond 200 per workflow or past 90 days, nightly.
        "alerts-schedules": {"task": "dataviz.alerts.schedule_tick", "schedule": timedelta(minutes=1)},
        "alerts-cleanup": {"task": "dataviz.alerts.cleanup", "schedule": crontab(hour=4, minute=40)},
        "workflows-schedules": {"task": "dataviz.workflows.schedule_tick", "schedule": timedelta(minutes=1)},
        "workflows-cleanup": {"task": "dataviz.workflows.cleanup", "schedule": crontab(hour=4, minute=50)},
        # Phase 11: leftover sandbox containers (on the `python` queue, where Docker is reachable), and outputs
        # past their 30 days with jobs past 90 (4.8).
        "pylab-sweep": {"task": "dataviz.pylab.sweep", "schedule": timedelta(minutes=10)},
        "pylab-cleanup": {"task": "dataviz.pylab.cleanup", "schedule": crontab(hour=5, minute=0)},
        # 00:30 UTC on the 1st: the month that just ended becomes the examples' newest month (4.13).
        "examples-refresh": {
            "task": "dataviz.examples.refresh",
            "schedule": crontab(day_of_month="1", hour=0, minute=30),
        },
        # Phase 12: trial -> grace -> locked written down with its events, changes scheduled for the period end,
        # renewals in development (4.6, 4.7).
        "plans-advance": {"task": "dataviz.plans.advance", "schedule": timedelta(minutes=5)},
        # Phase 13 app connectors: start the copies whose next update time has passed (plan 13 4.11).
        "connectors-sync": {"task": "dataviz.connectors.due", "schedule": timedelta(minutes=1)},
        # Phase 13 Team chat: retention ("Older messages are deleted for good.") and unfinished key rotations.
        "chat-nightly": {"task": "dataviz.chat.nightly", "schedule": crontab(hour=5, minute=10)},
        # Exchange rates: the optional daily feed, after the European Central Bank publishes (about 16:00 CET).
        # Does nothing unless the server sets DV_FX_FEED_URL and a workspace switched the feed on.
        "fx-feed": {"task": "dataviz.fx.feed", "schedule": crontab(hour=15, minute=45)},
    },
)


@celery_app.task(name="dataviz.ping")
def ping() -> str:
    return "pong"


@celery_app.task(name="dataviz.connections.health_check")
def connections_health_check() -> int:
    import app.datasets.service  # noqa: F401 - registers which connections datasets read from
    from app.connections.jobs import health_check

    return health_check()


@celery_app.task(name="dataviz.connections.cleanup_tests")
def connections_cleanup_tests() -> int:
    from app.connections.jobs import cleanup_tests

    return cleanup_tests()


@celery_app.task(name="dataviz.sql.run_job")
def sql_run_job(job_id: str) -> None:
    from app.sqllab.jobs import run_job

    run_job(job_id)


@celery_app.task(name="dataviz.sql.cleanup")
def sql_cleanup() -> int:
    from app.sqllab.jobs import cleanup

    return cleanup()


@celery_app.task(name="dataviz.sql.history_retention")
def sql_history_retention() -> int:
    from app.sqllab.jobs import retention

    return retention()


@celery_app.task(name="dataviz.datasets.run_import")
def datasets_run_import(import_id: int) -> None:
    from app.datasets.imports import run_import

    run_import(import_id)


@celery_app.task(name="dataviz.datasets.profile")
def datasets_profile(organization_id: int, dataset_id: int) -> None:
    from app.datasets.imports import profile

    profile(organization_id, dataset_id)


@celery_app.task(name="dataviz.datasets.schedule_tick")
def datasets_schedule_tick() -> int:
    from app.datasets.imports import schedule_tick

    return schedule_tick()


@celery_app.task(name="dataviz.dashboards.schedule_tick")
def dashboards_schedule_tick() -> int:
    from app.dashboards.refresh import schedule_tick

    return schedule_tick()


@celery_app.task(name="dataviz.dashboards.purge")
def dashboards_purge() -> int:
    from app.dashboards.service import purge_deleted
    from app.db import platform_session

    with platform_session() as db:
        return purge_deleted(db)


@celery_app.task(name="dataviz.usage.cleanup")
def usage_cleanup() -> int:
    """Phase 13: deletes dashboard usage rows older than 400 days, in every workspace."""
    from app.dashboards.usage import cleanup

    return cleanup()


@celery_app.task(name="dataviz.fx.feed")
def fx_feed() -> int:
    """The daily exchange-rate feed, for the workspaces that switched it on (app/fx/feed.py)."""
    from app.fx.feed import nightly

    return nightly()


@celery_app.task(name="dataviz.examples.refresh")
def examples_refresh() -> dict[str, object] | None:
    """Roll the example dashboards forward a month; does nothing where they were never seeded."""
    from app.examples.seed import refresh

    return refresh()


@celery_app.task(name="dataviz.exports.render_pdf")
def exports_render_pdf(job_id: int) -> None:
    from app.exports.jobs import run_pdf

    run_pdf(job_id)


@celery_app.task(name="dataviz.exports.write_csv")
def exports_write_csv(job_id: int) -> None:
    from app.exports.jobs import run_csv

    run_csv(job_id)


@celery_app.task(name="dataviz.governance.audit_retention")
def governance_audit_retention() -> int:
    """Delete audit entries past each workspace's Audit Log Retention (days)."""
    import app.governance.settings  # noqa: F401 - registers the retention key and its default
    from app.governance.audit_log import purge

    return purge()


@celery_app.task(name="dataviz.governance.expire_invitations")
def governance_expire_invitations() -> int:
    """Mark pending invitations past their expiry as expired."""
    from app.db import platform_session
    from app.governance.invitations import expire_old

    with platform_session() as db:
        count = expire_old(db)
        db.commit()
        return count


@celery_app.task(name="dataviz.governance.rotate_key")
def governance_rotate_key(organization_id: int, user_id: int | None) -> str:
    """Rotate Now: a new workspace data key, every secret re-sealed, the old key retired."""
    from app.governance.keys import rotate

    return rotate(organization_id, user_id)


@celery_app.task(name="dataviz.governance.rotate_due_keys")
def governance_rotate_due_keys() -> int:
    """Automatic rotation for workspaces past their next rotation date."""
    from app.governance.keys import rotate_due

    return rotate_due()


@celery_app.task(name="dataviz.governance.delete_workspace")
def governance_delete_workspace(deletion_id: int) -> str:
    """Delete a workspace's rows (they cascade from the organization) and its stored files."""
    from app.governance.danger import run_delete

    return run_delete(deletion_id)


@celery_app.task(name="dataviz.exports.cleanup")
def exports_cleanup() -> int:
    """Delete export files older than 24 hours, and fail jobs a stopped worker left running."""
    from app.exports.jobs import cleanup

    return cleanup()


@celery_app.task(name="dataviz.ai.expire_approvals")
def ai_expire_approvals() -> int:
    """Mark pending Insight AI approval requests past their 30 minutes as expired (plan 08 section 4.8)."""
    from app.ai.approvals import expire_due
    from app.db import platform_session

    with platform_session() as db:
        return expire_due(db)


@celery_app.task(name="dataviz.ai.cleanup_attachments")
def ai_cleanup_attachments() -> int:
    """Delete Insight AI uploads that were never sent with a question, in every workspace (plan 08 section 4.17)."""
    from app.ai.attachments import cleanup_unsent
    from app.db import platform_session

    with platform_session() as db:
        return cleanup_unsent(db)


@celery_app.task(name="dataviz.mcp.expire_connections")
def mcp_expire_connections() -> int:
    """End personal keys and signed-in AI apps past their expiry, in every workspace (plan 09 section 4.14)."""
    from app.db import platform_session
    from app.mcp.connections import expire_due

    with platform_session() as db:
        return expire_due(db)


@celery_app.task(name="dataviz.mcp.cleanup")
def mcp_cleanup() -> dict[str, int]:
    """Nightly: expired sign-in tokens and codes, unused self-registered clients, connections ended over 90 days ago
    and AI client results past their 24 hours (plan 09 sections 4.13 and 4.14)."""
    from app.db import platform_session
    from app.mcp import oauth
    from app.mcp.connections import purge

    with platform_session() as db:
        found = oauth.cleanup(db)
        found.update(purge(db))
        return found


# --- Phase 10: alerts and reports (the work is in app/alerts/runner.py) -------------------------------------------


@celery_app.task(name="dataviz.alerts.schedule_tick")
def alerts_schedule_tick() -> int:
    """Queue the alerts and reports that are due (plan 10 section 4.5)."""
    from app.alerts.runner import schedule_tick

    return schedule_tick()


@celery_app.task(name="dataviz.alerts.run")
def alerts_run(payload: dict[str, Any]) -> None:
    """One run, send-now or retry of an alert or report (plan 10 section 4.8), on the `alerts` queue."""
    from app.alerts.runner import run_task

    run_task(payload)


@celery_app.task(name="dataviz.alerts.cleanup")
def alerts_cleanup() -> int:
    """Delivery log rows older than 90 days (plan 10 section 5.2)."""
    from app.alerts.runner import cleanup

    return cleanup()


# --- Phase 10: workflows (the work is in app/workflows/engine.py) -------------------------------------------------


@celery_app.task(name="dataviz.workflows.schedule_tick")
def workflows_schedule_tick() -> int:
    """Queue the published, scheduled workflows that are due (plan 10 section 4.5)."""
    from app.workflows.engine import schedule_tick

    return schedule_tick()


@celery_app.task(name="dataviz.workflows.run")
def workflows_run(payload: dict[str, Any]) -> None:
    """One run, dry run or retry of a workflow (plan 10 section 4.16), on the `workflows` queue."""
    from app.workflows.engine import run_task

    run_task(payload)


@celery_app.task(name="dataviz.workflows.cleanup")
def workflows_cleanup() -> int:
    """Old runs and left-over run folders (plan 10 section 5.6)."""
    from app.workflows.engine import cleanup

    return cleanup()


# --- Phase 11: Python Lab (the work is in app/pylab/runner.py) -----------------------------------------------------


class PylabRunTask(Task):
    """A run whose task itself failed (not the script: run_job never raises) still loses its container and is
    closed off (plan 11 section 4.4, step 9)."""

    def on_failure(self, exc: BaseException, task_id: str, args: Any, kwargs: Any, einfo: Any) -> None:
        from app.pylab.runner import abandon

        abandon(str(args[0]) if args else None)


@celery_app.task(name="dataviz.pylab.run", base=PylabRunTask)
def pylab_run(job_id: str) -> None:
    """One Python Lab run in its sandbox container, on the `python` queue (compose's `pyrunner`)."""
    from app.pylab.runner import run_job

    run_job(job_id)


@celery_app.task(name="dataviz.pylab.sweep")
def pylab_sweep() -> int:
    """Leftover sandbox containers and jobs whose worker died (on the `python` queue)."""
    from app.pylab.runner import sweep

    return sweep()


@celery_app.task(name="dataviz.pylab.cleanup")
def pylab_cleanup() -> dict[str, int]:
    """Nightly: outputs past their 30 days and jobs past 90 days, with their files."""
    from app.pylab.runner import cleanup

    return cleanup()


@celery_app.task(name="dataviz.documents.index_file")
def documents_index_file(file_id: int) -> str:
    """Phase 13: read one document file's text into searchable chunks (plan 13 section 4.9), on `documents`."""
    from app.documents.indexing import index_file

    return index_file(file_id)


@celery_app.task(name="dataviz.connectors.sync")
def connectors_sync(sync_id: int, upload: str | None = None) -> None:
    """Phase 13: one app connection's sync (plan 13 section 4.10), on `sync`."""
    from app.connectors.sync import run

    run(sync_id, upload)


@celery_app.task(name="dataviz.connectors.due")
def connectors_due() -> int:
    """Phase 13: every minute, the app connections whose next update time has passed (plan 13 section 4.11)."""
    from app.connectors.sync import due

    return due()


@celery_app.task(name="dataviz.plans.advance")
def plans_advance() -> dict[str, int]:
    """Every 5 minutes: subscriptions whose time has come move on (plan 12 4.6)."""
    from app.plans.advance import advance

    return advance()


@celery_app.task(name="dataviz.chat.email")
def chat_email(organization_id: int, notification_id: int) -> str:
    """Phase 13: the email for an unseen chat mention or message, `email_delay_minutes` after it (plan 13 4.7)."""
    from app.chat.notify import send_email

    return send_email(organization_id, notification_id)


@celery_app.task(name="dataviz.chat.rekey")
def chat_rekey(organization_id: int) -> int:
    """Phase 13: re-seal older chat messages after Rotate key, 1,000 at a time (plan 13 4.3)."""
    from app.chat.keys import rekey

    return rekey(organization_id)


@celery_app.task(name="dataviz.chat.nightly")
def chat_nightly() -> dict[str, int]:
    """Phase 13: chat retention and unfinished key rotations (plan 13 4.3)."""
    from app.chat.jobs import nightly

    return nightly()


@worker_ready.connect
def pylab_sweep_on_start(sender: Any = None, **_: Any) -> None:
    """When the worker that serves the `python` queue starts, its leftovers from before are removed. Other workers
    (no Docker access) skip this."""
    app = getattr(sender, "app", None) or celery_app
    queues = getattr(getattr(app.amqp, "queues", None), "consume_from", None) or {}
    if "python" not in queues:
        return
    from app.pylab.runner import sweep

    try:
        sweep()
    except Exception:  # never stop the worker from starting
        import logging

        logging.getLogger(__name__).warning("python lab: the start-up sweep failed", exc_info=True)
