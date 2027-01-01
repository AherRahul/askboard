/**
 * The Pivot table's model (plan 04, section 3.13.34), built from the reply's grouped rows: nested row
 * groups with subtotals, column keys from the COLUMNS fields, a Total column and a Total row, values shown
 * raw or as a share of their row, column or the whole, and sorting of rows and columns.
 *
 * Subtotals and totals combine the leaf values the way each measure aggregates (SUM adds up, AVG averages
 * the group values, MIN and MAX take the extreme). COUNT DISTINCT can't be combined from groups, so its
 * totals add up the group counts.
 */
import { categoryLabel, dateValue, toNumber } from '../format';
import { planColumns, type IMeasureColumn } from './columns';
import { compareNames, nameOf, readBool, readNumber, readString } from './option-kit';
import { combine } from './table-model';

export type Row = Record<string, unknown>;

export interface IPivotColumn {
  /** the column key's labels, one per COLUMNS field ([] without COLUMNS fields, ["Total"] for the totals) */
  path: string[];
  measure: number;
  total: boolean;
}

export interface IPivotRow {
  id: string;
  depth: number;
  label: string;
  /** a group row (it has rows under it) */
  group: boolean;
  /** the Total row at the bottom */
  total: boolean;
  /** one value per column, already shown as a share when "Values as" says so */
  cells: (number | null)[];
}

export interface IPivotModel {
  /** the row header: the ROWS field names ("region / city") */
  rowHeader: string;
  /** the COLUMNS field names, one header row each */
  columnFields: string[];
  measures: string[];
  columns: IPivotColumn[];
  rows: IPivotRow[];
  /** "Values as" anything but raw: cells are ratios */
  share: boolean;
  /** the largest absolute cell per measure, for heatmap shading */
  maxima: number[];
}

const SEP = '\u0001';

function keyOfPath(path: string[]): string {
  return path.join(SEP);
}

interface INode {
  label: string;
  /** the value the label was made from (a date sorts by it) */
  raw: unknown;
  path: string[];
  children: Map<string, INode>;
}

/**
 * Two header values by name: dates (a time grain's "Q1 2026", "Jan 26") by when they are, so "Q2 2025" comes
 * before "Q1 2026"; any other text A to Z with numbers in order, as before.
 */
function compareHeaders(aLabel: string, aRaw: unknown, bLabel: string, bRaw: unknown): number {
  const aDate = dateValue(aRaw);
  const bDate = dateValue(bRaw);
  if (aDate !== null && bDate !== null && aDate !== bDate) return aDate - bDate;
  return compareNames(aLabel, bLabel);
}

/**
 * The pivot for a reply. `collapsed` holds the ids of group rows whose rows are hidden. Reads: pivotRows,
 * pivotColumns, y, pivotTranspose, pivotShowRowTotals, pivotShowColumnTotals, pivotShowGrandTotal,
 * pivotShowSubtotals, pivotValueDisplay, pivotSortBy, pivotSortDir, pivotColumnSortBy, pivotColumnSortDir,
 * pivotTopRows, columnAliases and timeGrains. `labels` are the reply's friendly names, for the headers.
 * `notAdditive` (the reply's) names measures that can't be combined across rows, ratios and averages: their
 * subtotals and totals stay blank rather than adding 5.2% and 5.3% into 10.5%.
 */
export function buildPivot(
  replyRows: Row[],
  replyColumns: string[],
  config: Record<string, unknown>,
  collapsed: Set<string> = new Set(),
  labels?: Record<string, string>,
  notAdditive: readonly string[] = []
): IPivotModel {
  const plan = planColumns('pivot', config, replyColumns);
  let rowFields = plan.dims.pivotRows ?? [];
  let columnFields = plan.dims.pivotColumns ?? [];
  if (readBool(config, 'pivotTranspose', false)) [rowFields, columnFields] = [columnFields, rowFields];
  const measures: IMeasureColumn[] = plan.measures.y ?? [];
  const grains = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const labelOf = (row: Row, field: string) => categoryLabel(row[field], grains[field] ?? null);

  // Values gathered per (row prefix, column key) for every prefix depth, and for the Total column.
  const buckets = new Map<string, number[][]>();
  const add = (rowKey: string, columnKey: string, values: (number | null)[]) => {
    const id = `${rowKey}${SEP}${SEP}${columnKey}`;
    let bucket = buckets.get(id);
    if (!bucket) {
      bucket = measures.map(() => []);
      buckets.set(id, bucket);
    }
    values.forEach((value, m) => {
      if (value !== null) bucket[m].push(value);
    });
  };
  const root: INode = { label: '', raw: null, path: [], children: new Map() };
  const columnKeys = new Map<string, string[]>();
  // The values behind each column key's labels, so date headers sort by date.
  const columnRaws = new Map<string, unknown[]>();
  const columnTotals = new Map<string, number>();
  for (const row of replyRows) {
    const rowPath = rowFields.map((field) => labelOf(row, field));
    const columnPath = columnFields.map((field) => labelOf(row, field));
    const columnKey = keyOfPath(columnPath);
    if (!columnKeys.has(columnKey)) {
      columnKeys.set(columnKey, columnPath);
      columnRaws.set(
        columnKey,
        columnFields.map((field) => row[field])
      );
    }
    const values = measures.map((measure) => toNumber(row[measure.alias]));
    columnTotals.set(columnKey, (columnTotals.get(columnKey) ?? 0) + (values[0] ?? 0));
    let node = root;
    for (let depth = 0; depth <= rowPath.length; depth += 1) {
      const prefix = keyOfPath(rowPath.slice(0, depth));
      add(prefix, columnKey, values);
      add(prefix, '\u0002total', values);
      if (depth < rowPath.length) {
        const label = rowPath[depth];
        let child = node.children.get(label);
        if (!child) {
          child = { label, raw: row[rowFields[depth]], path: rowPath.slice(0, depth + 1), children: new Map() };
          node.children.set(label, child);
        }
        node = child;
      }
    }
  }

  const aggregations = measures.map((measure) => measure.aggregation);
  const single = measures.map((measure) => notAdditive.includes(measure.alias));
  const valueAt = (rowPath: string[], columnKey: string, m: number): number | null => {
    const bucket = buckets.get(`${keyOfPath(rowPath)}${SEP}${SEP}${columnKey}`);
    if (!bucket) return null;
    // A ratio is only shown where one reply row gives it; combining several would invent a number.
    if (single[m] && bucket[m].length > 1) return null;
    return combine(bucket[m], aggregations[m]);
  };

  // Columns: sorted by name (dates by date, level by level) or by their total, then the Total column.
  const compareKeys = (a: string, b: string): number => {
    const left = columnKeys.get(a) ?? [];
    const right = columnKeys.get(b) ?? [];
    const leftRaw = columnRaws.get(a) ?? [];
    const rightRaw = columnRaws.get(b) ?? [];
    for (let level = 0; level < Math.max(left.length, right.length); level += 1) {
      const order = compareHeaders(left[level] ?? '', leftRaw[level], right[level] ?? '', rightRaw[level]);
      if (order !== 0) return order;
    }
    return 0;
  };
  const columnSortBy = readString(config, 'pivotColumnSortBy', 'name');
  const columnDir = readString(config, 'pivotColumnSortDir', 'asc') === 'desc' ? -1 : 1;
  const keys = [...columnKeys.keys()].sort((a, b) =>
    columnSortBy === 'total'
      ? ((columnTotals.get(a) ?? 0) - (columnTotals.get(b) ?? 0)) * columnDir
      : compareKeys(a, b) * columnDir
  );
  const columns: IPivotColumn[] = [];
  for (const key of keys) {
    measures.forEach((_, m) => columns.push({ path: columnKeys.get(key) ?? [], measure: m, total: false }));
  }
  const rowTotals = columnFields.length > 0 && readBool(config, 'pivotShowRowTotals', true);
  if (rowTotals) measures.forEach((_, m) => columns.push({ path: ['Total'], measure: m, total: true }));
  const keyOfColumn = (column: IPivotColumn) => (column.total ? '\u0002total' : keyOfPath(column.path));

  const display = readString(config, 'pivotValueDisplay', 'raw');
  const grand = measures.map((_, m) => valueAt([], '\u0002total', m));
  const cellsOf = (rowPath: string[]): (number | null)[] =>
    columns.map((column) => {
      const value = valueAt(rowPath, keyOfColumn(column), column.measure);
      if (value === null || display === 'raw') return value;
      let base: number | null = null;
      if (display === 'row_pct') base = valueAt(rowPath, '\u0002total', column.measure);
      if (display === 'col_pct') base = valueAt([], keyOfColumn(column), column.measure);
      if (display === 'total_pct') base = grand[column.measure];
      return base ? value / base : null;
    });

  // Rows: each level sorted by name or by its total, the first level cut to Top rows.
  const sortBy = readString(config, 'pivotSortBy', 'name');
  const direction = readString(config, 'pivotSortDir', 'asc') === 'desc' ? -1 : 1;
  const ordered = (node: INode): INode[] => {
    const children = [...node.children.values()];
    if (sortBy === 'name') children.sort((a, b) => compareHeaders(a.label, a.raw, b.label, b.raw) * direction);
    if (sortBy === 'total') {
      children.sort(
        (a, b) => ((valueAt(a.path, '\u0002total', 0) ?? 0) - (valueAt(b.path, '\u0002total', 0) ?? 0)) * direction
      );
    }
    return children;
  };
  const subtotals = readBool(config, 'pivotShowSubtotals', true);
  const rows: IPivotRow[] = [];
  const walk = (node: INode, depth: number) => {
    let children = ordered(node);
    const top = readNumber(config, 'pivotTopRows');
    if (depth === 0 && top !== null && top > 0) children = children.slice(0, top);
    for (const child of children) {
      const group = child.children.size > 0;
      const id = keyOfPath(child.path);
      rows.push({
        id,
        depth,
        label: child.label,
        group,
        total: false,
        cells: group && !subtotals ? columns.map(() => null) : cellsOf(child.path)
      });
      if (group && !collapsed.has(id)) walk(child, depth + 1);
    }
  };
  if (rowFields.length) walk(root, 0);
  const totalRow = rowFields.length === 0 || readBool(config, 'pivotShowColumnTotals', true);
  if (totalRow) {
    const cells = cellsOf([]);
    // Without "Grand total" the corner cells (Total row x Total column) stay empty.
    if (rowTotals && !readBool(config, 'pivotShowGrandTotal', true)) {
      columns.forEach((column, i) => {
        if (column.total) cells[i] = null;
      });
    }
    rows.push({ id: '\u0002total', depth: 0, label: 'Total', group: false, total: true, cells });
  }

  const maxima = measures.map((_, m) =>
    rows
      .filter((row) => !row.total)
      .reduce((max, row) => {
        let best = max;
        row.cells.forEach((value, i) => {
          if (columns[i].measure === m && !columns[i].total && value !== null) best = Math.max(best, Math.abs(value));
        });
        return best;
      }, 0)
  );

  // Headers by the chart's renames, else the dataset's friendly names, else the field names.
  const named = { config, labels };
  return {
    rowHeader: rowFields.map((field) => nameOf(named, field)).join(' / '),
    columnFields: columnFields.map((field) => nameOf(named, field)),
    measures: measures.map((measure) => nameOf(named, measure.column)),
    columns,
    rows,
    share: display !== 'raw',
    maxima
  };
}

/** Header cells for one COLUMNS level: consecutive columns with the same labels so far merge into one. */
export function headerSpans(columns: IPivotColumn[], level: number): { label: string; span: number }[] {
  const spans: { label: string; span: number; key: string }[] = [];
  for (const column of columns) {
    const label = column.total ? (level === 0 ? 'Total' : '') : (column.path[level] ?? '');
    const key = column.total ? '\u0002total' : column.path.slice(0, level + 1).join(SEP);
    const last = spans[spans.length - 1];
    if (last && last.key === key) last.span += 1;
    else spans.push({ label, span: 1, key });
  }
  return spans.map(({ label, span }) => ({ label, span }));
}
