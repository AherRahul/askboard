/**
 * Two-step sign-in at sign-in (plan 07, 3.24), as cards in the phase 00 auth frame. The sign-in page and
 * the magic link page show this when their sign-in answers with a challenge instead of a session:
 *
 *   Code challenge  "Two-step sign-in": 6-digit code (sends itself at 6 digits), "Verify", "Use a recovery
 *                   code" (swaps to an "xxxx-xxxx" input), "Back to sign in".
 *   Forced setup    "Set up two-step sign-in": who asks, the QR code, the key, the code and "Turn on",
 *                   then the recovery codes (shown once), then into the workspace.
 *
 * Either way the reply is the ordinary sign-in reply, handed to `onSignedIn`, so the page carries on as
 * after a password (open the app, hand off to the workspace, or choose one).
 */
import { FormEvent, ReactElement, useEffect, useRef, useState } from 'react';
import { api, ApiError, Schemas, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FormAlert, TextInput } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { AuthCard, CardTitle } from '../auth/auth-frame';
import { IChallenge, cleanCode, cleanRecoveryCode, CODE_LENGTH, setupIntro } from './two-step-logic';
import { CodeInput, RecoveryCodes, SetupBox } from './two-step-parts';

export type TwoStepReply = Schemas['TwoStepLoginOut'];
type ForcedSetup = Schemas['ForcedSetupOut'];

/**
 * One setup request per challenge and round. Each request makes a new secret and replaces the last, so
 * the development build's doubled effects (React StrictMode) must share one request: two would race,
 * and the QR code shown could be the secret the server already replaced.
 */
const setupRequests = new Map<string, Promise<ForcedSetup>>();

function requestSetup(token: string, round: number): Promise<ForcedSetup> {
  const key = `${token}:${round}`;
  let request = setupRequests.get(key);
  if (!request) {
    request = unwrap(api.POST('/api/v2/auth/two-step/setup', { body: { challenge_token: token } }));
    setupRequests.set(key, request);
  }
  return request;
}

interface IStepProps {
  challenge: IChallenge;
  /** The sign-in reply; the page goes on from here (it may leave the page, so busy stays on). */
  onSignedIn: (reply: TwoStepReply) => Promise<void> | void;
  onBack: () => void;
}

// the website's link (these screens sit in the sign-in frame): ink, with the saffron underline
const linkClass = 'text-sm font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink';

/** Where a failed check goes: under the field (wrong code) or in the red box (locked out, expired). */
function splitError(error: unknown): { field?: string; alert?: string } {
  if (!(error instanceof ApiError)) return { alert: error instanceof Error ? error.message : String(error) };
  if (error.code === 'invalid_code') return { field: error.message };
  const fields = Object.values(error.fields);
  if (fields.length > 0) return { field: fields[0] };
  return { alert: error.message };
}

function BackLink({ onBack }: { onBack: () => void }): ReactElement {
  return (
    <button
      type="button"
      onClick={onBack}
      className="mt-5 block w-full text-center text-sm font-semibold text-gray-700 hover:text-gray-900"
    >
      Back to sign in
    </button>
  );
}

// ── "Type the code" ─────────────────────────────────────────────────────────────────────────────

function CodeStep({ challenge, onSignedIn, onBack }: IStepProps): ReactElement {
  const [recovery, setRecovery] = useState(false);
  const [code, setCode] = useState('');
  const [recoveryCode, setRecoveryCode] = useState('');
  const [error, setError] = useState<{ field?: string; alert?: string }>({});
  const [busy, setBusy] = useState(false);
  const codeRef = useRef<HTMLInputElement>(null);
  const recoveryRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    (recovery ? recoveryRef : codeRef).current?.focus();
  }, [recovery]);

  const verify = async (typed: { code?: string; recovery_code?: string }): Promise<void> => {
    if (busy) return;
    setError({});
    setBusy(true);
    try {
      const reply = await unwrap(
        api.POST('/api/v2/auth/two-step/verify', {
          body: {
            challenge_token: challenge.token,
            code: typed.code ?? null,
            recovery_code: typed.recovery_code ?? null
          }
        })
      );
      await onSignedIn(reply);
    } catch (failure) {
      setError(splitError(failure));
      setBusy(false);
      // A wrong code is cleared, ready for the next one.
      if (failure instanceof ApiError && failure.code === 'invalid_code') {
        if (recovery) recoveryRef.current?.select();
        else {
          setCode('');
          codeRef.current?.focus();
        }
      }
    }
  };

  const submit = (event: FormEvent): void => {
    event.preventDefault();
    if (recovery) void verify({ recovery_code: cleanRecoveryCode(recoveryCode) });
    else void verify({ code: cleanCode(code) });
  };

  return (
    <AuthCard>
      <CardTitle
        title="Two-step sign-in"
        subtitle={
          recovery
            ? 'Type one of the recovery codes you saved when you set up two-step sign-in.'
            : 'Type the 6-digit code from your authenticator app.'
        }
      />
      <FormAlert>{error.alert}</FormAlert>
      <form noValidate onSubmit={submit} className="space-y-5">
        {recovery ? (
          <div>
            <label htmlFor="two-step-recovery" className="mb-1.5 block text-sm font-medium text-gray-900">
              Recovery code
            </label>
            <TextInput
              ref={recoveryRef}
              id="two-step-recovery"
              value={recoveryCode}
              onChange={(event) => setRecoveryCode(event.target.value)}
              placeholder="xxxx-xxxx"
              autoComplete="off"
              spellCheck={false}
              className="font-mono"
              invalid={Boolean(error.field)}
            />
            <FieldError>{error.field}</FieldError>
          </div>
        ) : (
          <div>
            <label htmlFor="two-step-code" className="mb-1.5 block text-sm font-medium text-gray-900">
              Code
            </label>
            <CodeInput
              ref={codeRef}
              id="two-step-code"
              value={code}
              onChange={setCode}
              onComplete={(full) => void verify({ code: full })}
              invalid={Boolean(error.field)}
            />
            <FieldError>{error.field}</FieldError>
          </div>
        )}
        <Button
          type="submit"
          size="lg"
          block
          loading={busy}
          disabled={recovery ? !recoveryCode.trim() : cleanCode(code).length !== CODE_LENGTH}
        >
          Verify
        </Button>
      </form>
      <div className="mt-4 text-center">
        <button
          type="button"
          className={linkClass}
          onClick={() => {
            setError({});
            setRecovery((value) => !value);
          }}
        >
          {recovery ? 'Use a code from your app instead' : 'Use a recovery code'}
        </button>
      </div>
      <BackLink onBack={onBack} />
    </AuthCard>
  );
}

// ── "Set up two-step sign-in" (the workspace requires it) ───────────────────────────────────────

function SetupStep({ challenge, onSignedIn, onBack }: IStepProps): ReactElement {
  const [setup, setSetup] = useState<Schemas['ForcedSetupOut'] | null>(null);
  const [alert, setAlert] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<TwoStepReply | null>(null);
  const [round, setRound] = useState(0);

  // A new secret for this setup; again if the last one ran out (10 minutes).
  useEffect(() => {
    let live = true;
    requestSetup(challenge.token, round)
      .then((reply) => {
        if (live) setSetup(reply);
      })
      .catch((failure: unknown) => {
        if (live) setAlert(failure instanceof ApiError ? failure.message : String(failure));
      });
    return () => {
      live = false;
    };
  }, [challenge.token, round]);

  const turnOn = async (code: string): Promise<void> => {
    setError(undefined);
    setBusy(true);
    try {
      const reply = await unwrap(
        api.POST('/api/v2/auth/two-step/enable', { body: { challenge_token: challenge.token, code } })
      );
      setDone(reply);
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === 'setup_expired') {
        setError(failure.message);
        setSetup(null);
        setRound((value) => value + 1);
      } else {
        const split = splitError(failure);
        setError(split.field);
        setAlert(split.alert);
      }
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <AuthCard wide>
        <CardTitle title="Save your recovery codes" />
        <RecoveryCodes
          codes={done.recovery_codes ?? []}
          account={done.user.email}
          onDone={() => {
            setBusy(true);
            void onSignedIn(done);
          }}
        />
      </AuthCard>
    );
  }

  const workspace = setup?.workspace_name ?? challenge.workspace;
  return (
    <AuthCard wide>
      <CardTitle title="Set up two-step sign-in" />
      <FormAlert>{alert}</FormAlert>
      {setup ? (
        <SetupBox
          setup={setup}
          intro={setupIntro({ reason: challenge.reason, workspace: workspace ?? undefined })}
          error={error}
          busy={busy}
          onTurnOn={(code) => void turnOn(code)}
        />
      ) : (
        !alert && <Skeleton className="mx-auto h-[280px] w-full rounded-md" />
      )}
      <BackLink onBack={onBack} />
    </AuthCard>
  );
}

export default function TwoStepSignIn(props: IStepProps): ReactElement {
  return props.challenge.kind === 'setup' ? <SetupStep {...props} /> : <CodeStep {...props} />;
}
