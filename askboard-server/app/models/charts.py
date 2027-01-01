"""Charts (plan 04 section 5).

- `charts`: a saved visualization that answers one question from one dataset. `chart_type` is one of the
  35 registry keys (app/charts/registry.py) and `config` holds the slot state and the type's settings.
  `cache_timeout` None means the chart inherits its dataset's freshness.
- `chart_favorites`: the charts each member starred.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, Integer, String, Text, false, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

JSON_OBJECT = text("'{}'::jsonb")


class Chart(OrgScoped, Base):
    __tablename__ = "charts"
    __table_args__ = (
        Index("ix_charts_organization_id_updated_at", "organization_id", "updated_at"),
        Index("ix_charts_organization_id_dataset_id", "organization_id", "dataset_id"),
        Index("ix_charts_organization_id_chart_type", "organization_id", "chart_type"),
        Index("ix_charts_organization_id_created_by", "organization_id", "created_by"),
        # "Search charts..." matches name and description.
        Index(
            "ix_charts_name_description_trgm",
            "name",
            "description",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops", "description": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    chart_type: Mapped[str] = mapped_column(String(32))
    # RESTRICT: deleting a dataset deletes its charts first (the dataset's cascade hook), never silently.
    dataset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="RESTRICT"))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    config_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    cache_timeout: Mapped[int | None] = mapped_column(Integer)  # None = the dataset's freshness
    is_certified: Mapped[bool] = mapped_column(default=False, server_default=false())
    certified_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    certification_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ChartFavorite(OrgScoped, Base):
    __tablename__ = "chart_favorites"
    __table_args__ = (Index("ix_chart_favorites_organization_id_user_id", "organization_id", "user_id"),)

    chart_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("charts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_at_column()
