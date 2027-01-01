/**
 * The Team chat page, `/app/chat` and `/app/chat/{id}` (plan 13, 3.1 and 3.2; 7.2 items 1 and 14).
 *
 * Two columns under the top bar: the conversation list (about 290 px, own scroll) and the open conversation, or the
 * empty state "Chat with your team next to the numbers". `GET /chat/me` goes first: its first call sets chat up for the
 * workspace and joins the member to the default channels (6.1), so the list is read after it.
 *
 * Phones: the list is the page; opening a conversation replaces it, and its header has a back arrow (3.1).
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { MessagesSquare } from 'lucide-react';
import { ReactElement, useMemo, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { PageLoading } from '../shell/state-pages';
import { rememberConversation, useChatMe, useConversations } from './chat-api';
import { BrowseChannelsDialog, NewChannelDialog, NewMessageDialog } from './chat-dialogs';
import { canStartConversations, splitSections } from './chat-logic';
import type { IConversation } from './chat-types';
import ConversationList from './conversation-list';
import ConversationView from './conversation-view';

function EmptyState(): ReactElement {
  return (
    <div className="grid h-full place-items-center px-6">
      <div className="max-w-md text-center">
        <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-highlight/45 text-blue-800">
          <MessagesSquare className="h-6 w-6" aria-hidden />
        </span>
        <p className="mt-4 text-lg font-bold text-gray-900">Chat with your team next to the numbers</p>
        <p className="mt-1.5 text-[0.9375rem] text-gray-600">
          Choose a channel or a person from the list on the left. Mention someone with @ and they&apos;re notified, with
          an email too if they miss it.
        </p>
      </div>
    </div>
  );
}

export default function ChatPage(): ReactElement {
  const navigate = useNavigate();
  const client = useQueryClient();
  const params = useParams();
  const [search] = useSearchParams();
  const conversationId = Number(params.conversationId) > 0 ? Number(params.conversationId) : null;
  const targetSeq = Number(search.get('m')) > 0 ? Number(search.get('m')) : null;
  const [dialog, setDialog] = useState<'browse' | 'message' | 'channel' | null>(null);

  const me = useChatMe();
  const list = useConversations(me.isSuccess);
  const { channels, direct } = useMemo(() => splitSections(list.data ?? []), [list.data]);
  const ordered = useMemo(() => [...channels, ...direct], [channels, direct]);

  if (me.isLoading) return <PageLoading />;
  if (me.isError || !me.data) {
    return (
      <div className="grid flex-1 place-items-center px-6 text-center">
        <div>
          <p className="text-base font-bold text-gray-900">Couldn&apos;t load Team chat.</p>
          <Button variant="outline" className="mt-4" onClick={() => void me.refetch()}>
            Try again
          </Button>
        </div>
      </div>
    );
  }

  const chatMe = me.data;
  const open = (conversation: IConversation | { id: number }): void => {
    if ('kind' in conversation) rememberConversation(client, conversation);
    setDialog(null);
    navigate(`/app/chat/${conversation.id}`);
  };

  return (
    <div className="flex min-h-0 flex-1">
      <aside
        className={clsx(
          'min-h-0 w-full flex-none border-r border-gray-200 lg:block lg:w-[18.125rem]',
          conversationId !== null ? 'hidden' : 'block'
        )}
      >
        <ConversationList
          channels={channels}
          direct={direct}
          activeId={conversationId}
          loading={list.isLoading}
          failed={list.isError}
          onRetry={() => void list.refetch()}
          onNewMessage={canStartConversations(chatMe.can, chatMe.settings) ? () => setDialog('message') : null}
          onNewChannel={chatMe.can.create_channels ? () => setDialog('channel') : null}
          onBrowse={() => setDialog('browse')}
        />
      </aside>
      <section
        aria-label="Conversation"
        className={clsx('min-h-0 min-w-0 flex-1 lg:block', conversationId === null ? 'hidden' : 'block')}
      >
        {conversationId === null ? (
          <EmptyState />
        ) : (
          <ConversationView
            key={conversationId}
            conversationId={conversationId}
            chatMe={chatMe}
            ordered={ordered}
            targetSeq={targetSeq}
          />
        )}
      </section>

      {dialog === 'browse' && <BrowseChannelsDialog onOpen={open} onClose={() => setDialog(null)} />}
      {dialog === 'message' && (
        <NewMessageDialog settings={chatMe.settings} onStarted={open} onClose={() => setDialog(null)} />
      )}
      {dialog === 'channel' && <NewChannelDialog onCreated={open} onClose={() => setDialog(null)} />}
    </div>
  );
}
