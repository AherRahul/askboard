"""Paylark's per-day and per-run history (sample data for local development only): board views, alert and digest
deliveries, automation runs, and a last tidy of Run history.

The app writes these rows from its schedulers and from the browser, not from a function a script can call at a past
moment, so they are INSERTed here in the exact formats of the rows the app made for Paylark on the build day.
Only Paylark's rows (organization 42) are written. The windows follow the app's own cleanups: board views from
20 November 2025 (kept 400 days), deliveries and automation runs from 28 September 2026 (kept 90 days).

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/usage.py <step>... [--again]

    views        board views per person per day, from each board's creation (or 20 November 2025)
    deliveries   every scheduled alert and digest delivery since 28 September 2026
    automations  every scheduled automation run since 28 September 2026, with a few failures and their fixes
    lastruns     each automation's and alert's "last run" and "last triggered" taken from those rows
    leavers      Rhea Dsouza removed on 26 June 2026 and Tejas Patil switched off on 31 July 2026, by Kabir, through
                 the app's own member functions with the clock at that moment
    settle       last: Run history rows stamped after 25 December move back into the last working days, and every
                 run gets a duration (run it once, after everything else; rows the live schedules add later are
                 real activity and stay as they are)
"""

from __future__ import annotations

import random
import sys
import uuid
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))

from history import END, GONE, HOLIDAYS, IST, active, at_ist, ist, session, user_ids, working_days
from team import LEFT_ON, SWITCHED_OFF_ON
from timeline import ALERT_MADE, BOARD_MADE, WORKFLOW_MADE

from app.sqllab import runner

ORG_ID = 42
VIEWS_FROM = date(2025, 11, 20)  # board views are kept 400 days
RUNS_FROM = date(2026, 9, 28)  # deliveries, automation runs and Python jobs are kept 90 days
CUT = datetime.combine(END + timedelta(days=1), time(0, 0), IST)  # nothing in history after 25 December
AGAIN = "--again" in sys.argv
rng = random.Random(20261229)


def days(start: date, end: date) -> Iterator[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def insert(db: Any, table: str, rows: list[dict[str, Any]], size: int = 2000) -> None:
    """INSERT rows in batches (this machine has little memory)."""
    if not rows:
        return
    cols = list(rows[0])
    sql = text(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})")
    for start in range(0, len(rows), size):
        db.execute(sql, rows[start : start + size])
    db.commit()


# --- Board views ----------------------------------------------------------------------------------------------------

# Who opens each board, and how likely on a working day. The board owners and their desks open daily; leaders a
# few times a week; zone heads and collections managers only the boards their role reaches.
VIEWERS: dict[str, list[tuple[str, float]]] = {
    "Lending portfolio overview": [
        ("Kabir Malhotra", 0.8), ("Varun Bhatia", 0.5), ("Raghav Menon", 0.55), ("Mohit Khanna", 0.4),
        ("Nandita Sen", 0.3), ("Amrita Saxena", 0.6), ("Karthik Subramanian", 0.5), ("Zoya Sheikh", 0.3),
        ("Omkar Deshpande", 0.2), ("Deepa Venkatesh", 0.2), ("Prakash Hegde", 0.2), ("Debjani Ghosh", 0.15),
        ("Manoj Pandey", 0.15), ("Sreeja Nair", 0.15),
    ],
    "Credit risk": [
        ("Varun Bhatia", 0.8), ("Zoya Sheikh", 0.7), ("Nandita Sen", 0.6), ("Kabir Malhotra", 0.5),
        ("Ishita Chawla", 0.4), ("Prakash Hegde", 0.4), ("Debjani Ghosh", 0.2), ("Manoj Pandey", 0.2),
        ("Sreeja Nair", 0.2), ("Amrita Saxena", 0.15), ("Karthik Subramanian", 0.15), ("Raghav Menon", 0.2),
    ],
    "Collections": [
        ("Debjani Ghosh", 0.9), ("Manoj Pandey", 0.9), ("Sreeja Nair", 0.88), ("Zoya Sheikh", 0.4),
        ("Kabir Malhotra", 0.3), ("Nandita Sen", 0.3), ("Varun Bhatia", 0.2), ("Raghav Menon", 0.1),
    ],
    "Underwriting funnel": [
        ("Prakash Hegde", 0.8), ("Ishita Chawla", 0.8), ("Varun Bhatia", 0.4), ("Kabir Malhotra", 0.3),
        ("Amrita Saxena", 0.3), ("Karthik Subramanian", 0.3), ("Nandita Sen", 0.2), ("Zoya Sheikh", 0.2),
    ],
    "Paylark Pay payments": [
        ("Nikhil Fernandes", 0.9), ("Tejas Patil", 0.8), ("Ayesha Khan", 0.4), ("Kabir Malhotra", 0.5),
        ("Raghav Menon", 0.4), ("Mohit Khanna", 0.2), ("Omkar Deshpande", 0.2),
    ],
    "Fraud & disputes": [
        ("Ayesha Khan", 0.9), ("Nikhil Fernandes", 0.5), ("Lalitha Srinivasan", 0.4), ("Kabir Malhotra", 0.4),
        ("Nandita Sen", 0.3), ("Varun Bhatia", 0.2), ("Zoya Sheikh", 0.2),
    ],
    "Finance & treasury": [
        ("Deepa Venkatesh", 0.9), ("Mohit Khanna", 0.8), ("Kabir Malhotra", 0.3), ("Raghav Menon", 0.3),
        ("Nandita Sen", 0.2),
    ],
    "Compliance": [
        ("Lalitha Srinivasan", 0.8), ("Kabir Malhotra", 0.2), ("Nandita Sen", 0.2), ("Ayesha Khan", 0.2),
        ("Omkar Deshpande", 0.1),
    ],
    "Collections against target by zone": [("Zoya Sheikh", 0.6), ("Kabir Malhotra", 0.25)],
}  # fmt: skip

# Busier spells: (board, first day, last day, factor). "*" is every board.
BUSY: list[tuple[str, str, str, float]] = [
    ("Lending portfolio overview", "2026-03-16", "2026-03-31", 1.6),  # the financial year-end push
    ("Finance & treasury", "2026-03-20", "2026-04-10", 1.6),
    ("Credit risk", "2026-03-20", "2026-04-30", 1.5),  # Scorecard v4 goes live on 1 April
    ("Underwriting funnel", "2026-03-20", "2026-04-30", 1.6),
    ("Paylark Pay payments", "2026-06-14", "2026-06-19", 2.2),  # the UPI outage
    ("Collections", "2026-07-08", "2026-08-31", 1.7),  # the East floods
    ("Credit risk", "2026-07-08", "2026-08-31", 1.4),
    ("Fraud & disputes", "2026-09-12", "2026-09-30", 2.0),  # the fraud ring
    ("Lending portfolio overview", "2026-10-01", "2026-11-15", 1.3),  # the festive season
    ("Paylark Pay payments", "2026-10-01", "2026-11-15", 1.4),
    ("*", "2025-12-22", "2026-01-02", 0.6),  # year-end leave
]
MADE_EXTRA = {"Collections against target by zone": "2026-12-09 16:22"}  # the board Ask AI built for Zoya


def _factor(board: str, day: date) -> float:
    factor = 1.0
    for name, first, last, times in BUSY:
        if name in (board, "*") and date.fromisoformat(first) <= day <= date.fromisoformat(last):
            factor *= times
    if board == "Finance & treasury" and day.day <= 5:  # month-end close
        factor *= 1.8
    if day.weekday() >= 5 or day in HOLIDAYS:
        factor *= 0.08
    return factor


def views(db: Any, ids: dict[str, int]) -> None:
    have = db.scalar(text("SELECT count(*) FROM dashboard_usage_daily WHERE organization_id = 42 AND day <= :end"),
                     {"end": END})  # fmt: skip
    if have and not AGAIN:
        print("board views already written:", have)
        return
    db.execute(text("DELETE FROM dashboard_usage_daily WHERE organization_id = 42 AND day <= :end"), {"end": END})
    boards = dict(db.execute(text("SELECT name, id FROM dashboards WHERE organization_id = 42")).all())
    tabs: dict[int, list[str]] = {}
    for board_id, key in db.execute(text("SELECT dashboard_id, key FROM dashboard_tabs WHERE organization_id = 42")):
        tabs.setdefault(board_id, []).append(key)
    total = 0
    for board, people in VIEWERS.items():
        board_id = boards[board]
        made = at_ist(BOARD_MADE.get(board) or MADE_EXTRA[board])
        rows: list[dict[str, Any]] = []
        for day in days(max(made.date(), VIEWS_FROM), END):
            factor = _factor(board, day)
            for person, chance in people:
                noon = ist(day, "12:00")
                if not active(person, noon) or noon < made or rng.random() >= min(0.97, chance * factor):
                    continue
                opens = 1 + (rng.random() < 0.35) + (rng.random() < 0.12)
                at = ist(day, f"{rng.randint(9, 19)}:{rng.randint(0, 59):02d}")
                common = {"organization_id": ORG_ID, "dashboard_id": board_id, "day": day, "user_id": ids[person]}
                rows.append({**common, "tab_key": None, "opens": opens, "last_opened_at": at})
                rows.append({**common, "tab_key": "", "opens": opens, "last_opened_at": at})
                for key in tabs.get(board_id, []):
                    if rng.random() < 0.3:
                        later = at + timedelta(minutes=rng.randint(1, 6))
                        rows.append({**common, "tab_key": key, "opens": 1, "last_opened_at": later})
        insert(db, "dashboard_usage_daily", rows)
        total += len(rows)
        print(f"{board}: {len(rows)} view rows")
    print("board view rows:", total)


# --- Alert and digest deliveries -----------------------------------------------------------------------------------


def _field(spec: str, value: int) -> bool:
    """One cron field: *, */n, n, a-b or a list of those."""
    for part in spec.split(","):
        if part == "*":
            return True
        if part.startswith("*/"):
            if value % int(part[2:]) == 0:
                return True
        elif "-" in part:
            low, high = (int(x) for x in part.split("-"))
            if low <= value <= high:
                return True
        elif int(part) == value:
            return True
    return False


def fires(cron: str, start: datetime, end: datetime) -> Iterator[datetime]:
    """The moments a five-field cron fires between start and end (India time)."""
    minute, hour, dom, month, dow = cron.split()
    for day in days(start.date(), end.date()):
        if not (_field(dom, day.day) and _field(month, day.month) and _field(dow, (day.weekday() + 1) % 7)):
            continue
        for h in range(24):
            if not _field(hour, h):
                continue
            for m in range(60):
                moment = datetime.combine(day, time(h, m), IST)
                if _field(minute, m) and start <= moment < end:
                    yield moment


# When the alerts fired (the rest of their runs found nothing): the 30+ DPD watch fires every run (the book sits
# near 1.8%), the loan book alert from 9 October, collection efficiency on three month starts, and open disputes on
# the days its post is in #fraud-and-disputes. The UPI alert hasn't fired since the June outage.
EFFICIENCY_DIPS = {date(2026, 10, 3), date(2026, 11, 2), date(2026, 12, 1)}
BOOK_CROSSED = date(2026, 10, 9)
PDF_LATE = {("Collections huddle pack", date(2026, 11, 21))}  # the PDF wasn't ready in time; the next day was fine


def _fired(name: str, moment: datetime, dispute_days: set[date]) -> bool:
    day = moment.date()
    return {
        "30+ DPD above 0.9% of the book": True,
        "Open disputes above 15": day in dispute_days,
        "Collection efficiency below 96%": day in EFFICIENCY_DIPS,
        "Loan book passes 100 crore": day >= BOOK_CROSSED,
    }.get(name, False)


def deliveries(db: Any) -> None:
    have = db.scalar(text("SELECT count(*) FROM alert_deliveries WHERE organization_id = 42 AND started_at < :cut"),
                     {"cut": CUT})  # fmt: skip
    if have and not AGAIN:
        print("deliveries already written:", have)
        return
    db.execute(text("DELETE FROM alert_deliveries WHERE organization_id = 42 AND started_at < :cut"), {"cut": CUT})
    dispute_days = {
        row[0]
        for row in db.execute(text(
            "SELECT DISTINCT (created_at AT TIME ZONE 'Asia/Kolkata')::date FROM chat_messages WHERE "
            "organization_id = 42 AND source = 'alert' AND source_id = "
            "(SELECT id FROM alerts WHERE organization_id = 42 AND "
            "name = 'Open disputes above 15')"
        ))
    }  # fmt: skip
    alerts = db.execute(text(
        "SELECT a.id, a.type, a.name, a.channel, a.format, a.recipients, a.schedule_cron, d.name AS board, "
        "c.name AS chart FROM alerts a LEFT JOIN dashboards d ON d.id = a.dashboard_id LEFT JOIN charts c ON "
        "c.id = a.chart_id WHERE a.organization_id = 42 ORDER BY a.id"
    )).mappings().all()  # fmt: skip
    import json

    total = 0
    for alert in alerts:
        start = max(
            at_ist(ALERT_MADE[alert["name"]]) + timedelta(minutes=10), datetime.combine(RUNS_FROM, time(0), IST)
        )
        rows: list[dict[str, Any]] = []
        for moment in fires(alert["schedule_cron"], start, CUT):
            began = moment + timedelta(milliseconds=rng.randint(300, 2500))
            row = {
                "organization_id": ORG_ID, "alert_id": alert["id"], "trigger": "schedule", "is_test": False,
                "status": "not_fired", "skip_reason": None, "channel": alert["channel"],
                "recipients": json.dumps(alert["recipients"]), "rows_read": 1, "matching_rows": 0, "totals": "{}",
                "attachment_name": None, "attachment_bytes": None, "export_job_id": None, "error": None,
                "created_by": None, "started_at": began,
                "finished_at": began + timedelta(milliseconds=rng.randint(180, 900)),
            }  # fmt: skip
            stamp = moment.date().isoformat()
            if alert["type"] == "report":  # digests always send; PDFs take a while to make
                row.update(status="sent", rows_read=None, matching_rows=None, totals=None)
                if alert["format"] == "pdf":
                    row["attachment_name"] = f"{alert['board']} - {stamp}.pdf"
                    row["attachment_bytes"] = rng.randint(104_000, 158_000)
                    row["finished_at"] = began + timedelta(seconds=rng.uniform(18, 55))
                else:
                    row["attachment_name"] = f"{alert['chart']} - {stamp}.csv"
                    row["attachment_bytes"] = rng.randint(1_400, 2_600)
                if (alert["name"], moment.date()) in PDF_LATE:
                    row.update(status="failed", attachment_name=None, attachment_bytes=None,
                               error="The PDF wasn't ready within 3 minutes",
                               finished_at=began + timedelta(minutes=3, seconds=2))  # fmt: skip
            elif _fired(alert["name"], moment, dispute_days):
                row.update(status="sent", matching_rows=1)
                if alert["format"] == "image":
                    row["attachment_name"] = f"{alert['name']} - {stamp}.svg"
                    row["attachment_bytes"] = rng.randint(548, 590)
            rows.append(row)
        insert(db, "alert_deliveries", rows)
        total += len(rows)
        sent = sum(r["status"] == "sent" for r in rows)
        print(f"{alert['name']}: {len(rows)} deliveries, {sent} sent")
    print("deliveries:", total)


# --- Automation runs -------------------------------------------------------------------------------------------------

# Per automation: the steps of one run (node id, name, type, typical rows out, typical milliseconds), as the app ran
# them on the build day.
STEPS: dict[str, list[tuple[str, str, str, tuple[int, int], tuple[int, int]]]] = {
    "Nightly UPI bank scorecard": [
        ("read", "Yesterday's UPI payments by bank", "database", (12, 14), (60, 160)),
        ("py", "Success rate and flags", "python", (12, 14), (2100, 3400)),
        ("mail", "Mail payments operations", "email", (12, 14), (50, 120)),
    ],
    "Collections overdue summary, every morning": [
        ("read", "Overdue loans by zone and product", "database", (15, 15), (70, 190)),
        ("order", "Zone, then most overdue", "sort", (15, 15), (3, 9)),
        ("mail", "Mail collections managers", "email", (15, 15), (40, 110)),
    ],
    "New merchants with heavy disputes": [
        ("read", "New merchants and their disputes", "database", (5, 16), (60, 150)),
        ("keep", "Three or more disputes", "filter", (0, 3), (10, 30)),
        ("mail", "Mail the fraud team", "email", (0, 3), (50, 110)),
    ],
}
# Failed scheduled runs (automation, India time, failing step, error). Each is fixed the same morning: a manual run
# after the fix (a new version for the merchants automation; the build day's manual runs are these fixes).
TIMEOUT = runner.timeout_message(30)
FAILED = [
    ("New merchants with heavy disputes", "2026-10-12 09:00", "read",
     "(1054, \"Unknown column 'raised_at' in 'where clause'\")"),
    ("Collections overdue summary, every morning", "2026-11-07 07:30", "read", TIMEOUT),
    ("Nightly UPI bank scorecard", "2026-11-23 06:30", "read", TIMEOUT),
    ("Collections overdue summary, every morning", "2026-12-12 07:30", "mail",
     "The email couldn't be sent: the mail server didn't answer."),
]  # fmt: skip
# The build day's manual runs, moved to their place in the story (run id by automation and status).
MANUAL_AT = {
    ("Nightly UPI bank scorecard", "failed"): "2026-10-05 15:10",  # version 1 used a column that isn't there
    ("Nightly UPI bank scorecard", "succeeded"): "2026-10-05 15:24",  # version 2 works
    ("New merchants with heavy disputes", "succeeded"): "2026-10-12 11:42",  # after the version 2 fix
    ("Collections overdue summary, every morning", "succeeded"): "2026-11-07 08:05",  # rerun after the timeout
}
EXTRA_FIXES = {"2026-11-23 06:30": "2026-11-23 10:20", "2026-12-12 07:30": "2026-12-12 09:10"}
OMKAR = "Omkar Deshpande"


def _run_rows(workflow: dict[str, Any], moment: datetime, version: int, trigger: str, runner_id: int,
              starter: int | None,
              fail: tuple[str, str] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:  # fmt: skip
    """One run and its steps; `fail` is (step, error)."""
    queued = moment + timedelta(milliseconds=rng.randint(20, 400))
    started = queued + timedelta(milliseconds=rng.randint(15, 60))
    at, steps, rows_in, failed = started, [], None, False
    for node, name, kind, (low, high), (fast, slow) in STEPS[workflow["name"]]:
        if failed:
            steps.append({"node_id": node, "node_name": name, "node_type": kind, "status": "skipped", "rows_in": None,
                          "rows_out": None, "started_at": None, "finished_at": None, "duration_ms": None,
                          "error": None})  # fmt: skip
            continue
        took = rng.randint(fast, slow)
        out = rng.randint(low, high) if kind in ("database", "filter") else rows_in
        error = fail[1] if fail and fail[0] == node else None
        if error == TIMEOUT:
            took = 30_000 + rng.randint(5, 60)
        step = {"node_id": node, "node_name": name, "node_type": kind, "status": "failed" if error else "succeeded",
                "rows_in": rows_in, "rows_out": None if error else out, "started_at": at,
                "finished_at": at + timedelta(milliseconds=took), "duration_ms": took, "error": error}  # fmt: skip
        steps.append(step)
        at += timedelta(milliseconds=took + rng.randint(5, 25))
        rows_in, failed = out, bool(error)
    run = {
        "organization_id": ORG_ID, "workflow_id": workflow["id"], "version": version, "trigger": trigger,
        "is_dry_run": False, "status": "failed" if failed else "succeeded", "skip_reason": None, "attempt": 1,
        "retry_of_run_id": None, "run_as_user_id": runner_id, "started_by": starter, "queued_at": queued,
        "started_at": started, "finished_at": at, "duration_ms": int((at - started).total_seconds() * 1000),
        "rows_written": None, "error": None, "celery_task_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
    }  # fmt: skip
    bad = next((s for s in steps if s["status"] == "failed"), None)
    run["error"] = f"{bad['node_name']}: {bad['error']}" if bad else None
    return run, steps


def automations(db: Any, ids: dict[str, int]) -> None:
    have = db.scalar(text("SELECT count(*) FROM workflow_runs WHERE organization_id = 42 AND trigger = 'schedule'"))
    if have and not AGAIN:
        print("automation runs already written:", have)
        return
    old = "SELECT id FROM workflow_runs WHERE organization_id = 42 AND trigger = 'schedule'"
    db.execute(text(f"DELETE FROM workflow_run_steps WHERE organization_id = 42 AND run_id IN ({old})"))
    db.execute(text(f"DELETE FROM workflow_runs WHERE organization_id = 42 AND id IN ({old})"))
    db.commit()
    workflows = db.execute(text("SELECT id, name, schedule_cron FROM workflows WHERE organization_id = 42")).mappings()
    failures = {(name, at): (step, error) for name, at, step, error in FAILED}
    omkar = ids[OMKAR]
    numbers = iter(range(500_000, 600_000))
    for workflow in workflows.all():
        made = [at_ist(v) for v in WORKFLOW_MADE[workflow["name"]]]
        # The scorecard's schedule starts once version 2 works; the others from their first version.
        first = made[-1] if workflow["name"] == "Nightly UPI bank scorecard" else made[0]
        start = max(first, datetime.combine(RUNS_FROM, time(0), IST)) + timedelta(minutes=5)
        runs: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
        for moment in fires(workflow["schedule_cron"], start, CUT):
            version = sum(1 for v in made if v <= moment)
            fail = failures.get((workflow["name"], moment.strftime("%Y-%m-%d %H:%M")))
            runs.append(_run_rows(workflow, moment, version, "schedule", omkar, None, fail))
            fix = EXTRA_FIXES.get(moment.strftime("%Y-%m-%d %H:%M")) if fail else None
            if fix:  # the same morning, rerun by hand once the source or mail server was back
                runs.append(_run_rows(workflow, at_ist(fix), version, "manual", omkar, omkar, None))
        for run, steps in runs:
            run["number"] = next(numbers)  # a placeholder; numbered in time order below
            run_id = db.execute(text(
                f"INSERT INTO workflow_runs ({', '.join(run)}) VALUES ({', '.join(':' + c for c in run)}) RETURNING id"
            ), run).scalar_one()  # fmt: skip
            for step in steps:
                step.update(organization_id=ORG_ID, run_id=run_id, skip_reason=None, sample=None, python_job_id=None)
            insert(db, "workflow_run_steps", steps, size=500)
        print(f"{workflow['name']}: {len(runs)} runs, {sum(r['status'] == 'failed' for r, _ in runs)} failed")
    _place_manual_runs(db)
    # Number each automation's runs in time order, as the app does (out of the way first, so no two clash).
    db.execute(text("UPDATE workflow_runs SET number = number + 200000 WHERE organization_id = 42"))
    db.execute(text(
        "UPDATE workflow_runs r SET number = n.k FROM (SELECT id, row_number() OVER (PARTITION BY workflow_id ORDER BY "
        "queued_at) AS k FROM workflow_runs WHERE organization_id = 42) n WHERE r.id = n.id AND r.organization_id = 42"
    ))  # fmt: skip
    db.commit()
    last_runs(db)


def last_runs(db: Any) -> None:
    """Each automation's "last run" shows its latest run (the build day's manual runs moved into the story)."""
    db.execute(text(
        "UPDATE workflows w SET last_run_at = r.started_at, last_run_status = r.status FROM (SELECT DISTINCT ON "
        "(workflow_id) workflow_id, started_at, status FROM workflow_runs WHERE organization_id = 42 ORDER BY "
        "workflow_id, started_at DESC) r WHERE r.workflow_id = w.id AND w.organization_id = 42"
    ))  # fmt: skip
    # Alerts and digests that hadn't run on the build day show their latest delivery, and alerts that never fired
    # then show the last time they did.
    db.execute(text(
        "UPDATE alerts a SET last_run_at = d.started_at, last_status = d.status FROM (SELECT DISTINCT ON (alert_id) "
        "alert_id, started_at, status FROM alert_deliveries WHERE organization_id = 42 ORDER BY alert_id, started_at "
        "DESC) d WHERE d.alert_id = a.id AND a.organization_id = 42 AND a.last_run_at IS NULL"
    ))  # fmt: skip
    db.execute(text(
        "UPDATE alerts a SET last_triggered_at = d.at FROM (SELECT alert_id, max(started_at) AS at FROM "
        "alert_deliveries WHERE organization_id = 42 AND status = 'sent' GROUP BY alert_id) d WHERE d.alert_id = "
        "a.id AND a.organization_id = 42 AND a.last_triggered_at IS NULL"
    ))  # fmt: skip
    db.commit()
    print("automations' and alerts' last runs set")


def _place_manual_runs(db: Any) -> None:
    """The build day's manual runs (and the Python job one of them started) move to their moment in the story."""
    rows = db.execute(text(
        "SELECT r.id, w.name, r.status, r.queued_at FROM workflow_runs r JOIN workflows w ON w.id = r.workflow_id "
        "WHERE r.organization_id = 42 AND r.trigger = 'manual' AND r.queued_at >= :cut"
    ), {"cut": CUT}).all()  # fmt: skip
    for run_id, name, status, queued in rows:
        shift = at_ist(MANUAL_AT[(name, status)]) - queued
        db.execute(text(
            "UPDATE workflow_runs SET queued_at = queued_at + :s, started_at = started_at + :s, "
            "finished_at = finished_at + :s WHERE id = :id AND organization_id = 42"
        ), {"s": shift, "id": run_id})  # fmt: skip
        db.execute(text(
            "UPDATE workflow_run_steps SET started_at = started_at + :s, finished_at = finished_at + :s "
            "WHERE run_id = :id AND organization_id = 42"
        ), {"s": shift, "id": run_id})  # fmt: skip
        job = db.scalar(text("SELECT python_job_id FROM workflow_run_steps WHERE run_id = :id AND python_job_id IS "
                             "NOT NULL"), {"id": run_id})  # fmt: skip
        if job:
            db.execute(text(
                "UPDATE python_lab_jobs SET created_at = created_at + :s, started_at = started_at + :s, "
                "finished_at = finished_at + :s WHERE id = :j AND organization_id = 42"
            ), {"s": shift, "j": job})  # fmt: skip
            db.execute(text("UPDATE python_lab_job_logs SET ts = ts + :s WHERE job_id = :j"), {"s": shift, "j": job})
            db.execute(text("UPDATE python_lab_artifacts SET created_at = created_at + :s WHERE job_id = :j AND "
                            "organization_id = 42"), {"s": shift, "j": job})  # fmt: skip
        print(f"  manual run {run_id} of {name} moved to {MANUAL_AT[(name, status)]}")


# --- People who left ---------------------------------------------------------------------------------------------


def leavers(db: Any, ids: dict[str, int]) -> None:
    """Kabir removes Rhea (she left for a master's course) and switches Tejas off (three months' leave)."""
    from app.chat import access as chat_access
    from app.core import clock
    from app.governance import members

    auth = chat_access.auth_for(db, ORG_ID, ids["Kabir Malhotra"])
    db.info["auth"] = auth
    rhea = members.get_row(db, ids["Rhea Dsouza"])
    if rhea.membership.removed_at is None:
        clock.freeze(at_ist(LEFT_ON))
        members.remove_member(db, auth, rhea)
        db.commit()
        print("Rhea Dsouza removed", LEFT_ON)
    tejas = members.get_row(db, ids["Tejas Patil"])
    if tejas.membership.is_active:
        clock.freeze(at_ist(SWITCHED_OFF_ON))
        members.update_member(db, auth, tejas, first_name=None, last_name=None, full_name=None, role_ids=None,
                              is_active=False, fields={"is_active"})  # fmt: skip
        db.commit()
        print("Tejas Patil switched off", SWITCHED_OFF_ON)
    clock.reset()


# --- Run history: the last tidy --------------------------------------------------------------------------------------


def _ms() -> int:
    """A run's milliseconds: most 80 ms to 3 s, now and then 10-30 s."""
    if rng.random() < 0.012:
        return rng.randint(10_000, 30_000)
    return int(min(max(rng.lognormvariate(5.6, 0.8), 80), 9_000))


def settle(db: Any, ids: dict[str, int]) -> None:
    """Rows the live schedules stamped after 25 December go to random times in the last working days, runs that
    landed after someone left go back into their last weeks, and every run without a duration (or with 0 ms) gets
    one, finished at its start plus that duration."""
    for name, gone in GONE.items():
        after = db.execute(text("SELECT id FROM query_history WHERE organization_id = 42 AND user_id = :u AND "
                                "created_at >= :gone"), {"u": ids[name], "gone": gone}).scalars().all()  # fmt: skip
        last_weeks = list(working_days(gone.date() - timedelta(days=30), gone.date() - timedelta(days=1)))
        for run_id in after:
            moment = ist(rng.choice(last_weeks), f"{rng.randint(9, 18)}:{rng.randint(0, 59):02d}")
            db.execute(text("UPDATE query_history SET created_at = :at WHERE id = :id AND organization_id = 42"),
                       {"at": moment + timedelta(seconds=rng.randint(0, 59)), "id": run_id})  # fmt: skip
        print(f"{name}: {len(after)} runs moved back before they left")
    late = db.execute(text("SELECT id FROM query_history WHERE organization_id = 42 AND created_at >= :cut"),
                      {"cut": CUT}).scalars().all()  # fmt: skip
    recent = list(working_days(END - timedelta(days=9), END))
    for run_id in late:
        moment = ist(rng.choice(recent), f"{rng.randint(9, 18)}:{rng.randint(0, 59):02d}")
        moment += timedelta(seconds=rng.randint(0, 59))
        db.execute(text("UPDATE query_history SET created_at = :at WHERE id = :id AND organization_id = 42"),
                   {"at": moment, "id": run_id})  # fmt: skip
    empty = db.execute(text(
        "SELECT id FROM query_history WHERE organization_id = 42 AND (duration_ms IS NULL OR duration_ms <= 0)"
    )).scalars().all()  # fmt: skip
    for run_id in empty:
        db.execute(text(
            "UPDATE query_history SET duration_ms = :ms, "
            "finished_at = created_at + make_interval(secs => :ms / 1000.0) "
            "WHERE id = :id AND organization_id = 42"
        ), {"ms": _ms(), "id": run_id})  # fmt: skip
    db.commit()
    print(f"Run history: {len(late)} rows moved back from after 25 December, {len(empty)} given a duration")


STEPS_BY_NAME = {"views": views, "deliveries": deliveries, "automations": automations, "lastruns": last_runs,
                 "leavers": leavers, "settle": settle}  # fmt: skip

if __name__ == "__main__":
    db = session()
    people = user_ids(db)
    for step in [a for a in sys.argv[1:] if not a.startswith("--")]:
        if step in ("views", "automations", "leavers", "settle"):
            STEPS_BY_NAME[step](db, people)
        else:
            STEPS_BY_NAME[step](db)
    db.close()
