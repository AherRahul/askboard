/**
 * A conversation's message area (plan 13, 3.2 "Message area"; 4.3, 4.7; 7.2 item 2).
 *
 * - Newest at the bottom. Older messages load 50 at a time when scrolled to the top (`before_seq`), keeping the view
 *   where it was. The start of the conversation shows its welcome block; an empty one "Nothing here yet - write the first message."
 * - Messages by the same author within 5 minutes share one avatar and name; a day divider ("Today", "Yesterday",
 *   "Mon 21 Dec") when the day changes; a "New messages" divider above the first unread message when it opened.
 * - Scrolled to the bottom, new messages keep it there; scrolled up, a "Jump to latest" pill appears instead.
 * - Hover (or focus) actions: Edit (own, inside the edit window), Delete (own when allowed, anyone's with Manage
 *   Team chat), Copy link (`/app/chat/{id}?m={seq}`). Editing turns the text into a box with Save and Cancel (Esc cancels,
 *   Enter saves).
 * - Read position: with the tab visible and the list at the bottom, the newest seq goes to
 *   `POST /chat/conversations/{id}/read` (1 s debounce, 4.7).
 * - `?m={seq}` in the address scrolls to that message (loading older pages to reach it) and marks it for a moment.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowDown, Hash, Link2, Pencil, Trash2 } from 'lucide-react';
import { KeyboardEvent, ReactElement, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import {
  applyRead,
  chatKeys,
  deleteMessage,
  editMessage,
  getMessages,
  markRead,
  useMembers,
  useMessages
} from './chat-api';
import {
  buildRows,
  canDeleteMessage,
  canEditMessage,
  decodeMentions,
  encodeMentions,
  fullTitle,
  mentionedIds,
  MAX_MESSAGE,
  messageLink,
  newestSeq,
  timeLabel,
  withChanged,
  withDeleted,
  withOlder
} from './chat-logic';
import { Avatar, MessageText, PeopleAvatar } from './chat-parts';
import type { IChatMe, IConversation, IMessage, IMessageList, IPendingMessage, ListMessage } from './chat-types';
import { MessageChartCard } from './chart-card';

const BOTTOM_SLACK = 48;
const READ_DEBOUNCE_MS = 1000;

// ── One message ─────────────────────────────────────────────────────────────────────────────────

function ActionButton({
  label,
  onClick,
  children
}: {
  label: string;
  onClick: () => void;
  children: ReactElement;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        className="grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
      >
        {children}
      </button>
    </Tooltip>
  );
}

function EditBox({
  initial,
  onSave,
  onCancel
}: {
  initial: string;
  onSave: (text: string) => Promise<void>;
  onCancel: () => void;
}): ReactElement {
  const [text, setText] = useState(initial);
  const [saving, setSaving] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    element.focus();
    element.setSelectionRange(element.value.length, element.value.length);
  }, []);
  const save = async (): Promise<void> => {
    if (!text.trim() || text.length > MAX_MESSAGE) return;
    setSaving(true);
    try {
      await onSave(text.trim());
    } finally {
      setSaving(false);
    }
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>): void => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      onCancel();
    } else if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      void save();
    }
  };
  return (
    <div className="mt-1">
      <textarea
        ref={box}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        rows={Math.min(6, Math.max(2, text.split('\n').length))}
        aria-label="Edit message"
        className="w-full resize-none text-sm"
      />
      <div className="mt-1.5 flex items-center gap-2">
        <Button
          size="sm"
          onClick={() => void save()}
          loading={saving}
          disabled={!text.trim() || text.length > MAX_MESSAGE}
        >
          Save
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <span className="text-xs text-gray-500">Esc to cancel · Enter to save</span>
      </div>
    </div>
  );
}

interface IMessageRowProps {
  message: ListMessage;
  head: boolean;
  meId: number;
  conversationId: number;
  nameOf: (id: number) => string;
  canEdit: boolean;
  canDelete: boolean;
  editing: boolean;
  highlighted: boolean;
  onEdit: () => void;
  onCancelEdit: () => void;
  onSaveEdit: (text: string) => Promise<void>;
  onDelete: () => void;
  onRetry: (message: IPendingMessage) => void;
}

function MessageRow({
  message,
  head,
  meId,
  conversationId,
  nameOf,
  canEdit,
  canDelete,
  editing,
  highlighted,
  onEdit,
  onCancelEdit,
  onSaveEdit,
  onDelete,
  onRetry
}: IMessageRowProps): ReactElement {
  const pending = 'pending' in message ? message : null;
  const author = message.author;
  const name = author ? `${author.name}${author.left ? ' (left)' : ''}` : 'Askboard';
  const time = timeLabel(message.created_at);
  const sourcePill = message.source === 'alert' ? 'Alert' : message.source === 'report' ? 'Digest' : null;

  const copyLink = (): void => {
    const link = messageLink(conversationId, message.seq, window.location.origin);
    void navigator.clipboard?.writeText(link).then(
      () => toast.success('Link copied'),
      () => toast.error("Couldn't copy the link.")
    );
  };

  let body: ReactElement;
  if (message.deleted) body = <p className="text-sm text-gray-500 italic">This message was deleted.</p>;
  else if (editing)
    body = <EditBox initial={decodeMentions(message.text, nameOf)} onSave={onSaveEdit} onCancel={onCancelEdit} />;
  else
    body = (
      <>
        {message.text && (
          <MessageText text={message.text} meId={meId} nameOf={nameOf} edited={Boolean(message.edited_at)} />
        )}
        {message.card &&
          (pending ? (
            <p className="mt-1 text-xs text-gray-500">Chart: {message.card.title}</p>
          ) : (
            <MessageChartCard messageId={message.id} card={message.card} />
          ))}
      </>
    );

  return (
    <div
      id={pending ? undefined : `message-${message.seq}`}
      className={clsx(
        'group relative flex gap-3 px-4 transition-colors sm:px-5',
        head ? 'pt-2 pb-0.5' : 'py-0.5',
        pending?.pending === 'sending' && 'opacity-60',
        highlighted ? 'bg-amber-50' : 'hover:bg-gray-100/60 focus-within:bg-gray-100/60'
      )}
    >
      <div className="w-9 flex-none">
        {head ? (
          <Avatar initials={author?.initials ?? 'AI'} size="lg" />
        ) : (
          <time
            dateTime={message.created_at}
            className="block pt-1 text-right text-[0.6875rem] text-gray-400 opacity-0 group-hover:opacity-100"
          >
            {time}
          </time>
        )}
      </div>
      <div className="min-w-0 flex-1">
        {head && (
          <p className="flex flex-wrap items-baseline gap-x-2">
            <span className="text-sm font-bold text-gray-900">{name}</span>
            {sourcePill && (
              <span className="rounded-full bg-gray-100 px-1.5 py-0.5 text-[0.625rem] font-semibold text-gray-600 uppercase">
                {sourcePill}
              </span>
            )}
            <time dateTime={message.created_at} className="text-xs text-gray-500">
              {time}
            </time>
          </p>
        )}
        {body}
        {pending?.pending === 'failed' && (
          <p className="mt-0.5 text-xs text-red-600">
            Not sent.{' '}
            <button type="button" onClick={() => onRetry(pending)} className="font-semibold underline">
              Retry
            </button>
          </p>
        )}
      </div>
      {!pending && !message.deleted && !editing && (
        <div className="absolute -top-3 right-4 hidden items-center rounded-lg border border-gray-200 bg-white p-0.5 shadow-sm group-focus-within:flex group-hover:flex">
          {canEdit && (
            <ActionButton label="Edit" onClick={onEdit}>
              <Pencil className="h-3.5 w-3.5" aria-hidden />
            </ActionButton>
          )}
          {canDelete && (
            <ActionButton label="Delete" onClick={onDelete}>
              <Trash2 className="h-3.5 w-3.5" aria-hidden />
            </ActionButton>
          )}
          <ActionButton label="Copy link" onClick={copyLink}>
            <Link2 className="h-3.5 w-3.5" aria-hidden />
          </ActionButton>
        </div>
      )}
    </div>
  );
}

// ── The start of a conversation ─────────────────────────────────────────────────────────────────

function StartBlock({ conversation }: { conversation: IConversation }): ReactElement | null {
  if (conversation.kind === 'thread') return null;
  if (conversation.kind === 'channel') {
    return (
      <div className="px-4 pt-6 pb-2 sm:px-5">
        <span className="grid h-12 w-12 place-items-center rounded-xl bg-highlight/45 text-blue-800">
          <Hash className="h-5 w-5" aria-hidden />
        </span>
        <p className="mt-3 text-lg font-bold text-gray-900">Welcome to {fullTitle(conversation)}</p>
        {conversation.topic && <p className="text-[0.9375rem] text-gray-600">{conversation.topic}</p>}
      </div>
    );
  }
  const names = conversation.people.map((person) => person.name).join(', ') || conversation.title;
  return (
    <div className="px-4 pt-6 pb-2 sm:px-5">
      <PeopleAvatar people={conversation.people} size="md" />
      <p className="mt-3 text-[0.9375rem] text-gray-600">This is the start of your conversation with {names}.</p>
    </div>
  );
}

// ── The list ────────────────────────────────────────────────────────────────────────────────────

export interface IMessageListProps {
  conversation: IConversation;
  chatMe: IChatMe;
  /** `?m=` from the address: scroll to this message. */
  targetSeq: number | null;
  /** Bumped by the composer's Up arrow: edit the last own message. */
  editLastSignal: number;
  onRetry: (message: IPendingMessage) => void;
  /** The thread's empty line ("No comments yet.") instead of "Nothing here yet - write the first message." */
  emptyText?: string;
}

export default function MessageList({
  conversation,
  chatMe,
  targetSeq,
  editLastSignal,
  onRetry,
  emptyText
}: IMessageListProps): ReactElement {
  const client = useQueryClient();
  const id = conversation.id;
  const meId = chatMe.user_id;
  const messages = useMessages(id);
  const members = useMembers(id);
  const scroller = useRef<HTMLDivElement>(null);
  const [atBottom, setAtBottom] = useState(true);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<IMessage | null>(null);
  const [highlight, setHighlight] = useState<number | null>(null);
  const [unseen, setUnseen] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const lastSent = useRef(0);
  const anchor = useRef<{ height: number; top: number } | null>(null);

  // The read position when the conversation opened: where "New messages" goes (it stays put while reading).
  const [readSeq] = useState(() => conversation.me?.last_read_seq ?? null);

  // The edit window and day labels follow the clock.
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const list = messages.data;
  const items = useMemo(() => list?.items ?? [], [list]);
  const rows = useMemo(() => buildRows(items, { now, readSeq, meId }), [items, now, readSeq, meId]);

  const names = useMemo(() => {
    const map = new Map<number, string>();
    for (const member of members.data ?? []) map.set(member.user_id, member.name);
    for (const person of conversation.people) map.set(person.user_id, person.name);
    for (const message of items) if (message.author) map.set(message.author.id, message.author.name);
    return map;
  }, [members.data, conversation.people, items]);
  const nameOf = useCallback((userId: number) => names.get(userId) ?? 'someone', [names]);

  const canPost = (conversation.can_post ?? chatMe.can.post) && !conversation.archived;
  const settings = chatMe.settings;

  // ── Scrolling ─────────────────────────────────────────────────────────────────────────────────

  const toBottom = useCallback((smooth = false) => {
    const element = scroller.current;
    if (element) element.scrollTo({ top: element.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
  }, []);

  const loadOlder = useCallback(async () => {
    const current = client.getQueryData<IMessageList>(chatKeys.messages(id));
    const first = current?.items.find((item) => !('pending' in item));
    if (!current || !current.has_more_before || !first || loadingOlder) return;
    setLoadingOlder(true);
    const element = scroller.current;
    if (element) anchor.current = { height: element.scrollHeight, top: element.scrollTop };
    try {
      const page = await getMessages(id, { before_seq: first.seq });
      client.setQueryData<IMessageList>(chatKeys.messages(id), (before) => (before ? withOlder(before, page) : before));
    } catch (error) {
      toast.error(error);
    } finally {
      setLoadingOlder(false);
    }
  }, [client, id, loadingOlder]);

  const onScroll = (): void => {
    const element = scroller.current;
    if (!element) return;
    const bottom = element.scrollHeight - element.scrollTop - element.clientHeight < BOTTOM_SLACK;
    setAtBottom(bottom);
    if (bottom) setUnseen(false);
    if (element.scrollTop < 80) void loadOlder();
  };

  // Keep the view still when older messages arrive above it; follow new ones when at the bottom.
  const lastCount = useRef(0);
  const lastNewest = useRef(0);
  useLayoutEffect(() => {
    const element = scroller.current;
    if (!element) return;
    if (anchor.current) {
      element.scrollTop = element.scrollHeight - anchor.current.height + anchor.current.top;
      anchor.current = null;
    } else if (lastCount.current === 0 && items.length > 0 && targetSeq === null) {
      toBottom();
    } else if (items.length !== lastCount.current) {
      const newest = items[items.length - 1];
      const mine = newest && newest.author?.id === meId;
      if (atBottom || mine) toBottom();
      else if (newestSeq(items) > lastNewest.current) setUnseen(true);
    }
    lastCount.current = items.length;
    lastNewest.current = newestSeq(items);
  }, [items, atBottom, meId, targetSeq, toBottom]);

  // ?m=seq: load older pages until the message is there (at most 10), then scroll to it and mark it.
  const reached = useRef<number | null>(null);
  useEffect(() => {
    if (targetSeq === null || !list || reached.current === targetSeq) return;
    const present = list.items.some((item) => !('pending' in item) && item.seq === targetSeq);
    if (present) {
      reached.current = targetSeq;
      window.requestAnimationFrame(() => {
        document.getElementById(`message-${targetSeq}`)?.scrollIntoView({ block: 'center' });
        setHighlight(targetSeq);
        window.setTimeout(() => setHighlight(null), 2500);
      });
      return;
    }
    const first = list.items.find((item) => !('pending' in item));
    if (list.has_more_before && first && first.seq > targetSeq && !loadingOlder) void loadOlder();
  }, [targetSeq, list, loadingOlder, loadOlder]);

  // ── Read position (4.7) ───────────────────────────────────────────────────────────────────────

  const canMarkRead = conversation.me?.joined || conversation.kind === 'thread';
  useEffect(() => {
    if (!canMarkRead || !atBottom) return;
    const seq = newestSeq(items);
    // Each seq goes once; one already read (and nothing counted unread) needs nothing.
    if (seq === 0 || lastSent.current >= seq) return;
    if (seq <= (conversation.me?.last_read_seq ?? 0) && conversation.unread === 0) return;
    const timer = window.setTimeout(() => {
      if (document.visibilityState !== 'visible') return;
      lastSent.current = seq;
      markRead(id, seq)
        .then((reply) => applyRead(client, id, reply.last_read_seq))
        .catch(() => (lastSent.current = 0));
      applyRead(client, id, seq);
    }, READ_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
    // now: a tab coming back into view (or the clock) tries again.
  }, [atBottom, canMarkRead, client, conversation.me?.last_read_seq, conversation.unread, id, items, now]);

  // A tab that comes back into view reads what arrived meanwhile.
  useEffect(() => {
    const onVisible = (): void => {
      if (document.visibilityState === 'visible') setNow(Date.now());
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, []);

  // ── Edit and delete ───────────────────────────────────────────────────────────────────────────

  // The composer's Up arrow: the newest own message still inside the edit window.
  useEffect(() => {
    if (editLastSignal === 0) return;
    for (let index = items.length - 1; index >= 0; index--) {
      const message = items[index];
      if (canEditMessage(message, meId, settings.edit_window_minutes, Date.now(), canPost)) {
        setEditing(message.id);
        document.getElementById(`message-${message.seq}`)?.scrollIntoView({ block: 'nearest' });
        return;
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a new signal starts an edit
  }, [editLastSignal]);

  const saveEdit = async (message: IMessage, typed: string): Promise<void> => {
    // People already mentioned keep their tokens; @all can't be added in an edit (contract).
    const kept = mentionedIds(message.text).map((userId) => ({ id: userId, name: nameOf(userId) }));
    const text = encodeMentions(typed, kept, message.mentions_all);
    try {
      const saved = await editMessage(message.id, text);
      client.setQueryData<IMessageList>(chatKeys.messages(id), (before) =>
        before ? withChanged(before, saved) : before
      );
      setEditing(null);
    } catch (error) {
      toast.error(error);
    }
  };

  const confirmDelete = async (): Promise<void> => {
    if (!deleting) return;
    try {
      await deleteMessage(deleting.id);
      client.setQueryData<IMessageList>(chatKeys.messages(id), (before) =>
        before ? withDeleted(before, deleting.seq, new Date().toISOString()) : before
      );
      setDeleting(null);
    } catch (error) {
      toast.error(error);
    }
  };

  // ── Render ────────────────────────────────────────────────────────────────────────────────────

  let content: ReactElement;
  if (messages.isLoading) {
    content = (
      <div className="space-y-5 px-5 py-6">
        {[0, 1, 2].map((key) => (
          <div key={key} className="flex gap-3">
            <Skeleton className="h-9 w-9 rounded-full" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-3 w-32" />
              <Skeleton className="h-3 w-3/4" />
            </div>
          </div>
        ))}
      </div>
    );
  } else if (messages.isError || !list) {
    content = (
      <p className="px-5 py-10 text-center text-sm text-gray-500">
        Couldn&apos;t load the messages.{' '}
        <button
          type="button"
          onClick={() => void messages.refetch()}
          className="font-semibold text-blue-600 hover:underline"
        >
          Try again
        </button>
      </p>
    );
  } else {
    content = (
      <>
        {list.has_more_before ? (
          <div className="grid h-12 place-items-center">
            {loadingOlder && <Spinner className="h-4 w-4 text-blue-600" />}
          </div>
        ) : (
          <StartBlock conversation={conversation} />
        )}
        {items.length === 0 ? (
          <p className="px-5 py-6 text-center text-[0.9375rem] text-gray-500">
            {emptyText ?? 'Nothing here yet - write the first message.'}
          </p>
        ) : (
          <div className="pb-3">
            {rows.map((row) => {
              if (row.type === 'day') {
                return (
                  <div key={row.key} role="separator" className="my-3 flex items-center gap-3 px-5">
                    <span className="h-px flex-1 bg-gray-200" />
                    <span className="text-xs font-semibold text-gray-500">{row.label}</span>
                    <span className="h-px flex-1 bg-gray-200" />
                  </div>
                );
              }
              if (row.type === 'new') {
                return (
                  <div
                    key={row.key}
                    role="separator"
                    aria-label="New messages"
                    className="my-2 flex items-center gap-3 px-5"
                  >
                    <span className="h-px flex-1 bg-red-500/60" />
                    <span className="text-xs font-semibold text-red-600">New messages</span>
                  </div>
                );
              }
              const message = row.message;
              return (
                <MessageRow
                  key={row.key}
                  message={message}
                  head={row.head}
                  meId={meId}
                  conversationId={id}
                  nameOf={nameOf}
                  canEdit={canEditMessage(message, meId, settings.edit_window_minutes, now, canPost)}
                  canDelete={canDeleteMessage(message, meId, settings.allow_delete_own && canPost, chatMe.can.manage)}
                  editing={editing === message.id && !('pending' in message)}
                  highlighted={highlight === message.seq}
                  onEdit={() => setEditing(message.id)}
                  onCancelEdit={() => setEditing(null)}
                  onSaveEdit={(text) => saveEdit(message, text)}
                  onDelete={() => setDeleting(message)}
                  onRetry={onRetry}
                />
              );
            })}
          </div>
        )}
      </>
    );
  }

  return (
    <div className="relative min-h-0 flex-1">
      <div
        ref={scroller}
        onScroll={onScroll}
        className="h-full overflow-y-auto"
        aria-label="Messages"
        role="log"
        aria-live="polite"
      >
        {content}
      </div>
      {unseen && !atBottom && (
        <button
          type="button"
          onClick={() => {
            toBottom(true);
            setUnseen(false);
          }}
          className="absolute bottom-3 left-1/2 inline-flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-md hover:bg-blue-700"
        >
          <ArrowDown className="h-3.5 w-3.5" aria-hidden />
          Jump to latest
        </button>
      )}
      {deleting && (
        <ConfirmDialog
          title="Delete this message?"
          body="It shows as deleted for everyone. This can't be undone."
          confirm="Delete"
          onConfirm={confirmDelete}
          onClose={() => setDeleting(null)}
        />
      )}
    </div>
  );
}
