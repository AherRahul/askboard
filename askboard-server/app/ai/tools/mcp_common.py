"""Small pieces the MCP-only tools share (plan 09 section 4.4): the "asks first" sentence of their descriptions,
the filter shape AI clients send, and phase 07 refusals turned into one plain sentence.

No tools are registered here.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.ai.tools.base import ToolError
from app.ai.tools.core import Operator
from app.core.envelope import ApiError

# Plan 09 4.4: "Asks first tools add 'Returns an approval link; nothing happens until the member approves.'"
ASKS_FIRST = " Returns an approval link; nothing happens until the member approves."
ASKING = "Asking for your approval"
NO_VALUE_OPERATORS = ("is_null", "is_not_null")


class FilterIn(BaseModel):
    """One filter an AI client puts on a chart or board (`[{column, operator, value}]`, plan 09 4.4.2)."""

    column: str = Field(min_length=1, max_length=200, description="A column name of the item's dataset")
    operator: Operator = "="
    value: Any = Field(
        None,
        description="The value; a list for in, not_in and between; {preset} or {start, end} for date_range; "
        "left out for is_null and is_not_null",
    )

    @model_validator(mode="after")
    def has_value(self) -> FilterIn:
        if self.operator not in NO_VALUE_OPERATORS and self.value in (None, "", []):
            raise ValueError(f"The {self.operator} operator needs a value.")
        return self

    def condition(self, column: str) -> dict[str, Any]:
        """The phase 04 filter item (`app/charts/query.py` `condition`) on the column as the dataset stores it."""
        item: dict[str, Any] = {"column": column, "op": self.operator}
        if self.operator not in NO_VALUE_OPERATORS:
            item["value"] = self.value
        return item


def plain(err: ApiError) -> ToolError:
    """A service refusal as the sentence a client's model can act on: a field error becomes "field: message"
    (phase 07's 400 says only "Check the highlighted fields.")."""
    fields = err.details.get("fields") if err.code == "validation_error" else None
    if isinstance(fields, dict) and fields:
        field, message = next(iter(fields.items()))
        return ToolError("invalid_input", f"{field}: {message}")
    return ToolError(err.code, err.message, "refused" if err.status < 500 else "error")


@contextmanager
def said_plainly() -> Iterator[None]:
    """Run a phase 07 service call; its refusals come back through `plain`."""
    try:
        yield
    except ApiError as err:
        raise plain(err) from err


def people_count(n: int) -> str:
    return "1 person" if n == 1 else f"{n} people"
