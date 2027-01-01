"""Insight AI's semantic tool (plan 08 section 4.6 row 43): `update_dataset_semantics` documents a dataset (its
description, its columns' labels and descriptions, and its metrics) through phase 03's own service functions.

Everything is checked before anything is saved (columns the member can see, metric keys and formulas test-run
by phase 03), because each service call commits on its own. The change is recorded with the touched parts'
state before and after, so undo can put exactly those back (4.9).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.ai import approvals, changes
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult
from app.ai.tools.charts import arguments_of
from app.ai.tools.core import UNKNOWN_COLUMN, column_named, dataset_for, describe, hidden_columns, visible_columns
from app.ai.tools.registry import tool
from app.datasets import formula
from app.datasets import service as datasets

MANAGE = "datasets.manage"


class ColumnText(BaseModel):
    name: str = Field(description="The column's name")
    label: str | None = Field(None, max_length=120)
    description: str | None = Field(None, max_length=1000)


class MetricText(BaseModel):
    name: str = Field(description="The metric's key: lowercase letters, digits and underscores")
    label: str = Field(min_length=1, max_length=120)
    expression: str = Field(min_length=1, max_length=2000, description="A formula such as SUM([revenue])")
    format: str | None = Field(None, max_length=60, description="A number format such as $,.2f")
    description: str | None = Field(None, max_length=1000)


class UpdateSemanticsIn(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...)")
    description: str | None = Field(None, max_length=4000, description="What the dataset holds")
    columns: list[ColumnText] = Field(default_factory=list, max_length=200)
    metrics: list[MetricText] = Field(default_factory=list, max_length=50, description="Added, or changed by key")


@tool(
    "update_dataset_semantics",
    group="semantic",
    description="Document a dataset: set its description, its columns' labels and descriptions, and its metrics "
    "(added or changed by key). Returns the dataset as describe_dataset does.",
    input_model=UpdateSemanticsIn,
    risk="write",
    rights=(MANAGE,),
    step_label="Saving the change",
)
def update_dataset_semantics(ctx: ToolContext, args: UpdateSemanticsIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset, MANAGE)
    columns = visible_columns(ctx, dataset)
    by_name = {c.column_name: c for c in columns}
    named = [(column_named(ctx, dataset, c.name, columns), c) for c in args.columns]
    hidden = {h.lower() for h in hidden_columns(ctx, dataset)}
    existing = {m.metric_name: m for m in datasets.list_metrics(ctx.db, dataset)}
    for metric in args.metrics:
        if not datasets.KEY_RE.match(metric.name):
            raise ToolError("invalid_input", f'"{metric.name}": {datasets.KEY_RULE}', "error")
        used = [n for n in formula.names_used(metric.expression) if n.lower() in hidden]
        if used:
            raise ToolError("unknown_column", UNKNOWN_COLUMN.format(name=used[0]))
        current = existing.get(metric.name)
        if current is None or current.expression != metric.expression.strip():
            datasets.check_metric(ctx.db, dataset, metric.expression)  # phase 03 translates and test-runs it
    if args.description is None and not named and not args.metrics:
        raise ToolError("invalid_input", "Give a description, columns or metrics to change.", "error")

    if approvals.needs_policy_approval(ctx):
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Describe the dataset "{dataset.name}"',
            reasons=[approvals.STRICT_REASON],
            details=[
                {"label": "Dataset", "value": dataset.name},
                {"label": "Changes", "items": [*(c for c, _ in named), *(m.name for m in args.metrics)]},
            ],
        )
    touched_columns = [name for name, _ in named]
    touched_metrics = [m.name for m in args.metrics]
    before = changes.semantics_state(ctx.db, dataset, touched_columns, touched_metrics)
    if args.description is not None:
        datasets.update(ctx.db, dataset, ctx.user_id, ctx.can(datasets.BYPASS), {"description": args.description})
    for name, given in named:
        body: dict[str, Any] = given.model_dump(exclude_unset=True, exclude={"name"})
        if body:
            datasets.update_column(ctx.db, dataset, by_name[name], body)
    for metric in args.metrics:
        fields = {"label": metric.label, "expression": metric.expression, "format_pattern": metric.format,
                  "description": metric.description}  # fmt: skip
        current = existing.get(metric.name)
        if current is None:
            datasets.create_metric(ctx.db, dataset, ctx.user_id, {"metric_name": metric.name, **fields})
        else:
            datasets.update_metric(ctx.db, dataset, current, fields)
    after = changes.semantics_state(ctx.db, dataset, touched_columns, touched_metrics)
    summary = f'Described the dataset "{dataset.name}"'
    change = Change("update", "dataset", dataset.id, dataset.name, summary, before, after, changes.fingerprint(after))
    return ToolResult(content=describe(ctx, dataset), changes=[change], summary=summary[:400])
