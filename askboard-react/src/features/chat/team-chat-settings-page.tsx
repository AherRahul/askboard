/**
 * Settings > Team chat, /app/settings/chat (plan 13, 3.8 and 4.1; 7.2 item 8). Eight cards:
 *
 *   1. Team chat: the switch is the Team chat module of Workspace features (plan 07, 3.19), saved with
 *      `PUT /workspace/features` and followed by a session refresh, since the rights change with it.
 *   2. Conversations, 3. @all, 4. Notifications, 5. History: values in a draft behind the Unsaved changes bar,
 *      saved with `PUT /chat/settings` (only the changed keys). A value out of range is red with "Enter a number
 *      from {min} to {max}." and Save waits.
 *   6. Channels: the Default switch is part of the draft; Archive and Unarchive ask first and act at once.
 *   7. Encryption: the key version line and "Rotate key" (asks first).
 *   8. Usage: five totals over the last 30 days and messages per day.
 *
 * Who: Manage Team chat. With chat switched off nobody holds it (switched-off parts drop their rights), so members who
 * manage the organization open the page too and see card 1 only, to switch chat back on. Others get "This section
 * isn't available to you." (plan 07, 3.22).
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  Archive,
  ArchiveRestore,
  ArrowRight,
  BarChart3,
  Bell,
  Hash,
  KeyRound,
  Lock,
  Megaphone,
  MessagesSquare,
  ShieldCheck,
  Timer
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ApiError, refreshSession, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { useSession } from '../session/session';
import { FEATURES_QUERY, setModule, switchesFrom } from '../settings/features-logic';
import SectionCard from '../settings/section-card';
import SectionUnavailable from '../settings/section-unavailable';
import { useUnsavedBar } from '../settings/settings-frame';
import { hasChanges } from '../settings/settings-logic';
import { archiveChannel, chatKeys, rotateChatKey, saveChatSettings, useChatSettings } from './chat-api';
import {
  draftFrom,
  IChatSettingsDraft,
  isDefault,
  keyLine,
  NumberSetting,
  settingsChanges,
  settingsProblems,
  withDefault
} from './chat-logic';
import type { IChatSettingsChannel, IChatSettingsReply, IChatUsage } from './chat-types';

const CHAT_PART = 'chat.chat';

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

/** A row of a card: label over helper at the left, the control at the right; thin lines between rows. */
function Row({
  id,
  label,
  help,
  children
}: {
  id: string;
  label: string;
  help?: ReactNode;
  children: ReactNode;
}): ReactElement {
  return (
    <div
      id={id}
      className="flex items-center justify-between gap-4 border-t border-gray-200 py-3.5 first:border-t-0 first:pt-0 last:pb-0"
    >
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-900">{label}</p>
        {help && <p className="mt-0.5 text-xs text-gray-500">{help}</p>}
      </div>
      <div className="flex-none">{children}</div>
    </div>
  );
}

function NumberInput({
  id,
  label,
  value,
  unit,
  error,
  disabled,
  onChange
}: {
  id: string;
  label: string;
  value: string;
  unit: string;
  error?: string;
  disabled: boolean;
  onChange: (value: string) => void;
}): ReactElement {
  return (
    <div className="text-right">
      <div className="flex items-center justify-end gap-2">
        <input
          id={id}
          inputMode="numeric"
          aria-label={label}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value.replace(/[^\d]/g, ''))}
          aria-invalid={Boolean(error) || undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          className={clsx('h-9 w-[4.5rem] text-sm', error && '!border-red-500')}
        />
        <span className="w-14 text-left text-xs text-gray-500">{unit}</span>
      </div>
      {error && (
        <p id={`${id}-error`} className="mt-1 max-w-[16rem] text-xs text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

function Tile({ label, value }: { label: string; value: number }): ReactElement {
  return (
    <div className="rounded-xl border border-gray-200 px-3.5 py-3">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="mt-0.5 text-xl font-bold text-gray-900 tabular-nums">{value.toLocaleString()}</p>
    </div>
  );
}

/** Messages per day over the 30 days, a plain line (3.8 card 8); each day says its numbers on hover. */
function UsageLine({ usage }: { usage: IChatUsage }): ReactElement {
  const series = usage.series;
  const width = 600;
  const height = 120;
  const top = Math.max(1, ...series.map((day) => day.messages));
  const step = series.length > 1 ? width / (series.length - 1) : width;
  const y = (value: number): number => height - 6 - (value / top) * (height - 16);
  const points = series.map((day, index) => `${(index * step).toFixed(1)},${y(day.messages).toFixed(1)}`).join(' ');
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      className="mt-4 h-32 w-full"
      role="img"
      aria-label="Messages per day, last 30 days"
    >
      <line
        x1="0"
        x2={width}
        y1={height - 6}
        y2={height - 6}
        className="stroke-gray-200"
        strokeWidth="1"
        vectorEffect="non-scaling-stroke"
      />
      {series.length > 0 && (
        <polyline
          points={points}
          fill="none"
          className="stroke-blue-600"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
          strokeLinejoin="round"
        />
      )}
      {series.map((day, index) => (
        <rect key={day.day} x={index * step - step / 2} y="0" width={step} height={height} fill="transparent">
          <title>
            {`${new Date(`${day.day}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}: ${day.messages} messages, ${day.active_authors} people posting`}
          </title>
        </rect>
      ))}
    </svg>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function TeamChatSettingsPage(): ReactElement {
  const { can } = useSession();
  const queryClient = useQueryClient();
  const manageChat = can('chat.manage');
  const manageOrg = can('organization.manage');
  const allowed = manageChat || manageOrg;

  const features = useQuery({
    queryKey: FEATURES_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/features')),
    enabled: allowed
  });
  const chatModule = features.data?.modules.find((module) =>
    module.submodules.some((part) => part.place === CHAT_PART)
  );
  const chatOn = features.data
    ? (switchesFrom(features.data)[CHAT_PART] ?? chatModule?.submodules.find((p) => p.place === CHAT_PART)?.on ?? false)
    : null;

  // The chat settings themselves need Manage Team chat, which a switched-off chat takes away.
  const settings = useChatSettings(allowed && manageChat && chatOn === true);
  const reply = settings.data;

  const saved = useMemo(
    () => (chatOn === null ? null : reply ? draftFrom(reply.settings, chatOn) : null),
    [reply, chatOn]
  );
  const [draft, setDraft] = useState<IChatSettingsDraft | null>(null);
  const [enabledDraft, setEnabledDraft] = useState<boolean | null>(null);
  const [serverErrors, setServerErrors] = useState<Partial<Record<NumberSetting, string>>>({});
  const [saving, setSaving] = useState(false);
  const [confirm, setConfirm] = useState<
    { kind: 'archive' | 'unarchive'; channel: IChatSettingsChannel } | 'rotate' | null
  >(null);

  // The draft starts from the saved values and follows them until the person changes something.
  useEffect(() => {
    if (saved && (!draft || !hasChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [saved]);
  useEffect(() => {
    if (chatOn !== null && enabledDraft === null) setEnabledDraft(chatOn);
  }, [chatOn, enabledDraft]);

  const problems = useMemo(
    () => ({ ...(draft && reply ? settingsProblems(draft, reply.plan) : {}), ...serverErrors }),
    [draft, reply, serverErrors]
  );
  const valid = Object.keys(problems).length === 0;
  const switchChanged = chatOn !== null && enabledDraft !== null && enabledDraft !== chatOn;
  const settingsDirty = Boolean(saved && draft && hasChanges(saved, draft));
  const dirty = allowed && (switchChanged || (manageChat && settingsDirty));

  const onSave = async (): Promise<void> => {
    setSaving(true);
    try {
      if (settingsDirty && saved && draft && chatOn) {
        const next = await saveChatSettings(settingsChanges(saved, draft));
        queryClient.setQueryData<IChatSettingsReply>(chatKeys.settings, next);
        setDraft(draftFrom(next.settings, chatOn));
        void queryClient.invalidateQueries({ queryKey: chatKeys.me });
      }
      if (switchChanged && enabledDraft !== null) {
        const switches = chatModule ? setModule(chatModule, {}, enabledDraft) : { chat: enabledDraft };
        const next = await unwrap(api.PUT('/api/v2/workspace/features', { body: { switches } }));
        queryClient.setQueryData(FEATURES_QUERY, next);
        try {
          await refreshSession();
        } catch {
          // the client sends the person to sign-in when the session is over
        }
        void queryClient.invalidateQueries({ queryKey: ['chat'] });
      }
      setServerErrors({});
      toast.success('Settings saved');
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fields).length > 0)
        setServerErrors(error.fields as Partial<Record<NumberSetting, string>>);
      toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  useUnsavedBar({
    dirty,
    saving,
    canSave: valid,
    onSave: () => void onSave(),
    onDiscard: () => {
      setDraft(saved);
      setEnabledDraft(chatOn);
      setServerErrors({});
    }
  });

  if (!allowed) return <SectionUnavailable />;
  if (features.isLoading || chatOn === null || enabledDraft === null) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-40 w-full rounded-2xl" />
        <Skeleton className="h-72 w-full rounded-2xl" />
      </div>
    );
  }

  const set = <K extends keyof IChatSettingsDraft>(key: K, value: IChatSettingsDraft[K]): void => {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
    if (key in serverErrors) {
      setServerErrors((current) => {
        const next = { ...current };
        delete next[key as NumberSetting];
        return next;
      });
    }
  };
  const plan = reply?.plan;

  const card1 = (
    <SectionCard
      id="setting-chat-enabled"
      icon={MessagesSquare}
      title="Team chat"
      subtitle="Chat next to your charts and boards: channels, direct messages and @mentions."
      aside={
        <Switch
          checked={enabledDraft}
          onChange={setEnabledDraft}
          disabled={!manageOrg || !chatModule || chatModule.plan_off}
          label="Team chat"
        />
      }
    >
      <p className="text-[0.9375rem] text-gray-700">
        {enabledDraft ? (
          <>
            Team chat is <strong className="text-gray-900">on</strong> for this workspace. Each role in Team &amp; roles
            sets who can create channels, use @all and manage Team chat.
          </>
        ) : (
          <>
            Team chat is <strong className="text-gray-900">off</strong> for this workspace. Nobody can open it, and
            nothing is deleted.
          </>
        )}
      </p>
      {chatModule?.plan_off && <p className="mt-1 text-xs text-gray-500">Not in your plan</p>}
      <Link
        to="/app/users/roles"
        className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-blue-600 hover:underline"
      >
        Choose what each role can do in Team chat
        <ArrowRight className="h-3.5 w-3.5" aria-hidden />
      </Link>
    </SectionCard>
  );

  // Team chat off (or no Manage Team chat): only the switch.
  if (!chatOn || !manageChat) {
    return (
      <div className="space-y-4">
        {card1}
        {chatOn && !manageChat && (
          <p className="text-sm text-gray-500">The other Team chat settings need the Manage Team chat right.</p>
        )}
      </div>
    );
  }

  if (settings.isError) {
    return (
      <div className="space-y-4">
        {card1}
        <p className="text-sm text-gray-500">
          Couldn&apos;t load the Team chat settings.{' '}
          <button
            type="button"
            onClick={() => void settings.refetch()}
            className="font-semibold text-blue-600 hover:underline"
          >
            Try again
          </button>
        </p>
      </div>
    );
  }

  if (!reply || !draft) {
    return (
      <div className="space-y-4">
        {card1}
        <Skeleton className="h-72 w-full rounded-2xl" />
      </div>
    );
  }

  const number = (key: NumberSetting, label: string, unit: string): ReactElement => (
    <NumberInput
      id={`chat-${key}`}
      label={label}
      value={draft[key]}
      unit={unit}
      error={problems[key]}
      disabled={saving}
      onChange={(value) => set(key, value)}
    />
  );

  const runArchive = async (channel: IChatSettingsChannel, archived: boolean): Promise<void> => {
    try {
      const row = await archiveChannel(channel.id, archived);
      queryClient.setQueryData<IChatSettingsReply>(chatKeys.settings, (current) =>
        current
          ? {
              ...current,
              channels: current.channels.map((item) =>
                item.id === channel.id ? { ...item, ...(row as IChatSettingsChannel) } : item
              ),
              settings: archived
                ? {
                    ...current.settings,
                    default_channels: current.settings.default_channels.filter((id) => id !== channel.id)
                  }
                : current.settings
            }
          : current
      );
      if (archived) setDraft((current) => (current ? withDefault(current, channel.id, false) : current));
      void queryClient.invalidateQueries({ queryKey: chatKeys.conversations });
      setConfirm(null);
    } catch (error) {
      toast.error(error);
    }
  };

  const rotate = async (): Promise<void> => {
    try {
      const { key } = await rotateChatKey();
      queryClient.setQueryData<IChatSettingsReply>(chatKeys.settings, (current) =>
        current ? { ...current, key } : current
      );
      setConfirm(null);
    } catch (error) {
      toast.error(error);
    }
  };

  const totals = reply.usage.totals;

  return (
    <div className="space-y-4">
      {card1}

      <SectionCard
        icon={MessagesSquare}
        title="Conversations"
        subtitle="The conversations members may start, and how they can change their messages later."
      >
        <Row id="setting-chat-dms" label="Direct messages" help="One-to-one conversations between members.">
          <Switch checked={draft.allow_dms} onChange={(on) => set('allow_dms', on)} label="Direct messages" />
        </Row>
        <Row id="setting-chat-group-dms" label="Group messages" help="Private chats for a small group.">
          <Switch
            checked={draft.allow_group_dms}
            onChange={(on) => set('allow_group_dms', on)}
            label="Group messages"
          />
        </Row>
        <Row
          id="setting-chat-group-size"
          label="Group size"
          help="The most people a group message can hold, counting the sender."
        >
          {number('group_dm_max_members', 'Group size', 'people')}
        </Row>
        <Row
          id="setting-chat-edit-window"
          label="Editing"
          help="Minutes after sending that an author can still edit (0 means no limit)."
        >
          {number('edit_window_minutes', 'Editing', 'minutes')}
        </Row>
        <Row
          id="setting-chat-delete-own"
          label="People can delete their own messages"
          help="Team chat admins can remove any message either way, and the Audit trail records it."
        >
          <Switch
            checked={draft.allow_delete_own}
            onChange={(on) => set('allow_delete_own', on)}
            label="People can delete their own messages"
          />
        </Row>
      </SectionCard>

      <SectionCard
        icon={Megaphone}
        title="@all"
        subtitle="Pings everyone in the workspace. It works in public channels only, for roles that have Notify Everyone."
      >
        <Row id="setting-chat-allow-all" label="Allow @all">
          <Switch
            checked={draft.allow_mention_all}
            onChange={(on) => set('allow_mention_all', on)}
            label="Allow @all"
          />
        </Row>
        <Row id="setting-chat-all-per-hour" label="Per person" help="How often one person can use it per hour.">
          {number('mention_all_per_hour', 'Per person', 'per hour')}
        </Row>
        <Row
          id="setting-chat-all-per-day"
          label="For the workspace"
          help="How often it can be used per day, counting everyone."
        >
          {number('mention_all_per_day', 'For the workspace', 'per day')}
        </Row>
      </SectionCard>

      <SectionCard
        icon={Bell}
        title="Notifications"
        subtitle="Defaults for each member. Anyone can change their own under their notification settings."
      >
        <Row
          id="setting-chat-email"
          label="Email people about messages they missed"
          help={
            plan && !plan.email
              ? 'Not in your plan'
              : 'Goes out when a message is still unread once the delay below has passed and the person is offline.'
          }
        >
          <Switch
            checked={draft.email_default && Boolean(plan?.email ?? true)}
            onChange={(on) => set('email_default', on)}
            disabled={plan ? !plan.email : false}
            label="Email people about messages they missed"
          />
        </Row>
        <Row id="setting-chat-email-delay" label="Email delay">
          {number('email_delay_minutes', 'Email delay', 'minutes')}
        </Row>
        <Row
          id="setting-chat-push"
          label="Mobile push"
          help={
            plan && !plan.push
              ? 'Not in your plan'
              : "Each member's default for phone alerts. There's no phone app, so none are sent."
          }
        >
          <Switch
            checked={draft.push_default && Boolean(plan?.push ?? true)}
            onChange={(on) => set('push_default', on)}
            disabled={plan ? !plan.push : false}
            label="Mobile push"
          />
        </Row>
        <Row
          id="setting-chat-push-text"
          label="Include message text in notifications"
          help="When off, emails about missed messages say who wrote, but not what they wrote."
        >
          <Switch
            checked={draft.push_show_text}
            onChange={(on) => set('push_show_text', on)}
            label="Include message text in notifications"
          />
        </Row>
      </SectionCard>

      <SectionCard icon={Timer} title="History" subtitle="How long messages stay before they are removed.">
        <Row
          id="setting-chat-retention"
          label="Keep messages for"
          help={
            plan?.history_days
              ? `Your plan keeps at most ${plan.history_days.toLocaleString()} days.`
              : 'Set 0 to never delete them.'
          }
        >
          {number('retention_days', 'Keep messages for', 'days')}
        </Row>
      </SectionCard>

      <SectionCard
        id="setting-chat-channels"
        icon={Hash}
        title="Channels"
        subtitle="Every member joins the default channels the first time they open Team chat. Archived channels can be read but not posted in."
      >
        {reply.channels.length === 0 ? (
          <p className="text-sm text-gray-500">No channels yet.</p>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[30rem] text-left text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-xs text-gray-500">
                  <th className="py-2 pr-4 font-semibold">Channel</th>
                  <th className="py-2 pr-4 font-semibold">Members</th>
                  <th className="py-2 pr-4 font-semibold">Default</th>
                  <th className="py-2">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {reply.channels.map((channel) => (
                  <tr key={channel.id} className="border-b border-gray-100 last:border-0">
                    <td className="py-3 pr-4">
                      <span
                        className={clsx(
                          'inline-flex items-center gap-2',
                          channel.archived ? 'text-gray-400' : 'text-gray-900'
                        )}
                      >
                        {channel.is_private ? (
                          <Lock className="h-3.5 w-3.5" aria-label="Private" />
                        ) : (
                          <Hash className="h-3.5 w-3.5" aria-hidden />
                        )}
                        {channel.name}
                        {channel.archived && (
                          <span className="rounded-full bg-gray-100 px-1.5 py-0.5 text-[0.625rem] font-semibold text-gray-600">
                            Archived
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="py-3 pr-4 text-gray-700 tabular-nums">{channel.member_count.toLocaleString()}</td>
                    <td className="py-3 pr-4">
                      <Switch
                        checked={isDefault(draft, channel.id)}
                        onChange={(on) =>
                          setDraft((current) => (current ? withDefault(current, channel.id, on) : current))
                        }
                        disabled={channel.is_private || channel.archived}
                        label={`Default channel #${channel.name}`}
                      />
                    </td>
                    <td className="py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setConfirm({ kind: channel.archived ? 'unarchive' : 'archive', channel })}
                        className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm font-semibold text-gray-700 hover:bg-gray-100"
                      >
                        {channel.archived ? (
                          <ArchiveRestore className="h-4 w-4" aria-hidden />
                        ) : (
                          <Archive className="h-4 w-4" aria-hidden />
                        )}
                        {channel.archived ? 'Unarchive' : 'Archive'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>

      <SectionCard
        id="setting-chat-key"
        icon={KeyRound}
        title="Encryption"
        subtitle="Stored messages are encrypted with a key that belongs to this workspace. After a rotation, new messages use the new key straight away and older ones are re-encrypted with it in the background."
        aside={
          <Button variant="outline" size="sm" disabled={reply.key.rotating} onClick={() => setConfirm('rotate')}>
            Rotate key
          </Button>
        }
      >
        <p className="flex items-center gap-2 text-sm text-gray-700">
          <ShieldCheck className="h-4 w-4 text-blue-600" aria-hidden />
          {keyLine(reply.key)}
        </p>
      </SectionCard>

      <SectionCard
        id="setting-chat-usage"
        icon={BarChart3}
        title="Usage"
        subtitle="Totals for the past 30 days, no message content."
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <Tile label="Messages" value={totals.messages} />
          <Tile label="People posting" value={totals.active_authors} />
          <Tile label="Mentions" value={totals.mentions} />
          <Tile label="@all" value={totals.all_mentions} />
          <Tile label="Emails sent" value={totals.email_sent} />
        </div>
        <UsageLine usage={reply.usage} />
      </SectionCard>

      {confirm === 'rotate' && (
        <ConfirmDialog
          title="Rotate the Team chat key?"
          body="New messages use the new key straight away. Older ones are re-encrypted with it in the background."
          confirm="Rotate key"
          danger={false}
          onConfirm={rotate}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm && confirm !== 'rotate' && confirm.kind === 'archive' && (
        <ConfirmDialog
          title={`Archive #${confirm.channel.name}?`}
          body="It becomes read-only for everyone. You can unarchive it later."
          confirm="Archive"
          onConfirm={() => runArchive(confirm.channel, true)}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm && confirm !== 'rotate' && confirm.kind === 'unarchive' && (
        <ConfirmDialog
          title={`Unarchive #${confirm.channel.name}?`}
          body="Members can write in it again."
          confirm="Unarchive"
          danger={false}
          onConfirm={() => runArchive(confirm.channel, false)}
          onClose={() => setConfirm(null)}
        />
      )}
    </div>
  );
}
