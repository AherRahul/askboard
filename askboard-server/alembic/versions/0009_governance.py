"""Governance and security: the permission catalogue, role rights and scopes, invitations, row and column
security, the audit log, feature switches, workspace keys, two-step sign-in and deleted workspaces (plan 07
section 5).

The catalogue rows below are a frozen copy of app/governance/catalogue.py (a test checks they agree). The
audit log refuses UPDATE through a trigger, so an entry can only be written or purged.

Revision ID: 0009_governance
Revises: 0008_sharing
Create Date: 2026-12-23 12:19:39.922468
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009_governance"
down_revision = "0008_sharing"
branch_labels = None
depends_on = None

# fmt: off
MODULES = [
    (8, 'dashboards', 'Dashboards', 'Interactive dashboards that bring charts, KPIs and filters together', 'layout-dashboard', 'Dashboards', 1, False),
    (7, 'charts', 'Charts Studio', 'Build charts, style them and add calculated fields', 'bar-chart-3', 'Charts', 2, False),
    (6, 'datasets', 'Datasets & Models', 'Reusable datasets with their columns, metrics and certification', 'table-2', 'Datasets', 3, False),
    (5, 'databases', 'Databases & Connections', 'Connections to your databases, with their credentials and SSL settings', 'database', 'Databases', 4, False),
    (9, 'sqllab', 'SQL Lab Studio', 'Write and run SQL, then save the queries you reuse', 'terminal', 'Sqllab', 5, False),
    (13, 'python_lab', 'Python Lab', 'Run Python in a sandbox, with scripts, notebooks, environments and the files they produce', 'code', 'Python Lab', 6, False),
    (11, 'workflows', 'ETL Workflows & DAGs', 'Design data pipelines on a canvas and run them on a schedule', 'workflow', 'Workflows', 7, False),
    (10, 'alerts', 'Alerts & Scheduled Reports', 'Alerts when a number crosses a line, and reports sent on a schedule', 'bell', 'Alerts', 8, False),
    (12, 'insight_ai', 'Insight AI', 'Ask about your data in everyday words; the assistant answers using datasets, SQL and Python', 'sparkles', 'Insight Ai', 9, False),
    (15, 'chat', 'Team Chat', 'Talk in channels and direct messages, discuss charts in threads, @mention people and share charts with their filters', 'messages-square', 'Team Chat', 10, False),
    (14, 'mcp', 'AI Connectors (MCP)', 'Let Claude, ChatGPT, Gemini or a CLI work through the MCP server, never with more rights than the member has', 'plug', 'AI Connectors', 11, False),
    (1, 'users', 'Team & Members', 'Invite people, manage seats and decide who holds which role', 'users', 'Users', 12, True),
    (2, 'roles', 'Roles & Governance', 'Custom roles, the modules each one opens, and security policies', 'shield', 'Roles', 13, False),
    (3, 'audit', 'Audit & Compliance Logs', 'A record of who did what across the workspace, security events included', 'scroll-text', 'Audit', 14, True),
    (4, 'settings', 'Organization Settings', 'SSO, custom domains, email gateways, and branding', 'settings', 'Settings', 15, True),
]
SUBMODULES = [
    (8, 8, 'dashboards', 'Dashboards', 'Interactive composite dashboards', False, 1),
    (7, 7, 'charts', 'Charts', 'Visual charts and graphs', False, 1),
    (6, 6, 'datasets', 'Datasets', 'Relational datasets and schemas', False, 1),
    (5, 5, 'databases', 'Database Connections', 'Database connections and their credentials', False, 1),
    (9, 9, 'sqllab', 'SQL Editor', 'Write and run SQL against connected databases', False, 1),
    (10, 9, 'saved_queries', 'Saved Queries', 'Queries saved for later and shared with the team', False, 2),
    (11, 9, 'query_history', 'Query History', 'Every query run in the workspace', False, 3),
    (17, 13, 'run', 'Run & Jobs', 'Run Python code and follow its jobs', False, 1),
    (18, 13, 'script', 'Scripts & Notebooks', 'Python scripts and notebook cells', False, 2),
    (19, 13, 'environment', 'Runtime Environments', 'Python versions and installed packages', False, 3),
    (20, 13, 'artifact', 'Artifacts', 'Files and tables a Python job produced', False, 4),
    (13, 11, 'workflows', 'Workflows', 'Pipelines that move and shape data on a schedule', False, 1),
    (12, 10, 'alerts', 'Alerts & Reports', 'Threshold alerts and scheduled reports', False, 1),
    (14, 12, 'insight_ai', 'Insight AI', 'The assistant that answers questions about your data', False, 1),
    (24, 15, 'chat', 'Team Chat', 'Channels, direct messages and threads on charts', False, 1),
    (21, 14, 'mcp', 'AI Connectors', 'AI clients connected through the MCP server', False, 1),
    (22, 14, 'toolsets', 'AI Toolsets', 'Which groups of tools AI clients may use', False, 2),
    (23, 14, 'scopes', 'AI Access Levels', 'Whether AI clients may change things or use admin tools', False, 3),
    (1, 1, 'members', 'Members & Access', 'Members, invitations and who holds which role', True, 1),
    (2, 2, 'roles', 'Roles & Permissions', 'Custom roles and the rights they give', True, 1),
    (15, 2, 'key_management', 'Key Management', 'The key that protects stored connection secrets', False, 2),
    (16, 2, 'security_policies', 'Row & Column Security', 'Row and column rules on datasets', False, 3),
    (3, 3, 'audit', 'Audit Logs', "The workspace's audit trail", True, 1),
    (4, 4, 'organization', 'Organization Profile', 'Workspace settings and branding', True, 1),
]
PERMISSIONS = [
    (17, 8, 'read', 'dashboards.dashboards.read', 'dashboards.read', 'Read Dashboards', 'Open and view dashboards', None, None, 1),
    (18, 8, 'manage', 'dashboards.dashboards.manage', 'dashboards.manage', 'Manage Dashboards', 'Create, edit, or delete dashboards', None, None, 2),
    (19, 8, 'export_pdf', 'dashboards.export.pdf', 'dashboards.export.pdf', 'Export Dashboard Presentation', 'Download a whole dashboard as a PDF report', None, None, 3),
    (12, 7, 'read', 'charts.charts.read', 'charts.read', 'Read Charts', 'Open and view charts', None, None, 1),
    (13, 7, 'manage', 'charts.charts.manage', 'charts.manage', 'Manage Charts', 'Create, edit, or delete charts', None, None, 2),
    (14, 7, 'export_visual', 'charts.export.visual', 'charts.export.visual', 'Export Chart Images', 'Download a chart as a PNG or SVG image', None, None, 3),
    (15, 7, 'export_data', 'charts.export.data', 'charts.export.data', 'Export Aggregated Chart Data', 'Download the summarised data of a chart as CSV, XLSX or JSON', None, None, 4),
    (16, 7, 'export_raw', 'charts.export.raw', 'charts.export.raw', 'Export Raw Chart Rows', 'Download the dataset rows behind a chart', None, None, 5),
    (10, 6, 'read', 'datasets.datasets.read', 'datasets.read', 'Read Datasets', 'View datasets, columns and metrics', None, None, 1),
    (11, 6, 'manage', 'datasets.datasets.manage', 'datasets.manage', 'Manage Datasets', 'Create, edit, or delete datasets', None, None, 2),
    (8, 5, 'read', 'databases.databases.read', 'databases.read', 'Read Database Connections', 'View database connections', None, None, 1),
    (9, 5, 'manage', 'databases.databases.manage', 'databases.manage', 'Manage Database Connections', 'Create, edit, or delete database connections', None, None, 2),
    (20, 9, 'execute', 'sqllab.sqllab.execute', 'sqllab.execute', 'Run SQL', 'Run queries in SQL Lab', None, None, 1),
    (21, 10, 'read', 'sqllab.saved_queries.read', 'saved_queries.read', 'Read Saved Queries', 'View saved queries', None, None, 2),
    (22, 10, 'manage', 'sqllab.saved_queries.manage', 'saved_queries.manage', 'Manage Saved Queries', 'Create, edit, or delete saved queries', None, None, 3),
    (23, 11, 'read', 'sqllab.query_history.read', 'query_history.read', 'Read Query History', 'View every query run in the workspace', None, None, 4),
    (35, 17, 'execute', 'python_lab.run.execute', 'python_lab.run.execute', 'Run Python', 'Run Python code', None, None, 1),
    (36, 17, 'view', 'python_lab.run.view', 'python_lab.run.view', 'View Own Jobs', 'View your own Python jobs', None, None, 2),
    (37, 17, 'view_all', 'python_lab.run.view_all', 'python_lab.run.view_all', 'View All Jobs', "View every member's Python jobs", None, None, 3),
    (38, 17, 'cancel', 'python_lab.run.cancel', 'python_lab.run.cancel', 'Cancel Jobs', 'Stop running Python jobs', None, None, 4),
    (39, 17, 'delete', 'python_lab.run.delete', 'python_lab.run.delete', 'Delete Jobs', 'Delete Python jobs and their logs', None, None, 5),
    (40, 18, 'view', 'python_lab.script.view', 'python_lab.script.view', 'View Scripts', 'View Python scripts and notebooks', None, None, 6),
    (41, 18, 'create', 'python_lab.script.create', 'python_lab.script.create', 'Create Scripts', 'Create Python scripts and notebooks', None, None, 7),
    (42, 18, 'edit', 'python_lab.script.edit', 'python_lab.script.edit', 'Edit Scripts', 'Edit Python scripts and notebooks', None, None, 8),
    (43, 18, 'delete', 'python_lab.script.delete', 'python_lab.script.delete', 'Delete Scripts', 'Delete Python scripts and notebooks', None, None, 9),
    (44, 19, 'view', 'python_lab.environment.view', 'python_lab.environment.view', 'View Environments', 'View runtime environments', None, None, 10),
    (45, 19, 'create', 'python_lab.environment.create', 'python_lab.environment.create', 'Create Environments', 'Create runtime environments', None, None, 11),
    (46, 19, 'edit', 'python_lab.environment.edit', 'python_lab.environment.edit', 'Edit Environments', 'Change runtime environments and their packages', None, None, 12),
    (47, 19, 'delete', 'python_lab.environment.delete', 'python_lab.environment.delete', 'Delete Environments', 'Delete runtime environments', None, None, 13),
    (48, 19, 'set_default', 'python_lab.environment.set_default', 'python_lab.environment.set_default', 'Set Default Environment', "Choose the workspace's default environment", None, None, 14),
    (49, 20, 'view', 'python_lab.artifact.view', 'python_lab.artifact.view', 'View Artifacts', 'View files and tables Python jobs produced', None, None, 15),
    (50, 20, 'download', 'python_lab.artifact.download', 'python_lab.artifact.download', 'Download Artifacts', 'Download files Python jobs produced', None, None, 16),
    (51, 20, 'save_dataset', 'python_lab.artifact.save_dataset', 'python_lab.artifact.save_dataset', 'Save Artifact as Dataset', 'Turn a table a Python job produced into a dataset', None, None, 17),
    (52, 20, 'delete', 'python_lab.artifact.delete', 'python_lab.artifact.delete', 'Delete Artifacts', 'Delete files Python jobs produced', None, None, 18),
    (26, 13, 'read', 'workflows.workflows.read', 'workflows.read', 'Read Workflows', 'View workflows and their runs', None, None, 1),
    (27, 13, 'manage', 'workflows.workflows.manage', 'workflows.manage', 'Manage Workflows', 'Create, edit, run, or delete workflows', None, None, 2),
    (24, 12, 'read', 'alerts.alerts.read', 'alerts.read', 'Read Alerts & Reports', 'View alerts and scheduled reports', None, None, 1),
    (25, 12, 'manage', 'alerts.alerts.manage', 'alerts.manage', 'Manage Alerts & Reports', 'Create, edit, or delete alerts and scheduled reports', None, None, 2),
    (28, 14, 'execute', 'insight_ai.insight_ai.execute', 'insight_ai.use', 'Use Insight AI', "Ask Insight AI questions about the workspace's data", None, None, 1),
    (29, 14, 'manage', 'insight_ai.insight_ai.manage', 'insight_ai.configure', 'Configure Insight AI', "Set Insight AI's model, key and limits", None, None, 2),
    (67, 24, 'read', 'chat.chat.read', 'chat.read', 'Read Chat', 'Read chat channels', 'Read Chat', 'Read public channels and any conversation the member is part of, with its notifications', 1),
    (68, 24, 'post', 'chat.chat.post', 'chat.post', 'Post in Chat', 'Send chat messages', 'Post in Chat', 'Post messages in channels and in direct messages, @mention people and send charts', 2),
    (69, 24, 'create_channels', 'chat.chat.create_channels', 'chat.create_channels', 'Create Channels', 'Create chat channels', 'Create Channels', 'Create public and private channels', 3),
    (70, 24, 'mention_all', 'chat.chat.mention_all', 'chat.mention_all', 'Notify Everyone (@all)', 'Use @all in channels', 'Notify Everyone (@all)', 'Notify the whole workspace at once with @all in a public channel', 4),
    (71, 24, 'manage', 'chat.chat.manage', 'chat.manage', 'Manage Chat', 'Manage chat settings and channels', 'Manage Chat', 'Edit chat settings, archive channels and remove messages posted by others', 5),
    (53, 21, 'execute', 'mcp.mcp.execute', 'mcp.execute', 'Connect AI Clients', 'Connect AI clients through the MCP server', 'Connect AI Clients', 'Link Claude, ChatGPT, Gemini or a CLI to the MCP server; the client can never do more than this member can', 1),
    (54, 21, 'manage', 'mcp.mcp.manage', 'mcp.manage', 'Manage AI Connectors', 'Manage the MCP server and AI connections', 'Manage AI Connectors', "Switch the MCP server on or off, choose its policies, and view or cut off any member's AI connections", 2),
    (55, 22, 'use_charts', 'mcp.toolsets.use_charts', 'mcp.toolsets.use_charts', 'AI toolset: Charts', 'Use the Charts toolset', 'AI toolset: Charts', "Lets this role's AI connections use the Charts toolset: browse chart types and suggestions, create and edit charts, save a table as a dataset", 3),
    (56, 22, 'use_dashboards', 'mcp.toolsets.use_dashboards', 'mcp.toolsets.use_dashboards', 'AI toolset: Dashboards', 'Use the Dashboards toolset', 'AI toolset: Dashboards', "Lets this role's AI connections use the Dashboards toolset: create, change and read dashboards", 4),
    (57, 22, 'use_schedules', 'mcp.toolsets.use_schedules', 'mcp.toolsets.use_schedules', 'AI toolset: Schedules', 'Use the Schedules toolset', 'AI toolset: Schedules', "Lets this role's AI connections use the Schedules toolset: work with scheduled reports and alerts", 5),
    (58, 22, 'use_workflows', 'mcp.toolsets.use_workflows', 'mcp.toolsets.use_workflows', 'AI toolset: Workflows', 'Use the Workflows toolset', 'AI toolset: Workflows', "Lets this role's AI connections use the Workflows toolset: draft, check and run workflows", 6),
    (59, 22, 'use_semantic', 'mcp.toolsets.use_semantic', 'mcp.toolsets.use_semantic', 'AI toolset: Semantic layer', 'Use the Semantic layer toolset', 'AI toolset: Semantic layer', "Lets this role's AI connections use the Semantic layer toolset: refresh datasets, manage metrics and describe what columns mean", 7),
    (60, 22, 'use_context', 'mcp.toolsets.use_context', 'mcp.toolsets.use_context', 'AI toolset: Data context', 'Use the Data context toolset', 'AI toolset: Data context', "Lets this role's AI connections use the Data context toolset: document tables and columns, keep verified queries", 8),
    (61, 22, 'use_warehouse', 'mcp.toolsets.use_warehouse', 'mcp.toolsets.use_warehouse', 'AI toolset: Warehouse', 'Use the Warehouse toolset', 'AI toolset: Warehouse', "Lets this role's AI connections use the Warehouse toolset: list database connections and read table structure", 9),
    (62, 22, 'use_raw', 'mcp.toolsets.use_raw', 'mcp.toolsets.use_raw', 'AI toolset: Raw SQL & Python', 'Use the Raw SQL & Python toolset', 'AI toolset: Raw SQL & Python', "Lets this role's AI connections use the Raw SQL & Python toolset: run your own SQL or Python code, within the limits of the workspace's raw SQL mode and of the member's export rights", 10),
    (63, 22, 'use_manage', 'mcp.toolsets.use_manage', 'mcp.toolsets.use_manage', 'AI toolset: Delete & restore', 'Use the Delete & restore toolset', 'AI toolset: Delete & restore', "Lets this role's AI connections use the Delete & restore toolset: remove or bring back charts, dashboards, schedules and workflows, with the member approving each one first", 11),
    (64, 22, 'use_admin', 'mcp.toolsets.use_admin', 'mcp.toolsets.use_admin', 'AI toolset: Workspace admin', 'Use the Workspace admin toolset', 'AI toolset: Workspace admin', "Lets this role's AI connections use the Workspace admin toolset: work with members, roles and security policies, and read the audit log, where the workspace has turned admin tools on", 12),
    (65, 23, 'allow_write', 'mcp.scopes.allow_write', 'mcp.scopes.allow_write', 'AI may change things', 'Let AI clients create and change things', 'AI may change things', "Lets this role's AI connections create and change things on the member's behalf; risky changes still need the member's approval", 13),
    (66, 23, 'allow_admin', 'mcp.scopes.allow_admin', 'mcp.scopes.allow_admin', 'AI may use admin tools', 'Let AI clients use admin tools', 'AI may use admin tools', "Lets this role's AI connections use the workspace administration tools, where the workspace has turned admin tools on", 14),
    (1, 1, 'read', 'users.members.read', 'members.read', 'Read Members', 'View members, their roles and invitations', None, None, 1),
    (2, 1, 'manage', 'users.members.manage', 'members.manage', 'Manage Members', 'Add, invite, change or remove members', None, None, 2),
    (3, 2, 'read', 'roles.roles.read', 'roles.read', 'Read Roles', 'View roles and their rights', None, None, 1),
    (4, 2, 'manage', 'roles.roles.manage', 'roles.manage', 'Manage Roles', 'Create, edit, or delete custom roles', None, None, 2),
    (30, 15, 'read', 'roles.key_management.read', 'key_management.read', 'Read Key Management', 'View the encryption key settings', None, None, 3),
    (31, 15, 'manage', 'roles.key_management.manage', 'key_management.manage', 'Manage Key Management', 'Change key settings and rotate the key', None, None, 4),
    (32, 16, 'read', 'roles.security_policies.read', 'security_policies.read', 'Read Security Policies', 'View row and column security rules', None, None, 5),
    (33, 16, 'manage', 'roles.security_policies.manage', 'security_policies.manage', 'Manage Security Policies', 'Create, edit, or delete row and column security rules', None, None, 6),
    (34, 16, 'bypass', 'roles.security_policies.bypass', 'security_policies.bypass', 'Bypass Row & Column Security for Raw Access', 'Query connections in SQL Lab and Python Lab even when security rules cover you', None, None, 7),
    (5, 3, 'read', 'audit.audit.read', 'audit_logs.read', 'Read Audit Logs', "View the workspace's audit log", None, None, 1),
    (6, 4, 'read', 'settings.organization.read', 'organization.read', 'Read Organization Settings', 'View workspace settings', None, None, 1),
    (7, 4, 'manage', 'settings.organization.manage', 'organization.manage', 'Manage Organization Settings', 'Change workspace settings', None, None, 2),
]
# fmt: on

NO_UPDATE_FUNCTION = """
CREATE FUNCTION audit_log_no_update() RETURNS trigger LANGUAGE plpgsql AS $body$
BEGIN
    RAISE EXCEPTION 'audit_log entries are never changed';
END;
$body$
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "organization_deletions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("organization_name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("requested_by", sa.BigInteger(), nullable=True),
        sa.Column("requested_by_email", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'done', 'failed')", name=op.f("ck_organization_deletions_status")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_deletions")),
    )
    op.create_table(
        "permission_modules",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("icon", sa.String(length=40), nullable=False),
        sa.Column("editor_title", sa.String(length=40), nullable=False),
        sa.Column("place", sa.SmallInteger(), nullable=False),
        sa.Column("essential", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permission_modules")),
        sa.UniqueConstraint("key", name=op.f("uq_permission_modules_key")),
    )
    op.create_table(
        "permission_submodules",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("module_id", sa.SmallInteger(), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("essential", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("place", sa.SmallInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["module_id"], ["permission_modules.id"], name=op.f("fk_permission_submodules_module_id_permission_modules")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permission_submodules")),
    )
    op.create_index(
        "uq_permission_submodules_module_id_key", "permission_submodules", ["module_id", "key"], unique=True
    )
    op.create_table(
        "user_recovery_codes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_recovery_codes_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_recovery_codes")),
    )
    op.create_index(
        "ix_user_recovery_codes_user_id_unused",
        "user_recovery_codes",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("used_at IS NULL"),
    )
    op.create_table(
        "user_two_step",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("secret_encrypted", sa.LargeBinary(), nullable=True),
        sa.Column("secret_key_version", sa.SmallInteger(), nullable=True),
        sa.Column("pending_secret_encrypted", sa.LargeBinary(), nullable=True),
        sa.Column("pending_key_version", sa.SmallInteger(), nullable=True),
        sa.Column("pending_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_step", sa.BigInteger(), nullable=True),
        sa.Column("failed_count", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_two_step_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_two_step")),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=True),
        sa.Column("actor_name", sa.String(length=200), nullable=True),
        sa.Column("actor_type", sa.String(length=12), server_default="user", nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.String(length=40), nullable=True),
        sa.Column("search_text", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_audit_log_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index(
        "ix_audit_log_org_entity", "audit_log", ["organization_id", "entity_type", "entity_id"], unique=False
    )
    op.create_index("ix_audit_log_organization_id_action", "audit_log", ["organization_id", "action"], unique=False)
    op.create_index(
        "ix_audit_log_organization_id_actor_user_id", "audit_log", ["organization_id", "actor_user_id"], unique=False
    )
    op.create_index(
        "ix_audit_log_organization_id_created_at_id",
        "audit_log",
        ["organization_id", sa.literal_column("created_at DESC"), sa.literal_column("id DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_log_search_text_trgm",
        "audit_log",
        ["search_text"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"search_text": "gin_trgm_ops"},
    )
    op.create_table(
        "permissions",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("submodule_id", sa.SmallInteger(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("editor_label", sa.String(length=120), nullable=True),
        sa.Column("editor_description", sa.Text(), nullable=True),
        sa.Column("place", sa.SmallInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["submodule_id"],
            ["permission_submodules.id"],
            name=op.f("fk_permissions_submodule_id_permission_submodules"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
        sa.UniqueConstraint("code", name=op.f("uq_permissions_code")),
        sa.UniqueConstraint("key", name=op.f("uq_permissions_key")),
    )
    op.create_table(
        "workspace_data_keys",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.SmallInteger(), nullable=False),
        sa.Column("wrapped_key", sa.LargeBinary(), nullable=False),
        sa.Column("master_key_version", sa.SmallInteger(), nullable=False),
        sa.Column("state", sa.String(length=10), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("state IN ('active', 'retiring', 'retired')", name=op.f("ck_workspace_data_keys_state")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_workspace_data_keys_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("organization_id", "version", name=op.f("pk_workspace_data_keys")),
    )
    op.create_index(
        "uq_workspace_data_keys_org_active",
        "workspace_data_keys",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("state = 'active'"),
    )
    op.create_table(
        "workspace_feature_switches",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("place", sa.String(length=80), nullable=False),
        sa.Column("is_on", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_workspace_feature_switches_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_workspace_feature_switches_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("organization_id", "place", name=op.f("pk_workspace_feature_switches")),
    )
    op.create_table(
        "workspace_keys",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("provider", sa.String(length=20), server_default="application", nullable=False),
        sa.Column("key_id", sa.String(length=120), nullable=False),
        sa.Column("rotation_days", sa.SmallInteger(), server_default="90", nullable=False),
        sa.Column("last_rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_rotation_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rotation_state", sa.String(length=10), server_default="idle", nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "rotation_state IN ('idle', 'running', 'failed')", name=op.f("ck_workspace_keys_rotation_state")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_workspace_keys_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_workspace_keys_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("organization_id", name=op.f("pk_workspace_keys")),
    )
    op.create_table(
        "invitations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("role_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=12), server_default="pending", nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("token_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("key_version", sa.SmallInteger(), nullable=False),
        sa.Column("invited_by", sa.BigInteger(), nullable=False),
        sa.Column("email_sent", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("send_count", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_user_id", sa.BigInteger(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'cancelled', 'expired')", name=op.f("ck_invitations_status")
        ),
        sa.ForeignKeyConstraint(
            ["accepted_user_id"], ["users.id"], name=op.f("fk_invitations_accepted_user_id_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by"], ["users.id"], name=op.f("fk_invitations_cancelled_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"], ["users.id"], name=op.f("fk_invitations_invited_by_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_invitations_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_invitations_role_id_roles"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invitations_token_hash")),
    )
    op.create_index(
        "ix_invitations_org_status_created_at", "invitations", ["organization_id", "status", "created_at"], unique=False
    )
    op.create_index(
        "uq_invitations_org_email_pending",
        "invitations",
        ["organization_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.BigInteger(), nullable=False),
        sa.Column("permission_id", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_role_permissions_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.id"], name=op.f("fk_role_permissions_permission_id_permissions")
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_role_permissions_role_id_roles"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name=op.f("pk_role_permissions")),
    )
    op.create_index(
        "ix_role_permissions_org_permission", "role_permissions", ["organization_id", "permission_id"], unique=False
    )
    op.create_table(
        "role_scopes",
        sa.Column("role_id", sa.BigInteger(), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "resource_type IN ('database', 'dataset', 'chart', 'dashboard')", name=op.f("ck_role_scopes_resource_type")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_role_scopes_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_role_scopes_role_id_roles"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "resource_type", "resource_id", name=op.f("pk_role_scopes")),
    )
    op.create_index(
        "ix_role_scopes_organization_id_resource",
        "role_scopes",
        ["organization_id", "resource_type", "resource_id"],
        unique=False,
    )
    op.create_table(
        "security_policies",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("policy_type", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="draft", nullable=False),
        sa.Column("applies_to_everyone", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("condition", sa.Text(), nullable=True),
        sa.Column("hidden_columns", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("columns_used", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"), nullable=False),
        sa.Column(
            "variables_used", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"), nullable=False
        ),
        sa.Column("is_valid", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("invalid_reason", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "(policy_type = 'rls' AND condition IS NOT NULL AND hidden_columns IS NULL) OR (policy_type = 'cls' AND condition IS NULL AND cardinality(hidden_columns) > 0)",
            name=op.f("ck_security_policies_rule_shape"),
        ),
        sa.CheckConstraint("policy_type IN ('rls', 'cls')", name=op.f("ck_security_policies_policy_type")),
        sa.CheckConstraint("status IN ('draft', 'active')", name=op.f("ck_security_policies_status")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_security_policies_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"], ["datasets.id"], name=op.f("fk_security_policies_dataset_id_datasets"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_security_policies_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_security_policies_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_security_policies")),
    )
    op.create_index(
        "ix_security_policies_org_dataset_status",
        "security_policies",
        ["organization_id", "dataset_id", "status"],
        unique=False,
    )
    op.create_index(
        "uq_security_policies_dataset_id_lower_name",
        "security_policies",
        ["dataset_id", sa.literal_column("lower(name)")],
        unique=True,
    )
    op.create_table(
        "security_policy_targets",
        sa.Column("policy_id", sa.BigInteger(), nullable=False),
        sa.Column("target_type", sa.String(length=4), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("target_type IN ('role', 'user')", name=op.f("ck_security_policy_targets_target_type")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_security_policy_targets_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["policy_id"],
            ["security_policies.id"],
            name=op.f("fk_security_policy_targets_policy_id_security_policies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("policy_id", "target_type", "target_id", name=op.f("pk_security_policy_targets")),
    )
    op.create_index(
        "ix_security_policy_targets_org_target",
        "security_policy_targets",
        ["organization_id", "target_type", "target_id"],
        unique=False,
    )
    op.add_column("auth_tokens", sa.Column("meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("memberships", sa.Column("is_owner", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column(
        "memberships",
        sa.Column("can_suspend_organization", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "memberships",
        sa.Column("can_delete_organization", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("memberships", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memberships", sa.Column("removed_by", sa.BigInteger(), nullable=True))
    op.add_column("memberships", sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memberships", sa.Column("deactivated_by", sa.BigInteger(), nullable=True))
    op.add_column("memberships", sa.Column("two_step_reset_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        op.f("fk_memberships_deactivated_by_users"),
        "memberships",
        "users",
        ["deactivated_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_memberships_removed_by_users"), "memberships", "users", ["removed_by"], ["id"], ondelete="SET NULL"
    )
    op.add_column("roles", sa.Column("created_by", sa.BigInteger(), nullable=True))
    op.add_column("roles", sa.Column("updated_by", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_roles_created_by_users"), "roles", "users", ["created_by"], ["id"], ondelete="SET NULL"
    )
    op.create_foreign_key(
        op.f("fk_roles_updated_by_users"), "roles", "users", ["updated_by"], ["id"], ondelete="SET NULL"
    )
    op.create_check_constraint("reserved_name", "roles", "is_system OR lower(name) NOT IN ('admin', 'member')")

    modules = sa.table(
        "permission_modules",
        *(sa.column(c) for c in ("id", "key", "name", "description", "icon", "editor_title", "place", "essential")),
    )
    submodules = sa.table(
        "permission_submodules",
        *(sa.column(c) for c in ("id", "module_id", "key", "name", "description", "essential", "place")),
    )
    permissions = sa.table(
        "permissions",
        *(
            sa.column(c)
            for c in (
                "id",
                "submodule_id",
                "action",
                "key",
                "code",
                "name",
                "description",
                "editor_label",
                "editor_description",
                "place",
            )
        ),
    )
    op.bulk_insert(
        modules,
        [
            dict(
                zip(
                    ("id", "key", "name", "description", "icon", "editor_title", "place", "essential"), row, strict=True
                )
            )
            for row in MODULES
        ],
    )
    op.bulk_insert(
        submodules,
        [
            dict(zip(("id", "module_id", "key", "name", "description", "essential", "place"), row, strict=True))
            for row in SUBMODULES
        ],
    )
    op.bulk_insert(
        permissions,
        [
            dict(
                zip(
                    (
                        "id",
                        "submodule_id",
                        "action",
                        "key",
                        "code",
                        "name",
                        "description",
                        "editor_label",
                        "editor_description",
                        "place",
                    ),
                    row,
                    strict=True,
                )
            )
            for row in PERMISSIONS
        ],
    )

    op.execute(NO_UPDATE_FUNCTION)
    op.execute(
        "CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_log_no_update()"
    )

    # Each workspace's owner: the earliest membership holding the admin role (the sign-up's creator).
    op.execute("""
        UPDATE memberships SET is_owner = true WHERE id IN (
            SELECT DISTINCT ON (m.organization_id) m.id
            FROM memberships m
            JOIN membership_roles mr ON mr.membership_id = m.id
            JOIN roles r ON r.id = mr.role_id AND r.is_system AND r.name = 'admin'
            ORDER BY m.organization_id, m.joined_at, m.id
        )
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_log_no_update ON audit_log")
    op.execute("DROP FUNCTION audit_log_no_update()")
    op.drop_constraint("reserved_name", "roles", type_="check")
    op.drop_constraint(op.f("fk_roles_updated_by_users"), "roles", type_="foreignkey")
    op.drop_constraint(op.f("fk_roles_created_by_users"), "roles", type_="foreignkey")
    op.drop_column("roles", "updated_by")
    op.drop_column("roles", "created_by")
    op.drop_constraint(op.f("fk_memberships_removed_by_users"), "memberships", type_="foreignkey")
    op.drop_constraint(op.f("fk_memberships_deactivated_by_users"), "memberships", type_="foreignkey")
    op.drop_column("memberships", "two_step_reset_at")
    op.drop_column("memberships", "deactivated_by")
    op.drop_column("memberships", "deactivated_at")
    op.drop_column("memberships", "removed_by")
    op.drop_column("memberships", "removed_at")
    op.drop_column("memberships", "can_delete_organization")
    op.drop_column("memberships", "can_suspend_organization")
    op.drop_column("memberships", "is_owner")
    op.drop_column("auth_tokens", "meta")
    op.drop_index("ix_security_policy_targets_org_target", table_name="security_policy_targets")
    op.drop_table("security_policy_targets")
    op.drop_index("uq_security_policies_dataset_id_lower_name", table_name="security_policies")
    op.drop_index("ix_security_policies_org_dataset_status", table_name="security_policies")
    op.drop_table("security_policies")
    op.drop_index("ix_role_scopes_organization_id_resource", table_name="role_scopes")
    op.drop_table("role_scopes")
    op.drop_index("ix_role_permissions_org_permission", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_index(
        "uq_invitations_org_email_pending", table_name="invitations", postgresql_where=sa.text("status = 'pending'")
    )
    op.drop_index("ix_invitations_org_status_created_at", table_name="invitations")
    op.drop_table("invitations")
    op.drop_table("workspace_keys")
    op.drop_table("workspace_feature_switches")
    op.drop_index(
        "uq_workspace_data_keys_org_active",
        table_name="workspace_data_keys",
        postgresql_where=sa.text("state = 'active'"),
    )
    op.drop_table("workspace_data_keys")
    op.drop_table("permissions")
    op.drop_index(
        "ix_audit_log_search_text_trgm",
        table_name="audit_log",
        postgresql_using="gin",
        postgresql_ops={"search_text": "gin_trgm_ops"},
    )
    op.drop_index("ix_audit_log_organization_id_created_at_id", table_name="audit_log")
    op.drop_index("ix_audit_log_organization_id_actor_user_id", table_name="audit_log")
    op.drop_index("ix_audit_log_organization_id_action", table_name="audit_log")
    op.drop_index("ix_audit_log_org_entity", table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_table("user_two_step")
    op.drop_index(
        "ix_user_recovery_codes_user_id_unused",
        table_name="user_recovery_codes",
        postgresql_where=sa.text("used_at IS NULL"),
    )
    op.drop_table("user_recovery_codes")
    op.drop_index("uq_permission_submodules_module_id_key", table_name="permission_submodules")
    op.drop_table("permission_submodules")
    op.drop_table("permission_modules")
    op.drop_table("organization_deletions")
