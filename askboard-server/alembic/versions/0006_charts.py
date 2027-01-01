"""Charts: charts and chart favorites (plan 04 section 5).

Revision ID: 0006_charts
Revises: 0005_datasets
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006_charts"
down_revision = "0005_datasets"
branch_labels = None
depends_on = None

JSON_OBJECT = sa.text("'{}'::jsonb")
FALSE = sa.text("false")


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    target_table = target.split(".")[0]
    return sa.ForeignKeyConstraint(
        [column], [target], name=op.f(f"fk_{table}_{column}_{target_table}"), ondelete=ondelete
    )


def upgrade() -> None:
    op.create_table(
        "charts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("chart_type", sa.String(length=32), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), server_default=JSON_OBJECT, nullable=False),
        sa.Column("config_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("cache_timeout", sa.Integer(), nullable=True),
        sa.Column("is_certified", sa.Boolean(), server_default=FALSE, nullable=False),
        sa.Column("certified_by", sa.BigInteger(), nullable=True),
        sa.Column("certification_details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        _fk("charts", "organization_id", "organizations.id", "CASCADE"),
        _fk("charts", "dataset_id", "datasets.id", "RESTRICT"),
        _fk("charts", "certified_by", "users.id", "SET NULL"),
        _fk("charts", "created_by", "users.id", "SET NULL"),
        _fk("charts", "updated_by", "users.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_charts")),
    )
    op.create_index("ix_charts_organization_id_updated_at", "charts", ["organization_id", "updated_at"])
    op.create_index("ix_charts_organization_id_dataset_id", "charts", ["organization_id", "dataset_id"])
    op.create_index("ix_charts_organization_id_chart_type", "charts", ["organization_id", "chart_type"])
    op.create_index("ix_charts_organization_id_created_by", "charts", ["organization_id", "created_by"])
    op.create_index(
        "ix_charts_name_description_trgm",
        "charts",
        ["name", "description"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops", "description": "gin_trgm_ops"},
    )

    op.create_table(
        "chart_favorites",
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("chart_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        _ts("created_at"),
        _fk("chart_favorites", "organization_id", "organizations.id", "CASCADE"),
        _fk("chart_favorites", "chart_id", "charts.id", "CASCADE"),
        _fk("chart_favorites", "user_id", "users.id", "CASCADE"),
        sa.PrimaryKeyConstraint("chart_id", "user_id", name=op.f("pk_chart_favorites")),
    )
    op.create_index("ix_chart_favorites_organization_id_user_id", "chart_favorites", ["organization_id", "user_id"])


def downgrade() -> None:
    op.drop_index("ix_chart_favorites_organization_id_user_id", table_name="chart_favorites")
    op.drop_table("chart_favorites")
    op.drop_index("ix_charts_name_description_trgm", table_name="charts")
    op.drop_index("ix_charts_organization_id_created_by", table_name="charts")
    op.drop_index("ix_charts_organization_id_chart_type", table_name="charts")
    op.drop_index("ix_charts_organization_id_dataset_id", table_name="charts")
    op.drop_index("ix_charts_organization_id_updated_at", table_name="charts")
    op.drop_table("charts")
