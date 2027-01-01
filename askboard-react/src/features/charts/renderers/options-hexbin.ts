/**
 * Option builder for Hexbin, a type that draws every row (raw reads) like Beeswarm and Parallel coordinates
 * in options-distribution.ts. Like options.ts it is pure: reply rows and config in, an ECharts option or a
 * message out.
 *
 * Hexbin places its marks in pixels: the hexagons are binned from the drawing box's size and drawn from
 * data-space corners, so they always tile edge to edge.
 */
import { categoryLabel, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  message,
  niceExtent,
  readIn,
  rowsText,
  surfaceRamp,
  type ICustomApi,
  type ICustomParams,
  type Shape
} from './drawing-kit';
import { scaleValue, unscaleValue } from './geo';
import {
  axisFormatter,
  baseOption,
  foldGroups,
  nameOf,
  OTHER,
  pxOf,
  readBool,
  readList,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';

// ── Hexbin ──────────────────────────────────────────────────────────────────────────────────────

export interface IHexBin {
  /** the hexagon's centre, in the same pixels as the points */
  x: number;
  y: number;
  count: number;
  /** the weights added up (the count again without a weight) */
  sum: number;
}

/**
 * Points (in pixels) gathered into pointy-topped hexagons of `radius`: each point joins the hexagon whose
 * centre is nearest. Rows sit 1.5 radii apart, and every other row is shifted half a hexagon across.
 */
export function hexBins(points: { x: number; y: number; weight?: number }[], radius: number): IHexBin[] {
  const dx = radius * Math.sqrt(3);
  const dy = radius * 1.5;
  const bins = new Map<string, IHexBin>();
  for (const point of points) {
    const py = point.y / dy;
    let row = Math.round(py);
    const px = point.x / dx - (row & 1) / 2;
    let column = Math.round(px);
    const offY = py - row;
    // Near a row boundary the nearest centre may be in the row above or below: compare the two.
    if (Math.abs(offY) * 3 > 1) {
      const offX = px - column;
      const column2 = column + (px < column ? -1 : 1) / 2;
      const row2 = row + (py < row ? -1 : 1);
      const offX2 = px - column2;
      const offY2 = py - row2;
      if (offX * offX + offY * offY > offX2 * offX2 + offY2 * offY2) {
        column = column2 + (row & 1 ? 1 : -1) / 2;
        row = row2;
      }
    }
    const key = `${column},${row}`;
    let bin = bins.get(key);
    if (!bin) {
      bin = { x: (column + (row & 1) / 2) * dx, y: row * dy, count: 0, sum: 0 };
      bins.set(key, bin);
    }
    bin.count += 1;
    bin.sum += point.weight ?? 1;
  }
  return [...bins.values()];
}

const MAX_PANELS = 6;

/** Rows and columns of panels for `count` small multiples in a box, keeping each panel near a 4:3 shape. */
export function panelGrid(count: number, width: number, height: number): { columns: number; rows: number } {
  let best = { columns: 1, rows: count, score: Infinity };
  for (let columns = 1; columns <= count; columns += 1) {
    const rows = Math.ceil(count / columns);
    const score = Math.abs(Math.log(width / columns / (height / rows) / 1.33));
    if (score < best.score) best = { columns, rows, score };
  }
  return { columns: best.columns, rows: best.rows };
}

/**
 * Hexbin (3.13.12): X against Y with the points gathered into hexagons shaded light to dark by how many
 * fall inside, or by the total or average of POINT SIZE. GROUP BY draws one panel per group (small
 * multiples on the same axes and the same colour scale). Reads: x, y, size, series, hexbinRadius,
 * hexbinMinCount, hexbinShadeBy (total, average), hexbinScale (linear, sqrt, log), hexbinShowLegend,
 * xAxisTitle, yAxisTitle, showGrid, tooltipEnabled and the value format.
 */
export function hexbinOption(ctx: IRenderContext): IBuilt {
  const { config, theme, rows } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const xMeasure = valueColumns(plan, 'x')[0];
  const yMeasure = valueColumns(plan, 'y')[0];
  const weightMeasure = valueColumns(plan, 'size')[0] ?? null;
  const groupColumn = firstDim(plan, 'series');
  if (!xMeasure || !yMeasure) return message('Add the X and Y numeric fields.');

  const xLabel = nameOf(ctx, xMeasure.column);
  const yLabel = nameOf(ctx, yMeasure.column);
  const weightLabel = weightMeasure ? nameOf(ctx, weightMeasure.column) : '';
  const points: { x: number; y: number; weight: number; group: string }[] = [];
  let skipped = 0;
  for (const row of rows) {
    const x = toNumber(row[xMeasure.alias]);
    const y = toNumber(row[yMeasure.alias]);
    const weight = weightMeasure ? toNumber(row[weightMeasure.alias]) : 1;
    if (x === null || y === null || weight === null) {
      skipped += 1;
      continue;
    }
    points.push({ x, y, weight, group: groupColumn ? categoryLabel(row[groupColumn]) : '' });
  }
  if (points.length === 0) {
    return message('There are no points to draw.', [
      `No row has a number in both ${xLabel} and ${yLabel}${weightMeasure ? ` and ${weightLabel}` : ''}.`
    ]);
  }

  // Panels: one per GROUP BY value (the largest five and "Other" past six), or one for everything.
  let panels = [''];
  if (groupColumn) {
    const totals = new Map<string, number>();
    for (const point of points) totals.set(point.group, (totals.get(point.group) ?? 0) + 1);
    const fold = foldGroups(totals, MAX_PANELS, readList(config, 'seriesOrder'));
    panels = fold.kept;
    for (const point of points) if (fold.folded.has(point.group)) point.group = OTHER;
  }

  // Shared axes, widened to round ticks, so panels compare at a glance.
  const [x0, x1] = niceExtent(points.map((point) => point.x));
  const [y0, y1] = niceExtent(points.map((point) => point.y));
  const width = ctx.size?.width ?? 640;
  const height = ctx.size?.height ?? 400;
  const showKey = readBool(config, 'hexbinShowLegend', true);
  const keyRoom = showKey ? px(34) : 0;
  const { columns, rows: panelRows } = panelGrid(panels.length, width, height - keyRoom);
  const titled = panels.length > 1;
  const gap = px(14);
  const axisLeft = px(56);
  const axisBottom = px(panels.length > 1 ? 26 : 44);
  const titleRoom = titled ? px(20) : 0;
  const cellWidth = (width - axisLeft - px(16) - gap * (columns - 1)) / columns;
  const cellHeight =
    (height - keyRoom - px(8) - axisBottom - (gap + titleRoom) * (panelRows - 1) - titleRoom) / panelRows;
  const plotWidth = Math.max(px(40), cellWidth);
  const plotHeight = Math.max(px(40), cellHeight);

  const radius = px(readIn(config, 'hexbinRadius', 12, 4, 60));
  const minCount = readIn(config, 'hexbinMinCount', 1, 1, 1_000_000);
  const shadeBy = weightMeasure ? readString(config, 'hexbinShadeBy', 'total') : 'count';
  const scale = readString(config, 'hexbinScale', 'sqrt');
  const toPx = (point: { x: number; y: number; weight: number }) => ({
    x: ((point.x - x0) / (x1 - x0)) * plotWidth,
    y: ((y1 - point.y) / (y1 - y0)) * plotHeight,
    weight: point.weight
  });
  const shown = (bin: IHexBin) =>
    shadeBy === 'average' ? bin.sum / bin.count : shadeBy === 'total' ? bin.sum : bin.count;

  const binned = panels.map((panel) =>
    hexBins(points.filter((point) => point.group === panel).map(toPx), radius).filter((bin) => bin.count >= minCount)
  );
  const all = binned.flat();
  if (all.length === 0) {
    return message('No hexagon has enough points to show.', [
      `Every hexagon has fewer than ${minCount} points. Lower "Hide hexagons with fewer points than" in Customize.`
    ]);
  }
  const scaled = all.map((bin) => scaleValue(shown(bin), scale));
  let low = Math.min(...scaled);
  const high = Math.max(...scaled);
  if (low === high) low = high - 1;

  const formatX = valueFormatter(ctx, xMeasure.column);
  const formatY = valueFormatter(ctx, yMeasure.column);
  const formatWeight = weightMeasure ? valueFormatter(ctx, weightMeasure.column) : (value: unknown) => String(value);
  const formatShade = (value: number) =>
    shadeBy === 'count' ? Math.round(value).toLocaleString(ctx.locale ?? 'en-US') : formatWeight(value);
  // A hexagon's corners in data units: the box was measured in pixels, the plot is drawn from data.
  const unitX = (x1 - x0) / plotWidth;
  const unitY = (y1 - y0) / plotHeight;
  const corners = [0, 1, 2, 3, 4, 5].map((k) => [
    Math.sin((k * Math.PI) / 3) * radius * unitX,
    Math.cos((k * Math.PI) / 3) * radius * unitY
  ]);
  const shape = (_params: ICustomParams, api: ICustomApi): Shape => {
    const cx = api.value(0);
    const cy = api.value(1);
    return {
      type: 'polygon',
      shape: { points: corners.map(([ox, oy]) => api.coord([cx + ox, cy + oy])) },
      // The visual map colours each hexagon by its shade (dimension 2).
      style: { fill: api.visual('color'), stroke: theme.surface, lineWidth: 1 },
      emphasis: { style: { stroke: theme.ink, lineWidth: 1.5 } }
    };
  };

  const ramp = surfaceRamp(theme, 5);
  const showGrid = readBool(config, 'showGrid', true);
  const grids: Record<string, unknown>[] = [];
  const xAxes: Record<string, unknown>[] = [];
  const yAxes: Record<string, unknown>[] = [];
  const graphic: Record<string, unknown>[] = [];
  const series: Record<string, unknown>[] = [];
  const xName = readString(config, 'xAxisTitle', xLabel);
  const yName = readString(config, 'yAxisTitle', yLabel);
  panels.forEach((panel, p) => {
    const column = p % columns;
    const row = Math.floor(p / columns);
    const left = axisLeft + column * (plotWidth + gap);
    const top = keyRoom + px(8) + titleRoom + row * (plotHeight + gap + titleRoom);
    const bottomRow = row === panelRows - 1 || p + columns >= panels.length;
    grids.push({ left, top, width: plotWidth, height: plotHeight });
    // Small multiples share their axes: ticks only along the outer edges.
    const xAxis = valueAxis(ctx, {
      name: panels.length === 1 ? xName : undefined,
      min: x0,
      max: x1,
      showGrid,
      gridType: 'dotted',
      formatter: axisFormatter(ctx, xMeasure.column)
    });
    const yAxis = valueAxis(ctx, {
      name: panels.length === 1 ? yName : undefined,
      min: y0,
      max: y1,
      showGrid,
      gridType: 'dotted',
      formatter: axisFormatter(ctx, yMeasure.column)
    });
    xAxes.push({ ...xAxis, gridIndex: p, nameGap: px(26), axisLabel: { ...xAxis.axisLabel, show: bottomRow } });
    yAxes.push({ ...yAxis, gridIndex: p, axisLabel: { ...yAxis.axisLabel, show: column === 0 } });
    if (titled) {
      graphic.push({
        type: 'text',
        left,
        top: top - titleRoom,
        silent: true,
        style: {
          text: panel,
          fill: theme.ink,
          fontSize: px(12),
          fontWeight: 600,
          width: plotWidth,
          overflow: 'truncate'
        }
      });
    }
    series.push({
      type: 'custom',
      id: `hexbin-${p}`,
      name: panel || yLabel,
      xAxisIndex: p,
      yAxisIndex: p,
      // A hexagon on the edge is cut at the plot instead of spilling over the axis labels.
      clip: true,
      renderItem: shape,
      // [centre x, centre y, shade (scaled), count, sum]
      encode: { x: 0, y: 1, tooltip: [3] },
      dimensions: ['x', 'y', 'shade', 'count', 'sum'],
      data: binned[p].map((bin) => ({
        name: '',
        value: [x0 + bin.x * unitX, y1 - bin.y * unitY, scaleValue(shown(bin), scale), bin.count, bin.sum],
        panel
      }))
    });
  });

  const shadeName =
    shadeBy === 'count' ? 'Points' : shadeBy === 'average' ? `Average ${weightLabel}` : `Total ${weightLabel}`;
  // The visual map colours the hexagons, so it stays when its key is hidden.
  const visualMap = {
    type: 'continuous',
    show: showKey,
    min: low,
    max: high,
    dimension: 2,
    seriesIndex: series.map((_, i) => i),
    orient: 'horizontal',
    right: px(16),
    top: 0,
    itemHeight: Math.min(px(160), width * 0.3),
    itemWidth: px(10),
    calculable: false,
    realtime: false,
    text: [formatShade(unscaleValue(high, scale)), `${shadeName}  ${formatShade(unscaleValue(low, scale))}`],
    textGap: px(6),
    textStyle: { color: theme.muted, fontSize: px(11) },
    inRange: { color: ramp }
  };

  return {
    note: skipped
      ? `${rowsText(skipped)} without numbers in both ${xLabel} and ${yLabel} ${skipped === 1 ? 'is' : 'are'} left out.`
      : null,
    option: {
      ...baseOption(ctx),
      grid: grids,
      xAxis: xAxes,
      yAxis: yAxes,
      graphic,
      visualMap,
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { data: { value: number[]; panel: string } }) => {
          const [cx, cy, , count, sum] = item.data.value;
          const lines = [
            { name: xLabel, value: `about ${formatX(cx)}` },
            { name: yLabel, value: `about ${formatY(cy)}` }
          ];
          if (weightMeasure) {
            lines.push({ name: `Total ${weightLabel}`, value: formatWeight(sum) });
            lines.push({ name: `Average ${weightLabel}`, value: formatWeight(sum / count) });
          }
          if (item.data.panel) lines.push({ name: nameOf(ctx, groupColumn ?? ''), value: item.data.panel });
          return tooltipHtml(rowsText(count, 'point'), lines);
        }
      }),
      series
    }
  };
}
