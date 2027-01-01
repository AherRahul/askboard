"""The Explore loop (plan 08 sections 4.2 and 4.10, tests 7.3 item 2), on the recorded fake model: end_turn,
parallel tool calls, max_tokens and refusal turns, the step limit, Stop, the time limit, usage, and the stored
history replayed byte for byte on a follow-up."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import select

from app.ai import loop, prompt
from app.ai.model import base as model_base
from app.ai.model.fake import THINKING, RecordedModel, text_turn, tool_turn
from app.ai.tools import registry
from app.ai.tools.base import Caller, ToolContext, ToolResult, ToolSpec
from app.db import platform_session
from app.models import AiConversation, AiMessage
from tests.conftest import Org

# --- Test tools --------------------------------------------------------------------------------------------------

RAN: list[str] = []
BARRIER: dict[str, threading.Barrier] = {}


class ProbeIn(BaseModel):
    n: int = 0
    together: bool = False


def _read(ctx: ToolContext, args: ProbeIn) -> ToolResult:
    if args.together:  # both reads must be running at once, or this times out
        BARRIER["reads"].wait(timeout=3)
    RAN.append(f"read{args.n}")
    step = {
        "tool": "probe_read",
        "source_type": "dataset",
        "source_id": 9,
        "source_name": "Probe",
        "row_count": 3,
        "rls_applied": False,
        "unfiltered": False,
        "fingerprint": "fp-9",
        "code": "ds_probe",
        "verified": False,
    }
    return ToolResult(content={"n": args.n, "rows": [1, 2, 3]}, steps=[{**step, "tool": "query_dataset"}])


def _write(ctx: ToolContext, args: ProbeIn) -> ToolResult:
    RAN.append(f"write{args.n}")
    return ToolResult(content={"saved": args.n}, ui_blocks=[{"type": "change", "summary": f"Saved {args.n}"}])


READ = ToolSpec(
    name="probe_read", group="core", description="Read for tests.", input_model=ProbeIn, handler=_read, risk="read"
)
WRITE = ToolSpec(
    name="probe_write", group="core", description="Write for tests.", input_model=ProbeIn, handler=_write, risk="write"
)


@pytest.fixture(autouse=True)
def probe_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    registry.load_tools()
    monkeypatch.setitem(registry.TOOLS, READ.name, READ)
    monkeypatch.setitem(registry.TOOLS, WRITE.name, WRITE)
    RAN.clear()
    BARRIER["reads"] = threading.Barrier(2)


class MemorySink:
    """Events in a list; Stop after the first `stop_after` text events."""

    def __init__(self, stop_after: int | None = None) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.stop_after = stop_after

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        self.events.append((event, data))

    async def stopped(self) -> bool:
        texts = sum(1 for e, _ in self.events if e == "text")
        return self.stop_after is not None and texts >= self.stop_after

    def named(self, name: str) -> list[dict[str, Any]]:
        return [d for e, d in self.events if e == name]


QUESTION = "How many orders per region?"


def _start(org: Org, question: str = QUESTION, conversation_id: int | None = None) -> tuple[int, int, int]:
    """A conversation with one question and its empty answer: (conversation, user message, assistant message)."""
    with platform_session() as db:
        if conversation_id is None:
            conv = AiConversation(organization_id=org.id, created_by=org.admin.id, knows={})
            db.add(conv)
            db.flush()
            conversation_id = conv.id
        turn = {"role": "user", "content": [prompt.question_block(question, "UTC")]}
        user = AiMessage(
            organization_id=org.id,
            conversation_id=conversation_id,
            role="user",
            content=question,
            provider_content=[turn],
        )
        db.add(user)
        db.flush()
        answer = AiMessage(
            organization_id=org.id, conversation_id=conversation_id, role="assistant", status="streaming"
        )
        db.add(answer)
        db.commit()
        return conversation_id, user.id, answer.id


def _history(conversation_id: int, upto: int) -> list[dict[str, Any]]:
    with platform_session() as db:
        rows = db.scalars(
            select(AiMessage)
            .where(AiMessage.conversation_id == conversation_id, AiMessage.id <= upto)
            .order_by(AiMessage.id)
        )
        turns: list[dict[str, Any]] = []
        for row in rows:
            turns.extend(row.provider_content)
        return turns


def _job(org: Org, ids: tuple[int, int, int], model: RecordedModel, **limits: Any) -> loop.AnswerJob:
    conversation_id, user_id, answer_id = ids
    return loop.AnswerJob(
        caller=Caller(
            organization_id=org.id, user_id=org.admin.id, conversation_id=conversation_id, message_id=answer_id
        ),
        user_message_id=user_id,
        model=model,
        answer_mode="explore",
        system=prompt.system_blocks("Knows text for tests."),
        history=_history(conversation_id, user_id),
        limits=loop.Limits(**limits),
        show_detail=True,
    )


def _run(job: loop.AnswerJob, sink: MemorySink) -> loop.Answer:
    return asyncio.run(loop.run_answer(job, sink))


def _message(message_id: int) -> AiMessage:
    with platform_session() as db:
        found = db.get(AiMessage, message_id)
        assert found is not None
        db.expunge(found)
        return found


# --- Cases -------------------------------------------------------------------------------------------------------


def test_end_turn_streams_text_and_saves_the_answer(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel([text_turn("There are 26 orders in 6 regions.")])
    sink = MemorySink()
    answer = _run(_job(org_a, ids, model), sink)

    assert answer.status == "complete"
    assert "".join(d["delta"] for d in sink.named("text")) == "There are 26 orders in 6 regions."
    assert [e for e, _ in sink.events][-3:] == ["usage", "title", "done"]
    assert sink.named("done") == [{"status": "complete"}]
    assert sink.named("title") == [{"title": QUESTION}]

    saved = _message(ids[2])
    assert saved.status == "complete" and saved.content == "There are 26 orders in 6 regions."
    text_block = {"type": "text", "text": "There are 26 orders in 6 regions."}
    assert saved.provider_content == [{"role": "assistant", "content": [THINKING, text_block]}]
    assert saved.model_calls == 1 and saved.output_tokens > 0
    with platform_session() as db:
        conv = db.get(AiConversation, ids[0])
        assert conv is not None and conv.title == QUESTION and conv.total_tokens > 0

    [params] = model.calls
    assert "tool_choice" not in params  # never forced
    assert params["thinking"] == {"type": "adaptive"}
    assert {t["name"] for t in params["tools"]} >= {"probe_read", "probe_write"}


def test_parallel_reads_then_writes_in_order_with_one_user_message(org_a: Org) -> None:
    ids = _start(org_a)
    first = tool_turn(
        ("probe_read", {"n": 1, "together": True}),
        ("probe_read", {"n": 2, "together": True}),
        ("probe_write", {"n": 3}),
        text="Let me look.",
    )
    model = RecordedModel([first, text_turn("Done.")])
    sink = MemorySink()
    answer = _run(_job(org_a, ids, model), sink)

    assert answer.status == "complete"
    assert sorted(RAN[:2]) == ["read1", "read2"] and RAN[2] == "write3"  # reads together, then the write
    second = model.calls[1]["messages"]
    results_turn = second[-1]
    assert results_turn["role"] == "user"
    uses = [b["id"] for b in first["content"] if b["type"] == "tool_use"]
    assert [b["tool_use_id"] for b in results_turn["content"]] == uses  # every result, in one user message
    assert not any(b.get("is_error") for b in results_turn["content"])
    assert answer.text == "Let me look.\n\nDone."
    steps = sink.named("step")
    assert {(s["tool"], s["status"]) for s in steps} >= {("probe_read", "done"), ("probe_write", "done")}
    assert sink.named("block") == [{"type": "change", "summary": "Saved 3"}]
    [sources] = sink.named("sources")
    assert sources["summary"] == {"queries": 2, "rows": 6, "sources": 1}
    assert all("fingerprint" not in s and "source_id" not in s for s in sources["steps"])
    # The cache is read on the second call of a question (simulated by the fake as the API does).
    assert model.calls and answer.usage.cache_read_tokens > 0
    saved = _message(ids[2])
    assert saved.source_fingerprints == {"dataset:9": "fp-9"}
    assert saved.tool_calls == 3 and saved.model_calls == 2


def test_max_tokens_with_a_tool_call_runs_nothing(org_a: Org) -> None:
    ids = _start(org_a)
    cut = tool_turn(("probe_write", {"n": 1}), stop_reason="max_tokens")
    model = RecordedModel([cut, text_turn("Shorter answer.")])
    answer = _run(_job(org_a, ids, model), MemorySink())

    assert RAN == []
    assert answer.status == "complete"
    messages = model.calls[1]["messages"]
    assert messages[-1] == {"role": "system", "content": loop.CUT_OFF_NOTE}
    [result] = messages[-2]["content"]
    assert result["is_error"] is True and "cut off" in result["content"]


def test_refusal_ends_the_answer(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel([tool_turn(("probe_write", {"n": 1}), stop_reason="refusal")])
    sink = MemorySink()
    answer = _run(_job(org_a, ids, model), sink)

    assert RAN == []
    assert answer.status == "error"
    assert sink.named("error") == [
        {"code": "model_refused", "message": model_base.MESSAGES[model_base.REFUSED], "detail": None}
    ]
    saved = _message(ids[2])
    assert saved.error_code == "model_refused"
    # The stored history stays valid: the tool call that never ran has a "not run" result.
    assert saved.provider_content[-1]["role"] == "user"
    assert saved.provider_content[-1]["content"][0]["is_error"] is True
    with platform_session() as db:
        conv = db.get(AiConversation, ids[0])
        assert conv is not None and conv.title == loop.DEFAULT_TITLE  # no title from a failed answer


def test_step_limit_makes_the_last_call_with_tool_choice_none(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel(
        [
            tool_turn(("probe_read", {"n": 1})),
            tool_turn(("probe_read", {"n": 2})),
            text_turn("Here is what I found."),
        ]
    )
    sink = MemorySink()
    answer = _run(_job(org_a, ids, model, max_model_calls=3), sink)

    assert [c.get("tool_choice") for c in model.calls] == [None, None, {"type": "none"}]
    assert model.calls[2]["messages"][-1] == {"role": "system", "content": loop.STEPS_NOTE}
    assert answer.status == "out_of_steps"
    assert sink.named("done") == [{"status": "out_of_steps"}]
    saved = _message(ids[2])
    assert saved.out_of_steps is True and saved.status == "out_of_steps"
    # tools are the same on every call, so the cached prefix holds
    assert model.calls[0]["tools"] == model.calls[2]["tools"]


def test_tool_limit_answers_extra_calls_with_not_run(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel([tool_turn(("probe_read", {"n": 1}), ("probe_read", {"n": 2})), text_turn("Enough.")])
    answer = _run(_job(org_a, ids, model, max_tool_calls=1), MemorySink())

    assert RAN == ["read1"]
    first, second = model.calls[1]["messages"][-2]["content"]
    assert "is_error" not in first and second["is_error"] is True
    assert model.calls[1]["tool_choice"] == {"type": "none"}
    assert answer.status == "out_of_steps"


def test_stop_ends_the_answer_and_keeps_what_was_written(org_a: Org) -> None:
    ids = _start(org_a)
    long_text = "A long answer that keeps going. " * 20
    model = RecordedModel([text_turn(long_text)], delay=0.01)
    sink = MemorySink(stop_after=3)
    answer = _run(_job(org_a, ids, model), sink)

    assert answer.status == "stopped"
    assert sink.named("done") == [{"status": "stopped"}]
    saved = _message(ids[2])
    assert saved.status == "stopped"
    assert 0 < len(saved.content) < len(long_text)


def test_time_limit_ends_with_answer_timeout(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel([text_turn("Slow words. " * 50)], delay=0.05)
    sink = MemorySink()
    answer = _run(_job(org_a, ids, model, time_limit_s=0.3), sink)

    assert answer.status == "error"
    [failed] = sink.named("error")
    assert failed["code"] == "answer_timeout"
    assert _message(ids[2]).error_code == "answer_timeout"


def test_provider_errors_arrive_as_error_events(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel([model_base.ModelError(model_base.RATE_LIMITED, "429 from the provider")])
    sink = MemorySink()
    _run(_job(org_a, ids, model), sink)
    assert sink.named("error") == [
        {
            "code": "provider_rate_limited",
            "message": "The model provider rate-limited this workspace.",
            "detail": "429 from the provider",
        }
    ]


def test_history_is_replayed_byte_for_byte_on_a_follow_up(org_a: Org) -> None:
    ids = _start(org_a)
    first_model = RecordedModel([tool_turn(("probe_read", {"n": 1})), text_turn("North leads.")])
    _run(_job(org_a, ids, first_model), MemorySink())
    stored = _history(ids[0], ids[2])

    follow = _start(org_a, "Now by category", conversation_id=ids[0])
    second_model = RecordedModel([text_turn("By category: Laptops lead.")])
    _run(_job(org_a, follow, second_model), MemorySink())

    sent = second_model.calls[0]["messages"]
    assert json.dumps(sent[: len(stored)], sort_keys=False) == json.dumps(stored, sort_keys=False)
    # The thinking block of the earlier answer went back exactly as it was returned, signature included.
    assert sent[1]["content"][0] == {"type": "thinking", "thinking": "", "signature": "fake-signature"}
    assert sent[-1]["content"][0]["text"].endswith("Now by category")
    with platform_session() as db:
        conv = db.get(AiConversation, ids[0])
        assert conv is not None and conv.title == QUESTION  # the title came from the first question only


def test_request_tools_offers_the_added_groups_from_the_next_call(org_a: Org) -> None:
    ids = _start(org_a)
    model = RecordedModel([tool_turn(("request_tools", {"groups": ["warehouse"]})), text_turn("Now I can look.")])
    _run(_job(org_a, ids, model), MemorySink())

    before = {t["name"] for t in model.calls[0]["tools"]}
    after = {t["name"] for t in model.calls[1]["tools"]}
    added = after - before
    assert added and before < after
    assert {registry.get(name).group for name in added} == {"warehouse"}  # type: ignore[union-attr]
    with platform_session() as db:
        conv = db.get(AiConversation, ids[0])
        assert conv is not None and conv.tool_groups == ["warehouse"]
    result = json.loads(model.calls[1]["messages"][-1]["content"][0]["content"])
    assert result["added"] == ["warehouse"]
