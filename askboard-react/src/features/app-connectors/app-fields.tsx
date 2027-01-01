/**
 * The two field kinds only app connectors use (plan 13, 3.13), drawn inside the Phase 01 connector form:
 *
 * - `oauth`: "Your own account". A "Sign in to Google" / "Sign in to Microsoft" button opens the sign-in pop-up;
 *   the callback page posts `{grant_id, account_email}` back here and closes, and the field then reads
 *   "Signed in as {email}" with "Change". The value sent with the form is the sign-in's id.
 * - `note`: the amber caution of "An open link" ("The file is readable by anyone with the link...").
 */
import clsx from 'clsx';
import { AlertTriangle, CircleCheck, LogIn } from 'lucide-react';
import { ReactElement, useEffect, useRef, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { FieldError } from '../../shared/ui/field';
import { useConnectorGrant } from './app-connectors-api';
import {
  oauthReply,
  oauthStartUrl,
  OWN_ACCOUNT_NOTE,
  POPUP_BLOCKED,
  POPUP_FEATURES,
  providerOf,
  signedInText,
  signInLabel
} from './app-connectors-logic';

interface IFieldShape {
  label: string;
  help?: string | null;
}

/** "An open link": the caution in an amber box (plan 13, 3.13). */
export function FieldNote({ field }: { field: IFieldShape }): ReactElement {
  return (
    <div
      role="note"
      className="col-span-6 flex items-start gap-2.5 rounded-lg border border-amber-600/40 bg-amber-600/10 px-3.5 py-3 text-[0.8125rem] leading-snug text-amber-700"
    >
      <AlertTriangle className="mt-px h-4 w-4 flex-none" aria-hidden />
      <span>{field.help ?? field.label}</span>
    </div>
  );
}

interface IOAuthFieldProps {
  id: string;
  dbType: string;
  field: IFieldShape;
  /** The sign-in's id as text ("" before signing in). */
  value: string;
  error?: string;
  onChange: (value: string) => void;
}

/** "Your own account": sign in once in a pop-up; the form keeps the sign-in's id. */
export function OAuthField({ id, dbType, field, value, error, onChange }: IOAuthFieldProps): ReactElement {
  const provider = providerOf(dbType) ?? 'google';
  const [email, setEmail] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const popup = useRef<Window | null>(null);
  const savedId = /^\d+$/.test(value) && email === null ? Number(value) : null;
  const saved = useConnectorGrant(savedId);
  const shownEmail = email ?? saved.data?.account_email ?? null;

  // The callback page posts to this window; only the pop-up we opened is listened to.
  useEffect(() => {
    const receive = (event: MessageEvent): void => {
      if (!popup.current || event.source !== popup.current) return;
      const reply = oauthReply(event.data);
      if (!reply) return;
      popup.current = null;
      setEmail(reply.email);
      setProblem(null);
      onChange(String(reply.grantId));
    };
    window.addEventListener('message', receive);
    return () => window.removeEventListener('message', receive);
  }, [onChange]);

  const signIn = (): void => {
    setProblem(null);
    const opened = window.open(oauthStartUrl(provider), 'connector-oauth', POPUP_FEATURES);
    if (!opened) {
      setProblem(POPUP_BLOCKED);
      return;
    }
    popup.current = opened;
    opened.focus();
  };

  const message = error ?? problem ?? undefined;
  return (
    <div className="col-span-6">
      <p id={`${id}-label`} className="mb-1.5 block text-sm font-medium text-gray-900">
        {field.label}
      </p>
      {value && shownEmail ? (
        <div
          aria-labelledby={`${id}-label`}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-gray-200 bg-white px-3.5 py-2.5"
        >
          <span className="flex min-w-0 items-center gap-2 text-sm text-gray-900">
            <CircleCheck className="h-4 w-4 flex-none text-green-700" aria-hidden />
            <span className="truncate">{signedInText(shownEmail)}</span>
          </span>
          <Button size="sm" variant="outline" onClick={signIn}>
            Change
          </Button>
        </div>
      ) : (
        <Button
          variant="outline"
          aria-describedby={message ? `${id}-error` : `${id}-help`}
          onClick={signIn}
          className={clsx(message && '!border-red-500')}
        >
          <LogIn className="h-4 w-4" aria-hidden />
          {signInLabel(provider)}
        </Button>
      )}
      {message ? (
        <FieldError id={`${id}-error`}>{message}</FieldError>
      ) : (
        <p id={`${id}-help`} className="mt-1.5 text-[0.78125rem] leading-snug text-gray-500">
          {OWN_ACCOUNT_NOTE}
        </p>
      )}
    </div>
  );
}
