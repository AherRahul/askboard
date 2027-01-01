"""Team chat messages: posting, pages, read positions, edit window, delete rules, @all limits, mention candidates,
encryption and key rotation, retention (plan 13 sections 4.3, 4.4, 4.7, 6.4 and 6.7; tests of 7.3 for chat)."""

from __future__ import annotations

import time
import uuid
from datetime import timedelta

from sqlalchemy import select, update

from app.chat import jobs, keys
from app.core import clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.db import platform_session
from app.models import AuditEntry, ChatKey, ChatMessage, ChatNotification, Organization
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

MESSAGE_KEYS = {
    "id", "seq", "conversation_id", "author", "text", "mentions", "mentions_all", "card", "source", "source_id",
    "source_name", "client_id", "edited_at", "deleted", "created_at",
}  # fmt: skip


def test_post_pages_and_read_positions(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    for n in range(1, 6):
        post(admin, general_id, f"Message {n}")

    first = data(member.get(f"/chat/conversations/{general_id}/messages?limit=2"))
    assert set(first) == {"items", "has_more_before", "has_more_after", "last_seq", "conversation_id"}
    assert [m["seq"] for m in first["items"]] == [4, 5]
    assert (first["has_more_before"], first["has_more_after"], first["last_seq"]) == (True, False, 5)
    assert set(first["items"][0]) == MESSAGE_KEYS
    assert first["items"][0]["author"] == {"id": org_a.admin.id, "name": "Admin Bluebird", "initials": "AB",
                                           "left": False}  # fmt: skip
    older = data(member.get(f"/chat/conversations/{general_id}/messages?limit=2&before_seq=4"))
    assert [m["seq"] for m in older["items"]] == [2, 3] and older["has_more_before"] and older["has_more_after"]
    newer = data(member.get(f"/chat/conversations/{general_id}/messages?limit=10&after_seq=3"))
    assert [m["seq"] for m in newer["items"]] == [4, 5] and not newer["has_more_after"]
    around = data(member.get(f"/chat/conversations/{general_id}/messages?limit=3&around_seq=3"))
    assert [m["seq"] for m in around["items"]] == [2, 3, 4]

    # Unread for the member, not for the author; reading moves forward only and stops at the newest.
    assert [(c["unread"], c["last_seq"]) for c in data(member.get("/chat/conversations"))] == [(5, 5)]
    assert data(admin.get("/chat/conversations"))[0]["unread"] == 0
    assert data(member.post(f"/chat/conversations/{general_id}/read", json={"seq": 3})) == {"last_read_seq": 3}
    assert data(member.post(f"/chat/conversations/{general_id}/read", json={"seq": 1})) == {"last_read_seq": 3}
    assert data(member.post(f"/chat/conversations/{general_id}/read", json={"seq": 99})) == {"last_read_seq": 5}
    summary = data(member.get("/chat/unread-summary"))
    assert summary["conversations"] == [
        {"id": general_id, "last_seq": 5, "last_read_seq": 5, "unread": 0, "mentions": 0, "kind": "channel",
         "notify_level": "mentions", "muted": False}
    ]  # fmt: skip

    # A retried send with the same client_id gives back the first message.
    client_id = str(uuid.uuid4())
    sent = member.post(f"/chat/conversations/{general_id}/messages", json={"text": "Once", "client_id": client_id})
    again = member.post(f"/chat/conversations/{general_id}/messages", json={"text": "Once", "client_id": client_id})
    assert (sent.status_code, again.status_code) == (201, 200)
    assert data(again)["id"] == data(sent)["id"] and data(again)["client_id"] == client_id
    # Text rules.
    empty = member.post(f"/chat/conversations/{general_id}/messages", json={"text": "   "})
    assert error(empty)["details"]["fields"] == {"text": "Write a message."}
    long = member.post(f"/chat/conversations/{general_id}/messages", json={"text": "x" * 4001})
    assert error(long)["details"]["fields"] == {"text": "Use 4,000 characters at most."}
    assert post(member, general_id, "x" * 4000)["seq"] == 7


def test_posting_in_a_public_channel_joins_it(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    open_channel = channel(admin, "open")
    post(member, open_channel["id"], "Hello")
    assert "open" in [c["name"] for c in data(member.get("/chat/conversations"))]


def test_the_edit_window(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    mine = post(member, general_id, "Frist")

    def sent_ago(delta: timedelta) -> None:
        # Moving the message back in time (moving the clock forward would end the test's sign-in).
        with platform_session() as db:
            db.execute(update(ChatMessage).where(ChatMessage.id == mine["id"]).values(created_at=clock.now() - delta))
            db.commit()

    sent_ago(timedelta(minutes=14))
    edited = data(member.patch(f"/chat/messages/{mine['id']}", json={"text": "First"}))
    assert (edited["text"], edited["edited_at"] is not None) == ("First", True)
    assert admin.patch(f"/chat/messages/{mine['id']}", json={"text": "Hijack"}).status_code == 403
    no_all = member.patch(f"/chat/messages/{mine['id']}", json={"text": "First <!all>"})
    assert error(no_all)["details"]["fields"] == {"text": "@all can't be added in an edit."}

    sent_ago(timedelta(minutes=16))
    late = member.patch(f"/chat/messages/{mine['id']}", json={"text": "Too late"})
    assert late.status_code == 403
    assert (error(late)["code"], error(late)["message"]) == (
        "edit_window_passed", "This message can no longer be edited.",
    )  # fmt: skip
    put_settings(admin, edit_window_minutes=0)  # 0 = any time
    sent_ago(timedelta(days=3))
    assert data(member.patch(f"/chat/messages/{mine['id']}", json={"text": "Any time"}))["text"] == "Any time"


def test_delete_rules_and_the_audit_without_text(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    mine = post(member, general_id, "Oops")
    assert data(member.delete(f"/chat/messages/{mine['id']}")) == {"deleted": True}
    [gone] = data(member.get(f"/chat/conversations/{general_id}/messages"))["items"]
    assert (gone["deleted"], gone["text"], gone["card"], gone["mentions"]) == (True, "", None, [])

    put_settings(admin, allow_delete_own=False)
    kept = post(member, general_id, f"Hello <@{org_a.admin.id}>")
    assert member.delete(f"/chat/messages/{kept['id']}").status_code == 403
    theirs = post(admin, general_id, "Admin's own")
    assert member.delete(f"/chat/messages/{theirs['id']}").status_code == 403
    assert len(data(admin.get("/chat/notifications"))) == 1
    # Manage Chat deletes anyone's message: audited with the conversation, never the text; its rows go.
    assert data(admin.delete(f"/chat/messages/{kept['id']}")) == {"deleted": True}
    assert data(admin.get("/chat/notifications")) == []
    with platform_session() as db:
        [entry] = db.scalars(select(AuditEntry).where(AuditEntry.entity_type == "chat_message")).all()
        assert (entry.action, entry.entity_id) == ("delete", str(kept["id"]))
        assert "Hello" not in str(entry.before) + str(entry.after)
        assert (entry.before or {})["conversation_id"] == general_id
        row = db.get(ChatMessage, kept["id"])
        assert row is not None and (row.body_ct, row.card_ct, row.deleted_by) == (None, None, org_a.admin.id)


def test_all_mentions_rights_and_limits(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    quiet = add_person(org_a, "quiet@bluebird.example", "Quiet", *CHATTER)
    quiet_api = as_person(org_a, quiet)
    data(quiet_api.put("/chat/me/notification-preferences", json={"receive_all_mentions": False}))
    general_id = general(admin)

    # No Notify Everyone right; private channels; Allow @all off.
    refused = member.post(f"/chat/conversations/{general_id}/messages", json={"text": "<!all> hi"})
    assert refused.status_code == 403 and error(refused)["code"] == "all_mention_not_allowed"
    secret = channel(admin, "secret", is_private=True)
    assert error(admin.post(f"/chat/conversations/{secret['id']}/messages", json={"text": "<!all>"}))["code"] == (
        "all_mention_not_allowed"
    )

    sent = post(admin, general_id, "<!all> standup in 5")
    assert sent["mentions_all"] is True
    assert [n["kind"] for n in data(member.get("/chat/notifications"))] == ["all"]
    assert data(quiet_api.get("/chat/notifications")) == []  # "Notify me when someone uses @all" off

    # Per person per hour, per workspace per day, and the plan's cap.
    put_settings(admin, mention_all_per_hour=1)
    hour = admin.post(f"/chat/conversations/{general_id}/messages", json={"text": "<!all> again"})
    assert hour.status_code == 429 and error(hour)["message"] == "@all can be used 1 times an hour by one person."
    assert error(hour)["details"] == {"limit": "hour", "max": 1}
    assert data(admin.get(f"/chat/mention-candidates?q=a&conversation_id={general_id}"))["all"] is None
    redis = get_redis()

    def next_hour() -> None:
        # The hourly counter of the hour just gone (moving the clock would end the test's sign-in).
        for key in redis.scan_iter(f"chat:all:h:{org_a.id}:*"):
            redis.delete(key)

    next_hour()
    put_settings(admin, mention_all_per_day=2)
    post(admin, general_id, "<!all> second today")
    next_hour()
    day = admin.post(f"/chat/conversations/{general_id}/messages", json={"text": "<!all> third"})
    assert error(day)["message"] == "@all has been used 2 times today in this workspace."
    assert error(day)["details"] == {"limit": "day", "max": 2}
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.set_limit(db, organization, "chat_all_mentions_per_day", 1)
        db.commit()
    capped = admin.post(f"/chat/conversations/{general_id}/messages", json={"text": "<!all> fourth"})
    assert error(capped)["details"] == {"limit": "plan", "max": 1}
    assert data(admin.get("/chat/settings"))["effective"]["mention_all_per_day"] == 1


def test_mention_candidates(org_a: Org) -> None:
    admin = chat_admin(org_a)
    chatter(org_a)
    ravi = add_person(org_a, "ravi@bluebird.example", "Ravi", *CHATTER)
    add_person(org_a, "nochat@bluebird.example", "Nora")  # no Read Chat: never offered
    general_id = general(admin)
    found = data(admin.get(f"/chat/mention-candidates?q=&conversation_id={general_id}"))
    assert [p["name"] for p in found["people"]] == ["Member Bluebird", "Ravi Tester"]
    assert [p["in_conversation"] for p in found["people"]] == [True, False]  # Ravi hasn't opened chat yet
    assert found["all"] == {"label": "@all", "count": 2}
    assert [p["id"] for p in data(admin.get("/chat/mention-candidates?q=rav"))["people"]] == [ravi.id]
    assert [p["id"] for p in data(admin.get("/chat/mention-candidates?q=ravi@"))["people"]] == [ravi.id]
    assert data(admin.get("/chat/mention-candidates?q=all"))["all"] is None  # no conversation: no @all
    secret = channel(admin, "secret", is_private=True, member_ids=[ravi.id])
    inside = data(admin.get(f"/chat/mention-candidates?conversation_id={secret['id']}"))
    assert [p["id"] for p in inside["people"]] == [ravi.id] and inside["all"] is None


def test_messages_are_sealed_and_rotation_moves_them_all(org_a: Org) -> None:
    admin = chat_admin(org_a)
    general_id = general(admin)
    for n in range(3):
        post(admin, general_id, f"Quarterly secret {n}")
    with platform_session() as db:
        rows = db.scalars(select(ChatMessage).where(ChatMessage.organization_id == org_a.id)).all()
        assert rows and all(b"Quarterly" not in (r.body_ct or b"") for r in rows)
        assert {(r.key_version, len(r.nonce or b"")) for r in rows} == {(1, 12)}

    started = admin.post("/chat/settings/rotate-key")
    assert started.status_code == 202, started.text
    assert data(started)["key"]["current_version"] == 2
    post(admin, general_id, "After the rotation")
    deadline = time.monotonic() + 20
    while data(admin.get("/chat/settings"))["key"]["rotating"]:
        assert time.monotonic() < deadline
        time.sleep(0.2)
    key = data(admin.get("/chat/settings"))["key"]
    assert [(v["version"], v["retired_at"] is not None) for v in key["versions"]] == [(1, True), (2, False)]
    with platform_session() as db:
        assert set(db.scalars(select(ChatMessage.key_version).where(ChatMessage.organization_id == org_a.id))) == {2}
    texts = [m["text"] for m in data(admin.get(f"/chat/conversations/{general_id}/messages"))["items"]]
    assert texts == ["Quarterly secret 0", "Quarterly secret 1", "Quarterly secret 2", "After the rotation"]

    # One rotation at a time.
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        keys.start_rotation(db, org_a.id, org_a.admin.id)
        try:
            keys.start_rotation(db, org_a.id, org_a.admin.id)
            raise AssertionError("a second rotation started")
        except ApiError as refusal:
            assert (refusal.status, refusal.code) == (409, "rotation_running")
        db.rollback()
    with platform_session() as db:
        assert len(db.scalars(select(ChatKey).where(ChatKey.organization_id == org_a.id)).all()) == 2


def test_retention_deletes_old_messages_for_good(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    general_id = general(admin)
    old = post(admin, general_id, f"Old news <@{org_a.member.id}>")
    post(admin, general_id, "Fresh")
    with platform_session() as db:
        db.execute(
            update(ChatMessage).where(ChatMessage.id == old["id"]).values(created_at=clock.now() - timedelta(days=40))
        )
        db.commit()
    with platform_session() as db:
        assert jobs.apply_retention(db, org_a.id) == 0  # 0 = keep for ever
    put_settings(admin, retention_days=30)
    with platform_session() as db:
        assert jobs.apply_retention(db, org_a.id) == 1
        db.commit()
    assert [m["text"] for m in data(member.get(f"/chat/conversations/{general_id}/messages"))["items"]] == ["Fresh"]
    with platform_session() as db:
        assert db.scalars(select(ChatNotification).where(ChatNotification.message_id == old["id"])).all() == []
    # The plan's history cap turns "for ever" into the cap.
    put_settings(admin, retention_days=0)
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.set_limit(db, organization, "chat_history_days", 90)
        db.commit()
    assert data(admin.get("/chat/settings"))["effective"]["retention_days"] == 90
    refused = admin.put("/chat/settings", json={"retention_days": 120})
    assert error(refused)["details"]["fields"] == {"retention_days": "Your plan allows at most 90 days."}


def test_the_workspace_data_key_rotation_rewraps_the_chat_keys(org_a: Org) -> None:
    from app.governance import keys as workspace_keys

    admin = chat_admin(org_a)
    general_id = general(admin)
    post(admin, general_id, "Still readable")
    with platform_session() as db:
        before = db.scalar(select(ChatKey.data_key_version).where(ChatKey.organization_id == org_a.id))
    assert workspace_keys.rotate(org_a.id, None) == "done"
    with platform_session() as db:
        after = db.scalar(select(ChatKey.data_key_version).where(ChatKey.organization_id == org_a.id))
    assert after is not None and after != before
    items = data(admin.get(f"/chat/conversations/{general_id}/messages"))["items"]
    assert [m["text"] for m in items] == ["Still readable"]
