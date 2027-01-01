/**
 * Pure ECharts option builder for Gauge (plan 04, section 3.13.17): a half ring filled to one value, with
 * its share of a target and optional coloured bands. See options-parts.ts for Pie and Funnel,
 * options-waterfall.ts for Waterfall and option-kit.ts for the shared pieces.
 */
import { formatAxisValue, formatCompact, formatPercent, patternSpec, toNumber } from '../format';
import { planColumns, valueColumns } from './columns';
import {
  axisFormatter,
  baseOption,
  hasChosenFormat,
  nameOf,
  pxOf,
  readBool,
  readNumber,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';

function waiting(title: string): IBuilt {
  return { option: null, message: { title } };
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

/** Text going into ECharts rich labels: braces and bars would be read as markup. */
function plain(text: string): string {
  return text.replace(/[{}|]/g, '');
}

// ── Gauge ───────────────────────────────────────────────────────────────────────────────────────

/** The automatic scale end: a round number a quarter above the value (4,189,380 -> 6,000,000). */
export function niceMax(value: number): number {
  if (!(value > 0)) return 1;
  const target = value * 1.25;
  const magnitude = 10 ** Math.floor(Math.log10(target));
  return Math.ceil(target / magnitude) * magnitude;
}

interface IBand {
  to: number;
  color: string;
  label?: string;
}

function bandsOf(config: Record<string, unknown>): IBand[] {
  const items = Array.isArray(config.gaugeBands) ? (config.gaugeBands as unknown[]) : [];
  const bands: IBand[] = [];
  for (const item of items) {
    const band = (item ?? {}) as Record<string, unknown>;
    const to = toNumber(band.to ?? band.value);
    const color = typeof band.color === 'string' && /^#[0-9a-f]{6}$/i.test(band.color) ? band.color : null;
    if (to !== null && color) bands.push({ to, color, label: typeof band.label === 'string' ? band.label : undefined });
  }
  return bands.sort((a, b) => a.to - b.to);
}

/**
 * Gauge (3.13.17): a half ring filled to the value (or a needle), the value large in the middle, the
 * share of the target under it, the scale ends under the ring's ends and a tick at the target. Reads: y[0]
 * (value), y[1] (target column), gaugeTarget, gaugeMin, gaugeMax, gaugeShowTarget, gaugeLabelMode (both,
 * target, share), gaugeCaption, gaugeNeedleEnabled, gaugeBands, tooltipEnabled, colors and the value format.
 */
export function gaugeOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const valueMeasure = valueColumns(plan, 'y.0')[0];
  const targetMeasure = valueColumns(plan, 'y.1')[0];
  if (!valueMeasure) return waiting('Add the value field.');
  const row = ctx.rows[0] ?? {};
  const value = toNumber(row[valueMeasure.alias]);
  if (value === null) return { option: null, message: { title: 'The value is empty for these filters.' } };
  const target = readNumber(config, 'gaugeTarget') ?? (targetMeasure ? toNumber(row[targetMeasure.alias]) : null);
  const min = readNumber(config, 'gaugeMin') ?? 0;
  let max = readNumber(config, 'gaugeMax') ?? niceMax(Math.max(value, target ?? 0) - min) + min;
  if (max <= min) max = min + 1;

  const format = valueFormatter(ctx, valueMeasure.column);
  // A share (a metric with a % pattern) reads 0% and 100% at the ends, not 0 and 1.
  const percent = !hasChosenFormat(config) && patternSpec(ctx.metricFormats?.[valueMeasure.column]).includes('%');
  const ends = (end: number) =>
    percent
      ? axisFormatter(ctx, valueMeasure.column)(end)
      : hasChosenFormat(config) && config.yFormat !== 'number'
        ? formatAxisValue(end, config, { locale: ctx.locale, currency: ctx.currency })
        : formatCompact(end, { locale: ctx.locale });
  const label = nameOf(ctx, valueMeasure.column);
  const bands = bandsOf(config);
  const band = bands.find((item) => value <= item.to);
  const fill = band?.color ?? seriesColor(ctx, 0, label, valueMeasure.column);
  const span = max - min;
  const stops: [number, string][] = bands.map((item) => [clamp((item.to - min) / span, 0, 1), item.color]);
  if (!stops.length || stops[stops.length - 1][0] < 1) stops.push([1, theme.grid]);

  // Geometry in pixels: the half ring as large as the box allows, with room under it for the ends.
  const width = ctx.size?.width ?? 480;
  const height = ctx.size?.height ?? 300;
  const caption = readString(config, 'gaugeCaption');
  const pad = px(12);
  const below = px(30) + (caption ? px(20) : 0);
  const radius = Math.max(px(40), Math.min((width - 2 * pad) / 2, height - pad - below));
  const ring = clamp(radius * 0.16, px(10), px(26));
  const cx = width / 2;
  const cy = pad + radius;
  const needle = readBool(config, 'gaugeNeedleEnabled', false);

  const share = target ? formatPercent(value / target, { decimals: 0 }) : '';
  const mode = readString(config, 'gaugeLabelMode', 'both');
  let headline = format(value);
  let under = '';
  if (mode === 'share' && target) {
    headline = share;
    under = format(value);
  } else if (mode === 'target' && target !== null) under = `Target ${format(target)}`;
  else if (target) under = `${share} of target ${ends(target)}`;
  const valueSize = clamp(radius * 0.26, px(18), px(44));

  const geometry = { center: [cx, cy], radius, startAngle: 180, endAngle: 0, min, max };
  const series: Record<string, unknown>[] = [
    {
      type: 'gauge',
      id: 'gauge-value',
      name: label,
      ...geometry,
      splitNumber: 1,
      axisLine: { lineStyle: { width: ring, color: needle ? stops : [[1, theme.grid]] } },
      progress: { show: !needle, width: ring, itemStyle: { color: fill } },
      pointer: { show: needle, length: '72%', width: px(5), itemStyle: { color: theme.ink } },
      anchor: { show: needle, size: px(12), itemStyle: { color: theme.ink } },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: { show: false },
      title: { show: false },
      detail: {
        valueAnimation: false,
        offsetCenter: [0, -radius * 0.2],
        formatter: () => (under ? `{value|${plain(headline)}}\n{under|${plain(under)}}` : `{value|${plain(headline)}}`),
        rich: {
          value: { color: theme.ink, fontSize: valueSize, fontWeight: 600, lineHeight: valueSize * 1.2 },
          under: { color: theme.muted, fontSize: px(12), lineHeight: px(18) }
        }
      },
      data: [{ value: clamp(value, min, max), name: label }]
    }
  ];
  if (readBool(config, 'gaugeShowTarget', true) && target !== null) {
    series.push({
      type: 'gauge',
      id: 'gauge-target',
      name: 'Target',
      ...geometry,
      axisLine: { show: false },
      progress: { show: false },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: { show: false },
      title: { show: false },
      detail: { show: false },
      anchor: { show: false },
      pointer: {
        show: true,
        icon: 'rect',
        length: ring + px(8),
        width: px(3),
        offsetCenter: [0, -(radius - ring - px(4))],
        itemStyle: { color: theme.ink }
      },
      data: [{ value: clamp(target, min, max), name: 'Target' }]
    });
  }
  const text = (content: string, x: number, y: number, color = theme.muted) => ({
    type: 'text',
    x,
    y,
    silent: true,
    style: { text: content, align: 'center', verticalAlign: 'top', fill: color, fontSize: px(12) }
  });
  const graphic = [
    text(ends(min), cx - radius + ring / 2, cy + px(6)),
    text(ends(max), cx + radius - ring / 2, cy + px(6))
  ];
  if (caption) graphic.push(text(caption, cx, cy + px(30), theme.ink));

  return {
    option: {
      ...baseOption(ctx),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: () => {
          const rows = [{ name: label, value: format(value), color: fill }];
          if (target !== null) rows.push({ name: 'Target', value: format(target), color: theme.ink });
          if (target) rows.push({ name: 'Share of target', value: share, color: '' });
          return tooltipHtml(
            '',
            rows.map((item) => ({ ...item, color: item.color || undefined }))
          );
        }
      }),
      graphic,
      series
    }
  };
}
