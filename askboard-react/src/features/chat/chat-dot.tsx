/**
 * The dot on the sidebar's Team chat item when anything is unread (plan 13, 3.6 "The Chat sidebar item shows a dot when
 * anything is unread"). It reads the same unread summary as the bell; nothing is asked without Read Team chat.
 */
import clsx from 'clsx';
import { ReactElement } from 'react';
import { useSession } from '../session/session';
import { useUnreadSummary } from './chat-api';
import { anythingUnread } from './chat-logic';

export default function ChatDot({ expanded }: { expanded: boolean }): ReactElement | null {
  const { can } = useSession();
  const summary = useUnreadSummary(can('chat.read'));
  if (!anythingUnread(summary.data)) return null;
  return (
    <span
      role="status"
      aria-label="Unread messages"
      className={clsx('h-2 w-2 flex-none rounded-full bg-red-600', expanded ? 'ml-auto' : 'absolute top-1.5 right-1.5')}
    />
  );
}
