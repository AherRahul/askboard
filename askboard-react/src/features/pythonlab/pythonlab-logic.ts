/**
 * The Python editor's pure rules (plan 11): the starter script, staged DataFrame names, the formats the page shows
 * (4.14), the Execution log lines (3.13, 4.5), the polling schedule (4.1) and the small text builders the
 * dialogs use. No React and no API here, so every rule has a unit test (pythonlab-logic.test.ts).
 */

// ── The editor ──────────────────────────────────────────────────────────────────────────────────

/**
 * A new tab's script (3.9): 12 lines and a trailing newline, so the editor shows 13. It shows how a staged source
 * is reached and how lab.output() hands a table back, and it runs as it is.
 */
export const STARTER_SCRIPT = [
  'import pandas as pd',
  '',
  '# Staged SQL sources are DataFrames: use the variable name or tables["<alias>"]',
  '# For example:',
  '#   df = sales  # or df = tables["sales"]',
  '# Send a DataFrame to lab.output() to chart it or save it as a dataset:',
  'df = pd.DataFrame({',
  '    "region": ["North", "South"],',
  '    "revenue": [1200, 950]',
  '})',
  '',
  'lab.output("summary", df)',
  ''
].join('\n');

/**
 * The editor, the console and the code chips use the system monospace fonts (plan 3.9: monospace, because
 * indentation matters in Python). Not the theme's JetBrains Mono web font: it has no box-drawing
 * characters, so a printed table drawn with them would come out ragged.
 */
export const MONO_STACK = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace";

// ── Staged DataFrames (3.3, 3.5, 4.2) ───────────────────────────────────────────────────────────

/** Rows one staged frame reads per run. */
export const ROW_LIMIT = 10_000;

/** One staged frame, as kept in localStorage. `connection_name` and `columns` stay in the browser. */
export interface IStagedFrame {
  alias: string;
  type: 'sql';
  connection_id: number;
  connection_name: string;
  schema: string | null;
  sql: string;
  row_limit: number;
  /** The columns the staging check saw, for autocomplete; missing when the check returned none. */
  columns?: string[];
}

/** A staged frame as the run request sends it (6.6). */
export interface IRunInput {
  alias: string;
  type: 'sql';
  connection_id: number;
  sql: string;
  schema: string | null;
  row_limit: number;
}

export function runInputs(frames: IStagedFrame[]): IRunInput[] {
  return frames.map((frame) => ({
    alias: frame.alias,
    type: 'sql',
    connection_id: frame.connection_id,
    sql: frame.sql,
    schema: frame.schema,
    row_limit: frame.row_limit
  }));
}

/** "demo sales · demo_sales" under a staged frame's name. */
export function sourceLine(frame: Pick<IStagedFrame, 'connection_name' | 'schema'>): string {
  return frame.schema ? `${frame.connection_name} \u00b7 ${frame.schema}` : frame.connection_name;
}

/** Names the script already has: the `lab` helper, the `tables` dict and the usual imports. */
const LAB_NAMES = new Set(['lab', 'tables', 'pd', 'np']);

/** Python's hard keywords (soft ones such as `match` are ordinary names). */
const PY_KEYWORDS = new Set(
  (
    'False None True and as assert async await break class continue def del elif else except finally for from ' +
    'global if import in is lambda nonlocal not or pass raise return try while with yield'
  ).split(' ')
);

/** Built-in names a frame would hide (functions, types and the common exceptions). */
const PY_BUILTINS = new Set(
  (
    'abs aiter all anext any ascii bin bool breakpoint bytearray bytes callable chr classmethod compile complex ' +
    'copyright credits delattr dict dir divmod enumerate eval exec exit filter float format frozenset getattr ' +
    'globals hasattr hash help hex id input int isinstance issubclass iter len license list locals map max ' +
    'memoryview min next object oct open ord pow print property quit range repr reversed round set setattr slice ' +
    'sorted staticmethod str sum super tuple type vars zip Exception BaseException ValueError TypeError KeyError ' +
    'IndexError NameError RuntimeError TimeoutError MemoryError OSError ZeroDivisionError AttributeError'
  ).split(' ')
);

export const ALIAS_MAX = 64;
export const ALIAS_PATTERN_MESSAGE = 'Start with a letter, then use only letters, digits and underscores.';

/**
 * Why a Variable name can't be used, or null when it can (3.3). `staged` are the names already staged;
 * `own` is the frame being edited, whose current name is not a clash.
 */
export function aliasProblem(name: string, staged: string[], own: string | null = null): string | null {
  if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(name)) return ALIAS_PATTERN_MESSAGE;
  if (name.length > ALIAS_MAX) return `Use at most ${ALIAS_MAX} characters.`;
  if (PY_KEYWORDS.has(name)) return `${name} is a Python keyword. Pick another name.`;
  if (LAB_NAMES.has(name)) return `${name} is already defined in the Python editor. Pick another name.`;
  if (PY_BUILTINS.has(name)) return `${name} is a Python built-in name. Pick another name.`;
  if (name !== own && staged.includes(name)) return `${name} is already staged. Pick another name or edit it below.`;
  return null;
}

/**
 * The name an empty Variable name stages as: `df` first, then `df_2`, `df_3`... counted from how many are
 * staged (with `sales` staged the placeholder is "e.g. df_2"), skipping names already taken.
 */
export function defaultAlias(staged: string[]): string {
  if (staged.length === 0) return 'df';
  let n = staged.length + 1;
  while (staged.includes(`df_${n}`)) n += 1;
  return `df_${n}`;
}

/** The Variable name placeholder: "e.g. df, orders" while nothing is staged, then the next default name. */
export function aliasPlaceholder(staged: string[]): string {
  return staged.length === 0 ? 'e.g. df, orders' : `e.g. ${defaultAlias(staged)}`;
}

/** The toast after staging, naming both ways the script can reach the frame. */
export function stagedToast(alias: string): string {
  return `Staged as ${alias} (also tables["${alias}"])`;
}

// ── Numbers and values (4.14) ───────────────────────────────────────────────────────────────────

/** The missing-value mark: an en dash, which reads as empty without looking like a minus (NaN and None show it). */
export const MISSING = '\u2013';

const NUMBER_FORMAT = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const COUNT_FORMAT = new Intl.NumberFormat('en-US');

/** "111,625", "52,599.75", "0.66": locale grouping, at most 2 decimals, no trailing zeros. */
export function formatNumber(value: number): string {
  if (Number.isNaN(value)) return MISSING;
  const text = NUMBER_FORMAT.format(value);
  // A tiny negative rounds to "-0".
  return text === '-0' ? '0' : text;
}

/** A whole count with grouping ("20,000"). */
export function formatCount(value: number): string {
  return COUNT_FORMAT.format(value);
}

/** True for a pandas dtype that holds numbers (int64, float64, Int32, UInt8, decimal...). */
export function isNumericDtype(dtype: string | null | undefined): boolean {
  return /^(u?int|float|complex|decimal)/i.test((dtype ?? '').trim());
}

/** True for a pandas dtype that holds timestamps. */
export function isTimeDtype(dtype: string | null | undefined): boolean {
  return /^datetime|^timestamp|^date$/i.test((dtype ?? '').trim());
}

/** A timestamp as the grid shows it: ISO without zone or zero fractions ("2025-01-01T00:00:00"). */
export function isoNoZone(text: string): string {
  return text
    .replace(/^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})/, '$1T$2')
    .replace(/(?:Z|[+-]00:?00)$/, '')
    .replace(/(T\d{2}:\d{2}:\d{2})\.0+$/, '$1');
}

/** A cell as the results grid shows it (3.12). */
export function formatCell(value: unknown, dtype?: string | null): string {
  if (value === null || value === undefined) return MISSING;
  if (typeof value === 'number') return formatNumber(value);
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  if (typeof value === 'string') {
    if (value === 'NaN' && isNumericDtype(dtype)) return MISSING;
    return isTimeDtype(dtype) || /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value) ? isoNoZone(value) : value;
  }
  return JSON.stringify(value);
}

/** A cell's full value for the clipboard and the CSV: raw numbers, empty for missing values. */
export function rawText(value: unknown): string {
  if (value === null || value === undefined) return '';
  if (typeof value === 'number') return Number.isNaN(value) ? '' : String(value);
  if (typeof value === 'string' || typeof value === 'boolean') return String(value);
  return JSON.stringify(value);
}

// ── Tables (3.12) ───────────────────────────────────────────────────────────────────────────────

export interface IColumnInfo {
  name: string;
  type: string;
}

/** Rows that contain the text in any column, case-insensitive, as raw or as shown. */
export function filterTableRows(rows: unknown[][], columns: IColumnInfo[], query: string): unknown[][] {
  const needle = query.trim().toLowerCase();
  if (!needle) return rows;
  return rows.filter((row) =>
    columns.some((column, index) => {
      const value = row[index];
      return (
        rawText(value).toLowerCase().includes(needle) || formatCell(value, column.type).toLowerCase().includes(needle)
      );
    })
  );
}

/**
 * "Rows 1-54 of 54", with an en dash between the numbers on screen; with a search "Rows 1-3 of 3 (filtered
 * from 54)". `shown` is what the grid lists, `total` the output's row count, `loaded` the rows read so far (what a
 * search looks through).
 */
export function rowsRangeText(shown: number, total: number, searching = false, loaded = total): string {
  if (searching) {
    const range = shown === 0 ? 'Rows 0' : `Rows 1\u2013${formatCount(shown)} of ${formatCount(shown)}`;
    return `${range} (filtered from ${formatCount(loaded)})`;
  }
  if (total === 0) return 'Rows 0 of 0';
  return `Rows 1\u2013${formatCount(shown)} of ${formatCount(total)}`;
}

function csvField(text: string): string {
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** A table as CSV: a header row, UTF-8 with a BOM so Excel reads it (as the SQL editor's download). */
export function tableCsv(columns: IColumnInfo[], rows: unknown[][]): string {
  const lines = [columns.map((column) => csvField(column.name)).join(',')];
  for (const row of rows) lines.push(columns.map((_, index) => csvField(rawText(row[index]))).join(','));
  return `\ufeff${lines.join('\r\n')}\r\n`;
}

/** A table as tab-separated text with headers, for the clipboard (3.11). */
export function tableTsv(columns: IColumnInfo[], rows: unknown[][]): string {
  const clean = (text: string): string => text.replace(/[\t\r\n]+/g, ' ');
  const lines = [columns.map((column) => clean(column.name)).join('\t')];
  for (const row of rows) lines.push(columns.map((_, index) => clean(rawText(row[index]))).join('\t'));
  return lines.join('\n');
}

/** "Copied 54 rows" / "Copied 1 row". */
export function copiedRowsText(count: number): string {
  return `Copied ${formatCount(count)} ${count === 1 ? 'row' : 'rows'}`;
}

// ── Run timing (4.1, 4.14) ──────────────────────────────────────────────────────────────────────

/** Wait between job polls: 500 ms for the first 5 s, then 1 s (4.1). */
export function pollDelay(elapsedMs: number): number {
  return elapsedMs < 5_000 ? 500 : 1_000;
}

/** Live log lines are read only once a run has taken this long (3.13). */
export const LIVE_LOG_AFTER_MS = 2_000;

/** "460ms" under a second, "1.2s" from 1,000 ms (the band's "Took ..."). */
export function formatTook(ms: number | null | undefined): string {
  const value = Math.max(0, Math.round(ms ?? 0));
  return value < 1000 ? `${value}ms` : `${(value / 1000).toFixed(1)}s`;
}

/** Whole seconds while running: "6s". */
export function elapsedText(ms: number): string {
  return `${Math.max(0, Math.floor(ms / 1000))}s`;
}

// ── The run row (3.10, 4.12) ────────────────────────────────────────────────────────────────────

export interface ILimitsText {
  max_timeout_seconds: number;
  memory_mb: number;
  max_code_bytes: number;
  max_concurrent_jobs: number;
}

/** "Time limit 10 s · 512 MB memory · 20,000 bytes of code · 5 runs at a time". */
export function limitsLine(limits: ILimitsText): string {
  return [
    `Time limit ${formatCount(limits.max_timeout_seconds)} s`,
    `${formatCount(limits.memory_mb)} MB memory`,
    `${formatCount(limits.max_code_bytes)} bytes of code`,
    `${formatCount(limits.max_concurrent_jobs)} runs at a time`
  ].join(' \u00b7 ');
}

/** UTF-8 length of the script, checked against max_code_bytes. */
export function codeBytes(code: string): number {
  return new TextEncoder().encode(code).length;
}

/** The toast when a run waits for a free slot (3.20). */
export function queuedText(maxConcurrent: number): string {
  return `${formatCount(maxConcurrent)} runs are already going in this workspace. This one will start when one finishes.`;
}

// ── Execution log (3.13, 4.5) ───────────────────────────────────────────────────────────────────

export interface ILogEntry {
  stream: string;
  text: string;
}

export type LogTone = 'stdout' | 'system' | 'stderr' | 'error';

export interface ILogLine {
  text: string;
  tone: LogTone;
}

export interface ILogOptions {
  /** The log was cut at max_log_bytes (`truncated: true`). */
  truncated?: boolean;
  maxLogBytes?: number;
  /** The job's error_message when it failed: the client adds the final "[ERROR] ..." line. */
  errorMessage?: string | null;
}

/**
 * The console's lines: stdout as sent (`[system] ...` lines teal), stderr with the client's "[STDERR] " prefix,
 * then the truncation note and the final "[ERROR] {error_message}" line (so 7 lines from the API show as 8).
 */
export function logLines(items: ILogEntry[], options: ILogOptions = {}): ILogLine[] {
  const lines: ILogLine[] = items.map((item) =>
    item.stream === 'stderr'
      ? { text: `[STDERR] ${item.text}`, tone: 'stderr' }
      : { text: item.text, tone: item.text.startsWith('[system]') ? 'system' : 'stdout' }
  );
  if (options.truncated) {
    lines.push({
      text: `[system] Output truncated at ${formatCount(options.maxLogBytes ?? 20_000)} bytes.`,
      tone: 'system'
    });
  }
  if (options.errorMessage) lines.push({ text: `[ERROR] ${options.errorMessage}`, tone: 'error' });
  return lines;
}

/** "Copy log" and the log download: the lines as shown, one per line. */
export function logText(lines: ILogLine[]): string {
  return lines.map((line) => line.text).join('\n');
}

/** "8 lines" / "1 line". */
export function lineCountText(count: number): string {
  return `${formatCount(count)} ${count === 1 ? 'line' : 'lines'}`;
}

// ── Names ───────────────────────────────────────────────────────────────────────────────────────

/**
 * The Save Dataset name from an output name: underscores to spaces, and only the first letter capitalised, so
 * the name reads the way the analyst wrote it (for example "revenue_by_region" -> "Revenue by region",
 * "Margin by category" stays "Margin by category", "APAC_sales" -> "APAC sales").
 */
export function datasetNameFrom(outputName: string): string {
  const name = outputName.replace(/_+/g, ' ').split(/\s+/).filter(Boolean).join(' ');
  return (name.charAt(0).toUpperCase() + name.slice(1)).slice(0, 255);
}

/** A name in snake case for a file: "Python 1" -> "python_1" ("script" when nothing is left). */
export function snakeCase(name: string): string {
  const base = name
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 100);
  return base || 'script';
}

/** Export's file name (3.19): the script or tab name in snake case, ".py". */
export function scriptFileName(title: string): string {
  return `${snakeCase(title)}.py`;
}

/** An output's download name: "revenue_by_region.csv" (characters Windows refuses dropped). */
export function outputFileName(name: string, extension: string): string {
  const base =
    name
      .replace(/[\\/:*?"<>|]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 100) || 'output';
  return `${base}.${extension}`;
}

/** "{rows} rows • {columns} columns", e.g. "54 rows • 3 columns". */
export function shapeText(rows: number, columns: number): string {
  return `${formatCount(rows)} ${rows === 1 ? 'row' : 'rows'} \u2022 ${formatCount(columns)} ${columns === 1 ? 'column' : 'columns'}`;
}

/** The SQL a source starts with: "SELECT * / FROM {table} / LIMIT 1000". */
export function starterSql(tableRef: string): string {
  return `SELECT *\nFROM ${tableRef}\nLIMIT 1000`;
}

// ── Messages ────────────────────────────────────────────────────────────────────────────────────

/** Format's refusal (3.18): "Format needs valid Python: invalid syntax (line 3)." */
export function formatErrorText(message: string, line?: number | null): string {
  const clean = message.replace(/^line \d+:\s*/i, '').replace(/\.$/, '');
  return line ? `Format needs valid Python: ${clean} (line ${line}).` : `Format needs valid Python: ${clean}.`;
}

/** The toast after a run: "Run finished: 1 output", "Run finished: 2 outputs". */
export function finishedText(outputs: number): string {
  return `Run finished: ${formatCount(outputs)} ${outputs === 1 ? 'output' : 'outputs'}`;
}

/** The red toast after a failed run: "Run failed: ValueError". */
export function failedText(type: string | null | undefined): string {
  return `Run failed: ${type || 'Error'}`;
}

/** "v3 · updated 5 minutes ago by Rahul Aher" under a saved script (3.16). */
export function scriptMeta(version: number, updatedAt: string | null, by: string | null, now = Date.now()): string {
  const parts = [`v${version}`];
  const when = updatedAt ? relativeTime(updatedAt, now) : null;
  if (when) parts.push(by ? `updated ${when} by ${by}` : `updated ${when}`);
  return parts.join(' \u00b7 ');
}

/** "just now", "5 minutes ago", "2 hours ago", "3 days ago". */
export function relativeTime(iso: string, now = Date.now()): string | null {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return null;
  const seconds = Math.max(0, Math.round((now - then) / 1000));
  if (seconds < 60) return 'just now';
  const plural = (n: number, unit: string): string => `${n} ${unit}${n === 1 ? '' : 's'} ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return plural(minutes, 'minute');
  const hours = Math.round(minutes / 60);
  if (hours < 24) return plural(hours, 'hour');
  return plural(Math.round(hours / 24), 'day');
}

// ── Runtime environments (3.22) ─────────────────────────────────────────────────────────────────

export const PACKAGE_MESSAGE = 'Write each package as name==version, one per line.';

/** The Packages textarea: one `name==version` per line (blank lines skipped). */
export function parsePackages(text: string): { packages: string[]; problem: string | null } {
  const packages = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const bad = packages.find(
    (line) => !/^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9,._-]+\])?==[A-Za-z0-9][A-Za-z0-9.+!_-]*$/.test(line)
  );
  return { packages, problem: bad ? `${PACKAGE_MESSAGE} "${bad}" isn't.` : null };
}

/** "Base packages" or "4 packages" for an environment row. */
export function packagesText(count: number): string {
  if (count === 0) return 'Base packages';
  return `${formatCount(count)} ${count === 1 ? 'package' : 'packages'}`;
}

/** An environment's status chip text: "Ready", "Building", "Failed". */
export function statusLabel(status: string): string {
  return status ? status.charAt(0).toUpperCase() + status.slice(1) : '';
}
