/**
 * Pure ECharts option builder for Waterfall (plan 04, section 3.13.25): floating bars that carry a running
 * total from row to row, with the totals the config marks. See options-parts.ts for Pie and Funnel,
 * options-gauge.ts for Gauge and option-kit.ts for the shared pieces.
 */
import { categoryLabel, formatSigned, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  axisFormatter,
  baseOption,
  categoryAxis,
  gridPiece,
  nameOf,
  pxOf,
  readBool,
  readList,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type Row
} from './option-kit';

function waiting(title: string): IBuilt {
  return { option: null, message: { title } };
}

// ── Waterfall ───────────────────────────────────────────────────────────────────────────────────

export interface IWaterfallStep {
  label: string;
  kind: 'rise' | 'fall' | 'total';
  /** the change, or the level of a total */
  value: number;
  low: number;
  high: number;
  /** the running total after this step */
  end: number;
}

/**
 * The bars of a waterfall: each row a change from the running total, unless it is marked as a total
 * (the first row with "Use the first row as the opening total", or a name in `waterfallTotals`), which sets the
 * running total to its own value; then the end total ("Add an end total").
 */
export function waterfallSteps(
  rows: Row[],
  category: string,
  value: string,
  config: Record<string, unknown>,
  grain: string | null = null
): IWaterfallStep[] {
  const firstIsTotal = readBool(config, 'waterfallFirstIsTotal', false);
  const totals = new Set(readList(config, 'waterfallTotals'));
  const steps: IWaterfallStep[] = [];
  let running = 0;
  rows.forEach((row, i) => {
    const raw = row[category];
    const label = categoryLabel(raw, grain);
    const amount = toNumber(row[value]) ?? 0;
    if ((i === 0 && firstIsTotal) || totals.has(label) || totals.has(String(raw ?? ''))) {
      running = amount;
      steps.push({
        label,
        kind: 'total',
        value: amount,
        low: Math.min(0, amount),
        high: Math.max(0, amount),
        end: amount
      });
      return;
    }
    const start = running;
    running += amount;
    steps.push({
      label,
      kind: amount < 0 ? 'fall' : 'rise',
      value: amount,
      low: Math.min(start, running),
      high: Math.max(start, running),
      end: running
    });
  });
  if (readBool(config, 'waterfallShowTotal', true) && steps.length) {
    steps.push({
      label: readString(config, 'waterfallTotalLabel', 'Total'),
      kind: 'total',
      value: running,
      low: Math.min(0, running),
      high: Math.max(0, running),
      end: running
    });
  }
  return steps;
}

interface ICustomApi {
  value: (dimension: number) => number;
  coord: (point: [number, number]) => [number, number];
  size: (point: [number, number]) => number[];
}

/**
 * Waterfall (3.13.25): floating bars in data order, rises in brand cobalt, falls in red, totals in slate;
 * signed values over each bar ("+877,530"), dashed connectors from each bar's end to the next. Reads: x, y,
 * waterfallFirstIsTotal, waterfallTotals, waterfallShowTotal, waterfallTotalLabel, showDataLabels,
 * waterfallConnectors, showGrid, tooltipEnabled, waterfallRiseColor, waterfallFallColor,
 * waterfallTotalColor and the value format.
 */
export function waterfallOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const category = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!category || !measure) return waiting('Choose a category and a change value.');
  const grains = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const steps = waterfallSteps(ctx.rows, category, measure.alias, config, grains[category] ?? null);
  const format = valueFormatter(ctx, measure.column);
  const signed = (value: number) => formatSigned(value, (absolute) => format(absolute));
  const pick = (key: string, fallback: string) => {
    const value = readString(config, key);
    return /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
  };
  const colors = {
    rise: pick('waterfallRiseColor', theme.rise),
    fall: pick('waterfallFallColor', theme.fall),
    total: pick('waterfallTotalColor', theme.total)
  };
  const labels = readBool(config, 'showDataLabels', true);
  const connectors = readBool(config, 'waterfallConnectors', true);

  const renderItem = (_params: unknown, api: ICustomApi) => {
    const i = api.value(0);
    const step = steps[i];
    if (!step) return null;
    const [x, yLow] = api.coord([i, step.low]);
    const [, yHigh] = api.coord([i, step.high]);
    const width = api.size([1, 0])[0] * 0.6;
    const children: Record<string, unknown>[] = [
      {
        type: 'rect',
        shape: { x: x - width / 2, y: yHigh, width, height: Math.max(1, yLow - yHigh), r: px(2) },
        style: { fill: colors[step.kind] }
      }
    ];
    if (connectors && i < steps.length - 1) {
      const [, yEnd] = api.coord([i, step.end]);
      const [nextX] = api.coord([i + 1, step.end]);
      children.push({
        type: 'line',
        silent: true,
        shape: { x1: x + width / 2, y1: yEnd, x2: nextX - width / 2, y2: yEnd },
        style: { stroke: theme.muted, lineWidth: 1, lineDash: [4, 3] }
      });
    }
    if (labels) {
      const below = step.kind === 'fall' || (step.kind === 'total' && step.value < 0);
      children.push({
        type: 'text',
        silent: true,
        style: {
          text: step.kind === 'total' ? format(step.value) : signed(step.value),
          x,
          y: below ? yLow + px(4) : yHigh - px(4),
          align: 'center',
          verticalAlign: below ? 'top' : 'bottom',
          fill: theme.ink,
          fontSize: px(11),
          fontWeight: step.kind === 'total' ? 600 : 400
        }
      });
    }
    return { type: 'group', children };
  };

  return {
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, { top: 0, bottom: 0, left: 0, right: 0 }, { top: px(8) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { dataIndex: number }) => {
          const step = steps[item.dataIndex];
          if (!step) return '';
          if (step.kind === 'total')
            return tooltipHtml(step.label, [{ name: 'Total', value: format(step.value), color: colors.total }]);
          return tooltipHtml(step.label, [
            { name: 'Change', value: signed(step.value), color: colors[step.kind] },
            { name: 'Running total', value: format(step.end) }
          ]);
        }
      }),
      xAxis: categoryAxis(
        ctx,
        steps.map((step) => step.label),
        { name: readString(config, 'xAxisTitle') || undefined }
      ),
      yAxis: valueAxis(ctx, {
        name: readString(config, 'yAxisTitle') || undefined,
        showGrid: readBool(config, 'showGrid', true),
        formatter: axisFormatter(ctx, measure.column)
      }),
      series: [
        {
          type: 'custom',
          id: 'waterfall',
          name: nameOf(ctx, measure.column),
          renderItem,
          encode: { x: 0, y: [1, 2] },
          data: steps.map((step, i) => [i, step.low, step.high])
        }
      ]
    }
  };
}
