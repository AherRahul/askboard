"""Thread & Teak's history of use, February 2025 to December 2026, written through Askboard's own services.

Thread & Teak started on Askboard on 3 February 2025. build.py makes the objects as they are today, through the API;
this script writes what happened before today: Team chat and board comments, people reading them, and (later
stages) the runs, views and other traces of daily use. It runs inside the api container, calls the same service
functions a request would, and sets the app's clock (app.core.clock) to the moment each thing happened, India time,
so every row gets the date it would really have. Nothing is sent: realtime events and chat emails are switched off
for the run, so people who are signed in today see nothing pop up.

Usage, from askboard-server:

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py <stage>

    facts   print the numbers the routine messages are built from (reads only)
    chat    Team chat up to 27 September 2026: channels, DMs and group DMs made on the day, people joining,
            every message and board comment in time order, and people reading them at the end of each day.
            Run it after build.py boards and before build.py alerts (chat alerts post to these channels)
    ai      Ask AI: the questions in asks.py, asked as each person on the day, through Askboard's own answer loop
            and tools (a local stand-in decides the steps, so no model is called); shares and one approved board
    meera   favorites and saved views across the team (traces.py), and Meera's own saved queries and Python
            script with its runs. Meera is the owner admin: written through the services, never by signing in
    recent  Team chat from 28 September 2026 to today, with every scheduled alert and digest run since then
            logged in time order (the two chat alerts post in their channels). Run it after build.py alerts
    sql     Run history from 4 February 2025: saved queries and everyday checks, run through the SQL editor's own
            service as each person on the day, slips and all; today's rows from build.py go to their days.
            Run it after build.py sql
    usage   board views from 23 November 2025 (Askboard keeps 400 days) and the war room's public link opens
    runs    automation runs, Python editor runs, dataset imports and source syncs from 28 September 2026 (the
            logs Askboard keeps 90 days), copied from the real runs build.py made. Run it after build.py automations

Every write is keyed, so a stage can run again: a message has a fixed client id and posting it twice returns the
first one, channels are found by name and DMs by their people.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import random
import re
import sqlite3
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import psycopg  # noqa: E402
from asks import ASKS  # noqa: E402
from boards import BOARDS  # noqa: E402
from croniter import croniter  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402
from talk import ARCHIVED, BOARD_COMMENTS, CHANNELS, DIRECT, MESSAGES, routine, routine_comments  # noqa: E402
from team import IST, PEOPLE, SLUG, email_of, when  # noqa: E402
from traces import (  # noqa: E402
    DAILY_SQL,
    FAVORITE_BOARDS,
    FAVORITE_CHARTS,
    MEERA_QUERIES,
    MEERA_SCRIPT,
    SAVED_HABITS,
    SOURCES,
    SQL_RATE,
    VIEWS,
    view_state,
)  # fmt: skip
from work import AD_HOC, SAVED_QUERIES, SAVED_RUNS  # noqa: E402

from app.ai import ai_models, approvals, conversations, stream  # noqa: E402
from app.ai import loop as ai_loop  # noqa: E402
from app.ai.conversations import AiConversationIn, AiConversationPatch  # noqa: E402
from app.ai.model.fake import ScriptedModel, _codes, _question_and_seen  # noqa: E402
from app.ai.stream import AiAskIn  # noqa: E402
from app.alerts import condition as cond  # noqa: E402
from app.alerts import delivery, sources  # noqa: E402
from app.alerts import messages as alert_messages  # noqa: E402
from app.alerts import service as alert_service  # noqa: E402
from app.alerts.delivery import Outcome  # noqa: E402
from app.alerts.messages import PDF_SLOW, Content  # noqa: E402
from app.alerts.sources import Rows  # noqa: E402
from app.charts import service as chart_service  # noqa: E402
from app.chat import access, events, messages, notify, service  # noqa: E402
from app.chat import messages as chat_messages  # noqa: E402
from app.core import audit, clock  # noqa: E402
from app.core.envelope import ApiError  # noqa: E402
from app.dashboards import service as dash_service  # noqa: E402
from app.db import new_session  # noqa: E402
from app.models import (  # noqa: E402
    AiConversation,
    AiMessage,
    Alert,
    AlertDelivery,
    Chart,
    ChartFavorite,
    ChatConversation,
    ChatMember,
    ChatNotification,
    Connection,
    ConnectionSync,
    Dashboard,
    DashboardFavorite,
    Dataset,
    DatasetImport,
    PythonLabJob,
    PythonLabScript,
    QueryHistory,
    SavedQuery,
    SavedView,
    User,
    Workflow,
    WorkflowRun,
    WorkflowRunStep,
)  # fmt: skip
from app.models.python_lab import new_job_id  # noqa: E402
from app.pylab import jobs as pylab_jobs  # noqa: E402
from app.pylab import scripts  # noqa: E402
from app.services.workspace import forget_stats, put_setting  # noqa: E402
from app.sqllab import inline as sql_inline  # noqa: E402
from app.sqllab import saved  # noqa: E402
from app.sqllab.schemas import RunIn  # noqa: E402
from app.sqllab.values import json_value  # noqa: E402

FILES = Path("/tmp/thread_teak/files")
SHOP_URL = "postgresql://threadteak_reader:Sample-Read-2026@host.docker.internal:5434/threadteak_shop"
FIRST_DAY = date(2025, 2, 3)
CUT = datetime(2026, 9, 28, tzinfo=IST)  # chat before this goes in with `chat`; alert deliveries start here
UNREAD_FROM = date(2026, 12, 22)  # from here on a few things stay unread, as they would on 26 December
IDS = uuid.UUID("6d1f0c52-7f0e-4c43-9d55-2e2f3f1b7a10")  # namespace for the fixed client ids


# --- Quiet services ---------------------------------------------------------------------------------------------------
# Realtime events, "new message" emails and badge pushes belong to the moment a message is really sent. Writing
# history, they would reach people who are signed in today, so they are switched off for this run only.

events.queue = lambda *args, **kwargs: None
events.on_commit = lambda *args, **kwargs: None
notify.announce_counts = lambda *args, **kwargs: None


# --- The workspace and its people -------------------------------------------------------------------------------------


@dataclass
class Workspace:
    db: Any
    org: int
    ids: dict[str, int]  # full name -> user id
    first: dict[str, str]  # first name (lower case) -> full name
    joined: dict[str, datetime]
    left: dict[str, datetime]
    boards: dict[str, int] = field(default_factory=dict)

    def auth(self, name: str) -> Any:
        found = access.auth_for(self.db, self.org, self.ids[name])
        assert found is not None, f"{name} is not an active member"
        return found

    def act_as(self, name: str, at: datetime) -> Any:
        """Set the clock and the audit actor, and return the person's rights."""
        clock.freeze(at)
        audit.set_actor(self.ids[name], email_of(name), name)
        return self.auth(name)

    def here(self, name: str, at: datetime) -> bool:
        return self.joined[name] <= at and (name not in self.left or at <= self.left[name])


def open_workspace() -> Workspace:
    db = new_session()
    org = db.execute(text("SELECT id FROM organizations WHERE slug = :s"), {"s": SLUG}).scalar_one()
    db.info["organization_id"] = org
    emails = {email_of(name): name for name in PEOPLE}
    ids = {
        emails[u.email]: u.id
        for u in db.scalars(select(User).where(User.email.in_(list(emails))).execution_options(skip_org_scope=True))
    }
    missing = set(PEOPLE) - set(ids)
    assert not missing, f"not in the workspace yet: {missing}"
    joined = {name: when(spec[3]) for name, spec in PEOPLE.items()}
    left = {name: when(spec[4][1]) for name, spec in PEOPLE.items() if spec[4]}
    space = Workspace(db, org, ids, {n.split()[0].lower(): n for n in PEOPLE}, joined, left)
    space.boards = {b.name: b.id for b in db.scalars(select(Dashboard))}
    return space


# --- Facts from the sample data ---------------------------------------------------------------------------------------


def facts() -> dict[str, Any]:
    """The numbers routine messages quote, read from the shop database, the help desk file, the spend tracker and
    the sale calendar (the same data the boards show)."""
    out: dict[str, Any] = {}
    with psycopg.connect(SHOP_URL) as pg:
        weeks: dict[date, dict[str, Any]] = {}
        for week, code, delivered, on_time, rto, total in pg.execute("""
            SELECT date_trunc('week', s.dispatched_at)::date, w.warehouse_code,
                   COUNT(*) FILTER (WHERE s.delivered_at IS NOT NULL),
                   COUNT(*) FILTER (WHERE s.delivered_at::date <= s.promised_date),
                   COUNT(*) FILTER (WHERE s.is_rto), COUNT(*)
            FROM shipments s JOIN warehouses w USING (warehouse_id)
            WHERE s.dispatched_at >= DATE '2025-02-24' AND s.dispatched_at < DATE '2026-12-21'
            GROUP BY 1, 2"""):
            row = weeks.setdefault(week, {"week": week, "by_wh": {}, "delivered": 0, "on_time": 0, "rto": 0, "n": 0})
            if delivered:
                row["by_wh"][code] = on_time / delivered
            row["delivered"] += delivered
            row["on_time"] += on_time
            row["rto"] += rto
            row["n"] += total
        out["ontime_weeks"] = [
            {"week": w, "rate": r["on_time"] / r["delivered"], "by_wh": r["by_wh"], "rto": r["rto"] / r["n"],
             "shipments": r["n"]}
            for w, r in sorted(weeks.items()) if r["delivered"]
        ]  # fmt: skip
        out["gmv_months"] = [
            {"month": m, "gmv": float(g), "orders": int(n)}
            for m, g, n in pg.execute("""
                SELECT date_trunc('month', order_date)::date, SUM(items_total), COUNT(*)
                FROM orders WHERE status <> 'Cancelled' GROUP BY 1 ORDER BY 1""")
        ]
        refunds = dict(
            pg.execute("""SELECT date_trunc('month', requested_at)::date, SUM(refund_amount) FROM returns
                          GROUP BY 1""").fetchall()
        )
        out["cod_months"] = [
            {"month": m, "cod": float(c), "upi": float(u), "refunds": float(refunds.get(m) or 0)}
            for m, c, u in pg.execute("""
                SELECT date_trunc('month', order_date)::date,
                       AVG(CASE WHEN payment_method = 'Cash on delivery' THEN 1.0 ELSE 0 END),
                       AVG(CASE WHEN payment_method = 'UPI' THEN 1.0 ELSE 0 END)
                FROM orders GROUP BY 1 ORDER BY 1""")
        ]
        platforms: dict[date, dict[str, Any]] = {}
        for week, platform, n in pg.execute("""
            SELECT date_trunc('week', order_date)::date, platform, COUNT(*) FROM orders
            WHERE status <> 'Cancelled' GROUP BY 1, 2"""):
            row = platforms.setdefault(week, {"week": week, "android": 0, "ios": 0, "web": 0})
            row[{"Android": "android", "iOS": "ios", "Web": "web"}[platform]] = int(n)
        out["platform_weeks"] = [platforms[w] for w in sorted(platforms)]
        groups: dict[date, dict[str, float]] = defaultdict(dict)
        for week, group, gmv in pg.execute("""
            SELECT date_trunc('week', order_date)::date, category_group, SUM(line_amount) FROM order_lines
            WHERE status <> 'Cancelled' GROUP BY 1, 2"""):
            groups[week][group] = float(gmv)
        out["category_weeks"] = [{"week": w, "by_group": groups[w]} for w in sorted(groups)]
        out["sale_days"] = {
            d: (float(g), int(n))
            for d, g, n in pg.execute("""
                SELECT order_date, SUM(items_total), COUNT(*) FROM orders
                WHERE status <> 'Cancelled' AND sale_event IN ('Big Festive Sale 2025', 'Big Festive Sale 2026')
                GROUP BY 1""")
        }
    with sqlite3.connect(FILES / "threadteak_support.sqlite") as desk:
        out["ticket_weeks"] = [
            {"week": date.fromisoformat(w), "tickets": n, "csat": c, "first_reply": f or 0}
            for w, n, c, f in desk.execute("""
                SELECT date(created_at, 'weekday 0', '-6 days'), COUNT(*), AVG(csat), AVG(first_response_minutes)
                FROM tickets GROUP BY 1 ORDER BY 1""")
        ]
    sheet = load_workbook(FILES / "marketing_spend.xlsx", read_only=True)["Paid media"]
    rows = sheet.iter_rows(values_only=True)
    head = list(next(rows))
    spend: dict[date, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    for raw in rows:
        item = dict(zip(head, raw, strict=False))
        day = item["date"].date() if isinstance(item["date"], datetime) else item["date"]
        cell = spend[day - timedelta(days=day.weekday())][item["channel"]]
        cell[0] += float(item["spend_inr"] or 0)
        cell[1] += float(item["attributed_revenue_inr"] or 0)
    out["spend_weeks"] = []
    for week in sorted(spend):
        by = {ch: rev / sp for ch, (sp, rev) in spend[week].items() if sp}
        total = sum(sp for sp, _ in spend[week].values())
        revenue = sum(rev for _, rev in spend[week].values())
        best, worst = max(by, key=by.get), min(by, key=by.get)
        out["spend_weeks"].append(
            {
                "week": week,
                "spend": total,
                "roas": revenue / total if total else 0,
                "best": best,
                "best_roas": by[best],
                "worst": worst,
                "worst_roas": by[worst],
            }
        )
    calendar = json.loads((FILES / "sale_calendar.json").read_text())
    out["sales"] = [
        {"name": s["name"], "start": date.fromisoformat(s["start_date"]), "end": date.fromisoformat(s["end_date"]),
         "plan": float(s["planned_gmv_inr"]), "actual": float(s["actual_gmv_inr"] or 0), "offer": s["headline_offer"]}
        for s in calendar
    ]  # fmt: skip
    return out


def show_facts() -> None:
    found = facts()
    for key, value in found.items():
        rows = list(value.items()) if isinstance(value, dict) else value
        print(f"{key}: {len(rows)} rows; first {rows[0]}; last {rows[-1]}")
    for row in found["ontime_weeks"]:
        if row["week"] >= date(2026, 10, 5) and row["week"] <= date(2026, 11, 16):
            print("   on-time week of", row["week"], f"{row['rate']:.3f}")


# --- Team chat --------------------------------------------------------------------------------------------------------


@dataclass(order=True)
class Event:
    at: datetime
    order: int  # rooms before messages at the same minute
    kind: str = field(compare=False)
    data: tuple = field(compare=False)


def _at(stamp: str) -> datetime:
    return when(stamp)


def chat_events(space: Workspace, data: dict[str, Any]) -> list[Event]:
    """Every room, membership, message, board comment and archive, in time order."""
    out: list[Event] = []
    first_names = {name.split()[0]: name for name in PEOPLE}
    for name in PEOPLE:
        if name != "Meera Iyer":
            out.append(Event(space.joined[name] + timedelta(minutes=12), 0, "general", (name,)))
    for channel, (_owner, made, _topic, _private, members) in CHANNELS.items():
        opened = _at(made)
        out.append(Event(opened, 1, "channel", (channel,)))
        for person in members:
            if space.joined[person] > opened:
                out.append(Event(space.joined[person] + timedelta(minutes=25), 2, "member", (channel, person)))
    for key, (_opener, made, _people, later) in DIRECT.items():
        out.append(Event(_at(made), 1, "dm", (key,)))
        for person, added in later:
            out.append(Event(_at(added), 2, "dm_add", (key, person)))
    for channel, (who, at) in ARCHIVED.items():
        out.append(Event(_at(at), 9, "archive", (channel, who)))
    joined_days = {n.split()[0]: d.date() for n, d in space.joined.items()}
    left_days = {n.split()[0]: d.date() for n, d in space.left.items()}
    hand = {(m[0], m[1], m[2][:10]) for m in MESSAGES}
    everything = list(MESSAGES)
    for item in routine(data, joined_days, left_days):
        if (item[0], item[1], item[2][:10]) not in hand:  # the person already wrote there that day, by hand
            everything.append(item)
    for item in everything:
        conv, first, stamp, body = item[:4]
        out.append(
            Event(_at(stamp), 5, "message", (conv, first_names[first], body, item[4] if len(item) > 4 else None))
        )
    for board, first, stamp, body in [*BOARD_COMMENTS, *routine_comments(data)]:
        out.append(Event(_at(stamp), 5, "comment", (board, first_names[first], body)))
    return sorted(out)


class Chat:
    """Posts the timeline as the people themselves, with the clock at each moment."""

    def __init__(self, space: Workspace) -> None:
        self.s = space
        self.db = space.db
        self.conv: dict[str, ChatConversation] = {}
        self.touched: dict[int, datetime] = {}  # conversation id -> its last message today
        self.hold: dict[tuple[int, int], int] = {}  # (conversation, person) -> read no further than this seq
        self.rng = random.Random(20250205)
        self.counts: dict[str, int] = defaultdict(int)
        self.cards = {(b, c): f"t{i:02d}" for b, spec in BOARDS.items()
                      for i, t in enumerate(spec["tiles"]) if t[0] == "chart" for c in [t[1]]}  # fmt: skip

    # Rooms ----------------------------------------------------------------------------------------------------------

    def general(self) -> ChatConversation:
        found = self.db.scalar(select(ChatConversation).where(ChatConversation.slug == "general"))
        assert found is not None, "Team chat isn't set up yet (open Team chat once as the second admin)"
        return found

    def setup(self) -> None:
        """#general and the chat key date from the first morning; Meera has been in #general since then."""
        start = datetime(2025, 2, 3, 10, 25, tzinfo=IST)
        general = self.general()
        self.conv["general"] = general
        self.db.execute(
            text("UPDATE chat_conversations SET created_at = :t WHERE id = :i AND created_at > :t"),
            {"t": start, "i": general.id},
        )
        self.db.execute(
            text("UPDATE chat_members SET joined_at = :t WHERE conversation_id = :i AND user_id = :u"),
            {"t": start, "i": general.id, "u": self.s.ids["Meera Iyer"]},
        )
        self.db.execute(
            text("UPDATE chat_keys SET created_at = :t WHERE organization_id = :o AND created_at > :t"),
            {"t": start - timedelta(minutes=5), "o": self.s.org},
        )
        for row in self.db.scalars(select(ChatConversation).where(ChatConversation.kind != "thread")):
            if row.name and row.name != "general":
                self.conv[row.name] = row
        for key, (_opener, _made, people, later) in DIRECT.items():
            everyone = sorted({self.s.ids[p] for p in [*people, *[p for p, _ in later]]})
            first = sorted({self.s.ids[p] for p in people})
            for wanted in ("-".join(map(str, everyone)), "-".join(map(str, first))):
                row = self.db.scalar(select(ChatConversation).where(ChatConversation.dm_key == wanted))
                if row is not None:
                    self.conv[key] = row
                    break
        self.db.commit()

    def room(self, event: Event) -> None:
        kind, data = event.kind, event.data
        if kind == "general":
            (person,) = data
            auth = self.s.act_as(person, event.at)
            if access.member_row(self.db, self.conv["general"].id, auth.user.id) is None:
                service.join(self.db, auth, self.conv["general"])
        elif kind == "channel":
            (name,) = data
            if name in self.conv:
                return
            owner, _made, topic, private, members = CHANNELS[name]
            auth = self.s.act_as(owner, event.at)
            first = [self.s.ids[p] for p in members if self.s.joined[p] <= event.at]
            self.conv[name] = service.create_channel(self.db, auth, name, topic, private, first)
            self.counts["channels"] += 1
        elif kind == "member":
            name, person = data
            conversation = self.conv[name]
            if access.member_row(self.db, conversation.id, self.s.ids[person]) is not None:
                return
            if conversation.is_private:
                owner = CHANNELS[name][0]
                service.add_people(self.db, self.s.act_as(owner, event.at), conversation, [self.s.ids[person]])
            else:
                service.join(self.db, self.s.act_as(person, event.at), conversation)
        elif kind == "dm":
            (key,) = data
            if key in self.conv:
                return
            opener, _made, people, _later = DIRECT[key]
            auth = self.s.act_as(opener, event.at)
            self.conv[key], _ = service.open_dm(self.db, auth, [self.s.ids[p] for p in people if p != opener])
            self.counts["dms"] += 1
        elif kind == "dm_add":
            key, person = data
            conversation = self.conv[key]
            if access.member_row(self.db, conversation.id, self.s.ids[person]) is None:
                service.add_people(self.db, self.s.act_as(DIRECT[key][0], event.at), conversation,
                                   [self.s.ids[person]])  # fmt: skip
        elif kind == "archive":
            name, who = data
            if not self.conv[name].archived:
                service.archive(self.db, self.s.act_as(who, event.at), self.conv[name])

    # Messages -------------------------------------------------------------------------------------------------------

    def text(self, raw: str, auth: Any, conversation: ChatConversation) -> str:
        """@Firstname -> a mention, @all -> @all where the person may use it; creators' handles stay text."""
        can_all = messages.all_allowed_here(self.db, auth, conversation)

        def swap(found: re.Match[str]) -> str:
            handle = found.group(1).lower()
            if handle == "all":
                return "<!all>" if can_all else "@all"
            name = self.s.first.get(handle)
            return f"<@{self.s.ids[name]}>" if name else found.group(0)

        return re.sub(r"@(\w+)", swap, raw)

    def card(self, auth: Any, ref: tuple[str, str] | None) -> dict[str, Any] | None:
        if ref is None:
            return None
        board, chart = ref
        key = self.cards.get((board, chart))
        if key is None or board not in self.s.boards:
            print("   no card for", ref)
            return None
        return {"dashboard_id": self.s.boards[board], "item_key": key}

    def post(self, event: Event) -> None:
        if event.kind == "comment":
            board, person, raw = event.data
            ref = None
        else:
            key, person, raw, ref = event.data
        if not self.s.here(person, event.at):
            print("   skipped (not in the company then):", person, event.at, raw[:50])
            self.counts["skipped"] += 1
            return
        auth = self.s.act_as(person, event.at)
        if event.kind == "comment":
            if board not in self.s.boards:
                print("   no board", board)
                return
            try:
                conversation = service.thread_of(self.db, auth, self.s.boards[board], create=True)
            except ApiError:
                print("   can't open the board:", person, board)
                self.counts["skipped"] += 1
                return
            key = f"board:{board}"
        else:
            conversation = self.conv[key]
        client_id = str(uuid.uuid5(IDS, f"{key}|{person}|{event.at.isoformat()}|{raw[:80]}"))
        body = self.text(raw, auth, conversation)
        try:
            card = self.card(auth, ref)
            message, made = messages.post(self.db, auth, conversation, body, card, client_id)
        except ApiError as problem:
            print("   refused:", person, key, event.at, problem.code, raw[:60])
            self.counts["refused"] += 1
            return
        if made:
            self.counts["comments" if event.kind == "comment" else "messages"] += 1
        self.touched[conversation.id] = event.at
        meera = self.s.ids["Meera Iyer"]
        if event.at.date() >= UNREAD_FROM and person != "Meera Iyer":
            mentioned = meera in (message.mention_user_ids or [])
            direct = conversation.kind in ("dm", "group") and access.member_row(self.db, conversation.id, meera)
            if mentioned or direct:
                self.hold.setdefault((conversation.id, meera), message.seq - 1)

    # Reading ----------------------------------------------------------------------------------------------------------

    def read_day(self, next_at: datetime | None) -> None:
        """Everyone in a conversation that had messages today reads it some time after the last one (people who
        haven't joined the company yet, or have left, don't). From 22 December a few things stay unread."""
        for conversation_id, last in self.touched.items():
            conversation = self.db.get(ChatConversation, conversation_id)
            day = last.date()
            readers: dict[int, int] = {
                row.user_id: row.last_read_seq
                for row in self.db.scalars(
                    select(ChatMember).where(
                        ChatMember.conversation_id == conversation_id, ChatMember.left_at.is_(None)
                    )
                )
            }
            if conversation.kind == "thread":  # people notified in a board's thread open it from the bell
                for user_id in self.db.scalars(
                    select(ChatNotification.user_id).where(
                        ChatNotification.conversation_id == conversation_id, ChatNotification.read_at.is_(None)
                    )
                ):
                    readers.setdefault(user_id, 0)
            for user_id, last_read in readers.items():
                name = next(n for n, i in self.s.ids.items() if i == user_id)
                if not self.s.here(name, last):
                    continue
                if day >= UNREAD_FROM and name != "Meera Iyer" and self.rng.random() < 0.3:
                    continue
                if day == date(2026, 12, 25):
                    continue
                at = last + timedelta(minutes=self.rng.randint(4, 150))
                if next_at is not None and at >= next_at:
                    at = max(last + timedelta(minutes=1), next_at - timedelta(minutes=1))
                upto = min(conversation.last_seq, self.hold.get((conversation_id, user_id), conversation.last_seq))
                if upto <= last_read:
                    # They replied (which moves their own position) but the notification is still open.
                    clock.freeze(at)
                    notify.read_up_to(self.db, user_id, conversation_id, upto)
                    continue
                messages.mark_read(self.db, self.s.act_as(name, at), conversation, upto)
                self.counts["reads"] += 1
        self.touched.clear()


def tidy_reads(space: Workspace) -> None:
    """Older notifications are all read: anything still open from before 22 December was read within the next hour
    or two (the run's own reading misses a person who replied before reading, the way the app's client would)."""
    done = space.db.execute(
        text("""UPDATE chat_notifications SET read_at = created_at + (5 + id % 85) * INTERVAL '1 minute'
                WHERE organization_id = :o AND read_at IS NULL AND created_at < :cut"""),
        {"o": space.org, "cut": datetime.combine(UNREAD_FROM, datetime.min.time(), IST)},
    )
    print("older notifications marked read:", done.rowcount)


def chat(until: datetime | None = CUT, since: datetime | None = None) -> None:
    space = open_workspace()
    data = facts()
    room = Chat(space)
    room.setup()
    timeline = [
        e for e in chat_events(space, data) if (until is None or e.at < until) and (since is None or e.at >= since)
    ]
    runs: AlertRuns | None = None
    if since is not None and since >= CUT:
        if space.db.scalar(select(func.count()).select_from(AlertDelivery).where(AlertDelivery.trigger == "schedule")):
            print("scheduled alert runs are already logged; not writing them again")
        else:
            runs = AlertRuns(space)
            timeline = sorted(timeline + alert_events(space, until or clock.now()))
    print("events:", len(timeline), "from", timeline[0].at, "to", timeline[-1].at)
    day = None
    try:
        for i, event in enumerate(timeline):
            if day is not None and event.at.date() != day:
                room.read_day(event.at)
                space.db.commit()
            day = event.at.date()
            if event.kind in ("message", "comment"):
                room.post(event)
            elif event.kind == "alert":
                posted = runs.run(event) if runs is not None else None
                if posted is not None:
                    room.touched[posted] = event.at
            else:
                room.room(event)
            if i % 250 == 0:
                print(f"   {event.at:%Y-%m-%d} {dict(room.counts)}", flush=True)
        room.read_day(None)
        tidy_reads(space)
        if runs is not None:
            runs.finish()
            print("alert runs:", dict(runs.counts))
        space.db.commit()
    finally:
        clock.reset()
        space.db.close()
    print("done:", dict(room.counts))


# --- Alerts and digests -----------------------------------------------------------------------------------------------
# Askboard keeps the delivery log for 90 days, so it starts on 28 September 2026. Every scheduled run is logged the
# way the runner logs it (alerts.log_delivery), with the condition checked by Askboard's own condition code on the
# numbers as they stood at that moment: the data up to the run, not today's. The two alerts that post in Team chat
# post the runner's own summary, as their owner, in time order with everyone's messages.

MONGO_URL = "mongodb://threadteak_reader:Sample-Read-2026@demo-mongo:27017/?authSource=threadteak_app"
WAR_ROOM_RUNS = (datetime(2026, 10, 16, 10, tzinfo=IST), datetime(2026, 11, 7, 10, 15, tzinfo=IST))
PDF_SIZE = {"Executive overview": 217_000, "Supply chain & delivery": 192_000, "Returns & customer experience": 204_000,
            "Diwali 2026 sale war room": 236_000}  # fmt: skip
# One run that went wrong: the war room PDF on the sale's busiest evening, while the board was being edited.
FAILED_RUNS = {("Festive sale war room, every 2 hours", datetime(2026, 10, 24, 18, tzinfo=IST)): PDF_SLOW}


class Measures:
    """The number behind each alert, as it stood at a given moment."""

    def __init__(self) -> None:
        with psycopg.connect(SHOP_URL) as pg:
            # (dispatched on, delivered on) -> [on time, delivered]
            self.ship = pg.execute("""
                SELECT dispatched_at::date, delivered_at::date,
                       SUM(CASE WHEN delivered_at::date <= promised_date THEN 1 ELSE 0 END), COUNT(*)
                FROM shipments WHERE status = 'Delivered' AND dispatched_at >= DATE '2026-08-01'
                GROUP BY 1, 2""").fetchall()
            self.orders = pg.execute("""
                SELECT order_date, COUNT(*), SUM(CASE WHEN payment_method = 'Cash on delivery' THEN 1 ELSE 0 END)
                FROM orders GROUP BY 1""").fetchall()
        with sqlite3.connect(FILES / "threadteak_support.sqlite") as desk:
            self.tickets = desk.execute("SELECT created_at, resolved_at, csat FROM tickets").fetchall()
        import pymongo

        with pymongo.MongoClient(MONGO_URL) as client:
            self.visits = list(client["threadteak_app"]["app_sessions"].aggregate([
                {"$match": {"started_at": {"$gte": datetime(2024, 12, 31)}}},
                {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d %H", "date": "$started_at",
                                                      "timezone": "+05:30"}},
                            "n": {"$sum": 1}, "o": {"$sum": {"$cond": ["$funnel.placed_order", 1, 0]}}}},
            ]))  # fmt: skip

    def on_time(self, at: datetime) -> float:
        """On-time rate of parcels dispatched in the 30 days before, delivered by then."""
        day = at.date()
        ok = n = 0
        for sent, delivered, good, count in self.ship:
            if day - timedelta(days=30) <= sent < day and delivered < day:
                ok, n = ok + good, n + count
        return ok / n if n else 0.0

    def open_tickets(self, at: datetime) -> int:
        stamp = at.strftime("%Y-%m-%d %H:%M:%S")
        return sum(1 for made, solved, _ in self.tickets if made < stamp and (not solved or solved > stamp))

    def conversion(self, at: datetime) -> list[tuple[date, float]]:
        """App conversion month by month, this month so far."""
        stamp = at.strftime("%Y-%m-%d %H")
        months: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in self.visits:
            if "2025-01" <= r["_id"] < stamp:
                months[r["_id"][:7]][0] += r["n"]
                months[r["_id"][:7]][1] += r["o"]
        return [(date.fromisoformat(m + "-01"), o / n) for m, (n, o) in sorted(months.items()) if n]

    def cod_months(self, at: datetime) -> list[tuple[date, float]]:
        months: dict[date, list[int]] = defaultdict(lambda: [0, 0])
        for day, count, cod in self.orders:
            if date(2025, 1, 1) <= day < at.date():
                months[day.replace(day=1)][0] += count
                months[day.replace(day=1)][1] += cod
        return [(m, c / n) for m, (n, c) in sorted(months.items())]

    def csat_months(self, at: datetime) -> list[tuple[date, float]]:
        stamp = at.strftime("%Y-%m-%d %H:%M:%S")
        months: dict[str, list[float]] = defaultdict(list)
        for made, _solved, csat in self.tickets:
            if made < stamp and csat is not None:
                months[made[:7]].append(float(csat))
        return [(date.fromisoformat(m + "-01"), sum(v) / len(v)) for m, v in sorted(months.items())]


def _rows_like(now: Any, values: list[tuple[Any, float]] | float) -> Rows:
    """Rows shaped like the chart's own read today, holding the numbers of the past moment."""
    metric = next(c for c in now.columns if now.kinds.get(c) == "number")
    if not isinstance(values, list):
        return Rows(list(now.columns), dict(now.kinds), [{metric: values}])
    first = now.columns[0]
    return Rows(
        list(now.columns), dict(now.kinds), [{first: f"{m.isoformat()}T00:00:00", metric: v} for m, v in values]
    )


def alert_events(space: Workspace, until: datetime) -> list[Event]:
    """Every scheduled run of every alert and digest from 28 September 2026 up to `until`."""
    out: list[Event] = []
    for row in space.db.scalars(select(Alert).order_by(Alert.id)):
        start = WAR_ROOM_RUNS[0] if row.dashboard_id == space.boards.get("Diwali 2026 sale war room") else CUT
        stop = WAR_ROOM_RUNS[1] if start == WAR_ROOM_RUNS[0] else until
        runs = croniter(row.schedule_cron, start - timedelta(seconds=1))
        at = runs.get_next(datetime)
        while at < stop:
            out.append(Event(at, 4, "alert", (row.id,)))
            at = runs.get_next(datetime)
    return out


class AlertRuns:
    """Writes one scheduled run of an alert or digest, as the runner would have."""

    def __init__(self, space: Workspace) -> None:
        self.s = space
        self.db = space.db
        self.rng = random.Random(20260928)
        self.measures = Measures()
        self.rows_now: dict[int, Any] = {}
        self.counts: dict[str, int] = defaultdict(int)
        self.last: dict[int, tuple[datetime, str, str | None]] = {}
        self.fired: dict[int, datetime] = {}

    def _read_now(self, row: Alert) -> Any:
        if row.id not in self.rows_now:
            source = sources.data_source(self.db, row.chart_id, None)
            self.rows_now[row.id] = sources.read(self.db, row.created_by, source, max_rows=500)
        return self.rows_now[row.id]

    def _rows(self, row: Alert, at: datetime) -> Rows:
        now, m = self._read_now(row), self.measures
        expression = row.condition.get("expression", "")
        if "on_time_rate" in expression:
            return _rows_like(now, m.on_time(at))
        if "tickets" in expression:
            return _rows_like(now, m.open_tickets(at))
        if "conversion" in expression:
            return _rows_like(now, m.conversion(at))
        if "cod_share" in expression:
            return _rows_like(now, m.cod_months(at))
        return _rows_like(now, m.csat_months(at))

    def run(self, event: Event) -> int | None:
        """Log the run; return the chat conversation it posted in, if it did."""
        row = self.db.get(Alert, event.data[0])
        at, posted = event.at, None
        clock.freeze(at)
        outcome = Outcome(status="sent", recipients=list(row.recipients or []))
        content = Content(name=row.name, is_alert=row.type == "alert", expression=row.condition.get("expression", ""),
                          source=sources.data_source(self.db, row.chart_id, None), timezone=row.timezone)  # fmt: skip
        content.link = alert_messages.link_for(self.db, row.organization_id, content.source.path if content.source
                                               else delivery.ALERTS_PAGE)  # fmt: skip
        took = self.rng.uniform(0.6, 2.8)
        if row.type == "alert":
            rows = self._rows(row, at)
            parsed = cond.parse(content.expression)
            check = cond.evaluate(parsed, rows.columns, [[r.get(c) for c in rows.columns] for r in rows.rows])
            outcome.rows_read, outcome.matching_rows = rows.count, check.matching_rows
            outcome.totals = {str(k): json_value(v) for k, v in check.totals.items()}
            outcome.fired = check.fires
            content.rows, content.totals = rows, outcome.totals
            content.matched = check.matched if parsed.row_wise else None
            if not check.fires:
                outcome.status = "not_fired"
            elif row.channel == "chat":
                message = alert_messages.build(content)
                owner = self.s.act_as(next(n for n, i in self.s.ids.items() if i == row.created_by), at)
                clock.freeze(at + timedelta(seconds=took))
                for entry in outcome.recipients:
                    chat_messages.post_as(self.db, row.organization_id, owner.user.id, int(entry), message.short,
                                          source="alert", source_id=row.id)  # fmt: skip
                    posted = int(entry)
                outcome.sent_to = list(outcome.recipients)
            else:
                stem = f"{row.name} - {at.date().isoformat()}"
                outcome.attachment_name = stem + (".svg" if row.format == "image" else f".{row.format}")
                outcome.attachment_bytes = self.rng.randint(540, 570) if row.format == "image" else \
                    self.rng.randint(900, 2400)  # fmt: skip
                outcome.sent_to = list(outcome.recipients)
        else:
            board = self.db.get(Dashboard, row.dashboard_id)
            took = self.rng.uniform(9, 26)
            problem = FAILED_RUNS.get((row.name, at))
            if problem:
                outcome.status, outcome.error, took = "failed", problem, 180 + self.rng.uniform(1, 4)
            else:
                outcome.attachment_name = f"{board.name} - {at.date().isoformat()}.pdf"
                outcome.attachment_bytes = int(PDF_SIZE.get(board.name, 200_000) * self.rng.uniform(0.9, 1.12))
                outcome.sent_to = list(outcome.recipients)
        clock.freeze(at + timedelta(seconds=took))
        alert_service.log_delivery(self.db, organization_id=row.organization_id, alert_id=row.id, trigger="schedule",
                                   channel=row.channel, outcome=outcome, started_at=at)  # fmt: skip
        self.last[row.id] = (at + timedelta(seconds=took), outcome.status, outcome.error)
        if outcome.status == "sent":
            self.fired[row.id] = at + timedelta(seconds=took)
        self.counts[outcome.status] += 1
        return posted

    def finish(self) -> None:
        """Each alert's "Last run" is its latest run, unless something today was later. Next runs stay as they are."""
        for alert_id, (at, status, error) in self.last.items():
            self.db.execute(text("""
                UPDATE alerts SET last_run_at = :at, last_status = :st, last_error = :er
                WHERE id = :i AND (last_run_at IS NULL OR last_run_at < :at)"""),
                {"at": at, "st": status, "er": error if status == "failed" else None, "i": alert_id})  # fmt: skip
        for alert_id, at in self.fired.items():
            self.db.execute(text("""UPDATE alerts SET last_triggered_at = :at
                                    WHERE id = :i AND (last_triggered_at IS NULL OR last_triggered_at < :at)"""),
                            {"at": at, "i": alert_id})  # fmt: skip


# --- SQL editor: Run history ------------------------------------------------------------------------------------------
# Every distinct statement a person runs goes through the SQL editor's own service (sqllab.inline.run) once, with the
# clock at that moment, so its status, row count and error are the database's real answer; running the same
# statement again later is a copy of that row at the new time. Times are set from how heavy the query is: most take
# a fraction of a second to three seconds, a few heavy ones ten to forty. Rows the app wrote today while build.py ran
# (board and chart loads, the first SQL runs) are moved to the days they belong to, and get times too.

SQL_FIRST = date(2025, 2, 4)
SQL_LAST = date(2026, 12, 24)
LITERAL = re.compile(r"(DATE|TIMESTAMP) '(\d{4})-(\d{2})-(\d{2})")
HEAVY = re.compile(r"JOIN|app_sessions|WITH ", re.IGNORECASE)
SALES = [(date(2025, 9, 26), date(2025, 10, 19)), (date(2026, 10, 16), date(2026, 11, 6))]
BYPASS = "security_policies.bypass"


def _workday(day: date) -> bool:
    on_sale = any(a <= day <= b for a, b in SALES)
    return day.weekday() < 5 or (on_sale and day.weekday() == 5)


def _as_of(sql: str, how: str, day: date) -> str:
    """The saved statement as it was run on `day` (see SAVED_HABITS)."""
    if how == "rolling":
        since = (day - timedelta(days=90)).isoformat()
        return LITERAL.sub(lambda m: f"{m.group(1)} '{since}", sql)
    if how == "year":
        found = [date(int(y), int(mo), int(d)) for _k, y, mo, d in LITERAL.findall(sql)]
        back = 0
        while found and min(found).replace(year=min(found).year - back) >= day:
            back += 1
        return LITERAL.sub(lambda m: f"{m.group(1)} '{int(m.group(2)) - back}-{m.group(3)}-{m.group(4)}", sql)
    return sql


def _duration(rng: random.Random, sql: str, status: str, weight: str | None = None) -> int:
    """Milliseconds: a failed statement answers fast; a heavy query (joins, the app data) now and then takes 10-40 s."""
    if status != "success":
        return rng.randint(20, 240)
    weight = weight or ("heavy" if HEAVY.search(sql) else "medium" if "GROUP BY" in sql.upper() else "light")
    if weight == "heavy" and rng.random() < 0.06:
        return rng.randint(10_000, 40_000)
    median = {"light": 160, "medium": 520, "heavy": 1300}[weight]
    return int(min(3000, max(80, rng.lognormvariate(0, 0.55) * median)))


class SqlRuns:
    def __init__(self, space: Workspace) -> None:
        self.s, self.db = space, space.db
        self.rng = random.Random(20250204)
        self.conns = {c.name: c.id for c in self.db.scalars(select(Connection))}
        self.seen: dict[tuple[int, int, str | None, str], int] = {}  # (person, source, schema, SQL) -> a row id
        self.counts: dict[str, int] = defaultdict(int)
        for row in self.db.scalars(select(QueryHistory).where(QueryHistory.source == "sql_lab")):
            self.seen.setdefault((row.user_id, row.connection_id, row.schema_name, row.sql_text), row.id)

    def run(self, person: str, at: datetime, source: str, schema: str, sql: str, weight: str | None = None) -> str:
        """One run; returns its status."""
        uid, conn = self.s.ids[person], self.conns[source]
        key = (uid, conn, schema, sql)
        if key in self.seen:
            first = self.db.get(QueryHistory, self.seen[key])
            took = _duration(self.rng, sql, first.status, weight)
            self.db.execute(text("""
                INSERT INTO query_history (organization_id, user_id, user_name, user_email, connection_id,
                    connection_name, schema_name, sql_text, status, duration_ms, row_count, error_message, source,
                    created_at, finished_at)
                SELECT organization_id, user_id, user_name, user_email, connection_id, connection_name, schema_name,
                    sql_text, status, :ms, row_count, error_message, source, :at, :done
                FROM query_history WHERE id = :i"""),
                {"ms": took, "at": at, "done": at + timedelta(milliseconds=took), "i": first.id})  # fmt: skip
            self.counts[first.status] += 1
            return first.status
        auth = self.s.act_as(person, at)
        before = self.db.scalar(select(func.max(QueryHistory.id))) or 0
        body = RunIn(connection_id=conn, sql=sql, schema=schema, inline=True, record_history=True, fetch_size=500)
        with contextlib.suppress(ApiError):  # a failed or refused run still has its history row
            sql_inline.run(self.db, self.s.org, uid, auth.can(BYPASS), body)
        self.db.rollback()  # nothing else is pending; the service committed its row
        row = self.db.scalar(select(QueryHistory).where(QueryHistory.user_id == uid, QueryHistory.id > before,
                                                        QueryHistory.source == "sql_lab"))  # fmt: skip
        if row is None:  # refused before it ran (an access rule): the editor keeps no row for that
            self.counts["refused, no row"] += 1
            return "refused"
        took = _duration(self.rng, sql, row.status, weight)
        row.duration_ms, row.finished_at = took, at + timedelta(milliseconds=took)
        self.db.commit()
        self.seen[key] = row.id
        self.counts[row.status] += 1
        self.counts["run for real"] += 1
        return row.status


def _sql_plans(space: Workspace) -> list[tuple[datetime, str, str, str, str, str | None, int]]:
    """Every run from February 2025 to 24 December 2026: (when, who, source, schema, SQL, weight, order)."""
    rng = random.Random(20250205)
    saved = {name: (spec[0], spec[1], spec[2], spec[3]) for name, spec in SAVED_QUERIES.items()}
    saved.update({name: ("Meera Iyer", at, (source, schema), sql) for name, (at, source, schema, sql)
                  in MEERA_QUERIES.items()})  # fmt: skip
    people = dict(SAVED_RUNS) | {name: ["Meera Iyer"] for name in MEERA_QUERIES}
    out: list[tuple[datetime, str, str, str, str, str | None, int]] = []
    day = SQL_FIRST
    while day <= SQL_LAST:
        if not _workday(day):
            day += timedelta(days=1)
            continue
        recent = day >= SQL_LAST - timedelta(days=30)
        boost = (1.5 if any(a <= day <= b for a, b in SALES) else 1.0) * (1.8 if recent else 1.0)
        growth = 0.75 + 0.5 * (day - SQL_FIRST).days / (SQL_LAST - SQL_FIRST).days
        noon = datetime.combine(day, datetime.min.time(), IST)
        for person, rate in SQL_RATE.items():
            if not space.here(person, noon + timedelta(hours=10)) or rng.random() > rate * boost * growth:
                continue
            choices: list[tuple[str, str, str, str | None, list[tuple[str, str]]]] = []
            for who, key, sql, slips in DAILY_SQL:
                if person in who:
                    filled = sql.format(week_ago=(day - timedelta(days=7)).isoformat(),
                                        yesterday=(day - timedelta(days=1)).isoformat(),
                                        month_start=day.replace(day=1).isoformat())  # fmt: skip
                    choices += [(*SOURCES[key], filled, None, slips)] * 2
            for name, (owner, made, (source, schema), sql) in saved.items():
                how, last, weight = SAVED_HABITS[name]
                if person not in people.get(name, []) or when(made).date() > day:
                    continue
                if last and day > date.fromisoformat(last):
                    continue
                choices += [(source, schema, _as_of(sql, how, day), weight, [])] * (2 if person == owner else 1)
            if not choices:
                continue
            at = noon + timedelta(hours=rng.choice([9, 10, 10, 11, 11, 12, 14, 15, 15, 16, 17, 18]),
                                  minutes=rng.randint(0, 59))  # fmt: skip
            for _ in range(1 + min(3, int(rng.expovariate(1.4)))):
                source, schema, sql, weight, slips = rng.choice(choices)
                if slips and rng.random() < 0.07:
                    typed, right = rng.choice(slips)
                    out.append((at, person, source, schema, sql.replace(right, typed), weight, 0))
                    at += timedelta(seconds=rng.randint(40, 180))
                out.append((at, person, source, schema, sql, weight, 1))
                at += timedelta(minutes=rng.randint(2, 25))
        day += timedelta(days=1)
    return sorted(out, key=lambda p: (p[0], p[6]))


def _cluster(rows: list[Any], gap: float = 20.0) -> list[list[Any]]:
    """Rows a person's one action made (a board load, a chart preview): their times sit seconds apart."""
    groups: list[list[Any]] = []
    for row in sorted(rows, key=lambda r: (r.user_id or 0, r.created_at)):
        last = groups[-1][-1] if groups else None
        if (
            last is not None
            and last.user_id == row.user_id
            and (row.created_at - last.created_at).total_seconds() < gap
        ):
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups


def _move_today(space: Workspace, runs: SqlRuns) -> None:
    """The rows build.py's own runs wrote today go to the days they belong to."""
    db, rng = space.db, random.Random(20261226)
    today = datetime(2026, 12, 26, tzinfo=IST)
    names = {i: n for n, i in space.ids.items()}
    ad_hoc = {(who, sql): when(at) for who, at, _where, sql in AD_HOC}

    def working_moment(person: str, start: date, end: date) -> datetime:
        start = max(start, space.joined[person].date() + timedelta(days=1))
        if person in space.left:
            end = min(end, space.left[person].date() - timedelta(days=1))
        if end < start:  # the window closed before they left or opened late: the weeks before its end
            start = end - timedelta(days=30)
        for _ in range(200):
            day = start + timedelta(days=rng.randint(0, max(0, (end - start).days)))
            if _workday(day):
                break
        return datetime.combine(day, datetime.min.time(), IST) + timedelta(hours=rng.randint(9, 18),
                                                                          minutes=rng.randint(0, 59))  # fmt: skip

    moved = 0
    todays = list(db.scalars(select(QueryHistory).where(QueryHistory.created_at >= today)))
    for row in [r for r in todays if r.source == "sql_lab"]:
        person = names[row.user_id]
        at = ad_hoc.get((person, row.sql_text))
        if at is None:
            name = next((n for n, spec in SAVED_QUERIES.items() if spec[3] == row.sql_text), None)
            how, last, _weight = SAVED_HABITS[name] if name else ("fixed", None, "")
            start = when(SAVED_QUERIES[name][1]).date() if name else SQL_FIRST
            end = date.fromisoformat(last) if last else SQL_LAST
            literals = [date(int(y), int(mo), int(d)) for _k, y, mo, d in LITERAL.findall(row.sql_text)]
            if literals and how == "year":  # as saved: run once its year has started
                start = max(start, min(literals) + timedelta(days=1))
            elif literals and how == "rolling":  # as saved: about 90 days after its first day
                start, end = min(literals) + timedelta(days=84), min(end, min(literals) + timedelta(days=96))
            at = working_moment(person, start, end)
        took = _duration(rng, row.sql_text, row.status)
        row.created_at, row.finished_at, row.duration_ms = at, at + timedelta(milliseconds=took), took
        moved += 1
    windows = {"dashboard": 30, "chart": 60, "dataset_preview": 0, "verified_answer": 0}
    for source, days in windows.items():
        for group in _cluster([r for r in todays if r.source == source]):
            person = names.get(group[0].user_id, "Zoya Mirza")
            if source == "verified_answer":
                start = datetime(2026, 10, 1, 15, 8, tzinfo=IST) + timedelta(minutes=30 * moved % 60)
            elif days == 0:  # dataset previews: while the datasets were set up
                start = working_moment(person, date(2025, 2, 10), date(2025, 9, 30))
            else:
                start = working_moment(person, SQL_LAST - timedelta(days=days), SQL_LAST)
            base = group[0].created_at
            for row in group:
                took = _duration(rng, row.sql_text, row.status, "medium")
                row.created_at = start + (row.created_at - base)
                row.finished_at, row.duration_ms = row.created_at + timedelta(milliseconds=took), took
                moved += 1
    for row in db.scalars(select(QueryHistory).where(QueryHistory.duration_ms.is_(None))):
        took = _duration(rng, row.sql_text, row.status, "medium")
        row.duration_ms, row.finished_at = took, row.created_at + timedelta(milliseconds=took)
    db.commit()
    print("rows moved off today:", moved)


def sql_history() -> None:
    space = open_workspace()
    db = space.db
    try:
        runs = SqlRuns(space)
        if db.scalar(select(func.count()).select_from(QueryHistory).where(QueryHistory.source == "sql_lab",
                                                                         QueryHistory.created_at < CUT)):  # fmt: skip
            print("Run history already goes back before the cut; not writing it again")
            return
        _move_today(space, runs)
        plans = _sql_plans(space)
        print("runs to write:", len(plans))
        for i, (at, person, source, schema, sql, weight, _order) in enumerate(plans):
            runs.run(person, at, source, schema, sql, weight)
            if i % 50 == 0:
                db.commit()
            if i % 250 == 0:
                print(f"   {at:%Y-%m-%d} {dict(runs.counts)}", flush=True)
        db.commit()
        print("done:", dict(runs.counts))
    finally:
        clock.reset()
        forget_stats(space.org)
        db.close()


# --- Automations, Python runs, imports and syncs ----------------------------------------------------------------------
# Askboard keeps these logs for 90 days, so they start on 28 September 2026. The rows build.py's own runs wrote today
# are the pattern: each scheduled run is a copy of a real run of the same automation (its steps, and for a Python
# step its sandbox job and log lines), at the scheduled time, with the row counts the data had that morning. An old
# dataset import keeps no files (Askboard prunes them), so the copies have none; the newest one is today's and
# carries the current files, as the real current import did.


def _swap(value: Any, swaps: list[tuple[str, str]]) -> Any:
    """`value` with each (old, new) text replaced, through JSON for lists and dicts."""
    if value is None or not swaps:
        return value
    out = value if isinstance(value, str) else json.dumps(value)
    for old, new in swaps:
        out = out.replace(old, new)
    return out if isinstance(value, str) else json.loads(out)


def _job_copy(db: Any, job_id: str, at: datetime, rng: random.Random, user_id: int | None = None,
              swaps: list[tuple[str, str]] | None = None, rows: int | None = None) -> str:  # fmt: skip
    """A copy of a finished Python job started at `at`, with its log lines; returns the new id. Askboard keeps a job's
    outputs 30 days, so an older copy has none (its job row still says how many it made), and a newer one shares the
    real job's files. `swaps` rewrites what the log and the outputs say (a row count, the day's order dates)."""
    job = db.get(PythonLabJob, job_id, populate_existing=True)  # read afresh: moves are plain SQL
    new = new_job_id()
    start = at + timedelta(seconds=rng.uniform(0.4, 1.8))
    took = (job.finished_at - job.started_at) * rng.uniform(0.85, 1.25)
    shift = start - job.started_at
    db.execute(text("""
        INSERT INTO python_lab_jobs (id, organization_id, user_id, status, source, script_id, script_name,
            script_version, environment_id, code, inputs, parameters, limits, error_message, error, result,
            duration_ms, artifact_count, resource_usage, cancel_requested, cancelled_by, log_bytes, log_truncated,
            celery_task_id, container_id, expires_at, created_at, started_at, finished_at)
        SELECT :new, organization_id, COALESCE(:uid, user_id), status, source, script_id, script_name, script_version,
            environment_id, code, CAST(:inputs AS jsonb), parameters, limits, error_message, error, result,
            (duration_ms * :k)::int, artifact_count, resource_usage, cancel_requested, cancelled_by, log_bytes,
            log_truncated, NULL, NULL, expires_at, :at, :start, :done
        FROM python_lab_jobs WHERE id = :old"""),
        {"new": new, "uid": user_id, "k": took / (job.finished_at - job.started_at), "at": at, "start": start,
         "done": start + took, "old": job_id, "inputs": json.dumps(_swap(job.inputs, swaps or []))})  # fmt: skip
    logs = db.execute(text("SELECT organization_id, seq, ts, stream, text, cell_id FROM python_lab_job_logs "
                           "WHERE job_id = :j ORDER BY seq"), {"j": job_id}).all()  # fmt: skip
    if logs:
        db.execute(text("""INSERT INTO python_lab_job_logs (organization_id, job_id, seq, ts, stream, text, cell_id)
                           VALUES (:o, :j, :seq, :ts, :stream, :text, :cell)"""),
                   [{"o": r[0], "j": new, "seq": r[1], "ts": r[2] + shift, "stream": r[3],
                     "text": _swap(r[4], swaps or []), "cell": r[5]} for r in logs])  # fmt: skip
    if clock.now() - start < timedelta(days=30):
        outputs = db.execute(text("SELECT id, preview FROM python_lab_artifacts WHERE job_id = :j"), {"j": job_id})
        for artifact_id, preview in outputs.all():
            db.execute(text("""
                INSERT INTO python_lab_artifacts (id, organization_id, job_id, position, kind, name, mime_type,
                    byte_size, row_count, schema, preview, storage_path, contains_pii, created_at, expires_at)
                SELECT gen_random_uuid(), organization_id, :new, position, kind, name, mime_type, byte_size,
                    COALESCE(:rows, row_count), schema, CAST(:preview AS jsonb), storage_path, contains_pii,
                    created_at + :shift, expires_at
                FROM python_lab_artifacts WHERE id = :a"""),
                {"new": new, "shift": shift, "a": artifact_id, "rows": rows,
                 "preview": json.dumps(_swap(preview, swaps or []))})  # fmt: skip
    return new


def _move_job_to(db: Any, job_id: str, at: datetime, user_id: int | None = None,
                 swaps: list[tuple[str, str]] | None = None, rows: int | None = None) -> None:  # fmt: skip
    """Move a job (its log lines and outputs too) to start at `at`; expiry dates stay as they are."""
    job = db.get(PythonLabJob, job_id, populate_existing=True)  # read afresh: moves are plain SQL
    shift = at - job.created_at
    db.execute(text("UPDATE python_lab_job_logs SET ts = ts + :s WHERE job_id = :j"), {"s": shift, "j": job_id})
    db.execute(text("UPDATE python_lab_artifacts SET created_at = created_at + :s WHERE job_id = :j"),
               {"s": shift, "j": job_id})  # fmt: skip
    db.execute(text("""UPDATE python_lab_jobs SET created_at = created_at + :s, started_at = started_at + :s,
                       finished_at = finished_at + :s, user_id = COALESCE(:u, user_id) WHERE id = :j"""),
               {"s": shift, "u": user_id, "j": job_id})  # fmt: skip
    if swaps:
        for log_id, line in db.execute(text("SELECT id, text FROM python_lab_job_logs WHERE job_id = :j"),
                                       {"j": job_id}).all():  # fmt: skip
            db.execute(text("UPDATE python_lab_job_logs SET text = :t WHERE id = :i"),
                       {"t": _swap(line, swaps), "i": log_id})  # fmt: skip
        for artifact_id, preview in db.execute(text("SELECT id, preview FROM python_lab_artifacts WHERE job_id = :j"),
                                               {"j": job_id}).all():  # fmt: skip
            db.execute(text("UPDATE python_lab_artifacts SET preview = CAST(:p AS jsonb), "
                            "row_count = COALESCE(:r, row_count) WHERE id = :i"),
                       {"p": json.dumps(_swap(preview, swaps)), "r": rows, "i": artifact_id})  # fmt: skip


class Flows:
    """Run history for the three automations."""

    def __init__(self, space: Workspace) -> None:
        self.s, self.db = space, space.db
        self.rng = random.Random(20261110)
        self.flows = {w.name: w for w in self.db.scalars(select(Workflow))}
        self.counts: dict[str, int] = defaultdict(int)
        with psycopg.connect(SHOP_URL) as pg:
            self.daily_pairs = dict(
                pg.execute("""
                SELECT order_date, COUNT(DISTINCT category_group) FROM order_lines
                WHERE status <> 'Cancelled' AND order_date >= DATE '2026-01-01' GROUP BY 1""").fetchall()
            )
            self.cod_days = dict(
                pg.execute("""
                SELECT order_date, COUNT(*) FROM orders WHERE payment_method = 'Cash on delivery'
                  AND order_date >= DATE '2026-11-01' GROUP BY 1""").fetchall()
            )
            self.low_stock = pg.execute("""
                SELECT snapshot_date, COUNT(*) FILTER (WHERE days_of_cover < 45) FROM inventory_snapshots
                GROUP BY 1 ORDER BY 1""").fetchall()

    def rows_for(self, name: str, at: datetime) -> tuple[int | None, list[int | None]]:
        """(rows the run wrote, rows out of each step) as the data stood at `at`."""
        day = at.date()
        if name.startswith("Daily sales"):
            n = sum(v for d, v in self.daily_pairs.items() if d < day)
            return n, [n, n]
        if name.startswith("COD orders"):
            back = 2 if day.weekday() == 0 else 1  # on Monday, Saturday's and Sunday's orders
            n = sum(self.cod_days.get(day - timedelta(days=i), 0) for i in range(1, back + 1))
            kept = max(1, int(n * self.rng.uniform(0.33, 0.42)))
            return None, [n, kept, kept]
        n = next((c for d, c in reversed(self.low_stock) if d <= day), 0)
        return None, [n, n, n]

    def renumber(self, workflow_id: int, rows: list[tuple[datetime, int]], first: int) -> None:
        """Number the runs in time order from `first` (out of the way first, the numbers are unique)."""
        self.db.execute(text("UPDATE workflow_runs SET number = number + 100000 WHERE workflow_id = :w"),
                        {"w": workflow_id})  # fmt: skip
        for n, (_at, run_id) in enumerate(sorted(rows), start=first):
            self.db.execute(text("UPDATE workflow_runs SET number = :n WHERE id = :i"), {"n": n, "i": run_id})

    def place(self, run_id: int, at: datetime, trigger: str | None = None, copy: bool = False) -> int:
        """Put a run (or a copy of it) at `at`, with its steps; returns the run's id."""
        db, rng = self.db, self.rng
        run = db.get(WorkflowRun, run_id, populate_existing=True)
        flow = db.get(Workflow, run.workflow_id)
        written, outs = self.rows_for(flow.name, at)
        scale = rng.uniform(0.8, 1.3)
        steps = list(db.scalars(select(WorkflowRunStep).where(WorkflowRunStep.run_id == run_id)
                                .order_by(WorkflowRunStep.id)))  # fmt: skip
        start = at + timedelta(seconds=rng.uniform(0.05, 0.9))
        if copy:
            new = db.execute(text("""
                INSERT INTO workflow_runs (organization_id, workflow_id, number, version, trigger, is_dry_run, status,
                    skip_reason, attempt, retry_of_run_id, run_as_user_id, started_by, queued_at, started_at,
                    finished_at, duration_ms, rows_written, error, celery_task_id)
                SELECT organization_id, workflow_id, 200000 + :tag, version, :trigger, is_dry_run, status, skip_reason,
                    attempt, NULL, run_as_user_id, NULL, :at, :start, :start, duration_ms, rows_written, error, NULL
                FROM workflow_runs WHERE id = :i RETURNING id"""),
                {"tag": rng.randint(1, 99999), "trigger": trigger or "schedule", "at": at, "start": start,
                 "i": run_id}).scalar_one()  # fmt: skip
        else:
            new = run_id
            db.execute(text("UPDATE workflow_runs SET queued_at = :at, started_at = :start, trigger = CAST(:t AS "
                            "varchar), "
                            "started_by = CASE WHEN CAST(:t AS varchar) = 'schedule' THEN NULL ELSE started_by END "
                            "WHERE id = :i"),
                       {"at": at, "start": start, "t": trigger or run.trigger, "i": run_id})  # fmt: skip
        clock_at, before, was = start, None, None  # rows out of the step before: now, and in the real run
        for step, rows in zip(steps, outs + [None] * len(steps), strict=False):
            took = int((step.duration_ms or 5) * scale) if step.status != "skipped" else None
            job = step.python_job_id
            if job:
                # the scoring step's log says how many orders came in, and its output names their day
                day = at.date() - timedelta(days=1)
                swaps = [(f"({was} rows)", f"({before} rows)"), (f"/runs/{run_id}/", f"/runs/{new}/")]
                swaps += [(f"2026-12-{d}", day.isoformat()) for d in (23, 24, 25)]
                swaps += [(f"TT2612{d}", f"TT{day:%y%m%d}") for d in (23, 24, 25)]
                kept = rows if step.rows_out is not None else None
                if copy:
                    job = _job_copy(db, job, clock_at, rng, swaps=swaps, rows=kept)
                else:
                    _move_job_to(db, job, clock_at, swaps=swaps, rows=kept)
            begun = clock_at if step.status != "skipped" else None
            ended = clock_at + timedelta(milliseconds=took) if took is not None else None
            values = {"run": new, "begun": begun, "ended": ended, "took": took, "job": job,
                      "in": before if step.rows_in is not None else None,
                      "out": rows if step.rows_out is not None else None, "i": step.id}  # fmt: skip
            before = rows if step.rows_out is not None else before
            was = step.rows_out
            if copy:
                db.execute(
                    text("""
                    INSERT INTO workflow_run_steps (organization_id, run_id, node_id, node_name, node_type, status,
                        skip_reason, rows_in, rows_out, started_at, finished_at, duration_ms, error, sample,
                        python_job_id)
                    SELECT organization_id, :run, node_id, node_name, node_type, status, skip_reason, :in, :out,
                        :begun, :ended, :took, error, sample, :job FROM workflow_run_steps WHERE id = :i"""),
                    values,
                )
            else:
                db.execute(text("""UPDATE workflow_run_steps SET rows_in = :in, rows_out = :out, started_at = :begun,
                                   finished_at = :ended, duration_ms = :took, python_job_id = :job
                                   WHERE id = :i AND run_id = :run"""), values)  # fmt: skip
            if ended is not None:
                clock_at = ended + timedelta(milliseconds=rng.randint(15, 60))
        total = int((clock_at - start).total_seconds() * 1000)
        db.execute(text("UPDATE workflow_runs SET finished_at = :end, duration_ms = :ms, rows_written = "
                        "CASE WHEN rows_written IS NULL THEN NULL ELSE CAST(:w AS bigint) END WHERE id = :i"),
                   {"end": clock_at, "ms": total, "w": written, "i": new})  # fmt: skip
        self.counts[flow.name[:12]] += 1
        return new


def _schedule(cron: str, start: datetime, stop: datetime) -> list[datetime]:
    runs, out = croniter(cron, start - timedelta(seconds=1)), []
    at = runs.get_next(datetime)
    while at < stop:
        out.append(at)
        at = runs.get_next(datetime)
    return out


def _automation_runs(space: Workspace, now: datetime) -> dict[int, list[tuple[datetime, int]]]:
    """Every automation run since 28 September; returns workflow id -> [(when, run id)] for the imports."""
    db, flows = space.db, Flows(space)
    out: dict[int, list[tuple[datetime, int]]] = {}
    for name, flow in flows.flows.items():
        runs = list(db.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == flow.id)
                               .order_by(WorkflowRun.id)))  # fmt: skip
        mine = [r for r in runs if r.run_as_user_id != space.ids["Meera Iyer"]]  # Meera's runs are her own
        placed: list[tuple[datetime, int]] = [(r.started_at, r.id) for r in runs if r not in mine]
        # The copies come first, while the real run they copy still says what it said today
        if name.startswith("Daily sales"):
            # build.py's three runs are Prakash's manual re-runs; the rest are the 5:45 schedule
            for at in _schedule(flow.schedule_cron, CUT, now):
                placed.append((at, flows.place(mine[0].id, at, "schedule", copy=True)))
            for r, stamp in zip(mine, ["2026-10-17 06:20", "2026-11-07 09:10", "2026-12-01 10:05"], strict=False):
                placed.append((when(stamp), flows.place(r.id, when(stamp))))
            first = (CUT.date() - date(2025, 11, 19)).days + 2  # one run on the day it was made, then daily
        elif name.startswith("COD orders"):
            # made and fixed on 10 November (two failures on a column name, one on Decimal numbers), then Mon-Sat 7:00
            good = next(r for r in mine if r.status == "succeeded")
            for at in _schedule(flow.schedule_cron, when("2026-11-11 00:00"), now):
                placed.append((at, flows.place(good.id, at, "schedule", copy=True)))
            stamps = ["2026-11-10 15:40", "2026-11-10 16:05", "2026-11-10 16:25", "2026-11-10 17:05"]
            for r, stamp in zip(mine, stamps, strict=False):
                placed.append((when(stamp), flows.place(r.id, when(stamp))))
            first = 1
        else:
            # Mondays at 8:00; build.py's four runs are the last four
            mondays = _schedule("0 8 * * 1", CUT, now)
            for at in mondays[: len(mondays) - len(mine)]:
                placed.append((at, flows.place(mine[0].id, at, "schedule", copy=True)))
            for r, at in zip(mine, mondays[-len(mine) :], strict=False):
                placed.append((at, flows.place(r.id, at, "schedule")))
            first = 2 + len(_schedule("0 8 * * 1", when("2026-07-13 12:00"), CUT))
        flows.renumber(flow.id, placed, first)
        latest = max(placed)
        last = db.get(WorkflowRun, latest[1], populate_existing=True)
        db.execute(text("UPDATE workflows SET last_run_at = :at, last_run_status = :st WHERE id = :i"),
                   {"at": last.started_at, "st": last.status, "i": flow.id})  # fmt: skip
        out[flow.id] = placed
        db.commit()
    print("automation runs:", dict(flows.counts))
    return out


def _lab_runs(space: Workspace) -> None:
    """Python editor runs since 28 September: build.py's runs at their days, and the scripts run again since."""
    db, rng = space.db, random.Random(20261029)
    jobs = {j.script_name: j for j in db.scalars(select(PythonLabJob).where(PythonLabJob.source == "lab"))}
    zoya, varun = space.ids["Zoya Mirza"], space.ids["Varun Saxena"]
    rto, lift = jobs["COD pincodes most likely to come back (RTO)"], jobs["App 5.0 conversion lift, tested"]
    denim = jobs["Rivet & Row jeans: size feedback by month"]
    _move_job_to(db, rto.id, when("2026-10-29 16:12"))
    _move_job_to(db, lift.id, when("2026-10-07 12:35"))
    # Shreya's script stayed in the library after she left; Zoya ran it for the December category review
    _move_job_to(db, denim.id, when("2026-12-09 14:50"), zoya)
    made = 0
    for stamp in ["2026-11-02 09:40", "2026-11-09 09:35", "2026-11-16 09:50", "2026-11-23 09:30", "2026-11-30 09:45",
                  "2026-12-07 09:40", "2026-12-14 10:05", "2026-12-21 09:35"]:  # fmt: skip
        _job_copy(db, rto.id, when(stamp), rng, zoya)
        made += 1
    for stamp, who in [("2026-11-18 15:10", varun), ("2026-10-08 11:20", space.ids["Aniket Deshpande"])]:
        _job_copy(db, lift.id, when(stamp), rng, who)
        made += 1
    db.commit()
    print("Python editor runs copied:", made)


def _imports(space: Workspace, flow_runs: dict[int, list[tuple[datetime, int]]], now: datetime) -> None:
    """Daily imports of the three copied datasets, and one import per run of the daily sales automation."""
    db, rng = space.db, random.Random(20261128)
    with psycopg.connect(SHOP_URL) as pg:
        lines = dict(pg.execute("SELECT order_date, COUNT(*) FROM order_lines GROUP BY 1").fetchall())
        parcels = dict(pg.execute("SELECT dispatched_at::date, COUNT(*) FROM shipments GROUP BY 1").fetchall())
        pairs = dict(
            pg.execute("""
            SELECT order_date, COUNT(DISTINCT category_group) FROM order_lines
            WHERE status <> 'Cancelled' AND order_date >= DATE '2026-01-01' GROUP BY 1""").fetchall()
        )
    sets = {d.name: d for d in db.scalars(select(Dataset))}
    every_line = sum(lines.values())

    def before(counts: dict[date, int], day: date) -> int:
        return sum(v for k, v in counts.items() if k < day)

    plan = {  # dataset -> (its first import, the daily schedule, rows it had that morning)
        # the Order lines dataset leaves out a few statuses, so its count follows the table's in proportion
        "Order lines": ("2025-07-15 18:10", "0 6 * * *",
                        lambda d: before(lines, d) * sets["Order lines"].imported_row_count // every_line),
        "Shipments": ("2025-07-15 18:20", "15 6 * * *", lambda d: before(parcels, d)),
        "Category monthly scorecard": ("2025-06-11 12:05", "30 6 * * *",
                                       lambda d: 33 * ((d.year - 2025) * 12 + d.month)),
    }  # fmt: skip
    for name, (first, cron, rows) in plan.items():
        dataset = sets[name]
        current = db.get(DatasetImport, dataset.current_import_id)
        if current.created_at < CUT:
            print("imports already written for", name)
            continue
        made = _copy_imports(db, dataset, current, _schedule(cron, CUT, now), rows, rng, "schedule")
        _prune(db, current.id, when(first))
        print("imports for", name, len(made))
    # The daily sales dataset is written by its automation: one import per run, Prakash's re-runs included
    dataset = sets["Daily sales by category"]
    current = db.get(DatasetImport, dataset.current_import_id)
    placed = next(p for f, p in flow_runs.items() if db.get(Workflow, f).name.startswith("Daily sales"))
    if current.created_at >= CUT:
        olds = list(db.scalars(select(DatasetImport).where(DatasetImport.dataset_id == dataset.id)
                               .order_by(DatasetImport.id)))  # fmt: skip
        kinds = {at: db.get(WorkflowRun, run_id).trigger for at, run_id in placed}
        scheduled = sorted(at for at, kind in kinds.items() if kind == "schedule")
        manual = sorted(at for at, kind in kinds.items() if kind == "manual")
        made = _copy_imports(db, dataset, current, scheduled, lambda d: before(pairs, d), rng, "workflow",
                             lag=timedelta(milliseconds=350))  # fmt: skip
        for row, at in zip(olds, manual, strict=False):
            _prune(db, row.id, at + timedelta(milliseconds=380), before(pairs, at.date()))
        print("imports for the daily sales dataset", len(made))
    db.commit()


def _prune(db: Any, import_id: int, at: datetime, rows: int | None = None) -> None:
    """Move an import to `at` without its files, as Askboard leaves an import that is no longer the newest."""
    db.execute(text("""UPDATE dataset_imports SET storage_path = NULL, parts = '[]', created_at = :at, started_at = :at,
                           finished_at = :at + (finished_at - started_at),
                           row_count = COALESCE(:rows, row_count), rows_added = COALESCE(:rows, rows_added)
                       WHERE id = :i"""), {"at": at, "rows": rows, "i": import_id})  # fmt: skip


def _copy_imports(db: Any, dataset: Any, current: Any, times: list[datetime], rows: Any, rng: random.Random,
                  trigger: str, lag: timedelta = timedelta(seconds=0.2)) -> list[int]:  # fmt: skip
    """One import per time; the last carries the current files and becomes the dataset's current import."""
    made = []
    for n, at in enumerate(times):
        last = n == len(times) - 1
        count = int(rows(at.date()))
        took = timedelta(seconds=(current.finished_at - current.started_at).total_seconds() * rng.uniform(0.8, 1.2))
        made.append(db.execute(text("""
            INSERT INTO dataset_imports (organization_id, dataset_id, status, trigger, strategy, storage_path, parts,
                high_water_mark, row_count, rows_added, byte_size, schema, schema_drift, error, celery_task_id,
                created_by, created_at, started_at, finished_at)
            SELECT organization_id, dataset_id, status, CAST(:trigger AS varchar), strategy,
                CASE WHEN :last THEN storage_path ELSE NULL END, CASE WHEN :last THEN parts ELSE '[]' END,
                high_water_mark, CASE WHEN :last THEN row_count ELSE CAST(:rows AS bigint) END,
                CASE WHEN :last THEN rows_added ELSE CAST(:rows AS bigint) END,
                CASE WHEN :last THEN byte_size ELSE byte_size * CAST(:rows AS bigint) / GREATEST(row_count, 1) END,
                schema, schema_drift, error, NULL,
                CASE WHEN CAST(:trigger AS varchar) = 'workflow' THEN created_by ELSE NULL END,
                :at, :start, :end
            FROM dataset_imports WHERE id = :i RETURNING id"""),
            {"trigger": trigger, "last": last, "rows": count, "at": at + lag, "start": at + lag,
             "end": at + lag + took, "i": current.id}).scalar_one())  # fmt: skip
    if made:
        db.execute(text("UPDATE datasets SET current_import_id = :n, imported_at = :at, last_refreshed_at = :at WHERE "
                        "id = :d"),
                   {"n": made[-1], "at": times[-1] + lag, "d": dataset.id})  # fmt: skip
    return made


def _syncs(space: Workspace, now: datetime) -> None:
    """The app analytics source is synced every hour: one row per sync since 28 September, with the counts then."""
    db = space.db
    conn = db.scalar(select(Connection).where(Connection.name == "App analytics"))
    first = db.scalar(select(func.min(ConnectionSync.started_at)).where(ConnectionSync.connection_id == conn.id))
    if first is not None and first < CUT + timedelta(days=1):
        print("syncs already go back to the cut")
        return
    import pymongo

    with pymongo.MongoClient(MONGO_URL) as client:
        app = client["threadteak_app"]
        counts = {}  # collection -> every document's time, in order, to count what had arrived by each sync
        for name, field_ in [("app_sessions", "started_at"), ("product_reviews", "created_at"),
                             ("push_campaigns", "sent_at")]:  # fmt: skip
            counts[name] = sorted(d[field_] for d in app[name].find({}, {field_: 1, "_id": 0}))
    real = list(db.scalars(select(ConnectionSync).where(ConnectionSync.connection_id == conn.id)
                           .order_by(ConnectionSync.started_at)))  # fmt: skip
    pattern = next(r for r in real if r.trigger == "schedule")
    minute = pattern.started_at.astimezone(IST).minute
    rng = random.Random(20260929)
    at = CUT.replace(minute=minute, second=14)
    stop = min(r.started_at for r in real if r.trigger == "schedule") - timedelta(minutes=5)
    rows = []
    import bisect

    while at < stop:
        moment = at.astimezone(UTC).replace(tzinfo=None)
        tables = [{"name": n, "rows": bisect.bisect_left(v, moment)} for n, v in counts.items()]
        took = timedelta(seconds=rng.uniform(3.6, 5.4))
        rows.append({"o": space.org, "c": conn.id, "at": at, "end": at + took, "t": json.dumps(tables),
                     "n": sum(t["rows"] for t in tables)})  # fmt: skip
        at += timedelta(hours=1)
    db.execute(
        text("""INSERT INTO connection_syncs (organization_id, connection_id, trigger, status, started_at,
                           finished_at, tables, rows_total, error)
                       VALUES (:o, :c, 'schedule', 'success', :at, :end, CAST(:t AS jsonb), :n, NULL)"""),
        rows,
    )
    # Syncs are kept 90 days: the first sync, from the day the source was added, is gone
    db.execute(text("DELETE FROM connection_syncs WHERE connection_id = :c AND trigger = 'initial'"), {"c": conn.id})
    db.commit()
    print("syncs written:", len(rows))


def runs() -> None:
    space = open_workspace()
    db = space.db
    now = clock.now()
    try:
        done = db.scalar(select(func.count()).select_from(WorkflowRun).where(WorkflowRun.trigger == "schedule"))
        if done:
            print("automation runs already written; not again")
        else:
            flow_runs = _automation_runs(space, now)
            _lab_runs(space)
            _imports(space, flow_runs, now)
        _syncs(space, now)
    finally:
        clock.reset()
        forget_stats(space.org)
        db.close()


# --- Board views and public link opens --------------------------------------------------------------------------------
# Askboard keeps board view counts 400 days, so they start on 23 November 2025: one row per board, day and person
# (the board as a whole, `tab_key` null) and one per page they looked at ("" is the first page). Each person has the
# boards their job needs and a chance of opening each on a working day; the war room fills during the sale. Two
# random weeks of leave a year each. Public link and lobby screen opens are counted without a name, as Askboard does.

USAGE_FROM = date(2025, 11, 23)
WAR_ROOM_SALE = (date(2026, 10, 14), date(2026, 11, 8))
LEADERS = {"Harish Kamath": 0.85, "Lavanya Subramaniam": 0.7, "Tanya Fernandes": 0.5, "Meera Iyer": 0.45}
AUDIENCE: dict[str, dict[str, float]] = {  # board -> person -> chance of opening it on a working day
    "Executive overview": {**LEADERS, "Zoya Mirza": 0.3, "Neeraj Goyal": 0.3, "Manoj Yadav": 0.2,
                           "Rekha Venkatesh": 0.15, "Kunal Ahuja": 0.15, "Ira Bhattacharya": 0.15, "Divya Nair": 0.15,
                           "Varun Saxena": 0.15, "Aniket Deshpande": 0.15, "Siddharth Rao": 0.1,
                           "Prakash Iyengar": 0.1},
    "Growth & marketing": {"Tanya Fernandes": 0.65, "Siddharth Rao": 0.75, "Varun Saxena": 0.5, "Gautam Rawat": 0.65,
                           "Harish Kamath": 0.15, "Meera Iyer": 0.1, "Aniket Deshpande": 0.1},
    "App & funnel": {"Aniket Deshpande": 0.8, "Varun Saxena": 0.3, "Tanya Fernandes": 0.25, "Harish Kamath": 0.1,
                     "Meera Iyer": 0.1, "Siddharth Rao": 0.1},
    "Category performance": {"Kunal Ahuja": 0.7, "Ira Bhattacharya": 0.7, "Divya Nair": 0.7, "Shreya Banerjee": 0.6,
                             "Zoya Mirza": 0.2, "Harish Kamath": 0.15, "Lavanya Subramaniam": 0.1, "Meera Iyer": 0.1,
                             "Imran Shaikh": 0.1},
    "Supply chain & delivery": {"Manoj Yadav": 0.85, "Sunil Patil": 0.8, "Partha Dutta": 0.8, "Prakash Iyengar": 0.15,
                                "Zoya Mirza": 0.15, "Harish Kamath": 0.1, "Rekha Venkatesh": 0.1, "Meera Iyer": 0.1},
    "Returns & customer experience": {"Rekha Venkatesh": 0.8, "Imran Shaikh": 0.75, "Manoj Yadav": 0.15,
                                      "Kunal Ahuja": 0.1, "Ira Bhattacharya": 0.1, "Meera Iyer": 0.1,
                                      "Harish Kamath": 0.1},
    "Finance": {"Neeraj Goyal": 0.85, "Lavanya Subramaniam": 0.6, "Harish Kamath": 0.3, "Meera Iyer": 0.1,
                "Zoya Mirza": 0.05},
}  # fmt: skip
SATURDAY = {"Manoj Yadav", "Sunil Patil", "Partha Dutta", "Harish Kamath"}  # warehouses work Saturdays; so does the CEO
MORNING = {"Executive overview", "Supply chain & delivery", "Finance"}  # read first thing


def _war_room_chance(name: str, day: date) -> float:
    """Everyone watches the war room during the sale; a few look back at the review page in November."""
    first, last = WAR_ROOM_SALE
    if first <= day <= last:
        return 0.85 if name in LEADERS or name in AUDIENCE["Growth & marketing"] else 0.6
    if day <= last + timedelta(days=14):
        return 0.12
    return 0.01


def _leave(names: list[str], rng: random.Random) -> dict[str, set[date]]:
    """Two weeks of leave a year for each person (never in the sale)."""
    out: dict[str, set[date]] = defaultdict(set)
    for name in names:
        for year in (2026,):
            for _ in range(2):
                while True:
                    start = date(year, 1, 5) + timedelta(days=rng.randrange(0, 340))
                    if not any(a - timedelta(days=10) <= start <= b for a, b in SALES):
                        break
                out[name].update(start + timedelta(days=i) for i in range(rng.choice((5, 7, 9))))
    return out


def _open_time(rng: random.Random, day: date, board: str) -> datetime:
    """A time in the working day, earlier for the boards people read first thing."""
    minutes = (
        rng.gauss(10 * 60 + 15, 50) if board in MORNING and rng.random() < 0.7 else rng.uniform(9.5 * 60, 19.5 * 60)
    )
    minutes = min(max(minutes, 8.5 * 60), 21 * 60)
    return datetime(day.year, day.month, day.day, tzinfo=IST) + timedelta(minutes=minutes, seconds=rng.randrange(60))


def board_usage() -> None:
    space = open_workspace()
    db, rng = space.db, random.Random(20251123)
    try:
        done = db.scalar(text("SELECT COUNT(*) FROM dashboard_usage_daily WHERE organization_id = :o AND day < :d"),
                         {"o": space.org, "d": date(2026, 12, 26)})  # fmt: skip
        if done:
            print("board views already written; not again")
            return
        tabs: dict[int, list[str]] = defaultdict(list)
        for board_id, key in db.execute(text("SELECT dashboard_id, key FROM dashboard_tabs WHERE organization_id = :o "
                                             "ORDER BY sort_order"), {"o": space.org}):  # fmt: skip
            tabs[board_id].append(key)
        leave = _leave(list(PEOPLE), rng)
        rows: dict[tuple[int, date, str | None, int | None], list[Any]] = {}

        def count(board_id: int, day: date, tab: str | None, user_id: int | None, at: datetime, n: int = 1) -> None:
            key = (board_id, day, tab, user_id)
            if key in rows:
                rows[key][0] += n
                rows[key][1] = max(rows[key][1], at)
            else:
                rows[key] = [n, at]

        day = USAGE_FROM
        while day < date(2026, 12, 26):
            for board, people in {**AUDIENCE, "Diwali 2026 sale war room": dict.fromkeys(PEOPLE, 0.0)}.items():
                board_id = space.boards[board]
                war_room = board == "Diwali 2026 sale war room"
                if war_room and day < WAR_ROOM_SALE[0]:
                    continue
                for name, chance in people.items():
                    moment = datetime(day.year, day.month, day.day, 12, tzinfo=IST)
                    if not space.here(name, moment) or day in leave[name]:
                        continue
                    working = _workday(day) or (day.weekday() == 5 and name in SATURDAY)
                    chance = _war_room_chance(name, day) if war_room else chance
                    if not working:
                        chance = chance * 0.12 if name in LEADERS else 0.0
                    if rng.random() >= chance:
                        continue
                    visits = 1 + (rng.random() < 0.3) + (war_room and day <= WAR_ROOM_SALE[1] and rng.random() < 0.5)
                    times = sorted(_open_time(rng, day, board) for _ in range(visits))
                    uid = space.ids[name]
                    for at in times:
                        count(board_id, day, None, uid, at)
                        count(board_id, day, "", uid, at)
                        for key in tabs.get(board_id, []):
                            # the other pages: the war room's review page only after the sale
                            if war_room and day <= WAR_ROOM_SALE[1]:
                                continue
                            if rng.random() < 0.45:
                                count(board_id, day, key, uid, at + timedelta(seconds=rng.randrange(20, 240)))
            day += timedelta(days=1)

        # Public opens of the war room: the media agency's link and the office lobby screen, during the sale
        links = {name: link_id for link_id, name in db.execute(text(
            "SELECT id, name FROM share_links WHERE organization_id = :o"), {"o": space.org})}  # fmt: skip
        war_room = space.boards["Diwali 2026 sale war room"]
        per_link: dict[int, dict[date, int]] = defaultdict(dict)
        last_open: dict[int, datetime] = {}
        day = date(2026, 10, 16)
        while day <= date(2026, 11, 20):
            for name, link_id in links.items():
                lobby = "lobby" in name.lower()
                if lobby:
                    opens = (1 + (rng.random() < 0.4)) if day <= WAR_ROOM_SALE[1] - timedelta(days=2) else 0
                else:
                    opens = rng.randint(3, 14) if day <= WAR_ROOM_SALE[1] else (rng.random() < 0.3) * rng.randint(1, 2)
                if not opens:
                    continue
                at = _open_time(rng, day, "Executive overview")
                per_link[link_id][day] = opens
                last_open[link_id] = max(last_open.get(link_id, at), at)
                count(war_room, day, None, None, at, opens)
                count(war_room, day, "", None, at, opens)
            day += timedelta(days=1)

        db.execute(text("""INSERT INTO dashboard_usage_daily
                               (organization_id, dashboard_id, day, tab_key, user_id, opens, last_opened_at)
                           VALUES (:o, :b, :d, :t, :u, :n, :at)"""),
                   [{"o": space.org, "b": b, "d": d, "t": t, "u": u, "n": n, "at": at}
                    for (b, d, t, u), (n, at) in rows.items()])  # fmt: skip
        db.execute(text("INSERT INTO share_link_opens_daily (organization_id, share_link_id, day, opens) "
                        "VALUES (:o, :l, :d, :n)"),
                   [{"o": space.org, "l": link, "d": d, "n": n} for link, days in per_link.items()
                    for d, n in days.items()])  # fmt: skip
        for link, days in per_link.items():
            db.execute(text("UPDATE share_links SET open_count = open_count + :n, last_opened_at = :at WHERE id = :l"),
                       {"n": sum(days.values()), "at": last_open[link], "l": link})  # fmt: skip
        db.commit()
        print("board view rows:", len(rows), "public link days:", sum(len(d) for d in per_link.values()))
    finally:
        db.close()


# --- Ask AI -----------------------------------------------------------------------------------------------------------
# Each question goes through Askboard's real answer loop and real tools (find_data, describe_dataset, query_dataset,
# render_chart, build_dashboard), so the steps, How I got this, the chart cards, the AI log and the Run history rows
# are the app's own. What decides the next step is a local stand-in for the model that follows the plan in asks.py:
# no provider is called and nothing is paid for. The workspace is switched to the free scripted model for the run
# and back to its default afterwards.

AI_SETTINGS_RUN = {"insight_ai_enabled": "true", "insight_ai_provider": "anthropic",
                   "insight_ai_model": ai_models.FAKE_MODEL}  # fmt: skip
AI_SETTINGS_AFTER = {"insight_ai_enabled": "true", "insight_ai_provider": "anthropic", "insight_ai_model": ""}


class Quiet:
    """Where an answer's live events would go (the browser's stream): nowhere, history has no audience."""

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        return None

    async def stopped(self) -> bool:
        return False


def _code_for(found: Any, name: str) -> str | None:
    """The dataset code next to `name` in a find_data or list_datasets result."""
    if isinstance(found, dict):
        if found.get("name") == name:
            codes = [v for v in found.values() if isinstance(v, str) and re.fullmatch(r"ds_[a-z2-7]+", v)]
            if codes:
                return codes[0]
        for value in found.values():
            code = _code_for(value, name)
            if code:
                return code
    elif isinstance(found, list):
        for item in found:
            code = _code_for(item, name)
            if code:
                return code
    return None


class Directed(ScriptedModel):
    """Plays the analyst's part for one planned question: look for the data, read the dataset, query it, draw the
    chart if asked, then answer in the words asks.py writes from the rows that came back."""

    provider = "anthropic"
    model = ai_models.DEFAULT_CLAUDE_MODEL

    def __init__(self, plan: dict[str, Any], codes: dict[str, str]) -> None:
        super().__init__(delay=0.0)
        self.plan = plan
        self.codes = codes  # dataset name -> code, kept for follow-ups in the same conversation
        self.rows: list[dict[str, Any]] | None = None
        self.problem: str | None = None

    def _next(self, params: dict[str, Any]) -> tuple[list[dict[str, Any]], str, float]:
        question, seen = _question_and_seen(params.get("messages", []))
        plan, name = self.plan, self.plan["dataset"]

        # No thinking block: a stored turn then reads like any finished answer, and a real model can carry on the
        # conversation later without meeting a signature it didn't write.
        def say(words: str) -> tuple[list[dict[str, Any]], str, float]:
            return [{"type": "text", "text": words}], "end_turn", 0.0

        def call(tool: str, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str, float]:
            use = {"type": "tool_use", "id": "toolu_01" + uuid.uuid4().hex[:22], "name": tool, "input": args}
            return [use], "tool_use", 0.0

        code = self.codes.get(name)
        if code is None:
            if not seen.did("find_data"):
                return call("find_data", {"question": question})
            code = _code_for(seen.result("find_data")[0], name)
            if code is None and not seen.did("list_datasets"):
                return call("list_datasets", {"q": name})
            code = code or _code_for(seen.result("list_datasets")[0], name)
            if code is None:
                self.problem = f"dataset {name} not found"
                return say(f"I couldn't find the {name} dataset.")
            self.codes[name] = code
        if not plan.get("follow") and not seen.did("describe_dataset"):
            return call("describe_dataset", {"dataset": code})
        if plan.get("board"):
            if not seen.did("build_dashboard"):
                tiles = [{"new_chart": {"dataset": code, **tile}, "w": 6} for tile in plan["board"]["tiles"]]
                return call("build_dashboard", {"name": plan["board"]["name"], "tiles": tiles})
            built, failed = seen.result("build_dashboard")
            if failed:
                self.problem = f"board: {built}"
                return say("I couldn't prepare the board.")
            return say(plan["prose"]([]))
        if not seen.did("query_dataset"):
            return call("query_dataset", {"dataset": code, **plan["query"]})
        result, failed = seen.result("query_dataset")
        if failed or not isinstance(result, dict):
            self.problem = f"query: {result}"
            return say("The query didn't run.")
        names = [str(c.get("name") if isinstance(c, dict) else c) for c in result.get("columns") or []]
        self.rows = [dict(zip(names, r, strict=False)) if isinstance(r, list) else r for r in result.get("rows") or []]
        if plan.get("chart") and not seen.did("render_chart"):
            return call("render_chart", {"result": _codes(result, "res")[0], **plan["chart"]})
        try:
            return say(plan["prose"](self.rows))
        except Exception as error:  # a wrong column name in asks.py: say so in the run's output
            self.problem = f"prose: {error!r} rows={self.rows[:3]}"
            return say("Here are the rows.")


def _ai_clear(space: Workspace) -> None:
    """A re-run starts clean: this workspace's conversations, their AI log rows and Run history rows, and the board
    the approved proposal made."""
    db = space.db
    ids = [
        i for (i,) in db.execute(text("SELECT id FROM ai_conversations WHERE organization_id = :o"), {"o": space.org})
    ]
    if ids:
        db.execute(text("DELETE FROM ai_activity WHERE organization_id = :o AND (conversation_id = ANY(:i) OR "
                        "conversation_id IS NULL)"), {"o": space.org, "i": ids})  # fmt: skip
        db.execute(text("DELETE FROM ai_approvals WHERE organization_id = :o"), {"o": space.org})
        db.execute(text("DELETE FROM ai_actions WHERE organization_id = :o"), {"o": space.org})
        db.execute(text("DELETE FROM ai_conversations WHERE organization_id = :o"), {"o": space.org})
    db.execute(text("DELETE FROM query_history WHERE organization_id = :o AND source = 'insight_ai'"), {"o": space.org})
    for plan in ASKS:
        if plan.get("board"):
            board = db.scalar(select(Dashboard).where(Dashboard.name == plan["board"]["name"]))
            if board is not None:
                titles = [t["title"] for t in plan["board"]["tiles"]]
                db.execute(text("DELETE FROM dashboards WHERE id = :i"), {"i": board.id})
                db.execute(text("DELETE FROM charts WHERE organization_id = :o AND name = ANY(:n)"),
                           {"o": space.org, "n": titles})  # fmt: skip
    db.commit()


def ai_settings(space: Workspace, values: dict[str, str]) -> None:
    clock.reset()
    for key, value in values.items():
        put_setting(space.db, space.org, space.ids["Prakash Iyengar"], key, value)
    space.db.commit()


def _prepare(auth: Any, conversation_id: int, question: str) -> Any:
    """Start one question, waiting out the 30-a-member-per-10-minutes limit when a rerun hits it."""
    while True:
        try:
            return stream.prepare(auth, conversation_id, AiAskIn(text=question))
        except ApiError as error:
            if error.status != 429:
                raise
            wait = int((error.details or {}).get("retry_after", 60)) + 2
            print(f"     question limit reached, waiting {wait} s")
            time.sleep(wait)


def ask_ai() -> None:
    space = open_workspace()
    db = space.db
    _ai_clear(space)
    ai_settings(space, AI_SETTINGS_RUN)
    rng = random.Random(20250312)
    conversation: AiConversation | None = None
    codes: dict[str, str] = {}
    try:
        for plan in ASKS:
            at = when(plan["at"])
            auth = space.act_as(plan["who"], at)
            if not plan.get("follow") or conversation is None:
                conversation, codes = conversations.create(db, auth, AiConversationIn()), {}
            prepared = _prepare(auth, conversation.id, plan["q"])
            prepared.job.caller = dataclasses.replace(prepared.job.caller, session_id=None)
            model = Directed(plan, codes)
            prepared.job.model = model
            try:
                asyncio.run(ai_loop.run_answer(prepared.job, Quiet()))
            finally:
                stream.release_lock(prepared.conversation_id, prepared.lock_token)
            done = at + timedelta(seconds=rng.randint(6, 24))
            db.execute(text("UPDATE ai_messages SET completed_at = :t WHERE id = :i"),
                       {"t": done, "i": prepared.assistant_message_id})  # fmt: skip
            db.execute(text("UPDATE ai_conversations SET last_message_at = :t, updated_at = :t WHERE id = :i"),
                       {"t": done, "i": conversation.id})  # fmt: skip
            db.commit()
            answer = db.get(AiMessage, prepared.assistant_message_id)
            db.refresh(answer)
            print(f"{plan['at']} {plan['who']}: {plan['q'][:60]} -> {answer.status}"
                  f"{' PROBLEM ' + str(model.problem) if model.problem else ''}")  # fmt: skip
            print("    ", (answer.content or "")[:400].replace("\n", " "))
            if plan.get("share"):
                space.act_as(plan["who"], when(plan["share"]))
                conversations.update(
                    db, auth, db.get(AiConversation, conversation.id), AiConversationPatch(is_shared=True)
                )
                db.commit()
            if plan.get("approve"):
                token = next((b.get("token") for b in answer.blocks or [] if b.get("type") == "approval"), None)
                if token is None:
                    print("     no approval card to approve")
                else:
                    approved = approvals.approve(db, space.act_as(plan["who"], when(plan["approve"])), token)
                    print("     approved:", approved.get("status"), str(approved.get("result") or "")[:200])
    finally:
        clock.reset()
        ai_settings(space, AI_SETTINGS_AFTER)
        forget_stats(space.org)
        db.close()


# --- Favorites, saved views and Meera's own work ----------------------------------------------------------------------
# Meera is the owner admin, whose account is the founder's own: nothing signs in as her. Her saved queries and her
# Python script are written here through the same service functions the routes call, with the clock set to the day.


def _starred(space: Workspace) -> tuple[int, int]:
    """Board and chart favorites, each on the day the person starred it."""
    db, boards_made, charts_made = space.db, 0, 0
    charts = {c.name: c for c in db.scalars(select(Chart))}
    for person, picks in FAVORITE_BOARDS.items():
        for board, at in picks:
            row = db.get(Dashboard, space.boards[board])
            if db.get(DashboardFavorite, (row.id, space.ids[person])) is None:
                space.act_as(person, when(at))
                dash_service.set_favorite(db, row, space.ids[person], True)
                boards_made += 1
    for person, picks in FAVORITE_CHARTS.items():
        for name, at in picks:
            chart = charts[name]
            if db.get(ChartFavorite, (chart.id, space.ids[person])) is None:
                space.act_as(person, when(at))
                chart_service.set_favorite(db, chart, space.ids[person], True)
                charts_made += 1
    return boards_made, charts_made


def _views(space: Workspace) -> int:
    """Saved views, in date order, through the board service."""
    db, made = space.db, 0
    for board, name, person, at, tab, picks in sorted(VIEWS, key=lambda v: v[3]):
        row = db.get(Dashboard, space.boards[board])
        taken = db.scalar(select(SavedView.id).where(SavedView.dashboard_id == row.id, SavedView.name == name))
        if taken is None:
            space.act_as(person, when(at))
            dash_service.create_view(db, row, space.ids[person], {"name": name, "state": view_state(tab, picks)})
            made += 1
    return made


def _wait_for(db: Any, job_id: str) -> PythonLabJob:
    """The Python worker runs the job now, on the real clock; wait for it to finish (up to three minutes)."""
    for _ in range(90):
        db.expire_all()
        job = db.get(PythonLabJob, job_id)
        if job.status in ("succeeded", "failed", "cancelled"):
            return job
        time.sleep(2)
    raise RuntimeError(f"Python job {job_id} did not finish")


def _move_job(db: Any, job: PythonLabJob, at: datetime, rng: random.Random) -> None:
    """Put a finished job (and its log lines and outputs) at the moment it was asked for, keeping how long it took.
    Expiry dates are left as the worker set them."""
    start = at + timedelta(seconds=rng.randint(1, 3))
    shift = start - job.started_at
    db.execute(text("UPDATE python_lab_job_logs SET ts = ts + :s WHERE job_id = :j"), {"s": shift, "j": job.id})
    db.execute(text("UPDATE python_lab_artifacts SET created_at = created_at + :s WHERE job_id = :j"),
               {"s": shift, "j": job.id})  # fmt: skip
    db.execute(text("UPDATE python_lab_jobs SET created_at = :c, started_at = started_at + :s, "
                    "finished_at = finished_at + :s WHERE id = :j"), {"c": at, "s": shift, "j": job.id})  # fmt: skip
    db.commit()


def _meera_script(space: Workspace) -> None:
    """Meera's festive sale pace script: version 1 fails, version 2 runs, and she runs it again in December."""
    db, spec, name = space.db, MEERA_SCRIPT, "Meera Iyer"
    uid = space.ids[name]
    source, schema = spec["source"]
    conn = db.scalar(select(Connection.id).where(Connection.name == source))
    inputs = [{"alias": spec["alias"], "type": "sql", "connection_id": conn, "schema": schema, "sql": spec["sql"],
               "row_limit": 100000}]  # fmt: skip
    script = db.scalar(select(PythonLabScript).where(PythonLabScript.name == spec["name"]))
    if script is not None:
        print("Meera's script is already there:", spec["name"])
        return
    space.act_as(name, when(spec["saved"]))
    script = scripts.create(db, space.org, uid, {"name": spec["name"], "description": spec["description"],
                                                 "code": spec["first_code"], "inputs": inputs})  # fmt: skip
    rng = random.Random(20261107)
    for at, version in spec["runs"]:
        if version == 2 and script.version == 1:
            space.act_as(name, when(spec["fixed"]))
            script = scripts.save_version(db, script, uid, {"code": spec["code"]})
        space.act_as(name, when(at))
        job = pylab_jobs.submit(db, organization_id=space.org, user_id=uid, inputs=inputs, source="lab",
                                code=spec["first_code"] if version == 1 else spec["code"],
                                environment_id=script.environment_id, script_id=script.id, script_name=script.name,
                                script_version=version, can_bypass=True, can_manage_environments=True)  # fmt: skip
        job = _wait_for(db, job.id)
        _move_job(db, job, when(at), rng)
        print(f"     Meera's script, version {version}, run on {at}: {job.status}")


def meera() -> None:
    """Favorites and saved views across the team, and Meera's saved queries and Python script."""
    space = open_workspace()
    db = space.db
    space.boards = {b.name: b.id for b in db.scalars(select(Dashboard))}
    try:
        boards_made, charts_made = _starred(space)
        print(f"favorites: {boards_made} boards, {charts_made} charts")
        print("saved views:", _views(space))
        uid = space.ids["Meera Iyer"]
        conns = {c.name: c.id for c in db.scalars(select(Connection))}
        for title, (at, source, schema, sql) in MEERA_QUERIES.items():
            mine = select(SavedQuery.id).where(SavedQuery.created_by == uid, SavedQuery.name == title)
            if db.scalar(mine) is None:
                space.act_as("Meera Iyer", when(at))
                saved.create(db, space.org, uid, {"name": title, "sql_text": sql, "connection_id": conns[source],
                                                  "schema_name": schema})  # fmt: skip
                print("Meera saved the query", title)
        _meera_script(space)
    finally:
        clock.reset()
        forget_stats(space.org)
        db.close()


STAGES = {
    "facts": show_facts,
    "chat": chat,
    "ai": ask_ai,
    "meera": meera,
    "recent": lambda: chat(None, CUT),
    "sql": sql_history,
    "runs": runs,
    "usage": board_usage,
}

if __name__ == "__main__":
    for stage in sys.argv[1:] or ["facts"]:
        STAGES[stage]()
