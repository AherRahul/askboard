/**
 * The Charts pages' rules, kept apart from the components so they can be tested (plan 04, sections 3 and 4).
 *
 * - The list: filters in the address, sorts, scopes, card texts ("On 1 board", "Dataset freshness",
 *   "29m ago").
 * - The editor's config: which slots show, placing and removing columns, aggregations, time grains,
 *   filters, switching type or source, the waiting hint, the parts of a config that change the query.
 * - Small helpers: the CSV of a preview, the save state and usage texts.
 *
 * A config is one object (plan 4.2): the slot state (`x`, `y`, `series`, named keys) plus the type's
 * settings. The server derives `dimensions`, `metrics` and the rest from the slots, so the editor only
 * keeps the slot state.
 */
import type { ChartConfig, ChartItem, ChartType, Issue, Slot } from './charts-api';

// ── The list (3.1) ──────────────────────────────────────────────────────────────────────────────

export const PAGE_SIZE = 10;

export const SORTS = [
  { value: '-updated_at', label: 'Last modified' },
  { value: 'name', label: 'Name (A-Z)' },
  { value: '-name', label: 'Name (Z-A)' },
  { value: '-created_at', label: 'Recently created' }
] as const;
export type Sort = (typeof SORTS)[number]['value'];

export const SCOPES = [
  { value: 'all', label: 'All Charts' },
  { value: 'mine', label: 'Created by Me' },
  { value: 'favorites', label: 'Favorites' },
  { value: 'certified', label: 'Certified' }
] as const;
export type Scope = (typeof SCOPES)[number]['value'];
export type View = 'grid' | 'list';

export interface IChartFilters {
  page: number;
  q: string;
  sort: Sort;
  type: string;
  scope: Scope;
}

export interface IChartListState extends IChartFilters {
  view: View | null;
}

export function isSort(value: string | null): value is Sort {
  return SORTS.some((item) => item.value === value);
}

export function isScope(value: string | null): value is Scope {
  return SCOPES.some((item) => item.value === value);
}

/** `?q=rev&sort=name&type=bar&scope=mine&view=list&page=2`; anything unknown falls back to the default. */
export function listStateFrom(params: URLSearchParams): IChartListState {
  const sort = params.get('sort');
  const scope = params.get('scope');
  const view = params.get('view');
  const page = Number(params.get('page'));
  return {
    q: params.get('q') ?? '',
    sort: isSort(sort) ? sort : '-updated_at',
    type: params.get('type') ?? '',
    scope: isScope(scope) ? scope : 'all',
    view: view === 'list' || view === 'grid' ? view : null,
    page: Number.isInteger(page) && page > 1 ? page : 1
  };
}

/** The inverse of listStateFrom, leaving defaults out so a plain list keeps a plain address. */
export function paramsFrom(state: IChartListState): URLSearchParams {
  const params = new URLSearchParams();
  if (state.q) params.set('q', state.q);
  if (state.sort !== '-updated_at') params.set('sort', state.sort);
  if (state.type) params.set('type', state.type);
  if (state.scope !== 'all') params.set('scope', state.scope);
  if (state.view) params.set('view', state.view);
  if (state.page > 1) params.set('page', String(state.page));
  return params;
}

/** "1-1 of 1 charts". */
export function showingText(page: number, total: number, pageSize = PAGE_SIZE): string {
  if (total <= 0) return '0-0 of 0 charts';
  const from = Math.min((page - 1) * pageSize + 1, total);
  return `${from}-${Math.min(page * pageSize, total)} of ${total} charts`;
}

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** Card dates: "Just now", "29m ago", "3h ago", "2d ago"; from a week on "Nov 15" (with the year when not this one). */
export function updatedText(iso: string, now: number, locale?: string): string {
  const elapsed = Math.max(0, now - Date.parse(iso));
  if (elapsed < MINUTE) return 'Just now';
  if (elapsed < HOUR) return `${Math.floor(elapsed / MINUTE)}m ago`;
  if (elapsed < DAY) return `${Math.floor(elapsed / HOUR)}h ago`;
  if (elapsed < 7 * DAY) return `${Math.floor(elapsed / DAY)}d ago`;
  const date = new Date(iso);
  const sameYear = date.getFullYear() === new Date(now).getFullYear();
  return new Intl.DateTimeFormat(locale ?? 'en-US', {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' })
  }).format(date);
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? '' : 's'}`;
}

/** "On 1 board", "In 1 alert", "On 2 boards and in 1 alert", "Not on a board or in an alert". */
export function usageText(chart: Pick<ChartItem, 'dashboards_count' | 'alerts_count'>): string {
  const dashboards = chart.dashboards_count;
  const alerts = chart.alerts_count;
  if (!dashboards && !alerts) return 'Not on a board or in an alert';
  if (dashboards && alerts) return `On ${plural(dashboards, 'board')} and in ${plural(alerts, 'alert')}`;
  return dashboards ? `On ${plural(dashboards, 'board')}` : `In ${plural(alerts, 'alert')}`;
}

/** The card's MODE: the dataset's freshness unless the chart has its own cache time. */
export function modeText(cacheTimeout: number | null): string {
  if (cacheTimeout === null) return 'Dataset freshness';
  if (cacheTimeout === 0) return 'Always fresh';
  const labels: Record<number, string> = { 60: 'Real-time', 300: 'Standard (5 min)', 3600: 'Hourly', 86400: 'Daily' };
  return labels[cacheTimeout] ?? `${Math.round(cacheTimeout / 60)} min`;
}

/** The editor's usage chip: boards plus alerts. */
export function usedText(count: number): string {
  if (count === 0) return 'Not used yet';
  return count === 1 ? 'Used 1 time' : `Used ${count} times`;
}

// ── Columns ─────────────────────────────────────────────────────────────────────────────────────

export type FieldKind = 'number' | 'date' | 'text' | 'bool' | 'measure';

export interface IField {
  name: string;
  label: string;
  kind: FieldKind;
  /** a dataset metric or a chart calculated field that adds rows up ("FX") */
  formula: boolean;
  description?: string | null;
}

/** pandas dtype names as the datasets report them. */
export function kindOfType(dataType: string | null | undefined, isTemporal = false): FieldKind {
  const type = (dataType ?? '').toLowerCase();
  if (isTemporal || type.startsWith('datetime') || type === 'date' || type === 'timestamp') return 'date';
  if (type === 'bool') return 'bool';
  if (/^(u?int|float|decimal|double)/.test(type)) return 'number';
  return 'text';
}

/** "STRING" / "DATE" tags in the metric list (3.6). */
export function kindTag(kind: FieldKind): string | null {
  if (kind === 'date') return 'DATE';
  if (kind === 'text') return 'STRING';
  if (kind === 'bool') return 'BOOLEAN';
  return null;
}

/** A chart's own f(x) field, kept in its config (4.9). */
export interface ICalculatedField {
  name: string;
  formula: string;
  data_type: 'number' | 'text' | 'date';
  kind: 'measure' | 'column';
}

export const FIELD_TYPES = [
  { value: 'number', label: 'Number (Metric / Measure)' },
  { value: 'text', label: 'Text (Dimension / Category)' },
  { value: 'date', label: 'Date / Timestamp' }
] as const;

export function calculatedFieldsOf(config: ChartConfig): ICalculatedField[] {
  const items = Array.isArray(config.calculatedFields) ? config.calculatedFields : [];
  return items.filter(
    (item): item is ICalculatedField =>
      typeof item === 'object' && item !== null && typeof (item as ICalculatedField).name === 'string'
  );
}

interface ISourceColumn {
  column_name: string;
  label: string | null;
  data_type: string;
  is_temporal: boolean;
  description: string | null;
}

interface ISourceMetric {
  metric_name: string;
  label: string;
  description: string | null;
}

const byLabel = (a: IField, b: IField): number => a.label.localeCompare(b.label, undefined, { sensitivity: 'base' });

/**
 * The COLUMNS list (3.4): the dataset's columns and the chart's row formulas in alphabetical order, then
 * the measures (dataset metrics and the chart's adding-up formulas) with "FX".
 */
export function fieldsFrom(
  columns: ISourceColumn[],
  metrics: ISourceMetric[],
  calculated: ICalculatedField[]
): IField[] {
  const plain: IField[] = columns.map((column) => ({
    name: column.column_name,
    label: column.label || column.column_name,
    kind: kindOfType(column.data_type, column.is_temporal),
    formula: false,
    description: column.description
  }));
  const measures: IField[] = metrics.map((metric) => ({
    name: metric.metric_name,
    label: metric.label || metric.metric_name,
    kind: 'measure',
    formula: true,
    description: metric.description
  }));
  for (const field of calculated) {
    if (field.kind === 'measure') {
      measures.push({
        name: field.name,
        label: field.name,
        kind: 'measure',
        formula: true,
        description: field.formula
      });
    } else {
      const kind: FieldKind = field.data_type === 'date' ? 'date' : field.data_type === 'text' ? 'text' : 'number';
      plain.push({ name: field.name, label: field.name, kind, formula: true, description: field.formula });
    }
  }
  return [...plain.sort(byLabel), ...measures.sort(byLabel)];
}

/** Drops the empty filter cards: the preview body never carries them (4.8). */
export function withoutEmptyFilters(config: ChartConfig): ChartConfig {
  const filters = filtersOf(config).filter((filter) => !isEmptyFilter(filter));
  return { ...config, filters };
}

// ── Slots ───────────────────────────────────────────────────────────────────────────────────────

export const AGGREGATIONS = [
  { value: 'sum', label: 'SUM' },
  { value: 'avg', label: 'AVG' },
  { value: 'count', label: 'COUNT' },
  { value: 'count_distinct', label: 'COUNT DISTINCT' },
  { value: 'min', label: 'MIN' },
  { value: 'max', label: 'MAX' },
  { value: 'first', label: 'FIRST' },
  { value: 'last', label: 'LAST' }
] as const;

/** Every grain the server groups by (app/charts/configs.py GRAINS); a week is labelled by its Monday. */
export const GRAINS = [
  { value: 'day', label: 'Day' },
  { value: 'week', label: 'Week' },
  { value: 'month', label: 'Month' },
  { value: 'quarter', label: 'Quarter' },
  { value: 'year', label: 'Year' }
] as const;

function asStrings(value: unknown): string[] {
  if (typeof value === 'string') return value ? [value] : [];
  if (Array.isArray(value)) return value.filter((item): item is string => typeof item === 'string' && item !== '');
  return [];
}

/** The column names placed in one slot, in order (`y.0` and `y.1` are Gauge's value and target). */
export function slotValues(config: ChartConfig, key: string): string[] {
  if (key === 'y.0' || key === 'y.1') {
    const y = Array.isArray(config.y) ? config.y : [];
    const item: unknown = y[Number(key.slice(-1))];
    return typeof item === 'string' && item ? [item] : [];
  }
  return asStrings(config[key]);
}

/** Whether a slot keeps a list (y, dimensions, pivotRows...) or one name (x, series, size...). */
function isListKey(slot: Pick<Slot, 'key' | 'multiple'>): boolean {
  return slot.multiple || slot.key === 'y' || slot.key === 'dimensions' || slot.key === 'rawColumns';
}

/** The config with this slot's values replaced. */
export function setSlot(config: ChartConfig, slot: Pick<Slot, 'key' | 'multiple'>, values: string[]): ChartConfig {
  if (slot.key === 'y.0' || slot.key === 'y.1') {
    const index = Number(slot.key.slice(-1));
    const y = [...slotValues(config, 'y.0'), ...slotValues(config, 'y.1')];
    const next = [y[0] ?? '', y[1] ?? ''];
    next[index] = values[0] ?? '';
    // The target can't stand without the value: removing the value removes both.
    const kept = next[0] ? next.filter(Boolean) : [];
    return { ...config, y: kept };
  }
  if (isListKey(slot)) return { ...config, [slot.key]: values };
  const next = { ...config };
  if (values[0]) next[slot.key] = values[0];
  else delete next[slot.key];
  return next;
}

export function addToSlot(config: ChartConfig, slot: Slot, column: string): ChartConfig {
  const current = slotValues(config, slot.key);
  const values = isListKey(slot) ? [...current.filter((name) => name !== column), column] : [column];
  return setSlot(config, slot, values);
}

export function removeFromSlot(config: ChartConfig, slot: Slot, column: string): ChartConfig {
  const next = setSlot(
    config,
    slot,
    slotValues(config, slot.key).filter((name) => name !== column)
  );
  return dropUnused(next, null);
}

/** The slots the DATA tab shows: Table's query mode, Gauge's target once a value is set (mirrors the server). */
export function visibleSlots(type: ChartType, config: ChartConfig): Slot[] {
  const mode = config.queryMode === 'raw' ? 'raw' : 'aggregate';
  return type.slots.filter((slot) => {
    if (slot.mode && slot.mode !== mode) return false;
    if (slot.shown_after && slotValues(config, slot.shown_after).length === 0) return false;
    return true;
  });
}

/** Every column placed in any slot of this type. */
export function placedColumns(type: ChartType, config: ChartConfig): string[] {
  const names: string[] = [];
  for (const slot of type.slots) for (const name of slotValues(config, slot.key)) names.push(name);
  return [...new Set(names)];
}

export function aggregationOf(config: ChartConfig, column: string): string {
  const chosen = (config.metricAggregations as Record<string, string> | undefined)?.[column];
  return chosen ?? (typeof config.aggregation === 'string' ? config.aggregation : 'sum');
}

export function setAggregation(config: ChartConfig, column: string, aggregation: string): ChartConfig {
  const current = (config.metricAggregations as Record<string, string> | undefined) ?? {};
  return { ...config, metricAggregations: { ...current, [column]: aggregation } };
}

/** The date columns placed on dimension slots: one TIME GRAIN row each (3.6). */
export function dateDimensions(type: ChartType, config: ChartConfig, fields: IField[]): string[] {
  if (type.day_grain) return [];
  const dates = new Set(fields.filter((field) => field.kind === 'date').map((field) => field.name));
  const out: string[] = [];
  for (const slot of visibleSlots(type, config)) {
    if (slot.kind !== 'dimension') continue;
    for (const name of slotValues(config, slot.key)) if (dates.has(name) && !out.includes(name)) out.push(name);
  }
  return out;
}

/** Our build sends the grain that is shown ("Day" when none was picked, plan 9 #15 g). */
export function withShownGrains(type: ChartType, config: ChartConfig, fields: IField[]): ChartConfig {
  const given = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const grains: Record<string, string> = {};
  for (const column of dateDimensions(type, config, fields)) grains[column] = given[column] ?? 'day';
  return { ...config, timeGrains: grains };
}

/** Aggregations and grains of columns that are no longer placed are dropped. */
function dropUnused(config: ChartConfig, type: ChartType | null): ChartConfig {
  const placed = new Set<string>();
  const keys = type ? type.slots.map((slot) => slot.key) : Object.keys(config);
  for (const key of keys) for (const name of slotValues(config, key)) placed.add(name);
  if (type === null) for (const name of slotValues(config, 'y')) placed.add(name);
  const next = { ...config };
  const aggregations = config.metricAggregations as Record<string, string> | undefined;
  if (aggregations) {
    next.metricAggregations = Object.fromEntries(Object.entries(aggregations).filter(([name]) => placed.has(name)));
  }
  return next;
}

// ── Checks and the waiting hint (3.8, 4.3) ──────────────────────────────────────────────────────

export function errorCount(issues: Issue[] | undefined): number {
  return (issues ?? []).filter((issue) => issue.severity === 'error').length;
}

function joinNouns(nouns: string[]): string {
  if (nouns.length <= 1) return nouns.join('');
  return `${nouns.slice(0, -1).join(', ')} and ${nouns[nouns.length - 1]}`;
}

/** What the preview says in place of a chart it can't run yet: a title and the lines under it. */
export interface IWaitingNotice {
  title: string;
  lines: string[];
}

export const FILL_IN = 'Fill in the required fields to see a preview';

/** "These fields can't make a Bar chart": the title over the reasons the server or the checks gave. */
export function cantMake(type: ChartType): string {
  return `These fields can't make a ${type.name} chart`;
}

/**
 * The preview's notice while it can't run. With required fields still empty: "Add the Y metric field."
 * (the type's own hint while nothing required is placed). With every required field placed: each check
 * that stops the chart, such as "Y Metrics needs a number column.", under "These fields can't make a Bar
 * chart", so the reader is told what to change rather than to fill in fields that are already filled.
 */
export function waitingNotice(type: ChartType, config: ChartConfig, issues: Issue[] | undefined): IWaitingNotice {
  const required = visibleSlots(type, config).filter((slot) => slot.required);
  const missing = required.filter((slot) => slotValues(config, slot.key).length === 0);
  if (missing.length === required.length) return { title: FILL_IN, lines: [type.hint] };
  if (missing.length > 0) {
    const nouns = missing.map((slot) => slot.noun || slot.label.toLowerCase());
    return { title: FILL_IN, lines: [`Add the ${joinNouns(nouns)} field${nouns.length === 1 ? '' : 's'}.`] };
  }
  const errors = (issues ?? []).filter((issue) => issue.severity === 'error');
  const unique = (list: Issue[]) => [...new Set(list.map((issue) => issue.message))].slice(0, 3);
  const wrong = unique(errors.filter((issue) => issue.code !== 'missing_slot'));
  if (wrong.length > 0) return { title: cantMake(type), lines: wrong };
  // Every slot is placed but the type still asks for something (a Table with no columns in its mode).
  const asked = unique(errors);
  return { title: FILL_IN, lines: asked.length > 0 ? asked : [type.hint] };
}

// ── Filters (3.6, 4.8) ──────────────────────────────────────────────────────────────────────────

export interface IFilter {
  column: string;
  op: string;
  value: unknown;
}

export const TEXT_OPS = [
  { value: '=', label: 'is' },
  { value: '!=', label: 'is not' },
  { value: 'in', label: 'is one of' },
  { value: 'not_in', label: 'is not one of' },
  { value: 'contains', label: 'contains' },
  { value: 'is_null', label: 'is empty' },
  { value: 'is_not_null', label: 'is not empty' }
] as const;

export const NUMBER_OPS = [
  { value: '=', label: '=' },
  { value: '!=', label: '≠' },
  { value: '>', label: '>' },
  { value: '>=', label: '≥' },
  { value: '<', label: '<' },
  { value: '<=', label: '≤' },
  { value: 'between', label: 'between' }
] as const;

export const DATE_PRESETS = [
  { value: 'today', label: 'Today' },
  { value: 'yesterday', label: 'Yesterday' },
  { value: 'last_7_days', label: 'Last 7 days' },
  { value: 'last_30_days', label: 'Last 30 days' },
  { value: 'last_90_days', label: 'Last 90 days' },
  { value: 'this_month', label: 'This month' },
  { value: 'last_month', label: 'Last month' },
  { value: 'this_quarter', label: 'This quarter' },
  { value: 'this_year', label: 'This year' },
  { value: 'last_year', label: 'Last year' }
] as const;

export function filtersOf(config: ChartConfig): IFilter[] {
  const items = Array.isArray(config.filters) ? config.filters : [];
  return items.filter(
    (item): item is IFilter => typeof item === 'object' && item !== null && typeof (item as IFilter).column === 'string'
  );
}

/** "No filter applied" and "Any value" filter nothing (3.6). */
export function isEmptyFilter(filter: IFilter): boolean {
  if (filter.op === 'is_null' || filter.op === 'is_not_null') return false;
  const value = filter.value;
  if (value === null || value === undefined || value === '') return true;
  if (Array.isArray(value)) return value.every((item) => item === null || item === undefined || item === '');
  if (typeof value === 'object') {
    const range = value as { preset?: string; start?: string; end?: string };
    return !(range.preset || range.start || range.end);
  }
  return false;
}

/** The automatic date card (3.6): the dataset's default date column, else its first date column. */
export function defaultDateFilter(fields: IField[], defaultDate: string | null): IFilter | null {
  const dates = fields.filter((field) => field.kind === 'date' && !field.formula);
  const chosen = dates.find((field) => field.name === defaultDate) ?? dates[0];
  return chosen ? { column: chosen.name, op: 'date_range', value: '' } : null;
}

/** "Last 30 days", "1 Jan 2026 - 31 Mar 2026", "No filter applied". */
export function dateRangeText(value: unknown): string {
  if (!value || typeof value !== 'object') return 'No filter applied';
  const range = value as { preset?: string; start?: string; end?: string };
  if (range.preset) return DATE_PRESETS.find((item) => item.value === range.preset)?.label ?? range.preset;
  if (range.start || range.end) return `${range.start || '…'} - ${range.end || '…'}`;
  return 'No filter applied';
}

/** Compare to needs a date range with a value (3.6). */
export function hasDateRange(config: ChartConfig): boolean {
  return filtersOf(config).some((filter) => filter.op === 'date_range' && !isEmptyFilter(filter));
}

// ── Switching type or source (4.11) ─────────────────────────────────────────────────────────────

/** Keys every type shares; a type switch keeps them, the old type's own settings go. */
const SHARED_KEYS = [
  'filters',
  'yFormat',
  'currencyCode',
  'yDecimals',
  'columnAliases',
  'metricAggregations',
  'timeGrains',
  'calculatedFields',
  'title',
  'subtitle',
  'colors',
  'compareTo'
];

/** Dimensions go to the new type's dimension slots in order, measures to its measure slots; extras drop. */
export function switchType(from: ChartType, to: ChartType, config: ChartConfig): ChartConfig {
  const dimensions: string[] = [];
  const measures: string[] = [];
  for (const slot of visibleSlots(from, config)) {
    if (slot.key === 'drillthroughColumns') continue;
    for (const name of slotValues(config, slot.key)) {
      const bucket = slot.kind === 'metric' ? measures : dimensions;
      if (!bucket.includes(name)) bucket.push(name);
    }
  }
  let next: ChartConfig = { ...to.initial };
  for (const key of SHARED_KEYS) if (key in config) next[key] = config[key];
  for (const slot of visibleSlots(to, next)) {
    if (slot.mode === 'raw' || slot.key === 'drillthroughColumns') continue;
    const pool = slot.kind === 'metric' ? measures : dimensions;
    if (pool.length === 0) continue;
    const take = isListKey(slot) ? pool.splice(0, pool.length) : pool.splice(0, 1);
    next = setSlot(next, slot, take);
  }
  return dropUnused(next, to);
}

/** A new source keeps the slots whose columns it has and empties the rest (docs). */
export function keepKnownColumns(type: ChartType, config: ChartConfig, names: Set<string>): ChartConfig {
  let next: ChartConfig = { ...config };
  for (const slot of type.slots) {
    const values = slotValues(next, slot.key);
    const kept = values.filter((name) => names.has(name));
    if (kept.length !== values.length) next = setSlot(next, slot, kept);
  }
  next.filters = filtersOf(next).filter((filter) => names.has(filter.column));
  return dropUnused(next, type);
}

// ── What the query depends on ───────────────────────────────────────────────────────────────────

/** Settings that change the SQL; everything else only changes the drawing (3.7). */
const QUERY_KEYS = [
  'queryMode',
  'metricAggregations',
  'aggregation',
  'timeGrains',
  'sort',
  'topN',
  'calculatedFields',
  'limit',
  // "Show amounts in": the server converts money columns tagged with a currency into it
  'currencyCode'
];

/** A stable text of the query-relevant parts, so a drawing-only change doesn't run the query again. */
export function querySignature(type: ChartType, config: ChartConfig): string {
  const parts: Record<string, unknown> = {};
  for (const slot of type.slots) parts[`slot:${slot.key}`] = slotValues(config, slot.key);
  for (const key of QUERY_KEYS) if (config[key] !== undefined) parts[key] = config[key];
  parts.filters = filtersOf(config).filter((filter) => !isEmptyFilter(filter));
  return JSON.stringify(parts);
}

/** JSON with object keys sorted, so two configs that differ only in key order read as the same. */
export function stableKey(value: unknown): string {
  const sorted = (item: unknown): unknown => {
    if (Array.isArray(item)) return item.map(sorted);
    if (item && typeof item === 'object') {
      return Object.fromEntries(
        Object.keys(item as Record<string, unknown>)
          .sort()
          .map((key) => [key, sorted((item as Record<string, unknown>)[key])])
      );
    }
    return item;
  };
  return JSON.stringify(sorted(value));
}

// ── Saving and the header (3.3, 3.11) ───────────────────────────────────────────────────────────

export type SaveState = 'new' | 'saving' | 'saved' | 'dirty';

export function saveStateText(state: SaveState): string {
  return { new: 'Not saved yet', saving: 'Saving...', saved: 'All changes saved', dirty: 'Unsaved changes' }[state];
}

export function untitled(type: Pick<ChartType, 'name'>): string {
  return `Untitled ${type.name}`;
}

/** Undo and redo keep up to 50 steps (4.14). */
export const HISTORY_LIMIT = 50;

// ── CSV (3.8) ───────────────────────────────────────────────────────────────────────────────────

function csvCell(value: unknown): string {
  if (value === null || value === undefined) return '';
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** The preview's rows, the reply's columns as the header, values unformatted. */
export function toCsv(columns: string[], rows: Record<string, unknown>[]): string {
  const lines = [columns.map(csvCell).join(',')];
  for (const row of rows) lines.push(columns.map((column) => csvCell(row[column])).join(','));
  return `${lines.join('\r\n')}\r\n`;
}

export function downloadCsv(name: string, columns: string[], rows: Record<string, unknown>[]): void {
  const blob = new Blob([toCsv(columns, rows)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `${name.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'chart'}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
