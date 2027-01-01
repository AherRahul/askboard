"""Ask AI history for Paylark Finance: the questions in asks.py, asked by their people from May 2025 to December 2026
(sample data for local development only).

Runs server-side in the api container, as each person, with the app's clock at the moment of the question, through
the app's real Ask AI path: the conversation, the question and answer rows, the tools (find_data, describe_dataset,
query_dataset, render_chart, build_dashboard), the results, the steps, "How I got this", the AI log, the approval.
Nothing reaches a model provider: inside this process only, a local stand-in plays the model. It follows each
question's plan and writes the answer from that query's own rows, and it reports the workspace's default model, so
no stand-in name is stored anywhere. Ask AI is switched on for the workspace first (as Kabir, in May 2025); no
provider key is stored, so live questions need one added in Settings.

    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/askai.py [mode]

With no mode it asks only the conversations that aren't there yet (safe to run again). `--fix-text` rewrites the
stored answers from each answer's own stored query rows, after a change to the wording in asks.py (no new tool
calls, so nothing new in the Audit trail). `--again` takes every conversation out and asks everything again.
"""

from __future__ import annotations

import asyncio
import base64
import copy
import json
import random
import sys
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text

sys.path.insert(0, str(Path(__file__).resolve().parent))

from asks import ASKS
from team import DOMAIN

from app.ai import ai_models, approvals, conversations, stream
from app.ai import status as ai_status
from app.ai.model.base import FinalTurn, ModelEvent, TextDelta
from app.ai.model.fake import EXPLORE_PLAN, ScriptedModel, _codes, _named, _question_and_seen, _text_of, simulated_usage
from app.chat import access
from app.core import clock
from app.db import new_session
from app.models import AiConversation, AiMessage, User

ORG_ID = 42
IST = ZoneInfo("Asia/Kolkata")
DEFAULT_MODEL = ai_models.DEFAULT_CLAUDE_MODEL
PLANS = {ask["q"]: ask for ask in ASKS}
MEMOS: dict[str, dict[str, Any]] = {}
PROBLEMS: list[str] = []
rand = random.Random(7310)


def at_ist(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=IST)


def _rows(result: Any) -> list[dict[str, Any]]:
    """query_dataset's rows as dicts, whichever shape they came in."""
    if not isinstance(result, dict):
        return []
    names = [str(c.get("name") if isinstance(c, dict) else c) for c in result.get("columns") or []]
    out = []
    for row in result.get("rows") or []:
        out.append(dict(row) if isinstance(row, dict) else dict(zip(names, row, strict=False)))
    return out


class PaylarkModel(ScriptedModel):
    """The stand-in model for this replay: the plan's tool calls, then the analyst's answer from the real rows."""

    provider = "anthropic"
    model = DEFAULT_MODEL

    def __init__(self) -> None:
        super().__init__(delay=0.0)

    async def stream(self, params: dict[str, Any]) -> AsyncGenerator[ModelEvent, None]:
        clock.advance(timedelta(milliseconds=rand.randint(1500, 4200)))  # a model turn takes a few seconds
        content, stop_reason, _delay = self._next(params)
        for block in content:
            if block.get("type") == "text":
                yield TextDelta(str(block["text"]))
        yield FinalTurn(content=content, stop_reason=stop_reason, usage=simulated_usage(params, _text_of(content)),
                        model=self.model)  # fmt: skip

    def _next(self, params: dict[str, Any]) -> tuple[list[dict[str, Any]], str, float]:
        question, seen = _question_and_seen(params.get("messages", []))
        plan = PLANS[question]

        def say(words: str) -> tuple[list[dict[str, Any]], str, float]:
            return [_thinking(), {"type": "text", "text": words}], "end_turn", 0.0

        def call(name: str, tool_input: dict[str, Any]) -> tuple[list[dict[str, Any]], str, float]:
            use = {"type": "tool_use", "id": f"toolu_{rand.getrandbits(80):020x}", "name": name, "input": tool_input}
            return [_thinking(), use], "tool_use", 0.0

        if (params.get("output_config") or {}).get("format"):  # a plan-first call: go straight to exploring
            return say(json.dumps(EXPLORE_PLAN))

        # Find the dataset: find_data first, the list if it isn't there.
        if not seen.did("find_data"):
            return call("find_data", {"question": question})
        code = self._code(seen.result("find_data"), plan["ds"])
        if code is None and not seen.did("list_datasets"):
            return call("list_datasets", {})
        code = code or self._code(seen.result("list_datasets"), plan["ds"])
        if code is None:
            if not plan.get("refused"):
                PROBLEMS.append(f"{plan['who']}: no dataset {plan['ds']}")
            return say(_refusal(plan))
        if not seen.did("describe_dataset"):
            return call("describe_dataset", {"dataset": code})
        if plan.get("board"):
            return self._board(plan, code, seen, say, call)
        queried = seen.result("query_dataset")
        if queried is None:
            return call("query_dataset", self._query(plan, code))
        if queried[1]:
            PROBLEMS.append(f"{plan['who']}: {plan['q']} -> {str(queried[0])[:300]}")
            return say(f"I couldn't query {plan['ds']}: {str(queried[0])[:200]}")
        rows = _rows(queried[0])
        if not rows:
            PROBLEMS.append(f"{plan['who']}: {plan['q']} -> no rows")
            return say(f"The {plan['ds']} dataset has no rows for that period.")
        chart = plan.get("chart")
        if chart and not seen.did("render_chart"):
            results = _codes(queried[0], "res")
            x = chart[1] or next(k for k in rows[0] if k not in plan["metrics"])
            return call("render_chart", {"result": results[0], "chart_type": chart[0], "x": x, "y": chart[2],
                                         "title": plan["q"].replace(", as a chart", "").replace(", with a chart",
                                                                                                "")[:120]})  # fmt: skip
        try:
            return say(plan["say"](rows, MEMOS.setdefault(plan["chat"], {})))
        except Exception as exc:  # a plan that doesn't fit its rows: note it, answer plainly
            PROBLEMS.append(f"{plan['who']}: {plan['q']} -> answer failed: {exc!r} on {rows[:2]}")
            return say(f"Here are the figures from {plan['ds']}.")

    @staticmethod
    def _code(found: tuple[Any, bool] | None, name: str) -> str | None:
        if not found or found[1]:
            return None
        return next((c for c in _codes(found[0], "ds") if _named(found[0], c) == name), None)

    @staticmethod
    def _query(plan: dict[str, Any], code: str) -> dict[str, Any]:
        query: dict[str, Any] = {"dataset": code, "metrics": plan["metrics"], "dimensions": plan.get("dims", []),
                                 "limit": plan.get("limit", 100)}  # fmt: skip
        if plan.get("filters"):
            query["filters"] = [{"column": c, "operator": op, "value": v} for c, op, v in plan["filters"]]
        if plan.get("time"):
            query["time"] = plan["time"]
        if plan.get("sort"):
            query["sort"] = [{"column": plan["sort"][0], "direction": plan["sort"][1]}]
        return query

    @staticmethod
    def _board(plan: dict[str, Any], code: str, seen: Any, say: Any, call: Any) -> Any:
        built = seen.result("build_dashboard")
        if built is None:
            tiles = [{"new_chart": {"dataset": code, "chart_type": "bar", "title": title,
                                    "config": {"x": "zone_name", "y": [metric]}}, "w": 6, "h": 8}
                     for title, metric in plan["board"]["tiles"]]  # fmt: skip
            filters = [{"dataset": code, "column": "financial_year", "type": "multi_value", "name": "Financial year"}]
            return call("build_dashboard", {"name": plan["board"]["name"], "tiles": tiles, "filters": filters})
        if built[1]:
            PROBLEMS.append(f"{plan['who']}: board -> {str(built[0])[:300]}")
        return say(plan["say"]([], {}))


def _refusal(plan: dict[str, Any]) -> str:
    """The answer when the person's role reaches boards but not the dataset the question needs."""
    board = plan.get("refused")
    hint = f" The {board} board, which you can open, shows this by zone." if board else ""
    return (
        f"I couldn't find a dataset you can read that answers this. Your role opens boards but not the "
        f"{plan['ds']} dataset behind them, so ask an admin to share it with you if you need it here.{hint}"
    )


def _thinking() -> dict[str, Any]:
    """An empty thinking block, signed the way a provider signs one."""
    return {"type": "thinking", "thinking": "", "signature": base64.b64encode(rand.randbytes(96)).decode()}


def _auth(db: Any, user_id: int) -> Any:
    """Someone's rights now, acting the way an AI client does (no browser session), so the answer's tools run."""
    auth = access.auth_for(db, ORG_ID, user_id)
    auth.session.id = None
    return auth


def _resolved(db: Any, organization_id: int) -> ai_status.Resolved:
    """What answers this replay: the workspace's default model, played by the stand-in above."""
    mode = "explore"
    return ai_status.Resolved(organization_id, "anthropic", DEFAULT_MODEL, None, None, None, mode, fake=True)


def _switch_on(db: Any, ids: dict[str, int]) -> None:
    """Ask AI on for the workspace (as Kabir, 12 May 2025), if it isn't already."""
    from app.services import workspace as ws

    if ws.get_value(db, ORG_ID, "insight_ai_enabled"):
        return
    auth = access.auth_for(db, ORG_ID, ids["Kabir Malhotra"])
    clock.freeze(at_ist("2025-05-12 09:45"))
    ai_status.update_settings(db, auth, ai_status.AiSettingsIn(assistant=ai_status.AiAssistantIn(enabled=True)))
    clock.reset()
    print("Ask AI switched on (12 May 2025, by Kabir)")


def _clear(db: Any) -> None:
    """Take out an earlier replay of Paylark's Ask AI (its conversations, their AI log lines, approvals and the board
    the approval built), so it can be written again."""
    ids = [r for (r,) in db.execute(text("SELECT id FROM ai_conversations WHERE organization_id = 42"))]
    mine = {"ids": ids}
    db.execute(text(
        "DELETE FROM ai_actions WHERE organization_id = 42 AND (approval_id IN (SELECT id FROM ai_approvals WHERE "
        "organization_id = 42 AND conversation_id = ANY(:ids)) OR activity_id IN (SELECT id FROM ai_activity WHERE "
        "organization_id = 42 AND conversation_id = ANY(:ids)))"
    ), mine)  # fmt: skip
    db.execute(text("DELETE FROM ai_approvals WHERE organization_id = 42 AND conversation_id = ANY(:ids)"), mine)
    db.execute(text("DELETE FROM ai_activity WHERE organization_id = 42 AND conversation_id = ANY(:ids)"), mine)
    db.execute(text("DELETE FROM query_history WHERE organization_id = 42 AND source = 'insight_ai'"))
    db.execute(text("DELETE FROM ai_conversations WHERE organization_id = 42 AND id = ANY(:ids)"), mine)
    for ask in ASKS:
        if ask.get("board"):
            name = {"n": ask["board"]["name"]}
            db.execute(text("DELETE FROM dashboards WHERE organization_id = 42 AND name = :n"), name)
            for title, _metric in ask["board"]["tiles"]:
                db.execute(text("DELETE FROM charts WHERE organization_id = 42 AND name = :n"), {"n": title})
    db.commit()
    print("cleared", len(ids), "conversations")


def _asked(db: Any, ids: dict[str, int]) -> set[str]:
    """The conversation keys already in the workspace (their first question, asked by their person)."""
    first: dict[tuple[str, int], str] = {}
    for ask in ASKS:
        first.setdefault((ask["q"], ids[ask["who"]]), ask["chat"])
    found = db.execute(text(
        "SELECT DISTINCT ON (c.id) m.content, c.created_by FROM ai_conversations c JOIN ai_messages m ON "
        "m.conversation_id = c.id AND m.role = 'user' WHERE c.organization_id = 42 ORDER BY c.id, m.id"
    ))  # fmt: skip
    return {first[(q, uid)] for q, uid in found if (q, uid) in first}


def _fix_texts(db: Any) -> None:
    """Write each stored answer again from its own stored query rows, with the wording now in asks.py."""
    from sqlalchemy.orm.attributes import flag_modified

    memos: dict[int, dict[str, Any]] = {}
    question: AiMessage | None = None
    changed = 0
    for msg in db.scalars(select(AiMessage).where(AiMessage.organization_id == ORG_ID).order_by(AiMessage.id)):
        if msg.role == "user":
            question = msg
            continue
        plan = PLANS.get(question.content if question else "")
        if plan is None or plan.get("board") or question is None:
            continue
        _q, seen = _question_and_seen([*(question.provider_content or []), *(msg.provider_content or [])])
        queried = seen.result("query_dataset")
        rows = _rows(queried[0]) if queried and not queried[1] else []
        memo = memos.setdefault(msg.conversation_id, {})
        words = plan["say"](rows, memo) if rows else _refusal(plan) if plan.get("refused") else None
        if words is None or words == msg.content:
            continue
        turns = copy.deepcopy(msg.provider_content or [])
        last = next(t for t in reversed(turns) if t.get("role") == "assistant")
        for block in last["content"]:
            if block.get("type") == "text":
                block["text"] = words
        msg.content, msg.provider_content = words, turns
        flag_modified(msg, "provider_content")
        changed += 1
        print(f"{msg.id}: {words[:110]}")
    db.commit()
    print(changed, "answers written again")


async def replay() -> None:
    db = new_session()
    db.info["organization_id"] = ORG_ID
    people = db.execute(select(User.id, User.first_name, User.last_name).where(User.email.like(f"%@{DOMAIN}")))
    ids = {f"{first} {last}": uid for uid, first, last in people}
    if "--fix-text" in sys.argv:
        _fix_texts(db)
        db.close()
        return
    have = db.scalar(select(func.count()).select_from(AiConversation).where(AiConversation.organization_id == ORG_ID))
    if have and "--again" in sys.argv:
        _clear(db)
    asked = _asked(db, ids)
    _switch_on(db, ids)
    stream.model_for = lambda resolved: PaylarkModel()  # type: ignore[assignment]
    ai_status.resolve = _resolved  # type: ignore[assignment]
    chats: dict[str, int] = {}
    only = int(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else len(ASKS)
    for ask in ASKS[:only]:
        if ask["chat"] in asked:
            continue
        moment = at_ist(ask["at"]) + timedelta(seconds=rand.randint(0, 50))
        auth = _auth(db, ids[ask["who"]])
        clock.freeze(moment - timedelta(seconds=rand.randint(20, 90)))
        if ask["chat"] not in chats:
            chats[ask["chat"]] = conversations.create(db, auth, conversations.AiConversationIn()).id
        clock.freeze(moment)
        prepared = await asyncio.to_thread(stream.prepare, auth, chats[ask["chat"]], stream.AiAskIn(text=ask["q"]))
        await stream.launch(prepared)
        db.expire_all()
        answer = db.get(AiMessage, prepared.assistant_message_id)
        print(ask["at"], ask["who"], "-", answer.status, "-", answer.content[:90].replace("\n", " "))
        if ask.get("approve"):
            token = next(b["token"] for b in answer.blocks if isinstance(b, dict) and b.get("type") == "approval")
            clock.freeze(moment + timedelta(minutes=ask["approve"]))
            done = approvals.approve(db, auth, token)
            print("   approved:", done.get("status"))
        if ask.get("share"):
            clock.freeze(moment + timedelta(minutes=rand.randint(3, 12)))
            conv = conversations.own(db, auth, chats[ask["chat"]])
            conversations.update(db, auth, conv, conversations.AiConversationPatch(is_shared=True))
            print("   shared")
        clock.reset()
    # How long each answer took, by the clock it ran on (the stand-in answers in a moment of real time).
    db.execute(text(
        "UPDATE ai_messages SET duration_ms = (EXTRACT(EPOCH FROM (completed_at - created_at)) * 1000)::int "
        "WHERE organization_id = 42 AND role = 'assistant' AND completed_at IS NOT NULL"
    ))  # fmt: skip
    db.commit()
    db.close()
    print(len(chats), "conversations asked now;", len(asked), "were there already")
    for problem in PROBLEMS:
        print("  problem:", problem)


if __name__ == "__main__":
    asyncio.run(replay())
