/**
 * Sign in (plan 00, 3.6 to 3.11), on both kinds of host:
 *
 *   root       "Welcome back". One workspace: hand off to its address. Several: "Choose a workspace".
 *   workspace  "Sign in to <name>" with the address under it. Success opens `next` or /app here.
 *
 * Shared: the red alert after a failed sign-in, the note that says why the person was sent here,
 * Remember me, Forgot password?, and Email me a link (magic link). Phase 07: a right password for an
 * account with two-step sign-in brings the code card (features/two-step) before the sign-in completes.
 */
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Building2, Lock, Mail } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { api, ApiError, refreshSession, unwrap } from '../../shared/api/client';
import { PRODUCT_NAME } from '../../shared/brand';
import { currentHost, isAppPath, rootUrl, workspaceAddress } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { FormAlert, TextField } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { ILoginState } from '../session/session';
import TwoStepSignIn from '../two-step/sign-in-step';
import { challengeFrom, IChallenge } from '../two-step/two-step-logic';
import AuthFrame, { AuthCard, CardTitle, Divider, Note } from './auth-frame';
import { checkInvitations, formErrorsFrom, handOffToWorkspace, IFormErrors, LoginReply } from './auth-flow';

// the website's link: ink, with the saffron underline
const linkClass = 'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink';

// ── "Choose a workspace" (several workspaces, root host) ────────────────────────────────────────

function WorkspacePicker({ choices }: { choices: LoginReply['organizations'] }): ReactElement {
  const [busy, setBusy] = useState<number | null>(null);
  const [alert, setAlert] = useState<string>();
  const choose = async (id: number): Promise<void> => {
    setBusy(id);
    try {
      await handOffToWorkspace(id);
    } catch (error) {
      setAlert(formErrorsFrom(error).alert);
      setBusy(null);
    }
  };
  return (
    <AuthCard>
      <CardTitle title="Choose a workspace" subtitle="Your account belongs to more than one." />
      <FormAlert>{alert}</FormAlert>
      <ul className="flex flex-col gap-2">
        {choices.map((choice) => (
          <li key={choice.id}>
            <button
              type="button"
              onClick={() => void choose(choice.id)}
              disabled={busy !== null}
              className="flex w-full items-center gap-3 rounded-md border border-gray-200 px-4 py-3 text-left hover:border-blue-300 hover:bg-blue-50/50"
            >
              <Building2 className="h-5 w-5 flex-none text-gray-500" aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-semibold text-gray-900">{choice.name}</span>
                <span className="block truncate font-mono text-xs text-gray-500">{workspaceAddress(choice.slug)}</span>
              </span>
              {choice.roles.map((role) => (
                <span key={role} className="rounded-full bg-highlight/45 px-2 py-0.5 text-[0.6875rem] font-bold text-blue-800 uppercase">
                  {role}
                </span>
              ))}
              {busy === choice.id ? <Spinner className="h-4 w-4 text-blue-600" /> : <ArrowRight className="h-4 w-4 text-gray-400" aria-hidden />}
            </button>
          </li>
        ))}
      </ul>
    </AuthCard>
  );
}

// ── "Check your email" after Email me a link ────────────────────────────────────────────────────

export function CheckEmail({ message, onBack }: { message: string; onBack: () => void }): ReactElement {
  return (
    <AuthCard>
      <CardTitle title="Check your email" subtitle={message} />
      <button type="button" onClick={onBack} className="block w-full text-center text-sm font-semibold text-gray-700 hover:text-gray-900">
        Back to login
      </button>
    </AuthCard>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function LoginPage(): ReactElement {
  const host = currentHost();
  const onWorkspace = host.kind === 'workspace';
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const note = (location.state as ILoginState | null)?.note;
  const noteTone = (location.state as ILoginState | null)?.tone ?? 'info';
  const next = isAppPath(params.get('next')) ? (params.get('next') as string) : '/app';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(false);
  const [errors, setErrors] = useState<IFormErrors>({ fields: {} });
  const [submitting, setSubmitting] = useState(false);
  const [sendingLink, setSendingLink] = useState(false);
  const [linkSentTo, setLinkSentTo] = useState<string | null>(null);
  const [choices, setChoices] = useState<LoginReply['organizations'] | null>(null);
  const [challenge, setChallenge] = useState<IChallenge | null>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  // A workspace's sign-in page is titled with its name; an address that moved sends you on.
  const workspace = useQuery({
    queryKey: ['auth', 'workspace', host.slug],
    queryFn: () => unwrap(api.GET('/api/v2/auth/workspace')),
    enabled: onWorkspace,
    retry: false
  });
  useEffect(() => {
    if (workspace.data?.moved) window.location.assign(`${workspace.data.url}/login`);
  }, [workspace.data]);

  // Already signed in on this workspace (a live refresh cookie): straight to the app.
  useEffect(() => {
    if (!onWorkspace || note) return;
    refreshSession()
      .then(() => navigate(next, { replace: true }))
      .catch(() => undefined);
  }, [onWorkspace, note, navigate, next]);

  /** A sign-in went through (after the password, or after its two-step code): open the app, or carry on from the root host. */
  const finish = async (reply: LoginReply): Promise<void> => {
    if (onWorkspace) {
      navigate(next, { replace: true });
      return;
    }
    checkInvitations();
    if (reply.requires_organization_selection) setChoices(reply.organizations);
    else await handOffToWorkspace(reply.organization?.id);
  };

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    setErrors({ fields: {} });
    setSubmitting(true);
    try {
      const reply = await unwrap(
        api.POST('/api/v2/auth/login', { body: { email, password, remember, organization_slug: onWorkspace ? host.slug : null } })
      );
      await finish(reply);
    } catch (error) {
      // Phase 07: the password was right, and the account's second step comes next (3.24).
      const found = challengeFrom(error);
      if (found) {
        setChallenge(found);
        setSubmitting(false);
        return;
      }
      setErrors(formErrorsFrom(error));
      if (error instanceof ApiError && error.code === 'invalid_credentials') passwordRef.current?.focus();
      setSubmitting(false);
    }
  };

  const emailLink = async (): Promise<void> => {
    if (!email.trim()) {
      setErrors({ fields: { email: 'This field is required.' } });
      return;
    }
    setErrors({ fields: {} });
    setSendingLink(true);
    try {
      await unwrap(api.POST('/api/v2/auth/magic-link', { body: { email, organization_slug: onWorkspace ? host.slug : null } }));
      setLinkSentTo(email.trim());
    } catch (error) {
      setErrors(formErrorsFrom(error));
    } finally {
      setSendingLink(false);
    }
  };

  // ── What the card shows ──

  let card: ReactElement;
  if (choices) {
    card = <WorkspacePicker choices={choices} />;
  } else if (challenge) {
    card = (
      <TwoStepSignIn
        challenge={challenge}
        onSignedIn={finish}
        onBack={() => {
          setChallenge(null);
          setPassword('');
        }}
      />
    );
  } else if (linkSentTo) {
    card = <CheckEmail message={`We've sent a sign-in link to ${linkSentTo}. It works once, for 15 minutes.`} onBack={() => setLinkSentTo(null)} />;
  } else if (onWorkspace && workspace.isError) {
    card = (
      <AuthCard>
        <CardTitle title="Workspace not found" subtitle="We couldn't find a workspace at this address." />
        <a href={rootUrl('/find-workspace')} className={linkClass}>
          Find your workspaces
        </a>
      </AuthCard>
    );
  } else {
    card = (
      <AuthCard>
        {onWorkspace ? (
          <CardTitle
            title={workspace.data ? `Sign in to ${workspace.data.name}` : <span className="inline-block h-8 w-56 animate-pulse rounded bg-gray-100" />}
            subtitle={<span className="text-gray-500">{workspaceAddress(host.slug ?? '')}</span>}
          />
        ) : (
          <CardTitle title="Welcome back" subtitle="Sign in to continue." />
        )}
        <Note tone={noteTone}>{note}</Note>
        <FormAlert>{errors.alert}</FormAlert>

        <form onSubmit={(event) => void submit(event)} noValidate className="space-y-5">
          <TextField label="Email address" type="email" icon={Mail} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="jane.doe@example.com" autoComplete="email" error={errors.fields.email} />
          <TextField ref={passwordRef} label="Password" password icon={Lock} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter your password" autoComplete="current-password" error={errors.fields.password} />
          <div className="flex items-center justify-between gap-3">
            <Checkbox id="remember" checked={remember} onChange={setRemember}>
              Remember me
            </Checkbox>
            <Link to="/forgot-password" className={`text-sm ${linkClass}`}>
              Forgot password?
            </Link>
          </div>
          <Button type="submit" size="lg" block loading={submitting}>
            Sign in
          </Button>
        </form>

        <Divider>or</Divider>

        {onWorkspace ? (
          <Button variant="outline" size="lg" block loading={sendingLink} onClick={() => void emailLink()}>
            <Mail className="h-4 w-4" aria-hidden />
            Email me a link
          </Button>
        ) : (
          <div className="grid grid-cols-2 gap-3">
            <Button variant="outline" size="lg" loading={sendingLink} onClick={() => void emailLink()}>
              <Mail className="h-4 w-4" aria-hidden />
              Email me a link
            </Button>
            <Button variant="outline" size="lg" onClick={() => navigate('/find-workspace')}>
              <Building2 className="h-4 w-4" aria-hidden />
              Workspace address
            </Button>
          </div>
        )}

        <div className="mt-6 space-y-2 text-center text-sm text-gray-700">
          {onWorkspace && (
            <p>
              Not your workspace?{' '}
              <a href={rootUrl('/find-workspace')} className={linkClass}>
                Find your workspaces
              </a>
            </p>
          )}
          <p>
            New to {PRODUCT_NAME}?{' '}
            <a href={rootUrl('/signup')} className={linkClass}>
              Create an account
            </a>
          </p>
        </div>
      </AuthCard>
    );
  }

  return <AuthFrame current="login">{card}</AuthFrame>;
}
