"""`find_data` (plan 08 section 4.6 row 13): find where a question's answer lives, across verified answers,
datasets and documented tables. The search itself is `app/ai/search.py`; results are limited to what the
member reaches with `datasets.read` and `databases.read`, and to the chat's database when it is scoped.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.ai import search
from app.ai.tools.base import ToolContext, ToolResult
from app.ai.tools.registry import tool


class FindDataIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000, description="The member's question, in their words.")
    limit: int = Field(
        search.DEFAULT_LIMIT, ge=1, le=search.MAX_LIMIT, description="Most datasets and tables to return."
    )


@tool(
    "find_data",
    group="core",
    input_model=FindDataIn,
    description=(
        "Find data for a question across verified answers, datasets and documented tables. Run a matching "
        "verified answer (query_dataset with verified_answer) rather than writing your own query."
    ),
    step_label="Looking for the right data",
)
def find_data(ctx: ToolContext, args: FindDataIn) -> ToolResult:
    answers, datasets, tables = search.find(ctx.db, ctx.auth, args.question, args.limit, ctx.caller.scope_connection_id)
    content = {
        "verified_answers": [
            {
                "code": ctx.code("verified_answer", answer.id),
                "question": answer.question,
                "applies_to": (
                    ctx.code("dataset", answer.dataset_id)
                    if answer.dataset_id
                    else ctx.code("connection", answer.connection_id or 0)
                ),
                "applies_to_name": target,
                "note": answer.note,
                "score": score,
            }
            for answer, score, target in answers
        ],
        "datasets": [
            {
                "code": ctx.code("dataset", dataset.id),
                "name": dataset.name,
                "description": dataset.description,
                "matched_columns": columns,
                "score": score,
            }
            for dataset, score, columns in datasets
        ],
        "tables": [
            {
                "connection": ctx.code("connection", connection.id),
                "connection_name": connection.name,
                "schema": table.schema_name,
                "table": table.table_name,
                "description": table.description,
                "score": score,
            }
            for table, connection, score in tables
        ],
    }
    return ToolResult(content=content)
