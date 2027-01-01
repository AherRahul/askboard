/**
 * What a visitor sees instead of the board (plan 06, 3.10 and 3.11): the password page of a protected
 * link, and the centred messages for an expired link, a link that no longer works (turned off, replaced,
 * deleted, unknown: never says which) and an embed whose viewer sign-in is missing, refused or ran out.
 */
import { Lock } from 'lucide-react';
import { FormEvent, ReactElement, ReactNode, useState } from 'react';
import BrandLogo from '../../shared/components/brand-logo';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldLabel, PasswordInput } from '../../shared/ui/field';
import { unlockPublicDashboard } from '../dashboards/dashboards-api';

/** The page states' frame: centred, our logo above (none inside an embed: the host page is the frame). */
function Centred({ embed, children }: { embed: boolean; children: ReactNode }): ReactElement {
  return (
    <div
      className={
        embed ? 'grid min-h-[16rem] place-items-center p-6' : 'grid min-h-dvh place-items-center bg-gray-50 p-6'
      }
    >
      <div className="w-full max-w-[24rem] text-center">
        {!embed && <BrandLogo className="mb-8 justify-center" />}
        {children}
      </div>
    </div>
  );
}

/** A heading and a line: "This link has expired", "This link no longer works", the embed sign-in states. */
export function LinkState({
  heading,
  body,
  embed = false
}: {
  heading: string;
  body?: string;
  embed?: boolean;
}): ReactElement {
  return (
    <Centred embed={embed}>
      <div role="alert">
        <p className="text-lg font-bold text-gray-900">{heading}</p>
        {body && <p className="mt-1.5 text-sm text-gray-600">{body}</p>}
      </div>
    </Centred>
  );
}

export function PasswordGate({
  token,
  embed,
  onUnlocked
}: {
  token: string;
  embed: boolean;
  onUnlocked: () => void;
}): ReactElement {
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!password) return;
    setBusy(true);
    setError(null);
    try {
      await unlockPublicDashboard(token, password);
      onUnlocked();
    } catch (caught) {
      // "That password isn't right." / "Too many tries. Try again in 15 minutes." come from the server.
      setError(caught instanceof ApiError ? caught.message : 'Couldn’t check the password. Try again.');
      setPassword('');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Centred embed={embed}>
      <form
        onSubmit={(event) => void submit(event)}
        className="rounded-xl border border-gray-200 bg-white p-6 text-left shadow-sm"
      >
        <span className="mx-auto mb-3 grid h-10 w-10 place-items-center rounded-full bg-blue-50 text-blue-700">
          <Lock className="h-5 w-5" aria-hidden />
        </span>
        <h1 className="text-center text-lg font-bold text-gray-900">This board is protected</h1>
        <p className="mt-1 text-center text-sm text-gray-600">Enter the password you were given.</p>
        <div className="mt-5">
          <FieldLabel htmlFor="link-password">Password</FieldLabel>
          <PasswordInput
            id="link-password"
            value={password}
            autoFocus
            autoComplete="current-password"
            invalid={Boolean(error)}
            onChange={(event) => setPassword(event.target.value)}
          />
          <FieldError>{error}</FieldError>
        </div>
        <Button type="submit" block className="mt-4" loading={busy} disabled={!password}>
          Open board
        </Button>
      </form>
    </Centred>
  );
}
