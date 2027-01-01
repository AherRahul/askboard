"""Dashboard usage counts (plan 13 part D: sections 3.16, 4.13, 5.10 and 6.13).

Only counts are kept, never what anyone looked at, clicked or filtered (plan 13 4.13, "Not kept"):

- `dashboard_usage_daily`: opens per dashboard, day (in the workspace's timezone), page and person.
  `tab_key` null is the dashboard as a whole; `""` is the first tab (the address writes it `tab=`); any other
  value is a tab's stable key, so renaming a tab keeps its count. `user_id` null is a public link or embed
  visitor, who is never named. `last_opened_at` lets "Who opened it" show a real time, not just a day.
- `share_link_opens_daily`: opens per public link or embed per day, behind the link card's 30-day sparkline
  (plan 13 3.16). A separate table because a deleted link takes its own rows with it, while the dashboard's
  public opens above stay in the dashboard's history.

Rows older than 400 days are deleted nightly (`dataviz.usage.cleanup`).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, ForeignKey, Identity, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column


class DashboardUsageDaily(OrgScoped, Base):
    """Opens of one dashboard page on one day by one member (or by public visitors, `user_id` null)."""

    __tablename__ = "dashboard_usage_daily"
    __table_args__ = (
        # Postgres 15+: nulls compare equal, so the public row and the whole-dashboard row are one row each.
        UniqueConstraint("dashboard_id", "day", "tab_key", "user_id", postgresql_nulls_not_distinct=True),
        Index("ix_dashboard_usage_daily_organization_id_day", "organization_id", "day"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    tab_key: Mapped[str | None] = mapped_column(String(16))
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    opens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_opened_at: Mapped[datetime] = created_at_column()


class ShareLinkOpensDaily(OrgScoped, Base):
    """Opens of one public link or embed on one day (the link card's sparkline)."""

    __tablename__ = "share_link_opens_daily"
    __table_args__ = (
        UniqueConstraint("share_link_id", "day"),
        Index("ix_share_link_opens_daily_organization_id_day", "organization_id", "day"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    share_link_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("share_links.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    opens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
