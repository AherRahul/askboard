/**
 * Pie (3D), drawn as a 2.5D shape in the custom series rather than with WebGL: a pie tilted back with a side
 * wall. This keeps it in the SVG renderer every other chart uses (crisp text, no extra library, no graphics
 * card), and the value still reads exactly in the tooltip. Bar (3D) is drawn the same way in options-bar3d.ts
 * and shares the camera presets here.
 *
 * It lays out in pixels from the drawing box's size (ctx.size), so it is rebuilt when the box changes.
 */
import { cutLabel, formatPercent } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import { clamp, message, readIn, shade, type ICustomParams, type Shape } from './drawing-kit';
import {
  baseOption,
  legendPiece,
  legendPositionOf,
  nameOf,
  pxOf,
  readBool,
  readNumber,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import { pieLabel, pieSlices } from './options-parts';
import { textWidth } from './series-grid';

/** How far each camera looks down: the tilt of a pie (its height over its width) and of the bars' depth. */
const CAMERAS: Record<string, { tilt: number; angle: number }> = {
  front: { tilt: 0.36, angle: 22 },
  isometric: { tilt: 0.56, angle: 32 },
  top: { tilt: 0.78, angle: 48 }
};

export function cameraOf(config: Record<string, unknown>, key: string) {
  return CAMERAS[readString(config, key, 'isometric')] ?? CAMERAS.isometric;
}

/** The parts of [from, to] (angles in radians, y pointing down) on the near half of the ellipse. */
export function nearArcs(from: number, to: number): [number, number][] {
  const parts: [number, number][] = [];
  const full = Math.PI * 2;
  for (let k = Math.floor(from / full) - 1; k <= Math.ceil(to / full) + 1; k += 1) {
    const low = Math.max(from, k * full);
    const high = Math.min(to, k * full + Math.PI);
    if (high > low + 1e-9) parts.push([low, high]);
  }
  return parts;
}

/** The parts of [from, to] on the far half (seen through a donut's hole). */
function farArcs(from: number, to: number): [number, number][] {
  return nearArcs(from - Math.PI, to - Math.PI).map(([a, b]) => [a + Math.PI, b + Math.PI]);
}

/** Points along an ellipse arc, a few degrees apart. */
function arc(cx: number, cy: number, rx: number, ry: number, from: number, to: number): number[][] {
  const steps = Math.max(2, Math.ceil(Math.abs(to - from) / (Math.PI / 60)));
  return Array.from({ length: steps + 1 }, (_, i) => {
    const angle = from + ((to - from) * i) / steps;
    return [cx + Math.cos(angle) * rx, cy + Math.sin(angle) * ry];
  });
}

// ── Pie (3D) ────────────────────────────────────────────────────────────────────────────────────

interface IFace {
  slice: number;
  points: number[][];
  fill: unknown;
  /** how near the viewer the face is: faces are drawn far to near */
  depth: number;
}

/**
 * Pie (3D) (3.13.24): the Pie's slices (same values, sorting, blanks, negatives and "Other" rules) on a
 * tilted disc with a side wall, a donut hole when asked, slices pulled apart when asked, labels outside
 * with leader lines. Reads: x, y, pie3dCameraPreset (front, isometric, top), pie3dDepth, pie3dMaterial
 * (glossy, matte), pie3dShowFloorGrid, pie3dExplode, pieInnerRadius, pieStartAngle, pieLabelMode,
 * pieMinLabelPercent, pieMaxLabelChars, pieShowTooltipPercent, legendPosition, tooltipEnabled, colors, the
 * Pie's slice settings (pieBlankMode, pieNegativeMode, pieSortBy, pieSortDir, pieTopN, pieOtherPercent,
 * pieOtherLabel, seriesOrder) and the value format.
 */
export function pie3dOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const category = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!category || !measure) return message('Add the category and value fields.');
  const { slices, error } = pieSlices(ctx.rows, category, measure.alias, config);
  if (error) return message(error);
  if (slices.length === 0) return message('There is nothing above zero to draw as a pie.');

  const format = valueFormatter(ctx, measure.column);
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  const share = (value: number) => formatPercent(total ? value / total : 0, { decimals: 1 });
  const camera = cameraOf(config, 'pie3dCameraPreset');
  const depth = readIn(config, 'pie3dDepth', 1, 0, 3);
  const glossy = readString(config, 'pie3dMaterial', 'glossy') !== 'matte';
  const hole = clamp(readNumber(config, 'pieInnerRadius') ?? 0, 0, 85) / 100;
  const explode = px(readIn(config, 'pie3dExplode', 0, 0, 40));
  const start = (-(readNumber(config, 'pieStartAngle') ?? 90) * Math.PI) / 180;
  const labelMode = readString(config, 'pieLabelMode', 'name_percent');
  const minLabel = readNumber(config, 'pieMinLabelPercent') ?? 0;
  const maxChars = readNumber(config, 'pieMaxLabelChars') ?? 18;

  // The box: a legend takes its edge, labels take room either side, the disc and its wall the rest.
  const width = ctx.size?.width ?? 640;
  const height = ctx.size?.height ?? 400;
  const names = slices.map((slice) => slice.name);
  const position = legendPositionOf(config, 'bottom');
  const { legend, room } = legendPiece(ctx, names, position, 'roundRect');
  const labelled = labelMode !== 'none';
  const texts = slices.map((slice) =>
    pieLabel(labelMode, cutLabel(slice.name, maxChars), format(slice.value), share(slice.value))
  );
  const shownText = (i: number) => labelled && texts[i] !== '' && (slices[i].value / total) * 100 >= minLabel;
  // Each side gets the room its widest label asks for (measured, plus the leader line), up to a third of the
  // box less a little, so "Marketplace 11.8%" is written out instead of cut while the disc stays the main shape.
  const widest = Math.max(0, ...texts.map((text, i) => (shownText(i) ? textWidth(text, px(12)) : 0)));
  const usualRoom = Math.min(px(130), width * 0.24);
  const sideRoom = labelled ? Math.max(usualRoom, Math.min(widest + px(30), width * 0.32)) : px(12);
  const edgeRoom = labelled ? px(22) : px(10);
  const wallShare = 0.22 * depth * Math.sqrt(1 - camera.tilt ** 2);
  const availableWidth = width - room.left - room.right - 2 * sideRoom - 2 * explode;
  const availableHeight = height - room.top - room.bottom - 2 * edgeRoom - 2 * explode * camera.tilt;
  const rx = Math.max(px(24), Math.min(availableWidth / 2, availableHeight / (2 * camera.tilt + wallShare)));
  const ry = rx * camera.tilt;
  const wall = rx * wallShare;
  const cx = room.left + (width - room.left - room.right) / 2;
  const cy = room.top + edgeRoom + explode * camera.tilt + (availableHeight - (2 * ry + wall)) / 2 + ry;

  let at = start;
  const geometry = slices.map((slice, i) => {
    const from = at;
    const to = at + (slice.value / total) * Math.PI * 2;
    at = to;
    const middle = (from + to) / 2;
    const color = slice.other ? theme.other : seriesColor(ctx, i, slice.name);
    // A pulled-out slice moves along its middle, foreshortened like the disc.
    const ox = slices.length > 1 ? Math.cos(middle) * explode : 0;
    const oy = slices.length > 1 ? Math.sin(middle) * explode * camera.tilt : 0;
    return { ...slice, from, to, middle, color, x: cx + ox, y: cy + oy };
  });

  // Cylinder light: the wall is lit in the middle and falls off to both sides.
  const wallFill = (color: string) =>
    glossy
      ? {
          type: 'linear',
          global: true,
          x: cx - rx,
          y: 0,
          x2: cx + rx,
          y2: 0,
          colorStops: [
            { offset: 0, color: shade(color, -0.42) },
            { offset: 0.45, color: shade(color, -0.12) },
            { offset: 1, color: shade(color, -0.38) }
          ]
        }
      : shade(color, -0.25);
  const faces: IFace[] = [];
  geometry.forEach((slice, i) => {
    for (const [a, b] of nearArcs(slice.from, slice.to)) {
      const top = arc(slice.x, slice.y, rx, ry, a, b);
      const bottom = arc(slice.x, slice.y + wall, rx, ry, b, a);
      faces.push({ slice: i, points: [...top, ...bottom], fill: wallFill(slice.color), depth: Math.sin((a + b) / 2) });
    }
    if (hole > 0) {
      for (const [a, b] of farArcs(slice.from, slice.to)) {
        const top = arc(slice.x, slice.y, rx * hole, ry * hole, a, b);
        const bottom = arc(slice.x, slice.y + wall, rx * hole, ry * hole, b, a);
        faces.push({ slice: i, points: [...top, ...bottom], fill: shade(slice.color, -0.35), depth: -1 });
      }
    }
    // The cut faces only show once slices are pulled apart; each shows only when it turns towards us.
    if (explode > 0 && geometry.length > 1) {
      for (const [angle, facing] of [
        [slice.from, Math.cos(slice.from) < 0],
        [slice.to, Math.cos(slice.to) > 0]
      ] as [number, boolean][]) {
        if (!facing) continue;
        const inner = [slice.x + Math.cos(angle) * rx * hole, slice.y + Math.sin(angle) * ry * hole];
        const outer = [slice.x + Math.cos(angle) * rx, slice.y + Math.sin(angle) * ry];
        faces.push({
          slice: i,
          points: [inner, outer, [outer[0], outer[1] + wall], [inner[0], inner[1] + wall]],
          fill: shade(slice.color, -0.3),
          depth: Math.sin(angle) * 0.5 + (slice.y - cy) / Math.max(1, ry)
        });
      }
    }
  });
  faces.sort((a, b) => a.depth - b.depth);

  // Labels outside, on the left and right, nudged apart so none overlaps; leader lines from the rim.
  const labels = geometry
    .map((slice, i) => {
      const text = texts[i];
      const right = Math.cos(slice.middle) >= 0;
      // A slice at the front starts its leader at the foot of its wall and drops a little before it turns,
      // so the line never runs across a wall face.
      const near = Math.sin(slice.middle) > 0;
      const anchor = [slice.x + Math.cos(slice.middle) * rx, slice.y + Math.sin(slice.middle) * ry + (near ? wall : 0)];
      const y = anchor[1] + (near ? px(12) * Math.sin(slice.middle) : 0);
      return { i, text, right, anchor, y, show: shownText(i) };
    })
    .filter((label) => label.show);
  const gapY = px(16);
  for (const right of [true, false]) {
    const side = labels.filter((label) => label.right === right).sort((a, b) => a.y - b.y);
    for (let k = 1; k < side.length; k += 1) side[k].y = Math.max(side[k].y, side[k - 1].y + gapY);
    const limit = height - room.bottom - px(8);
    for (let k = side.length - 1; k >= 0; k -= 1) {
      const ceiling = k === side.length - 1 ? limit : side[k + 1].y - gapY;
      side[k].y = Math.min(side[k].y, ceiling);
    }
    for (const label of side) label.y = Math.max(room.top + px(8), label.y);
  }
  const labelOf = new Map(labels.map((label) => [label.i, label]));

  const floor = readBool(config, 'pie3dShowFloorGrid', false);
  const series: Record<string, unknown>[] = [];
  if (floor) {
    series.push({
      type: 'custom',
      id: 'pie3d-floor',
      coordinateSystem: 'none',
      silent: true,
      z: 0,
      renderItem: (): Shape => ({
        type: 'group',
        children: [1.12, 1.3, 1.48].map((scale) => ({
          type: 'ellipse',
          shape: { cx, cy: cy + wall, rx: rx * scale + explode, ry: ry * scale + explode * camera.tilt },
          style: { fill: 'none', stroke: theme.grid, lineWidth: 1 }
        }))
      }),
      data: [[0]]
    });
  }
  series.push({
    type: 'custom',
    id: 'pie3d-walls',
    name: nameOf(ctx, measure.column),
    coordinateSystem: 'none',
    z: 1,
    renderItem: (params: ICustomParams): Shape => {
      const face = faces[params.dataIndex];
      return {
        type: 'polygon',
        shape: { points: face.points },
        style: { fill: face.fill, stroke: shade(geometry[face.slice].color, -0.45), lineWidth: 0.5 }
      };
    },
    data: faces.map((face) => ({ name: geometry[face.slice].name, value: [face.slice] }))
  });
  geometry.forEach((slice, i) => {
    const outer = arc(slice.x, slice.y, rx, ry, slice.from, slice.to);
    const inner = hole > 0 ? arc(slice.x, slice.y, rx * hole, ry * hole, slice.to, slice.from) : [[slice.x, slice.y]];
    const label = labelOf.get(i);
    const topFill = glossy
      ? {
          type: 'radial',
          global: true,
          x: cx - rx * 0.35,
          y: cy - ry * 0.6,
          r: rx * 1.6,
          colorStops: [
            { offset: 0, color: shade(slice.color, 0.28) },
            { offset: 1, color: slice.color }
          ]
        }
      : slice.color;
    series.push({
      type: 'custom',
      id: `pie3d-top-${i}`,
      name: slice.name,
      color: slice.color,
      coordinateSystem: 'none',
      z: 2,
      renderItem: (): Shape => {
        const children: Shape[] = [
          {
            type: 'polygon',
            shape: { points: [...outer, ...inner] },
            style: { fill: topFill, stroke: theme.surface, lineWidth: 1 },
            emphasis: { style: { fill: shade(slice.color, 0.18) } }
          }
        ];
        if (label) {
          const sign = label.right ? 1 : -1;
          const elbowX = slice.x + Math.cos(slice.middle) * (rx + px(10));
          const endX = cx + sign * (rx + explode + px(18));
          // The text may use everything between its leader and the box's edge (a disc held small by the
          // height leaves more than sideRoom); only past that is it cut.
          const free = label.right ? width - room.right - endX - px(8) : endX - room.left - px(8);
          children.push(
            {
              type: 'polyline',
              silent: true,
              shape: { points: [label.anchor, [elbowX, label.y], [endX, label.y]] },
              style: { stroke: theme.axis, lineWidth: 1, fill: 'none' }
            },
            {
              type: 'text',
              silent: true,
              style: {
                text: label.text,
                x: endX + sign * px(4),
                y: label.y,
                align: label.right ? 'left' : 'right',
                verticalAlign: 'middle',
                fill: theme.ink,
                fontSize: px(12),
                width: Math.max(px(40), free),
                overflow: 'truncate',
                ellipsis: '…'
              }
            }
          );
        }
        return { type: 'group', children };
      },
      data: [{ name: slice.name, value: [i] }]
    });
  });

  // The flat pie's hierarchy and small-multiple fields have no 3D form: say so rather than drop them quietly.
  const unused = [firstDim(plan, 'pieHierarchy'), firstDim(plan, 'pieSmallMultiple')].filter(Boolean);
  return {
    note: unused.length
      ? `One pie of ${nameOf(ctx, category)} is drawn; ${unused.map((column) => nameOf(ctx, column ?? '')).join(' and ')} ${unused.length === 1 ? 'is' : 'are'} added into it.`
      : null,
    option: {
      ...baseOption(ctx),
      legend: { ...legend, selectedMode: false },
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { name: string }) => {
          const slice = geometry.find((entry) => entry.name === item.name);
          if (!slice) return '';
          return tooltipHtml(slice.name, [
            {
              name: nameOf(ctx, measure.column),
              value: readBool(config, 'pieShowTooltipPercent', true)
                ? `${format(slice.value)} (${share(slice.value)})`
                : format(slice.value),
              color: slice.color
            }
          ]);
        }
      }),
      series
    }
  };
}
