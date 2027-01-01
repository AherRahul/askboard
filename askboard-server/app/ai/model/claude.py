"""The Anthropic adapter (plan 08 section 4.2): Claude through the Messages API, streamed.

- One `AsyncAnthropic(api_key=..., max_retries=2)` per workspace and key, kept in this process (5.14: the client
  is not stored in Redis). The SDK already retries what is worth retrying; there is no retry loop here.
- Each call is `client.beta.messages.stream(**params)`: the request body comes whole from `app.ai.prompt`
  (model, max_tokens, system, tools, messages, adaptive thinking, effort, top-level cache_control, the refusal
  fallback beta). Text deltas are forwarded as they arrive, except text the fallback model replays; the complete
  turn comes from `get_final_message()` and is turned into plain dicts with the API's own field names, so it can
  be stored and sent back unchanged.
- Typed SDK errors map to the plan's codes, most specific first.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import anthropic

from app.ai.model import base
from app.ai.model.base import FinalTurn, MalformedToolInput, ModelError, ModelEvent, TextDelta, Usage

_clients: dict[tuple[int, str], anthropic.AsyncAnthropic] = {}


def client_for(organization_id: int, api_key: str, fingerprint: str) -> anthropic.AsyncAnthropic:
    """The workspace's client for this key (a new key means a new client)."""
    key = (organization_id, fingerprint)
    found = _clients.get(key)
    if found is None:
        # A key replaced in Settings leaves its old client behind: drop the workspace's other clients.
        for old in [k for k in _clients if k[0] == organization_id]:
            del _clients[old]
        found = _clients[key] = anthropic.AsyncAnthropic(api_key=api_key, max_retries=2)
    return found


def map_error(exc: Exception) -> ModelError:
    """The plan's code for a typed SDK error (4.2, "Provider errors")."""
    detail = getattr(exc, "message", None) or str(exc)
    if isinstance(exc, anthropic.RateLimitError):
        return ModelError(base.RATE_LIMITED, detail)
    if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return ModelError(base.AUTH, "The provider rejected the API key.")
    if isinstance(exc, anthropic.NotFoundError):
        return ModelError(base.MODEL, "The provider doesn't know this model.")
    if isinstance(exc, anthropic.BadRequestError):
        return ModelError(base.BAD_REQUEST, detail)
    if isinstance(exc, anthropic.APIStatusError):  # 5xx, overloaded, an error event mid-stream
        return ModelError(base.UNAVAILABLE, detail)
    if isinstance(exc, anthropic.APIConnectionError):  # includes timeouts
        return ModelError(base.UNREACHABLE, "The provider couldn't be reached.")
    return ModelError(base.UNAVAILABLE, detail)


def _usage(found: Any) -> Usage:
    return Usage(
        input_tokens=int(getattr(found, "input_tokens", 0) or 0),
        output_tokens=int(getattr(found, "output_tokens", 0) or 0),
        cache_read_tokens=int(getattr(found, "cache_read_input_tokens", 0) or 0),
        cache_write_tokens=int(getattr(found, "cache_creation_input_tokens", 0) or 0),
    )


class ClaudeModel:
    """`ChatModel` for Claude. `workspace_id` is the optional Anthropic workspace of an organization-level key."""

    provider = "anthropic"

    def __init__(self, client: anthropic.AsyncAnthropic, model: str, workspace_id: str | None = None) -> None:
        self.client = client
        self.model = model
        self.workspace_id = workspace_id or None

    async def stream(self, params: dict[str, Any]) -> AsyncGenerator[ModelEvent, None]:
        kwargs = dict(params)
        if self.workspace_id:
            kwargs["workspace_id"] = self.workspace_id
        try:
            async with self.client.beta.messages.stream(**kwargs) as stream:
                async for event in stream:
                    if event.type == "text" and event.text and not event.replayed:
                        yield TextDelta(event.text)
                final = await stream.get_final_message()
        except anthropic.APIError as exc:
            raise map_error(exc) from exc
        except ValueError as exc:
            # Tool input JSON the SDK could not parse at all (eager input streaming): ask for the turn again.
            raise MalformedToolInput(str(exc)) from exc
        yield FinalTurn(
            # to_dict(): the API's field names, only the fields the API sent (parsed_output is left out).
            content=[block.to_dict(mode="json") for block in final.content],
            stop_reason=str(final.stop_reason or "end_turn"),
            usage=_usage(final.usage),
            model=final.model,
        )
