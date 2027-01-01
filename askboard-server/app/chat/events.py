"""Live updates: the chat event stream and online presence (plan 13 sections 4.7, 5.11 and 6.8).

Publishing: the service queues events on the database session (`queue`); they go out after the commit, so a browser
never hears about a message it can't load yet, and a rolled-back change sends nothing. Each event gets a number per
workspace (`chat:evn:{org}`, the SSE `id:`) and is appended to the workspace's Redis stream `chat:ev:{org}` with its
audience. The stream key expires 5 minutes after the last event and entries older than 5 minutes are never replayed.

Reading (`stream`): one connection per browser tab. A reconnect with `Last-Event-ID` first replays the missed events
of the last 5 minutes, then follows the Redis stream with a blocking read, so nothing falls in the gap between the two.
(Our deviation from "Redis pub/sub `chat:org:{id}`": a stream gives live delivery and the replay buffer in one, with no
race between subscribing and replaying.) Every event is checked against the reader before it is sent:

- `{"users": [...]}`: only those people (private channels, DMs, groups, personal events);
- `{"public": true}`: anyone who holds Read Chat (public channels);
- `{"dashboard": id}`: people who may open that dashboard (comment threads).

A comment line every 25 s keeps proxies from closing the connection and refreshes the person's presence key
(`chat:online:{org}:{user}`, 60 s): "online" = a stream open in the last 60 seconds. The reader's rights are read again
every minute; when Read Chat is gone (or chat is switched off) the stream ends.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy import event as sa_event
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.redis import get_redis

HEARTBEAT_S = 25.0
REFRESH_S = 60.0
REPLAY_S = 300
ONLINE_S = 60
MAXLEN = 5000

Audience = dict[str, Any]


def stream_key(organization_id: int) -> str:
    return f"chat:ev:{organization_id}"


def counter_key(organization_id: int) -> str:
    return f"chat:evn:{organization_id}"


def online_key(organization_id: int, user_id: int) -> str:
    return f"chat:online:{organization_id}:{user_id}"


def to_users(*user_ids: int) -> Audience:
    return {"users": sorted({int(u) for u in user_ids})}


PUBLIC: Audience = {"public": True}


def to_dashboard(dashboard_id: int) -> Audience:
    return {"dashboard": int(dashboard_id)}


# --- Publishing -------------------------------------------------------------------------------------------------------


def publish(organization_id: int, name: str, data: dict[str, Any], audience: Audience) -> int:
    """Send one event now. Returns its number."""
    r = get_redis()
    number = int(r.incr(counter_key(organization_id)))
    fields = {
        "n": str(number),
        "at": str(time.time()),
        "event": name,
        "data": json.dumps(data, default=str),
        "to": json.dumps(audience),
    }
    pipe = r.pipeline()
    pipe.xadd(stream_key(organization_id), fields, maxlen=MAXLEN, approximate=True)  # type: ignore[arg-type]
    pipe.expire(stream_key(organization_id), REPLAY_S)
    pipe.execute()
    return number


def _flush(session: Session) -> None:
    pending: list[Callable[[], Any]] = session.info.pop("chat_after_commit", None) or []
    for action in pending:
        try:
            action()
        except Exception:  # a lost live update or email must never break the request that made the change
            logging.getLogger("dataviz.chat").exception("chat.after_commit_failed")


def _drop(session: Session) -> None:
    session.info.pop("chat_after_commit", None)


def on_commit(db: Session, action: Callable[[], Any]) -> None:
    """Run `action` once the session commits (dropped on rollback): events, delayed emails, background tasks."""
    pending = db.info.get("chat_after_commit")
    if pending is None:
        pending = db.info["chat_after_commit"] = []
        if not sa_event.contains(db, "after_commit", _flush):
            sa_event.listen(db, "after_commit", _flush)
            sa_event.listen(db, "after_rollback", _drop)
    pending.append(action)


def queue(db: Session, organization_id: int, name: str, data: dict[str, Any], audience: Audience) -> None:
    """Send this event once the session commits."""
    on_commit(db, lambda: publish(organization_id, name, data, audience))


# --- Presence ---------------------------------------------------------------------------------------------------------


def mark_online(organization_id: int, user_id: int) -> None:
    get_redis().set(online_key(organization_id, user_id), "1", ex=ONLINE_S)


def is_online(organization_id: int, user_id: int) -> bool:
    return bool(get_redis().exists(online_key(organization_id, user_id)))


# --- Reading ----------------------------------------------------------------------------------------------------------


class Viewer:
    """What one stream connection may see; `refresh` reads the person's rights again (in a worker thread)."""

    def __init__(self, organization_id: int, user_id: int) -> None:
        self.organization_id = organization_id
        self.user_id = user_id
        self.allowed = True
        self.dashboards: dict[int, bool] = {}

    def refresh(self) -> None:
        from app.chat import access
        from app.db import new_session

        db = new_session()
        db.info["organization_id"] = self.organization_id
        try:
            auth = access.auth_for(db, self.organization_id, self.user_id)
            self.allowed = auth is not None and auth.can(access.READ)
            fresh: dict[int, bool] = {}
            if auth is not None:
                for dashboard_id in self.dashboards:
                    fresh[dashboard_id] = access.dashboard_for(db, auth, dashboard_id) is not None
            self.dashboards = fresh
        finally:
            db.close()

    def check_dashboard(self, dashboard_id: int) -> bool:
        if dashboard_id not in self.dashboards:
            from app.chat import access
            from app.db import new_session

            db = new_session()
            db.info["organization_id"] = self.organization_id
            try:
                auth = access.auth_for(db, self.organization_id, self.user_id)
                self.dashboards[dashboard_id] = (
                    auth is not None and access.dashboard_for(db, auth, dashboard_id) is not None
                )
            finally:
                db.close()
        return self.dashboards[dashboard_id]


async def _allowed(viewer: Viewer, audience: Audience) -> bool:
    if "users" in audience:
        return viewer.user_id in audience["users"]
    if audience.get("public"):
        return viewer.allowed
    if "dashboard" in audience:
        return await asyncio.to_thread(viewer.check_dashboard, int(audience["dashboard"]))
    return False


def _sse(number: str, name: str, data: str) -> str:
    return f"id: {number}\nevent: {name}\ndata: {data}\n\n"


def _client(heartbeat_s: float = HEARTBEAT_S) -> aioredis.Redis:
    """The stream's own connection. Its read timeout must outlast the blocking read between keep-alives (redis-py's
    default of 5 s would end every quiet stream with a TimeoutError)."""
    return aioredis.Redis.from_url(get_settings().redis_url, decode_responses=True, socket_timeout=heartbeat_s + 10)


async def stream(
    organization_id: int,
    user_id: int,
    last_event_id: int | None = None,
    *,
    heartbeat_s: float = HEARTBEAT_S,
    refresh_s: float = REFRESH_S,
    stop_after_s: float | None = None,
) -> AsyncIterator[str]:
    """The SSE body for one person. `stop_after_s` ends it (tests)."""
    viewer = Viewer(organization_id, user_id)
    client = _client(heartbeat_s)
    key = stream_key(organization_id)
    started = time.monotonic()
    last_refresh = last_presence = started
    try:
        yield "retry: 3000\n: connected\n\n"
        await client.set(online_key(organization_id, user_id), "1", ex=ONLINE_S)
        # Where to follow from: the newest entry now (replaying older ones first when asked).
        newest: Any = await client.xrevrange(key, count=1)
        position = newest[0][0] if newest else "0-0"
        if last_event_id is not None:
            cutoff = time.time() - REPLAY_S
            entries: Any = await client.xrange(key, min="-", max=position)
            for _, fields in entries:
                if int(fields.get("n", 0)) <= last_event_id or float(fields.get("at", 0)) < cutoff:
                    continue
                if await _allowed(viewer, json.loads(fields.get("to") or "{}")):
                    yield _sse(fields["n"], fields["event"], fields["data"])
        while True:
            if stop_after_s is not None and time.monotonic() - started >= stop_after_s:
                return
            wait = heartbeat_s
            if stop_after_s is not None:
                wait = max(0.05, min(wait, stop_after_s - (time.monotonic() - started)))
            found: Any = await client.xread({key: position}, count=100, block=int(wait * 1000))
            if time.monotonic() - last_refresh >= refresh_s:
                last_refresh = time.monotonic()
                await asyncio.to_thread(viewer.refresh)
                if not viewer.allowed:
                    return
            if not found or time.monotonic() - last_presence >= ONLINE_S / 3:
                last_presence = time.monotonic()
                await client.set(online_key(organization_id, user_id), "1", ex=ONLINE_S)
            if not found:
                yield ": keep-alive\n\n"
                continue
            for _, entries in found:
                for entry_id, fields in entries:
                    position = entry_id
                    if await _allowed(viewer, json.loads(fields.get("to") or "{}")):
                        yield _sse(fields["n"], fields["event"], fields["data"])
    finally:
        await client.aclose()
