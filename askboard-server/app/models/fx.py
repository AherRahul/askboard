"""Exchange rates: what one unit of the workspace's base currency is worth in another currency, from a day onwards.

A row reads "1 <base> = <rate> <currency> from <effective_on>". The base is the workspace's `fx_base` preference
(app/models/workspace.py), so it isn't repeated on every row; changing the base re-bases every row in one go
(app/fx/rates.py). Rows come from people (manual), CSV files (import) or the optional daily feed (feed).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column


class ExchangeRate(OrgScoped, Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (
        UniqueConstraint("organization_id", "currency", "effective_on"),  # also the lookup index
        CheckConstraint("rate > 0", name="rate_positive"),
        CheckConstraint("source IN ('manual', 'import', 'feed')", name="source"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal] = mapped_column(Numeric(24, 10))
    effective_on: Mapped[date]
    source: Mapped[str] = mapped_column(String(8), default="manual", server_default="manual")
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
