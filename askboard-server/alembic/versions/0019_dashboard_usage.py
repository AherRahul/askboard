"""Dashboard usage (plan 13 part D, sections 4.13 and 5.10): opens per dashboard, day, page and person, and opens
per public link per day for the link card's sparkline. Counts only; rows older than 400 days are deleted nightly.

Revision ID: 0019_dashboard_usage
Revises: 0015_plans
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0019_dashboard_usage"
down_revision = "0015_plans"
branch_labels = ("usage",)
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dashboard_usage_daily",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("dashboard_id", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("tab_key", sa.String(16), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("opens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_opened_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_dashboard_usage_daily_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dashboard_id"],
            ["dashboards.id"],
            name="fk_dashboard_usage_daily_dashboard_id_dashboards",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_dashboard_usage_daily_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_dashboard_usage_daily"),
        # Nulls compare equal (Postgres 15+): one public row and one whole-dashboard row per day.
        sa.UniqueConstraint(
            "dashboard_id",
            "day",
            "tab_key",
            "user_id",
            name="uq_dashboard_usage_daily_dashboard_id_day_tab_key_user_id",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index("ix_dashboard_usage_daily_organization_id_day", "dashboard_usage_daily", ["organization_id", "day"])

    op.create_table(
        "share_link_opens_daily",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("share_link_id", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("opens", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_share_link_opens_daily_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["share_link_id"],
            ["share_links.id"],
            name="fk_share_link_opens_daily_share_link_id_share_links",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_share_link_opens_daily"),
        sa.UniqueConstraint("share_link_id", "day", name="uq_share_link_opens_daily_share_link_id_day"),
    )
    op.create_index(
        "ix_share_link_opens_daily_organization_id_day", "share_link_opens_daily", ["organization_id", "day"]
    )


def downgrade() -> None:
    op.drop_index("ix_share_link_opens_daily_organization_id_day", table_name="share_link_opens_daily")
    op.drop_table("share_link_opens_daily")
    op.drop_index("ix_dashboard_usage_daily_organization_id_day", table_name="dashboard_usage_daily")
    op.drop_table("dashboard_usage_daily")
