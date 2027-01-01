/**
 * The Team chat page's left column (plan 13, 3.1; 7.2 item 1): the "Team chat" heading with "New message", the "Find a
 * conversation" filter (in the browser), CHANNELS with "+" and "Browse channels", and DIRECT MESSAGES with "+".
 *
 * Rows: "#" (or a lock) and the name for channels, avatars and names for DMs and groups; the open one on a highlight pill;
 * unread ones bold with a count pill (teal for mentions); muted ones grey (4.7).
 */
import clsx from 'clsx';
import { Compass, Hash, Lock, MessageSquarePlus, Plus, Search } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { TextInput } from '../../shared/ui/field';
import { badgeText, displayName, filterConversations, rowStyle } from './chat-logic';
import { PeopleAvatar } from './chat-parts';
import type { IConversation } from './chat-types';

function SectionHeading({
  label,
  add
}: {
  label: string;
  add: { label: string; onClick: () => void } | null;
}): ReactElement {
  return (
    <div className="flex items-center justify-between px-2.5 pt-4 pb-1.5">
      <h2 className="text-[0.6875rem] font-semibold tracking-wider text-gray-600 uppercase">{label}</h2>
      {add && (
        <Tooltip label={add.label} side="top">
          <button
            type="button"
            onClick={add.onClick}
            aria-label={add.label}
            className="grid h-6 w-6 place-items-center rounded-md text-gray-500 hover:bg-gray-200 hover:text-gray-900"
          >
            <Plus className="h-4 w-4" aria-hidden />
          </button>
        </Tooltip>
      )}
    </div>
  );
}

function Row({
  conversation,
  active,
  now
}: {
  conversation: IConversation;
  active: boolean;
  now: number;
}): ReactElement {
  const style = rowStyle(conversation, now);
  const name = displayName(conversation);
  const channel = conversation.kind === 'channel';
  return (
    <Link
      to={`/app/chat/${conversation.id}`}
      aria-current={active ? 'page' : undefined}
      className={clsx(
        'flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[0.9375rem]',
        active ? 'bg-highlight/45 text-blue-800' : 'hover:bg-gray-200/70',
        !active &&
          (style.muted || conversation.archived ? 'text-gray-400' : style.bold ? 'text-gray-900' : 'text-gray-700'),
        style.bold && 'font-bold'
      )}
    >
      {channel ? (
        conversation.is_private ? (
          <Lock className="h-4 w-4 flex-none" aria-label="Private channel" />
        ) : (
          <Hash className="h-4 w-4 flex-none" aria-hidden />
        )
      ) : (
        <PeopleAvatar people={conversation.people} />
      )}
      <span className="min-w-0 flex-1 truncate">{name}</span>
      {style.count !== null && (
        <span
          className={clsx(
            'min-w-5 flex-none rounded-full px-1.5 text-center text-[0.6875rem] leading-5 font-bold',
            style.tone === 'mention' ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-700'
          )}
          aria-label={style.tone === 'mention' ? `${style.count} mentions` : `${style.count} unread`}
        >
          {badgeText(style.count)}
        </span>
      )}
    </Link>
  );
}

function RowsSkeleton(): ReactElement {
  return (
    <div className="space-y-2 px-2.5 py-1">
      {[0, 1, 2, 3].map((key) => (
        <Skeleton key={key} className="h-6 w-full" />
      ))}
    </div>
  );
}

export interface IConversationListProps {
  channels: IConversation[];
  direct: IConversation[];
  activeId: number | null;
  loading: boolean;
  failed: boolean;
  onRetry: () => void;
  /** Null hides the button (no Post in Team chat, or DMs and groups both off). */
  onNewMessage: (() => void) | null;
  /** Null hides "+" (no Create Channels). */
  onNewChannel: (() => void) | null;
  onBrowse: () => void;
}

export default function ConversationList({
  channels,
  direct,
  activeId,
  loading,
  failed,
  onRetry,
  onNewMessage,
  onNewChannel,
  onBrowse
}: IConversationListProps): ReactElement {
  const [query, setQuery] = useState('');
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const shownChannels = filterConversations(channels, query);
  const shownDirect = filterConversations(direct, query);

  return (
    <nav aria-label="Conversations" className="flex h-full min-h-0 flex-col">
      <div className="flex-none px-3 pt-4">
        <div className="flex items-center justify-between gap-2 px-1">
          <h1 className="min-w-0 truncate text-[1.75rem] leading-9 font-bold text-gray-900">Team chat</h1>
          {/* A compose icon, not a labelled button: the column is too narrow for the heading and a label on one
              line. Its name ("New message") is read out and shown on hover. */}
          {onNewMessage && (
            <Tooltip label="New message" side="bottom">
              <button
                type="button"
                onClick={onNewMessage}
                aria-label="New message"
                className="grid h-9 w-9 flex-none place-items-center rounded-lg border border-gray-300 bg-white text-gray-900 hover:bg-gray-100"
              >
                <MessageSquarePlus className="h-4 w-4" aria-hidden />
              </button>
            </Tooltip>
          )}
        </div>
        <div className="mt-3">
          <TextInput
            icon={Search}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Find a conversation"
            aria-label="Find a conversation"
            className="!h-9 text-sm"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-4">
        {failed ? (
          <p className="px-2.5 py-6 text-sm text-gray-500">
            Couldn&apos;t load Team chat.{' '}
            <button type="button" onClick={onRetry} className="font-semibold text-blue-600 hover:underline">
              Try again
            </button>
          </p>
        ) : (
          <>
            <SectionHeading
              label="Channels"
              add={onNewChannel ? { label: 'New channel', onClick: onNewChannel } : null}
            />
            {loading ? (
              <RowsSkeleton />
            ) : (
              <ul>
                {shownChannels.map((conversation) => (
                  <li key={conversation.id}>
                    <Row conversation={conversation} active={conversation.id === activeId} now={now} />
                  </li>
                ))}
                {query && shownChannels.length === 0 && (
                  <li className="px-2.5 py-1 text-[0.8125rem] text-gray-500">No channels match.</li>
                )}
                <li>
                  <button
                    type="button"
                    onClick={onBrowse}
                    className="flex h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[0.9375rem] text-gray-700 hover:bg-gray-200/70"
                  >
                    <Compass className="h-4 w-4 flex-none" aria-hidden />
                    Browse channels
                  </button>
                </li>
              </ul>
            )}

            <SectionHeading
              label="Direct messages"
              add={onNewMessage ? { label: 'New message', onClick: onNewMessage } : null}
            />
            {loading ? (
              <RowsSkeleton />
            ) : direct.length === 0 ? (
              <p className="px-2.5 py-1 text-[0.8125rem] text-gray-600">No direct messages yet.</p>
            ) : (
              <ul>
                {shownDirect.map((conversation) => (
                  <li key={conversation.id}>
                    <Row conversation={conversation} active={conversation.id === activeId} now={now} />
                  </li>
                ))}
                {shownDirect.length === 0 && (
                  <li className="px-2.5 py-1 text-[0.8125rem] text-gray-500">No one matches.</li>
                )}
              </ul>
            )}
          </>
        )}
      </div>
    </nav>
  );
}
