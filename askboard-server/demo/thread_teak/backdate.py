"""Thread & Teak: put what build.py made on the days the story says it was made. Run it last, after history.py
and `build.py offboard`.

build.py makes every source, dataset, chart, board, alert, automation, rule and role through Askboard's own services
in a few minutes, so they all carry today's date. This script moves those dates to the ones in content.py, boards.py,
work.py and team.py (India time), and dates what hangs off them the same way: a dataset's columns and metrics, a
board's versions, a source's connection tests and uploaded files, a role's rights. People get the day they joined
and a last-seen time from their own last activity (chat, SQL editor, board views, Python editor).

It only ever writes Thread & Teak's own rows (the workspace found by its slug), and it leaves alone:

- the audit log (its entries are re-dated by the lead, never here);
- every expiry, token, schedule and next-run column, and every sign-in session;
- Meera Iyer's own sign-in state (last seen, last sign-in): she is the founder's own account;
- the founder's draft of the COD automation (version 4) and its run, and exports (they expire within a day).

Each date is set outright from the plan, so running it again gives the same result.

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/backdate.py
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from boards import BOARDS, CHARTS
from content import DATABASES, DATASETS, DOCUMENTS, UPLOADS
from sqlalchemy import text
from team import ADMIN, INVITES, PEOPLE, SECOND_ADMIN, SLUG, email_of, when
from traces import MEERA_QUERIES, MEERA_SCRIPT
from work import ALERTS, FLOWS, GLOSSARY, IMPORTED, SAVED_QUERIES, SCRIPTS, SHARE_LINKS, TV, VERIFIED

from app.db import new_session

WORKSPACE_MADE = "2025-02-03 10:00"  # Meera opened the workspace five minutes before she joined it
DAILY_SALES = "Daily sales by category"  # the dataset the daily sales automation writes (made by its first run)
FESTIVE_PLAYBOOK = ("big-festive-sale-2026-playbook.md", "2026-09-21 16:00")  # added to the playbooks for the sale
LAST_EDIT = "2026-12-18 16:00"  # boards' later saves are spread up to here
# Access rules by the start of their name: when the rule was set up (a rule on a later dataset waits for it)
RULES = {
    "Category heads see their own categories": "2025-06-02 10:40",
    "Warehouse managers see their own warehouse": "2025-03-10 09:20",
    "Customer contacts": "2025-04-14 09:40",
    "Product cost and margin": "2025-06-02 10:50",
}


class Dates:
    """Writes dates into Thread & Teak's rows only (every UPDATE carries the workspace id)."""

    def __init__(self) -> None:
        self.db = new_session()
        self.org = self.db.execute(text("SELECT id FROM organizations WHERE slug = :s"), {"s": SLUG}).scalar_one()
        self.db.info["organization_id"] = self.org
        self.rng = random.Random(20250203)
        self.counts: dict[str, int] = {}

    def rows(self, sql: str, **params: Any) -> list[Any]:
        return list(self.db.execute(text(sql), {"o": self.org, **params}).all())

    def set(self, table: str, row_id: Any, key: str = "id", **values: Any) -> None:
        """UPDATE one row of this workspace."""
        cols = ", ".join(f"{name} = :{name}" for name in values)
        self.db.execute(text(f"UPDATE {table} SET {cols} WHERE {key} = :row_id AND organization_id = :o"),
                        {"o": self.org, "row_id": row_id, **values})  # fmt: skip
        self.counts[table] = self.counts.get(table, 0) + 1

    def ids_by_name(self, table: str, column: str = "name") -> dict[str, Any]:
        return {
            name: row_id for row_id, name in self.rows(f"SELECT id, {column} FROM {table} WHERE organization_id = :o")
        }


# --- The workspace, its people and roles ------------------------------------------------------------------------------


def people(d: Dates) -> None:
    """Join dates, and a last-seen time from each person's own last activity (never Meera's or Prakash's: they are
    the founder's account and the one the checks sign in with, so theirs are live)."""
    made = when(WORKSPACE_MADE)
    d.db.execute(text("UPDATE organizations SET created_at = :t WHERE id = :o"), {"t": made, "o": d.org})
    users = {
        email: uid
        for uid, email in d.rows(
            "SELECT u.id, u.email FROM users u JOIN memberships m ON m.user_id = u.id WHERE m.organization_id = :o"
        )
    }
    last = dict(d.rows("""
        SELECT who, MAX(at) FROM (
            SELECT author_id AS who, created_at AS at FROM chat_messages
                WHERE organization_id = :o AND COALESCE(source, '') <> 'alert'  -- an alert posts in its owner's name
            UNION ALL SELECT user_id, created_at FROM query_history WHERE organization_id = :o
            UNION ALL SELECT user_id, last_opened_at FROM dashboard_usage_daily
                WHERE organization_id = :o AND day < DATE '2026-12-26'
            UNION ALL SELECT user_id, created_at FROM python_lab_jobs WHERE organization_id = :o AND source = 'lab'
        ) activity WHERE who IS NOT NULL GROUP BY who"""))  # fmt: skip
    for name, (_title, _team, _roles, joined_at, state) in PEOPLE.items():
        uid = users[email_of(name)]
        joined = when(joined_at)
        d.db.execute(text("UPDATE users SET created_at = :t, updated_at = :t WHERE id = :u"),
                     {"t": joined - timedelta(minutes=4), "u": uid})  # fmt: skip
        membership = d.rows("SELECT id FROM memberships WHERE organization_id = :o AND user_id = :u", u=uid)[0][0]
        d.set("memberships", membership, joined_at=joined, created_at=joined - timedelta(minutes=1))
        d.set("membership_roles", membership, key="membership_id", created_at=joined)
        # build.py offboard switches Gautam's sign-in off and removes Shreya today: those happened on their days
        if state and state[0] == "signin_off":
            d.db.execute(text("UPDATE memberships SET deactivated_at = :t WHERE id = :m AND deactivated_at IS NOT "
                              "NULL"),
                         {"t": when(state[1]), "m": membership})  # fmt: skip
        elif state and state[0] == "removed":
            d.db.execute(text("UPDATE memberships SET removed_at = :t WHERE id = :m AND removed_at IS NOT NULL"),
                         {"t": when(state[1]), "m": membership})  # fmt: skip
        if name in (ADMIN, SECOND_ADMIN):
            continue
        seen = last.get(uid, joined + timedelta(hours=2))
        if state:
            seen = min(seen, when(state[1]))  # nothing after they left
        signed_in = max(joined, seen - timedelta(minutes=d.rng.randint(40, 300)))
        d.set("memberships", membership, last_seen_at=seen)
        d.db.execute(text("UPDATE users SET last_login_at = :t WHERE id = :u"), {"t": signed_in, "u": uid})
    # Two invitations still waiting: sent on their day and sent again today (the expiry follows the last send)
    for email, (_role, sent, _why) in INVITES.items():
        d.db.execute(text("UPDATE invitations SET created_at = :t, send_count = GREATEST(send_count, 2) "
                          "WHERE organization_id = :o AND email = :e AND status = 'pending'"),
                     {"t": when(sent), "o": d.org, "e": email})  # fmt: skip


def roles(d: Dates) -> None:
    """Askboard's own roles came with the workspace; each team role was made the working day before its first
    member joined, with its rights."""
    made = when(WORKSPACE_MADE)
    joined = {email_of(name): when(spec[3]) for name, spec in PEOPLE.items()}
    for role_id, is_system, emails in d.rows("""
        SELECT r.id, r.is_system, ARRAY_REMOVE(ARRAY_AGG(u.email::text), NULL) FROM roles r
        LEFT JOIN membership_roles mr ON mr.role_id = r.id
        LEFT JOIN memberships m ON m.id = mr.membership_id LEFT JOIN users u ON u.id = m.user_id
        WHERE r.organization_id = :o GROUP BY r.id, r.is_system"""):  # fmt: skip
        if is_system or not emails:
            at = made
        else:
            first = min(joined[e] for e in emails if e in joined)
            day = first.date() - timedelta(days=1)
            while day.weekday() > 4:
                day -= timedelta(days=1)
            at = first.replace(year=day.year, month=day.month, day=day.day, hour=16, minute=30)
        d.set("roles", role_id, created_at=at, updated_at=at)
        d.db.execute(text("UPDATE role_permissions SET created_at = :t WHERE role_id = :r AND organization_id = :o"),
                     {"t": at, "r": role_id, "o": d.org})  # fmt: skip
    d.db.execute(text("UPDATE python_lab_environments SET created_at = :t, updated_at = :t "
                      "WHERE organization_id = :o AND is_default"),
                 {"t": made + timedelta(minutes=1), "o": d.org})  # fmt: skip


# --- Sources, documents, datasets and rules ---------------------------------------------------------------------------


def sources(d: Dates) -> dict[str, datetime]:
    """Each source on its day, with the connection test that came before saving it (a form test) or right after
    (an upload), its uploaded files, and its Data glossary page."""
    plan = {name: when(spec[1]) for name, spec in {**DATABASES, **UPLOADS}.items()}
    ids = d.ids_by_name("connections")
    made_today = sorted((row[1], row[0]) for row in d.rows(
        "SELECT id, created_at FROM connections WHERE organization_id = :o"))  # fmt: skip
    for name, at in plan.items():
        d.set("connections", ids[name], created_at=at, updated_at=at)
        for test_id, _ in d.rows("SELECT id, created_at FROM connection_tests WHERE connection_id = :c", c=ids[name]):
            d.set("connection_tests", test_id, created_at=at + timedelta(seconds=35))
        # uploaded files (the app analytics copy's files are rewritten by every hourly sync, so they stay)
        if name in UPLOADS:
            for file_id, _ in d.rows("SELECT id, created_at FROM connection_files WHERE connection_id = :c",
                                     c=ids[name]):  # fmt: skip
                d.set("connection_files", file_id, created_at=at)
    # a database's test runs on the form before it is saved, so it has no source yet: match it by time
    for test_id, tested in d.rows("SELECT id, created_at FROM connection_tests WHERE organization_id = :o "
                                  "AND connection_id IS NULL"):  # fmt: skip
        saved = next((cid for created, cid in made_today if timedelta(0) <= created - tested < timedelta(seconds=5)),
                     None)  # fmt: skip
        name = next((n for n, i in ids.items() if i == saved), None)
        if name in plan:
            d.set("connection_tests", test_id, created_at=plan[name] - timedelta(seconds=50))
    # the Data glossary: one page per table, written when the source's glossary was
    for source, (_who, stamp, _schema, _tables) in GLOSSARY.items():
        at = when(stamp)
        d.db.execute(text("UPDATE data_context_tables SET created_at = :t, updated_at = :t, "
                          "columns_read_at = LEAST(columns_read_at, :t) WHERE connection_id = :c AND organization_id "
                          "= :o"),
                     {"t": at, "c": ids[source], "o": d.org})  # fmt: skip
    # the playbooks: the collection and its first two files, then the festive playbook before the sale
    made = when(DOCUMENTS[1])
    d.db.execute(text("UPDATE document_collections SET created_at = :t, updated_at = :t WHERE organization_id = :o"),
                 {"t": made, "o": d.org})  # fmt: skip
    for n, (file_id, file_name) in enumerate(d.rows("SELECT id, file_name FROM document_files WHERE organization_id = "
                                                    ":o "
                                                    "ORDER BY id")):  # fmt: skip
        at = when(FESTIVE_PLAYBOOK[1]) if file_name == FESTIVE_PLAYBOOK[0] else made + timedelta(minutes=2 + n)
        d.set("document_files", file_id, created_at=at, indexed_at=at + timedelta(seconds=25))
    return plan


def datasets(d: Dates) -> dict[str, datetime]:
    """Each dataset on its day with its columns and metrics. A dataset switched to a daily copy was last changed
    then; the daily sales dataset was made by its automation's first run."""
    plan = {name: when(spec[1]) for name, spec in DATASETS.items()}
    plan[DAILY_SALES] = when(FLOWS["Daily sales by category, every morning"][1]) + timedelta(minutes=6)
    for name, dataset_id in d.ids_by_name("datasets").items():
        if name not in plan:
            print("left as it is (not in content.py):", name)
            continue
        at = plan[name]
        changed = when(IMPORTED[name][2]) if name in IMPORTED else at + timedelta(minutes=12)
        d.set("datasets", dataset_id, created_at=at, updated_at=changed)
        for table in ("dataset_columns", "dataset_metrics"):
            d.db.execute(text(f"UPDATE {table} SET created_at = :t, updated_at = :t "
                              "WHERE dataset_id = :d AND organization_id = :o"),
                         {"t": at, "d": dataset_id, "o": d.org})  # fmt: skip
    return plan


def rules(d: Dates, dataset_dates: dict[str, datetime]) -> None:
    by_id = {dataset_id: name for name, dataset_id in d.ids_by_name("datasets").items()}
    for rule_id, name, dataset_id in d.rows("SELECT id, name, dataset_id FROM security_policies "
                                            "WHERE organization_id = :o"):  # fmt: skip
        base = next((when(stamp) for start, stamp in RULES.items() if name.startswith(start)), None)
        if base is None:
            print("rule left as it is:", name)
            continue
        dataset = dataset_dates.get(by_id.get(dataset_id, ""))
        at = max(base, dataset + timedelta(minutes=15)) if dataset else base
        d.set("security_policies", rule_id, created_at=at, updated_at=at)


# --- Charts and boards ------------------------------------------------------------------------------------------------


def charts(d: Dates) -> dict[str, datetime]:
    """Each chart on its day. A chart named for 2026 but made in 2025 was renamed in the first week of January."""
    plan = {name: when(spec[1]) for name, spec in CHARTS.items()}
    renamed = when("2026-01-05 10:00")
    for n, (name, chart_id) in enumerate(sorted(d.ids_by_name("charts").items())):
        if name not in plan:
            continue  # the charts Ask AI built keep their own dates
        at = plan[name]
        changed = renamed + timedelta(minutes=6 * n) if "2026" in name and at < renamed else at + timedelta(minutes=20)
        d.set("charts", chart_id, created_at=at, updated_at=changed)
    return plan


def boards(d: Dates, chart_dates: dict[str, datetime]) -> None:
    """Each board on its day: made, then published with its first tiles; every later save is spread out, first on
    the days charts were added to it, then evenly up to mid-December. A save by no one (Askboard taking out a
    deleted chart) goes in two days after the first publish."""
    ids = d.ids_by_name("dashboards")
    for name, spec in BOARDS.items():
        board_id = ids[name]
        made = when(spec["when"])
        versions = d.rows("SELECT id, version, created_by FROM dashboard_versions WHERE dashboard_id = :b "
                          "ORDER BY version", b=board_id)  # fmt: skip
        added = sorted({chart_dates[tile[1]] + timedelta(minutes=12) for tile in spec["tiles"]
                        if tile[0] == "chart" and chart_dates.get(tile[1], made) > made})  # fmt: skip
        added += [when(stamp) for _who, stamp in spec.get("editors", [])]
        later = [v for v in versions[2:] if v[2] is not None]
        system = [v for v in versions[2:] if v[2] is None]
        end = when("2026-11-06 21:00") if made > when("2026-10-01 00:00") else when(LAST_EDIT)
        stamps = sorted(set(added))[-len(later) :] if later else []
        missing = len(later) - len(stamps)
        if missing > 0:
            start = made + timedelta(days=1 if made > when("2026-10-01 00:00") else 21)
            step = (end - start) / (missing + 1)
            stamps += [
                (start + step * (i + 1)).replace(hour=11 + i % 6, minute=5 * (i % 12), second=0, microsecond=0)
                for i in range(missing)
            ]
        stamps = sorted(stamps)
        dates = {versions[0][0]: made - timedelta(minutes=40), versions[1][0]: made}
        dates.update({v[0]: at for v, at in zip(later, stamps, strict=True)})
        dates.update({v[0]: made + timedelta(days=2, hours=-13) for v in system})
        for version_id, at in dates.items():
            d.set("dashboard_versions", version_id, created_at=at)
        d.set("dashboards", board_id, created_at=made - timedelta(minutes=40), updated_at=max(dates.values()))


# --- Alerts, automations and the rest of build.py's work --------------------------------------------------------------


def alerts(d: Dates) -> None:
    """Each alert and digest on its day; the war room digest last changed when it was paused. The send-now
    deliveries build.py made go on their days in the "send" lists, a few minutes after the hour, and each alert's
    last run follows its newest delivery."""
    ids = d.ids_by_name("alerts")
    for name, spec in ALERTS.items():
        at = when(spec["made"])
        d.set("alerts", ids[name], created_at=at, updated_at=when(spec.get("paused", spec["made"])))
        sends = [when(s) + timedelta(minutes=7) for s in spec["send"]]
        rows = d.rows("SELECT id, finished_at - started_at FROM alert_deliveries WHERE alert_id = :a "
                      "AND trigger = 'send_now' ORDER BY started_at", a=ids[name])  # fmt: skip
        for (delivery_id, took), start in zip(rows, sends, strict=False):
            d.set("alert_deliveries", delivery_id, started_at=start, finished_at=start + (took or timedelta(0)))
        newest = d.rows("SELECT started_at, status FROM alert_deliveries WHERE alert_id = :a "
                        "ORDER BY started_at DESC LIMIT 1", a=ids[name])  # fmt: skip
        fired = d.rows("SELECT MAX(started_at) FROM alert_deliveries WHERE alert_id = :a AND status = 'sent'",
                       a=ids[name])[0][0]  # fmt: skip
        if newest:
            d.set("alerts", ids[name], last_run_at=newest[0][0], last_status=newest[0][1], last_triggered_at=fired)


def automations(d: Dates) -> None:
    """Each automation on its day, published a few minutes later. The COD automation took three versions on
    10 November; its fourth, a draft, is the founder's own and stays as it is, as does its last-changed time."""
    ids = d.ids_by_name("workflows")
    founder = d.rows("SELECT id FROM users WHERE email = :e", e=email_of(ADMIN))[0][0]
    for name, (_who, stamp, *_rest) in FLOWS.items():
        made = when(stamp)
        flow = ids[name]
        cod = name.startswith("COD orders")
        steps = [made, made + timedelta(minutes=38), made + timedelta(minutes=90)] if cod else [made]
        for (version_id, number, by), at in zip(d.rows("SELECT id, version, created_by FROM workflow_versions "
                                                       "WHERE workflow_id = :w ORDER BY version", w=flow), steps,
                                                strict=False):  # fmt: skip
            if number <= len(steps) and by != founder:
                d.set("workflow_versions", version_id, created_at=at)
        published = steps[-1] + timedelta(minutes=2)
        if cod:
            d.set("workflows", flow, created_at=made, published_at=published)
        else:
            d.set("workflows", flow, created_at=made, updated_at=published, published_at=published)


def library(d: Dates) -> None:
    """Saved queries, Python editor scripts and verified answers on their days. Meera's own were dated as she
    made them (history.py meera)."""
    ids = d.ids_by_name("saved_queries")
    for name, (_who, stamp, _source, _sql) in SAVED_QUERIES.items():
        if name in ids and name not in MEERA_QUERIES:
            d.set("saved_queries", ids[name], created_at=when(stamp), updated_at=when(stamp))
    ids = d.ids_by_name("python_lab_scripts")
    for name, spec in SCRIPTS.items():
        if name in ids and name != MEERA_SCRIPT["name"]:
            at = when(spec[1])
            d.set("python_lab_scripts", ids[name], created_at=at, updated_at=at)
            d.db.execute(text("UPDATE python_lab_script_versions SET created_at = :t "
                              "WHERE script_id = :s AND organization_id = :o"),
                         {"t": at, "s": ids[name], "o": d.org})  # fmt: skip
    ids = d.ids_by_name("verified_answers", "question")
    for question, _who, stamp, *_rest in VERIFIED:
        at = when(stamp)
        d.set("verified_answers", ids[question], created_at=at, updated_at=at, verified_at=at + timedelta(minutes=3))


def sharing(d: Dates) -> None:
    ids = d.ids_by_name("share_links")
    for _board, _kind, name, _who, stamp, _role, _origins in SHARE_LINKS:
        d.set("share_links", ids[name], created_at=when(stamp), updated_at=when(stamp))
    screen = d.ids_by_name("tv_screens")[TV[0]]
    d.set("tv_screens", screen, created_at=when(TV[3]), updated_at=when(TV[3]))


def main() -> None:
    d = Dates()
    try:
        people(d)
        roles(d)
        sources(d)
        dataset_dates = datasets(d)
        rules(d, dataset_dates)
        boards(d, charts(d))
        alerts(d)
        automations(d)
        library(d)
        sharing(d)
        d.db.commit()
        print("dated:", ", ".join(f"{table} {n}" for table, n in sorted(d.counts.items())))
    finally:
        d.db.rollback()
        d.db.close()


if __name__ == "__main__":
    main()
