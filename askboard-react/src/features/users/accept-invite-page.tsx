/**
 * Accept invitation, /invite#token=... on the workspace's own address (plan 07, 3.5).
 *
 * The token sits in the fragment so it never reaches server logs. The page asks the server what the invite
 * is (`POST /auth/invitations/inspect`) and shows one of:
 *   - new to the product: first and last name, mobile (when the platform asks for it), password, terms;
 *   - has an account: the email, read-only, and their own password;
 *   - used, cancelled, expired, or its domain no longer allowed: the server's sentence, nothing to fill in.
 * Joining signs the person in on this address (`POST /auth/invitations/accept`), through two-step sign-in
 * when their account or the workspace needs it, and opens Home.
 */
import { useQuery } from '@tanstack/react-query';
import { Lock, Mail, User } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { siteUrl } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FormAlert, TextField } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { meetsPasswordRule } from '../../shared/utils/password';
import AuthFrame, { AuthCard, CardTitle } from '../auth/auth-frame';
import { formErrorsFrom, IFormErrors } from '../auth/auth-flow';
import TwoStepSignIn from '../two-step/sign-in-step';
import { challengeFrom, IChallenge } from '../two-step/two-step-logic';

// the website's link (the invite page sits in the sign-in frame): ink, with the saffron underline
const linkClass = 'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink';
const NO_TOKEN = 'This invite link is incomplete. Open the link from the email again, or ask for a new one.';
const DOMAIN_GONE = "This invite can't be used: the workspace only accepts certain email domains now.";

/** The rule line under the password, with the workspace's own minimum length. */
function passwordRule(minimum: number): string {
  return `At least ${minimum} characters, using 3 or more of: lowercase, uppercase, digits, symbols.`;
}

/** Read the token without touching the address; an effect clears the fragment afterwards. */
function readToken(): string {
  return new URLSearchParams(window.location.hash.replace(/^#/, '')).get('token') ?? '';
}

function Dead({ message }: { message: string }): ReactElement {
  return (
    <AuthCard>
      <CardTitle title="This invite doesn't work" />
      <p className="text-[0.9375rem] text-gray-700">{message}</p>
      <a href="/login" className={`${linkClass} mt-5 inline-block text-sm`}>
        Go to sign in
      </a>
    </AuthCard>
  );
}

export default function AcceptInvitePage(): ReactElement {
  const navigate = useNavigate();
  const [token] = useState(readToken);
  useEffect(() => {
    if (window.location.hash) window.history.replaceState(window.history.state, '', window.location.pathname);
  }, []);

  const invite = useQuery({
    queryKey: ['invite', 'inspect', token],
    enabled: Boolean(token),
    retry: false,
    staleTime: Infinity,
    queryFn: () => unwrap(api.POST('/api/v2/auth/invitations/inspect', { body: { token } }))
  });

  const [first, setFirst] = useState('');
  const [last, setLast] = useState('');
  const [mobile, setMobile] = useState('');
  const [password, setPassword] = useState('');
  const [terms, setTerms] = useState(false);
  const [errors, setErrors] = useState<IFormErrors>({ fields: {} });
  const [busy, setBusy] = useState(false);
  const [challenge, setChallenge] = useState<IChallenge | null>(null);

  const open = (): void => {
    navigate('/app', { replace: true });
  };

  let card: ReactElement;
  if (!token) {
    card = <Dead message={NO_TOKEN} />;
  } else if (invite.isError) {
    const error = invite.error;
    const message =
      error instanceof ApiError && error.code === 'access_policy_denied'
        ? DOMAIN_GONE
        : error instanceof Error
          ? error.message
          : String(error);
    card = <Dead message={message} />;
  } else if (!invite.data) {
    card = (
      <AuthCard>
        <div className="grid place-items-center py-10" aria-busy>
          <Spinner className="h-6 w-6 text-ink" />
        </div>
      </AuthCard>
    );
  } else if (challenge) {
    card = <TwoStepSignIn challenge={challenge} onSignedIn={open} onBack={() => setChallenge(null)} />;
  } else {
    const data = invite.data;
    const isNew = !data.account_exists;
    const minimum = data.min_password_length;

    const submit = async (event: FormEvent): Promise<void> => {
      event.preventDefault();
      const fields: Record<string, string> = {};
      if (isNew) {
        if (!first.trim()) fields.first_name = 'This field is required.';
        if (!last.trim()) fields.last_name = 'This field is required.';
        if (data.mobile_required && !mobile.trim()) fields.mobile_number = 'This field is required.';
        if (!terms) fields.accept_terms = 'Accept the terms to continue.';
      }
      if (!password) fields.password = 'This field is required.';
      setErrors({ fields });
      if (Object.keys(fields).length) return;
      setBusy(true);
      try {
        const body = isNew
          ? {
              token,
              first_name: first.trim(),
              last_name: last.trim(),
              mobile_number: mobile.trim() || null,
              password,
              accept_terms: true
            }
          : { token, password };
        await unwrap(api.POST('/api/v2/auth/invitations/accept', { body }));
        open();
      } catch (error) {
        const found = challengeFrom(error);
        if (found) setChallenge(found);
        else setErrors(formErrorsFrom(error));
      } finally {
        setBusy(false);
      }
    };

    card = (
      <AuthCard wide={isNew}>
        <CardTitle
          title={`Join ${data.workspace.name}`}
          subtitle={
            <>
              {data.invited_by} invited you as <span className="font-semibold text-gray-900">{data.role}</span>.
            </>
          }
        />
        <form noValidate onSubmit={(event) => void submit(event)} className="space-y-4">
          <FormAlert>{errors.alert}</FormAlert>
          <TextField label="Email" icon={Mail} value={data.email} readOnly disabled />
          {isNew && (
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField
                label="First Name"
                icon={User}
                autoComplete="given-name"
                autoFocus
                value={first}
                maxLength={100}
                onChange={(event) => setFirst(event.target.value)}
                error={errors.fields.first_name}
              />
              <TextField
                label="Last Name"
                autoComplete="family-name"
                value={last}
                maxLength={100}
                onChange={(event) => setLast(event.target.value)}
                error={errors.fields.last_name}
              />
            </div>
          )}
          {isNew && data.mobile_required && (
            <TextField
              label="Mobile number"
              type="tel"
              autoComplete="tel"
              placeholder="+91 98765 43210"
              value={mobile}
              onChange={(event) => setMobile(event.target.value)}
              error={errors.fields.mobile_number}
            />
          )}
          <TextField
            label="Password"
            icon={Lock}
            password
            autoComplete={isNew ? 'new-password' : 'current-password'}
            autoFocus={!isNew}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={errors.fields.password}
            help={
              isNew ? (
                <FieldHelp good={meetsPasswordRule(password, minimum)}>{passwordRule(minimum)}</FieldHelp>
              ) : undefined
            }
            labelAside={
              isNew ? undefined : (
                <a href="/forgot-password" className={`${linkClass} text-sm`}>
                  Forgot password?
                </a>
              )
            }
          />
          {isNew && (
            <div>
              <Checkbox
                id="accept-terms"
                checked={terms}
                onChange={setTerms}
                invalid={Boolean(errors.fields.accept_terms)}
              >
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
              <FieldError>{errors.fields.accept_terms}</FieldError>
            </div>
          )}
          <Button type="submit" size="lg" block loading={busy}>
            Join workspace
          </Button>
        </form>
      </AuthCard>
    );
  }

  return <AuthFrame current="login">{card}</AuthFrame>;
}
