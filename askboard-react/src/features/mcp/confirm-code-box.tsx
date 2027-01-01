/**
 * "Confirm it's you" (plan 09, 3.8 and 4.9), shared by the New personal API key dialog and the Connect an AI app
 * page: a bordered box with a shield, "We'll email a 6-digit code to a•••@example.com.", the code input and
 * "Email me a code". After a send the button counts down "Sent. Resend in 60 s", then offers "Resend code". With
 * two-step sign-in on (`code_method: totp`) the box asks for the authenticator app's code and has no button.
 *
 * The code itself lives in the parent (it goes with Create key or Allow access); this box owns sending.
 */
import { useMutation } from '@tanstack/react-query';
import { Mail, ShieldCheck } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { CodePurpose, sendCode } from './mcp-api';
import { cleanCode, sendButtonText, waitSeconds } from './mcp-logic';

/** The resend wait when the server doesn't say (phase 00's verification codes: 60 s). */
const RESEND_AFTER_S = 60;

export default function ConfirmCodeBox({
  method: startMethod,
  emailMasked,
  purpose,
  code,
  onCode,
  error,
  disabled = false
}: {
  /** "email" or "totp" (two-step sign-in on). */
  method: string;
  emailMasked: string;
  purpose: CodePurpose;
  code: string;
  onCode: (code: string) => void;
  /** A code error from Create key or Allow access ("That code isn't right..."). */
  error?: string | null;
  disabled?: boolean;
}): ReactElement {
  // The server may say two-step sign-in was switched on since the page loaded.
  const [method, setMethod] = useState<string>(startMethod);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [resendAt, setResendAt] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const [sendError, setSendError] = useState<string | null>(null);

  // Tick once a second while the resend wait runs.
  useEffect(() => {
    if (resendAt <= Date.now()) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [resendAt]);
  const secondsLeft = Math.max(0, Math.ceil((resendAt - now) / 1000));

  const send = useMutation({
    mutationFn: () => sendCode(purpose),
    onSuccess: (reply) => {
      setSendError(null);
      if (reply.method === 'totp') {
        setMethod('totp');
        return;
      }
      setSentTo(reply.sent_to ?? emailMasked);
      setNow(Date.now());
      setResendAt(Date.now() + (reply.resend_in ?? RESEND_AFTER_S) * 1000);
    },
    onError: (failure) => {
      const message = failure instanceof Error ? failure.message : String(failure);
      setSendError(message);
      // "Wait 42 s before asking for another code.": count that down on the button.
      const wait = failure instanceof ApiError && failure.code === 'code_rate_limited' ? waitSeconds(message) : null;
      if (wait) {
        setSentTo((current) => current ?? emailMasked);
        setNow(Date.now());
        setResendAt(Date.now() + wait * 1000);
      }
    }
  });

  const shownError = error ?? sendError;
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-4">
      <p className="flex items-center gap-2 text-sm font-bold text-gray-900">
        <ShieldCheck className="h-4 w-4 flex-none text-blue-700" aria-hidden />
        Confirm it&apos;s you
      </p>
      <p className="mt-1.5 text-[0.8125rem] break-words text-gray-600">
        {method === 'totp'
          ? 'Enter the code your authenticator app shows.'
          : `We'll email a 6-digit code to ${sentTo ?? emailMasked}.`}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input
          value={code}
          onChange={(event) => onCode(cleanCode(event.target.value))}
          placeholder="6-digit code"
          aria-label="6-digit code"
          aria-invalid={Boolean(error) || undefined}
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          disabled={disabled}
          className="h-10 w-40 text-[0.9375rem] tracking-wider"
        />
        {method === 'email' && (
          <Button
            variant="outline"
            onClick={() => send.mutate()}
            loading={send.isPending}
            disabled={disabled || secondsLeft > 0}
          >
            {!send.isPending && <Mail className="h-4 w-4" aria-hidden />}
            {sendButtonText(Boolean(sentTo), secondsLeft)}
          </Button>
        )}
      </div>
      {shownError && (
        <p role="alert" className="mt-2 text-xs text-red-600">
          {shownError}
        </p>
      )}
    </div>
  );
}
