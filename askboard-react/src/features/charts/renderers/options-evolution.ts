/**
 * Pure ECharts option builders for three Evolution types: Slope, Bump and Stream (plan 04, sections
 * 3.13.2 to 3.13.4; the Control chart is in options-control.ts). Like options.ts, each takes the render context and returns the option to
 * draw, or a message instead; time-charts.test.ts checks them directly.
 *
 * All three read X, Y METRICS and SERIES through seriesGrid() (series-grid.ts), so X runs in date order and
 * a click on a point reports the X label the dashboards cross-filter by, the same way Line does.
 */
import { formatPercent, formatSigned } from '../format';
import {
  axisFormatter,
  baseOption,
  categoryAxis,
  gridPiece,
  legendPiece,
  legendPositionOf,
  leftOutNote,
  MAX_SERIES,
  pxOf,
  readBool,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type LegendPosition
} from './option-kit';
import {
  count,
  mean,
  paintSeries,
  readNumberIn,
  refuse,
  seriesGrid,
  shortFormatter,
  type IAxisPoint,
  type IGridSeries
} from './series-grid';

/** The last value of a series that isn't blank, or null. */
function lastPresent(values: (number | null)[]): number | null {
  for (let i = values.length - 1; i >= 0; i -= 1) if (values[i] !== null) return values[i];
  return null;
}

/** The room a column of names takes beside the plot: the setting, but never more than a third of the box. */
function labelRoom(ctx: IRenderContext, wanted: number): number {
  const width = ctx.size?.width;
  return width ? Math.min(wanted, Math.max(pxOf(ctx)(48), width / 3)) : wanted;
}

// ── Slope ───────────────────────────────────────────────────────────────────────────────────────

/** A slope chart names each line at its ends, so it can carry more lines than a palette has colours. */
export const SLOPE_MAX = 24;

interface ISlopeLine {
  item: IGridSeries;
  from: number;
  to: number;
  /** the two ends as drawn (shares in "Share of each period's total") */
  shownFrom: number;
  shownTo: number;
}

/** Which lines stand out: those that rose, those that fell, or the three that moved most; null for all. */
export function slopeEmphasis(lines: { shownFrom: number; shownTo: number }[], mode: string): Set<number> | null {
  if (mode === 'up') return new Set(lines.flatMap((line, i) => (line.shownTo > line.shownFrom ? [i] : [])));
  if (mode === 'down') return new Set(lines.flatMap((line, i) => (line.shownTo < line.shownFrom ? [i] : [])));
  if (mode === 'biggest') {
    const moved = lines
      .map((line, i) => ({ i, size: Math.abs(line.shownTo - line.shownFrom) }))
      .sort((a, b) => b.size - a.size)
      .slice(0, 3);
    return new Set(moved.map((line) => line.i));
  }
  return null;
}

/**
 * Slope (3.13.2): every item as a line from the first period on X to the last, values (and names) written
 * at both ends, so who rose, who fell and who overtook whom reads at a glance. Periods between the two are
 * left out and the note says so. Reads: x, y, series, slopeScale (raw, share, log), slopeLabelMode (auto,
 * both, values, names, none), slopeEmphasis (none, up, down, biggest), slopeLabelWidth, legendPosition,
 * tooltipEnabled, colors, seriesOrder and the value format.
 */
export function slopeOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const grid = seriesGrid(ctx, {
    max: SLOPE_MAX,
    keep: 'largest',
    weight: (values) => Math.abs(lastPresent(values) ?? 0)
  });
  if (!grid) return refuse('Add a period field and one or more values.');
  if (grid.labels.length < 2) {
    return refuse('A slope chart compares two periods.', [
      'There is only one period for these filters. Choose a period field with at least two values, such as a year or a quarter.'
    ]);
  }
  const last = grid.labels.length - 1;
  const fromLabel = grid.labels[0];
  const toLabel = grid.labels[last];
  let scale = readString(config, 'slopeScale', 'raw');
  const notes: string[] = [];

  let lines: ISlopeLine[] = grid.series
    .filter((item) => item.values[0] !== null && item.values[last] !== null)
    .map((item) => ({
      item,
      from: item.values[0] as number,
      to: item.values[last] as number,
      shownFrom: item.values[0] as number,
      shownTo: item.values[last] as number
    }));
  const missing = grid.series.length - lines.length;
  if (lines.length === 0) {
    return refuse(`Nothing has a value in both ${fromLabel} and ${toLabel}.`, [
      'Each line joins the first period to the last one. Widen the filters, or choose another period field.'
    ]);
  }
  if (scale === 'log' && lines.some((line) => line.from <= 0 || line.to <= 0)) {
    scale = 'raw';
    notes.push('A log scale needs values above zero, so the values are drawn as they are.');
  }
  if (scale === 'share') {
    const fromTotal = lines.reduce((sum, line) => sum + line.from, 0);
    const toTotal = lines.reduce((sum, line) => sum + line.to, 0);
    lines = lines.map((line) => ({
      ...line,
      shownFrom: fromTotal ? line.from / fromTotal : 0,
      shownTo: toTotal ? line.to / toTotal : 0
    }));
  }
  // Colours follow the lines that are drawn; past eight they all take the brand slot and the end labels
  // name them.
  paintSeries(
    ctx,
    lines.map((line) => line.item)
  );

  if (last > 1)
    notes.push(`Comparing ${fromLabel} with ${toLabel}; the ${count(last - 1, 'period')} between are left out.`);
  if (missing)
    notes.push(`${count(missing, 'item')} without a value in both periods ${missing === 1 ? 'is' : 'are'} left out.`);
  if (grid.dropped) notes.push(`Showing the ${lines.length} largest items; ${grid.dropped} more are left out.`);

  const format = valueFormatter(ctx, grid.measures[0].column);
  const short = shortFormatter(ctx, grid.measures[0].column);
  const shown = (value: number) => (scale === 'share' ? formatPercent(value) : short(value));
  const labelMode = readString(config, 'slopeLabelMode', 'auto');
  const room = labelRoom(ctx, px(readNumberIn(config, 'slopeLabelWidth', 150, 60, 320)));
  const highlighted = slopeEmphasis(lines, readString(config, 'slopeEmphasis', 'none'));
  const labelText = (line: ISlopeLine, side: 'left' | 'right'): string => {
    const value = shown(side === 'left' ? line.shownFrom : line.shownTo);
    const name = line.item.name;
    if (labelMode === 'none') return '';
    if (labelMode === 'values') return value;
    if (labelMode === 'names') return name;
    if (labelMode === 'both') return side === 'left' ? `${name}  ${value}` : `${value}  ${name}`;
    // auto: the value on the left, the value and name on the right, where the eye ends
    return side === 'left' ? value : `${value}  ${name}`;
  };
  const leftRoom = labelMode === 'none' ? px(16) : labelMode === 'values' || labelMode === 'auto' ? px(64) : room;
  const rightRoom = labelMode === 'none' ? px(16) : labelMode === 'values' ? px(64) : room;

  const series = lines.map((line, i) => {
    const strong = !highlighted || highlighted.has(i);
    const color = strong ? line.item.color : theme.other;
    const label = (side: 'left' | 'right') => ({
      show: labelText(line, side) !== '',
      position: side,
      distance: px(8),
      formatter: labelText(line, side),
      color: strong ? theme.ink : theme.muted,
      fontSize: px(11),
      width: (side === 'left' ? leftRoom : rightRoom) - px(12),
      overflow: 'truncate',
      ellipsis: '…'
    });
    return {
      type: 'line',
      id: `slope-${i}`,
      name: line.item.name,
      color,
      z: strong ? 3 : 2,
      data: [
        { value: line.shownFrom, raw: line.from, label: label('left') },
        { value: line.shownTo, raw: line.to, label: label('right') }
      ],
      symbol: 'circle',
      symbolSize: px(8),
      showSymbol: true,
      lineStyle: { width: 2, color, opacity: strong ? 1 : 0.55 },
      itemStyle: { color, borderColor: theme.surface, borderWidth: 2, opacity: strong ? 1 : 0.55 },
      emphasis: { focus: 'series' },
      labelLayout: { hideOverlap: true }
    };
  });

  const position = legendPositionOf(config, 'none');
  const named = lines.length <= MAX_SERIES ? lines.map((line) => line.item.name) : [];
  const { legend, room: legendRoom } = legendPiece(
    ctx,
    named,
    position === 'left' || position === 'right' ? 'bottom' : position
  );

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      legend,
      grid: {
        left: leftRoom,
        right: rightRoom,
        top: px(36) + legendRoom.top,
        bottom: px(16) + legendRoom.bottom
      },
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (point: { seriesIndex: number; color: string }) => {
          const line = lines[point.seriesIndex];
          if (!line) return '';
          const rows = [
            { name: fromLabel, value: format(line.from), color: point.color },
            { name: toLabel, value: format(line.to), color: point.color },
            { name: 'Change', value: formatSigned(line.to - line.from, (absolute) => format(absolute)) }
          ];
          if (line.from !== 0)
            rows.push({
              name: 'Change %',
              value: formatSigned((line.to - line.from) / Math.abs(line.from), (a) => formatPercent(a))
            });
          if (scale === 'share') rows.push({ name: `Share in ${toLabel}`, value: formatPercent(line.shownTo) });
          return tooltipHtml(line.item.name, rows);
        }
      }),
      xAxis: {
        type: 'category',
        data: [fromLabel, toLabel],
        position: 'top',
        boundaryGap: false,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: theme.ink, fontSize: px(12), fontWeight: 600, margin: px(12) },
        splitLine: { show: true, lineStyle: { color: theme.axis } }
      },
      yAxis: { type: scale === 'log' ? 'log' : 'value', show: false, scale: true },
      series
    }
  };
}

// ── Bump ────────────────────────────────────────────────────────────────────────────────────────

/**
 * The rank of every series at every X: 1 is the highest value (or the lowest with `highest` off); a series
 * with no value at an X has no rank there. Ties keep the series order.
 */
export function bumpRanks(
  series: { values: (number | null)[] }[],
  points: number,
  highest = true
): (number | null)[][] {
  const ranks = series.map(() => Array<number | null>(points).fill(null));
  for (let i = 0; i < points; i += 1) {
    const present = series
      .map((item, s) => ({ s, value: item.values[i] }))
      .filter((entry): entry is { s: number; value: number } => entry.value !== null)
      .sort((a, b) => (highest ? b.value - a.value : a.value - b.value) || a.s - b.s);
    present.forEach((entry, rank) => {
      ranks[entry.s][i] = rank + 1;
    });
  }
  return ranks;
}

/**
 * Bump (3.13.3): each series' rank at each X, rank 1 at the top, as lines with markers, the names at the
 * right end. Ranks are taken among every series; the chart keeps the top N by their latest rank. Reads: x,
 * y, series, bumpRankBy (highest, lowest), bumpTopN, bumpShowEndLabels, bumpPointSize, showGrid,
 * legendPosition, tooltipEnabled, colors, seriesOrder and the value format (in the tooltip).
 */
export function bumpOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const grid = seriesGrid(ctx, { max: 10_000, keep: 'largest' });
  if (!grid) return refuse('Add a time field and one or more values.');
  if (grid.series.length < 2) {
    return refuse('A bump chart ranks two or more series.', [
      'Add a SERIES field, such as region or product, or a second value to rank against the first.'
    ]);
  }
  const points = grid.labels.length;
  const highest = readString(config, 'bumpRankBy', 'highest') !== 'lowest';
  const ranks = bumpRanks(grid.series, points, highest);
  const latest = (s: number): number => {
    for (let i = points - 1; i >= 0; i -= 1) {
      const rank = ranks[s][i];
      if (rank !== null) return rank + (points - 1 - i) * 10_000; // a rank from longer ago counts for less
    }
    return Number.POSITIVE_INFINITY;
  };
  const topN = Math.round(readNumberIn(config, 'bumpTopN', 8, 2, 20));
  const shown = grid.series
    .map((item, s) => ({ item, s }))
    .sort((a, b) => latest(a.s) - latest(b.s))
    .slice(0, topN)
    .sort((a, b) => a.s - b.s);
  paintSeries(
    ctx,
    shown.map((entry) => entry.item)
  );
  const maxRank = Math.max(
    1,
    ...shown.flatMap((entry) => ranks[entry.s].filter((rank): rank is number => rank !== null))
  );
  const format = valueFormatter(ctx, grid.measures[0].column);
  const ends = readBool(config, 'bumpShowEndLabels', true);
  const size = px(readNumberIn(config, 'bumpPointSize', 8, 4, 20));
  const longest = Math.max(...shown.map((entry) => entry.item.name.length));
  const endRoom = ends ? labelRoom(ctx, px(Math.min(160, 24 + longest * 6.5))) : px(16);

  const series = shown.map((entry) => ({
    type: 'line',
    id: `bump-${entry.s}`,
    name: entry.item.name,
    color: entry.item.color,
    data: ranks[entry.s].map((rank) => (rank === null ? '-' : rank)),
    smooth: 0.35,
    smoothMonotone: 'x',
    connectNulls: false,
    symbol: 'circle',
    symbolSize: size,
    showSymbol: true,
    lineStyle: { width: 2, color: entry.item.color },
    itemStyle: { color: entry.item.color, borderColor: theme.surface, borderWidth: 2 },
    emphasis: { focus: 'series' },
    endLabel: {
      show: ends,
      formatter: entry.item.name,
      color: theme.ink,
      fontSize: px(11),
      distance: px(8),
      width: endRoom - px(16),
      overflow: 'truncate',
      ellipsis: '…'
    },
    labelLayout: { hideOverlap: true }
  }));

  const position = legendPositionOf(config, 'none');
  const { legend, room } = legendPiece(
    ctx,
    shown.length <= MAX_SERIES ? shown.map((entry) => entry.item.name) : [],
    position === 'left' || position === 'right' ? 'bottom' : position
  );
  const note =
    grid.series.length > shown.length
      ? `Showing the top ${shown.length} of ${grid.series.length} by their latest rank; ranks count every series.`
      : null;

  return {
    note,
    option: {
      ...baseOption(ctx),
      legend,
      grid: gridPiece(ctx, room, { right: endRoom, top: px(4) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: theme.muted, type: 'dashed' } },
        formatter: (raw: IAxisPoint[]) => {
          const at = raw[0]?.dataIndex ?? 0;
          const rows = shown
            .map((entry) => ({ entry, rank: ranks[entry.s][at] }))
            .filter((row): row is { entry: (typeof shown)[number]; rank: number } => row.rank !== null)
            .sort((a, b) => a.rank - b.rank)
            .map(({ entry, rank }) => ({
              name: `${rank}. ${entry.item.name}`,
              value: format(entry.item.values[at]),
              color: entry.item.color
            }));
          return tooltipHtml(grid.labels[at] ?? '', rows);
        }
      }),
      xAxis: categoryAxis(ctx, grid.labels, { boundaryGap: true }),
      yAxis: {
        type: 'value',
        inverse: true,
        min: 1,
        max: maxRank,
        interval: 1,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: theme.muted, fontSize: px(11), formatter: (rank: number) => `#${rank}` },
        splitLine: { show: readBool(config, 'showGrid', true), lineStyle: { color: theme.grid } }
      },
      series
    }
  };
}

// ── Stream ──────────────────────────────────────────────────────────────────────────────────────

/** The index of each layer's largest value (when it peaks), for the inside-out order. */
function peakAt(values: number[]): number {
  let at = 0;
  values.forEach((value, i) => {
    if (value > values[at]) at = i;
  });
  return at;
}

/**
 * The stacking order of the layers, bottom first. Inside-out puts the layers that peak earliest in the
 * middle and alternates the rest above and below, so the big swells sit near the centre line (the
 * streamgraph order of Byron and Wattenberg, as in d3's stackOrderInsideOut).
 */
export function streamOrder(layers: number[][], mode: string): number[] {
  const indexes = layers.map((_, i) => i);
  const sums = layers.map((values) => values.reduce((sum, value) => sum + value, 0));
  if (mode === 'ascending') return indexes.sort((a, b) => sums[a] - sums[b]);
  if (mode === 'descending') return indexes.sort((a, b) => sums[b] - sums[a]);
  if (mode !== 'inside-out') return indexes;
  const byPeak = indexes.sort((a, b) => peakAt(layers[a]) - peakAt(layers[b]) || sums[b] - sums[a]);
  let top = 0;
  let bottom = 0;
  const tops: number[] = [];
  const bottoms: number[] = [];
  for (const i of byPeak) {
    if (top < bottom) {
      top += sums[i];
      tops.push(i);
    } else {
      bottom += sums[i];
      bottoms.push(i);
    }
  }
  return [...bottoms.reverse(), ...tops];
}

/**
 * The baseline the stack sits on at each point, for layers already in stacking order. Wiggle keeps the
 * layers' slopes as small as it can (Byron and Wattenberg; d3's stackOffsetWiggle), silhouette centres the
 * stack on zero, and zero and expand stand it on zero.
 */
export function streamBaseline(layers: number[][], offset: string): number[] {
  const points = layers[0]?.length ?? 0;
  const totals = Array.from({ length: points }, (_, i) => layers.reduce((sum, values) => sum + values[i], 0));
  if (offset === 'silhouette') return totals.map((total) => -total / 2);
  if (offset !== 'wiggle') return totals.map(() => 0);
  const baseline = [0];
  let y = 0;
  for (let i = 1; i < points; i += 1) {
    let weights = 0;
    let moves = 0;
    layers.forEach((values, j) => {
      let move = (values[i] - values[i - 1]) / 2;
      for (let k = 0; k < j; k += 1) move += layers[k][i] - layers[k][i - 1];
      weights += values[i];
      moves += move * values[i];
    });
    if (weights) y -= moves / weights;
    baseline.push(y);
  }
  // Centred on the mean of the silhouette, so the stream floats around the middle of the plot.
  const shift = mean(totals.map((total, i) => -total / 2 - baseline[i]));
  return baseline.map((value) => value + shift);
}

const STREAM_LEGENDS: LegendPosition[] = ['bottom', 'right', 'none'];

/**
 * Stream (3.13.4): the series as layers stacked around a floating centre line (a streamgraph), drawn with
 * ECharts' stacked areas on a hidden baseline series. Reads: x, y, series, streamOffset (wiggle,
 * silhouette, zero, expand), streamOrder (inside-out, descending, ascending, none), streamCurve (basis,
 * linear), streamFillOpacity, streamBorderWidth, showGrid, legendPosition (bottom, right, none),
 * tooltipEnabled, colors, seriesOrder and the value format.
 */
export function streamOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const grid = seriesGrid(ctx, { max: MAX_SERIES, keep: 'other' });
  if (!grid) return refuse('Add a time field and one or more values.');
  const below = grid.series.filter((item) => item.values.some((value) => value !== null && value < 0)).length;
  if (below) {
    return refuse("A stream chart can't show negative values.", [
      `${count(below, 'layer')} ${below === 1 ? 'goes' : 'go'} below zero. Its layers stack sizes on top of each other: show this data as a Line chart, or filter out the rows below zero.`
    ]);
  }
  if (grid.labels.length < 2) {
    return refuse('A stream needs at least two points in time.', [
      'There is only one for these filters. Widen the date range, or choose a finer time grain.'
    ]);
  }
  const offset = readString(config, 'streamOffset', 'wiggle');
  let layers = grid.series.map((item) => item.values.map((value) => value ?? 0));
  if (offset === 'expand') {
    const totals = grid.labels.map((_, i) => layers.reduce((sum, values) => sum + values[i], 0));
    layers = layers.map((values) => values.map((value, i) => (totals[i] ? value / totals[i] : 0)));
  }
  const order = streamOrder(layers, readString(config, 'streamOrder', 'inside-out'));
  const stacked = order.map((i) => layers[i]);
  const baseline = streamBaseline(stacked, offset);
  const smooth = readString(config, 'streamCurve', 'basis') === 'linear' ? false : 0.4;
  const opacity = readNumberIn(config, 'streamFillOpacity', 0.85, 0.1, 1);
  const gap = readNumberIn(config, 'streamBorderWidth', 2, 0, 8);
  const format = valueFormatter(ctx, grid.measures[0].column);
  const common = { type: 'line', stack: 'stream', stackStrategy: 'all', smooth, symbol: 'none', showSymbol: false };

  const series: Record<string, unknown>[] = [
    {
      ...common,
      id: 'stream-base',
      name: '',
      silent: true,
      tooltip: { show: false },
      lineStyle: { opacity: 0 },
      data: baseline
    },
    ...order.map((i) => {
      const item = grid.series[i];
      return {
        ...common,
        id: `stream-${i}`,
        name: item.name,
        color: item.color,
        // The top edge of each layer is drawn in the surface colour: the gap that tells the layers apart.
        lineStyle: { width: gap, color: theme.surface, opacity: gap ? 1 : 0 },
        areaStyle: { color: item.color, opacity },
        emphasis: { focus: 'series' },
        data: layers[i]
      };
    })
  ];

  const wanted = legendPositionOf(config, 'bottom');
  const position = STREAM_LEGENDS.includes(wanted) ? wanted : 'bottom';
  const { legend, room } = legendPiece(
    ctx,
    grid.series.map((item) => item.name),
    position,
    'roundRect'
  );
  const showAxis = offset === 'zero' || offset === 'expand';
  const yAxis = showAxis
    ? valueAxis(ctx, {
        min: 0,
        max: offset === 'expand' ? 1 : null,
        showGrid: readBool(config, 'showGrid', true),
        formatter:
          offset === 'expand'
            ? (tick: number) => formatPercent(tick, { decimals: 0 })
            : axisFormatter(ctx, grid.measures[0].column)
      })
    : { type: 'value', show: false, scale: true };

  return {
    option: {
      ...baseOption(ctx),
      legend,
      grid: gridPiece(ctx, room, showAxis ? {} : { left: px(8) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: theme.muted, type: 'dashed' } },
        formatter: (raw: IAxisPoint[]) => {
          const at = raw[0]?.dataIndex ?? 0;
          const total = grid.series.reduce((sum, item) => sum + (item.values[at] ?? 0), 0);
          // Top layer first, as they are stacked on screen.
          const rows = [...order].reverse().map((i) => {
            const item = grid.series[i];
            const value = item.values[at] ?? 0;
            return {
              name: item.name,
              value: total ? `${format(value)} (${formatPercent(value / total)})` : format(value),
              color: item.color
            };
          });
          if (grid.series.length > 1) rows.push({ name: 'Total', value: format(total), color: '' });
          return tooltipHtml(
            grid.labels[at] ?? '',
            rows.map((row) => ({ ...row, color: row.color || undefined }))
          );
        }
      }),
      xAxis: {
        ...categoryAxis(ctx, grid.labels, { boundaryGap: false }),
        splitLine: { show: readBool(config, 'showGrid', true), lineStyle: { color: theme.grid } }
      },
      yAxis,
      series
    },
    note: grid.dropped ? leftOutNote(grid.series.length / grid.measures.length, grid.dropped) : null
  };
}
