/**
 * The Sources page's rules, kept free of React so they can be tested on their own (plan 01, 3.2 to
 * 3.8, 3.11, 3.12 to 3.18): groups and stat counts, search, sort, paging, the time formats, the CSV
 * export, the picker search, and turning the connector form into the request the API takes.
 */
import type { Schemas } from '../../shared/api/client';

export type Connection = Schemas['ConnectionOut'];
export type ConnectionDetail = Schemas['ConnectionDetail'];
export type ConnectionType = Schemas['ConnectionTypeOut'];
export type TypeField = Schemas['TypeFieldOut'];
export type TestResult = Schemas['TestResultOut'];
export type ConnectionForm = Schemas['ConnectionForm'];

export type TypeMap = Map<string, ConnectionType>;

export function typeMap(types: ConnectionType[]): TypeMap {
  return new Map(types.map((type) => [type.db_type, type]));
}

/** The engine label a card shows ("PostgreSQL", "CSV file"); the raw engine if the type is unknown. */
export function engineLabel(connection: Pick<Connection, 'db_type' | 'engine'>, types: TypeMap): string {
  return types.get(connection.db_type)?.label ?? connection.engine;
}

// ── Groups, chips and stat cards ────────────────────────────────────────────────────────────────

export type Group = 'all' | 'servers' | 'apps_files' | 'errors';

export const CHIPS: { value: Group; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'servers', label: 'Servers' },
  { value: 'apps_files', label: 'Apps & files' },
  { value: 'errors', label: 'Errors' }
];

const APP_OR_FILE_KINDS = new Set(['file', 'app', 'documents']);

/** Files and apps are one group; everything with a server behind it (warehouses too) is the other. */
export function isAppOrFile(connection: Pick<Connection, 'db_type'>, types: TypeMap): boolean {
  const kind = types.get(connection.db_type)?.kind;
  return kind !== undefined && APP_OR_FILE_KINDS.has(kind);
}

export function inGroup(connection: Connection, group: Group, types: TypeMap): boolean {
  switch (group) {
    case 'all':
      return true;
    case 'servers':
      return !isAppOrFile(connection, types);
    case 'apps_files':
      return isAppOrFile(connection, types);
    case 'errors':
      return connection.status === 'error';
  }
}

export interface IStats {
  all: number;
  servers: number;
  apps_files: number;
  errors: number;
}

/** The four stat cards, counted in the browser from the list (no stats call, plan 3.2). */
export function countGroups(connections: Connection[], types: TypeMap): IStats {
  const stats: IStats = { all: 0, servers: 0, apps_files: 0, errors: 0 };
  for (const connection of connections) {
    stats.all += 1;
    if (isAppOrFile(connection, types)) stats.apps_files += 1;
    else stats.servers += 1;
    if (connection.status === 'error') stats.errors += 1;
  }
  return stats;
}

// ── Search, sort, pages ─────────────────────────────────────────────────────────────────────────

export type SortKey = 'name' | '-name' | '-created_at' | 'created_at' | '-last_tested_at' | '-datasets_count';

// "A to Z" is written with an en dash (\u2013), the usual mark for a range (plan 3, conventions).
export const SORTS: { value: SortKey; label: string }[] = [
  { value: 'name', label: 'Name (A–Z)' },
  { value: '-name', label: 'Name (Z–A)' },
  { value: '-created_at', label: 'Newest first' },
  { value: 'created_at', label: 'Oldest first' },
  { value: '-last_tested_at', label: 'Recently tested' },
  { value: '-datasets_count', label: 'Most datasets' }
];

export function isSortKey(value: string | null): value is SortKey {
  return SORTS.some((sort) => sort.value === value);
}

/** Case-insensitive match on the name, the engine label and the file name. */
export function matchesSearch(connection: Connection, search: string, types: TypeMap): boolean {
  const needle = search.trim().toLowerCase();
  if (!needle) return true;
  return [connection.name, engineLabel(connection, types), connection.file_name ?? ''].some((text) =>
    text.toLowerCase().includes(needle)
  );
}

const byName = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

function time(iso: string | null): number {
  return iso ? Date.parse(iso) : Number.NEGATIVE_INFINITY;
}

export function sortConnections(list: Connection[], sort: SortKey): Connection[] {
  const sorted = [...list];
  const tieBreak = (a: Connection, b: Connection): number => byName.compare(a.name, b.name) || a.id - b.id;
  const compare: Record<SortKey, (a: Connection, b: Connection) => number> = {
    name: tieBreak,
    '-name': (a, b) => -tieBreak(a, b),
    '-created_at': (a, b) => time(b.created_at) - time(a.created_at) || tieBreak(a, b),
    created_at: (a, b) => time(a.created_at) - time(b.created_at) || tieBreak(a, b),
    // Never-tested connections go last.
    '-last_tested_at': (a, b) => time(b.last_tested_at) - time(a.last_tested_at) || tieBreak(a, b),
    '-datasets_count': (a, b) => b.datasets_count - a.datasets_count || tieBreak(a, b)
  };
  return sorted.sort(compare[sort]);
}

export function filterConnections(
  list: Connection[],
  filters: { search: string; group: Group; sort: SortKey },
  types: TypeMap
): Connection[] {
  const kept = list.filter(
    (connection) => inGroup(connection, filters.group, types) && matchesSearch(connection, filters.search, types)
  );
  return sortConnections(kept, filters.sort);
}

/** 12 cards or 25 rows a page (plan 3.6). */
export const PAGE_SIZES = { grid: 12, table: 25 } as const;

export interface IPage<T> {
  items: T[];
  page: number;
  pages: number;
  from: number;
  to: number;
  total: number;
}

export function pageOf<T>(list: T[], page: number, size: number): IPage<T> {
  const total = list.length;
  const pages = Math.max(1, Math.ceil(total / size));
  const current = Math.min(Math.max(1, page), pages);
  const start = (current - 1) * size;
  const items = list.slice(start, start + size);
  return { items, page: current, pages, from: total === 0 ? 0 : start + 1, to: start + items.length, total };
}

/** "1-1 of 1 sources" (plan 3.6). */
export function showingText(page: IPage<unknown>, locale?: string): string {
  const number = new Intl.NumberFormat(locale);
  return `${number.format(page.from)}-${number.format(page.to)} of ${number.format(page.total)} sources`;
}

/** The page buttons: all of them up to 7, otherwise the first, the last and the current one's neighbours. */
export function pageButtons(page: number, pages: number): (number | 'gap')[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, index) => index + 1);
  const wanted = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages));
  const sorted = [...wanted].sort((a, b) => a - b);
  const out: (number | 'gap')[] = [];
  sorted.forEach((n, index) => {
    if (index > 0 && n - sorted[index - 1] > 1) out.push('gap');
    out.push(n);
  });
  return out;
}

// ── Time formats ────────────────────────────────────────────────────────────────────────────────

const CREATED_FORMAT: Intl.DateTimeFormatOptions = {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit'
};

/** "21 Dec 2026, 21:03" (en-GB) or "Dec 21, 2026, 09:03 PM" (en-US): the browser's locale and zone. */
export function formatCreated(iso: string, locale?: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(locale, { ...CREATED_FORMAT, timeZone }).format(new Date(iso));
}

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** "just now", "5m ago", "3h ago", "12d ago"; from 30 days on, the date as CREATED shows it (plan 3.4). */
export function timeAgo(iso: string, now: number, locale?: string, timeZone?: string): string {
  const elapsed = Math.max(0, now - Date.parse(iso));
  if (elapsed < MINUTE) return 'just now';
  if (elapsed < HOUR) return `${Math.floor(elapsed / MINUTE)}m ago`;
  if (elapsed < DAY) return `${Math.floor(elapsed / HOUR)}h ago`;
  if (elapsed < 30 * DAY) return `${Math.floor(elapsed / DAY)}d ago`;
  return formatCreated(iso, locale, timeZone);
}

/** The card footer: "Never tested" or "Tested 5m ago". */
export function testedText(lastTestedAt: string | null, now: number, locale?: string, timeZone?: string): string {
  return lastTestedAt ? `Tested ${timeAgo(lastTestedAt, now, locale, timeZone)}` : 'Never tested';
}

// ── Status ──────────────────────────────────────────────────────────────────────────────────────

export type Status = 'untested' | 'connected' | 'error';

export const STATUS_LABEL: Record<Status, string> = { untested: 'NOT TESTED', connected: 'CONNECTED', error: 'ERROR' };

export function statusOf(connection: Pick<Connection, 'status'>): Status {
  return connection.status === 'connected' || connection.status === 'error' ? connection.status : 'untested';
}

// ── Export CSV ──────────────────────────────────────────────────────────────────────────────────

function csvCell(value: string | number | null): string {
  const text = value === null ? '' : String(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** The filtered, sorted list as CSV, with a BOM so Excel reads it as UTF-8 (plan 3.8). */
export function toCsv(list: Connection[], types: TypeMap): string {
  const header = ['Name', 'Engine', 'Status', 'Datasets', 'Last checked', 'Created', 'File'];
  const rows = list.map((connection) => [
    connection.name,
    engineLabel(connection, types),
    STATUS_LABEL[statusOf(connection)],
    connection.datasets_count,
    connection.last_tested_at,
    connection.created_at,
    connection.file_name
  ]);
  return `\uFEFF${[header, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n')}\r\n`;
}

// ── The picker ──────────────────────────────────────────────────────────────────────────────────

export interface ITypeGroup {
  category: string;
  types: ConnectionType[];
}

/** Offered types grouped by category in registry order; the search matches labels and aliases. */
export function pickerGroups(types: ConnectionType[], query: string): ITypeGroup[] {
  const needle = query.trim().toLowerCase();
  const groups: ITypeGroup[] = [];
  for (const type of types) {
    if (!type.offered) continue;
    const haystack = [type.label, type.db_type, ...type.aliases].map((text) => text.toLowerCase());
    if (needle && !haystack.some((text) => text.includes(needle))) continue;
    let group = groups.find((item) => item.category === type.category);
    if (!group) {
      group = { category: type.category, types: [] };
      groups.push(group);
    }
    group.types.push(type);
  }
  return groups;
}

// ── Files ───────────────────────────────────────────────────────────────────────────────────────

export function isFileType(type: Pick<ConnectionType, 'kind'>): boolean {
  return type.kind === 'file';
}

/**
 * "Drop a CSV file here or browse", "Drop an Excel file here or browse". The label already ends in "file", so it
 * is not added again, and the article is "an" before a vowel (plan README rule 7).
 */
export function dropZoneHeadline(label: string): string {
  const noun = label.replace(/\s+file$/i, '');
  const article = /^[aeio]/i.test(noun) ? 'an' : 'a';
  return `Drop ${article} ${noun} file here or browse`;
}

/** "24 KB", "1.4 MB" (base 1024, like the server's limit). */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value >= 10 ? Math.round(value) : Math.round(value * 10) / 10} ${units[unit]}`;
}

export function hasAcceptedExtension(fileName: string, extensions: string[]): boolean {
  const lower = fileName.toLowerCase();
  return extensions.some((extension) => lower.endsWith(extension));
}

/** "Choose a .csv file.", "Choose a .sqlite, .sqlite3 or .db file." (the server's wording). */
export function wrongExtensionMessage(extensions: string[]): string {
  const rest = extensions.slice(0, -1);
  const last = extensions[extensions.length - 1] ?? '';
  return `Choose a ${rest.length ? `${rest.join(', ')} or ${last}` : last} file.`;
}

/** "sales.csv" -> "sales": the Name filled in when a file is chosen and Name is still empty. */
export function nameFromFile(fileName: string): string {
  return fileName.replace(/\.[^.]+$/, '');
}

// ── The connector form ──────────────────────────────────────────────────────────────────────────

/** The registry's column fields; every other non-secret field travels in `options`. */
const COLUMN_FIELDS = new Set(['host', 'port', 'database_name', 'username']);
const SECRET_KINDS = new Set(['secret', 'secret_text']);

export function isSecret(field: Pick<TypeField, 'kind'>): boolean {
  return SECRET_KINDS.has(field.kind);
}

export interface IMetadataState {
  expose_in_sqllab: boolean;
  allow_ctas: boolean;
  allow_cvas: boolean;
  allow_ddl_dml: boolean;
  enable_query_cost_estimation: boolean;
  allow_explore: boolean;
  disable_sql_lab_preview_queries: boolean;
  enable_schema_row_expansion: boolean;
  chart_cache_timeout: string;
  schema_cache_timeout: string;
  table_cache_timeout: string;
  asynchronous_query_execution: boolean;
  cancel_query_on_window_unload: boolean;
  impersonate_user: boolean;
  allow_file_upload: boolean;
}

export type MetadataFlag = {
  [K in keyof IMetadataState]: IMetadataState[K] extends boolean ? K : never;
}[keyof IMetadataState];
export type MetadataSeconds = 'chart_cache_timeout' | 'schema_cache_timeout' | 'table_cache_timeout';

/** The defaults a new connection starts with (plan 3.13 to 3.15). */
export const METADATA_DEFAULTS: IMetadataState = {
  expose_in_sqllab: true,
  allow_ctas: false,
  allow_cvas: false,
  allow_ddl_dml: false,
  enable_query_cost_estimation: true,
  allow_explore: true,
  disable_sql_lab_preview_queries: false,
  enable_schema_row_expansion: false,
  chart_cache_timeout: '',
  schema_cache_timeout: '',
  table_cache_timeout: '',
  asynchronous_query_execution: false,
  cancel_query_on_window_unload: false,
  impersonate_user: false,
  allow_file_upload: false
};

export interface IFormState {
  name: string;
  /** Every type field by name, as typed (secrets blank in edit mode = keep the saved one). */
  values: Record<string, string>;
  tls: boolean;
  tlsMode: string;
  metadata: IMetadataState;
  metadataParams: string;
  engineParams: string;
  version: string;
  /** SECURE EXTRA as typed; "{}" (or blank) sends nothing, so an edit keeps the saved value. */
  secureExtra: string;
}

export function emptyForm(type: ConnectionType): IFormState {
  const values: Record<string, string> = {};
  for (const field of type.fields) values[field.name] = field.default ?? '';
  return {
    name: '',
    values,
    tls: type.tls_default,
    tlsMode: type.tls_modes[0] ?? '',
    metadata: { ...METADATA_DEFAULTS },
    metadataParams: '{}',
    engineParams: '{}',
    version: '',
    secureExtra: '{}'
  };
}

function text(value: unknown): string {
  return value === null || value === undefined ? '' : String(value);
}

function jsonText(value: unknown): string {
  return value && typeof value === 'object' && Object.keys(value).length > 0 ? JSON.stringify(value, null, 2) : '{}';
}

/** The edit dialog's starting values, from GET /connections/{id}: secrets stay blank. */
export function formFromDetail(type: ConnectionType, detail: ConnectionDetail): IFormState {
  const form = emptyForm(type);
  const columns: Record<string, unknown> = {
    host: detail.host,
    port: detail.port,
    database_name: detail.database_name,
    username: detail.username
  };
  for (const field of type.fields) {
    if (isSecret(field)) form.values[field.name] = '';
    else if (COLUMN_FIELDS.has(field.name)) form.values[field.name] = text(columns[field.name]);
    else if (field.name in detail.options) form.values[field.name] = text(detail.options[field.name]);
  }
  const metadata = detail.metadata_json;
  const next = { ...METADATA_DEFAULTS };
  for (const key of Object.keys(next) as (keyof IMetadataState)[]) {
    if (!(key in metadata)) continue;
    const value = metadata[key];
    if (typeof METADATA_DEFAULTS[key] === 'boolean') (next as Record<string, unknown>)[key] = Boolean(value);
    else (next as Record<string, unknown>)[key] = text(value);
  }
  return {
    ...form,
    name: detail.name,
    tls: detail.tls_enabled,
    tlsMode: detail.tls_mode ?? form.tlsMode,
    metadata: next,
    metadataParams: jsonText(detail.extra_json.metadata_params),
    engineParams: jsonText(detail.extra_json.engine_params),
    version: text(detail.extra_json.version)
  };
}

/** A field shows when it has no condition or its condition's field holds one of the listed values. */
export function isVisible(field: TypeField, values: Record<string, string>): boolean {
  if (!field.show_when) return true;
  return field.show_when.equals.includes(values[field.show_when.field] ?? '');
}

export function visibleFields(type: ConnectionType, values: Record<string, string>): TypeField[] {
  return type.fields.filter((field) => isVisible(field, values));
}

/**
 * Test and Connect stay disabled until Name and every shown required field have a value (plan 3.12).
 * In edit mode a secret already saved counts as filled; a file type needs a chosen (or saved) file.
 */
export function requiredFilled(
  type: ConnectionType,
  form: IFormState,
  options: { secretsSet?: string[]; hasFile?: boolean } = {}
): boolean {
  if (!form.name.trim()) return false;
  if (isFileType(type)) return Boolean(options.hasFile);
  const saved = new Set(options.secretsSet ?? []);
  return visibleFields(type, form.values).every((field) => {
    if (!field.required) return true;
    if (form.values[field.name]?.trim()) return true;
    return isSecret(field) && saved.has(field.name);
  });
}

export const WHOLE_SECONDS = 'Enter a whole number of seconds.';
export const VALID_JSON = 'Enter valid JSON.';

function parseObject(value: string): Record<string, unknown> | null {
  if (!value.trim()) return {};
  try {
    const parsed: unknown = JSON.parse(value);
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** The checks the browser can make before sending (the server makes them all again). */
export function checkAdvanced(form: IFormState): Record<string, string> {
  const errors: Record<string, string> = {};
  const minimums: Record<MetadataSeconds, number> = {
    chart_cache_timeout: -1,
    schema_cache_timeout: 0,
    table_cache_timeout: 0
  };
  for (const key of Object.keys(minimums) as MetadataSeconds[]) {
    const value = form.metadata[key].trim();
    if (value && (!/^-?\d+$/.test(value) || Number(value) < minimums[key]))
      errors[`metadata_json.${key}`] = WHOLE_SECONDS;
  }
  if (parseObject(form.metadataParams) === null) errors['extra_json.metadata_params'] = VALID_JSON;
  if (parseObject(form.engineParams) === null) errors['extra_json.engine_params'] = VALID_JSON;
  if (parseObject(form.secureExtra) === null) errors.secure_extra = VALID_JSON;
  return errors;
}

export function metadataBody(metadata: IMetadataState): Record<string, unknown> {
  const body: Record<string, unknown> = { ...metadata };
  for (const key of ['chart_cache_timeout', 'schema_cache_timeout', 'table_cache_timeout'] as const) {
    const value = metadata[key].trim();
    body[key] = value === '' ? null : Number(value);
  }
  return body;
}

export function extraBody(form: IFormState): Record<string, unknown> {
  return {
    metadata_params: parseObject(form.metadataParams) ?? {},
    engine_params: parseObject(form.engineParams) ?? {},
    version: form.version.trim() || null
  };
}

/** SECURE EXTRA to send, or undefined when it is "{}" or blank (an edit then keeps the saved one). */
export function secureExtraBody(form: IFormState): Record<string, unknown> | undefined {
  const parsed = parseObject(form.secureExtra);
  return parsed && Object.keys(parsed).length > 0 ? parsed : undefined;
}

/**
 * The create, edit and test body (POST /connections, PATCH /connections/{id}, POST /connections/test):
 * column fields at the top, secrets under `secrets`, the rest under `options`. Hidden fields are left
 * out; blank secrets are left out too, so an edit keeps the saved ones.
 */
export function formBody(type: ConnectionType, form: IFormState): ConnectionForm {
  const body: ConnectionForm = { name: form.name.trim(), db_type: type.db_type };
  const options: Record<string, unknown> = {};
  const secrets: Record<string, unknown> = {};
  for (const field of visibleFields(type, form.values)) {
    const value = form.values[field.name] ?? '';
    if (isSecret(field)) {
      if (value) secrets[field.name] = value;
    } else if (COLUMN_FIELDS.has(field.name)) {
      (body as Record<string, unknown>)[field.name] = value.trim() === '' ? null : value.trim();
    } else {
      options[field.name] = value.trim();
    }
  }
  body.options = options;
  body.secrets = secrets;
  if (type.shows_tls) {
    body.tls_enabled = form.tls;
    body.tls_mode = form.tls ? form.tlsMode : null;
  }
  body.metadata_json = metadataBody(form.metadata);
  body.extra_json = extraBody(form);
  const secureExtra = secureExtraBody(form);
  if (secureExtra) body.secure_extra = secureExtra;
  return body;
}

/** A copy of `record` without `key` (clearing one field's error). */
export function withoutKey<T>(record: Record<string, T>, key: string): Record<string, T> {
  const next = { ...record };
  delete next[key];
  return next;
}

export type SectionKey = 'sqllab' | 'performance' | 'security' | 'other';

/** Which ADVANCED card a server or browser error key belongs to, so that card can open to show it. */
export function sectionOfError(key: string): SectionKey | null {
  if (key.startsWith('metadata_json.')) return 'performance';
  if (key === 'secure_extra') return 'security';
  if (key.startsWith('extra_json.')) return 'other';
  return null;
}

/** "require" -> "Require", "verify-full" -> "Verify full": the SSL mode select's labels. */
export function tlsModeLabel(mode: string): string {
  const words = mode.replace(/[-_]/g, ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}
