"""Move what build.py made on the build day back to when Paylark made it (sample data for local development only).

Paylark Finance has used Askboard since 1 April 2025, but build.py made its sources, datasets, charts, boards, roles,
rules, alerts and automations through the API on 26 December 2026. This script sets their display timestamps to the
moments in timeline.py and below, in one transaction:

- only rows of Paylark (organization 42), or rows that join to it (its people's users rows);
- only display timestamps (created, updated, joined, made, last seen); never expiry, token, session, schedule
  next-run or lock columns, and never the audit trail;
- only rows still stamped with the build day, so history.py's and usage.py's rows stay as they are, and running it
  again changes nothing;
- order and logic kept: a dataset after its source, a chart after its dataset, a board after its charts, versions in
  order, times in working hours (India time) on working days;
- Kabir (the owner, in use in the founder's browser) and Omkar (the admin these scripts check with) keep their live
  last-seen and last sign-in.

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/backdate.py
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))

from history import HOLIDAYS, IST, at_ist, session
from talk import CHANNELS
from team import DOMAIN, INVITES, TEAM
from timeline import ALERT_MADE, BOARD_MADE, SAVED_MADE, SOURCE_MADE, WORKFLOW_MADE

ORG_ID = 42
BUILD_DAY = datetime(2026, 12, 26, tzinfo=IST)  # rows stamped from here on were made by build.py
LAST_EDIT = at_ist("2026-12-18 17:00")  # the latest a board edit or a chart change lands
LIVE = {"Kabir Malhotra", "Omkar Deshpande"}  # their last seen and last sign-in are live: never touched
rng = random.Random(20261230)

# When each dataset was made (on its source, before the first board that uses it).
DATASET_MADE = {
    "Loan book": "2025-04-01 11:00", "Loan applications": "2025-04-01 11:25", "Disbursals by city": "2025-04-14 16:05",
    "Loan book by DPD bucket": "2025-05-02 11:10", "Vintage curves": "2025-05-02 14:20",
    "Roll rates": "2025-05-02 15:45",
    "Borrower loans": "2025-05-13 10:30", "UPI payments": "2025-06-03 11:00", "Merchants": "2025-06-03 12:05",
    "Merchant settlements": "2025-06-03 14:40", "App onboarding journeys": "2025-06-24 11:15",
    "Disputes and chargebacks": "2025-07-02 11:30", "EMI collections": "2025-08-07 11:00",
    "Collections actions": "2025-08-07 12:10", "BNPL partner shops": "2025-09-15 12:00",
    "Disbursal targets": "2026-01-28 10:05", "Collections targets": "2026-01-28 10:40",
    "Opex budget vs actual": "2026-01-28 11:30", "Profit and loss": "2026-01-28 12:15",
    "Fraud rules": "2026-09-20 11:00",
}  # fmt: skip
# Roles: the built-in ones come with the workspace; each custom role when its first people joined.
ROLE_MADE = {
    "admin": "2025-04-01 10:00", "member": "2025-04-01 10:00", "Data Engineering": "2025-04-01 11:30",
    "Risk Analytics": "2025-04-03 11:50", "Credit Underwriting": "2025-05-12 10:40",
    "Payments Operations": "2025-06-02 10:10", "Fraud & Disputes": "2025-07-01 09:30",
    "Collections Manager": "2025-08-04 09:45", "Zonal Business Head": "2025-09-01 15:00",
    "Leadership": "2025-11-17 09:20", "Finance Controller": "2026-01-19 10:30", "Compliance": "2026-02-09 10:20",
}  # fmt: skip
SCOPES_MADE = {"Collections Manager": "2025-08-11 17:30", "Zonal Business Head": "2025-09-01 15:10"}
# Access rules: zone rules when the collections managers joined, the later datasets' rules when those came.
POLICY_MADE = {
    "BNPL partner shops: own zone only": "2025-09-15 12:20", "Disbursal targets: own zone only": "2026-01-28 10:20",
    "Collections targets: own zone only": "2026-01-28 10:50", "Borrower loans: personal data": "2025-05-13 10:45",
}  # fmt: skip
POLICY_DEFAULT = "2025-08-04 11:00"
VERIFIED_MADE = {
    "What is the loan book today?": "2025-06-23 12:10", "What share of the book is 30+ DPD?": "2025-12-10 11:40",
    "What was collection efficiency last month?": "2025-09-08 10:30",
    "What is the approval rate on Scorecard v4?": "2026-04-21 15:15",
}  # fmt: skip
SCRIPT_MADE = {
    "Scorecard v4 vintage check": "2026-04-20 11:10", "UPI failures by hour and bank": "2026-06-16 12:00",
    "East collections through the floods": "2026-07-27 15:30",
}  # fmt: skip
PYTHON_SET_UP = "2026-04-14 09:40"  # Omkar sets up the Python editor's environment
GLOSSARY_MADE = {"Paylark Lending": "2025-04-08 11:00", "Paylark Payments": "2025-06-09 15:00"}
DOCUMENTS_MADE = "2025-06-10 12:00"
TV_MADE = "2025-06-20 15:10"
SHARE_LINKS_MADE = ["2026-11-18 11:05", "2026-12-02 15:40"]
# The Finance plan workbook: first upload, then the new year's plan and the re-uploads after a close.
PLAN_UPLOADS = ["2026-01-27 16:45", "2026-04-06 10:20", "2026-08-05 15:10", "2026-11-04 12:30"]


def work(moment: datetime) -> datetime:
    """The same moment moved into working hours (09:30-19:30) on a working day, earlier if it must move."""
    moment = moment.astimezone(IST)
    if moment.time() < time(9, 30):
        moment = moment.replace(hour=9, minute=30 + rng.randint(0, 25))
    elif moment.time() > time(19, 30):
        moment = moment.replace(hour=18, minute=rng.randint(0, 50))
    while moment.weekday() >= 5 or moment.date() in HOLIDAYS:
        moment -= timedelta(days=1)
    return moment


def set_at(db: Any, table: str, where: str, params: dict[str, Any], **cols: Any) -> int:
    """UPDATE display columns of Paylark rows still stamped with the build day."""
    sets = ", ".join(f"{col} = :{col}" for col in cols)
    sql = f"UPDATE {table} SET {sets} WHERE organization_id = 42 AND {where}"
    if "created_at" in cols:
        sql += " AND created_at >= :build"
    return db.execute(text(sql), {**params, **cols, "build": BUILD_DAY}).rowcount


def by_name(db: Any, table: str) -> dict[str, int]:
    return dict(db.execute(text(f"SELECT name, id FROM {table} WHERE organization_id = 42")).all())


# --- The steps -------------------------------------------------------------------------------------------------------


def workspace_and_people(db: Any) -> None:
    db.execute(text("UPDATE organizations SET created_at = :at WHERE id = 42 AND created_at >= :build"),
               {"at": at_ist("2025-04-01 10:00"), "build": BUILD_DAY})  # fmt: skip
    roles = by_name(db, "roles")
    for name, made in ROLE_MADE.items():
        at = at_ist(made)
        set_at(db, "roles", "id = :id", {"id": roles[name]}, created_at=at, updated_at=at)
        set_at(db, "role_permissions", "role_id = :id", {"id": roles[name]}, created_at=at)
    for name, made in SCOPES_MADE.items():
        set_at(db, "role_scopes", "role_id = :id", {"id": roles[name]}, created_at=at_ist(made))
    # Joined dates: the membership, the account and the roles it was given.
    activity = _last_activity(db)
    for name, _title, _team, _role, joined, _fate in TEAM:
        first, last = name.split(" ", 1)
        uid = db.scalar(text("SELECT id FROM users WHERE first_name = :f AND last_name = :l AND email LIKE :d"),
                        {"f": first, "l": last, "d": f"%@{DOMAIN}"})  # fmt: skip
        at = at_ist(joined)
        set_at(db, "memberships", "user_id = :u", {"u": uid}, joined_at=at, created_at=at)
        set_at(db, "membership_roles", "membership_id IN (SELECT id FROM memberships WHERE user_id = :u AND "
               "organization_id = 42)", {"u": uid}, created_at=at)  # fmt: skip
        db.execute(text("UPDATE users SET created_at = :at WHERE id = :u AND created_at >= :build"),
                   {"at": at - timedelta(minutes=1), "u": uid, "build": BUILD_DAY})  # fmt: skip
        seen = activity.get(uid)
        if name in LIVE or seen is None:
            continue
        seen = seen + timedelta(minutes=rng.randint(2, 15))
        login = seen.astimezone(IST).replace(hour=9, minute=rng.randint(5, 50))
        login = min(login, seen - timedelta(minutes=3))
        db.execute(text("UPDATE memberships SET last_seen_at = :s WHERE user_id = :u AND organization_id = 42"),
                   {"s": seen, "u": uid})  # fmt: skip
        db.execute(text("UPDATE users SET last_login_at = :l WHERE id = :u"), {"l": login, "u": uid})
    for name, _title, _role, invited in INVITES:  # pending, sent in December
        at = at_ist(invited)
        email = f"{name.lower().replace(' ', '.')}@{DOMAIN}"
        set_at(db, "invitations", "email = :e AND status = 'pending'", {"e": email}, created_at=at, last_sent_at=at)
    print("workspace, roles and people dated")


def _last_activity(db: Any) -> dict[int, datetime]:
    """Each person's latest moment on Askboard: chat, a run, a board view or an Ask AI question (to 25 December)."""
    rows = db.execute(text(
        "SELECT uid, max(at) FROM ("
        " SELECT author_id AS uid, created_at AS at FROM chat_messages WHERE organization_id = 42"
        " UNION ALL SELECT user_id, created_at FROM query_history WHERE organization_id = 42"
        " UNION ALL SELECT user_id, last_opened_at FROM dashboard_usage_daily WHERE organization_id = 42"
        " UNION ALL SELECT created_by, last_message_at FROM ai_conversations WHERE organization_id = 42"
        ") a WHERE at < :build AND uid IS NOT NULL GROUP BY uid"
    ), {"build": BUILD_DAY}).all()  # fmt: skip
    return dict(rows)


def sources_and_data(db: Any) -> dict[str, datetime]:
    connections = by_name(db, "connections")
    for name, made in SOURCE_MADE.items():
        at = at_ist(made)
        set_at(db, "connections", "id = :id", {"id": connections[name]}, created_at=at, updated_at=at)
        set_at(db, "connection_tests", "connection_id = :id", {"id": connections[name]},
               created_at=at - timedelta(minutes=1))  # fmt: skip
    # Uploaded files: BNPL partner shops and Fraud rules once, the plan workbook four times (a sync's file is live).
    files = db.execute(text(
        "SELECT f.id, c.name FROM connection_files f JOIN connections c ON c.id = f.connection_id WHERE "
        "f.organization_id = 42 AND f.created_at >= :build AND c.name <> 'Paylark App' ORDER BY f.id"
    ), {"build": BUILD_DAY}).all()  # fmt: skip
    plan = iter(PLAN_UPLOADS)
    for file_id, source in files:
        at = at_ist(next(plan) if source == "Finance plan FY" else SOURCE_MADE[source])
        set_at(db, "connection_files", "id = :id", {"id": file_id}, created_at=at)
    datasets = by_name(db, "datasets")
    made: dict[str, datetime] = {}
    for name, when in DATASET_MADE.items():
        at = made[name] = at_ist(when)
        for table in ("datasets", "dataset_columns", "dataset_metrics"):
            key = "id" if table == "datasets" else "dataset_id"
            set_at(db, table, f"{key} = :id", {"id": datasets[name]}, created_at=at, updated_at=at)
        # The first import of an imported dataset ran as it was made (the latest import is the live one).
        first = db.scalar(text("SELECT min(id) FROM dataset_imports WHERE organization_id = 42 AND dataset_id = :d "
                               "AND created_at >= :build"), {"d": datasets[name], "build": BUILD_DAY})  # fmt: skip
        if first:
            start = at + timedelta(minutes=2)
            set_at(db, "dataset_imports", "id = :id", {"id": first}, created_at=start, started_at=start,
                   finished_at=start + timedelta(seconds=rng.randint(3, 40)))  # fmt: skip
    for table_id, source in db.execute(text(
        "SELECT t.id, c.name FROM data_context_tables t JOIN connections c ON c.id = t.connection_id "
        "WHERE t.organization_id = 42 ORDER BY t.id"
    )).all():  # fmt: skip
        at = at_ist(GLOSSARY_MADE[source]) + timedelta(minutes=7 * table_id % 60)
        set_at(db, "data_context_tables", "id = :id", {"id": table_id}, created_at=at, updated_at=at,
               columns_read_at=at)  # fmt: skip
    for question, when in VERIFIED_MADE.items():
        at = at_ist(when)
        set_at(db, "verified_answers", "question = :q", {"q": question}, created_at=at, updated_at=at, verified_at=at)
    docs = at_ist(DOCUMENTS_MADE)
    set_at(db, "document_collections", "TRUE", {}, created_at=docs, updated_at=docs)
    set_at(db, "document_files", "TRUE", {}, created_at=docs + timedelta(minutes=3),
           indexed_at=docs + timedelta(minutes=4))  # fmt: skip
    policies = by_name(db, "security_policies")
    for name, policy_id in policies.items():
        at = at_ist(POLICY_MADE.get(name, POLICY_DEFAULT)) + timedelta(minutes=policy_id % 9)
        set_at(db, "security_policies", "id = :id", {"id": policy_id}, created_at=at, updated_at=at)
    print("sources, datasets, Data glossary and access rules dated")
    return made


def charts_and_boards(db: Any, dataset_made: dict[str, datetime]) -> None:
    boards = by_name(db, "dashboards")
    board_made = {boards[name]: at_ist(when) for name, when in BOARD_MADE.items()}
    charts = db.execute(text(
        "SELECT c.id, d.name, array_agg(i.dashboard_id) FILTER (WHERE i.dashboard_id = ANY(:boards)) FROM charts c "
        "LEFT JOIN datasets d ON d.id = c.dataset_id LEFT JOIN dashboard_items i ON i.chart_id = c.id "
        "WHERE c.organization_id = 42 AND c.created_at >= :build GROUP BY c.id, d.name ORDER BY c.id"
    ), {"boards": list(board_made), "build": BUILD_DAY}).all()  # fmt: skip
    added_later: dict[int, list[datetime]] = {}
    for chart_id, dataset, on_boards in charts:
        board_id = min(on_boards or [], key=lambda b: board_made[b], default=None)  # its first board
        board_at = board_made.get(board_id) if board_id is not None else None
        base = dataset_made.get(dataset) or (board_at or at_ist("2025-04-15 10:00")) - timedelta(hours=2)
        ready = base + timedelta(minutes=rng.randint(10, 40))
        if board_at is not None and ready < board_at - timedelta(minutes=30):
            at = max(ready, board_at - timedelta(minutes=rng.randint(15, 120)))  # made while building the board
        else:
            at = work(ready + timedelta(minutes=rng.randint(30, 180)))  # its data came later: added to the board then
            if board_at is not None:
                added_later.setdefault(board_id, []).append(at)
        changed = at
        if rng.random() < 0.3:  # some charts were edited later
            changed = min(work(at + timedelta(days=rng.randint(3, 200))), LAST_EDIT)
        set_at(db, "charts", "id = :id", {"id": chart_id}, created_at=at, updated_at=max(at, changed))
    for board_id, made in board_made.items():
        versions = db.execute(text("SELECT id FROM dashboard_versions WHERE organization_id = 42 AND dashboard_id = "
                                   ":b AND created_at >= :build ORDER BY id"),
                              {"b": board_id, "build": BUILD_DAY})  # fmt: skip
        ids = versions.scalars().all()
        points = sorted(added_later.get(board_id, []))
        span = (LAST_EDIT - made) / max(len(ids), 1)
        while len(points) < len(ids) - 1:
            points.append(work(made + span * (len(points) + 1) + timedelta(hours=rng.randint(0, 72))))
        times = [made, *sorted(min(p, LAST_EDIT) for p in points)][: len(ids)]
        for version_id, at in zip(ids, times, strict=False):
            set_at(db, "dashboard_versions", "id = :id", {"id": version_id}, created_at=at)
        set_at(db, "dashboards", "id = :id", {"id": board_id}, created_at=made, updated_at=max(times or [made]))

    # Stars and saved views people added on the build day: some days after the board and the person arrived.
    def later(board_id: int, joined: datetime) -> datetime:
        start = max(board_made.get(board_id, at_ist("2026-12-09 16:30")), joined)
        return min(work(start + timedelta(days=rng.randint(1, 40), hours=rng.randint(0, 6))), LAST_EDIT)

    for board_id, uid, joined in db.execute(text(
        "SELECT f.dashboard_id, f.user_id, m.joined_at FROM dashboard_favorites f JOIN memberships m ON m.user_id = "
        "f.user_id AND m.organization_id = 42 WHERE f.organization_id = 42 AND f.created_at >= :build"
    ), {"build": BUILD_DAY}).all():  # fmt: skip
        set_at(db, "dashboard_favorites", "dashboard_id = :b AND user_id = :u", {"b": board_id, "u": uid},
               created_at=later(board_id, joined))  # fmt: skip
    for view_id, board_id, joined in db.execute(text(
        "SELECT v.id, v.dashboard_id, m.joined_at FROM saved_views v JOIN memberships m ON m.user_id = v.created_by "
        "AND m.organization_id = 42 WHERE v.organization_id = 42 AND v.created_at >= :build"
    ), {"build": BUILD_DAY}).all():  # fmt: skip
        at = later(board_id, joined)
        set_at(db, "saved_views", "id = :id", {"id": view_id}, created_at=at, updated_at=at)
    links = db.execute(text("SELECT id FROM share_links WHERE organization_id = 42 AND created_at >= :build ORDER "
                            "BY id"), {"build": BUILD_DAY}).scalars().all()  # fmt: skip
    for link_id, when in zip(links, SHARE_LINKS_MADE, strict=False):
        set_at(db, "share_links", "id = :id", {"id": link_id}, created_at=at_ist(when), updated_at=at_ist(when))
    tv = at_ist(TV_MADE)
    set_at(db, "tv_screens", "TRUE", {}, created_at=tv, updated_at=tv, paired_at=tv + timedelta(minutes=2))
    print("charts, boards, versions, stars, saved views, links and the TV dated")


def schedules_and_code(db: Any) -> None:
    alerts = by_name(db, "alerts")
    for name, when in ALERT_MADE.items():
        set_at(db, "alerts", "id = :id", {"id": alerts[name]}, created_at=at_ist(when), updated_at=at_ist(when))
    workflows = by_name(db, "workflows")
    for name, versions in WORKFLOW_MADE.items():
        made = [at_ist(v) for v in versions]
        set_at(db, "workflows", "id = :id", {"id": workflows[name]}, created_at=made[0], updated_at=made[-1],
               published_at=made[-1])  # fmt: skip
        rows = db.execute(text("SELECT id FROM workflow_versions WHERE organization_id = 42 AND workflow_id = :w "
                               "ORDER BY id"), {"w": workflows[name]}).scalars().all()  # fmt: skip
        for version_id, at in zip(rows, made, strict=False):
            set_at(db, "workflow_versions", "id = :id", {"id": version_id}, created_at=at)
    for name, when in SAVED_MADE.items():  # Kabir's own saved queries were written at their dates already
        set_at(db, "saved_queries", "name = :n", {"n": name}, created_at=at_ist(when), updated_at=at_ist(when))
    env = at_ist(PYTHON_SET_UP)
    set_at(db, "python_lab_environments", "TRUE", {}, created_at=env, updated_at=env, built_at=env)
    scripts = by_name(db, "python_lab_scripts")
    for name, when in SCRIPT_MADE.items():
        at = at_ist(when)
        set_at(db, "python_lab_scripts", "id = :id", {"id": scripts[name]}, created_at=at, updated_at=at)
        set_at(db, "python_lab_script_versions", "script_id = :id", {"id": scripts[name]}, created_at=at)
    print("alerts, automations, saved queries and Python dated")


def channels(db: Any) -> None:
    """Team chat channels at the dates in talk.py; members joined then, or when they joined Paylark if later."""
    for name, (_maker, _topic, _private, _members, made) in CHANNELS.items():
        at = at_ist(made)
        found = set_at(db, "chat_conversations", "kind = 'channel' AND name = :n", {"n": name}, created_at=at,
                       updated_at=at)  # fmt: skip
        if found:
            db.execute(text(
                "UPDATE chat_members cm SET joined_at = greatest(:at, m.joined_at) FROM chat_conversations c, "
                "memberships m WHERE c.id = cm.conversation_id AND c.organization_id = 42 AND c.kind = 'channel' AND "
                "c.name = :n AND m.user_id = cm.user_id AND m.organization_id = 42 AND cm.joined_at >= :build"
            ), {"at": at, "n": name, "build": BUILD_DAY})  # fmt: skip
    print("Team chat channels dated")


def keep_order(db: Any) -> None:
    """Nothing before its maker joined, and nothing before what it is built on: an object made before its maker's
    join moves to 20-50 minutes after it; then columns, metrics, imports and charts follow their dataset, and each
    board's last change follows the charts on it. Runs on every Paylark row, so it also checks history's rows."""
    tables = db.execute(text(
        "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
        "AND column_name = 'created_by' "
        "INTERSECT SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' AND column_name = "
        "'organization_id' INTERSECT SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
        "AND column_name = 'created_at' INTERSECT SELECT table_name FROM information_schema.columns WHERE "
        "table_schema = 'public' AND column_name = 'id'"
    )).scalars().all()  # fmt: skip
    moved = 0
    for table in sorted(set(tables) - {"audit_log", "sessions"}):
        early = db.execute(text(
            f"SELECT x.id, m.joined_at FROM {table} x JOIN memberships m ON m.user_id = x.created_by AND "
            "m.organization_id = 42 WHERE x.organization_id = 42 AND x.created_at < m.joined_at"
        )).all()  # fmt: skip
        for row_id, joined in early:
            at = joined + timedelta(minutes=rng.randint(20, 50))
            db.execute(text(f"UPDATE {table} SET created_at = :at WHERE id = :id AND organization_id = 42"),
                       {"at": at, "id": row_id})  # fmt: skip
            print(f"  {table} {row_id}: made after its maker joined, {at.astimezone(IST):%Y-%m-%d %H:%M}")
        moved += len(early)
    db.execute(text(
        "UPDATE dataset_columns x SET created_at = d.created_at FROM datasets d WHERE d.id = x.dataset_id AND "
        "x.organization_id = 42 AND x.created_at < d.created_at"
    ))  # fmt: skip
    db.execute(text(
        "UPDATE dataset_metrics x SET created_at = d.created_at FROM datasets d WHERE d.id = x.dataset_id AND "
        "x.organization_id = 42 AND x.created_at < d.created_at"
    ))  # fmt: skip
    db.execute(text(
        "UPDATE dataset_imports x SET created_at = d.created_at + interval '2 minutes', started_at = d.created_at + "
        "interval '2 minutes', finished_at = d.created_at + interval '2 minutes' + (x.finished_at - x.started_at) "
        "FROM datasets d WHERE d.id = x.dataset_id AND x.organization_id = 42 AND x.created_at < d.created_at"
    ))  # fmt: skip
    for chart_id, ready in db.execute(text(
        "SELECT c.id, d.created_at FROM charts c JOIN datasets d ON d.id = c.dataset_id WHERE c.organization_id = 42 "
        "AND c.created_at < d.created_at + interval '10 minutes'"
    )).all():  # fmt: skip
        at = ready + timedelta(minutes=rng.randint(10, 40))
        db.execute(text("UPDATE charts SET created_at = :at WHERE id = :id AND organization_id = 42"),
                   {"at": at, "id": chart_id})  # fmt: skip
        print(f"  chart {chart_id}: made after its dataset, {at.astimezone(IST):%Y-%m-%d %H:%M}")
    for run_id, made in db.execute(text(  # a run on a source before the source was added: a few days after it
        "SELECT q.id, c.created_at FROM query_history q JOIN connections c ON c.id = q.connection_id WHERE "
        "q.organization_id = 42 AND q.created_at < c.created_at"
    )).all():  # fmt: skip
        at = work(made + timedelta(days=rng.randint(1, 6), hours=rng.randint(0, 5)))
        db.execute(text("UPDATE query_history SET created_at = :at, finished_at = :at + (finished_at - created_at) "
                        "WHERE id = :id AND organization_id = 42"), {"at": max(at, made), "id": run_id})  # fmt: skip
        print(f"  run {run_id}: after its source was added, {at:%Y-%m-%d %H:%M}")
    for table in ("datasets", "dataset_columns", "dataset_metrics", "charts", "dashboards", "saved_queries"):
        db.execute(text(f"UPDATE {table} SET updated_at = created_at WHERE organization_id = 42 AND "
                        "updated_at < created_at"))  # fmt: skip
    db.execute(text(
        "UPDATE dashboards b SET updated_at = x.latest FROM (SELECT i.dashboard_id, max(c.created_at) AS latest FROM "
        "dashboard_items i JOIN charts c ON c.id = i.chart_id GROUP BY i.dashboard_id) x WHERE x.dashboard_id = b.id "
        "AND b.organization_id = 42 AND b.updated_at < x.latest"
    ))  # fmt: skip
    print(f"order kept ({moved} rows moved after their maker joined)")


if __name__ == "__main__":
    db = session()
    workspace_and_people(db)
    made = sources_and_data(db)
    charts_and_boards(db, made)
    schedules_and_code(db)
    channels(db)
    keep_order(db)
    if "--dry" in sys.argv:
        db.rollback()
        print("dry run: nothing kept")
    else:
        db.commit()
        print("committed")
    db.close()
