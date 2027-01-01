/**
 * The pages around emailed links (plan 00, 3.5, 3.8 to 3.10):
 *
 *   /forgot-password   "Reset your password": email -> a link to choose a new one.
 *   /reset-password    opened from that email (#token=...): "Choose a new password".
 *   /find-workspace    root host: email me my workspaces, or type the address.
 *   /magic-link        opened from "Email me a link" (#token=...): signs in.
 *   /continue          workspace host: redeems the handoff code (#code=...&next=...).
 *
 * Request pages answer the same whether or not the email has an account, so they can't be used to
 * find out who has one.
 */
import { ArrowRight, Building2, Mail } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { WORKSPACE_HOST_SUFFIX } from '../../shared/brand';
import { currentHost, isAppPath, workspaceUrl } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldHelp, FieldLabel, FormAlert, TextField, TextInput } from '../../shared/ui/field';
import { meetsPasswordRule, PASSWORD_RULE } from '../../shared/utils/password';
import BootScreen from '../session/boot-screen';
import { ILoginState } from '../session/session';
import TwoStepSignIn from '../two-step/sign-in-step';
import { challengeFrom, IChallenge } from '../two-step/two-step-logic';
import AuthFrame, { AuthCard, CardTitle, Divider, Note } from './auth-frame';
import { checkInvitations, formErrorsFrom, handOffToWorkspace, IFormErrors, LoginReply, takeFragment } from './auth-flow';
import { CheckEmail } from './login-page';

// the website's link: ink, with the saffron underline
const linkClass = 'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink';
const LINK_INVALID = 'This link has expired or was already used.';

function BackToLogin(): ReactElement {
  return (
    <Link to="/login" className="mt-5 block text-center text-sm font-semibold text-gray-700 hover:text-gray-900">
      Back to login
    </Link>
  );
}

// ── Reset your password ─────────────────────────────────────────────────────────────────────────

export function ForgotPasswordPage(): ReactElement {
  const host = currentHost();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [errors, setErrors] = useState<IFormErrors>({ fields: {} });
  const [sending, setSending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    setErrors({ fields: {} });
    setSending(true);
    try {
      await unwrap(api.POST('/api/v2/auth/password/forgot', { body: { email, organization_slug: host.slug } }));
      setSentTo(email.trim());
    } catch (error) {
      setErrors(formErrorsFrom(error));
    } finally {
      setSending(false);
    }
  };

  return (
    <AuthFrame current="login">
      {sentTo ? (
        <CheckEmail message={`If an account exists for ${sentTo}, we've sent a link to choose a new password.`} onBack={() => navigate('/login')} />
      ) : (
        <AuthCard>
          <CardTitle title="Reset your password" subtitle="We'll send you an email with a link for setting a new password." />
          <FormAlert>{errors.alert}</FormAlert>
          <form onSubmit={(event) => void submit(event)} noValidate className="space-y-5">
            <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="jane.doe@example.com" autoComplete="email" error={errors.fields.email} />
            <Button type="submit" size="lg" block loading={sending}>
              Send reset link
              <ArrowRight className="h-4 w-4" aria-hidden />
            </Button>
          </form>
          <BackToLogin />
        </AuthCard>
      )}
    </AuthFrame>
  );
}

export function ResetPasswordPage(): ReactElement {
  const navigate = useNavigate();
  const token = useRef<string | null>(null);
  if (token.current === null) token.current = takeFragment().get('token') ?? '';

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [errors, setErrors] = useState<IFormErrors>({ fields: {} });
  const [saving, setSaving] = useState(false);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (confirm !== password) {
      setErrors({ fields: { confirm: "The passwords don't match." } });
      return;
    }
    setErrors({ fields: {} });
    setSaving(true);
    try {
      await unwrap(api.POST('/api/v2/auth/password/reset', { body: { token: token.current, password } }));
      navigate('/login', { replace: true, state: { note: 'Your password has been changed. Sign in with the new one.', tone: 'success' } satisfies ILoginState });
    } catch (error) {
      setErrors(formErrorsFrom(error));
      setSaving(false);
    }
  };

  return (
    <AuthFrame current="login">
      <AuthCard>
        <CardTitle title="Choose a new password" />
        <FormAlert>{errors.alert}</FormAlert>
        <form onSubmit={(event) => void submit(event)} noValidate className="space-y-5">
          <TextField
            label="New password"
            password
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter your password"
            autoComplete="new-password"
            error={errors.fields.password}
            help={<FieldHelp good={meetsPasswordRule(password)}>{PASSWORD_RULE}</FieldHelp>}
          />
          <TextField label="Confirm new password" password value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder="Confirm new password" autoComplete="new-password" error={errors.fields.confirm} />
          <Button type="submit" size="lg" block loading={saving}>
            Save password
          </Button>
        </form>
        <BackToLogin />
      </AuthCard>
    </AuthFrame>
  );
}

// ── Find your workspaces ────────────────────────────────────────────────────────────────────────

export function FindWorkspacePage(): ReactElement {
  const [email, setEmail] = useState('');
  const [emailErrors, setEmailErrors] = useState<IFormErrors>({ fields: {} });
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [address, setAddress] = useState('');
  const [addressError, setAddressError] = useState<string>();
  const [going, setGoing] = useState(false);

  const sendList = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    setEmailErrors({ fields: {} });
    setSending(true);
    try {
      await unwrap(api.POST('/api/v2/auth/find-workspaces', { body: { email } }));
      setSent(true);
    } catch (error) {
      setEmailErrors(formErrorsFrom(error));
    } finally {
      setSending(false);
    }
  };

  const goToWorkspace = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const slug = address.trim().toLowerCase();
    if (!slug) {
      setAddressError('This field is required.');
      return;
    }
    setAddressError(undefined);
    setGoing(true);
    try {
      const found = await unwrap(api.GET('/api/v2/auth/workspace', { params: { query: { slug } } }));
      window.location.assign(workspaceUrl(found.slug, '/login'));
    } catch {
      setAddressError("We couldn't find a workspace at that address.");
      setGoing(false);
    }
  };

  const suffix = `.${WORKSPACE_HOST_SUFFIX}${window.location.port ? `:${window.location.port}` : ''}`;

  return (
    <AuthFrame current="login">
      <AuthCard>
        <CardTitle title="Find your workspaces" subtitle="We'll send you an email with a link to every workspace you're in." />
        <Note tone="success">{sent ? "If that email belongs to any workspaces, we've sent you a link to each one." : undefined}</Note>
        <FormAlert>{emailErrors.alert}</FormAlert>
        <form onSubmit={(event) => void sendList(event)} noValidate className="space-y-5">
          <TextField label="Your work email" type="email" icon={Mail} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="jane.doe@example.com" autoComplete="email" error={emailErrors.fields.email} />
          <Button type="submit" size="lg" block loading={sending}>
            Email me my workspaces
            <ArrowRight className="h-4 w-4" aria-hidden />
          </Button>
        </form>

        <Divider>Know the address?</Divider>

        <form onSubmit={(event) => void goToWorkspace(event)} noValidate>
          <FieldLabel htmlFor="workspace-address">Your workspace&apos;s address</FieldLabel>
          <TextInput
            id="workspace-address"
            icon={Building2}
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="your-workspace"
            autoCapitalize="none"
            spellCheck={false}
            invalid={Boolean(addressError)}
            right={<span className="pr-2 font-mono text-sm text-gray-500">{suffix}</span>}
            className="!pr-36"
          />
          <FieldError>{addressError}</FieldError>
          <Button type="submit" variant="outline" size="lg" block loading={going} className="mt-4">
            Go to your workspace
            <ArrowRight className="h-4 w-4" aria-hidden />
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-gray-700">
          No workspace yet?{' '}
          <Link to="/signup" className={`underline ${linkClass}`}>
            Create one
          </Link>
        </p>
      </AuthCard>
    </AuthFrame>
  );
}

// ── Following a link: magic link and handoff ────────────────────────────────────────────────────

/** Runs the redeem call once (React's strict mode mounts twice in development). */
function useOnce(run: () => void): void {
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    done.current = true;
    run();
  });
}

function LinkFailed({ message }: { message: string }): ReactElement {
  return (
    <AuthFrame current="login">
      <AuthCard>
        <CardTitle title="That link didn't work" subtitle={message} />
        <BackToLogin />
      </AuthCard>
    </AuthFrame>
  );
}

export function MagicLinkPage(): ReactElement {
  const host = currentHost();
  const navigate = useNavigate();
  const [failed, setFailed] = useState<string | null>(null);
  const [challenge, setChallenge] = useState<IChallenge | null>(null);

  // Signed in (straight away, or after the two-step code): into the app, or on from the root host.
  const finish = async (reply: LoginReply): Promise<void> => {
    if (host.kind === 'workspace') {
      navigate('/app', { replace: true });
      return;
    }
    checkInvitations();
    if (reply.requires_organization_selection) navigate('/login', { replace: true });
    else await handOffToWorkspace(reply.organization?.id);
  };

  useOnce(() => {
    const token = takeFragment().get('token') ?? '';
    unwrap(api.POST('/api/v2/auth/magic-link/redeem', { body: { token } }))
      .then(finish)
      .catch((error: unknown) => {
        // Phase 07: the link was good, and the account's second step comes next (3.24).
        const found = challengeFrom(error);
        if (found) setChallenge(found);
        else setFailed(error instanceof ApiError ? error.message : LINK_INVALID);
      });
  });

  if (challenge) {
    return (
      <AuthFrame current="login">
        <TwoStepSignIn challenge={challenge} onSignedIn={finish} onBack={() => navigate('/login', { replace: true })} />
      </AuthFrame>
    );
  }
  return failed ? <LinkFailed message={failed} /> : <BootScreen />;
}

export function ContinuePage(): ReactElement {
  const navigate = useNavigate();
  useOnce(() => {
    const fragment = takeFragment();
    const next = fragment.get('next');
    unwrap(api.POST('/api/v2/auth/handoff/redeem', { body: { code: fragment.get('code') ?? '' } }))
      .then(() => navigate(isAppPath(next) ? next : '/app', { replace: true }))
      .catch(() => navigate('/login', { replace: true }));
  });
  return <BootScreen />;
}
