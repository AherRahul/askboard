/**
 * The Encryption keys tab's rules (plan 07, 3.16, 4.17 and 6.8), kept apart from the page so they can be tested:
 * the providers, the settings form's checks (the server's ranges), and the five status cards' values.
 */
import type { Schemas } from '../../shared/api/client';

export type Keys = Schemas['KeysOut'];

export const KEYS_QUERY = ['workspace', 'keys'];

/** While a rotation runs, the page re-reads GET /workspace/keys this often (6.8). */
export const POLL_MS = 2000;

export const UNAVAILABLE = 'Not available in this build';

/** The docs' providers; only Application Key works in our build, the rest are listed but can't be picked. */
export const PROVIDERS = [
  { value: 'application', label: 'Application Key', available: true },
  { value: 'aws_kms', label: 'AWS KMS', available: false },
  { value: 'gcp_kms', label: 'GCP KMS', available: false },
  { value: 'azure_key_vault', label: 'Azure Key Vault', available: false },
  { value: 'hashicorp_vault', label: 'HashiCorp Vault', available: false }
] as const;

export function providerOptions(): { value: string; label: string; disabled: boolean }[] {
  return PROVIDERS.map((provider) => ({
    value: provider.value,
    label: provider.available ? provider.label : `${provider.label} - ${UNAVAILABLE}`,
    disabled: !provider.available
  }));
}

// ── The settings form ───────────────────────────────────────────────────────────────────────────

export const ROTATION_DAYS = { min: 1, max: 3650 };
export const KEY_ID_MAX = 120;

export interface IKeysDraft {
  provider: string;
  /** As typed, so a half-typed number can be shown and checked. */
  rotation_days: string;
  key_id: string;
}

export const keysDraftFrom = (keys: Keys): IKeysDraft => ({
  provider: keys.provider,
  rotation_days: String(keys.rotation_days),
  key_id: keys.key_id
});

export function keysProblems(draft: IKeysDraft): Partial<Record<keyof IKeysDraft, string>> {
  const problems: Partial<Record<keyof IKeysDraft, string>> = {};
  const days = draft.rotation_days.trim();
  if (!/^\d+$/.test(days)) problems.rotation_days = 'Enter a whole number.';
  else if (Number(days) < ROTATION_DAYS.min || Number(days) > ROTATION_DAYS.max)
    problems.rotation_days = `Use a value from ${ROTATION_DAYS.min} to ${ROTATION_DAYS.max.toLocaleString('en-US')}.`;
  const keyId = draft.key_id.trim().length;
  if (keyId < 1 || keyId > KEY_ID_MAX) problems.key_id = `Use 1 to ${KEY_ID_MAX} characters.`;
  return problems;
}

/** What Save sends (PUT /workspace/keys): the changed fields only. */
export function keysChanges(
  saved: IKeysDraft,
  draft: IKeysDraft
): { provider?: string; rotation_days?: number; key_id?: string } {
  const changes: { provider?: string; rotation_days?: number; key_id?: string } = {};
  if (draft.provider !== saved.provider) changes.provider = draft.provider;
  if (Number(draft.rotation_days) !== Number(saved.rotation_days)) changes.rotation_days = Number(draft.rotation_days);
  if (draft.key_id.trim() !== saved.key_id) changes.key_id = draft.key_id.trim();
  return changes;
}

// ── The status cards ────────────────────────────────────────────────────────────────────────────

export type Tone = 'plain' | 'good' | 'warn' | 'bad';

/** "Status": healthy, rotation due (past the next rotation date), or needs attention (a secret no key opens). */
export function statusCard(status: string): { value: string; tone: Tone } {
  if (status === 'healthy') return { value: 'Healthy', tone: 'plain' };
  if (status === 'rotation_due') return { value: 'Rotation due', tone: 'warn' };
  return { value: 'Needs attention', tone: 'bad' };
}

export const masterKeyCard = (configured: boolean): { value: string; tone: Tone } =>
  configured ? { value: 'Configured', tone: 'plain' } : { value: 'Missing', tone: 'bad' };

const whenFormat = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit'
});

/** "Last Rotation" and "Next Rotation": the browser's date and time, "-" before the first rotation. */
export const formatWhen = (iso: string | null | undefined): string => (iso ? whenFormat.format(new Date(iso)) : '-');

/** The toast once a rotation the person started has finished. */
export function rotatedMessage(connections: number): string {
  return `Key rotated. ${connections} ${connections === 1 ? 'connection' : 'connections'} re-encrypted.`;
}

export const ROTATION_FAILED = 'The key rotation failed. Connections keep working with the current key; try again.';
