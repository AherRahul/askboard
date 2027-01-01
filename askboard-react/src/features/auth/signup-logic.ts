/**
 * The small rules of sign-up, kept apart from the page so they can be tested (plan 00, 3.2 and 3.3).
 */

// ── Workspace address preview ───────────────────────────────────────────────────────────────────

export const ADDRESS_HELP = "We build your workspace's web address from its name.";
export const ADDRESS_TAKEN = 'That workspace name is taken. Try another.';

export type AddressPreview =
  | { kind: 'hint'; text: string }
  | { kind: 'address'; lead: string; address: string }
  | { kind: 'problem'; text: string };

/**
 * What the line under "Workspace name" says. Before typing (or while the first answer is on its way):
 * the hint. Then "Team sign-in address: <address>", or why that name can't be used.
 */
export function addressPreview(
  name: string,
  reply: { address: string; available: boolean } | null,
  problem: string | null = null
): AddressPreview {
  if (!name.trim()) return { kind: 'hint', text: ADDRESS_HELP };
  if (problem) return { kind: 'problem', text: problem };
  if (!reply) return { kind: 'hint', text: ADDRESS_HELP };
  if (!reply.available) return { kind: 'problem', text: ADDRESS_TAKEN };
  return { kind: 'address', lead: 'Team sign-in address: ', address: reply.address };
}

// ── Timers on the code step ─────────────────────────────────────────────────────────────────────

/** Whole seconds from now until an ISO time; never below 0. */
export function secondsUntil(iso: string, now = Date.now()): number {
  return Math.max(0, Math.ceil((Date.parse(iso) - now) / 1000));
}

/** 593 -> "9:53" */
export function formatCountdown(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, '0')}`;
}

/** "Resend code (53s)" while waiting, then "Resend code". */
export function resendLabel(seconds: number): string {
  return seconds > 0 ? `Resend code (${seconds}s)` : 'Resend code';
}

// ── Field errors from the server ────────────────────────────────────────────────────────────────

/** The server names sign-up fields "user.email", "organization.name"; the form names them "email", "workspace". */
export function signupFieldName(serverName: string): string {
  if (serverName === 'organization.name') return 'workspace';
  return serverName.replace(/^user\./, '');
}
