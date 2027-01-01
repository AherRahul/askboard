/**
 * The share dialog's rules, kept out of the components so they can be tested (plan 06, 3.3 to 3.9 and 4.3
 * to 4.5): expiry choices, the chips and "Opened ..." line on a card, which filter values can be locked,
 * the per-viewer warnings and code samples, and which form field a server error belongs to.
 */
import { ApiError } from '../../shared/api/client';
import type { DashboardFilter, PublicDashboard } from '../dashboards/dashboards-api';
import type { ShareLink, ViewerColumn } from './sharing-api';

export type LinkKind = 'public' | 'embed';
export type FiltersMode = 'editable' | 'locked' | 'fixed';
export type ExpiresIn = '5h' | '1d' | '5d' | '10d' | '1m' | 'never';

// ── Expiry (3.4) ────────────────────────────────────────────────────────────────────────────────

interface IExpiryChoice {
  value: ExpiresIn;
  label: string;
  /** How long it lasts, in days (null: never ends). */
  days: number | null;
}

export const EXPIRY_CHOICES: IExpiryChoice[] = [
  { value: '5h', label: 'In 5 hours', days: 5 / 24 },
  { value: '1d', label: 'In 1 day', days: 1 },
  { value: '5d', label: 'In 5 days', days: 5 },
  { value: '10d', label: 'In 10 days', days: 10 },
  { value: '1m', label: 'In 1 month', days: 31 },
  { value: 'never', label: 'Never', days: null }
];

/** The choices the workspace allows: none longer than its cap (the server refuses those too). */
export function expiryChoices(maxDays: number): IExpiryChoice[] {
  return EXPIRY_CHOICES.filter((choice) => choice.days === null || choice.days <= maxDays);
}

// ── Dates and counts on a card (3.5, 3.9) ───────────────────────────────────────────────────────

const WHEN = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit'
});

/** "Dec 28, 2026, 10:57 AM" in the viewer's time zone. */
export function formatWhen(iso: string): string {
  return WHEN.format(new Date(iso));
}

/** "Opened 0 times", "Opened once · last Nov 28, 2026, 10:57 AM", "Opened 12 times · last ...". */
export function opensLine(link: Pick<ShareLink, 'open_count' | 'last_opened_at'>): string {
  const count = link.open_count;
  const last = link.last_opened_at ? ` · last ${formatWhen(link.last_opened_at)}` : '';
  if (count === 0) return 'Opened 0 times';
  return `${count === 1 ? 'Opened once' : `Opened ${count.toLocaleString('en-US')} times`}${last}`;
}

export type ChipTone = 'plain' | 'off' | 'muted';

export interface IChip {
  label: string;
  tone: ChipTone;
}

/** The chips under a link's or embed's name, in the order of the plan's card tables. */
export function chipsOf(link: ShareLink): IChip[] {
  const chips: IChip[] = [];
  const plain = (label: string): void => void chips.push({ label, tone: 'plain' });
  if (link.kind === 'embed') {
    link.trusted_origins.forEach(plain);
  } else if (link.role) {
    plain(link.role.name);
  }
  if (link.kind === 'public' && link.has_password) plain('Password');
  plain(link.expires_at ? `Expires ${formatWhen(link.expires_at)}` : 'Never expires');
  if (link.kind === 'public' && link.allow_download) plain('PDF download');
  if (link.filters_mode === 'locked') plain('Filters locked');
  if (link.filters_mode === 'fixed') plain('Filters fixed');
  if (link.viewer_rows.enabled && link.viewer_rows.columns?.length) {
    plain(`Rows by ${link.viewer_rows.columns.join(', ')}`);
  }
  if (link.status === 'off') chips.push({ label: 'Off', tone: 'off' });
  if (link.status === 'expired') chips.push({ label: 'Expired', tone: 'muted' });
  return chips;
}

export function defaultName(kind: LinkKind): string {
  return kind === 'public' ? 'Public link' : 'Embed';
}

// ── Locked filters (3.4) ────────────────────────────────────────────────────────────────────────

function isSet(value: unknown): boolean {
  if (value === null || value === undefined || value === '') return false;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === 'object') return Object.keys(value).length > 0;
  return true;
}

/** The filter values someone has set on the dashboard: what "Lock the filters I've set" keeps. */
export function setFilterValues(filters: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => isSet(value)));
}

// ── Per-viewer rows (3.8) ───────────────────────────────────────────────────────────────────────

/** "3 charts don't have store_id: A, B, C. They show nothing in this embed." (null when all have it) */
export function missingWarning(column: ViewerColumn | undefined): string | null {
  if (!column || column.missing.length === 0) return null;
  const count = column.missing.length;
  const charts = column.missing.join(', ');
  return count === 1
    ? `1 chart doesn't have ${column.name}: ${charts}. It shows nothing in this embed.`
    : `${count} charts don't have ${column.name}: ${charts}. They show nothing in this embed.`;
}

export const ROLE_RULES_WARNING =
  'This role has its own row rules, and they stay in force. Choose a role that can see the rows of every viewer.';

function camel(column: string): string {
  return column.replace(/[_-]+([a-z0-9])/gi, (_, next: string) => next.toUpperCase());
}

export type SampleLanguage = 'node' | 'python' | 'php';

export const SAMPLE_LANGUAGES: { value: SampleLanguage; label: string }[] = [
  { value: 'node', label: 'Node.js' },
  { value: 'python', label: 'Python' },
  { value: 'php', label: 'PHP' }
];

/** The server-side code that signs a viewer token, with the embed's columns filled in. */
export function codeSample(language: SampleLanguage, columns: string[]): string {
  const names = columns.length ? columns : ['store_id'];
  if (language === 'node') {
    const rows = names.map((name) => `${name}: user.${camel(name)}`).join(', ');
    return [
      'const jwt = require("jsonwebtoken");',
      '',
      '// On your server, for the signed-in user of your page:',
      'const viewerToken = jwt.sign(',
      `  { rows: { ${rows} } },`,
      '  process.env.DATAVIZ_EMBED_SECRET,',
      '  { algorithm: "HS256", expiresIn: "1h" }',
      ');'
    ].join('\n');
  }
  if (language === 'python') {
    const rows = names.map((name) => `"${name}": user.${name}`).join(', ');
    return [
      'import os, time',
      'import jwt  # PyJWT',
      '',
      '# On your server, for the signed-in user of your page:',
      'viewer_token = jwt.encode(',
      `    {"rows": {${rows}}, "exp": int(time.time()) + 3600},`,
      '    os.environ["DATAVIZ_EMBED_SECRET"],',
      '    algorithm="HS256",',
      ')'
    ].join('\n');
  }
  const rows = names.map((name) => `'${name}' => $user->${name}`).join(', ');
  return [
    'use Firebase\\JWT\\JWT; // composer require firebase/php-jwt',
    '',
    '// On your server, for the signed-in user of your page:',
    '$viewerToken = JWT::encode(',
    `    ['rows' => [${rows}], 'exp' => time() + 3600],`,
    "    getenv('DATAVIZ_EMBED_SECRET'),",
    "    'HS256'",
    ');'
  ].join('\n');
}

/** The iframe with the viewer token after `#`, so it never reaches a server log. */
export function viewerIframe(url: string): string {
  return `<iframe src="${url}#viewer=VIEWER_TOKEN" title="Board" width="100%" height="640" style="border:0" loading="lazy" allow="fullscreen"></iframe>`;
}

/** The host page's answer when the embed asks for a new token (4.4). */
export function renewalSample(url: string): string {
  const origin = new URL(url).origin;
  return [
    '// The embed asks for a new token a minute before the old one runs out.',
    'window.addEventListener("message", async (event) => {',
    `  if (event.origin !== "${origin}") return;`,
    '  if (event.data && event.data.type === "dataviz:viewer-expiring") {',
    '    const token = await fetch("/your/viewer-token").then((reply) => reply.text());',
    '    event.source.postMessage({ type: "dataviz:viewer", token }, event.origin);',
    '  }',
    '});'
  ].join('\n');
}

// ── The public page's filters (3.10, 4.3) ─────────────────────────────────────────────────────────

/**
 * The filters as visitors may use them. Locked and fixed links lock every filter (a locked link at the
 * creator's values); a viewer token's `filters` lock theirs; a fixed embed keeps what its host page put in
 * the address (`?f=`).
 */
export function visitorFilters(
  data: PublicDashboard,
  embed: boolean,
  fromAddress: Record<string, unknown>
): DashboardFilter[] {
  const fixed = data.fixed_values ?? {};
  const allFixed = data.filters_mode !== 'editable';
  return data.filters.map((filter) => {
    const pinned = filter.key in fixed;
    if (!allFixed && !pinned) return filter;
    const hostValue = embed && data.filters_mode === 'fixed' ? fromAddress[filter.key] : undefined;
    const value = pinned ? fixed[filter.key] : hostValue !== undefined ? hostValue : filter.default;
    return { ...filter, locked: true, default: value };
  });
}

// ── The public page's states (3.10, 3.11) ───────────────────────────────────────────────────────

const ASK_AGAIN = 'Ask the person who shared it for a new one.';

/** The state for a refused page call. */
export function stateOf(error: unknown): { heading: string; body?: string } {
  if (error instanceof ApiError) {
    if (error.code === 'link_expired') return { heading: 'This link has expired', body: ASK_AGAIN };
    if (error.code === 'link_not_found') return { heading: 'This link no longer works', body: ASK_AGAIN };
    // The embed's viewer sign-in: the server's own sentences (missing, refused, ran out).
    if (error.code.startsWith('viewer_token')) return { heading: error.message };
    if (error.status === 429) return { heading: 'Too many requests', body: error.message };
  }
  return { heading: 'This board couldn’t load', body: 'Try again in a moment.' };
}

// ── Server errors on the form ───────────────────────────────────────────────────────────────────

export type FormField = 'sites' | 'name' | 'role' | 'filters' | 'password' | 'expires' | 'viewer' | 'form';

const FIELD_OF: Record<string, FormField> = {
  origin_invalid: 'sites',
  origins_required: 'sites',
  role_not_found: 'role',
  role_cannot_open: 'role',
  filters_mode_invalid: 'filters',
  filters_not_set: 'filters',
  password_too_short: 'password',
  expiry_invalid: 'expires',
  expiry_too_long: 'expires',
  viewer_columns_required: 'viewer',
  viewer_column_unknown: 'viewer'
};

/** Which field a refused save points at, and its message. */
export function fieldError(error: unknown): { field: FormField; message: string } {
  if (error instanceof ApiError) return { field: FIELD_OF[error.code] ?? 'form', message: error.message };
  return { field: 'form', message: error instanceof Error ? error.message : String(error) };
}
