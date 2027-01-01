/**
 * Option builders for two of the types that draw every row (raw reads): Beeswarm and Parallel coordinates;
 * the third, Hexbin, is in options-hexbin.ts. Like options.ts they are pure: reply rows and config in, an
 * ECharts option or a message out.
 *
 * Beeswarm places its marks in pixels: the swarm is laid out inside the custom series' renderItem, where
 * the plot's real size is known (and kept until the size changes).
 */
import { categoryLabel, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  alpha,
  clamp,
  median,
  message,
  readIn,
  rowsText,
  type ICustomApi,
  type ICustomParams,
  type Shape
} from './drawing-kit';
import {
  axisFormatter,
  baseOption,
  categoryAxis,
  compareNames,
  foldGroups,
  gridPiece,
  legendPiece,
  legendPositionOf,
  nameOf,
  OTHER,
  pxOf,
  readBool,
  readList,
  readNumber,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';

// ── Beeswarm ────────────────────────────────────────────────────────────────────────────────────

/** More lanes than this and each one is too thin to read a distribution from. */
export const MAX_LANES = 24;

/**
 * The offsets (across the value axis) that keep dots apart: `xs` are the dots' positions along the axis
 * in pixels, `distance` the closest two dot centres may be. Dots are placed from left to right, each at
 * the offset nearest the centre line that touches no dot placed before it, so the swarm stays compact and
 * the same data always lands in the same place.
 */
export function swarmOffsets(xs: number[], distance: number): number[] {
  const order = xs.map((_, i) => i).sort((a, b) => xs[a] - xs[b] || a - b);
  const offsets = xs.map(() => 0);
  const placed: { x: number; y: number }[] = [];
  const reach = distance * distance - 1e-6;
  let start = 0;
  for (const i of order) {
    const x = xs[i];
    // Placed dots further left than one distance can no longer touch this one or any after it.
    while (start < placed.length && x - placed[start].x >= distance) start += 1;
    const near = placed.slice(start);
    const candidates = [0];
    for (const dot of near) {
      const dy = Math.sqrt(Math.max(0, distance * distance - (x - dot.x) ** 2));
      candidates.push(dot.y + dy, dot.y - dy);
    }
    candidates.sort((a, b) => Math.abs(a) - Math.abs(b) || a - b);
    const free = candidates.find((y) => near.every((dot) => (x - dot.x) ** 2 + (y - dot.y) ** 2 >= reach)) ?? 0;
    offsets[i] = free;
    placed.push({ x, y: free });
  }
  return offsets;
}

/**
 * Beeswarm (3.13.9): one dot per row along a horizontal value axis, a lane per CATEGORY value, dots nudged
 * up and down so none covers another, and a line at each lane's median. A lane too narrow for its swarm
 * squeezes it in. Reads: x (category), y (value), beeswarmPointSize (dot size), beeswarmSpacing (distance
 * between dot centres), beeswarmSort (name, median), beeswarmShowMedian, seriesOrder, xAxisTitle,
 * showGrid, tooltipEnabled, colors and the value format.
 */
export function beeswarmOption(ctx: IRenderContext): IBuilt {
  const { config, theme, rows } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const groupColumn = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!measure) return message('Add a numeric value field.');
  const label = nameOf(ctx, measure.column);
  const format = valueFormatter(ctx, measure.column);

  const values: number[] = [];
  const names: string[] = [];
  let skipped = 0;
  for (const row of rows) {
    const value = toNumber(row[measure.alias]);
    if (value === null) {
      skipped += 1;
      continue;
    }
    values.push(value);
    names.push(groupColumn ? categoryLabel(row[groupColumn]) : '');
  }
  if (values.length === 0)
    return message('There are no numbers to draw.', [`${label} has no numeric values for these filters.`]);

  const byLane = new Map<string, number[]>();
  names.forEach((name, i) => {
    const list = byLane.get(name) ?? [];
    list.push(values[i]);
    byLane.set(name, list);
  });
  if (byLane.size > MAX_LANES) {
    return message(`Too many groups for a beeswarm: ${byLane.size}.`, [
      `A beeswarm draws up to ${MAX_LANES} groups. Filter the data, or choose a category with fewer values.`
    ]);
  }
  const medians = new Map([...byLane].map(([name, list]) => [name, median(list)]));
  let lanes = [...byLane.keys()];
  if (readString(config, 'beeswarmSort', 'name') === 'median')
    lanes.sort((a, b) => (medians.get(b) ?? 0) - (medians.get(a) ?? 0) || compareNames(a, b));
  else lanes.sort(compareNames);
  const manual = readList(config, 'seriesOrder').filter((name) => lanes.includes(name));
  lanes = [...manual, ...lanes.filter((name) => !manual.includes(name))];
  const laneOf = new Map(lanes.map((name, i) => [name, i]));

  const color = seriesColor(ctx, 0, label, measure.column);
  const size = px(readIn(config, 'beeswarmPointSize', 6, 2, 24));
  const radius = size / 2;
  const distance = Math.max(size * 0.5, px(readIn(config, 'beeswarmSpacing', 6, 1, 40)));
  const showMedian = readBool(config, 'beeswarmShowMedian', true);
  const single = !groupColumn;

  // The swarm, laid out once per plot size: lanes are swarmed apart, then squeezed to fit their band.
  // reach[lane] is how far the lane's swarm spreads from its centre line, for the median mark.
  let cache: { key: string; points: { x: number; y: number }[]; reach: number[] } | null = null;
  const layout = (params: ICustomParams, api: ICustomApi) => {
    const { x, y, width, height } = params.coordSys;
    const key = `${x}|${y}|${width}|${height}`;
    if (cache?.key === key) return cache;
    const points = values.map(() => ({ x: 0, y: 0 }));
    const reach = lanes.map(() => 0);
    lanes.forEach((_, lane) => {
      const members = names.map((name, i) => (laneOf.get(name) === lane ? i : -1)).filter((i) => i >= 0);
      if (members.length === 0) return;
      const xs = members.map((i) => api.coord([values[i], lane])[0]);
      const centre = api.coord([values[members[0]], lane])[1];
      const band = single ? height : api.size([0, 1])[1];
      const offsets = swarmOffsets(xs, distance);
      const limit = Math.max(0, band / 2 - radius - px(2));
      const widest = Math.max(0, ...offsets.map(Math.abs));
      const squeeze = widest > limit && widest > 0 ? limit / widest : 1;
      members.forEach((i, k) => {
        points[i] = { x: xs[k], y: centre + offsets[k] * squeeze };
      });
      reach[lane] = widest * squeeze + radius;
    });
    cache = { key, points, reach };
    return cache;
  };

  const dots = (params: ICustomParams, api: ICustomApi): Shape => {
    const point = layout(params, api).points[params.dataIndex];
    return {
      type: 'circle',
      shape: { cx: point.x, cy: point.y, r: radius },
      style: { fill: color, stroke: theme.surface, lineWidth: size >= px(5) ? 1 : 0.5 },
      emphasis: { style: { stroke: theme.ink, lineWidth: 1.5 } }
    };
  };
  const medianLine = (params: ICustomParams, api: ICustomApi): Shape => {
    const lane = api.value(1);
    const [x, centre] = api.coord([api.value(0), lane]);
    // A little past the swarm's own spread, never past the lane: a tall line through an empty band reads as a
    // boundary, not a median.
    const band = (single ? params.coordSys.height : api.size([0, 1])[1]) * 0.42;
    const half = Math.min(band, Math.max(px(10), layout(params, api).reach[lane] + px(5)));
    return {
      type: 'line',
      shape: { x1: x, y1: centre - half, x2: x, y2: centre + half },
      style: { stroke: theme.ink, lineWidth: 2, opacity: 0.6 }
    };
  };

  const valueName = readString(config, 'xAxisTitle', label);
  const xAxis = {
    ...valueAxis(ctx, {
      name: valueName,
      scale: true,
      showGrid: readBool(config, 'showGrid', true),
      formatter: axisFormatter(ctx, measure.column)
    }),
    nameGap: px(28)
  };
  const yAxis = single
    ? { type: 'category', data: [''], show: false }
    : (() => {
        // Every lane keeps its name: ECharts' own guess skips some in a short box, and hideOverlap still
        // drops one that would really collide.
        const axis = categoryAxis(ctx, lanes, { inverse: true, labelWidth: px(110) });
        return { ...axis, axisLabel: { ...axis.axisLabel, interval: 0 } };
      })();

  const series: Record<string, unknown>[] = [];
  if (showMedian) {
    series.push({
      type: 'custom',
      id: 'beeswarm-median',
      name: 'Median',
      z: 1,
      renderItem: medianLine,
      encode: { x: 0, y: 1 },
      data: lanes.map((name, lane) => ({ name, value: [medians.get(name) ?? 0, lane] }))
    });
  }
  series.push({
    type: 'custom',
    id: 'beeswarm',
    name: label,
    z: 2,
    renderItem: dots,
    encode: { x: 0, y: 1 },
    data: values.map((value, i) => ({ name: names[i], value: [value, laneOf.get(names[i]) ?? 0] }))
  });

  return {
    note: skipped
      ? `${rowsText(skipped)} without a number in ${label} ${skipped === 1 ? 'is' : 'are'} left out.`
      : null,
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, { top: 0, bottom: 0, left: 0, right: 0 }, { right: px(16) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { seriesId?: string; name: string; value: number[] }) => {
          const value = format(item.value[0]);
          if (item.seriesId === 'beeswarm-median')
            return tooltipHtml(item.name || label, [{ name: `Median ${label}`, value }]);
          return tooltipHtml(item.name || label, [{ name: label, value, color }]);
        }
      }),
      xAxis,
      yAxis,
      series
    }
  };
}

// ── Parallel coordinates ────────────────────────────────────────────────────────────────────────

/**
 * Parallel coordinates (3.13.13): one upright axis per measure, one line per row across them, coloured by
 * SERIES (eight colours at most, the rest in "Other"). Lines fade as they multiply so the busy paths show
 * through; hovering one brings it forward. Reads: x (each line's name), y (two or more measures), series,
 * parallelSmooth, parallelOpacity, legendPosition, seriesOrder, tooltipEnabled, colors and the value format.
 */
export function parallelOption(ctx: IRenderContext): IBuilt {
  const { config, theme, rows } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const nameColumn = firstDim(plan, 'x');
  const groupColumn = firstDim(plan, 'series');
  const measures = valueColumns(plan, 'y');
  if (measures.length < 2) return message('Add at least two measures for a Parallel coordinates chart.');

  const lines: { name: string; group: string; values: number[] }[] = [];
  let skipped = 0;
  for (const row of rows) {
    const values = measures.map((measure) => toNumber(row[measure.alias]));
    if (values.some((value) => value === null)) {
      skipped += 1;
      continue;
    }
    lines.push({
      name: nameColumn ? categoryLabel(row[nameColumn]) : '',
      group: groupColumn ? categoryLabel(row[groupColumn]) : '',
      values: values as number[]
    });
  }
  if (lines.length === 0)
    return message('There are no complete rows to draw.', ['Every row is missing a number in at least one measure.']);

  let groups = [''];
  if (groupColumn) {
    const totals = new Map<string, number>();
    for (const line of lines) totals.set(line.group, (totals.get(line.group) ?? 0) + 1);
    const fold = foldGroups(totals, undefined, readList(config, 'seriesOrder'));
    groups = fold.kept;
    for (const line of lines) if (fold.folded.has(line.group)) line.group = OTHER;
  }

  const labels = measures.map((measure) => nameOf(ctx, measure.column));
  const formats = measures.map((measure) => valueFormatter(ctx, measure.column));
  const auto = lines.length <= 40 ? 0.85 : lines.length <= 200 ? 0.5 : lines.length <= 800 ? 0.3 : 0.18;
  const chosen = readNumber(config, 'parallelOpacity');
  const opacity = chosen === null ? auto : clamp(chosen / 100, 0.05, 1);
  const smooth = readBool(config, 'parallelSmooth', false);
  const position = legendPositionOf(config, 'bottom');
  const named = groups.filter(Boolean);
  const { legend, room } = legendPiece(ctx, named, position === 'left' || position === 'right' ? 'bottom' : position);
  // Long measure names sit over their axis: the outer two need room beside the plot.
  const nameWidth = Math.max(px(60), Math.min(px(140), ((ctx.size?.width ?? 640) - px(80)) / measures.length));

  const series = groups.map((group, g) => {
    // Without a group the one line is the first measure: a colour picked for it is under its raw name.
    const color = seriesColor(ctx, g, group || labels[0], group || measures[0].column);
    return {
      type: 'parallel',
      name: group || labels[0],
      color,
      smooth,
      lineStyle: { width: lines.length > 400 ? 1 : 1.5, opacity, color },
      emphasis: { lineStyle: { width: 2.5, opacity: 1 } },
      inactiveOpacity: 0.05,
      activeOpacity: 1,
      data: lines
        .filter((line) => line.group === group)
        .map((line) => ({ name: line.name, value: line.values, group: line.group }))
    };
  });

  return {
    note: skipped
      ? `${rowsText(skipped)} missing a number in one of the measures ${skipped === 1 ? 'is' : 'are'} left out.`
      : null,
    option: {
      ...baseOption(ctx),
      legend: { ...legend, icon: 'roundRect', itemWidth: px(14) },
      parallel: {
        left: px(16) + nameWidth / 2,
        right: px(16) + nameWidth / 2,
        top: px(34) + room.top,
        bottom: px(28) + room.bottom,
        parallelAxisDefault: {
          type: 'value',
          scale: true,
          nameLocation: 'end',
          nameGap: px(12),
          nameTextStyle: {
            color: theme.ink,
            fontSize: px(12),
            fontWeight: 600,
            width: nameWidth,
            overflow: 'truncate',
            ellipsis: '…'
          },
          axisLine: { lineStyle: { color: theme.axis, width: 1.5 } },
          axisTick: { show: false },
          // The ticks sit on top of the lines, so each wears a small surface pill to stay readable.
          axisLabel: {
            color: theme.muted,
            fontSize: px(11),
            hideOverlap: true,
            backgroundColor: alpha(theme.surface, 0.88),
            padding: [px(1), px(4)],
            borderRadius: px(3)
          },
          splitLine: { show: false }
        }
      },
      parallelAxis: measures.map((measure, i) => ({
        dim: i,
        name: labels[i],
        axisLabel: { formatter: (value: number) => axisFormatter(ctx, measure.column)(value) }
      })),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { name: string; color: string; data: { value: number[]; group: string } }) => {
          const rowsShown = labels.map((name, i) => ({ name, value: formats[i](item.data.value[i]) }));
          if (groupColumn) rowsShown.unshift({ name: nameOf(ctx, groupColumn), value: item.data.group });
          return tooltipHtml(item.name, rowsShown);
        }
      }),
      series
    }
  };
}
