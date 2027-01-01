/**
 * Sign up (plan 00, 3.2) and "Confirm your details" (3.3), on the root host.
 *
 *   /signup         "Create Account": names, email, mobile number, workspace name (with a live
 *                   preview of its web address), password, terms.
 *   /signup/verify  the 6-digit email code. Once confirmed, the page signs in with the email and
 *                   password still held in memory and hands off to the new workspace's address.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowRight, Check, CheckCircle2, ChevronsUpDown, Eye, EyeOff, Search } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { PRODUCT_NAME } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { siteUrl, workspaceAddress } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, FormAlert, TextField, TextInput } from '../../shared/ui/field';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { meetsPasswordRule, PASSWORD_RULE } from '../../shared/utils/password';
import AuthFrame, { AuthBackground, AuthCard, CardTitle } from './auth-frame';
import { formErrorsFrom, handOffToWorkspace, IFormErrors, pendingSignup } from './auth-flow';
import { DEFAULT_COUNTRY, flagUrl, ICountry, searchCountries, toE164 } from './countries';
import { addressPreview, formatCountdown, resendLabel, secondsUntil, signupFieldName } from './signup-logic';

// the website's link: ink, with the saffron underline
const linkClass = 'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink';
const TERMS_REQUIRED = 'Agree to the terms to continue.';

/** The value, once it has stopped changing for `delay` ms. */
function useDebounced<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return settled;
}

/** A clock that ticks once a second, for the countdowns. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

// ── Mobile number: country picker ───────────────────────────────────────────────────────────────

function Flag({ code }: { code: string }): ReactElement {
  return <img src={flagUrl(code)} alt="" width={20} height={15} className="h-[0.9375rem] w-5 flex-none rounded-[0.125rem] object-cover shadow-[0_0_0_1px_rgb(10_22_51/0.08)]" />;
}

function CountryPicker({ value, onChange }: { value: ICountry; onChange: (country: ICountry) => void }): ReactElement {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const matches = useMemo(() => searchCountries(query), [query]);

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setQuery('');
      }}
    >
      <PopoverTrigger
        aria-label={`Country: ${value.name} (+${value.dial})`}
        className="inline-flex h-11 flex-none items-center gap-2 rounded-md border border-gray-300 bg-white px-3 text-[0.9375rem] text-gray-900 hover:border-gray-400 data-[state=open]:border-blue-600"
      >
        <Flag code={value.code} />
        <span>+{value.dial}</span>
        <ChevronsUpDown className="h-3.5 w-3.5 text-gray-500" aria-hidden />
      </PopoverTrigger>
      {/* dv-auth: the list opens in a portal outside the frame, so it takes the sign-in colours itself */}
      <PopoverContent align="start" className="dv-auth w-[18.75rem] p-1.5">
        <div className="relative mb-1.5">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500" aria-hidden />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search countries"
            aria-label="Search countries"
            className="h-9 w-full !pl-9 text-sm"
          />
        </div>
        <ul role="listbox" aria-label="Countries" className="max-h-64 overflow-y-auto">
          {matches.length === 0 && <li className="px-3 py-2 text-sm text-gray-500">No country matches.</li>}
          {matches.map((country) => (
            <li key={country.code} role="option" aria-selected={country.code === value.code}>
              <button
                type="button"
                onClick={() => {
                  onChange(country);
                  setOpen(false);
                  setQuery('');
                }}
                className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm text-gray-800 hover:bg-gray-100 focus-visible:bg-gray-100"
              >
                <Flag code={country.code} />
                <span className="min-w-0 flex-1 truncate">{country.name}</span>
                <span className="text-gray-500">+{country.dial}</span>
                {country.code === value.code && <Check className="h-4 w-4 text-blue-600" aria-hidden />}
              </button>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}

// ── The line under "Workspace name" ─────────────────────────────────────────────────────────────

function AddressLine({ name }: { name: string }): ReactElement {
  const settled = useDebounced(name.trim(), 300);
  const lookup = useQuery({
    queryKey: ['workspaces', 'address', settled],
    queryFn: () => unwrap(api.GET('/api/v2/workspaces/address', { params: { query: { name: settled } } })),
    enabled: settled.length > 0,
    retry: false,
    staleTime: 30_000
  });
  const problem = lookup.error instanceof ApiError ? (lookup.error.fields.name ?? null) : null;
  const reply = lookup.data && settled === name.trim() ? { address: workspaceAddress(lookup.data.slug), available: lookup.data.available } : null;
  const preview = addressPreview(name, reply, settled === name.trim() ? problem : null);

  if (preview.kind === 'problem') return <FieldError>{preview.text}</FieldError>;
  if (preview.kind === 'hint') return <FieldHelp>{preview.text}</FieldHelp>;
  return (
    <FieldHelp>
      {preview.lead}
      <strong className="font-mono font-semibold text-gray-900">{preview.address}</strong>
    </FieldHelp>
  );
}

// ── Sign up ─────────────────────────────────────────────────────────────────────────────────────

interface ISignupForm {
  firstName: string;
  lastName: string;
  email: string;
  mobile: string;
  workspace: string;
  password: string;
  terms: boolean;
}

const EMPTY_FORM: ISignupForm = { firstName: '', lastName: '', email: '', mobile: '', workspace: '', password: '', terms: false };

/** Field errors keyed by the form's own names (first_name, email, workspace...). */
function signupErrorsFrom(error: unknown): IFormErrors {
  if (error instanceof ApiError) {
    if (error.code === 'slug_taken') return { fields: { workspace: error.message } };
    if (error.code === 'email_taken') return { fields: { email: error.message } };
  }
  const errors = formErrorsFrom(error);
  return { alert: errors.alert, fields: Object.fromEntries(Object.entries(errors.fields).map(([name, text]) => [signupFieldName(name), text])) };
}

/** Sign in with the details just used to sign up, then go to the new workspace's address. */
async function openNewWorkspace(email: string, password: string): Promise<void> {
  const reply = await unwrap(api.POST('/api/v2/auth/login', { body: { email, password, remember: false, organization_slug: null } }));
  pendingSignup.clear();
  await handOffToWorkspace(reply.organization?.id);
}

function SignupClosed({ message, supportEmail, supportUrl }: { message: string; supportEmail: string | null; supportUrl: string | null }): ReactElement {
  return (
    <AuthCard>
      <CardTitle title="Create Account" subtitle={message} />
      {(supportEmail || supportUrl) && (
        <p className="text-sm text-gray-700">
          Questions?{' '}
          {supportUrl ? (
            <a href={supportUrl} className={linkClass}>
              Contact support
            </a>
          ) : (
            <a href={`mailto:${supportEmail}`} className={linkClass}>
              {supportEmail}
            </a>
          )}
        </p>
      )}
      <p className="mt-6 text-center text-sm text-gray-700">
        Already have an account?{' '}
        <Link to="/login" className={linkClass}>
          Sign in
        </Link>
      </p>
    </AuthCard>
  );
}

export default function SignupPage(): ReactElement {
  const navigate = useNavigate();
  const [form, setForm] = useState<ISignupForm>(EMPTY_FORM);
  const [country, setCountry] = useState<ICountry>(DEFAULT_COUNTRY);
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<IFormErrors>({ fields: {} });
  const [submitting, setSubmitting] = useState(false);

  const status = useQuery({ queryKey: ['auth', 'signup', 'status'], queryFn: () => unwrap(api.GET('/api/v2/auth/signup/status')), retry: false });

  const set = <K extends keyof ISignupForm>(key: K, value: ISignupForm[K]): void => setForm((current) => ({ ...current, [key]: value }));

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!form.terms) {
      setErrors({ fields: { terms: TERMS_REQUIRED } });
      return;
    }
    setErrors({ fields: {} });
    setSubmitting(true);
    try {
      const reply = await unwrap(
        api.POST('/api/v2/auth/signup', {
          body: {
            organization: { name: form.workspace },
            user: { email: form.email, password: form.password, first_name: form.firstName, last_name: form.lastName, mobile_number: toE164(country, form.mobile) }
          }
        })
      );
      pendingSignup.set({ reply, email: form.email, password: form.password });
      if (reply.email_verification_required || reply.mobile_verification_required) navigate('/signup/verify');
      else await openNewWorkspace(form.email, form.password);
    } catch (error) {
      setErrors(signupErrorsFrom(error));
      setSubmitting(false);
    }
  };

  let card: ReactElement;
  if (status.isPending) {
    card = (
      <AuthCard>
        <div className="grid h-72 place-items-center">
          <Spinner className="h-6 w-6 text-blue-600" />
        </div>
      </AuthCard>
    );
  } else if (status.data && !status.data.open) {
    card = <SignupClosed message={status.data.message ?? ''} supportEmail={status.data.support_email} supportUrl={status.data.support_url} />;
  } else {
    const field = errors.fields;
    card = (
      <AuthCard>
        <CardTitle title="Create Account" subtitle="Try it free. You won't need a credit card." />
        <FormAlert>{errors.alert}</FormAlert>
        <form onSubmit={(event) => void submit(event)} noValidate className="space-y-5">
          <div className="grid grid-cols-2 gap-3">
            <TextField label="First Name" value={form.firstName} onChange={(e) => set('firstName', e.target.value)} placeholder="Jane" autoComplete="given-name" error={field.first_name} />
            <TextField label="Last Name" value={form.lastName} onChange={(e) => set('lastName', e.target.value)} placeholder="Doe" autoComplete="family-name" error={field.last_name} />
          </div>
          <TextField label="Email" type="email" value={form.email} onChange={(e) => set('email', e.target.value)} placeholder="jane.doe@example.com" autoComplete="email" error={field.email} />

          <div>
            <FieldLabel htmlFor="mobile">Mobile number</FieldLabel>
            <div className="flex gap-2">
              <CountryPicker value={country} onChange={setCountry} />
              <div className="min-w-0 flex-1">
                <TextInput
                  id="mobile"
                  type="tel"
                  inputMode="tel"
                  value={form.mobile}
                  onChange={(e) => set('mobile', e.target.value)}
                  placeholder="98765 43210"
                  autoComplete="tel-national"
                  invalid={Boolean(field.mobile_number)}
                  aria-describedby="mobile-note"
                />
              </div>
            </div>
            {field.mobile_number ? (
              <FieldError id="mobile-note">{field.mobile_number}</FieldError>
            ) : (
              <FieldHelp id="mobile-note">Pick your country and type your number. The {PRODUCT_NAME} app sends sign-in codes to it by text.</FieldHelp>
            )}
          </div>

          <div>
            <FieldLabel htmlFor="workspace">Workspace name</FieldLabel>
            <TextInput id="workspace" value={form.workspace} onChange={(e) => set('workspace', e.target.value)} placeholder="e.g. Acme Marketing" autoComplete="organization" invalid={Boolean(field.workspace)} />
            {field.workspace ? <FieldError>{field.workspace}</FieldError> : <AddressLine name={form.workspace} />}
          </div>

          <TextField
            label="Password"
            type={showPassword ? 'text' : 'password'}
            value={form.password}
            onChange={(e) => set('password', e.target.value)}
            placeholder="Enter your password"
            autoComplete="new-password"
            error={field.password}
            help={<FieldHelp good={meetsPasswordRule(form.password)}>{PASSWORD_RULE}</FieldHelp>}
            labelAside={
              <button type="button" onClick={() => setShowPassword((shown) => !shown)} className={`inline-flex items-center gap-1 text-sm ${linkClass}`} aria-pressed={showPassword}>
                {showPassword ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />}
                {showPassword ? 'Hide' : 'Show'}
              </button>
            }
          />

          <div>
            <Checkbox id="terms" checked={form.terms} onChange={(checked) => set('terms', checked)} invalid={Boolean(field.terms)}>
              I agree to the{' '}
              <a href={siteUrl('/terms')} target="_blank" rel="noreferrer" className={linkClass}>
                Terms of Service
              </a>{' '}
              and{' '}
              <a href={siteUrl('/privacy')} target="_blank" rel="noreferrer" className={linkClass}>
                Privacy Policy
              </a>
              .
            </Checkbox>
            <FieldError>{field.terms}</FieldError>
          </div>

          <Button type="submit" size="lg" block loading={submitting}>
            Create Account
            <ArrowRight className="h-4 w-4" aria-hidden />
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-gray-700">
          Already have an account?{' '}
          <Link to="/login" className={linkClass}>
            Sign in
          </Link>
        </p>
      </AuthCard>
    );
  }

  return <AuthFrame current="signup">{card}</AuthFrame>;
}

// ── Confirm your details ────────────────────────────────────────────────────────────────────────

function StepDots({ step }: { step: 1 | 2 | 3 }): ReactElement {
  return (
    <div className="mt-6 flex justify-end gap-1.5 border-t border-gray-200 pt-4" aria-label={`Step ${step} of 3`} role="img">
      {[1, 2, 3].map((dot) => (
        <span key={dot} className={clsx('h-1.5 w-1.5 rounded-full', dot <= step ? 'bg-blue-600' : 'bg-gray-300')} />
      ))}
    </div>
  );
}

export function VerifyPage(): ReactElement {
  const held = pendingSignup.get();
  const now = useNow();
  const [times, setTimes] = useState(() => ({ expires: held?.reply.code_expires_at ?? '', resend: held?.reply.resend_available_at ?? '' }));
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState<string>();
  const [alert, setAlert] = useState<string>();
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [opening, setOpening] = useState(false);

  // A reload loses the details held in memory: start sign-up again.
  if (!held) return <Navigate to="/signup" replace />;

  const expiresIn = secondsUntil(times.expires, now);
  const resendIn = secondsUntil(times.resend, now);

  const verify = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    setCodeError(undefined);
    setAlert(undefined);
    setVerifying(true);
    try {
      const reply = await unwrap(api.POST('/api/v2/auth/signup/verify', { body: { verification_token: held.reply.verification_token, channel: 'email', code } }));
      if (!reply.done) {
        setVerifying(false);
        return;
      }
      setOpening(true);
      await openNewWorkspace(held.email, held.password);
    } catch (error) {
      const errors = formErrorsFrom(error);
      if (error instanceof ApiError && ['invalid_code', 'code_expired', 'validation_error'].includes(error.code)) setCodeError(errors.fields.code ?? error.message);
      else setAlert(errors.alert);
      setVerifying(false);
      setOpening(false);
    }
  };

  const resend = async (): Promise<void> => {
    setCodeError(undefined);
    setResending(true);
    try {
      const reply = await unwrap(api.POST('/api/v2/auth/signup/resend', { body: { verification_token: held.reply.verification_token, channel: 'email' } }));
      setTimes({ expires: reply.code_expires_at, resend: reply.resend_available_at });
      setCode('');
    } catch (error) {
      setCodeError(formErrorsFrom(error).alert);
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthBackground className="min-h-dvh">
      <main id="main" className="mx-auto flex min-h-dvh w-full max-w-[32.5rem] flex-col justify-center gap-4 px-4 py-10">
        <div role="status" className="flex items-center gap-2.5 rounded-xl border border-saffron/40 bg-saffron-soft px-4 py-3 text-sm font-bold text-saffron-ink">
          <CheckCircle2 className="h-5 w-5 flex-none text-saffron-ink" aria-hidden />
          Account created - confirm your details to finish.
        </div>

        <div className="rounded-lg bg-white p-6 shadow-md sm:p-8">
          <BrandLogo />
          <h1 className="mt-6 text-2xl font-extrabold text-gray-900">Confirm your details</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">One quick step before your workspace is ready.</p>
          <FormAlert>{alert}</FormAlert>

          <form onSubmit={(event) => void verify(event)} noValidate className="mt-6 rounded-md border border-gray-200 p-4">
            <p className="font-bold text-gray-900">Confirm your email</p>
            <p className="mt-1 text-sm break-words text-gray-600">
              Code sent to {held.email} · {expiresIn > 0 ? `expires in ${formatCountdown(expiresIn)}` : 'expired'}
            </p>
            <div className="mt-3 flex gap-2">
              <input
                value={code}
                onChange={(event) => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="6-digit code"
                aria-label="6-digit code"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                aria-invalid={Boolean(codeError) || undefined}
                aria-describedby={codeError ? 'code-error' : undefined}
                className={clsx('h-11 min-w-0 flex-1 !bg-gray-100 font-mono text-[0.9375rem] tracking-widest', codeError && '!border-red-500')}
              />
              <Button type="submit" size="lg" loading={verifying} disabled={code.length !== 6}>
                Verify
              </Button>
            </div>
            <FieldError id="code-error">{codeError}</FieldError>
            <button
              type="button"
              onClick={() => void resend()}
              disabled={resendIn > 0 || resending}
              className="mt-3 text-[0.8125rem] font-bold text-gray-600 enabled:hover:text-gray-900 disabled:cursor-default"
            >
              {resendLabel(resendIn)}
            </button>
          </form>

          <StepDots step={opening ? 3 : 2} />
        </div>
      </main>
    </AuthBackground>
  );
}

