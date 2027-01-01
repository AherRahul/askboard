/**
 * Big Number (plan 04, section 3.13.16), the numbers: one value, how it moved and its sparkline.
 *
 * The value is the last row of the reply (the server orders by the trend dimension, so that is the latest
 * period); the delta compares it with the row before ("↘ −16.9%" and "vs Latin America"), the first row,
 * a target or a typed number. Numbers default to Compact ("973.2K"), the only type that does. When the
 * latest period is part-way through (data up to 25 December), the row before is replaced by the same days
 * of that period, which the server works out (`periodToDate`): "vs 1-25 Nov", never all of November.
 *
 * Reads: y, x (trend), secondaryMetric, freshnessColumn, bigNumberLabel, bigNumberSubText,
 * bigNumberFooter, bigNumberLayout (compact, standard, hero, split), bigNumberAlignment (left, center,
 * right), bigNumberPrefix, bigNumberSuffix, bigNumberDecimals, bigNumberScale, yFormat, currencyCode,
 * bigNumberShowDelta, bigNumberPositiveIsGood, bigNumberComparisonMode (none, previous_period, first,
 * target, manual), bigNumberComparisonValue, bigNumberDeltaFormat (percent, absolute, both),
 * bigNumberComparisonLabel, bigNumberSecondaryLabel, bigNumberShowProgress, bigNumberTarget,
 * bigNumberProgressMax, bigNumberShowSparkline, bigNumberSparklineType (line, area, bar),
 * bigNumberSparklineSmooth, bigNumberShowSparklineTooltip, bigNumberEmptyText, colors.
 */
import {
  categoryLabel,
  crossesYears,
  dateParts,
  formatDateTime,
  formatDelta,
  formatPercent,
  formatSigned,
  looksLikeDates,
  MINUS,
  toNumber
} from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import { withAlpha } from './options';
import {
  baseOption,
  nameOf,
  readBool,
  readNumber,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IRenderContext,
  type Option
} from './option-kit';

export interface IBigNumberModel {
  label: string;
  /** the value as shown, with prefix and suffix; null when the metric is empty */
  value: string | null;
  delta: { text: string; tone: 'good' | 'bad' | 'flat'; against: string } | null;
  subText: string;
  secondary: string | null;
  freshness: string | null;
  progress: { share: number; text: string } | null;
  spark: { labels: string[]; values: (number | null)[] } | null;
  footer: string;
  color: string;
}

/**
 * "1-25 Nov", "1 Oct-25 Nov", or with the year when it isn't the latest day's ("1 Jan-25 Dec 2025").
 */
export function dayRange(from: string, to: string, through: string): string {
  const start = dateParts(from);
  const end = dateParts(to);
  if (!start || !end) return `${from} to ${to}`;
  const year = end.year !== dateParts(through)?.year;
  const last = categoryLabel(to, 'day', year);
  // One day is named once ("1 Nov"), never as a range from itself to itself ("1-1 Nov").
  if (from.slice(0, 10) === to.slice(0, 10)) return last;
  if (start.year === end.year && start.month === end.month) return `${start.day}-${last}`;
  return `${categoryLabel(from, 'day', false)}-${last}`;
}

/** Everything the card shows, worked out from the reply. */
export function bigNumberModel(ctx: IRenderContext): IBigNumberModel {
  const { config, rows } = ctx;
  const plan = planColumns('big_number', config, ctx.columns);
  const measure = valueColumns(plan, 'y')[0];
  const trend = firstDim(plan, 'x');
  const secondary = valueColumns(plan, 'secondaryMetric')[0];
  const freshness = valueColumns(plan, 'freshnessColumn')[0];
  const label = readString(config, 'bigNumberLabel', measure ? nameOf(ctx, measure.column) : '');
  const color = seriesColor(ctx, 0, label, measure?.column ?? null);

  const decimals = readNumber(config, 'bigNumberDecimals');
  const scale = readNumber(config, 'bigNumberScale');
  const shownConfig = { ...config, yDecimals: decimals ?? config.yDecimals };
  const plain = valueFormatter({ ...ctx, config: shownConfig }, measure?.column, 'compact');
  const format = (value: number) => plain(scale ? value / scale : value);
  const prefix = readString(config, 'bigNumberPrefix');
  const suffix = typeof config.bigNumberSuffix === 'string' ? config.bigNumberSuffix : '';

  const values = measure ? rows.map((row) => toNumber(row[measure.alias])) : [];
  const at = trend ? values.length - 1 : 0;
  const current = values[at] ?? null;
  const xValues = trend ? rows.map((row) => row[trend]) : [];
  const grains = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const dated = looksLikeDates(xValues);
  const grain = trend ? (grains[trend] ?? (dated ? 'day' : null)) : null;
  const withYear = dated && crossesYears(xValues);
  const xLabel = (i: number) => categoryLabel(xValues[i], grain, withYear);

  let delta: IBigNumberModel['delta'] = null;
  const mode = readString(config, 'bigNumberComparisonMode', 'previous_period');
  if (readBool(config, 'bigNumberShowDelta', true) && current !== null && mode !== 'none') {
    let base: number | null = null;
    let against = '';
    const toDate = ctx.periodToDate;
    if (mode === 'previous_period' && trend && at >= 1 && toDate) {
      base = toDate.previous;
      against = `vs ${dayRange(toDate.from, toDate.to, toDate.through)}`;
    } else if (mode === 'previous_period' && trend && at >= 1) {
      base = values[at - 1];
      against = `vs ${xLabel(at - 1)}`;
    } else if (mode === 'first' && trend && at >= 1) {
      base = values[0];
      against = `vs ${xLabel(0)}`;
    } else if (mode === 'target') {
      base = readNumber(config, 'bigNumberTarget');
      against = base === null ? '' : `vs target ${format(base)}`;
    } else if (mode === 'manual') {
      base = readNumber(config, 'bigNumberComparisonValue');
      against = base === null ? '' : `vs ${format(base)}`;
    }
    if (base !== null) {
      const change = current - base;
      const ratio = base !== 0 ? change / Math.abs(base) : null;
      const arrow = change > 0 ? '↗' : change < 0 ? '↘' : '→';
      const absolute = formatSigned(change, (value) => format(value), MINUS);
      const style = readString(config, 'bigNumberDeltaFormat', 'percent');
      let text = ratio === null ? `${arrow} ${absolute}` : formatDelta(ratio);
      if (style === 'absolute') text = `${arrow} ${absolute}`;
      if (style === 'both' && ratio !== null) text = `${formatDelta(ratio)} (${absolute})`;
      const good = readBool(config, 'bigNumberPositiveIsGood', true);
      const tone = change === 0 ? 'flat' : change > 0 === good ? 'good' : 'bad';
      delta = { text, tone, against: readString(config, 'bigNumberComparisonLabel', against) };
    }
  }

  let secondaryText: string | null = null;
  if (secondary) {
    const second = toNumber(rows[at]?.[secondary.alias]);
    const secondFormat = valueFormatter(ctx, secondary.column, 'compact');
    if (second !== null) {
      secondaryText = `${readString(config, 'bigNumberSecondaryLabel', nameOf(ctx, secondary.column))}: ${secondFormat(second)}`;
    }
  }

  let freshnessText: string | null = null;
  if (freshness) {
    const latest = rows
      .map((row) => row[freshness.alias])
      .filter((value) => value !== null && value !== undefined && value !== '')
      .map(String)
      .sort()
      .pop();
    if (latest) freshnessText = `As of ${formatDateTime(latest)}`;
  }

  let progress: IBigNumberModel['progress'] = null;
  const target = readNumber(config, 'bigNumberTarget');
  if (readBool(config, 'bigNumberShowProgress', false) && target && current !== null) {
    const max = readNumber(config, 'bigNumberProgressMax') ?? target;
    progress = {
      share: Math.max(0, Math.min(1, current / (max || 1))),
      text: `${formatPercent(current / target, { decimals: 0 })} of the ${format(target)} target`
    };
  }

  const spark =
    readBool(config, 'bigNumberShowSparkline', true) && trend && values.length >= 2
      ? { labels: values.map((_, i) => xLabel(i)), values }
      : null;

  return {
    label,
    value: current === null ? null : `${prefix}${format(current)}${suffix}`,
    delta,
    subText: readString(config, 'bigNumberSubText'),
    secondary: secondaryText,
    freshness: freshnessText,
    progress,
    spark,
    footer: readString(config, 'bigNumberFooter'),
    color
  };
}

/** The sparkline: a thin line, area or bars across the card, with a tooltip per point. */
export function sparklineOption(
  ctx: IRenderContext,
  model: IBigNumberModel,
  format: (value: unknown) => string
): Option {
  const { config } = ctx;
  const type = readString(config, 'bigNumberSparklineType', 'area');
  const spark = model.spark ?? { labels: [], values: [] };
  const px = ctx.px ?? ((value: number) => value);
  return {
    ...baseOption(ctx),
    grid: { left: 2, right: 2, top: px(4), bottom: 2 },
    tooltip: tooltipPiece(ctx, {
      show: readBool(config, 'bigNumberShowSparklineTooltip', true),
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: ctx.theme.muted, type: 'dashed' } },
      formatter: (points: { dataIndex: number; value: unknown }[]) => {
        const point = points[0];
        if (!point) return '';
        return tooltipHtml(spark.labels[point.dataIndex] ?? '', [
          { name: model.label, value: format(point.value), color: model.color }
        ]);
      }
    }),
    xAxis: { type: 'category', data: spark.labels, show: false, boundaryGap: type === 'bar' },
    yAxis: { type: 'value', show: false, scale: type !== 'bar' },
    series: [
      type === 'bar'
        ? {
            type: 'bar',
            data: spark.values.map((value) => value ?? '-'),
            itemStyle: { color: withAlpha(model.color, 0.7), borderRadius: [px(2), px(2), 0, 0] },
            barCategoryGap: '25%'
          }
        : {
            type: 'line',
            data: spark.values.map((value) => value ?? '-'),
            smooth: readBool(config, 'bigNumberSparklineSmooth', true) ? 0.4 : false,
            showSymbol: false,
            symbolSize: px(8),
            lineStyle: { width: 2, color: model.color },
            itemStyle: { color: model.color },
            areaStyle:
              type === 'area'
                ? {
                    color: {
                      type: 'linear',
                      x: 0,
                      y: 0,
                      x2: 0,
                      y2: 1,
                      colorStops: [
                        { offset: 0, color: withAlpha(model.color, 0.22) },
                        { offset: 1, color: withAlpha(model.color, 0) }
                      ]
                    }
                  }
                : undefined
          }
    ]
  };
}
