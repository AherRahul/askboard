"""The `ChatModel` interface the Insight AI loop talks to (plan 08 section 4.2, "Adapters").

A model call takes the exact Messages API request body (built by `app.ai.prompt.request_params`) and yields:

- `TextDelta` events while the answer streams (forwarded to the browser as they arrive), then
- one `FinalTurn`: the complete assistant turn as plain dicts, exactly as the provider returned it (thinking
  blocks included, so it can be stored and replayed unchanged), its stop reason and its token usage.

Failures are typed: `ModelError` carries one of the plan's stream error codes (6.4); `MalformedToolInput` means
the provider sent tool input JSON that could not be parsed at all (eager input streaming), so the turn is asked
for again. v1 ships the Anthropic adapter (`claude.py`); `fake.py` holds the stand-ins for tests and the dev app.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any, Protocol

# Stream error codes (6.4, 6.13) and the texts the chat shows for them (3.15).
RATE_LIMITED = "provider_rate_limited"
AUTH = "provider_auth"
MODEL = "provider_model"
BAD_REQUEST = "provider_bad_request"
UNAVAILABLE = "provider_unavailable"
UNREACHABLE = "provider_unreachable"
REFUSED = "model_refused"
TIMEOUT = "answer_timeout"

MESSAGES = {
    RATE_LIMITED: "The model provider rate-limited this workspace.",
    AUTH: "Something went wrong answering.",
    MODEL: "Something went wrong answering.",
    BAD_REQUEST: "Something went wrong answering.",
    UNAVAILABLE: "Something went wrong answering.",
    UNREACHABLE: "Something went wrong answering.",
    REFUSED: "The assistant declined to answer this question.",
    TIMEOUT: "This answer took too long and was stopped.",
}


class ModelError(Exception):
    """A provider failure, mapped to one of the plan's codes. `detail` is the provider's own reason, shown only to
    members who may configure Insight AI."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.message = MESSAGES.get(code, MESSAGES[UNAVAILABLE])
        self.detail = detail


class MalformedToolInput(Exception):
    """The provider streamed tool input that isn't JSON at all. There is no tool_use id to answer, so the loop
    asks for the same turn again (a bounded number of times)."""


@dataclass
class Usage:
    """Token counts of one model call (4.10)."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens + self.cache_read_tokens + self.cache_write_tokens

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_tokens += other.cache_read_tokens
        self.cache_write_tokens += other.cache_write_tokens


@dataclass
class TextDelta:
    text: str


@dataclass
class FinalTurn:
    """The complete assistant turn. `content` is a list of plain dicts in the provider's own field names."""

    content: list[dict[str, Any]]
    stop_reason: str
    usage: Usage = field(default_factory=Usage)
    model: str | None = None

    @property
    def tool_uses(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]

    @property
    def text(self) -> str:
        return "".join(str(b.get("text") or "") for b in self.content if b.get("type") == "text")


ModelEvent = TextDelta | FinalTurn


class ChatModel(Protocol):
    """One configured model. `stream` yields text deltas, then exactly one FinalTurn, or raises ModelError.

    Closing the iterator early (the member pressed Stop) must close the provider stream."""

    provider: str
    model: str

    def stream(self, params: dict[str, Any]) -> AsyncGenerator[ModelEvent, None]: ...
