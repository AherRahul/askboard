"""Team chat request and reply shapes (plan 13 section 6; field names as the plan gives them).

Every class name starts with `Chat` so the OpenAPI component names stay unique across the app. Fields added to the
plan's shapes are listed in the contract the web app builds against (and in the final report).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import UtcDatetime

NotifyLevel = Literal["all", "mentions", "none"]


class ChatBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Shared -----------------------------------------------------------------------------------------------------------


class ChatAuthorOut(ChatBase):
    id: int
    name: str
    initials: str
    left: bool = False


class ChatPersonOut(ChatBase):
    user_id: int
    name: str
    initials: str
    left: bool = False


class ChatMeStateOut(ChatBase):
    joined: bool
    role: str | None
    last_read_seq: int
    notify_level: str
    muted_until: UtcDatetime | None


class ChatConversationOut(ChatBase):
    id: int
    kind: str
    name: str | None
    slug: str | None
    title: str
    topic: str | None
    is_private: bool
    resource_type: str | None
    resource_id: int | None
    archived: bool
    member_count: int
    last_seq: int
    last_message_at: UtcDatetime | None
    people: list[ChatPersonOut]
    me: ChatMeStateOut
    unread: int
    mentions: int
    # Additional fields.
    is_default: bool = False
    created_by: ChatAuthorOut | None = None
    created_at: UtcDatetime
    archived_at: UtcDatetime | None = None
    resource_slug: str | None = None  # threads: the dashboard's address (the web opens dashboards by slug)


class ChatConversationDetailOut(ChatConversationOut):
    can_admin: bool
    # Additional fields.
    can_post: bool = False
    can_leave: bool = False
    can_add_people: bool = False
    can_archive: bool = False
    can_unarchive: bool = False


class ChatCardOut(ChatBase):
    dashboard_id: int
    item_key: str
    chart_id: int | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    title: str = ""


class ChatMessageOut(ChatBase):
    id: int
    seq: int
    conversation_id: int
    author: ChatAuthorOut | None
    text: str
    mentions: list[int]
    mentions_all: bool
    card: ChatCardOut | None
    source: str
    source_id: int | None = None
    source_name: str | None = None
    client_id: str | None = None
    edited_at: UtcDatetime | None
    deleted: bool
    created_at: UtcDatetime


class ChatMessagesPageOut(ChatBase):
    items: list[ChatMessageOut]
    has_more_before: bool
    has_more_after: bool
    last_seq: int
    conversation_id: int


# --- GET /chat/me (6.1) -----------------------------------------------------------------------------------------------


class ChatCanOut(ChatBase):
    read: bool
    post: bool
    create_channels: bool
    mention_all: bool
    manage: bool


class ChatMeSettingsOut(ChatBase):
    allow_dms: bool
    allow_group_dms: bool
    group_dm_max_members: int
    edit_window_minutes: int
    allow_delete_own: bool
    chart_cards_enabled: bool


class ChatStreamInfoOut(ChatBase):
    available: bool


class ChatMeOut(ChatBase):
    user_id: int
    organization_id: int
    support_session: bool
    can: ChatCanOut
    settings: ChatMeSettingsOut
    member_count: int
    stream: ChatStreamInfoOut


# --- Requests ---------------------------------------------------------------------------------------------------------


class ChatMeStateIn(BaseModel):
    notify_level: NotifyLevel | None = None
    muted_until: UtcDatetime | None = None


class ChatConversationPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    topic: str | None = None
    archived: bool | None = None
    me: ChatMeStateIn | None = None  # keys given are changed (muted_until null unmutes)


class ChatCardIn(BaseModel):
    dashboard_id: int
    item_key: str = Field(max_length=64)
    filters: dict[str, Any] | None = None


class ChatMessageIn(BaseModel):
    text: str = ""
    card: ChatCardIn | None = None
    client_id: str | None = Field(default=None, max_length=64)


class ChatMessageEditIn(BaseModel):
    text: str


class ChatReadIn(BaseModel):
    seq: int = Field(ge=0)


class ChatReadOut(ChatBase):
    last_read_seq: int


class ChatChannelCreateIn(BaseModel):
    name: str = ""
    topic: str | None = None
    is_private: bool = False
    member_ids: list[int] = Field(default_factory=list)


class ChatUserIdsIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list)


class ChatNotificationsReadIn(BaseModel):
    ids: list[int] | None = None
    all: bool = False


class ChatPreferencesIn(BaseModel):
    email_mentions: Literal["default", "delayed", "off"] | None = None
    push_enabled: bool | None = None
    receive_all_mentions: bool | None = None


# --- Lists and small replies ------------------------------------------------------------------------------------------


class ChatMemberOut(ChatBase):
    user_id: int
    name: str
    initials: str
    email: str
    role: str
    joined_at: UtcDatetime
    you: bool


class ChatBrowseChannelOut(ChatBase):
    id: int
    name: str
    title: str
    topic: str | None
    member_count: int
    joined: bool
    last_message_at: UtcDatetime | None
    archived: bool = False
    is_default: bool = False


class ChatLeftOut(ChatBase):
    left: bool


class ChatDeletedOut(ChatBase):
    deleted: bool


class ChatCandidateOut(ChatBase):
    id: int
    name: str
    email: str
    initials: str
    in_conversation: bool


class ChatAllOut(ChatBase):
    label: str
    count: int


class ChatCandidatesOut(ChatBase):
    people: list[ChatCandidateOut]
    all: ChatAllOut | None


class ChatUnreadRowOut(ChatBase):
    id: int
    last_seq: int
    last_read_seq: int
    unread: int
    mentions: int
    kind: str
    notify_level: str
    muted: bool = False


class ChatUnreadSummaryOut(ChatBase):
    conversations: list[ChatUnreadRowOut]
    badge: int
    mentions: int


class ChatNotificationOut(ChatBase):
    id: int
    kind: str
    conversation_id: int
    conversation_title: str
    message_seq: int
    actor: ChatAuthorOut | None
    snippet: str
    created_at: UtcDatetime
    read: bool
    # Additional fields.
    conversation_kind: str
    resource_type: str | None = None
    resource_id: int | None = None
    resource_slug: str | None = None
    message_id: int
    source: str = "user"
    source_name: str | None = None


class ChatUnreadCountOut(ChatBase):
    unread: int


# --- Settings (6.9) ---------------------------------------------------------------------------------------------------


class ChatSettingsValuesOut(ChatBase):
    allow_dms: bool
    allow_group_dms: bool
    group_dm_max_members: int
    allow_mention_all: bool
    mention_all_per_hour: int
    mention_all_per_day: int
    retention_days: int
    default_channels: list[int]
    edit_window_minutes: int
    allow_delete_own: bool
    email_default: str
    email_delay_minutes: int
    push_default: bool
    push_show_text: bool
    chart_cards_enabled: bool


class ChatSettingsIn(BaseModel):
    """Any subset of the settings; the values are checked by the service with the plan's messages."""

    model_config = ConfigDict(extra="allow")

    allow_dms: Any = None
    allow_group_dms: Any = None
    group_dm_max_members: Any = None
    allow_mention_all: Any = None
    mention_all_per_hour: Any = None
    mention_all_per_day: Any = None
    retention_days: Any = None
    default_channels: Any = None
    edit_window_minutes: Any = None
    allow_delete_own: Any = None
    email_default: Any = None
    email_delay_minutes: Any = None
    push_default: Any = None
    push_show_text: Any = None
    chart_cards_enabled: Any = None


class ChatPlanOut(ChatBase):
    history_days: int | None
    all_mentions_per_day: int | None
    group_dm_max_members: int | None
    email: bool
    push: bool


class ChatSettingsChannelOut(ChatBase):
    id: int
    name: str
    is_private: bool
    archived: bool
    member_count: int
    last_message_at: UtcDatetime | None
    default: bool


class ChatKeyVersionOut(ChatBase):
    version: int
    created_at: UtcDatetime
    retired_at: UtcDatetime | None


class ChatKeyOut(ChatBase):
    current_version: int
    created_at: UtcDatetime
    rotating: bool
    versions: list[ChatKeyVersionOut]
    progress: int | None = None


class ChatKeyReplyOut(ChatBase):
    key: ChatKeyOut


class ChatUsageTotalsOut(ChatBase):
    messages: int = 0
    active_authors: int = 0
    active_readers: int = 0
    mentions: int = 0
    all_mentions: int = 0
    push_sent: int = 0
    push_failed: int = 0
    email_sent: int = 0
    email_failed: int = 0


class ChatUsageDayOut(ChatBase):
    day: date
    messages: int = 0
    active_authors: int = 0
    active_readers: int = 0
    mentions: int = 0
    all_mentions: int = 0


class ChatUsageOut(ChatBase):
    days: int
    totals: ChatUsageTotalsOut
    active_people: int
    channels: int
    series: list[ChatUsageDayOut]


class ChatSettingsOut(ChatBase):
    settings: ChatSettingsValuesOut
    effective: ChatSettingsValuesOut
    plan: ChatPlanOut
    channels: list[ChatSettingsChannelOut]
    key: ChatKeyOut
    usage: ChatUsageOut


class ChatWorkspaceDefaultsOut(ChatBase):
    email: str
    push: bool
    email_delay_minutes: int


class ChatPlanFeaturesOut(ChatBase):
    email: bool
    push: bool


class ChatPreferencesOut(ChatBase):
    email_mentions: str
    email_effective: str
    push_enabled: bool
    receive_all_mentions: bool
    workspace_defaults: ChatWorkspaceDefaultsOut
    plan: ChatPlanFeaturesOut


# --- Chart cards (6.10) -----------------------------------------------------------------------------------------------


class ChatChartTileOut(ChatBase):
    item_key: str
    chart_id: int | None
    title: str
    chart_type: str | None


class ChatChartCandidateOut(ChatBase):
    dashboard_id: int
    dashboard_name: str
    dashboard_slug: str
    tiles: list[ChatChartTileOut]


class ChatCardViewOut(ChatBase):
    status: str  # ok, gone, no_access, off
    card: ChatCardOut
    dashboard_name: str | None = None
    dashboard_slug: str | None = None
    tile: dict[str, Any] | None = None
    data: dict[str, Any] | None = None
