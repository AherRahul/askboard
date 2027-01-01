"""Insight AI conversations (plan 08 sections 4.12 and 6.3): start, list, open, rename, share, scope, delete, the
Knows popover, the shared reader's view, and another workspace's ids answering 404."""

from __future__ import annotations

from typing import Any

import pytest

from app.ai import ai_models, sharing
from app.config import get_settings
from app.db import platform_session
from app.models import AiConversation, AiMessage
from tests.conftest import Api, Org, data, error, grant, signed_in


@pytest.fixture(autouse=True)
def fake_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake_model", True)


def configure(api: Api) -> None:
    body = {"assistant": {"enabled": True, "model": ai_models.FAKE_MODEL}}
    assert api.put("/ai/settings", json=body).status_code == 200


def new_chat(api: Api, **body: Any) -> dict[str, Any]:
    response = api.post("/ai/conversations", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def test_starting_a_chat_needs_a_configured_model(org_a: Org) -> None:
    api = signed_in(org_a)
    refused = api.post("/ai/conversations", json={})
    assert refused.status_code == 400
    assert error(refused)["code"] == "ai_not_configured"
    configure(api)
    chat = new_chat(api)
    assert chat["title"] == "New conversation" and chat["title_locked"] is False
    assert chat["is_mine"] is True and chat["question_count"] == 0 and chat["question_limit"] == 60
    assert chat["knows"]["datasets"] == 0 and chat["knows"]["read_at"] is not None
    assert chat["created_by"]["name"] == "Admin Bluebird"


def test_list_open_rename_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    configure(api)
    first, second = new_chat(api), new_chat(api)
    listed = api.get("/ai/conversations").json()
    assert [c["id"] for c in listed["data"]] == [second["id"], first["id"]]
    assert listed["meta"] == {"page": 1, "page_size": 50, "total": 2}

    opened = data(api.get(f"/ai/conversations/{first['id']}"))
    assert opened["messages"] == [] and opened["can_ask"] is True and opened["ask_blocked"] is None

    renamed = data(api.patch(f"/ai/conversations/{first['id']}", json={"title": "  Revenue   questions "}))
    assert (renamed["title"], renamed["title_locked"]) == ("Revenue questions", True)
    empty = api.patch(f"/ai/conversations/{first['id']}", json={"title": "  "})
    assert error(empty)["details"]["fields"] == {"title": "This field can't be empty."}

    knows = data(api.get(f"/ai/conversations/{first['id']}/knows"))
    assert set(knows) == {
        "described",
        "total_tables",
        "columns",
        "datasets",
        "verified_answers",
        "databases",
        "read_at",
    }

    bad_scope = api.patch(f"/ai/conversations/{first['id']}", json={"scope_connection_id": 987654})
    assert error(bad_scope)["details"]["fields"] == {"scope_connection_id": "Pick one of the options."}

    assert data(api.delete(f"/ai/conversations/{first['id']}")) == {"deleted": True}
    assert api.get(f"/ai/conversations/{first['id']}").status_code == 404


def test_a_chat_is_private_until_shared_and_only_the_creator_changes_it(org_a: Org) -> None:
    admin = signed_in(org_a)
    configure(admin)
    chat = new_chat(admin)
    grant(org_a, org_a.member.id, "insight_ai.use")
    member = signed_in(org_a, "member")
    assert member.get(f"/ai/conversations/{chat['id']}").status_code == 404
    assert data(member.get("/ai/conversations")) == []

    shared = data(admin.patch(f"/ai/conversations/{chat['id']}", json={"is_shared": True}))
    assert shared["is_shared"] is True and shared["shared_at"] is not None

    seen = data(member.get(f"/ai/conversations/{chat['id']}"))
    assert seen["conversation"]["is_mine"] is False
    assert seen["can_ask"] is False and seen["ask_blocked"] == "Only the person who started this chat can ask here."
    assert member.patch(f"/ai/conversations/{chat['id']}", json={"title": "Mine now"}).status_code == 403
    assert member.delete(f"/ai/conversations/{chat['id']}").status_code == 403
    asked = member.post(f"/ai/conversations/{chat['id']}/messages", json={"text": "Hi"})
    assert asked.status_code == 403
    assert data(member.get("/ai/conversations")) == []  # shared chats are opened by link, not listed


def test_a_reader_with_other_rules_sees_the_answer_hidden(org_a: Org) -> None:
    admin = signed_in(org_a)
    configure(admin)
    chat = new_chat(admin)
    admin.patch(f"/ai/conversations/{chat['id']}", json={"is_shared": True})
    with platform_session() as db:
        db.add(AiMessage(organization_id=org_a.id, conversation_id=chat["id"], role="user", content="Revenue?"))
        db.add(
            AiMessage(
                organization_id=org_a.id,
                conversation_id=chat["id"],
                role="assistant",
                content="Revenue is 1,200.",
                blocks=[
                    {"type": "approval", "approval_id": "apr_x", "token": "secret", "approval_url": "/a/secret"},
                    {"type": "chart", "result": "res_unknown", "rows": [{"a": 1}]},
                ],
                source_fingerprints={"dataset:999999": "the asker's view"},
                status="complete",
            )
        )
        db.commit()
    grant(org_a, org_a.member.id, "insight_ai.use")
    member = signed_in(org_a, "member")

    mine = data(admin.get(f"/ai/conversations/{chat['id']}"))["messages"][1]
    assert mine["content"] == "Revenue is 1,200."
    theirs = data(member.get(f"/ai/conversations/{chat['id']}"))["messages"][1]
    assert theirs["content"] == sharing.HIDDEN_TEXT
    approval, chart = theirs["blocks"]
    assert "token" not in approval and "approval_url" not in approval
    assert chart == {"type": "refused", "tool": "render_chart", "reason": sharing.HIDDEN_CHART}


def test_a_full_chat_and_an_interrupted_answer(org_a: Org) -> None:
    api = signed_in(org_a)
    configure(api)
    chat = new_chat(api)
    with platform_session() as db:
        conv = db.get(AiConversation, chat["id"])
        assert conv is not None
        conv.question_count = 60
        db.add(AiMessage(organization_id=org_a.id, conversation_id=chat["id"], role="assistant", status="streaming"))
        db.commit()
    opened = data(api.get(f"/ai/conversations/{chat['id']}"))
    assert opened["can_ask"] is False
    assert opened["ask_blocked"] == "This chat is long. Start a new chat to keep answers fast."
    [message] = opened["messages"]
    assert message["status"] == "error"  # no answer holds the lock: it was cut off
    assert message["error"]["code"] == "answer_interrupted"
    full = api.post(f"/ai/conversations/{chat['id']}/messages", json={"text": "One more?"})
    assert full.status_code == 409 and error(full)["code"] == "conversation_full"


def test_another_workspaces_ids_are_not_found(org_a: Org, org_b: Org) -> None:
    admin_a = signed_in(org_a)
    configure(admin_a)
    chat = new_chat(admin_a)
    with platform_session() as db:
        message = AiMessage(organization_id=org_a.id, conversation_id=chat["id"], role="assistant", status="complete")
        db.add(message)
        db.commit()
        message_id = message.id
    admin_b = signed_in(org_b)
    configure(admin_b)
    cid = chat["id"]
    for response in (
        admin_b.get(f"/ai/conversations/{cid}"),
        admin_b.get(f"/ai/conversations/{cid}/knows"),
        admin_b.patch(f"/ai/conversations/{cid}", json={"title": "Taken"}),
        admin_b.delete(f"/ai/conversations/{cid}"),
        admin_b.post(f"/ai/conversations/{cid}/messages", json={"text": "Hello?"}),
        admin_b.post(f"/ai/messages/{message_id}/stop"),
        admin_b.get(f"/ai/messages/{message_id}/events"),
        admin_b.post("/ai/attachments", data={"conversation_id": str(cid)}, files={"file": ("a.csv", b"a,b\n1,2\n")}),
    ):
        assert response.status_code == 404, response.text
    assert data(admin_b.get("/ai/conversations")) == []
    assert data(admin_a.get(f"/ai/conversations/{cid}"))["conversation"]["title"] == "New conversation"
