"""Write Paylark Finance's history from April 2025 to 25 December 2026, the app's own way (sample data, local only).

Runs server-side in the api container, with the app's clock frozen at each moment, so every row (and the counters
and notifications the app keeps beside it) is written by the app's own functions exactly as if it happened then.
Nothing signs in, so the owner's browser session is never touched; nothing is sent (live events and emails are
switched off for this process only). Only Paylark's rows (organization 42) are written.

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/history.py <step>...

    chat      Team chat: channels, DMs, group DMs, board comments, alert posts and read positions (2025-2026)
    sql       SQL editor history (about 2,100 runs since April 2025) and run times for the build-day rows
    kabir     the owner's own saved queries, stars, saved views, board comments and unread bell (as him)
    bells     the bell holds only the last days (rows older than a reply are read)
    python    Python editor runs since 28 September 2026, Kabir's Monday pack among them
"""

from __future__ import annotations

import random
import re
import sys
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, text

sys.path.insert(0, str(Path(__file__).resolve().parent))

from chatter import BOARD_TALK, BOARD_TARGET, BUSY, CHATTER, DIRECT, DIRECT_TARGET, SLOTS
from queries import SAVED_QUERIES
from scenes import SCENES
from sqlbook import EVERYDAY, KABIR_AS_STATEMENTS, KABIR_SAVED, MISTAKES, RUNNERS, SAVED_AS_STATEMENTS, TOO_SLOW
from talk import CHANNELS
from team import DOMAIN, LEFT_ON, SLUG, SWITCHED_OFF_ON, TEAM
from timeline import BOARD_MADE, SAVED_MADE, SOURCE_MADE
from workbench import KABIR_CODE, KABIR_CODE_V1, KABIR_SCRIPT, QUICK_RUNS

from app.chat import access as chat_access
from app.chat import events as chat_events
from app.chat import messages as chat_messages
from app.chat import service as chat_service
from app.core import clock
from app.core.envelope import ApiError
from app.db import new_session
from app.models import ChatConversation, ChatMessage, Connection, Dashboard, DashboardItem, User

ORG_ID = 42
IST = ZoneInfo("Asia/Kolkata")
END = date(2026, 12, 25)
HOLIDAYS = {date(2025, 8, 15), date(2025, 10, 2), date(2025, 10, 21), date(2025, 10, 22), date(2025, 12, 25),
            date(2026, 1, 26), date(2026, 3, 4), date(2026, 8, 15), date(2026, 10, 2), date(2026, 11, 9),
            date(2026, 12, 25)}  # fmt: skip
rng = random.Random(20261228)
DRY = "--dry" in sys.argv  # plan and count only, write nothing
CHANNEL_SCALE = 0.72  # the channel templates aim a little high; this keeps Team chat near 2,300 messages

# History is written by the app's functions but must not reach anyone now: no live events, no emails.
chat_events.on_commit = lambda db, action: None  # type: ignore[assignment]


def ist(day: date, hhmm: str) -> datetime:
    hour, minute = (int(x) for x in hhmm.split(":"))
    return datetime.combine(day, time(hour, minute), IST)


def at_ist(text_time: str) -> datetime:
    return datetime.strptime(text_time, "%Y-%m-%d %H:%M").replace(tzinfo=IST)


JOINED = {name: at_ist(joined) for name, _t, _team, _role, joined, _fate in TEAM}
GONE = {"Rhea Dsouza": at_ist(LEFT_ON), "Tejas Patil": at_ist(SWITCHED_OFF_ON)}
FIRST = {name.split()[0]: name for name in JOINED}


def active(name: str, moment: datetime) -> bool:
    """On Askboard at that moment: joined, and not yet gone."""
    return JOINED[name] <= moment and (name not in GONE or moment < GONE[name])


def working_days(start: date, end: date) -> Iterator[date]:
    day = start
    while day <= end:
        if day.weekday() < 5 and day not in HOLIDAYS:
            yield day
        day += timedelta(days=1)


def session() -> Any:
    db = new_session()
    db.info["organization_id"] = ORG_ID
    return db


def user_ids(db: Any) -> dict[str, int]:
    rows = db.execute(select(User.id, User.first_name, User.last_name).where(User.email.like(f"%@{DOMAIN}")))
    return {f"{first} {last}": uid for uid, first, last in rows}


# --- Team chat -------------------------------------------------------------------------------------------------------


def _fill(template: str, day: date, roles: dict[str, str]) -> str:
    """Slots and role mentions of one chatter line."""
    prev = (day.replace(day=1) - timedelta(days=1)).strftime("%B")
    flood = date(2026, 7, 10) <= day <= date(2026, 9, 30)
    values = {
        "zone": rng.choice(SLOTS["zone"]), "zone2": rng.choice(SLOTS["zone"]), "product": rng.choice(SLOTS["product"]),
        "bank": rng.choice(SLOTS["bank"]), "city": rng.choice(SLOTS["city"]), "month": prev,
        "n": rng.randint(6, 58), "n2": rng.randint(1, 14), "n3": (day.month - 4) % 12 // 3 + 1,
        "pct": f"{rng.uniform(88 if not flood else 80, 97.5):.1f}%", "pct3": f"{rng.uniform(0.9, 1.4):.1f}%",
        "pct4": f"{rng.uniform(6, 10.5) if flood else rng.uniform(1.8, 3.4):.1f}%",
        "pct5": f"{rng.uniform(2, 6):.1f}%", "pct6": f"{rng.uniform(8, 14):.1f}%",
        "pct7": f"{rng.uniform(0.3, 0.6):.2f}%",
        "pct8": f"{rng.uniform(97.2, 99.1):.1f}%", "pct9": f"{rng.uniform(88, 97):.0f}%",
        "lakh": f"₹{rng.uniform(1.2, 9.5):.1f} lakh", "crore": f"₹{rng.randint(12, 48)} crore",
        "rupees": f"₹{rng.randint(18, 240) * 100:,}", "day": day.strftime("%A"),
    }  # fmt: skip
    out = template
    for role, name in roles.items():
        out = out.replace(f"@{role}", "@" + name.split()[0])
    return out.format(**values)


def _days(start: date, busy: list[tuple[str, str, float]]) -> tuple[list[date], list[float]]:
    days = list(working_days(start, END))
    weights = []
    for d in days:
        weight = 1.0
        for first, last, factor in busy:
            if date.fromisoformat(first) <= d <= date.fromisoformat(last):
                weight *= factor
        weights.append(weight)
    return days, weights


def _exchanges(
    templates: list[Any], target: int, start: date, busy: list[tuple[str, str, float]], place: str | None
) -> list[tuple[datetime, str, str, str, Any]]:
    """Everyday exchanges from the templates, on random working days from `start` (busier in the busy weeks), until
    about `target` messages. With no place, two people make a DM and three a group DM."""
    days, weights = _days(start, busy)
    out: list[tuple[datetime, str, str, str, Any]] = []
    made = guard = 0
    while made < target and guard < target * 30:
        guard += 1
        day = rng.choices(days, weights)[0]
        pools, lines = rng.choice(templates)
        begin = ist(day, f"{rng.choice([9, 10, 10, 11, 11, 12, 14, 15, 15, 16, 17, 18])}:{rng.randint(0, 59):02d}")
        roles: dict[str, str] = {}
        for role, pool in pools.items():
            choices = [p for p in pool if active(p, begin) and p not in roles.values()]
            if not choices:
                break
            roles[role] = rng.choice(choices)
        if len(roles) < len(pools):
            continue
        if place == "#fraud-ring-war-room" and "Tejas Patil" in roles.values():
            continue
        where = place or ("dm:" if len(roles) == 2 else "group:") + "|".join(roles.values())
        moment = begin
        for role, line in lines:
            out.append((moment, where, roles[role], _fill(line, day, roles), None))
            moment += timedelta(minutes=rng.randint(2, 14))
            made += 1
    return out


def _scene_messages() -> list[tuple[datetime, str, str, str, Any]]:
    out = []
    for day, start, where, lines in SCENES:
        moment = ist(date.fromisoformat(day), start)
        for line in lines:
            who, words = line[0], line[1]
            card = line[2] if len(line) > 2 else None
            out.append((moment, where, who, words, card))
            moment += timedelta(minutes=rng.randint(1, 9))
    return out


def _open_disputes_by_day() -> dict[date, int]:
    """Open disputes at 10 am each day since 28 September 2026, read from the payments database."""
    from sqlalchemy import create_engine

    engine = create_engine("mysql+pymysql://paylark_reader:Sample-Read-2026@host.docker.internal:3307/paylark_payments")
    out: dict[date, int] = {}
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT raised_on, resolved_on FROM disputes WHERE raised_on >= '2026-06-01'")).all()
    day = date(2026, 9, 28)
    while day <= END:
        out[day] = sum(1 for raised, resolved in rows if raised < day and (resolved is None or resolved >= day))
        day += timedelta(days=1)
    engine.dispose()
    return out


def _mentions(words: str, ids: dict[str, int]) -> str:
    def swap(match: re.Match[str]) -> str:
        name = FIRST.get(match.group(1))
        return f"<@{ids[name]}>" if name and name in ids else match.group(0)

    return re.sub(r"@([A-Z][a-z]+)", swap, words)


def _card(db: Any, board_name: str, chart_name: str) -> dict[str, Any] | None:
    board = db.scalar(select(Dashboard).where(Dashboard.name == board_name))
    if board is None:
        return None
    from app.models import Chart

    chart = db.scalar(select(Chart).where(Chart.name == chart_name))
    item = db.scalar(
        select(DashboardItem).where(DashboardItem.dashboard_id == board.id, DashboardItem.chart_id == chart.id)
    ) if chart else None  # fmt: skip
    return {"dashboard_id": board.id, "item_key": item.item_key, "filters": {}} if item else None


def chat() -> None:
    db = session()
    ids = user_ids(db)
    have = db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.organization_id == ORG_ID))
    if have and have > 50:
        print("Team chat already has", have, "messages; not writing again")
        return
    if not DRY:
        # The two alert posts sent while setting up (today) would sit before two years of history: take them out.
        db.execute(delete(ChatMessage).where(ChatMessage.organization_id == ORG_ID))
        db.commit()

    channels = {
        f"#{c.name}": c
        for c in db.scalars(select(ChatConversation).where(ChatConversation.kind == "channel"))
        if c.organization_id == ORG_ID
    }
    stream = _scene_messages()
    for place, (target, templates) in CHATTER.items():
        opened = at_ist(CHANNELS[place[1:]][4]).date() + timedelta(days=1)
        stream += _exchanges(templates, round(target * CHANNEL_SCALE), opened, BUSY.get(place, []), place)
    stream += _exchanges(DIRECT, DIRECT_TARGET, date(2025, 4, 2), [], None)
    per_board = BOARD_TARGET // len(BOARD_TALK)
    for board, templates in BOARD_TALK.items():
        made = at_ist(BOARD_MADE[board]).date() + timedelta(days=1)
        stream += _exchanges(templates, per_board, made, [], f"board:{board}")
    # The open-disputes alert posts in #fraud-and-disputes every weekday at 10 when more than 15 are open.
    alert_id, chart_id = db.execute(
        text("SELECT id, chart_id FROM alerts WHERE organization_id = 42 AND name = 'Open disputes above 15'")
    ).one()
    open_by_day = _open_disputes_by_day()
    for day in working_days(date(2026, 9, 28), END):
        if open_by_day.get(day, 0) > 15:
            words = ("Alert: Open disputes above 15\nIt fired: open_disputes > 15 (1 row matched of 1 in Open "
                     f"disputes).\nhttp://{SLUG}.localhost:5173/app/charts/{chart_id}/edit")  # fmt: skip
            stream.append((ist(day, "10:00"), "#fraud-and-disputes", "Ayesha Khan", words, ("alert", alert_id)))
    stream.sort(key=lambda item: item[0])
    if DRY:
        places: dict[str, int] = {}
        for _m, where, _w, _t, _c in stream:
            key = where if where.startswith(("#", "board:")) else where.split(":")[0]
            places[key] = places.get(key, 0) + 1
        print(len(stream), "messages planned", places)
        db.rollback()
        return

    conversations: dict[str, ChatConversation] = dict(channels)
    today: set[int] = set()  # conversations that moved today, and this week
    week: set[int] = set()
    last_moment = datetime(2000, 1, 1, tzinfo=IST)
    refused: dict[str, int] = {}
    posted = 0
    last_day: date | None = None
    for moment, where, who, words, card in stream:
        if not active(who, moment):
            continue
        day = moment.date()
        if last_day is not None and day != last_day:
            _read_day(db, ids, last_day, last_moment, today, week)
            db.commit()
            today = set()
            if day.isocalendar()[1] != last_day.isocalendar()[1]:
                week = set()
        last_day = day
        last_moment = max(last_moment, moment)
        clock.freeze(moment)
        auth = chat_access.auth_for(db, ORG_ID, ids[who])
        if auth is None:
            continue
        if where not in conversations:
            if where.startswith(("dm:", "group:")):
                others = [ids[n] for n in where.split(":", 1)[1].split("|") if n != who]
                conversations[where], _ = chat_service.open_dm(db, auth, others)
            elif where.startswith("board:"):
                board = db.scalar(select(Dashboard).where(Dashboard.name == where[6:]))
                try:
                    found = chat_service.thread_of(db, auth, board.id, create=True)
                except ApiError:
                    refused[f"{where} {who}: can't open the board"] = 1
                    continue
                conversations[where] = found
        conversation = conversations[where]
        try:
            with db.begin_nested():
                if isinstance(card, tuple) and card[0] == "alert":
                    chat_messages.post_as(
                        db, ORG_ID, ids[who], conversation.id, words, source="alert", source_id=card[1]
                    )  # fmt: skip
                else:
                    spec = _card(db, *card) if card else None
                    chat_messages.post(db, auth, conversation, _mentions(words, ids), spec, None)
        except (ApiError, chat_messages.CannotPost) as refusal:
            refused[f"{where} {who}: {refusal}"[:160]] = refused.get(f"{where} {who}: {refusal}"[:160], 0) + 1
            continue
        today.add(conversation.id)
        week.add(conversation.id)
        posted += 1
        if posted % 200 == 0:
            db.commit()
            print("posted", posted, "up to", moment.date())
    if last_day is not None:
        _read_day(db, ids, last_day, last_moment, today, week)
    db.commit()
    clock.reset()
    print("Team chat:", posted, "messages")
    for reason, count in sorted(refused.items()):
        print("  not posted:", count, reason)


# --- SQL editor -------------------------------------------------------------------------------------------------------

REF = date(2026, 12, 24)  # the day sqlbook's dates are written for
LAST_30 = date(2026, 11, 25)  # Home's "Query activity (30 days)" starts here
DATE_LITERAL = re.compile(r"DATE '(\d{4}-\d{2}-\d{2})'|'(\d{4}-\d{2}-\d{2})'")


def _months_back(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


def _as_of(sql: str, day: date) -> str:
    """The statement as someone would have typed it on `day`: its dates moved back by the same months (first of a
    month) or days, and the financial year named for that day."""
    months = (REF.year * 12 + REF.month) - (day.year * 12 + day.month)
    days = (REF - day).days

    def move(match: re.Match[str]) -> str:
        raw = match.group(1) or match.group(2)
        try:
            value = date.fromisoformat(raw)
        except ValueError:  # a typo such as month 13 stays as typed
            return match.group(0)
        moved = _months_back(value, months) if value.day == 1 else value - timedelta(days=days)
        return match.group(0).replace(raw, moved.isoformat())

    out = DATE_LITERAL.sub(move, sql)
    if day < date(2026, 4, 1):
        out = out.replace("FY 2026-27", "FY 2025-26")
    return out


def _per_day(day: date) -> float:
    """How many SQL editor runs a working day sees: a few at first, more as teams join, busy around the story."""
    if day >= LAST_30:
        base = 12.0
    elif day >= date(2026, 11, 1):
        base = 7.0
    elif day >= date(2026, 7, 1):
        base = 6.0
    elif day >= date(2026, 1, 1):
        base = 5.0
    elif day >= date(2025, 10, 1):
        base = 4.0
    elif day >= date(2025, 7, 1):
        base = 3.0
    else:
        base = 2.0
    for first, last, factor in (("2026-03-15", "2026-04-15", 1.4), ("2026-06-14", "2026-06-20", 1.6),
                                ("2026-07-10", "2026-09-30", 1.3), ("2026-09-08", "2026-09-30", 1.3)):  # fmt: skip
        if date.fromisoformat(first) <= day <= date.fromisoformat(last):
            base *= factor
    return base


def _duration(rand: random.Random, weight: int) -> int:
    """Milliseconds: most runs 80 ms to 3 s, heavier statements slower, now and then a 10-29 s one."""
    ms = weight * rand.lognormvariate(5.2, 0.75)  # median about 180 ms for a small table
    if rand.random() < 0.015:
        ms = rand.uniform(10_000, 29_000)
    return int(min(max(ms, 60), 29_500))


def _sql_tools(db: Any) -> tuple[dict[tuple[str, str], Any], dict[str, datetime]]:
    from app.connections import service as connections
    from app.models import Connection

    rows = db.scalars(select(Connection).where(Connection.organization_id == ORG_ID)).all()
    tools = {}
    for row in rows:
        tools[row.name] = (row, connections.config_from_row(db, row))
    return tools, {name: at_ist(when) for name, when in SOURCE_MADE.items()}


def _probe(tools: dict[str, Any], statements: list[Any]) -> dict[tuple[str, str], tuple[str, int, str | None]]:
    """Run each statement once (as written) against its source: (status, rows, error) as the SQL editor records."""
    from app.sqllab import checker, runner

    out: dict[tuple[str, str], tuple[str, int, str | None]] = {}
    for _who, (source, schema), weight, sql in statements:
        key = (source, sql)
        if key in out:
            continue
        _row, cfg = tools[source]
        try:
            checked = checker.check(sql, cfg)
        except ApiError as refusal:
            out[key] = ("rejected", 0, str(getattr(refusal, "message", refusal)))
            continue
        if weight >= 8 and sql in {s[3] for s in TOO_SLOW}:
            out[key] = ("failed", 0, None)  # filled in as a timeout when replayed
            continue
        try:
            fetched = runner.fetch_rows(cfg, checked.text, schema, timeout_s=30, max_rows=50_000)
            out[key] = ("success", len(fetched.rows), None)
        except runner.QueryFailed as failure:
            out[key] = ("failed", 0, failure.message)
        except runner.Stopped:
            out[key] = ("failed", 0, None)
    return out


def sql() -> None:
    """SQL editor history: about 2,100 runs from April 2025 by the people who use it, with real row counts and real
    error messages; every working day of the last 30 days busy. Also gives today's build-time rows (boards, charts and
    the first runs of the saved queries) their place in the last 30 days and real-looking run times."""
    from app.models import QueryHistory
    from app.sqllab import jobs, runner

    rand = random.Random(4402)
    db = session()
    ids = user_ids(db)
    done = db.scalar(
        select(func.count()).select_from(QueryHistory).where(
            QueryHistory.organization_id == ORG_ID, QueryHistory.created_at < datetime(2026, 11, 1, tzinfo=IST)
        )
    )  # fmt: skip
    if done and done > 100 and "--again" not in sys.argv:
        print("SQL editor history already written:", done, "runs before November 2026")
        return
    if "--again" in sys.argv:  # take out an earlier replay (never the build-day rows) and write it again
        db.execute(
            delete(QueryHistory).where(
                QueryHistory.organization_id == ORG_ID, QueryHistory.source == "sql_lab",
                QueryHistory.created_at < datetime(2026, 12, 26, tzinfo=IST),
            )
        )  # fmt: skip
        db.commit()
    tools, made = _sql_tools(db)
    saved_at = {name: at_ist(when) for name, when in SAVED_MADE.items()}
    corpus = EVERYDAY + SAVED_AS_STATEMENTS + KABIR_AS_STATEMENTS
    probed = _probe(tools, corpus + MISTAKES)
    bad = [(k[0], k[1][:60], v) for k, v in probed.items() if v[0] != "success" and (k[0], k[1]) not in
           {(s[1][0], s[3]) for s in MISTAKES}]  # fmt: skip
    for item in bad:
        print("  corpus statement doesn't run:", item)
    for (source, text_), (status, rows, _error) in probed.items():
        if status == "success" and rows == 0:
            print("  returns no rows:", source, text_[:70].replace("\n", " "))
    if DRY:
        print(len(probed), "statements probed")
        return
    corpus = [s for s in corpus if probed[(s[1][0], s[3])][0] == "success"]  # a broken one is a mistake, not a habit

    # Who may run what, when: the statement's people, after the source (and the saved query) exists.
    saved_sql = {sql_: name for name, (_who, _where, sql_) in SAVED_QUERIES.items()}
    kabir_sql = {sql_: at_ist(when) for _where, sql_, when in KABIR_SAVED.values()}

    def allowed(stmt: Any, who: str, moment: datetime) -> bool:
        people, (source, _schema), _w, sql_ = stmt
        if who not in people or moment < made[source]:
            return False
        if sql_ in saved_sql and moment < saved_at[saved_sql[sql_]]:
            return False
        return not (sql_ in kabir_sql and moment < kabir_sql[sql_])

    runners = list(RUNNERS)
    written = 0
    for day in working_days(date(2025, 4, 2), REF):
        count = max(5 if day >= LAST_30 else 0, int(rand.gauss(_per_day(day), _per_day(day) ** 0.5)))
        for _ in range(count):
            moment = ist(day, f"{rand.choice([9, 10, 10, 11, 11, 11, 12, 14, 15, 15, 16, 16, 17, 18])}:"
                              f"{rand.randint(0, 59):02d}")  # fmt: skip
            moment += timedelta(seconds=rand.randint(0, 59))
            people = [p for p in runners if active(p, moment)]
            who = rand.choices(people, [RUNNERS[p] for p in people])[0]
            roll = rand.random()
            if roll < 0.075:
                pool = [s for s in MISTAKES if allowed(s, who, moment)]
            elif roll < 0.078 and day < LAST_30:
                pool = [s for s in TOO_SLOW if allowed(s, who, moment)]
            else:
                pool = [s for s in corpus if allowed(s, who, moment)]
            if not pool:
                continue
            stmt = rand.choice(pool)
            _people, (source, schema), weight, sql_ = stmt
            status, rows, error = probed.get((source, sql_), ("failed", 0, None))
            duration = _duration(rand, weight)
            if stmt in TOO_SLOW:
                status, rows, error, duration = "failed", 0, runner.timeout_message(30), rand.randint(30_010, 30_400)
            elif status == "success" and weight >= 3 and rand.random() < 0.006:
                status, rows, duration = "stopped", 0, rand.randint(3_000, 12_000)  # someone pressed Stop
            elif status != "success":
                duration = rand.randint(15, 140) if status == "rejected" else rand.randint(40, 900)
            elif rows > 20:
                rows = max(1, int(rows * rand.uniform(0.9, 1.1)))
            row, cfg = tools[source]
            clock.freeze(moment)
            history = jobs.write_history(db, ORG_ID, ids[who], row, cfg, _as_of(sql_, day), schema, status,
                                         "sql_lab", error)  # fmt: skip
            history.duration_ms = duration
            history.row_count = rows
            history.finished_at = moment + timedelta(milliseconds=duration)
            written += 1
            if written % 500 == 0:
                db.commit()
                print("written", written, "up to", day)
    db.commit()
    clock.reset()
    print("SQL editor history:", written, "runs")
    _settle_build_rows(db, rand)
    db.close()


def _settle_build_rows(db: Any, rand: random.Random) -> None:
    """The rows build.py's work left today (boards and charts drawing, the first runs of the saved queries): spread
    over the last 30 working days, at office hours, each with a run time."""
    from app.models import QueryHistory

    today = datetime(2026, 12, 26, tzinfo=IST)
    rows = db.scalars(
        select(QueryHistory).where(QueryHistory.organization_id == ORG_ID, QueryHistory.created_at >= today)
    ).all()
    days = list(working_days(LAST_30, REF))
    for row in rows:
        moment = ist(rand.choice(days), f"{rand.choice([10, 11, 12, 14, 15, 16, 17])}:{rand.randint(0, 59):02d}")
        moment += timedelta(seconds=rand.randint(0, 59))
        weight = 3 if row.connection_name == "Paylark Payments" else 1
        if not row.duration_ms:
            row.duration_ms = _duration(rand, weight) if row.status == "success" else rand.randint(40, 700)
        row.created_at = moment
        row.finished_at = moment + timedelta(milliseconds=row.duration_ms)
    db.commit()
    print("Build-day runs placed in the last 30 days:", len(rows))


# --- Python editor ----------------------------------------------------------------------------------------------------

PY_RUNS: dict[str, list[str]] = {  # saved script -> when it ran (India time); the build-day run is the last one
    "Scorecard v4 vintage check": ["2026-10-07 10:30", "2026-11-04 10:20", "2026-12-02 10:45", "2026-12-16 15:30"],
    "East collections through the floods": ["2026-09-29 11:10", "2026-10-06 11:05", "2026-10-13 10:50",
                                            "2026-10-20 11:30", "2026-11-03 11:15", "2026-12-08 12:00"],
    "UPI failures by hour and bank": ["2026-11-04 11:00", "2026-11-11 11:05", "2026-11-18 10:55", "2026-11-25 11:00",
                                      "2026-12-02 11:10", "2026-12-09 11:00", "2026-12-16 11:05", "2026-12-23 11:00"],
}  # fmt: skip


def _wait_job(db: Any, job_id: str) -> Any:
    """Wait for the Python runner to finish the job (it runs in the pyrunner, as for anyone)."""
    import time as wall

    from app.models import PythonLabJob

    deadline = wall.monotonic() + 300
    while wall.monotonic() < deadline:
        db.expire_all()
        job = db.get(PythonLabJob, job_id)
        if job is not None and job.status in ("succeeded", "failed", "cancelled", "timed_out"):
            return job
        wall.sleep(3)
    raise RuntimeError(f"job {job_id} didn't finish in 5 minutes")


def _place_job(db: Any, job: Any, created: datetime, rand: random.Random) -> None:
    """The runner stamps start and finish with today's time: move them (and the log lines and files) to the run's
    own moment, keeping how long it took."""
    from app.models import PythonLabArtifact, PythonLabJobLog

    started = created + timedelta(milliseconds=rand.randint(900, 3500))
    shift = started - (job.started_at or started)
    took = (job.finished_at - job.started_at) if job.finished_at and job.started_at else timedelta(seconds=4)
    job.created_at, job.started_at, job.finished_at = created, started, started + took
    for line in db.scalars(select(PythonLabJobLog).where(PythonLabJobLog.job_id == job.id)):
        line.ts = line.ts + shift
    for item in db.scalars(select(PythonLabArtifact).where(PythonLabArtifact.job_id == job.id)):
        item.created_at = item.created_at + shift
    db.commit()


def _run_py(db: Any, who: str, ids: dict[str, int], moment: datetime, code: str, inputs: list[dict[str, Any]],
            script: Any = None) -> Any:  # fmt: skip
    from app.pylab import jobs as py_jobs

    auth = chat_access.auth_for(db, ORG_ID, ids[who])
    clock.freeze(moment)
    job = py_jobs.submit(
        db, organization_id=ORG_ID, user_id=ids[who], code=code, inputs=inputs, source="lab",
        environment_id=script.environment_id if script is not None else None,
        script_id=script.id if script is not None else None, script_name=script.name if script is not None else None,
        script_version=script.version if script is not None else None,
        can_bypass=auth.can("security_policies.bypass"),
    )  # fmt: skip
    clock.reset()
    return _wait_job(db, job.id)


def python() -> None:
    """Python editor history since 28 September 2026 (older runs are past the job retention): the saved scripts'
    regular runs, Kabir's Monday pack (saved as him, a failed first run, then weekly), and a few quick unsaved runs.
    Each job really runs in the pyrunner; its times are then moved to the run's moment."""
    from app.models import PythonLabJob, PythonLabScript
    from app.pylab import scripts as py_scripts

    rand = random.Random(5150)
    db = session()
    ids = user_ids(db)
    have = db.scalar(select(func.count()).select_from(PythonLabJob).where(PythonLabJob.organization_id == ORG_ID))
    if have and have > 5:
        print("Python editor history already written:", have, "jobs")
        return
    conns = {row.name: row.id for row in db.scalars(select(Connection).where(Connection.organization_id == ORG_ID))}
    scripts = {s.name: s for s in db.scalars(select(PythonLabScript).where(PythonLabScript.organization_id == ORG_ID))}

    # The build-day run of each saved script becomes its latest run.
    for name, script in scripts.items():
        if name not in PY_RUNS:
            continue
        built = db.scalars(select(PythonLabJob).where(PythonLabJob.script_id == script.id)).all()
        for job in built:
            _place_job(db, job, at_ist(PY_RUNS[name][-1]), rand)
        for when in PY_RUNS[name][:-1]:
            job = _run_py(db, _owner(db, script, ids), ids, at_ist(when), script.code, list(script.inputs or []),
                          script)  # fmt: skip
            _place_job(db, job, at_ist(when), rand)
            print("ran", name, when, job.status)

    # Kabir's Monday pack: saved as him, first run fails, version 2 the same morning, then every Monday.
    name, who, description, alias, sql_ = KABIR_SCRIPT
    if name not in scripts:
        inputs = [{"alias": alias, "type": "sql", "connection_id": conns["Paylark Lending"], "schema": "public",
                   "sql": sql_, "row_limit": 100000}]  # fmt: skip
        clock.freeze(at_ist("2026-09-28 09:20"))
        script = py_scripts.create(db, ORG_ID, ids[who], {"name": name, "description": description,
                                                          "code": KABIR_CODE_V1, "inputs": inputs})  # fmt: skip
        clock.reset()
        job = _run_py(db, who, ids, at_ist("2026-09-28 09:25"), KABIR_CODE_V1, list(script.inputs), script)
        _place_job(db, job, at_ist("2026-09-28 09:25"), rand)
        print("ran", name, "v1", job.status)
        clock.freeze(at_ist("2026-09-28 09:38"))
        script = py_scripts.save_version(db, script, ids[who], {"code": KABIR_CODE})
        clock.reset()
        day = date(2026, 9, 28)
        while day <= date(2026, 12, 21):
            when = ist(day, "09:41" if day == date(2026, 9, 28) else f"09:{rand.randint(25, 50)}")
            job = _run_py(db, who, ids, when, KABIR_CODE, list(script.inputs), script)
            _place_job(db, job, when, rand)
            print("ran", name, day, job.status)
            day += timedelta(days=7)

    for who, when, alias, (source, schema), sql_, code in QUICK_RUNS:
        inputs = [{"alias": alias, "type": "sql", "connection_id": conns[source], "schema": schema, "sql": sql_,
                   "row_limit": 100000}]  # fmt: skip
        job = _run_py(db, who, ids, at_ist(when), code, inputs)
        _place_job(db, job, at_ist(when), rand)
        print("quick run", who, when, job.status)
    db.close()


def _owner(db: Any, script: Any, ids: dict[str, int]) -> str:
    names = {uid: name for name, uid in ids.items()}
    return names[script.created_by]


# --- Kabir's own corner -----------------------------------------------------------------------------------------------

KABIR = "Kabir Malhotra"
KABIR_FAVOURITE_BOARDS = [("Lending portfolio overview", "2025-04-16 09:10"), ("Credit risk", "2025-05-06 10:05"),
                          ("Paylark Pay payments", "2025-06-06 09:40"), ("Finance & treasury", "2026-02-04 10:20"),
                          ("Fraud & disputes", "2026-09-14 09:35")]  # fmt: skip
KABIR_FAVOURITE_CHARTS = [("Loan book today", "2025-04-16 09:12"), ("30+ DPD today", "2025-05-06 10:07"),
                          ("Payment success rate, last 30 days", "2025-06-06 09:42"),
                          ("Money saved by fraud rules", "2026-09-21 18:40")]  # fmt: skip
KABIR_VIEWS = [  # board, view name, state, saved at
    ("Lending portfolio overview", "MSME loans, all zones",
     {"tab": None, "filters": {"f1": ["MSME loan"]}, "cross_filters": []}, "2025-10-14 17:25"),
    ("Paylark Pay payments", "North and Central merchants",
     {"tab": None, "filters": {"f0": ["North", "Central"]}, "cross_filters": []}, "2026-03-09 12:15"),
]  # fmt: skip
KABIR_COMMENTS = [  # board, India time, text
    ("Credit risk", "2026-04-02 10:20", "Scorecard v4 went live yesterday. @Varun can we add a v3/v4 split to the "
                                        "vintage tab once the first month is in?"),
    ("Paylark Pay payments", "2026-06-15 09:15", "Thanks all for yesterday. The outage review is in the Documents. "
                                                 "Success rate is back above 98% this morning."),
    ("Finance & treasury", "2026-10-05 18:10", "@Deepa the September P&L looks right to me. Good to share with the "
                                               "board."),
    ("Lending portfolio overview", "2026-12-21 11:40", "Using this board for the investor update this week. "
                                                       "@Varun please keep the 25 December figures frozen until "
                                                       "Monday."),
]  # fmt: skip


def kabir() -> None:
    """Kabir's own things, written as him with the clock at each moment (he never signs in for this): his saved
    queries, starred boards and charts, saved views, a few board comments, and his bell: everything read up to
    22 December, the last days' mentions and DMs still unread."""
    from app.charts import service as chart_service
    from app.dashboards import service as board_service
    from app.models import Chart, ChatMember, SavedQuery
    from app.sqllab import saved

    db = session()
    ids = user_ids(db)
    me = ids[KABIR]
    conns = {row.name: row.id for row in db.scalars(select(Connection).where(Connection.organization_id == ORG_ID))}
    mine = {r.name for r in db.scalars(select(SavedQuery).where(SavedQuery.created_by == me))}
    for name, ((source, schema), sql_, when) in KABIR_SAVED.items():
        if name in mine:
            continue
        clock.freeze(at_ist(when))
        saved.create(db, ORG_ID, me, {"name": name, "connection_id": conns[source], "schema_name": schema,
                                      "sql_text": sql_})  # fmt: skip
        print("saved query", name)
    boards = {b.name: b for b in db.scalars(select(Dashboard).where(Dashboard.organization_id == ORG_ID))}
    charts = {c.name: c for c in db.scalars(select(Chart).where(Chart.organization_id == ORG_ID))}
    for name, when in KABIR_FAVOURITE_BOARDS:
        clock.freeze(at_ist(when))
        board_service.set_favorite(db, boards[name], me, True)
    for name, when in KABIR_FAVOURITE_CHARTS:
        clock.freeze(at_ist(when))
        chart_service.set_favorite(db, charts[name], me, True)
    print("starred", len(KABIR_FAVOURITE_BOARDS), "boards and", len(KABIR_FAVOURITE_CHARTS), "charts")
    for board, view, state, when in KABIR_VIEWS:
        clock.freeze(at_ist(when))
        try:
            board_service.create_view(db, boards[board], me, {"name": view, "state": state})
            print("saved view", board, view)
        except ApiError as refusal:
            db.rollback()
            print("view", view, "-", refusal)
    auth = chat_access.auth_for(db, ORG_ID, me)
    for board, when, words in KABIR_COMMENTS:
        clock.freeze(at_ist(when))
        thread = chat_service.thread_of(db, auth, boards[board].id, create=True)
        chat_messages.post(db, auth, thread, _mentions(words, ids), None, None)
        db.commit()
    print("board comments:", len(KABIR_COMMENTS))
    # His bell: read everything up to the evening of 22 December; the last two days stay unread.
    cut = at_ist("2026-12-23 00:00")
    clock.freeze(at_ist("2026-12-22 21:05"))
    for member in db.scalars(select(ChatMember).where(ChatMember.user_id == me, ChatMember.left_at.is_(None))):
        conversation = db.get(ChatConversation, member.conversation_id)
        seq = db.scalar(
            select(func.max(ChatMessage.seq)).where(
                ChatMessage.conversation_id == conversation.id, ChatMessage.created_at < cut
            )
        )  # fmt: skip
        if seq:
            chat_messages.mark_read(db, auth, conversation, seq)
    db.commit()
    clock.reset()
    unread = db.execute(
        text("SELECT count(*) FROM chat_notifications WHERE organization_id = 42 AND user_id = :me "
             "AND read_at IS NULL"),
        {"me": me},
    ).scalar()  # fmt: skip
    print("Kabir's unread notifications:", unread)
    db.close()


def bells() -> None:
    """Notifications people would long since have opened: when someone replied in a conversation, the app moved
    their read position but kept the bell rows of the messages before it. Read those as the person (the evening the
    reply was sent), so bells hold only the last days: Kabir's from 23 December, a few days for everyone else.
    People who left keep theirs."""
    from app.chat import notify
    from app.models import ChatNotification

    db = session()
    ids = user_ids(db)
    cuts = {name: ist(day, "00:00") for name, day in UNREAD_FROM.items()}
    cuts[KABIR] = at_ist("2026-12-23 00:00")
    total = 0
    for name, uid in ids.items():
        if name in GONE:
            continue
        cut = cuts.get(name, at_ist("2026-12-22 00:00"))
        pending = db.execute(
            select(ChatNotification.conversation_id, func.max(ChatMessage.seq))
            .join(ChatMessage, ChatMessage.id == ChatNotification.message_id)
            .where(ChatNotification.user_id == uid, ChatNotification.read_at.is_(None), ChatMessage.created_at < cut)
            .group_by(ChatNotification.conversation_id)
        ).all()
        for conversation_id, seq in pending:
            last = db.scalar(select(func.max(ChatMessage.created_at)).where(
                ChatMessage.conversation_id == conversation_id, ChatMessage.seq <= seq))  # fmt: skip
            clock.freeze(min(last + timedelta(hours=rng.randint(2, 20)), cut - timedelta(minutes=5)))
            total += notify.read_up_to(db, uid, conversation_id, seq)
    db.commit()
    clock.reset()
    left = db.execute(text("SELECT u.first_name, count(*) FROM chat_notifications n JOIN users u ON u.id = n.user_id "
                           "WHERE n.organization_id = 42 AND n.read_at IS NULL "
                           "GROUP BY 1 ORDER BY 1")).all()  # fmt: skip
    print("read", total, "old bell rows; unread now:", left)
    db.close()


DAILY_READERS = {"Kabir Malhotra", "Omkar Deshpande", "Varun Bhatia", "Zoya Sheikh", "Rhea Dsouza", "Ishita Chawla",
                 "Nikhil Fernandes", "Tejas Patil", "Ayesha Khan", "Debjani Ghosh", "Manoj Pandey", "Sreeja Nair",
                 "Deepa Venkatesh", "Nandita Sen"}  # fmt: skip
UNREAD_FROM = {"Kabir Malhotra": date(2026, 12, 22), "Raghav Menon": date(2026, 12, 14),
               "Mohit Khanna": date(2026, 12, 23), "Lalitha Srinivasan": date(2026, 12, 10)}  # fmt: skip


def _read_day(
    db: Any, ids: dict[str, int], day: date, after: datetime, today: set[int], week: set[int]
) -> None:  # fmt: skip
    """End of a working day: daily readers read what moved today; everyone else catches up on Fridays with the
    whole week. A few people leave their last days unread, so their bell has something in it."""
    from app.models import ChatMember

    names = {uid: name for name, uid in ids.items()}
    friday = day.weekday() == 4
    start = max(after + timedelta(minutes=10), ist(day, "19:00"))
    for conversation_id in week if friday else today:
        conversation = db.get(ChatConversation, conversation_id)
        members = db.scalars(
            select(ChatMember).where(ChatMember.conversation_id == conversation_id, ChatMember.left_at.is_(None))
        ).all()
        for member in members:
            name = names.get(member.user_id)
            if name is None or (name not in DAILY_READERS and not friday):
                continue
            if name in DAILY_READERS and conversation_id not in today:
                continue
            if name in UNREAD_FROM and day >= UNREAD_FROM[name]:
                continue
            moment = start + timedelta(minutes=rng.randint(0, 150))
            if not active(name, moment):
                continue
            clock.freeze(moment)
            auth = chat_access.auth_for(db, ORG_ID, member.user_id)
            if auth is not None:
                chat_messages.mark_read(db, auth, conversation, conversation.last_seq)


STEPS = ["chat", "sql", "kabir", "bells", "python"]

if __name__ == "__main__":
    for step in [a for a in sys.argv[1:] if not a.startswith("--")] or STEPS:
        print(f"== {step}")
        globals()[step]()
