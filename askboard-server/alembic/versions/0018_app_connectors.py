"""App connectors and their syncs (plan 13 part C, sections 4.10 to 4.12 and 5.9).

`connections` gains the sync columns (interval, next and last sync, status, error, table and row counts) with a
partial index for the every-minute beat; `connection_syncs` keeps each copy's history; `connector_agent_keys` holds
the TallyPrime program's key hashes; `oauth_grants` the "Your own account" sign-ins with encrypted refresh tokens.

Revision ID: 0018_app_connectors
Revises: 0017_documents
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0018_app_connectors"
down_revision = "0017_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("connections", sa.Column("sync_interval", sa.String(length=10), nullable=True))
    op.add_column("connections", sa.Column("next_sync_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("connections", sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("connections", sa.Column("last_sync_status", sa.String(length=10), nullable=True))
    op.add_column("connections", sa.Column("last_sync_error", sa.Text(), nullable=True))
    op.add_column("connections", sa.Column("table_count", sa.Integer(), nullable=True))
    op.add_column("connections", sa.Column("row_count", sa.BigInteger(), nullable=True))
    op.create_index(
        "ix_connections_next_sync_at",
        "connections",
        ["next_sync_at"],
        postgresql_where=sa.text("sync_interval <> 'manual'"),
    )

    op.create_table(
        "connection_syncs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("trigger", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tables", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("rows_total", sa.BigInteger(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["connection_id"], ["connections.id"], name=op.f("fk_connection_syncs_connection_id_connections"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name=op.f("fk_connection_syncs_organization_id_organizations"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connection_syncs")),
    )  # fmt: skip
    op.create_index("ix_connection_syncs_connection_id_started_at", "connection_syncs", ["connection_id", "started_at"])
    op.create_index("ix_connection_syncs_organization_id", "connection_syncs", ["organization_id"])

    op.create_table(
        "connector_agent_keys",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("connection_id", sa.BigInteger(), nullable=False),
        sa.Column("key_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_ip", postgresql.INET(), nullable=True),
        sa.ForeignKeyConstraint(
            ["connection_id"], ["connections.id"], name=op.f("fk_connector_agent_keys_connection_id_connections"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_connector_agent_keys_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name=op.f("fk_connector_agent_keys_organization_id_organizations"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connector_agent_keys")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_connector_agent_keys_key_hash")),
    )  # fmt: skip
    op.create_index("ix_connector_agent_keys_connection_id", "connector_agent_keys", ["connection_id"])

    op.create_table(
        "oauth_grants",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("provider", sa.String(length=12), nullable=False),
        sa.Column("account_email", sa.String(length=254), nullable=False),
        sa.Column("refresh_token_ct", sa.LargeBinary(), nullable=False),
        sa.Column("key_version", sa.SmallInteger(), nullable=False),
        sa.Column("scopes", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name=op.f("fk_oauth_grants_organization_id_organizations"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_oauth_grants_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_oauth_grants")),
    )  # fmt: skip
    op.create_index("ix_oauth_grants_organization_id_user_id", "oauth_grants", ["organization_id", "user_id"])


def downgrade() -> None:
    op.drop_index("ix_oauth_grants_organization_id_user_id", table_name="oauth_grants")
    op.drop_table("oauth_grants")
    op.drop_index("ix_connector_agent_keys_connection_id", table_name="connector_agent_keys")
    op.drop_table("connector_agent_keys")
    op.drop_index("ix_connection_syncs_organization_id", table_name="connection_syncs")
    op.drop_index("ix_connection_syncs_connection_id_started_at", table_name="connection_syncs")
    op.drop_table("connection_syncs")
    op.drop_index(
        "ix_connections_next_sync_at", table_name="connections", postgresql_where=sa.text("sync_interval <> 'manual'")
    )
    for column in (
        "row_count",
        "table_count",
        "last_sync_error",
        "last_sync_status",
        "last_synced_at",
        "next_sync_at",
        "sync_interval",
    ):
        op.drop_column("connections", column)  # fmt: skip
