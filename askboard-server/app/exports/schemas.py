"""Request and reply shapes of the exports API (plan 06 section 6.5) and the print page's calls (4.7).

Class names carry an Export or Print prefix so FastAPI never has to rename a clash in the OpenAPI document.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.dashboards.schemas import DashboardTileOut, DashboardViewInfo

# --- Requests -------------------------------------------------------------------------------------------------------


class ExportStateIn(BaseModel):
    """The page as the requester sees it."""

    tab: str | None = Field(default=None, description="The tab on screen (null: the first tab).")
    filters: dict[str, Any] = Field(default_factory=dict, description="Filter key -> value, as the data call sends.")
    cross_filters: list[dict[str, Any]] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict, description="What-if values on screen (plan 05 4.12).")
    tz: str | None = Field(default=None, description="The browser's time zone, for date filters and the 'Made' line.")
    currency: str | None = Field(default=None, description="The currency switcher's choice (null: the board's).")


class ExportPdfIn(BaseModel):
    paper: Literal["a4", "letter"] = "a4"
    orientation: Literal["landscape", "portrait"] = "landscape"
    colors: Literal["theme", "light"] = Field("theme", description="theme: as on screen; light: white pages.")
    cover: bool = Field(False, description="Start with the cover page (when the board has one).")
    filters_in_words: bool = Field(True, description="List the active filters on every page.")
    state: ExportStateIn = Field(default_factory=lambda: ExportStateIn())


class ExportCsvIn(BaseModel):
    kind: Literal["data", "rows"] = Field(description='"data": Chart data; "rows": Dataset rows.')
    dashboard_id: int | None = Field(None, description="The board the tile is on (left out: the saved chart).")
    item_key: str | None = Field(None, max_length=64, description="The tile on that board.")
    filters: dict[str, Any] = Field(default_factory=dict)
    cross_filters: list[dict[str, Any]] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict, description="What-if values on screen (plan 05 4.12).")
    tz: str | None = None
    currency: str | None = Field(None, description="Chart data in this currency (Dataset rows stay as stored).")


class PrintDataIn(BaseModel):
    tile_keys: list[str] | None = Field(None, description="Left out: every tile.")


# --- Replies --------------------------------------------------------------------------------------------------------


class ExportStarted(BaseModel):
    job_id: int
    status: str = Field(description="queued")


class ExportJobOut(BaseModel):
    job_id: int
    kind: str = Field(description="pdf, csv_data or csv_rows")
    status: str = Field(description="queued, running, done or failed")
    file_name: str | None
    row_count: int | None
    page_count: int | None
    truncated: bool = Field(description="A CSV stopped at the 100,000-row cap.")
    error: str | None
    download_url: str | None = Field(description="Signed, for the person or link that asked; set when done.")
    created_at: datetime
    finished_at: datetime | None
    expires_at: datetime | None = Field(description="When the file is deleted (24 hours after it was made).")


class PrintOptionsOut(BaseModel):
    paper: str
    orientation: str
    colors: str
    cover: bool
    filters_in_words: bool


class PrintDocumentOut(BaseModel):
    job_id: int
    dashboard: DashboardViewInfo
    tiles: list[DashboardTileOut]
    options: PrintOptionsOut
    tab: str | None
    filters_text: str = Field(description='The filters as a sentence, or "No filters".')
    made: str = Field(description='"Made 23-12-2026 14:05 Asia/Kolkata"')
    locale: str
    currency: str
    max_pages: int
