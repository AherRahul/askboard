/**
 * The pure ECharts option builder for Bullet (KPI, plan 04 section 3.13.18): each category's value as a
 * bar against its target mark, over grey bands for the qualitative ranges. It shares the ranking types'
 * category-axis layout (options-ranking.ts) and is checked with them in ranking-and-shares.test.ts.
 */
import { categoryLabel, formatPercent, toNumber } from '../format';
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
  readNumber,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import { RANKING_MAX_ROWS } from './options-ranking';
import { count, mixColor, niceStep, refuse, shortFormatter, type ICustomApi, type ICustomParams } from './series-grid';

export interface IBulletRow {
  name: string;
  value: number;
  target: number | null;
}

/** The qualitative ranges as shares of the target, ascending ("60, 90" is under 60%, 60% to 90%, over). */
export function bulletRanges(config: Record<string, unknown>): number[] {
  const given = config.bulletRanges === undefined ? ['60', '90'] : readList(config, 'bulletRanges');
  return [...new Set(given.map(Number).filter((value) => value > 0 && value < 1000))]
    .sort((a, b) => a - b)
    .map((value) => value / 100);
}

/** Which range a value falls in, as words for the tooltip. */
function rangeName(share: number, ranges: number[]): string {
  const percent = (ratio: number) => formatPercent(ratio, { decimals: 0 });
  if (ranges.length === 0) return '';
  if (share < ranges[0]) return `Under ${percent(ranges[0])} of target`;
  for (let i = 1; i < ranges.length; i += 1) {
    if (share < ranges[i]) return `${percent(ranges[i - 1])} to ${percent(ranges[i])} of target`;
  }
  return `${percent(ranges[ranges.length - 1])} of target or more`;
}

/**
 * Bullet (3.13.18): one row per category with the actual value as a dark bar, the target as a short
 * upright mark and the qualitative ranges (shares of the target) as grey bands behind, all on one scale.
 * The target comes from the TARGET column, or the fixed target in Customize for rows without one. Reads:
 * x, y.0 (value), y.1 (target column), bulletTarget, bulletRanges, bulletShowLabels, showGrid,
 * tooltipEnabled, colors and the value format.
 */
export function bulletOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const category = firstDim(plan, 'x');
  const valueMeasure = valueColumns(plan, 'y.0')[0];
  const targetMeasure = valueColumns(plan, 'y.1')[0];
  if (!valueMeasure) return refuse('Add the value field.');
  const fixed = readNumber(config, 'bulletTarget');
  const sums = new Map<string, { value: number; target: number | null }>();
  for (const row of ctx.rows) {
    const value = toNumber(row[valueMeasure.alias]);
    if (value === null) continue;
    const name = category ? categoryLabel(row[category]) : nameOf(ctx, valueMeasure.column);
    const entry = sums.get(name) ?? { value: 0, target: null };
    entry.value += value;
    const target = targetMeasure ? toNumber(row[targetMeasure.alias]) : null;
    if (target !== null) entry.target = (entry.target ?? 0) + target;
    sums.set(name, entry);
  }
  let rows: IBulletRow[] = [...sums].map(([name, entry]) => ({
    name,
    value: entry.value,
    target: entry.target ?? fixed
  }));
  if (rows.length === 0) return refuse('The value is empty for these filters.');
  const notes: string[] = [];
  if (rows.length > RANKING_MAX_ROWS) {
    notes.push(`Showing ${RANKING_MAX_ROWS} of ${rows.length} categories.`);
    rows = rows.slice(0, RANKING_MAX_ROWS);
  }
  const untargeted = rows.filter((row) => row.target === null).length;
  if (untargeted === rows.length)
    notes.push('Add a TARGET column, or set a fixed target in Customize, to see each value against it.');
  else if (untargeted)
    notes.push(
      `${count(untargeted, 'category')} without a target ${untargeted === 1 ? 'shows' : 'show'} the value only.`
    );

  const ranges = bulletRanges(config);
  const top = Math.max(
    ...rows.map((row) => Math.max(row.value, row.target ?? 0, (row.target ?? 0) * (ranges[ranges.length - 1] ?? 1)))
  );
  const bottom = Math.min(0, ...rows.map((row) => row.value));
  // The last band runs to the axis end, so the end is a whole number of ticks (about five of them):
  // an end between ticks would leave a stray label beside the last one.
  const step = niceStep((top * 1.08 - bottom * 1.08) / 5);
  const end = Math.ceil((top * 1.08) / step) * step;
  const start = bottom < 0 ? -Math.ceil((-bottom * 1.08) / step) * step : 0;
  const label = nameOf(ctx, valueMeasure.column);
  const color = seriesColor(ctx, 0, label, valueMeasure.column);
  const format = valueFormatter(ctx, valueMeasure.column);
  const short = shortFormatter(ctx, valueMeasure.column);
  // Grey bands from the muted ink, darkest for the lowest range.
  const shades = [0.34, 0.22, 0.12, 0.06].map((step) => mixColor(theme.surface, theme.muted, step));
  const showLabels = readBool(config, 'bulletShowLabels', true);
  const labelRoom = showLabels ? px(rows.some((row) => row.target) ? 96 : 64) : px(8);
  const shareOf = (row: IBulletRow) => (row.target ? row.value / row.target : null);

  const renderItem = (params: ICustomParams, api: ICustomApi) => {
    const row = rows[params.dataIndex];
    const [, y] = api.coord([0, params.dataIndex]);
    const band = Math.min(api.size([0, 1])[1] * 0.72, px(30));
    const x = (value: number) => api.coord([value, params.dataIndex])[0];
    const children: Record<string, unknown>[] = [];
    if (row.target !== null && row.target > 0) {
      const edges = [0, ...ranges.map((share) => share * row.target!), end].filter(
        (edge, i, list) => i === 0 || edge > list[i - 1]
      );
      for (let i = 0; i < edges.length - 1; i += 1) {
        const from = x(Math.min(edges[i], end));
        const to = x(Math.min(edges[i + 1], end));
        children.push({
          type: 'rect',
          shape: { x: from, y: y - band / 2, width: Math.max(0, to - from), height: band },
          style: { fill: shades[Math.min(i, shades.length - 1)] }
        });
      }
    } else {
      children.push({
        type: 'rect',
        shape: { x: x(0), y: y - band / 2, width: x(end) - x(0), height: band },
        style: { fill: shades[3] }
      });
    }
    const from = x(Math.min(0, row.value));
    const to = x(Math.max(0, row.value));
    children.push({
      type: 'rect',
      shape: { x: from, y: y - band / 6, width: Math.max(1, to - from), height: band / 3 },
      style: { fill: color }
    });
    if (row.target !== null) {
      children.push({
        type: 'rect',
        shape: { x: x(row.target) - px(1.5), y: y - band * 0.4, width: px(3), height: band * 0.8 },
        style: { fill: theme.ink }
      });
    }
    if (showLabels) {
      const share = shareOf(row);
      children.push({
        type: 'text',
        silent: true,
        style: {
          text: share === null ? short(row.value) : `${short(row.value)}  ${formatPercent(share, { decimals: 0 })}`,
          x: params.coordSys.x + params.coordSys.width + px(8),
          y,
          align: 'left',
          verticalAlign: 'middle',
          fill: theme.ink,
          fontSize: px(11)
        }
      });
    }
    return { type: 'group', children };
  };

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, { top: 0, bottom: 0, left: 0, right: 0 }, { right: labelRoom, top: px(8) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { dataIndex: number }) => {
          const row = rows[item.dataIndex];
          if (!row) return '';
          const lines = [{ name: label, value: format(row.value), color }];
          if (row.target !== null) lines.push({ name: 'Target', value: format(row.target), color: theme.ink });
          const share = shareOf(row);
          if (share !== null) {
            lines.push({ name: 'Share of target', value: formatPercent(share), color: '' });
            const range = rangeName(share, ranges);
            if (range) lines.push({ name: 'Range', value: range, color: '' });
          }
          return tooltipHtml(
            row.name,
            lines.map((line) => ({ ...line, color: line.color || undefined }))
          );
        }
      }),
      xAxis: {
        ...valueAxis(ctx, {
          min: start,
          max: end,
          showGrid: readBool(config, 'showGrid', false),
          formatter: axisFormatter(ctx, valueMeasure.column)
        }),
        interval: step
      },
      yAxis: {
        ...categoryAxis(
          ctx,
          rows.map((row) => row.name),
          { inverse: true, labelWidth: px(120) }
        ),
        axisLine: { show: false }
      },
      series: [
        {
          type: 'custom',
          id: 'bullet',
          name: label,
          renderItem,
          clip: false,
          encode: { x: [1, 2], y: 0 },
          data: rows.map((row, i) => ({ value: [i, Math.min(0, row.value), row.target ?? row.value], name: row.name }))
        }
      ]
    }
  };
}
