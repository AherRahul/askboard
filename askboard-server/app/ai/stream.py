"""Asking a question and streaming the answer (plan 08 sections 4.11 and 6.4).

`POST /ai/conversations/{id}/messages` checks everything that can fail before the stream starts (answered as the
usual JSON errors), stores the question and an empty `streaming` answer, then starts the answer as an asyncio task
in the API process. The task publishes its events to the Redis stream `ai:msg:{message_id}` (kept 1 hour); the
HTTP response relays that stream, so a reload or a second tab can resume with
`GET /ai/messages/{id}/events?after={event_id}`. A comment line goes out every 15 s so proxies keep the
stream open.

- One answer per conversation at a time: the lock `ai:lock:conv:{id}` (409 `answer_in_progress`).
- 30 questions per member per 10 minutes (429 `ai_question_limit`).
- Stop: `POST /ai/messages/{id}/stop` sets `ai:stop:{id}`; the loop checks it between stream events and tool calls.
- When the last answer is waiting on an `ask_user` card, the next message is the member's reply: it goes back as
  that call's `tool_result` (`{"answer": "..."}`).

Database work runs in worker threads with their own sessions; Redis is the sync client there and `redis.asyncio`
inside the event loop (one client per answer task and per relay, closed when done).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import redis.asyncio as aioredis
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import ai_models, attachments, conversations, loop, prompt
from app.ai import status as ai_status
from app.ai.model import ChatModel
from app.ai.tools.base import Caller, to_json
from app.ai.tools.runner import org_session
from app.config import get_settings
from app.core import clock
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.models import AiMessage

if TYPE_CHECKING:
    from app.api.deps import Auth

log = get_logger("dataviz.ai.stream")

QUESTION_MAX = 4000
RATE_LIMIT = 30
RATE_WINDOW_S = 600
STREAM_TTL_S = 3600
STOP_TTL_S = 600
LOCK_TTL_S = int(ai_models.ANSWER_TIME_LIMIT_S) + 60
HEARTBEAT_S = 15.0
FINAL_EVENTS = frozenset({"done", "error"})

TOO_LONG = "Questions can be up to 4,000 characters."
QUESTION_LIMIT = "You've asked a lot of questions in a short time. Try again in a minute."
NOT_RUNNING = "This answer isn't running."
NOT_WAITING = "This question isn't waiting for an answer anymore."

# Which model answers; tests swap it for a recorded fake.
model_for: Callable[[ai_status.Resolved], ChatModel] = ai_status.chat_model
limits = loop.Limits()

# The answers running in this process, so their tasks aren't garbage-collected mid-answer.
RUNNING: dict[int, asyncio.Task[None]] = {}

_RELEASE = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


class AiAskIn(BaseModel):
    text: str = ""
    attachment_ids: list[int] = Field(default_factory=list)
    reply_to: str | None = None  # the ask_user card being answered (toolu_...)


class AiStopped(BaseModel):
    stopped: bool = True


def stream_key(message_id: int) -> str:
    return f"ai:msg:{message_id}"


def lock_key(conversation_id: int) -> str:
    return f"ai:lock:conv:{conversation_id}"


def stop_key(message_id: int) -> str:
    return f"ai:stop:{message_id}"


# --- The lock, the question limit and Stop (sync Redis) ----------------------------------------------------------


def is_answering(conversation_id: int) -> bool:
    return bool(get_redis().exists(lock_key(conversation_id)))


def take_lock(conversation_id: int, token: str) -> bool:
    return bool(get_redis().set(lock_key(conversation_id), token, nx=True, ex=LOCK_TTL_S))


def release_lock(conversation_id: int, token: str) -> None:
    """Delete the lock only if this answer still holds it."""
    get_redis().eval(_RELEASE, 1, lock_key(conversation_id), token)


def count_question(organization_id: int, user_id: int) -> None:
    """30 questions per member per 10 minutes (429 `ai_question_limit`)."""
    if not get_settings().rate_limits_enabled:
        return
    r = get_redis()
    key = f"ai:rate:{organization_id}:{user_id}"
    count = int(r.incr(key))
    if count == 1:
        r.expire(key, RATE_WINDOW_S)
    if count > RATE_LIMIT:
        wait = max(int(r.ttl(key)), 1)
        raise ApiError(429, "ai_question_limit", QUESTION_LIMIT, {"retry_after": wait}, {"Retry-After": str(wait)})


def request_stop(message_id: int) -> None:
    get_redis().set(stop_key(message_id), "1", ex=STOP_TTL_S)


def publish(message_id: int, event: str, data: dict[str, Any]) -> str:
    """One event from sync code (the `message` event, written before the relay starts)."""
    r = get_redis()
    entry = str(r.xadd(stream_key(message_id), {"event": event, "data": json.dumps(data, default=str)}))
    r.expire(stream_key(message_id), STREAM_TTL_S)
    return entry


def has_events(message_id: int) -> bool:
    return bool(get_redis().exists(stream_key(message_id)))


# --- Preparing an answer (in a worker thread) --------------------------------------------------------------------


@dataclass
class Prepared:
    job: loop.AnswerJob
    conversation_id: int
    user_message_id: int
    assistant_message_id: int
    lock_token: str


def _pending_question(message: AiMessage | None) -> str | None:
    """The ask_user call the last answer is waiting on (its tool_use id), if any."""
    if message is None or message.status != "awaiting_user":
        return None
    for block in reversed(message.blocks or []):
        if isinstance(block, dict) and block.get("type") == "question" and block.get("tool_use_id"):
            return str(block["tool_use_id"])
    return None


def _decision_notes(db: Session, organization_id: int, conversation_id: int, after: Any) -> list[str]:
    """Agent B's approval decisions since the last answer (brief contract 3); none when not built yet."""
    try:
        from app.ai.approvals import (  # type: ignore[import-not-found,unused-ignore]
            decision_notes,
        )
    except ImportError:
        return []
    try:
        return list(decision_notes(db, organization_id, conversation_id, after))
    except Exception:
        log.exception("ai.decision_notes_failed", conversation_id=conversation_id)
        return []


def _reply_turn(awaiting: AiMessage, tool_use_id: str, text: str, files: list[dict[str, Any]]) -> dict[str, Any]:
    """The member's reply to a question card, as the pending call's tool_result. Results of the other calls of that
    turn (kept at the end of the waiting answer, never sent yet) move into the same user turn, since every result
    of a turn must come in the one user message that follows it."""
    content: list[dict[str, Any]] = []
    stored = list(awaiting.provider_content or [])
    if stored and stored[-1].get("role") == "user":
        content.extend(stored.pop().get("content") or [])
        awaiting.provider_content = stored
    content.append({"type": "tool_result", "tool_use_id": tool_use_id, "content": to_json({"answer": text})})
    return {"role": "user", "content": content + files}


def _answer_question_block(awaiting: AiMessage, tool_use_id: str, text: str) -> None:
    blocks = []
    for block in awaiting.blocks or []:
        if isinstance(block, dict) and block.get("type") == "question" and block.get("tool_use_id") == tool_use_id:
            block = {**block, "answer": text}
        blocks.append(block)
    awaiting.blocks = blocks
    awaiting.status = "complete"


def prepare(auth: Auth, conversation_id: int, body: AiAskIn) -> Prepared:
    """Every check that answers before the stream, then the two messages and the job (6.4)."""
    with org_session(auth.org_id) as db:
        db.info["auth"] = auth
        conv = conversations.own(db, auth, conversation_id)
        try:
            resolved = ai_status.resolve(db, auth.org_id)
        except ai_status.NotConfigured as exc:
            detail = exc.detail if auth.can(ai_status.CONFIGURE) else None
            raise ApiError(400, "ai_not_configured", conversations.NOT_CONFIGURED, {"detail": detail}) from None
        text = body.text.strip()
        if not text:
            raise validation_error({"text": REQUIRED})
        if len(text) > QUESTION_MAX:
            raise ApiError(413, "question_too_long", TOO_LONG)
        if len(body.attachment_ids) > attachments.MAX_FILES:
            raise ApiError(422, "too_many_attachments", attachments.TOO_MANY)
        if conv.question_count >= conversations.QUESTION_LIMIT:
            raise ApiError(409, "conversation_full", conversations.CHAT_FULL)
        token = uuid.uuid4().hex
        if not take_lock(conv.id, token):
            raise ApiError(409, "answer_in_progress", conversations.ANSWERING)
        try:
            count_question(auth.org_id, auth.user.id)
            return _store(db, auth, conv.id, body, text, resolved, token)
        except BaseException:
            release_lock(conv.id, token)
            raise


def _store(
    db: Session, auth: Auth, conversation_id: int, body: AiAskIn, text: str, resolved: ai_status.Resolved, token: str
) -> Prepared:
    conv = conversations.own(db, auth, conversation_id)
    files = attachments.for_question(db, auth, conv.id, body.attachment_ids)
    earlier = list(db.scalars(select(AiMessage).where(AiMessage.conversation_id == conv.id).order_by(AiMessage.id)))
    last_answer = next((m for m in reversed(earlier) if m.role == "assistant"), None)
    pending = _pending_question(last_answer)
    if body.reply_to is not None and body.reply_to != pending:
        raise ApiError(400, "not_waiting", NOT_WAITING)
    # Read first: marking expired requests commits, and nothing of this question may be saved before the end.
    after = last_answer.completed_at if last_answer is not None else None
    notes = _decision_notes(db, auth.org_id, conv.id, after)
    file_blocks = attachments.blocks(files)
    if pending is not None and last_answer is not None:
        turn = _reply_turn(last_answer, pending, text, file_blocks)
        _answer_question_block(last_answer, pending, text)
    else:
        timezone = prompt.preferences_of(db, auth.org_id)["timezone"]
        turn = {"role": "user", "content": [*file_blocks, prompt.question_block(text, timezone)]}
    added = [turn]
    if notes:
        added.append(prompt.decision_note(notes))
    now = clock.now()
    question = AiMessage(
        organization_id=auth.org_id,
        conversation_id=conv.id,
        role="user",
        content=text,
        provider_content=added,
        status="complete",
        completed_at=now,
    )
    answer = AiMessage(
        organization_id=auth.org_id,
        conversation_id=conv.id,
        role="assistant",
        status="streaming",
        provider=resolved.provider,
        model=resolved.model,
        answer_mode=resolved.answer_mode,
    )
    db.add_all([question, answer])
    db.flush()
    for row in files:
        row.message_id = question.id
    conv.question_count += 1
    conv.last_message_at = now
    history: list[dict[str, Any]] = []
    for message in earlier:
        history.extend(message.provider_content or [])
    history.extend(added)
    knows_text = str((conv.knows or {}).get("text") or "")
    caller = Caller(
        organization_id=auth.org_id,
        user_id=auth.user.id,
        through="insight_ai",
        session_id=auth.session.id,
        conversation_id=conv.id,
        message_id=answer.id,
        scope_connection_id=conv.scope_connection_id,
    )
    db.commit()
    job = loop.AnswerJob(
        caller=caller,
        user_message_id=question.id,
        model=model_for(resolved),
        answer_mode=resolved.answer_mode if resolved.answer_mode in ("explore", "plan_first") else "explore",
        system=prompt.system_blocks(knows_text),
        history=history,
        limits=limits,
        show_detail=auth.can(ai_status.CONFIGURE),
    )
    publish(answer.id, "message", {"user_message_id": question.id, "assistant_message_id": answer.id})
    return Prepared(job, conv.id, question.id, answer.id, token)


# --- Running it (in the event loop) ------------------------------------------------------------------------------


def _async_client() -> aioredis.Redis:
    """The relay's own connection. Its read timeout must outlast the blocking XREAD between keep-alives: redis-py's
    default of 5 s ended every answer whose model went quiet for longer (a long think before the final text) with a
    TimeoutError, mid-stream, and the page waited on "Stop" for good."""
    return aioredis.Redis.from_url(get_settings().redis_url, decode_responses=True, socket_timeout=HEARTBEAT_S + 10)


class RedisSink:
    """The answer's events go to its Redis stream; Stop is read from `ai:stop:{id}`."""

    def __init__(self, message_id: int) -> None:
        self.message_id = message_id
        self.client = _async_client()
        self._stopped = False

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        key = stream_key(self.message_id)
        async with self.client.pipeline(transaction=False) as pipe:
            pipe.xadd(key, {"event": event, "data": json.dumps(data, default=str)})
            pipe.expire(key, STREAM_TTL_S)
            await pipe.execute()

    async def stopped(self) -> bool:
        if not self._stopped:
            self._stopped = bool(await self.client.exists(stop_key(self.message_id)))
        return self._stopped

    async def close(self) -> None:
        await self.client.aclose()


def launch(prepared: Prepared) -> asyncio.Task[None]:
    """Start the answer as a task of this process's event loop."""
    message_id = prepared.assistant_message_id

    async def release() -> None:
        await asyncio.to_thread(release_lock, prepared.conversation_id, prepared.lock_token)

    async def answer() -> None:
        sink = RedisSink(message_id)
        try:
            await loop.run_answer(prepared.job, sink, on_saved=release)
        finally:
            await sink.close()
            await asyncio.to_thread(release_lock, prepared.conversation_id, prepared.lock_token)

    task = asyncio.create_task(answer())
    RUNNING[message_id] = task
    task.add_done_callback(lambda _: RUNNING.pop(message_id, None))
    return task


def _sse(entry_id: str, event: str, data: str) -> str:
    return f"id: {entry_id}\nevent: {event}\ndata: {data}\n\n"


async def relay(
    message_id: int, conversation_id: int, after: str | None = None, task: asyncio.Task[None] | None = None
) -> AsyncIterator[str]:
    """The answer's events as Server-Sent Events, from just after `after`, until `done` or `error`."""
    client = _async_client()
    last = after or "0-0"
    try:
        while True:
            found: Any = await client.xread({stream_key(message_id): last}, count=100, block=int(HEARTBEAT_S * 1000))
            if not found:
                running = task is not None and not task.done()
                if not running and not await client.exists(lock_key(conversation_id)):
                    return  # nothing more will come (the answer ended without a final event, or long ago)
                yield ": keep-alive\n\n"
                continue
            for _, entries in found:
                for entry_id, fields in entries:
                    last = entry_id
                    event = str(fields.get("event"))
                    yield _sse(entry_id, event, str(fields.get("data")))
                    if event in FINAL_EVENTS:
                        await _finish(task)
                        return
    finally:
        await client.aclose()


async def _finish(task: asyncio.Task[None] | None) -> None:
    """Let the local answer task end (it has saved already) before the response closes."""
    if task is not None and task.get_loop() is asyncio.get_running_loop():
        with contextlib.suppress(TimeoutError, asyncio.CancelledError):
            await asyncio.wait_for(asyncio.shield(task), timeout=5)


def final_events(message: AiMessage) -> str:
    """The closing event of an answer whose stream has expired: resuming it ends straight away."""
    if message.status == "error":
        data = {"code": message.error_code, "message": conversations.INTERRUPTED}
        return _sse("0-1", "error", json.dumps(data))
    return _sse("0-1", "done", json.dumps({"status": message.status}))


# --- The endpoints' parts ----------------------------------------------------------------------------------------


def readable_message(db: Session, auth: Auth, message_id: int, *, mine: bool) -> AiMessage:
    """An assistant message of a conversation the member may read (or must own); 404 otherwise."""
    message = db.get(AiMessage, message_id)
    if message is None or message.role != "assistant":
        raise not_found()
    if mine:
        conversations.own(db, auth, message.conversation_id)
    else:
        conversations.readable(db, auth, message.conversation_id)
    return message


def stop(db: Session, auth: Auth, message_id: int) -> None:
    message = readable_message(db, auth, message_id, mine=True)
    if message.status != "streaming" or not is_answering(message.conversation_id):
        raise ApiError(409, "not_running", NOT_RUNNING)
    request_stop(message.id)
