"""New wording for the permission catalogue's description texts (plan 07 section 5.2).

Migration 0009 seeds the catalogue from a frozen copy of app/governance/catalogue.py, and that copy now carries the
new texts. A database created before the change still holds the earlier texts, so this revision writes the new ones
by id. Only descriptions change: ids, keys, codes, names and labels stay as they are. On a database seeded with the
new texts every UPDATE sets a value to itself, so the revision changes nothing there.

The downgrade keeps the new texts: they are wording only, and no earlier revision depends on the old ones.

Revision ID: 0021_catalogue_wording
Revises: 0020_phase13_merge
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0021_catalogue_wording"
down_revision = "0020_phase13_merge"
branch_labels = None
depends_on = None

# fmt: off
# (id, description) of permission_modules
MODULES = [
    (8, 'Interactive dashboards that bring charts, KPIs and filters together'),
    (7, 'Build charts, style them and add calculated fields'),
    (6, 'Reusable datasets with their columns, metrics and certification'),
    (5, 'Connections to your databases, with their credentials and SSL settings'),
    (9, 'Write and run SQL, then save the queries you reuse'),
    (13, 'Run Python in a sandbox, with scripts, notebooks, environments and the files they produce'),
    (11, 'Design data pipelines on a canvas and run them on a schedule'),
    (10, 'Alerts when a number crosses a line, and reports sent on a schedule'),
    (12, 'Ask about your data in everyday words; the assistant answers using datasets, SQL and Python'),
    (15, 'Talk in channels and direct messages, discuss charts in threads, @mention people and share charts with their filters'),
    (14, 'Let Claude, ChatGPT, Gemini or a CLI work through the MCP server, never with more rights than the member has'),
    (1, 'Invite people, manage seats and decide who holds which role'),
    (2, 'Custom roles, the modules each one opens, and security policies'),
    (3, 'A record of who did what across the workspace, security events included'),
]
# (id, description) of permission_submodules
SUBMODULES = [
    (24, 'Channels, direct messages and threads on charts'),
]
# (id, description) of permissions
DESCRIPTIONS = [
    (17, 'Open and view dashboards'),
    (19, 'Download a whole dashboard as a PDF report'),
    (12, 'Open and view charts'),
    (14, 'Download a chart as a PNG or SVG image'),
    (15, 'Download the summarised data of a chart as CSV, XLSX or JSON'),
]
# (id, editor_description) of permissions
EDITOR_DESCRIPTIONS = [
    (67, 'Read public channels and any conversation the member is part of, with its notifications'),
    (68, 'Post messages in channels and in direct messages, @mention people and send charts'),
    (70, 'Notify the whole workspace at once with @all in a public channel'),
    (71, 'Edit chat settings, archive channels and remove messages posted by others'),
    (53, 'Link Claude, ChatGPT, Gemini or a CLI to the MCP server; the client can never do more than this member can'),
    (54, "Switch the MCP server on or off, choose its policies, and view or cut off any member's AI connections"),
    (55, "Lets this role's AI connections use the Charts toolset: browse chart types and suggestions, create and edit charts, save a table as a dataset"),
    (56, "Lets this role's AI connections use the Dashboards toolset: create, change and read dashboards"),
    (57, "Lets this role's AI connections use the Schedules toolset: work with scheduled reports and alerts"),
    (58, "Lets this role's AI connections use the Workflows toolset: draft, check and run workflows"),
    (59, "Lets this role's AI connections use the Semantic layer toolset: refresh datasets, manage metrics and describe what columns mean"),
    (60, "Lets this role's AI connections use the Data context toolset: document tables and columns, keep verified queries"),
    (61, "Lets this role's AI connections use the Warehouse toolset: list database connections and read table structure"),
    (62, "Lets this role's AI connections use the Raw SQL & Python toolset: run your own SQL or Python code, within the limits of the workspace's raw SQL mode and of the member's export rights"),
    (63, "Lets this role's AI connections use the Delete & restore toolset: remove or bring back charts, dashboards, schedules and workflows, with the member approving each one first"),
    (64, "Lets this role's AI connections use the Workspace admin toolset: work with members, roles and security policies, and read the audit log, where the workspace has turned admin tools on"),
    (65, "Lets this role's AI connections create and change things on the member's behalf; risky changes still need the member's approval"),
    (66, "Lets this role's AI connections use the workspace administration tools, where the workspace has turned admin tools on"),
]
# fmt: on

# Table, column and the (id, text) rows to write. The column names are fixed here, never taken from input.
UPDATES = [
    ("permission_modules", "description", MODULES),
    ("permission_submodules", "description", SUBMODULES),
    ("permissions", "description", DESCRIPTIONS),
    ("permissions", "editor_description", EDITOR_DESCRIPTIONS),
]


def upgrade() -> None:
    conn = op.get_bind()
    for table, column, rows in UPDATES:
        statement = sa.text(f"UPDATE {table} SET {column} = :text WHERE id = :id")  # noqa: S608 - fixed names above
        for row_id, text in rows:
            conn.execute(statement, {"id": row_id, "text": text})


def downgrade() -> None:
    pass
