"""The Explore loop (plan 08 sections 4.2, 4.10 and 4.11): our own manual loop on the Messages API, because
approvals, per-call logging, permission checks and step events happen between tool calls.

One answer = up to MAX_MODEL_CALLS model calls. After each call, by `stop_reason`:

- `end_turn`: done.
- `tool_use`: run that turn's tool calls through the runner (read tools in parallel, write tools one at a time in
  order), send every `tool_result` back in one user message, call again. `ask_user` ends the answer with status
  `awaiting_user`; the member's reply becomes its tool result.
- `max_tokens`: a turn holding a tool call runs nothing; a mid-conversation system message asks to continue more
  briefly. A text-only turn keeps its text and finishes.
- `refusal`: nothing runs; the answer ends with `model_refused`.
- `pause_turn`: sent back as it is.

History is append-only: every turn this answer adds (assistant content exactly as returned, tool results, notes)
is kept in `added` and stored as the assistant message's `provider_content`, to be replayed unchanged on every
later call. Before saving, a turn whose tool calls never got results gets "not run" results, so the history the
next question sends is always valid.

The loop checks the stop flag between stream events and between tool calls, keeps to the time limit, sums the
token usage, collects How I got this steps, chat blocks and flags, and saves the message at the end.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy import select

from app.ai import ai_models, prompt
from app.ai.model import ChatModel, FinalTurn, MalformedToolInput, ModelError, TextDelta, Usage
from app.ai.model import base as model_base
from app.ai.tools import registry
from app.ai.tools.base import Caller, ToolSpec, to_json
from app.ai.tools.runner import ToolOutcome, build_auth, offer_context, org_session, run_tool
from app.core import clock
from app.core.logging import get_logger
from app.models import AiConversation, AiMessage

log = get_logger("dataviz.ai.loop")

DEFAULT_TITLE = "New conversation"
TITLE_LENGTH = 80
QUERY_TOOLS = frozenset({"query_dataset", "run_sql", "run_python"})

CUT_OFF_NOTE = "Your last reply was cut off. Continue, more briefly."
STEPS_NOTE = "You have used all your steps. Answer now with what you found, and say what you could not check."
NOT_RUN_CUT_OFF = "This call was cut off before its input was complete, so it didn't run."
NOT_RUN_LIMIT = "Not run: this answer has used all its tool calls."
NOT_RUN_ENDED = "Not run: the answer ended before this call ran."
ONE_QUESTION = "Ask one question at a time."
MAX_JSON_RETRIES = 2
STOP_POLL_S = 0.2


class Stopped(Exception):
    """The member pressed Stop."""


class Sink(Protocol):
    """Where an answer's events go (the Redis stream in the app, a list in tests) and how it learns about Stop."""

    async def emit(self, event: str, data: dict[str, Any]) -> None: ...

    async def stopped(self) -> bool: ...


@dataclass(frozen=True)
class Limits:
    max_model_calls: int = ai_models.MAX_MODEL_CALLS
    max_tool_calls: int = ai_models.MAX_TOOL_CALLS
    time_limit_s: float = ai_models.ANSWER_TIME_LIMIT_S


@dataclass
class AnswerJob:
    """Everything one answer needs, prepared by the asking endpoint (app/ai/stream.py)."""

    caller: Caller  # message_id = the assistant message being written
    user_message_id: int
    model: ChatModel
    answer_mode: str  # explore, plan_first
    system: list[dict[str, Any]]
    history: list[dict[str, Any]]  # earlier turns of the conversation, then this question's turns
    limits: Limits = field(default_factory=Limits)
    show_detail: bool = False  # the provider's own error reason, only for members who may configure Insight AI

    @property
    def assistant_message_id(self) -> int:
        assert self.caller.message_id is not None
        return self.caller.message_id

    @property
    def conversation_id(self) -> int:
        assert self.caller.conversation_id is not None
        return self.caller.conversation_id


def replay(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The stored turns as the next request sends them. A mid-conversation system message must be followed by an
    assistant turn (or be last); one left behind by an answer that failed before the model replied is dropped."""
    out: list[dict[str, Any]] = []
    for index, turn in enumerate(turns):
        following = turns[index + 1] if index + 1 < len(turns) else None
        if turn.get("role") == "system" and following is not None and following.get("role") != "assistant":
            continue
        out.append(turn)
    return out


def summary_of(steps: list[dict[str, Any]]) -> dict[str, int] | None:
    """How I got this counts (4.10): queries = data-reading steps, rows = their rows, sources = distinct sources."""
    queries = [s for s in steps if s.get("tool") in QUERY_TOOLS]
    if not queries:
        return None
    return {
        "queries": len(queries),
        "rows": sum(int(s.get("row_count") or 0) for s in queries),
        "sources": len({(s.get("source_type"), s.get("source_id"), s.get("source_name")) for s in queries}),
    }


def public_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Steps as the browser gets them: no database ids, no security hashes."""
    return [{k: v for k, v in s.items() if k not in ("fingerprint", "source_id")} for s in steps]


def cut_title(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= TITLE_LENGTH else text[: TITLE_LENGTH - 3].rstrip() + "..."


def _not_run(tool_use_id: str, message: str) -> dict[str, Any]:
    return {
        "type": "tool_result",
        "tool_use_id": tool_use_id,
        "content": to_json({"error": "not_run", "message": message}),
        "is_error": True,
    }


def _offered_specs(caller: Caller, groups: list[str]) -> list[ToolSpec]:
    """The tools this member may be offered now, in the conversation's groups (runs in a worker thread)."""
    with org_session(caller.organization_id) as db:
        auth, _ = build_auth(db, caller)
        if auth is None:
            return []
        db.info["auth"] = auth
        offer = offer_context(db, auth, caller.through, caller.conversation_id)
        return registry.offerable(offer, registry.insight_groups(groups))


def _tool_groups(caller: Caller) -> list[str]:
    with org_session(caller.organization_id) as db:
        conv = db.get(AiConversation, caller.conversation_id)
        return list(conv.tool_groups or []) if conv is not None else []


class Answer:
    """One answer being written: the turns it adds, what it shows, and what it costs."""

    def __init__(self, job: AnswerJob, sink: Sink) -> None:
        self.job = job
        self.sink = sink
        self.limits = job.limits
        self.added: list[dict[str, Any]] = []
        self.text = ""
        self.blocks: list[dict[str, Any]] = []
        self.steps: list[dict[str, Any]] = []
        self.fingerprints: dict[str, str] = {}
        self.usage = Usage()
        self.model_calls = 0
        self.tool_calls = 0
        self.unfiltered = False
        self.out_of_steps = False
        self.must_finish = False
        self.status = "complete"
        self.error: ModelError | None = None
        self.specs: list[ToolSpec] = []
        self.tools: list[dict[str, Any]] = []
        self.pending_results: dict[str, dict[str, Any]] = {}  # this turn's finished results, by tool_use id
        self.waiting_for: str | None = None  # the ask_user call waiting for the member
        self.title: str | None = None
        self.started = time.monotonic()
        self._last_stop_check = 0.0

    # --- Tools offered ---

    async def load_tools(self) -> None:
        """The tools offered now: the starting groups plus what request_tools added to the conversation."""
        groups = await asyncio.to_thread(_tool_groups, self.job.caller)
        self.specs = await asyncio.to_thread(_offered_specs, self.job.caller, groups)
        self.tools = prompt.tool_definitions(self.specs)

    @property
    def offered_names(self) -> set[str]:
        return {s.name for s in self.specs}

    def messages(self) -> list[dict[str, Any]]:
        return replay(self.job.history + self.added)

    # --- Stop ---

    async def check_stop(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_stop_check < STOP_POLL_S:
            return
        self._last_stop_check = now
        if await self.sink.stopped():
            raise Stopped

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        await self.sink.emit(event, data)

    # --- Model calls ---

    async def call(
        self,
        *,
        tool_choice: dict[str, Any] | None = None,
        output_schema: dict[str, Any] | None = None,
        stream_text: bool = True,
    ) -> FinalTurn:
        """One step: a model call, streamed. The returned turn is already added to the history."""
        retries = 0
        while True:
            await self.check_stop(force=True)
            params = prompt.request_params(
                self.job.model.model,
                self.job.system,
                self.tools,
                self.messages(),
                tool_choice=tool_choice,
                output_schema=output_schema,
            )
            self.model_calls += 1
            try:
                turn = await self._stream(params, stream_text)
            except MalformedToolInput:
                retries += 1
                if retries > MAX_JSON_RETRIES or self.model_calls >= self.limits.max_model_calls:
                    raise ModelError(
                        model_base.BAD_REQUEST, "The model sent tool input that isn't valid JSON."
                    ) from None
                continue
            self.usage.add(turn.usage)
            self.added.append({"role": "assistant", "content": turn.content})
            return turn

    async def _stream(self, params: dict[str, Any], stream_text: bool) -> FinalTurn:
        gap = bool(self.text) and stream_text
        final: FinalTurn | None = None
        events = self.job.model.stream(params)
        try:
            async for event in events:
                if isinstance(event, TextDelta):
                    if stream_text and event.text:
                        delta = event.text
                        if gap:
                            delta, gap = ("" if self.text.endswith("\n\n") else "\n\n") + delta, False
                        self.text += delta
                        await self.emit("text", {"delta": delta})
                else:
                    final = event
                await self.check_stop()
        finally:
            await events.aclose()
        if final is None:
            raise ModelError(model_base.UNAVAILABLE, "The provider ended the stream without a message.")
        return final

    # --- Tool calls ---

    async def run_tools(self, uses: list[dict[str, Any]]) -> None:
        """Run one turn's tool calls; reads in parallel, writes one at a time in order."""
        self.pending_results = {}
        reads: list[dict[str, Any]] = []
        asking = False
        for use in uses:
            name = str(use.get("name"))
            spec = registry.get(name)
            if self.tool_calls >= self.limits.max_tool_calls:
                self.pending_results[use["id"]] = _not_run(use["id"], NOT_RUN_LIMIT)
                continue
            if name == "ask_user":
                if asking:  # one question card per answer
                    self.pending_results[use["id"]] = _not_run(use["id"], ONE_QUESTION)
                    continue
                asking = True
            self.tool_calls += 1
            if spec is not None and spec.risk == "read":
                reads.append(use)
                continue
            await self._run_reads(reads)
            reads = []
            await self.check_stop(force=True)
            await self._run_one(use)
        await self._run_reads(reads)

    async def _run_reads(self, uses: list[dict[str, Any]]) -> None:
        if uses:
            await self.check_stop(force=True)
            await asyncio.gather(*(self._run_one(u) for u in uses))

    async def _run_one(self, use: dict[str, Any]) -> ToolOutcome:
        name = str(use.get("name"))
        spec = registry.get(name)
        label = spec.step_label if spec is not None else "Looking it up"
        step = {"id": use["id"], "tool": name, "label": label}
        if label:
            await self.emit("step", {**step, "status": "running"})
        outcome = await self._in_thread(
            run_tool,
            self.job.caller,
            name,
            use.get("input") if use.get("input") is not None else {},
            tool_use_id=use["id"],
            offered=self.offered_names,
        )
        if label:
            await self.emit("step", {**step, "status": "error" if outcome.is_error else "done"})
        await self._take(spec, use, outcome)
        return outcome

    async def _in_thread(self, fn: Callable[..., ToolOutcome], *args: Any, **kwargs: Any) -> ToolOutcome:
        """A tool call in a worker thread, watching for Stop meanwhile (a call that already started finishes in the
        background; its result is not used)."""
        task: asyncio.Future[ToolOutcome] = asyncio.ensure_future(asyncio.to_thread(fn, *args, **kwargs))
        while True:
            done, _ = await asyncio.wait({task}, timeout=STOP_POLL_S)
            if done:
                return task.result()
            await self.check_stop(force=True)

    async def _take(self, spec: ToolSpec | None, use: dict[str, Any], outcome: ToolOutcome) -> None:
        result = outcome.result
        for block in outcome.blocks:
            self.blocks.append(block)
            await self.emit("block", block)
        if spec is not None and spec.risk != "read" and outcome.outcome == "refused":
            reason = _reason(outcome.content)
            block = {"type": "refused", "tool": spec.name, "reason": reason}
            self.blocks.append(block)
            await self.emit("block", block)
        if result is not None:
            for found in result.steps:
                self.steps.append(found)
                if found.get("fingerprint") and found.get("source_type"):
                    self.fingerprints[f"{found['source_type']}:{found.get('source_id')}"] = str(found["fingerprint"])
                if found.get("unfiltered"):
                    self.unfiltered = True
            if result.unfiltered:
                self.unfiltered = True
            if result.ends_turn and outcome.outcome == "ok":
                self.waiting_for = use["id"]
                return  # its result is the member's reply
        self.pending_results[use["id"]] = outcome.tool_result_block()

    def close_turn(self, uses: list[dict[str, Any]], missing: str) -> None:
        """Add the user turn answering every tool call of the last turn: the results we have, then "not run"."""
        content = []
        for use in uses:
            if use["id"] == self.waiting_for:
                continue
            content.append(self.pending_results.get(use["id"]) or _not_run(use["id"], missing))
        self.pending_results = {}
        if content:
            self.added.append({"role": "user", "content": content})

    def note(self, *texts: str) -> None:
        """A mid-conversation system message after the user turn just added; when the step or tool limit is
        reached, the next call is the last one (tool_choice none) and says so."""
        parts = list(texts)
        if self.model_calls >= self.limits.max_model_calls - 1 or self.tool_calls >= self.limits.max_tool_calls:
            self.must_finish = True
            self.out_of_steps = True
            parts.append(STEPS_NOTE)
        if parts:
            self.added.append(prompt.system_note("\n".join(parts)))

    def last_uses(self) -> list[dict[str, Any]]:
        if self.added and self.added[-1].get("role") == "assistant":
            content = self.added[-1].get("content") or []
            return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
        return []


def _reason(content: str) -> str:
    try:
        found = json.loads(content)
    except ValueError:
        return content
    if isinstance(found, dict) and isinstance(found.get("message"), str):
        return str(found["message"])
    return content


NONE_CHOICE = {"type": "none"}


async def explore(answer: Answer) -> None:
    """The Explore loop (4.2). Model calls already made (Plan first) count towards the limit."""
    while answer.model_calls < answer.limits.max_model_calls:
        turn = await answer.call(tool_choice=NONE_CHOICE if answer.must_finish else None)
        uses = turn.tool_uses
        if turn.stop_reason == "refusal":
            answer.close_turn(uses, NOT_RUN_ENDED)
            raise ModelError(model_base.REFUSED)
        if turn.stop_reason == "pause_turn":
            continue
        if turn.stop_reason == "max_tokens" and uses:
            answer.close_turn(uses, NOT_RUN_CUT_OFF)
            answer.note(CUT_OFF_NOTE)
            continue
        if turn.stop_reason == "tool_use" and uses and not answer.must_finish:
            await answer.run_tools(uses)
            answer.close_turn(uses, NOT_RUN_ENDED)
            if answer.waiting_for is not None:
                answer.status = "awaiting_user"
                return
            if any(u.get("name") == "request_tools" for u in uses):
                await answer.load_tools()  # the next call offers the added groups
            answer.note()
            continue
        if uses:
            answer.close_turn(uses, NOT_RUN_ENDED)
        return


# --- Running one answer from start to end --------------------------------------------------------------------


async def run_answer(job: AnswerJob, sink: Sink, on_saved: Callable[[], Awaitable[None]] | None = None) -> Answer:
    """Write one answer: the mode's loop under the time limit, then save, then the closing events. `on_saved` runs
    after the save and before the last event (the asking endpoint releases the conversation lock there)."""
    answer = Answer(job, sink)
    try:
        async with asyncio.timeout(job.limits.time_limit_s):
            await answer.load_tools()
            if job.answer_mode == "plan_first":
                from app.ai import plan_first

                await plan_first.run(answer)
            else:
                await explore(answer)
        if answer.out_of_steps and answer.status == "complete":
            answer.status = "out_of_steps"
    except Stopped:
        answer.status = "stopped"
    except TimeoutError:
        answer.status, answer.error = "error", ModelError(model_base.TIMEOUT)
    except ModelError as exc:
        answer.status, answer.error = "error", exc
    except Exception:
        log.exception("ai.answer_failed", message_id=job.assistant_message_id)
        answer.status, answer.error = "error", ModelError(model_base.UNAVAILABLE)
    uses = answer.last_uses()
    if uses and answer.status != "awaiting_user":
        answer.close_turn(uses, NOT_RUN_ENDED)  # keep the stored history valid
    try:
        answer.title = await asyncio.to_thread(save, answer)
    except Exception:
        log.exception("ai.answer_save_failed", message_id=job.assistant_message_id)
    if on_saved is not None:
        await on_saved()
    await _closing_events(answer)
    return answer


async def _closing_events(answer: Answer) -> None:
    summary = summary_of(answer.steps)
    # Phase 13: passages from search_documents are sources too, with no query to count (plan 13 3.12).
    if summary is not None or any(s.get("passages") for s in answer.steps):
        await answer.emit("sources", {"summary": summary, "steps": public_steps(answer.steps)})
    await answer.emit(
        "usage",
        {
            "tokens": answer.usage.total,
            "cached_tokens": answer.usage.cache_read_tokens,
            "model_calls": answer.model_calls,
        },
    )
    if answer.title is not None:
        await answer.emit("title", {"title": answer.title})
    if answer.status == "error":
        error = answer.error or ModelError(model_base.UNAVAILABLE)
        detail = error.detail if answer.job.show_detail else None
        await answer.emit("error", {"code": error.code, "message": error.message, "detail": detail})
    else:
        await answer.emit("done", {"status": answer.status})


def save(answer: Answer) -> str | None:
    """Store the answer on its message and the conversation's totals. Returns the new title on the first answer."""
    job = answer.job
    with org_session(job.caller.organization_id) as db:
        message = db.get(AiMessage, job.assistant_message_id)
        conv = db.get(AiConversation, job.conversation_id)
        if message is None or conv is None:
            return None  # deleted while it ran
        message.content = answer.text
        message.blocks = answer.blocks
        message.steps = answer.steps
        message.provider_content = answer.added
        message.status = answer.status
        message.error_code = answer.error.code if answer.error else None
        message.error_message = answer.error.detail if answer.error else None
        message.unfiltered = answer.unfiltered
        message.out_of_steps = answer.out_of_steps
        message.provider = job.model.provider
        message.model = job.model.model
        message.answer_mode = job.answer_mode
        message.input_tokens = answer.usage.input_tokens
        message.output_tokens = answer.usage.output_tokens
        message.cache_read_tokens = answer.usage.cache_read_tokens
        message.cache_write_tokens = answer.usage.cache_write_tokens
        message.model_calls = answer.model_calls
        message.tool_calls = answer.tool_calls
        message.source_fingerprints = answer.fingerprints
        message.duration_ms = int((time.monotonic() - answer.started) * 1000)
        message.completed_at = clock.now()
        conv.total_tokens = int(conv.total_tokens or 0) + answer.usage.total
        conv.last_message_at = clock.now()
        title = None
        if not conv.title_locked and conv.title == DEFAULT_TITLE and answer.status != "error":
            first = db.scalar(
                select(AiMessage.content)
                .where(AiMessage.conversation_id == conv.id, AiMessage.role == "user")
                .order_by(AiMessage.id)
                .limit(1)
            )
            if first:
                title = conv.title = cut_title(first)
        db.commit()
        return title
