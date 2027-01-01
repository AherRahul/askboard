"""The one tool registry, used by Insight AI and by the MCP server of phase 09 (plan 08 section 4.5).

A tool module registers its tools with the `tool` decorator:

    class ListDatasetsIn(BaseModel):
        q: str | None = None

    @tool("list_datasets", group="core", rights=("datasets.read",), input_model=ListDatasetsIn,
          description="Datasets the member can use.", step_label="Reading the dataset")
    def list_datasets(ctx: ToolContext, args: ListDatasetsIn) -> ToolResult: ...

Every module in this package (other than base, registry and runner) is imported by `load_tools()`, so adding a
file is all it takes.
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable, Iterable
from typing import Any

from pydantic import BaseModel

from app.ai.tools.base import (
    GROUPS,
    STARTING_GROUPS,
    TOOLSETS,
    Handler,
    OfferContext,
    Risk,
    ToolSpec,
    missing_right_message,
)

TOOLS: dict[str, ToolSpec] = {}

# Phases whose services exist in this build. Schedules and workflows tools came with phase 10; run_python waits
# for phase 11 (7.1: "until phase 10 exists they are not offered").
BUILT_PHASES: frozenset[str] = frozenset({"00", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11"})

# What every tool also needs on each surface (phase 09 adds the per-toolset MCP rights).
SURFACE_RIGHTS: dict[str, tuple[str, ...]] = {"insight_ai": ("insight_ai.use",), "mcp": ("mcp.execute",)}

_NOT_IN_MODULES = {"base", "registry", "runner"}
_loaded = False


def tool(
    name: str,
    *,
    group: str,
    description: str,
    input_model: type[BaseModel],
    risk: Risk = "read",
    rights: tuple[str, ...] = (),
    any_rights: tuple[str, ...] = (),
    toolset: str = "",
    surfaces: Iterable[str] = ("insight_ai", "mcp"),
    step_label: str | None = "Looking it up",
    needs_phase: str | None = None,
    condition: Callable[[OfferContext], str | None] | None = None,
) -> Callable[[Handler], Handler]:
    """Register the decorated function as a tool. `group` is an Insight AI group, or for MCP-only tools any MCP toolset
    (Delete & restore and Workspace admin exist only there)."""
    if group not in TOOLSETS:
        raise ValueError(f"unknown tool group {group!r}")
    if group not in GROUPS and set(surfaces) != {"mcp"}:
        raise ValueError(f"tools of the {group!r} toolset are MCP-only")

    def register(handler: Handler) -> Handler:
        if name in TOOLS:
            raise ValueError(f"tool {name!r} registered twice")
        TOOLS[name] = ToolSpec(
            name=name,
            group=group,
            description=description,
            input_model=input_model,
            handler=handler,
            risk=risk,
            rights=rights,
            any_rights=any_rights,
            toolset=toolset,
            surfaces=frozenset(surfaces),
            step_label=step_label,
            needs_phase=needs_phase,
            condition=condition,
        )
        return handler

    return register


def load_tools() -> dict[str, ToolSpec]:
    """Import every tool module once."""
    global _loaded
    if not _loaded:
        package = importlib.import_module("app.ai.tools")
        for info in pkgutil.iter_modules(package.__path__):
            if info.name not in _NOT_IN_MODULES and not info.name.startswith("_"):
                importlib.import_module(f"app.ai.tools.{info.name}")
        _loaded = True
    return TOOLS


def get(name: str) -> ToolSpec | None:
    return load_tools().get(name)


# --- Offering (4.5) -----------------------------------------------------------------------------------------


def offer_reason(spec: ToolSpec, offer: OfferContext) -> str | None:
    """None when the member may be offered this tool now; otherwise why not, in a sentence.

    Rights already leave out switched-off features (phase 07: a part that is off takes its rights away), so
    holding the rights also means the feature is on.
    """
    if offer.through not in spec.surfaces:
        return "This tool isn't available here."
    if spec.needs_phase is not None and spec.needs_phase not in offer.built_phases:
        return "This tool isn't available yet."
    for right in SURFACE_RIGHTS.get(offer.through, ()) + spec.rights:
        if not offer.auth.can(right):
            return missing_right_message(right)
    if spec.any_rights and not any(offer.auth.can(r) for r in spec.any_rights):
        return missing_right_message(spec.any_rights[0])
    if spec.condition is not None:
        return spec.condition(offer)
    return None


def _order(spec: ToolSpec) -> tuple[int, str]:
    return TOOLSETS.index(spec.group), spec.name


def mcp_order(spec: ToolSpec) -> tuple[int, str]:
    """MCP's tools/list order: by toolset as in plan 09 section 4.2, then by name."""
    return TOOLSETS.index(spec.mcp_toolset), spec.name


def offerable(offer: OfferContext, groups: Iterable[str] | None = None) -> list[ToolSpec]:
    """The tools this member may be offered, in group then name order. `groups` None means every group (the
    `tools` list of GET /ai/status)."""
    wanted = set(groups) if groups is not None else set(GROUPS)
    found = [s for s in load_tools().values() if s.group in wanted and offer_reason(s, offer) is None]
    return sorted(found, key=_order)


def insight_groups(extra: Iterable[str]) -> list[str]:
    """The starting set plus what request_tools added to the conversation."""
    added = set(extra)
    return [g for g in GROUPS if g in STARTING_GROUPS or g in added]


def all_tool_names() -> list[str]:
    """Every tool in the registry, both surfaces, alphabetical (AI Activity's `meta.tools`)."""
    return sorted(load_tools())


# --- Definitions for the Messages API ------------------------------------------------------------------------

_NAME_MAPS = {"properties", "$defs", "definitions", "patternProperties"}


def _clean_schema(node: Any, names: bool = False) -> Any:
    """Pydantic's JSON schema without the generated `title` annotations (tokens the model doesn't need). A property
    that is itself called "title" is kept: inside a `properties` map the keys are names, not annotations."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if not names and key == "title" and isinstance(value, str):
                continue
            out[key] = _clean_schema(value, names=(not names and key in _NAME_MAPS))
        return out
    if isinstance(node, list):
        return [_clean_schema(v) for v in node]
    return node


def input_schema(spec: ToolSpec) -> dict[str, Any]:
    schema = _clean_schema(spec.input_model.model_json_schema())
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    return dict(schema)


def definition(spec: ToolSpec) -> dict[str, Any]:
    """The Messages API tool definition. With eager input streaming the API does not validate the input, so the
    runner validates it against the input model before anything runs."""
    return {
        "name": spec.name,
        "description": spec.description,
        "input_schema": input_schema(spec),
        "eager_input_streaming": True,
    }


def definitions(specs: Iterable[ToolSpec]) -> list[dict[str, Any]]:
    return [definition(s) for s in sorted(specs, key=_order)]
