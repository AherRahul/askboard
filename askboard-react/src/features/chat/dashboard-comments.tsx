/**
 * A dashboard's comments (plan 13, 3.9; plan 05, 3.22 toolbar button 4 "Discuss"; 7.2 item 9).
 *
 * - The view toolbar's speech-bubble button "Discuss", with a count of comments unread by you. Shown when the member
 *   holds Read Team chat (so chat is on); the dashboard view already means they can read the dashboard.
 * - It opens a right side panel about 360 px wide, "Comments" with a close X: the dashboard's chat thread
 *   (`kind: "thread"`), with the message list and composer of 3.2 ("Comment on this dashboard"). The thread is made
 *   by the first comment (`POST /chat/threads/dashboard/{id}/messages`).
 * - `?comments=1` in the address opens it (notifications for comments link here); closing drops it again.
 * - A chart picked here keeps the member's current filters when it is a chart of this dashboard (3.2 chart picker).
 */
import { useQueryClient } from '@tanstack/react-query';
import { MessageSquare, X } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { useSearchParams } from 'react-router-dom';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { cardIn, chatKeys, newClientId, sendComment, useChatMe, useDashboardThread } from './chat-api';
import { badgeText } from './chat-logic';
import type { IChartCard } from './chat-types';
import Composer from './composer';
import MessageList from './message-list';
import { useSendMessage } from './use-send';

const PARAM = 'comments';

function CommentsPanel({
  dashboardId,
  name,
  filters,
  onClose
}: {
  dashboardId: number;
  name: string;
  filters: Record<string, unknown>;
  onClose: () => void;
}): ReactElement {
  const client = useQueryClient();
  const chatMe = useChatMe();
  const thread = useDashboardThread(dashboardId, true);
  const conversation = thread.data ?? null;
  const { send, retry } = useSendMessage(conversation?.id ?? null);
  const [editLast, setEditLast] = useState(0);
  const [firstBusy, setFirstBusy] = useState(false);

  // Esc closes the panel (popups inside it close first: they mark the key as handled).
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      // A dialog over the panel (delete a comment) takes its own Esc.
      if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('[role="dialog"]')) return;
      onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  /** The first comment makes the thread; then the panel reads it like any conversation. */
  const sendFirst = async (text: string, card: IChartCard | null): Promise<void> => {
    setFirstBusy(true);
    try {
      await sendComment(dashboardId, { text, card: card ? cardIn(card) : null, client_id: newClientId() });
      await client.invalidateQueries({ queryKey: chatKeys.thread(dashboardId) });
    } catch (error) {
      toast.error(error);
    } finally {
      setFirstBusy(false);
    }
  };

  const me = chatMe.data;
  const canPost = Boolean(me?.can.post) && !conversation?.archived;
  let body: ReactElement;
  if (chatMe.isLoading || thread.isLoading) {
    body = (
      <div className="space-y-4 p-5">
        <Skeleton className="h-4 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
      </div>
    );
  } else if (chatMe.isError || thread.isError || !me) {
    body = <p className="p-5 text-sm text-gray-500">Couldn&apos;t load the comments.</p>;
  } else if (!conversation) {
    body = (
      <p className="flex-1 px-5 py-8 text-center text-sm text-gray-500">
        No comments yet. Start the conversation about this board.
      </p>
    );
  } else {
    body = (
      <MessageList
        key={conversation.id}
        conversation={conversation}
        chatMe={me}
        targetSeq={null}
        editLastSignal={editLast}
        onRetry={retry}
        emptyText="No comments yet."
      />
    );
  }

  return (
    <aside
      role="complementary"
      aria-label="Comments"
      className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-gray-200 bg-white shadow-xl sm:w-[22.5rem]"
    >
      <header className="flex flex-none items-center gap-2 border-b border-gray-200 px-5 py-3.5">
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold text-gray-900">Comments</h2>
          <p className="truncate text-xs text-gray-500">{name}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close comments"
          className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </header>
      <div className="flex min-h-0 flex-1 flex-col">{body}</div>
      {me && !thread.isLoading && (
        <div className="flex-none border-t border-gray-200 px-3 pt-3 pb-3">
          {canPost ? (
            <Composer
              key={conversation?.id ?? 'new'}
              placeholder="Comment on this board"
              conversationId={conversation?.id ?? null}
              chartCards={me.settings.chart_cards_enabled}
              currentDashboard={{ dashboardId, filters }}
              onSend={(text, card) =>
                conversation ? send(text, card) : firstBusy ? undefined : void sendFirst(text, card)
              }
              onEditLast={() => setEditLast((value) => value + 1)}
              autoFocus
            />
          ) : (
            <p className="rounded-lg bg-gray-50 px-3 py-2.5 text-center text-sm text-gray-600">
              {conversation?.archived
                ? 'These comments are closed.'
                : 'You can read these comments but not post in them.'}
            </p>
          )}
        </div>
      )}
    </aside>
  );
}

/** The toolbar button (styled like its neighbours) and, when open, the panel. */
export default function DashboardComments({
  dashboardId,
  name,
  filters
}: {
  dashboardId: number;
  name: string;
  /** The member's current filters on the page, for chart cards picked from this dashboard. */
  filters: Record<string, unknown>;
}): ReactElement | null {
  const { can } = useSession();
  const enabled = can('chat.read');
  const [params, setParams] = useSearchParams();
  const open = enabled && params.get(PARAM) === '1';
  const thread = useDashboardThread(dashboardId, enabled);
  const unread = thread.data?.unread ?? 0;

  if (!enabled) return null;

  const setOpen = (next: boolean): void =>
    setParams(
      (current) => {
        const copy = new URLSearchParams(current);
        if (next) copy.set(PARAM, '1');
        else copy.delete(PARAM);
        return copy;
      },
      { replace: true }
    );

  const label = unread > 0 ? `Discuss, ${unread} unread` : 'Discuss';
  return (
    <>
      <Tooltip label="Discuss" side="bottom">
        <span className="inline-flex">
          <button
            type="button"
            aria-label={label}
            aria-pressed={open}
            onClick={() => setOpen(!open)}
            className="relative grid h-9 w-9 place-items-center text-gray-600 transition-colors hover:bg-gray-100 hover:text-gray-900"
          >
            <MessageSquare className="h-4 w-4" aria-hidden />
            {unread > 0 && (
              <span className="absolute top-0.5 right-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[0.625rem] font-bold text-white">
                {badgeText(unread)}
              </span>
            )}
          </button>
        </span>
      </Tooltip>
      {open &&
        createPortal(
          <CommentsPanel dashboardId={dashboardId} name={name} filters={filters} onClose={() => setOpen(false)} />,
          document.fullscreenElement ?? document.body
        )}
    </>
  );
}
