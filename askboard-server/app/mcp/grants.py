"""What an AI connection may do right now (plan 09 section 4.2): only what the workspace policy, the member's
role and the connection's own choices all permit.

Computed on every request and never stored on the connection, so narrowing a layer works at once and widening it
back restores what the connection chose. The functions here are pure (rights come in as a set of codes), so the
table-driven test covers every combination without a database.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any

from app.core.envelope import ApiError
from app.mcp import toolsets
from app.mcp.policy import Policy

NOT_OFFERED = "This tool isn't available to this connection."

# Why a level or toolset can't be chosen (4.2).
ADMIN_TOOLS_OFF = "Turned off by the workspace (admin tools are off)."
POLICY_OFF = "Turned off by the workspace."
ROLE_LACKS = "Your role doesn't include this."
RAW_OFF = "Raw SQL is off for AI clients in this workspace."
NOT_BUILT = "Not available in this workspace."

TOOLSET_RIGHTS: dict[str, str] = {t.key: t.right for t in toolsets.TOOLSETS}
LEVEL_RIGHTS: dict[str, str] = {lv.key: lv.right for lv in toolsets.LEVELS}


@dataclass(frozen=True)
class Grants:
    levels: tuple[str, ...]
    toolsets: tuple[str, ...]

    @property
    def any(self) -> bool:
        return bool(self.levels)


def role_levels(rights: Collection[str]) -> set[str]:
    if "mcp.execute" not in rights:
        return set()
    return {key for key, right in LEVEL_RIGHTS.items() if right in rights}


def role_toolsets(rights: Collection[str]) -> set[str]:
    """Core comes with Connect AI Clients; each other toolset with its own right."""
    if "mcp.execute" not in rights:
        return set()
    return {key for key, right in TOOLSET_RIGHTS.items() if right in rights}


def policy_levels(policy: Policy) -> set[str]:
    levels = set(policy.allowed_levels) | {"read"}
    if not policy.admin_tools_enabled:
        levels.discard("admin")
    return levels


def policy_toolsets(policy: Policy) -> set[str]:
    allowed = set(policy.allowed_toolsets) | {"core"}
    if not policy.admin_tools_enabled:
        allowed.discard("admin")
    if policy.raw_sql_mode != "policy_gated":
        allowed.discard("raw")
    return allowed


def compute(policy: Policy, rights: Collection[str], access: Iterable[str], chosen: Iterable[str]) -> Grants:
    """levels = connection ∩ policy ∩ role; toolsets the same, Core always (if the member may connect at all)."""
    if "mcp.execute" not in rights:
        return Grants((), ())
    levels = set(access) & policy_levels(policy) & role_levels(rights)
    levels.add("read")
    sets = (set(chosen) | {"core"}) & policy_toolsets(policy) & role_toolsets(rights)
    sets.add("core")
    return Grants(tuple(toolsets.ordered_levels(levels)), tuple(toolsets.ordered(sets)))


def tool_blocked(policy: Policy, grants: Grants, name: str, risk: str, toolset: str, surfaces: Collection[str]) -> bool:
    """True when the connection's grants or the policy keep this tool out (before the member's own rights, the
    feature switches and the build, which the phase 08 offering rule checks)."""
    if "mcp" not in surfaces or not grants.any:
        return True
    if toolset not in grants.toolsets:
        return True
    if toolsets.needed_level(risk, toolset) not in grants.levels:
        return True
    return name in policy.disabled_tools


# --- Choices for the key dialog and the consent page -------------------------------------------------------------


def level_reason(policy: Policy, rights: Collection[str], key: str) -> str | None:
    if key == "read":
        return None if "mcp.execute" in rights else ROLE_LACKS
    if key == "admin" and not policy.admin_tools_enabled:
        return ADMIN_TOOLS_OFF
    if key not in policy_levels(policy):
        return POLICY_OFF
    if key not in role_levels(rights):
        return ROLE_LACKS
    return None


def toolset_reason(policy: Policy, rights: Collection[str], key: str, built: Collection[str]) -> str | None:
    if key == "core":
        return None if "mcp.execute" in rights else ROLE_LACKS
    if key == "admin" and not policy.admin_tools_enabled:
        return ADMIN_TOOLS_OFF
    if key not in policy.allowed_toolsets:
        return POLICY_OFF
    if key == "raw" and policy.raw_sql_mode != "policy_gated":
        return RAW_OFF
    if key not in built:
        return NOT_BUILT
    if key not in role_toolsets(rights):
        return ROLE_LACKS
    return None


def built_toolsets() -> set[str]:
    """Toolsets with at least one MCP tool whose services exist in this build (schedules and workflows wait for
    phase 10)."""
    from app.ai.tools import registry

    return {
        spec.mcp_toolset
        for spec in registry.load_tools().values()
        if "mcp" in spec.surfaces and (spec.needs_phase is None or spec.needs_phase in registry.BUILT_PHASES)
    }


def choices(policy: Policy, rights: Collection[str], built: Collection[str] | None = None) -> dict[str, Any]:
    """Every level and toolset with whether the member may pick it and why not, plus the "workspace defaults"
    (Read, Write when allowed, and the default toolsets the member may have)."""
    built = built_toolsets() if built is None else built
    levels = []
    for lv in toolsets.LEVELS:
        reason = level_reason(policy, rights, lv.key)
        levels.append(
            {
                "key": lv.key,
                "title": lv.title,
                "description": lv.description,
                "allowed": reason is None,
                "reason": reason,
            }
        )
    sets = []
    for ts in toolsets.TOOLSETS:
        reason = toolset_reason(policy, rights, ts.key, built)
        sets.append(
            {
                "key": ts.key,
                "title": ts.title,
                "description": ts.description,
                "default": ts.key in policy.default_toolsets,
                "allowed": reason is None,
                "reason": reason,
            }
        )
    default_access = [lv["key"] for lv in levels if lv["allowed"] and lv["key"] in ("read", "write")]
    default_sets = [ts["key"] for ts in sets if ts["allowed"] and (ts["default"] or ts["key"] == "core")]
    return {"levels": levels, "toolsets": sets, "defaults": {"access": default_access, "toolsets": default_sets}}


def check_choice(
    policy: Policy, rights: Collection[str], access: Iterable[str], chosen: Iterable[str], built: Collection[str] | None
) -> tuple[list[str], list[str]]:
    """The access levels and toolsets a new key or app asked for, ordered, with Read and Core added; a 422
    `not_allowed` naming the first one the member may not have."""
    built = built_toolsets() if built is None else built
    wanted_levels = set(access) | {"read"}
    wanted_sets = set(chosen) | {"core"}
    for key in wanted_levels:
        if key not in toolsets.LEVEL_KEYS:
            raise ApiError(422, "validation_error", f"Unknown access level: {key}.", {"fields": {"access": key}})
    for key in wanted_sets:
        if key not in toolsets.KEYS:
            raise ApiError(422, "validation_error", f"Unknown toolset: {key}.", {"fields": {"toolsets": key}})
    for key in toolsets.ordered_levels(wanted_levels):
        reason = level_reason(policy, rights, key)
        if reason is not None:
            raise ApiError(422, "not_allowed", reason, {"field": "access", "key": key})
    for key in toolsets.ordered(wanted_sets):
        reason = toolset_reason(policy, rights, key, built)
        if reason is not None:
            raise ApiError(422, "not_allowed", reason, {"field": "toolsets", "key": key})
    return toolsets.ordered_levels(wanted_levels), toolsets.ordered(wanted_sets)
