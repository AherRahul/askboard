"""Stand-ins for the provider (plan 08 section 5.15): nothing here reaches a provider or costs anything.

- `RecordedModel` replays turns a test wrote down (Messages API content blocks and a stop reason), one per model
  call, and keeps a copy of every request it was sent, so a test can check the request byte for byte.
- `ScriptedModel` is what the dev app and the Playwright runs talk to when DV_AI_FAKE_MODEL is on and the
  workspace's Model field is `FAKE_MODEL` ("fake-scripted"). It is deterministic on the question's words and uses
  the real tools through the real runner (find_data or list_datasets, describe_dataset, query_dataset,
  render_chart...), so steps, blocks, How I got this and approvals all come from the real code paths. A tool that
  isn't offered (not built yet, or not allowed) is skipped and the answer is written from what it has. Phrases:

  | The question contains | What happens |
  |---|---|
  | "slow" | a long answer streamed slowly (about 25 s), to try Stop |
  | "which" (as a word) | `ask_user` asks "Which figure should I use?" (Total, Average, Count of rows) first |
  | "chart" | the data answer also draws a chart (`render_chart`) |
  | "dashboard" | `build_dashboard` on the first dataset found: an approval card |
  | "keep going" | it keeps calling tools until the step limit, then answers (the out-of-steps flag) |
  | "refuse" | the model declines (`stop_reason` refusal) |
  | "provider error" / "rate limit" | the provider fails (`provider_unavailable` / `provider_rate_limited`) |
  | anything else | find the data, read the dataset, query it, answer with a Markdown table |

Both report token usage from a simulated prompt cache: the same tools and system prefix (and the conversation so
far) within 5 minutes counts as read from cache, as the real API's caching would.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import re
import time
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from app.ai import ai_models
from app.ai.model import base
from app.ai.model.base import FinalTurn, ModelError, ModelEvent, TextDelta, Usage

THINKING = {"type": "thinking", "thinking": "", "signature": "fake-signature"}

# --- Simulated prompt cache ----------------------------------------------------------------------------------

_CACHE_TTL_S = 300
_cache: dict[str, float] = {}  # prefix hash -> expiry (monotonic seconds)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def simulated_usage(params: dict[str, Any], output_text: str) -> Usage:
    """Usage for one call as if the API cached the tools + system prefix and the conversation so far."""
    now = time.monotonic()
    for key in [k for k, expiry in _cache.items() if expiry < now]:
        del _cache[key]
    head = _canonical([params.get("model"), params.get("tools"), params.get("system")])
    running = hashlib.sha256(head.encode())
    sizes = [len(head)]
    hashes = [running.hexdigest()]
    for message in params.get("messages", []):
        part = _canonical(message)
        running.update(part.encode())
        sizes.append(sizes[-1] + len(part))
        hashes.append(running.hexdigest())
    read = 0
    for size, digest in zip(reversed(sizes), reversed(hashes), strict=True):
        if digest in _cache:
            read = size
            break
    total = sizes[-1]
    # Entries written (or refreshed) by this request: the tools + system breakpoint and the automatic one at the
    # end of the messages.
    _cache[hashes[0]] = _cache[hashes[-1]] = now + _CACHE_TTL_S
    return Usage(
        input_tokens=3,  # the tail after the last breakpoint
        output_tokens=max(1, len(output_text) // 4),
        cache_read_tokens=read // 4,
        cache_write_tokens=(total - read) // 4,
    )


def _chunks(text: str, size: int = 12) -> list[str]:
    """Text in small pieces at word ends, as a stream delivers it."""
    out: list[str] = []
    for piece in re.findall(r"\S+\s*|\s+", text):
        if out and len(out[-1]) < size:
            out[-1] += piece
        else:
            out.append(piece)
    return out


def _tool_id() -> str:
    return "toolu_fake_" + uuid.uuid4().hex[:20]


# --- Recorded turns (unit tests) -----------------------------------------------------------------------------


def text_turn(text: str, stop_reason: str = "end_turn", thinking: bool = True) -> dict[str, Any]:
    content: list[dict[str, Any]] = [dict(THINKING)] if thinking else []
    content.append({"type": "text", "text": text})
    return {"content": content, "stop_reason": stop_reason}


def tool_turn(*calls: tuple[str, dict[str, Any]], text: str = "", stop_reason: str = "tool_use") -> dict[str, Any]:
    content: list[dict[str, Any]] = [dict(THINKING)]
    if text:
        content.append({"type": "text", "text": text})
    for name, tool_input in calls:
        content.append({"type": "tool_use", "id": _tool_id(), "name": name, "input": tool_input})
    return {"content": content, "stop_reason": stop_reason}


class RecordedModel:
    """Replays `turns` in order (a dict from text_turn/tool_turn, or an exception to raise). `delay` waits between
    text pieces, so a test can stop an answer or run out of time mid-stream."""

    provider = "fake"
    model = ai_models.FAKE_MODEL

    def __init__(self, turns: list[dict[str, Any] | Exception], delay: float = 0.0) -> None:
        self.turns = list(turns)
        self.delay = delay
        self.calls: list[dict[str, Any]] = []  # a deep copy of every request

    async def stream(self, params: dict[str, Any]) -> AsyncGenerator[ModelEvent, None]:
        self.calls.append(copy.deepcopy(params))
        if not self.turns:
            raise AssertionError("the recorded model has no more turns")
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        content = copy.deepcopy(turn["content"])
        for block in content:
            if block.get("type") == "text":
                for piece in _chunks(str(block.get("text") or "")):
                    if self.delay:
                        await asyncio.sleep(self.delay)
                    yield TextDelta(piece)
        usage = Usage(**turn["usage"]) if "usage" in turn else simulated_usage(params, _text_of(content))
        yield FinalTurn(content=content, stop_reason=turn["stop_reason"], usage=usage, model=self.model)


def _text_of(content: list[dict[str, Any]]) -> str:
    return "".join(str(b.get("text") or "") for b in content if b.get("type") == "text")


# --- The scripted model (dev app, Playwright) ----------------------------------------------------------------


class _Seen:
    """What happened since the question: each tool call with its parsed result."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], Any, bool]] = []  # name, input, result, is_error
        self.out_of_steps = False

    def did(self, name: str) -> bool:
        return any(c[0] == name for c in self.calls)

    def result(self, name: str) -> tuple[Any, bool] | None:
        for call in reversed(self.calls):
            if call[0] == name:
                return call[2], call[3]
        return None


def _parse(content: Any) -> Any:
    if isinstance(content, list):  # a tool_result may hold text blocks
        content = "".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    try:
        return json.loads(content) if isinstance(content, str) else content
    except ValueError:
        return content


def _question_and_seen(messages: list[dict[str, Any]]) -> tuple[str, _Seen]:
    from app.ai import prompt

    question, start = "", 0
    for index, message in enumerate(messages):
        if message.get("role") != "user" or not isinstance(message.get("content"), list):
            continue
        for block in message["content"]:
            found = prompt.question_text(block.get("text")) if block.get("type") == "text" else None
            if found is not None:
                question, start = found, index
    seen = _Seen()
    pending: dict[str, tuple[str, dict[str, Any]]] = {}
    for message in messages[start + 1 :]:
        content = message.get("content")
        if message.get("role") == "system":
            if isinstance(content, str) and "used all your steps" in content:
                seen.out_of_steps = True
            continue
        if not isinstance(content, list):
            continue
        for block in content:
            if block.get("type") == "tool_use":
                pending[block["id"]] = (block["name"], block.get("input") or {})
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                name, tool_input = pending.pop(block["tool_use_id"])
                seen.calls.append((name, tool_input, _parse(block.get("content")), bool(block.get("is_error"))))
    return question, seen


def _codes(value: Any, prefix: str) -> list[str]:
    """Every code with this prefix in a tool result, in order."""
    found: list[str] = []
    if isinstance(value, str):
        if re.fullmatch(rf"{prefix}_[a-z2-7]+", value):
            found.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            found += _codes(item, prefix)
    elif isinstance(value, list):
        for item in value:
            found += _codes(item, prefix)
    return found


def _named(value: Any, code: str) -> str:
    """The name next to a code in a list result ({"dataset": code, "name": ...})."""
    if isinstance(value, dict):
        if code in value.values() and isinstance(value.get("name"), str):
            return str(value["name"])
        for item in value.values():
            name = _named(item, code)
            if name:
                return name
    elif isinstance(value, list):
        for item in value:
            name = _named(item, code)
            if name:
                return name
    return ""


_TEXT_TYPES = ("str", "text", "char", "object", "string", "category", "enum")
_NUMBER_TYPES = ("int", "float", "double", "decimal", "numeric", "number", "real", "money")


def _columns(described: Any) -> list[dict[str, Any]]:
    if isinstance(described, dict) and isinstance(described.get("columns"), list):
        return [c for c in described["columns"] if isinstance(c, dict) and isinstance(c.get("name"), str)]
    return []


def _pick(described: Any, aggregate: str) -> tuple[str | None, Any, str]:
    """(dimension, metric input, metric label) for a simple "measure by category" query."""
    columns = _columns(described)

    def kind(column: dict[str, Any]) -> str:
        return str(column.get("type") or column.get("data_type") or "").lower()

    def is_id(name: str) -> bool:
        return name.lower() == "id" or name.lower().endswith("_id")

    dims = [
        c["name"]
        for c in columns
        if any(t in kind(c) for t in _TEXT_TYPES) and not c.get("is_temporal") and not is_id(c["name"])
    ]
    nums = [c["name"] for c in columns if any(t in kind(c) for t in _NUMBER_TYPES) and not is_id(c["name"])]
    dim = dims[0] if dims else None
    metrics = described.get("metrics") if isinstance(described, dict) else None
    if aggregate == "sum" and isinstance(metrics, list) and metrics and isinstance(metrics[0], dict):
        name = str(metrics[0].get("name"))
        return dim, name, str(metrics[0].get("label") or name)
    if nums and aggregate != "count":
        return (
            dim,
            {"column": nums[0], "aggregate": aggregate},
            f"{'average' if aggregate == 'avg' else 'total'} {nums[0]}",
        )
    target = dim or (columns[0]["name"] if columns else "id")
    return dim, {"column": target, "aggregate": "count"}, "number of rows"


def _cell(value: Any) -> str:
    if isinstance(value, bool) or value is None:
        return "" if value is None else str(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value).replace("|", "/")


def _table(result: Any, limit: int = 10) -> tuple[str, list[str], list[list[Any]]]:
    """A Markdown table of a query result, with its column names and rows."""
    if not isinstance(result, dict):
        return "", [], []
    names = [str(c.get("name") if isinstance(c, dict) else c) for c in result.get("columns") or []]
    rows: list[list[Any]] = []
    for row in (result.get("rows") or [])[:limit]:
        if isinstance(row, dict):
            names = names or [str(k) for k in row]
            rows.append([row.get(n) for n in names])
        elif isinstance(row, list):
            rows.append(list(row))
    if not names or not rows:
        return "", names, rows
    lines = ["| " + " | ".join(names) + " |", "|" + "|".join("---" for _ in names) + "|"]
    lines += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines), names, rows


def _error_text(result: Any) -> str:
    if isinstance(result, dict) and isinstance(result.get("message"), str):
        return str(result["message"])
    return "the tool didn't work"


SLOW_PARAGRAPH = (
    "This is a long, slow answer so you can try the Stop button. Each line arrives a moment after the last one, "
    "the way a long explanation would. "
)


class ScriptedModel:
    """The deterministic stand-in described in the module docstring."""

    provider = "fake"
    model = ai_models.FAKE_MODEL

    def __init__(self, delay: float = 0.02, slow_delay: float = 0.2) -> None:
        self.delay = delay
        self.slow_delay = slow_delay

    async def stream(self, params: dict[str, Any]) -> AsyncGenerator[ModelEvent, None]:
        content, stop_reason, delay = self._next(params)
        for block in content:
            if block.get("type") == "text":
                for piece in _chunks(str(block["text"])):
                    await asyncio.sleep(delay)
                    yield TextDelta(piece)
        yield FinalTurn(
            content=content,
            stop_reason=stop_reason,
            usage=simulated_usage(params, _text_of(content)),
            model=self.model,
        )

    # --- Deciding the next turn ---

    def _next(self, params: dict[str, Any]) -> tuple[list[dict[str, Any]], str, float]:
        question, seen = _question_and_seen(params.get("messages", []))
        q = question.lower()
        offered = {t.get("name") for t in params.get("tools") or []}
        final_call = (params.get("tool_choice") or {}).get("type") == "none" or seen.out_of_steps

        def say(
            text: str, reason: str = "end_turn", delay: float = self.delay
        ) -> tuple[list[dict[str, Any]], str, float]:
            return [dict(THINKING), {"type": "text", "text": text}], reason, delay

        def call(name: str, tool_input: dict[str, Any]) -> tuple[list[dict[str, Any]], str, float]:
            use = {"type": "tool_use", "id": _tool_id(), "name": name, "input": tool_input}
            return [dict(THINKING), use], "tool_use", self.delay

        if (params.get("output_config") or {}).get("format"):
            # Plan first: this stand-in never plans, so the answer falls back to exploring with the tools.
            return say(json.dumps(EXPLORE_PLAN), delay=0)
        if "provider error" in q:
            raise ModelError(base.UNAVAILABLE, "The fake provider is overloaded.")
        if "rate limit" in q:
            raise ModelError(base.RATE_LIMITED, "The fake provider rate-limited this workspace.")
        if "refuse" in q:
            return say("I can't help with that.", reason="refusal")
        if "slow" in q:
            return say("\n\n".join(f"{i + 1}. {SLOW_PARAGRAPH}" for i in range(12)), delay=self.slow_delay)
        if final_call:
            return say(self._out_of_steps(seen))
        if "keep going" in q:
            name = next((n for n in ("list_datasets", "find_data", "get_chart_catalog") if n in offered), None)
            if name is not None:
                return call(name, {"question": question} if name == "find_data" else {})
            return say("I have no tools to keep going with.")

        aggregate = "sum"
        answer = seen.result("ask_user")
        if re.search(r"\bwhich\b", q) and "ask_user" in offered and answer is None:
            return call(
                "ask_user",
                {"question": "Which figure should I use?", "choices": ["Total", "Average", "Count of rows"]},
            )
        chosen = str(answer[0].get("answer") if answer and isinstance(answer[0], dict) else "")
        if chosen.lower().startswith("average"):
            aggregate = "avg"
        elif chosen.lower().startswith("count"):
            aggregate = "count"

        # Find a dataset: find_data first, then the list.
        if "find_data" in offered and not seen.did("find_data"):
            return call("find_data", {"question": question})
        found = seen.result("find_data")
        listed = seen.result("list_datasets")
        codes = _codes(found[0], "ds") if found else []
        if not codes and "list_datasets" in offered and not seen.did("list_datasets"):
            return call("list_datasets", {})
        codes = codes or (_codes(listed[0], "ds") if listed else [])
        if not codes:
            return say(
                "I couldn't find a dataset you can read that answers this. Ask an admin to share one with you, "
                "or describe your tables in the Data glossary."
            )
        dataset = codes[0]
        name = (_named(found[0], dataset) if found else "") or (_named(listed[0], dataset) if listed else "")
        name = name or dataset

        described = seen.result("describe_dataset")
        if "describe_dataset" in offered and described is None:
            return call("describe_dataset", {"dataset": dataset})
        if described is None or described[1]:
            return say(f"I found the dataset **{name}**, but I couldn't read its columns, so I can't query it yet.")
        dim, metric, label = _pick(described[0], aggregate)
        if "dashboard" in q:
            return self._dashboard(seen, offered, dataset, name, dim, metric, say, call)
        queried = seen.result("query_dataset")
        if "query_dataset" in offered and queried is None:
            query: dict[str, Any] = {"dataset": dataset, "metrics": [metric], "limit": 10}
            if dim:
                query["dimensions"] = [dim]
            return call("query_dataset", query)
        if queried is None:
            return say(f"I found the dataset **{name}**, but querying data isn't available to me here.")
        if queried[1]:
            return say(f"I tried to query **{name}**, but {_error_text(queried[0]).rstrip('.')}.")
        table, names, rows = _table(queried[0])
        results = _codes(queried[0], "res")
        wants_chart = "chart" in q
        if wants_chart and results and "render_chart" in offered and not seen.did("render_chart") and len(names) > 1:
            title = f"{label} by {dim}" if dim else label
            return call(
                "render_chart",
                {"result": results[0], "chart_type": "bar", "x": names[0], "y": [names[-1]], "title": title.title()},
            )
        return say(self._answer(name, label, dim, table, rows, chosen, wants_chart, seen))

    def _dashboard(
        self,
        seen: _Seen,
        offered: set[Any],
        dataset: str,
        name: str,
        dim: str | None,
        metric: Any,
        say: Any,
        call: Any,
    ) -> Any:
        built = seen.result("build_dashboard")
        if "build_dashboard" in offered and built is None:
            # One new Bar tile: the first text column across, the picked figure up (a dataset metric, or a column
            # with its aggregate), in build_dashboard's tile shape.
            if isinstance(metric, dict):
                column = str(metric.get("column"))
                config: dict[str, Any] = {"y": [column], "metricAggregations": {column: metric.get("aggregate")}}
            else:
                config = {"y": [str(metric)]}
            if dim:
                config["x"] = dim
            new_chart = {"dataset": dataset, "chart_type": "bar", "config": config, "title": f"{name} by {dim}"}
            return call("build_dashboard", {"name": f"{name} overview", "tiles": [{"new_chart": new_chart, "w": 12}]})
        if built is None:
            return say("Building boards isn't available to me here, so I couldn't prepare one.")
        if built[1]:
            return say(f"I couldn't prepare the board: {_error_text(built[0]).rstrip('.')}.")
        return say(
            f"I've prepared the board **{name} overview**. Nothing is added yet: it waits for your approval, so "
            "use **Review and approve** on the card when you're ready."
        )

    @staticmethod
    def _answer(
        name: str,
        label: str,
        dim: str | None,
        table: str,
        rows: list[list[Any]],
        chosen: str,
        wants_chart: bool,
        seen: _Seen,
    ) -> str:
        parts = [f"Using **{chosen}** as you asked." if chosen else ""]
        what = f"**{label}** by **{dim}**" if dim else f"**{label}**"
        parts.append(f"Here is {what} from the **{name}** dataset.")
        if table:
            parts.append(table)
        if rows and dim and len(rows[0]) > 1:
            top = max(rows, key=lambda r: r[-1] if isinstance(r[-1], int | float) else float("-inf"))
            parts.append(f"**{_cell(top[0])}** has the highest {label} at {_cell(top[-1])}.")
        if wants_chart and seen.did("render_chart"):
            # The page shows chart cards after the answer's text.
            parts.append("The chart below is drawn from the same rows.")
        return "\n\n".join(p for p in parts if p)

    @staticmethod
    def _out_of_steps(seen: _Seen) -> str:
        tools = sorted({c[0] for c in seen.calls})
        used = ", ".join(tools) if tools else "no tools"
        return (
            f"I ran out of steps before I could finish. So far I used {used}. "
            "I could not check the rest; ask a narrower question and I'll answer it directly."
        )


EXPLORE_PLAN: dict[str, Any] = {
    "kind": "explore",
    "dataset": None,
    "verified_answer": None,
    "metrics": [],
    "dimensions": [],
    "filters": [],
    "time": None,
    "sort": [],
    "limit": 100,
    "chart": None,
}
