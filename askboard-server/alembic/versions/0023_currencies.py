"""Currencies and exchange rates: the `exchange_rates` table, the workspace's rate settings and money column tags.

- `exchange_rates`: "1 <base> = <rate> <currency> from <effective_on>", one row per currency and day.
- `workspace_preferences`: `fx_base` (the base every rate is quoted against, set with the first rate), `fx_rate_mode`
  (row_date or latest), and the optional daily feed's switch and last run.
- `dataset_columns`: `currency_code` (every row in one currency) or `currency_column` (a column holding each row's
  code). Untagged columns are never converted, so existing charts read exactly as before.

Revision ID: 0023_currencies
Revises: 0022_feature_names
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0023_currencies"
down_revision = "0022_feature_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exchange_rates",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.Numeric(24, 10), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("source", sa.String(8), server_default="manual", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_exchange_rates_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_exchange_rates_created_by_users", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_exchange_rates_updated_by_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_exchange_rates"),
        sa.UniqueConstraint(
            "organization_id",
            "currency",
            "effective_on",
            name="uq_exchange_rates_organization_id_currency_effective_on",
        ),
        sa.CheckConstraint("rate > 0", name="ck_exchange_rates_rate_positive"),
        sa.CheckConstraint("source IN ('manual', 'import', 'feed')", name="ck_exchange_rates_source"),
    )

    op.add_column("workspace_preferences", sa.Column("fx_base", sa.String(3), nullable=True))
    op.add_column(
        "workspace_preferences",
        sa.Column("fx_rate_mode", sa.String(16), server_default="row_date", nullable=False),
    )
    op.add_column(
        "workspace_preferences",
        sa.Column("fx_feed_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("workspace_preferences", sa.Column("fx_feed_last_run_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("workspace_preferences", sa.Column("fx_feed_last_error", sa.Text(), nullable=True))

    op.add_column("dataset_columns", sa.Column("currency_code", sa.String(3), nullable=True))
    op.add_column("dataset_columns", sa.Column("currency_column", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("dataset_columns", "currency_column")
    op.drop_column("dataset_columns", "currency_code")
    for column in ("fx_feed_last_error", "fx_feed_last_run_at", "fx_feed_enabled", "fx_rate_mode", "fx_base"):
        op.drop_column("workspace_preferences", column)
    op.drop_table("exchange_rates")
