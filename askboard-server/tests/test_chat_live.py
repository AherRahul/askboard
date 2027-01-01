"""Team chat notifications, unread badge, emails and the live stream (plan 13 sections 4.7, 6.8 and 6.9; tests of
7.3 for chat: email timing, stream filtering, replay and heartbeat)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

import pytest
from sqlalchemy import delete, select

from app.chat import events, jobs, notify
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.models import ChatNotification, MembershipRole, Organization
from app.plans import operator
from tests.conftest import Org, data, error
from tests.test_chat_api import (
    CHATTER,
    add_person,
    as_person,
    channel,
    chat_admin,
    chatter,
    general,
    post,
    put_settings,
)

NOTIFICATION_KEYS = {
    "id", "kind", "conversation_id", "conversation_title", "message_seq", "actor", "snippet", "created_at", "read",
    "conversation_kind", "resource_type", "resource_id", "resource_slug", "message_id", "source", "source_name",
}  # fmt: skip


def _ids(org: Org, user_id: int) -> list[int]:
    with platform_session() as db:
        return [
            int(i)
            for i in db.scalars(
                select(ChatNotification.id)
                .where(ChatNotification.organization_id == org.id, ChatNotification.user_id == user_id)
                .order_by(ChatNotification.id)
            )
        ]


# --- Notifications and the badge -------------------------------------------------------------------------------------


def test_mentions_dms_and_the_badge(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    post(admin, general_id, f"Can you check this, <@{org_a.member.id}>?")
    [row] = data(member.get("/chat/notifications"))
    assert set(row) == NOTIFICATION_KEYS
    assert (row["kind"], row["conversation_title"], row["message_seq"], row["read"]) == (
        "mention", "#general", 1, False,
    )  # fmt: skip
    assert row["snippet"] == "Can you check this, @Member Bluebird?"
    assert row["actor"] == {"id": org_a.admin.id, "name": "Admin Bluebird", "initials": "AB", "left": False}
    summary = data(member.get("/chat/unread-summary"))
    assert (summary["badge"], summary["mentions"], summary["conversations"][0]["mentions"]) == (1, 1, 1)

    # DM messages: one row per conversation while unread, moved to the newest message; counted in the badge.
    dm = data(admin.post("/chat/dms", json={"user_ids": [org_a.member.id]}))
    for text in ("one", "two", "three"):
        post(admin, dm["id"], text)
    rows = data(member.get("/chat/notifications"))
    assert [(r["kind"], r["message_seq"]) for r in rows] == [("dm", 3), ("mention", 1)]
    assert rows[0]["conversation_title"] == "Admin Bluebird"
    assert data(member.get("/chat/unread-summary"))["badge"] == 1 + 3
    # Muting a DM takes it out of the badge.
    data(member.patch(f"/chat/conversations/{dm['id']}", json={"me": {"muted_until": "2999-01-01T00:00:00Z"}}))
    assert data(member.get("/chat/unread-summary"))["badge"] == 1
    data(member.patch(f"/chat/conversations/{dm['id']}", json={"me": {"muted_until": None}}))

    # Reading the conversation reads its rows; "Mark all read" the rest.
    data(member.post(f"/chat/conversations/{dm['id']}/read", json={"seq": 3}))
    assert [r["read"] for r in data(member.get("/chat/notifications"))] == [True, False]
    reply = member.get("/chat/notifications")
    assert reply.json()["meta"] == {"unread": 1, "next_before": None}
    assert data(member.post("/chat/notifications/read", json={"all": True})) == {"unread": 0}
    assert data(member.get("/chat/unread-summary"))["badge"] == 0

    # Pages: newest first, `before` an id.
    for n in range(3):
        post(admin, general_id, f"<@{org_a.member.id}> page {n}")
    page = member.get("/chat/notifications?limit=2").json()
    assert [r["snippet"] for r in page["data"]] == ["@Member Bluebird page 2", "@Member Bluebird page 1"]
    rest = data(member.get(f"/chat/notifications?limit=2&before={page['meta']['next_before']}"))
    assert rest[0]["snippet"] == "@Member Bluebird page 0"


def test_notify_level_none_and_preferences(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    data(member.patch(f"/chat/conversations/{general_id}", json={"me": {"notify_level": "none"}}))
    post(admin, general_id, f"<@{org_a.member.id}> anyone?")
    assert data(member.get("/chat/notifications")) == []
    bad = member.patch(f"/chat/conversations/{general_id}", json={"me": {"notify_level": "loud"}})
    assert bad.status_code == 400

    prefs = data(member.get("/chat/me/notification-preferences"))
    assert prefs == {
        "email_mentions": "default", "email_effective": "immediate", "push_enabled": True,
        "receive_all_mentions": True,
        "workspace_defaults": {"email": "immediate", "push": True, "email_delay_minutes": 5},
        "plan": {"email": True, "push": True},
    }  # fmt: skip
    changed = data(member.put("/chat/me/notification-preferences", json={"email_mentions": "delayed"}))
    assert changed["email_effective"] == "delayed"
    put_settings(admin, email_default="off")
    changed = data(member.put("/chat/me/notification-preferences", json={"email_mentions": "default"}))
    assert changed["email_effective"] == "off"
    assert member.put("/chat/me/notification-preferences", json={"email_mentions": "loud"}).status_code == 400


# --- Emails (4.7) ---------------------------------------------------------------------------------------------------


def test_email_timing_and_the_rules_before_sending(
    org_a: Org, mailer: MemoryMailer, monkeypatch: pytest.MonkeyPatch
) -> None:
    scheduled: list[tuple[str, list[Any], int]] = []
    monkeypatch.setattr(jobs, "dispatch", lambda task, args, countdown=0: scheduled.append((task, args, countdown)))
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    put_settings(admin, email_delay_minutes=7)
    post(admin, general_id, f"<@{org_a.member.id}> the Q3 numbers")
    [first] = _ids(org_a, org_a.member.id)
    assert scheduled == [("dataviz.chat.email", [org_a.id, first], 7 * 60)]

    # Online people aren't emailed (a stream open in the last 60 s).
    events.mark_online(org_a.id, org_a.member.id)
    assert notify.send_email(org_a.id, first) == "online"
    from app.core.redis import get_redis

    get_redis().delete(events.online_key(org_a.id, org_a.member.id))
    assert notify.send_email(org_a.id, first) == "sent"
    [mail] = mailer.outbox
    assert mail.to == "vikram@bluebird.example"
    assert mail.subject == "Admin Bluebird mentioned you in #general"
    assert "@Member Bluebird the Q3 numbers" in mail.text
    assert f"Open in Askboard: http://bluebird-traders.localhost:5173/app/chat/{general_id}?m=1" in mail.text
    assert notify.send_email(org_a.id, first) == "emailed"
    assert "@Member Bluebird the Q3 numbers" in mail.html

    # At most one email per conversation per person per hour.
    post(admin, general_id, f"<@{org_a.member.id}> and the Q4 ones")
    second = _ids(org_a, org_a.member.id)[-1]
    assert notify.send_email(org_a.id, second) == "hourly"
    get_redis().delete(f"chat:email:{org_a.id}:{org_a.member.id}:{general_id}")

    # Read first: nothing to send.
    data(member.post(f"/chat/conversations/{general_id}/read", json={"seq": 2}))
    assert notify.send_email(org_a.id, second) == "read"

    # The person's choice, the workspace's choice, and the plan.
    post(admin, general_id, f"<@{org_a.member.id}> three")
    third = _ids(org_a, org_a.member.id)[-1]
    data(member.put("/chat/me/notification-preferences", json={"email_mentions": "off"}))
    assert notify.send_email(org_a.id, third) == "off"
    data(member.put("/chat/me/notification-preferences", json={"email_mentions": "default"}))
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.set_feature(db, organization, "chat.email", False)
        db.commit()
    assert notify.send_email(org_a.id, third) == "plan"
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.set_feature(db, organization, "chat.email", True)
        db.commit()

    # "Show message text in push" off leaves the text out.
    put_settings(admin, push_show_text=False)
    assert notify.send_email(org_a.id, third) == "sent"
    assert "three" not in mailer.outbox[-1].text and "Admin Bluebird mentioned you" in mailer.outbox[-1].text
    assert data(admin.get("/chat/settings"))["usage"]["totals"]["email_sent"] == 2


def test_the_email_markdown_subset_is_drawn_safely() -> None:
    """Plan 13 4.3 and 7.1 A item 5: escape first, then the subset; only http(s) links are links."""
    md = notify.markdown_html
    assert md("**Q3** is *up* and _flat_, see `rev_total`") == (
        '<strong>Q3</strong> is <em>up</em> and <em>flat</em>, see <code style="'
        + notify.CODE_STYLE
        + '">rev_total</code>'
    )
    assert md("[the board](https://example.com/b?a=1&b=2)") == (
        '<a href="https://example.com/b?a=1&amp;b=2" rel="noopener noreferrer">the board</a>'
    )
    assert md("see https://example.com/x_y_z now") == (
        'see <a href="https://example.com/x_y_z" rel="noopener noreferrer">https://example.com/x_y_z</a> now'
    )
    # Nothing a message says becomes markup, and other link schemes stay text.
    assert md("<script>alert(1)</script>") == "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert md("[click](javascript:alert(1))") == "[click](javascript:alert(1))"
    assert md('[x](https://e.com/"onmouseover="y)') == (
        '<a href="https://e.com/&quot;onmouseover=&quot;y" rel="noopener noreferrer">x</a>'
    )
    assert md("`<b>**not bold**</b>`").endswith(">&lt;b&gt;**not bold**&lt;/b&gt;</code>")
    assert md("one\ntwo") == "one<br>two"
    assert md("```\nselect 1;\n```").startswith("<pre") and "select 1;" in md("```\nselect 1;\n```")
    assert md("2 * 3 * 4") == "2 * 3 * 4"


# --- The stream (4.7, 6.8) ------------------------------------------------------------------------------------------


def collect(org: Org, user_id: int, after: int | None = None, seconds: float = 1.0, **options: Any) -> list[dict]:
    """Read the person's stream for `seconds`; events as {"id", "event", "data"}, comments as {"comment"}."""

    async def read() -> str:
        chunks = [c async for c in events.stream(org.id, user_id, after, stop_after_s=seconds, **options)]
        return "".join(chunks)

    out: list[dict[str, Any]] = []
    for block in asyncio.run(read()).split("\n\n"):
        if not block:
            continue
        found: dict[str, Any] = {}
        for line in block.split("\n"):
            if line.startswith(":"):
                out.append({"comment": line})
            else:
                key, _, value = line.partition(": ")
                found[key] = value
        if "event" in found:
            found["data"] = json.loads(found["data"])
            out.append(found)
    return out


def test_the_stream_filters_replays_and_keeps_alive(org_a: Org) -> None:
    admin = chat_admin(org_a)
    chatter(org_a)
    general_id = general(admin)
    secret = channel(admin, "secret", is_private=True)
    dm = data(admin.post("/chat/dms", json={"user_ids": [org_a.member.id]}))

    # Replay with Last-Event-ID: everything the member may see after event 0, nothing else.
    post(admin, general_id, "public")
    post(admin, secret["id"], "private")
    post(admin, dm["id"], "direct")
    replayed = collect(org_a, org_a.member.id, after=0, seconds=0.5)
    created = [e["data"]["message"]["text"] for e in replayed if e.get("event") == "message.created"]
    assert created == ["public", "direct"]
    assert all(e["data"].get("conversation_id") != secret["id"] for e in replayed if "event" in e)
    assert {e["event"] for e in replayed if "event" in e} >= {"message.created", "notification.created",
                                                               "unread.changed"}  # fmt: skip
    # The admin sees the private one; numbers only go up.
    mine = [e for e in collect(org_a, org_a.admin.id, after=0, seconds=0.5) if "event" in e]
    assert "private" in [e["data"]["message"]["text"] for e in mine if e["event"] == "message.created"]
    numbers = [int(e["id"]) for e in mine]
    assert numbers == sorted(numbers)
    # Only what came after the given id.
    last = max(int(e["id"]) for e in replayed if "event" in e)
    assert [e for e in collect(org_a, org_a.member.id, after=last, seconds=0.3) if "event" in e] == []

    # Live: a message posted while the stream is open arrives; a comment line keeps it alive.
    timer = threading.Timer(0.4, lambda: post(admin, general_id, "live"))
    timer.start()
    live = collect(org_a, org_a.member.id, seconds=1.5, heartbeat_s=0.2)
    timer.join()
    assert [e["data"]["message"]["text"] for e in live if e.get("event") == "message.created"] == ["live"]
    comments = [e["comment"] for e in live if "comment" in e]
    assert comments[0] == ": connected" and ": keep-alive" in comments
    assert events.is_online(org_a.id, org_a.member.id)


def test_the_stream_ends_when_read_chat_goes(org_a: Org) -> None:
    chat_admin(org_a)
    chatter(org_a)
    with platform_session() as db:
        db.execute(delete(MembershipRole).where(MembershipRole.organization_id == org_a.id))
        db.commit()
    started = time.monotonic()
    collect(org_a, org_a.member.id, seconds=5, heartbeat_s=0.1, refresh_s=0.2)
    assert time.monotonic() - started < 3
    member = as_person(org_a, org_a.member)
    assert error(member.get("/chat/stream"))["code"] == "forbidden"


def test_reads_and_new_people_reach_other_tabs(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    ravi = add_person(org_a, "ravi@bluebird.example", "Ravi", *CHATTER)
    general_id = general(admin)
    post(admin, general_id, "hello")
    data(member.post(f"/chat/conversations/{general_id}/read", json={"seq": 1}))
    group = data(admin.post("/chat/dms", json={"user_ids": [org_a.member.id, ravi.id]}))
    seen = [e for e in collect(org_a, org_a.member.id, after=0, seconds=0.5) if "event" in e]
    assert {"conversation_id": general_id, "last_read_seq": 1} in [
        e["data"] for e in seen if e["event"] == "conversation.read"
    ]
    assert {"conversation_id": group["id"], "kind": "group", "reason": "created"} in [
        e["data"] for e in seen if e["event"] == "conversation.updated"
    ]
    # Ravi never gets the member's read position.
    ravi_seen = [e for e in collect(org_a, ravi.id, after=0, seconds=0.3) if "event" in e]
    assert "conversation.read" not in {e["event"] for e in ravi_seen}


def test_a_quiet_stream_outlasts_the_redis_read_timeout() -> None:
    # The blocking read between keep-alives (25 s) must not hit redis-py's default 5 s read timeout.
    client = events._client(events.HEARTBEAT_S)
    assert client.connection_pool.connection_kwargs["socket_timeout"] > events.HEARTBEAT_S
