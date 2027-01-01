/**
 * The Audit trail tab's rules (plan 07, 3.14, 4.10 and 6.7), kept apart from the page so they can be tested: the
 * filters as query parameters, the date presets (the browser's own days, sent as UTC), and how an entry is shown.
 */
import type { Schemas } from '../../shared/api/client';

export type AuditEvent = Schemas['AuditEventOut'];
export type AuditFacets = Schemas['AuditFacetsOut'];

export const PAGE_SIZE = 25;
export const AUDIT_KEY = ['audit'];

// ── Filters ─────────────────────────────────────────────────────────────────────────────────────

export type DatePreset = 'all' | 'today' | '7d' | '30d' | '90d' | 'custom';

export const DATE_PRESETS: { value: Exclude<DatePreset, 'custom'>; label: string }[] = [
  { value: 'all', label: 'All dates' },
  { value: 'today', label: 'Today' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: '90d', label: 'Last 90 days' }
];

export interface IDateFilter {
  preset: DatePreset;
  /** "Custom range": the first and last day, as the date inputs give them (YYYY-MM-DD, the browser's days). */
  start?: string;
  end?: string;
}

export interface IAuditFilters {
  /** The applied search text (Search or Enter applies it; the selects apply at once). */
  q: string;
  action: string | null;
  entityType: string | null;
  actorUserId: number | null;
  dates: IDateFilter;
}

export const NO_FILTERS: IAuditFilters = {
  q: '',
  action: null,
  entityType: null,
  actorUserId: null,
  dates: { preset: 'all' }
};

const DAY_MS = 86_400_000;

/** A YYYY-MM-DD from a date input as the browser's midnight that day. */
function localMidnight(day: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (!match) return null;
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

/**
 * The date filter as the API's `from` and `to` (UTC instants; `to` is not included). "Today" starts at the
 * browser's midnight; "Last 7 days" is the last 7 times 24 hours; a custom range runs from its first day's midnight
 * to the midnight after its last day.
 */
export function dateRange(dates: IDateFilter, now: Date = new Date()): { from?: string; to?: string } {
  switch (dates.preset) {
    case 'today':
      return { from: new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString() };
    case '7d':
    case '30d':
    case '90d':
      return { from: new Date(now.getTime() - parseInt(dates.preset, 10) * DAY_MS).toISOString() };
    case 'custom': {
      const start = dates.start ? localMidnight(dates.start) : null;
      const last = dates.end ? localMidnight(dates.end) : null;
      const end = last ? new Date(last.getFullYear(), last.getMonth(), last.getDate() + 1) : null;
      return { ...(start ? { from: start.toISOString() } : {}), ...(end ? { to: end.toISOString() } : {}) };
    }
    default:
      return {};
  }
}

/** A custom range the API will take: at least one day given, and the last day not before the first. */
export function customRangeProblem(start?: string, end?: string): string | undefined {
  if (!start && !end) return 'Pick a first day, a last day, or both.';
  if (start && end && end < start) return 'Pick a last day on or after the first.';
  return undefined;
}

const dayFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

/** The Dates button's text. */
export function dateLabel(dates: IDateFilter): string {
  if (dates.preset !== 'custom') return DATE_PRESETS.find((p) => p.value === dates.preset)?.label ?? 'All dates';
  const show = (day?: string): string => {
    const date = day ? localMidnight(day) : null;
    return date ? dayFormat.format(date) : '...';
  };
  return `${show(dates.start)} - ${show(dates.end)}`;
}

/** The filters as GET /audit/events (and its export) query parameters; empty ones are left out. */
export function auditParams(filters: IAuditFilters, now: Date = new Date()): Record<string, string> {
  const params: Record<string, string> = {};
  if (filters.q.trim()) params.q = filters.q.trim();
  if (filters.action) params.action = filters.action;
  if (filters.entityType) params.entity_type = filters.entityType;
  if (filters.actorUserId !== null) params.actor_user_id = String(filters.actorUserId);
  return { ...params, ...dateRange(filters.dates, now) };
}

/** The CSV download's address: the same filters (3.14.1). */
export function exportUrl(filters: IAuditFilters, now: Date = new Date()): string {
  const query = new URLSearchParams(auditParams(filters, now)).toString();
  return `/api/v2/audit/events/export${query ? `?${query}` : ''}`;
}

// ── The selects ─────────────────────────────────────────────────────────────────────────────────

/** Entity types whose feature has its own name in the app (a dashboard is a board, and so on). */
const ENTITY_NAMES: Record<string, string> = {
  dashboard: 'Boards',
  connection: 'Sources',
  workflow: 'Automations',
  alert: 'Alerts & digests',
  saved_query: 'Query library',
  security_policy: 'Access rules',
  audit_log: 'Audit trail',
  data_context_table: 'Data glossary'
};

/** "workspace_settings" as "Workspace settings", "dashboard" as "Boards": the Entity select's names. */
export function entityTypeLabel(entityType: string): string {
  if (ENTITY_NAMES[entityType]) return ENTITY_NAMES[entityType];
  const words = entityType.replace(/[_.]+/g, ' ').trim();
  const plural = /s$/i.test(words) ? words : `${words}s`;
  return plural.charAt(0).toUpperCase() + plural.slice(1);
}

export function actorOptionLabel(actor: AuditFacets['actors'][number]): string {
  return actor.email || actor.name || `Person ${actor.id}`;
}

// ── An entry ────────────────────────────────────────────────────────────────────────────────────

const timeFormat = new Intl.DateTimeFormat(undefined, {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit'
});

/** TIME: the browser's locale and time zone (the log is stored in UTC). */
export const formatTime = (iso: string): string => timeFormat.format(new Date(iso));

/** ACTOR: the email; AI and system actors say so (4.10). */
export function actorLabel(event: Pick<AuditEvent, 'actor_type' | 'actor_email' | 'actor_name'>): string {
  const who = event.actor_email || event.actor_name;
  if (event.actor_type === 'ai') return who ? `Ask AI for ${who}` : 'Ask AI';
  if (event.actor_type === 'system') return 'System';
  if (event.actor_type === 'support') return 'Askboard support';
  return who || 'Unknown';
}

/** ENTITY: "dashboard#16", or just the type when the entry names no row. */
export const entityLabel = (event: Pick<AuditEvent, 'entity_type' | 'entity_id'>): string =>
  event.entity_id ? `${event.entity_type}#${event.entity_id}` : event.entity_type;

/** "3 of 3 events": the rows on this page, of the total. */
export function showingText(rows: number, total: number): string {
  return `${rows.toLocaleString()} of ${total.toLocaleString()} ${total === 1 ? 'event' : 'events'}`;
}

// ── The drawer's Before and After ───────────────────────────────────────────────────────────────

type Snapshot = Record<string, unknown> | null | undefined;

/** The top-level keys whose values differ between before and after (a create or a delete changes every key). */
export function changedKeys(before: Snapshot, after: Snapshot): Set<string> {
  const keys = new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})]);
  const changed = new Set<string>();
  keys.forEach((key) => {
    if (JSON.stringify(before?.[key]) !== JSON.stringify(after?.[key])) changed.add(key);
  });
  return changed;
}

export interface IJsonLine {
  key: string;
  /** `"key": value` pretty-printed (nested values indented under it). */
  text: string;
  changed: boolean;
}

/** A snapshot as one block per top-level key, so the drawer can highlight the keys that changed. */
export function jsonLines(snapshot: Snapshot, changed: Set<string>): IJsonLine[] {
  if (!snapshot) return [];
  return Object.entries(snapshot).map(([key, value]) => ({
    key,
    text: `${JSON.stringify(key)}: ${JSON.stringify(value, null, 2) ?? 'null'}`,
    changed: changed.has(key)
  }));
}
