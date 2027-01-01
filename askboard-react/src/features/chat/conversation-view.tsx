/**
 * One open conversation (plan 13, 3.2; 7.2 item 2): header, messages and the composer.
 *
 * - Header: "#" + the channel's name as a heading with its topic under it (DMs and groups: avatar and names); at the
 *   right the members button (count, popover with "(you)" and "Add people") and the "..." menu (Channel details,
 *   Mute / Unmute, Notify me about, Leave channel, Archive channel). Phones get a back arrow to the list.
 * - Under the messages: the composer, or "This channel is archived. It can be read but not written in." or "You can
 *   read this channel but not post in it.".
 * - Alt+Up / Alt+Down move to the previous or next conversation of the list (3.2 keyboard).
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  BellOff,
  Check,
  Hash,
  Info,
  LogOut,
  Lock,
  MoreVertical,
  UserPlus,
  Users
} from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuLabel,
  MenuSeparator,
  MenuTrigger,
  Popover,
  PopoverContent,
  PopoverTrigger
} from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import {
  chatKeys,
  leaveChannel,
  patchConversation,
  rememberConversation,
  useConversation,
  useMembers
} from './chat-api';
import { AddPeopleDialog, ChannelDetailsDialog } from './chat-dialogs';
import { composerPlaceholder, displayName, isMuted, MuteChoice, mutedLine, muteUntil, neighbour } from './chat-logic';
import { Avatar, PeopleAvatar } from './chat-parts';
import type { IChatMe, IConversation, NotifyLevel } from './chat-types';
import Composer from './composer';
import MessageList from './message-list';
import { useSendMessage } from './use-send';

const NOTIFY: { level: NotifyLevel; label: string }[] = [
  { level: 'all', label: 'All messages' },
  { level: 'mentions', label: 'Mentions only' },
  { level: 'none', label: 'Nothing' }
];

const MUTE: { choice: MuteChoice; label: string }[] = [
  { choice: 'hour', label: 'For 1 hour' },
  { choice: 'tomorrow', label: 'Until tomorrow' },
  { choice: 'forever', label: 'Until I turn it back on' }
];

// ── Members popover ─────────────────────────────────────────────────────────────────────────────

function MembersButton({
  conversation,
  onAdd
}: {
  conversation: IConversation;
  onAdd: (() => void) | null;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const members = useMembers(conversation.id, open);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`Members: ${conversation.member_count}`}
          className="inline-flex h-9 items-center gap-1.5 rounded-md px-2.5 text-sm font-semibold text-gray-700 hover:bg-gray-100"
        >
          <Users className="h-4 w-4" aria-hidden />
          {conversation.member_count}
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-72 p-2">
        <p className="px-2 pt-1 pb-2 text-sm font-bold text-gray-900">Members</p>
        {members.isLoading ? (
          <div className="space-y-2 px-2 pb-2">
            <Skeleton className="h-7 w-full" />
            <Skeleton className="h-7 w-full" />
          </div>
        ) : (
          <ul className="max-h-72 overflow-y-auto" aria-label="Members">
            {(members.data ?? []).map((member) => (
              <li key={member.user_id} className="flex items-center gap-2.5 rounded-md px-2 py-1.5">
                <Avatar initials={member.initials} size="sm" />
                <span className="min-w-0 flex-1 truncate text-sm text-gray-900">
                  {member.name}
                  {member.you && <span className="text-gray-500"> (you)</span>}
                </span>
                {member.role === 'admin' && <span className="text-[0.6875rem] text-gray-500">Admin</span>}
              </li>
            ))}
          </ul>
        )}
        {onAdd && (
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              onAdd();
            }}
            className="mt-1 flex w-full items-center gap-2.5 rounded-md border-t border-gray-200 px-2 pt-2.5 pb-1.5 text-sm font-semibold text-blue-600 hover:bg-gray-100"
          >
            <UserPlus className="h-4 w-4" aria-hidden />
            Add people
          </button>
        )}
      </PopoverContent>
    </Popover>
  );
}

// ── The view ────────────────────────────────────────────────────────────────────────────────────

export interface IConversationViewProps {
  conversationId: number;
  chatMe: IChatMe;
  /** The list in its on-screen order, for Alt+Up / Alt+Down. */
  ordered: IConversation[];
  /** `?m=` from the address. */
  targetSeq: number | null;
}

export default function ConversationView({
  conversationId,
  chatMe,
  ordered,
  targetSeq
}: IConversationViewProps): ReactElement {
  const navigate = useNavigate();
  const client = useQueryClient();
  const detail = useConversation(conversationId);
  const { send, retry } = useSendMessage(conversationId);
  const [editLast, setEditLast] = useState(0);
  const [dialog, setDialog] = useState<'details' | 'add' | 'leave' | 'archive' | null>(null);
  const [now, setNow] = useState(() => Date.now());

  // Alt+Up / Alt+Down: the previous or next conversation (3.2 keyboard).
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (!event.altKey || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return;
      const next = neighbour(ordered, conversationId, event.key === 'ArrowUp' ? -1 : 1);
      if (!next) return;
      event.preventDefault();
      navigate(`/app/chat/${next.id}`);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [ordered, conversationId, navigate]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  if (detail.isLoading) {
    return (
      <div className="flex h-full flex-col">
        <div className="border-b border-gray-200 px-5 py-4">
          <Skeleton className="h-7 w-48" />
          <Skeleton className="mt-2 h-4 w-64" />
        </div>
      </div>
    );
  }

  if (detail.isError || !detail.data) {
    const gone = detail.error instanceof ApiError && (detail.error.status === 404 || detail.error.status === 403);
    return (
      <div className="grid h-full place-items-center px-6 text-center">
        <div>
          <p className="text-base font-bold text-gray-900">
            {gone ? "This conversation isn't available to you." : "Couldn't load this conversation."}
          </p>
          <p className="mt-1 text-sm text-gray-500">
            {gone ? 'It may be private, or you may have left it.' : 'Check your connection and try again.'}
          </p>
          <Button
            variant="outline"
            className="mt-4"
            onClick={() => (gone ? navigate('/app/chat') : void detail.refetch())}
          >
            {gone ? 'Back to Team chat' : 'Try again'}
          </Button>
        </div>
      </div>
    );
  }

  const conversation = detail.data;
  const channel = conversation.kind === 'channel';
  const joined = Boolean(conversation.me?.joined);
  const muted = isMuted(conversation, now);
  const canPost = (conversation.can_post ?? chatMe.can.post) && !conversation.archived;
  const level = conversation.me?.notify_level ?? (channel ? 'mentions' : 'all');
  const mutedNote = mutedLine(conversation.me?.muted_until, now);

  const update = async (body: Parameters<typeof patchConversation>[1]): Promise<void> => {
    try {
      const saved = await patchConversation(conversation.id, body);
      rememberConversation(client, saved);
      void client.invalidateQueries({ queryKey: chatKeys.unread });
    } catch (error) {
      toast.error(error);
    }
  };

  const leave = async (): Promise<void> => {
    try {
      await leaveChannel(conversation.id);
      client.setQueryData<IConversation[]>(chatKeys.conversations, (list) =>
        list?.filter((c) => c.id !== conversation.id)
      );
      void client.invalidateQueries({ queryKey: chatKeys.unread });
      setDialog(null);
      navigate('/app/chat');
    } catch (error) {
      toast.error(error);
    }
  };

  const archive = async (archived: boolean): Promise<void> => {
    await update({ archived });
    setDialog(null);
  };

  const title = displayName(conversation);

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Header */}
      <header className="flex flex-none items-start gap-3 border-b border-gray-200 px-4 py-3.5 sm:px-5">
        <button
          type="button"
          onClick={() => navigate('/app/chat')}
          aria-label="Back to conversations"
          className="-ml-1 grid h-9 w-9 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 lg:hidden"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden />
        </button>
        {channel ? (
          <span className="mt-2.5 flex-none text-gray-500">
            {conversation.is_private ? (
              <Lock className="h-4 w-4" aria-label="Private channel" />
            ) : (
              <Hash className="h-4 w-4" aria-hidden />
            )}
          </span>
        ) : (
          <span className="mt-0.5">
            <PeopleAvatar people={conversation.people} size="md" />
          </span>
        )}
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-xl font-bold text-gray-900 sm:text-[1.75rem] sm:leading-9">{title}</h2>
          {(conversation.topic || mutedNote) && (
            <p className="truncate text-sm text-gray-500">
              {[conversation.topic, mutedNote].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
        <div className="flex flex-none items-center gap-1">
          {muted && <BellOff className="h-4 w-4 text-gray-400" aria-label="Muted" />}
          {conversation.kind !== 'dm' && (
            <MembersButton
              conversation={conversation}
              onAdd={conversation.can_add_people ? () => setDialog('add') : null}
            />
          )}
          <Menu>
            <MenuTrigger asChild>
              <button
                type="button"
                aria-label="Conversation options"
                className="grid h-9 w-9 place-items-center rounded-md text-gray-600 hover:bg-gray-100"
              >
                <MoreVertical className="h-4 w-4" aria-hidden />
              </button>
            </MenuTrigger>
            <MenuContent>
              {channel && (
                <MenuItem onSelect={() => setDialog('details')}>
                  <Info className="h-4 w-4 text-gray-500" aria-hidden />
                  Channel details
                </MenuItem>
              )}
              {joined && (
                <>
                  {channel && <MenuSeparator />}
                  {muted ? (
                    <MenuItem onSelect={() => void update({ me: { muted_until: null } })}>
                      <BellOff className="h-4 w-4 text-gray-500" aria-hidden />
                      Unmute
                    </MenuItem>
                  ) : (
                    <>
                      <MenuLabel>Mute</MenuLabel>
                      {MUTE.map((option) => (
                        <MenuItem
                          key={option.choice}
                          onSelect={() => void update({ me: { muted_until: muteUntil(option.choice, new Date()) } })}
                        >
                          <span className="w-4" aria-hidden />
                          {option.label}
                        </MenuItem>
                      ))}
                    </>
                  )}
                  <MenuSeparator />
                  <MenuLabel>Notify me about</MenuLabel>
                  {NOTIFY.map((option) => (
                    <MenuItem key={option.level} onSelect={() => void update({ me: { notify_level: option.level } })}>
                      <Check
                        className={clsx('h-4 w-4 text-blue-600', level !== option.level && 'invisible')}
                        aria-hidden
                      />
                      <span className={clsx(level === option.level && 'font-semibold')}>{option.label}</span>
                    </MenuItem>
                  ))}
                </>
              )}
              {channel && (conversation.can_leave || conversation.can_archive || conversation.can_unarchive) && (
                <MenuSeparator />
              )}
              {channel && conversation.can_leave && (
                <MenuItem onSelect={() => setDialog('leave')}>
                  <LogOut className="h-4 w-4 text-gray-500" aria-hidden />
                  Leave channel
                </MenuItem>
              )}
              {channel && !conversation.archived && conversation.can_archive && (
                <MenuItem danger onSelect={() => setDialog('archive')}>
                  <Archive className="h-4 w-4" aria-hidden />
                  Archive channel
                </MenuItem>
              )}
              {channel && conversation.archived && conversation.can_unarchive && (
                <MenuItem onSelect={() => void archive(false)}>
                  <ArchiveRestore className="h-4 w-4 text-gray-500" aria-hidden />
                  Unarchive channel
                </MenuItem>
              )}
            </MenuContent>
          </Menu>
        </div>
      </header>

      {/* Messages; the key starts each conversation fresh (scroll, "New messages" divider, edits). */}
      <MessageList
        key={conversation.id}
        conversation={conversation}
        chatMe={chatMe}
        targetSeq={targetSeq}
        editLastSignal={editLast}
        onRetry={retry}
      />

      {/* Composer, or why there is none */}
      <div className="flex-none border-t border-gray-200 px-4 pt-3 pb-3 sm:px-4">
        {conversation.archived ? (
          <p className="rounded-lg border border-gray-200 bg-gray-50 px-4 py-3 text-center text-sm text-gray-600">
            This channel is archived. It can be read but not written in.
          </p>
        ) : !canPost ? (
          <p className="rounded-lg border border-gray-200 bg-gray-50 px-4 py-3 text-center text-sm text-gray-600">
            You can read this channel but not post in it.
          </p>
        ) : (
          <Composer
            key={conversation.id}
            placeholder={composerPlaceholder(conversation)}
            conversationId={conversation.id}
            chartCards={chatMe.settings.chart_cards_enabled}
            onSend={send}
            onEditLast={() => setEditLast((value) => value + 1)}
            autoFocus
          />
        )}
      </div>

      {dialog === 'details' && (
        <ChannelDetailsDialog
          conversation={conversation}
          onSaved={(saved) => {
            rememberConversation(client, saved);
            setDialog(null);
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'add' && (
        <AddPeopleDialog
          conversation={conversation}
          groupMax={chatMe.settings.group_dm_max_members}
          onDone={(saved) => {
            rememberConversation(client, saved);
            void client.invalidateQueries({ queryKey: chatKeys.members(conversation.id) });
            setDialog(null);
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'leave' && (
        <ConfirmDialog
          title={`Leave #${title}?`}
          body={
            conversation.is_private
              ? "You won't see this private channel until someone adds you again."
              : 'You can join it again from Browse channels.'
          }
          confirm="Leave channel"
          onConfirm={leave}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'archive' && (
        <ConfirmDialog
          title={`Archive #${title}?`}
          body="It becomes read-only for everyone. You can unarchive it later."
          confirm="Archive channel"
          onConfirm={() => archive(true)}
          onClose={() => setDialog(null)}
        />
      )}
    </div>
  );
}
