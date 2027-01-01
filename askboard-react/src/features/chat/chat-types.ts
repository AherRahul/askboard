/**
 * Team chat shapes (plan 13, section 6), as the web app reads them. The server's replies are typed in
 * shared/api/schema.d.ts; these are the app's own names for them, kept in one place so the pure logic
 * (chat-logic.ts) and its tests need no generated types.
 */

export type ConversationKind = 'channel' | 'dm' | 'group' | 'thread';
export type NotifyLevel = 'all' | 'mentions' | 'none';
export type MessageSource = 'user' | 'alert' | 'report' | 'system';

/** `GET /chat/me` (6.1): rights, the browser's settings, the stream. */
export interface IChatMe {
  user_id: number;
  organization_id: number;
  support_session: boolean;
  can: { read: boolean; post: boolean; create_channels: boolean; mention_all: boolean; manage: boolean };
  settings: IChatEffectiveSettings;
  member_count: number;
  stream: { available: boolean };
}

/** The subset of the settings the browser needs (4.1). */
export interface IChatEffectiveSettings {
  allow_dms: boolean;
  allow_group_dms: boolean;
  group_dm_max_members: number;
  edit_window_minutes: number;
  allow_delete_own: boolean;
  chart_cards_enabled: boolean;
}

/** Another person of a DM or group (6.2 `people`). */
export interface IChatPerson {
  user_id: number;
  name: string;
  initials: string;
  /** No longer an active member of the workspace (4.2 "(left)"). */
  left?: boolean;
}

/** The member's own state in a conversation (6.2 `me`). */
export interface IMemberState {
  joined: boolean;
  role: string;
  last_read_seq: number;
  notify_level: NotifyLevel;
  muted_until: string | null;
}

/** One conversation (6.2, 6.3). */
export interface IConversation {
  id: number;
  kind: ConversationKind;
  name: string | null;
  slug: string | null;
  /** What the header shows: "#general", "Priya Shah", "Priya, Arun". */
  title: string;
  topic: string | null;
  is_private: boolean;
  resource_type: string | null;
  resource_id: number | null;
  archived: boolean;
  member_count: number;
  last_seq: number;
  last_message_at: string | null;
  people: IChatPerson[];
  me: IMemberState | null;
  unread: number;
  mentions: number;
  /** Default channels can't be left (4.2). */
  is_default?: boolean;
  created_by?: IMessageAuthor | null;
  created_at?: string;
  archived_at?: string | null;
  /** 6.3 only: channel admin or Manage Team chat, and what the member may do here (added by the server). */
  can_admin?: boolean;
  can_post?: boolean;
  can_leave?: boolean;
  can_add_people?: boolean;
  can_archive?: boolean;
  can_unarchive?: boolean;
}

/** `GET /chat/conversations/{id}/members` (added by the server): active members, by name. */
export interface IMember {
  user_id: number;
  name: string;
  initials: string;
  email: string;
  role: string;
  joined_at: string;
  you: boolean;
}

/** `GET /chat/messages/{id}/card` (added by the server): a chart card drawn as the reader. */
export interface ICardRender {
  status: 'ok' | 'gone' | 'no_access' | 'off';
  card: IChartCard;
  dashboard_name: string | null;
  dashboard_slug?: string | null;
  tile: Record<string, unknown> | null;
  data: Record<string, unknown> | null;
}

/** A chart card (4.5). */
export interface IChartCard {
  dashboard_id: number;
  item_key: string;
  chart_id: number | null;
  filters: Record<string, unknown>;
  title: string;
  /** Extra fields the server may add for drawing the card. */
  dashboard_name?: string | null;
  dashboard_slug?: string | null;
}

export interface IMessageAuthor {
  id: number;
  name: string;
  initials: string;
  left?: boolean;
}

/** One message (6.4). */
export interface IMessage {
  id: number;
  seq: number;
  author: IMessageAuthor | null;
  /** Mentions as tokens: `<@18>`, `<!all>`. Empty once deleted. */
  text: string;
  mentions: number[];
  mentions_all: boolean;
  card: IChartCard | null;
  source: MessageSource;
  /** The alert's or report's name, for "Alert" pills and notification lines. */
  source_name?: string | null;
  edited_at: string | null;
  deleted: boolean;
  created_at: string;
  client_id?: string | null;
  conversation_id?: number;
  source_id?: number | null;
}

/** A message waiting for the server, kept in the list until its copy arrives (3.2 "pending style"). */
export interface IPendingMessage extends IMessage {
  pending: 'sending' | 'failed';
}

export type ListMessage = IMessage | IPendingMessage;

/** `GET /chat/conversations/{id}/messages` (6.4). */
export interface IMessagePage {
  items: IMessage[];
  has_more_before: boolean;
  has_more_after: boolean;
  last_seq: number;
  conversation_id: number;
}

/** The messages of one conversation as the browser keeps them: every page loaded so far, in seq order. */
export interface IMessageList {
  items: ListMessage[];
  has_more_before: boolean;
  last_seq: number;
}

/** `GET /chat/mention-candidates` (6.7). */
export interface IMentionPerson {
  id: number;
  name: string;
  email: string;
  initials: string;
  in_conversation?: boolean;
}

export interface IMentionCandidates {
  people: IMentionPerson[];
  all: { label: string; count: number } | null;
}

/** `GET /chat/channels` (6.5). */
export interface IBrowseChannel {
  id: number;
  name: string;
  title: string;
  topic: string | null;
  member_count: number;
  joined: boolean;
  last_message_at: string | null;
  archived?: boolean;
  is_default?: boolean;
}

/** `GET /chat/unread-summary` (6.8). */
export interface IUnreadConversation {
  id: number;
  last_seq: number;
  last_read_seq: number;
  unread: number;
  mentions: number;
  kind: ConversationKind;
  notify_level: NotifyLevel;
  muted?: boolean;
}

export interface IUnreadSummary {
  conversations: IUnreadConversation[];
  badge: number;
  mentions: number;
}

export type NotificationKind = 'mention' | 'all' | 'dm' | 'group' | 'thread';

/** One row of the bell's list (6.8). */
export interface INotification {
  id: number;
  kind: NotificationKind;
  conversation_id: number;
  conversation_title: string;
  conversation_kind?: ConversationKind | null;
  message_seq: number;
  message_id?: number | null;
  actor: IMessageAuthor | null;
  snippet: string;
  created_at: string;
  read: boolean;
  /** "alert" or "report" when the message was posted for one (4.6). */
  source?: MessageSource | null;
  source_name?: string | null;
  /** Threads: the dashboard the comments belong to (3.9). */
  resource_type?: string | null;
  resource_id?: number | null;
  resource_slug?: string | null;
}

export interface INotificationsMeta {
  unread: number;
  next_before: number | string | null;
}

/** `GET /chat/settings` `settings` (6.9). */
export interface IChatSettingsValues {
  allow_dms: boolean;
  allow_group_dms: boolean;
  group_dm_max_members: number;
  edit_window_minutes: number;
  allow_delete_own: boolean;
  allow_mention_all: boolean;
  mention_all_per_hour: number;
  mention_all_per_day: number;
  email_default: 'immediate' | 'off';
  email_delay_minutes: number;
  push_default: boolean;
  push_show_text: boolean;
  retention_days: number;
  default_channels: number[];
  chart_cards_enabled: boolean;
}

export interface IChatPlanCaps {
  history_days: number | null;
  all_mentions_per_day: number | null;
  group_dm_max_members: number | null;
  email: boolean;
  push: boolean;
}

export interface IChatSettingsChannel {
  id: number;
  name: string;
  is_private: boolean;
  archived: boolean;
  member_count: number;
  last_message_at: string | null;
  default: boolean;
}

export interface IChatKeyState {
  current_version: number;
  created_at: string;
  rotating: boolean;
  /** 0 to 100 while older messages move to the new key. */
  progress?: number | null;
  versions: { version: number; created_at: string; retired_at: string | null }[];
}

export interface IChatUsageDay {
  day: string;
  messages: number;
  active_authors: number;
  active_readers?: number;
  mentions?: number;
  all_mentions?: number;
}

export interface IChatUsage {
  days: number;
  totals: {
    messages: number;
    active_authors: number;
    active_readers: number;
    mentions: number;
    all_mentions: number;
    push_sent: number;
    push_failed: number;
    email_sent: number;
    email_failed: number;
  };
  active_people: number;
  channels: number;
  series: IChatUsageDay[];
}

export interface IChatSettingsReply {
  settings: IChatSettingsValues;
  effective: Partial<IChatSettingsValues>;
  plan: IChatPlanCaps;
  channels: IChatSettingsChannel[];
  key: IChatKeyState;
  usage: IChatUsage;
}

/** `GET /chat/me/notification-preferences` (6.9). */
export type EmailMentions = 'default' | 'delayed' | 'off';

export interface IChatPreferences {
  email_mentions: EmailMentions;
  email_effective: string;
  push_enabled: boolean;
  receive_all_mentions: boolean;
  workspace_defaults: { email: string; push: boolean; email_delay_minutes: number };
  plan: { email: boolean; push: boolean };
}

/** `GET /chat/chart-candidates` (6.10). */
export interface IChartCandidateTile {
  item_key: string;
  chart_id: number | null;
  title: string;
  chart_type: string | null;
}

export interface IChartCandidate {
  dashboard_id: number;
  dashboard_name: string;
  dashboard_slug?: string | null;
  tiles: IChartCandidateTile[];
}
