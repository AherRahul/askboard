"""Asking and streaming (plan 08 sections 4.11, 4.17 and 6.4 to 6.5): the event stream, resuming it, Stop, the
conversation lock, the question limit, errors before the stream, ask_user replies, attachments, Plan first, and
the scripted fake the dev app uses, with the real tools."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from app.ai import ai_models, plan_first, stream
from app.ai.model.fake import RecordedModel, text_turn, tool_turn
from app.ai.tools.base import to_json
from app.config import get_settings
from app.core import clock
from app.core.redis import get_redis
from app.db import platform_session
from app.models import AiApproval, AiMessage
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_ai_conversations import configure, new_chat
from tests.test_charts import rows_dataset

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(autouse=True)
def fake_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake_model", True)


def use_model(monkeypatch: pytest.MonkeyPatch, model: Any) -> None:
    """Answer with this model instead of the configured one."""
    monkeypatch.setattr(stream, "model_for", lambda resolved: model)


def parse(lines: Iterator[str]) -> Iterator[dict[str, Any]]:
    """Server-Sent Events: {"id", "event", "data"}; comment lines as {"comment": ...}."""
    current: dict[str, Any] = {}
    for line in lines:
        if line.startswith(":"):
            yield {"comment": line}
        elif not line:
            if current:
                current["data"] = json.loads(current.get("data") or "null")
                yield current
                current = {}
        else:
            field, _, value = line.partition(": ")
            current[field] = value


def ask(api: Api, conversation_id: int, text: str, **extra: Any) -> list[dict[str, Any]]:
    path = f"/api/v2/ai/conversations/{conversation_id}/messages"
    headers = {"X-CSRF-Token": api.csrf or ""}
    with api.client.stream("POST", path, headers=headers, json={"text": text, **extra}) as response:
        assert response.status_code == 200, response.read()
        assert response.headers["content-type"].startswith("text/event-stream")
        return list(parse(response.iter_lines()))


def events_named(events: list[dict[str, Any]], name: str) -> list[Any]:
    return [e["data"] for e in events if e.get("event") == name]


def text_of(events: list[dict[str, Any]]) -> str:
    return "".join(d["delta"] for d in events_named(events, "text"))


def ready(org: Org) -> tuple[Api, int]:
    api = signed_in(org)
    configure(api)
    return api, int(new_chat(api)["id"])


# --- The stream --------------------------------------------------------------------------------------------------


def test_a_question_streams_its_answer_and_is_stored(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    model = RecordedModel([text_turn("Revenue grew 12% this month.")])
    use_model(monkeypatch, model)

    events = ask(api, cid, "How did revenue do this month?")
    names = [e["event"] for e in events]
    assert names[0] == "message" and names[-3:] == ["usage", "title", "done"]
    ids = events[0]["data"]
    assert text_of(events) == "Revenue grew 12% this month."
    assert events_named(events, "title") == [{"title": "How did revenue do this month?"}]
    assert events_named(events, "done") == [{"status": "complete"}]
    assert not stream.is_answering(cid)  # the lock is released before the last event

    # The question went with the date line, the workspace's Knows snapshot in the system blocks.
    [params] = model.calls
    assert params["messages"][-1]["content"][-1]["text"].startswith("(Asked on ")
    assert len(params["system"]) == 2

    opened = data(api.get(f"/ai/conversations/{cid}"))
    assert opened["conversation"]["title"] == "How did revenue do this month?"
    assert opened["conversation"]["question_count"] == 1
    question, answer = opened["messages"]
    assert (question["id"], answer["id"]) == (ids["user_message_id"], ids["assistant_message_id"])
    assert question["content"] == "How did revenue do this month?"
    assert answer["content"] == "Revenue grew 12% this month." and answer["status"] == "complete"
    assert answer["usage"]["model_calls"] == 1 and answer["usage"]["tokens"] > 0


def test_resuming_replays_the_events_after_an_id(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    use_model(monkeypatch, RecordedModel([text_turn("North leads with 40%.")]))
    events = ask(api, cid, "Which region leads?")
    message_id = events[0]["data"]["assistant_message_id"]

    path = f"/api/v2/ai/messages/{message_id}/events"
    with api.client.stream("GET", path, params={"after": events[0]["id"]}) as response:
        resumed = list(parse(response.iter_lines()))
    assert [e["id"] for e in resumed] == [e["id"] for e in events[1:]]
    assert resumed[-1]["event"] == "done"

    get_redis().delete(stream.stream_key(message_id))  # an hour later the stream is gone
    with api.client.stream("GET", path) as response:
        assert list(parse(response.iter_lines())) == [{"id": "0-1", "event": "done", "data": {"status": "complete"}}]


def test_a_comment_line_keeps_a_quiet_stream_open(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    monkeypatch.setattr(stream, "HEARTBEAT_S", 0.05)
    use_model(monkeypatch, RecordedModel([text_turn("Thinking about it... done now.")], delay=0.3))
    events = ask(api, cid, "Take your time")
    assert any(e.get("comment") == ": keep-alive" for e in events)
    assert events[-1]["event"] == "done"


def test_the_relay_outlasts_the_redis_read_timeout() -> None:
    # The blocking read between keep-alives (15 s) must not hit redis-py's default 5 s read timeout: it did, and an
    # answer whose model thought quietly for longer than that died mid-stream.
    client = stream._async_client()
    assert client.connection_pool.connection_kwargs["socket_timeout"] > stream.HEARTBEAT_S


def test_stop_ends_the_answer(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    long_text = "A long answer that keeps going and going. " * 40
    use_model(monkeypatch, RecordedModel([text_turn(long_text)], delay=0.05))
    path = f"/api/v2/ai/conversations/{cid}/messages"
    seen: list[dict[str, Any]] = []
    with api.client.stream("POST", path, headers={"X-CSRF-Token": api.csrf or ""}, json={"text": "Go"}) as response:
        for event in parse(response.iter_lines()):
            seen.append(event)
            if event.get("event") == "text" and len(events_named(seen, "text")) == 2:
                message_id = seen[0]["data"]["assistant_message_id"]
                assert data(api.post(f"/ai/messages/{message_id}/stop")) == {"stopped": True}
    assert events_named(seen, "done") == [{"status": "stopped"}]
    assert 0 < len(text_of(seen)) < len(long_text)
    again = api.post(f"/ai/messages/{message_id}/stop")
    assert again.status_code == 409 and error(again)["code"] == "not_running"
    answer = data(api.get(f"/ai/conversations/{cid}"))["messages"][1]
    assert answer["status"] == "stopped" and answer["content"] == text_of(seen)


# --- Before the stream -------------------------------------------------------------------------------------------


def test_errors_before_the_stream_are_json(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    use_model(monkeypatch, RecordedModel([text_turn("One."), text_turn("Two.")]))

    too_long = api.post(f"/ai/conversations/{cid}/messages", json={"text": "x" * 4001})
    assert too_long.status_code == 413 and error(too_long)["code"] == "question_too_long"
    too_many = api.post(f"/ai/conversations/{cid}/messages", json={"text": "Hi", "attachment_ids": [1, 2, 3, 4, 5, 6]})
    assert too_many.status_code == 422 and error(too_many)["code"] == "too_many_attachments"
    empty = api.post(f"/ai/conversations/{cid}/messages", json={"text": "   "})
    assert empty.status_code == 400 and error(empty)["details"]["fields"] == {"text": "This field is required."}

    assert stream.take_lock(cid, "another-answer")
    busy = api.post(f"/ai/conversations/{cid}/messages", json={"text": "Hi"})
    assert busy.status_code == 409 and error(busy)["code"] == "answer_in_progress"
    stream.release_lock(cid, "another-answer")

    monkeypatch.setattr(stream, "RATE_LIMIT", 2)
    ask(api, cid, "First?")
    ask(api, cid, "Second?")
    limited = api.post(f"/ai/conversations/{cid}/messages", json={"text": "Third?"})
    assert limited.status_code == 429 and error(limited)["code"] == "ai_question_limit"
    assert limited.headers["Retry-After"]
    assert not stream.is_answering(cid)  # a refused question leaves no lock behind

    api.put("/ai/settings", json={"assistant": {"enabled": False}})
    off = api.post(f"/ai/conversations/{cid}/messages", json={"text": "Still there?"})
    assert off.status_code == 400 and error(off)["code"] == "ai_not_configured"


# --- ask_user ----------------------------------------------------------------------------------------------------


def test_a_question_card_waits_and_the_reply_goes_back_as_its_result(
    org_a: Org, monkeypatch: pytest.MonkeyPatch
) -> None:
    api, cid = ready(org_a)
    asking = tool_turn(("ask_user", {"question": "Which figure?", "choices": ["Total", "Average"]}))
    model = RecordedModel([asking, text_turn("The average is 42.")])
    use_model(monkeypatch, model)

    first = ask(api, cid, "What is the revenue?")
    [card] = events_named(first, "block")
    tool_use_id = next(b["id"] for b in asking["content"] if b["type"] == "tool_use")
    assert card == {"type": "question", "question": "Which figure?", "choices": ["Total", "Average"],
                    "tool_use_id": tool_use_id}  # fmt: skip
    assert events_named(first, "done") == [{"status": "awaiting_user"}]

    wrong = api.post(f"/ai/conversations/{cid}/messages", json={"text": "Average", "reply_to": "toolu_other"})
    assert wrong.status_code == 400 and error(wrong)["code"] == "not_waiting"

    second = ask(api, cid, "Average", reply_to=tool_use_id)
    assert text_of(second) == "The average is 42."
    reply_turn = model.calls[1]["messages"][-1]
    assert reply_turn == {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": tool_use_id, "content": to_json({"answer": "Average"})}],
    }
    messages = data(api.get(f"/ai/conversations/{cid}"))["messages"]
    assert messages[1]["status"] == "complete"
    assert messages[1]["blocks"][0]["answer"] == "Average"


# --- Attachments -------------------------------------------------------------------------------------------------


def test_attachments_are_sniffed_sent_with_the_question_and_kept(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    model = RecordedModel([text_turn("Your file has 2 rows.")])
    use_model(monkeypatch, model)

    def upload(name: str, content: bytes) -> Any:
        return api.post("/ai/attachments", data={"conversation_id": str(cid)}, files={"file": (name, content)})

    csv = upload("targets.csv", b"region,target\nNorth,100\nSouth,80\n")
    assert csv.status_code == 201, csv.text
    assert {k: v for k, v in data(csv).items() if k != "id"} == {
        "file_name": "targets.csv",
        "media_type": "text/csv",
        "size_bytes": 33,
    }
    image = upload("chart.png", PNG)
    assert data(image)["media_type"] == "image/png"
    renamed_binary = upload("notes.txt", b"\x00\x01\x02binary")
    assert renamed_binary.status_code == 415 and error(renamed_binary)["code"] == "unsupported_file_type"
    big = upload("big.csv", b"a" * (10 * 1024 * 1024 + 1))
    assert big.status_code == 413 and error(big)["code"] == "file_too_large"
    # Images stop at 5 MB (they go to Claude whole); a data file of the same size is fine.
    big_image = upload("photo.png", PNG + b"\x00" * (5 * 1024 * 1024))
    assert big_image.status_code == 413 and error(big_image)["message"] == (
        '"photo.png" is larger than 5 MB, the limit for images.'
    )
    assert upload("rows.csv", b"a," * (3 * 1024 * 1024)).status_code == 201
    assert upload("photo.png", PNG + b"\x00" * (4 * 1024 * 1024)).status_code == 201
    spare = upload("spare.md", b"# Notes\n")
    assert data(api.delete(f"/ai/attachments/{data(spare)['id']}")) == {"deleted": True}

    ask(api, cid, "How many rows does my file have?", attachment_ids=[data(csv)["id"], data(image)["id"]])
    sent = model.calls[0]["messages"][-1]["content"]
    assert sent[0]["type"] == "text" and "targets.csv" in sent[0]["text"] and "North,100" in sent[0]["text"]
    assert sent[1]["type"] == "image" and sent[1]["source"]["media_type"] == "image/png"
    assert sent[2]["text"].endswith("How many rows does my file have?")  # files first, then the question

    question = data(api.get(f"/ai/conversations/{cid}"))["messages"][0]
    assert [a["file_name"] for a in question["attachments"]] == ["targets.csv", "chart.png"]
    sent_again = api.delete(f"/ai/attachments/{data(csv)['id']}")
    assert sent_again.status_code == 409 and error(sent_again)["code"] == "already_sent"


# --- Plan first --------------------------------------------------------------------------------------------------


def test_plan_first_runs_the_checked_plan_with_two_calls(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    api.put("/ai/settings", json={"assistant": {"answer_mode": "plan_first"}})
    dataset_id = rows_dataset(api)
    from app.ai.codes import CodeSigner

    code = CodeSigner(org_a.id).encode("dataset", dataset_id)
    plan = {
        "kind": "query",
        "dataset": code,
        "verified_answer": None,
        "metrics": [{"column": "revenue", "aggregate": "sum"}],
        "dimensions": ["region"],
        "filters": [],
        "time": None,
        "sort": [],
        "limit": 10,
        "chart": None,
    }
    model = RecordedModel([text_turn(json.dumps(plan)), text_turn("North leads.")])
    use_model(monkeypatch, model)
    events = ask(api, cid, "Revenue by region")

    assert text_of(events) == "North leads."  # the plan itself is not shown
    first, second = model.calls
    assert first["output_config"]["format"] == {"type": "json_schema", "schema": plan_first.PLAN_SCHEMA}
    assert first["tool_choice"] == {"type": "none"} and second["tool_choice"] == {"type": "none"}
    assert second["messages"][-1]["content"][0]["text"].startswith(plan_first.RESULTS_INTRO)
    assert [s["tool"] for s in events_named(events, "step")] == ["query_dataset", "query_dataset"]
    assert events_named(events, "sources")[0]["summary"]["queries"] == 1


def test_plan_first_falls_back_to_explore(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    api.put("/ai/settings", json={"assistant": {"answer_mode": "plan_first"}})
    bad = {"kind": "query", "dataset": None, "verified_answer": None, "metrics": [], "dimensions": [],
           "filters": [], "time": None, "sort": [], "limit": 10, "chart": None}  # fmt: skip
    model = RecordedModel([text_turn(json.dumps(bad)), text_turn("I explored instead.")])
    use_model(monkeypatch, model)
    events = ask(api, cid, "Something vague")
    assert text_of(events) == "I explored instead."
    fallback = model.calls[1]["messages"][-1]["content"][0]["text"]
    assert fallback == plan_first.FALLBACK.format(reason="it names no dataset.")
    assert "tool_choice" not in model.calls[1]  # Explore may use the tools again
    assert events_named(events, "done") == [{"status": "complete"}]


# --- The scripted fake (the dev app and the web tests) ------------------------------------------------------------


def test_the_scripted_fake_answers_from_real_data(org_a: Org) -> None:
    api, cid = ready(org_a)  # Model field "fake-scripted", no key
    rows_dataset(api)
    events = ask(api, cid, "What is the total revenue by region?")
    assert events_named(events, "done") == [{"status": "complete"}], events[-3:]
    tools = [s["tool"] for s in events_named(events, "step") if s["status"] == "done"]
    assert "query_dataset" in tools
    answer = text_of(events)
    assert "|" in answer and "region" in answer.lower()

    chart = ask(api, cid, "Show that as a chart")
    assert any(b["type"] == "chart" for b in events_named(chart, "block")), [e.get("event") for e in chart]

    refused = ask(api, cid, "Please refuse this")
    assert events_named(refused, "error")[0]["code"] == "model_refused"
    failed = ask(api, cid, "Simulate a provider error")
    assert events_named(failed, "error")[0]["code"] == "provider_unavailable"

    which = ask(api, cid, "Which figure should I look at?")
    assert events_named(which, "done") == [{"status": "awaiting_user"}]
    card = events_named(which, "block")[-1]
    assert card["type"] == "question" and card["choices"] == ["Total", "Average", "Count of rows"]
    reply = ask(api, cid, "Average", reply_to=card["tool_use_id"])
    assert events_named(reply, "done") == [{"status": "complete"}]

    # A dashboard goes through the real build_dashboard, which asks first: an approval card, nothing built yet.
    board = ask(api, cid, "Build a dashboard of revenue")
    assert events_named(board, "done") == [{"status": "complete"}], board[-3:]
    approval = [b for b in events_named(board, "block") if b["type"] == "approval"]
    assert approval and approval[0]["status"] == "pending", text_of(board)
    assert "waits for your approval" in text_of(board)
    assert ai_models.FAKE_MODEL == "fake-scripted"
    with platform_session() as db:
        assert db.get(AiMessage, events[0]["data"]["assistant_message_id"]).model == "fake-scripted"  # type: ignore[union-attr]


def test_decisions_since_the_last_answer_go_in_as_a_system_note(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api, cid = ready(org_a)
    model = RecordedModel([text_turn("I've asked for your approval."), text_turn("It's on the dashboard now.")])
    use_model(monkeypatch, model)
    ask(api, cid, "Build me a dashboard")
    with platform_session() as db:
        db.add(
            AiApproval(
                organization_id=org_a.id,
                token_hash=b"t" * 32,
                user_id=org_a.admin.id,
                through="insight_ai",
                conversation_id=cid,
                tool="build_dashboard",
                arguments={},
                title="Build the dashboard Sales",
                status="approved",
                expires_at=clock.now() + timedelta(days=1),
                decided_at=clock.now() + timedelta(seconds=1),
            )
        )
        db.commit()
    ask(api, cid, "Is it there?")
    sent = model.calls[1]["messages"]
    assert sent[-2]["role"] == "user" and sent[-2]["content"][0]["text"].endswith("Is it there?")
    assert sent[-1]["role"] == "system"
    assert 'The member approved "Build the dashboard Sales"' in sent[-1]["content"]


def test_the_providers_reason_is_only_for_those_who_configure(org_a: Org) -> None:
    admin, cid = ready(org_a)
    [failed] = events_named(ask(admin, cid, "Simulate a provider error"), "error")
    assert failed["detail"] == "The fake provider is overloaded."
    grant(org_a, org_a.member.id, "insight_ai.use")
    member = signed_in(org_a, "member")
    chat = new_chat(member)
    [failed] = events_named(ask(member, chat["id"], "Simulate a provider error"), "error")
    assert failed == {"code": "provider_unavailable", "message": "Something went wrong answering.", "detail": None}
    stored = data(member.get(f"/ai/conversations/{chat['id']}"))["messages"][1]["error"]
    assert stored["code"] == "provider_unavailable" and stored["detail"] is None
