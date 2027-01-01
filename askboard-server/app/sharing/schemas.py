"""Request and reply shapes of the share dialog's API (plan 06 sections 6.1 to 6.3)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.dashboards.schemas import DashboardFilterOut, DashboardTileOut, DashboardViewInfo

# --- People (6.1) -----------------------------------------------------------------------------------------------


class AccessPersonOut(BaseModel):
    user_id: int
    name: str
    email: str
    level: str | None = Field(description="view, edit, owner, or null when not added.")
    roles: list[str]
    role_can_open: bool
    role_can_edit: bool


class AccessRoleOut(BaseModel):
    role_id: int
    name: str
    level: str


class AccessOut(BaseModel):
    owner: AccessPersonOut | None
    users: list[AccessPersonOut]
    roles: list[AccessRoleOut]
    inherited: list[AccessRoleOut]


class AccessLevelIn(BaseModel):
    level: Literal["view", "edit"]


class AccessRemovedOut(BaseModel):
    removed: bool


# --- Share options (6.2) -------------------------------------------------------------------------------------------


class ShareRoleOut(BaseModel):
    id: int
    name: str
    is_system: bool
    row_rules: list[dict[str, Any]]
    can_open: bool = Field(description="Whether the role can open boards at all (a link with it shows nothing).")


class ViewerColumnOut(BaseModel):
    name: str
    type: str
    charts: int
    missing: list[str] = Field(description="Titles of the charts whose dataset doesn't have this column.")


class ViewerOptionsOut(BaseModel):
    chart_count: int
    columns: list[ViewerColumnOut]


class ShareOptionsOut(BaseModel):
    roles: list[ShareRoleOut]
    default_role_id: int | None
    max_expiry_days: int
    features: dict[str, bool] = Field(description="public and embed: whether the workspace allows them.")
    viewer: ViewerOptionsOut


# --- Links and embeds (6.3) ---------------------------------------------------------------------------------------


class ShareLinkRoleOut(BaseModel):
    id: int
    name: str
    row_rules: list[dict[str, Any]]


class ShareLinkPersonOut(BaseModel):
    id: int
    name: str


class ViewerRows(BaseModel):
    enabled: bool = False
    columns: list[str] = Field(default_factory=list)


class ShareLinkOut(BaseModel):
    id: int
    kind: str
    name: str | None
    url: str
    code: str | None = Field(description="Embeds: the <iframe> snippet.")
    role: ShareLinkRoleOut | None
    filters_mode: str
    filter_state: dict[str, Any]
    has_password: bool
    expires_at: datetime | None
    allow_download: bool
    trusted_origins: list[str]
    viewer_rows: ViewerRows
    secret_rotated_at: datetime | None
    is_enabled: bool
    status: str = Field(description="active, off or expired.")
    count_opens: bool
    open_count: int
    last_opened_at: datetime | None
    created_by: ShareLinkPersonOut | None
    created_at: datetime
    updated_at: datetime


class ShareLinkSavedOut(ShareLinkOut):
    secret: str | None = Field(None, description="Embeds with per-viewer rows: the new secret, shown once here.")


ExpiresIn = Literal["5h", "1d", "5d", "10d", "1m", "never"]
FiltersMode = Literal["editable", "locked", "fixed"]


class ShareLinkIn(BaseModel):
    kind: Literal["public", "embed"]
    name: str | None = Field(None, max_length=80)
    role_id: int
    filters_mode: FiltersMode = "editable"
    filter_state: dict[str, Any] | None = Field(None, description="locked: the creator's filter values.")
    password: str | None = Field(None, max_length=200)
    expires_in: ExpiresIn = "never"
    allow_download: bool = False
    trusted_origins: list[str] = Field(default_factory=list, max_length=50)
    viewer_rows: ViewerRows | None = None


class ShareLinkPatch(BaseModel):
    """Any create field but `kind`; `password: null` removes the password. `is_enabled` turns off or on."""

    name: str | None = Field(None, max_length=80)
    role_id: int | None = None
    filters_mode: FiltersMode | None = None
    filter_state: dict[str, Any] | None = None
    password: str | None = Field(None, max_length=200)
    expires_in: ExpiresIn | None = None
    allow_download: bool | None = None
    trusted_origins: list[str] | None = Field(None, max_length=50)
    viewer_rows: ViewerRows | None = None
    is_enabled: bool | None = None


class ShareLinkDeletedOut(BaseModel):
    id: int
    deleted: bool


class EmbedSecretOut(BaseModel):
    secret: str
    rotated_at: datetime | None = None


class PreviewViewerIn(BaseModel):
    rows: dict[str, Any] = Field(description='A value for each limited column, e.g. {"store_id": 42}.')


class PreviewViewerOut(BaseModel):
    url: str


# --- TV screens (6.6) -------------------------------------------------------------------------------------------


class TvCodeOut(BaseModel):
    code: str = Field(description="6 characters, no look-alikes (0, O, 1, I, L).")
    claim: str = Field(description="The secret the TV polls /public/tv/claim with (43 characters).")
    expires_in: int = Field(description="Seconds until the code stops working (600).")


class TvClaimIn(BaseModel):
    claim: str = Field(max_length=128)


class TvClaimOut(BaseModel):
    token: str | None = Field(description="The TV's device token, once someone has added it; null until then.")


class TvRoleOut(BaseModel):
    id: int
    name: str


class TvDashboardOut(BaseModel):
    id: int
    name: str
    slug: str


class TvPersonOut(BaseModel):
    id: int
    name: str


class TvScreenOut(BaseModel):
    id: int
    name: str
    status: Literal["waiting", "paused", "needs_setup", "offline", "playing"]
    is_enabled: bool
    role: TvRoleOut | None
    page_seconds: int
    refresh_minutes: int
    dashboards: list[TvDashboardOut]
    configured_by: TvPersonOut | None = Field(description="The member whose playlist the TV plays.")
    last_seen_at: datetime | None
    paired_at: datetime | None
    created_at: datetime


class TvScreenIn(BaseModel):
    code: str = Field(max_length=16)
    name: str = Field(max_length=200)
    dashboard_ids: list[int] = Field(max_length=100)
    page_seconds: int | None = None
    refresh_minutes: int | None = None
    role_id: int | None = None


class TvScreenPatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    dashboard_ids: list[int] | None = Field(None, max_length=100)
    page_seconds: int | None = None
    refresh_minutes: int | None = None
    role_id: int | None = None
    is_enabled: bool | None = None


class TvConnectIn(BaseModel):
    code: str = Field(max_length=16)


class TvScreenDeletedOut(BaseModel):
    id: int
    deleted: bool


class TvOptionsRoleOut(BaseModel):
    id: int
    name: str
    is_system: bool
    can_open: bool


class TvOptionsOut(BaseModel):
    roles: list[TvOptionsRoleOut]
    default_role_id: int | None
    page_seconds: list[int]
    refresh_minutes: list[int]
    default_page_seconds: int
    default_refresh_minutes: int
    max_dashboards: int
    max_screens: int
    screens: int


class TvPlaylistScreenOut(BaseModel):
    name: str
    is_enabled: bool
    page_seconds: int
    refresh_minutes: int


class TvPlaylistDashboardOut(BaseModel):
    id: int
    dashboard: DashboardViewInfo
    tiles: list[DashboardTileOut]
    filters: list[DashboardFilterOut]


class TvPlaylistOut(BaseModel):
    screen: TvPlaylistScreenOut
    locale: str
    currency: str
    dashboards: list[TvPlaylistDashboardOut] = Field(description="Empty while the TV is paused.")
    server_time: datetime
