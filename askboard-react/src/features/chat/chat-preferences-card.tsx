/**
 * User Settings, part 3: the Team chat notifications card, wired (plan 13, 3.7; plan 00, 3.19; 7.2 item 7).
 *
 * - "Unread mentions and direct messages by email": "Workspace default (on)", "On, once unread for 5 minutes",
 *   "Off" ("(on)" follows the workspace's email setting, "5" is its Email delay).
 * - "Phone notifications" and "Tell me about @all mentions": switches.
 * - Without chat email or push in the plan, that control is disabled with "Not in your plan". With push in the
 *   plan, the switch still says no phone notifications are sent, since there is no phone app.
 *
 * Each change is saved at once with `PUT /chat/me/notification-preferences` (the card sits under the account form,
 * apart from its Save, like the two-step card). Hidden without Read Team chat (chat off included).
 */
import { useQueryClient } from '@tanstack/react-query';
import { BellRing } from 'lucide-react';
import { ReactElement, useId, useState } from 'react';
import { Select, Switch } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { chatKeys, savePreferences, usePreferences } from './chat-api';
import { emailChoices } from './chat-logic';
import type { EmailMentions, IChatPreferences } from './chat-types';

const NOT_IN_PLAN = 'Not in your plan';
/** The server stores the push switches but sends nothing: there is no phone app (askboard-server/app/chat/notify.py). */
const NO_PHONE_APP = "There's no phone app, so none are sent.";

export default function ChatPreferencesCard(): ReactElement | null {
  const { can } = useSession();
  const enabled = can('chat.read');
  const preferences = usePreferences(enabled);
  const client = useQueryClient();
  const ids = useId();
  const [saving, setSaving] = useState(false);

  if (!enabled) return null;

  const save = async (
    change: Partial<Pick<IChatPreferences, 'email_mentions' | 'push_enabled' | 'receive_all_mentions'>>
  ): Promise<void> => {
    const before = client.getQueryData<IChatPreferences>(chatKeys.preferences);
    // Show the choice at once; put it back if the server refuses.
    client.setQueryData<IChatPreferences>(chatKeys.preferences, (current) =>
      current ? { ...current, ...change } : current
    );
    setSaving(true);
    try {
      client.setQueryData(chatKeys.preferences, await savePreferences(change));
      toast.success('Team chat notifications saved.');
    } catch (error) {
      client.setQueryData(chatKeys.preferences, before);
      toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  const data = preferences.data;
  return (
    <section className="mt-4 rounded-lg border border-gray-200 p-4" aria-busy={saving || undefined}>
      <p className="flex items-center gap-2 font-semibold text-gray-900">
        <BellRing className="h-4 w-4 text-blue-600" aria-hidden />
        Team chat notifications
      </p>
      {preferences.isLoading ? (
        <div className="mt-3 space-y-3">
          <Skeleton className="h-11 w-full" />
          <Skeleton className="h-6 w-full" />
        </div>
      ) : preferences.isError || !data ? (
        <p className="mt-3 text-sm text-gray-500">
          Couldn&apos;t load your Team chat notifications.{' '}
          <button
            type="button"
            onClick={() => void preferences.refetch()}
            className="font-semibold text-blue-600 hover:underline"
          >
            Try again
          </button>
        </p>
      ) : (
        <>
          <label htmlFor={`${ids}-chat-email`} className="mt-3 mb-1.5 block text-sm text-gray-700">
            Unread mentions and direct messages by email
          </label>
          <Select
            id={`${ids}-chat-email`}
            value={data.plan.email ? data.email_mentions : 'off'}
            onChange={(value) => void save({ email_mentions: value as EmailMentions })}
            disabled={!data.plan.email || saving}
            options={emailChoices(data.workspace_defaults.email, data.workspace_defaults.email_delay_minutes)}
          />
          {!data.plan.email && <p className="mt-1 text-xs text-gray-500">{NOT_IN_PLAN}</p>}
          <div className="mt-3 flex items-center justify-between gap-4 text-sm text-gray-700">
            <span>
              Phone notifications
              <span className="block text-xs text-gray-500">{data.plan.push ? NO_PHONE_APP : NOT_IN_PLAN}</span>
            </span>
            <Switch
              checked={data.plan.push && data.push_enabled}
              onChange={(on) => void save({ push_enabled: on })}
              disabled={!data.plan.push || saving}
              label="Phone notifications"
            />
          </div>
          <div className="mt-3 flex items-center justify-between gap-4 text-sm text-gray-700">
            <span>Tell me about @all mentions</span>
            <Switch
              checked={data.receive_all_mentions}
              onChange={(on) => void save({ receive_all_mentions: on })}
              disabled={saving}
              label="Tell me about @all mentions"
            />
          </div>
        </>
      )}
    </section>
  );
}
