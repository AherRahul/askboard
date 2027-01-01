"""Quillstack's objects get the dates they were really made (sample data, local only).

build.py makes Quillstack in one afternoon, so every source, dataset, chart, board, alert, automation, role and
member row says "26 December 2026". history.py writes the activity on its real days; this script moves the things
that activity is about to the days the story (and the Team chat) says they were made, between 13 January 2025 and
December 2026, in Asia/Kolkata office hours on weekdays.

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api sh -c \
        "cd /code/demo/quillstack && python backdate.py [--dry]"

Run it after history.py. It sets fixed values worked out from the constants below and a fixed seed, so running it
again changes nothing. --dry prints every change and anything out of order (a chart older than its dataset, a thing
made before its maker joined), then rolls back.

Rules kept: only rows of organization 43 (and the Quillstack people's own user rows); only display dates
(created, updated, joined, last seen, verified, published); never audit_log, sessions, the subscription, or any
expiry, token or next-run column. The order of things stays as it was: a version is never older than the one before
it, nothing is older than what it is made from.
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import new_session

sys.path.insert(0, str(Path(__file__).resolve().parent))
from company import ADMIN, ADMIN_JOINED, INVITES, ORG_ID, TEAM, email_of

TZ = ZoneInfo("Asia/Kolkata")
SEED = 4345
BUILD_DAY = datetime(2026, 12, 26, tzinfo=TZ)  # rows still dated on or after this were made by build.py
EDIT_UNTIL = "2026-12-18 18:00"  # later edits stop before the Christmas week

# Sana signs up, which makes the workspace; she joins it two minutes later (ADMIN_JOINED).
SIGNED_UP = "2025-01-13 09:36"
WORKSPACE_MADE = "2025-01-13 09:38"

# Sources: (made, last changed). Billing and CRM by Sana; the Mongo copy on 22 January (chat, 15:30); the helpdesk
# export the day Jaya and Karthik joined; NPS before Customer health; FY27 plan the day Pooja asked for it (chat).
CONNECTIONS = {
    "Quillstack Billing": ("2025-01-13 09:52", "2025-01-13 09:52"),
    "Quillstack CRM": ("2025-01-15 16:25", "2025-01-15 16:31"),
    "Product usage": ("2025-01-22 15:05", "2025-01-22 15:12"),
    "Helpdesk tickets": ("2025-04-21 11:20", "2025-04-21 11:20"),
    "NPS survey responses": ("2025-04-02 15:10", "2025-04-02 15:10"),
    "FY27 plan": ("2026-04-06 10:52", "2026-04-06 10:52"),
    "Marketing attribution": ("2025-09-04 15:20", "2025-09-04 15:26"),
}

# Datasets: made after their source and before the first chart or board that uses them.
DATASETS = {
    "Accounts": "2025-01-14 15:30",
    "MRR by account and month": "2025-01-21 11:40",
    "Monthly SaaS summary": "2025-01-21 12:15",
    "MRR movements": "2025-01-22 10:30",
    "Revenue retention": "2025-01-23 14:20",
    "Product usage by account": "2025-01-23 11:30",
    "Subscriptions": "2025-01-29 16:05",
    "Invoices and collections": "2025-02-11 15:20",
    "Payment attempts": "2025-02-11 16:05",
    "Sales pipeline": "2025-03-04 15:00",
    "Sales activities": "2025-03-05 12:10",
    "Leads": "2025-03-05 15:30",
    "Quota attainment": "2025-03-06 11:20",
    "NPS responses": "2025-04-03 11:50",
    "Customer health": "2025-04-08 14:40",
    "Support tickets": "2025-04-21 12:30",
    "Daily product activity": "2025-07-17 14:30",
    "Feature events": "2025-07-18 11:15",
    "Campaign performance": "2025-09-04 15:45",
    "FY27 budget vs actual": "2026-04-06 11:38",
}

# Each board's versions, oldest first: made, first published (a few minutes before the chat says it is live), then
# the later saves. The last one is the board's "last changed".
VERSIONS = {
    "SaaS metrics": ["2025-01-24 16:30", "2025-01-24 17:05", "2025-06-30 11:20", "2026-03-02 15:40",
                     "2026-11-03 10:15"],
    "Finance and billing": ["2025-02-12 16:50", "2025-02-12 17:25", "2025-07-01 10:40", "2026-01-14 15:14",
                            "2026-04-06 12:50"],
    "Sales pipeline and forecast": ["2025-03-06 15:50", "2025-03-06 16:25", "2025-06-02 10:05", "2025-10-01 11:30",
                                    "2026-01-08 12:10"],
    "Customer health": ["2025-04-09 14:50", "2025-04-09 15:25", "2025-04-09 16:03", "2025-11-12 11:00",
                        "2026-02-16 10:30"],
    "Support desk": ["2025-04-23 14:20", "2025-04-23 14:55", "2025-08-21 11:10", "2025-10-07 15:00",
                     "2026-08-24 12:30"],
    "Board meeting deck": ["2025-06-10 16:20", "2025-06-10 16:55", "2025-09-15 11:00", "2025-12-15 17:30",
                           "2026-12-14 16:45"],
    "Product usage and adoption": ["2025-07-21 15:20", "2025-07-21 15:55", "2025-11-18 10:45", "2026-02-11 09:50",
                                   "2026-06-08 14:30"],
    "Marketing funnel": ["2025-09-08 16:20", "2025-09-08 16:55", "2026-01-06 11:30", "2026-05-11 15:10",
                         "2026-10-12 12:00"],
}  # fmt: skip

# Charts made on a day of their own. Every other chart is made just before the first board it sits on.
CHART_MADE = {
    "Logo churn rate, month by month": "2025-02-04 10:05",  # chat: "Done, it's on SaaS metrics" (10:20)
    "Revenue retention by plan": "2025-05-06 15:00",
    "Open tickets": "2025-04-21 13:30",  # the #support alert and digest post from 22 April
    "Average CSAT this month": "2025-04-21 13:50",
    "Tickets by category": "2025-04-21 14:10",
    "Agents, last 90 days": "2025-04-21 14:40",
    "Tickets per day, July to September 2026": "2025-04-21 15:05",
    "Accounts to call this week": "2025-04-09 16:00",  # chat: "Added Accounts to call this week" (16:05)
    "Accounts using Auto-reminders 2.0": "2025-11-18 10:30",  # the beta with 40 accounts
    "Leads by source, month by month": "2025-09-08 15:40",
    "Lead funnel, 2026": "2025-09-08 15:30",  # Ishita's, so with her Marketing funnel board, not the deck
    "What-if: ARR in December 2026": "2026-02-24 15:30",  # before the April price rise
    "What-if: ARR by plan": "2026-02-24 15:40",
    "ARPA by plan, March against April 2026": "2026-05-04 10:15",  # chat 4 May: ARPA up from $217 to $233
    "Failed payment rate, last 30 days": "2026-01-14 15:05",  # Abhay's own chart (chat 15:10)
    "FY27 spend against budget": "2026-04-06 12:30",
    "Over or under budget by cost head": "2026-04-06 12:40",
    "Weighted pipeline": "2026-01-08 11:50",
    "Win rate, 2026": "2026-01-08 11:55",
    "Average health score": "2026-02-16 10:05",
    "MRR at risk": "2026-02-16 10:10",
    "Replies past the SLA this month": "2026-08-24 12:10",
    "Minutes to first reply this month": "2026-08-24 12:15",
}
# Charts last changed on a known day: renamed for a new period, or changed in a board's last save.
CHART_EDITED = {
    "How MRR moved in 2026": "2026-01-05 11:20",
    "Churn with and without Auto-reminders 2.0": "2026-03-02 15:30",
    "Won ARR against quota, Oct-Dec 2026": "2026-10-01 10:20",
    "Tickets per day, July to September 2026": "2026-10-01 11:05",
    "Lead funnel, 2026": "2026-01-06 11:20",
    "Accounts at risk": "2026-02-16 10:25",
    "Accounts to call this week": "2026-02-16 10:26",
    "Accounts using Auto-reminders 2.0": "2026-06-08 14:25",
    "Failed payment rate, day by day": "2026-04-06 12:45",
}

# Alerts and digests: (made, last changed or None).
ALERTS = {
    "Monday SaaS metrics": ("2025-02-07 16:30", None),
    "Daily collections list": ("2025-02-13 10:20", None),  # chat 12 Feb: "I'll set up a digest"
    "Logo churn above 2.5% in a month": ("2025-02-18 16:10", None),
    "Weekly pipeline review": ("2025-03-07 12:15", None),
    "India West open pipeline below $400k": ("2025-03-12 10:30", None),
    "More than 15 of my accounts at risk": ("2025-04-10 11:20", None),
    "Open tickets above 60": ("2025-04-21 16:30", None),  # first post 22 April 10:02
    "Support numbers for the morning huddle": ("2025-04-21 16:40", "2026-03-02 09:50"),  # every morning from 2 March
    "Failed payments above 12% on a day": ("2026-01-14 11:30", "2026-01-14 15:12"),  # 8% at first, then 12%
}

# Automations: (made, published). Failed payments to collections has a second version a few minutes later.
AUTOMATIONS = {
    "Weekly pipeline snapshot": ("2025-03-12 16:45", "2025-03-12 16:52"),
    "Accounts at risk for CSMs, every morning": ("2025-04-10 12:30", "2025-04-10 12:41"),
    "Failed payments to collections, every morning": ("2026-01-19 15:20", "2026-01-19 15:45"),
}
AUTOMATION_V2 = "2026-01-19 15:44"

# Query library: the build's saved queries (Sana's own two are dated by history.py).
SAVED_QUERIES = {
    "ARR by plan at each month end": "2025-01-23 11:30",
    "Product usage copy: accounts per month": "2025-01-23 16:00",
    "Open and overdue invoices by territory": "2025-02-17 14:40",
    "Win rate by territory and quarter": "2025-04-02 15:00",
    "Feature use, last 30 days": "2025-07-24 14:50",
    "Leads per week around Diwali": "2025-11-03 11:10",
    "Campaign spend by channel, 2026": "2026-01-07 12:30",
    "Invoices unpaid 30 days after the due date": "2026-01-20 11:45",
    "Charges recovered by retries, by month": "2026-02-03 15:10",
    "Auto-reminders 2.0 adoption by plan": "2026-02-17 10:35",
    "Accounts that cancelled after the April price change": "2026-05-04 10:55",
    "FY27 spend against budget by department": "2026-05-06 15:20",
    "Failed payments by method, August 2026": "2026-08-21 11:20",
    "Tickets on the outage days": "2026-08-21 12:05",
}

# Verified answers: question start -> (asked and saved, verified by Sana).
VERIFIED = {
    "What is our win rate this year": ("2026-03-11 14:00", "2026-03-11 16:30"),
    "What was ARR at the end of November 2026": ("2026-12-02 11:10", "2026-12-02 15:40"),
    "What was net revenue retention on Scale": ("2026-12-03 10:40", "2026-12-03 12:20"),
    "How many paying accounts use Auto-reminders": ("2026-12-07 10:20", "2026-12-07 12:05"),
    "How much do customers owe us": ("2026-12-24 15:30", "2026-12-24 16:10"),
}

# Access rules, each before the first person it is meant for joined.
POLICIES = {
    "Accounts: no customer contact details": "2025-01-27 10:30",
    "Sales pipeline: no customer contact details": "2025-03-06 14:40",
    "Sales pipeline: own deals": "2025-03-06 14:30",
    "Sales activities: own activities": "2025-03-06 14:33",
    "Quota attainment: own quota": "2025-03-06 14:36",
    "Sales pipeline: own territory": "2025-03-06 14:45",
    "Sales activities: own territory": "2025-03-06 14:48",
    "Quota attainment: own territory": "2025-03-06 14:51",
    "Leads: own territory": "2025-03-06 14:55",
    "Leads: no customer contact details": "2025-03-06 15:00",
    "Sales pipeline: no discounts for account executives": "2025-03-07 12:00",  # chat 10 March: "the discount rule"
    "Customer health: no customer contact details": "2025-04-08 15:00",
    "Customer health: own book": "2025-04-09 13:40",
    "Accounts: own book": "2025-04-09 13:44",
    "MRR by account and month: own book": "2025-04-09 13:48",
    "MRR movements: own book": "2025-04-09 13:52",
    "Subscriptions: own book": "2025-04-09 13:56",
    "Invoices and collections: own book": "2025-04-09 14:00",
    "Payment attempts: own book": "2025-04-09 14:05",
    "Product usage by account: own book": "2025-04-09 14:15",
}

# Roles: each custom role made by Sana shortly before its first person joined.
ROLES = {
    "RevOps & Data Engineering": "2025-01-14 09:55",
    "Leadership": "2025-01-27 10:50",
    "Finance": "2025-02-10 14:10",
    "Sales Manager": "2025-03-04 16:20",
    "Account Executive": "2025-03-04 16:35",
    "Customer Success Manager": "2025-04-07 09:50",
    "Support": "2025-04-21 09:10",
    "Product": "2025-07-14 11:40",
    "Marketing": "2025-09-01 10:20",
}

# Data glossary: when each table was first described, by the source.
GLOSSARY_MADE = {
    "Quillstack Billing": "2025-01-16 14:00",
    "Quillstack CRM": "2025-01-28 15:00",
    "Product usage": "2025-01-23 10:30",
    "Helpdesk tickets": "2025-04-22 11:00",
    "NPS survey responses": "2025-04-03 12:10",
    "Marketing attribution": "2025-09-05 11:00",
    "FY27 plan": "2026-04-06 11:50",
}

# Playbooks Sana added for Ask AI to read.
DOCUMENTS = {
    "revenue-metrics-definitions.md": "2025-02-20 10:34",
    "dunning-and-collections-policy.md": "2025-02-20 10:37",
    "customer-health-playbook.md": "2025-04-08 17:05",  # chat 9 April: "The playbook says call every At risk account"
}
DOCUMENTS_MADE = "2025-02-20 10:30"

# Python editor: the build's three scripts (Sana's two are dated by history.py), before their first runs.
SCRIPTS = {
    "Auto-reminders 2.0: before and after": "2026-03-16 14:20",
    "Collections forecast": "2026-09-14 11:30",
    "What makes an account cancel": "2026-10-05 16:40",  # chat 5 October: "Python editor, logistic regression"
}

# Workspace settings by key: (when, set by).
SETTINGS = {
    "chat_setup_done": "2025-01-13 09:58",
    "chat_default_channels": "2025-01-13 09:58",
    "query_history_retention_days": "2025-01-14 11:30",
    "audit_log_retention_days": "2025-01-14 11:30",
    "report_footer_text": "2025-02-07 16:25",
}
PREFERENCES_SET = "2025-01-13 09:50"
CHAT_KEY_MADE = "2025-01-13 09:58"


def ist(stamp: str) -> datetime:
    """'YYYY-MM-DD HH:MM' in Asia/Kolkata."""
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


def office(rng: random.Random, start: datetime, end: datetime) -> datetime:
    """A weekday moment in office hours (10:00-18:00 Asia/Kolkata) between start and end, else start."""
    days = (end.astimezone(TZ).date() - start.astimezone(TZ).date()).days
    for _ in range(60):
        day = start.astimezone(TZ).date() + timedelta(days=rng.randint(0, max(days, 0)))
        if day.weekday() < 5:
            moment = datetime(day.year, day.month, day.day, rng.randint(10, 17), rng.randrange(60), tzinfo=TZ)
            if start <= moment <= end:
                return moment
    return start


def edited(rng: random.Random, made: datetime, share: float = 0.5) -> datetime:
    """When a thing was last changed: about half are changed again on a later working day, the rest never."""
    if rng.random() >= share:
        return made
    return office(rng, made + timedelta(days=2), ist(EDIT_UNTIL))


class Backdate:
    """One session; every UPDATE is limited to organization 43 and is printed in --dry runs."""

    def __init__(self, dry: bool) -> None:
        self.db: Session = new_session()
        self.db.info["organization_id"] = ORG_ID
        self.dry = dry
        self.rng = random.Random(SEED)
        self.changed = 0
        self.problems: list[str] = []

    def rows(self, sql: str, **params: Any) -> list[Any]:
        return list(self.db.execute(text(sql), {"org": ORG_ID, **params}).mappings())

    def set(self, table: str, sets: dict[str, datetime], where: str, label: str, **params: Any) -> None:
        """UPDATE table SET <sets> WHERE <where> AND organization_id = 43."""
        assignments = ", ".join(f"{col} = :set_{col}" for col in sets)
        values = {f"set_{col}": when for col, when in sets.items()}
        org = "id = :org" if table == "organizations" else "organization_id = :org"
        result = self.db.execute(
            text(f"UPDATE {table} SET {assignments} WHERE {where} AND {org}"), {"org": ORG_ID, **values, **params}
        )
        self.changed += result.rowcount  # type: ignore[attr-defined]
        if self.dry:
            shown = ", ".join(f"{col}={when.astimezone(TZ):%Y-%m-%d %H:%M}" for col, when in sets.items())
            print(f"  {table:<28} {label[:48]:<48} {shown}  ({result.rowcount})")  # type: ignore[attr-defined]

    def check(self, ok: bool, problem: str) -> None:
        if not ok:
            self.problems.append(problem)


# --- People ----------------------------------------------------------------------------------------------------------


def people(b: Backdate) -> dict[int, datetime]:
    """The workspace, everyone's account and membership, their roles and the two pending invitations."""
    joined_at = {email_of(name): ist(when) for name, *_, when in TEAM}
    joined_at[email_of(ADMIN)] = ist(ADMIN_JOINED)
    members = b.rows(
        "SELECT m.id, m.user_id, u.email, m.last_seen_at, m.removed_at, m.deactivated_at, u.last_login_at "
        "FROM memberships m JOIN users u ON u.id = m.user_id WHERE m.organization_id = :org"
    )
    b.set("organizations", {"created_at": ist(WORKSPACE_MADE), "updated_at": ist(WORKSPACE_MADE)}, "TRUE", "Quillstack")
    joined: dict[int, datetime] = {}
    for m in members:
        when = joined_at[m["email"]]
        joined[m["user_id"]] = when
        made = ist(SIGNED_UP) if m["email"] == email_of(ADMIN) else when - timedelta(minutes=3)
        b.set("memberships", {"joined_at": when, "created_at": when}, "id = :i", m["email"], i=m["id"])
        b.set("membership_roles", {"created_at": when}, "membership_id = :i", m["email"], i=m["id"])
        b.set("user_profiles", {"updated_at": when}, "user_id = :u", m["email"], u=m["user_id"])
        # Users have no workspace column: the row is changed only for Quillstack's own people.
        b.db.execute(
            text(
                "UPDATE users SET created_at = :c, updated_at = GREATEST(updated_at, :c) WHERE id = :u "
                "AND email LIKE '%@quillstack.example'"
            ),
            {"c": made, "u": m["user_id"]},
        )
        if m["last_seen_at"] is None:
            # Never signed in during the build: last seen is their own last activity (board views, chat, SQL),
            # and for the two who left, no later than their last day.
            last = b.db.execute(
                text(
                    "SELECT GREATEST((SELECT max(last_opened_at) FROM dashboard_usage_daily WHERE user_id = :u "
                    "AND organization_id = :org), (SELECT max(created_at) FROM chat_messages WHERE author_id = :u "
                    "AND organization_id = :org), (SELECT max(created_at) FROM query_history WHERE user_id = :u "
                    "AND organization_id = :org))"
                ),
                {"u": m["user_id"], "org": ORG_ID},
            ).scalar()
            gone = m["removed_at"] or m["deactivated_at"]
            if gone is not None:
                last = min(last or gone, gone - timedelta(minutes=35))
            if last is not None:
                login = (
                    max(last.astimezone(TZ).replace(hour=9, minute=20), when)
                    if last.astimezone(TZ).hour >= 10
                    else last - timedelta(minutes=5)
                )
                b.set("memberships", {"last_seen_at": last}, "id = :i", m["email"] + " last seen", i=m["id"])
                b.db.execute(
                    text(
                        "UPDATE users SET last_login_at = :l, updated_at = GREATEST(:l, created_at) "
                        "WHERE id = :u AND email LIKE '%@quillstack.example'"
                    ),
                    {"l": login, "u": m["user_id"]},
                )
    for role, when in ROLES.items():
        b.set("roles", {"created_at": ist(when), "updated_at": ist(when)}, "name = :n", role, n=role)
    b.set("roles", {"created_at": ist(WORKSPACE_MADE), "updated_at": ist(WORKSPACE_MADE)}, "is_system", "system roles")
    b.db.execute(
        text(
            "UPDATE role_permissions rp SET created_at = r.created_at FROM roles r WHERE r.id = rp.role_id "
            "AND rp.organization_id = :org AND r.organization_id = :org"
        ),
        {"org": ORG_ID},
    )
    for email, _, sent in INVITES:
        b.set(
            "invitations",
            {"created_at": ist(sent), "last_sent_at": ist(sent)},
            "email = :e AND status = 'pending'",
            email,
            e=email,
        )
    # Each person joins after their role was made.
    roles = {
        r["email"]: r["made"]
        for r in b.rows(
            "SELECT u.email, min(r.created_at) AS made FROM membership_roles mr "
            "JOIN memberships m ON m.id = mr.membership_id JOIN users u ON u.id = m.user_id "
            "JOIN roles r ON r.id = mr.role_id WHERE mr.organization_id = :org "
            "GROUP BY u.email"
        )
    }
    for email, made in roles.items():
        b.check(made <= joined_at[email], f"{email} joins before their role exists")
    return joined


# --- Sources, datasets, glossary -------------------------------------------------------------------------------------


def sources(b: Backdate, joined: dict[int, datetime]) -> dict[int, datetime]:
    """Sources, their files and secrets, datasets with columns and metrics, and the Data glossary."""
    made_at: dict[int, datetime] = {}
    for c in b.rows("SELECT id, name, created_by FROM connections WHERE organization_id = :org ORDER BY id"):
        made, changed = (ist(s) for s in CONNECTIONS[c["name"]])
        made_at[c["id"]] = made
        b.check(made >= joined[c["created_by"]], f"source {c['name']} made before its maker joined")
        b.set("connections", {"created_at": made, "updated_at": changed}, "id = :i", c["name"], i=c["id"])
        b.set("connection_secrets", {"updated_at": made}, "connection_id = :i", c["name"], i=c["id"])
        if c["name"] == "Product usage":
            # The Mongo copy's tables are from its latest daily sync.
            last = b.db.execute(
                text(
                    "SELECT max(finished_at) FROM connection_syncs WHERE connection_id = :i AND organization_id = :org"
                ),
                {"i": c["id"], "org": ORG_ID},
            ).scalar()
            if last is not None:
                b.set("connection_files", {"created_at": last}, "connection_id = :i", "Product usage copy", i=c["id"])
        else:
            b.set(
                "connection_files",
                {"created_at": made + timedelta(minutes=1)},
                "connection_id = :i",
                c["name"],
                i=c["id"],
            )
    datasets: dict[int, datetime] = {}
    for d in b.rows(
        "SELECT id, name, connection_id, created_by FROM datasets WHERE organization_id = :org ORDER BY id"
    ):
        made = ist(DATASETS[d["name"]])
        changed = edited(b.rng, made)
        datasets[d["id"]] = made
        b.check(made > made_at[d["connection_id"]], f"dataset {d['name']} older than its source")
        b.check(made >= joined[d["created_by"]], f"dataset {d['name']} made before its maker joined")
        b.set("datasets", {"created_at": made, "updated_at": changed}, "id = :i", d["name"], i=d["id"])
        b.set("dataset_columns", {"created_at": made, "updated_at": changed}, "dataset_id = :i", d["name"], i=d["id"])
        metrics_made = made + timedelta(minutes=3)
        b.set(
            "dataset_metrics",
            {"created_at": metrics_made, "updated_at": max(changed, metrics_made)},
            "dataset_id = :i",
            d["name"],
            i=d["id"],
        )
    names = {c["id"]: c["name"] for c in b.rows("SELECT id, name FROM connections WHERE organization_id = :org")}
    for t in b.rows(
        "SELECT id, connection_id, table_name FROM data_context_tables WHERE organization_id = :org ORDER BY id"
    ):
        made = ist(GLOSSARY_MADE[names[t["connection_id"]]]) + timedelta(minutes=4 * (t["id"] % 10))
        changed = edited(b.rng, made, share=0.6)
        b.set(
            "data_context_tables",
            {"created_at": made, "columns_read_at": made, "updated_at": changed},
            "id = :i",
            t["table_name"],
            i=t["id"],
        )
        b.set("data_context_columns", {"updated_at": changed}, "table_id = :i", t["table_name"], i=t["id"])
    return datasets


# --- Charts and boards -----------------------------------------------------------------------------------------------


def boards(b: Backdate, joined: dict[int, datetime], datasets: dict[int, datetime]) -> None:
    """Boards and their versions, then each chart: made just before the first board it is on, or on its own day."""
    board_ids: dict[str, int] = {}
    for board in b.rows("SELECT id, name FROM dashboards WHERE organization_id = :org AND deleted_at IS NULL"):
        if board["name"] not in VERSIONS:
            continue  # made by Ask AI, already on its day
        board_ids[board["name"]] = board["id"]
        stamps = [ist(s) for s in VERSIONS[board["name"]]]
        versions = b.rows(
            "SELECT id, version FROM dashboard_versions WHERE dashboard_id = :d AND organization_id = :org "
            "ORDER BY version",
            d=board["id"],
        )
        b.check(len(versions) <= len(stamps), f"{board['name']} has more versions than dates")
        for v, when in zip(versions, stamps, strict=False):
            b.set("dashboard_versions", {"created_at": when}, "id = :i", f"{board['name']} v{v['version']}", i=v["id"])
        last = stamps[min(len(versions), len(stamps)) - 1]
        b.set("dashboards", {"created_at": stamps[0], "updated_at": last}, "id = :i", board["name"], i=board["id"])
    first_made = {bid: ist(VERSIONS[name][0]) for name, bid in board_ids.items()}
    certified_at = {}
    ai_made = {
        r["entity_id"]
        for r in b.rows("SELECT entity_id FROM ai_actions WHERE entity_type = 'chart' AND organization_id = :org")
    }
    charts = [
        c
        for c in b.rows(
            "SELECT c.id, c.name, c.dataset_id, c.created_by, c.is_certified, c.updated_at, "
            "array_remove(array_agg(DISTINCT di.dashboard_id), NULL) AS boards FROM charts c "
            "LEFT JOIN dashboard_items di ON di.chart_id = c.id WHERE c.organization_id = :org "
            "GROUP BY c.id ORDER BY c.id"
        )
        if c["id"] not in ai_made
    ]
    # Charts that come with a board are made in the half hour before it, a few minutes apart, in id order.
    with_board: dict[int, list[Any]] = {}
    for c in charts:
        if c["name"] not in CHART_MADE:
            home = min((bid for bid in c["boards"] if bid in first_made), key=lambda bid: first_made[bid])
            with_board.setdefault(home, []).append(c)
    made_at: dict[int, datetime] = {}
    for home, group in with_board.items():
        for k, c in enumerate(group):
            made_at[c["id"]] = first_made[home] - timedelta(minutes=4 * (len(group) - k))
    for c in charts:
        made = ist(CHART_MADE[c["name"]]) if c["name"] in CHART_MADE else made_at[c["id"]]
        if c["is_certified"]:
            changed = c["updated_at"]  # the day it was certified (history.py)
            certified_at[c["name"]] = changed
        elif c["name"] in CHART_EDITED:
            changed = ist(CHART_EDITED[c["name"]])
        else:
            changed = edited(b.rng, made, share=0.45)
        b.check(made > datasets[c["dataset_id"]], f"chart {c['name']} older than its dataset")
        b.check(made >= joined[c["created_by"]], f"chart {c['name']} made before its maker joined")
        b.check(changed >= made, f"chart {c['name']} changed before it was made")
        b.set("charts", {"created_at": made, "updated_at": changed}, "id = :i", c["name"], i=c["id"])


# --- Alerts, automations and the rest --------------------------------------------------------------------------------


def the_rest(b: Backdate, joined: dict[int, datetime]) -> None:
    """Alerts and digests, automations, the Query library, verified answers, access rules, documents, Python
    scripts, and the workspace's keys, settings and preferences."""
    charts = {
        c["id"]: c["created_at"] for c in b.rows("SELECT id, created_at FROM charts WHERE organization_id = :org")
    }
    for a in b.rows("SELECT id, name, chart_id, created_by FROM alerts WHERE organization_id = :org ORDER BY id"):
        made, changed = ALERTS[a["name"]]
        b.check(ist(made) >= joined[a["created_by"]], f"alert {a['name']} made before its maker joined")
        b.check(
            a["chart_id"] is None or charts[a["chart_id"]] < ist(changed or made),
            f"alert {a['name']} older than its chart",
        )
        b.set("alerts", {"created_at": ist(made), "updated_at": ist(changed or made)}, "id = :i", a["name"], i=a["id"])
    for w in b.rows("SELECT id, name FROM workflows WHERE organization_id = :org ORDER BY id"):
        made, published = (ist(s) for s in AUTOMATIONS[w["name"]])
        b.set(
            "workflows",
            {"created_at": made, "published_at": published, "updated_at": published},
            "id = :i",
            w["name"],
            i=w["id"],
        )
        for v in b.rows(
            "SELECT id, version FROM workflow_versions WHERE workflow_id = :w AND organization_id = :org", w=w["id"]
        ):
            when = made if v["version"] == 1 else ist(AUTOMATION_V2)
            b.set("workflow_versions", {"created_at": when}, "id = :i", f"{w['name']} v{v['version']}", i=v["id"])
    for name, when in SAVED_QUERIES.items():
        b.set("saved_queries", {"created_at": ist(when), "updated_at": ist(when)}, "name = :n", name, n=name)
    for question, (made, verified) in VERIFIED.items():
        b.set(
            "verified_answers",
            {"created_at": ist(made), "verified_at": ist(verified), "updated_at": ist(verified)},
            "question LIKE :q",
            question,
            q=question + "%",
        )
    datasets = {
        d["id"]: d["created_at"] for d in b.rows("SELECT id, created_at FROM datasets WHERE organization_id = :org")
    }
    for p in b.rows("SELECT id, name, dataset_id FROM security_policies WHERE organization_id = :org ORDER BY id"):
        when = ist(POLICIES[p["name"]])
        b.check(when > datasets[p["dataset_id"]], f"access rule {p['name']} older than its dataset")
        b.set("security_policies", {"created_at": when, "updated_at": when}, "id = :i", p["name"], i=p["id"])
    last_doc = max(ist(s) for s in DOCUMENTS.values())
    b.set("document_collections", {"created_at": ist(DOCUMENTS_MADE), "updated_at": last_doc}, "TRUE", "playbooks")
    for file_name, when in DOCUMENTS.items():
        b.set(
            "document_files",
            {"created_at": ist(when), "indexed_at": ist(when) + timedelta(seconds=4)},
            "file_name = :f",
            file_name,
            f=file_name,
        )
    for name, when in SCRIPTS.items():
        first_run = b.db.execute(
            text(
                "SELECT min(j.created_at) FROM python_lab_jobs j JOIN python_lab_scripts s ON s.id = j.script_id "
                "WHERE s.name = :n AND s.organization_id = :org"
            ),
            {"n": name, "org": ORG_ID},
        ).scalar()
        b.check(first_run is None or first_run > ist(when), f"script {name} runs before it was written")
        b.set("python_lab_scripts", {"created_at": ist(when), "updated_at": ist(when)}, "name = :n", name, n=name)
        b.db.execute(
            text(
                "UPDATE python_lab_script_versions v SET created_at = :w FROM python_lab_scripts s "
                "WHERE s.id = v.script_id AND s.name = :n AND v.organization_id = :org "
                "AND s.organization_id = :org"
            ),
            {"w": ist(when), "n": name, "org": ORG_ID},
        )
    made = ist(WORKSPACE_MADE)
    b.set(
        "python_lab_environments", {"created_at": made, "built_at": made, "updated_at": made}, "is_default", "Default"
    )
    b.set("chat_keys", {"created_at": ist(CHAT_KEY_MADE)}, "retired_at IS NULL", "chat key")
    b.set("workspace_data_keys", {"created_at": made}, "retired_at IS NULL", "data key")
    b.set("workspace_keys", {"updated_at": made}, "TRUE", "workspace key")
    b.set("workspace_preferences", {"updated_at": ist(PREFERENCES_SET)}, "TRUE", "preferences")
    for key, when in SETTINGS.items():
        b.set("workspace_settings", {"updated_at": ist(when)}, "key = :k", key, k=key)


def main() -> None:
    dry = "--dry" in sys.argv[1:]
    b = Backdate(dry)
    left = b.db.execute(
        text("SELECT count(*) FROM charts WHERE organization_id = :org AND created_at >= :day"),
        {"org": ORG_ID, "day": BUILD_DAY},
    ).scalar()
    print(f"backdate: {left} charts still dated on the build day")
    joined = people(b)
    datasets = sources(b, joined)
    boards(b, joined, datasets)
    the_rest(b, joined)
    for problem in b.problems:
        print("  out of order:", problem)
    if dry:
        b.db.rollback()
        print(f"backdate (dry): {b.changed} rows would change, {len(b.problems)} out of order; rolled back")
        return
    b.db.commit()
    print(f"backdate: {b.changed} rows changed, {len(b.problems)} out of order")


if __name__ == "__main__":
    main()
