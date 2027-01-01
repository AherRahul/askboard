/**
 * The signed-in session inside a workspace (plan 00, 7.2 step 10).
 *
 * <SessionGate> wraps every /app page. It starts with POST /auth/refresh: a 200 puts `me` (user,
 * profile, organization, roles, permissions) in context; a 401 sends the person to /login on this
 * host with the page they wanted as `next`. While it waits, the "Loading Workspace" boot screen shows.
 *
 * Later, when a request finds the session over (signed in elsewhere, idle or absolute expiry), the
 * API client tells us, and we go to /login with a note that says why.
 */
import { useQueryClient } from '@tanstack/react-query';
import { createContext, ReactElement, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ApiError, onSessionEvent, refreshSession, Schemas } from '../../shared/api/client';
import { isAppPath } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import BootScreen from './boot-screen';

export type Me = Schemas['MeOut'];

export interface ISession {
  me: Me;
  /** True when the person holds this permission code (admins hold all of them). */
  can: (permission: string) => boolean;
  /** Replace `me` after the person changes their own details. */
  setMe: (me: Me) => void;
}

const SessionContext = createContext<ISession | null>(null);

export function useSession(): ISession {
  const session = useContext(SessionContext);
  if (!session) throw new Error('useSession() needs <SessionGate> above it');
  return session;
}

// ── Why the person was sent to sign-in ──────────────────────────────────────────────────────────

export const SIGNED_OUT_ELSEWHERE = 'You were signed out because your account signed in on another device.';
export const SESSION_ENDED = 'Your session ended. Sign in again.';

/** Router state the login page reads to show its note above the form. */
export interface ILoginState {
  note?: string;
  /** 'info' (default, a blue note) or 'success' (green, e.g. after a password change). */
  tone?: 'info' | 'success';
}

function noteFor(error: ApiError): string | undefined {
  if (error.code === 'session_revoked') return SIGNED_OUT_ELSEWHERE;
  if (error.code === 'invalid_refresh_token' && error.message !== 'Missing refresh token') return SESSION_ENDED;
  return undefined;
}

/** "/login?next=%2Fapp%2Fsettings%2Fgeneral" for the page we are on. */
export function loginPathFor(location: { pathname: string; search: string; hash: string }): string {
  const next = `${location.pathname}${location.search}${location.hash}`;
  // Only app pages make a "next" (a second 401 handler running after the first must not wrap /login).
  return next === '/app' || !isAppPath(next) ? '/login' : `/login?next=${encodeURIComponent(next)}`;
}

// ── The gate ────────────────────────────────────────────────────────────────────────────────────

type BootState = { kind: 'booting' } | { kind: 'ready'; me: Me } | { kind: 'failed'; error: ApiError };

export function SessionGate({ children }: { children: ReactNode }): ReactElement {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [state, setState] = useState<BootState>({ kind: 'booting' });

  const toLogin = useCallback(
    (note?: string) => {
      // Already on the way out (React's development mode runs the boot twice; both answers land here).
      if (!isAppPath(window.location.pathname)) return;
      queryClient.clear();
      navigate(loginPathFor(window.location), { replace: true, state: { note } satisfies ILoginState });
    },
    [navigate, queryClient]
  );

  const boot = useCallback(() => {
    setState({ kind: 'booting' });
    refreshSession()
      .then((reply) => setState({ kind: 'ready', me: reply.me }))
      .catch((error: unknown) => {
        const apiError = error instanceof ApiError ? error : new ApiError(0, 'network_error', String(error));
        if (apiError.status === 401) toLogin(noteFor(apiError));
        else setState({ kind: 'failed', error: apiError });
      });
  }, [toLogin]);

  // Boot once per mount (React's strict mode mounts twice in development; the client shares the call).
  useEffect(boot, [boot]);

  // A refresh anywhere brings a fresh `me`; a session that ended sends the person to sign-in.
  useEffect(
    () =>
      onSessionEvent((event) => {
        if (event.type === 'refreshed') setState({ kind: 'ready', me: event.reply.me });
        else toLogin(noteFor(event.error));
      }),
    [toLogin]
  );

  const setMe = useCallback((me: Me) => setState({ kind: 'ready', me }), []);
  const me = state.kind === 'ready' ? state.me : null;
  const value = useMemo<ISession | null>(() => {
    if (!me) return null;
    const granted = new Set(me.permissions);
    return { me, can: (permission) => granted.has(permission), setMe };
  }, [me, setMe]);

  if (state.kind === 'failed') {
    return (
      <div className="grid min-h-dvh place-items-center bg-gray-50 px-6 text-center">
        <div>
          <p className="font-semibold text-gray-900">{state.error.message}</p>
          <Button className="mt-4" onClick={boot}>
            Try again
          </Button>
        </div>
      </div>
    );
  }
  if (!value) return <BootScreen key={location.key} />;
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
