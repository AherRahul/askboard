/**
 * The "Two-step sign-in" card in User Settings (plan 07, 3.23), in its four states:
 *
 *   Off             "Set up two-step sign-in"
 *   Setting up      QR code, the key in groups of 4, code input, "Turn on" / "Cancel"
 *   Recovery codes  shown once after turning on (and after "Make new codes")
 *   On              "On since {date}. {n} recovery codes left.", "Make new codes", "Turn off"
 *
 * "Make new codes" and "Turn off" first ask for a current code (Turn off also takes a recovery code, for
 * a lost phone). While a workspace requires two-step, "Turn off" is disabled with the reason as a tooltip.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ShieldCheck, Smartphone } from 'lucide-react';
import { FormEvent, ReactElement, useState } from 'react';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, TextInput } from '../../shared/ui/field';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { cleanAnyCode, cleanCode, codesLeftText, CODE_LENGTH, TWO_STEP_QUERY } from './two-step-logic';
import { CodeInput, ISetupSecret, RecoveryCodes, SetupBox } from './two-step-parts';

const REQUIRED_TIP = 'Your workspace requires two-step sign-in.';

type Mode =
  | { kind: 'view' }
  | { kind: 'setup'; setup: ISetupSecret }
  | { kind: 'codes'; codes: string[]; title: string }
  | { kind: 'confirm'; action: 'renew' | 'off' };

const onSince = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

/** A failed code check: the field's own message when there is one, else the server's sentence. */
function messageOf(error: unknown): string {
  if (error instanceof ApiError) return error.fields.code ?? error.message;
  return error instanceof Error ? error.message : String(error);
}

// ── "Make new codes" / "Turn off": confirm with a current code ──────────────────────────────────

function ConfirmWithCode({
  action,
  busy,
  error,
  onConfirm,
  onCancel
}: {
  action: 'renew' | 'off';
  busy: boolean;
  error?: string;
  onConfirm: (code: string) => void;
  onCancel: () => void;
}): ReactElement {
  const [code, setCode] = useState('');
  const off = action === 'off';
  const submit = (event: FormEvent): void => {
    event.preventDefault();
    onConfirm(off ? cleanAnyCode(code) : code);
  };
  return (
    <form noValidate onSubmit={submit} className="mt-3 space-y-2">
      <label htmlFor="two-step-confirm-code" className="block text-sm text-gray-700">
        {off
          ? 'Type a code from your authenticator app, or a recovery code, to turn it off.'
          : 'Type a code from your authenticator app. The old recovery codes stop working at once.'}
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-[9rem] flex-1">
          {off ? (
            <TextInput
              id="two-step-confirm-code"
              value={code}
              onChange={(event) => setCode(event.target.value)}
              placeholder="123456 or xxxx-xxxx"
              autoComplete="one-time-code"
              spellCheck={false}
              className="font-mono"
              invalid={Boolean(error)}
              autoFocus
            />
          ) : (
            <CodeInput id="two-step-confirm-code" value={code} onChange={setCode} invalid={Boolean(error)} autoFocus />
          )}
        </div>
        <Button
          type="submit"
          variant={off ? 'danger' : 'primary'}
          loading={busy}
          disabled={off ? !code.trim() : cleanCode(code).length !== CODE_LENGTH}
        >
          {off ? 'Turn off' : 'Make new codes'}
        </Button>
        <Button variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
      </div>
      <FieldError>{error}</FieldError>
    </form>
  );
}

// ── The card ────────────────────────────────────────────────────────────────────────────────────

export default function TwoStepCard(): ReactElement {
  const { me } = useSession();
  const queryClient = useQueryClient();
  const state = useQuery({ queryKey: TWO_STEP_QUERY, queryFn: () => unwrap(api.GET('/api/v2/me/two-step')) });
  const [mode, setMode] = useState<Mode>({ kind: 'view' });
  const [error, setError] = useState<string>();

  const refresh = (): void => void queryClient.invalidateQueries({ queryKey: TWO_STEP_QUERY });
  const go = (next: Mode): void => {
    setError(undefined);
    setMode(next);
  };

  const start = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v2/me/two-step/setup')),
    onSuccess: (setup) => go({ kind: 'setup', setup }),
    onError: (failure) => toast.error(failure)
  });
  const turnOn = useMutation({
    mutationFn: (code: string) => unwrap(api.POST('/api/v2/me/two-step/enable', { body: { code } })),
    onSuccess: (reply) => {
      refresh();
      go({ kind: 'codes', codes: reply.recovery_codes, title: 'Two-step sign-in is on.' });
    },
    onError: (failure) => {
      // A setup left open past 10 minutes has to start again.
      if (failure instanceof ApiError && failure.code === 'setup_expired') {
        toast.error(failure);
        go({ kind: 'view' });
      } else setError(messageOf(failure));
    }
  });
  const renew = useMutation({
    mutationFn: (code: string) => unwrap(api.POST('/api/v2/me/two-step/recovery-codes', { body: { code } })),
    onSuccess: (reply) => {
      refresh();
      go({
        kind: 'codes',
        codes: reply.recovery_codes,
        title: 'New recovery codes are ready. The old ones no longer work.'
      });
    },
    onError: (failure) => setError(messageOf(failure))
  });
  const turnOff = useMutation({
    mutationFn: (code: string) => unwrap(api.POST('/api/v2/me/two-step/disable', { body: { code } })),
    onSuccess: () => {
      refresh();
      go({ kind: 'view' });
      toast.success('Two-step sign-in is off.');
    },
    onError: (failure) => setError(messageOf(failure))
  });

  const info = state.data;
  const requiredBy = info?.required_by ?? [];

  let body: ReactElement;
  if (!info) {
    body = <Skeleton className="mt-3 h-8 w-56" />;
  } else if (mode.kind === 'setup') {
    body = (
      <div className="mt-4">
        <SetupBox
          setup={mode.setup}
          intro={
            <>
              In your authenticator app on your phone (Google Authenticator, Microsoft Authenticator, 1Password or any
              app with time-based codes), choose <strong>Scan a QR code</strong> and point it at this one. Then type the
              code it shows.
            </>
          }
          error={error}
          busy={turnOn.isPending}
          onTurnOn={(code) => turnOn.mutate(code)}
          onCancel={() => go({ kind: 'view' })}
        />
      </div>
    );
  } else if (mode.kind === 'codes') {
    body = (
      <div className="mt-4">
        <RecoveryCodes
          codes={mode.codes}
          account={me.user.email}
          title={mode.title}
          onDone={() => go({ kind: 'view' })}
        />
      </div>
    );
  } else if (!info.enabled) {
    body = (
      <Button size="sm" className="mt-3" loading={start.isPending} onClick={() => start.mutate()}>
        <ShieldCheck className="h-4 w-4" aria-hidden />
        Set up two-step sign-in
      </Button>
    );
  } else if (mode.kind === 'confirm') {
    const pending = mode.action === 'off' ? turnOff.isPending : renew.isPending;
    body = (
      <ConfirmWithCode
        action={mode.action}
        busy={pending}
        error={error}
        onConfirm={(code) => (mode.action === 'off' ? turnOff.mutate(code) : renew.mutate(code))}
        onCancel={() => go({ kind: 'view' })}
      />
    );
  } else {
    const offButton = (
      <Button
        size="sm"
        variant="outline"
        disabled={requiredBy.length > 0}
        onClick={() => go({ kind: 'confirm', action: 'off' })}
      >
        Turn off
      </Button>
    );
    body = (
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={() => go({ kind: 'confirm', action: 'renew' })}>
          Make new codes
        </Button>
        {requiredBy.length > 0 ? (
          <Tooltip label={REQUIRED_TIP} side="top">
            <span tabIndex={0}>{offButton}</span>
          </Tooltip>
        ) : (
          offButton
        )}
      </div>
    );
  }

  // The line under the title: off, or since when and how many recovery codes are left.
  let summary: ReactElement | string =
    'Off. Switch it on and every sign-in will ask for a code from your authenticator app.';
  if (info?.enabled) {
    const since = info.enabled_at ? `On since ${onSince.format(new Date(info.enabled_at))}.` : 'On.';
    summary = (
      <>
        {since} {codesLeftText(info.recovery_codes_left)}
        {requiredBy.length > 0 && (
          <span className="block">Required by {requiredBy.map((workspace) => workspace.name).join(', ')}.</span>
        )}
      </>
    );
  }

  return (
    <section
      className="mt-6 rounded-lg border border-gray-200 p-4"
      aria-labelledby="two-step-title"
      data-testid="two-step-card"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-md bg-highlight/50 text-blue-800">
          <Smartphone className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p id="two-step-title" className="font-semibold text-gray-900">
            Two-step sign-in
          </p>
          <p className="mt-0.5 text-sm text-gray-500">{summary}</p>
          {body}
        </div>
      </div>
    </section>
  );
}
