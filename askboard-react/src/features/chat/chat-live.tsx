/**
 * Live Team chat (plan 13, 4.7 and 7.2 item 5): one `EventSource` on `GET /chat/stream` per tab, mounted once in the
 * app shell. Each event updates the TanStack Query cache in place (chat-stream.ts: the message lists, the
 * conversation list, the unread summary behind the bell badge and the sidebar dot, the notifications), so every chat
 * surface on the page follows without its own connection.
 *
 * - The browser reconnects by itself after a dropped connection and sends `Last-Event-ID`, so the server replays
 *   what was missed (5 minutes). A refused connection (the 15-minute access cookie ran out, chat switched off) closes
 *   the source: one ordinary request then refreshes the session if it needs to, and a new source opens after a
 *   back-off, followed by a catch-up of the cached lists.
 * - While no stream is open (or `GET /chat/me` says `stream.available` is false) the unread summary is polled every
 *   15 s, and a conversation whose summary row moved past its cached list fetches the newer messages.
 */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { useSession } from '../session/session';
import { applySummary, chatKeys, getUnreadSummary, useUnreadSummary } from './chat-api';
import { withUnread } from './chat-logic';
import {
  catchUpAll,
  EVENTS,
  followSummary,
  handleChatEvent,
  isConnected,
  POLL_MS,
  setConnected,
  STREAM_PATH,
  useStreamConnected
} from './chat-stream';
import type { IChatMe, IConversation } from './chat-types';

/** Opens the stream for a member who can read chat; renders nothing. */
export default function ChatLive(): null {
  const { me, can } = useSession();
  const enabled = can('chat.read');
  const client = useQueryClient();
  const open = useStreamConnected();
  // `GET /chat/me` is read by the chat pages; when it says the stream isn't available, don't try (4.7).
  const unavailable = client.getQueryData<IChatMe>(chatKeys.me)?.stream.available === false;
  const summary = useUnreadSummary(enabled, enabled && (!open || unavailable) ? POLL_MS : false);
  const meId = me.user.id;

  // Unread numbers from each summary onto the conversation list; while polling, fetch what the lists are missing.
  useEffect(() => {
    if (!summary.data) return;
    client.setQueryData<IConversation[]>(chatKeys.conversations, (list) =>
      list ? withUnread(list, summary.data) : list
    );
    if (!isConnected()) followSummary(client, summary.data);
  }, [client, summary.data]);

  useEffect(() => {
    if (!enabled || unavailable || typeof EventSource === 'undefined') return;
    let source: EventSource | null = null;
    let timer = 0;
    let failures = 0;
    let stopped = false;
    let hadGap = false;

    const connect = (): void => {
      if (stopped) return;
      const current = new EventSource(STREAM_PATH, { withCredentials: true });
      source = current;
      current.onopen = () => {
        failures = 0;
        setConnected(true);
        if (hadGap) catchUpAll(client);
        hadGap = false;
      };
      current.onerror = () => {
        setConnected(false);
        // CONNECTING: the browser retries by itself (and replays with Last-Event-ID). CLOSED: it was refused.
        if (current.readyState !== EventSource.CLOSED || stopped) return;
        current.close();
        source = null;
        hadGap = true;
        failures += 1;
        const wait = Math.min(30_000, 2_000 * 2 ** Math.min(failures - 1, 4));
        timer = window.setTimeout(() => {
          // An ordinary request refreshes an expired session (the API client does it), then the stream tries again.
          getUnreadSummary()
            .then((fresh) => applySummary(client, fresh))
            .catch(() => undefined)
            .finally(connect);
        }, wait);
      };
      for (const name of EVENTS) {
        current.addEventListener(name, (event: MessageEvent<string>) => {
          let data: unknown;
          try {
            data = JSON.parse(event.data);
          } catch {
            return;
          }
          handleChatEvent(client, name, data, meId);
        });
      }
    };

    connect();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      source?.close();
      setConnected(false);
    };
  }, [client, enabled, unavailable, meId]);

  return null;
}
