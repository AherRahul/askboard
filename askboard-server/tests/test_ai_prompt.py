"""The prompt and its caching layout (plan 08 section 4.4, tests 7.3 item 3): stable tool order, at most four cache
breakpoints, no date or id in the system blocks, the same snapshot for the same data, and the date on the question.
"""

from __future__ import annotations

import json
import random
import re
from datetime import UTC, datetime
from typing import Any

from app.ai import ai_models, prompt
from app.ai.tools import registry
from app.ai.tools.base import Caller
from app.ai.tools.runner import build_auth, offer_context, org_session
from tests.conftest import Org, signed_in
from tests.test_charts import rows_dataset

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _specs(org: Org) -> list[Any]:
    with org_session(org.id) as db:
        auth, _ = build_auth(db, Caller(organization_id=org.id, user_id=org.admin.id))
        assert auth is not None
        db.info["auth"] = auth
        return registry.offerable(offer_context(db, auth, "insight_ai"), registry.insight_groups([]))


def _knows(org: Org) -> dict[str, Any]:
    with org_session(org.id) as db:
        auth, _ = build_auth(db, Caller(organization_id=org.id, user_id=org.admin.id))
        assert auth is not None
        db.info["auth"] = auth
        return prompt.build_knows(db, auth, None)


def test_tool_definitions_are_stable_and_end_with_the_breakpoint(org_a: Org) -> None:
    specs = _specs(org_a)
    assert len(specs) > 3
    shuffled = list(specs)
    random.Random(7).shuffle(shuffled)
    first, second = prompt.tool_definitions(specs), prompt.tool_definitions(shuffled)
    assert json.dumps(first) == json.dumps(second)  # same bytes whatever order they came in
    groups = [registry.get(d["name"]).group for d in first]  # type: ignore[union-attr]
    assert groups == sorted(groups, key=registry.GROUPS.index)
    assert [d.get("cache_control") for d in first[:-1]] == [None] * (len(first) - 1)
    assert first[-1]["cache_control"] == {"type": "ephemeral"}
    for definition in first:  # keys sorted at every level
        keys = [k for k in definition if k != "cache_control"]  # the breakpoint is added last
        assert keys == sorted(keys)
        assert list(definition["input_schema"]) == sorted(definition["input_schema"])


def test_a_request_uses_at_most_four_breakpoints(org_a: Org) -> None:
    tools = prompt.tool_definitions(_specs(org_a))
    system = prompt.system_blocks("The workspace knows things.")
    messages = [
        {"role": "user", "content": [prompt.question_block("How many orders?", "UTC")]},
        {"role": "assistant", "content": [{"type": "text", "text": "26."}]},
        {"role": "user", "content": [prompt.question_block("And by region?", "UTC")]},
    ]
    params = prompt.request_params("claude-sonnet-5-5", system, tools, messages)
    assert prompt.breakpoints(params) == 4 <= prompt.MAX_BREAKPOINTS
    assert params["cache_control"] == {"type": "ephemeral"}  # automatic caching of the growing history
    assert params["betas"] == [ai_models.FALLBACK_BETA] and params["fallbacks"] == ai_models.FALLBACKS
    assert params["output_config"] == {"effort": ai_models.EFFORT}
    assert params["max_tokens"] == ai_models.MAX_TOKENS
    assert "tool_choice" not in params
    last = prompt.request_params("claude-sonnet-5-5", system, tools, messages, tool_choice={"type": "none"})
    assert last["tool_choice"] == {"type": "none"} and prompt.breakpoints(last) == 4


def test_system_blocks_hold_no_date_or_ids_and_the_snapshot_is_deterministic(org_a: Org) -> None:
    rows_dataset(signed_in(org_a))
    first, second = _knows(org_a), _knows(org_a)
    assert first == second
    assert first["datasets"] == 1
    text = first["text"]
    assert "Demo rows" in text and "ds_" in text
    system = prompt.system_blocks(text)
    joined = "\n".join(b["text"] for b in system)
    assert not DATE.search(joined)
    assert str(org_a.admin.email) not in joined
    assert [b["cache_control"] for b in system] == [{"type": "ephemeral"}] * 2
    assert system[0]["text"] == prompt.INSTRUCTIONS  # the fixed block is the same for every workspace


def test_render_knows_is_deterministic_and_capped() -> None:
    datasets = [
        {
            "name": f"Dataset {i:02d}",
            "code": f"ds_{i}",
            "description": "Orders. " * 30,
            "columns": [
                {"name": f"c{j}", "type": "TEXT", "temporal": False, "label": None, "description": None}
                for j in range(10)
            ],
            "metrics": [],
            "uses": i,
        }
        for i in range(40)
    ]
    prefs = {"timezone": "Asia/Kolkata", "currency": "INR", "locale": "en-IN"}
    one = prompt.render_knows(prefs, [], datasets, [], 1, cap=2000)
    two = prompt.render_knows(prefs, [], list(reversed(datasets)), [], 1, cap=2000)
    assert one == two
    assert len(one.split()) <= 2000
    assert "Dataset 39" in one and "Dataset 00" not in one  # the least used went first


def test_the_date_goes_on_the_question_turn() -> None:
    at = datetime(2026, 12, 21, 20, 0, tzinfo=UTC)
    block = prompt.question_block("Revenue this month?", "Asia/Kolkata", at)
    assert block == {"type": "text", "text": "(Asked on 2026-12-22, Asia/Kolkata.)\n\nRevenue this month?"}
    assert prompt.question_text(block["text"]) == "Revenue this month?"
    assert prompt.date_line("Not/AZone", at) == "(Asked on 2026-12-21, UTC.)"
