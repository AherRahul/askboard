/**
 * The Team chat stream's side of the cache (plan 13, 4.7): what each server-sent event changes, the catch-up after a
 * gap, and whether this tab's stream is open. ChatLive (chat-live.tsx) owns the connection.
 */
import { QueryClient } from '@tanstack/react-query';
import { useSyncExternalStore } from 'react';
import { applyRead, chatKeys, getMessages } from './chat-api';
import { conversationAfterMessage, summaryAfterMessage, withChanged, withDeleted, withNewer } from './chat-logic';
import type { IConversation, IMessage, IMessageList, IUnreadSummary } from './chat-types';

/** Fallback polling of the unread summary while no stream is open (4.7). */
export const POLL_MS = 15_000;
export const STREAM_PATH = '/api/v2/chat/stream';
export const EVENTS = [
  'message.created',
  'message.updated',
  'message.deleted',
  'conversation.updated',
  'conversation.read',
  'notification.created',
  'unread.changed'
] as const;

// ── Whether the stream is open, for anyone who wants to know ────────────────────────────────────

let connected = false;

export function isConnected(): boolean {
  return connected;
}
const listeners = new Set<() => void>();

export function setConnected(value: boolean): void {
  if (connected === value) return;
  connected = value;
  listeners.forEach((listener) => listener());
}

/** True while this tab's stream is open. */
export function useStreamConnected(): boolean {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => connected
  );
}

// ── Applying events to the cache ────────────────────────────────────────────────────────────────

interface IMessageEvent {
  conversation_id: number;
  seq: number;
  message?: IMessage;
  message_id?: number;
}

function forThread(
  client: QueryClient,
  conversationId: number,
  change: (thread: IConversation) => IConversation
): void {
  client.setQueriesData<IConversation | null>({ queryKey: ['chat', 'thread'] }, (thread) =>
    thread && thread.id === conversationId ? change(thread) : thread
  );
}

function onMessageCreated(client: QueryClient, event: IMessageEvent, meId: number): void {
  const message = event.message;
  if (!message) {
    void catchUpConversation(client, event.conversation_id);
    return;
  }
  client.setQueryData<IMessageList>(chatKeys.messages(event.conversation_id), (list) =>
    list ? withNewer(list, [message]) : list
  );
  const list = client.getQueryData<IConversation[]>(chatKeys.conversations);
  if (list && !list.some((c) => c.id === event.conversation_id)) {
    // A conversation the list doesn't have yet (someone started a DM with the member): read the list again.
    void client.invalidateQueries({ queryKey: chatKeys.conversations });
  } else {
    client.setQueryData<IConversation[]>(chatKeys.conversations, (rows) =>
      rows?.map((c) => (c.id === event.conversation_id ? conversationAfterMessage(c, message, meId) : c))
    );
  }
  client.setQueryData<IConversation>(chatKeys.conversation(event.conversation_id), (c) =>
    c ? conversationAfterMessage(c, message, meId) : c
  );
  forThread(client, event.conversation_id, (thread) => conversationAfterMessage(thread, message, meId));
  const summary = client.getQueryData<IUnreadSummary>(chatKeys.unread);
  if (summary && summary.conversations.some((c) => c.id === event.conversation_id)) {
    client.setQueryData(chatKeys.unread, summaryAfterMessage(summary, event.conversation_id, message, meId));
  } else {
    void client.invalidateQueries({ queryKey: chatKeys.unread });
  }
}

function onMessageUpdated(client: QueryClient, event: IMessageEvent): void {
  if (!event.message) return;
  const message = event.message;
  client.setQueryData<IMessageList>(chatKeys.messages(event.conversation_id), (list) =>
    list ? withChanged(list, message) : list
  );
  void client.invalidateQueries({ queryKey: chatKeys.card(message.id) });
}

function onMessageDeleted(client: QueryClient, event: IMessageEvent): void {
  const at = new Date().toISOString();
  client.setQueryData<IMessageList>(chatKeys.messages(event.conversation_id), (list) =>
    list ? withDeleted(list, event.seq, at) : list
  );
}

function onConversationUpdated(client: QueryClient, event: { conversation_id: number }): void {
  void client.invalidateQueries({ queryKey: chatKeys.conversations });
  void client.invalidateQueries({ queryKey: chatKeys.conversation(event.conversation_id) });
  void client.invalidateQueries({ queryKey: chatKeys.members(event.conversation_id) });
  void client.invalidateQueries({ queryKey: ['chat', 'channels'] });
  void client.invalidateQueries({ queryKey: ['chat', 'thread'] });
  void client.invalidateQueries({ queryKey: chatKeys.settings });
}

export function handleChatEvent(client: QueryClient, name: string, data: unknown, meId: number): void {
  const event = (data ?? {}) as Record<string, unknown>;
  switch (name) {
    case 'message.created':
      onMessageCreated(client, event as unknown as IMessageEvent, meId);
      break;
    case 'message.updated':
      onMessageUpdated(client, event as unknown as IMessageEvent);
      break;
    case 'message.deleted':
      onMessageDeleted(client, event as unknown as IMessageEvent);
      break;
    case 'conversation.updated':
      onConversationUpdated(client, event as unknown as { conversation_id: number });
      break;
    case 'conversation.read':
      applyRead(client, Number(event.conversation_id), Number(event.last_read_seq));
      forThread(client, Number(event.conversation_id), (thread) => ({ ...thread, unread: 0, mentions: 0 }));
      break;
    case 'notification.created':
      void client.invalidateQueries({ queryKey: chatKeys.notifications });
      void client.invalidateQueries({ queryKey: chatKeys.unread });
      break;
    case 'unread.changed': {
      // The totals now, the per-conversation numbers with the summary read again.
      client.setQueryData<IUnreadSummary>(chatKeys.unread, (summary) =>
        summary
          ? {
              ...summary,
              badge: Number(event.badge ?? summary.badge),
              mentions: Number(event.mentions ?? summary.mentions)
            }
          : summary
      );
      void client.invalidateQueries({ queryKey: chatKeys.unread });
      void client.invalidateQueries({ queryKey: chatKeys.notifications });
      break;
    }
  }
}

// ── Catching up after a gap ─────────────────────────────────────────────────────────────────────

/** The newer messages of one cached conversation, merged into its list. */
export async function catchUpConversation(client: QueryClient, conversationId: number): Promise<void> {
  const list = client.getQueryData<IMessageList>(chatKeys.messages(conversationId));
  if (!list) return;
  try {
    const page = await getMessages(conversationId, { after_seq: list.last_seq, limit: 100 });
    client.setQueryData<IMessageList>(chatKeys.messages(conversationId), (current) =>
      current ? withNewer(current, page.items) : current
    );
    // More than a page was missed: start the list again from the newest page.
    if (page.has_more_after) void client.resetQueries({ queryKey: chatKeys.messages(conversationId) });
  } catch {
    // The next event or poll tries again.
  }
}

/** After the stream was closed for a while: read the lists again and fill every cached conversation. */
export function catchUpAll(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: chatKeys.unread });
  void client.invalidateQueries({ queryKey: chatKeys.conversations });
  void client.invalidateQueries({ queryKey: chatKeys.notifications });
  for (const [key] of client.getQueriesData<IMessageList>({ queryKey: ['chat', 'messages'] })) {
    const id = Number(key[2]);
    if (id > 0) void catchUpConversation(client, id);
  }
}

/** While polling: a conversation whose summary row is ahead of its cached list fetches the newer messages. */
export function followSummary(client: QueryClient, summary: IUnreadSummary): void {
  for (const row of summary.conversations) {
    const list = client.getQueryData<IMessageList>(chatKeys.messages(row.id));
    if (list && row.last_seq > list.last_seq) void catchUpConversation(client, row.id);
  }
}
