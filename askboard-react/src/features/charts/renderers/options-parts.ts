/**
 * Pure ECharts option builders for Pie and Funnel (plan 04, sections 3.13.14 and 3.13.23). See options.ts
 * for the axis charts, options-waterfall.ts for Waterfall, options-gauge.ts for Gauge and option-kit.ts for
 * the shared pieces.
 */
import { categoryLabel, cutLabel, formatPercent, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  baseOption,
  compareNames,
  gridPiece,
  legendPiece,
  legendPositionOf,
  MAX_SERIES,
  nameOf,
  pxOf,
  readBool,
  readList,
  readNumber,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type Row
} from './option-kit';
import { wrapLegend } from './series-grid';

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

// ── Pie ─────────────────────────────────────────────────────────────────────────────────────────

export interface ISlice {
  name: string;
  value: number;
  other?: boolean;
}

/**
 * The slices of a pie: values added up per category, blanks and negatives handled, sorted, and the
 * smallest folded into "Other" (by Top N, by "Other under %", and always past eight slices).
 * Returns a message instead when negatives are set to "Show error".
 */
export function pieSlices(
  rows: Row[],
  category: string,
  value: string,
  config: Record<string, unknown>
): { slices: ISlice[]; error?: string } {
  const blankMode = readString(config, 'pieBlankMode', 'blank');
  const negativeMode = readString(config, 'pieNegativeMode', 'hide');
  const sums = new Map<string, number>();
  for (const row of rows) {
    const raw = row[category];
    if ((raw === null || raw === undefined || raw === '') && blankMode === 'hide') continue;
    const number = toNumber(row[value]);
    if (number === null) continue;
    const name = categoryLabel(raw);
    sums.set(name, (sums.get(name) ?? 0) + number);
  }
  let slices: ISlice[] = [...sums].map(([name, total]) => ({ name, value: total }));
  const negatives = slices.filter((slice) => slice.value < 0).length;
  if (negatives && negativeMode === 'error') {
    return {
      slices: [],
      error: `A pie cannot show negative values: ${negatives} ${negatives === 1 ? 'slice is' : 'slices are'} below zero.`
    };
  }
  slices = slices
    .map((slice) => (negativeMode === 'absolute' ? { ...slice, value: Math.abs(slice.value) } : slice))
    .filter((slice) => slice.value > 0);

  const sortBy = readString(config, 'pieSortBy', 'value');
  const direction = readString(config, 'pieSortDir', 'desc') === 'asc' ? 1 : -1;
  if (sortBy === 'value') slices.sort((a, b) => (a.value - b.value) * direction);
  if (sortBy === 'name') slices.sort((a, b) => compareNames(a.name, b.name) * direction);
  const manual = readList(config, 'seriesOrder');
  if (manual.length) {
    const first = manual
      .map((name) => slices.find((slice) => slice.name === name))
      .filter((slice): slice is ISlice => !!slice);
    slices = [...first, ...slices.filter((slice) => !manual.includes(slice.name))];
  }

  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  const topN = readNumber(config, 'pieTopN');
  const otherUnder = readNumber(config, 'pieOtherPercent');
  let rest = 0;
  let kept: ISlice[] = [];
  slices.forEach((slice, i) => {
    const small = otherUnder !== null && otherUnder > 0 && (slice.value / total) * 100 < otherUnder;
    const beyond = topN !== null && topN > 0 && i >= topN;
    if (small || beyond) rest += slice.value;
    else kept.push(slice);
  });
  const room = rest > 0 ? MAX_SERIES - 1 : MAX_SERIES;
  if (kept.length > room) {
    // Keep the largest (in the order they stand), fold the rest.
    const largest = new Set(
      [...kept]
        .sort((a, b) => b.value - a.value)
        .slice(0, MAX_SERIES - 1)
        .map((slice) => slice.name)
    );
    rest += kept.filter((slice) => !largest.has(slice.name)).reduce((sum, slice) => sum + slice.value, 0);
    kept = kept.filter((slice) => largest.has(slice.name));
  }
  if (rest > 0) kept.push({ name: readString(config, 'pieOtherLabel', 'Other'), value: rest, other: true });
  return { slices: kept };
}

/** The text on a slice for a label mode ("Latin Ameri… 14.0%"). */
export function pieLabel(mode: string, name: string, value: string, percent: string): string {
  switch (mode) {
    case 'name':
      return name;
    case 'value':
      return value;
    case 'percent':
      return percent;
    case 'name_value':
      return `${name} ${value}`;
    case 'none':
      return '';
    default:
      return `${name} ${percent}`;
  }
}

/**
 * Pie (3.13.23): slices clockwise from 12 o'clock, largest first, a 2 px surface gap between them, labels
 * outside with leader lines. Reads: x, y, pieSemi, pieRose, pieCenterTotal, pieInnerRadius,
 * pieOuterRadius, pieSliceGap, pieCornerRadius, pieStartAngle, pieEndAngle, pieBlankMode, pieNegativeMode,
 * seriesOrder, pieLabelMode, pieLabelPosition, pieMinLabelPercent, pieMaxLabelChars, tooltipEnabled,
 * pieShowTooltipPercent, legendPosition, pieSortBy, pieSortDir, pieTopN, pieOtherPercent, pieOtherLabel,
 * colors and the value format. HIERARCHY and SMALL MULTIPLE are added up into the one pie for now.
 */
export function pieOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const category = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!category || !measure) return waiting('Choose a category and a value.');
  const { slices, error } = pieSlices(ctx.rows, category, measure.alias, config);
  if (error) return { option: null, message: { title: error } };
  if (slices.length === 0) return { option: null, message: { title: 'There is nothing above zero to draw as a pie.' } };

  const format = valueFormatter(ctx, measure.column);
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  const share = (value: number) => formatPercent(total ? value / total : 0, { decimals: 1 });
  const labelMode = readString(config, 'pieLabelMode', 'name_percent');
  const inside = readString(config, 'pieLabelPosition', 'outside') === 'inside';
  const minLabel = readNumber(config, 'pieMinLabelPercent') ?? 0;
  const maxChars = readNumber(config, 'pieMaxLabelChars');
  const semi = readBool(config, 'pieSemi', false);
  let innerRadius = clamp(readNumber(config, 'pieInnerRadius') ?? 0, 0, 90);
  const outerRadius = clamp(readNumber(config, 'pieOuterRadius') ?? 75, 10, 100);
  if (innerRadius >= outerRadius) innerRadius = Math.max(0, outerRadius - 10);
  const gap = readNumber(config, 'pieSliceGap') ?? 0;
  const corner = readNumber(config, 'pieCornerRadius') ?? 0;
  const startAngle = readNumber(config, 'pieStartAngle') ?? 90;
  const endAngle = readNumber(config, 'pieEndAngle');
  const position = legendPositionOf(config);
  const names = slices.map((slice) => slice.name);
  const { legend } = legendPiece(ctx, names, position, 'roundRect');
  const legendShown = names.length >= 2 && position !== 'none';
  const centerX = legendShown && position === 'left' ? 58 : legendShown && position === 'right' ? 42 : 50;
  let centerY = legendShown && position === 'bottom' ? 46 : legendShown && position === 'top' ? 54 : 50;
  if (semi) centerY += 20;
  // A legend above or below that would page behind arrows (the last name cut off) wraps onto a second row
  // instead; the pie moves away from it and shrinks by that row, so the two never meet.
  const legendRoom = { top: 0, bottom: 0, left: 0, right: 0 };
  if (legendShown) wrapLegend(ctx, legend, legendRoom, names);
  const extra = legendRoom.top + legendRoom.bottom;
  const height = ctx.size?.height ?? 0;
  const short = ctx.size ? Math.min(ctx.size.width, height) : 0;
  const fit = extra > 0 && short > 0 ? Math.min(1, (height - extra) / short) : 1;
  if (extra > 0 && height > 0) centerY += ((legendRoom.top - legendRoom.bottom) / 2 / height) * 100;
  const outer = outerRadius * fit;
  const inner = innerRadius * fit;
  const center = [`${centerX}%`, `${centerY}%`];
  const textOf = (mode: string, slice: { name: string; value: number }) =>
    pieLabel(mode, cutLabel(slice.name, maxChars), format(slice.value), share(slice.value));

  // In a narrow tile the names outside the pie would be cut ("Stapl…"); the legend already names each
  // slice, so the slices then show only their share (or value).
  let mode = labelMode;
  const box = ctx.size;
  const named = labelMode === 'name' || labelMode === 'name_percent' || labelMode === 'name_value';
  if (box && named && !inside && legendShown && readNumber(config, 'pieOuterRadius') === null) {
    const radius = (Math.min(box.width, box.height) / 2) * (outer / 100);
    const side = (Math.min(centerX, 100 - centerX) / 100) * box.width;
    const room = side - radius - px(30); // the leader line and a margin
    const longest = Math.max(...slices.map((slice) => textOf(labelMode, slice).length));
    if (longest * px(12) * 0.55 > room) mode = labelMode === 'name_value' ? 'value' : 'percent';
  }

  let colorIndex = 0;
  const data = slices.map((slice) => {
    // Slices take the palette in order; a colour picked for a slice's name wins.
    const color = slice.other ? theme.other : seriesColor(ctx, colorIndex++, slice.name);
    const percent = total ? (slice.value / total) * 100 : 0;
    const text = textOf(mode, slice);
    return {
      name: slice.name,
      value: slice.value,
      itemStyle: { color },
      label: { show: labelMode !== 'none' && percent >= minLabel && text !== '', formatter: plain(text) }
    };
  });

  const series: Record<string, unknown>[] = [
    {
      type: 'pie',
      name: nameOf(ctx, measure.column),
      center,
      radius: [`${inner}%`, `${outer}%`],
      roseType: readBool(config, 'pieRose', false) ? 'radius' : undefined,
      startAngle: semi ? 180 : startAngle,
      endAngle: semi ? 360 : endAngle !== null && endAngle !== startAngle - 360 ? endAngle : 'auto',
      clockwise: true,
      avoidLabelOverlap: true,
      itemStyle: { borderColor: theme.surface, borderWidth: Math.max(1, gap / 2), borderRadius: px(corner) },
      label: {
        position: inside ? 'inside' : 'outside',
        color: inside ? '#ffffff' : theme.ink,
        fontSize: px(12)
      },
      labelLine: { show: !inside, length: px(10), length2: px(12), lineStyle: { color: theme.axis } },
      emphasis: { scale: true, scaleSize: px(4) },
      data
    }
  ];
  if (readBool(config, 'pieCenterTotal', false) && innerRadius > 0) {
    series.push({
      type: 'pie',
      id: 'center-total',
      center,
      radius: ['0%', `${Math.max(0, inner - 2)}%`],
      startAngle: semi ? 180 : 90,
      endAngle: semi ? 360 : 'auto',
      silent: true,
      tooltip: { show: false },
      labelLine: { show: false },
      label: {
        show: true,
        position: 'center',
        formatter: `{total|${plain(format(total))}}\n{caption|Total}`,
        rich: {
          total: { color: theme.ink, fontSize: px(20), fontWeight: 600, lineHeight: px(26) },
          caption: { color: theme.muted, fontSize: px(12) }
        }
      },
      itemStyle: { color: 'transparent' },
      data: [{ name: '', value: 1 }]
    });
  }

  return {
    option: {
      ...baseOption(ctx),
      legend,
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { name: string; value: number; color: string }) =>
          tooltipHtml(item.name, [
            {
              name: nameOf(ctx, measure.column),
              value: readBool(config, 'pieShowTooltipPercent', true)
                ? `${format(item.value)} (${share(item.value)})`
                : format(item.value),
              color: item.color
            }
          ])
      }),
      series
    }
  };
}

// ── Funnel ──────────────────────────────────────────────────────────────────────────────────────

export interface IStage {
  name: string;
  value: number;
}

/** The stages: one per STAGE value (added up), or one per measure without a stage field. */
export function funnelStages(ctx: IRenderContext): IStage[] | null {
  const plan = planColumns(ctx.chartType, ctx.config, ctx.columns);
  const stageColumn = firstDim(plan, 'x');
  const measures = valueColumns(plan, 'y');
  if (measures.length === 0) return null;
  let stages: IStage[];
  if (stageColumn) {
    const sums = new Map<string, number>();
    for (const row of ctx.rows) {
      const name = categoryLabel(row[stageColumn]);
      sums.set(name, (sums.get(name) ?? 0) + (toNumber(row[measures[0].alias]) ?? 0));
    }
    stages = [...sums].map(([name, value]) => ({ name, value }));
  } else {
    const row = ctx.rows[0] ?? {};
    stages = measures.map((measure) => ({
      name: nameOf(ctx, measure.column),
      value: toNumber(row[measure.alias]) ?? 0
    }));
  }
  if (readBool(ctx.config, 'funnelSortByValue', true)) stages.sort((a, b) => b.value - a.value);
  return stages;
}

/**
 * "90% carried on": a stage over the one above it (blank for the first stage), whole from 1% and with the
 * decimals a smaller step needs ("0.3% carried on", not "0%"), as smallShare() writes it.
 */
export function carriedOn(stages: IStage[], index: number): string {
  if (index === 0) return '';
  const above = stages[index - 1].value;
  return above ? `${smallShare(stages[index].value / above)} carried on` : '';
}

/**
 * A share of the first stage: whole percents from 1% up, then one or two decimals so a small stage does not
 * read "0%" (leads from ad impressions are often 0.1%).
 */
export function smallShare(ratio: number): string {
  const percent = ratio * 100;
  if (percent === 0 || percent >= 1) return `${Math.round(percent)}%`;
  if (percent >= 0.1) return `${Math.round(percent * 10) / 10}%`;
  return percent >= 0.01 ? `${Math.round(percent * 100) / 100}%` : '<0.01%';
}

/**
 * Funnel (3.13.14): one bar per stage, widest first, centred or lined up on the left; each bar shows its
 * value and its share of the first stage, and each stage after the first says how much of the stage above
 * carried on. Reads: x, y, funnelSortByValue, funnelAlign, funnelShowConversion, tooltipEnabled, colors and
 * the value format.
 */
export function funnelOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const stages = funnelStages(ctx);
  if (!stages) return waiting('Add one measure plus a stage field, or a separate measure for each stage.');
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const measure = valueColumns(plan, 'y')[0];
  const label = nameOf(ctx, measure.column);
  const color = seriesColor(ctx, 0, label, measure.column);
  const max = Math.max(0, ...stages.map((stage) => stage.value));
  const first = stages[0]?.value ?? 0;
  const centred = readString(config, 'funnelAlign', 'center') !== 'left';
  const conversion = readBool(config, 'funnelShowConversion', true);
  const short = valueFormatter(ctx, measure.column, 'compact');
  const full = valueFormatter(ctx, measure.column);
  const shareOfFirst = (value: number) => (first ? smallShare(value / first) : '');

  return {
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, { top: 0, bottom: 0, left: 0, right: 0 }, { right: px(8) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { dataIndex: number; seriesId?: string }) => {
          const stage = stages[item.dataIndex];
          if (!stage) return '';
          const rows = [
            { name: label, value: full(stage.value), color },
            { name: 'Share of the first stage', value: shareOfFirst(stage.value) }
          ];
          const carried = carriedOn(stages, item.dataIndex);
          if (carried)
            rows.push({ name: 'Carried on from the stage above', value: carried.replace(' carried on', '') });
          return tooltipHtml(stage.name, rows);
        }
      }),
      xAxis: { type: 'value', show: false, max: max || 1 },
      yAxis: {
        type: 'category',
        inverse: true,
        data: stages.map((stage) => stage.name),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          formatter: (name: string, index: number) => {
            const carried = conversion ? carriedOn(stages, index) : '';
            return carried
              ? `{name|${plain(cutLabel(name, 24))}}\n{carried|⌄ ${carried}}`
              : `{name|${plain(cutLabel(name, 24))}}`;
          },
          rich: {
            name: { color: theme.ink, fontSize: px(12), fontWeight: 500, lineHeight: px(16) },
            carried: { color: theme.muted, fontSize: px(11), lineHeight: px(14) }
          }
        }
      },
      series: [
        {
          type: 'bar',
          id: 'funnel-offset',
          stack: 'funnel',
          silent: true,
          tooltip: { show: false },
          itemStyle: { color: 'transparent' },
          emphasis: { disabled: true },
          data: stages.map((stage) => (centred ? (max - Math.max(0, stage.value)) / 2 : 0))
        },
        {
          type: 'bar',
          id: 'funnel-stages',
          name: label,
          stack: 'funnel',
          barCategoryGap: '30%',
          itemStyle: { color, borderRadius: px(4) },
          data: stages.map((stage) => {
            const wide = max > 0 && stage.value / max >= 0.3;
            return {
              value: Math.max(0, stage.value),
              label: {
                show: true,
                position: wide ? 'inside' : 'right',
                color: wide ? '#ffffff' : theme.ink,
                fontSize: px(12),
                fontWeight: 600,
                formatter: `${short(stage.value)}  ${shareOfFirst(stage.value)}`.trim()
              }
            };
          })
        }
      ]
    }
  };
}
