/**
 * What the Table chart (plan 04, section 3.13.33) and the "View as table" fallback compute before drawing:
 * which columns show and in what order, how each cell reads, search, sorting, and the totals row.
 * Pure functions, tested in table-model.test.ts.
 */
import { compareNames, nameOf } from './option-kit';
import {
  formatCompact,
  formatCurrency,
  formatDateTime,
  formatNumber,
  formatPattern,
  formatPercent,
  formatValue,
  looksLikeDates,
  toNumber
} from '../format';
import { columnLabel } from './columns';

export type Row = Record<string, unknown>;
export type CellKind = 'number' | 'date' | 'text';

export interface ITableColumn {
  key: string;
  label: string;
  kind: CellKind;
  /** the dataset column a measure came from ("revenue" for "revenue__sum") */
  base: string;
  /** the measure's aggregation, when the column is one */
  aggregation: string | null;
}

/** "revenue__sum" is the measure "revenue" read with SUM (the server's name when "revenue" is also grouped). */
export function splitAlias(key: string): { base: string; aggregation: string | null } {
  const match = /^(.*)__(sum|avg|count|count_distinct|min|max|first|last)$/.exec(key);
  return match ? { base: match[1], aggregation: match[2] } : { base: key, aggregation: null };
}

function kindOf(rows: Row[], key: string): CellKind {
  const values = rows.map((row) => row[key]).filter((value) => value !== null && value !== undefined && value !== '');
  if (values.length && values.every((value) => typeof value === 'number')) return 'number';
  if (looksLikeDates(values)) return 'date';
  return 'text';
}

/**
 * The columns to show: the reply's, in `tableColumnOrder` first, without `tableHiddenColumns`. A header
 * reads the chart's rename, else the dataset's friendly name (`labels`, from the reply), else the column.
 */
export function tableColumns(
  columns: string[],
  rows: Row[],
  config: Record<string, unknown>,
  labels?: Record<string, string>
): ITableColumn[] {
  const hidden = new Set(Array.isArray(config.tableHiddenColumns) ? (config.tableHiddenColumns as string[]) : []);
  const order = Array.isArray(config.tableColumnOrder) ? (config.tableColumnOrder as string[]) : [];
  const ordered = [...order.filter((key) => columns.includes(key)), ...columns.filter((key) => !order.includes(key))];
  const aggregations = (config.metricAggregations as Record<string, string> | undefined) ?? {};
  const measures = new Set(Array.isArray(config.y) ? (config.y as string[]) : []);
  const named = { config, labels };
  return ordered
    .filter((key) => !hidden.has(key))
    .map((key) => {
      const { base, aggregation } = splitAlias(key);
      const isMeasure = aggregation !== null || measures.has(key);
      // "units__avg" (a column grouped and measured): its own rename or friendly name, else the column's
      // rename as it is, else the column's friendly name or name with the aggregation ("Units (avg)").
      const own = nameOf(named, key);
      const suffix = aggregation && columnLabel(config, base) === base ? ` (${aggregation.replace('_', ' ')})` : '';
      return {
        key,
        label: own !== key ? own : `${nameOf(named, base)}${suffix}`,
        kind: kindOf(rows, key),
        base,
        aggregation: isMeasure ? (aggregation ?? aggregations[base] ?? (config.aggregation as string) ?? 'sum') : null
      };
    });
}

export interface ICellSpec {
  style?: string;
  decimals?: number;
  currencyCode?: string;
  prefix?: string;
  suffix?: string;
}

function specOf(config: Record<string, unknown>, column: ITableColumn): ICellSpec | null {
  const formats = config.tableColumnFormats as Record<string, { spec?: ICellSpec } | undefined> | undefined;
  return formats?.[column.key]?.spec ?? formats?.[column.label]?.spec ?? formats?.[column.base]?.spec ?? null;
}

export interface ICellFormatOptions {
  locale?: string;
  currency?: string;
  /** the dataset metrics' own number patterns (d3 text such as "$,.0f"), from the reply */
  metricFormats?: Record<string, string>;
}

/**
 * How one cell reads: the column's own format (C2b), else the chart's chosen number format, else the
 * dataset metric's own pattern (revenue as "₹98,41,501"), dates as "1 Jan 2026".
 */
export function formatCell(
  value: unknown,
  column: ITableColumn,
  config: Record<string, unknown>,
  options: ICellFormatOptions = {}
): string {
  if (value === null || value === undefined || value === '') return '';
  const spec = specOf(config, column);
  const style = spec?.style ?? 'auto';
  const decimals = typeof spec?.decimals === 'number' ? spec.decimals : null;
  const number = toNumber(value);
  let text: string;
  if (style === 'text') text = String(value);
  else if (style === 'date' || (style === 'auto' && column.kind === 'date')) text = formatDateTime(value);
  else if (number === null || (style === 'auto' && column.kind !== 'number')) text = String(value);
  else {
    const currency = spec?.currencyCode ?? (config.currencyCode as string | undefined) ?? options.currency;
    const base = { locale: options.locale, currency, decimals };
    switch (style) {
      case 'number':
        text = formatNumber(number, base);
        break;
      case 'currency':
        text = formatCurrency(number, base);
        break;
      case 'percent':
        text = formatPercent(number, base);
        break;
      case 'compact':
        text = formatCompact(number, { ...base, indian: currency === 'INR' });
        break;
      case 'scientific':
        text = number.toExponential(decimals ?? 2);
        break;
      default: {
        const plain = { locale: options.locale, currency: options.currency };
        // The pattern is keyed by the metric's name: "customer_revenue", or the base of "revenue__sum".
        const pattern = options.metricFormats?.[column.key] ?? options.metricFormats?.[column.base];
        if (column.aggregation !== null && config.yFormat) text = formatValue(number, config, plain);
        else if (pattern) text = formatPattern(number, pattern, plain);
        else text = formatNumber(number, plain);
      }
    }
  }
  return `${spec?.prefix ?? ''}${text}${spec?.suffix ?? ''}`;
}

/** The rows any of whose shown cells contain the search text (case ignored). */
export function searchRows(
  rows: Row[],
  columns: ITableColumn[],
  query: string,
  read: (row: Row, column: ITableColumn) => string
): Row[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return rows;
  return rows.filter((row) => columns.some((column) => read(row, column).toLowerCase().includes(needle)));
}

export type SortDir = 'asc' | 'desc';

/** Rows sorted by one column: numbers and dates by value, text A to Z with numbers in order; blanks last. */
export function sortRows(rows: Row[], column: ITableColumn | null, dir: SortDir | null): Row[] {
  if (!column || !dir) return rows;
  const sign = dir === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const left = a[column.key];
    const right = b[column.key];
    const leftBlank = left === null || left === undefined || left === '';
    const rightBlank = right === null || right === undefined || right === '';
    if (leftBlank || rightBlank) return leftBlank === rightBlank ? 0 : leftBlank ? 1 : -1;
    if (column.kind === 'number') return ((toNumber(left) ?? 0) - (toNumber(right) ?? 0)) * sign;
    return compareNames(String(left), String(right)) * sign;
  });
}

/** The next header-click state: ascending, descending, then unsorted. */
export function nextSort(
  current: { key: string; dir: SortDir } | null,
  key: string
): { key: string; dir: SortDir } | null {
  if (!current || current.key !== key) return { key, dir: 'asc' };
  return current.dir === 'asc' ? { key, dir: 'desc' } : null;
}

/** Combines values the way an aggregation does (for totals and pivot subtotals). */
export function combine(values: number[], aggregation: string): number | null {
  if (values.length === 0) return null;
  switch (aggregation) {
    case 'avg':
      return values.reduce((sum, value) => sum + value, 0) / values.length;
    case 'min':
      return Math.min(...values);
    case 'max':
      return Math.max(...values);
    case 'first':
      return values[0];
    case 'last':
      return values[values.length - 1];
    default:
      return values.reduce((sum, value) => sum + value, 0);
  }
}

/**
 * The "Total" row: each measure column totals the way it aggregates, unless `tableTotals` overrides it;
 * raw number columns add up; percent columns, the reply's `notAdditive` measures (ratios, averages) and other
 * columns stay blank.
 */
export function totalsRow(
  rows: Row[],
  columns: ITableColumn[],
  config: Record<string, unknown>,
  raw: boolean,
  notAdditive: readonly string[] = []
): Row {
  const overrides = (config.tableTotals as Record<string, string> | undefined) ?? {};
  const total: Row = {};
  for (const column of columns) {
    if (column.kind !== 'number' || (!raw && column.aggregation === null)) continue;
    const values = rows.map((row) => toNumber(row[column.key])).filter((value): value is number => value !== null);
    const chosen = overrides[column.key] ?? overrides[column.base];
    // Rates and shares don't add up (5.2% + 5.3% + ... means nothing): blank unless tableTotals asks.
    const style =
      specOf(config, column)?.style ??
      (column.aggregation !== null && config.yFormat === 'percent' ? 'percent' : 'auto');
    if (!chosen && (style === 'percent' || notAdditive.includes(column.key))) continue;
    const aggregation = chosen && chosen !== 'same' ? chosen : (column.aggregation ?? 'sum');
    if (aggregation === 'count') total[column.key] = chosen ? values.length : combine(values, 'sum');
    else if (aggregation === 'count_distinct') total[column.key] = chosen ? new Set(values).size : null;
    else total[column.key] = combine(values, aggregation);
  }
  return total;
}

/** The largest absolute value of a number column (data bars are drawn against it). */
export function columnMax(rows: Row[], key: string): number {
  return rows.reduce((max, row) => Math.max(max, Math.abs(toNumber(row[key]) ?? 0)), 0);
}
