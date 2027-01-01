"""Team chat chart cards, dashboard threads and alerts posting as their owner (plan 13 sections 4.5, 4.6 and 6.10;
plan 10 4.9; tests of 7.3 for chat)."""

from __future__ import annotations

import json

import pytest

from app.chat import messages as chat_messages
from app.db import platform_session
from app.models import ChatMessage, Dashboard
from tests.conftest import Org, data, error
from tests.test_alerts_api import body as alert_body
from tests.test_alerts_api import chart_source, create, wait_delivery
from tests.test_chat_api import CHATTER, add_person, as_person, channel, chat_admin, general, post, put_settings
from tests.test_security_policies import analyst, board, make, role, tile_regions
from tests.test_sqllab import REGIONS


def card(board_id: int, key: str = "a", **filters: object) -> dict[str, object]:
    return {"text": "", "card": {"dashboard_id": board_id, "item_key": key, "filters": filters}}


def test_a_chart_card_is_drawn_for_each_reader_with_their_rules(org_a: Org) -> None:
    admin = chat_admin(org_a)
    board_id, grouped = board(admin)
    member, role_id = analyst(org_a, "dashboards.read", *CHATTER)
    data(member.get("/chat/me"))
    make(admin, grouped, targets=role(role_id))  # the member's role sees Europe only
    ravi = as_person(org_a, add_person(org_a, "ravi@bluebird.example", "Ravi", *CHATTER))
    data(ravi.get("/chat/me"))
    general_id = general(admin)

    # The picker: dashboards the person can open, with their chart tiles and the address.
    [picked] = data(admin.get("/chat/chart-candidates?q=sales"))
    with platform_session() as db:
        slug = db.get(Dashboard, board_id).slug  # type: ignore[union-attr]
    assert (picked["dashboard_id"], picked["dashboard_name"], picked["dashboard_slug"]) == (
        board_id, "Sales overview", slug,
    )  # fmt: skip
    assert [t["item_key"] for t in picked["tiles"]] == ["a", "b"]
    assert data(admin.get("/chat/chart-candidates?q=daily"))[0]["tiles"][0]["title"] == "Daily revenue"

    sent = admin.post(f"/chat/conversations/{general_id}/messages", json=card(board_id))
    assert sent.status_code == 201, sent.text
    message = data(sent)
    assert message["card"] == {"dashboard_id": board_id, "item_key": "a", "chart_id": message["card"]["chart_id"],
                               "filters": {}, "title": "Revenue by region"}  # fmt: skip
    with platform_session() as db:
        row = db.get(ChatMessage, message["id"])
        assert row is not None and b"Revenue" not in (row.card_ct or b"")  # sealed, no data stored

    # Two readers, two answers: the admin sees every region, the member Europe only.
    mine = data(admin.get(f"/chat/messages/{message['id']}/card"))
    theirs = data(member.get(f"/chat/messages/{message['id']}/card"))
    assert (mine["status"], theirs["status"]) == ("ok", "ok")
    assert tile_regions(mine["data"]) == sorted(REGIONS)
    assert tile_regions(theirs["data"]) == ["Europe"]
    assert (theirs["tile"]["key"], theirs["dashboard_slug"]) == ("a", slug)
    # Someone who can't open the dashboard.
    blocked = data(ravi.get(f"/chat/messages/{message['id']}/card"))
    assert (blocked["status"], blocked["tile"], blocked["data"], blocked["dashboard_name"]) == (
        "no_access", None, None, None,
    )  # fmt: skip
    # Cards only for tiles of dashboards the author can open.
    refused = ravi.post(f"/chat/conversations/{general_id}/messages", json=card(board_id))
    assert error(refused)["details"]["fields"] == {"card": "You can't open that board."}
    missing = admin.post(f"/chat/conversations/{general_id}/messages", json=card(board_id, key="zz"))
    assert error(missing)["details"]["fields"] == {"card": "That chart isn't on the board any more."}

    # A card-only DM names the chart in the notification.
    dm = data(admin.post("/chat/dms", json={"user_ids": [org_a.member.id]}))
    post(admin, dm["id"], "", card=card(board_id)["card"])
    assert data(member.get("/chat/notifications"))[0]["snippet"] == "Shared a chart: Revenue by region"

    # Switched off: old cards become links, new ones are refused.
    put_settings(admin, chart_cards_enabled=False)
    assert data(member.get(f"/chat/messages/{message['id']}/card"))["status"] == "off"
    off = admin.post(f"/chat/conversations/{general_id}/messages", json=card(board_id))
    assert off.status_code == 403 and error(off)["message"] == "Chart cards are switched off in this workspace."
    assert error(admin.get("/chat/chart-candidates"))["code"] == "chart_cards_off"
    put_settings(admin, chart_cards_enabled=True)

    # Gone with the dashboard.
    assert admin.delete(f"/dashboards/{board_id}").status_code == 200
    gone = data(admin.get(f"/chat/messages/{message['id']}/card"))
    assert (gone["status"], gone["card"]["title"]) == ("gone", "Revenue by region")


def test_dashboard_threads_follow_the_dashboard_rights(org_a: Org) -> None:
    admin = chat_admin(org_a)
    board_id, _ = board(admin)
    member, _ = analyst(org_a, "dashboards.read", *CHATTER)
    ravi = as_person(org_a, add_person(org_a, "ravi@bluebird.example", "Ravi", *CHATTER))
    assert data(member.get(f"/chat/threads/dashboard/{board_id}")) is None

    first = member.post(f"/chat/threads/dashboard/{board_id}/messages", json={"text": "Why is Asia down?"})
    assert first.status_code == 201, first.text
    thread_id = data(first)["conversation_id"]
    with platform_session() as db:
        slug = db.get(Dashboard, board_id).slug  # type: ignore[union-attr]
    seen = data(admin.get(f"/chat/threads/dashboard/{board_id}"))
    assert (seen["id"], seen["kind"], seen["title"], seen["resource_id"], seen["resource_slug"], seen["unread"]) == (
        thread_id, "thread", "Sales overview", board_id, slug, 1,
    )  # fmt: skip
    # The dashboard's owner hears about it.
    [note] = data(admin.get("/chat/notifications"))
    assert (note["kind"], note["resource_type"], note["resource_slug"]) == ("thread", "dashboard", slug)
    # Threads aren't in the conversation list, and people who can't open the dashboard can't open the thread.
    assert "thread" not in [c["kind"] for c in data(admin.get("/chat/conversations"))]
    assert ravi.get(f"/chat/threads/dashboard/{board_id}").status_code == 404
    assert ravi.get(f"/chat/conversations/{thread_id}/messages").status_code == 404
    post(admin, thread_id, "Stock ran out")
    assert data(admin.get(f"/chat/threads/dashboard/{board_id}"))["unread"] == 0
    # A reply notifies the person who started it.
    assert [n["kind"] for n in data(member.get("/chat/notifications"))] == ["thread"]


def test_alerts_post_as_their_owner_and_fail_with_the_reason(org_a: Org) -> None:
    admin = chat_admin(org_a)
    general_id = general(admin)
    chart_id = chart_source(admin)
    listed = data(admin.get("/alerts/chat-channels"))
    assert listed == [{"id": str(general_id), "name": "general", "is_private": False}]

    item = create(admin, chart_id=chart_id, channel="chat", recipients=[str(general_id)], format="none")
    started = admin.post(f"/alerts/{item['id']}/send-now")
    assert started.status_code == 202, started.text
    row = wait_delivery(admin, item["id"], data(started)["delivery_id"])
    assert row["status"] == "sent", row
    [message] = data(admin.get(f"/chat/conversations/{general_id}/messages"))["items"]
    assert (message["author"]["id"], message["source"], message["source_id"], message["source_name"]) == (
        org_a.admin.id, "alert", item["id"], "Region revenue below $250k",
    )  # fmt: skip
    assert "Region revenue below $250k" in message["text"]

    # A channel the person can't post in isn't offered and doesn't validate.
    secret = channel(admin, "secret", is_private=True)
    member_api = add_person(org_a, "ravi@bluebird.example", "Ravi", *CHATTER, "alerts.read", "alerts.manage")
    ravi = as_person(org_a, member_api)
    assert [c["name"] for c in data(ravi.get("/alerts/chat-channels"))] == ["general"]
    reply = data(ravi.post("/alerts/test", json={"mode": "validate", "alert": alert_body(
        chart_id=chart_id, channel="chat", recipients=[str(secret["id"])], format="none")}))  # fmt: skip
    assert {"path": "recipients", "code": "INVALID_RECIPIENT",
            "message": f"Not a team chat channel: {secret['id']}"} in reply["issues"]  # fmt: skip

    # The owner's channel is archived later: the delivery fails and says why.
    data(admin.post(f"/chat/channels/{general_id}/archive"))
    started = admin.post(f"/alerts/{item['id']}/send-now")
    row = wait_delivery(admin, item["id"], data(started)["delivery_id"])
    assert row["status"] == "failed" and "The chat channel is archived." in json.dumps(row)

    # post_as checks the person's own rights.
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        for user_id, conversation_id, reason in [
            (member_api.id, secret["id"], chat_messages.NOT_A_MEMBER),
            (org_a.member.id, secret["id"], chat_messages.NO_POST_RIGHT),
            (org_a.admin.id, 999999, chat_messages.CHANNEL_GONE),
        ]:
            with pytest.raises(chat_messages.CannotPost) as refused:
                chat_messages.post_as(db, org_a.id, user_id, conversation_id, "x")
            assert refused.value.reason == reason
