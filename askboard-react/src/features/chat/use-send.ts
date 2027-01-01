/**
 * Sending a message (plan 13, 3.2 "Sending shows the message at once in a pending style (60 % opacity) and replaces
 * it with the server's copy; a failure shows a red 'Not sent. Retry' under it").
 *
 * The pending copy goes into the conversation's cached list with a fresh `client_id`; the server's copy (from the
 * reply, or from the stream if that is quicker) replaces it by the same id. Retry sends the same `client_id`, so a
 * message that did reach the server isn't posted twice (the server answers with the first one).
 */
import { useQueryClient } from '@tanstack/react-query';
import { useCallback } from 'react';
import { ApiError } from '../../shared/api/client';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { fullName, initials } from '../../shared/utils/people';
import { cardIn, chatKeys, newClientId, rememberConversation, sendMessage } from './chat-api';
import { conversationAfterMessage, pendingMessage, withNewer, withPendingState } from './chat-logic';
import type { IChartCard, IConversation, IMessage, IMessageList, IPendingMessage } from './chat-types';

/** Errors that mean "this message will never go as it is": say why, and drop the pending copy. */
const FINAL = new Set([
  'all_mention_limit',
  'all_mention_not_allowed',
  'validation_error',
  'chart_cards_off',
  'archived',
  'forbidden',
  'dms_off',
  'group_dms_off'
]);

export function useSendMessage(conversationId: number | null): {
  send: (text: string, card: IChartCard | null) => void;
  retry: (message: IPendingMessage) => void;
} {
  const client = useQueryClient();
  const { me } = useSession();

  const post = useCallback(
    (id: number, clientId: string, text: string, card: IChartCard | null) => {
      sendMessage(id, { text, card: card ? cardIn(card) : null, client_id: clientId })
        .then((message: IMessage) => {
          client.setQueryData<IMessageList>(chatKeys.messages(id), (list) =>
            list ? withNewer(list, [message]) : list
          );
          client.setQueryData<IConversation[]>(chatKeys.conversations, (rows) =>
            rows?.map((c) => (c.id === id ? conversationAfterMessage(c, message, me.user.id) : c))
          );
          // Posting in a public channel the member hadn't joined joins them (contract): the list shows it now.
          const detail = client.getQueryData<IConversation>(chatKeys.conversation(id));
          if (detail && detail.me && !detail.me.joined) {
            void client.invalidateQueries({ queryKey: chatKeys.conversation(id) });
            void client.invalidateQueries({ queryKey: chatKeys.conversations });
          } else if (detail) rememberConversation(client, conversationAfterMessage(detail, message, me.user.id));
        })
        .catch((error: unknown) => {
          const final = error instanceof ApiError && FINAL.has(error.code);
          client.setQueryData<IMessageList>(chatKeys.messages(id), (list) =>
            list ? withPendingState(list, clientId, final ? null : 'failed') : list
          );
          if (final) toast.error(error);
          if (error instanceof ApiError && error.code === 'archived')
            void client.invalidateQueries({ queryKey: chatKeys.conversation(id) });
        });
    },
    [client, me.user.id]
  );

  const send = useCallback(
    (text: string, card: IChartCard | null) => {
      if (conversationId === null) return;
      const clientId = newClientId();
      const author = {
        id: me.user.id,
        name: fullName(me.user),
        initials: initials(me.user.first_name, me.user.last_name)
      };
      client.setQueryData<IMessageList>(chatKeys.messages(conversationId), (list) =>
        list ? { ...list, items: [...list.items, pendingMessage(clientId, text, card, author, Date.now())] } : list
      );
      post(conversationId, clientId, text, card);
    },
    [client, conversationId, post, me.user]
  );

  const retry = useCallback(
    (message: IPendingMessage) => {
      if (conversationId === null || !message.client_id) return;
      client.setQueryData<IMessageList>(chatKeys.messages(conversationId), (list) =>
        list ? withPendingState(list, message.client_id!, 'sending') : list
      );
      post(conversationId, message.client_id, message.text, message.card);
    },
    [client, conversationId, post]
  );

  return { send, retry };
}
