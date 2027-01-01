"""The permission catalogue (plan 07 sections 3.7.1, 4.2 and 5.2 to 5.4).

The same in every workspace. Migration 0009 seeds the three catalogue tables from a frozen copy of these
lists, and `tests/test_governance.py` checks the two agree, so a right is added by changing both.

Each right has two spellings:
- the catalogue key (three dotted parts, `dashboards.dashboards.read`), shown in the role editor and used by
  the API's catalogue replies;
- the session code (`dashboards.read`), in `me.permissions` and in every server and web check.
`code_for()` turns either spelling into the code.

Ids are fixed: migration 0009 stores them, so they are never renumbered. Module and submodule ids 7 (charts)
and 8 (dashboards) and right ids 12 to 19 (charts and dashboards) came first; the rest are numbered around them.
"""

# ruff: noqa: E501 - the catalogue is a table: one right per line reads better than wrapped calls
from __future__ import annotations

from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class Module:
    id: int
    key: str
    name: str  # the Features page and /permissions
    description: str  # the Features page (3.19)
    icon: str  # lucide name
    editor_title: str  # the role editor's group title (3.7)
    place: int
    essential: bool  # the whole module is always on


@dataclass(frozen=True)
class Submodule:
    id: int
    module: str
    key: str
    name: str
    description: str  # API text, stored but not shown
    essential: bool
    place: int

    @property
    def place_key(self) -> str:
        """`dashboards.dashboards`: the feature switch's name (5.13)."""
        return f"{self.module}.{self.key}"


@dataclass(frozen=True)
class Permission:
    id: int
    submodule: str  # place_key of its submodule
    action: str
    key: str  # catalogue key
    code: str  # session code
    name: str  # API name ("Read Boards")
    description: str  # API description
    editor_label: str | None = None  # None: "{part} ({action})"
    editor_description: str | None = None  # None: "{action} permission for {part}"
    place: int = 0


MODULES: tuple[Module, ...] = (
    Module(8, "dashboards", "Boards", "Interactive boards that bring charts, KPIs and filters together", "layout-dashboard", "Boards", 1, False),
    Module(7, "charts", "Charts Studio", "Build charts, style them and add calculated fields", "bar-chart-3", "Charts", 2, False),
    Module(6, "datasets", "Datasets & Models", "Reusable datasets with their columns, metrics and certification", "table-2", "Datasets", 3, False),
    Module(5, "databases", "Sources", "Connections to your databases and files, with their credentials and SSL settings", "database", "Sources", 4, False),
    Module(9, "sqllab", "SQL editor", "Write and run SQL, then save the queries you reuse", "terminal", "SQL editor", 5, False),
    Module(13, "python_lab", "Python editor", "Run Python in a sandbox, with scripts, notebooks, environments and the files they produce", "code", "Python editor", 6, False),
    Module(11, "workflows", "Automations", "Design data pipelines on a canvas and run them on a schedule", "workflow", "Automations", 7, False),
    Module(10, "alerts", "Alerts & digests", "Alerts when a number crosses a line, and digests sent on a schedule", "bell", "Alerts & digests", 8, False),
    Module(12, "insight_ai", "Ask AI", "Ask about your data in everyday words; the assistant answers using datasets, SQL and Python", "sparkles", "Ask AI", 9, False),
    Module(15, "chat", "Team chat", "Talk in channels and direct messages, discuss charts in threads, @mention people and share charts with their filters", "messages-square", "Team chat", 10, False),
    Module(14, "mcp", "AI Connectors (MCP)", "Let Claude, ChatGPT, Gemini or a CLI work through the MCP server, never with more rights than the member has", "plug", "AI Connectors", 11, False),
    Module(1, "users", "Team & Members", "Invite people, manage seats and decide who holds which role", "users", "Users", 12, True),
    Module(2, "roles", "Roles & Governance", "Custom roles, the modules each one opens, and access rules", "shield", "Roles", 13, False),
    Module(3, "audit", "Audit trail", "A record of who did what across the workspace, security events included", "scroll-text", "Audit", 14, True),
    Module(4, "settings", "Organization Settings", "SSO, custom domains, email gateways, and branding", "settings", "Settings", 15, True),
)  # fmt: skip

SUBMODULES: tuple[Submodule, ...] = (
    Submodule(8, "dashboards", "dashboards", "Boards", "Interactive boards of charts, KPIs and filters", False, 1),
    Submodule(7, "charts", "charts", "Charts", "Visual charts and graphs", False, 1),
    Submodule(6, "datasets", "datasets", "Datasets", "Relational datasets and schemas", False, 1),
    Submodule(5, "databases", "databases", "Sources", "Sources and their connection credentials", False, 1),
    Submodule(9, "sqllab", "sqllab", "SQL editor", "Write and run SQL against connected databases", False, 1),
    Submodule(10, "sqllab", "saved_queries", "Query library", "Queries saved for later and shared with the team", False, 2),
    Submodule(11, "sqllab", "query_history", "Run history", "Every query run in the workspace", False, 3),
    Submodule(17, "python_lab", "run", "Run & Jobs", "Run Python code and follow its jobs", False, 1),
    Submodule(18, "python_lab", "script", "Scripts & Notebooks", "Python scripts and notebook cells", False, 2),
    Submodule(19, "python_lab", "environment", "Runtime Environments", "Python versions and installed packages", False, 3),
    Submodule(20, "python_lab", "artifact", "Artifacts", "Files and tables a Python job produced", False, 4),
    Submodule(13, "workflows", "workflows", "Automations", "Pipelines that move and shape data on a schedule", False, 1),
    Submodule(12, "alerts", "alerts", "Alerts & digests", "Threshold alerts and scheduled digests", False, 1),
    Submodule(14, "insight_ai", "insight_ai", "Ask AI", "The assistant that answers questions about your data", False, 1),
    Submodule(24, "chat", "chat", "Team chat", "Channels, direct messages and threads on charts", False, 1),
    Submodule(21, "mcp", "mcp", "AI Connectors", "AI clients connected through the MCP server", False, 1),
    Submodule(22, "mcp", "toolsets", "AI Toolsets", "Which groups of tools AI clients may use", False, 2),
    Submodule(23, "mcp", "scopes", "AI Access Levels", "Whether AI clients may change things or use admin tools", False, 3),
    Submodule(1, "users", "members", "Members & Access", "Members, invitations and who holds which role", True, 1),
    Submodule(2, "roles", "roles", "Roles & Permissions", "Custom roles and the rights they give", True, 1),
    Submodule(15, "roles", "key_management", "Encryption keys", "The key that protects stored connection secrets", False, 2),
    Submodule(16, "roles", "security_policies", "Access rules", "Row and column rules on datasets", False, 3),
    Submodule(3, "audit", "audit", "Audit trail", "Who did what in the workspace, and when", True, 1),
    Submodule(4, "settings", "organization", "Organization Profile", "Workspace settings and branding", True, 1),
)  # fmt: skip

_TOOLSET = "Lets this role's AI connections use the {name} toolset: {what}"

PERMISSIONS: tuple[Permission, ...] = (
    # Boards (ids 17 to 19)
    Permission(17, "dashboards.dashboards", "read", "dashboards.dashboards.read", "dashboards.read", "Read Boards", "Open and view boards", place=1),
    Permission(18, "dashboards.dashboards", "manage", "dashboards.dashboards.manage", "dashboards.manage", "Manage Boards", "Create, edit, or delete boards", place=2),
    Permission(19, "dashboards.dashboards", "export_pdf", "dashboards.export.pdf", "dashboards.export.pdf", "Export Board Presentation", "Download a whole board as a PDF report", place=3),
    # Charts (ids 12 to 16)
    Permission(12, "charts.charts", "read", "charts.charts.read", "charts.read", "Read Charts", "Open and view charts", place=1),
    Permission(13, "charts.charts", "manage", "charts.charts.manage", "charts.manage", "Manage Charts", "Create, edit, or delete charts", place=2),
    Permission(14, "charts.charts", "export_visual", "charts.export.visual", "charts.export.visual", "Export Chart Images", "Download a chart as a PNG or SVG image", place=3),
    Permission(15, "charts.charts", "export_data", "charts.export.data", "charts.export.data", "Export Aggregated Chart Data", "Download the summarised data of a chart as CSV, XLSX or JSON", place=4),
    Permission(16, "charts.charts", "export_raw", "charts.export.raw", "charts.export.raw", "Export Raw Chart Rows", "Download the dataset rows behind a chart", place=5),
    # Datasets, Sources
    Permission(10, "datasets.datasets", "read", "datasets.datasets.read", "datasets.read", "Read Datasets", "View datasets, columns and metrics", place=1),
    Permission(11, "datasets.datasets", "manage", "datasets.datasets.manage", "datasets.manage", "Manage Datasets", "Create, edit, or delete datasets", place=2),
    Permission(8, "databases.databases", "read", "databases.databases.read", "databases.read", "Read Sources", "View sources and their connection settings", place=1),
    Permission(9, "databases.databases", "manage", "databases.databases.manage", "databases.manage", "Manage Sources", "Create, edit, or delete sources", place=2),
    # SQL editor
    Permission(20, "sqllab.sqllab", "execute", "sqllab.sqllab.execute", "sqllab.execute", "Run SQL", "Run queries in the SQL editor", place=1),
    Permission(21, "sqllab.saved_queries", "read", "sqllab.saved_queries.read", "saved_queries.read", "Read Query library", "View saved queries", place=2),
    Permission(22, "sqllab.saved_queries", "manage", "sqllab.saved_queries.manage", "saved_queries.manage", "Manage Query library", "Create, edit, or delete saved queries", place=3),
    Permission(23, "sqllab.query_history", "read", "sqllab.query_history.read", "query_history.read", "Read Run history", "View every query run in the workspace", place=4),
    # Python editor (18)
    Permission(35, "python_lab.run", "execute", "python_lab.run.execute", "python_lab.run.execute", "Run Python", "Run Python code", place=1),
    Permission(36, "python_lab.run", "view", "python_lab.run.view", "python_lab.run.view", "View Own Jobs", "View your own Python jobs", place=2),
    Permission(37, "python_lab.run", "view_all", "python_lab.run.view_all", "python_lab.run.view_all", "View All Jobs", "View every member's Python jobs", place=3),
    Permission(38, "python_lab.run", "cancel", "python_lab.run.cancel", "python_lab.run.cancel", "Cancel Jobs", "Stop running Python jobs", place=4),
    Permission(39, "python_lab.run", "delete", "python_lab.run.delete", "python_lab.run.delete", "Delete Jobs", "Delete Python jobs and their logs", place=5),
    Permission(40, "python_lab.script", "view", "python_lab.script.view", "python_lab.script.view", "View Scripts", "View Python scripts and notebooks", place=6),
    Permission(41, "python_lab.script", "create", "python_lab.script.create", "python_lab.script.create", "Create Scripts", "Create Python scripts and notebooks", place=7),
    Permission(42, "python_lab.script", "edit", "python_lab.script.edit", "python_lab.script.edit", "Edit Scripts", "Edit Python scripts and notebooks", place=8),
    Permission(43, "python_lab.script", "delete", "python_lab.script.delete", "python_lab.script.delete", "Delete Scripts", "Delete Python scripts and notebooks", place=9),
    Permission(44, "python_lab.environment", "view", "python_lab.environment.view", "python_lab.environment.view", "View Environments", "View runtime environments", place=10),
    Permission(45, "python_lab.environment", "create", "python_lab.environment.create", "python_lab.environment.create", "Create Environments", "Create runtime environments", place=11),
    Permission(46, "python_lab.environment", "edit", "python_lab.environment.edit", "python_lab.environment.edit", "Edit Environments", "Change runtime environments and their packages", place=12),
    Permission(47, "python_lab.environment", "delete", "python_lab.environment.delete", "python_lab.environment.delete", "Delete Environments", "Delete runtime environments", place=13),
    Permission(48, "python_lab.environment", "set_default", "python_lab.environment.set_default", "python_lab.environment.set_default", "Set Default Environment", "Choose the workspace's default environment", place=14),
    Permission(49, "python_lab.artifact", "view", "python_lab.artifact.view", "python_lab.artifact.view", "View Artifacts", "View files and tables Python jobs produced", place=15),
    Permission(50, "python_lab.artifact", "download", "python_lab.artifact.download", "python_lab.artifact.download", "Download Artifacts", "Download files Python jobs produced", place=16),
    Permission(51, "python_lab.artifact", "save_dataset", "python_lab.artifact.save_dataset", "python_lab.artifact.save_dataset", "Save Artifact as Dataset", "Turn a table a Python job produced into a dataset", place=17),
    Permission(52, "python_lab.artifact", "delete", "python_lab.artifact.delete", "python_lab.artifact.delete", "Delete Artifacts", "Delete files Python jobs produced", place=18),
    # Automations, Alerts & digests, Ask AI
    Permission(26, "workflows.workflows", "read", "workflows.workflows.read", "workflows.read", "Read Automations", "View automations and their runs", place=1),
    Permission(27, "workflows.workflows", "manage", "workflows.workflows.manage", "workflows.manage", "Manage Automations", "Create, edit, run, or delete automations", place=2),
    Permission(24, "alerts.alerts", "read", "alerts.alerts.read", "alerts.read", "Read Alerts & digests", "View alerts and digests", place=1),
    Permission(25, "alerts.alerts", "manage", "alerts.alerts.manage", "alerts.manage", "Manage Alerts & digests", "Create, edit, or delete alerts and digests", place=2),
    Permission(28, "insight_ai.insight_ai", "execute", "insight_ai.insight_ai.execute", "insight_ai.use", "Use Ask AI", "Ask questions about the workspace's data with Ask AI", place=1),
    Permission(29, "insight_ai.insight_ai", "manage", "insight_ai.insight_ai.manage", "insight_ai.configure", "Configure Ask AI", "Set Ask AI's model, key and limits", place=2),
    # Team chat (own labels)
    Permission(67, "chat.chat", "read", "chat.chat.read", "chat.read", "Read Team chat", "Read chat channels", "Read Team chat", "Read public channels and any conversation the member is part of, with its notifications", place=1),
    Permission(68, "chat.chat", "post", "chat.chat.post", "chat.post", "Post in Team chat", "Send chat messages", "Post in Team chat", "Post messages in channels and in direct messages, @mention people and send charts", place=2),
    Permission(69, "chat.chat", "create_channels", "chat.chat.create_channels", "chat.create_channels", "Create Channels", "Create chat channels", "Create Channels", "Create public and private channels", place=3),
    Permission(70, "chat.chat", "mention_all", "chat.chat.mention_all", "chat.mention_all", "Notify Everyone (@all)", "Use @all in channels", "Notify Everyone (@all)", "Notify the whole workspace at once with @all in a public channel", place=4),
    Permission(71, "chat.chat", "manage", "chat.chat.manage", "chat.manage", "Manage Team chat", "Manage chat settings and channels", "Manage Team chat", "Edit chat settings, archive channels and remove messages posted by others", place=5),
    # AI Connectors (own labels)
    Permission(53, "mcp.mcp", "execute", "mcp.mcp.execute", "mcp.execute", "Connect AI Clients", "Connect AI clients through the MCP server", "Connect AI Clients", "Link Claude, ChatGPT, Gemini or a CLI to the MCP server; the client can never do more than this member can", place=1),
    Permission(54, "mcp.mcp", "manage", "mcp.mcp.manage", "mcp.manage", "Manage AI Connectors", "Manage the MCP server and AI connections", "Manage AI Connectors", "Switch the MCP server on or off, choose its policies, and view or cut off any member's AI connections", place=2),
    Permission(55, "mcp.toolsets", "use_charts", "mcp.toolsets.use_charts", "mcp.toolsets.use_charts", "AI toolset: Charts", "Use the Charts toolset", "AI toolset: Charts", _TOOLSET.format(name="Charts", what="browse chart types and suggestions, create and edit charts, save a table as a dataset"), place=3),
    Permission(56, "mcp.toolsets", "use_dashboards", "mcp.toolsets.use_dashboards", "mcp.toolsets.use_dashboards", "AI toolset: Boards", "Use the Boards toolset", "AI toolset: Boards", _TOOLSET.format(name="Boards", what="create, change and read boards"), place=4),
    Permission(57, "mcp.toolsets", "use_schedules", "mcp.toolsets.use_schedules", "mcp.toolsets.use_schedules", "AI toolset: Schedules", "Use the Schedules toolset", "AI toolset: Schedules", _TOOLSET.format(name="Schedules", what="work with digests and alerts"), place=5),
    Permission(58, "mcp.toolsets", "use_workflows", "mcp.toolsets.use_workflows", "mcp.toolsets.use_workflows", "AI toolset: Automations", "Use the Automations toolset", "AI toolset: Automations", _TOOLSET.format(name="Automations", what="draft, check and run automations"), place=6),
    Permission(59, "mcp.toolsets", "use_semantic", "mcp.toolsets.use_semantic", "mcp.toolsets.use_semantic", "AI toolset: Semantic layer", "Use the Semantic layer toolset", "AI toolset: Semantic layer", _TOOLSET.format(name="Semantic layer", what="refresh datasets, manage metrics and describe what columns mean"), place=7),
    Permission(60, "mcp.toolsets", "use_context", "mcp.toolsets.use_context", "mcp.toolsets.use_context", "AI toolset: Data glossary", "Use the Data glossary toolset", "AI toolset: Data glossary", _TOOLSET.format(name="Data glossary", what="document tables and columns, keep verified queries"), place=8),
    Permission(61, "mcp.toolsets", "use_warehouse", "mcp.toolsets.use_warehouse", "mcp.toolsets.use_warehouse", "AI toolset: Warehouse", "Use the Warehouse toolset", "AI toolset: Warehouse", _TOOLSET.format(name="Warehouse", what="list sources and read table structure"), place=9),
    Permission(62, "mcp.toolsets", "use_raw", "mcp.toolsets.use_raw", "mcp.toolsets.use_raw", "AI toolset: Raw SQL & Python", "Use the Raw SQL & Python toolset", "AI toolset: Raw SQL & Python", _TOOLSET.format(name="Raw SQL & Python", what="run your own SQL or Python code, within the limits of the workspace's raw SQL mode and of the member's export rights"), place=10),
    Permission(63, "mcp.toolsets", "use_manage", "mcp.toolsets.use_manage", "mcp.toolsets.use_manage", "AI toolset: Delete & restore", "Use the Delete & restore toolset", "AI toolset: Delete & restore", _TOOLSET.format(name="Delete & restore", what="remove or bring back charts, boards, schedules and automations, with the member approving each one first"), place=11),
    Permission(64, "mcp.toolsets", "use_admin", "mcp.toolsets.use_admin", "mcp.toolsets.use_admin", "AI toolset: Workspace admin", "Use the Workspace admin toolset", "AI toolset: Workspace admin", _TOOLSET.format(name="Workspace admin", what="work with members, roles and access rules, and read the Audit trail, where the workspace has turned admin tools on"), place=12),
    Permission(65, "mcp.scopes", "allow_write", "mcp.scopes.allow_write", "mcp.scopes.allow_write", "AI may change things", "Let AI clients create and change things", "AI may change things", "Lets this role's AI connections create and change things on the member's behalf; risky changes still need the member's approval", place=13),
    Permission(66, "mcp.scopes", "allow_admin", "mcp.scopes.allow_admin", "mcp.scopes.allow_admin", "AI may use admin tools", "Let AI clients use admin tools", "AI may use admin tools", "Lets this role's AI connections use the workspace administration tools, where the workspace has turned admin tools on", place=14),
    # Users, Roles, Audit, Settings
    Permission(1, "users.members", "read", "users.members.read", "members.read", "Read Members", "View members, their roles and invitations", place=1),
    Permission(2, "users.members", "manage", "users.members.manage", "members.manage", "Manage Members", "Add, invite, change or remove members", place=2),
    Permission(3, "roles.roles", "read", "roles.roles.read", "roles.read", "Read Roles", "View roles and their rights", place=1),
    Permission(4, "roles.roles", "manage", "roles.roles.manage", "roles.manage", "Manage Roles", "Create, edit, or delete custom roles", place=2),
    Permission(30, "roles.key_management", "read", "roles.key_management.read", "key_management.read", "Read Encryption keys", "View the encryption key settings", place=3),
    Permission(31, "roles.key_management", "manage", "roles.key_management.manage", "key_management.manage", "Manage Encryption keys", "Change key settings and rotate the key", place=4),
    Permission(32, "roles.security_policies", "read", "roles.security_policies.read", "security_policies.read", "Read Access rules", "View access rules on rows and columns", place=5),
    Permission(33, "roles.security_policies", "manage", "roles.security_policies.manage", "security_policies.manage", "Manage Access rules", "Create, edit, or delete access rules on rows and columns", place=6),
    Permission(34, "roles.security_policies", "bypass", "roles.security_policies.bypass", "security_policies.bypass", "Bypass Row & Column Security for Raw Access", "Query sources in the SQL editor and Python editor even when access rules cover you", place=7),
    Permission(5, "audit.audit", "read", "audit.audit.read", "audit_logs.read", "Read Audit trail", "View the workspace's Audit trail", place=1),
    Permission(6, "settings.organization", "read", "settings.organization.read", "organization.read", "Read Organization Settings", "View workspace settings", place=1),
    Permission(7, "settings.organization", "manage", "settings.organization.manage", "organization.manage", "Manage Organization Settings", "Change workspace settings", place=2),
)  # fmt: skip


# --- Lookups -------------------------------------------------------------------------------------------------


@cache
def _by_code() -> dict[str, Permission]:
    return {p.code: p for p in PERMISSIONS}


@cache
def _by_key() -> dict[str, Permission]:
    return {p.key: p for p in PERMISSIONS}


@cache
def _by_id() -> dict[int, Permission]:
    return {p.id: p for p in PERMISSIONS}


@cache
def submodules_by_place() -> dict[str, Submodule]:
    return {s.place_key: s for s in SUBMODULES}


@cache
def modules_by_key() -> dict[str, Module]:
    return {m.key: m for m in MODULES}


def ordered_modules() -> list[Module]:
    return sorted(MODULES, key=lambda m: m.place)


def submodules_of(module_key: str) -> list[Submodule]:
    return sorted((s for s in SUBMODULES if s.module == module_key), key=lambda s: s.place)


def permissions_of(place_key: str) -> list[Permission]:
    return sorted((p for p in PERMISSIONS if p.submodule == place_key), key=lambda p: p.place)


def code_for(name: str) -> str:
    """The session code for a code or a catalogue key; unknown names come back unchanged (they match nothing)."""
    if name in _by_code():
        return name
    found = _by_key().get(name)
    return found.code if found else name


def by_code(code: str) -> Permission | None:
    return _by_code().get(code_for(code))


def by_id(permission_id: int) -> Permission | None:
    return _by_id().get(permission_id)


def all_codes() -> tuple[str, ...]:
    return tuple(sorted(_by_code()))


def editor_label(p: Permission) -> str:
    part = submodules_by_place()[p.submodule].name
    return p.editor_label or f"{part} ({p.action})"


def editor_description(p: Permission) -> str:
    part = submodules_by_place()[p.submodule].name
    return p.editor_description or f"{p.action} permission for {part}"


def is_essential(place_key: str) -> bool:
    """Members & Access, Roles & Permissions, Audit trail and Organization Profile are always on (4.14)."""
    sub = submodules_by_place().get(place_key)
    return bool(sub and sub.essential)
