/**
 * The parts every ECharts option builder shares: the render context, config readers, value formatters,
 * colours, and the axis, legend, grid and tooltip pieces in the house style.
 *
 * House style (the dataviz rules this app follows): one value axis; a recessive grid in the theme's grid
 * colour; axis text in the muted ink, values in the main ink; 2 px lines and markers of at least 8 px;
 * a legend only when two or more series need naming; a tooltip on every mark (turned off by
 * `tooltipEnabled: false`); series colours taken from the palette in order, never cycled - past eight
 * series the rest fold into one "Other" in a neutral grey.
 */
import type { EChartsCoreOption } from 'echarts/core';
import type { IChartTheme } from '../../../shared/utils/chart-theme';
import { CHART_FONT } from '../../../shared/utils/chart-theme';
import {
  formatAxisValue,
  formatPattern,
  patternSpec,
  formatPercent,
  formatValue,
  percentTickDecimals,
  toNumber,
  type NumberStyle
} from '../format';
import { columnLabel } from './columns';

export type Option = EChartsCoreOption;
export type ChartConfig = Record<string, unknown>;
export type Row = Record<string, unknown>;

export interface IRenderContext {
  chartType: string;
  rows: Row[];
  columns: string[];
  config: ChartConfig;
  metricFormats?: Record<string, string>;
  /** measures (reply columns) whose values can't be added across groups: rates, averages, distinct counts */
  notAdditive?: string[];
  /** reply column -> the dataset's friendly name ("Margin %" for `margin_pct`); names without one are left out */
  labels?: Record<string, string>;
  /** Big Number: the same days of the period before, when the latest period is part-way through */
  periodToDate?: IPeriodToDate | null;
  theme: IChartTheme;
  locale?: string;
  currency?: string;
  /** a pixel size at the app's UI scale (scaled() in the app; the identity in tests) */
  px?: (value: number) => number;
  /** the drawing box, when the builder needs it (Gauge geometry) */
  size?: { width: number; height: number };
}

/**
 * The server's like-for-like comparison for a Big Number whose latest period is part-way through: the
 * latest day in the data, the same days of the period before (`from` to `to`, end included) and its value.
 */
export interface IPeriodToDate {
  through: string;
  from: string;
  to: string;
  previous: number;
}

/** The reply's `periodToDate` when it has every part, else null (the reply types it loosely). */
export function readPeriodToDate(value: unknown): IPeriodToDate | null {
  if (!value || typeof value !== 'object') return null;
  const { through, from, to, previous } = value as Record<string, unknown>;
  const texts = [through, from, to].every((part) => typeof part === 'string' && part !== '');
  return texts && typeof previous === 'number' && Number.isFinite(previous)
    ? { through: String(through), from: String(from), to: String(to), previous }
    : null;
}

/** A builder's answer: an option to draw, or a message to show instead, and an optional note beside it. */
export interface IBuilt {
  option: Option | null;
  message?: { title: string; lines?: string[] } | null;
  note?: string | null;
}

export const OTHER = 'Other';
export const MAX_SERIES = 8;
const STYLES: NumberStyle[] = ['number', 'compact', 'currency', 'percent'];

// ── Config readers ──────────────────────────────────────────────────────────────────────────────

export function readBool(config: ChartConfig, key: string, fallback: boolean): boolean {
  const value = config[key];
  return typeof value === 'boolean' ? value : fallback;
}

/** A number setting, or null when it is unset or blank. */
export function readNumber(config: ChartConfig, key: string): number | null {
  const value = config[key];
  if (value === '' || value === null || value === undefined) return null;
  return toNumber(value);
}

export function readString(config: ChartConfig, key: string, fallback = ''): string {
  const value = config[key];
  return typeof value === 'string' && value.trim() !== '' ? value : fallback;
}

/** A list setting given as a list or as comma-separated text ("A, B, C"). */
export function readList(config: ChartConfig, key: string): string[] {
  const value = config[key];
  const items = Array.isArray(value) ? value : typeof value === 'string' ? value.split(',') : [];
  return items.map((item) => String(item ?? '').trim()).filter(Boolean);
}

export function pxOf(ctx: IRenderContext): (value: number) => number {
  return ctx.px ?? ((value: number) => value);
}

// ── Names ───────────────────────────────────────────────────────────────────────────────────────

/**
 * The name a column or measure shows under, wherever the reader sees one (axis names, legends, tooltip
 * rows, headers, captions): the chart's own rename (`columnAliases`), else the dataset's friendly name
 * from the reply (`labels`), else the column itself. Only for text: rows, `metricFormats` and the user's
 * colours stay keyed by the raw name.
 */
export function nameOf(ctx: Pick<IRenderContext, 'config' | 'labels'>, column: string | null | undefined): string {
  if (!column) return '';
  const renamed = columnLabel(ctx.config, column);
  if (renamed !== column) return renamed;
  return ctx.labels?.[column] || column;
}

// ── Formatting ──────────────────────────────────────────────────────────────────────────────────

/** Whether the chart's own Number select was set (it then wins over a dataset metric's pattern). */
export function hasChosenFormat(config: ChartConfig): boolean {
  return STYLES.includes(config.yFormat as NumberStyle);
}

/** How one measure's values read in labels and tooltips. */
export function valueFormatter(
  ctx: IRenderContext,
  column?: string | null,
  fallbackStyle: NumberStyle = 'number'
): (value: unknown) => string {
  const pattern = column ? ctx.metricFormats?.[column] : undefined;
  const usePattern = Boolean(pattern) && !hasChosenFormat(ctx.config);
  return (value: unknown) => {
    const number = toNumber(value);
    if (number === null) return value === null || value === undefined ? '' : String(value);
    if (usePattern && pattern) return formatPattern(number, pattern, { locale: ctx.locale, currency: ctx.currency });
    return formatValue(number, ctx.config, { locale: ctx.locale, currency: ctx.currency, style: fallbackStyle });
  };
}

/**
 * How value-axis ticks read: the same style as the values, with the fewest decimals. `reach` (the
 * largest magnitude on the axis, which valueAxis supplies) keeps every tick in one form.
 */
export function axisFormatter(ctx: IRenderContext, column?: string | null): IAxisFormatter {
  const pattern = column ? ctx.metricFormats?.[column] : undefined;
  if (pattern && !hasChosenFormat(ctx.config) && patternSpec(pattern).includes('%')) {
    return (value: number) => formatPercent(value, { locale: ctx.locale, decimals: percentTickDecimals(value) });
  }
  if (pattern && !hasChosenFormat(ctx.config) && patternSpec(pattern).startsWith('$')) {
    // A money metric ("$,.0f") reads in the workspace currency, short from a million ("₹30 Cr", not
    // "30,00,00,000"), as if the chart had chosen Currency itself. Decimals are left to each tick, so an axis
    // half a dollar apart reads "$0.50, $1, $1.50" rather than repeating rounded values.
    const money = { ...ctx.config, yFormat: 'currency', currencyCode: ctx.currency, yDecimals: null };
    return (value: number, reach?: number | null) =>
      formatAxisValue(value, money, { locale: ctx.locale, currency: ctx.currency, reach });
  }
  return (value: number, reach?: number | null) =>
    formatAxisValue(value, ctx.config, { locale: ctx.locale, currency: ctx.currency, reach });
}

/** Text safe to put inside tooltip HTML (category names come from the user's data). */
export function escapeHtml(text: unknown): string {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/** Tooltip HTML: a bold heading, then one row per value with a colour key. */
export function tooltipHtml(title: string, rows: { name: string; value: string; color?: string }[]): string {
  const head = title ? `<div style="font-weight:600;margin-bottom:4px">${escapeHtml(title)}</div>` : '';
  const body = rows
    .map((row) => {
      const key = row.color
        ? `<span style="display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;background:${row.color}"></span>`
        : '';
      return `<div style="display:flex;gap:16px;justify-content:space-between"><span>${key}${escapeHtml(row.name)}</span><b>${escapeHtml(row.value)}</b></div>`;
    })
    .join('');
  return head + body;
}

// ── Colours and series ──────────────────────────────────────────────────────────────────────────

const HEX = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;

/** A colour the user picked for this series or metric (`colors`), when it is a valid hex. */
export function pickedColor(config: ChartConfig, ...names: (string | null | undefined)[]): string | null {
  const colors = config.colors as Record<string, unknown> | undefined;
  if (!colors || typeof colors !== 'object') return null;
  for (const name of names) {
    const value = name ? colors[name] : undefined;
    if (typeof value === 'string' && HEX.test(value)) return value;
  }
  return null;
}

/** The colour of the series in slot `index`: the user's pick, the palette slot, or grey for "Other". */
export function seriesColor(ctx: IRenderContext, index: number, name: string, ...also: (string | null)[]): string {
  const picked = pickedColor(ctx.config, name, ...also);
  if (picked) return picked;
  if (name === OTHER) return ctx.theme.other;
  return ctx.theme.series[index % ctx.theme.series.length];
}

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

export function compareNames(a: string, b: string): number {
  return collator.compare(a, b);
}

/**
 * Which group names keep their own series: all of them (A to Z, or in `order` when given) up to `max`;
 * past that the largest `max - 1` by total, and the rest fold into "Other".
 */
export function foldGroups(
  totals: Map<string, number>,
  max = MAX_SERIES,
  order: string[] = []
): { kept: string[]; folded: Set<string> } {
  const names = [...totals.keys()];
  const sortNames = (list: string[]): string[] => {
    const manual = order.filter((name) => list.includes(name));
    const rest = list.filter((name) => !manual.includes(name)).sort(compareNames);
    return [...manual, ...rest];
  };
  if (names.length <= max) return { kept: sortNames(names), folded: new Set() };
  const largest = [...names]
    .sort((a, b) => Math.abs(totals.get(b) ?? 0) - Math.abs(totals.get(a) ?? 0))
    .slice(0, Math.max(1, max - 1));
  const kept = sortNames(largest);
  return { kept: [...kept, OTHER], folded: new Set(names.filter((name) => !largest.includes(name))) };
}

/**
 * Whether two groups' values of a measure add up to the value of both, so the smaller groups can be summed
 * into "Other": sums and counts do; rates, averages and distinct counts (the reply's `notAdditive`) don't.
 */
export function addsUp(ctx: IRenderContext, measure: { alias: string; aggregation: string }): boolean {
  if (ctx.notAdditive?.includes(measure.alias)) return false;
  return measure.aggregation === 'sum' || measure.aggregation === 'count';
}

/** The largest `max` groups by total, in the order foldGroups() names them, and how many are left out. */
export function largestGroups(
  totals: Map<string, number>,
  max = MAX_SERIES,
  order: string[] = []
): { kept: string[]; dropped: number } {
  const largest = [...totals.keys()]
    .sort((a, b) => Math.abs(totals.get(b) ?? 0) - Math.abs(totals.get(a) ?? 0))
    .slice(0, max);
  const kept = foldGroups(new Map(largest.map((name) => [name, totals.get(name) ?? 0])), max, order).kept;
  return { kept, dropped: totals.size - largest.length };
}

/** The note beside a chart that left series out rather than add a rate or an average into "Other". */
export function leftOutNote(kept: number, dropped: number): string {
  const more = dropped === 1 ? '1 more is' : `${dropped} more are`;
  return `Showing the ${kept} largest; ${more} left out, as rates and averages can't be added together into "${OTHER}".`;
}

// ── Layout pieces ───────────────────────────────────────────────────────────────────────────────

export type LegendPosition = 'top' | 'bottom' | 'left' | 'right' | 'none';

export function legendPositionOf(config: ChartConfig, fallback: LegendPosition = 'bottom'): LegendPosition {
  const value = config.legendPosition;
  return value === 'top' || value === 'bottom' || value === 'left' || value === 'right' || value === 'none'
    ? value
    : fallback;
}

export interface IRoom {
  top: number;
  bottom: number;
  left: number;
  right: number;
}

/** A legend naming `names` (two or more), and the room it takes from the plot. */
export function legendPiece(
  ctx: IRenderContext,
  names: string[],
  position: LegendPosition,
  icon?: string
): { legend: Record<string, unknown>; room: IRoom } {
  const px = pxOf(ctx);
  const room: IRoom = { top: 0, bottom: 0, left: 0, right: 0 };
  if (names.length < 2 || position === 'none') return { legend: { show: false }, room };
  const vertical = position === 'left' || position === 'right';
  const legend: Record<string, unknown> = {
    show: true,
    type: 'scroll',
    data: names,
    orient: vertical ? 'vertical' : 'horizontal',
    icon,
    itemWidth: icon === 'roundRect' ? px(10) : px(18),
    itemHeight: px(10),
    itemGap: px(14),
    textStyle: { color: ctx.theme.muted, fontSize: px(12), fontFamily: CHART_FONT },
    pageTextStyle: { color: ctx.theme.muted },
    pageIconColor: ctx.theme.muted,
    pageIconInactiveColor: ctx.theme.axis
  };
  if (position === 'top') Object.assign(legend, { top: 0, left: 'center' });
  if (position === 'bottom') Object.assign(legend, { bottom: 0, left: 'center' });
  if (position === 'left') Object.assign(legend, { left: 0, top: 'middle' });
  if (position === 'right') Object.assign(legend, { right: 0, top: 'middle' });
  if (position === 'top') room.top = px(28);
  if (position === 'bottom') room.bottom = px(28);
  if (position === 'left') room.left = px(130);
  if (position === 'right') room.right = px(130);
  return { legend, room };
}

/** The plot area: a small margin plus the legend's room; labels and axis names stay inside. */
export function gridPiece(ctx: IRenderContext, room: IRoom, extra: Partial<IRoom> = {}): Record<string, unknown> {
  const px = pxOf(ctx);
  return {
    left: px(8) + room.left + (extra.left ?? 0),
    right: px(16) + room.right + (extra.right ?? 0),
    top: px(16) + room.top + (extra.top ?? 0),
    bottom: px(8) + room.bottom + (extra.bottom ?? 0),
    outerBoundsMode: 'same',
    outerBoundsContain: 'all'
  };
}

export function tooltipPiece(ctx: IRenderContext, extra: Record<string, unknown> = {}): Record<string, unknown> {
  const px = pxOf(ctx);
  return {
    show: readBool(ctx.config, 'tooltipEnabled', true),
    confine: true,
    backgroundColor: ctx.theme.tooltipBg,
    borderWidth: 0,
    padding: [px(6), px(10)],
    textStyle: { color: ctx.theme.tooltipText, fontSize: px(12), fontFamily: CHART_FONT },
    extraCssText: 'border-radius:6px;box-shadow:0 4px 14px rgba(10,22,51,0.18);',
    ...extra
  };
}

/** The axis name style: muted, a little smaller than values. */
function axisName(ctx: IRenderContext, name: string | undefined, location: 'middle' | 'end', gap: number) {
  const px = pxOf(ctx);
  if (!name) return {};
  return {
    name,
    nameLocation: location,
    nameGap: px(gap),
    nameTextStyle: { color: ctx.theme.muted, fontSize: px(12), fontWeight: 500 }
  };
}

export interface ICategoryAxisOptions {
  name?: string;
  rotate?: number;
  inverse?: boolean;
  /** horizontal bars: labels sit beside the axis and are cut to this width */
  labelWidth?: number;
  boundaryGap?: boolean;
}

export function categoryAxis(ctx: IRenderContext, labels: string[], options: ICategoryAxisOptions = {}) {
  const px = pxOf(ctx);
  return {
    type: 'category',
    data: labels,
    inverse: options.inverse ?? false,
    boundaryGap: options.boundaryGap ?? true,
    axisLine: { show: true, lineStyle: { color: ctx.theme.axis } },
    axisTick: { show: false },
    axisLabel: {
      color: ctx.theme.muted,
      fontSize: px(11),
      rotate: options.rotate ?? 0,
      hideOverlap: true,
      width: options.labelWidth ?? px(110),
      overflow: 'truncate',
      ellipsis: '…'
    },
    ...axisName(ctx, options.name, 'middle', options.labelWidth ? 0 : 30)
  };
}

export interface IValueAxisOptions {
  name?: string;
  nameAtEnd?: boolean;
  log?: boolean;
  min?: number | null;
  max?: number | null;
  /** fit the data instead of starting at zero */
  scale?: boolean;
  showGrid?: boolean;
  gridType?: 'solid' | 'dashed' | 'dotted';
  formatter: IAxisFormatter;
}

/** A tick's text; `reach` is the largest magnitude on the axis, when known. */
export type IAxisFormatter = (value: number, reach?: number | null) => string;

export function valueAxis(ctx: IRenderContext, options: IValueAxisOptions) {
  const px = pxOf(ctx);
  // Every tick takes one form, so the axis never mixes "₹8,00,000" with "₹10 L". ECharts hands an
  // unset min or max given as a function the data extent before it writes a tick; returning null
  // leaves that end automatic. A set min or max counts towards the reach as well.
  const bound = Math.max(Math.abs(options.min ?? 0), Math.abs(options.max ?? 0));
  let reach = bound;
  const learn = (extent: { min: number; max: number }) => {
    reach = Math.max(bound, Math.abs(extent.min), Math.abs(extent.max));
    return null;
  };
  const fixed = options.min != null && options.max != null;
  return {
    type: options.log ? 'log' : 'value',
    scale: options.scale ?? false,
    min: options.min ?? (options.max != null ? learn : undefined),
    max: options.max ?? learn,
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: {
      color: ctx.theme.muted,
      fontSize: px(11),
      formatter: (value: number) => options.formatter(value, fixed || reach > 0 ? reach : null),
      hideOverlap: true
    },
    splitLine: {
      show: options.showGrid ?? true,
      lineStyle: { color: ctx.theme.grid, type: options.gridType ?? 'solid' }
    },
    ...axisName(ctx, options.name, options.nameAtEnd ? 'end' : 'middle', options.nameAtEnd ? 12 : 44)
  };
}

/** C9 reference lines (Bar, Line): target lines at a value, and average lines of the series they sit on. */
export function referenceLines(ctx: IRenderContext, valueOnX: boolean, format: (value: unknown) => string) {
  const px = pxOf(ctx);
  const items = Array.isArray(ctx.config.referenceLines) ? (ctx.config.referenceLines as unknown[]) : [];
  const data: Record<string, unknown>[] = [];
  for (const item of items) {
    if (!item || typeof item !== 'object') continue;
    const line = item as Record<string, unknown>;
    const color = typeof line.color === 'string' && HEX.test(line.color) ? line.color : ctx.theme.ink;
    const lineType = line.style === 'solid' ? 'solid' : 'dashed';
    if (line.type === 'average') {
      data.push({
        type: 'average',
        lineStyle: { color: ctx.theme.muted, type: 'dashed', width: 1.5 },
        label: { formatter: (point: { value: unknown }) => `Average ${format(point.value)}` }
      });
      continue;
    }
    const value = toNumber(line.value);
    if (value === null) continue;
    const text = typeof line.label === 'string' && line.label.trim() ? line.label : format(value);
    data.push({
      [valueOnX ? 'xAxis' : 'yAxis']: value,
      lineStyle: { color, type: lineType, width: 1.5 },
      label: { formatter: text }
    });
  }
  if (data.length === 0) return null;
  return {
    silent: true,
    symbol: 'none',
    label: { color: ctx.theme.muted, fontSize: px(11), position: 'insideEndTop' },
    data
  };
}

/** The ECharts base every option starts from. */
export function baseOption(ctx: IRenderContext): Record<string, unknown> {
  const px = pxOf(ctx);
  return {
    animationDuration: 300,
    animationDurationUpdate: 300,
    backgroundColor: 'transparent',
    useUTC: true,
    textStyle: { fontFamily: CHART_FONT, color: ctx.theme.muted, fontSize: px(12) }
  };
}
