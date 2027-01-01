/**
 * Two-step sign-in, the parts with no screen (plan 07, 3.23 and 3.24): reading the server's challenge out
 * of a sign-in error, cleaning what people type, and the wording that depends on counts.
 *
 * The server does every check; these helpers only shape input and text, so they are easy to test.
 */
import { ApiError } from '../../shared/api/client';

export const CODE_LENGTH = 6;

/** GET /me/two-step, shared by the User Settings card, the recovery-code banner and Security & access. */
export const TWO_STEP_QUERY = ['me', 'two-step'] as const;
/** GET /me/sessions (the signed-in devices list). */
export const SESSIONS_QUERY = ['me', 'sessions'] as const;

// ── The challenge a sign-in answered with ───────────────────────────────────────────────────────

/**
 * A sign-in that needs the second step comes back as 401 with a challenge token instead of a session:
 *   two_step_required        "type the code" (the person has two-step on)
 *   two_step_setup_required  "set it up first" (a workspace requires it, or an admin reset it)
 */
export interface IChallenge {
  kind: 'code' | 'setup';
  token: string;
  /** The server's sentence for the card ("Bluebird Traders asks everyone to use two-step sign-in..."). */
  message: string;
  /** Forced setup only: why ('required' or 'reset') and which workspace asks. */
  reason?: 'required' | 'reset';
  workspace?: string;
}

/** The challenge in a sign-in error, or null when the error is something else. */
export function challengeFrom(error: unknown): IChallenge | null {
  if (!(error instanceof ApiError) || error.status !== 401) return null;
  const token = error.details.challenge_token;
  if (typeof token !== 'string' || !token) return null;
  if (error.code === 'two_step_required') return { kind: 'code', token, message: error.message };
  if (error.code === 'two_step_setup_required') {
    const reason = error.details.reason === 'reset' ? 'reset' : 'required';
    const workspace = typeof error.details.workspace === 'string' ? error.details.workspace : undefined;
    return { kind: 'setup', token, message: error.message, reason, workspace };
  }
  return null;
}

/** The forced setup card's text (3.24): who asks, then what to do. */
export function setupIntro(challenge: Pick<IChallenge, 'reason' | 'workspace'>): string {
  const how = 'Scan this code with your authenticator app, then type the code it shows.';
  if (challenge.reason === 'reset') return `An admin reset your two-step sign-in. ${how}`;
  return `${challenge.workspace ?? 'Your workspace'} asks everyone to use two-step sign-in. ${how}`;
}

// ── What people type ────────────────────────────────────────────────────────────────────────────

/** Only the digits, at most six: people paste "123 456" or "123-456". */
export function cleanCode(value: string): string {
  return value.replace(/\D/g, '').slice(0, CODE_LENGTH);
}

export function isFullCode(value: string): boolean {
  return cleanCode(value).length === CODE_LENGTH;
}

/**
 * A recovery code as the server stores it ("k7qm-2xvp"), from "K7QM 2XVP" or "k7qm2xvp". Anything that
 * isn't eight letters and digits is sent as typed, and the server says it isn't right.
 */
export function cleanRecoveryCode(value: string): string {
  const letters = value.toLowerCase().replace(/[^a-z0-9]/g, '');
  return letters.length === 8 ? `${letters.slice(0, 4)}-${letters.slice(4)}` : value.trim();
}

/** "Turn off" takes either: six digits from the app, or a recovery code (lost phone). */
export function cleanAnyCode(value: string): string {
  const letters = value.replace(/[^A-Za-z0-9]/g, '');
  return /^\d{6}$/.test(letters) ? letters : cleanRecoveryCode(value);
}

// ── Recovery codes ──────────────────────────────────────────────────────────────────────────────

/** "9 recovery codes left." / "1 recovery code left." */
export function codesLeftText(left: number): string {
  return `${left} recovery ${left === 1 ? 'code' : 'codes'} left.`;
}

/** The banner after a recovery code got someone in (3.24). */
export function usedRecoveryCodeText(left: number): string {
  return `You used a recovery code. ${left} left. Make new codes in User Settings.`;
}

/** The "Download .txt" file: what the codes are for, then one per line. */
export function recoveryCodesFile(codes: string[], account: string, product: string, made: Date): string {
  return [
    `${product} recovery codes`,
    `Account: ${account}`,
    `Made: ${made.toISOString().slice(0, 10)}`,
    '',
    'Use each code once, in place of a code from your authenticator app.',
    'Making new codes stops these from working.',
    '',
    ...codes,
    ''
  ].join('\n');
}

export function recoveryCodesFileName(product: string): string {
  return `${product.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-recovery-codes.txt`;
}

// ── The workspace policy ────────────────────────────────────────────────────────────────────────

/** "0 of 1 member uses two-step sign-in." / "3 of 12 members use two-step sign-in." (3.18) */
export function membersWithTwoStepText(withIt: number, members: number): string {
  return members === 1
    ? `${withIt} of 1 member uses two-step sign-in.`
    : `${withIt} of ${members} members use two-step sign-in.`;
}

// ── Signed-in devices ───────────────────────────────────────────────────────────────────────────

const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });

/** "Active now", "Active 5 minutes ago", "Active yesterday": coarse on purpose. */
export function lastActiveText(iso: string, now: Date = new Date()): string {
  const seconds = Math.round((new Date(iso).getTime() - now.getTime()) / 1000);
  const ago = -seconds;
  if (ago < 60) return 'Active now';
  if (ago < 3600) return `Active ${relative.format(-Math.floor(ago / 60), 'minute')}`;
  if (ago < 86_400) return `Active ${relative.format(-Math.floor(ago / 3600), 'hour')}`;
  return `Active ${relative.format(-Math.floor(ago / 86_400), 'day')}`;
}
