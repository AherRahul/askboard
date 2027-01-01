/**
 * Pure ECharts option builder for Scatter and Bubble (plan 04, sections 3.13.10 and 3.13.11): one point per
 * row or item on two value axes, sized by POINT SIZE, with quadrant lines and the standout points named. Like
 * options.ts (Bar and Line) it holds no state and touches no DOM, so options.test.ts checks it directly.
 */
import { categoryLabel, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  axisFormatter,
  baseOption,
  foldGroups,
  gridPiece,
  legendPiece,
  nameOf,
  OTHER,
  pxOf,
  readBool,
  readNumber,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type Row
} from './option-kit';
import { withAlpha } from './options';

function waiting(title: string): IBuilt {
  return { option: null, message: { title } };
}

// ── Scatter and Bubble ──────────────────────────────────────────────────────────────────────────

interface IPoint {
  x: number;
  y: number;
  size: number | null;
  group: string | null;
  name: string | null;
  row: Row;
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

/** Where the quadrant lines cross: the averages, the medians or typed values; null for "No quadrants". */
export function quadrantSplit(
  config: Record<string, unknown>,
  xs: number[],
  ys: number[]
): { x: number; y: number } | null {
  const mode = readString(config, 'quadrantMode', 'average');
  if (mode === 'none' || xs.length === 0) return null;
  if (mode === 'median') return { x: median(xs), y: median(ys) };
  if (mode === 'fixed') {
    const x = readNumber(config, 'quadrantX');
    const y = readNumber(config, 'quadrantY');
    return x === null || y === null ? null : { x, y };
  }
  return { x: xs.reduce((a, b) => a + b, 0) / xs.length, y: ys.reduce((a, b) => a + b, 0) / ys.length };
}

/** The points named on the chart: all of them up to 12 ("Standouts"), else the 5 furthest from the centre. */
export function namedPoints(points: { x: number; y: number }[], mode: string): Set<number> {
  if (mode === 'none') return new Set();
  if (mode === 'all' || points.length <= 12) return new Set(points.map((_, i) => i));
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const spanX = Math.max(...xs) - Math.min(...xs) || 1;
  const spanY = Math.max(...ys) - Math.min(...ys) || 1;
  const cx = xs.reduce((a, b) => a + b, 0) / xs.length;
  const cy = ys.reduce((a, b) => a + b, 0) / ys.length;
  const far = points
    .map((point, i) => ({ i, d: ((point.x - cx) / spanX) ** 2 + ((point.y - cy) / spanY) ** 2 }))
    .sort((a, b) => b.d - a.d)
    .slice(0, 5);
  return new Set(far.map((item) => item.i));
}

const QUADRANTS = [
  { key: 'quadrantTopLeft', label: 'Top left' },
  { key: 'quadrantTopRight', label: 'Top right' },
  { key: 'quadrantBottomLeft', label: 'Bottom left' },
  { key: 'quadrantBottomRight', label: 'Bottom right' }
];

/**
 * Scatter and Bubble (3.13.10, 3.13.11): one point per EACH POINT value (or per row without it), X and Y
 * measures on two value axes that fit the data, area by POINT SIZE, colour by COLOUR BY, dashed quadrant
 * lines and faint corner captions. Reads: scatterPointColumn, x, y, size, series, quadrantMode,
 * quadrantX, quadrantY, quadrantTopLeft/TopRight/BottomLeft/BottomRight, scatterColorMode, scatterLabels,
 * scatterXFormat, xAxisTitle, yAxisTitle, showGrid, tooltipEnabled, colors and the value format.
 */
export function scatterOption(ctx: IRenderContext): IBuilt {
  const { config, theme, rows } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const xMeasure = valueColumns(plan, 'x')[0];
  const yMeasure = valueColumns(plan, 'y')[0];
  const sizeMeasure = valueColumns(plan, 'size')[0] ?? null;
  const groupColumn = firstDim(plan, 'series');
  const nameColumn = firstDim(plan, 'scatterPointColumn');
  if (!xMeasure || !yMeasure) return waiting('Choose a measure for X and one for Y.');

  const points: IPoint[] = [];
  for (const row of rows) {
    const x = toNumber(row[xMeasure.alias]);
    const y = toNumber(row[yMeasure.alias]);
    if (x === null || y === null) continue;
    points.push({
      x,
      y,
      size: sizeMeasure ? toNumber(row[sizeMeasure.alias]) : null,
      group: groupColumn ? categoryLabel(row[groupColumn]) : null,
      name: nameColumn ? categoryLabel(row[nameColumn]) : null,
      row
    });
  }
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const split = quadrantSplit(config, xs, ys);

  const xLabel = nameOf(ctx, xMeasure.column);
  const yLabel = nameOf(ctx, yMeasure.column);
  const sizeLabel = sizeMeasure ? nameOf(ctx, sizeMeasure.column) : '';
  const formatY = valueFormatter(ctx, yMeasure.column);
  const xStyle = readString(config, 'scatterXFormat', 'dataset');
  const xConfig = xStyle === 'dataset' ? { ...config, yFormat: undefined } : { ...config, yFormat: xStyle };
  const xCtx = { ...ctx, config: xConfig };
  const formatX = valueFormatter(xCtx, xMeasure.column);
  const formatSize = sizeMeasure
    ? valueFormatter({ ...ctx, config: { ...config, yFormat: undefined } }, sizeMeasure.column)
    : null;

  const maxSize = Math.max(0, ...points.map((point) => Math.abs(point.size ?? 0)));
  const sized = Boolean(sizeMeasure) && maxSize > 0;
  const symbolSize = (point: IPoint): number =>
    sized ? Math.max(px(8), Math.sqrt(Math.abs(point.size ?? 0) / maxSize) * px(60)) : px(10);

  const colorMode = readString(config, 'scatterColorMode', groupColumn ? 'group' : 'single');
  const named = nameColumn ? namedPoints(points, readString(config, 'scatterLabels', 'auto')) : new Set<number>();

  // Which series each point joins.
  let groups: string[] = [];
  const groupOfPoint: string[] = [];
  if (colorMode === 'quadrant' && split) {
    const captions = QUADRANTS.map((quadrant) => readString(config, quadrant.key, quadrant.label));
    points.forEach((point) => {
      const top = point.y >= split.y;
      const right = point.x >= split.x;
      groupOfPoint.push(captions[top ? (right ? 1 : 0) : right ? 3 : 2]);
    });
    groups = captions.filter((caption) => groupOfPoint.includes(caption));
  } else if (colorMode === 'group' && groupColumn) {
    const totals = new Map<string, number>();
    points.forEach((point) => totals.set(point.group as string, (totals.get(point.group as string) ?? 0) + 1));
    const fold = foldGroups(totals);
    groups = fold.kept;
    points.forEach((point) =>
      groupOfPoint.push(fold.folded.has(point.group as string) ? OTHER : (point.group as string))
    );
  } else {
    groups = [yLabel];
    points.forEach(() => groupOfPoint.push(yLabel));
  }

  const series: Record<string, unknown>[] = groups.map((group, g) => {
    const color = seriesColor(ctx, g, group);
    return {
      type: 'scatter',
      name: group,
      color,
      itemStyle: { color: sized ? withAlpha(color, 0.6) : color, borderColor: color, borderWidth: 1 },
      emphasis: { focus: 'series' },
      labelLayout: { hideOverlap: true, moveOverlap: 'shiftY' },
      data: points
        .map((point, i) => ({ point, i }))
        .filter(({ i }) => groupOfPoint[i] === group)
        .map(({ point, i }) => ({
          value: [point.x, point.y],
          name: point.name ?? '',
          symbolSize: symbolSize(point),
          index: i,
          label: named.has(i)
            ? { show: true, position: 'right', formatter: point.name ?? '', color: theme.muted, fontSize: px(11) }
            : { show: false }
        }))
    };
  });

  if (split && series[0]) {
    series[0].markLine = {
      silent: true,
      symbol: 'none',
      label: { show: false },
      lineStyle: { color: theme.muted, type: 'dashed', width: 1 },
      data: [{ xAxis: split.x }, { yAxis: split.y }]
    };
  }
  const captions = QUADRANTS.map((quadrant) => readString(config, quadrant.key));
  if (split && captions.some(Boolean) && points.length) {
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const corners: [number, number, string][] = [
      [minX, maxY, 'right'],
      [maxX, maxY, 'left'],
      [minX, minY, 'right'],
      [maxX, minY, 'left']
    ];
    series.push({
      type: 'scatter',
      id: 'quadrant-captions',
      name: 'Quadrants',
      silent: true,
      symbolSize: 0,
      tooltip: { show: false },
      z: 0,
      data: corners
        .map(([x, y, position], i) => ({ caption: captions[i], x, y, position }))
        .filter((corner) => corner.caption)
        .map((corner) => ({
          value: [corner.x, corner.y],
          label: {
            show: true,
            position: corner.position,
            formatter: corner.caption,
            color: theme.muted,
            fontWeight: 600,
            fontSize: px(12),
            opacity: 0.75
          }
        }))
    });
  }
  const legendNames = groups.length >= 2 ? [...groups] : [];
  if (sized) {
    series.push({ type: 'scatter', name: `Size: ${sizeLabel}`, symbol: 'emptyCircle', color: theme.muted, data: [] });
    if (legendNames.length) legendNames.push(`Size: ${sizeLabel}`);
  }
  const { legend, room } = legendPiece(ctx, legendNames, 'top', 'circle');

  return {
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, room, { top: px(12), right: px(24) }),
      legend,
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { data: { index?: number } }) => {
          const point = item.data.index === undefined ? null : points[item.data.index];
          if (!point) return '';
          const lines = [
            { name: xLabel, value: formatX(point.x) },
            { name: yLabel, value: formatY(point.y) }
          ];
          if (formatSize && point.size !== null) lines.push({ name: sizeLabel, value: formatSize(point.size) });
          if (point.group !== null && groupColumn) lines.push({ name: nameOf(ctx, groupColumn), value: point.group });
          return tooltipHtml(point.name ?? '', lines);
        }
      }),
      xAxis: valueAxis(xCtx, {
        name: readString(config, 'xAxisTitle', xLabel),
        nameAtEnd: true,
        scale: true,
        showGrid: readBool(config, 'showGrid', true),
        gridType: 'dotted',
        formatter: axisFormatter(xCtx, xMeasure.column)
      }),
      yAxis: valueAxis(ctx, {
        name: readString(config, 'yAxisTitle', yLabel),
        nameAtEnd: true,
        scale: true,
        showGrid: readBool(config, 'showGrid', true),
        gridType: 'dotted',
        formatter: axisFormatter(ctx, yMeasure.column)
      }),
      series
    }
  };
}
