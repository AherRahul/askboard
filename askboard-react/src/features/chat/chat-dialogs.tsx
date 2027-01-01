/**
 * Team chat dialogs (plan 13, 3.3 Browse channels, 3.4 New message, 3.5 New channel; 3.2 "Add people" and
 * "Channel details"; 7.2 item 4).
 *
 * Each is a centred modal on the dimmed page with one scroll area and its buttons fixed at the bottom. The person
 * picker (search, chips, check marks) is shared by New message, New channel (private) and Add people; it reads
 * `GET /chat/mention-candidates` without a conversation, so it lists every active member who can read chat (6.7).
 */
import clsx from 'clsx';
import { Check, Hash, Lock, Search, X } from 'lucide-react';
import { FormEvent, ReactElement, ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { FieldError, FieldLabel, FormAlert, TextInput } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import {
  addMembers,
  createChannel,
  joinChannel,
  patchConversation,
  startConversation,
  useBrowseChannels,
  useMembers,
  useMentionCandidates
} from './chat-api';
import {
  canStart,
  channelLine,
  channelNameValid,
  maxPicks,
  newMessageSubtitle,
  normaliseChannelName,
  TOPIC_MAX
} from './chat-logic';
import { Avatar } from './chat-parts';
import type { IChatEffectiveSettings, IConversation, IMentionPerson } from './chat-types';

/** A field's message from a refused request, or the whole message when it isn't about a field. */
function problemOf(error: unknown): { field: string | null; message: string } {
  if (error instanceof ApiError) {
    const fields = error.fields;
    const field = Object.keys(fields)[0];
    if (field) return { field, message: fields[field] };
    return { field: null, message: error.message };
  }
  return { field: null, message: error instanceof Error ? error.message : String(error) };
}

function Footer({ children }: { children: ReactNode }): ReactElement {
  return <div className="flex flex-none justify-end gap-2 border-t border-gray-200 px-6 py-4">{children}</div>;
}

// ── Browse channels (3.3) ───────────────────────────────────────────────────────────────────────

export function BrowseChannelsDialog({
  onOpen,
  onClose
}: {
  onOpen: (conversation: { id: number }) => void;
  onClose: () => void;
}): ReactElement {
  const [text, setText] = useState('');
  const q = useDebounced(text.trim(), 200);
  const channels = useBrowseChannels(q, true);
  const [joining, setJoining] = useState<number | null>(null);

  const join = async (id: number): Promise<void> => {
    setJoining(id);
    try {
      const conversation = await joinChannel(id);
      onOpen(conversation);
    } catch (error) {
      toast.error(error);
    } finally {
      setJoining(null);
    }
  };

  const rows = channels.data ?? [];
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title="Browse channels"
        description="Public channels anyone here can join."
        width="max-w-[24.375rem]"
      >
        <div className="flex-none px-6 pt-4">
          <TextInput
            icon={Search}
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Search channels"
            aria-label="Search channels"
            autoFocus
          />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-3 pt-2 pb-4">
          {channels.isLoading ? (
            <div className="space-y-3 px-3 py-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : channels.isError ? (
            <p className="px-3 py-6 text-center text-sm text-gray-500">Couldn&apos;t load the channels.</p>
          ) : rows.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-gray-500">
              {q ? `No channels match "${q}".` : 'No public channels yet.'}
            </p>
          ) : (
            <ul>
              {rows.map((channel) => (
                <li key={channel.id} className="flex items-center gap-2 rounded-md px-3 py-2 hover:bg-gray-100">
                  <button type="button" onClick={() => onOpen(channel)} className="min-w-0 flex-1 text-left">
                    <span className="flex items-center gap-1.5 text-sm font-bold text-gray-900">
                      <span className="truncate">#{channel.name}</span>
                      {channel.archived && (
                        <span className="rounded-full bg-gray-100 px-1.5 py-0.5 text-[0.625rem] font-semibold text-gray-600">
                          Archived
                        </span>
                      )}
                    </span>
                    <span className="block truncate text-xs text-gray-500">{channelLine(channel)}</span>
                  </button>
                  {channel.joined ? (
                    <span className="flex-none text-xs text-gray-500">Joined</span>
                  ) : channel.archived ? null : (
                    <Button
                      size="sm"
                      variant="outline"
                      loading={joining === channel.id}
                      onClick={() => void join(channel.id)}
                    >
                      Join
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── The person picker ───────────────────────────────────────────────────────────────────────────

interface IPersonPickerProps {
  picked: IMentionPerson[];
  onChange: (people: IMentionPerson[]) => void;
  /** Most people that can be picked; the rest are disabled with `limitLine`. */
  max: number;
  limitLine?: string;
  /** People not offered (already in the conversation). */
  exclude?: Set<number>;
  autoFocus?: boolean;
}

function PersonPicker({
  picked,
  onChange,
  max,
  limitLine,
  exclude,
  autoFocus = false
}: IPersonPickerProps): ReactElement {
  const [text, setText] = useState('');
  const q = useDebounced(text.trim(), 150);
  const candidates = useMentionCandidates(q, null, true, 20);
  const input = useRef<HTMLInputElement>(null);
  const people = (candidates.data?.people ?? []).filter((person) => !exclude?.has(person.id)).slice(0, 8);
  const pickedIds = new Set(picked.map((person) => person.id));
  const full = picked.length >= max;

  const toggle = (person: IMentionPerson): void => {
    if (pickedIds.has(person.id)) onChange(picked.filter((p) => p.id !== person.id));
    else if (!full) {
      onChange([...picked, person]);
      setText('');
      input.current?.focus();
    }
  };

  return (
    <div>
      <div
        className="flex min-h-11 flex-wrap items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-2 py-1.5 focus-within:border-blue-600 focus-within:ring-2 focus-within:ring-blue-600/20"
        onClick={() => input.current?.focus()}
      >
        <Search className="ml-1.5 h-4 w-4 flex-none text-gray-500" aria-hidden />
        {picked.map((person) => (
          <span
            key={person.id}
            className="inline-flex items-center gap-1 rounded-full bg-highlight/45 py-0.5 pr-1 pl-2 text-xs font-semibold text-blue-800"
          >
            {person.name}
            <button
              type="button"
              aria-label={`Remove ${person.name}`}
              onClick={(event) => {
                event.stopPropagation();
                onChange(picked.filter((p) => p.id !== person.id));
              }}
              className="grid h-4 w-4 place-items-center rounded-full hover:bg-blue-800/10"
            >
              <X className="h-3 w-3" aria-hidden />
            </button>
          </span>
        ))}
        <input
          ref={input}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Backspace' && !text && picked.length > 0) onChange(picked.slice(0, -1));
          }}
          placeholder={picked.length === 0 ? 'Search people by name' : ''}
          aria-label="Search people by name"
          autoFocus={autoFocus}
          className="h-7 min-w-[8rem] flex-1 !border-0 !bg-transparent !p-0 text-[0.9375rem] !shadow-none !ring-0 !outline-none"
        />
      </div>
      {/* A fixed height: the list narrows as a name is typed and fills again once someone is picked (the search
          clears), and a box that followed it made the dialog jump, moving Add away from the pointer. */}
      <div className="mt-2 h-64 overflow-hidden rounded-lg border border-gray-200">
        {candidates.isLoading ? (
          <div className="space-y-2 p-3">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : people.length === 0 ? (
          <p className="px-3 py-4 text-center text-sm text-gray-500">No one found.</p>
        ) : (
          <ul className="h-full overflow-y-auto p-1" aria-label="People">
            {people.map((person) => {
              const on = pickedIds.has(person.id);
              const disabled = full && !on;
              return (
                <li key={person.id}>
                  <button
                    type="button"
                    onClick={() => toggle(person)}
                    disabled={disabled}
                    aria-pressed={on}
                    className={clsx(
                      'flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left',
                      disabled ? 'cursor-not-allowed opacity-50' : 'hover:bg-gray-100'
                    )}
                  >
                    <Avatar initials={person.initials} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-semibold text-gray-900">{person.name}</span>
                      <span className="block truncate text-xs text-gray-500">{person.email}</span>
                    </span>
                    {on && <Check className="h-4 w-4 flex-none text-blue-600" aria-hidden />}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      {full && limitLine && <p className="mt-2 text-xs text-gray-500">{limitLine}</p>}
    </div>
  );
}

// ── New message (3.4) ───────────────────────────────────────────────────────────────────────────

export function NewMessageDialog({
  settings,
  onStarted,
  onClose
}: {
  settings: IChatEffectiveSettings;
  onStarted: (conversation: IConversation) => void;
  onClose: () => void;
}): ReactElement {
  const [picked, setPicked] = useState<IMentionPerson[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const max = maxPicks(settings);

  const start = async (): Promise<void> => {
    setBusy(true);
    setProblem(null);
    try {
      onStarted(await startConversation(picked.map((person) => person.id)));
    } catch (error) {
      setProblem(problemOf(error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="New message" description={newMessageSubtitle(settings)} width="max-w-[28rem]">
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-5">
          <PersonPicker
            picked={picked}
            onChange={setPicked}
            max={max}
            limitLine={`A group message can have up to ${settings.group_dm_max_members} people.`}
            autoFocus
          />
          {picked.length === 1 && !settings.allow_dms && (
            <p className="mt-2 text-xs text-gray-500">Direct messages are switched off in this workspace.</p>
          )}
          {problem && (
            <div className="mt-3">
              <FormAlert>{problem}</FormAlert>
            </div>
          )}
        </div>
        <Footer>
          <DialogClose asChild>
            <Button variant="ghost">Cancel</Button>
          </DialogClose>
          <Button onClick={() => void start()} loading={busy} disabled={!canStart(picked.length, settings)}>
            Start conversation
          </Button>
        </Footer>
      </DialogContent>
    </Dialog>
  );
}

// ── New channel (3.5) ───────────────────────────────────────────────────────────────────────────

export function NewChannelDialog({
  onCreated,
  onClose
}: {
  onCreated: (conversation: IConversation) => void;
  onClose: () => void;
}): ReactElement {
  const [name, setName] = useState('');
  const [topic, setTopic] = useState('');
  const [privateOn, setPrivateOn] = useState(false);
  const [people, setPeople] = useState<IMentionPerson[]>([]);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<{ name?: string; topic?: string; form?: string }>({});

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!channelNameValid(name)) return;
    setBusy(true);
    setErrors({});
    try {
      const conversation = await createChannel({
        name,
        topic: topic.trim(),
        is_private: privateOn,
        member_ids: privateOn ? people.map((person) => person.id) : []
      });
      onCreated(conversation);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'name_taken') setErrors({ name: error.message });
      else {
        const { field, message } = problemOf(error);
        if (field === 'name' || field === 'topic') setErrors({ [field]: message });
        else setErrors({ form: message });
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="New channel" width="max-w-[28rem]">
        <form onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-1 flex-col" noValidate>
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-4 pb-5">
            {errors.form && <FormAlert>{errors.form}</FormAlert>}
            <div>
              <FieldLabel htmlFor="chat-channel-name">Name</FieldLabel>
              <div className="relative">
                <Hash
                  className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
                  aria-hidden
                />
                <input
                  id="chat-channel-name"
                  value={name}
                  onChange={(event) => setName(normaliseChannelName(event.target.value))}
                  placeholder="sales-weekly"
                  maxLength={80}
                  autoFocus
                  aria-invalid={Boolean(errors.name) || undefined}
                  aria-describedby={errors.name ? 'chat-channel-name-error' : undefined}
                  className={clsx('h-11 w-full !pl-10 text-[0.9375rem]', errors.name && '!border-red-500')}
                />
              </div>
              {errors.name ? (
                <FieldError id="chat-channel-name-error">{errors.name}</FieldError>
              ) : (
                <p className="mt-1.5 text-xs text-gray-500">Lower case letters, digits, hyphens and underscores.</p>
              )}
            </div>
            <div>
              <FieldLabel htmlFor="chat-channel-topic" aside={<span className="text-xs text-gray-500">Optional</span>}>
                Topic
              </FieldLabel>
              <TextInput
                id="chat-channel-topic"
                value={topic}
                onChange={(event) => setTopic(event.target.value.slice(0, TOPIC_MAX))}
                placeholder="What is this channel about?"
                invalid={Boolean(errors.topic)}
              />
              {errors.topic && <FieldError>{errors.topic}</FieldError>}
            </div>
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-gray-900">Private channel</p>
                <p className="text-xs text-gray-500">Only people you add can see it.</p>
              </div>
              <Switch checked={privateOn} onChange={setPrivateOn} label="Private channel" />
            </div>
            {privateOn && (
              <div>
                <p className="mb-1.5 text-sm font-semibold text-gray-900">Add people</p>
                <PersonPicker picked={people} onChange={setPeople} max={200} />
              </div>
            )}
          </div>
          <Footer>
            <DialogClose asChild>
              <Button variant="ghost">Cancel</Button>
            </DialogClose>
            <Button type="submit" loading={busy} disabled={!channelNameValid(name)}>
              Create channel
            </Button>
          </Footer>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ── Add people (3.2 members popover) ────────────────────────────────────────────────────────────

export function AddPeopleDialog({
  conversation,
  groupMax,
  onDone,
  onClose
}: {
  conversation: IConversation;
  /** Group size (settings, capped by the plan): a group can't grow past it. */
  groupMax: number;
  onDone: (conversation: IConversation) => void;
  onClose: () => void;
}): ReactElement {
  const members = useMembers(conversation.id);
  const [picked, setPicked] = useState<IMentionPerson[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const exclude = useMemo(() => new Set((members.data ?? []).map((member) => member.user_id)), [members.data]);
  const group = conversation.kind === 'group';
  const room = group ? Math.max(0, groupMax - conversation.member_count) : 200;

  const add = async (): Promise<void> => {
    setBusy(true);
    setProblem(null);
    try {
      onDone(
        await addMembers(
          conversation.id,
          picked.map((person) => person.id)
        )
      );
    } catch (error) {
      // group_full, dm_fixed, group_exists, not_found: the server's sentence says what to do.
      setProblem(problemOf(error).message);
    } finally {
      setBusy(false);
    }
  };

  const where = conversation.kind === 'channel' ? `#${conversation.name ?? ''}` : 'this group';
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Add people" description={`Add people to ${where}.`} width="max-w-[28rem]">
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-5">
          <PersonPicker
            picked={picked}
            onChange={setPicked}
            max={room}
            limitLine={group ? `A group message can have up to ${groupMax} people.` : undefined}
            exclude={exclude}
            autoFocus
          />
          {problem && (
            <div className="mt-3">
              <FormAlert>{problem}</FormAlert>
            </div>
          )}
        </div>
        <Footer>
          <DialogClose asChild>
            <Button variant="ghost">Cancel</Button>
          </DialogClose>
          <Button onClick={() => void add()} loading={busy} disabled={picked.length === 0}>
            Add
          </Button>
        </Footer>
      </DialogContent>
    </Dialog>
  );
}

// ── Channel details (3.2 "..." menu) ────────────────────────────────────────────────────────────

export function ChannelDetailsDialog({
  conversation,
  onSaved,
  onClose
}: {
  conversation: IConversation;
  onSaved: (conversation: IConversation) => void;
  onClose: () => void;
}): ReactElement {
  const editable = Boolean(conversation.can_admin) && !conversation.archived;
  const [name, setName] = useState(conversation.name ?? '');
  const [topic, setTopic] = useState(conversation.topic ?? '');
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<{ name?: string; topic?: string; form?: string }>({});
  useEffect(() => setErrors({}), [name, topic]);

  const changed = name !== (conversation.name ?? '') || topic !== (conversation.topic ?? '');
  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!changed || !channelNameValid(name)) return;
    setBusy(true);
    try {
      const body: { name?: string; topic?: string } = {};
      if (name !== conversation.name) body.name = name;
      if (topic !== (conversation.topic ?? '')) body.topic = topic.trim();
      onSaved(await patchConversation(conversation.id, body));
    } catch (error) {
      const { field, message } = problemOf(error);
      if (error instanceof ApiError && error.code === 'name_taken') setErrors({ name: message });
      else if (field === 'name' || field === 'topic') setErrors({ [field]: message });
      else setErrors({ form: message });
    } finally {
      setBusy(false);
    }
  };

  const created = conversation.created_at
    ? new Date(conversation.created_at).toLocaleDateString(undefined, {
        day: 'numeric',
        month: 'short',
        year: 'numeric'
      })
    : null;
  const by = conversation.created_by?.name;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Channel details" width="max-w-[28rem]">
        <form onSubmit={(event) => void save(event)} className="flex min-h-0 flex-1 flex-col" noValidate>
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-4 pb-5">
            {errors.form && <FormAlert>{errors.form}</FormAlert>}
            <div>
              <FieldLabel htmlFor="chat-details-name">Name</FieldLabel>
              <div className="relative">
                {conversation.is_private ? (
                  <Lock
                    className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
                    aria-hidden
                  />
                ) : (
                  <Hash
                    className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
                    aria-hidden
                  />
                )}
                <input
                  id="chat-details-name"
                  value={name}
                  onChange={(event) => setName(normaliseChannelName(event.target.value))}
                  readOnly={!editable}
                  maxLength={80}
                  aria-invalid={Boolean(errors.name) || undefined}
                  className={clsx('h-11 w-full !pl-10 text-[0.9375rem]', errors.name && '!border-red-500')}
                />
              </div>
              {errors.name && <FieldError>{errors.name}</FieldError>}
            </div>
            <div>
              <FieldLabel htmlFor="chat-details-topic">Topic</FieldLabel>
              <TextInput
                id="chat-details-topic"
                value={topic}
                onChange={(event) => setTopic(event.target.value.slice(0, TOPIC_MAX))}
                readOnly={!editable}
                placeholder={editable ? 'What is this channel about?' : 'No topic'}
                invalid={Boolean(errors.topic)}
              />
              {errors.topic && <FieldError>{errors.topic}</FieldError>}
            </div>
            <dl className="space-y-1 text-sm">
              <div className="flex gap-2">
                <dt className="text-gray-500">Kind</dt>
                <dd className="text-gray-900">
                  {conversation.is_private ? 'Private channel' : 'Public channel'}
                  {conversation.is_default ? ' · default channel' : ''}
                  {conversation.archived ? ' · archived' : ''}
                </dd>
              </div>
              {(by || created) && (
                <div className="flex gap-2">
                  <dt className="text-gray-500">Created</dt>
                  <dd className="text-gray-900">
                    {[by ? `by ${by}` : null, created ? `on ${created}` : null].filter(Boolean).join(' ')}
                  </dd>
                </div>
              )}
            </dl>
          </div>
          <Footer>
            <DialogClose asChild>
              <Button variant="ghost">{editable ? 'Cancel' : 'Close'}</Button>
            </DialogClose>
            {editable && (
              <Button type="submit" loading={busy} disabled={!changed || !channelNameValid(name)}>
                Save
              </Button>
            )}
          </Footer>
        </form>
      </DialogContent>
    </Dialog>
  );
}
