/**
 * Bar (3D), drawn as 2.5D shapes in the custom series rather than with WebGL: boxes in an oblique view with
 * each series set back a row. Like Pie (3D) in options-3d.ts, whose camera presets it shares, this keeps it in
 * the SVG renderer every other chart uses (crisp text, no extra library, no graphics card), and the value
 * still reads exactly in the tooltip and on the value axis.
 *
 * It lays out in pixels from the drawing box's size (ctx.size), so it is rebuilt when the box changes.
 */
import { dateValue } from '../format';
import {
  clamp,
  message,
  niceStep,
  readIn,
  shade,
  type ICustomApi,
  type ICustomParams,
  type Shape
} from './drawing-kit';
import {
  axisFormatter,
  baseOption,
  categoryAxis,
  gridPiece,
  legendPiece,
  legendPositionOf,
  nameOf,
  pxOf,
  readBool,
  readNumber,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import { buildXY, type IXY } from './options';
import { cameraOf } from './options-3d';

// ── Bar (3D) ────────────────────────────────────────────────────────────────────────────────────

/** More categories than this and the boxes are too thin to read as boxes. */
export const MAX_BOX_CATEGORIES = 40;

/**
 * Dates along the floor in date order, whatever the sort: boxes sorted by value would set time running back
 * and forth. buildXY() already names dates by their grain ("Q2 2026") and puts date series in date order.
 */
function inDateOrder(xy: IXY): IXY {
  if (!xy.dates) return xy;
  const order = xy.xValues.map((_, i) => i);
  order.sort((a, b) => (dateValue(xy.xValues[a]) ?? 0) - (dateValue(xy.xValues[b]) ?? 0));
  if (order.every((at, i) => at === i)) return xy;
  const pick = <T>(list: T[]): T[] => order.map((at) => list[at]);
  return {
    ...xy,
    xValues: pick(xy.xValues),
    labels: pick(xy.labels),
    series: xy.series.map((item) => ({ ...item, values: pick(item.values) }))
  };
}

/**
 * Bar (3D) (3.13.30): one box per category and series in an oblique view, on a floor with a back wall
 * that carries the value gridlines. Series stand in rows one behind the other (named at the end of each
 * row), side by side, or stacked. The value axis is the front edge of the left wall. Reads: x, y, series,
 * bar3dSeriesLayout (depth, grouped, stacked), bar3dGap, bar3dMaterial (matte, glossy),
 * bar3dCameraPreset (front, isometric, top), bar3dShowFloorGrid, bar3dShowCategoryLabels,
 * bar3dShowSeriesLabels, legendPosition, seriesOrder, xAxisTitle, yAxisTitle, labelRotation,
 * tooltipEnabled, colors and the value format.
 */
export function bar3dOption(ctx: IRenderContext): IBuilt {
  const built = buildXY(ctx);
  if (!built) return message('Add an X axis field and a Y metric.');
  const xy = inDateOrder(built);
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const count = xy.labels.length;
  if (count > MAX_BOX_CATEGORIES) {
    return message(`Too many categories for a 3D bar chart: ${count}.`, [
      `It draws up to ${MAX_BOX_CATEGORIES}. Set Top N under SORT AND LIMIT, or show this data as a Bar chart.`
    ]);
  }
  const layout = readString(config, 'bar3dSeriesLayout', 'depth');
  const rows = layout === 'depth' ? xy.series.length : 1;
  const stacked = layout === 'stacked' && xy.series.length > 1;
  const camera = cameraOf(config, 'bar3dCameraPreset');
  const cos = Math.cos((camera.angle * Math.PI) / 180);
  const sin = Math.sin((camera.angle * Math.PI) / 180);
  const gap = readIn(config, 'bar3dGap', 0.25, 0, 0.8);
  const glossy = readString(config, 'bar3dMaterial', 'matte') === 'glossy';
  const format = valueFormatter(ctx, xy.measures[0].column);

  // Values: stacked boxes reach the sum of their parts; the axis widens to round ticks, from zero.
  const tops: number[] = [0];
  xy.labels.forEach((_, i) => {
    if (stacked) {
      let up = 0;
      let down = 0;
      for (const item of xy.series) {
        const value = item.values[i] ?? 0;
        if (value >= 0) up += value;
        else down += value;
      }
      tops.push(up, down);
    } else for (const item of xy.series) tops.push(item.values[i] ?? 0);
  });
  if (tops.every((value) => value === 0)) return message('There is nothing to draw: every value is zero or empty.');
  const step = niceStep(Math.max(...tops) - Math.min(...tops), 5);
  const low = Math.floor(Math.min(...tops) / step) * step;
  const high = Math.ceil(Math.max(...tops) / step) * step;
  const ticks: number[] = [];
  for (let tick = low; tick <= high + step / 2; tick += step) ticks.push(Number(tick.toPrecision(12)));

  // Room for the depth: the rows reach back (up and right) from the front plane.
  const width = ctx.size?.width ?? 640;
  const height = ctx.size?.height ?? 400;
  const seriesLabels = layout === 'depth' && rows > 1 && readBool(config, 'bar3dShowSeriesLabels', true);
  const legendNames = xy.series.length > 1 && !seriesLabels ? xy.series.map((item) => item.name) : [];
  const { legend, room } = legendPiece(ctx, legendNames, legendPositionOf(config, 'bottom'), 'roundRect');
  const labelRoom = seriesLabels ? Math.min(px(110), width * 0.2) : 0;
  const frontWidth = width - px(72) - room.left - room.right - labelRoom;
  const depthShare = 0.75;
  const bandGuess = frontWidth / count;
  let reachX = rows * bandGuess * depthShare * cos;
  reachX = Math.min(reachX, frontWidth * 0.45);
  const unit = reachX / Math.max(1, rows * depthShare * cos);
  let reachY = rows * unit * depthShare * sin;
  reachY = Math.min(reachY, (height - room.top - room.bottom) * 0.4);

  const showCategories = readBool(config, 'bar3dShowCategoryLabels', true);
  const floorGrid = readBool(config, 'bar3dShowFloorGrid', true);
  const xAxis = {
    ...categoryAxis(ctx, xy.labels, {
      name: readString(config, 'xAxisTitle') || undefined,
      rotate: readNumber(config, 'labelRotation') ?? 0
    }),
    axisLine: { show: false },
    axisLabel: {
      ...categoryAxis(ctx, xy.labels, { rotate: readNumber(config, 'labelRotation') ?? 0 }).axisLabel,
      show: showCategories
    }
  };
  const yAxis = {
    ...valueAxis(ctx, {
      name: readString(config, 'yAxisTitle') || undefined,
      min: low,
      max: high,
      showGrid: false,
      formatter: axisFormatter(ctx, xy.measures[0].column)
    }),
    interval: step
  };

  // The boxes, far row first and left to right, so nearer faces cover farther ones.
  interface IBox {
    category: number;
    series: number;
    row: number;
    slot: number;
    slots: number;
    from: number;
    to: number;
    value: number;
  }
  const boxes: IBox[] = [];
  for (let row = rows - 1; row >= 0; row -= 1) {
    xy.labels.forEach((_, i) => {
      let up = 0;
      let down = 0;
      xy.series.forEach((item, s) => {
        if (layout === 'depth' && s !== row) return;
        const value = item.values[i];
        if (value === null || value === 0) return;
        let from = 0;
        let to = value;
        if (stacked) {
          from = value >= 0 ? up : down;
          to = from + value;
          if (value >= 0) up = to;
          else down = to;
        }
        const grouped = layout === 'grouped' && xy.series.length > 1;
        boxes.push({
          category: i,
          series: s,
          row,
          slot: grouped ? s : 0,
          slots: grouped ? xy.series.length : 1,
          from,
          to,
          value
        });
      });
    });
  }

  const renderBox = (params: ICustomParams, api: ICustomApi): Shape => {
    const box = boxes[params.dataIndex];
    const item = xy.series[box.series];
    const band = api.size([1, 0])[0];
    const rowDepth =
      layout === 'depth' ? Math.min(band * depthShare, reachX / Math.max(1, rows) / cos) : band * depthShare;
    const ox = box.row * rowDepth * cos;
    const oy = -box.row * rowDepth * sin;
    const outer = band * (1 - gap);
    const width2 = outer / box.slots;
    const depthLength = (layout === 'depth' ? rowDepth : width2 * 1.1) * (1 - gap * 0.6);
    const dx = depthLength * cos * (layout === 'depth' ? 1 : 0.7);
    const dy = depthLength * sin * (layout === 'depth' ? 1 : 0.7);
    const [centre] = api.coord([box.category, 0]);
    const x0 = centre - outer / 2 + box.slot * width2 + ox;
    const x1 = x0 + width2;
    const yTop = api.coord([box.category, Math.max(box.from, box.to)])[1] + oy;
    const yBottom = api.coord([box.category, Math.min(box.from, box.to)])[1] + oy;
    const color = item.color;
    const front = glossy
      ? {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 1,
          y2: 0,
          colorStops: [
            { offset: 0, color: shade(color, 0.16) },
            { offset: 1, color: shade(color, -0.08) }
          ]
        }
      : color;
    const edge = { stroke: shade(color, -0.4), lineWidth: 0.5, lineJoin: 'round' };
    return {
      type: 'group',
      children: [
        {
          type: 'polygon',
          shape: {
            points: [
              [x1, yTop],
              [x1 + dx, yTop - dy],
              [x1 + dx, yBottom - dy],
              [x1, yBottom]
            ]
          },
          style: { fill: shade(color, -0.28), ...edge }
        },
        {
          type: 'polygon',
          shape: {
            points: [
              [x0, yTop],
              [x1, yTop],
              [x1 + dx, yTop - dy],
              [x0 + dx, yTop - dy]
            ]
          },
          style: { fill: shade(color, 0.3), ...edge }
        },
        {
          type: 'rect',
          shape: { x: x0, y: yTop, width: x1 - x0, height: Math.max(0.5, yBottom - yTop) },
          style: { fill: front, ...edge },
          emphasis: { style: { fill: shade(color, 0.15) } }
        }
      ]
    };
  };

  // The floor, the back wall's gridlines and the left wall's, drawn behind the boxes.
  const renderStage = (params: ICustomParams, api: ICustomApi): Shape => {
    const { x, width: plotWidth } = params.coordSys;
    const band = api.size([1, 0])[0];
    const rowDepth =
      layout === 'depth' ? Math.min(band * depthShare, reachX / Math.max(1, rows) / cos) : band * depthShare;
    const depthX = (layout === 'depth' ? rows * rowDepth : rowDepth) * cos;
    const depthY = (layout === 'depth' ? rows * rowDepth : rowDepth) * sin;
    const zero = api.coord([0, clamp(0, low, high)])[1];
    const children: Shape[] = [];
    const line = (points: number[][], color = theme.grid, width2 = 1) => ({
      type: 'polyline',
      silent: true,
      shape: { points },
      style: { stroke: color, lineWidth: width2, fill: 'none' }
    });
    for (const tick of ticks) {
      const y = api.coord([0, tick])[1];
      children.push(
        line([
          [x, y],
          [x + depthX, y - depthY],
          [x + plotWidth + depthX, y - depthY]
        ])
      );
    }
    const floor = [
      [x, zero],
      [x + plotWidth, zero],
      [x + plotWidth + depthX, zero - depthY],
      [x + depthX, zero - depthY]
    ];
    children.push({
      type: 'polygon',
      silent: true,
      shape: { points: floor },
      style: { fill: floorGrid ? theme.grid : 'none', opacity: 0.55, stroke: theme.axis, lineWidth: 1 }
    });
    if (floorGrid) {
      for (let row = 1; layout === 'depth' && row < rows; row += 1) {
        const ox = row * rowDepth * cos;
        const oy = row * rowDepth * sin;
        children.push(
          line(
            [
              [x + ox, zero - oy],
              [x + plotWidth + ox, zero - oy]
            ],
            theme.axis,
            0.75
          )
        );
      }
      for (let i = 1; i < count; i += 1) {
        const left = api.coord([i, 0])[0] - band / 2;
        children.push(
          line(
            [
              [left, zero],
              [left + depthX, zero - depthY]
            ],
            theme.axis,
            0.75
          )
        );
      }
    }
    children.push(
      line(
        [
          [x, api.coord([0, high])[1]],
          [x, api.coord([0, low])[1]]
        ],
        theme.axis,
        1
      )
    );
    if (seriesLabels) {
      for (let row = 0; row < rows; row += 1) {
        const ox = (row + 0.5) * rowDepth * cos;
        const oy = (row + 0.5) * rowDepth * sin;
        children.push({
          type: 'text',
          silent: true,
          style: {
            text: xy.series[row].name,
            x: x + plotWidth + ox + px(6),
            y: zero - oy,
            align: 'left',
            verticalAlign: 'middle',
            fill: theme.muted,
            fontSize: px(11),
            width: labelRoom - px(8),
            overflow: 'truncate',
            ellipsis: '…'
          }
        });
      }
    }
    return { type: 'group', children };
  };

  return {
    option: {
      ...baseOption(ctx),
      grid: gridPiece(ctx, room, { top: reachY + px(4), right: reachX + labelRoom }),
      legend: { ...legend, selectedMode: false },
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { seriesId?: string; dataIndex: number }) => {
          const box = boxes[item.dataIndex];
          if (item.seriesId !== 'bar3d' || !box) return '';
          const lines = [
            { name: xy.series[box.series].name, value: format(box.value), color: xy.series[box.series].color }
          ];
          if (stacked) {
            const sum = xy.series.reduce((total, entry) => total + (entry.values[box.category] ?? 0), 0);
            lines.push({ name: 'Total', value: format(sum), color: '' });
          }
          return tooltipHtml(
            xy.labels[box.category] ?? '',
            lines.map((line) => ({ ...line, color: line.color || undefined }))
          );
        }
      }),
      xAxis,
      yAxis,
      series: [
        {
          type: 'custom',
          id: 'bar3d-stage',
          silent: true,
          z: 0,
          renderItem: renderStage,
          encode: { x: 0, y: 1 },
          data: [[0, low]]
        },
        {
          type: 'custom',
          id: 'bar3d',
          name: nameOf(ctx, xy.measures[0].column),
          z: 2,
          renderItem: renderBox,
          encode: { x: 0, y: [1, 2] },
          data: boxes.map((box) => ({ name: xy.labels[box.category], value: [box.category, box.from, box.to] }))
        },
        ...xy.series.map((item) => ({
          type: 'custom',
          name: item.name,
          color: item.color,
          renderItem: () => null,
          data: []
        }))
      ]
    }
  };
}
