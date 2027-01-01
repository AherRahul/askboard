/**
 * The top bar's bell and its Notifications panel, populated (plan 13, 3.6; plan 00, 3.16; 7.2 item 6).
 *
 * - Badge: `unread-summary.badge` (unread DMs and groups plus mentions), "9+" above 9. The summary is kept fresh by
 *   the stream, or by polling when the stream is down (`chat-live.tsx`).
 * - Panel: "Notifications" with "Mark all as read" while anything is unread; rows newest first with the sender's
 *   avatar, one line ("Priya Shah mentioned you in #sales"), a two-line snippet, the time ago and, when unread, a dot
 *   and a highlight background. Scrolling to the end loads older rows (`before={meta.next_before}`).
 * - Click: marks it read, closes the panel and opens the conversation at the message (comments: the dashboard with
 *   its Comments panel open).
 * - Without Read Team chat (or with chat switched off) the bell keeps the Phase 00 empty panel and asks the server nothing.
 */
import { InfiniteData, useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Bell } from 'lucide-react';
import { ReactElement, UIEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { chatKeys, findDashboardSlug, getNotifications, markNotificationsRead, useUnreadSummary } from './chat-api';
import { badgeText, commentsPath, notificationLine, notificationTarget, plainText, shortAgo } from './chat-logic';
import { Avatar } from './chat-parts';
import type { INotification, INotificationsMeta } from './chat-types';

type NotificationPages = InfiniteData<{ data: INotification[]; meta: INotificationsMeta }, number | string | null>;

const EMPTY = 'Nothing new. Your mentions and direct messages will appear here.';

function Row({
  notification,
  now,
  onOpen
}: {
  notification: INotification;
  now: number;
  onOpen: () => void;
}): ReactElement {
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className={clsx(
          'relative flex w-full gap-3 px-4 py-3 text-left hover:bg-gray-100',
          !notification.read && 'bg-highlight/20'
        )}
      >
        {!notification.read && (
          <span
            aria-label="Unread"
            className="absolute top-1/2 left-1.5 h-1.5 w-1.5 -translate-y-1/2 rounded-full bg-blue-600"
          />
        )}
        <Avatar initials={notification.actor?.initials ?? 'AI'} />
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline gap-2">
            <span
              className={clsx('min-w-0 flex-1 truncate text-sm text-gray-900', !notification.read && 'font-semibold')}
            >
              {notificationLine(notification)}
            </span>
            <time dateTime={notification.created_at} className="flex-none text-xs text-gray-500">
              {shortAgo(notification.created_at, now)}
            </time>
          </span>
          {notification.snippet && (
            <span className="mt-0.5 line-clamp-2 text-[0.8125rem] text-gray-600">
              {plainText(notification.snippet, () => 'someone')}
            </span>
          )}
        </span>
      </button>
    </li>
  );
}

function ChatNotifications({ onClose }: { onClose: () => void }): ReactElement {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [now] = useState(() => Date.now());
  const pages = useInfiniteQuery({
    queryKey: chatKeys.notifications,
    queryFn: ({ pageParam }) => getNotifications(pageParam),
    initialPageParam: null as number | string | null,
    getNextPageParam: (last) => last.meta?.next_before ?? undefined
  });

  const rows = pages.data?.pages.flatMap((page) => page.data) ?? [];
  const unread = pages.data?.pages[0]?.meta?.unread ?? 0;

  const markLocal = (ids: number[] | 'all'): void => {
    client.setQueryData<NotificationPages>(chatKeys.notifications, (data) =>
      data
        ? {
            ...data,
            pages: data.pages.map((page, index) => ({
              data: page.data.map((row) => (ids === 'all' || ids.includes(row.id) ? { ...row, read: true } : row)),
              meta:
                index === 0 && page.meta
                  ? { ...page.meta, unread: ids === 'all' ? 0 : Math.max(0, page.meta.unread - ids.length) }
                  : page.meta
            }))
          }
        : data
    );
  };

  const markAll = async (): Promise<void> => {
    try {
      await markNotificationsRead({ all: true });
      markLocal('all');
      void client.invalidateQueries({ queryKey: chatKeys.unread });
    } catch (error) {
      toast.error(error);
    }
  };

  const open = async (notification: INotification): Promise<void> => {
    onClose();
    if (!notification.read) {
      markLocal([notification.id]);
      markNotificationsRead({ ids: [notification.id] })
        .then(() => client.invalidateQueries({ queryKey: chatKeys.unread }))
        .catch(() => undefined);
    }
    const target = notificationTarget(notification);
    if (target.kind === 'chat') {
      navigate(target.path);
      return;
    }
    const slug = target.slug ?? (await findDashboardSlug(target.dashboardId, target.name).catch(() => null));
    if (slug) navigate(commentsPath(slug));
    else toast.error("That board can't be opened any more.");
  };

  const onScroll = (event: UIEvent<HTMLDivElement>): void => {
    const element = event.currentTarget;
    if (
      element.scrollHeight - element.scrollTop - element.clientHeight < 60 &&
      pages.hasNextPage &&
      !pages.isFetchingNextPage
    ) {
      void pages.fetchNextPage();
    }
  };

  return (
    <>
      <div className="flex items-center justify-between border-b border-gray-200 px-4 py-3">
        <p className="text-sm font-bold text-gray-900">Notifications</p>
        {unread > 0 && (
          <button
            type="button"
            onClick={() => void markAll()}
            className="text-xs font-semibold text-blue-600 hover:underline"
          >
            Mark all as read
          </button>
        )}
      </div>
      <div className="max-h-[min(30rem,calc(100dvh-8rem))] overflow-y-auto" onScroll={onScroll}>
        {pages.isLoading ? (
          <div className="space-y-4 p-4">
            {[0, 1, 2].map((key) => (
              <div key={key} className="flex gap-3">
                <Skeleton className="h-8 w-8 rounded-full" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-3 w-3/4" />
                  <Skeleton className="h-3 w-1/2" />
                </div>
              </div>
            ))}
          </div>
        ) : pages.isError ? (
          <p className="px-6 py-10 text-center text-sm text-gray-500">
            Couldn&apos;t load notifications.{' '}
            <button
              type="button"
              onClick={() => void pages.refetch()}
              className="font-semibold text-blue-600 hover:underline"
            >
              Try again
            </button>
          </p>
        ) : rows.length === 0 ? (
          <p className="px-6 py-10 text-center text-sm text-gray-500">{EMPTY}</p>
        ) : (
          <ul className="divide-y divide-gray-100" aria-label="Notifications">
            {rows.map((notification) => (
              <Row key={notification.id} notification={notification} now={now} onOpen={() => void open(notification)} />
            ))}
            {pages.isFetchingNextPage && (
              <li className="grid h-12 place-items-center">
                <Spinner className="h-4 w-4 text-blue-600" />
              </li>
            )}
          </ul>
        )}
      </div>
    </>
  );
}

export default function NotificationsBell({ className }: { className: string }): ReactElement {
  const { can } = useSession();
  const chat = can('chat.read');
  const summary = useUnreadSummary(chat);
  const [open, setOpen] = useState(false);
  const badge = chat ? (summary.data?.badge ?? 0) : 0;
  // The rows are read when the panel opens (its list mounts then and refetches what is stale).

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger className={className} aria-label={badge > 0 ? `Notifications, ${badge} unread` : 'Notifications'}>
        <Bell className="h-5 w-5" />
        {badge > 0 && (
          <span className="absolute top-1.5 right-1.5 grid h-4 min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[0.625rem] font-bold text-white">
            {badgeText(badge)}
          </span>
        )}
      </PopoverTrigger>
      <PopoverContent className="w-[min(380px,calc(100vw-1rem))]">
        {chat ? (
          <ChatNotifications onClose={() => setOpen(false)} />
        ) : (
          <>
            <p className="border-b border-gray-200 px-4 py-3 text-sm font-bold text-gray-900">Notifications</p>
            <p className="px-6 py-10 text-center text-sm text-gray-500">{EMPTY}</p>
          </>
        )}
      </PopoverContent>
    </Popover>
  );
}
