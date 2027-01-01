/**
 * Run history rules without React (plan 02, 3.16 and 4.12): filters and their query string, the
 * table's formats, who may remove a row, and the column picker's stored choice.
 */
import { pageRange } from '../../shared/utils/paging';

export const PAGE_SIZE = 25;

export const STATUS_FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'success', label: 'Success' },
  { value: 'failed', label: 'Failed' },
  { value: 'running', label: 'Running' }
] as const;
export type StatusFilter = (typeof STATUS_FILTERS)[number]['value'];

export const TIMEFRAMES = [
  { value: '24h', label: 'Last 24 Hours' },
  { value: '7d', label: 'Last 7 Days' },
  { value: '30d', label: 'Last 30 Days' },
  { value: 'all', label: 'All Time' }
] as const;
export type Timeframe = (typeof TIMEFRAMES)[number]['value'];

export function isTimeframe(value: string): value is Timeframe {
  return TIMEFRAMES.some((item) => item.value === value);
}

export interface IHistoryFilters {
  page: number;
  search: string;
  status: StatusFilter;
  /** null = Everyone. */
  userId: number | null;
  timeframe: Timeframe;
}

/** The list's (and the export's) query parameters; "all" and "Everyone" send nothing. */
export function filterParams(filters: Omit<IHistoryFilters, 'page'>): Record<string, string> {
  const params: Record<string, string> = { timeframe: filters.timeframe };
  if (filters.status !== 'all') params.status = filters.status;
  if (filters.userId !== null) params.user_id = String(filters.userId);
  if (filters.search.trim()) params.search = filters.search.trim();
  return params;
}

/** Export CSV downloads the filtered list (docs). */
export function exportUrl(filters: Omit<IHistoryFilters, 'page'>): string {
  return `/api/v2/query-history/export?${new URLSearchParams(filterParams(filters)).toString()}`;
}

// ── Formats (4.12) ──────────────────────────────────────────────────────────────────────────────

function pad(value: number): string {
  return String(value).padStart(2, '0');
}

/** EXECUTED AT: the browser's time zone, "2026-12-21 21:34:20". */
export function formatExecutedAt(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

/** "95ms"; "-" when the run has no duration (refused runs). */
export function formatDurationCell(ms: number | null): string {
  return ms === null ? '-' : `${ms}ms`;
}

/** Avg Execution Time: whole ms, "105ms". */
export function formatAverage(ms: number): string {
  return `${Math.round(ms)}ms`;
}

/** Failure Rate: one decimal, "33.3%"; "0.0%" when none. */
export function formatRate(rate: number): string {
  return `${rate.toFixed(1)}%`;
}

/** The footer: "1-3 of 3 queries", numbers in bold. */
export function showingParts(page: number, total: number): { from: number; to: number; total: number } {
  return pageRange(page, PAGE_SIZE, total);
}

/** "RA" for "Rahul Aher"; the email's first letter when there is no name. */
export function initialsOf(name: string, email = ''): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return (email.charAt(0) || '?').toUpperCase();
  const letters = words.length === 1 ? words[0].charAt(0) : `${words[0].charAt(0)}${words[words.length - 1].charAt(0)}`;
  return letters.toUpperCase();
}

export type StatusKind = 'success' | 'failed' | 'running' | 'stopped';

/** The STATUS icon: failed and refused runs both show the red x, since neither returned rows. */
export function statusKind(status: string): StatusKind {
  if (status === 'success') return 'success';
  if (status === 'running') return 'running';
  if (status === 'stopped') return 'stopped';
  return 'failed';
}

/** Only failed or refused rows can be removed, by the person who ran them or a workspace admin (4.4). */
export function canDelete(
  row: { status: string; user_id: number | null },
  me: number,
  can: (permission: string) => boolean
): boolean {
  if (row.status !== 'failed' && row.status !== 'rejected') return false;
  return row.user_id === me || (can('query_history.read') && can('organization.manage'));
}

// ── Column picker (saved in localStorage) ───────────────────────────────────────────────────────

export const COLUMNS = [
  { key: 'status', label: 'Status' },
  { key: 'sql', label: 'SQL Query Preview' },
  { key: 'user', label: 'User' },
  { key: 'database', label: 'Source / Schema' },
  { key: 'duration', label: 'Duration' },
  { key: 'rows', label: 'Rows' },
  { key: 'executed', label: 'Executed At' },
  { key: 'actions', label: 'Actions' }
] as const;
export type ColumnKey = (typeof COLUMNS)[number]['key'];

/** SQL and Actions are always shown; the rest can be hidden. */
export const FIXED_COLUMNS: ReadonlySet<ColumnKey> = new Set<ColumnKey>(['sql', 'actions']);

export function columnsKey(organizationId: number, userId: number): string {
  return `queryhistory:columns:${organizationId}:${userId}`;
}

export function parseHidden(raw: string | null): ColumnKey[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    return COLUMNS.map((column) => column.key).filter((key) => value.includes(key) && !FIXED_COLUMNS.has(key));
  } catch {
    return [];
  }
}
