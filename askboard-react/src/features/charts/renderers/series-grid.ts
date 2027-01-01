/**
 * What the time and ranking builders added after Batch A share (Slope, Bump, Stream, Control chart,
 * Calendar heatmap, Cohort retention, Ridgeline, Waffle, Tornado, Dot plot, Bullet and Marimekko):
 *
 * - seriesGrid(): a reply as X values by series, like buildXY() in options.ts, but with a say in how many
 *   series are kept (a slope chart may name 20 items; a stream folds past eight) and with X in date order
 *   whenever X holds dates, whatever the sort;
 * - colour steps mixed from the theme (a sequential ramp is the surface tinted with the brand slot, so it
 *   follows the light and dark themes and a dashboard's own palette without a hex of its own);
 * - the text colour that reads on a fill, and a few small number helpers.
 */
import { LIGHT_CHART_THEME, type IChartTheme } from '../../../shared/utils/chart-theme';
import {
  categoryLabel,
  crossesYears,
  dateValue,
  formatCompact,
  formatCompactCurrency,
  looksLikeDates,
  patternSpec,
  toNumber,
  valueFormatOf
} from '../format';
import { firstDim, planColumns, valueColumns, type IMeasureColumn } from './columns';
import {
  addsUp,
  foldGroups,
  hasChosenFormat,
  MAX_SERIES,
  nameOf,
  OTHER,
  pickedColor,
  pxOf,
  readList,
  seriesColor,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type IRoom,
  type Row
} from './option-kit';

/** A builder's answer when it can't draw: a message (title, then plain-English lines) instead of a chart. */
export function refuse(title: string, lines?: string[]): IBuilt {
  return { option: null, message: { title, lines } };
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

/** A numeric setting given as a number or as text, kept inside its range; the fallback when unset. */
export function readNumberIn(
  config: Record<string, unknown>,
  key: string,
  fallback: number,
  min: number,
  max: number
): number {
  const value = toNumber(config[key]);
  return clamp(value ?? fallback, min, max);
}

/** How wide a text runs in pixels, roughly (11 px Inter averages about 6.2 px a character). */
export function textWidth(text: string, fontSize: number): number {
  return text.length * fontSize * 0.56;
}

/** One more row of a wrapped legend: a name's line and the gap under it. */
const LEGEND_ROW = 30;

/**
 * A top or bottom legend that wraps onto a second row, in a box of known width, in place of ECharts'
 * paged row: a paged row cuts its last name at the page arrows in a narrow dashboard tile. The plot
 * gives up the second row's room. Names that need more than two rows keep the pages. `labels` are the
 * names as the legend writes them (with a share after them, say). Changes `legend` and `room` in place.
 */
export function wrapLegend(
  ctx: IRenderContext,
  legend: Record<string, unknown>,
  room: IRoom,
  labels: string[]
): void {
  if (!ctx.size || legend.show === false || legend.orient !== 'horizontal') return;
  const px = pxOf(ctx);
  const width = ctx.size.width - px(24);
  const gap = Number(legend.itemGap) || px(14);
  const mark = (Number(legend.itemWidth) || px(10)) + px(5);
  let rows = 1;
  let line = 0;
  for (const label of labels) {
    const item = mark + textWidth(label, px(12));
    if (line > 0 && line + gap + item > width) {
      rows += 1;
      line = item;
    } else line += (line > 0 ? gap : 0) + item;
  }
  if (rows > 2) return;
  Object.assign(legend, { type: 'plain', width });
  const extra = (rows - 1) * px(LEGEND_ROW);
  if (legend.bottom === 0) room.bottom += extra;
  else room.top += extra;
}

/** "3 items" or "1 item". */
export function count(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? '' : 's'}`;
}

/** From this size up a currency label on the chart is written short ("₹8.03 Cr"): 1 lakh. */
export const SHORT_CURRENCY_FROM = 100_000;

/**
 * How a number drawn on the chart itself reads: compact ("7.5M") so labels fit beside the marks, unless
 * the chart's Number select or the metric's own format was chosen, which then wins. A currency choice (the
 * Currency style, or a metric pattern starting with "$") still goes short from 1 lakh up ("₹8.03 Cr", not
 * "₹8,03,42,929.73"). Tooltips keep the full valueFormatter() form.
 */
export function shortFormatter(ctx: IRenderContext, column?: string | null): (value: number) => string {
  const full = valueFormatter(ctx, column);
  const pattern = column ? ctx.metricFormats?.[column] : undefined;
  const chosen = hasChosenFormat(ctx.config);
  const money = chosen ? ctx.config.yFormat === 'currency' : patternSpec(pattern).startsWith('$');
  if (money) {
    // The chart's own currency and decimals when it chose Currency; the workspace's for a metric pattern.
    const format = valueFormatOf(ctx.config, ctx.currency);
    const currency = chosen ? format.currency : ctx.currency;
    const decimals = (chosen ? format.decimals : null) ?? 2;
    return (value: number) =>
      Math.abs(value) >= SHORT_CURRENCY_FROM
        ? formatCompactCurrency(value, { locale: ctx.locale, currency, decimals })
        : full(value);
  }
  if (chosen || pattern) return full;
  return (value: number) => formatCompact(value, { locale: ctx.locale });
}

/** The parts of ECharts' custom-series renderItem api the builders use. */
export interface ICustomApi {
  value: (dimension: number) => number;
  coord: (point: [number, number]) => [number, number];
  size: (point: [number, number]) => number[];
  getWidth: () => number;
  getHeight: () => number;
}

/** The renderItem params the builders read. */
export interface ICustomParams {
  dataIndex: number;
  seriesIndex: number;
  coordSys: { x: number; y: number; width: number; height: number };
}

/** One point of an axis tooltip, as ECharts hands it to the formatter. */
export interface IAxisPoint {
  seriesId?: string;
  seriesName: string;
  color: string;
  dataIndex: number;
  value: unknown;
}

/** Text going into ECharts rich labels: braces and bars would be read as markup. */
export function plain(text: string): string {
  return text.replace(/[{}|]/g, '');
}

// ── Colours ─────────────────────────────────────────────────────────────────────────────────────

function rgbOf(hex: string): [number, number, number] | null {
  const match = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return null;
  const full = match[1].length === 3 ? [...match[1]].map((c) => c + c).join('') : match[1];
  const value = Number.parseInt(full, 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function hexOf([r, g, b]: number[]): string {
  return `#${[r, g, b]
    .map((part) =>
      Math.round(clamp(part, 0, 255))
        .toString(16)
        .padStart(2, '0')
    )
    .join('')}`;
}

/** Two hex colours mixed: `t` 0 is `a`, 1 is `b`. Anything that isn't a hex comes back as `b`. */
export function mixColor(a: string, b: string, t: number): string {
  const from = rgbOf(a);
  const to = rgbOf(b);
  if (!from || !to) return b;
  return hexOf(from.map((part, i) => part + (to[i] - part) * clamp(t, 0, 1)));
}

/**
 * A single-hue sequential ramp, weakest first: the chart surface tinted more and more with `base` (the
 * brand slot by default). On the dark surface the strong end is the lighter one, as it should be.
 */
export function sequentialRamp(theme: IChartTheme, base: string = theme.series[0]): string[] {
  return [0.1, 0.32, 0.6, 1].map((step) => mixColor(theme.surface, base, step));
}

/** The colour at `t` (0 to 1) along a ramp, mixed between its two nearest steps. */
export function rampAt(ramp: string[], t: number): string {
  if (ramp.length === 0) return '#000000';
  if (ramp.length === 1) return ramp[0];
  const position = clamp(t, 0, 1) * (ramp.length - 1);
  const low = Math.floor(position);
  const high = Math.min(ramp.length - 1, low + 1);
  return mixColor(ramp[low], ramp[high], position - low);
}

function luminance(hex: string): number {
  const rgb = rgbOf(hex);
  if (!rgb) return 0;
  const [r, g, b] = rgb.map((part) => {
    const c = part / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/**
 * The text colour for a label set inside a fill: white or the near-black ink, whichever has more contrast.
 * The same two in both themes, so a value inside a cell reads the same on a dark board.
 */
export function inkOn(fill: string): string {
  const dark = LIGHT_CHART_THEME.ink;
  const fillLum = luminance(fill);
  const onWhite = 1.05 / (fillLum + 0.05);
  const onDark = (fillLum + 0.05) / (luminance(dark) + 0.05);
  return onWhite >= onDark ? '#ffffff' : dark;
}

// ── Numbers ─────────────────────────────────────────────────────────────────────────────────────

export function mean(values: number[]): number {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0;
}

/**
 * Round leading figures an axis end can take, close together so the longest bar keeps most of the plot
 * (whole halves would stretch 15.4M to 20M and leave a quarter of it empty).
 */
const NICE_STEPS = [1, 1.2, 1.4, 1.6, 1.8, 2, 2.5, 3, 3.5, 4, 5, 6, 7, 8, 9, 10];

/** The next round number at or above a positive value (3,140 -> 3,500; 15.4M -> 16M; 0.82 -> 0.9). */
export function niceCeil(value: number): number {
  if (!(value > 0)) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const lead = value / magnitude;
  return (NICE_STEPS.find((step) => step >= lead - 1e-9) ?? 10) * magnitude;
}

/** A tick step at or above a positive value that an axis can count in: 1, 2, 2.5 or 5 times a power of ten. */
export function niceStep(value: number): number {
  if (!(value > 0)) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const lead = value / magnitude;
  return ([1, 2, 2.5, 5, 10].find((step) => step >= lead - 1e-9) ?? 10) * magnitude;
}

/** The q-th quantile (0 to 1) of numbers already sorted ascending, by linear interpolation. */
export function quantile(sorted: number[], q: number): number {
  if (sorted.length === 0) return 0;
  const at = (sorted.length - 1) * clamp(q, 0, 1);
  const low = Math.floor(at);
  const high = Math.min(sorted.length - 1, low + 1);
  return sorted[low] + (sorted[high] - sorted[low]) * (at - low);
}

// ── The X-by-series grid of a reply ─────────────────────────────────────────────────────────────

export interface IGridSeries {
  name: string;
  /** the SERIES value, or null without a SERIES field */
  group: string | null;
  measure: IMeasureColumn;
  /** one value per X, null where the reply has no row */
  values: (number | null)[];
  color: string;
}

export interface ISeriesGrid {
  xColumn: string;
  xValues: unknown[];
  /** X as the axis writes it (dates by their grain), in the same order as xValues */
  labels: string[];
  dates: boolean;
  grain: string | null;
  measures: IMeasureColumn[];
  groupColumn: string | null;
  series: IGridSeries[];
  /** how many SERIES values were left out (`keep: 'largest'`) */
  dropped: number;
}

export interface IGridOptions {
  /** the most series kept */
  max?: number;
  /**
   * past `max`: 'other' folds the smallest into one grey "Other" series (stacks, where the total matters);
   * 'largest' keeps the `max` largest by `weight` and leaves the rest out (lines, where a sum means nothing)
   */
  keep?: 'other' | 'largest';
  /** the size of a series when choosing the largest (default: the sum of its absolute values) */
  weight?: (values: (number | null)[]) => number;
}

function keyOf(value: unknown): string {
  return value === null || value === undefined ? '\u0000' : String(value);
}

/**
 * The X values of a reply (in date order when they are dates, else as the rows came) and one series per
 * measure, or per SERIES value and measure. Series are named A to Z (or in `seriesOrder`). Up to eight
 * series take the palette in order; past eight they all share the brand slot and the chart names them
 * where they end (a colour per series would have to be cycled or invented).
 */
export function seriesGrid(ctx: IRenderContext, options: IGridOptions = {}): ISeriesGrid | null {
  const { config, rows } = ctx;
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const xColumn = firstDim(plan, 'x');
  const groupColumn = firstDim(plan, 'series');
  const measures = valueColumns(plan, 'y');
  if (!xColumn || measures.length === 0) return null;

  // X in the order the rows came; dates go in date order whatever the sort (a sort by value would otherwise
  // draw time running back and forth).
  const firstAt = new Map<string, number>();
  const found: unknown[] = [];
  for (const row of rows) {
    const key = keyOf(row[xColumn]);
    if (!firstAt.has(key)) {
      firstAt.set(key, found.length);
      found.push(row[xColumn]);
    }
  }
  const dates = looksLikeDates(found);
  const xValues = dates
    ? [...found].sort((a, b) => (dateValue(a) ?? 0) - (dateValue(b) ?? 0) || compareKeys(a, b))
    : found;
  const xIndex = new Map(xValues.map((value, i) => [keyOf(value), i]));
  const grains = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const grain = grains[xColumn] ?? (dates ? 'day' : null);
  const withYear = dates && (grain === 'day' || grain === 'week') && crossesYears(xValues);
  const labels = xValues.map((value) => categoryLabel(value, dates ? grain : null, withYear));

  // The values of every (group, measure) pair, before any are folded or left out.
  const groupOf = (row: Row): string | null => (groupColumn ? categoryLabel(row[groupColumn]) : null);
  const groups: (string | null)[] = [];
  const cells = new Map<string, (number | null)[]>();
  const cellKey = (group: string | null, measure: IMeasureColumn) => `${group ?? ''}\u0001${measure.alias}`;
  for (const row of rows) {
    const at = xIndex.get(keyOf(row[xColumn]));
    if (at === undefined) continue;
    const group = groupOf(row);
    if (!groups.includes(group)) groups.push(group);
    for (const measure of measures) {
      const value = toNumber(row[measure.alias]);
      if (value === null) continue;
      const key = cellKey(group, measure);
      const values = cells.get(key) ?? xValues.map(() => null);
      values[at] = (values[at] ?? 0) + value;
      cells.set(key, values);
    }
  }
  const perMeasure = Math.max(1, Math.floor((options.max ?? MAX_SERIES) / measures.length));
  const weigh =
    options.weight ?? ((values: (number | null)[]) => values.reduce<number>((sum, v) => sum + Math.abs(v ?? 0), 0));
  let kept: (string | null)[] = groupColumn ? [] : [null];
  let folded = new Set<string>();
  let dropped = 0;
  if (groupColumn) {
    const named = groups.filter((group): group is string => group !== null);
    const sizes = new Map<string, number>(
      named.map((group) => [group, weigh(cells.get(cellKey(group, measures[0])) ?? [])])
    );
    // A rate or an average can't be summed into "Other" (see addsUp): those keep the largest series too.
    const sums = measures.every((measure) => addsUp(ctx, measure));
    if ((options.keep === 'largest' || !sums) && named.length > perMeasure) {
      const largest = [...named].sort((a, b) => (sizes.get(b) ?? 0) - (sizes.get(a) ?? 0)).slice(0, perMeasure);
      dropped = named.length - largest.length;
      kept = foldGroups(
        new Map(largest.map((group) => [group, sizes.get(group) ?? 0])),
        perMeasure,
        order(config)
      ).kept;
    } else {
      const fold = foldGroups(sizes, perMeasure, order(config));
      kept = fold.kept;
      folded = fold.folded;
    }
  }

  const series: IGridSeries[] = [];
  for (const group of kept) {
    for (const measure of measures) {
      const label = nameOf(ctx, measure.column);
      const name = group === null ? label : measures.length > 1 ? `${group} - ${label}` : group;
      let values: (number | null)[];
      if (group === OTHER && folded.size) {
        values = xValues.map(() => null);
        for (const member of folded) {
          (cells.get(cellKey(member, measure)) ?? []).forEach((value, i) => {
            if (value !== null) values[i] = (values[i] ?? 0) + value;
          });
        }
      } else values = cells.get(cellKey(group, measure)) ?? xValues.map(() => null);
      series.push({ name, group, measure, values, color: '' });
    }
  }
  paintSeries(ctx, series);
  return { xColumn, xValues, labels, dates, grain, measures, groupColumn, series, dropped };
}

function order(config: Record<string, unknown>): string[] {
  return readList(config, 'seriesOrder');
}

function compareKeys(a: unknown, b: unknown): number {
  return keyOf(a) < keyOf(b) ? -1 : keyOf(a) > keyOf(b) ? 1 : 0;
}

/**
 * Series colours in slot order: the user's pick, the palette slot, grey for "Other". Past the palette's
 * length every series takes the brand slot instead of a cycled or invented hue; the chart then names each
 * one where it ends.
 */
export function paintSeries(ctx: IRenderContext, series: IGridSeries[]): void {
  const many = series.length > ctx.theme.series.length;
  series.forEach((item, index) => {
    const picked = pickedColor(ctx.config, item.group ?? item.name, item.name, item.measure.column);
    if (picked) item.color = picked;
    else if (item.group === OTHER) item.color = ctx.theme.other;
    else item.color = many ? ctx.theme.series[0] : seriesColor(ctx, index, item.group ?? item.name);
  });
}
