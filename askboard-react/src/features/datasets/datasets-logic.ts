/**
 * Datasets rules without React (plan 03, sections 3 and 4): the list's address and labels, the status
 * badge, freshness options, the Source and Settings draft and the PATCH it turns into, and the texts of
 * the sync and breaking-change messages.
 */
import { pageRange } from '../../shared/utils/paging';
import { timeAgo } from '../databases/databases-logic';
import type { Dataset, DatasetColumn, DatasetItem, DatasetPatch, Dependencies, SyncReport } from './datasets-api';

// ── The list's address (3.1, 3.3) ───────────────────────────────────────────────────────────────

export const PAGE_SIZE = 10;

export const FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'physical', label: 'Physical' },
  { value: 'virtual', label: 'Virtual' },
  { value: 'imported', label: 'Imported' }
] as const;
export type Filter = (typeof FILTERS)[number]['value'];

/** The sort choices; "Last modified" comes first and is the default. */
export const SORTS = [
  { value: '-updated_at', label: 'Last modified' },
  { value: '-created_at', label: 'Recently created' },
  { value: 'name', label: 'Name (A-Z)' },
  { value: '-name', label: 'Name (Z-A)' },
  { value: '-charts_count', label: 'Most used' }
] as const;
export type Sort = (typeof SORTS)[number]['value'];

export type View = 'grid' | 'list';

export interface IListFilters {
  page: number;
  q: string;
  sort: Sort;
  filter: Filter;
}

export interface IListState extends IListFilters {
  view: View | null;
}

export function isFilter(value: string | null): value is Filter {
  return FILTERS.some((item) => item.value === value);
}

export function isSort(value: string | null): value is Sort {
  return SORTS.some((item) => item.value === value);
}

/** `?filter=physical&q=sal&sort=name&view=list&page=2`; anything unknown falls back to the default. */
export function listStateFrom(params: URLSearchParams): IListState {
  const filter = params.get('filter');
  const sort = params.get('sort');
  const view = params.get('view');
  const page = Number(params.get('page'));
  return {
    filter: isFilter(filter) ? filter : 'all',
    sort: isSort(sort) ? sort : '-updated_at',
    q: params.get('q') ?? '',
    view: view === 'list' || view === 'grid' ? view : null,
    page: Number.isInteger(page) && page > 1 ? page : 1
  };
}

/** The inverse of listStateFrom, leaving defaults out so a plain list keeps a plain address. */
export function paramsFrom(state: IListState): URLSearchParams {
  const params = new URLSearchParams();
  if (state.filter !== 'all') params.set('filter', state.filter);
  if (state.q) params.set('q', state.q);
  if (state.sort !== '-updated_at') params.set('sort', state.sort);
  if (state.view) params.set('view', state.view);
  if (state.page > 1) params.set('page', String(state.page));
  return params;
}

/** "1-1 of 1 datasets" (the noun stays plural). */
export function showingText(page: number, total: number, pageSize = PAGE_SIZE): string {
  const range = pageRange(page, pageSize, total);
  return `${range.from}-${range.to} of ${range.total} datasets`;
}

// ── Labels on cards, rows and the page header (3.4, 3.14) ───────────────────────────────────────

type Source = Pick<DatasetItem, 'source_type' | 'schema_name' | 'table_name'>;

export type Kind = 'table' | 'sql' | 'python';

export function kindOf(dataset: Pick<DatasetItem, 'source_type'>): Kind {
  return dataset.source_type === 'table' ? 'table' : dataset.source_type === 'python' ? 'python' : 'sql';
}

/** "Orders.Orders", "Virtual view (SQL)" or "Python editor". */
export function sourceText(dataset: Source): string {
  if (dataset.source_type === 'sql') return 'Virtual view (SQL)';
  if (dataset.source_type === 'python') return 'Python editor';
  return dataset.schema_name ? `${dataset.schema_name}.${dataset.table_name ?? ''}` : (dataset.table_name ?? '');
}

export function modeText(mode: string): string {
  return mode === 'import' ? 'Import query' : 'Direct query';
}

/** Direct query reads live; an import shows its row count, or "-" before the first one. */
export function rowsText(
  dataset: Pick<DatasetItem, 'query_mode' | 'imported_at' | 'imported_row_count'>,
  locale?: string
): string {
  if (dataset.query_mode !== 'import') return 'Live';
  return dataset.imported_at ? dataset.imported_row_count.toLocaleString(locale) : '-';
}

/** "1 chart", "8 charts" (singular on the card, unlike the Used by tab), "Not used". */
export function usedByText(charts: number): string {
  if (charts === 0) return 'Not used';
  return `${charts} chart${charts === 1 ? '' : 's'}`;
}

/** The card footer: "Freshness: Always fresh", or for an import "Imported 2h ago". */
export function footerText(
  dataset: Pick<DatasetItem, 'query_mode' | 'imported_at' | 'freshness'>,
  now: number,
  locale?: string,
  timeZone?: string
): string {
  if (dataset.query_mode === 'import') {
    return dataset.imported_at ? `Imported ${timeAgo(dataset.imported_at, now, locale, timeZone)}` : 'Not imported yet';
  }
  return `Freshness: ${dataset.freshness.label}`;
}

// ── Status badge (3.4.1) ────────────────────────────────────────────────────────────────────────

export type Status = 'synced' | 'importing' | 'failed' | 'changed' | 'no_connection';

export const STATUS_LABELS: Record<Status, string> = {
  synced: 'Synced',
  importing: 'Importing',
  failed: 'Import failed',
  changed: 'Schema changed',
  no_connection: 'No connection'
};

export function isImporting(dataset: Pick<DatasetItem, 'import_status'>): boolean {
  return dataset.import_status === 'queued' || dataset.import_status === 'running';
}

export function statusOf(
  dataset: Pick<DatasetItem, 'connection_id' | 'source_type' | 'import_status' | 'import_schema_drift'>
): Status {
  if (dataset.connection_id === null && dataset.source_type !== 'python') return 'no_connection';
  if (isImporting(dataset)) return 'importing';
  if (dataset.import_status === 'failed') return 'failed';
  if (dataset.import_schema_drift.length > 0) return 'changed';
  return 'synced';
}

// ── Freshness (3.21, 4.11) ──────────────────────────────────────────────────────────────────────

export const INHERIT = 'inherit';

const FRESHNESS_CHOICES = [
  { seconds: 60, label: 'Real-time', help: 'Answers are reused for up to 1 minute.' },
  {
    seconds: 300,
    label: 'Standard (5 minutes)',
    help: 'Answers are reused for up to 5 minutes. Best for most boards.'
  },
  { seconds: 3600, label: 'Hourly', help: 'Answers are reused for up to an hour.' },
  { seconds: 86_400, label: 'Daily', help: 'Answers are reused for up to a day.' },
  { seconds: 0, label: 'Always fresh', help: 'Runs every time. Slowest.' }
];

/** The workspace default's name inside the Inherit option: "Standard (5 min)". */
export function workspaceFreshnessLabel(seconds: number): string {
  const known: Record<number, string> = {
    0: 'Always fresh',
    60: 'Real-time',
    300: 'Standard (5 min)',
    3600: 'Hourly',
    86_400: 'Daily'
  };
  return known[seconds] ?? secondsLabel(seconds);
}

function secondsLabel(seconds: number): string {
  if (seconds % 3600 === 0) return `Every ${seconds / 3600} hours`;
  if (seconds % 60 === 0) return `${seconds / 60} min`;
  return `${seconds} s`;
}

/** The select's options; a stored value the list doesn't know (set through the API) gets its own. */
export function freshnessOptions(workspaceSeconds: number, current: string): { value: string; label: string }[] {
  const options = [
    { value: INHERIT, label: `Inherit · workspace default: ${workspaceFreshnessLabel(workspaceSeconds)}` },
    ...FRESHNESS_CHOICES.map((choice) => ({ value: String(choice.seconds), label: choice.label }))
  ];
  if (!options.some((option) => option.value === current)) {
    options.push({ value: current, label: secondsLabel(Number(current)) });
  }
  return options;
}

export function freshnessHelp(value: string): string {
  if (value === INHERIT) return 'Uses the setting above it: chart → dataset → workspace.';
  return FRESHNESS_CHOICES.find((choice) => String(choice.seconds) === value)?.help ?? '';
}

export function freshnessValue(cacheTimeout: number | null): string {
  return cacheTimeout === null ? INHERIT : String(cacheTimeout);
}

export function cacheTimeoutOf(value: string): number | null {
  return value === INHERIT ? null : Number(value);
}

// ── Refresh schedules (3.10, 3.15) ──────────────────────────────────────────────────────────────

export const REFRESH_OPTIONS = [
  { value: 'manual', label: 'Manual' },
  { value: 'hourly', label: 'Hourly' },
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' }
] as const;
export type Refresh = (typeof REFRESH_OPTIONS)[number]['value'];

export function isRefresh(value: string | null | undefined): value is Refresh {
  return REFRESH_OPTIONS.some((option) => option.value === value);
}

/** Weekly runs on `every` = 1 (Monday) to 7 (Sunday). */
export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].map(
  (label, index) => ({ value: String(index + 1), label })
);

export const TIMES = Array.from({ length: 48 }, (_, index) => {
  const value = `${String(Math.floor(index / 2)).padStart(2, '0')}:${index % 2 ? '30' : '00'}`;
  return { value, label: value };
});

// ── Settings (3.21) ─────────────────────────────────────────────────────────────────────────────

export const CERTIFICATIONS = [
  { value: 'draft', label: 'Draft' },
  { value: 'certified', label: 'Certified' },
  { value: 'experimental', label: 'Experimental' },
  { value: 'deprecated', label: 'Deprecated' }
] as const;

/** "Sales, revenue,, sales" -> ["sales", "revenue"]: trimmed, lowercased, unique, at most 20. */
export function tagsFrom(text: string): string[] {
  const tags: string[] = [];
  for (const part of text.split(',')) {
    const tag = part.trim().toLowerCase();
    if (tag && !tags.includes(tag)) tags.push(tag);
  }
  return tags.slice(0, 20);
}

export function isHttpUrl(text: string): boolean {
  try {
    const url = new URL(text);
    return url.protocol === 'http:' || url.protocol === 'https:';
  } catch {
    return false;
  }
}

// ── The Source and Settings draft (3.15, 3.16, 3.21) ────────────────────────────────────────────

/** What the two tabs edit, as the inputs hold it (numbers as typed text). */
export interface IDraft {
  sql_text: string;
  query_mode: 'direct_query' | 'import';
  refresh_schedule: Refresh;
  schedule_time: string;
  schedule_day: string;
  import_incremental_key: string;
  import_key_columns: string[];
  import_partition_column: string;
  description: string;
  business_owner: string;
  documentation_url: string;
  tags: string;
  certification: string;
  preview_row_limit: string;
  chart_row_limit: string;
  query_timeout_seconds: string;
  freshness: string;
  autocomplete_filters: boolean;
  autocomplete_query_predicate: string;
}

function text(value: unknown): string {
  return typeof value === 'string' ? value : typeof value === 'number' ? String(value) : '';
}

export function draftFrom(dataset: Dataset): IDraft {
  const extra = dataset.extra_json;
  const tags = Array.isArray(extra.tags) ? (extra.tags as unknown[]).map(String) : [];
  return {
    sql_text: dataset.sql_text ?? '',
    query_mode: dataset.query_mode === 'import' ? 'import' : 'direct_query',
    refresh_schedule: isRefresh(dataset.refresh_schedule) ? dataset.refresh_schedule : 'manual',
    schedule_time: dataset.schedule.time ?? '02:00',
    schedule_day: String(dataset.schedule.every ?? 1),
    import_incremental_key: dataset.import_incremental_key ?? '',
    import_key_columns: dataset.import_key_columns ?? [],
    import_partition_column: dataset.import_partition_column ?? '',
    description: dataset.description ?? '',
    business_owner: text(extra.business_owner),
    documentation_url: text(extra.documentation_url),
    tags: tags.join(', '),
    certification: text(extra.certification) || 'draft',
    preview_row_limit: text(extra.preview_row_limit),
    chart_row_limit: text(extra.chart_row_limit),
    query_timeout_seconds: text(extra.query_timeout_seconds),
    freshness: freshnessValue(dataset.cache_timeout),
    autocomplete_filters: dataset.autocomplete_filters,
    autocomplete_query_predicate: dataset.autocomplete_query_predicate ?? ''
  };
}

function sameList(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((item, index) => item === b[index]);
}

export function isDirty(saved: IDraft, draft: IDraft): boolean {
  return (Object.keys(saved) as (keyof IDraft)[]).some((key) => {
    const before = saved[key];
    const after = draft[key];
    return Array.isArray(before) && Array.isArray(after) ? !sameList(before, after) : before !== after;
  });
}

const LIMITS: Record<'preview_row_limit' | 'chart_row_limit' | 'query_timeout_seconds', [number, number]> = {
  preview_row_limit: [1, 1000],
  chart_row_limit: [1, 1_000_000],
  query_timeout_seconds: [1, 3600]
};

/** Errors the browser can see before sending, keyed like the server's field errors. */
export function draftErrors(draft: IDraft): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const [key, [low, high]] of Object.entries(LIMITS)) {
    const value = draft[key as keyof typeof LIMITS].trim();
    if (value === '') continue;
    const number = Number(value);
    if (!Number.isInteger(number) || number < low || number > high) {
      errors[`extra_json.${key}`] = `Enter a whole number from ${low.toLocaleString()} to ${high.toLocaleString()}.`;
    }
  }
  const url = draft.documentation_url.trim();
  if (url && !isHttpUrl(url)) errors['extra_json.documentation_url'] = 'Enter a full link starting with https://';
  if (draft.import_key_columns.length > 0 && !draft.import_incremental_key) {
    errors.import_key_columns = 'Pick an incremental key first.';
  }
  return errors;
}

/** Only what changed, in the PATCH's shape (6.5). `extra_json` merges on the server. */
export function patchFrom(saved: IDraft, draft: IDraft): DatasetPatch {
  const patch: DatasetPatch = { confirm_breaking: false };
  if (draft.sql_text !== saved.sql_text) patch.sql_text = draft.sql_text;
  if (draft.query_mode !== saved.query_mode) patch.query_mode = draft.query_mode;
  if (draft.description !== saved.description) patch.description = draft.description.trim() || null;
  if (draft.freshness !== saved.freshness) patch.cache_timeout = cacheTimeoutOf(draft.freshness);
  if (draft.autocomplete_filters !== saved.autocomplete_filters)
    patch.autocomplete_filters = draft.autocomplete_filters;
  if (draft.autocomplete_query_predicate !== saved.autocomplete_query_predicate) {
    patch.autocomplete_query_predicate = draft.autocomplete_query_predicate.trim() || null;
  }

  if (
    draft.refresh_schedule !== saved.refresh_schedule ||
    draft.schedule_time !== saved.schedule_time ||
    draft.schedule_day !== saved.schedule_day
  ) {
    patch.refresh_schedule = draft.refresh_schedule;
    patch.schedule = {
      type: draft.refresh_schedule,
      time: draft.refresh_schedule === 'daily' || draft.refresh_schedule === 'weekly' ? draft.schedule_time : null,
      every: draft.refresh_schedule === 'weekly' ? Number(draft.schedule_day) : null
    };
  }
  if (draft.import_incremental_key !== saved.import_incremental_key) {
    patch.import_incremental_key = draft.import_incremental_key || null;
  }
  if (!sameList(draft.import_key_columns, saved.import_key_columns)) {
    patch.import_key_columns = draft.import_key_columns.length ? draft.import_key_columns : null;
  }
  if (draft.import_partition_column !== saved.import_partition_column) {
    patch.import_partition_column = draft.import_partition_column || null;
  }

  const extra: Record<string, unknown> = {};
  if (draft.business_owner !== saved.business_owner) extra.business_owner = draft.business_owner.trim() || null;
  if (draft.documentation_url !== saved.documentation_url) {
    extra.documentation_url = draft.documentation_url.trim() || null;
  }
  if (draft.tags !== saved.tags) extra.tags = tagsFrom(draft.tags);
  if (draft.certification !== saved.certification) extra.certification = draft.certification;
  for (const key of Object.keys(LIMITS) as (keyof typeof LIMITS)[]) {
    if (draft[key] !== saved[key]) extra[key] = draft[key].trim() === '' ? null : Number(draft[key]);
  }
  if (Object.keys(extra).length > 0) patch.extra_json = extra;
  return patch;
}

/** Fields that live on the Source tab: an error on one of them sends the person there. */
export const SOURCE_FIELDS = [
  'sql_text',
  'query_mode',
  'refresh_schedule',
  'schedule',
  'import_incremental_key',
  'import_key_columns',
  'import_partition_column'
];

// ── Columns (3.17, 3.18) ────────────────────────────────────────────────────────────────────────

/** A calculated column's name from its Name, as the server makes it: "Gross margin" -> gross_margin. */
export function columnNameFrom(label: string): string {
  const name = label
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
  return /^[0-9]/.test(name) ? `c_${name}` : name;
}

export function isDocumented(column: Pick<DatasetColumn, 'description'>): boolean {
  return Boolean(column.description?.trim());
}

/** "0 of 4 documented. ..." or, with all of them, "Every column is documented..." */
export function documentedText(columns: Pick<DatasetColumn, 'description'>[]): string {
  const done = columns.filter(isDocumented).length;
  if (columns.length > 0 && done === columns.length) {
    return 'Every column is documented. Ask AI has what it needs.';
  }
  return `${done} of ${columns.length} documented. Ask AI has to guess what the others mean.`;
}

export function filterColumns<T extends Pick<DatasetColumn, 'column_name' | 'label' | 'description'>>(
  columns: T[],
  search: string,
  undocumentedOnly: boolean
): T[] {
  const needle = search.trim().toLowerCase();
  return columns.filter((column) => {
    if (undocumentedOnly && isDocumented(column)) return false;
    if (!needle) return true;
    return [column.column_name, column.label ?? '', column.description ?? ''].some((value) =>
      value.toLowerCase().includes(needle)
    );
  });
}

// ── Metrics (3.19) ──────────────────────────────────────────────────────────────────────────────

export const METRIC_KEY_RULE =
  'Start with a lowercase letter, then use only lowercase letters, digits and underscores.';

export function metricKeyError(key: string, otherKeys: string[]): string | null {
  if (!/^[a-z][a-z0-9_]*$/.test(key)) return METRIC_KEY_RULE;
  if (otherKeys.includes(key)) return 'Another metric already uses this key.';
  return null;
}

// ── Preview (3.20) ──────────────────────────────────────────────────────────────────────────────

export const PREVIEW_LIMITS = [10, 50, 100];

/** The row choices, without those above the dataset's Preview row limit. */
export function previewLimits(rowLimit: number): number[] {
  const allowed = PREVIEW_LIMITS.filter((limit) => limit <= rowLimit);
  return allowed.length ? allowed : [Math.max(1, rowLimit)];
}

/** "50+ rows, 29 ms" when the source has more, "4 rows, 3 ms" otherwise. */
export function timingText(rowCount: number, hasMore: boolean, durationMs: number): string {
  return `${rowCount.toLocaleString()}${hasMore ? '+' : ''} rows, ${Math.round(durationMs).toLocaleString()} ms`;
}

const NUMERIC = /^(u?int|float|decimal|double|number)/i;

export function isNumericType(dataType: string): boolean {
  return NUMERIC.test(dataType);
}

/** Numbers with locale grouping, the rest as text; null as an empty string. */
export function cellText(value: unknown, dataType: string, locale?: string): string {
  if (value === null || value === undefined) return '';
  if (typeof value === 'number' && isNumericType(dataType))
    return value.toLocaleString(locale, { maximumFractionDigits: 6 });
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

// ── Used by and delete (3.22, 3.24) ─────────────────────────────────────────────────────────────

export type DependencyKey =
  'charts' | 'dashboards' | 'alerts' | 'workflows' | 'security_policies' | 'verified_queries' | 'relationships';

/** The groups in display order, with their headings (plural even for 1). */
export const DEPENDENCY_GROUPS: { key: DependencyKey; noun: string; note?: string }[] = [
  { key: 'charts', noun: 'charts' },
  { key: 'dashboards', noun: 'boards', note: 'show those charts or filter on it' },
  { key: 'alerts', noun: 'alerts and digests' },
  { key: 'workflows', noun: 'automations' },
  { key: 'security_policies', noun: 'access rules' },
  { key: 'verified_queries', noun: 'verified queries' },
  { key: 'relationships', noun: 'relationships' }
];

/** The USED BY tab's count: charts, boards, alerts and digests, and automations. */
export function usedByCount(dependencies: Dependencies): number {
  return (
    dependencies.charts.count + dependencies.dashboards.count + dependencies.alerts.count + dependencies.workflows.count
  );
}

export function itemNames(group: { items: { [key: string]: unknown }[] }): string[] {
  return group.items.map((item) => String(item.name ?? item.id ?? ''));
}

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? '' : 's'}`;
}

/** The delete dialog's body when things depend on the dataset (3.24). */
export function cascadeText(dependencies: Dependencies): string {
  const charts = dependencies.charts.count;
  const dashboards = dependencies.dashboards.count;
  const built = charts === 1 ? '1 chart is built' : `${charts} charts are built`;
  const shown = dashboards > 0 ? ` and ${plural(dashboards, 'board')} ${dashboards === 1 ? 'shows' : 'show'} them` : '';
  return `${built} on this dataset${shown}. Deleting the dataset also deletes those charts and removes them from their boards.`;
}

// ── Sync and breaking changes (3.16, 3.23) ──────────────────────────────────────────────────────

/** The sync reply's lists, typed. */
export interface IReport {
  added: { column_name: string; data_type: string }[];
  removed: { column_name: string; data_type: string }[];
  typeChanged: { column_name: string; old_type: string; new_type: string }[];
  charts: { id: number; name: string }[];
  dashboards: { id: number; name: string }[];
  calculated: { id: number; name: string }[];
  policies: { id: number; name: string }[];
}

function list<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

export function readReport(report: SyncReport | Record<string, unknown>): IReport {
  const source = report as Record<string, unknown>;
  return {
    added: list(source.added),
    removed: list(source.removed),
    typeChanged: list(source.type_changed),
    charts: list(source.used_by_charts),
    dashboards: list(source.dashboards),
    calculated: list(source.calculated_columns),
    policies: list(source.security_policies)
  };
}

/** "This change would break 2 charts", "Syncing would break 1 chart", or the no-charts variants. */
export function breakingTitle(report: IReport, action: 'save' | 'sync'): string {
  const lead = action === 'sync' ? 'Syncing' : 'This change';
  if (report.charts.length > 0) return `${lead} would break ${plural(report.charts.length, 'chart')}`;
  return `${lead} affects other things`;
}

/** "Columns are up to date." or "Columns synced: 1 added, 0 removed, 0 changed type." */
export function syncText(report: IReport): string {
  if (report.added.length + report.removed.length + report.typeChanged.length === 0) {
    return 'Columns are up to date.';
  }
  return `Columns synced: ${report.added.length} added, ${report.removed.length} removed, ${report.typeChanged.length} changed type.`;
}
