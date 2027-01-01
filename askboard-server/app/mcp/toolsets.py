"""The 11 toolsets and 3 access levels AI connections choose from (plan 09 section 4.2).

Keys, titles, defaults and descriptions are what `GET /mcp/overview` sends; the policy page's default toolsets
block shows the same Workspace admin description. Each toolset other than Core comes with a role right of phase
07 ("AI toolset: Charts" and so on); Core comes with Connect AI Clients itself.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.mcp import ALL_SCOPES, ALL_TOOLSETS, DEFAULT_TOOLSETS


@dataclass(frozen=True)
class Toolset:
    key: str
    title: str
    description: str
    right: str  # the role right that grants it (phase 07 4.2)


TOOLSETS: tuple[Toolset, ...] = (
    Toolset(
        "core",
        "Core",
        "Your identity, search, locating data (datasets and source tables), running queries and checking approvals.",
        "mcp.execute",
    ),
    Toolset(
        "charts",
        "Charts",
        "Browse chart types and get suggestions, create and edit charts, and save a table as a dataset.",
        "mcp.toolsets.use_charts",
    ),
    Toolset("dashboards", "Boards", "Create, change and read boards.", "mcp.toolsets.use_dashboards"),
    Toolset(
        "schedules",
        "Schedules",
        "Digests and alerts (sending to anyone but you needs your approval).",
        "mcp.toolsets.use_schedules",
    ),
    Toolset("workflows", "Automations", "Draft, check and run automations.", "mcp.toolsets.use_workflows"),
    Toolset(
        "semantic",
        "Semantic layer",
        "Refresh datasets, manage metrics and describe columns.",
        "mcp.toolsets.use_semantic",
    ),
    Toolset(
        "context", "Data glossary", "Document tables and columns and keep verified queries.", "mcp.toolsets.use_context"
    ),
    Toolset("warehouse", "Warehouse", "List sources and read table structure.", "mcp.toolsets.use_warehouse"),
    Toolset(
        "raw",
        "Raw SQL & Python",
        "Run your own SQL or Python code (needs raw SQL mode and export rights).",
        "mcp.toolsets.use_raw",
    ),
    Toolset(
        "manage",
        "Delete & restore",
        "Remove or bring back charts, boards, schedules and automations (always asks first).",
        "mcp.toolsets.use_manage",
    ),
    Toolset(
        "admin",
        "Workspace admin",
        "Members, roles and access rules, plus the Audit trail (needs admin tools on).",
        "mcp.toolsets.use_admin",
    ),
)
BY_KEY: dict[str, Toolset] = {t.key: t for t in TOOLSETS}
KEYS: tuple[str, ...] = ALL_TOOLSETS
DEFAULTS: tuple[str, ...] = DEFAULT_TOOLSETS
assert tuple(t.key for t in TOOLSETS) == ALL_TOOLSETS


@dataclass(frozen=True)
class Level:
    key: str  # read, write, admin
    scope: str  # aidv:read ... (the OAuth scope)
    title: str
    description: str
    right: str  # the role right that grants it


LEVELS: tuple[Level, ...] = (
    Level("read", "aidv:read", "Read", "See the data, charts and boards you already have access to.", "mcp.execute"),
    Level(
        "write",
        "aidv:write",
        "Write",
        "Make and edit things on your behalf; risky changes wait for your approval.",
        "mcp.scopes.allow_write",
    ),
    Level(
        "admin",
        "aidv:admin",
        "Admin",
        "Work with the workspace admin tools: members, roles and access rules, plus the Audit trail.",
        "mcp.scopes.allow_admin",
    ),
)
LEVEL_BY_KEY: dict[str, Level] = {lv.key: lv for lv in LEVELS}
LEVEL_KEYS: tuple[str, ...] = tuple(lv.key for lv in LEVELS)
SCOPE_OF: dict[str, str] = {lv.key: lv.scope for lv in LEVELS}
LEVEL_OF_SCOPE: dict[str, str] = {lv.scope: lv.key for lv in LEVELS}
assert tuple(lv.scope for lv in LEVELS) == ALL_SCOPES


def title_of(key: str) -> str:
    found = BY_KEY.get(key)
    return found.title if found is not None else key


def ordered(keys: object) -> list[str]:
    """Toolset keys in catalogue order, unknown ones dropped, no duplicates."""
    wanted = set(keys) if isinstance(keys, (list, tuple, set, frozenset)) else set()
    return [k for k in KEYS if k in wanted]


def ordered_levels(keys: object) -> list[str]:
    wanted = set(keys) if isinstance(keys, (list, tuple, set, frozenset)) else set()
    return [k for k in LEVEL_KEYS if k in wanted]


def needed_level(risk: str, toolset: str) -> str:
    """Which access level a tool needs (4.2): every Workspace admin tool needs Admin, even the list tools; Write and
    Asks first tools need Write; Read tools need Read."""
    if toolset == "admin":
        return "admin"
    return "read" if risk == "read" else "write"
