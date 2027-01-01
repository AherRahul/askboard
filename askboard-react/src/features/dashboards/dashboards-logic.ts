/**
 * The Boards pages' rules that need no screen (plan 05, sections 3 and 4): the list's address state,
 * card dates, the 12-column grid (free spots, sizes, reading order), the editable document and its save
 * body, filter values and their chip text, date presets, the address state of filters and cross-filters,
 * refresh schedules as cron, and relative times. Kept pure so Vitest covers them.
 */

// ── The list ────────────────────────────────────────────────────────────────────────────────────

export const PAGE_SIZE = 8;

export const SORTS = [
  { value: '-updated_at', label: 'Recently changed' },
  { value: 'name', label: 'Name (A-Z)' },
  { value: '-name', label: 'Name (Z-A)' },
  { value: '-created_at', label: 'Recently created' }
] as const;
export type Sort = (typeof SORTS)[number]['value'];

export const SCOPES = [
  { value: 'all', label: 'All Assets' },
  { value: 'favorites', label: 'Favorites' },
  { value: 'archived', label: 'Archived' }
] as const;
export type Scope = (typeof SCOPES)[number]['value'];
export type View = 'grid' | 'list';

export interface IDashboardListState {
  q: string;
  sort: Sort;
  scope: Scope;
  view: View | null;
  page: number;
}

export function isSort(value: unknown): value is Sort {
  return SORTS.some((option) => option.value === value);
}

function isScope(value: unknown): value is Scope {
  return SCOPES.some((option) => option.value === value);
}

export function listStateFrom(params: URLSearchParams): IDashboardListState {
  const sort = params.get('sort');
  const scope = params.get('scope');
  const view = params.get('view');
  const page = Number(params.get('page'));
  return {
    q: params.get('q') ?? '',
    sort: isSort(sort) ? sort : '-updated_at',
    scope: isScope(scope) ? scope : 'all',
    view: view === 'list' || view === 'grid' ? view : null,
    page: Number.isInteger(page) && page > 1 ? page : 1
  };
}

export function paramsFrom(state: IDashboardListState): URLSearchParams {
  const params = new URLSearchParams();
  if (state.q) params.set('q', state.q);
  if (state.sort !== '-updated_at') params.set('sort', state.sort);
  if (state.scope !== 'all') params.set('scope', state.scope);
  if (state.view) params.set('view', state.view);
  if (state.page > 1) params.set('page', String(state.page));
  return params;
}

/** "1-1 of 1 boards". */
export function showingText(page: number, total: number, pageSize = PAGE_SIZE): string {
  if (total <= 0) return '0-0 of 0 boards';
  const from = Math.min((page - 1) * pageSize + 1, total);
  return `${from}-${Math.min(page * pageSize, total)} of ${total} boards`;
}

const pad = (n: number): string => String(n).padStart(2, '0');

/** Card dates: "21-12-2026 21:08", in the viewer's local time. */
export function cardDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return `${pad(date.getDate())}-${pad(date.getMonth() + 1)}-${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** "1 chart" / "8 charts". */
export function chartCountText(count: number): string {
  return `${count} chart${count === 1 ? '' : 's'}`;
}

/** "Updated just now", "Updated 6 min ago", "Updated 3 h ago", "Updated 2 days ago" (tile footers). */
export function updatedAgo(iso: string | null | undefined, now: number): string {
  if (!iso) return '';
  const minutes = Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000));
  if (Number.isNaN(minutes) || minutes < 1) return 'Updated just now';
  if (minutes < 60) return `Updated ${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `Updated ${hours} h ago`;
  const days = Math.floor(hours / 24);
  return `Updated ${days} day${days === 1 ? '' : 's'} ago`;
}

// ── The grid ────────────────────────────────────────────────────────────────────────────────────

export const COLUMNS = 12;
/** Rows are 46 px, with 12 px between tiles and around the edge. */
export const ROW_HEIGHT = 46;
export const GAP = 12;
export const MAX_H = 40;

export type BlockKind = 'header' | 'text' | 'section' | 'kpi' | 'divider' | 'spacer';
export type ItemKind = 'chart' | BlockKind;

export const BLOCK_SIZES: Record<ItemKind, { w: number; h: number }> = {
  chart: { w: 6, h: 6 },
  header: { w: 12, h: 2 },
  text: { w: 6, h: 3 },
  section: { w: 12, h: 2 },
  kpi: { w: 3, h: 3 },
  divider: { w: 12, h: 1 },
  spacer: { w: 12, h: 1 }
};

export function minSize(kind: string): { w: number; h: number } {
  return kind === 'divider' || kind === 'spacer' ? { w: 1, h: 1 } : { w: 2, h: 2 };
}

/** Tile height in px for `h` rows (before the 90% UI scale). */
export function tileHeight(h: number): number {
  return h * ROW_HEIGHT + (h - 1) * GAP;
}

export interface IBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export function overlaps(a: IBox, b: IBox): boolean {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

/** The next free spot for a w×h tile: top-left first, then to the right, then below. */
export function freeSpot(items: IBox[], w: number, h: number): { x: number; y: number } {
  const width = Math.min(Math.max(w, 1), COLUMNS);
  const bottom = items.reduce((most, item) => Math.max(most, item.y + item.h), 0);
  for (let y = 0; y <= bottom; y += 1) {
    for (let x = 0; x + width <= COLUMNS; x += 1) {
      const box = { x, y, w: width, h };
      if (!items.some((item) => overlaps(item, box))) return { x, y };
    }
  }
  return { x: 0, y: bottom };
}

/** Phone layout and screen readers: by row, then by column. */
export function readingOrder<T extends IBox>(items: T[]): T[] {
  return [...items].sort((a, b) => a.y - b.y || a.x - b.x);
}

/** Where a moved tile lands when it would overlap: the nearest free spot at or below its row. */
export function nearestFree(items: IBox[], box: IBox): { x: number; y: number } {
  if (!items.some((item) => overlaps(item, box))) return { x: box.x, y: box.y };
  const bottom = items.reduce((most, item) => Math.max(most, item.y + item.h), 0);
  for (let y = box.y; y <= bottom; y += 1) {
    for (let step = 0; step < COLUMNS; step += 1) {
      for (const x of [box.x - step, box.x + step]) {
        if (x < 0 || x + box.w > COLUMNS) continue;
        const candidate = { ...box, x, y };
        if (!items.some((item) => overlaps(item, candidate))) return { x, y };
      }
    }
  }
  return { x: box.x, y: bottom };
}

const KEY_CHARS = 'abcdefghijklmnopqrstuvwxyz0123456789';

/** A new tile or tab key: 8 random characters, not one already taken. */
export function newKey(taken: Iterable<string> = []): string {
  const used = new Set(taken);
  for (;;) {
    let key = '';
    for (let i = 0; i < 8; i += 1) key += KEY_CHARS[Math.floor(Math.random() * KEY_CHARS.length)];
    if (!used.has(key)) return key;
  }
}

/** "Tab 1", "Tab 2"... the first number not in use. */
export function newTabName(names: string[]): string {
  for (let n = 1; ; n += 1) if (!names.includes(`Tab ${n}`)) return `Tab ${n}`;
}

// ── The editable document ───────────────────────────────────────────────────────────────────────

export type FilterKind = 'single_value' | 'multi_value' | 'search' | 'date_range' | 'numeric_range';

export const FILTER_TYPES: { kind: FilterKind; label: string; ui: string }[] = [
  { kind: 'single_value', label: 'Dropdown (Single Select)', ui: 'select' },
  { kind: 'multi_value', label: 'Dropdown (Multi Select)', ui: 'multi-select' },
  { kind: 'search', label: 'Search Filter', ui: 'search' },
  { kind: 'date_range', label: 'Date range', ui: 'date-range' },
  { kind: 'numeric_range', label: 'Number range', ui: 'number-range' }
];

export interface IEditorItem extends IBox {
  item_key: string;
  tab: string | null;
  kind: string;
  chart_id: number | null;
  title_override: string | null;
  config: Record<string, unknown>;
}

export interface IEditorFilter {
  key: string;
  name: string;
  kind: FilterKind;
  dataset_id: number;
  column: string;
  default: unknown;
  required: boolean;
  hidden: boolean;
  locked: boolean;
  editable: boolean;
  options: unknown[];
  searchable: boolean;
  dependency: string | null;
  targets: string[];
}

export interface IEditorTab {
  key: string;
  name: string;
}

export interface IEditorDoc {
  name: string;
  description: string | null;
  settings: Record<string, unknown>;
  tabs: IEditorTab[];
  items: IEditorItem[];
  filters: IEditorFilter[];
}

interface IDocumentLike {
  dashboard: { name: string; description?: string | null };
  settings: Record<string, unknown>;
  tabs: IEditorTab[];
  layout_items: {
    item_key: string;
    tab?: string | null;
    kind: string;
    chart_id?: number | null;
    title_override?: string | null;
    x: number;
    y: number;
    w: number;
    h: number;
    config: Record<string, unknown>;
  }[];
  filters: {
    key: string;
    name: string;
    kind: string;
    dataset_id: number;
    column: string;
    default?: unknown;
    required: boolean;
    hidden: boolean;
    locked: boolean;
    editable: boolean;
    options: unknown[];
    searchable: boolean;
    dependency?: string | null;
    targets: string[];
  }[];
}

function filterKind(value: string): FilterKind {
  return FILTER_TYPES.some((type) => type.kind === value) ? (value as FilterKind) : 'multi_value';
}

/** The editor's copy of a document reply (or a version's stored document). */
export function docFrom(document: IDocumentLike): IEditorDoc {
  return {
    name: document.dashboard.name,
    description: document.dashboard.description ?? null,
    settings: { ...document.settings },
    tabs: document.tabs.map((tab) => ({ key: tab.key, name: tab.name })),
    items: document.layout_items.map((item) => ({
      item_key: item.item_key,
      tab: item.tab ?? null,
      kind: item.kind,
      chart_id: item.chart_id ?? null,
      title_override: item.title_override ?? null,
      x: item.x,
      y: item.y,
      w: item.w,
      h: item.h,
      config: { ...item.config }
    })),
    filters: document.filters.map((f) => ({
      key: f.key,
      name: f.name,
      kind: filterKind(f.kind),
      dataset_id: f.dataset_id,
      column: f.column,
      default: f.default ?? null,
      required: f.required,
      hidden: f.hidden,
      locked: f.locked,
      editable: f.editable,
      options: [...f.options],
      searchable: f.searchable,
      dependency: f.dependency ?? null,
      targets: [...f.targets]
    }))
  };
}

/** The body of `PUT /dashboards/{id}/document`. */
export function saveBody(doc: IEditorDoc, baseVersion: number, publish: boolean | null = null) {
  return {
    base_version: baseVersion,
    name: doc.name.trim() || 'Untitled board',
    description: doc.description?.trim() ? doc.description : null,
    settings: doc.settings,
    tabs: doc.tabs,
    layout_items: doc.items.map((item) => ({
      item_key: item.item_key,
      tab: item.tab,
      kind: item.kind,
      ref_id: item.chart_id,
      title_override: item.title_override,
      x: item.x,
      y: item.y,
      w: item.w,
      h: item.h,
      config: item.config
    })),
    filters: doc.filters.map((f) => ({ ...f, applies_to: 'dashboard' })),
    publish
  };
}

/**
 * The unsaved document the editor sends with its data calls, so new tiles draw before a save. Its what-if
 * parameters go too, so a parameter added in the editor already moves the charts.
 */
export function previewBody(doc: IEditorDoc) {
  const parameters = Array.isArray(doc.settings.parameters) ? doc.settings.parameters : [];
  return {
    layout_items: doc.items.map((item) => ({ ...item })),
    filters: doc.filters.map((f) => ({ ...f })),
    settings: { parameters }
  };
}

export function sameDoc(a: IEditorDoc, b: IEditorDoc): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** Where unsaved edits wait for a reload or crash (3.21): per person and dashboard. */
export function draftStorageKey(userId: number, dashboardId: number): string {
  return `dataviz.dashboard.draft.${userId}.${dashboardId}`;
}

export interface IStoredDraft {
  baseVersion: number;
  savedAt: string;
  doc: IEditorDoc;
}

export function readDraft(raw: string | null): IStoredDraft | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<IStoredDraft>;
    if (typeof parsed.baseVersion !== 'number' || !parsed.doc || !Array.isArray(parsed.doc.items)) return null;
    return { baseVersion: parsed.baseVersion, savedAt: String(parsed.savedAt ?? ''), doc: parsed.doc };
  } catch {
    return null;
  }
}

// ── Filter values ───────────────────────────────────────────────────────────────────────────────

export const DATE_PRESETS: { value: string; label: string }[] = [
  { value: 'all_time', label: 'All time' },
  { value: 'today', label: 'Today' },
  { value: 'yesterday', label: 'Yesterday' },
  { value: 'last_7_days', label: 'Last 7 days' },
  { value: 'last_14_days', label: 'Last 14 days' },
  { value: 'last_30_days', label: 'Last 30 days' },
  { value: 'last_90_days', label: 'Last 90 days' },
  { value: 'this_week', label: 'This week' },
  { value: 'last_week', label: 'Last week' },
  { value: 'this_month', label: 'This month' },
  { value: 'last_month', label: 'Last month' },
  { value: 'this_quarter', label: 'This quarter' },
  { value: 'last_quarter', label: 'Last quarter' },
  { value: 'this_year', label: 'This year' },
  { value: 'last_year', label: 'Last year' },
  { value: 'last_12_months', label: 'Last 12 months' },
  { value: 'year_to_date', label: 'Year to date' }
];

export interface IDateValue {
  preset?: string;
  from?: string;
  to?: string;
}

export interface INumberValue {
  min?: number;
  max?: number;
}

/** "2026-10-01" -> "01-10-2026" (the date inputs' dd-mm-yyyy). */
export function dmy(iso: string | undefined): string {
  if (!iso) return '';
  const [y, m, d] = iso.slice(0, 10).split('-');
  return y && m && d ? `${d}-${m}-${y}` : iso;
}

/** "01-10-2026" -> "2026-10-01", or null when it isn't a real date. */
export function isoFromDmy(text: string): string | null {
  const match = /^(\d{1,2})-(\d{1,2})-(\d{4})$/.exec(text.trim());
  if (!match) return null;
  const [day, month, year] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return `${year}-${pad(month)}-${pad(day)}`;
}

/** Empty values count as "All": null, [], {}, "" and the "all_time" preset. */
export function isEmptyValue(value: unknown): boolean {
  if (value === null || value === undefined || value === '') return true;
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>).filter(
      ([, v]) => v !== null && v !== undefined && v !== ''
    );
    if (entries.length === 0) return true;
    return entries.length === 1 && entries[0][0] === 'preset' && entries[0][1] === 'all_time';
  }
  return false;
}

function formatNumber(value: number, locale?: string): string {
  return value.toLocaleString(locale);
}

/** A chip's bold value: "All", "Europe", "Europe +2", "Last 30 days", "01-10-2026 - 31-12-2026", "10 - 50". */
export function valueSummary(kind: string, value: unknown, locale?: string): string {
  if (isEmptyValue(value)) return 'All';
  if (kind === 'date_range') {
    const date = (typeof value === 'string' ? { preset: value } : value) as IDateValue;
    if (date.preset) return DATE_PRESETS.find((p) => p.value === date.preset)?.label ?? date.preset;
    if (date.from && date.to) return `${dmy(date.from)} - ${dmy(date.to)}`;
    if (date.from) return `From ${dmy(date.from)}`;
    return `Until ${dmy(date.to)}`;
  }
  if (kind === 'numeric_range') {
    const range = value as INumberValue;
    if (range.min !== undefined && range.max !== undefined)
      return `${formatNumber(range.min, locale)} - ${formatNumber(range.max, locale)}`;
    if (range.min !== undefined) return `≥ ${formatNumber(range.min, locale)}`;
    return `≤ ${formatNumber(range.max ?? 0, locale)}`;
  }
  const list = Array.isArray(value) ? value : [value];
  const first = String(list[0]);
  return list.length > 1 ? `${first} +${list.length - 1}` : first;
}

export interface IFilterLike {
  key: string;
  kind: string;
  default?: unknown;
  hidden: boolean;
  locked: boolean;
  editable: boolean;
  required: boolean;
}

/** The value a chip shows and the data call sends: the viewer's pick, else the default (4.4). */
export function shownValue(filter: IFilterLike, picked: Record<string, unknown>): unknown {
  if (filter.hidden || filter.locked || !filter.editable) return filter.default ?? null;
  if (!(filter.key in picked)) return filter.default ?? null;
  const value = picked[filter.key];
  if (isEmptyValue(value) && filter.required) return filter.default ?? null;
  return value;
}

/** How many filters (and cross-filters) narrow the page now: the FILTERS badge. */
export function activeCount(filters: IFilterLike[], picked: Record<string, unknown>, crossCount: number): number {
  const set = filters.filter((f) => !f.hidden && !isEmptyValue(shownValue(f, picked))).length;
  return set + crossCount;
}

// ── Cross-filters ───────────────────────────────────────────────────────────────────────────────

export interface ICrossFilter {
  source_key: string;
  /** the dataset column (the server maps display names too) */
  column: string;
  /** the column's name on the source tile, for the chip */
  label: string;
  value: unknown;
  grain?: string | null;
  dataset_id?: number | null;
}

function sameValue(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/**
 * A click on a mark (3.28): the same mark again removes its cross-filter; another mark of the same tile
 * replaces it; Ctrl/Cmd+click adds the value to that tile's list (IN). Other tiles' cross-filters stay.
 */
export function toggleCross(list: ICrossFilter[], pick: ICrossFilter, additive: boolean): ICrossFilter[] {
  const index = list.findIndex((c) => c.source_key === pick.source_key);
  if (index < 0) return [...list, pick];
  const current = list[index];
  const values = Array.isArray(current.value) ? current.value : [current.value];
  const has = values.some((v) => sameValue(v, pick.value));
  let next: ICrossFilter | null;
  if (additive && current.column === pick.column) {
    const kept = has ? values.filter((v) => !sameValue(v, pick.value)) : [...values, pick.value];
    next = kept.length === 0 ? null : { ...current, value: kept.length === 1 ? kept[0] : kept };
  } else if (has && values.length === 1 && current.column === pick.column) {
    next = null;
  } else {
    next = pick;
  }
  const out = [...list];
  if (next) out[index] = next;
  else out.splice(index, 1);
  return out;
}

/** The cross-filter chip: "Payment method = UPI · from Orders by payment method". */
export function crossChipText(cross: ICrossFilter, sourceTitle: string): string {
  const value = Array.isArray(cross.value) ? cross.value.map(String).join(', ') : String(cross.value ?? 'empty');
  return `${cross.label} = ${value} · from ${sourceTitle}`;
}

// ── Address state ───────────────────────────────────────────────────────────────────────────────

export interface IPageState {
  filters: Record<string, unknown>;
  cross: ICrossFilter[];
  /** what-if values the viewer moved away from the defaults (plan 05 4.12); left out: every default */
  params?: Record<string, unknown>;
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

/** `?f=` carries the picked filters, cross-filters and what-if values (base64url JSON), so a link keeps the view. */
export function encodeState(state: IPageState): string | null {
  const params = state.params ?? {};
  const hasParams = Object.keys(params).length > 0;
  if (Object.keys(state.filters).length === 0 && state.cross.length === 0 && !hasParams) return null;
  const json = JSON.stringify({ f: state.filters, c: state.cross, ...(hasParams ? { p: params } : {}) });
  const bytes = new TextEncoder().encode(json);
  let binary = '';
  bytes.forEach((byte) => (binary += String.fromCharCode(byte)));
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function decodeState(raw: string | null): IPageState {
  const empty: IPageState = { filters: {}, cross: [] };
  if (!raw) return empty;
  try {
    const base = raw.replace(/-/g, '+').replace(/_/g, '/');
    const binary = atob(base + '='.repeat((4 - (base.length % 4)) % 4));
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    const parsed = JSON.parse(new TextDecoder().decode(bytes)) as { f?: unknown; c?: unknown; p?: unknown };
    const filters = isPlainObject(parsed.f) ? parsed.f : {};
    const cross = Array.isArray(parsed.c)
      ? parsed.c.filter(
          (c): c is ICrossFilter =>
            !!c &&
            typeof c === 'object' &&
            typeof (c as ICrossFilter).source_key === 'string' &&
            typeof (c as ICrossFilter).column === 'string'
        )
      : [];
    const state: IPageState = { filters, cross };
    if (isPlainObject(parsed.p) && Object.keys(parsed.p).length > 0) state.params = parsed.p;
    return state;
  } catch {
    return empty;
  }
}

// ── Refresh schedule ────────────────────────────────────────────────────────────────────────────

export type Often = '15m' | '30m' | 'hour' | 'day' | 'weekday' | 'custom';

export const OFTEN_OPTIONS: { value: Often; label: string }[] = [
  { value: '15m', label: 'Every 15 minutes' },
  { value: '30m', label: 'Every 30 minutes' },
  { value: 'hour', label: 'Every hour' },
  { value: 'day', label: 'Every day at...' },
  { value: 'weekday', label: 'Every weekday at...' },
  { value: 'custom', label: 'Custom (cron)' }
];

export interface ISchedule {
  often: Often;
  at: string;
  cron: string;
}

/** The cron the server stores for a schedule choice. */
export function cronOf(schedule: ISchedule): string {
  const [hour, minute] = schedule.at.split(':').map((part) => Number(part) || 0);
  switch (schedule.often) {
    case '15m':
      return '*/15 * * * *';
    case '30m':
      return '*/30 * * * *';
    case 'hour':
      return '0 * * * *';
    case 'day':
      return `${minute} ${hour} * * *`;
    case 'weekday':
      return `${minute} ${hour} * * 1-5`;
    default:
      return schedule.cron.trim();
  }
}

/** The dialog's choices for a stored cron (anything else is Custom). */
export function scheduleOf(cron: string | null | undefined): ISchedule {
  const text = (cron ?? '').trim();
  const base: ISchedule = { often: 'hour', at: '06:00', cron: text };
  if (!text) return base;
  if (text === '*/15 * * * *') return { ...base, often: '15m' };
  if (text === '*/30 * * * *') return { ...base, often: '30m' };
  if (text === '0 * * * *') return { ...base, often: 'hour' };
  const daily = /^(\d{1,2}) (\d{1,2}) \* \* (\*|1-5)$/.exec(text);
  if (daily) {
    const at = `${pad(Number(daily[2]))}:${pad(Number(daily[1]))}`;
    return { ...base, often: daily[3] === '*' ? 'day' : 'weekday', at };
  }
  return { ...base, often: 'custom' };
}

// ── Settings: cover page and auto-arrange ───────────────────────────────────────────────────────

export interface ICover {
  enabled: boolean;
  subtitle: string;
  showAgenda: boolean;
}

/** `settings.cover {enabled, subtitle, show_agenda}` (4.15). */
export function coverOf(settings: Record<string, unknown>): ICover {
  const raw = (settings.cover ?? {}) as Record<string, unknown>;
  return {
    enabled: raw.enabled === true,
    subtitle: typeof raw.subtitle === 'string' ? raw.subtitle : '',
    showAgenda: raw.show_agenda !== false
  };
}

/** `settings.layout.auto_arrange`, off by default (3.15). */
export function autoArrangeOf(settings: Record<string, unknown>): boolean {
  const layout = settings.layout as Record<string, unknown> | undefined;
  return layout?.auto_arrange === true;
}

/** Presenting needs a cover page or a second tab; with neither there is nothing to step through. */
export function canPresent(settings: Record<string, unknown>, extraTabs: number): boolean {
  return coverOf(settings).enabled || extraTabs >= 1;
}

// ── Saved views ─────────────────────────────────────────────────────────────────────────────────

/** What a saved view stores (4.11): the tab, the filter picks, the cross-filters and what-if values. */
export function viewStateOf(state: IPageState, tab: string | null): Record<string, unknown> {
  return { tab, filters: state.filters, cross_filters: state.cross, parameters: state.params ?? {} };
}

/** A saved view's (or a story slide's) stored state as the page's tab and state. */
export function pageFromView(raw: Record<string, unknown>): { tab: string | null; state: IPageState } {
  const filters = isPlainObject(raw.filters) ? raw.filters : {};
  const cross = Array.isArray(raw.cross_filters)
    ? raw.cross_filters.filter(
        (c): c is ICrossFilter => !!c && typeof c === 'object' && typeof (c as ICrossFilter).source_key === 'string'
      )
    : [];
  const state: IPageState = { filters, cross };
  if (isPlainObject(raw.parameters) && Object.keys(raw.parameters).length > 0) state.params = raw.parameters;
  return { tab: typeof raw.tab === 'string' && raw.tab ? raw.tab : null, state };
}
