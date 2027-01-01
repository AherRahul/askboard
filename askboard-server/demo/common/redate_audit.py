"""Re-date the demo companies' build-day Audit trail entries to match their backdated history.

The founder asked for this on 2026-12-26 ("yes, re-date the audit trail entries"). The build scripts made every
object through the API on 2026-12-26, and each company's backdate.py then moved the objects' own dates into
2025-2026. The Audit trail kept the build day, because a trigger (`audit_log_no_update`, migration 0009) refuses
every UPDATE. For the demo workspaces named on the command line, this script:

- **Picks the build's entries:** created on or after 2026-12-26 (IST), and made by the build scripts (a
  `python-httpx` or `HeadlessChrome` user agent) or by the server on their behalf (no user agent). It skips the
  owner admins' server-side entries, because those come from the founder's own browser use. Entries from the
  founder's own browser (a normal Chrome user agent) keep their real dates.
- **Gives each entry a new time:**
  - a create, invite, upload or add takes its object's `created_at` (memberships: `joined_at`);
  - a later action on the same object takes the matching version's date when there is one (board, automation
    and Python script versions, alert deliveries, export jobs). Otherwise it is spread, in the original order,
    between the object's `created_at` and its `updated_at`, or placed a few minutes after the previous action;
  - sign-ins and sign-outs go on the person's working days, a few minutes before their first action that day
    (or on other weekdays between joining and last seen), in office hours, IST;
  - anything else follows the same person's previous entry by a few minutes.
- **Fixes the details:** build-day timestamps inside `before` and `after` move with their entry (`created_at`
  becomes the object's own), and `search_text` is rebuilt the way app/core/audit.py builds it.
- **Fixes the device:** scripted entries get a normal browser user agent per person, of the version that was
  current on that date, and a stable address. Addresses are from the documentation ranges (RFC 5737:
  192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24), so none belongs to anyone real.
- **Writes in ONE transaction:** disable the trigger, update, enable it again. DDL is transactional in Postgres,
  so any failure rolls everything back with the trigger still on. Only this table's trigger is touched, and only
  rows of the named workspaces are changed.

Usage, in the api container:
    docker compose exec -T -e PYTHONPATH=/code -w /code api python demo/common/redate_audit.py 41 42 43
    ... --apply        (without it, the script only prints what it would do)
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.audit import _search_text
from app.db import get_engine

IST = ZoneInfo("Asia/Kolkata")
BUILD_DAY = datetime(2026, 12, 26, tzinfo=IST)
STORY_END = datetime(2026, 12, 25, 19, 0, tzinfo=IST)
SCRIPTED = ("python-httpx", "HeadlessChrome")
TRIGGER = "audit_log_no_update"
BUILD_STAMP = re.compile(r"^2026-12-2[67]T")  # build-day timestamps inside before/after (UTC can run into the 27th)

# entity_type -> (table, the column that says when it was made)
TABLES: dict[str, tuple[str, str]] = {
    "alert": ("alerts", "created_at"),
    "chart": ("charts", "created_at"),
    "chat_channel": ("chat_conversations", "created_at"),
    "connection": ("connections", "created_at"),
    "dashboard": ("dashboards", "created_at"),
    "data_context_table": ("data_context_tables", "created_at"),
    "dataset": ("datasets", "created_at"),
    "document_collection": ("document_collections", "created_at"),
    "document_file": ("document_files", "created_at"),
    "invitation": ("invitations", "created_at"),
    "python_script": ("python_lab_scripts", "created_at"),
    "role": ("roles", "created_at"),
    "saved_query": ("saved_queries", "created_at"),
    "security_policy": ("security_policies", "created_at"),
    "share_link": ("share_links", "created_at"),
    "tv_screen": ("tv_screens", "created_at"),
    "verified_answer": ("verified_answers", "created_at"),
    "workflow": ("workflows", "created_at"),
}
# Tables without updated_at (a later action then just follows the previous one).
NO_UPDATED_AT = {"document_files", "invitations"}
CREATE_ACTIONS = {"create", "invite", "upload", "add"}
# entity_type -> (versions table, its parent column): an update naming `version` happened when that version was saved.
VERSIONS = {
    "dashboard": ("dashboard_versions", "dashboard_id"),
    "workflow": ("workflow_versions", "workflow_id"),
    "python_script": ("python_lab_script_versions", "script_id"),
}
# Each company's office address (shared by everyone there) and the range its people's home addresses come from.
NETWORKS = {41: "203.0.113", 42: "198.51.100", 43: "192.0.2"}
WEBKIT = "AppleWebKit/537.36 (KHTML, like Gecko)"


@dataclass
class Entry:
    id: int
    organization_id: int
    actor_user_id: int | None
    actor_email: str | None
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: str | None
    before: Any
    after: Any
    user_agent: str | None
    old: datetime
    new: datetime | None = None
    how: str = ""
    notes: list[str] = field(default_factory=list)


def is_build_day(value: datetime | None) -> bool:
    return value is None or value >= BUILD_DAY


# --- Reading ----------------------------------------------------------------------------------------------------------


def owner_ids(conn: Connection, orgs: list[int]) -> set[int]:
    rows = conn.execute(
        text("select user_id from memberships where organization_id = any(:o) and is_owner"), {"o": orgs}
    )
    return {int(r[0]) for r in rows}


def build_entries(conn: Connection, orgs: list[int]) -> list[Entry]:
    """The build's entries, oldest first (see the module doc for what counts)."""
    owners = owner_ids(conn, orgs)
    rows = conn.execute(
        text(
            "select id, organization_id, actor_user_id, actor_email, actor_name, action, entity_type, entity_id, "
            "before, after, user_agent, created_at from audit_log "
            "where organization_id = any(:o) and created_at >= :day order by id"
        ),
        {"o": orgs, "day": BUILD_DAY},
    )
    picked: list[Entry] = []
    for r in rows:
        agent = r[10]
        scripted = agent is not None and any(mark in agent for mark in SCRIPTED)
        server_side = agent is None and (r[2] is None or int(r[2]) not in owners)
        if scripted or server_side:
            picked.append(Entry(*r[:11], old=r[11]))
    return picked


def object_times(
    conn: Connection, entity_type: str, ids: set[str], org: int
) -> dict[str, tuple[datetime, datetime | None]]:
    """created and updated time of each object that still exists (id as text -> (created, updated))."""
    if entity_type not in TABLES or not ids:
        return {}
    table, made = TABLES[entity_type]
    updated = "null" if table in NO_UPDATED_AT else "updated_at"
    numeric = [int(i) for i in ids if i and i.isdigit()]
    rows = conn.execute(
        text(f"select id::text, {made}, {updated} from {table} where organization_id = :org and id = any(:ids)"),
        {"org": org, "ids": numeric},
    )
    return {r[0]: (r[1], r[2]) for r in rows}


def version_time(conn: Connection, entity_type: str, entity_id: str, version: Any, org: int) -> datetime | None:
    if entity_type not in VERSIONS or not isinstance(version, int) or not (entity_id or "").isdigit():
        return None
    table, parent = VERSIONS[entity_type]
    return conn.execute(
        text(f"select created_at from {table} where organization_id = :org and {parent} = :id and version = :v"),
        {"org": org, "id": int(entity_id), "v": version},
    ).scalar()


def linked_time(conn: Connection, entry: Entry) -> datetime | None:
    """An action whose details name another row (an alert's delivery, a board's export job) happened with it."""
    after = entry.after if isinstance(entry.after, dict) else {}
    if entry.entity_type == "alert" and isinstance(after.get("delivery_id"), int):
        return conn.execute(
            text("select started_at from alert_deliveries where organization_id = :org and id = :id"),
            {"org": entry.organization_id, "id": after["delivery_id"]},
        ).scalar()
    if entry.entity_type == "dashboard" and isinstance(after.get("job_id"), int):
        return conn.execute(
            text("select created_at from export_jobs where organization_id = :org and id = :id"),
            {"org": entry.organization_id, "id": after["job_id"]},
        ).scalar()
    if isinstance(after.get("version"), int) and entry.action != "create":
        return version_time(conn, entry.entity_type, entry.entity_id or "", after["version"], entry.organization_id)
    return None


def memberships(conn: Connection, org: int) -> dict[int, tuple[datetime, datetime | None]]:
    rows = conn.execute(
        text("select user_id, joined_at, last_seen_at from memberships where organization_id = :org"), {"org": org}
    )
    return {int(r[0]): (r[1], r[2]) for r in rows}


def organization_start(conn: Connection, org: int) -> datetime | None:
    made = conn.execute(text("select created_at from organizations where id = :org"), {"org": org}).scalar()
    if made is not None and not is_build_day(made):
        return made
    earliest = conn.execute(
        text("select min(created_at) from connections where organization_id = :org"), {"org": org}
    ).scalar()
    return None if earliest is None or is_build_day(earliest) else earliest - timedelta(hours=2)


# --- Placing ----------------------------------------------------------------------------------------------------------


def office_hours(day: date, rng: random.Random, start: float = 9.5, end: float = 18.5) -> datetime:
    minutes = rng.randint(int(start * 60), int(end * 60))
    return datetime.combine(day, time(minutes // 60, minutes % 60, rng.randint(0, 59)), IST)


def in_office_hours(when: datetime, rng: random.Random) -> datetime:
    """The same working day (a weekend moves to the Friday before), at a time between 10:00 and 18:30 IST."""
    day = when.astimezone(IST).date()
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    local = when.astimezone(IST)
    if day == local.date() and time(9, 30) <= local.time() <= time(19, 0):
        return when
    return office_hours(day, rng, 10.0, 18.5)


def keep_order(conn: Connection, entries: list[Entry]) -> None:
    """Last pass: nobody acts before they joined, and each object's entries keep their original order."""
    joined: dict[tuple[int, int], datetime] = {}
    for org in {e.organization_id for e in entries}:
        for user, (start, _seen) in memberships(conn, org).items():
            if not is_build_day(start):
                joined[(org, user)] = start
    groups: dict[tuple[int, str, str], list[Entry]] = defaultdict(list)
    for entry in entries:
        if entry.new is None:
            continue
        start = joined.get((entry.organization_id, entry.actor_user_id or 0))
        if start is not None and entry.new < start and entry.entity_type != "member":
            entry.notes.append("before the person joined, moved to their first day")
            entry.new = start + timedelta(hours=1, minutes=entry.id % 50)
        groups[(entry.organization_id, entry.entity_type, entry.entity_id or "")].append(entry)
    for group in groups.values():
        previous: datetime | None = None
        for entry in group:  # already in id order, which is the order things really happened
            if previous is not None and entry.new is not None and entry.new <= previous:
                entry.new = previous + timedelta(minutes=1 + entry.id % 3)
            previous = entry.new


def place_objects(conn: Connection, entries: list[Entry]) -> None:
    """Pass 1: entries about an object that still exists take their time from it."""
    groups: dict[tuple[int, str, str], list[Entry]] = defaultdict(list)
    for entry in entries:
        if entry.entity_type in TABLES and entry.entity_id:
            groups[(entry.organization_id, entry.entity_type, entry.entity_id)].append(entry)
    by_type: dict[tuple[int, str], set[str]] = defaultdict(set)
    for org, kind, ident in groups:
        by_type[(org, kind)].add(ident)
    times: dict[tuple[int, str, str], tuple[datetime, datetime | None]] = {}
    for (org, kind), ids in by_type.items():
        for ident, pair in object_times(conn, kind, ids, org).items():
            times[(org, kind, ident)] = pair

    for key, group in groups.items():
        if key not in times or is_build_day(times[key][0]):
            continue  # deleted, or never backdated: pass 3 places these after the person's previous entry
        made, updated = times[key]
        end = (
            updated
            if updated is not None and not is_build_day(updated) and updated > made + timedelta(minutes=2)
            else None
        )
        later = [e for e in group if e.action not in CREATE_ACTIONS]
        previous = made
        for index, entry in enumerate(group):
            if entry.action in CREATE_ACTIONS:
                entry.new, entry.how = made, "object created"
                continue
            linked = linked_time(conn, entry)
            if linked is not None and not is_build_day(linked) and linked >= made:
                entry.new, entry.how = linked, "linked row"
            elif end is not None:
                share = (later.index(entry) + 1) / len(later)
                when = made + (end - made) * share
                if share < 1:  # the last edit is updated_at itself; the ones before it fall in office hours
                    when = in_office_hours(when, random.Random(entry.id))
                entry.new, entry.how = when, "between created and updated"
            else:
                entry.new, entry.how = previous + timedelta(minutes=2 + index % 4), "after previous action"
            if entry.new <= previous:  # keep each object's own order
                entry.new = previous + timedelta(seconds=40)
            previous = entry.new


def place_members(conn: Connection, entries: list[Entry]) -> None:
    """Pass 2: adding a member happened when they joined; the plan was set when the workspace began."""
    for org in {e.organization_id for e in entries}:
        joined = memberships(conn, org)
        start = organization_start(conn, org)
        for entry in (e for e in entries if e.organization_id == org and e.new is None):
            if entry.entity_type == "member" and entry.action == "create":
                # The entry names the person by user id (in its details; the entity id is the same number).
                details = entry.after if isinstance(entry.after, dict) else {}
                user = details.get("user_id") or (int(entry.entity_id) if (entry.entity_id or "").isdigit() else 0)
                when = joined.get(int(user), (None, None))[0]
                if when is not None and not is_build_day(when):
                    entry.new, entry.how = when, "member joined"
            elif entry.entity_type == "plan" and start is not None:
                entry.new, entry.how = start, "workspace began"


def place_rest(entries: list[Entry]) -> None:
    """Pass 3: anything still unplaced (not a sign-in) follows the same person's previous entry by a few minutes."""
    by_actor: dict[tuple[int, int | None], list[Entry]] = defaultdict(list)
    for entry in entries:
        if entry.entity_type != "user":
            by_actor[(entry.organization_id, entry.actor_user_id)].append(entry)
    for group in by_actor.values():
        for index, entry in enumerate(group):
            if entry.new is not None:
                continue
            before = next((e.new for e in reversed(group[:index]) if e.new is not None), None)
            after = next((e.new for e in group[index + 1 :] if e.new is not None), None)
            if before is not None:
                entry.new, entry.how = before + timedelta(minutes=1 + index % 3), "after the person's previous entry"
            elif after is not None:
                entry.new, entry.how = after - timedelta(minutes=2), "before the person's next entry"


def place_sign_ins(conn: Connection, entries: list[Entry]) -> None:
    """Pass 4: each sign-in goes a few minutes before the person's first action on one of their working days."""
    for org in {e.organization_id for e in entries}:
        joined = memberships(conn, org)
        actions: dict[int | None, list[datetime]] = defaultdict(list)
        for entry in entries:
            if entry.organization_id == org and entry.entity_type != "user" and entry.new is not None:
                actions[entry.actor_user_id].append(entry.new)
        sign_ins: dict[int | None, list[Entry]] = defaultdict(list)
        for entry in entries:
            if entry.organization_id == org and entry.entity_type == "user":
                sign_ins[entry.actor_user_id].append(entry)
        for actor, rows in sign_ins.items():
            rng = random.Random(f"{org}-{actor}")
            first_by_day: dict[date, datetime] = {}
            for when in sorted(actions.get(actor, [])):
                first_by_day.setdefault(when.astimezone(IST).date(), when)
            logins = [r for r in rows if r.action == "login"]
            days = sorted(first_by_day)
            if len(days) > len(logins):
                days = sorted(rng.sample(days, len(logins)))
            starts = [first_by_day[d] - timedelta(minutes=rng.randint(3, 25)) for d in days]
            # More sign-ins than working days with actions: other weekdays between joining and last seen.
            span_start, span_end = joined.get(actor or 0, (None, None))
            if span_start is None or is_build_day(span_start):
                span_start = min(first_by_day.values(), default=None)
            if span_end is None or is_build_day(span_end):
                span_end = STORY_END
            taken = {s.astimezone(IST).date() for s in starts}
            if span_start is not None:
                weekdays = [
                    span_start.astimezone(IST).date() + timedelta(days=n)
                    for n in range((span_end - span_start).days + 1)
                ]
                spare = [d for d in weekdays if d.weekday() < 5 and d not in taken]
                rng.shuffle(spare)
                for day in spare[: max(0, len(logins) - len(starts))]:
                    starts.append(office_hours(day, rng, 9.0, 10.5))
            starts.sort()
            for login, when in zip(logins, starts, strict=False):
                login.new, login.how = when, "sign-in before that day's work"
            for entry in rows:  # sign-outs: the evening of the sign-in before them
                if entry.action == "login":
                    continue
                earlier = [r.new for r in logins if r.new is not None and r.id < entry.id]
                if earlier:
                    day = earlier[-1].astimezone(IST).date()
                    entry.new, entry.how = office_hours(day, rng, 17.5, 19.0), "sign-out that evening"


# --- Details and device -----------------------------------------------------------------------------------------------


def shift_stamps(value: Any, delta: timedelta, made: datetime | None, key: str | None = None) -> Any:
    """Move build-day ISO timestamps inside before/after by the entry's own shift; `created_at` becomes the
    object's creation time."""
    if isinstance(value, dict):
        return {k: shift_stamps(v, delta, made, k) for k, v in value.items()}
    if isinstance(value, list):
        return [shift_stamps(v, delta, made, key) for v in value]
    if isinstance(value, str) and BUILD_STAMP.match(value):
        try:
            stamp = datetime.fromisoformat(value)
        except ValueError:
            return value
        moved = made if key == "created_at" and made is not None else stamp + delta
        return moved.isoformat()
    return value


def chrome_major(day: date) -> int:
    return min(159, 132 + (day - date(2025, 1, 14)).days // 28)


def user_agent(actor: int | None, when: datetime) -> str:
    """The person's usual browser, at the version that was current that day."""
    day = when.astimezone(IST).date()
    v = chrome_major(day)
    pick = random.Random(f"browser-{actor}").random()
    if pick < 0.55:
        return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {WEBKIT} Chrome/{v}.0.0.0 Safari/537.36"
    if pick < 0.70:
        return f"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) {WEBKIT} Chrome/{v}.0.0.0 Safari/537.36"
    if pick < 0.85:
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{v}.0.0.0 Safari/537.36 Edg/{v}.0.0.0"
        )
    if pick < 0.95:
        safari = "18.3" if day < date(2025, 7, 1) else "18.6" if day < date(2025, 10, 1) else "26.1"
        return (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
            f"Version/{safari} Safari/605.1.15"
        )
    firefox = 134 + (day - date(2025, 1, 7)).days // 28
    return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{firefox}.0) Gecko/20100101 Firefox/{firefox}.0"


def address(org: int, actor: int | None, when: datetime) -> str:
    """Mostly the office's one address; on some days the person's home address."""
    net = NETWORKS.get(org, "192.0.2")
    home = random.Random(f"{org}-{actor}-{when.astimezone(IST).date()}").random() < 0.2
    return f"{net}.{100 + (actor or 0) % 120}" if home else f"{net}.10"


# --- Main -------------------------------------------------------------------------------------------------------------


def plan_changes(conn: Connection, orgs: list[int]) -> list[Entry]:
    entries = build_entries(conn, orgs)
    place_objects(conn, entries)
    place_members(conn, entries)
    place_rest(entries)
    place_sign_ins(conn, entries)
    keep_order(conn, entries)
    for entry in entries:
        if entry.new is not None and entry.new > STORY_END:
            entry.notes.append(f"after the story's end ({entry.new:%Y-%m-%d %H:%M}), clamped")
            entry.new = STORY_END - timedelta(minutes=entry.id % 120)
    return entries


def report(entries: list[Entry]) -> None:
    placed = [e for e in entries if e.new is not None]
    print(f"build entries: {len(entries)}; placed: {len(placed)}; left as they are: {len(entries) - len(placed)}")
    for org in sorted({e.organization_id for e in entries}):
        mine = [e for e in placed if e.organization_id == org]
        if mine:
            first, last = min(e.new for e in mine if e.new), max(e.new for e in mine if e.new)
            print(
                f"  org {org}: {len(mine)} entries, {first.astimezone(IST):%Y-%m-%d} to {last.astimezone(IST):%Y-%m-%d}"
            )
    print("how:", dict(Counter(e.how for e in placed)))
    unplaced = Counter((e.entity_type, e.action) for e in entries if e.new is None)
    if unplaced:
        print("not placed (kept on the build day):", dict(unplaced))
    notes = [f"#{e.id} {e.entity_type}.{e.action}: {n}" for e in entries for n in e.notes]
    for line in notes[:20]:
        print("  note", line)
    sample = random.Random(7).sample(placed, min(12, len(placed)))
    for e in sorted(sample, key=lambda x: x.id):
        old = f"{e.old.astimezone(IST):%Y-%m-%d %H:%M}"
        new = f"{e.new.astimezone(IST):%Y-%m-%d %H:%M}" if e.new else "-"
        print(f"  #{e.id} {e.actor_email} {e.action} {e.entity_type}#{e.entity_id}: {old} -> {new} ({e.how})")


def apply(conn: Connection, entries: list[Entry], made_by_object: dict[int, datetime | None]) -> int:
    changes = []
    for e in entries:
        if e.new is None:
            continue
        delta = e.new - e.old
        before = shift_stamps(e.before, delta, made_by_object.get(e.id))
        after = shift_stamps(e.after, delta, made_by_object.get(e.id))
        scripted = e.user_agent is not None
        row = {
            "actor_email": e.actor_email,
            "actor_name": e.actor_name,
            "action": e.action,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "before": before,
            "after": after,
        }
        changes.append(
            {
                "id": e.id,
                "org": e.organization_id,
                "at": e.new,
                "before": None if before is None else json.dumps(before, ensure_ascii=False),
                "after": None if after is None else json.dumps(after, ensure_ascii=False),
                "agent": user_agent(e.actor_user_id, e.new) if scripted else None,
                "ip": address(e.organization_id, e.actor_user_id, e.new) if scripted else None,
                "search": _search_text(row),
            }
        )
    conn.execute(text(f"ALTER TABLE audit_log DISABLE TRIGGER {TRIGGER}"))
    conn.execute(
        text(
            "update audit_log set created_at = :at, before = cast(:before as jsonb), after = cast(:after as jsonb), "
            "user_agent = :agent, ip = cast(:ip as inet), search_text = :search "
            "where id = :id and organization_id = :org"
        ),
        changes,
    )
    conn.execute(text(f"ALTER TABLE audit_log ENABLE TRIGGER {TRIGGER}"))
    return len(changes)


def creation_times(conn: Connection, entries: list[Entry]) -> dict[int, datetime | None]:
    """Each entry's object creation time (for `created_at` inside before/after)."""
    out: dict[int, datetime | None] = {}
    cache: dict[tuple[int, str], dict[str, tuple[datetime, datetime | None]]] = {}
    for e in entries:
        if e.entity_type not in TABLES or not e.entity_id:
            continue
        key = (e.organization_id, e.entity_type)
        if key not in cache:
            ids = {x.entity_id for x in entries if (x.organization_id, x.entity_type) == key and x.entity_id}
            cache[key] = object_times(conn, e.entity_type, ids, e.organization_id)
        made = cache[key].get(e.entity_id, (None, None))[0]
        out[e.id] = None if is_build_day(made) else made
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("orgs", nargs="+", type=int, help="the demo workspaces' organization ids")
    parser.add_argument("--apply", action="store_true", help="write the changes (default: only report them)")
    parser.add_argument(
        "--drop",
        nargs="*",
        type=int,
        default=[],
        help="ids of leftover entries from a build's discarded test runs (for example AI tool calls whose run was "
        "thrown away) to delete instead of re-dating; only rows of the named workspaces are touched",
    )
    args = parser.parse_args()
    engine = get_engine()
    with engine.connect() as conn:
        entries = [e for e in plan_changes(conn, args.orgs) if e.id not in set(args.drop)]
        report(entries)
        if args.drop:
            found = conn.execute(
                text(
                    "select id, action, entity_type, created_at from audit_log "
                    "where organization_id = any(:o) and id = any(:ids) order by id"
                ),
                {"o": args.orgs, "ids": args.drop},
            ).all()
            print(f"to delete: {len(found)} of {len(args.drop)} ids:", [f"#{r[0]} {r[2]}.{r[1]}" for r in found])
        if not args.apply:
            print("dry run: nothing written (add --apply)")
            return
        made = creation_times(conn, entries)
    with engine.begin() as conn:  # one transaction: trigger off, update, trigger on (a DELETE isn't blocked)
        written = apply(conn, entries, made)
        dropped = conn.execute(
            text("delete from audit_log where organization_id = any(:o) and id = any(:ids)"),
            {"o": args.orgs, "ids": args.drop},
        ).rowcount
    with engine.connect() as conn:
        state = conn.execute(text("select tgenabled from pg_trigger where tgname = :t"), {"t": TRIGGER}).scalar()
    on = "ON" if state == "O" else f"NOT ON ({state})"
    print(f"written: {written} entries; deleted: {dropped}; trigger {TRIGGER} is {on}")


if __name__ == "__main__":
    main()
