/**
 * The website's calls to the API (plan 12, 6.5 and 6.6, and the status check of 3.28). These endpoints are
 * public: no session, no workspace. Their replies are typed by hand here because the generated schema
 * (src/shared/api/schema.d.ts) is refreshed by `npm run api:types` only when the server has them; the shapes
 * follow the plan's section 6 exactly. Requests go to the app's same-origin `/api/v2` base, as every other
 * call in the web app does.
 */
import { ApiError, requestJson } from '../shared/api/client';

// ── Plans (6.5) ─────────────────────────────────────────────────────────────────────────────────

export interface IPublicPlanLimit {
  key: string;
  /** "Members", "Custom roles", ... "Group message size" */
  name: string;
  /** null = no limit */
  max: number | null;
  kind: 'count' | 'cap';
  unit: string | null;
  group: string | null;
}

export interface IPublicPlanFeature {
  key: string;
  /** "Own email server (SMTP)", "Public board links", ... */
  label: string;
  /** "Integrations", "Services" or "Team chat" */
  group: string;
  enabled: boolean;
}

export interface IPublicPlan {
  key: string;
  name: string;
  is_trial: boolean;
  /** Days of trial and of grace after it; null on the plans that are not a trial. */
  trial_days?: number | null;
  grace_days?: number | null;
  limits: IPublicPlanLimit[];
  features: IPublicPlanFeature[];
}

/** GET /public/plans: the plans a visitor can start or ask for, with the trial's limits and features. */
export async function fetchPublicPlans(): Promise<IPublicPlan[]> {
  const reply = await requestJson<{ plans: IPublicPlan[] }>('GET', '/api/v2/public/plans');
  return reply.plans;
}

// ── Newsletter (6.6) ────────────────────────────────────────────────────────────────────────────

export type NewsletterSource = 'resources';

/** POST /public/newsletter: stores the address as pending and sends the confirmation email (202). */
export function subscribeNewsletter(
  email: string,
  source: NewsletterSource = 'resources'
): Promise<{ status: 'pending' }> {
  return requestJson('POST', '/api/v2/public/newsletter', { email, source });
}

/** POST /public/newsletter/confirm with the token from the email's link. */
export function confirmNewsletter(token: string): Promise<{ status: 'confirmed' }> {
  return requestJson('POST', '/api/v2/public/newsletter/confirm', { token });
}

/** POST /public/newsletter/unsubscribe with the token from the email's link. */
export function unsubscribeNewsletter(token: string): Promise<{ status: 'unsubscribed' }> {
  return requestJson('POST', '/api/v2/public/newsletter/unsubscribe', { token });
}

// ── Status (3.28) ───────────────────────────────────────────────────────────────────────────────

export interface IMaintenance {
  enabled: boolean;
  message: string | null;
  until: string | null;
}

export type StatusResult =
  | { state: 'up'; checkedAt: Date; ms: number }
  | { state: 'maintenance'; checkedAt: Date; ms: number; maintenance: IMaintenance }
  | { state: 'down'; checkedAt: Date };

/** How long the check waits for an answer before calling the API down. */
export const STATUS_TIMEOUT_MS = 10_000;

/**
 * GET /public/status, timed with performance.now(). No answer within 10 s, a 5xx or a network error means
 * "down". A plain fetch (not the session client): the check must not refresh sessions or retry.
 */
export async function checkStatus(): Promise<StatusResult> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), STATUS_TIMEOUT_MS);
  const started = performance.now();
  try {
    const response = await fetch('/api/v2/public/status', {
      cache: 'no-store',
      credentials: 'omit',
      signal: controller.signal
    });
    const ms = Math.max(1, Math.round(performance.now() - started));
    const checkedAt = new Date();
    if (!response.ok) return { state: 'down', checkedAt };
    const body = (await response.json().catch(() => null)) as { data?: { maintenance?: IMaintenance } } | null;
    const maintenance = body?.data?.maintenance;
    if (!body?.data) return { state: 'down', checkedAt };
    if (maintenance?.enabled) return { state: 'maintenance', checkedAt, ms, maintenance };
    return { state: 'up', checkedAt, ms };
  } catch {
    return { state: 'down', checkedAt: new Date() };
  } finally {
    window.clearTimeout(timer);
  }
}

/** The message to show for a failed newsletter call. */
export function newsletterError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'validation_error') return 'Enter a valid email address.';
    if (error.code === 'rate_limited') return 'Too many sign-ups from here. Try again in a little while.';
    if (error.code === 'invalid_token') return 'This link is no longer valid. It may have been used already.';
    return error.message;
  }
  return 'Something went wrong. Try again in a moment.';
}
