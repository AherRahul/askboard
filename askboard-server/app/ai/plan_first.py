"""Plan first answers (plan 08 section 4.3): "Plan first - far fewer requests".

Call 1 asks the model for a plan as JSON through structured outputs (`output_config.format` with PLAN_SCHEMA).
The server checks the plan and runs it through the same tool runner as Explore (so rights, reach, row and column
rules, AI Activity and How I got this are identical): `find_values` for text filter values, `query_dataset`, and
`render_chart` when the plan asks for a chart. Call 2 gets the results as a user turn and writes the answer,
streamed. Usually 2 model calls.

When the plan's kind is `explore`, the plan doesn't parse, or a check fails, the answer falls back to Explore;
the calls already made count towards the limit.

Call 1 sends the same tools as Explore with `tool_choice: none` rather than no tools, so its request
shares the cached prefix (tools, system) with the fallback and with every later question.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from app.ai import loop, prompt
from app.ai.model import ModelError
from app.ai.model import base as model_base
from app.ai.tools.runner import ToolOutcome

NULL = {"type": "null"}
TEXT = {"type": "string"}
AGGREGATES = ["sum", "avg", "min", "max", "count", "count_distinct"]
GRAINS = ["day", "week", "month", "quarter", "year"]
# How a drawn chart writes its values (render_chart's y_format).
Y_FORMATS = ["number", "compact", "currency", "percent"]
TEXT_OPERATORS = ("=", "in")
MAX_LIMIT = 1000

# Structured outputs: every object closed (additionalProperties false), every property listed in `required`
# (nullable where optional), no numeric or length constraints (not supported).
PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "kind",
        "dataset",
        "verified_answer",
        "metrics",
        "dimensions",
        "filters",
        "time",
        "sort",
        "limit",
        "chart",
    ],
    "properties": {
        "kind": {"type": "string", "enum": ["query", "explore"]},
        "dataset": {"anyOf": [TEXT, NULL]},
        "verified_answer": {"anyOf": [TEXT, NULL]},
        "metrics": {
            "type": "array",
            "items": {
                "anyOf": [
                    TEXT,
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["column", "aggregate"],
                        "properties": {
                            "column": {"anyOf": [TEXT, NULL]},
                            "aggregate": {"type": "string", "enum": AGGREGATES},
                        },
                    },
                ]
            },
        },
        "dimensions": {"type": "array", "items": TEXT},
        "filters": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["column", "operator", "value"],
                "properties": {
                    "column": TEXT,
                    "operator": TEXT,
                    "value": {
                        "anyOf": [
                            TEXT,
                            {"type": "number"},
                            {"type": "boolean"},
                            {"type": "array", "items": {"anyOf": [TEXT, {"type": "number"}]}},
                            NULL,
                        ]
                    },
                },
            },
        },
        "time": {
            "anyOf": [
                {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["column", "grain", "range"],
                    "properties": {
                        "column": TEXT,
                        "grain": {"anyOf": [{"type": "string", "enum": GRAINS}, NULL]},
                        "range": {"anyOf": [TEXT, NULL]},
                    },
                },
                NULL,
            ]
        },
        "sort": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["column", "direction"],
                "properties": {"column": TEXT, "direction": {"type": "string", "enum": ["asc", "desc"]}},
            },
        },
        "limit": {"type": "integer"},
        "chart": {
            "anyOf": [
                {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["chart_type", "x", "y", "title", "y_format"],
                    "properties": {
                        "chart_type": TEXT,
                        "x": {"anyOf": [TEXT, NULL]},
                        "y": {"type": "array", "items": TEXT},
                        "title": {"anyOf": [TEXT, NULL]},
                        # percent for ratios (0.15 is drawn as 15%), as render_chart takes it
                        "y_format": {"anyOf": [{"type": "string", "enum": Y_FORMATS}, NULL]},
                    },
                },
                NULL,
            ]
        },
    },
}

PLAN_ASK = (
    "Plan first: reply with a plan for this question as JSON. Use kind query when one query on one dataset (or a "
    'verified answer) answers it, with a chart only when the member asked for one. Use kind "explore" when it needs '
    "more than one query, other tools, or the member asked to make or change something."
)
RESULTS_INTRO = "The plan ran. Results:"
ANSWER_NOW = "Answer the question from these results."
FALLBACK = "The plan can't be used: {reason} Answer by exploring with the tools instead."


class PlanMetric(BaseModel):
    column: str | None = None
    aggregate: Literal["sum", "avg", "min", "max", "count", "count_distinct"] = "sum"


class PlanFilter(BaseModel):
    column: str
    operator: str = "="
    value: Any = None


class PlanTime(BaseModel):
    column: str
    grain: Literal["day", "week", "month", "quarter", "year"] | None = None
    range: str | None = None


class PlanSort(BaseModel):
    column: str
    direction: Literal["asc", "desc"] = "desc"


class PlanChart(BaseModel):
    chart_type: str
    x: str | None = None
    y: list[str] = []
    title: str | None = None
    y_format: Literal["number", "compact", "currency", "percent"] | None = None


class Plan(BaseModel):
    kind: Literal["query", "explore"]
    dataset: str | None = None
    verified_answer: str | None = None
    metrics: list[str | PlanMetric] = []
    dimensions: list[str] = []
    filters: list[PlanFilter] = []
    time: PlanTime | None = None
    sort: list[PlanSort] = []
    limit: int = 100
    chart: PlanChart | None = None


class PlanRejected(Exception):
    """A check failed; the message is the reason given to the model."""


def parse(text: str) -> Plan:
    try:
        return Plan.model_validate(json.loads(text))
    except (ValueError, ValidationError) as exc:
        raise PlanRejected("the plan isn't valid JSON for the plan schema.") from exc


def query_input(plan: Plan) -> dict[str, Any]:
    """The query_dataset input the plan asks for."""
    if plan.verified_answer:
        return {"verified_answer": plan.verified_answer}
    body: dict[str, Any] = {
        "dataset": plan.dataset,
        "metrics": [m if isinstance(m, str) else m.model_dump(exclude_none=True) for m in plan.metrics],
        "dimensions": plan.dimensions,
        "filters": [f.model_dump() for f in plan.filters],
        "limit": max(1, min(plan.limit, MAX_LIMIT)),
    }
    if plan.time is not None:
        body["time"] = plan.time.model_dump(exclude_none=True)
    if plan.sort:
        body["sort"] = [plan.sort[0].model_dump()]
    return body


def check_shape(plan: Plan) -> None:
    """Checks that need no data: a source, and a chart type that exists."""
    if not plan.dataset and not plan.verified_answer:
        raise PlanRejected("it names no dataset.")
    if plan.dataset and not plan.dataset.startswith("ds_"):
        raise PlanRejected(f'"{plan.dataset}" isn\'t a dataset code.')
    if plan.chart is not None:
        from app.charts import registry as chart_types

        if chart_types.get(plan.chart.chart_type) is None:
            raise PlanRejected(f'"{plan.chart.chart_type}" isn\'t a chart type.')


def _content(outcome: ToolOutcome) -> Any:
    try:
        return json.loads(outcome.content)
    except ValueError:
        return outcome.content


def _failed(outcome: ToolOutcome) -> str:
    found = _content(outcome)
    if isinstance(found, dict) and isinstance(found.get("message"), str):
        return str(found["message"])
    return "a tool call failed."


def _values(found: Any) -> list[str]:
    values = found.get("values") if isinstance(found, dict) else None
    out: list[str] = []
    for item in values or []:
        value = item.get("value") if isinstance(item, dict) else item
        out.append(str(value))
    return out


async def _run(answer: loop.Answer, name: str, tool_input: dict[str, Any]) -> ToolOutcome | None:
    """One tool call of the plan through the loop's runner path (steps, blocks, activity). None when this member
    isn't offered the tool."""
    if name not in answer.offered_names:
        return None
    answer.tool_calls += 1
    use = {"id": f"plan_{answer.tool_calls}", "name": name, "input": tool_input}
    return await answer._run_one(use)


async def check_filters(answer: loop.Answer, plan: Plan) -> None:
    """Text filter values must be real values of their column (find_values), as Explore is told to check."""
    if not plan.dataset:
        return
    for item in plan.filters:
        if item.operator not in TEXT_OPERATORS:
            continue
        wanted = item.value if isinstance(item.value, list) else [item.value]
        for value in wanted:
            if not isinstance(value, str) or not value:
                continue
            outcome = await _run(
                answer, "find_values", {"dataset": plan.dataset, "column": item.column, "search": value, "limit": 50}
            )
            if outcome is None:
                return
            if outcome.is_error:
                raise PlanRejected(_failed(outcome))
            if value not in _values(_content(outcome)):
                raise PlanRejected(f'"{value}" isn\'t a value of {item.column}.')


async def run_plan(answer: loop.Answer, plan: Plan) -> str:
    """Run the checked plan; returns the results text for call 2."""
    check_shape(plan)
    await check_filters(answer, plan)
    outcome = await _run(answer, "query_dataset", query_input(plan))
    if outcome is None:
        raise PlanRejected("query_dataset isn't available to this member.")
    if outcome.is_error or outcome.result is None:
        raise PlanRejected(_failed(outcome))
    parts = [RESULTS_INTRO, outcome.content]
    found = _content(outcome)
    result_code = found.get("result") if isinstance(found, dict) else None
    if plan.chart is not None and isinstance(result_code, str):
        chart_input: dict[str, Any] = {"result": result_code, "chart_type": plan.chart.chart_type}
        if plan.chart.x:
            chart_input["x"] = plan.chart.x
        if plan.chart.y:
            chart_input["y"] = plan.chart.y
        if plan.chart.title:
            chart_input["title"] = plan.chart.title
        if plan.chart.y_format:
            chart_input["y_format"] = plan.chart.y_format
        drawn = await _run(answer, "render_chart", chart_input)
        if drawn is not None:
            parts.append("The chart: " + drawn.content)
    parts.append(ANSWER_NOW)
    return "\n\n".join(parts)


async def run(answer: loop.Answer) -> None:
    """A Plan first answer: plan, check and run, answer; or fall back to Explore."""
    messages = answer.messages()
    if not messages or messages[-1].get("role") != "system":  # never two system messages in a row
        answer.added.append(prompt.system_note(PLAN_ASK))
    turn = await answer.call(tool_choice=loop.NONE_CHOICE, output_schema=PLAN_SCHEMA, stream_text=False)
    if turn.stop_reason == "refusal":
        raise ModelError(model_base.REFUSED)
    try:
        if turn.stop_reason != "end_turn":
            raise PlanRejected("the plan was cut off.")
        plan = parse(turn.text)
        if plan.kind == "explore":
            raise PlanRejected("it asks to explore.")
        results = await run_plan(answer, plan)
    except PlanRejected as exc:
        answer.added.append({"role": "user", "content": [{"type": "text", "text": FALLBACK.format(reason=exc)}]})
        await loop.explore(answer)
        return
    answer.added.append({"role": "user", "content": [{"type": "text", "text": results}]})
    final = await answer.call(tool_choice=loop.NONE_CHOICE)
    if final.stop_reason == "refusal":
        raise ModelError(model_base.REFUSED)
