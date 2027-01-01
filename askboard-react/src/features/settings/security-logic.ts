/**
 * Settings > Security & access, the parts with no screen (plan 07, 3.18): the page's draft built from
 * GET /workspace/settings and GET /workspace/two-step-policy, what Save sends, the number ranges, and the
 * allowed invite domains (cleaning, checking, the comma-separated list).
 *
 * The server checks everything again; these rules only give the same answer sooner.
 */
import { Schemas } from '../../shared/api/client';

type SettingRow = Schemas['SettingOut'];
type Policy = Schemas['TwoStepPolicyOut'];

/** What the page edits. Numbers stay text while typed, so a half-typed value isn't turned into 0. */
export interface ISecurityDraft {
  required: boolean;
  domains: string[];
  requireEmail: boolean;
  minPassword: string;
  idleMinutes: string;
}

/** The workspace setting behind each field (field errors from the server come back by key). */
export const SETTING_KEYS = {
  domains: 'allowed_invite_domains',
  requireEmail: 'require_email_verification',
  minPassword: 'min_password_length',
  idleMinutes: 'idle_timeout_minutes'
} as const;

export type SecurityField = keyof typeof SETTING_KEYS;

export const MIN_PASSWORD = { low: 12, high: 128, fallback: '12' };
export const IDLE_MINUTES = { low: 5, high: 43_200, fallback: '10080' };

function valueOf(rows: SettingRow[], key: string): string | null {
  return rows.find((row) => row.key === key)?.value ?? null;
}

/** A stored list setting: a JSON list of strings ("[]" by default). */
function listOf(text: string | null): string[] {
  try {
    const found: unknown = JSON.parse(text ?? '[]');
    return Array.isArray(found) ? found.filter((item): item is string => typeof item === 'string') : [];
  } catch {
    return [];
  }
}

export function securityDraftFrom(rows: SettingRow[], policy: Pick<Policy, 'required'>): ISecurityDraft {
  return {
    required: policy.required,
    domains: listOf(valueOf(rows, SETTING_KEYS.domains)),
    requireEmail: (valueOf(rows, SETTING_KEYS.requireEmail) ?? 'true').toLowerCase() === 'true',
    minPassword: valueOf(rows, SETTING_KEYS.minPassword) ?? MIN_PASSWORD.fallback,
    idleMinutes: valueOf(rows, SETTING_KEYS.idleMinutes) ?? IDLE_MINUTES.fallback
  };
}

// ── Save ────────────────────────────────────────────────────────────────────────────────────────

export interface ISecurityChanges {
  /** For PUT /workspace/settings. */
  settings: { key: string; value: string }[];
  /** For PUT /workspace/two-step-policy, when the switch moved. */
  required?: boolean;
}

/** Only what changed: one Save sends the settings, then the two-step policy (3.18). */
export function securityChanges(saved: ISecurityDraft, draft: ISecurityDraft): ISecurityChanges {
  const settings: ISecurityChanges['settings'] = [];
  if (JSON.stringify(saved.domains) !== JSON.stringify(draft.domains))
    settings.push({ key: SETTING_KEYS.domains, value: JSON.stringify(draft.domains) });
  if (saved.requireEmail !== draft.requireEmail)
    settings.push({ key: SETTING_KEYS.requireEmail, value: String(draft.requireEmail) });
  if (saved.minPassword.trim() !== draft.minPassword.trim())
    settings.push({ key: SETTING_KEYS.minPassword, value: draft.minPassword.trim() });
  if (saved.idleMinutes.trim() !== draft.idleMinutes.trim())
    settings.push({ key: SETTING_KEYS.idleMinutes, value: draft.idleMinutes.trim() });
  return saved.required !== draft.required ? { settings, required: draft.required } : { settings };
}

export function hasSecurityChanges(saved: ISecurityDraft, draft: ISecurityDraft): boolean {
  const changes = securityChanges(saved, draft);
  return changes.settings.length > 0 || changes.required !== undefined;
}

/** "Use a value from 5 to 43,200." (the server's own wording). */
function rangeProblem(text: string, { low, high }: { low: number; high: number }): string | undefined {
  if (!/^\d+$/.test(text.trim())) return 'Enter a whole number.';
  const number = Number(text.trim());
  if (number < low || number > high)
    return `Use a value from ${low.toLocaleString('en-US')} to ${high.toLocaleString('en-US')}.`;
  return undefined;
}

/** Field errors before anything is sent. */
export function securityProblems(draft: ISecurityDraft): Partial<Record<SecurityField, string>> {
  const found: Partial<Record<SecurityField, string>> = {};
  const min = rangeProblem(draft.minPassword, MIN_PASSWORD);
  const idle = rangeProblem(draft.idleMinutes, IDLE_MINUTES);
  if (min) found.minPassword = min;
  if (idle) found.idleMinutes = idle;
  return found;
}

/** The server's field errors (keyed by setting) as the page's fields. */
export function fieldsFromServer(fields: Record<string, string>): Partial<Record<SecurityField, string>> {
  const found: Partial<Record<SecurityField, string>> = {};
  for (const [field, key] of Object.entries(SETTING_KEYS) as [SecurityField, string][]) {
    if (fields[key]) found[field] = fields[key];
  }
  return found;
}

// ── Allowed invite domains ──────────────────────────────────────────────────────────────────────

export const MAX_DOMAINS = 50;
export const BAD_DOMAIN = "That doesn't look like a domain, such as acme-retail.com.";
export const DUPLICATE_DOMAIN = 'Each domain can be listed once.';
export const TOO_MANY_DOMAINS = `Use ${MAX_DOMAINS} domains at most.`;

/** Same rule as the server: labels of letters, digits and hyphens, dot-separated, ending in a top level. */
const DOMAIN_RE = /^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;

/** " @Acme-Retail.com " -> "acme-retail.com". */
export function cleanDomain(text: string): string {
  return text.trim().toLowerCase().replace(/^@+/, '').trim();
}

/** Why this domain can't be added to the list, or undefined when it can. */
export function domainProblem(domain: string, existing: string[]): string | undefined {
  if (!DOMAIN_RE.test(domain)) return BAD_DOMAIN;
  if (existing.includes(domain)) return DUPLICATE_DOMAIN;
  if (existing.length >= MAX_DOMAINS) return TOO_MANY_DOMAINS;
  return undefined;
}

/** "acme-retail.com, partner.com" for the textarea. */
export function domainsText(domains: string[]): string {
  return domains.join(', ');
}

/** The textarea back to a list: commas, spaces or new lines between; the first problem stops it. */
export function parseDomains(text: string): { domains: string[]; problem?: string } {
  const domains: string[] = [];
  for (const part of text.split(/[\s,;]+/)) {
    const domain = cleanDomain(part);
    if (!domain) continue;
    const problem = domainProblem(domain, domains);
    if (problem) return { domains, problem };
    domains.push(domain);
  }
  return { domains };
}
