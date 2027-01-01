"""Secrets sealed with the workspace data key (plan 07 section 4.17).

Revision ID: 0010_workspace_data_keys
Revises: 0009_governance
Create Date: 2026-12-23

`data_key_version` says which workspace data key sealed a row. NULL means the row is still sealed with the
platform key ring directly (every row written before this phase); the first key rotation moves those over.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0010_workspace_data_keys"
down_revision = "0009_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("connection_secrets", sa.Column("data_key_version", sa.SmallInteger(), nullable=True))
    op.add_column("workspace_settings", sa.Column("data_key_version", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("workspace_settings", "data_key_version")
    op.drop_column("connection_secrets", "data_key_version")
