"""`lab` inside a Python Lab script (plan 11 section 4.8).

    lab.output("summary", df)   # a table, figure, Plotly chart, text or any JSON-able value, shown under Results
    lab.params                  # the run's parameters (a workflow's Python step passes them; {} in the lab)

The harness (harness.py, next to this file) fills in `params` and the writer before the script starts. This module
runs inside the sandbox only, never in the app.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

MAX_NAME = 100

params: dict[str, Any] = {}

# Set by the harness: writes one output and returns nothing.
_writer: Callable[[str, Any], None] | None = None


class OutputLimitError(Exception):
    """Too many outputs, or too many bytes of them (plan 11 section 4.4, error texts)."""


def output(name: str, value: Any) -> None:
    """Show `value` under Results as `name`. Calling it again with the same name keeps the last value."""
    if not isinstance(name, str):
        raise TypeError("lab.output needs a name: lab.output(\"name\", value).")
    if not 1 <= len(name) <= MAX_NAME:
        raise ValueError(f"An output name is 1 to {MAX_NAME} characters.")
    if _writer is None:
        raise RuntimeError("lab.output only works inside a Python Lab run.")
    _writer(name, value)
