/**
 * Encryption keys (plan 07, 3.16 and 4.17): /app/key-management, the fourth security tab.
 *
 * Left: the header and the settings card (Key Provider, Rotation Days, Key ID / Alias; Rotate Now and Save
 * Settings). Right: five status cards (Status, Master Key, Protected Connections, Last Rotation, Next Rotation).
 *
 * Rotate Now asks first, then POST /workspace/keys/rotate answers 202 and the rotation runs in the background; the
 * page re-reads GET /workspace/keys every 2 s while `rotation_state` is "running" and says how it went. Without the
 * Manage Encryption keys right the fields and buttons are disabled.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { KeyRound, RotateCcw, Save } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import SecurityTabs from '../security/security-tabs';
import { useSession } from '../session/session';
import { hasChanges } from '../settings/settings-logic';
import {
  formatWhen,
  IKeysDraft,
  Keys,
  keysChanges,
  keysDraftFrom,
  keysProblems,
  KEYS_QUERY,
  masterKeyCard,
  POLL_MS,
  providerOptions,
  ROTATION_FAILED,
  rotatedMessage,
  statusCard,
  Tone
} from './keys-logic';

const TONE_TEXT: Record<Tone, string> = {
  plain: 'text-gray-900',
  good: 'text-green-600',
  warn: 'text-amber-700',
  bad: 'text-red-600'
};

function StatusCard({ label, value, tone = 'plain' }: { label: string; value: string; tone?: Tone }): ReactElement {
  return (
    <section aria-label={label} className="rounded-2xl border border-gray-200 bg-white px-5 py-4 shadow-xs">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-[0.9375rem] font-semibold text-gray-600">{label}</h2>
        <KeyRound className="h-4 w-4 flex-none text-blue-600" aria-hidden />
      </div>
      <p className={clsx('mt-2 text-xl font-bold', TONE_TEXT[tone])}>{value}</p>
    </section>
  );
}

export default function KeyManagementPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('key_management.manage');
  const queryClient = useQueryClient();
  // This person's own rotation, so the page can say how it went once the background job is done.
  const [rotating, setRotating] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});

  const keys = useQuery({
    queryKey: KEYS_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/keys')),
    refetchInterval: (query) => (query.state.data?.rotation_state === 'running' ? POLL_MS : false)
  });

  const saved = keys.data ? keysDraftFrom(keys.data) : null;
  const [draft, setDraft] = useState<IKeysDraft | null>(null);
  useEffect(() => {
    if (saved && (!draft || !hasChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [keys.data]);

  useEffect(() => {
    if (!rotating || !keys.data || keys.data.rotation_state === 'running') return;
    if (keys.data.rotation_state === 'failed') toast.error(ROTATION_FAILED);
    // Every connection a live key protects; a file connection with no secret counts too (4.17).
    else toast.success(rotatedMessage(keys.data.encrypted_connections));
    setRotating(false);
  }, [rotating, keys.data]);

  const save = useMutation({
    mutationFn: (changes: ReturnType<typeof keysChanges>) =>
      unwrap(api.PUT('/api/v2/workspace/keys', { body: changes })),
    onSuccess: (next) => {
      queryClient.setQueryData(KEYS_QUERY, next);
      setDraft(keysDraftFrom(next));
      toast.success('Key settings saved.');
    },
    onError: (error) => {
      if (error instanceof ApiError) setServerErrors(error.fields);
      toast.error(error);
    }
  });

  const rotate = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v2/workspace/keys/rotate')),
    onSuccess: () => {
      queryClient.setQueryData<Keys>(KEYS_QUERY, (old) => (old ? { ...old, rotation_state: 'running' } : old));
      setRotating(true);
    },
    onError: (error) => toast.error(error)
  });

  const problems = draft ? keysProblems(draft) : {};
  const valid = Object.keys(problems).length === 0;
  const dirty = Boolean(saved && draft && hasChanges(saved, draft));
  const running = keys.data?.rotation_state === 'running';

  const set = (key: keyof IKeysDraft, value: string): void => {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
    setServerErrors({});
  };

  const data = keys.data;
  const status = data ? statusCard(data.status) : null;
  const master = data ? masterKeyCard(data.master_key_configured) : null;

  return (
    <>
      <SecurityTabs />
      <div className="mx-auto max-w-[87.5rem]">
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <div className="min-w-0">
            <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Encryption keys</h1>
            <p className="mt-1.5 text-[0.9375rem] text-gray-600">
              How source connection secrets are encrypted, how often their keys rotate, and re-encrypting them under a
              new key.
            </p>

            <section
              aria-label="Key settings"
              className="mt-6 rounded-2xl border border-gray-200 bg-white p-5 shadow-xs sm:p-6"
            >
              {draft ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (saved && draft && valid && dirty) save.mutate(keysChanges(saved, draft));
                  }}
                >
                  <div className="grid gap-4 md:grid-cols-3">
                    <div className="min-w-0">
                      <FieldLabel htmlFor="key-provider">Key Provider</FieldLabel>
                      <Select
                        id="key-provider"
                        value={draft.provider}
                        options={providerOptions()}
                        onChange={(value) => set('provider', value)}
                        disabled={!canManage}
                        className="h-10 text-sm"
                      />
                      <FieldError>{serverErrors.provider}</FieldError>
                    </div>
                    <div className="min-w-0">
                      <FieldLabel htmlFor="key-rotation-days">Rotation Days</FieldLabel>
                      <TextInput
                        id="key-rotation-days"
                        inputMode="numeric"
                        value={draft.rotation_days}
                        onChange={(event) => set('rotation_days', event.target.value)}
                        disabled={!canManage}
                        invalid={Boolean(problems.rotation_days || serverErrors.rotation_days)}
                        className="!h-10 text-sm"
                      />
                      <FieldError>{problems.rotation_days ?? serverErrors.rotation_days}</FieldError>
                    </div>
                    <div className="min-w-0">
                      <FieldLabel htmlFor="key-id">Key ID / Alias</FieldLabel>
                      <TextInput
                        id="key-id"
                        value={draft.key_id}
                        onChange={(event) => set('key_id', event.target.value)}
                        disabled={!canManage}
                        invalid={Boolean(problems.key_id || serverErrors.key_id)}
                        spellCheck={false}
                        className="!h-10 text-sm"
                      />
                      <FieldError>{problems.key_id ?? serverErrors.key_id}</FieldError>
                    </div>
                  </div>
                  <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
                    {data?.rotation_state === 'failed' && (
                      <p className="mr-auto text-[0.8125rem] text-red-600">The last rotation failed. Try again.</p>
                    )}
                    <Button
                      variant="outline"
                      onClick={() => setConfirming(true)}
                      disabled={!canManage || running}
                      loading={rotate.isPending || running}
                      className="rounded-lg shadow-xs"
                    >
                      {!(rotate.isPending || running) && <RotateCcw className="h-4 w-4" aria-hidden />}
                      {running ? 'Rotating...' : 'Rotate Now'}
                    </Button>
                    <Button
                      type="submit"
                      disabled={!canManage || !dirty || !valid}
                      loading={save.isPending}
                      className="rounded-lg"
                    >
                      {!save.isPending && <Save className="h-4 w-4" aria-hidden />}
                      Save Settings
                    </Button>
                  </div>
                </form>
              ) : keys.isError ? (
                <p className="text-sm text-red-600">{keys.error.message}</p>
              ) : (
                <Skeleton className="h-36 w-full" />
              )}
            </section>
          </div>

          <div className="flex flex-col gap-4">
            {data && status && master ? (
              <>
                <StatusCard label="Status" value={status.value} tone={status.tone} />
                <StatusCard label="Master Key" value={master.value} tone={master.tone} />
                <StatusCard
                  label="Protected Connections"
                  value={`${data.encrypted_connections}/${data.total_connections}`}
                />
                <StatusCard label="Last Rotation" value={formatWhen(data.last_rotated_at)} />
                <StatusCard label="Next Rotation" value={formatWhen(data.next_rotation_at)} />
              </>
            ) : (
              Array.from({ length: 5 }, (_, index) => <Skeleton key={index} className="h-24 w-full rounded-2xl" />)
            )}
          </div>
        </div>

        {confirming && (
          <ConfirmDialog
            title="Rotate the key now?"
            body="A new key is made and every connection's secrets are encrypted again with it. Connections keep working."
            confirm="Rotate now"
            danger={false}
            onConfirm={() => {
              setConfirming(false);
              rotate.mutate();
            }}
            onClose={() => setConfirming(false)}
          />
        )}
      </div>
    </>
  );
}
