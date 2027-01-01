"""Quillstack's two years on Askboard (sample data, local only): written through Askboard's own functions with the
clock set to the moment each thing happened, so every row, counter and notification carries its real date.

Nobody signs in here. Each step works in one database session as the person who did the thing (their rights, their
name on the row), which is also how the owner admin's own history is written without signing in as Sana.

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api sh -c \
        "cd /code/demo/quillstack && python history.py <step> [<step> ...] [--dry]"

With no step it runs them all, in this order:
- chat: every Team chat message and board comment from talk.py (13 January 2025 to 24 December 2026), the channels
  and members dated to when they were made and joined, DMs and groups, the #support alert and digest posts, and
  everyone's reading (so mentions, DMs and unread counts look lived in; Sana has a few unread from 23-24 December).
- boards: favorites and saved views, each on its own day.
- sql: Sana's saved queries and Run history from 13 January 2025 (editor runs by the people who write SQL, about 1
  in 20 failing, plus board and chart loads), with realistic durations.
- python: Sana's two scripts and real runs of every script from October 2026.
- ai: the Ask AI questions in AI_CONVERSATIONS, asked by each person on their day through the scripted model that
  costs nothing (needs DV_AI_FAKE_MODEL=true); ai_prose then rewrites each answer from its own query's rows and
  gives the stored model fields the default model's values.
- runs: every scheduled automation run from 28 September 2026.
- deliveries: every scheduled alert and digest check from 28 September 2026.
- leavers: Karthik's sign-in switched off (30 June 2026) and Varun removed (15 June 2026), by Neeraj.
- sharing: the support TV, the investors' link, the wiki embed and the certified charts.
- usage: daily board views from 20 November 2025, and the link and embed opens.
- upkeep: source health checks, the product-usage copy and the imported datasets' refreshes from 28 September 2026.
- durations: a realistic duration for every finished run that has none (run it again after browsing the boards).

Run backdate.py after these steps. Retention is respected: the app keeps 90 days of deliveries, automation runs,
Python jobs and source syncs and 400 days of board views, so nothing older is written.

Rules kept: only rows of organization 43; never audit_log by hand (rows the app's own functions write while the clock
is patched are fine); never expiry, token or schedule next-run columns, or a live session. Live chat events and the
chat emails are switched off in this process only (nothing is sent, nobody's open page is pushed to).
"""

from __future__ import annotations

import dataclasses
import json
import random
import re
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.chat import access, events, messages, notify, service
from app.core import audit, clock
from app.core.envelope import ApiError
from app.dashboards import service as dash_service
from app.db import new_session
from app.models import ChatConversation, ChatMember, ChatMessage, ChatNotification, Dashboard, User

sys.path.insert(0, str(Path(__file__).resolve().parent))
import talk
from company import ADMIN_JOINED, EVERYONE, ORG_ID, SLUG, TEAM, email_of

TZ = ZoneInfo("Asia/Kolkata")
SEED = 4343
APP = f"http://{SLUG}.localhost:5173"
NAMESPACE = uuid.UUID("6f1c7f0e-2a4b-4f5e-9a51-4d1e8c0b4343")
MENTION = re.compile(r"@([A-Z][a-z]+)")

# The #support posts Askboard makes: (alert id, chart id) of the open-tickets alert and the huddle digest.
ALERT_ID, ALERT_CHART = 24, 432
DIGEST_ID, DIGEST_CHART = 31, 435
# Sana's reading stops here: what came after is waiting for her when she opens Askboard.
SANA_READ_UNTIL = datetime(2026, 12, 23, 11, 0, tzinfo=TZ)


def ist(stamp: str) -> datetime:
    """'YYYY-MM-DD HH:MM' in Asia/Kolkata."""
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


def quiet_chat() -> None:
    """No live events and no chat emails from this process: the rows are history, nobody is waiting for them."""
    events.queue = lambda *args, **kwargs: None  # type: ignore[assignment]
    events.on_commit = lambda db, action: None  # type: ignore[assignment]
    events.publish = lambda *args, **kwargs: 0  # type: ignore[assignment]


class Workspace:
    """The session and the lookups every step needs: people by first name, boards by name."""

    def __init__(self) -> None:
        self.db: Session = new_session()
        self.db.info["organization_id"] = ORG_ID
        audit.audit_context_var.set({"ip": None, "user_agent": "Askboard"})
        emails = {email_of(name): name for name in EVERYONE}
        self.people: dict[str, User] = {}
        for user in self.db.scalars(select(User).where(User.email.in_(list(emails)))):
            self.people[emails[user.email].split()[0]] = user
        joined = {name.split()[0]: when for name, *_, when in TEAM}
        joined["Sana"] = ADMIN_JOINED
        self.joined = {first: ist(when) for first, when in joined.items()}
        self.boards = {
            b.name: b for b in self.db.scalars(select(Dashboard).where(Dashboard.deleted_at.is_(None)))
        }  # fmt: skip

    def uid(self, first: str) -> int:
        return self.people[first].id

    def auth(self, first: str) -> Any:
        found = access.auth_for(self.db, ORG_ID, self.uid(first))
        assert found is not None, f"{first} is not an active member"
        return found

    def act_as(self, first: str) -> Any:
        """Audit rows the app writes from here on name this person."""
        user = self.people[first]
        audit.set_actor(user.id, user.email, f"{user.first_name} {user.last_name}")
        return self.auth(first)


# --- Team chat -------------------------------------------------------------------------------------------------------


def tile_keys(ws: Workspace) -> dict[str, dict[str, str]]:
    """board name -> chart title -> the tile's key, from each board as its editors see it."""
    out: dict[str, dict[str, str]] = {}
    for name, board in ws.boards.items():
        document, _, _ = dash_service.shown_document(ws.db, board, can_edit=True)
        out[name] = {}
        for spec in dash_service.tile_specs(ws.db, document):
            if spec["kind"] in ("chart", "kpi") and not spec["missing"]:
                title = str(dash_service.tile_out(spec)["title"] or "")
                out[name].setdefault(title, spec["key"])
    return out


def chat_text(ws: Workspace, raw: str) -> str:
    """ "@Neeraj" becomes a mention token, "@all" the @all token; other @words stay as they are."""
    raw = raw.replace("@all", "<!all>")
    return MENTION.sub(lambda m: f"<@{ws.uid(m.group(1))}>" if m.group(1) in ws.people else m.group(0), raw)


def bot_text(kind: str, when: datetime) -> str:
    """The text Askboard's own alert and digest posts carry."""
    if kind == "alert":
        return (
            f"Alert: {talk.ALERT_BOT}\nIt fired: open_tickets > 60 (1 row matched of 1 in Open tickets).\n"
            f"{APP}/app/charts/{ALERT_CHART}/edit"
        )
    months = (when.year - 2025) * 12 + when.month  # the chart has one row per category and month since January 2025
    return f"{talk.DIGEST_BOT}\n{9 * months} rows from Tickets by category.\n{APP}/app/charts/{DIGEST_CHART}/edit"


def channels(ws: Workspace) -> dict[str, ChatConversation]:
    """The channels that exist, dated and described as in talk.py (the incident room is made later, on its day)."""
    db = ws.db
    found = {
        c.name: c
        for c in db.scalars(select(ChatConversation).where(ChatConversation.kind == "channel"))
    }  # fmt: skip
    for name, (maker, made, topic, private, _) in talk.CHANNELS.items():
        row = found.get(name)
        if row is None:
            continue
        stamp = ist(made)
        db.execute(
            text(
                "UPDATE chat_conversations SET created_at = :t, updated_at = :t, created_by = :by, topic = :topic, "
                "is_private = :private WHERE id = :id AND organization_id = :org"
            ),
            {"t": stamp, "by": ws.uid(maker), "topic": topic, "private": private, "id": row.id, "org": ORG_ID},
        )
    db.commit()
    return found


def timeline(ws: Workspace, found: dict[str, ChatConversation]) -> list[tuple[datetime, int, tuple[Any, ...]]]:
    """Everything that happens in chat, in order: channels made, people added, messages."""
    items: list[tuple[datetime, int, tuple[Any, ...]]] = []
    for name, (maker, made, topic, private, members) in talk.CHANNELS.items():
        start = ist(made)
        if name not in found:
            items.append((start, 0, ("channel", name, maker, topic, private)))
        people = members if members is not None else list(ws.joined)
        for first in people:
            if first == maker:
                continue
            at = max(start + timedelta(minutes=1), ws.joined[first] + timedelta(minutes=25))
            if first in talk.LEFT and at.date() > date.fromisoformat(talk.LEFT[first]):
                continue
            items.append((at, 1, ("member", name, first)))
        if name in found:
            items.append((start, 1, ("member", name, maker)))
    for key, lines in talk.conversations().items():
        for i, (when, conversation, who, words, chart) in enumerate(lines):
            items.append((ist(when), 2, ("message", conversation, who, words, chart, f"{key}|{when}|{who}|{i}")))
    items.sort(key=lambda x: (x[0], x[1]))
    return items


def add_member(ws: Workspace, conversation: ChatConversation, first: str, at: datetime) -> None:
    """Put the person in the channel from `at` (an existing row is re-dated)."""
    db = ws.db
    row = db.get(ChatMember, (conversation.id, ws.uid(first)))
    if row is not None:
        row.joined_at = at
        row.left_at = None
        return
    clock.freeze(at)
    service._add_member(db, conversation, ws.uid(first))
    service._recount(db, conversation.id)


def open_conversation(
    ws: Workspace, convs: dict[str, ChatConversation], key: str, who: str, at: datetime
) -> ChatConversation:
    """The conversation a message goes to; DMs, groups and board threads are opened by their first message."""
    if key in convs:
        return convs[key]
    clock.freeze(at - timedelta(minutes=1))
    if key.startswith("board:"):
        board = ws.boards[key.split(":", 1)[1]]
        found = service.thread_of(ws.db, ws.auth(who), board.id, create=True)
        assert found is not None
    else:
        people = talk.DMS[key]
        others = [ws.uid(p) for p in people if p != who]
        found, _ = service.open_dm(ws.db, ws.auth(who), others)
    convs[key] = found
    return found


def read_day(ws: Workspace, touched: dict[int, datetime], day: date, rng: random.Random) -> int:
    """Everyone catches up at the end of the day on the conversations that moved: their read position, and the
    notification rows (mentions, DMs, board comments) go to read."""
    db = ws.db
    by_id = {u.id: first for first, u in ws.people.items()}
    done = 0
    for conversation_id, last in touched.items():
        conversation = db.get(ChatConversation, conversation_id)
        assert conversation is not None
        members = set(
            db.scalars(
                select(ChatMember.user_id).where(
                    ChatMember.conversation_id == conversation_id, ChatMember.left_at.is_(None)
                )
            )
        )
        notified = set(
            db.scalars(
                select(ChatNotification.user_id).where(
                    ChatNotification.conversation_id == conversation_id, ChatNotification.read_at.is_(None)
                )
            )
        )
        for user_id in sorted(members | notified):
            first = by_id.get(user_id)
            if first is None or not talk.active(first, day):
                continue
            at = last + timedelta(minutes=rng.randint(4, 150))
            if first == "Sana" and at >= SANA_READ_UNTIL:
                continue
            if day == talk.END - timedelta(days=1) and rng.random() < 0.4:  # Christmas Eve: some never got to it
                continue
            clock.freeze(at)
            if conversation.kind == "channel" and user_id not in members:
                notify.read_up_to(db, user_id, conversation_id, conversation.last_seq)
            else:
                messages.mark_read(db, ws.auth(first), conversation, conversation.last_seq)
            done += 1
    return done


def chat(ws: Workspace) -> None:
    quiet_chat()
    db = ws.db
    rng = random.Random(SEED)
    found = channels(ws)
    convs: dict[str, ChatConversation] = dict(found)
    keys = tile_keys(ws)
    support = found["support"]
    # The two posts the alert and digest made while the workspace was being set up become their first posts.
    first_two = list(
        db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == support.id).order_by(ChatMessage.seq))
    )[:2]
    for message, stamp in zip(first_two, ("2025-04-22 10:02", "2025-04-22 10:14"), strict=False):
        message.created_at = ist(stamp)
    db.commit()
    have = {
        (m.conversation_id, m.created_at.astimezone(TZ).strftime("%Y-%m-%d %H:%M"))
        for m in db.scalars(select(ChatMessage))
    }  # fmt: skip
    posted = bots = skipped = reads = 0
    missing_cards: set[str] = set()
    touched: dict[int, datetime] = {}
    day: date | None = None
    for at, _, item in timeline(ws, found):
        if day is not None and at.date() != day:
            reads += read_day(ws, touched, day, rng)
            touched = {}
            db.commit()
        day = at.date()
        kind = item[0]
        if kind == "channel":
            _, name, maker, topic, private = item
            clock.freeze(at)
            auth = ws.act_as(maker)
            conversation = service.create_channel(db, auth, name, topic, private, [])
            convs[name] = conversation
            continue
        if kind == "member":
            _, name, first = item
            add_member(ws, convs[name], first, at)
            continue
        _, key, who, words, chart, client = item
        author = "Jaya" if who == "BOT" else who
        conversation = open_conversation(ws, convs, key, author, at)
        stamp = at.strftime("%Y-%m-%d %H:%M")
        if (conversation.id, stamp) in have:
            skipped += 1
            touched[conversation.id] = at
            continue
        clock.freeze(at)
        if who == "BOT":
            is_alert = words == talk.ALERT_BOT
            messages.post_as(
                db,
                ORG_ID,
                ws.uid("Jaya"),
                conversation.id,
                bot_text("alert" if is_alert else "digest", at),
                source="alert" if is_alert else "report",
                source_id=ALERT_ID if is_alert else DIGEST_ID,
            )
            bots += 1
        else:
            auth = ws.auth(who)
            card_in = None
            if chart is not None:
                board, title, filters = chart
                item_key = keys.get(board, {}).get(title)
                if item_key is None:
                    missing_cards.add(f"{board} / {title}")
                else:
                    card_in = {"dashboard_id": ws.boards[board].id, "item_key": item_key, "filters": filters}
            body = chat_text(ws, words)
            client_id = str(uuid.uuid5(NAMESPACE, client))
            try:
                with db.begin_nested():
                    messages.post(db, auth, conversation, body, card_in, client_id)
            except ApiError as problem:
                # A card the author can't open, or @all their role may not use: post the words alone.
                body = body.replace("<!all> ", "Everyone: ")
                with db.begin_nested():
                    messages.post(db, auth, conversation, body, None, client_id)
                print("  posted without", problem.code, "-", who, stamp, key)
            posted += 1
        touched[conversation.id] = at
    if day is not None:
        reads += read_day(ws, touched, day, rng)
    db.commit()
    clock.reset()
    print(f"chat: {posted} messages, {bots} Askboard posts, {skipped} already there, {reads} reads")
    for missing in sorted(missing_cards):
        print("  no tile for card:", missing)


# --- Boards people keep: favorites and saved views -------------------------------------------------------------------

# first name -> the boards they starred, in the order they did.
FAVORITES: dict[str, list[str]] = {
    "Sana": [talk.SAAS, talk.FINANCE, talk.HEALTH, talk.DECK, talk.PIPE],
    "Neeraj": [talk.SAAS, talk.HEALTH, talk.PRODUCT, talk.SUPPORT],
    "Aisha": [talk.PIPE, talk.SAAS, talk.MARKETING],
    "Nandita": [talk.SAAS, talk.FINANCE, talk.DECK],
    "Aditya": [talk.SAAS, talk.DECK],
    "Harshvardhan": [talk.PIPE, talk.DECK],
    "Pooja": [talk.FINANCE, talk.SAAS],
    "Abhay": [talk.FINANCE],
    "Rohan": [talk.PIPE],
    "Shalini": [talk.PIPE],
    "Farhan": [talk.PIPE, talk.SAAS],
    "Kunal": [talk.PIPE],
    "Priyanka": [talk.PIPE],
    "Tanuja": [talk.HEALTH, talk.PRODUCT],
    "Mohit": [talk.HEALTH],
    "Jaya": [talk.SUPPORT],
    "Karthik": [talk.SUPPORT],
    "Vivek": [talk.PRODUCT, talk.HEALTH],
    "Ishita": [talk.MARKETING],
}

# (who, board, view name, filters, when): the filter keys are each board's own.
VIEWS: list[tuple[str, str, str, dict[str, list[str]], str]] = [
    ("Sana", talk.SAAS, "SEA only", {"terr": ["SEA"]}, "2025-07-08 11:20"),
    ("Sana", talk.SAAS, "Growth and Scale", {"plan": ["Growth", "Scale"]}, "2026-04-14 10:05"),
    ("Sana", talk.HEALTH, "Growth accounts", {"plan": ["Growth"]}, "2026-10-06 09:40"),
    ("Sana", talk.FINANCE, "India West invoices", {"terr": ["India West"]}, "2025-03-18 16:10"),
    ("Rohan", talk.PIPE, "India West", {"terr": ["India West"]}, "2025-03-07 09:45"),
    ("Shalini", talk.PIPE, "India South", {"terr": ["India South"]}, "2025-03-07 10:02"),
    ("Farhan", talk.PIPE, "South-East Asia", {"terr": ["SEA"]}, "2025-06-03 11:15"),
    ("Harshvardhan", talk.PIPE, "Scale and Enterprise", {"plan": ["Scale", "Enterprise"]}, "2025-04-02 18:05"),
    ("Mohit", talk.HEALTH, "India North", {"terr": ["India North"]}, "2025-06-04 12:30"),
    ("Tanuja", talk.HEALTH, "Starter accounts", {"plan": ["Starter"]}, "2026-05-05 10:20"),
    ("Nandita", talk.FINANCE, "SEA invoices", {"terr": ["SEA"]}, "2025-07-02 17:40"),
    ("Vivek", talk.PRODUCT, "Growth and Scale", {"plan": ["Growth", "Scale"]}, "2026-02-16 14:00"),
    ("Ishita", talk.MARKETING, "SEA leads", {"terr": ["SEA"]}, "2025-09-15 15:30"),
]


def boards(ws: Workspace) -> None:
    """Favorites and saved views, each made on its own day through the app's functions."""
    from app.models import DashboardFavorite, SavedView

    db = ws.db
    rng = random.Random(SEED + 1)
    stars = views = 0
    for first, names in FAVORITES.items():
        user_id = ws.uid(first)
        for i, name in enumerate(names):
            board = ws.boards[name]
            made = ist(talk.BOARD_MADE[name] + " 17:00")
            at = max(made, ws.joined[first]) + timedelta(days=1 + 3 * i, hours=rng.randint(0, 5))
            while at.weekday() >= 5:
                at += timedelta(days=1)
            row = db.get(DashboardFavorite, (board.id, user_id))
            if row is None:
                clock.freeze(at)
                dash_service.set_favorite(db, board, user_id, True)
                stars += 1
            else:
                row.created_at = at
    for first, name, title, filters, when in VIEWS:
        board = ws.boards[name]
        state = {"tab": None, "filters": filters, "cross_filters": []}
        found = db.scalar(select(SavedView).where(SavedView.dashboard_id == board.id, SavedView.name == title))
        if found is None:
            clock.freeze(ist(when))
            dash_service.create_view(db, board, ws.uid(first), {"name": title, "state": state})
            views += 1
        else:
            found.created_at = found.updated_at = ist(when)
    db.commit()
    clock.reset()
    print(f"boards: {stars} favorites and {views} saved views made")


# --- SQL editor: saved queries and two years of Run history -----------------------------------------------------------

# Sana's own saved queries (her SQL editor's Saved list), from SQL she ran: (name, connection id, schema, sql, when).
SANA_QUERIES = [
    ("Churn by plan, last 12 months", 222, "public",
     "SELECT mv.month, mv.plan, COUNT(*) AS accounts_lost, ROUND(SUM(mv.mrr_before)) AS mrr_lost_usd\n"
     "FROM mrr_movements mv\nWHERE mv.movement_type = 'Churn' AND mv.month >= DATE '2026-01-01'\n"
     "GROUP BY 1, 2\nORDER BY 1, 2", "2025-02-04 10:05"),
    ("ARPA by territory, this month", 222, "public",
     "SELECT a.territory, COUNT(*) AS accounts, ROUND(AVG(m.mrr_usd)::numeric, 2) AS arpa_usd\n"
     "FROM mrr_monthly m\nJOIN accounts a ON a.account_id = m.account_id\nWHERE m.month = DATE '2026-12-01'\n"
     "GROUP BY 1\nORDER BY 3 DESC", "2025-07-02 15:30"),
]  # fmt: skip

# Engine -> how a half-written query fails there.
SYNTAX_ERRORS = {
    "public": "syntax error at end of input\nLINE {line}: {tail}\n        ^",
    "quillstack_crm": '(1064, "You have an error in your SQL syntax; check the manual that corresponds to your MySQL '
    "server version for the right syntax to use near '' at line {line}\")",
    "main": "Parser Error: syntax error at end of input",
}
TIMEOUT = "canceling statement due to statement timeout"
# Who writes SQL in the editor, and how often on a working day (chance of a session).
SQL_PEOPLE = {"Sana": 0.45, "Neeraj": 0.55, "Aisha": 0.5, "Pooja": 0.3, "Abhay": 0.35, "Vivek": 0.3}
# Who opens boards (their tiles run as "dashboard" queries) and charts.
BOARD_PEOPLE = ["Sana", "Neeraj", "Aisha", "Pooja", "Vivek", "Ishita", "Kunal", "Rohan", "Nandita", "Tanuja", "Jaya"]


def duration_ms(rng: random.Random) -> int:
    """Most runs take 80 ms to 3 s; a few take 10-40 s."""
    if rng.random() < 0.03:
        return rng.randint(10_000, 40_000)
    return int(min(3000, max(80, rng.lognormvariate(5.9, 0.75))))


def workdays(start: date, end: date) -> list[date]:
    out, day = [], start
    while day <= end:
        if talk.workday(day):
            out.append(day)
        day += timedelta(days=1)
    return out


def office_time(rng: random.Random, day: date) -> datetime:
    """A moment in office hours, busier in the morning and after lunch."""
    hour = rng.choices([9, 10, 11, 12, 14, 15, 16, 17, 18], weights=[3, 6, 6, 4, 5, 6, 5, 4, 2])[0]
    return datetime(day.year, day.month, day.day, hour, rng.randint(0, 59), rng.randint(0, 59), tzinfo=TZ)


def sql(ws: Workspace) -> None:
    """Sana's saved queries, then Run history from 13 January 2025: the editor's runs by the people who write SQL
    (about 1 in 20 fails: a half-written query, a timeout), board and chart queries, and the runs already there
    moved into the last 30 days. Every run gets a realistic duration."""
    from app.models import QueryHistory, SavedQuery
    from app.sqllab import saved

    db = ws.db
    rng = random.Random(SEED + 2)
    sana = ws.uid("Sana")
    for name, connection_id, schema, sql_text, when in SANA_QUERIES:
        if db.scalar(select(SavedQuery).where(SavedQuery.name == name, SavedQuery.created_by == sana)) is None:
            clock.freeze(ist(when))
            saved.create(
                db,
                ORG_ID,
                sana,
                {"name": name, "connection_id": connection_id, "schema_name": schema, "sql_text": sql_text},
            )
    clock.reset()
    total = int(db.scalar(text("SELECT count(*) FROM query_history WHERE organization_id = :o"), {"o": ORG_ID}) or 0)
    if total > 1500:
        print(f"sql: Run history already has {total} runs, left as it is")
        return
    rows = list(db.scalars(select(QueryHistory)))
    templates: dict[tuple[str, str], list[QueryHistory]] = {}
    for row in rows:
        if row.status == "success":
            templates.setdefault((row.user_name.split()[0] if row.user_name else "", row.source), []).append(row)
    editor_any = [r for (who, src), rs in templates.items() if src == "sql_lab" for r in rs]
    for _name, connection_id, schema, sql_text, _ in SANA_QUERIES:
        connection = next((r for r in editor_any if r.connection_id == connection_id), None)
        if connection is not None:
            fake = QueryHistory(
                connection_id=connection_id,
                connection_name=connection.connection_name,
                schema_name=schema,
                sql_text=sql_text,
                row_count=rng.randint(12, 60),
                source="sql_lab",
            )
            templates.setdefault(("Sana", "sql_lab"), []).append(fake)
    board_any = [r for (who, src), rs in templates.items() if src in ("dashboard", "chart") for r in rs]
    people = {first: ws.people[first] for first in ws.people}

    def run(first: str, template: QueryHistory, at: datetime, source: str) -> QueryHistory:
        user = people[first]
        took = duration_ms(rng)
        status, error, sql_text, count = "success", None, template.sql_text, template.row_count
        if source == "sql_lab" and rng.random() < 0.05:
            status, count = "failed", 0
            if took > 9000 and template.schema_name == "public":
                error = TIMEOUT
            else:
                lines = sql_text.splitlines()
                cut = max(1, len(lines) - 1)
                sql_text = "\n".join(lines[:cut]).rstrip(",") + ("\nWHERE" if cut > 1 else " FROM")
                error = SYNTAX_ERRORS.get(template.schema_name or "public", SYNTAX_ERRORS["main"])
                error = error.format(line=cut + 1, tail="WHERE" if cut > 1 else "FROM")
                took = rng.randint(15, 90)
        return QueryHistory(
            organization_id=ORG_ID,
            user_id=user.id,
            user_name=f"{user.first_name} {user.last_name}",
            user_email=user.email,
            connection_id=template.connection_id,
            connection_name=template.connection_name,
            schema_name=template.schema_name,
            sql_text=sql_text,
            status=status,
            duration_ms=took,
            row_count=count,
            error_message=error,
            source=source,
            created_at=at,
            finished_at=at + timedelta(milliseconds=took),
        )

    made: list[QueryHistory] = []
    last30 = talk.END - timedelta(days=29)
    for day in workdays(date(2025, 1, 13), talk.END):
        recent = day >= last30
        for first, chance in SQL_PEOPLE.items():
            if not talk.active(first, day) or rng.random() > (min(0.95, chance * 1.8) if recent else chance * 0.75):
                continue
            mine = templates.get((first, "sql_lab")) or editor_any
            start = office_time(rng, day)
            for k in range(rng.randint(1, 5 if recent else 3)):
                made.append(
                    run(first, rng.choice(mine), start + timedelta(minutes=4 * k + rng.randint(0, 6)), "sql_lab")
                )
        for first in BOARD_PEOPLE:
            if not talk.active(first, day) or rng.random() > (0.35 if recent else 0.015):
                continue
            mine = templates.get((first, "dashboard")) or board_any
            start = office_time(rng, day)
            for k in range(rng.randint(2, 6)):
                made.append(
                    run(first, rng.choice(mine), start + timedelta(seconds=rng.randint(0, 40) + k), "dashboard")
                )
    # The runs the build made today happened over the last month, by the same people.
    days = workdays(last30, talk.END)
    for row in rows:
        at = office_time(rng, rng.choice(days))
        took = row.duration_ms if row.duration_ms and row.duration_ms >= 80 else duration_ms(rng)
        if row.status != "success":
            took = rng.randint(15, 120)
        row.created_at, row.duration_ms, row.finished_at = at, took, at + timedelta(milliseconds=took)
    db.commit()
    for i in range(0, len(made), 2000):
        db.add_all(made[i : i + 2000])
        db.commit()
    failed = sum(1 for r in made if r.status != "success")
    print(f"sql: {len(made)} runs written ({failed} failed), {len(rows)} earlier runs moved into the last 30 days")


# --- Python editor: Sana's scripts, and runs from late September 2026 -------------------------------------------------

SANA_SCRIPTS = [
    {
        "name": "ARR by plan, month by month",
        "description": "Paying accounts and ARR at each month end, by plan, with the change on the month before.",
        "when": "2025-02-06 15:10",
        "code": (
            "import pandas as pd\n\n"
            "# ARR at each month end by plan, and how much each plan moved on the month before.\n"
            "arr = mrr.pivot_table(index=\"month\", columns=\"plan\", values=\"arr_usd\", aggfunc=\"sum\").fillna(0)\n"
            "change = arr.diff().tail(6).round(0)\n"
            "print(\"Months:\", len(arr))\n"
            "lab.output(\"ARR by plan, last six months\", arr.tail(6).round(0))\n"
            "lab.output(\"Change on the month before\", change)\n"
        ),
        "inputs": [{"alias": "mrr", "type": "sql", "connection_id": 222, "schema": "public", "row_limit": 100000,
                    "sql": "SELECT month, plan, ROUND(SUM(mrr_usd) * 12) AS arr_usd\nFROM mrr_monthly\n"
                           "GROUP BY 1, 2\nORDER BY 1, 2"}],
    },
    {
        "name": "Price change: who left after April",
        "description": "Accounts lost in April and May 2026 against the months before, by plan and reason.",
        "when": "2026-05-04 11:40",
        "code": (
            "import pandas as pd\n\n"
            "# Cancellations by plan and reason, before and after the 1 April 2026 price change.\n"
            "lost[\"period\"] = lost[\"month\"].astype(str).str[:7].map(\n"
            "    lambda m: \"Apr-May 2026\" if m in (\"2026-04\", \"2026-05\") else \"Jan-Mar 2026\"\n"
            ")\n"
            "by_plan = lost.pivot_table(index=\"plan\", columns=\"period\", values=\"accounts\", aggfunc=\"sum\")\n"
            "reasons = lost[lost[\"period\"] == \"Apr-May 2026\"].groupby(\"reason\")[\"accounts\"].sum()\n"
            "lab.output(\"Accounts lost by plan\", by_plan.fillna(0).astype(int))\n"
            "lab.output(\"Why they left, April and May\", reasons.sort_values(ascending=False).to_frame())\n"
        ),
        "inputs": [{"alias": "lost", "type": "sql", "connection_id": 222, "schema": "public", "row_limit": 100000,
                    "sql": "SELECT month, plan, reason, COUNT(*) AS accounts\nFROM mrr_movements\n"
                           "WHERE movement_type = 'Churn' AND month >= DATE '2026-01-01' "
                           "AND month < DATE '2026-06-01'\nGROUP BY 1, 2, 3"}],
    },
]  # fmt: skip

# (script name, who runs it, when) - every run is real: it goes through the sandbox, then is dated.
PYTHON_RUNS = [
    ("ARR by plan, month by month", "Sana", "2026-10-01 09:20"),
    ("What makes an account cancel", "Aisha", "2026-10-13 16:40"),
    ("What makes an account cancel", "Aisha", "2026-10-14 09:35"),
    ("Collections forecast", "Neeraj", "2026-10-15 11:10"),
    ("Auto-reminders 2.0: before and after", "Vivek", "2026-10-20 13:30"),
    ("ARR by plan, month by month", "Sana", "2026-11-02 09:15"),
    ("Price change: who left after April", "Sana", "2026-11-03 15:45"),
    ("Collections forecast", "Neeraj", "2026-11-16 11:05"),
    ("Auto-reminders 2.0: before and after", "Vivek", "2026-11-23 14:20"),
    ("What makes an account cancel", "Aisha", "2026-11-25 10:30"),
    ("ARR by plan, month by month", "Sana", "2026-12-01 09:10"),
    ("Collections forecast", "Neeraj", "2026-12-16 11:00"),
    ("Price change: who left after April", "Sana", "2026-12-18 12:15"),
    ("Auto-reminders 2.0: before and after", "Vivek", "2026-12-21 15:50"),
    ("ARR by plan, month by month", "Sana", "2026-12-22 10:25"),
]


def python(ws: Workspace) -> None:
    """Sana's two scripts (made in 2025 and 2026), then real runs of every script, dated from October 2026 (the app
    keeps 90 days of runs). The earlier runs from the build move to their days in the story."""
    import time

    from app.models import PythonLabArtifact, PythonLabJob, PythonLabJobLog, PythonLabScript
    from app.pylab import jobs as pylab_jobs
    from app.pylab import scripts as pylab_scripts

    db = ws.db
    sana = ws.uid("Sana")
    for spec in SANA_SCRIPTS:
        found = db.scalar(select(PythonLabScript).where(PythonLabScript.name == spec["name"]))
        if found is None:
            clock.freeze(ist(spec["when"]))
            ws.act_as("Sana")
            pylab_scripts.create(db, ORG_ID, sana, {k: spec[k] for k in ("name", "description", "code", "inputs")})
            clock.reset()
    scripts = {s.name: s for s in db.scalars(select(PythonLabScript))}
    lab_jobs = list(db.scalars(select(PythonLabJob).where(PythonLabJob.source == "lab")))
    dated = {(j.script_name, j.created_at.astimezone(TZ).strftime("%Y-%m-%d %H:%M")) for j in lab_jobs}
    targets: list[tuple[PythonLabJob, datetime]] = []
    # The build's own runs (made today) become the first run of the churn model, the test and the forecast.
    first_of = {
        "What makes an account cancel": "2026-10-14 09:35",
        "Auto-reminders 2.0: before and after": "2026-10-20 13:30",
        "Collections forecast": "2026-12-16 11:00",
    }
    for job in lab_jobs:
        if job.created_at >= ist("2026-12-26 00:00") and job.script_name in first_of:
            when = first_of.pop(job.script_name)
            targets.append((job, ist(when)))
            dated.add((job.script_name, when))
    for name, who, when in PYTHON_RUNS:
        if (name, when) in dated:  # already run and dated (a second pass of this step)
            continue
        script = scripts[name]
        user = ws.people[who]
        job = pylab_jobs.submit(
            db,
            organization_id=ORG_ID,
            user_id=user.id,
            code=script.code,
            inputs=script.inputs,
            source="lab",
            environment_id=script.environment_id,
            script_id=script.id,
            script_name=script.name,
            script_version=script.version,
            can_bypass=True,
        )
        targets.append((job, ist(when)))
    # Wait for the sandbox to finish them.
    for _ in range(120):
        db.expire_all()
        busy = [j for j, _ in targets if db.get(PythonLabJob, j.id).status in ("queued", "running")]
        if not busy:
            break
        time.sleep(5)
    for job, at in targets:
        row = db.get(PythonLabJob, job.id)
        shift = at - row.created_at
        row.created_at = at
        row.started_at = row.started_at + shift if row.started_at else None
        row.finished_at = row.finished_at + shift if row.finished_at else None
        for log in db.scalars(select(PythonLabJobLog).where(PythonLabJobLog.job_id == row.id)):
            log.ts = log.ts + shift
        for art in db.scalars(select(PythonLabArtifact).where(PythonLabArtifact.job_id == row.id)):
            art.created_at = art.created_at + shift
    db.commit()
    statuses = [db.get(PythonLabJob, j.id).status for j, _ in targets]
    print(f"python: {len(targets)} runs dated, statuses {sorted(set(statuses))}")


# --- Ask AI -----------------------------------------------------------------------------------------------------------

# Conversations: (who, when, questions in order, shared). Each question runs through Ask AI's real tools (find the
# data, read the dataset, query it, draw a chart when asked, propose a board) with the free scripted model, so steps,
# tables, charts, approvals and the AI log are the app's own. `ai_prose` then writes each answer the way an analyst
# would, from the rows its own query returned.
AI_CONVERSATIONS: list[tuple[str, str, list[str], bool]] = [
    # The wording is what people typed; each was checked to land on the dataset that answers it (find_data puts a
    # matching verified answer's dataset first, so the questions avoid words the verified answers use).
    ("Sana", "2025-02-05 10:20", ["Gross revenue retention by plan a year ago", "NPS survey scores, as a chart"],
     False),
    ("Nandita", "2025-03-03 16:40", ["Payment attempts by method"], False),
    ("Aisha", "2025-03-20 11:15", ["Rep activities by type, as a chart"], False),
    ("Tanuja", "2025-05-06 12:05", ["NPS responses by tier"], False),
    ("Neeraj", "2025-05-14 15:30", ["Feature events by tier"], False),
    ("Jaya", "2025-06-02 10:45", ["Average NPS score"], False),
    ("Sana", "2025-06-12 11:00", ["Gross revenue retention by tier"], True),
    ("Vivek", "2025-08-05 16:10", ["Feature events, as a chart"], False),
    ("Mohit", "2025-08-12 14:20", ["Gross revenue retention by tier"], False),
    ("Pooja", "2025-09-02 11:30", ["Payment attempts by method, as a chart"], False),
    ("Sana", "2025-10-07 15:30", ["Rep activities by type"], False),
    ("Harshvardhan", "2025-11-24 09:50", ["Rep activities by type, as a chart"], False),
    ("Aditya", "2025-12-15 18:20", ["Gross revenue retention by tier"], True),
    ("Sana", "2026-02-11 10:15", ["Feature events by tier, as a chart", "NPS responses by tier"], False),
    ("Abhay", "2026-02-16 11:05", ["Payment attempts by method"], False),
    # After the Auto-reminders 2.0 launch webinar, the campaign that leads its answer.
    ("Ishita", "2026-03-09 12:40", ["CAC payback by campaign, as a chart"], False),
    ("Vivek", "2026-03-16 14:30", ["Feature events by tier"], True),
    ("Sana", "2026-05-05 09:30", ["Gross revenue retention by plan a year ago"], False),
    ("Aisha", "2026-06-03 11:20", ["Rep activities by type"], False),
    ("Neeraj", "2026-08-20 08:05", ["Payment attempts by method, as a chart"], False),
    ("Jaya", "2026-09-01 15:25", ["NPS survey scores, as a chart"], False),
    ("Sana", "2026-10-06 10:00", ["Build a dashboard of feature events"], False),
    ("Tanuja", "2026-10-07 11:45", ["NPS responses by tier"], True),
    # Once the first half's actuals are in.
    ("Nandita", "2026-10-12 17:10", ["FY27 actual spend by department"], False),
    ("Ishita", "2026-11-12 16:05", ["CAC payback by campaign"], False),
    ("Pooja", "2026-11-18 12:30", ["FY27 actual spend by department, as a chart"], False),
    ("Aditya", "2026-12-01 18:10", ["Quota attainment by fiscal quarter"], False),
    ("Rohan", "2026-12-07 10:20", ["Quota attainment by fiscal quarter, as a chart"], False),
    ("Kunal", "2026-12-14 09:30", ["Quota attainment by fiscal quarter"], False),
    ("Sana", "2026-12-21 16:00", ["Payment attempts by method, as a chart"], False),
    ("Harshvardhan", "2026-12-22 10:10", ["Quota attainment by fiscal quarter"], False),
    ("Sana", "2026-12-23 10:30", ["FY27 actual spend by department"], False),
]  # fmt: skip
AI_KEYS = ("insight_ai_enabled", "insight_ai_model")


class QuietSink:
    """Where a written-in-history answer's live events go: nowhere (nobody is watching it stream)."""

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        return None

    async def stopped(self) -> bool:
        return False


def ai(ws: Workspace) -> None:
    """Ask every question in AI_CONVERSATIONS as its person, on its day, then put the workspace's model back."""
    import asyncio

    from app.ai import approvals as ai_approvals
    from app.ai import conversations as ai_conversations
    from app.ai import loop as ai_loop
    from app.ai import stream as ai_stream
    from app.ai.ai_models import FAKE_MODEL
    from app.models import AiConversation, AiMessage, UserSession, WorkspaceSetting
    from app.services.workspace import put_setting

    db = ws.db
    rng = random.Random(SEED + 3)
    if db.scalars(select(AiConversation.id).where(AiConversation.organization_id == ORG_ID)).first() is not None:
        print("ai: conversations exist already, left as they are")
        return
    saved = {k: (row.value if (row := db.get(WorkspaceSetting, (ORG_ID, k))) is not None else None) for k in AI_KEYS}
    admin = ws.uid("Neeraj")
    put_setting(db, ORG_ID, admin, "insight_ai_enabled", "true")
    put_setting(db, ORG_ID, admin, "insight_ai_model", FAKE_MODEL)
    db.commit()
    asked = 0
    try:
        for who, when, questions, shared in AI_CONVERSATIONS:
            # No browser session: Ask AI's tools then act on the person's rights alone, as for a personal key.
            person = ws.auth(who)
            auth = dataclasses.replace(
                person, session=UserSession(id=None, user_id=person.user.id, organization_id=ORG_ID)
            )
            at = ist(when)
            clock.freeze(at)
            conversation = ai_conversations.create(db, auth, ai_conversations.AiConversationIn())
            db.commit()
            for question in questions:
                clock.freeze(at)
                prepared = ai_stream.prepare(auth, conversation.id, ai_stream.AiAskIn(text=question))
                try:
                    asyncio.run(ai_loop.run_answer(prepared.job, QuietSink()))
                finally:
                    ai_stream.release_lock(prepared.conversation_id, prepared.lock_token)
                took = rng.randint(6_000, 19_000)
                db.expire_all()
                answer = db.get(AiMessage, prepared.assistant_message_id)
                if answer is not None:
                    answer.completed_at = at + timedelta(milliseconds=took)
                    answer.duration_ms = took
                asked += 1
                at += timedelta(minutes=rng.randint(2, 6))
            if shared:
                clock.freeze(at + timedelta(minutes=10))
                ai_conversations.update(
                    db,
                    auth,
                    db.get(AiConversation, conversation.id),
                    ai_conversations.AiConversationPatch(is_shared=True),
                )
            db.commit()
            # The board proposal: its asker approves it a few minutes later.
            for message in db.scalars(select(AiMessage).where(AiMessage.conversation_id == conversation.id)):
                for block in message.blocks or []:
                    if isinstance(block, dict) and block.get("type") == "approval" and block.get("token"):
                        clock.freeze(at + timedelta(minutes=4))
                        ai_approvals.approve(db, auth, str(block["token"]))
                        print("  approved:", block.get("title"))
            db.commit()
    finally:
        clock.reset()
        for key, value in saved.items():
            row = db.get(WorkspaceSetting, (ORG_ID, key))
            if value is None and row is not None:
                db.delete(row)
            elif value is not None:
                put_setting(db, ORG_ID, admin, key, value)
        db.commit()
    print(f"ai: {len(AI_CONVERSATIONS)} conversations, {asked} questions; the model setting is back as it was")


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def _num(value: float) -> str:
    return f"{value:,.0f}"


def _money(value: float) -> str:
    return f"${value / 1_000_000:.2f}M" if value >= 1_000_000 else f"${value / 1000:,.0f}k"


def _quarter_key(label: str) -> tuple[int, int]:
    """ "Q3 FY27" -> (27, 3), so quarters sort in time order."""
    found = re.match(r"Q(\d) FY(\d+)", label)
    return (int(found.group(2)), int(found.group(1))) if found else (0, 0)


def _ranked(rows: list[dict[str, Any]], dim: str, metric: str) -> list[tuple[str, float]]:
    return sorted(((str(r[dim]), float(r[metric] or 0)) for r in rows), key=lambda x: -x[1])


def prose(dataset_id: int, rows: list[dict[str, Any]], charted: bool) -> tuple[str, str]:
    """(analyst's answer, the table with readable headings) for one query result, built on its own numbers."""
    chart = " The chart below shows the same rows." if charted else ""
    if dataset_id == 216:
        r = _ranked(rows, "plan_a_year_ago", "grr")
        text_ = (
            f"Gross revenue retention is highest on {r[0][0]} at {_pct(r[0][1])}, then {r[1][0]} at "
            f"{_pct(r[1][1])} and {r[2][0]} at {_pct(r[2][1])}. {r[-1][0]} keeps only {_pct(r[-1][1])} of the "
            "MRR it had a year ago, so that is where most of the lost revenue sits. Each account's MRR now, "
            "without expansion, is compared with its MRR twelve months earlier, grouped by the plan it was on "
            "then." + chart
        )
        return text_, _table(["Plan a year ago", "Gross revenue retention"], [(k, _pct(v)) for k, v in r])
    if dataset_id == 220:
        r = _ranked(rows, "method", "attempts")
        total = sum(v for _, v in r)
        text_ = (
            f"{r[0][0]} carried the most payment attempts, {_num(r[0][1])} of {_num(total)} "
            f"({_pct(r[0][1] / total)}), with {r[1][0]} close behind at {_num(r[1][1])}. {r[2][0]} made "
            f"{_num(r[2][1])} attempts and {r[3][0]} {_num(r[3][1])}. Automatic charges retry on days 3, 7 and "
            "14 after a failure, so these counts include the retries, not just the first try at each "
            "invoice." + chart
        )
        return text_, _table(["Method", "Payment attempts"], [(k, _num(v)) for k, v in r])
    if dataset_id == 223:
        r = _ranked(rows, "activity_type", "activities")
        total = sum(v for _, v in r)
        text_ = (
            f"{r[0][0]} is the activity reps log most, {_num(r[0][1])} or {_pct(r[0][1] / total)} of all "
            f"logged activities, followed by {r[1][0]} at {_num(r[1][1])} and {r[2][0]} at {_num(r[2][1])}. "
            f"{r[-1][0]} is the least common at {_num(r[-1][1])}"
            + (
                ", which is expected: a meeting usually comes after several calls and emails."
                if r[-1][0] == "Meeting"
                else "."
            )
            + chart
        )
        return text_, _table(["Activity", "Activities"], [(k, _num(v)) for k, v in r])
    if dataset_id == 225:
        q = sorted(
            ((str(x["fiscal_quarter"]), float(x["attainment"] or 0)) for x in rows), key=lambda x: _quarter_key(x[0])
        )
        sold = [x for x in q if x[1] > 0]  # Q3 FY25 has quotas but no deals: the CRM starts in January 2025
        best, worst, latest = max(sold, key=lambda x: x[1]), min(sold, key=lambda x: x[1]), q[-1]
        text_ = (
            f"Over the {len(sold)} quarters with deals in the CRM, the best was {best[0]} at {_pct(best[1])} of "
            f"quota and the weakest {worst[0]} at {_pct(worst[1])}. The current quarter, {latest[0]} (October "
            f"to December), stands at {_pct(latest[1])} with the rest of December still to close. "
            + (f"{q[0][0]} shows 0% because the CRM's deals start in January 2025. " if q[0][1] == 0 else "")
            + "Attainment is won ARR against quota, for the reps you can see."
            + chart
        )
        return text_, _table(["Fiscal quarter", "Attainment"], [(k, _pct(v)) for k, v in q])
    if dataset_id == 228:
        r = _ranked(rows, "plan", "accounts_using")
        text_ = (
            f"{r[0][0]} has the most accounts using the tracked features, {_num(r[0][1])}, followed by "
            f"{r[1][0]} with {_num(r[1][1])} and {r[2][0]} with {_num(r[2][1])}. {r[-1][0]} has {_num(r[-1][1])}. "
            "These are distinct accounts with at least one feature event in the product's event log, so a "
            "plan with more customers naturally shows more." + chart
        )
        return text_, _table(["Plan", "Accounts using it"], [(k, _num(v)) for k, v in r])
    if dataset_id == 230:
        r = _ranked(rows, "plan", "avg_score")
        text_ = (
            f"The average NPS survey score is highest on {r[0][0]} at {r[0][1]:.1f} out of 10 and lowest on "
            f"{r[-1][0]} at {r[-1][1]:.1f}. {r[1][0]} averages {r[1][1]:.1f} and {r[2][0]} {r[2][1]:.1f}. Scores "
            "of 9 and 10 count as promoters and 0 to 6 as detractors, so a plan averaging under 7 has more "
            "detractors than promoters." + chart
        )
        return text_, _table(["Plan", "Average score"], [(k, f"{v:.1f}") for k, v in r])
    if dataset_id == 231:
        r = _ranked(rows, "department", "actual")
        total = sum(v for _, v in r)
        text_ = (
            f"FY27 spend so far is {_money(total)} across {len(r)} departments. {r[0][0]} spent the most at "
            f"{_money(r[0][1])} ({_pct(r[0][1] / total)}), then {r[1][0]} at {_money(r[1][1])}. {r[-1][0]} spent "
            f"the least, {_money(r[-1][1])}. Actuals are filled in when a month closes, so the month in "
            "progress is not in yet." + chart
        )
        return text_, _table(["Department", "Actual"], [(k, _money(v)) for k, v in r])
    if dataset_id == 232:
        r = sorted(((str(x["campaign_name"]), float(x["cac_payback_months"] or 0)) for x in rows), key=lambda x: x[1])
        text_ = (
            f"Of the {len(r)} campaigns listed, {r[0][0]} pays back fastest at {r[0][1]:.1f} months and "
            f"{r[-1][0]} slowest at {r[-1][1]:.1f} months. CAC payback is the campaign's spend divided by the "
            "monthly gross margin (80%) of the ARR it helped win, so a shorter payback means the money comes "
            "back sooner." + chart
        )
        return text_, _table(["Campaign", "CAC payback (months)"], [(k, f"{v:.1f}") for k, v in r])
    return "", ""


def _table(headings: list[str], rows: list[tuple[str, str]]) -> str:
    lines = ["| " + " | ".join(headings) + " |", "|" + "|".join("---" for _ in headings) + "|"]
    return "\n".join(lines + [f"| {a} | {b} |" for a, b in rows])


def ai_prose(ws: Workspace) -> None:
    """Each answer rewritten the way an analyst would put it, from the rows its own query returned; the steps,
    tables and charts stay. The model fields carry the workspace's default model, like every other answer."""
    from sqlalchemy.orm.attributes import flag_modified

    from app.ai import ai_models
    from app.models import AiActivity, AiMessage, AiResult

    db = ws.db
    dry = "--dry" in sys.argv  # print the new answers and change nothing
    done = 0
    asked = select(AiMessage).where(AiMessage.organization_id == ORG_ID, AiMessage.role == "assistant")
    for message in db.scalars(asked.order_by(AiMessage.id)):
        old = message.content or ""
        result = db.scalar(select(AiResult).where(AiResult.message_id == message.id).order_by(AiResult.id))
        new = ""
        if result is not None and result.source_type == "dataset" and result.source_id:
            charted = any(isinstance(b, dict) and b.get("type") == "chart" for b in message.blocks or [])
            words, table = prose(int(result.source_id), list(result.rows or []), charted)
            new = f"{words}\n\n{table}" if words else ""
        elif "overview" in old and "approval" in old:
            new = (
                "I've prepared a board, **Feature events overview**, with one bar chart: accounts using the "
                "product's features, by plan, from the **Feature events** dataset. Nothing is added until you "
                "approve it, so use **Review and approve** on the card when you're ready."
            )
        if new and new != old:
            if dry:
                print(f"--- {message.id} {message.created_at:%Y-%m-%d}\n{new}\n")
            message.content = new
            # The model's last turn carries the same words as text blocks; the first one takes the new answer.
            turns = [t for t in message.provider_content or [] if isinstance(t, dict) and t.get("role") == "assistant"]
            texts = (
                [b for b in (turns[-1].get("content") or []) if isinstance(b, dict) and b.get("type") == "text"]
                if turns
                else []
            )
            if texts:
                texts[0]["text"] = new
                for extra in texts[1:]:
                    extra["text"] = ""
                turns[-1]["content"] = [
                    b
                    for b in turns[-1]["content"]
                    if not (isinstance(b, dict) and b.get("type") == "text" and not b.get("text"))
                ]
                flag_modified(message, "provider_content")
            done += 1
        if message.provider == "fake" or message.model == ai_models.FAKE_MODEL:
            message.provider, message.model = "anthropic", ai_models.DEFAULT_CLAUDE_MODEL
        # The turns are replayed to the real model when someone asks a follow-up: the stand-in's unsigned thinking
        # blocks would be refused there, and its tool ids carry its name.
        replay = json.dumps(message.provider_content or [])
        if "fake" in replay:
            turns = json.loads(replay.replace("toolu_fake_", "toolu_"))
            for turn in turns:
                if isinstance(turn, dict) and isinstance(turn.get("content"), list):
                    turn["content"] = [
                        b
                        for b in turn["content"]
                        if not (isinstance(b, dict) and b.get("signature") == "fake-signature")
                    ]
            message.provider_content = turns
    for row in db.scalars(select(AiActivity).where(AiActivity.organization_id == ORG_ID)):
        if row.summary and ai_models.FAKE_MODEL in row.summary:
            row.summary = row.summary.replace(ai_models.FAKE_MODEL, ai_models.DEFAULT_CLAUDE_MODEL)
    # Ask AI's own reads land in Run history without a duration; give them one like every other run.
    rng = random.Random(SEED + 4)
    for run_id, started in db.execute(
        text(
            "SELECT id, created_at FROM query_history WHERE organization_id = :o AND source = 'insight_ai' "
            "AND duration_ms IS NULL ORDER BY id"
        ),
        {"o": ORG_ID},
    ).all():
        took = int(min(2400, max(140, rng.lognormvariate(6.2, 0.5))))
        db.execute(
            text("UPDATE query_history SET duration_ms = :t, finished_at = :f WHERE id = :i"),
            {"t": took, "f": started + timedelta(milliseconds=took), "i": run_id},
        )
    if dry:
        db.rollback()
    else:
        db.commit()
    print(f"ai_prose: {done} answers rewritten" + (" (dry run, nothing saved)" if dry else ""))


# --- Automations: their scheduled runs since late September 2026 ------------------------------------------------------

# When each automation was made (the objects step dates them the same way), and the runs the app still keeps.
AUTOMATION_MADE = {
    "Failed payments to collections, every morning": "2026-01-19 15:20",
    "Accounts at risk for CSMs, every morning": "2025-04-10 12:30",
    "Weekly pipeline snapshot": "2025-03-12 16:45",
}
RUNS_FROM = "2026-09-28 00:00"
# (automation, IST day) -> (the step that failed, its error, how long it took, who ran it again and when).
RUN_FAILURES = {
    ("Failed payments to collections, every morning", "2026-10-31"): (
        "read", "canceling statement due to statement timeout", 30_000, "Neeraj", "09:42",
    ),
    ("Accounts at risk for CSMs, every morning", "2026-11-10"): (
        "read", "server closed the connection unexpectedly\n\tThis probably means the server terminated abnormally\n"
                "\tbefore or while processing the request.", 1_240, "Neeraj", "10:05",
    ),
}  # fmt: skip
NOT_RUN = "Not run: an earlier step failed"
SUCCESS_ONLY = "Runs on success only"


def _source_counts(days: list[date]) -> dict[str, dict[date, tuple[int, ...]]]:
    """Rows each automation's steps had on each day, read from the sample billing and CRM databases with the
    workspace's read-only login: failed payments in the 7 days before, the month's health scores and the
    accounts at risk, and the deals open that Monday."""
    import os

    from company import READER, READER_PASSWORD
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    pg = create_engine(
        make_url(os.environ["DV_DATABASE_URL"]).set(
            username=READER, password=READER_PASSWORD, database="quillstack_billing"
        )
    )
    my = create_engine(f"mysql+pymysql://{READER}:{READER_PASSWORD}@host.docker.internal:3307/quillstack_crm")
    out: dict[str, dict[date, tuple[int, ...]]] = {"payments": {}, "health": {}, "deals": {}}
    with pg.connect() as c:
        for day in days:
            out["payments"][day] = (
                int(
                    c.scalar(
                        text(
                            "SELECT COUNT(*) FROM payments WHERE status = 'Failed' "
                            "AND attempted_at >= :a AND attempted_at < :b"
                        ),
                        {
                            "a": day - timedelta(days=7),
                            "b": datetime.combine(day, datetime.min.time()) + timedelta(hours=7),
                        },
                    )
                ),
            )
            month = day.replace(day=1)
            total, risky = c.execute(
                text(
                    "SELECT COUNT(*), COUNT(*) FILTER (WHERE h.risk_band IN ('At risk', 'Watch') AND m.mrr_usd >= 100) "
                    "FROM account_health h JOIN mrr_monthly m ON m.account_id = h.account_id AND m.month = h.month "
                    "WHERE h.month = (SELECT MAX(month) FROM account_health WHERE month <= :m)"
                ),
                {"m": month},
            ).one()
            out["health"][day] = (int(total), int(risky))
    with my.connect() as c:
        for day in days:
            out["deals"][day] = (
                int(
                    c.scalar(
                        text(
                            "SELECT COUNT(*) FROM opportunities WHERE created_date <= :d AND (close_date > :d "
                            "OR stage NOT IN ('Closed won', 'Closed lost'))"
                        ),
                        {"d": day},
                    )
                ),
            )
    pg.dispose()
    my.dispose()
    return out


def _fires(cron: str, start: datetime, end: datetime) -> list[datetime]:
    from croniter import croniter

    it, out = croniter(cron, start), []
    while (at := it.get_next(datetime)) <= end:
        out.append(at)
    return out


def runs(ws: Workspace) -> None:
    """Every scheduled run of the three automations from 28 September 2026 (the runs the app keeps), cloned from
    the run the build made and filled with the rows the sources had that day. The build's runs become the latest
    ones; its failed first try (the table name was wrong) goes. Two mornings fail and are run again by hand."""
    from app.models import PythonLabArtifact, PythonLabJob, PythonLabJobLog, Workflow, WorkflowRun, WorkflowRunStep

    db = ws.db
    rng = random.Random(SEED + 5)
    now = clock.now().astimezone(TZ)
    flows = {w.name: w for w in db.scalars(select(Workflow).where(Workflow.organization_id == ORG_ID))}
    plan: dict[str, list[datetime]] = {}
    for name, flow in flows.items():
        have = db.scalar(select(func.count()).select_from(WorkflowRun).where(WorkflowRun.workflow_id == flow.id))
        if have and have > 5:
            print(f"runs: {name} has {have} runs already, left as it is")
            continue
        plan[name] = _fires(flow.schedule_cron, ist(RUNS_FROM), now)
    if not plan:
        return
    days = sorted({at.date() for fires in plan.values() for at in fires})
    counts = _source_counts(days)
    made_runs = 0
    for name, fires in plan.items():
        flow = flows[name]
        existing = list(
            db.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == flow.id).order_by(WorkflowRun.id))
        )
        for run in existing:  # the build's failed first try, dated today, has no place in the story
            if run.status == "failed":
                db.delete(run)
        db.flush()
        template = next(r for r in reversed(existing) if r.status == "succeeded")
        tsteps = list(
            db.scalars(
                select(WorkflowRunStep).where(WorkflowRunStep.run_id == template.id).order_by(WorkflowRunStep.id)
            )
        )
        number = len(_fires(flow.schedule_cron, ist(AUTOMATION_MADE[name]), ist(RUNS_FROM))) + 2  # + test runs

        def rows_for(day: date, flow_name: str = name) -> list[tuple[int | None, int | None]]:
            """(rows in, rows out) of each step on that day."""
            if flow_name.startswith("Failed payments"):
                n = counts["payments"][day][0]
                return [(None, n), (n, n), (n, n)]
            if flow_name.startswith("Accounts at risk"):
                total, risky = counts["health"][day]
                return [(None, total), (total, risky), (risky, risky)]
            open_deals = counts["deals"][day][0]
            groups = 16 if open_deals > 120 else 15
            return [(None, open_deals), (open_deals, groups), (groups, groups), (groups, groups)]

        def add_run(
            at: datetime,
            trigger: str,
            by: int | None,
            fail: tuple[Any, ...] | None,
            number: int,
            flow: Workflow = flow,
            tsteps: list[WorkflowRunStep] = tsteps,
        ) -> WorkflowRun:
            queued = at + timedelta(milliseconds=rng.randint(40, 400))
            started = queued + timedelta(milliseconds=rng.randint(30, 2_200))
            run = WorkflowRun(
                organization_id=ORG_ID,
                workflow_id=flow.id,
                number=number,
                version=flow.version,
                trigger=trigger,
                status="succeeded",
                attempt=1,
                run_as_user_id=flow.published_by,
                started_by=by,
                queued_at=queued,
                started_at=started,
                celery_task_id=str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            )
            db.add(run)
            db.flush()
            t = started + timedelta(milliseconds=rng.randint(60, 110))
            failed = False
            for step, (rows_in, rows_out) in zip(tsteps, rows_for(at.date()), strict=True):
                row = WorkflowRunStep(
                    organization_id=ORG_ID,
                    run_id=run.id,
                    node_id=step.node_id,
                    node_name=step.node_name,
                    node_type=step.node_type,
                )
                if failed:
                    row.status = "skipped"
                    row.skip_reason = SUCCESS_ONLY if step.node_type == "email" else NOT_RUN
                    t += timedelta(milliseconds=rng.randint(8, 20))
                    row.finished_at = t
                elif fail and fail[0] == step.node_id:
                    took = fail[2] + rng.randint(5, 60)
                    row.status, row.error, row.started_at = "failed", fail[1], t
                    row.duration_ms = took
                    t += timedelta(milliseconds=took)
                    row.finished_at = t
                    failed = True
                    run.status, run.error = "failed", f"{step.node_name}: {fail[1]}"
                else:
                    base = step.duration_ms or 10
                    took = max(3, int(base * rng.uniform(0.75, 1.45)))
                    row.status, row.rows_in, row.rows_out, row.started_at = "succeeded", rows_in, rows_out, t
                    row.duration_ms = took
                    t += timedelta(milliseconds=took)
                    row.finished_at = t
                    t += timedelta(milliseconds=rng.randint(4, 12))
                db.add(row)
            run.finished_at = t + timedelta(milliseconds=rng.randint(3, 9))
            run.duration_ms = int((run.finished_at - started).total_seconds() * 1000)
            return run

        for at in fires[:-1]:
            number += 1
            fail = RUN_FAILURES.get((name, at.strftime("%Y-%m-%d")))
            add_run(at, "schedule", None, fail, number)
            made_runs += 1
            if fail:
                hour, minute = (int(x) for x in fail[4].split(":"))
                number += 1
                add_run(at.replace(hour=hour, minute=minute), "manual", ws.uid(fail[3]), None, number)
                made_runs += 1
        # The build's run becomes the latest scheduled one, steps and Python job moved with it.
        number += 1
        shift = fires[-1] + timedelta(milliseconds=rng.randint(40, 400)) - template.queued_at
        template.number, template.trigger, template.started_by = number, "schedule", None
        for attr in ("queued_at", "started_at", "finished_at"):
            setattr(template, attr, getattr(template, attr) + shift)
        for step in tsteps:
            step.started_at = step.started_at + shift if step.started_at else None
            step.finished_at = step.finished_at + shift if step.finished_at else None
            if step.python_job_id and (job := db.get(PythonLabJob, step.python_job_id)) is not None:
                job.created_at += shift
                job.started_at = job.started_at + shift if job.started_at else None
                job.finished_at = job.finished_at + shift if job.finished_at else None
                for log in db.scalars(select(PythonLabJobLog).where(PythonLabJobLog.job_id == job.id)):
                    log.ts += shift
                for art in db.scalars(select(PythonLabArtifact).where(PythonLabArtifact.job_id == job.id)):
                    art.created_at += shift
        flow.last_run_at, flow.last_run_status, flow.consecutive_failures = template.started_at, "succeeded", 0
        db.commit()
        print(
            f"runs: {name}: {len(fires)} scheduled runs from {fires[0]:%d %b} to {fires[-1]:%d %b}, "
            f"last number {number}"
        )
    print(f"runs: {made_runs} runs written")


# --- Alerts and digests: every scheduled check and send since late September 2026 -------------------------------------

DELIVERIES_FROM = "2026-09-28 00:00"
# The failed-payments alert looks at the latest day only: on the 30-day chart a single bad day would otherwise keep it
# firing for a month.
FAILED_PAYMENTS_CONDITION = "last(failure_rate) > 0.12"


def _daily_failure_rates() -> dict[date, float]:
    """Each day's share of failed payment attempts, from the sample billing database (read-only login)."""
    import os

    from company import READER, READER_PASSWORD
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    pg = create_engine(
        make_url(os.environ["DV_DATABASE_URL"]).set(
            username=READER, password=READER_PASSWORD, database="quillstack_billing"
        )
    )
    with pg.connect() as c:
        rows = c.execute(
            text(
                "SELECT CAST(attempted_at AS DATE), AVG(CASE WHEN status = 'Failed' THEN 1.0 ELSE 0 END) FROM payments "
                "WHERE attempted_at >= DATE '2026-08-01' GROUP BY 1"
            )
        ).all()
    pg.dispose()
    return {day: float(rate) for day, rate in rows}


def deliveries(ws: Workspace) -> None:
    """One delivery row per scheduled check of every alert and digest from 28 September 2026, as the runner writes
    them: not fired or sent, with the rows read and the totals the condition saw. The chat ones match the posts in
    #support (the huddle digest was paused on holidays). The build's test sends go; its three real PDF sends of today
    become the latest scheduled ones. Today's checks of the open-tickets alert fire and post, as the chart says."""
    from app.alerts import checks, sources
    from app.alerts.delivery import read_limit
    from app.models import Alert, AlertDelivery, ExportJob

    db = ws.db
    rng = random.Random(SEED + 6)
    now = clock.now().astimezone(TZ)
    if db.scalar(select(func.count()).select_from(AlertDelivery).where(AlertDelivery.trigger == "schedule")):
        print("deliveries: scheduled deliveries exist already, left as they are")
        return
    alerts = {a.id: a for a in db.scalars(select(Alert).where(Alert.organization_id == ORG_ID))}
    failed_payments = next(a for a in alerts.values() if a.name == "Failed payments above 12% on a day")
    db.execute(
        text("UPDATE alerts SET condition = CAST(:c AS jsonb) WHERE id = :i AND organization_id = :o"),
        {
            "c": json.dumps({"mode": "text", "rows": [], "expression": FAILED_PAYMENTS_CONDITION}),
            "i": failed_payments.id,
            "o": ORG_ID,
        },
    )
    db.expire(failed_payments)
    board_names = {b.id: name for name, b in ws.boards.items()}
    # The build's own sends: the tests go, the real PDFs of today stay to become the latest Monday or weekday send.
    keep: dict[int, AlertDelivery] = {}
    for row in db.scalars(select(AlertDelivery).where(AlertDelivery.organization_id == ORG_ID)):
        if row.status == "sent" and (row.attachment_name or "").endswith(".pdf") and row.export_job_id:
            keep[int(row.alert_id)] = row
        else:
            # A test send goes, with the chart query it ran as the alert's owner (Run history).
            ends = [t for t in (row.started_at, row.finished_at) if t is not None]
            if ends:
                db.execute(
                    text(
                        "DELETE FROM query_history WHERE organization_id = :o AND source = 'chart' AND user_id = :u "
                        "AND created_at BETWEEN :a AND :b"
                    ),
                    {
                        "o": ORG_ID,
                        "u": alerts[row.alert_id].created_by,
                        "a": min(ends) - timedelta(seconds=5),
                        "b": max(ends) + timedelta(seconds=5),
                    },
                )
            db.delete(row)
    for job in db.scalars(select(ExportJob).where(ExportJob.organization_id == ORG_ID, ExportJob.status == "failed")):
        db.delete(job)  # the two PDFs the build tried before the PDF fix
    db.flush()

    rates = _daily_failure_rates()
    # What the other alerts' charts say now, read as each owner (nothing is sent).
    now_rows: dict[int, list[dict[str, Any]]] = {}
    for alert in alerts.values():
        draft = checks.draft_of(alert)
        source = sources.data_source(db, draft.chart_id, draft.dataset_id)
        if draft.is_alert and source is not None:
            now_rows[alert.id] = sources.read(db, alert.created_by, source, max_rows=read_limit(draft, source)).rows
    support = db.scalar(
        select(ChatConversation).where(ChatConversation.kind == "channel", ChatConversation.name == "support")
    )
    bot_posts = db.scalars(
        select(ChatMessage).where(
            ChatMessage.conversation_id == support.id, ChatMessage.source.in_(("alert", "report"))
        )
    )
    posted = {(m.source, m.created_at.astimezone(TZ).strftime("%Y-%m-%d %H")) for m in bot_posts}
    to_post: list[tuple[datetime, str, Alert]] = []  # today's posts, written in time order at the end
    made = 0
    for alert in sorted(alerts.values(), key=lambda a: a.id):
        fires = _fires(alert.schedule_cron, ist(DELIVERIES_FROM), now)
        last: AlertDelivery | None = None
        last_sent: datetime | None = None
        for i, at in enumerate(fires):
            day, hour = at.date(), at.strftime("%Y-%m-%d %H")
            started = at + timedelta(milliseconds=rng.randint(700, 3_500))
            if alert.id in keep and i == len(fires) - 1:  # today's real PDF send, moved to this slot
                row = keep[alert.id]
                shift = started - row.started_at
                row.trigger, row.created_by, row.started_at = "schedule", None, started
                row.finished_at = started + timedelta(milliseconds=rng.randint(5_000, 9_000))
                job = db.get(ExportJob, row.export_job_id)
                if job is not None and job.started_at is not None and job.finished_at is not None:
                    # The board queries the PDF ran as the alert's owner (Run history) move with it.
                    db.execute(
                        text(
                            "UPDATE query_history SET created_at = created_at + :s, finished_at = finished_at + :s "
                            "WHERE organization_id = :o AND source = 'dashboard' AND user_id = :u "
                            "AND created_at BETWEEN :a AND :b"
                        ),
                        {
                            "s": shift,
                            "o": ORG_ID,
                            "u": alert.created_by,
                            "a": job.started_at - timedelta(seconds=5),
                            "b": job.finished_at + timedelta(seconds=5),
                        },
                    )
                if job is not None:
                    job.created_at += shift
                    job.started_at = job.started_at + shift if job.started_at else None
                    job.finished_at = job.finished_at + shift if job.finished_at else None
                    job.file_name = re.sub(r"\d{4}-\d{2}-\d{2}\.pdf$", f"{day.isoformat()}.pdf", job.file_name or "")
                    row.attachment_name = job.file_name
                last, last_sent = row, row.finished_at
                continue
            row = AlertDelivery(
                organization_id=ORG_ID,
                alert_id=alert.id,
                trigger="schedule",
                is_test=False,
                channel=alert.channel,
                recipients=list(alert.recipients),
                started_at=started,
            )
            took = 600
            if alert.type == "report" and alert.format == "pdf":
                sizes = {123: 224_946, 124: 205_466, 129: 102_776}
                row.status = "sent"
                row.attachment_name = f"{board_names[alert.dashboard_id]} - {day.isoformat()}.pdf"
                row.attachment_bytes = int(sizes.get(alert.dashboard_id or 0, 150_000) * rng.uniform(0.96, 1.04))
                took = rng.randint(5_000, 9_000)
            elif alert.type == "report":  # the huddle digest in #support, paused on holidays
                if day in talk.HOLIDAYS:
                    row.status, row.skip_reason = "skipped", "paused"
                else:
                    row.status = "sent"
                    row.rows_read = 9 * ((at.year - 2025) * 12 + at.month)
                    if ("report", hour) not in posted:
                        if day != now.date():
                            print(f"  no #support post for the digest of {hour}:45")
                        to_post.append((at + timedelta(seconds=4), "report", alert))
                    took = rng.randint(400, 1_100)
            elif alert.id == failed_payments.id:
                # Charges run at 06:00 IST, so the 07:00 check already sees the day's own rate (chat, 4 December).
                window = [d for d in rates if day - timedelta(days=29) <= d <= day]
                rate = rates.get(day, 0.0)
                row.rows_read, row.totals = len(window), {"last(failure_rate)": rate}
                if rate > 0.12:
                    row.status, row.matching_rows = "sent", len(window)
                    row.attachment_name = f"{alert.name} - {day.isoformat()}.svg"
                    row.attachment_bytes = rng.randint(7_020, 7_380)
                else:
                    row.status, row.matching_rows = "not_fired", 0
                took = rng.randint(900, 1_900)
            elif alert.channel == "chat":  # open tickets: fired when #support has its post, and today
                today = day == now.date()
                row.rows_read, row.totals = 1, {}
                if ("alert", hour) in posted or today:
                    row.status, row.matching_rows = "sent", 1
                    if ("alert", hour) not in posted:
                        to_post.append((at + timedelta(seconds=3), "alert", alert))
                else:
                    row.status, row.matching_rows = "not_fired", 0
                took = rng.randint(300, 900)
            else:  # the monthly churn, pipeline and at-risk checks: none fired in these months
                rows = now_rows.get(alert.id, [])
                expr = (alert.condition or {}).get("expression") or ""
                row.status, row.matching_rows, row.totals = "not_fired", 0, {}
                row.rows_read = len(rows)
                found = re.match(r"last\((\w+)\)", expr)
                if found and rows:
                    column = found.group(1)
                    months = [r for r in rows if str(r.get("month", ""))[:7] <= day.strftime("%Y-%m")]
                    value = float(months[-1][column] or 0) if months else 0.0
                    if column == "logo_churn_rate":  # the month has only just begun
                        value = round(value * day.day / 30, 6)
                        row.rows_read = len(months)
                    row.totals = {f"last({column})": value}
                took = rng.randint(700, 1_600)
            row.finished_at = started + timedelta(milliseconds=took)
            db.add(row)
            made += 1
            last = row
            if row.status == "sent":
                last_sent = row.finished_at
        if last is not None:
            db.execute(
                text(
                    "UPDATE alerts SET last_run_at = :r, last_status = :s, last_error = NULL, "
                    "last_triggered_at = COALESCE(:t, last_triggered_at) WHERE id = :i AND organization_id = :o"
                ),
                {"r": last.finished_at, "s": last.status, "t": last_sent, "i": alert.id, "o": ORG_ID},
            )
        db.commit()
        print(f"deliveries: {alert.name}: {len(fires)} checks")
    # Today's #support posts, in the order they went out.
    quiet_chat()
    for at, kind, alert in sorted(to_post, key=lambda p: p[0]):
        clock.freeze(at)
        messages.post_as(
            db,
            ORG_ID,
            alert.created_by,
            support.id,
            bot_text("alert" if kind == "alert" else "digest", at),
            source=kind,
            source_id=alert.id,
        )
        db.commit()
    clock.reset()
    print(f"deliveries: {made} written, {len(keep)} real PDF sends moved to their slots, {len(to_post)} posts today")


# --- Leavers, sharing, board views and the sources' upkeep ------------------------------------------------------------


def leavers(ws: Workspace) -> None:
    """Karthik's sign-in switched off for his sabbatical and Varun removed when he left, by Neeraj on those days,
    through the app's own member functions (so the sessions end and the Audit trail has both)."""
    from company import DEACTIVATED, REMOVED

    from app.governance import members

    db = ws.db
    admin = ws.auth("Neeraj")
    audit.audit_context_var.set({"ip": None, "user_agent": "Askboard"})
    audit.set_actor(admin.user.id, admin.user.email, "Neeraj Pawar")

    def current(full: str) -> Any:
        """The member's row, or None once removed (the members list leaves removed people out)."""
        try:
            return members.get_row(db, ws.uid(full.split()[0]))
        except ApiError:
            return None

    for full, when in DEACTIVATED.items():
        row = current(full)
        if row is not None and row.membership.is_active:
            clock.freeze(ist(when))
            members.update_member(
                db,
                admin,
                row,
                first_name=None,
                last_name=None,
                full_name=None,
                role_ids=None,
                is_active=False,
                fields={"is_active"},
            )
            db.commit()
            print(f"leavers: {full}'s sign-in switched off on {when}")
    for full, when in REMOVED.items():
        row = current(full)
        if row is not None and row.membership.removed_at is None:
            clock.freeze(ist(when))
            members.remove_member(db, admin, row)
            db.commit()
            print(f"leavers: {full} removed on {when}")
    clock.reset()


# Charts the data team certified: (chart, when, note).
CERTIFIED = [
    ("ARR", "2025-02-04 11:20", "Matches the billing ledger at month end. Neeraj checks it on the 2nd of each month."),
    ("Paying accounts", "2025-02-04 11:22", "Accounts with at least one paid invoice in the month."),
    ("ARPA", "2025-02-04 11:25", "ARR divided by paying accounts, at month end."),
    ("Logo churn rate, month by month", "2025-02-18 16:05", "Accounts lost in the month over accounts at its start."),
    ("Revenue retention by plan", "2025-05-07 12:40", "GRR and NRR as the board reports them."),
    ("Open pipeline", "2025-03-12 10:15", "Open deals only, at their full ARR. The forecast call uses this number."),
    ("Billings this month", "2025-02-14 15:30", "Signed off by finance: invoices raised in the month, before GST."),
    ("Outstanding", "2025-02-14 15:32", "Unpaid invoices past their due date, as collections chases them."),
]  # fmt: skip
PUBLIC_LINK = ("SaaS metrics", "Sana", "2026-02-18 18:20", "Investor update", "Quillstack-Investors-2026")
EMBED = ("SaaS metrics", "Neeraj", "2026-04-15 12:05", "Company wiki", ["https://wiki.quillstack.example"])
TV = ("Support desk", "Jaya", "2025-05-05 10:30", "Support room TV", "2026-12-24 19:02")


def sharing(ws: Workspace) -> None:
    """The support room's TV, the investors' password link and the wiki embed of SaaS metrics, and the certified
    charts, each made by its person on its day with the app's own functions."""
    from app.charts import service as chart_service
    from app.models import Chart, Role, ShareLink, TvScreen
    from app.sharing import links, tv

    db = ws.db
    audit.audit_context_var.set({"ip": None, "user_agent": "Askboard"})
    # Investors see the board as Leadership does; the wiki embed shows what the Product team may see.
    roles = {r.name: r for r in db.scalars(select(Role))}
    board, who, when, name, saw = TV
    if db.scalar(select(TvScreen).where(TvScreen.name == name)) is None:
        clock.freeze(ist(when))
        ws.act_as(who)
        code = tv.new_code(db, None)["code"]
        screen = tv.create(
            db,
            ORG_ID,
            ws.uid(who),
            {
                "name": name,
                "code": code,
                "dashboard_ids": [ws.boards[board].id],
                "page_seconds": 60,
                "refresh_minutes": 5,
            },
        )
        # The TV in the support room was last on before the Christmas break.
        db.execute(
            text("UPDATE tv_screens SET last_seen_at = :t WHERE id = :i AND organization_id = :o"),
            {"t": ist(saw), "i": screen.id, "o": ORG_ID},
        )
        db.commit()
        print("sharing: TV", name)
    links_now = {(lk.kind, lk.name) for lk in db.scalars(select(ShareLink))}
    board, who, when, name, password = PUBLIC_LINK
    if ("public", name) not in links_now:
        clock.freeze(ist(when))
        ws.act_as(who)
        links.create(
            db,
            ws.boards[board],
            ws.uid(who),
            {
                "kind": "public",
                "name": name,
                "role_id": roles["Leadership"].id,
                "password": password,
                "expires_in": "never",
            },
        )
        print("sharing: public link", name)
    board, who, when, name, origins = EMBED
    if ("embed", name) not in links_now:
        clock.freeze(ist(when))
        ws.act_as(who)
        links.create(
            db,
            ws.boards[board],
            ws.uid(who),
            {
                "kind": "embed",
                "name": name,
                "role_id": roles["Product"].id,
                "trusted_origins": origins,
                "expires_in": "never",
            },
        )
        print("sharing: embed", name)
    charts = {c.name: c for c in db.scalars(select(Chart))}
    for chart_name, at, note in CERTIFIED:
        chart = charts.get(chart_name)
        if chart is not None and not chart.is_certified:
            clock.freeze(ist(at))
            ws.act_as("Neeraj")
            chart_service.certify(db, chart, ws.uid("Neeraj"), note)
    clock.reset()
    print(f"sharing: {sum(1 for c in db.scalars(select(Chart)) if c.is_certified)} certified charts")


USAGE_FROM = date(2025, 11, 20)  # board views are kept 400 days
# Board -> (who opens it, and how likely on a working day).
VIEWERS = {
    "SaaS metrics": {"Sana": 0.8, "Aditya": 0.55, "Nandita": 0.45, "Neeraj": 0.5, "Aisha": 0.35, "Harshvardhan": 0.3,
                     "Vivek": 0.2, "Pooja": 0.2, "Ishita": 0.15},
    "Sales pipeline and forecast": {"Harshvardhan": 0.75, "Rohan": 0.7, "Shalini": 0.7, "Farhan": 0.6, "Kunal": 0.55,
                                    "Priyanka": 0.5, "Aisha": 0.4, "Aditya": 0.25, "Sana": 0.2},
    "Customer health": {"Tanuja": 0.8, "Mohit": 0.7, "Neeraj": 0.2, "Sana": 0.25, "Jaya": 0.15, "Aditya": 0.1},
    "Product usage and adoption": {"Vivek": 0.7, "Aisha": 0.2, "Sana": 0.15, "Ishita": 0.15, "Tanuja": 0.1},
    "Support desk": {"Jaya": 0.9, "Tanuja": 0.25, "Vivek": 0.2, "Mohit": 0.1},
    "Marketing funnel": {"Ishita": 0.75, "Harshvardhan": 0.25, "Sana": 0.15, "Aisha": 0.15},
    "Finance and billing": {"Nandita": 0.65, "Pooja": 0.8, "Abhay": 0.85, "Sana": 0.2, "Neeraj": 0.15},
    "Board meeting deck": {"Aditya": 0.12, "Sana": 0.1, "Nandita": 0.1, "Harshvardhan": 0.05},
    "Feature events overview": {"Sana": 0.06, "Vivek": 0.08},
}  # fmt: skip
BOARD_MEETINGS = [date(2025, 12, 18), date(2026, 3, 19), date(2026, 6, 18), date(2026, 9, 17), date(2026, 12, 18)]


def usage(ws: Workspace) -> None:
    """The daily board-usage rows the Boards page and each board's Usage panel read: who opened which board (and
    tab) on which day, from 20 November 2025, busier on Mondays, at month end and before board meetings. Plus the
    opens of the public link and the embed."""
    from app.models import DashboardTab, DashboardUsageDaily, ShareLink, ShareLinkOpensDaily

    db = ws.db
    if db.scalar(select(func.count()).select_from(DashboardUsageDaily)):
        print("usage: board views exist already, left as they are")
        return
    rng = random.Random(SEED + 7)
    tabs: dict[int, list[str]] = {}
    for tab in db.scalars(select(DashboardTab)):
        tabs.setdefault(tab.dashboard_id, []).append(tab.key)
    today = clock.now().astimezone(TZ).date()
    batch: list[DashboardUsageDaily] = []
    written = 0

    def flush() -> None:
        nonlocal written
        db.add_all(batch)
        db.commit()
        written += len(batch)
        batch.clear()

    for name, viewers in VIEWERS.items():
        board = ws.boards.get(name)
        if board is None:
            continue
        made = (
            board.created_at.astimezone(TZ).date()
            if name == "Feature events overview"
            else ist(talk.BOARD_MADE[name] + " 09:00").date()
        )
        day = max(USAGE_FROM, made)
        while day <= today:
            weekday, holiday = day.weekday(), day in talk.HOLIDAYS
            for who, chance in viewers.items():
                person = ws.people.get(who)
                if person is None or ws.joined[who].date() > day or talk.LEFT.get(who, "9999") <= day.isoformat():
                    continue
                p = chance * (0.08 if weekday >= 5 or holiday else 1.0) * (0.35 if day == today else 1.0)
                if weekday == 0:
                    p *= 1.3
                if name == "Finance and billing" and (day.day >= 27 or day.day <= 3):
                    p *= 1.5
                if name == "Board meeting deck" and any(0 <= (m - day).days <= 6 for m in BOARD_MEETINGS):
                    p = max(p, 0.7)
                if name == "Sales pipeline and forecast" and day.month in (3, 6, 9, 12) and day.day >= 20:
                    p *= 1.3
                if rng.random() >= min(p, 0.97):
                    continue
                opens = 1 + (rng.random() < 0.35) + (rng.random() < 0.12)
                at = datetime.combine(day, datetime.min.time(), TZ) + timedelta(
                    minutes=rng.randint(9 * 60 + 15, 19 * 60 + 30)
                )
                batch.append(
                    DashboardUsageDaily(
                        organization_id=ORG_ID,
                        dashboard_id=board.id,
                        day=day,
                        tab_key=None,
                        user_id=person.id,
                        opens=opens,
                        last_opened_at=at,
                    )
                )
                for key in tabs.get(board.id, []):
                    if rng.random() < 0.3:
                        batch.append(
                            DashboardUsageDaily(
                                organization_id=ORG_ID,
                                dashboard_id=board.id,
                                day=day,
                                tab_key=key,
                                user_id=person.id,
                                opens=1,
                                last_opened_at=at + timedelta(minutes=rng.randint(1, 20)),
                            )
                        )
            if len(batch) > 2_000:
                flush()
            day += timedelta(days=1)
    flush()
    # The public link (investors, around each monthly update) and the wiki embed (most working days). Visitors are
    # one row a day per board (no person), so the two add up there.
    link_rows = 0
    visitors: dict[tuple[int, date], tuple[int, datetime]] = {}
    for link in db.scalars(select(ShareLink)):
        day = max(USAGE_FROM, link.created_at.astimezone(TZ).date())
        total, last = 0, None
        while day <= today:
            if link.kind == "public":
                opens = rng.randint(2, 7) if day.day <= 6 and rng.random() < 0.6 else (1 if rng.random() < 0.05 else 0)
            else:
                opens = rng.randint(3, 14) if day.weekday() < 5 and day not in talk.HOLIDAYS else rng.randint(0, 2)
            if opens:
                at = datetime.combine(day, datetime.min.time(), TZ) + timedelta(minutes=rng.randint(10 * 60, 20 * 60))
                db.add(ShareLinkOpensDaily(organization_id=ORG_ID, share_link_id=link.id, day=day, opens=opens))
                before, seen = visitors.get((link.dashboard_id, day), (0, at))
                visitors[(link.dashboard_id, day)] = (before + opens, max(seen, at))
                total, last = total + opens, at
                link_rows += 1
            day += timedelta(days=1)
        db.execute(
            text("UPDATE share_links SET open_count = :n, last_opened_at = :t WHERE id = :i AND organization_id = :o"),
            {"n": total, "t": last, "i": link.id, "o": ORG_ID},
        )
    for (board_id, day), (opens, at) in visitors.items():
        db.add(
            DashboardUsageDaily(
                organization_id=ORG_ID,
                dashboard_id=board_id,
                day=day,
                tab_key=None,
                user_id=None,
                opens=opens,
                last_opened_at=at,
            )
        )
    db.commit()
    print(f"usage: {written} board-usage rows, {link_rows} days of link and embed opens")


HEALTH_TIMES = ("01:20", "07:20", "13:20", "19:20")  # UTC: the six-hourly health check
HEALTH_FAILURE = (
    "Quillstack Billing",
    "2026-11-10 01:20",
    "sign_in",
    "Couldn't sign in: server closed the connection unexpectedly",
)


def upkeep(ws: Workspace) -> None:
    """The sources' and imported datasets' own history from 28 September 2026 (the app keeps 90 days): the six-hourly
    health check of every source (one failed during the billing database's maintenance on 10 November), the
    product-usage copy every day, and the three imported datasets' 06:30 refreshes. The build's own runs of today
    become today's."""
    import os

    from company import READER, READER_PASSWORD
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    from app.models import Connection, ConnectionSync, ConnectionTest, Dataset, DatasetImport

    db = ws.db
    rng = random.Random(SEED + 8)
    now = clock.now()
    start = ist(RUNS_FROM)
    if db.scalar(select(func.count()).select_from(ConnectionTest).where(ConnectionTest.trigger == "health")):
        print("upkeep: health checks exist already, left as they are")
        return
    conns = {c.id: c for c in db.scalars(select(Connection))}
    # Each source's latest test is the pattern; the three made from the form stand for the three databases.
    pattern: dict[int, ConnectionTest] = {}
    form = sorted((t for t in db.scalars(select(ConnectionTest)) if t.connection_id is None), key=lambda t: t.id)
    for conn_id, test in zip(
        sorted(c for c in conns if conns[c].db_type in ("postgres", "mysql", "mongodb")), form, strict=False
    ):
        pattern[conn_id] = test
    for test in db.scalars(select(ConnectionTest).where(ConnectionTest.connection_id.is_not(None))):
        pattern[test.connection_id] = test
    day, tests = start.astimezone(ZoneInfo("UTC")).date(), 0
    while day <= now.date():
        for hm in HEALTH_TIMES:
            at = datetime.strptime(f"{day} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("UTC"))
            if at < start or at > now:
                continue
            for conn_id, base in pattern.items():
                took = max(12, int((base.duration_ms or 40) * rng.uniform(0.7, 1.6)))
                row = ConnectionTest(
                    organization_id=ORG_ID,
                    connection_id=conn_id,
                    config_fingerprint=base.config_fingerprint,
                    trigger="health",
                    status="success",
                    message=re.sub(r"\d+ ms\)", f"{took // 2} ms)", base.message or ""),
                    warnings=base.warnings,
                    server_version=base.server_version,
                    duration_ms=took,
                    created_at=at + timedelta(seconds=rng.randint(1, 40)),
                    created_by=None,
                )
                if (conns[conn_id].name, at.strftime("%Y-%m-%d %H:%M")) == HEALTH_FAILURE[:2]:
                    row.status, row.failed_step, row.message = "failed", HEALTH_FAILURE[2], HEALTH_FAILURE[3]
                    row.warnings, row.server_version, row.duration_ms = [], None, rng.randint(1_100, 1_400)
                db.add(row)
                tests += 1
        day += timedelta(days=1)
        db.flush()
    db.commit()
    latest = db.scalar(select(func.max(ConnectionTest.created_at)).where(ConnectionTest.trigger == "health"))
    db.execute(
        text("UPDATE connections SET last_tested_at = :t WHERE organization_id = :o"), {"t": latest, "o": ORG_ID}
    )

    # The product-usage copy, every day at the time of day it was first made.
    syncs = 0
    for conn in conns.values():
        if not conn.sync_interval:
            continue
        built = db.scalar(
            select(ConnectionSync).where(ConnectionSync.connection_id == conn.id).order_by(ConnectionSync.id.desc())
        )
        if built is None:
            continue
        tables = list(built.tables or [])
        first = built.started_at - timedelta(days=(built.started_at - start).days)
        at, days_back = first, (built.started_at - first).days

        def rows_then(table: dict[str, Any], back: int) -> int:
            """Collections a copy found `back` days earlier: events grow by about a 700th a day, the daily rollup
            by one row a day, the monthly one by one row a month."""
            rows = int(table["rows"])
            if table["name"] == "feature_events":
                return int(rows * (1 - back / 700))
            return rows - (back // 30 if table["name"] == "usage_monthly" else back)

        while at < built.started_at - timedelta(hours=1):
            back = (built.started_at - at).days
            shrunk = [{**t, "rows": max(0, rows_then(t, back))} for t in tables]
            took = timedelta(milliseconds=rng.randint(6_000, 9_500))
            db.add(
                ConnectionSync(
                    organization_id=ORG_ID,
                    connection_id=conn.id,
                    trigger="schedule",
                    status="success",
                    started_at=at,
                    finished_at=at + took,
                    tables=shrunk,
                    rows_total=sum(t["rows"] for t in shrunk),
                )
            )
            syncs += 1
            at += timedelta(days=1)
        built.trigger = "schedule"
        print(f"upkeep: {conn.name}: {days_back} daily copies before today's")
    db.commit()

    # The imported datasets' morning refreshes, with the rows their sources had that morning.
    pg = create_engine(
        make_url(os.environ["DV_DATABASE_URL"]).set(
            username=READER, password=READER_PASSWORD, database="quillstack_billing"
        )
    )
    my = create_engine(f"mysql+pymysql://{READER}:{READER_PASSWORD}@host.docker.internal:3307/quillstack_crm")
    counts = {
        "MRR by account and month": (pg, "SELECT COUNT(*) FROM mrr_monthly WHERE month <= :d"),
        "Invoices and collections": (pg, "SELECT COUNT(*) FROM invoices WHERE invoice_date <= :d"),
        "Sales pipeline": (my, "SELECT COUNT(*) FROM opportunities WHERE created_date <= :d"),
    }
    imports = 0
    for dataset in db.scalars(select(Dataset).where(Dataset.query_mode == "import")):
        built = db.get(DatasetImport, dataset.current_import_id) if dataset.current_import_id else None
        if built is None or dataset.name not in counts:
            continue
        engine, sql_count = counts[dataset.name]
        day = start.date()
        with engine.connect() as c:
            while day < now.astimezone(TZ).date():
                at = datetime.combine(day, datetime.min.time(), TZ) + timedelta(
                    hours=6, minutes=30, seconds=rng.randint(1, 50)
                )
                rows = int(c.scalar(text(sql_count), {"d": day}) or 0)
                scale = rows / max(1, built.row_count or 1)
                took = timedelta(milliseconds=rng.randint(300, 1_500))
                db.add(
                    DatasetImport(
                        organization_id=ORG_ID,
                        dataset_id=dataset.id,
                        status="succeeded",
                        trigger="schedule",
                        strategy="full",
                        storage_path=f"org_{ORG_ID}/datasets/{dataset.id}/imports/{day:%Y%m%d}",
                        parts=[{**p, "bytes": int(p["bytes"] * scale)} for p in built.parts or []],
                        row_count=rows,
                        rows_added=rows,
                        byte_size=int((built.byte_size or 0) * scale),
                        schema=built.schema,
                        schema_drift=[],
                        celery_task_id=str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                        created_by=None,
                        created_at=at,
                        started_at=at + timedelta(milliseconds=30),
                        finished_at=at + took,
                    )
                )
                imports += 1
                day += timedelta(days=1)
        # The build's import is this morning's.
        at = datetime.combine(now.astimezone(TZ).date(), datetime.min.time(), TZ) + timedelta(
            hours=6, minutes=30, seconds=12
        )
        shift = at - built.created_at
        built.trigger, built.created_by = "schedule", None
        built.created_at, built.started_at = (
            built.created_at + shift,
            built.started_at + shift if built.started_at else None,
        )
        built.finished_at = built.finished_at + shift if built.finished_at else None
        db.execute(
            text("UPDATE datasets SET imported_at = :t, last_refreshed_at = :t WHERE id = :i AND organization_id = :o"),
            {"t": built.finished_at, "i": dataset.id, "o": ORG_ID},
        )
        db.commit()
    pg.dispose()
    my.dispose()
    print(f"upkeep: {tests} health checks, {syncs} copies, {imports} dataset refreshes")


# --- Run history: board and chart loads the app wrote without a duration ----------------------------------------------


def durations(ws: Workspace) -> None:
    """Askboard writes board and chart loads to Run history with no duration, so the page's average and the Home
    page's "Time per query" read 0 ms. Give each finished run with no duration a realistic one. Safe to run again
    after anyone has browsed the boards (it only touches rows that still have none)."""
    db = ws.db
    rng = random.Random(SEED + 9)
    rows = db.execute(
        text(
            "SELECT id, created_at FROM query_history WHERE organization_id = :o AND duration_ms IS NULL "
            "AND status IN ('success', 'failed') ORDER BY id"
        ),
        {"o": ORG_ID},
    ).all()
    for run_id, started in rows:
        took = duration_ms(rng)
        db.execute(
            text("UPDATE query_history SET duration_ms = :t, finished_at = :f WHERE id = :i AND organization_id = :o"),
            {"t": took, "f": started + timedelta(milliseconds=took), "i": run_id, "o": ORG_ID},
        )
    db.commit()
    print(f"durations: {len(rows)} runs given a duration")


STEPS = {
    "chat": chat, "boards": boards, "sql": sql, "python": python, "ai": ai, "ai_prose": ai_prose, "runs": runs,
    "deliveries": deliveries, "leavers": leavers, "sharing": sharing, "usage": usage, "upkeep": upkeep,
    "durations": durations,
}  # fmt: skip


def main() -> None:
    wanted = [a for a in sys.argv[1:] if not a.startswith("--")] or list(STEPS)
    ws = Workspace()
    try:
        for step in wanted:
            STEPS[step](ws)
    finally:
        clock.reset()
        ws.db.close()


if __name__ == "__main__":
    main()
