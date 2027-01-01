"""Request and reply bodies of dashboard usage (plan 13 section 6.13).

`opens` always means every open, members and public together; `public_opens` is the public link and embed part.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class DashboardViewCountIn(BaseModel):
    tab_key: str | None = Field(
        None,
        max_length=16,
        description='The page shown for 3 seconds: "" is the first tab, a key is a tab, null is a cover page.',
    )


class DashboardViewCountOut(BaseModel):
    counted: bool = Field(description="False when the same person opened it within the last 30 minutes.")


class UsageTotals(BaseModel):
    opens: int
    people: int
    public_opens: int
    public_last_opened_at: datetime | None


class UsageDay(BaseModel):
    day: date
    opens: int
    public_opens: int


class UsagePerson(BaseModel):
    user_id: int
    name: str
    opens: int
    last_opened_at: datetime


class UsageTab(BaseModel):
    tab_key: str
    name: str
    views: int


class DashboardUsageOut(BaseModel):
    days: int
    totals: UsageTotals
    series: list[UsageDay]
    people: list[UsagePerson]
    tabs: list[UsageTab]


class WorkspaceUsageItem(BaseModel):
    dashboard_id: int
    name: str
    slug: str
    opens: int
    people: int
    last_opened_at: datetime | None
    spark: list[int] = Field(description="Opens per day for the last 30 days, oldest first.")


class NeverOpenedItem(BaseModel):
    dashboard_id: int
    name: str
    slug: str


class WorkspaceUsageOut(BaseModel):
    days: int
    counting_since: date | None
    counting_days: int
    items: list[WorkspaceUsageItem]
    never_opened: list[NeverOpenedItem] | None = Field(
        description="Boards nobody opened in 90 days; null until counting has run for 90 days."
    )


class LinkUsageDay(BaseModel):
    day: date
    opens: int


class LinkUsageOut(BaseModel):
    days: int
    series: list[LinkUsageDay]
