/**
 * Pure ECharts option builders for two Part of a Whole types: Waffle and Marimekko (plan 04, sections
 * 3.13.26 and 3.13.28). Both are drawn with custom series, one per category or breakdown value so the
 * legend names them and a hover lights them up together, laid out in pixels from the drawing box.
 * ranking-and-shares.test.ts checks them.
 */
import { categoryLabel, formatPercent, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  baseOption,
  gridPiece,
  legendPiece,
  legendPositionOf,
  MAX_SERIES,
  nameOf,
  OTHER,
  pxOf,
  readBool,
  readList,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type Row
} from './option-kit';
import {
  count,
  inkOn,
  readNumberIn,
  refuse,
  shortFormatter,
  wrapLegend,
  type ICustomApi,
  type ICustomParams
} from './series-grid';

/** The parts of the custom series API these drawings use. */
/** Totals per category label, in the order the categories first came, with their raw values. */
function totalsBy(rows: Row[], column: string, valueColumn: string): Map<string, { raw: unknown; value: number }> {
  const totals = new Map<string, { raw: unknown; value: number }>();
  for (const row of rows) {
    const value = toNumber(row[valueColumn]);
    if (value === null) continue;
    const name = categoryLabel(row[column]);
    const entry = totals.get(name) ?? { raw: row[column], value: 0 };
    entry.value += value;
    totals.set(name, entry);
  }
  return totals;
}

/** Up to `max` names, largest first; past that the largest `max - 1` and the rest folded into "Other". */
function largestFirst(
  totals: Map<string, number>,
  max: number,
  order: string[] = []
): { kept: string[]; folded: Set<string> } {
  const names = [...totals.keys()].sort((a, b) => (totals.get(b) ?? 0) - (totals.get(a) ?? 0));
  const manual = order.filter((name) => names.includes(name));
  const sorted = [...manual, ...names.filter((name) => !manual.includes(name))];
  if (sorted.length <= max) return { kept: sorted, folded: new Set() };
  const kept = [...sorted].sort((a, b) => (totals.get(b) ?? 0) - (totals.get(a) ?? 0)).slice(0, max - 1);
  return {
    kept: [...sorted.filter((name) => kept.includes(name)), OTHER],
    folded: new Set(sorted.filter((name) => !kept.includes(name)))
  };
}

// ── Waffle ──────────────────────────────────────────────────────────────────────────────────────

/**
 * How many squares each value gets out of `cells`: its share rounded down, then the squares left over go to
 * the largest remainders (so the squares always add up to the whole grid).
 */
export function waffleCounts(values: number[], cells: number): number[] {
  const total = values.reduce((sum, value) => sum + value, 0);
  if (!total) return values.map(() => 0);
  const exact = values.map((value) => (value / total) * cells);
  const counts = exact.map(Math.floor);
  let left = cells - counts.reduce((sum, value) => sum + value, 0);
  const byRemainder = exact.map((value, i) => ({ i, rest: value - Math.floor(value) })).sort((a, b) => b.rest - a.rest);
  for (const { i } of byRemainder) {
    if (left <= 0) break;
    counts[i] += 1;
    left -= 1;
  }
  return counts;
}

/**
 * Waffle (3.13.26): a grid of squares (10 by 10 by default, so a square is 1%) split by each category's
 * share, largest first; the legend gives every share and the caption says what one square is worth.
 * Reads: x, y, waffleRows, waffleColumns, waffleShape (square, circle), waffleGap, waffleRadius,
 * waffleDirection (column, row), waffleShowCaption, legendPosition (bottom, none), tooltipEnabled,
 * colors, seriesOrder and the value format.
 */
export function waffleOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const category = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!category || !measure) return refuse('Add the category and value fields.');
  const totals = totalsBy(ctx.rows, category, measure.alias);
  const negative = [...totals.values()].filter((entry) => entry.value < 0).length;
  if (negative) {
    return refuse("A waffle can't show negative values.", [
      `${count(negative, 'category')} ${negative === 1 ? 'is' : 'are'} below zero. Filter ${negative === 1 ? 'it' : 'them'} out, or show this data as a Bar chart.`
    ]);
  }
  const positive = new Map(
    [...totals].filter(([, entry]) => entry.value > 0).map(([name, entry]) => [name, entry.value])
  );
  if (positive.size === 0) return refuse('There is nothing above zero to draw as a waffle.');

  const { kept, folded } = largestFirst(positive, MAX_SERIES, readList(config, 'seriesOrder'));
  const parts = kept.map((name) => ({
    name,
    raw: totals.get(name)?.raw,
    value:
      name === OTHER && folded.size
        ? [...folded].reduce((sum, item) => sum + (positive.get(item) ?? 0), 0)
        : (positive.get(name) ?? 0)
  }));
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  const rows = Math.round(readNumberIn(config, 'waffleRows', 10, 2, 30));
  const columns = Math.round(readNumberIn(config, 'waffleColumns', 10, 2, 30));
  const cells = rows * columns;
  const counts = waffleCounts(
    parts.map((part) => part.value),
    cells
  );
  // Each part fills the squares after the parts before it.
  const firstCell = counts.map((_, i) => counts.slice(0, i).reduce((sum, n) => sum + n, 0));

  const format = valueFormatter(ctx, measure.column);
  const share = (value: number) => formatPercent(total ? value / total : 0);
  const circle = config.waffleShape === 'circle';
  const gap = px(readNumberIn(config, 'waffleGap', 2, 0, 12));
  const radius = px(readNumberIn(config, 'waffleRadius', 2, 0, 20));
  const byRow = config.waffleDirection === 'row';
  const position = legendPositionOf(config, 'bottom') === 'none' ? 'none' : 'bottom';
  const names = parts.map((part) => part.name);
  const { legend, room } = legendPiece(ctx, names, position, circle ? 'circle' : 'roundRect');
  if (names.length >= 2 && position !== 'none') {
    const shares = new Map(parts.map((part) => [part.name, share(part.value)]));
    const label = (name: string) => `${name}  ${shares.get(name) ?? ''}`;
    legend.formatter = label;
    wrapLegend(ctx, legend, room, names.map(label));
  }
  const captionText = `Each ${circle ? 'dot' : 'square'} is ${formatPercent(1 / cells, { decimals: cells === 100 ? 0 : 1 })} of the total, about ${shortFormatter(ctx, measure.column)(total / cells)}`;
  // In a short or narrow box (a dashboard tile) the caption gives its room to the squares; the tooltip
  // still gives every value.
  const box = ctx.size ?? { width: 900, height: 420 };
  const caption =
    readBool(config, 'waffleShowCaption', true) &&
    box.height >= px(200) &&
    box.width >= captionText.length * px(6) + px(16);
  const captionRoom = caption ? px(22) : 0;
  const colors = parts.map((part, i) => seriesColor(ctx, i, part.name));

  const renderItem = (_params: unknown, api: ICustomApi) => {
    const k = api.value(0);
    const width = api.getWidth();
    const height = api.getHeight();
    const top = px(4);
    const areaW = width - px(16);
    const areaH = height - top - room.bottom - captionRoom - px(8);
    const size = Math.max(2, Math.min((areaW - gap * (columns - 1)) / columns, (areaH - gap * (rows - 1)) / rows));
    const gridW = columns * size + gap * (columns - 1);
    const gridH = rows * size + gap * (rows - 1);
    const x0 = (width - gridW) / 2;
    const y0 = top + Math.max(0, (areaH - gridH) / 2);
    const row = byRow ? Math.floor(k / columns) : k % rows;
    const column = byRow ? k % columns : Math.floor(k / rows);
    const x = x0 + column * (size + gap);
    const y = y0 + row * (size + gap);
    const color = colors[api.value(1)];
    return circle
      ? { type: 'circle', shape: { cx: x + size / 2, cy: y + size / 2, r: size / 2 }, style: { fill: color } }
      : // Rounding at most a quarter of the side, so small squares stay squares rather than turning into dots.
        {
          type: 'rect',
          shape: { x, y, width: size, height: size, r: Math.min(radius, size / 4) },
          style: { fill: color }
        };
  };

  const series = parts.map((part, i) => ({
    type: 'custom',
    id: `waffle-${i}`,
    name: part.name,
    color: colors[i],
    renderItem,
    coordinateSystem: 'none',
    emphasis: { focus: 'series' },
    data: Array.from({ length: counts[i] }, (_, j) => ({ value: [firstCell[i] + j, i], name: part.name }))
  }));
  const under = parts.filter((_, i) => counts[i] === 0).map((part) => part.name);
  const graphic = caption
    ? [
        {
          type: 'text',
          left: 'center',
          bottom: room.bottom + px(6),
          silent: true,
          style: {
            text: captionText,
            fill: theme.muted,
            fontSize: px(11)
          }
        }
      ]
    : [];

  return {
    note: under.length
      ? `${under.join(', ')} ${under.length === 1 ? 'is' : 'are'} under one square, so ${under.length === 1 ? 'it gets' : 'they get'} none.`
      : null,
    option: {
      ...baseOption(ctx),
      legend: { ...legend, selectedMode: false },
      graphic,
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { seriesIndex: number; color: string }) => {
          const part = parts[item.seriesIndex];
          if (!part) return '';
          const rows = [
            { name: nameOf(ctx, measure.column), value: format(part.value), color: item.color },
            { name: 'Share of the total', value: share(part.value) },
            { name: circle ? 'Dots' : 'Squares', value: `${counts[item.seriesIndex]} of ${cells}` }
          ];
          if (part.name === OTHER && folded.size)
            rows.push({ name: 'Made up of', value: count(folded.size, 'category') });
          return tooltipHtml(part.name, rows);
        }
      }),
      series
    }
  };
}

// ── Marimekko ───────────────────────────────────────────────────────────────────────────────────

/** Columns past this fold into "Other": thinner ones could not be told apart. */
export const MARIMEKKO_MAX_COLUMNS = 12;

export interface IMekko {
  columns: { name: string; total: number; start: number; share: number }[];
  rows: string[];
  /** value[column][row] */
  values: number[][];
  total: number;
}

/** The columns (largest first, each a share of the total) and the rows (largest overall at the bottom). */
export function mekkoOf(
  data: Row[],
  columnKey: string,
  rowKey: string,
  valueKey: string,
  order: string[] = []
): IMekko | { negative: number } {
  const byColumn = new Map<string, number>();
  const byRow = new Map<string, number>();
  const cells = new Map<string, number>();
  let negative = 0;
  for (const row of data) {
    const value = toNumber(row[valueKey]);
    if (value === null) continue;
    if (value < 0) {
      negative += 1;
      continue;
    }
    const column = categoryLabel(row[columnKey]);
    const line = categoryLabel(row[rowKey]);
    byColumn.set(column, (byColumn.get(column) ?? 0) + value);
    byRow.set(line, (byRow.get(line) ?? 0) + value);
    cells.set(`${column}\u0001${line}`, (cells.get(`${column}\u0001${line}`) ?? 0) + value);
  }
  if (negative) return { negative };
  const columnFold = largestFirst(byColumn, MARIMEKKO_MAX_COLUMNS);
  const rowFold = largestFirst(byRow, MAX_SERIES, order);
  const columnOf = (name: string) => (columnFold.folded.has(name) ? OTHER : name);
  const rowOf = (name: string) => (rowFold.folded.has(name) ? OTHER : name);
  const values = columnFold.kept.map(() => rowFold.kept.map(() => 0));
  for (const [key, value] of cells) {
    const [column, line] = key.split('\u0001');
    values[columnFold.kept.indexOf(columnOf(column))][rowFold.kept.indexOf(rowOf(line))] += value;
  }
  const totals = values.map((line) => line.reduce((sum, value) => sum + value, 0));
  const total = totals.reduce((sum, value) => sum + value, 0);
  let start = 0;
  const columns = columnFold.kept.map((name, c) => {
    const share = total ? totals[c] / total : 0;
    const column = { name, total: totals[c], start, share };
    start += share;
    return column;
  });
  return { columns, rows: rowFold.kept, values, total };
}

/**
 * Marimekko (3.13.28): one column per COLUMNS value, as wide as its share of the total, split into
 * segments by ROWS value, each as tall as its share within the column. Shares are written in segments and
 * under columns that are wide enough, and every share is in the tooltip. Reads: x, series, y, marimekkoGap,
 * marimekkoShowPercentAxis, marimekkoLabelMinWidth, legendPosition (bottom, none), tooltipEnabled,
 * colors, seriesOrder and the value format.
 */
export function marimekkoOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const columnKey = firstDim(plan, 'x');
  const rowKey = firstDim(plan, 'series');
  const measure = valueColumns(plan, 'y')[0];
  if (!columnKey || !rowKey || !measure) return refuse('Add the category, breakdown and value fields.');
  const built = mekkoOf(ctx.rows, columnKey, rowKey, measure.alias, readList(config, 'seriesOrder'));
  if ('negative' in built) {
    return refuse("A Marimekko can't show negative values.", [
      `${count(built.negative, 'row')} ${built.negative === 1 ? 'is' : 'are'} below zero. Widths and heights are shares of a total, so filter them out or show this data as a Bar chart.`
    ]);
  }
  if (!built.total) return refuse('There is nothing above zero to draw as a Marimekko.');

  const format = valueFormatter(ctx, measure.column);
  const gap = px(readNumberIn(config, 'marimekkoGap', 2, 0, 12));
  const minWidth = px(readNumberIn(config, 'marimekkoLabelMinWidth', 48, 0, 400));
  const axis = readBool(config, 'marimekkoShowPercentAxis', true);
  const colors = built.rows.map((name, r) => seriesColor(ctx, r, name));
  const position = legendPositionOf(config, 'bottom') === 'none' ? 'none' : 'bottom';
  const { legend, room } = legendPiece(ctx, built.rows, position, 'roundRect');
  wrapLegend(ctx, legend, room, built.rows);

  // Each row series draws its segment in every column; rows stack from the bottom, largest first.
  const segments = built.rows.map((_, r) =>
    built.columns.map((column, c) => {
      const columnTotal = column.total || 1;
      const below = built.values[c].slice(0, r).reduce((sum, value) => sum + value, 0) / columnTotal;
      return [column.start, column.start + column.share, below, below + built.values[c][r] / columnTotal];
    })
  );
  const renderSegment = (params: ICustomParams, api: ICustomApi) => {
    const [x0, yTop] = api.coord([api.value(0), api.value(3)]);
    const [x1, yBottom] = api.coord([api.value(1), api.value(2)]);
    const width = x1 - x0 - gap;
    const height = yBottom - yTop - gap;
    if (width <= 0.5 || height <= 0.5) return null;
    const shareText = formatPercent(api.value(3) - api.value(2), { decimals: 0 });
    const fill = colors[params.seriesIndex] ?? theme.series[0];
    const fits = width >= Math.max(minWidth, px(30)) && height >= px(18);
    return {
      type: 'rect',
      shape: { x: x0 + gap / 2, y: yTop + gap / 2, width, height },
      style: { fill },
      textContent: fits
        ? { style: { text: shareText, fill: inkOn(fill), fontSize: px(11), fontWeight: 500 } }
        : undefined,
      textConfig: fits ? { position: 'inside' } : undefined
    };
  };
  const renderColumnLabel = (params: ICustomParams, api: ICustomApi) => {
    const [x0] = api.coord([api.value(0), 0]);
    const [x1] = api.coord([api.value(1), 0]);
    const width = x1 - x0 - gap;
    const column = built.columns[params.dataIndex];
    if (!column || width < Math.max(minWidth, px(24))) return null;
    return {
      type: 'text',
      silent: true,
      style: {
        text: `${column.name}\n${formatPercent(column.share, { decimals: 0 })}`,
        x: x0 + gap / 2 + width / 2,
        y: params.coordSys.y + params.coordSys.height + px(6),
        align: 'center',
        verticalAlign: 'top',
        width,
        overflow: 'truncate',
        ellipsis: '…',
        fill: theme.muted,
        fontSize: px(11),
        lineHeight: px(14)
      }
    };
  };

  const series: Record<string, unknown>[] = built.rows.map((name, r) => ({
    type: 'custom',
    id: `marimekko-${r}`,
    name,
    color: colors[r],
    renderItem: renderSegment,
    encode: { x: [0, 1], y: [2, 3] },
    emphasis: { focus: 'series' },
    data: segments[r].map((value, c) => ({ value, name: built.columns[c].name }))
  }));
  series.push({
    type: 'custom',
    id: 'marimekko-columns',
    silent: true,
    tooltip: { show: false },
    renderItem: renderColumnLabel,
    clip: false,
    encode: { x: [0, 1], y: [2, 2] },
    data: built.columns.map((column) => [column.start, column.start + column.share, 0])
  });

  return {
    option: {
      ...baseOption(ctx),
      legend,
      grid: gridPiece(ctx, room, { bottom: px(34), left: axis ? 0 : px(4) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { seriesIndex: number; dataIndex: number; color: string }) => {
          const column = built.columns[item.dataIndex];
          const row = built.rows[item.seriesIndex];
          if (!column || row === undefined) return '';
          const value = built.values[item.dataIndex][item.seriesIndex];
          return tooltipHtml(`${column.name} - ${row}`, [
            { name: nameOf(ctx, measure.column), value: format(value), color: item.color },
            { name: `Share of ${column.name}`, value: formatPercent(column.total ? value / column.total : 0) },
            { name: 'Share of the total', value: formatPercent(value / built.total) },
            { name: `${column.name}, share of the total`, value: formatPercent(column.share) }
          ]);
        }
      }),
      xAxis: { type: 'value', min: 0, max: 1, show: false },
      yAxis: axis
        ? valueAxis(ctx, {
            min: 0,
            max: 1,
            showGrid: false,
            formatter: (tick: number) => formatPercent(tick, { decimals: 0 })
          })
        : { type: 'value', min: 0, max: 1, show: false },
      series
    }
  };
}
