/**
 * The pictures of the 35 chart types (plan 04, 3.1 and 3.2).
 *
 * - ChartIllustration: the drawing on a picker card and on a chart card's thumbnail. It shows the TYPE,
 *   never the chart's own data, so every card of one type looks the same and the type reads at a glance. One small
 *   inline SVG per type (viewBox 160 x 96), following the plan's list: Line an area with a marked point,
 *   Slope crossing lines between two axes, ... Pivot cube a cube.
 * - ChartTypeIcon: a 24 px line icon per type for the card header, the list view, the VISUALIZATION TYPE
 *   select and the Type filter. It strokes in currentColor, so the parent colours it (text-blue-600).
 *
 * Colours are the brand cobalt and its tints with the cool slate; amber appears only where the plan asks
 * for orange (the Control chart's out-of-limit point, one side of the Tornado). The drawings are
 * decorative (aria-hidden): the card's text names the type. An unknown key gets a neutral placeholder.
 */
import { ReactElement, useId } from 'react';

// ── Palette ─────────────────────────────────────────────────────────────────────────────────────

const COBALT = '#003edd'; // blue-600, the brand
const COBALT_DEEP = '#0034bb'; // blue-700, the shaded side of 3D shapes
const COBALT_MID = '#5b84f0'; // blue-400
const TINT_1 = '#94b0f7'; // blue-300
const TINT_2 = '#c3d3fb'; // blue-200
const TINT_3 = '#e1e9fd'; // blue-100
const SLATE_1 = '#8f9ab0'; // gray-400
const SLATE_2 = '#c5cedd'; // gray-300
const SLATE_3 = '#dde3ee'; // gray-200
const AMBER = '#d97706';
const WHITE = '#ffffff';

// ── Geometry helpers ────────────────────────────────────────────────────────────────────────────

type Point = [number, number];

/** One decimal is plenty for a thumbnail and keeps the markup short. */
const r1 = (n: number): number => Math.round(n * 10) / 10;

/** A point on a circle; angles in degrees, 0 at twelve o'clock, clockwise. */
function polar(cx: number, cy: number, r: number, degrees: number): Point {
  const a = ((degrees - 90) * Math.PI) / 180;
  return [r1(cx + r * Math.cos(a)), r1(cy + r * Math.sin(a))];
}

/** A pie slice from one angle to another (degrees, clockwise from twelve o'clock). */
function slice(cx: number, cy: number, r: number, from: number, to: number): string {
  const [x0, y0] = polar(cx, cy, r, from);
  const [x1, y1] = polar(cx, cy, r, to);
  const large = to - from > 180 ? 1 : 0;
  return `M${cx} ${cy}L${x0} ${y0}A${r} ${r} 0 ${large} 1 ${x1} ${y1}Z`;
}

/** An arc along a circle (for rings and gauges). */
function arc(cx: number, cy: number, r: number, from: number, to: number): string {
  const [x0, y0] = polar(cx, cy, r, from);
  const [x1, y1] = polar(cx, cy, r, to);
  const large = to - from > 180 ? 1 : 0;
  return `M${x0} ${y0}A${r} ${r} 0 ${large} 1 ${x1} ${y1}`;
}

/** A smooth line through points, with level tangents at each point (bump and stream curves). */
function smooth(points: Point[]): string {
  let d = `M${points[0][0]} ${points[0][1]}`;
  for (let i = 1; i < points.length; i += 1) {
    const [x0, y0] = points[i - 1];
    const [x1, y1] = points[i];
    const mid = r1((x0 + x1) / 2);
    d += `C${mid} ${y0} ${mid} ${y1} ${x1} ${y1}`;
  }
  return d;
}

const pointsAttr = (points: Point[]): string => points.map(([x, y]) => `${x},${y}`).join(' ');

/** A slice of an ellipse (the top of the 3D pie); angles in degrees from three o'clock, clockwise. */
function ellipseSlice(cx: number, cy: number, rx: number, ry: number, from: number, to: number): string {
  const at = (deg: number): Point => {
    const a = (deg * Math.PI) / 180;
    return [r1(cx + rx * Math.cos(a)), r1(cy + ry * Math.sin(a))];
  };
  const [x0, y0] = at(from);
  const [x1, y1] = at(to);
  const large = to - from > 180 ? 1 : 0;
  return `M${cx} ${cy}L${x0} ${y0}A${rx} ${ry} 0 ${large} 1 ${x1} ${y1}Z`;
}

/** A pointy-top hexagon. */
function hexagon(cx: number, cy: number, r: number): string {
  return pointsAttr([0, 60, 120, 180, 240, 300].map((deg) => polar(cx, cy, r, deg)));
}

// The land of the map thumbnails: six rough continents, enough to read as "a world map".
const LAND: string[] = [
  'M14 22L44 16L58 22L52 36L40 44L34 56L26 48L18 36Z', // North America
  'M40 58L52 60L56 70L48 86L42 82L40 70Z', // South America
  'M72 20L88 16L94 24L86 32L76 30Z', // Europe
  'M74 36L94 36L100 48L92 66L84 74L78 60L72 48Z', // Africa
  'M96 16L136 14L148 26L140 40L124 44L112 52L104 40L96 30Z', // Asia
  'M124 62L142 60L146 72L132 76L122 70Z' // Australia
];

function Land({ fills }: { fills?: string[] }): ReactElement {
  return (
    <g stroke={WHITE} strokeWidth={1.5} strokeLinejoin="round">
      {LAND.map((d, i) => (
        <path key={d} d={d} fill={fills ? fills[i] : SLATE_3} />
      ))}
    </g>
  );
}

/** A light baseline and dashed gridlines behind the cartesian drawings. */
function Grid({ lines = [24, 44, 64], base = 84 }: { lines?: number[]; base?: number }): ReactElement {
  return (
    <g>
      {lines.map((y) => (
        <line key={y} x1={12} x2={148} y1={y} y2={y} stroke={SLATE_3} strokeWidth={1} strokeDasharray="3 3" />
      ))}
      <line x1={12} x2={148} y1={base} y2={base} stroke={SLATE_2} strokeWidth={1.5} />
    </g>
  );
}

// ── The drawings ────────────────────────────────────────────────────────────────────────────────

type Draw = (uid: string) => ReactElement;

const LINE_POINTS: Point[] = [
  [12, 70],
  [36, 58],
  [60, 62],
  [84, 40],
  [108, 46],
  [132, 28],
  [148, 32]
];

/** Ridges for the ridgeline: a bell over a baseline, sampled every 4 px. */
function ridge(base: number, centre: number, spread: number, height: number): string {
  const top: Point[] = [];
  for (let x = 12; x <= 148; x += 4) {
    top.push([x, r1(base - height * Math.exp(-(((x - centre) / spread) ** 2)))]);
  }
  return `M12 ${base}L${pointsAttr(top).replace(/ /g, 'L')}L148 ${base}Z`;
}

/** The beeswarm's dots: columns of dots around a centre line, tallest in the middle, none on another. */
const SWARM: Point[] = (() => {
  const dots: Point[] = [];
  for (let i = 0; i < 23; i += 1) {
    const count = Math.round(5 * Math.exp(-(((i - 11) / 5.5) ** 2))) + 1;
    for (let j = 0; j < count; j += 1) {
      dots.push([14 + i * 6, r1(48 + (j - (count - 1) / 2) * 7)]);
    }
  }
  return dots;
})();

const SCATTER: Array<[number, number, string]> = [
  [100, 24, COBALT],
  [118, 34, COBALT],
  [132, 18, COBALT],
  [110, 40, COBALT],
  [140, 30, COBALT],
  [30, 28, TINT_1],
  [52, 38, TINT_1],
  [42, 20, TINT_1],
  [96, 62, SLATE_1],
  [124, 72, SLATE_1],
  [112, 58, SLATE_1],
  [28, 66, SLATE_2],
  [48, 76, SLATE_2],
  [62, 58, SLATE_2]
];

/** Hexbin cells: a blob of hexagons, darker towards the middle. */
const HEXES: Array<[number, number, string]> = (() => {
  const cells: Array<[number, number, string]> = [];
  const r = 9;
  const w = Math.sqrt(3) * r;
  const shades = [COBALT, COBALT_MID, TINT_1, TINT_2, TINT_3];
  for (let row = 0; row < 6; row += 1) {
    for (let col = 0; col < 10; col += 1) {
      const cx = r1(10 + col * w + (row % 2 ? w / 2 : 0));
      const cy = r1(12 + row * r * 1.5);
      const d = Math.hypot((cx - 82) / 1.6, cy - 48);
      if (d > 40 || cx > 152) continue;
      cells.push([cx, cy, shades[Math.min(4, Math.floor(d / 8))]]);
    }
  }
  return cells;
})();

const DRAWINGS: Record<string, Draw> = {
  // Evolution
  line: () => (
    <g>
      <Grid />
      <polygon points={pointsAttr([...LINE_POINTS, [148, 84], [12, 84]])} fill={TINT_3} />
      <polyline points={pointsAttr(LINE_POINTS)} stroke={COBALT} strokeWidth={2.5} strokeLinejoin="round" />
      <circle cx={84} cy={40} r={4.5} fill={WHITE} stroke={COBALT} strokeWidth={2.5} />
    </g>
  ),
  slope: () => (
    <g strokeLinecap="round">
      <line x1={40} x2={40} y1={12} y2={84} stroke={SLATE_2} strokeWidth={2} />
      <line x1={120} x2={120} y1={12} y2={84} stroke={SLATE_2} strokeWidth={2} />
      {(
        [
          [62, 30, SLATE_1],
          [24, 66, TINT_1],
          [44, 50, COBALT]
        ] as Array<[number, number, string]>
      ).map(([from, to, colour]) => (
        <g key={colour}>
          <line x1={40} x2={120} y1={from} y2={to} stroke={colour} strokeWidth={2.5} />
          <circle cx={40} cy={from} r={4} fill={colour} />
          <circle cx={120} cy={to} r={4} fill={colour} />
        </g>
      ))}
    </g>
  ),
  bump: () => {
    const xs = [20, 60, 100, 140];
    const lines: Array<[number[], string]> = [
      [[72, 72, 48, 24], SLATE_1],
      [[48, 24, 24, 72], TINT_1],
      [[24, 48, 72, 48], COBALT]
    ];
    return (
      <g>
        {lines.map(([ys, colour]) => {
          const points = xs.map((x, i): Point => [x, ys[i]]);
          return (
            <g key={colour}>
              <path d={smooth(points)} stroke={colour} strokeWidth={3} strokeLinecap="round" />
              {points.map(([x, y]) => (
                <circle key={x} cx={x} cy={y} r={4.5} fill={colour} stroke={WHITE} strokeWidth={1.5} />
              ))}
            </g>
          );
        })}
      </g>
    );
  },
  stream: () => {
    const xs = [12, 35, 58, 81, 104, 127, 148];
    const centre = [48, 44, 50, 46, 42, 50, 48];
    const layers = [
      [8, 12, 10, 16, 12, 9, 7],
      [10, 9, 14, 12, 16, 12, 10],
      [6, 9, 8, 10, 8, 12, 9]
    ];
    const colours = [COBALT, TINT_1, TINT_2];
    const total = xs.map((_, i) => layers.reduce((sum, layer) => sum + layer[i], 0));
    let lower = xs.map((_, i) => centre[i] + total[i] / 2);
    return (
      <g stroke={WHITE} strokeWidth={1}>
        {layers.map((layer, k) => {
          const upper = lower.map((y, i) => y - layer[i]);
          const bottom = xs.map((x, i): Point => [x, r1(lower[i])]);
          const top = xs.map((x, i): Point => [x, r1(upper[i])]).reverse();
          const d = `${smooth(bottom)}L${top[0][0]} ${top[0][1]}${smooth(top).slice(smooth(top).indexOf('C'))}Z`;
          lower = upper;
          return <path key={colours[k]} d={d} fill={colours[k]} />;
        })}
      </g>
    );
  },
  control: () => {
    const points: Point[] = [
      [14, 52],
      [30, 44],
      [46, 56],
      [62, 46],
      [78, 54],
      [94, 14],
      [110, 50],
      [126, 42],
      [146, 52]
    ];
    return (
      <g>
        <line x1={12} x2={148} y1={24} y2={24} stroke={SLATE_1} strokeWidth={1.5} strokeDasharray="5 4" />
        <line x1={12} x2={148} y1={48} y2={48} stroke={SLATE_2} strokeWidth={1.5} />
        <line x1={12} x2={148} y1={72} y2={72} stroke={SLATE_1} strokeWidth={1.5} strokeDasharray="5 4" />
        <polyline points={pointsAttr(points)} stroke={COBALT} strokeWidth={2.5} strokeLinejoin="round" />
        {points.map(([x, y]) =>
          y < 24 ? (
            <circle key={x} cx={x} cy={y} r={5} fill={AMBER} stroke={WHITE} strokeWidth={1.5} />
          ) : (
            <circle key={x} cx={x} cy={y} r={3} fill={COBALT} />
          )
        )}
      </g>
    );
  },
  calendar_heatmap: () => {
    const shades = [TINT_3, TINT_3, TINT_2, TINT_2, TINT_1, COBALT, COBALT_MID];
    const cells: ReactElement[] = [];
    for (let col = 0; col < 15; col += 1) {
      for (let row = 0; row < 7; row += 1) {
        const shade = shades[(col * 7 + row * 3 + ((col * row) % 5)) % 7];
        cells.push(
          <rect key={`${col}-${row}`} x={6 + col * 10} y={13 + row * 10} width={8} height={8} rx={1.5} fill={shade} />
        );
      }
    }
    return <g>{cells}</g>;
  },
  cohort: () => {
    const shades = [COBALT, COBALT_MID, TINT_1, TINT_2, TINT_3, TINT_3];
    const cells: ReactElement[] = [];
    for (let row = 0; row < 6; row += 1) {
      for (let col = 0; col < 6 - row; col += 1) {
        cells.push(
          <rect
            key={`${row}-${col}`}
            x={30 + col * 17}
            y={10 + row * 13}
            width={15}
            height={11}
            rx={1.5}
            fill={shades[col]}
          />
        );
      }
    }
    return <g>{cells}</g>;
  },
  // Distribution
  ridgeline: () => (
    <g strokeWidth={1.5} strokeLinejoin="round">
      {(
        [
          [32, 60, 16, TINT_2],
          [48, 84, 20, TINT_1],
          [64, 72, 14, TINT_2],
          [80, 100, 18, TINT_1]
        ] as Array<[number, number, number, string]>
      ).map(([base, centre, spread, fill]) => (
        <path key={base} d={ridge(base, centre, spread, 22)} fill={fill} stroke={COBALT} />
      ))}
    </g>
  ),
  beeswarm: () => (
    <g>
      <line x1={10} x2={150} y1={48} y2={48} stroke={SLATE_3} strokeWidth={1.5} />
      {SWARM.map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r={2.7} fill={x < 80 ? COBALT : TINT_1} />
      ))}
    </g>
  ),
  // Correlation
  scatter: () => (
    <g>
      <line x1={80} x2={80} y1={10} y2={86} stroke={SLATE_2} strokeWidth={1.5} strokeDasharray="4 3" />
      <line x1={12} x2={148} y1={48} y2={48} stroke={SLATE_2} strokeWidth={1.5} strokeDasharray="4 3" />
      {SCATTER.map(([x, y, colour]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r={4} fill={colour} />
      ))}
    </g>
  ),
  bubble: () => (
    <g strokeWidth={1.5}>
      <Grid />
      {(
        [
          [40, 62, 11, TINT_1],
          [72, 40, 18, COBALT],
          [108, 60, 9, TINT_1],
          [124, 28, 13, COBALT],
          [46, 28, 7, SLATE_1]
        ] as Array<[number, number, number, string]>
      ).map(([cx, cy, r, colour]) => (
        <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} fill={colour} fillOpacity={0.3} stroke={colour} />
      ))}
    </g>
  ),
  hexbin: () => (
    <g stroke={WHITE} strokeWidth={1.5}>
      {HEXES.map(([cx, cy, fill]) => (
        <polygon key={`${cx}-${cy}`} points={hexagon(cx, cy, 9)} fill={fill} />
      ))}
    </g>
  ),
  parallel: () => {
    const xs = [20, 50, 80, 110, 140];
    const lines: Array<[number[], string]> = [
      [[50, 30, 64, 36, 70], TINT_1],
      [[70, 44, 50, 20, 28], SLATE_1],
      [[36, 76, 40, 56, 22], TINT_2],
      [[24, 60, 30, 70, 40], COBALT]
    ];
    return (
      <g strokeLinecap="round" strokeLinejoin="round">
        {xs.map((x) => (
          <line key={x} x1={x} x2={x} y1={12} y2={84} stroke={SLATE_2} strokeWidth={2} />
        ))}
        {lines.map(([ys, colour]) => (
          <polyline
            key={colour}
            points={pointsAttr(xs.map((x, i): Point => [x, ys[i]]))}
            stroke={colour}
            strokeWidth={2.5}
          />
        ))}
      </g>
    );
  },
  // Flow
  funnel: () => {
    const widths = [140, 112, 84, 58, 34];
    const shades = [COBALT, '#2a5fe8', COBALT_MID, TINT_1, TINT_2];
    return (
      <g>
        {widths.map((w, i) => (
          <rect key={w} x={80 - w / 2} y={9 + i * 16} width={w} height={13} rx={2} fill={shades[i]} />
        ))}
      </g>
    );
  },
  chord: () => {
    const cx = 80;
    const cy = 48;
    const groups: Array<[number, number, string]> = [
      [0, 110, COBALT],
      [118, 200, TINT_1],
      [208, 280, SLATE_1],
      [288, 352, TINT_2]
    ];
    const ribbon = (a0: number, a1: number, b0: number, b1: number): string => {
      const r = 33;
      const [ax0, ay0] = polar(cx, cy, r, a0);
      const [ax1, ay1] = polar(cx, cy, r, a1);
      const [bx0, by0] = polar(cx, cy, r, b0);
      const [bx1, by1] = polar(cx, cy, r, b1);
      return `M${ax0} ${ay0}A${r} ${r} 0 0 1 ${ax1} ${ay1}Q${cx} ${cy} ${bx0} ${by0}A${r} ${r} 0 0 1 ${bx1} ${by1}Q${cx} ${cy} ${ax0} ${ay0}Z`;
    };
    return (
      <g>
        <path d={ribbon(10, 55, 130, 175)} fill={COBALT} fillOpacity={0.35} />
        <path d={ribbon(65, 100, 215, 262)} fill={TINT_1} fillOpacity={0.6} />
        <path d={ribbon(300, 340, 184, 198)} fill={TINT_2} fillOpacity={0.8} />
        {groups.map(([from, to, colour]) => (
          <path key={from} d={arc(cx, cy, 38, from, to)} stroke={colour} strokeWidth={7} />
        ))}
      </g>
    );
  },
  // KPI
  big_number: () => (
    <g>
      <rect x={22} y={16} width={76} height={28} rx={4} fill={COBALT} />
      <rect x={22} y={52} width={50} height={7} rx={3.5} fill={SLATE_2} />
      <rect x={22} y={66} width={34} height={7} rx={3.5} fill={TINT_2} />
      <rect x={108} y={22} width={34} height={16} rx={8} fill={TINT_3} />
      <path d="M118 34l7-7 7 7" stroke={COBALT} strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
      <polyline
        points="104,80 114,72 124,75 134,64 144,58"
        stroke={TINT_1}
        strokeWidth={2.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </g>
  ),
  gauge: () => {
    const [nx, ny] = polar(80, 80, 40, 40);
    return (
      <g strokeLinecap="round">
        <path d={arc(80, 80, 54, -90, 90)} stroke={SLATE_3} strokeWidth={14} />
        <path d={arc(80, 80, 54, -90, 40)} stroke={COBALT} strokeWidth={14} />
        <line x1={80} y1={80} x2={nx} y2={ny} stroke={SLATE_1} strokeWidth={3} />
        <circle cx={80} cy={80} r={5} fill={SLATE_1} />
      </g>
    );
  },
  bullet: () => (
    <g>
      {(
        [
          [16, 100, 118],
          [40, 72, 96],
          [64, 112, 104]
        ] as Array<[number, number, number]>
      ).map(([y, bar, target]) => (
        <g key={y}>
          <rect x={14} y={y} width={132} height={16} fill={SLATE_3} />
          <rect x={14} y={y} width={92} height={16} fill={SLATE_2} />
          <rect x={14} y={y + 5} width={bar} height={6} fill={COBALT} />
          <line x1={target} x2={target} y1={y + 1} y2={y + 15} stroke={SLATE_1} strokeWidth={3} />
        </g>
      ))}
    </g>
  ),
  // Map
  geo: () => <Land fills={[COBALT, TINT_2, TINT_1, TINT_3, TINT_1, TINT_2]} />,
  geo_bubble: () => (
    <g>
      <Land />
      {(
        [
          [36, 32, 8],
          [84, 24, 5],
          [120, 30, 10],
          [88, 52, 6],
          [48, 72, 4],
          [134, 68, 5]
        ] as Array<[number, number, number]>
      ).map(([cx, cy, r]) => (
        <circle key={cx} cx={cx} cy={cy} r={r} fill={COBALT} fillOpacity={0.35} stroke={COBALT} strokeWidth={1.5} />
      ))}
    </g>
  ),
  geo_density: (uid) => {
    const id = `glow-${uid}`;
    return (
      <g>
        <defs>
          <radialGradient id={id}>
            <stop offset="0%" stopColor={COBALT} stopOpacity={0.8} />
            <stop offset="45%" stopColor={COBALT_MID} stopOpacity={0.45} />
            <stop offset="100%" stopColor={TINT_2} stopOpacity={0} />
          </radialGradient>
        </defs>
        <Land />
        {(
          [
            [38, 32, 18],
            [118, 30, 22],
            [86, 54, 14]
          ] as Array<[number, number, number]>
        ).map(([cx, cy, r]) => (
          <circle key={cx} cx={cx} cy={cy} r={r} fill={`url(#${id})`} />
        ))}
      </g>
    );
  },
  geo_flow: () => {
    const flows: Array<[Point, Point, number]> = [
      [[36, 32], [84, 24], 3],
      [[36, 32], [120, 30], 2],
      [[84, 24], [132, 68], 1.5],
      [[48, 72], [88, 52], 2]
    ];
    return (
      <g strokeLinecap="round">
        <Land />
        {flows.map(([[x0, y0], [x1, y1], width]) => (
          <path
            key={`${x0}-${x1}`}
            d={`M${x0} ${y0}Q${(x0 + x1) / 2} ${Math.min(y0, y1) - 18} ${x1} ${y1}`}
            stroke={COBALT}
            strokeWidth={width}
            strokeOpacity={0.85}
          />
        ))}
        {flows.map(([[x0, y0], [x1, y1]]) => (
          <g key={`${x0}-${x1}-ends`}>
            <circle cx={x0} cy={y0} r={2.5} fill={COBALT} />
            <circle cx={x1} cy={y1} r={2.5} fill={WHITE} stroke={COBALT} strokeWidth={1.5} />
          </g>
        ))}
      </g>
    );
  },
  // Part of a Whole
  pie: () => {
    const parts: Array<[number, string]> = [
      [0.42, COBALT],
      [0.26, TINT_1],
      [0.18, SLATE_1],
      [0.14, TINT_2]
    ];
    let start = 0;
    return (
      <g stroke={WHITE} strokeWidth={2} strokeLinejoin="round">
        {parts.map(([share, colour]) => {
          const from = start;
          start += share * 360;
          return <path key={colour} d={slice(80, 48, 38, from, start)} fill={colour} />;
        })}
      </g>
    );
  },
  pie_3d: () => {
    const [cx, cy, rx, ry, depth] = [80, 40, 54, 26, 14];
    // The side of the extruded pie sits under the front slice (0 to 180 degrees, the near half).
    const side = `M${cx - rx} ${cy}L${cx - rx} ${cy + depth}A${rx} ${ry} 0 0 0 ${cx + rx} ${cy + depth}L${cx + rx} ${cy}A${rx} ${ry} 0 0 1 ${cx - rx} ${cy}Z`;
    const parts: Array<[number, number, string]> = [
      [0, 180, COBALT],
      [180, 255, TINT_1],
      [255, 310, SLATE_1],
      [310, 360, TINT_2]
    ];
    return (
      <g stroke={WHITE} strokeWidth={1.5} strokeLinejoin="round">
        <path d={side} fill={COBALT_DEEP} />
        {parts.map(([from, to, colour]) => (
          <path key={colour} d={ellipseSlice(cx, cy, rx, ry, from, to)} fill={colour} />
        ))}
      </g>
    );
  },
  waterfall: () => {
    const steps = [40, 16, 10, -12, 18, -8, 14];
    const scale = 0.8;
    const y = (v: number): number => r1(84 - v * scale);
    const bars: ReactElement[] = [];
    let level = 0;
    steps.forEach((step, i) => {
      const x = 12 + i * 17;
      const from = i === 0 ? 0 : level;
      const to = level + step;
      const colour = i === 0 ? COBALT : step > 0 ? TINT_1 : SLATE_1;
      bars.push(
        <rect
          key={i}
          x={x}
          y={y(Math.max(from, to))}
          width={13}
          height={r1(Math.abs(to - from) * scale)}
          fill={colour}
        />
      );
      if (i > 0) {
        bars.push(
          <line
            key={`c${i}`}
            x1={x - 4}
            x2={x}
            y1={y(from)}
            y2={y(from)}
            stroke={SLATE_2}
            strokeWidth={1}
            strokeDasharray="2 2"
          />
        );
      }
      level = to;
    });
    const x = 12 + steps.length * 17;
    bars.push(<rect key="total" x={x} y={y(level)} width={13} height={r1(level * scale)} fill={COBALT} />);
    return (
      <g>
        <line x1={8} x2={152} y1={84} y2={84} stroke={SLATE_2} strokeWidth={1.5} />
        {bars}
      </g>
    );
  },
  waffle: () => {
    const cells: ReactElement[] = [];
    for (let i = 0; i < 60; i += 1) {
      const fill = i < 27 ? COBALT : i < 45 ? TINT_1 : SLATE_3;
      cells.push(
        <rect
          key={i}
          x={12 + (i % 10) * 14}
          y={7 + Math.floor(i / 10) * 14}
          width={11}
          height={11}
          rx={2}
          fill={fill}
        />
      );
    }
    return <g>{cells}</g>;
  },
  circle_pack: () => (
    <g strokeWidth={1.5}>
      <circle cx={80} cy={48} r={42} fill={TINT_3} stroke={TINT_2} />
      <circle cx={64} cy={42} r={20} fill={TINT_2} />
      <circle cx={100} cy={58} r={18} fill={TINT_2} />
      <circle cx={98} cy={24} r={9} fill={TINT_2} />
      <circle cx={58} cy={36} r={8} fill={COBALT} />
      <circle cx={70} cy={50} r={7} fill={TINT_1} />
      <circle cx={96} cy={54} r={9} fill={COBALT} />
      <circle cx={108} cy={66} r={6} fill={TINT_1} />
      <circle cx={98} cy={24} r={4.5} fill={COBALT} />
      <circle cx={62} cy={72} r={7} fill={TINT_1} />
    </g>
  ),
  marimekko: () => {
    const widths = [44, 30, 40, 22];
    const mixes = [
      [0.5, 0.3, 0.2],
      [0.3, 0.4, 0.3],
      [0.6, 0.25, 0.15],
      [0.35, 0.35, 0.3]
    ];
    const colours = [COBALT, TINT_1, TINT_2];
    const blocks: ReactElement[] = [];
    let x = 12;
    widths.forEach((w, col) => {
      let y = 12;
      mixes[col].forEach((share, k) => {
        const h = share * 72;
        blocks.push(<rect key={`${col}-${k}`} x={x} y={r1(y)} width={w} height={r1(h)} fill={colours[k]} />);
        y += h;
      });
      x += w;
    });
    return (
      <g stroke={WHITE} strokeWidth={1.5}>
        {blocks}
      </g>
    );
  },
  // Ranking
  bar: () => (
    <g>
      <Grid />
      {[44, 62, 36, 70, 52, 28].map((h, i) => (
        <rect key={i} x={18 + i * 22} y={84 - h} width={15} height={h} rx={2} fill={COBALT} />
      ))}
    </g>
  ),
  bar_3d: () => {
    const [dx, dy, w, base] = [8, -6, 16, 80];
    return (
      <g stroke={WHITE} strokeWidth={1} strokeLinejoin="round">
        <polygon points="18,86 124,86 146,70 40,70" fill={SLATE_3} />
        {[30, 48, 38, 56].map((h, i) => {
          const x = 30 + i * 26;
          const top = base - h;
          return (
            <g key={x}>
              <rect x={x} y={top} width={w} height={h} fill={COBALT} />
              <polygon
                points={pointsAttr([
                  [x, top],
                  [x + dx, top + dy],
                  [x + w + dx, top + dy],
                  [x + w, top]
                ])}
                fill={TINT_1}
              />
              <polygon
                points={pointsAttr([
                  [x + w, top],
                  [x + w + dx, top + dy],
                  [x + w + dx, base + dy],
                  [x + w, base]
                ])}
                fill={COBALT_DEEP}
              />
            </g>
          );
        })}
      </g>
    );
  },
  dot_plot: () => (
    <g>
      {(
        [
          [18, 30, 110],
          [36, 48, 92],
          [54, 60, 132],
          [72, 40, 78]
        ] as Array<[number, number, number]>
      ).map(([y, a, b]) => (
        <g key={y}>
          <rect x={10} y={y - 3} width={12} height={6} rx={3} fill={SLATE_3} />
          <line x1={a} x2={b} y1={y} y2={y} stroke={SLATE_2} strokeWidth={3} strokeLinecap="round" />
          <circle cx={a} cy={y} r={5.5} fill={COBALT} stroke={WHITE} strokeWidth={1.5} />
          <circle cx={b} cy={y} r={5.5} fill={TINT_1} stroke={WHITE} strokeWidth={1.5} />
        </g>
      ))}
    </g>
  ),
  tornado: () => {
    const left = [60, 48, 40, 30, 20, 12];
    const right = [52, 44, 30, 26, 16, 10];
    return (
      <g>
        {left.map((w, i) => (
          <g key={i}>
            <rect x={80 - w} y={10 + i * 13} width={w} height={10} rx={1.5} fill={AMBER} />
            <rect x={80} y={10 + i * 13} width={right[i]} height={10} rx={1.5} fill={COBALT} />
          </g>
        ))}
        <line x1={80} x2={80} y1={6} y2={90} stroke={SLATE_1} strokeWidth={1.5} />
      </g>
    );
  },
  // Other
  table: () => {
    const widths = [
      [26, 18, 22],
      [20, 24, 14],
      [30, 16, 20],
      [22, 20, 26],
      [18, 26, 16]
    ];
    return (
      <g>
        <rect x={12} y={10} width={136} height={76} rx={4} fill={WHITE} stroke={SLATE_3} strokeWidth={1.5} />
        <path d="M12.75 24V14a3.25 3.25 0 0 1 3.25-3.25h128a3.25 3.25 0 0 1 3.25 3.25V24Z" fill={TINT_3} />
        {[22, 64, 106].map((x) => (
          <rect key={x} x={x} y={15} width={22} height={5} rx={2.5} fill={COBALT} />
        ))}
        {widths.map((row, i) => (
          <g key={i}>
            {i > 0 && <line x1={12} x2={148} y1={24 + i * 12} y2={24 + i * 12} stroke={SLATE_3} strokeWidth={1} />}
            {row.map((w, k) => (
              <rect key={k} x={22 + k * 42} y={28 + i * 12} width={w} height={4} rx={2} fill={SLATE_2} />
            ))}
          </g>
        ))}
      </g>
    );
  },
  pivot: () => {
    const shades = [COBALT, TINT_1, TINT_2, TINT_3];
    const cells: ReactElement[] = [];
    for (let row = 0; row < 4; row += 1) {
      for (let col = 0; col < 4; col += 1) {
        cells.push(
          <rect
            key={`${row}-${col}`}
            x={54 + col * 23}
            y={30 + row * 14}
            width={19}
            height={10}
            rx={1.5}
            fill={shades[(row + col * 3) % 4]}
          />
        );
      }
    }
    return (
      <g>
        <rect x={12} y={10} width={136} height={76} rx={4} fill={WHITE} stroke={SLATE_3} strokeWidth={1.5} />
        <rect x={12.75} y={10.75} width={134.5} height={15} rx={3} fill={TINT_3} />
        <rect x={12.75} y={10.75} width={36} height={74.5} rx={3} fill={TINT_3} />
        {[0, 1, 2, 3].map((i) => (
          <g key={i}>
            <rect x={56 + i * 23} y={16} width={14} height={4} rx={2} fill={COBALT} />
            <rect x={18} y={33 + i * 14} width={22} height={4} rx={2} fill={SLATE_1} />
          </g>
        ))}
        {cells}
      </g>
    );
  },
  pivot_3d: () => {
    const top: Point = [80, 8];
    const left: Point = [44, 27];
    const right: Point = [116, 27];
    const centre: Point = [80, 46];
    const lowLeft: Point = [44, 69];
    const lowRight: Point = [116, 69];
    const bottom: Point = [80, 88];
    const mix = (a: Point, b: Point, t: number): Point => [r1(a[0] + (b[0] - a[0]) * t), r1(a[1] + (b[1] - a[1]) * t)];
    // A 3 by 3 grid on a face given by its four corners in order.
    const grid = (a: Point, b: Point, c: Point, d: Point): ReactElement[] =>
      [1 / 3, 2 / 3].flatMap((t) => {
        const [p0, p1] = [mix(a, b, t), mix(d, c, t)];
        const [q0, q1] = [mix(a, d, t), mix(b, c, t)];
        return [
          <line key={`p${t}`} x1={p0[0]} y1={p0[1]} x2={p1[0]} y2={p1[1]} />,
          <line key={`q${t}`} x1={q0[0]} y1={q0[1]} x2={q1[0]} y2={q1[1]} />
        ];
      });
    return (
      <g strokeLinejoin="round">
        <polygon points={pointsAttr([top, right, centre, left])} fill={TINT_3} />
        <polygon points={pointsAttr([left, centre, bottom, lowLeft])} fill={TINT_2} />
        <polygon points={pointsAttr([centre, right, lowRight, bottom])} fill={TINT_1} />
        <g stroke={WHITE} strokeWidth={1.5}>
          {grid(top, right, centre, left)}
          {grid(left, centre, bottom, lowLeft)}
          {grid(centre, right, lowRight, bottom)}
        </g>
        <g stroke={COBALT} strokeWidth={2}>
          <polygon points={pointsAttr([top, right, lowRight, bottom, lowLeft, left])} />
          <polyline points={pointsAttr([left, centre, right])} />
          <line x1={centre[0]} y1={centre[1]} x2={bottom[0]} y2={bottom[1]} />
        </g>
      </g>
    );
  }
};

const PLACEHOLDER: Draw = () => (
  <rect
    x={16}
    y={12}
    width={128}
    height={72}
    rx={6}
    fill={TINT_3}
    stroke={SLATE_2}
    strokeWidth={1.5}
    strokeDasharray="5 4"
  />
);

/** The picture of a chart type for picker cards and chart cards; the parent sets its size. */
export function ChartIllustration({ type, className }: { type: string; className?: string }): ReactElement {
  // One id per drawing, so two cards with gradients never share (and steal) each other's <defs>.
  const uid = useId().replace(/:/g, '');
  const draw = DRAWINGS[type] ?? PLACEHOLDER;
  return (
    <svg
      viewBox="0 0 160 96"
      width="100%"
      height="100%"
      preserveAspectRatio="xMidYMid meet"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      {draw(uid)}
    </svg>
  );
}

// ── Icons ───────────────────────────────────────────────────────────────────────────────────────

const AXES = <path d="M3 3v18h18" />;
const CUBE = (
  <>
    <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" />
    <path d="M4 7.5l8 4.5 8-4.5M12 12v9" />
  </>
);

/** 24 px line icons, drawn in currentColor. */
const ICONS: Record<string, ReactElement> = {
  line: (
    <>
      {AXES}
      <path d="M7 15l4-5 3 3 5-6" />
    </>
  ),
  slope: (
    <>
      <path d="M5 4v16M19 4v16" />
      <path d="M5 7l14 10M5 17l14-10" />
    </>
  ),
  bump: (
    <>
      <path d="M3 7c5 0 5 10 9 10s4-10 9-10" />
      <path d="M3 17c5 0 5-10 9-10s4 10 9 10" />
    </>
  ),
  stream: (
    <>
      <path d="M3 8c4-3 7 3 11 0s5-2 7-1" />
      <path d="M3 13c4-3 7 3 11 0s5-2 7-1" />
      <path d="M3 18c4-3 7 3 11 0s5-2 7-1" />
    </>
  ),
  control: (
    <>
      <path d="M3 6h18M3 18h18" strokeDasharray="2 3" />
      <path d="M3 12l4-2 4 3 4-8 3 7 3-1" />
    </>
  ),
  calendar_heatmap: (
    <>
      <rect x={3} y={4} width={18} height={17} rx={2} />
      <path d="M3 9h18M8 2v4M16 2v4" />
      <path d="M8 13h.01M12 13h.01M16 13h.01M8 17h.01M12 17h.01M16 17h.01" />
    </>
  ),
  cohort: <path d="M4 4v16h4v-4h4v-4h4v-4h4V4z" />,
  ridgeline: (
    <>
      <path d="M3 8c3 0 4-4 6-4s3 4 6 4h6" />
      <path d="M3 14c3 0 4-4 6-4s3 4 6 4h6" />
      <path d="M3 20c3 0 4-4 6-4s3 4 6 4h6" />
    </>
  ),
  beeswarm: (
    <>
      <path d="M3 21h18" />
      <circle cx={6} cy={16} r={1.5} />
      <circle cx={10} cy={16} r={1.5} />
      <circle cx={10} cy={11} r={1.5} />
      <circle cx={14} cy={16} r={1.5} />
      <circle cx={14} cy={11} r={1.5} />
      <circle cx={14} cy={6} r={1.5} />
      <circle cx={18} cy={16} r={1.5} />
    </>
  ),
  scatter: (
    <>
      {AXES}
      <circle cx={8} cy={15} r={1.5} />
      <circle cx={12} cy={9} r={1.5} />
      <circle cx={16} cy={13} r={1.5} />
      <circle cx={18} cy={6} r={1.5} />
    </>
  ),
  bubble: (
    <>
      {AXES}
      <circle cx={9} cy={14} r={2.5} />
      <circle cx={15.5} cy={9} r={3.5} />
      <circle cx={17.5} cy={16.5} r={1.5} />
    </>
  ),
  hexbin: (
    <>
      <path d="M8 3l4 2.3v4.6L8 12.2 4 9.9V5.3z" />
      <path d="M16 3l4 2.3v4.6l-4 2.3-4-2.3V5.3z" />
      <path d="M12 11.8l4 2.3v4.6L12 21l-4-2.3v-4.6z" />
    </>
  ),
  parallel: (
    <>
      <path d="M4 3v18M12 3v18M20 3v18" />
      <path d="M4 6l8 10 8-7M4 17l8-9 8 7" />
    </>
  ),
  funnel: <path d="M3 4h18l-7 8v7l-4 2v-9z" />,
  chord: (
    <>
      <circle cx={12} cy={12} r={9} />
      <path d="M7 5.5Q12 12 17 5.5M5 15.5Q12 12 17.5 17" />
    </>
  ),
  big_number: <path d="M4 9h16M4 15h16M10 3L8 21M16 3l-2 18" />,
  gauge: (
    <>
      <path d="M4 17a8 8 0 1 1 16 0" />
      <path d="M12 17l4-5" />
    </>
  ),
  bullet: <path d="M3 7h12M3 12h8M3 17h14M17 5v4M13 10v4M19 15v4" />,
  geo: (
    <>
      <path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2z" />
      <path d="M9 4v14M15 6v14" />
    </>
  ),
  geo_bubble: (
    <>
      <path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11z" />
      <circle cx={12} cy={10} r={2} />
    </>
  ),
  geo_density: (
    <>
      <circle cx={12} cy={12} r={2.5} />
      <circle cx={12} cy={12} r={6} />
      <circle cx={12} cy={12} r={9.5} strokeDasharray="2 3" />
    </>
  ),
  geo_flow: (
    <>
      <path d="M5 18Q12 2 19 14" />
      <circle cx={5} cy={18} r={2} />
      <circle cx={19} cy={14} r={2} />
    </>
  ),
  pie: (
    <>
      <path d="M21 12A9 9 0 1 1 12 3v9z" />
      <path d="M15 3.5A9 9 0 0 1 20.5 9H15z" />
    </>
  ),
  pie_3d: (
    <>
      <ellipse cx={12} cy={10} rx={9} ry={5} />
      <path d="M3 10v4c0 2.8 4 5 9 5s9-2.2 9-5v-4M12 10l6-3.9" />
    </>
  ),
  waterfall: (
    <>
      <rect x={3} y={13} width={4} height={8} />
      <rect x={10} y={8} width={4} height={5} />
      <rect x={17} y={4} width={4} height={17} />
    </>
  ),
  waffle: (
    <>
      <rect x={3} y={3} width={5} height={5} rx={1} />
      <rect x={10} y={3} width={5} height={5} rx={1} />
      <rect x={17} y={3} width={4} height={5} rx={1} />
      <rect x={3} y={10} width={5} height={5} rx={1} />
      <rect x={10} y={10} width={5} height={5} rx={1} />
      <rect x={17} y={10} width={4} height={5} rx={1} />
      <rect x={3} y={17} width={5} height={4} rx={1} />
      <rect x={10} y={17} width={5} height={4} rx={1} />
    </>
  ),
  circle_pack: (
    <>
      <circle cx={12} cy={12} r={9} />
      <circle cx={9} cy={13} r={3.5} />
      <circle cx={15.5} cy={10} r={2.5} />
      <circle cx={14.5} cy={16} r={1.5} />
    </>
  ),
  marimekko: (
    <>
      <rect x={3} y={4} width={18} height={16} rx={1} />
      <path d="M10 4v16M15 4v16M3 12h7M10 9h5M15 14h6" />
    </>
  ),
  bar: (
    <>
      {AXES}
      <path d="M8 17v-6M13 17V7M18 17v-4" />
    </>
  ),
  bar_3d: (
    <>
      <path d="M4 20v-8h6v8zM4 12l2-2h6l-2 2M10 20l2-2v-8" />
      <path d="M13 20V7h6v13zM13 7l2-2h6l-2 2M19 20l2-2V5" />
    </>
  ),
  dot_plot: (
    <>
      <path d="M7 6h10M5 12h8M9 18h11" />
      <circle cx={7} cy={6} r={1.5} />
      <circle cx={17} cy={6} r={1.5} />
      <circle cx={5} cy={12} r={1.5} />
      <circle cx={13} cy={12} r={1.5} />
      <circle cx={9} cy={18} r={1.5} />
      <circle cx={20} cy={18} r={1.5} />
    </>
  ),
  tornado: <path d="M12 3v18M5 6h14M7 10h10M8 14h8M10 18h4" />,
  table: (
    <>
      <rect x={3} y={4} width={18} height={16} rx={2} />
      <path d="M3 10h18M3 15h18M9 4v16" />
    </>
  ),
  pivot: (
    <>
      <rect x={3} y={3} width={18} height={18} rx={2} />
      <path d="M3 9h18M9 3v18M15 9v12M9 15h12" />
    </>
  ),
  pivot_3d: (
    <>
      {CUBE}
      <path d="M8 9.75v9M16 9.75v9" />
    </>
  )
};

const FALLBACK_ICON = (
  <>
    {AXES}
    <path d="M8 17v-4M13 17V9M18 17v-7" />
  </>
);

/** A chart type's small line icon; colour it with the text colour, size it with a class. */
export function ChartTypeIcon({ type, className }: { type: string; className?: string }): ReactElement {
  return (
    <svg
      viewBox="0 0 24 24"
      width={24}
      height={24}
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      {ICONS[type] ?? FALLBACK_ICON}
    </svg>
  );
}
