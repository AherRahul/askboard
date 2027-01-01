"""Askboard's own feature names in the permission catalogue (Boards, Sources, SQL editor, Ask AI, Access rules...).

The role editor reads its names from app/governance/catalogue.py; the catalogue tables keep a copy that a test
compares with the code. Migration 0009 seeded that copy with the earlier names and 0021 changed some descriptions,
so this revision writes the new names, labels and descriptions by id. Ids, keys, codes, icons and places stay as
they are, so saved roles keep their rights. On a database that already holds the new texts every UPDATE sets a value
to itself.

The downgrade keeps the new texts: they are wording only, and no earlier revision depends on the old ones.

Revision ID: 0022_feature_names
Revises: 0021_catalogue_wording
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0022_feature_names"
down_revision = "0021_catalogue_wording"
branch_labels = None
depends_on = None

# fmt: off
# (column, id, text) of permission_modules
MODULES = [
    ("description", 2, "Custom roles, the modules each one opens, and access rules"),
    ("description", 5, "Connections to your databases and files, with their credentials and SSL settings"),
    ("description", 8, "Interactive boards that bring charts, KPIs and filters together"),
    ("description", 10, "Alerts when a number crosses a line, and digests sent on a schedule"),
    ("editor_title", 5, "Sources"),
    ("editor_title", 8, "Boards"),
    ("editor_title", 9, "SQL editor"),
    ("editor_title", 10, "Alerts & digests"),
    ("editor_title", 11, "Automations"),
    ("editor_title", 12, "Ask AI"),
    ("editor_title", 13, "Python editor"),
    ("editor_title", 15, "Team chat"),
    ("name", 3, "Audit trail"),
    ("name", 5, "Sources"),
    ("name", 8, "Boards"),
    ("name", 9, "SQL editor"),
    ("name", 10, "Alerts & digests"),
    ("name", 11, "Automations"),
    ("name", 12, "Ask AI"),
    ("name", 13, "Python editor"),
    ("name", 15, "Team chat"),
]
# (column, id, text) of permission_submodules
SUBMODULES = [
    ("description", 3, "Who did what in the workspace, and when"),
    ("description", 5, "Sources and their connection credentials"),
    ("description", 8, "Interactive boards of charts, KPIs and filters"),
    ("description", 12, "Threshold alerts and scheduled digests"),
    ("name", 3, "Audit trail"),
    ("name", 5, "Sources"),
    ("name", 8, "Boards"),
    ("name", 9, "SQL editor"),
    ("name", 10, "Query library"),
    ("name", 11, "Run history"),
    ("name", 12, "Alerts & digests"),
    ("name", 13, "Automations"),
    ("name", 14, "Ask AI"),
    ("name", 15, "Encryption keys"),
    ("name", 16, "Access rules"),
    ("name", 24, "Team chat"),
]
# (column, id, text) of permissions
PERMISSIONS = [
    ("description", 5, "View the workspace's Audit trail"),
    ("description", 8, "View sources and their connection settings"),
    ("description", 9, "Create, edit, or delete sources"),
    ("description", 17, "Open and view boards"),
    ("description", 18, "Create, edit, or delete boards"),
    ("description", 19, "Download a whole board as a PDF report"),
    ("description", 20, "Run queries in the SQL editor"),
    ("description", 24, "View alerts and digests"),
    ("description", 25, "Create, edit, or delete alerts and digests"),
    ("description", 26, "View automations and their runs"),
    ("description", 27, "Create, edit, run, or delete automations"),
    ("description", 28, "Ask questions about the workspace's data with Ask AI"),
    ("description", 29, "Set Ask AI's model, key and limits"),
    ("description", 32, "View access rules on rows and columns"),
    ("description", 33, "Create, edit, or delete access rules on rows and columns"),
    ("description", 34, "Query sources in the SQL editor and Python editor even when access rules cover you"),
    ("description", 56, "Use the Boards toolset"),
    ("description", 58, "Use the Automations toolset"),
    ("description", 60, "Use the Data glossary toolset"),
    ("editor_description", 56, "Lets this role's AI connections use the Boards toolset: create, change and read boards"),
    ("editor_description", 57, "Lets this role's AI connections use the Schedules toolset: work with digests and alerts"),
    ("editor_description", 58, "Lets this role's AI connections use the Automations toolset: draft, check and run automations"),
    ("editor_description", 60, "Lets this role's AI connections use the Data glossary toolset: document tables and columns, keep verified queries"),
    ("editor_description", 61, "Lets this role's AI connections use the Warehouse toolset: list sources and read table structure"),
    ("editor_description", 63, "Lets this role's AI connections use the Delete & restore toolset: remove or bring back charts, boards, schedules and automations, with the member approving each one first"),
    ("editor_description", 64, "Lets this role's AI connections use the Workspace admin toolset: work with members, roles and access rules, and read the Audit trail, where the workspace has turned admin tools on"),
    ("editor_label", 56, "AI toolset: Boards"),
    ("editor_label", 58, "AI toolset: Automations"),
    ("editor_label", 60, "AI toolset: Data glossary"),
    ("editor_label", 67, "Read Team chat"),
    ("editor_label", 68, "Post in Team chat"),
    ("editor_label", 71, "Manage Team chat"),
    ("name", 5, "Read Audit trail"),
    ("name", 8, "Read Sources"),
    ("name", 9, "Manage Sources"),
    ("name", 17, "Read Boards"),
    ("name", 18, "Manage Boards"),
    ("name", 19, "Export Board Presentation"),
    ("name", 21, "Read Query library"),
    ("name", 22, "Manage Query library"),
    ("name", 23, "Read Run history"),
    ("name", 24, "Read Alerts & digests"),
    ("name", 25, "Manage Alerts & digests"),
    ("name", 26, "Read Automations"),
    ("name", 27, "Manage Automations"),
    ("name", 28, "Use Ask AI"),
    ("name", 29, "Configure Ask AI"),
    ("name", 30, "Read Encryption keys"),
    ("name", 31, "Manage Encryption keys"),
    ("name", 32, "Read Access rules"),
    ("name", 33, "Manage Access rules"),
    ("name", 56, "AI toolset: Boards"),
    ("name", 58, "AI toolset: Automations"),
    ("name", 60, "AI toolset: Data glossary"),
    ("name", 67, "Read Team chat"),
    ("name", 68, "Post in Team chat"),
    ("name", 71, "Manage Team chat"),
]
# fmt: on

# The tables and the columns each may write. Names are fixed here, never taken from input.
COLUMNS = {
    "permission_modules": ("name", "description", "editor_title"),
    "permission_submodules": ("name", "description"),
    "permissions": ("name", "description", "editor_label", "editor_description"),
}
UPDATES = [("permission_modules", MODULES), ("permission_submodules", SUBMODULES), ("permissions", PERMISSIONS)]


def upgrade() -> None:
    conn = op.get_bind()
    for table, rows in UPDATES:
        for column, row_id, text in rows:
            assert column in COLUMNS[table], (table, column)
            statement = sa.text(f"UPDATE {table} SET {column} = :text WHERE id = :id")  # noqa: S608 - fixed names
            conn.execute(statement, {"id": row_id, "text": text})


def downgrade() -> None:
    pass
