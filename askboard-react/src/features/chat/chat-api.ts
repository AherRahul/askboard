/**
 * Team chat requests (plan 13, section 6) and their query keys.
 *
 * Every key starts with "chat", so switching chat off or signing out clears them together. The message list of a
 * conversation is one cached object (every page loaded so far, plan 13 4.3 `seq` paging) that the stream, Send and
 * "load older" all merge into, so it is never refetched as a whole: `staleTime: Infinity`.
 */
import { keepPreviousData, QueryClient, useQuery } from '@tanstack/react-query';
import { api, requestPage, unwrap } from '../../shared/api/client';
import { conversationAfterRead, listFromPage, summaryAfterRead, withUnread } from './chat-logic';
import type {
  IBrowseChannel,
  ICardRender,
  IChartCandidate,
  IChartCard,
  IChatMe,
  IChatPreferences,
  IChatSettingsReply,
  IChatSettingsValues,
  IConversation,
  IMember,
  IMentionCandidates,
  IMessage,
  IMessageList,
  IMessagePage,
  INotification,
  INotificationsMeta,
  IUnreadSummary,
  NotifyLevel
} from './chat-types';

// ── Query keys ──────────────────────────────────────────────────────────────────────────────────

export const CHAT_KEY = ['chat'] as const;
export const chatKeys = {
  me: ['chat', 'me'] as const,
  conversations: ['chat', 'conversations'] as const,
  conversation: (id: number) => ['chat', 'conversation', id] as const,
  messages: (id: number) => ['chat', 'messages', id] as const,
  // The shell's top bar reads this key too (plan 00, 3.16).
  unread: ['chat', 'unread-summary'] as const,
  notifications: ['chat', 'notifications'] as const,
  channels: (q: string) => ['chat', 'channels', q] as const,
  candidates: (q: string, conversationId: number | null) => ['chat', 'mention-candidates', q, conversationId] as const,
  settings: ['chat', 'settings'] as const,
  preferences: ['chat', 'preferences'] as const,
  charts: (q: string) => ['chat', 'chart-candidates', q] as const,
  thread: (dashboardId: number) => ['chat', 'thread', 'dashboard', dashboardId] as const,
  members: (id: number) => ['chat', 'members', id] as const,
  card: (messageId: number) => ['chat', 'card', messageId] as const
};

// ── Reading ─────────────────────────────────────────────────────────────────────────────────────

/**
 * The typed client checks every path, its parameters and each request body against the server's OpenAPI. Replies
 * are read as this feature's own types, which are narrower in places (string unions where the server says `string`).
 */
function as<T>(request: Promise<unknown>): Promise<T> {
  return request as Promise<T>;
}

const conversationPath = (id: number) => ({ params: { path: { conversation_id: id } } });
const messagePath = (id: number) => ({ params: { path: { message_id: id } } });

export const getChatMe = (): Promise<IChatMe> => as(unwrap(api.GET('/api/v2/chat/me')));

/** `GET /chat/me`: rights and settings; its first call sets chat up and joins the default channels (6.1). */
export function useChatMe(enabled = true) {
  return useQuery({ queryKey: chatKeys.me, queryFn: getChatMe, enabled, staleTime: 60_000 });
}

export function useConversations(enabled = true) {
  return useQuery({
    queryKey: chatKeys.conversations,
    queryFn: () => as<IConversation[]>(unwrap(api.GET('/api/v2/chat/conversations'))),
    enabled,
    staleTime: 30_000
  });
}

export function useConversation(id: number | null) {
  return useQuery({
    queryKey: chatKeys.conversation(id ?? 0),
    queryFn: () =>
      as<IConversation>(unwrap(api.GET('/api/v2/chat/conversations/{conversation_id}', conversationPath(id!)))),
    enabled: id !== null,
    retry: false
  });
}

export function getMessages(
  id: number,
  params: { limit?: number; before_seq?: number; after_seq?: number; around_seq?: number } = {}
): Promise<IMessagePage> {
  return as(
    unwrap(
      api.GET('/api/v2/chat/conversations/{conversation_id}/messages', {
        params: { path: { conversation_id: id }, query: { limit: 50, ...params } }
      })
    )
  );
}

/** The newest 50 messages, then older pages and live ones merged into the same cached list. */
export function useMessages(id: number | null) {
  return useQuery({
    queryKey: chatKeys.messages(id ?? 0),
    queryFn: async (): Promise<IMessageList> => listFromPage(await getMessages(id!)),
    enabled: id !== null,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false
  });
}

/** Active members of a conversation (added by the server): the members popover and mention chip names. */
export function useMembers(id: number | null, enabled = true) {
  return useQuery({
    queryKey: chatKeys.members(id ?? 0),
    queryFn: () =>
      as<IMember[]>(unwrap(api.GET('/api/v2/chat/conversations/{conversation_id}/members', conversationPath(id!)))),
    enabled: enabled && id !== null,
    staleTime: 60_000,
    retry: false
  });
}

/** A chart card drawn as the reader (added by the server): the tile, its data, or why it can't show. */
export function useCardRender(messageId: number | null, enabled = true) {
  return useQuery({
    queryKey: chatKeys.card(messageId ?? 0),
    queryFn: () => as<ICardRender>(unwrap(api.GET('/api/v2/chat/messages/{message_id}/card', messagePath(messageId!)))),
    enabled: enabled && messageId !== null && messageId > 0,
    staleTime: 60_000,
    retry: false
  });
}

export const getUnreadSummary = (): Promise<IUnreadSummary> => as(unwrap(api.GET('/api/v2/chat/unread-summary')));

/**
 * The bell badge and the sidebar dot (3.6). With the stream open the events keep it fresh; `pollMs` is the fallback
 * when the stream isn't available (4.7: every 15 s).
 */
export function useUnreadSummary(enabled: boolean, pollMs: number | false = false) {
  return useQuery({
    queryKey: chatKeys.unread,
    queryFn: getUnreadSummary,
    enabled,
    refetchInterval: pollMs,
    staleTime: 10_000
  });
}

/** One page of notifications with its `meta` (`unread`, `next_before`), which the typed envelope leaves out. */
export function getNotifications(before?: number | string | null) {
  const query = before === undefined || before === null ? '' : `?before=${encodeURIComponent(String(before))}`;
  return requestPage<INotification[], INotificationsMeta>(`/api/v2/chat/notifications${query}`);
}

export function useBrowseChannels(q: string, enabled: boolean) {
  return useQuery({
    queryKey: chatKeys.channels(q),
    queryFn: () =>
      as<IBrowseChannel[]>(unwrap(api.GET('/api/v2/chat/channels', { params: { query: { q: q || undefined } } }))),
    enabled,
    placeholderData: keepPreviousData
  });
}

export function useMentionCandidates(q: string, conversationId: number | null, enabled: boolean, limit = 8) {
  return useQuery({
    queryKey: chatKeys.candidates(q, conversationId),
    queryFn: () =>
      as<IMentionCandidates>(
        unwrap(
          api.GET('/api/v2/chat/mention-candidates', {
            params: { query: { q, limit, conversation_id: conversationId ?? undefined } }
          })
        )
      ),
    enabled,
    placeholderData: keepPreviousData,
    staleTime: 30_000
  });
}

export function useChartCandidates(q: string, enabled: boolean) {
  return useQuery({
    queryKey: chatKeys.charts(q),
    queryFn: () =>
      as<IChartCandidate[]>(
        unwrap(api.GET('/api/v2/chat/chart-candidates', { params: { query: { q: q || undefined } } }))
      ),
    enabled,
    placeholderData: keepPreviousData,
    staleTime: 30_000
  });
}

export function useChatSettings(enabled: boolean) {
  return useQuery({
    queryKey: chatKeys.settings,
    queryFn: () => as<IChatSettingsReply>(unwrap(api.GET('/api/v2/chat/settings'))),
    enabled,
    retry: false
  });
}

export function usePreferences(enabled: boolean) {
  return useQuery({
    queryKey: chatKeys.preferences,
    queryFn: () => as<IChatPreferences>(unwrap(api.GET('/api/v2/chat/me/notification-preferences'))),
    enabled,
    retry: false
  });
}

/** The dashboard's comment thread, or null before its first comment (6.10). */
export function useDashboardThread(dashboardId: number, enabled: boolean) {
  return useQuery({
    queryKey: chatKeys.thread(dashboardId),
    queryFn: () =>
      as<IConversation | null>(
        unwrap(
          api.GET('/api/v2/chat/threads/dashboard/{dashboard_id}', {
            params: { path: { dashboard_id: dashboardId } }
          })
        )
      ),
    enabled,
    retry: false
  });
}

// ── Changing ────────────────────────────────────────────────────────────────────────────────────

/** A card as it is posted: the tile and the filters; the server fills in the chart and its title (contract). */
export interface ICardIn {
  dashboard_id: number;
  item_key: string;
  filters?: Record<string, unknown>;
}

export interface ISendBody {
  text: string;
  card?: ICardIn | null;
  client_id: string;
}

export const cardIn = (card: IChartCard): ICardIn => ({
  dashboard_id: card.dashboard_id,
  item_key: card.item_key,
  filters: card.filters
});

export const sendMessage = (conversationId: number, body: ISendBody): Promise<IMessage> =>
  as(
    unwrap(
      api.POST('/api/v2/chat/conversations/{conversation_id}/messages', { ...conversationPath(conversationId), body })
    )
  );

/** The first comment creates the dashboard's thread (6.10). */
export const sendComment = (dashboardId: number, body: ISendBody): Promise<IMessage> =>
  as(
    unwrap(
      api.POST('/api/v2/chat/threads/dashboard/{dashboard_id}/messages', {
        params: { path: { dashboard_id: dashboardId } },
        body
      })
    )
  );

export const editMessage = (id: number, text: string): Promise<IMessage> =>
  as(unwrap(api.PATCH('/api/v2/chat/messages/{message_id}', { ...messagePath(id), body: { text } })));

export const deleteMessage = (id: number): Promise<{ deleted: boolean }> =>
  as(unwrap(api.DELETE('/api/v2/chat/messages/{message_id}', messagePath(id))));

export const markRead = (conversationId: number, seq: number): Promise<{ last_read_seq: number }> =>
  as(
    unwrap(
      api.POST('/api/v2/chat/conversations/{conversation_id}/read', {
        ...conversationPath(conversationId),
        body: { seq }
      })
    )
  );

export const patchConversation = (
  id: number,
  body: {
    name?: string;
    topic?: string;
    archived?: boolean;
    me?: { notify_level?: NotifyLevel; muted_until?: string | null };
  }
): Promise<IConversation> =>
  as(unwrap(api.PATCH('/api/v2/chat/conversations/{conversation_id}', { ...conversationPath(id), body })));

export const createChannel = (body: {
  name: string;
  topic: string;
  is_private: boolean;
  member_ids: number[];
}): Promise<IConversation> => as(unwrap(api.POST('/api/v2/chat/channels', { body })));

export const joinChannel = (id: number): Promise<IConversation> =>
  as(unwrap(api.POST('/api/v2/chat/channels/{conversation_id}/join', conversationPath(id))));

export const leaveChannel = (id: number): Promise<{ left: boolean }> =>
  as(unwrap(api.POST('/api/v2/chat/channels/{conversation_id}/leave', conversationPath(id))));

export const addMembers = (id: number, userIds: number[]): Promise<IConversation> =>
  as(
    unwrap(
      api.POST('/api/v2/chat/conversations/{conversation_id}/members', {
        ...conversationPath(id),
        body: { user_ids: userIds }
      })
    )
  );

export const startConversation = (userIds: number[]): Promise<IConversation> =>
  as(unwrap(api.POST('/api/v2/chat/dms', { body: { user_ids: userIds } })));

export const markNotificationsRead = (body: { ids: number[] } | { all: true }): Promise<{ unread: number }> =>
  as(
    unwrap(
      api.POST('/api/v2/chat/notifications/read', {
        body: 'all' in body ? { all: true } : { ids: body.ids, all: false }
      })
    )
  );

export const saveChatSettings = (body: Partial<IChatSettingsValues>): Promise<IChatSettingsReply> =>
  as(unwrap(api.PUT('/api/v2/chat/settings', { body })));

export const rotateChatKey = (): Promise<{ key: IChatSettingsReply['key'] }> =>
  as(unwrap(api.POST('/api/v2/chat/settings/rotate-key')));

export const archiveChannel = (id: number, archived: boolean): Promise<unknown> =>
  archived
    ? unwrap(api.POST('/api/v2/chat/channels/{conversation_id}/archive', conversationPath(id)))
    : unwrap(api.POST('/api/v2/chat/channels/{conversation_id}/unarchive', conversationPath(id)));

export const savePreferences = (
  body: Partial<Pick<IChatPreferences, 'email_mentions' | 'push_enabled' | 'receive_all_mentions'>>
): Promise<IChatPreferences> => as(unwrap(api.PUT('/api/v2/chat/me/notification-preferences', { body })));

/**
 * A dashboard's slug from its id: dashboards open by slug, and there is no read by id, so the list is searched by the
 * name the chat reply gave (unarchived first, then archived). Null when it can't be found (deleted, no access).
 */
export async function findDashboardSlug(id: number, name: string | null): Promise<string | null> {
  for (const archived of [false, true]) {
    const params = new URLSearchParams({ page_size: '50', archived: String(archived) });
    if (name) params.set('q', name);
    const page = await requestPage<{ id: number; slug: string }[], unknown>(`/api/v2/dashboards?${params}`);
    const found = page.data.find((item) => item.id === id);
    if (found) return found.slug;
  }
  return null;
}

// ── Cache helpers ───────────────────────────────────────────────────────────────────────────────

/** After reading a conversation up to `seq`: its row, the summary (badge and dot) and the list lose their counts. */
export function applyRead(client: QueryClient, conversationId: number, seq: number): void {
  client.setQueryData<IUnreadSummary>(chatKeys.unread, (summary) =>
    summary ? summaryAfterRead(summary, conversationId, seq) : summary
  );
  client.setQueryData<IConversation[]>(chatKeys.conversations, (list) =>
    list?.map((c) => (c.id === conversationId ? conversationAfterRead(c, seq) : c))
  );
  client.setQueryData<IConversation>(chatKeys.conversation(conversationId), (c) =>
    c ? conversationAfterRead(c, seq) : c
  );
}

/** A new unread summary laid onto the conversation list's counts. */
export function applySummary(client: QueryClient, summary: IUnreadSummary): void {
  client.setQueryData(chatKeys.unread, summary);
  client.setQueryData<IConversation[]>(chatKeys.conversations, (list) => (list ? withUnread(list, summary) : list));
}

/** A conversation the member just joined, made or opened goes to the top of the list cache. */
export function rememberConversation(client: QueryClient, conversation: IConversation): void {
  client.setQueryData(chatKeys.conversation(conversation.id), conversation);
  client.setQueryData<IConversation[]>(chatKeys.conversations, (list) => {
    if (!list || conversation.kind === 'thread') return list;
    return list.some((c) => c.id === conversation.id)
      ? list.map((c) => (c.id === conversation.id ? { ...c, ...conversation } : c))
      : [conversation, ...list];
  });
}

/** A random UUID for a message being sent, so a retry is never posted twice (5.3 `client_id`). */
export function newClientId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  // Outside a secure context: a version 4 UUID from Math.random (good enough to tell retries apart).
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    return (char === 'x' ? random : (random & 0x3) | 0x8).toString(16);
  });
}
