/**
 * The Ridgeline option builder (plan 04, section 3.13.8): one smoothed distribution per category, stacked
 * top to bottom on one value scale and overlapping a little, like a range of hills. Ridgeline reads rows as
 * they are (the registry's raw query mode), so the curves are worked out here, from every value.
 * ranking-and-shares.test.ts checks it with the other new category charts.
 */
import { categoryLabel, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  axisFormatter,
  baseOption,
  compareNames,
  gridPiece,
  nameOf,
  pxOf,
  readBool,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import { count, mean, mixColor, quantile, readNumberIn, refuse, type ICustomApi } from './series-grid';

/** More ridges than this would be slivers. */
export const RIDGELINE_MAX = 40;
/** Points along each curve. */
const SAMPLES = 96;

/**
 * The smoothing width for a kernel density curve: Silverman's rule of thumb (0.9 times the smaller of the
 * standard deviation and the spread of the middle half over 1.34, times n to the minus one fifth), or a
 * small share of `span` when the values don't spread at all.
 */
export function bandwidthOf(sorted: number[], span: number): number {
  const n = sorted.length;
  const average = mean(sorted);
  const sd = n > 1 ? Math.sqrt(sorted.reduce((sum, value) => sum + (value - average) ** 2, 0) / (n - 1)) : 0;
  const iqr = (quantile(sorted, 0.75) - quantile(sorted, 0.25)) / 1.34;
  const spread = Math.min(sd, iqr) || sd || iqr;
  const width = 0.9 * spread * n ** -0.2;
  return width > 0 ? width : Math.max(span / 40, Math.abs(average) / 100, 1e-9);
}

/**
 * A Gaussian kernel density estimate of `values` at each point of `at` (it integrates to one). With a
 * `floor` (zero, for values that can't go below it) each kernel is mirrored there, so the share that would
 * spill under the floor folds back and the curve meets it smoothly instead of ending in a cliff.
 */
export function density(values: number[], at: number[], bandwidth: number, floor: number | null = null): number[] {
  const scale = 1 / (values.length * bandwidth * Math.sqrt(2 * Math.PI));
  const kernel = (x: number, value: number) => Math.exp(-0.5 * ((x - value) / bandwidth) ** 2);
  return at.map((x) => {
    let sum = 0;
    for (const value of values) {
      sum += kernel(x, value);
      if (floor !== null) sum += kernel(x, 2 * floor - value);
    }
    return sum * scale;
  });
}

export interface IRidge {
  name: string;
  /** the raw category value, for the cross-filter */
  raw: unknown;
  values: number[];
  median: number;
  mean: number;
  q1: number;
  q3: number;
  min: number;
  max: number;
}

/** The ridges of a reply: one per category with its sorted values and summary numbers. */
export function ridgesOf(
  rows: Record<string, unknown>[],
  categoryColumn: string,
  valueColumn: string
): { ridges: IRidge[]; skipped: number } {
  const groups = new Map<string, { raw: unknown; values: number[] }>();
  let skipped = 0;
  for (const row of rows) {
    const value = toNumber(row[valueColumn]);
    if (value === null) {
      skipped += 1;
      continue;
    }
    const name = categoryLabel(row[categoryColumn]);
    const group = groups.get(name) ?? { raw: row[categoryColumn], values: [] };
    group.values.push(value);
    groups.set(name, group);
  }
  const ridges = [...groups].map(([name, group]) => {
    const values = [...group.values].sort((a, b) => a - b);
    return {
      name,
      raw: group.raw,
      values,
      median: quantile(values, 0.5),
      mean: mean(values),
      q1: quantile(values, 0.25),
      q3: quantile(values, 0.75),
      min: values[0],
      max: values[values.length - 1]
    };
  });
  return { ridges, skipped };
}

/**
 * Ridgeline (3.13.8): one kernel density curve per category on a shared value axis, the first ridge at the
 * top and each one rising into the one above by the overlap setting. All curves share one height scale, so
 * a tall narrow ridge really is more concentrated. A light line marks each median. Reads: x (category), y
 * (the value column), ridgelineOverlap, ridgelineSort (median, mean, name, none), ridgelineSortDir,
 * ridgelineFillOpacity, ridgelineLabelWidth, showGrid, tooltipEnabled, colors and the value format.
 */
export function ridgelineOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const categoryColumn = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!categoryColumn || !measure) return refuse('Add the category and value fields.');
  const { ridges, skipped } = ridgesOf(ctx.rows, categoryColumn, measure.alias);
  if (ridges.length === 0) {
    return skipped
      ? refuse(`${nameOf(ctx, measure.column)} doesn't hold numbers.`, ['Choose a number column for VALUES, such as an order amount.'])
      : refuse('There are no values to show for these filters.');
  }
  if (ridges.length > RIDGELINE_MAX) {
    return refuse('There are too many categories for a ridgeline.', [
      `This data has ${ridges.length}; up to ${RIDGELINE_MAX} fit. Filter it down, or choose a field with fewer values.`
    ]);
  }

  const sort = readString(config, 'ridgelineSort', 'median');
  const direction = readString(config, 'ridgelineSortDir', 'desc') === 'asc' ? 1 : -1;
  if (sort === 'median') ridges.sort((a, b) => (a.median - b.median) * direction || compareNames(a.name, b.name));
  if (sort === 'mean') ridges.sort((a, b) => (a.mean - b.mean) * direction || compareNames(a.name, b.name));
  if (sort === 'name') ridges.sort((a, b) => compareNames(a.name, b.name) * direction);

  // One x range and one height scale for every ridge.
  const low = Math.min(...ridges.map((ridge) => ridge.min));
  const high = Math.max(...ridges.map((ridge) => ridge.max));
  const span = high - low || Math.abs(high) || 1;
  // A little room past the extremes for the curves to settle, but never across zero when every value
  // sits on one side of it (a price or a count has no density below zero, and the axis would say it does).
  const from = low >= 0 ? Math.max(0, low - span * 0.06) : low - span * 0.06;
  const to = high <= 0 ? Math.min(0, high + span * 0.06) : high + span * 0.06;
  const at = Array.from({ length: SAMPLES }, (_, i) => from + ((to - from) * i) / (SAMPLES - 1));
  const floor = low >= 0 && from === 0 ? 0 : null;
  const curves = ridges.map((ridge) => density(ridge.values, at, bandwidthOf(ridge.values, span), floor));
  const peak = Math.max(...curves.flat()) || 1;
  const overlap = readNumberIn(config, 'ridgelineOverlap', 1.6, 0.3, 4);
  const heights = curves.map((curve) => curve.map((value) => (value / peak) * overlap));
  const n = ridges.length;
  const baseOf = (index: number) => n - 1 - index;

  const color = seriesColor(ctx, 0, nameOf(ctx, measure.column), measure.column);
  // Opaque tints, not see-through fills: each ridge hides the part of the one above it that it covers.
  const fill = mixColor(theme.surface, color, readNumberIn(config, 'ridgelineFillOpacity', 0.85, 0.1, 1) * 0.55);
  const format = valueFormatter(ctx, measure.column);
  const labelWidth = px(readNumberIn(config, 'ridgelineLabelWidth', 120, 48, 260));

  const renderItem = (params: { dataIndex: number }, api: ICustomApi) => {
    const index = params.dataIndex;
    const base = baseOf(index);
    const curve = heights[index];
    const points = at.map((x, k) => api.coord([x, base + curve[k]]));
    const outline = [api.coord([from, base]), ...points, api.coord([to, base])];
    const ridge = ridges[index];
    const medianAt = Math.min(
      SAMPLES - 1,
      Math.max(0, Math.round(((ridge.median - from) / (to - from)) * (SAMPLES - 1)))
    );
    const [medianX, medianTop] = api.coord([ridge.median, base + curve[medianAt]]);
    const [, medianBase] = api.coord([ridge.median, base]);
    return {
      type: 'group',
      children: [
        { type: 'polygon', shape: { points: outline }, style: { fill, stroke: color, lineWidth: 1.5 } },
        {
          type: 'line',
          silent: true,
          shape: { x1: medianX, y1: medianBase, x2: medianX, y2: medianTop },
          style: { stroke: theme.surface, lineWidth: 1.5 }
        }
      ]
    };
  };

  return {
    note: skipped ? `${count(skipped, 'row')} without a number ${skipped === 1 ? 'is' : 'are'} left out.` : null,
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, { top: 0, bottom: 0, left: 0, right: 0 }, { top: px(4) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { dataIndex: number }) => {
          const ridge = ridges[item.dataIndex];
          if (!ridge) return '';
          return tooltipHtml(ridge.name, [
            { name: 'Values', value: String(ridge.values.length), color },
            { name: 'Median', value: format(ridge.median) },
            { name: 'Middle half', value: `${format(ridge.q1)} to ${format(ridge.q3)}` },
            { name: 'Mean', value: format(ridge.mean) },
            { name: 'Range', value: `${format(ridge.min)} to ${format(ridge.max)}` }
          ]);
        }
      }),
      xAxis: valueAxis(ctx, {
        name: readString(config, 'xAxisTitle') || undefined,
        scale: true,
        showGrid: readBool(config, 'showGrid', true),
        formatter: axisFormatter(ctx, measure.column)
      }),
      yAxis: {
        type: 'value',
        min: 0,
        max: n - 1 + overlap,
        interval: 1,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: theme.muted,
          fontSize: px(11),
          verticalAlign: 'bottom',
          width: labelWidth,
          overflow: 'truncate',
          ellipsis: '…',
          formatter: (value: number) => (Number.isInteger(value) && value < n ? ridges[n - 1 - value].name : '')
        },
        splitLine: { show: true, lineStyle: { color: theme.grid } }
      },
      series: [
        {
          type: 'custom',
          id: 'ridgeline',
          name: nameOf(ctx, measure.column),
          renderItem,
          clip: false,
          encode: { x: [0, 1], y: [2, 3] },
          // Each ridge draws later than the one above it, so lower ridges sit in front.
          data: ridges.map((ridge, index) => ({
            value: [from, to, baseOf(index), baseOf(index) + overlap],
            name: ridge.name
          }))
        }
      ]
    }
  };
}
