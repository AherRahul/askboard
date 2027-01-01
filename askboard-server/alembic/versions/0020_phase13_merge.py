"""Joins the phase 13 branches (team chat, documents and app connectors, dashboard usage) back into one head.

Revision ID: 0020_phase13_merge
Revises: 0016_team_chat, 0018_app_connectors, 0019_dashboard_usage
Create Date: 2026-12-25
"""

from __future__ import annotations

revision = "0020_phase13_merge"
down_revision = ("0016_team_chat", "0018_app_connectors", "0019_dashboard_usage")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
