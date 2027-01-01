/**
 * SQL editor rules without React (plan 02, sections 3 and 4), so they can be tested on their own:
 * query tabs and their storage, run states, number and time formats, type badges, the results grid's
 * values, CSV files, ready-made queries, and what autocomplete should offer where the cursor is.
 */

// ── Tabs (3.3, 4.10) ────────────────────────────────────────────────────────────────────────────

/** The SQL of a new tab. */
export const DEFAULT_SQL = '-- Pick a database, then open a table from the schema browser.\nSELECT 1 AS ready;';

/** At most this many tabs stay open. */
export const MAX_TABS = 20;

/** Rows in a page of results (sent as `fetch_size: 500`). */
export const PAGE_SIZE = 500;

export interface ICursor {
  lineNumber: number;
  column: number;
}

export interface ISqlTab {
  id: string;
  title: string;
  sql: string;
  connectionId: number | null;
  schema: string | null;
  /** Set when the tab was opened from, or saved as, a saved query: Save then updates it. */
  savedQueryId: number | null;
  /** ISO time of the last run, for the chip's "Last run 5 minutes ago". */
  lastRunAt: string | null;
  lastJobId: string | null;
  cursor: ICursor | null;
}

export interface ITabsState {
  tabs: ISqlTab[];
  activeId: string;
  /** The result panel's height in px; null = the default 40 % of the main area. */
  panelHeight: number | null;
}

/** One key per person and workspace (5.5). */
export function storageKey(organizationId: number, userId: number): string {
  return `sqllab:${organizationId}:${userId}`;
}

let idCounter = 0;

/** A short id that is unique in this browser (tabs are never shared). */
export function newTabId(): string {
  idCounter += 1;
  return `t${Date.now().toString(36)}${idCounter.toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

const QUERY_TITLE = /^Query (\d+)$/;

/** "Query {n+1}": one more than the highest "Query n" title open now ("Query 2" after "Query 1"). */
export function nextTitle(tabs: Pick<ISqlTab, 'title'>[]): string {
  const numbers = tabs.map((tab) => QUERY_TITLE.exec(tab.title)).map((match) => (match ? Number(match[1]) : 0));
  return `Query ${Math.max(0, ...numbers) + 1}`;
}

export function makeTab(fields: Partial<ISqlTab> & Pick<ISqlTab, 'title'>): ISqlTab {
  return {
    id: newTabId(),
    sql: DEFAULT_SQL,
    connectionId: null,
    schema: null,
    savedQueryId: null,
    lastRunAt: null,
    lastJobId: null,
    cursor: null,
    ...fields
  };
}

/** The first visit: one "Query 1" with the default SQL. */
export function initialState(connectionId: number | null = null): ITabsState {
  const tab = makeTab({ title: 'Query 1', connectionId });
  return { tabs: [tab], activeId: tab.id, panelHeight: null };
}

export function activeTab(state: ITabsState): ISqlTab {
  return state.tabs.find((tab) => tab.id === state.activeId) ?? state.tabs[0];
}

/**
 * Add a tab and select it. With 20 open, the oldest tab that isn't the active one makes room
 * (the cap keeps localStorage small; closing would lose work, so only the oldest goes).
 */
export function addTab(state: ITabsState, fields: Partial<ISqlTab> = {}): ITabsState {
  const tab = makeTab({ title: fields.title ?? nextTitle(state.tabs), ...fields });
  let tabs = [...state.tabs, tab];
  if (tabs.length > MAX_TABS) {
    const drop = tabs.find((item) => item.id !== state.activeId && item.id !== tab.id);
    tabs = tabs.filter((item) => item !== drop);
  }
  return { ...state, tabs, activeId: tab.id };
}

/** Close a tab; the neighbour to its left (or right) becomes active; the last tab closing opens a fresh "Query 1". */
export function closeTab(state: ITabsState, id: string): ITabsState {
  const index = state.tabs.findIndex((tab) => tab.id === id);
  if (index < 0) return state;
  const closing = state.tabs[index];
  const tabs = state.tabs.filter((tab) => tab.id !== id);
  if (tabs.length === 0) {
    const fresh = makeTab({ title: 'Query 1', connectionId: closing.connectionId, schema: closing.schema });
    return { ...state, tabs: [fresh], activeId: fresh.id };
  }
  const activeId = state.activeId === id ? tabs[Math.max(0, index - 1)].id : state.activeId;
  return { ...state, tabs, activeId };
}

export function updateTab(state: ITabsState, id: string, patch: Partial<ISqlTab>): ITabsState {
  return { ...state, tabs: state.tabs.map((tab) => (tab.id === id ? { ...tab, ...patch } : tab)) };
}

/** A tab name: trimmed, at most 80 characters; an empty name keeps the old one. */
export function cleanTitle(title: string, fallback: string): string {
  const trimmed = title.trim().slice(0, 80);
  return trimmed || fallback;
}

function isTab(value: unknown): value is ISqlTab {
  if (!value || typeof value !== 'object') return false;
  const tab = value as Record<string, unknown>;
  return typeof tab.id === 'string' && typeof tab.title === 'string' && typeof tab.sql === 'string';
}

/** The stored tabs, or null when nothing (usable) is stored. Unknown fields are dropped, missing ones filled. */
export function parseStored(raw: string | null): ITabsState | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<ITabsState>;
    const tabs = Array.isArray(value.tabs) ? value.tabs.filter(isTab).slice(0, MAX_TABS) : [];
    if (tabs.length === 0) return null;
    const clean = tabs.map((tab) => ({
      id: tab.id,
      title: tab.title,
      sql: tab.sql,
      connectionId: typeof tab.connectionId === 'number' ? tab.connectionId : null,
      schema: typeof tab.schema === 'string' ? tab.schema : null,
      savedQueryId: typeof tab.savedQueryId === 'number' ? tab.savedQueryId : null,
      lastRunAt: typeof tab.lastRunAt === 'string' ? tab.lastRunAt : null,
      lastJobId: typeof tab.lastJobId === 'string' ? tab.lastJobId : null,
      cursor:
        tab.cursor && typeof tab.cursor.lineNumber === 'number' && typeof tab.cursor.column === 'number'
          ? { lineNumber: tab.cursor.lineNumber, column: tab.cursor.column }
          : null
    }));
    const activeId = clean.some((tab) => tab.id === value.activeId) ? (value.activeId as string) : clean[0].id;
    const panelHeight = typeof value.panelHeight === 'number' && value.panelHeight > 0 ? value.panelHeight : null;
    return { tabs: clean, activeId, panelHeight };
  } catch {
    return null;
  }
}

/** True while a tab holds nothing of the person's own (empty, or the untouched default SQL). */
export function isUntouched(sql: string): boolean {
  const text = sql.trim();
  return text === '' || text === DEFAULT_SQL;
}

// ── Polling (4.2 step 6) ────────────────────────────────────────────────────────────────────────

/** Wait between polls: 500 ms for the first 5 s, then 1 s, then 2 s after 30 s. */
export function pollDelay(elapsedMs: number): number {
  if (elapsedMs < 5_000) return 500;
  if (elapsedMs < 30_000) return 1_000;
  return 2_000;
}

// ── Formats (4.12) ──────────────────────────────────────────────────────────────────────────────

/** "95ms" under a second, "2.4s" above; "0ms" before any run. */
export function formatDuration(ms: number | null | undefined): string {
  const value = Math.max(0, Math.round(ms ?? 0));
  return value < 1000 ? `${value}ms` : `${(value / 1000).toFixed(1)}s`;
}

/** "Rows 1 to 54", written with an en dash (\u2013), the usual mark for a range; "Rows 0" for an empty page. */
export function rowsRange(offset: number, count: number): string {
  return count === 0 ? 'Rows 0' : `Rows ${offset + 1}\u2013${offset + count}`;
}

/** The chip's tooltip: "Last run 5 minutes ago". */
export function lastRunLabel(iso: string | null, now: number = Date.now()): string | null {
  if (!iso) return null;
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return null;
  const seconds = Math.max(0, Math.round((now - then) / 1000));
  if (seconds < 60) return 'Last run just now';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `Last run ${minutes} minute${minutes === 1 ? '' : 's'} ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `Last run ${hours} hour${hours === 1 ? '' : 's'} ago`;
  const days = Math.round(hours / 24);
  return `Last run ${days} day${days === 1 ? '' : 's'} ago`;
}

/** SQL on one line: runs of whitespace become one space. */
export function collapseSql(sql: string): string {
  return sql.replace(/\s+/g, ' ').trim();
}

/** The first `max` characters of the one-line SQL, then "..." (Run history cuts at 96). */
export function previewSql(sql: string, max = 96): string {
  const line = collapseSql(sql);
  return line.length > max ? `${line.slice(0, max)}...` : line;
}

// ── Type badges (3.2, 3.7) ──────────────────────────────────────────────────────────────────────

export type TypeFamily = 'number' | 'text' | 'time' | 'bool' | 'other';

/** The badge for a family: "#" numbers, "a" text, a clock for dates and times, a toggle for booleans, "?" otherwise. */
export const BADGE: Record<TypeFamily, string> = { number: '#', text: 'a', time: '\u25f7', bool: '\u25d1', other: '?' };

/** A database type ("BIGINT", "character varying", "TIMESTAMP WITH TIME ZONE") to its family. */
export function typeFamily(dbType: string): TypeFamily {
  const type = dbType.trim().toUpperCase();
  if (/^(BOOL|BOOLEAN|BIT)\b/.test(type)) return 'bool';
  if (/DATE|TIME|INTERVAL|^YEAR\b/.test(type)) return 'time';
  if (
    /^U?(TINY|SMALL|MEDIUM|BIG|HUGE)?INT(EGER|\d+)?\b|SERIAL|NUMERIC|DECIMAL|^DEC\b|FLOAT|DOUBLE|REAL|MONEY|^NUMBER\b/.test(
      type
    )
  )
    return 'number';
  if (/CHAR|TEXT|STRING|UUID|CLOB|ENUM|^NAME$/.test(type)) return 'text';
  return 'other';
}

/** A results column's pandas dtype to its family. Text comes back as `object`, which shows "?". */
export function dtypeFamily(dtype: string): TypeFamily {
  const type = dtype.toLowerCase();
  if (/^u?int\d*$|^float\d*$|^complex/.test(type)) return 'number';
  if (type.startsWith('datetime') || type.startsWith('timedelta') || type.startsWith('period')) return 'time';
  if (type === 'bool' || type === 'boolean') return 'bool';
  return 'other';
}

// ── Results grid values (3.7) ───────────────────────────────────────────────────────────────────

export interface IColumn {
  name: string;
  type: string;
}

export type Row = Record<string, unknown>;

/** A value as the grid shows it: numbers as JavaScript prints them, ISO text as sent, null as "NULL". */
export function cellText(value: unknown): string {
  if (value === null || value === undefined) return 'NULL';
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean' || typeof value === 'bigint') return String(value);
  return JSON.stringify(value);
}

/** Rows whose any value contains the text, case-insensitive (client side, this page only). */
export function filterRows(rows: Row[], columns: IColumn[], query: string): Row[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return rows;
  return rows.filter((row) => columns.some((column) => cellText(row[column.name]).toLowerCase().includes(needle)));
}

export type SortDirection = 'asc' | 'desc';

/** Sort this page by one column; nulls last either way; numbers by value, the rest by text. */
export function sortRows(rows: Row[], column: string, direction: SortDirection): Row[] {
  const factor = direction === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const left = a[column];
    const right = b[column];
    if (left === null || left === undefined) return right === null || right === undefined ? 0 : 1;
    if (right === null || right === undefined) return -1;
    if (typeof left === 'number' && typeof right === 'number') return (left - right) * factor;
    return cellText(left).localeCompare(cellText(right), undefined, { numeric: true }) * factor;
  });
}

const CHAR_PX = 7.2;
const CELL_PADDING = 28;

/** A column's starting width: from the header and the first 50 rows, 80 to 400 px. */
export function columnWidth(column: IColumn, rows: Row[]): number {
  const header = column.name.length * 7.6 + CELL_PADDING + 22;
  const longest = rows.slice(0, 50).reduce((max, row) => Math.max(max, cellText(row[column.name]).length), 0);
  return Math.round(Math.min(400, Math.max(80, header, longest * CHAR_PX + CELL_PADDING)));
}

/**
 * Column widths that fill the grid when the columns are narrower than it (four narrow columns become
 * four equal ones across the whole panel). Columns the person dragged keep their width; the others grow
 * to one shared width, except a column already wider than that share, which keeps its own. When the
 * columns are wider than the grid, nothing changes and the grid scrolls sideways.
 */
export function fillWidths(natural: number[], dragged: boolean[], available: number): number[] {
  const free = natural.map((_, index) => index).filter((index) => !dragged[index]);
  const fixed = natural.reduce((sum, width, index) => (dragged[index] ? sum + width : sum), 0);
  const target = available - fixed;
  const freeTotal = free.reduce((sum, index) => sum + natural[index], 0);
  if (free.length === 0 || freeTotal >= target) return natural;

  // The widest columns keep their width while they are wider than the share the rest would get.
  const widest = [...free].sort((a, b) => natural[b] - natural[a]);
  let kept = 0;
  let keptTotal = 0;
  let share = target / free.length;
  while (kept < widest.length - 1 && natural[widest[kept]] > share) {
    keptTotal += natural[widest[kept]];
    kept += 1;
    share = (target - keptTotal) / (free.length - kept);
  }
  const keep = new Set(widest.slice(0, kept));
  const width = Math.floor(share);
  return natural.map((value, index) => (dragged[index] || keep.has(index) ? value : width));
}

// ── CSV (4.9) ───────────────────────────────────────────────────────────────────────────────────

function csvField(value: unknown): string {
  if (value === null || value === undefined) return '';
  const text = typeof value === 'string' ? value : cellText(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** The page on screen as CSV: a header of column names, rows in column order, UTF-8 with a BOM for Excel. */
export function toCsv(columns: IColumn[], rows: Row[]): string {
  const lines = [columns.map((column) => csvField(column.name)).join(',')];
  for (const row of rows) lines.push(columns.map((column) => csvField(row[column.name])).join(','));
  return `\ufeff${lines.join('\r\n')}\r\n`;
}

/** A file name from a tab title: no characters Windows refuses, at most 100 characters. */
export function fileName(title: string, extension: string): string {
  const base =
    title
      .replace(/[\\/:*?"<>|]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 100) || 'query';
  return `${base}.${extension}`;
}

// ── Ready-made SQL (3.2) ────────────────────────────────────────────────────────────────────────

/** Engines where an unquoted name is folded to upper case. */
const UPPER_FOLDING = new Set(['snowflake', 'oracle', 'db2']);
/** Engines where unquoted names keep their case and match any case. */
const CASE_INSENSITIVE = new Set([
  'mysql',
  'mariadb',
  'mssql',
  'duckdb',
  'sqlite',
  'bigquery',
  'clickhouse',
  'databricks'
]);
const BACKTICK = new Set(['mysql', 'mariadb', 'bigquery', 'databricks', 'clickhouse']);

const RESERVED = new Set(
  'ALL AND AS ASC BETWEEN BY CASE CAST CHECK COLUMN CREATE CROSS DEFAULT DELETE DESC DISTINCT DROP ELSE END EXCEPT EXISTS FALSE FETCH FOR FROM FULL GRANT GROUP HAVING IN INNER INSERT INTERSECT INTO IS JOIN LEFT LIKE LIMIT NOT NULL OFFSET ON OR ORDER OUTER PRIMARY REFERENCES RIGHT SELECT TABLE THEN TO TRUE UNION UNIQUE UPDATE USER USING VALUES WHEN WHERE WINDOW WITH'.split(
    ' '
  )
);

/** A table or schema name as the engine needs it: bare when it can be, quoted when it must be. */
export function quoteName(name: string, engine: string): string {
  const kind = engine.toLowerCase();
  const simple = UPPER_FOLDING.has(kind)
    ? /^[A-Z_][A-Z0-9_$]*$/.test(name)
    : CASE_INSENSITIVE.has(kind)
      ? /^[A-Za-z_][A-Za-z0-9_]*$/.test(name)
      : /^[a-z_][a-z0-9_$]*$/.test(name);
  if (simple && !RESERVED.has(name.toUpperCase())) return name;
  if (BACKTICK.has(kind)) return `\`${name.replace(/`/g, '``')}\``;
  if (kind === 'mssql') return `[${name.replace(/]/g, ']]')}]`;
  return `"${name.replace(/"/g, '""')}"`;
}

/** The table's name for the editor: qualified with the schema when that isn't the connection's default. */
export function tableRef(table: string, schema: string | null, defaultSchema: string | null, engine: string): string {
  const name = quoteName(table, engine);
  return schema && defaultSchema !== null && schema !== defaultSchema ? `${quoteName(schema, engine)}.${name}` : name;
}

/** "SELECT * FROM {table} LIMIT 100", in the engine's own words where LIMIT isn't one. */
export function selectStar(ref: string, engine: string): string {
  const kind = engine.toLowerCase();
  if (kind === 'mssql') return `SELECT TOP 100 * FROM ${ref}`;
  if (kind === 'oracle' || kind === 'db2') return `SELECT * FROM ${ref} FETCH FIRST 100 ROWS ONLY`;
  return `SELECT * FROM ${ref} LIMIT 100`;
}

// ── Run states (3.7, 3.8) ───────────────────────────────────────────────────────────────────────

export type RunStatus = 'idle' | 'running' | 'success' | 'error' | 'refused' | 'stopped';

export interface IRunState {
  status: RunStatus;
  jobId: string | null;
  /** Date.now() when the run was sent, for the elapsed seconds. */
  startedAt: number | null;
  connectionId: number | null;
  schema: string | null;
  sql: string;
  offset: number;
  columns: IColumn[];
  rows: Row[];
  hasMore: boolean;
  limited: boolean;
  durationMs: number | null;
  error: string | null;
  /** Where the parser stopped (line and column), for the red squiggle. */
  errorAt: { line: number; col: number } | null;
  warnings: string[];
  logs: string[];
}

export const IDLE_RUN: IRunState = {
  status: 'idle',
  jobId: null,
  startedAt: null,
  connectionId: null,
  schema: null,
  sql: '',
  offset: 0,
  columns: [],
  rows: [],
  hasMore: false,
  limited: false,
  durationMs: null,
  error: null,
  errorAt: null,
  warnings: [],
  logs: []
};

/** The server codes that mean the checks refused the SQL (4.1); they show as "refused". */
export const REFUSAL_CODES = new Set(['invalid_query', 'multiple_statements', 'statement_not_allowed']);

/** The Execution log's lines, in the order the steps happen (3.8). */
export function executionLog(run: IRunState): string[] {
  const status = run.status === 'idle' ? 'idle' : run.status;
  const message =
    run.status === 'success'
      ? `Returned ${run.rows.length} row${run.rows.length === 1 ? '' : 's'} in ${run.durationMs ?? 0} ms`
      : run.status === 'stopped'
        ? 'Query stopped.'
        : run.status === 'running'
          ? 'Running query...'
          : run.status === 'idle'
            ? 'Run a query to see its log.'
            : (run.error ?? '');
  return [
    `Status: ${status}`,
    `Source: ${run.connectionId ?? '-'}`,
    `Schema: ${run.schema ?? '-'}`,
    `Rows: ${run.rows.length}`,
    `Message: ${message}`,
    ...run.logs
  ];
}

/** The workspace's row limit made pages smaller than 500 rows (3.7 note). */
export function pageLimitNote(run: IRunState): string | null {
  if (!run.limited) return null;
  const size = run.rows.length;
  return size > 0 && size < PAGE_SIZE ? `Pages are limited to ${size} rows by your workspace.` : null;
}

// ── History badges (3.11) ───────────────────────────────────────────────────────────────────────

export interface IBadge {
  label: string;
  tone: 'good' | 'bad' | 'busy' | 'muted';
}

export function historyBadge(status: string): IBadge {
  switch (status) {
    case 'success':
      return { label: 'SUCCESS', tone: 'good' };
    case 'rejected':
      return { label: 'REFUSED', tone: 'bad' };
    case 'failed':
      return { label: 'FAILED', tone: 'bad' };
    case 'running':
      return { label: 'RUNNING', tone: 'busy' };
    default:
      return { label: status.toUpperCase(), tone: 'muted' };
  }
}

// ── Autocomplete (3.4) ──────────────────────────────────────────────────────────────────────────

export type CompletionContext = { kind: 'columns'; table: string } | { kind: 'all' };

function unquote(name: string): string {
  const first = name.charAt(0);
  if ((first === '"' || first === '`') && name.endsWith(first)) return name.slice(1, -1);
  if (first === '[' && name.endsWith(']')) return name.slice(1, -1);
  return name;
}

const NAME = String.raw`(?:"[^"]+"|\`[^\`]+\`|\[[^\]]+\]|[A-Za-z_][\w$]*)`;
const AFTER_DOT = new RegExp(`(${NAME})\\.\\s*[\\w$]*$`);

/** After "table." only that table's columns are offered (docs); otherwise everything. */
export function completionContext(textBeforeCursor: string): CompletionContext {
  const match = AFTER_DOT.exec(textBeforeCursor);
  return match ? { kind: 'columns', table: unquote(match[1]) } : { kind: 'all' };
}

const FROM_OR_JOIN = new RegExp(`\\b(?:FROM|JOIN)\\s+((?:${NAME}\\.)*${NAME})(?:\\s+(?:AS\\s+)?(${NAME}))?`, 'gi');

export interface ITableMention {
  table: string;
  alias: string | null;
}

/** Tables the query names after FROM or JOIN (schema prefixes dropped), with their aliases. */
export function tablesInSql(sql: string): ITableMention[] {
  const found: ITableMention[] = [];
  for (const match of sql.matchAll(FROM_OR_JOIN)) {
    const parts = match[1].split('.');
    const table = unquote(parts[parts.length - 1]);
    const alias = match[2] ? unquote(match[2]) : null;
    const keyword = alias
      ? RESERVED.has(alias.toUpperCase()) ||
        /^(INNER|LEFT|RIGHT|FULL|CROSS|NATURAL|GROUP|ORDER|LIMIT|WHERE)$/i.test(alias)
      : false;
    found.push({ table, alias: keyword ? null : alias });
  }
  return found;
}

/** The table a "name." prefix points at: the name itself, or the table behind an alias. */
export function resolveTable(prefix: string, sql: string): string {
  const mention = tablesInSql(sql).find((item) => item.alias?.toLowerCase() === prefix.toLowerCase());
  return mention ? mention.table : prefix;
}

/** Keywords offered with the detail "SQL keyword" ("SELECT", "FROM", "RANGE" and the rest). */
export const SQL_KEYWORDS = (
  'SELECT FROM WHERE GROUP BY ORDER HAVING LIMIT OFFSET JOIN INNER LEFT RIGHT FULL OUTER CROSS ON USING AS DISTINCT ' +
  'UNION ALL INTERSECT EXCEPT INSERT INTO VALUES UPDATE SET DELETE CREATE TABLE VIEW DROP ALTER WITH RECURSIVE CASE ' +
  'WHEN THEN ELSE END AND OR NOT NULL IS IN BETWEEN LIKE ILIKE EXISTS ASC DESC NULLS FIRST LAST OVER PARTITION ROWS ' +
  'RANGE PRECEDING FOLLOWING UNBOUNDED CURRENT ROW FILTER WINDOW QUALIFY TRUE FALSE CAST INTERVAL EXPLAIN SHOW DESCRIBE'
).split(' ');

/** Functions offered with the detail "function". */
export const SQL_FUNCTIONS = (
  'count sum avg min max round floor ceil abs coalesce nullif greatest least cast lower upper trim ltrim rtrim ' +
  'length substring replace concat split_part position strpos left right lpad rpad regexp_replace date_trunc ' +
  'date_part extract now current_date current_timestamp to_char to_date to_timestamp row_number rank dense_rank ' +
  'lag lead first_value last_value ntile percentile_cont median stddev variance string_agg array_agg'
).split(' ');
