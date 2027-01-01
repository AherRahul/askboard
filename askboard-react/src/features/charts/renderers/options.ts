/**
 * Pure ECharts option builders for the drawn chart types (plan 04, section 3.13; Batch A).
 *
 * Each builder takes the render context (reply rows, config, theme, locale) and returns the option to draw,
 * or a message to show instead. They hold no state and touch no DOM, so options.test.ts checks them
 * directly. This file has Bar and Line and the X-by-Y series they share (buildXY); Scatter and Bubble are in
 * options-scatter.ts. options-parts.ts has Pie and Funnel, re-exported here; Waterfall and Gauge are in
 * options-waterfall.ts and options-gauge.ts.
 */
import { categoryLabel, crossesYears, dateValue, formatDate, formatPercent, looksLikeDates, toNumber } from '../format';
import { firstDim, planColumns, valueColumns, type IMeasureColumn } from './columns';
import {
  addsUp,
  axisFormatter,
  baseOption,
  categoryAxis,
  foldGroups,
  gridPiece,
  largestGroups,
  leftOutNote,
  legendPiece,
  legendPositionOf,
  MAX_SERIES,
  nameOf,
  OTHER,
  pxOf,
  readBool,
  readList,
  readNumber,
  readString,
  referenceLines,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type Row
} from './option-kit';

export * from './options-parts';

const DAY_MS = 86_400_000;

/** The shortest step of each time grain, as the time axis's smallest tick spacing. */
const GRAIN_MS: Record<string, number> = {
  day: DAY_MS,
  week: 7 * DAY_MS,
  month: 28 * DAY_MS,
  quarter: 89 * DAY_MS,
  year: 365 * DAY_MS
};

// ── Shared: categories and series of an X-by-Y chart ───────────────────────────────────────────

export interface IXYSeries {
  name: string;
  measure: IMeasureColumn;
  /** the SERIES value this line or bar belongs to, or null without a SERIES field */
  group: string | null;
  /** one value per category, null where the reply has no row */
  values: (number | null)[];
  color: string;
}

export interface IXY {
  xColumn: string;
  xValues: unknown[];
  labels: string[];
  /** X holds dates: Line draws a time axis */
  dates: boolean;
  grain: string | null;
  withYear: boolean;
  measures: IMeasureColumn[];
  series: IXYSeries[];
  /** SERIES values left out, not summed into "Other", because a measure doesn't add up (see addsUp) */
  dropped: number;
}

function keyOf(value: unknown): string {
  return value === null || value === undefined ? '\u0000' : String(value);
}

/** "#003edd" with an alpha, as rgba() text. */
export function withAlpha(hex: string, alpha: number): string {
  const full = hex.length === 4 ? `#${hex[1]}${hex[1]}${hex[2]}${hex[2]}${hex[3]}${hex[3]}` : hex;
  const value = Number.parseInt(full.slice(1), 16);
  if (Number.isNaN(value)) return hex;
  return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`;
}

/**
 * The categories (X values in the order the rows came back) and one series per measure, or per SERIES
 * value and measure ("<value> - <measure>" when there are several measures). Series values are named A to
 * Z, dates in date order (or in `seriesOrder`); past eight series the smallest fold into "Other".
 */
export function buildXY(ctx: IRenderContext): IXY | null {
  const { config, rows } = ctx;
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const xColumn = firstDim(plan, 'x');
  const groupColumn = firstDim(plan, 'series');
  const measures = valueColumns(plan, 'y');
  if (!xColumn || measures.length === 0) return null;

  const xIndex = new Map<string, number>();
  const xValues: unknown[] = [];
  for (const row of rows) {
    const key = keyOf(row[xColumn]);
    if (!xIndex.has(key)) {
      xIndex.set(key, xValues.length);
      xValues.push(row[xColumn]);
    }
  }
  const dates = looksLikeDates(xValues);
  const grains = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const grain = grains[xColumn] ?? (dates ? 'day' : null);
  const withYear = dates && (grain === 'day' || grain === 'week') && crossesYears(xValues);
  const labels = xValues.map((value) => categoryLabel(value, dates ? grain : null, withYear));

  // A SERIES field of dates reads by its time grain ("Q2 2026", not "1 Apr 2026"), like X; days and weeks
  // keep their year, so two years' "1 Apr" stay two series.
  const groupGrain = groupColumn ? (grains[groupColumn] ?? null) : null;
  const groupOf = (row: Row): string | null => (groupColumn ? categoryLabel(row[groupColumn], groupGrain, true) : null);
  let kept: (string | null)[] = [null];
  let folded = new Set<string>();
  let dropped = 0;
  if (groupColumn) {
    const totals = new Map<string, number>();
    const when = new Map<string, number>();
    for (const row of rows) {
      const group = groupOf(row) as string;
      totals.set(group, (totals.get(group) ?? 0) + Math.abs(toNumber(row[measures[0].alias]) ?? 0));
      const at = dateValue(row[groupColumn]);
      if (at !== null && !when.has(group)) when.set(group, at);
    }
    // Series of dates go in date order (after any `seriesOrder`), not A to Z ("Q1 2026" after "Q4 2025").
    const byDate = [...when.keys()].sort((a, b) => (when.get(a) ?? 0) - (when.get(b) ?? 0));
    const perMeasure = Math.max(1, Math.floor(MAX_SERIES / measures.length));
    const order = [...new Set([...readList(config, 'seriesOrder'), ...byDate])];
    if (measures.every((measure) => addsUp(ctx, measure))) {
      const fold = foldGroups(totals, perMeasure, order);
      kept = fold.kept;
      folded = fold.folded;
    } else {
      // Two departments' 93% and 92% attendance are not 185%: keep the largest series, leave the rest out.
      const largest = largestGroups(totals, perMeasure, order);
      kept = largest.kept;
      dropped = largest.dropped;
    }
  }

  const series: IXYSeries[] = [];
  const byKey = new Map<string, IXYSeries>();
  for (const group of kept) {
    for (const measure of measures) {
      const label = nameOf(ctx, measure.column);
      const name = group === null ? label : measures.length > 1 ? `${group} - ${label}` : group;
      const item: IXYSeries = { name, measure, group, values: xValues.map(() => null), color: '' };
      series.push(item);
      byKey.set(`${group ?? ''}\u0001${measure.alias}`, item);
    }
  }
  for (const row of rows) {
    const at = xIndex.get(keyOf(row[xColumn]));
    if (at === undefined) continue;
    let group = groupOf(row);
    if (group !== null && folded.has(group)) group = OTHER;
    for (const measure of measures) {
      const item = byKey.get(`${group ?? ''}\u0001${measure.alias}`);
      const value = toNumber(row[measure.alias]);
      if (!item || value === null) continue;
      item.values[at] = (item.values[at] ?? 0) + value;
    }
  }
  series.forEach((item, index) => {
    item.color = seriesColor(ctx, index, item.group ?? item.name, item.name, item.measure.column);
  });
  return { xColumn, xValues, labels, dates, grain, withYear, measures, series, dropped };
}

function waiting(title: string): IBuilt {
  return { option: null, message: { title } };
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function stackModeOf(config: Record<string, unknown>): 'grouped' | 'stacked' | 'percent' {
  if (config.stackMode === 'percent' || config.stackMode === 'stacked' || config.stackMode === 'grouped') {
    return config.stackMode;
  }
  return config.stacked === true ? 'stacked' : 'grouped';
}

/** A soft fill under a line, fading to nothing. */
function fade(color: string, alpha: number) {
  return {
    type: 'linear',
    x: 0,
    y: 0,
    x2: 0,
    y2: 1,
    colorStops: [
      { offset: 0, color: withAlpha(color, alpha) },
      { offset: 1, color: withAlpha(color, 0) }
    ]
  };
}

interface ITooltipPoint {
  seriesName: string;
  seriesId?: string;
  color: string;
  dataIndex: number;
  value: unknown;
  data: unknown;
}

// ── Bar ─────────────────────────────────────────────────────────────────────────────────────────

/**
 * Bar (3.13.29): grouped, stacked or 100% stacked bars, upright or horizontal. Bar ends away from the
 * baseline are rounded (`barRadius`), only the outer end of a stack; stacked parts keep a 2 px gap in the
 * surface colour. Reads: x, y, series, horizontal, stackMode/stacked, barWidth, barRadius, showDataLabels,
 * showGrid, legendPosition, tooltipEnabled, colors, seriesOrder, xAxisTitle, yAxisTitle, logScale,
 * labelRotation, yMin, yMax, referenceLines, yFormat, currencyCode, yDecimals.
 */
export function barOption(ctx: IRenderContext): IBuilt {
  const xy = buildXY(ctx);
  if (!xy) return waiting('Add an X axis field and a Y metric.');
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const horizontal = readBool(config, 'horizontal', false);
  const mode = stackModeOf(config);
  const stacked = mode !== 'grouped' && xy.series.length > 1;
  const percent = stacked && mode === 'percent';
  const log = readBool(config, 'logScale', false) && !percent;
  const first = xy.measures[0];
  const format = valueFormatter(ctx, first.column);
  const radius = px(Math.max(0, readNumber(config, 'barRadius') ?? 4));
  const width = clamp(readNumber(config, 'barWidth') ?? 0.7, 0.1, 1);
  const showLabels = readBool(config, 'showDataLabels', false);

  const totals = xy.labels.map((_, i) => xy.series.reduce((sum, item) => sum + Math.abs(item.values[i] ?? 0), 0));
  const outerOf = (i: number, positive: boolean): number => {
    for (let s = xy.series.length - 1; s >= 0; s -= 1) {
      const value = xy.series[s].values[i] ?? 0;
      if (positive ? value > 0 : value < 0) return s;
    }
    return -1;
  };
  const tops = xy.labels.map((_, i) => outerOf(i, true));
  const bottoms = xy.labels.map((_, i) => outerOf(i, false));
  const corners = (value: number): number[] => {
    if (value >= 0) return horizontal ? [0, radius, radius, 0] : [radius, radius, 0, 0];
    return horizontal ? [radius, 0, 0, radius] : [0, 0, radius, radius];
  };
  // Several measures split by SERIES stack per measure; otherwise everything shares one stack.
  const stackOf = (item: IXYSeries): string =>
    xy.measures.length > 1 && item.group !== null ? item.measure.alias : 'all';

  const series = xy.series.map((item, s) => ({
    type: 'bar',
    name: item.name,
    stack: stacked ? stackOf(item) : undefined,
    barCategoryGap: `${Math.round((1 - width) * 100)}%`,
    barGap: stacked ? undefined : '12%',
    itemStyle: { color: item.color, borderColor: stacked ? theme.surface : undefined, borderWidth: stacked ? 1 : 0 },
    emphasis: { focus: 'series' },
    label: {
      show: showLabels,
      position: stacked ? 'inside' : horizontal ? 'right' : 'top',
      color: stacked ? '#ffffff' : theme.ink,
      fontSize: px(11),
      formatter: (point: { data: { raw?: number; value?: number } }) =>
        percent ? formatPercent(point.data.value ?? 0, { decimals: 0 }) : format(point.data.raw)
    },
    data: item.values.map((value, i) => {
      if (value === null || (log && value <= 0)) return { value: '-', raw: null };
      const shown = percent ? (totals[i] ? value / totals[i] : 0) : value;
      const outer = !stacked || (value > 0 ? tops[i] === s : bottoms[i] === s);
      return { value: shown, raw: value, itemStyle: radius && outer ? { borderRadius: corners(value) } : undefined };
    }),
    markLine: s === 0 ? (referenceLines(ctx, horizontal, format) ?? undefined) : undefined
  }));

  const { legend, room } = legendPiece(
    ctx,
    xy.series.map((item) => item.name),
    legendPositionOf(config),
    'roundRect'
  );
  const category = categoryAxis(ctx, xy.labels, {
    name: readString(config, 'xAxisTitle') || undefined,
    rotate: readNumber(config, 'labelRotation') ?? 0,
    inverse: horizontal,
    labelWidth: horizontal ? px(120) : undefined
  });
  const value = valueAxis(ctx, {
    name: readString(config, 'yAxisTitle') || undefined,
    log,
    min: percent ? 0 : readNumber(config, 'yMin'),
    max: percent ? 1 : readNumber(config, 'yMax'),
    showGrid: readBool(config, 'showGrid', true),
    formatter: percent ? (tick: number) => formatPercent(tick, { decimals: 0 }) : axisFormatter(ctx, first.column)
  });

  return {
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, room),
      legend,
      tooltip: tooltipPiece(ctx, {
        trigger: 'axis',
        axisPointer: { type: 'shadow', shadowStyle: { color: theme.grid, opacity: 0.5 } },
        formatter: (points: ITooltipPoint[]) => {
          const at = points[0]?.dataIndex ?? 0;
          const rows = points
            .filter((point) => (point.data as { raw?: number | null }).raw !== null)
            .map((point) => {
              const raw = (point.data as { raw: number }).raw;
              const share = percent && totals[at] ? ` (${formatPercent(raw / totals[at])})` : '';
              return { name: point.seriesName, value: format(raw) + share, color: point.color };
            });
          return tooltipHtml(xy.labels[at] ?? '', rows);
        }
      }),
      xAxis: horizontal ? value : category,
      yAxis: horizontal ? category : value,
      series
    },
    note: xy.dropped ? leftOutNote(xy.series.length / xy.measures.length, xy.dropped) : null
  };
}

// ── Line ────────────────────────────────────────────────────────────────────────────────────────

/** Least squares through (x, y) points: the y at each x asked for. */
export function trendLine(points: [number, number][], at: number[]): number[] | null {
  if (points.length < 2) return null;
  const n = points.length;
  const sumX = points.reduce((sum, [x]) => sum + x, 0);
  const sumY = points.reduce((sum, [, y]) => sum + y, 0);
  const sumXY = points.reduce((sum, [x, y]) => sum + x * y, 0);
  const sumXX = points.reduce((sum, [x]) => sum + x * x, 0);
  const denominator = n * sumXX - sumX * sumX;
  if (denominator === 0) return null;
  const slope = (n * sumXY - sumX * sumY) / denominator;
  const intercept = (sumY - slope * sumX) / n;
  return at.map((x) => intercept + slope * x);
}

function mergeMarks(...parts: (Record<string, unknown> | null | undefined)[]): Record<string, unknown> | undefined {
  const present = parts.filter((part): part is Record<string, unknown> => Boolean(part));
  if (present.length === 0) return undefined;
  const data = present.flatMap((part) => (part.data as unknown[]) ?? []);
  return { ...present[0], data };
}

/**
 * Line (3.13.1): one 2 px line per measure or SERIES value, on a time axis when X holds dates. Reads: x, y,
 * series, timeGrains, lineInterpolation (linear, monotone, step, basis), showMarkers, showDataLabels,
 * areaFill, nullValueMode (zero, gap, connect, ignore), averageLine, trendLineEnabled, highlightLatest,
 * highlightMinMax, annotationX, referenceLines, showGrid, legendPosition (top, bottom, none),
 * tooltipEnabled, colors, seriesOrder, xAxisTitle, yAxisTitle, logScale, labelRotation, yMin, yMax and the
 * value format.
 */
export function lineOption(ctx: IRenderContext): IBuilt {
  const xy = buildXY(ctx);
  if (!xy) return waiting('Add an X axis field and a Y metric.');
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const time = xy.dates;
  const first = xy.measures[0];
  const format = valueFormatter(ctx, first.column);
  const interpolation = readString(config, 'lineInterpolation', 'monotone');
  const nullMode = readString(config, 'nullValueMode', 'gap');
  const markers = readBool(config, 'showMarkers', false);
  const area = readBool(config, 'areaFill', false);
  const log = readBool(config, 'logScale', false);
  const single = xy.series.length === 1;
  const xNumbers = xy.xValues.map((value, i) => (time ? (dateValue(value) ?? i) : i));
  // On a time axis the points go in date order whatever the sort.
  const order = xy.xValues.map((_, i) => i);
  if (time) order.sort((a, b) => xNumbers[a] - xNumbers[b]);
  const xAt = (i: number): number | string => (time ? xNumbers[i] : i);

  const annotation = readString(config, 'annotationX');
  let annotationAt: number | null = null;
  if (annotation) {
    if (time) annotationAt = dateValue(annotation);
    else {
      const found = xy.labels.findIndex((label, i) => label === annotation || String(xy.xValues[i]) === annotation);
      annotationAt = found >= 0 ? found : null;
    }
  }

  const series: Record<string, unknown>[] = [];
  xy.series.forEach((item, s) => {
    const values = item.values.map((value) => (value === null && nullMode === 'zero' ? 0 : value));
    const present = order.filter((i) => values[i] !== null && !(log && (values[i] as number) <= 0));
    const has = new Set(present);
    const drop = nullMode === 'connect' || nullMode === 'ignore';
    const data = time
      ? order.filter((i) => !drop || has.has(i)).map((i) => [xNumbers[i], has.has(i) ? values[i] : null])
      : values.map((value, i) => (has.has(i) ? value : '-'));
    const last = present[present.length - 1];
    const marks: Record<string, unknown>[] = [];
    if (readBool(config, 'highlightLatest', false) && last !== undefined) {
      marks.push({
        coord: [xAt(last), values[last]],
        value: values[last],
        symbol: 'circle',
        symbolSize: px(12),
        itemStyle: { color: item.color, borderColor: theme.surface, borderWidth: 2 },
        label: { show: true, position: 'top', color: theme.ink, fontWeight: 600, formatter: format(values[last]) }
      });
    }
    if (readBool(config, 'highlightMinMax', false)) {
      for (const type of ['max', 'min']) {
        marks.push({
          type,
          symbol: 'circle',
          symbolSize: px(10),
          itemStyle: { color: item.color, borderColor: theme.surface, borderWidth: 2 },
          label: {
            show: true,
            position: type === 'max' ? 'top' : 'bottom',
            color: theme.ink,
            formatter: (point: { value: unknown }) => format(point.value)
          }
        });
      }
    }
    const average = readBool(config, 'averageLine', false)
      ? {
          silent: true,
          symbol: 'none',
          label: { color: theme.muted, fontSize: px(11), position: 'insideEndTop' },
          data: [
            {
              type: 'average',
              lineStyle: { color: item.color, type: 'dashed', width: 1.5 },
              label: { formatter: (point: { value: unknown }) => `Average ${format(point.value)}` }
            }
          ]
        }
      : null;
    const annotate =
      s === 0 && annotationAt !== null
        ? {
            silent: true,
            symbol: 'none',
            label: { color: theme.muted, fontSize: px(11), position: 'insideEndTop' },
            data: [
              {
                xAxis: annotationAt,
                lineStyle: { color: theme.muted, type: 'dashed' },
                label: { formatter: annotation }
              }
            ]
          }
        : null;
    const showSymbol = markers || present.length === 1;
    series.push({
      type: 'line',
      id: `line-${s}`,
      name: item.name,
      color: item.color,
      data,
      smooth: interpolation === 'monotone' ? 0.5 : interpolation === 'basis' ? 0.6 : false,
      smoothMonotone: interpolation === 'monotone' ? 'x' : undefined,
      step: interpolation === 'step' ? 'middle' : false,
      connectNulls: nullMode === 'connect' || nullMode === 'ignore',
      showSymbol,
      symbol: 'circle',
      symbolSize: px(8),
      lineStyle: { width: 2, color: item.color },
      itemStyle: { color: theme.surface, borderColor: item.color, borderWidth: 2 },
      areaStyle: area || single ? { color: fade(item.color, area ? 0.24 : 0.1) } : undefined,
      emphasis: { focus: 'series', scale: 1.25 },
      label: {
        show: readBool(config, 'showDataLabels', false),
        position: 'top',
        color: theme.ink,
        fontSize: px(11),
        formatter: (point: { value: unknown }) => format(Array.isArray(point.value) ? point.value[1] : point.value)
      },
      markPoint: marks.length ? { data: marks } : undefined,
      markLine: mergeMarks(s === 0 ? referenceLines(ctx, false, format) : null, average, annotate)
    });
    if (readBool(config, 'trendLineEnabled', false)) {
      const points = present.map((i): [number, number] => [time ? xNumbers[i] : i, values[i] as number]);
      const at = time ? [xNumbers[order[0]], xNumbers[order[order.length - 1]]] : xy.xValues.map((_, i) => i);
      const fitted = trendLine(points, at);
      if (fitted) {
        series.push({
          type: 'line',
          id: `trend-${s}`,
          name: `${item.name} trend`,
          data: time ? at.map((x, i) => [x, fitted[i]]) : fitted,
          showSymbol: false,
          silent: true,
          lineStyle: { width: 1.5, type: 'dashed', color: item.color, opacity: 0.8 },
          itemStyle: { color: item.color },
          tooltip: { show: false },
          z: 1
        });
      }
    }
  });

  const position =
    legendPositionOf(config) === 'left' || legendPositionOf(config) === 'right' ? 'bottom' : legendPositionOf(config);
  const { legend, room } = legendPiece(
    ctx,
    xy.series.map((item) => item.name),
    position
  );
  const xName = readString(config, 'xAxisTitle') || undefined;
  const xAxis = time
    ? {
        type: 'time',
        // No tick finer than the grain: monthly points would otherwise get ticks every few days, all
        // labelled with the same month ("Jan 26 Jan 26 Jan 26").
        minInterval: GRAIN_MS[xy.grain ?? 'day'] ?? GRAIN_MS.day,
        axisLine: { show: true, lineStyle: { color: theme.axis } },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: {
          color: theme.muted,
          fontSize: px(11),
          hideOverlap: true,
          rotate: readNumber(config, 'labelRotation') ?? 0,
          formatter: (tick: number) => formatDate(tick, xy.grain === 'day' || !xy.grain ? 'day' : xy.grain, xy.withYear)
        },
        ...(xName
          ? {
              name: xName,
              nameLocation: 'middle',
              nameGap: px(30),
              nameTextStyle: { color: theme.muted, fontSize: px(12) }
            }
          : {})
      }
    : categoryAxis(ctx, xy.labels, {
        name: xName,
        rotate: readNumber(config, 'labelRotation') ?? 0,
        boundaryGap: false
      });
  const yMin = readNumber(config, 'yMin');
  const yMax = readNumber(config, 'yMax');

  return {
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, room),
      legend,
      tooltip: tooltipPiece(ctx, {
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: theme.muted, type: 'dashed' } },
        formatter: (points: ITooltipPoint[]) => {
          const shown = points.filter((point) => !String(point.seriesId ?? '').startsWith('trend-'));
          const head = shown[0];
          if (!head) return '';
          const title = time
            ? formatDate((head.value as [number, unknown])[0], xy.grain ?? 'day', true)
            : (xy.labels[head.dataIndex] ?? '');
          const rows = shown
            .map((point) => ({ point, value: Array.isArray(point.value) ? point.value[1] : point.value }))
            .filter(({ value }) => value !== null && value !== '-' && value !== undefined)
            .map(({ point, value }) => ({ name: point.seriesName, value: format(value), color: point.color }));
          return tooltipHtml(title, rows);
        }
      }),
      xAxis,
      yAxis: valueAxis(ctx, {
        name: readString(config, 'yAxisTitle') || undefined,
        log,
        scale: yMin === null && yMax === null,
        min: yMin,
        max: yMax,
        showGrid: readBool(config, 'showGrid', true),
        formatter: axisFormatter(ctx, first.column)
      }),
      series
    },
    note: xy.dropped ? leftOutNote(xy.series.length / xy.measures.length, xy.dropped) : null
  };
}
