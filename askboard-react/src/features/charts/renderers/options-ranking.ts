/**
 * Pure ECharts option builders for two Ranking types that put categories side by side: Tornado and Dot
 * plot (plan 04 sections 3.13.31 and 3.13.32). Each lists its categories down a category axis, biggest
 * first, with one value axis across; Bullet (options-bullet.ts) shares the layout. ranking-and-shares.test.ts
 * checks them.
 */
import { categoryLabel, formatSigned, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  axisFormatter,
  baseOption,
  categoryAxis,
  compareNames,
  gridPiece,
  legendPiece,
  legendPositionOf,
  leftOutNote,
  MAX_SERIES,
  nameOf,
  pxOf,
  readBool,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import {
  clamp,
  mean,
  niceCeil,
  quantile,
  readNumberIn,
  refuse,
  seriesGrid,
  shortFormatter,
  textWidth,
  type ICustomApi,
  type ICustomParams
} from './series-grid';

/** More rows than this crowd the axis; the biggest are kept and the note says how many are left out. */
export const RANKING_MAX_ROWS = 60;

// ── Tornado ─────────────────────────────────────────────────────────────────────────────────────

export interface ITornadoRow {
  name: string;
  /** the first value (the left side when there are two) */
  a: number;
  /** the second value (the right side), or null with one value */
  b: number | null;
  /** how far the bar or pair reaches, for the sort */
  size: number;
}

/**
 * The tornado's rows: per driver, its value (and second value), sorted by size: the distance from the
 * baseline with one value, the two values together with two.
 */
export function tornadoRows(
  rows: Record<string, unknown>[],
  driver: string,
  first: string,
  second: string | null,
  baseline: number,
  sort: string
): ITornadoRow[] {
  const sums = new Map<string, { a: number; b: number | null }>();
  for (const row of rows) {
    const name = categoryLabel(row[driver]);
    const entry = sums.get(name) ?? { a: 0, b: second ? 0 : null };
    entry.a += toNumber(row[first]) ?? 0;
    if (second) entry.b = (entry.b ?? 0) + (toNumber(row[second]) ?? 0);
    sums.set(name, entry);
  }
  const list = [...sums].map(([name, { a, b }]) => ({ name, a, b, size: b === null ? Math.abs(a - baseline) : a + b }));
  if (sort === 'descending') list.sort((x, y) => y.size - x.size || compareNames(x.name, y.name));
  if (sort === 'ascending') list.sort((x, y) => x.size - y.size || compareNames(x.name, y.name));
  return list;
}

/**
 * Tornado (3.13.32): bars left and right of a centre line, largest at the top. With one value each driver's
 * bar runs from the baseline (zero or the average) to its value, so direction and size read together; with
 * two values the first runs left and the second right (this year against last, for example). Reads: x, y
 * (one or two values), tornadoBaseline (zero, average), tornadoSort (descending, ascending, none),
 * tornadoSymmetric, tornadoBarSize, barRadius, showDataLabels, showGrid, tooltipEnabled and the value
 * format.
 */
export function tornadoOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const driver = firstDim(plan, 'x');
  const measures = valueColumns(plan, 'y');
  if (!driver || measures.length === 0) return refuse('Add the driver and value fields.');
  const pair = measures.length >= 2;
  const [left, right] = measures;
  const notes: string[] = [];
  if (measures.length > 2) notes.push('A tornado compares two values at most: only the first two are drawn.');

  const firsts = ctx.rows.map((row) => toNumber(row[left.alias])).filter((value): value is number => value !== null);
  const averaged = !pair && readString(config, 'tornadoBaseline', 'zero') === 'average';
  const baseline = averaged ? mean(firsts) : 0;
  let rows = tornadoRows(
    ctx.rows,
    driver,
    left.alias,
    pair ? right.alias : null,
    baseline,
    readString(config, 'tornadoSort', 'descending')
  );
  if (rows.length === 0) return refuse('There are no drivers to show for these filters.');
  if (pair && rows.some((row) => row.a < 0 || (row.b ?? 0) < 0)) {
    return refuse('Back-to-back bars need values of zero or more.', [
      'With two values, the first runs left and the second right, so neither can be negative. Use one value to show changes that go both ways.'
    ]);
  }
  if (rows.length > RANKING_MAX_ROWS) {
    notes.push(`Showing ${RANKING_MAX_ROWS} of ${rows.length} drivers.`);
    rows = rows.slice(0, RANKING_MAX_ROWS);
  }

  const format = valueFormatter(ctx, left.column);
  const short = shortFormatter(ctx, left.column);
  const tick = axisFormatter(ctx, left.column);
  const labels = readBool(config, 'showDataLabels', true);
  const radius = px(readNumberIn(config, 'barRadius', 4, 0, 20));
  const barSize = px(readNumberIn(config, 'tornadoBarSize', 18, 4, 48));
  const leftColor = seriesColor(ctx, 0, nameOf(ctx, left.column), left.column);
  const rightColor = pair ? seriesColor(ctx, 1, nameOf(ctx, right.column), right.column) : theme.series[1];

  const lows = rows.map((row) => (pair ? -row.a : row.a - baseline));
  const highs = rows.map((row) => (pair ? (row.b ?? 0) : row.a - baseline));
  const reachLeft = Math.max(0, ...lows.map((value) => -value));
  const reachRight = Math.max(0, ...highs);
  const symmetric = readBool(config, 'tornadoSymmetric', true);
  const both = Math.max(reachLeft, reachRight);
  // The axis reaches past the longest bar so its value label fits inside the plot: the label's width
  // against the half of the plot it sits in (a narrow tile needs proportionally more room than a wide one).
  const plotHalf = ((ctx.size?.width ?? 900) - px(150)) / (reachLeft > 0 && reachRight > 0 ? 2 : 1);
  const widest = labels ? px(14) + textWidth(`+${short(both + (averaged ? baseline : 0))}`, px(11)) : px(4);
  const room = clamp(plotHalf / Math.max(plotHalf - widest, plotHalf * 0.45), 1.04, 2.2);
  const min = symmetric ? -niceCeil(both * room) : reachLeft > 0 ? -niceCeil(reachLeft * room) : 0;
  const max = symmetric ? niceCeil(both * room) : reachRight > 0 ? niceCeil(reachRight * room) : 0;
  const corners = (value: number) => (value >= 0 ? [0, radius, radius, 0] : [radius, 0, 0, radius]);
  const label = (position: 'left' | 'right', text: string) => ({
    show: labels,
    position,
    distance: px(6),
    formatter: text,
    color: theme.ink,
    fontSize: px(11)
  });

  const centre = {
    silent: true,
    symbol: 'none',
    lineStyle: { color: theme.muted, type: 'solid', width: 1 },
    label: {
      show: averaged,
      position: 'insideEndTop',
      color: theme.muted,
      fontSize: px(11),
      formatter: `Average ${short(baseline)}`
    },
    data: [{ xAxis: 0 }]
  };
  const common = {
    type: 'bar',
    stack: 'tornado',
    barMaxWidth: barSize,
    barCategoryGap: '30%',
    emphasis: { focus: 'series' }
  };
  const series = pair
    ? [
        {
          ...common,
          id: 'tornado-left',
          name: nameOf(ctx, left.column),
          color: leftColor,
          markLine: centre,
          data: rows.map((row) => ({
            value: -row.a,
            itemStyle: { color: leftColor, borderRadius: corners(-1) },
            label: label('left', short(row.a))
          }))
        },
        {
          ...common,
          id: 'tornado-right',
          name: nameOf(ctx, right.column),
          color: rightColor,
          data: rows.map((row) => ({
            value: row.b ?? 0,
            itemStyle: { color: rightColor, borderRadius: corners(1) },
            label: label('right', short(row.b ?? 0))
          }))
        }
      ]
    : [
        {
          ...common,
          id: 'tornado',
          name: nameOf(ctx, left.column),
          color: leftColor,
          markLine: centre,
          data: rows.map((row) => {
            const delta = row.a - baseline;
            const color = delta >= 0 ? leftColor : rightColor;
            return {
              value: delta,
              itemStyle: { color, borderRadius: corners(delta) },
              label: label(
                delta >= 0 ? 'right' : 'left',
                averaged ? short(row.a) : formatSigned(row.a, (abs) => short(abs))
              )
            };
          })
        }
      ];
  const { legend, room: legendRoom } = legendPiece(
    ctx,
    pair ? [nameOf(ctx, left.column), nameOf(ctx, right.column)] : [],
    'top',
    'roundRect'
  );
  const axis = valueAxis(ctx, {
    min,
    max,
    showGrid: readBool(config, 'showGrid', true),
    formatter: (value: number, reach?: number | null) =>
      pair ? tick(Math.abs(value), reach) : tick(value + baseline, reach)
  });
  // The ends are round numbers but seldom on a tick, so their gridline would stand a hair from the last
  // tick's: leave the ends open.
  const xAxis = { ...axis, splitLine: { ...axis.splitLine, showMinLine: false, showMaxLine: false } };

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      legend,
      grid: gridPiece(ctx, legendRoom, { right: px(8) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'axis',
        axisPointer: { type: 'shadow', shadowStyle: { color: theme.grid, opacity: 0.5 } },
        formatter: (points: { dataIndex: number }[]) => {
          const row = rows[points[0]?.dataIndex ?? -1];
          if (!row) return '';
          if (pair) {
            return tooltipHtml(row.name, [
              { name: nameOf(ctx, left.column), value: format(row.a), color: leftColor },
              { name: nameOf(ctx, right.column), value: format(row.b ?? 0), color: rightColor },
              { name: 'Difference', value: formatSigned((row.b ?? 0) - row.a, (abs) => format(abs)) }
            ]);
          }
          const lines = [
            {
              name: nameOf(ctx, left.column),
              value: format(row.a),
              color: row.a >= baseline ? leftColor : rightColor
            }
          ];
          if (averaged)
            lines.push({
              name: 'Against the average',
              value: formatSigned(row.a - baseline, (abs) => format(abs)),
              color: ''
            });
          return tooltipHtml(
            row.name,
            lines.map((line) => ({ ...line, color: line.color || undefined }))
          );
        }
      }),
      xAxis,
      yAxis: {
        ...categoryAxis(
          ctx,
          rows.map((row) => row.name),
          { inverse: true, labelWidth: px(120) }
        ),
        axisLine: { show: false, onZero: false }
      },
      series
    }
  };
}

// ── Dot plot ────────────────────────────────────────────────────────────────────────────────────

/**
 * Dot plot (3.13.31): a Cleveland dot plot. Categories run down the side, biggest first, each on a faint
 * guide line, with one dot per value or SERIES value on one value axis; two dots on a row are joined by a
 * thin line, so the gap between them reads as a length. Reads: x, y (up to three values), series,
 * dotPlotSort (value, name, none), dotPlotSortDir, dotPlotConnector, dotPlotDotSize, dotPlotReference (none,
 * average, median), showGrid, legendPosition, tooltipEnabled, colors, seriesOrder and the value format.
 */
export function dotPlotOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const grid = seriesGrid(ctx, { max: MAX_SERIES, keep: 'other' });
  if (!grid) return refuse('Add a category and one or more values.');
  const first = grid.series[0];
  let order = grid.labels.map((_, i) => i);
  const sort = readString(config, 'dotPlotSort', 'value');
  const direction = readString(config, 'dotPlotSortDir', 'desc') === 'asc' ? 1 : -1;
  if (sort === 'value')
    order.sort((a, b) => ((first.values[a] ?? -Infinity) - (first.values[b] ?? -Infinity)) * direction || a - b);
  if (sort === 'name') order.sort((a, b) => compareNames(grid.labels[a], grid.labels[b]) * direction);
  const notes: string[] = [];
  if (order.length > RANKING_MAX_ROWS) {
    notes.push(`Showing ${RANKING_MAX_ROWS} of ${grid.labels.length} categories.`);
    order = order.slice(0, RANKING_MAX_ROWS);
  }
  if (grid.dropped) notes.push(leftOutNote(grid.series.length / grid.measures.length, grid.dropped));
  const names = order.map((i) => grid.labels[i]);
  const format = valueFormatter(ctx, grid.measures[0].column);
  const size = px(readNumberIn(config, 'dotPlotDotSize', 9, 4, 24));
  const joined = grid.series.length === 2 && readBool(config, 'dotPlotConnector', true);
  const guides = readBool(config, 'showGrid', true);

  // Guide lines and connectors sit under the dots, one item per row.
  const rowItems = order.map((at, position) => {
    const present = grid.series.map((item) => item.values[at]).filter((value): value is number => value !== null);
    return {
      value: [position, Math.min(...present, Infinity), Math.max(...present, -Infinity)],
      present: present.length
    };
  });
  // Dots of one row closer than about a dot's width (budget equal to actual, say) would cover each other:
  // those rows lift their dots apart, a few pixels up and down, so every value stays in sight.
  const drawn = order.flatMap((at) =>
    grid.series.map((item) => item.values[at]).filter((value): value is number => value !== null)
  );
  const close = (Math.max(...drawn, 0) - Math.min(...drawn, 0)) * 0.02;
  const lift = new Map<number, number>();
  for (const at of order) {
    const values = grid.series.map((item) => item.values[at]);
    const present = values.filter((value): value is number => value !== null);
    const crowded = present.some((a, i) => present.some((b, j) => i < j && Math.abs(a - b) <= close));
    if (crowded) lift.set(at, present.length);
  }
  const offsetOf = (at: number, s: number): [number, number] | undefined => {
    const count = lift.get(at);
    if (!count) return undefined;
    // The present dots of the row, in series order, spread around the row's line.
    const place = grid.series.slice(0, s).filter((item) => item.values[at] !== null).length;
    return [0, (place - (count - 1) / 2) * (size * 0.75)];
  };

  const renderRow = (params: ICustomParams, api: ICustomApi) => {
    const row = rowItems[params.dataIndex];
    const [, y] = api.coord([0, row.value[0]]);
    const children: Record<string, unknown>[] = [];
    if (guides) {
      children.push({
        type: 'line',
        shape: { x1: params.coordSys.x, y1: y, x2: params.coordSys.x + params.coordSys.width, y2: y },
        style: { stroke: theme.grid, lineWidth: 1 }
      });
    }
    if (joined && row.present === 2) {
      const [x1] = api.coord([row.value[1], row.value[0]]);
      const [x2] = api.coord([row.value[2], row.value[0]]);
      children.push({
        type: 'line',
        shape: { x1, y1: y, x2, y2: y },
        style: { stroke: theme.muted, lineWidth: 2, opacity: 0.6 }
      });
    }
    return { type: 'group', silent: true, children };
  };

  const series: Record<string, unknown>[] = [
    {
      type: 'custom',
      id: 'dot-rows',
      silent: true,
      tooltip: { show: false },
      renderItem: renderRow,
      encode: { y: 0, x: [1, 2] },
      z: 1,
      data: rowItems.map((item) => (item.present ? item.value : [item.value[0], null, null]))
    },
    ...grid.series.map((item, s) => ({
      type: 'scatter',
      id: `dot-${s}`,
      name: item.name,
      color: item.color,
      // The surface ring is drawn half inside the edge, so the symbol grows by it and the coloured dot
      // keeps the size Customize asks for. Opacity 1: ECharts fades scatter marks to 0.8 by default.
      symbolSize: size + px(2),
      itemStyle: { color: item.color, borderColor: theme.surface, borderWidth: px(2), opacity: 1 },
      emphasis: { focus: 'series', scale: 1.3 },
      z: 3,
      data: order.flatMap((at, position) =>
        item.values[at] === null
          ? []
          : [{ value: [item.values[at], position], name: grid.labels[at], row: at, symbolOffset: offsetOf(at, s) }]
      )
    }))
  ];
  const reference = readString(config, 'dotPlotReference', 'none');
  const firstValues = order.map((at) => first.values[at]).filter((value): value is number => value !== null);
  if ((reference === 'average' || reference === 'median') && firstValues.length) {
    const sorted = [...firstValues].sort((a, b) => a - b);
    const value = reference === 'average' ? mean(sorted) : quantile(sorted, 0.5);
    series[1].markLine = {
      silent: true,
      symbol: 'none',
      lineStyle: { color: theme.muted, type: 'dashed', width: 1.5 },
      label: {
        color: theme.muted,
        fontSize: px(11),
        position: 'insideEndTop',
        formatter: `${reference === 'average' ? 'Average' : 'Median'} ${format(value)}`
      },
      data: [{ xAxis: value }]
    };
  }
  const { legend, room } = legendPiece(
    ctx,
    grid.series.map((item) => item.name),
    legendPositionOf(config, 'bottom'),
    'circle'
  );

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      legend,
      grid: gridPiece(ctx, room, { right: px(12) }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (point: { data: { row?: number } }) => {
          const at = point.data?.row;
          if (at === undefined) return '';
          const rows = grid.series
            .filter((item) => item.values[at] !== null)
            .map((item) => ({ name: item.name, value: format(item.values[at]), color: item.color }));
          if (grid.series.length === 2 && grid.series.every((item) => item.values[at] !== null)) {
            const gap = (grid.series[1].values[at] as number) - (grid.series[0].values[at] as number);
            rows.push({ name: 'Difference', value: formatSigned(gap, (abs) => format(abs)), color: '' });
          }
          return tooltipHtml(
            grid.labels[at],
            rows.map((row) => ({ ...row, color: row.color || undefined }))
          );
        }
      }),
      xAxis: valueAxis(ctx, {
        name: readString(config, 'xAxisTitle') || undefined,
        scale: true,
        showGrid: guides,
        formatter: axisFormatter(ctx, grid.measures[0].column)
      }),
      yAxis: { ...categoryAxis(ctx, names, { inverse: true, labelWidth: px(120) }), axisLine: { show: false } },
      series
    }
  };
}
