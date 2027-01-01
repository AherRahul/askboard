/**
 * The Recipients field when the channel is Team chat (plan 13, 3.19; plan 10, 3.5 and 4.9): a multi-select of chat
 * channels from `GET /alerts/chat-channels` (every public channel, and the private ones the member is in), at most
 * the channel's max recipients (5). The form keeps the picked channel ids as its usual comma-separated text, so
 * saving, validating and the test send work as for the other channels.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, ChevronDown, Hash, Lock, X } from 'lucide-react';
import { ReactElement, useMemo } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { CHAT_CHANNELS_KEY, splitRecipients } from './alerts-logic';

export default function ChatChannelSelect({
  id,
  value,
  onChange,
  max,
  disabled,
  invalid,
  describedBy
}: {
  id: string;
  /** The picked channel ids, comma-separated (the form's Recipients text). */
  value: string;
  onChange: (value: string) => void;
  max: number;
  disabled?: boolean;
  invalid?: boolean;
  describedBy?: string;
}): ReactElement {
  const channels = useQuery({
    queryKey: CHAT_CHANNELS_KEY,
    queryFn: () => unwrap(api.GET('/api/v2/alerts/chat-channels')),
    staleTime: 30_000
  });
  const picked = useMemo(() => splitRecipients(value), [value]);
  const byId = useMemo(
    () => new Map((channels.data ?? []).map((channel) => [String(channel.id), channel])),
    [channels.data]
  );
  const full = picked.length >= max;

  const toggle = (channelId: string): void => {
    const next = picked.includes(channelId) ? picked.filter((item) => item !== channelId) : [...picked, channelId];
    onChange(next.join(', '));
  };

  return (
    <Popover>
      <PopoverTrigger asChild disabled={disabled}>
        <button
          id={id}
          type="button"
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={clsx(
            'flex min-h-11 w-full items-center gap-2 rounded-md border bg-white px-3 py-1.5 text-left text-[0.9375rem] shadow-xs',
            'focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none disabled:cursor-not-allowed disabled:bg-gray-50',
            invalid ? 'border-red-500' : 'border-gray-300'
          )}
        >
          <span className="flex min-w-0 flex-1 flex-wrap gap-1.5">
            {picked.length === 0 ? (
              <span className="text-gray-500">Choose a channel</span>
            ) : (
              picked.map((channelId) => {
                const channel = byId.get(channelId);
                return (
                  <span
                    key={channelId}
                    className="inline-flex items-center gap-1 rounded-full bg-highlight/45 py-0.5 pr-1 pl-2 text-xs font-semibold text-blue-800"
                  >
                    {channel?.is_private ? (
                      <Lock className="h-3 w-3" aria-hidden />
                    ) : (
                      <Hash className="h-3 w-3" aria-hidden />
                    )}
                    {channel ? channel.name : channelId}
                    {!disabled && (
                      <span
                        role="button"
                        tabIndex={-1}
                        aria-label={`Remove ${channel?.name ?? channelId}`}
                        onPointerDown={(event) => {
                          // Remove without opening the list.
                          event.preventDefault();
                          event.stopPropagation();
                          toggle(channelId);
                        }}
                        className="grid h-4 w-4 place-items-center rounded-full hover:bg-blue-800/10"
                      >
                        <X className="h-3 w-3" aria-hidden />
                      </span>
                    )}
                  </span>
                );
              })
            )}
          </span>
          <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[var(--radix-popover-trigger-width)] min-w-[16rem] p-1">
        {channels.isLoading ? (
          <div className="grid h-16 place-items-center">
            <Spinner className="h-4 w-4 text-blue-600" />
          </div>
        ) : channels.isError ? (
          <p className="px-3 py-4 text-sm text-gray-500">Couldn&apos;t load the Team chat channels.</p>
        ) : (channels.data ?? []).length === 0 ? (
          <p className="px-3 py-4 text-sm text-gray-500">No Team chat channels yet.</p>
        ) : (
          <ul
            role="listbox"
            aria-multiselectable="true"
            aria-label="Team chat channels"
            className="max-h-64 overflow-y-auto"
          >
            {(channels.data ?? []).map((channel) => {
              const channelId = String(channel.id);
              const on = picked.includes(channelId);
              const blocked = full && !on;
              return (
                <li key={channelId} role="option" aria-selected={on} aria-disabled={blocked || undefined}>
                  <button
                    type="button"
                    disabled={blocked}
                    onClick={() => toggle(channelId)}
                    className={clsx(
                      'flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-sm',
                      blocked ? 'cursor-not-allowed text-gray-400' : 'text-gray-900 hover:bg-gray-100'
                    )}
                  >
                    {channel.is_private ? (
                      <Lock className="h-3.5 w-3.5 text-gray-500" aria-label="Private" />
                    ) : (
                      <Hash className="h-3.5 w-3.5 text-gray-500" aria-hidden />
                    )}
                    <span className="min-w-0 flex-1 truncate">{channel.name}</span>
                    {on && <Check className="h-4 w-4 text-blue-600" aria-hidden />}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        {full && <p className="border-t border-gray-200 px-3 py-2 text-xs text-gray-500">Up to {max} channels.</p>}
      </PopoverContent>
    </Popover>
  );
}
