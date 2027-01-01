/**
 * Steps the auth pages share (plan 00, 3.5 and 3.6).
 */
import { api, ApiError, Schemas, unwrap } from '../../shared/api/client';

export type LoginReply = Schemas['LoginOut'];
export type SignupReply = Schemas['SignupOut'];

// ── Handoff: carry a root-host sign-in to the workspace's own address ───────────────────────────

/**
 * POST /auth/handoff, then go to the URL it returns: <slug>.<domain>/continue#code=...&next=...
 * The code sits in the fragment, so it never reaches server logs or a Referer header.
 */
export async function handOffToWorkspace(organizationId?: number, next = '/app'): Promise<void> {
  const { url } = await unwrap(api.POST('/api/v2/auth/handoff', { body: { next, organization_id: organizationId ?? null } }));
  window.location.assign(url);
}

/** After a sign-in on the root host, the page also asks for pending invitations (phase 07 shows them). */
export function checkInvitations(): void {
  void api.GET('/api/v2/me/invitations').catch(() => undefined);
}

// ── Errors on a form ────────────────────────────────────────────────────────────────────────────

export interface IFormErrors {
  /** The red box above the form. */
  alert?: string;
  fields: Record<string, string>;
}

/** Field errors go under their fields; anything else goes in the red box with the API's message. */
export function formErrorsFrom(error: unknown): IFormErrors {
  if (error instanceof ApiError) {
    const fields = error.fields;
    if (Object.keys(fields).length > 0) return { fields };
    return { alert: error.message, fields: {} };
  }
  return { alert: error instanceof Error ? error.message : String(error), fields: {} };
}

// ── The sign-up waiting for its code ────────────────────────────────────────────────────────────
// Kept in memory only (not in the URL or history state): the verify step needs the token, and the
// email and password to sign in once the code is right. A reload starts sign-up again.

export interface IPendingSignup {
  reply: SignupReply;
  email: string;
  password: string;
}

let pending: IPendingSignup | null = null;

export const pendingSignup = {
  set(value: IPendingSignup): void {
    pending = value;
  },
  get(): IPendingSignup | null {
    return pending;
  },
  clear(): void {
    pending = null;
  }
};

/** Read and remove a value from the URL fragment (#code=...&next=...), so it isn't left in the address bar. */
export function takeFragment(): URLSearchParams {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  if (window.location.hash) window.history.replaceState(window.history.state, '', `${window.location.pathname}${window.location.search}`);
  return params;
}
