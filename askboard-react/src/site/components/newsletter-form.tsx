/**
 * The product updates sign-up (plan 12, 3.25 and 6.6): an email field and Subscribe, drawn as one pill (the
 * field and the button inside it) on wide screens and stacked on phones. It posts to POST /public/newsletter
 * with source "resources"; on success the form is replaced by "Thanks. Check your inbox to confirm." (the
 * address stays pending until the link in that email is opened). A bad address shows "Enter a valid email
 * address." under the field, tied to it with aria-describedby. `dark` is for an ink band.
 */
import clsx from 'clsx';
import { ArrowRight, Check } from 'lucide-react';
import { ReactElement, SyntheticEvent, useId, useRef, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { NEWSLETTER } from '../content/resources';
import { newsletterError, subscribeNewsletter } from '../site-api';

// the same quick check the browser's type="email" makes, so the message is ours and not the browser's
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function NewsletterForm({ dark = false }: { dark?: boolean }): ReactElement {
  const [email, setEmail] = useState('');
  const [state, setState] = useState<'idle' | 'sending' | 'done'>('idle');
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const fieldId = useId();
  const errorId = useId();

  const submit = async (event: SyntheticEvent): Promise<void> => {
    event.preventDefault();
    const value = email.trim();
    if (!EMAIL_RE.test(value)) {
      setError('Enter a valid email address.');
      input.current?.focus();
      return;
    }
    setError(null);
    setState('sending');
    try {
      await subscribeNewsletter(value);
      setState('done');
    } catch (failure) {
      setError(newsletterError(failure));
      setState('idle');
      input.current?.focus();
    }
  };

  if (state === 'done') {
    return (
      <p
        role="status"
        className={clsx(
          'inline-flex items-center gap-2.5 rounded-full px-5 py-3 text-sm font-semibold',
          dark ? 'bg-white/10 text-white' : 'bg-paper-deep text-ink'
        )}
      >
        <Check className={clsx('h-4 w-4', dark ? 'text-saffron' : 'text-saffron-ink')} aria-hidden="true" />
        {NEWSLETTER.success}
      </p>
    );
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className="w-full">
      <label htmlFor={fieldId} className={clsx('block text-sm font-semibold', dark ? 'text-white' : 'text-ink')}>
        {NEWSLETTER.label}
      </label>
      <div
        className={clsx(
          'mt-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-0 sm:rounded-full sm:border sm:p-1.5 sm:pl-5',
          'sm:focus-within:ring-2 sm:focus-within:ring-saffron/50',
          dark ? 'sm:border-white/20 sm:bg-white/[0.06]' : 'sm:border-ink/15 sm:bg-white',
          error && 'sm:border-red-500'
        )}
      >
        <input
          ref={input}
          id={fieldId}
          type="email"
          name="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder={NEWSLETTER.placeholder}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          className={clsx(
            'min-w-0 flex-1 rounded-full border px-5 py-3 text-[0.95rem] focus:outline-none sm:rounded-none sm:border-0 sm:bg-transparent sm:px-0 sm:py-2',
            'max-sm:focus:ring-2 max-sm:focus:ring-saffron/50 aria-[invalid=true]:border-red-500',
            dark
              ? 'border-white/20 bg-white/[0.06] text-white placeholder:text-white/45'
              : 'border-ink/15 bg-white text-ink placeholder:text-gray-400'
          )}
        />
        <button
          type="submit"
          disabled={state === 'sending'}
          className={clsx(
            'inline-flex items-center justify-center gap-2 rounded-full px-6 py-3 text-sm font-semibold transition-colors disabled:opacity-70 sm:py-2.5',
            'focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:outline-none',
            dark
              ? 'bg-white text-ink hover:bg-paper focus-visible:ring-saffron focus-visible:ring-offset-ink'
              : 'bg-ink text-white hover:bg-ink-soft focus-visible:ring-ink'
          )}
        >
          {state === 'sending' ? <Spinner className="h-4 w-4" /> : null}
          {NEWSLETTER.button}
          {state === 'sending' ? null : <ArrowRight className="h-4 w-4" aria-hidden="true" />}
        </button>
      </div>
      {error ? (
        <p id={errorId} role="alert" className={clsx('mt-2 text-sm', dark ? 'text-red-200' : 'text-red-700')}>
          {error}
        </p>
      ) : null}
    </form>
  );
}
