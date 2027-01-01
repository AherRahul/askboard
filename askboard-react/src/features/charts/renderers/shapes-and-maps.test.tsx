/**
 * The eleven types drawn after Batch A with shapes of their own: Beeswarm, Hexbin, Parallel coordinates,
 * Chord, Circle packing, Pie (3D), Bar (3D), the Pivot cube and the three point maps. The layouts are
 * checked as geometry (no dot, circle or hexagon in the wrong place), the builders by what they draw from
 * a reply and what they say when they can't draw it.
 */
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import { controlPatch, controlValue, sectionsFor } from '../customize-schema';
import { isDrawn } from './chart-view';
import { combineFlows, geoBubbleOption, geoDensityOption, geoFlowOption } from './geo-points';
import { placeOf, viewOf } from './geo-points-kit';
import type { IRenderContext, Row } from './option-kit';
import { nearArcs, pie3dOption } from './options-3d';
import { bar3dOption, MAX_BOX_CATEGORIES } from './options-bar3d';
import { beeswarmOption, MAX_LANES, parallelOption, swarmOffsets } from './options-distribution';
import { chordModel, chordOption, circlePackOption, packNested } from './options-flow';
import { hexBins, hexbinOption } from './options-hexbin';
import { packSiblings, type ICircle } from './pack-layout';
import { cubeFaces, PivotCubeView } from './pivot-cube-view';

const MINE = [
  'beeswarm',
  'hexbin',
  'parallel',
  'chord',
  'circle_pack',
  'pie_3d',
  'bar_3d',
  'pivot_3d',
  'geo_bubble',
  'geo_density',
  'geo_flow'
];

function context(
  chartType: string,
  rows: Row[],
  config: Record<string, unknown>,
  extra: Partial<IRenderContext> = {}
): IRenderContext {
  return {
    chartType,
    rows,
    columns: Object.keys(rows[0] ?? {}),
    config,
    theme: LIGHT_CHART_THEME,
    size: { width: 800, height: 500 },
    ...extra
  };
}

/** ECharts option trees are read deep in these checks, so their nodes stay untyped. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- test-only reads into option trees
type Loose = any;

function seriesOf(option: unknown): Record<string, Loose>[] {
  return (option as { series: Record<string, Loose>[] }).series;
}

/** A fixed sequence of numbers in [0, 1), so the geometry checks run on the same "random" data every time. */
function sequence(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

// Twelve stores in three regions, with coordinates in India.
const STORES: Row[] = [
  ['Mumbai', 'West', 19.07, 72.88, 60_100_000],
  ['Pune', 'West', 18.52, 73.86, 46_000_000],
  ['Ahmedabad', 'West', 23.02, 72.57, 32_700_000],
  ['Delhi', 'North', 28.61, 77.21, 74_100_000],
  ['Jaipur', 'North', 26.91, 75.79, 37_600_000],
  ['Lucknow', 'North', 26.85, 80.95, 28_300_000],
  ['Bengaluru', 'South', 12.97, 77.59, 68_600_000],
  ['Chennai', 'South', 13.08, 80.27, 46_800_000],
  ['Hyderabad', 'South', 17.38, 78.49, 49_500_000],
  ['Kochi', 'South', 9.93, 76.27, 16_100_000],
  ['Kolkata', 'East', 22.57, 88.36, 30_200_000],
  ['Guwahati', 'East', 26.14, 91.74, 20_000_000]
].map(([city, region, latitude, longitude, revenue]) => ({ city, region, latitude, longitude, revenue }));

describe('drawn types', () => {
  it('draws all eleven and offers their own settings', () => {
    for (const type of MINE) {
      expect(isDrawn(type)).toBe(true);
      const sections = sectionsFor(type);
      expect(sections[0].title).toBe('GENERAL SETTINGS');
      expect(sections.length).toBeGreaterThan(1);
    }
    expect(sectionsFor('pivot_3d')[0].controls[0].placeholder).toBe('Pivot title');
    expect(sectionsFor('bar_3d').map((section) => section.title)).toEqual([
      'GENERAL SETTINGS',
      '3D DISPLAY',
      'SORT AND LIMIT',
      'AXES'
    ]);
  });

  it('shows fractions and radians in the units people use', () => {
    const chord = sectionsFor('chord')[1].controls;
    const opacity = chord.find((control) => control.key === 'chordRibbonOpacity');
    expect(opacity && controlValue(opacity, {})).toBe(60);
    expect(opacity && controlPatch(opacity, 40, {})).toEqual({ chordRibbonOpacity: 0.4 });
    expect(opacity && controlPatch(opacity, '', {})).toEqual({ chordRibbonOpacity: null });
    const pad = chord.find((control) => control.key === 'chordPadAngle');
    expect(pad && controlValue(pad, {})).toBe(1.7);
    const patch = pad ? (controlPatch(pad, 2, {}) as { chordPadAngle: number }) : { chordPadAngle: 0 };
    expect(patch.chordPadAngle).toBeCloseTo((2 * Math.PI) / 180);
  });

  it('keeps the density colours off green and teal', () => {
    const heat = sectionsFor('geo_density').find((section) => section.title === 'HEAT');
    const scheme = heat?.controls.find((control) => control.key === 'geoColorScheme');
    const values = scheme?.options?.map((option) => option.value) ?? [];
    expect(values).toContain('warm');
    for (const banned of ['green', 'teal', 'viridis']) expect(values).not.toContain(banned);
  });
});

describe('beeswarm', () => {
  it('never lets two dots touch, however crowded', () => {
    const next = sequence(7);
    const xs = Array.from({ length: 300 }, () => Math.round(next() * 120));
    const distance = 6;
    const offsets = swarmOffsets(xs, distance);
    for (let a = 0; a < xs.length; a += 1) {
      for (let b = a + 1; b < xs.length; b += 1) {
        const gap = Math.hypot(xs[a] - xs[b], offsets[a] - offsets[b]);
        expect(gap).toBeGreaterThanOrEqual(distance - 1e-3);
      }
    }
    // The same data lands in the same place.
    expect(swarmOffsets(xs, distance)).toEqual(offsets);
    // A dot with nothing near it stays on the centre line.
    expect(swarmOffsets([0, 100], distance)).toEqual([0, 0]);
  });

  it('draws one dot per row, a lane per category and a median line', () => {
    const rows: Row[] = [...STORES, { city: 'Nowhere', region: 'West', revenue: 'n/a' }];
    const built = beeswarmOption(context('beeswarm', rows, { x: 'region', y: ['revenue'] }));
    const [median, dots] = seriesOf(built.option);
    expect(median.id).toBe('beeswarm-median');
    expect(median.data.map((item: Loose) => item.name)).toEqual(['East', 'North', 'South', 'West']);
    expect(dots.data).toHaveLength(12);
    expect(built.note).toMatch(/1 row/);
  });

  it('says so when there are too many groups or no numbers', () => {
    const many = Array.from({ length: MAX_LANES + 1 }, (_, i) => ({ group: `G${i}`, value: i }));
    expect(beeswarmOption(context('beeswarm', many, { x: 'group', y: ['value'] })).message?.title).toBeTruthy();
    const words = STORES.map((row) => ({ ...row, revenue: 'none' }));
    const built = beeswarmOption(context('beeswarm', words, { x: 'region', y: ['revenue'] }));
    expect(built.option).toBeNull();
    expect(built.message?.title).toBeTruthy();
  });
});

describe('hexbin', () => {
  it('puts every point in the hexagon whose centre is nearest', () => {
    const next = sequence(11);
    const radius = 10;
    const points = Array.from({ length: 500 }, () => ({ x: next() * 200, y: next() * 200 }));
    const bins = hexBins(points, radius);
    expect(bins.reduce((sum, bin) => sum + bin.count, 0)).toBe(500);
    for (const point of points) {
      // The nearest centre of all the bins made must hold a point this close: no point is further than a
      // hexagon's corner (the radius) from its own centre.
      const nearest = Math.min(...bins.map((bin) => Math.hypot(bin.x - point.x, bin.y - point.y)));
      expect(nearest).toBeLessThanOrEqual(radius + 1e-9);
    }
    const weighted = hexBins(
      [
        { x: 0, y: 0, weight: 5 },
        { x: 1, y: 1, weight: 2 }
      ],
      radius
    );
    expect(weighted).toEqual([{ x: 0, y: 0, count: 2, sum: 7 }]);
  });

  it('draws small multiples for a group and a message without points', () => {
    const rows = Array.from({ length: 12 }, (_, i) => ({ x: i, y: i * 2, channel: i % 2 ? 'Road' : 'Rail' }));
    const built = hexbinOption(context('hexbin', rows, { x: 'x', y: ['y'], series: 'channel' }));
    expect((built.option as Loose).grid).toHaveLength(2);
    const empty = hexbinOption(context('hexbin', [{ x: 'a', y: 'b' }], { x: 'x', y: ['y'] }));
    expect(empty.option).toBeNull();
  });
});

describe('parallel coordinates', () => {
  it('draws a line per complete row, coloured by series, with a legend', () => {
    const rows: Row[] = [
      { store: 'A', format: 'Mall', revenue: 10, profit: 2, staff: 5 },
      { store: 'B', format: 'Express', revenue: 6, profit: 1, staff: 3 },
      { store: 'C', format: 'Mall', revenue: 8, profit: null, staff: 4 }
    ];
    const built = parallelOption(
      context('parallel', rows, { x: 'store', y: ['revenue', 'profit', 'staff'], series: 'format' })
    );
    const option = built.option as Loose;
    expect(option.parallelAxis).toHaveLength(3);
    expect(seriesOf(option).map((series) => series.name)).toEqual(['Express', 'Mall']);
    expect(option.legend.show).not.toBe(false);
    expect(built.note).toMatch(/1 row/);
  });

  it('needs two measures', () => {
    const built = parallelOption(context('parallel', [{ store: 'A', revenue: 1 }], { x: 'store', y: ['revenue'] }));
    expect(built.message?.title).toMatch(/two measures/);
  });
});

describe('chord', () => {
  const flows: Row[] = [
    { origin: 'Mumbai', dest: 'Delhi', value: 30 },
    { origin: 'Mumbai', dest: 'Delhi', value: 10 },
    { origin: 'Delhi', dest: 'Mumbai', value: 15 },
    { origin: 'Pune', dest: 'Mumbai', value: 5 },
    { origin: 'Pune', dest: 'Delhi', value: -4 }
  ];
  const config = { x: 'origin', series: 'dest', y: ['value'] };

  it('adds flows up per pair and leaves negatives out with a note', () => {
    const model = chordModel(context('chord', flows, config), 'origin', 'dest', 'value');
    expect(model.flows.find((flow) => flow.source === 'Mumbai' && flow.target === 'Delhi')?.value).toBe(40);
    expect(model.negatives).toBe(1);
    expect(model.nodes.map((node) => node.name)).toEqual(['Mumbai', 'Delhi', 'Pune']);
    const built = chordOption(context('chord', flows, config));
    expect(built.note).toMatch(/below zero/);
    // A ribbon carries its source's name, so a click filters to that place.
    expect(seriesOf(built.option)[0].links[0].id).toBe('Mumbai');
  });

  it('folds places past eight into Other', () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ origin: `P${i}`, dest: 'Hub', value: 12 - i }));
    const model = chordModel(context('chord', many, config), 'origin', 'dest', 'value');
    expect(model.nodes.length).toBeLessThanOrEqual(9);
    expect(model.nodes.some((node) => node.name === 'Other')).toBe(true);
  });

  it('cannot draw only negative flows', () => {
    const built = chordOption(context('chord', [{ origin: 'A', dest: 'B', value: -1 }], config));
    expect(built.message?.title).toMatch(/negative/);
  });
});

describe('circle packing', () => {
  it('packs circles side by side inside the circle around them', () => {
    const next = sequence(3);
    for (const count of [1, 2, 3, 7, 40]) {
      const circles: ICircle[] = Array.from({ length: count }, () => ({ x: 0, y: 0, r: 1 + next() * 20 }));
      const around = packSiblings(circles);
      for (let a = 0; a < count; a += 1) {
        expect(Math.hypot(circles[a].x, circles[a].y) + circles[a].r).toBeLessThanOrEqual(around + 1e-6);
        for (let b = a + 1; b < count; b += 1) {
          const gap = Math.hypot(circles[a].x - circles[b].x, circles[a].y - circles[b].y);
          expect(gap).toBeGreaterThanOrEqual(circles[a].r + circles[b].r - 1e-6);
        }
      }
    }
  });

  it('keeps groups inside their parent, parents apart, and all inside the box', () => {
    const groups = STORES.map((row) => ({
      name: String(row.city),
      parent: String(row.region),
      value: Number(row.revenue)
    }));
    const { nodes } = packNested(groups, 600, 400, 4);
    const parents = nodes.filter((node) => node.level === 'parent');
    expect(parents).toHaveLength(4);
    for (const node of nodes) {
      expect(node.x - node.r).toBeGreaterThanOrEqual(-1e-6);
      expect(node.x + node.r).toBeLessThanOrEqual(600 + 1e-6);
      expect(node.y - node.r).toBeGreaterThanOrEqual(-1e-6);
      expect(node.y + node.r).toBeLessThanOrEqual(400 + 1e-6);
      if (node.level === 'leaf') {
        const parent = parents.find((item) => item.name === node.parent) as (typeof parents)[number];
        expect(Math.hypot(node.x - parent.x, node.y - parent.y) + node.r).toBeLessThanOrEqual(parent.r + 1e-6);
      }
    }
    for (let a = 0; a < parents.length; a += 1) {
      for (let b = a + 1; b < parents.length; b += 1) {
        const gap = Math.hypot(parents[a].x - parents[b].x, parents[a].y - parents[b].y);
        expect(gap).toBeGreaterThan(parents[a].r + parents[b].r);
      }
    }
  });

  it('leaves out groups at or below zero', () => {
    const rows = [...STORES, { city: 'Closed', region: 'East', revenue: -5 }];
    const built = circlePackOption(context('circle_pack', rows, { x: 'city', series: 'region', y: ['revenue'] }));
    expect(built.note).toMatch(/1 group/);
    const none = circlePackOption(context('circle_pack', [{ city: 'A', revenue: 0 }], { x: 'city', y: ['revenue'] }));
    expect(none.message?.title).toMatch(/above zero/);
  });
});

describe('3D pie and bars', () => {
  it('splits an arc into the parts on the near half of the disc', () => {
    expect(nearArcs(0, Math.PI)).toEqual([[0, Math.PI]]);
    expect(nearArcs(Math.PI, 2 * Math.PI)).toEqual([]);
    const parts = nearArcs(-Math.PI / 2, Math.PI / 2);
    expect(parts).toEqual([[0, Math.PI / 2]]);
  });

  it('draws one top per slice, in the legend, and says what it adds together', () => {
    const config = { x: 'region', pieHierarchy: 'city', y: ['revenue'] };
    const built = pie3dOption(context('pie_3d', STORES, config));
    const tops = seriesOf(built.option).filter((series) => String(series.id).startsWith('pie3d-top-'));
    expect(tops.map((series) => series.name)).toEqual(['South', 'North', 'West', 'East']);
    expect(built.note).toMatch(/city is added into it/);
    const empty = pie3dOption(context('pie_3d', [{ region: 'A', revenue: -3 }], { x: 'region', y: ['revenue'] }));
    expect(empty.option).toBeNull();
  });

  it('draws a box per value and refuses a crowd of categories', () => {
    const rows: Row[] = [
      { region: 'North', format: 'Mall', revenue: 30 },
      { region: 'North', format: 'Express', revenue: 10 },
      { region: 'South', format: 'Mall', revenue: 20 }
    ];
    const built = bar3dOption(context('bar_3d', rows, { x: 'region', series: 'format', y: ['revenue'] }));
    const boxes = seriesOf(built.option).find((series) => series.id === 'bar3d');
    // South has no Express row, so no box stands there.
    expect(boxes?.data.length).toBe(3);
    const crowd = Array.from({ length: MAX_BOX_CATEGORIES + 1 }, (_, i) => ({ region: `R${i}`, revenue: i + 1 }));
    expect(bar3dOption(context('bar_3d', crowd, { x: 'region', y: ['revenue'] })).message?.title).toBeTruthy();
  });
});

describe('point maps', () => {
  it('places only real coordinates and frames them with a margin', () => {
    expect(placeOf(19.07, 72.88)).toEqual([72.88, 19.07]);
    expect(placeOf('120.5', 10)).toBeNull();
    expect(placeOf('', 10)).toBeNull();
    const [[west, north], [east, south]] = viewOf([
      [72, 19],
      [77, 28]
    ]);
    expect(west).toBeLessThan(72);
    expect(east).toBeGreaterThan(77);
    expect(east - west).toBeGreaterThanOrEqual(10);
    expect(north - south).toBeGreaterThanOrEqual(8);
  });

  it('notes the rows it cannot place, and hints when latitude and longitude look swapped', () => {
    const rows = [...STORES, { city: 'Blank', region: 'West', latitude: null, longitude: null, revenue: 1 }];
    const config = { x: 'latitude', series: 'longitude', y: ['revenue'], geoBubbleLabelColumn: 'city' };
    const built = geoBubbleOption(context('geo_bubble', rows, config));
    expect(built.note).toMatch(/1 row isn't on the map/);
    expect(seriesOf(built.option)[0].data).toHaveLength(12);
    // 120 is no latitude, but read the other way round the row fits.
    const far = [{ latitude: 120, longitude: 20 }];
    const message = geoBubbleOption(context('geo_bubble', far, { x: 'latitude', series: 'longitude' }));
    expect(message.message?.lines?.join(' ')).toMatch(/wrong way round/);
  });

  it('builds a heat layer scaled to the busy cells, with hover cells', () => {
    const rows = Array.from({ length: 60 }, (_, i) => ({ lat: 19 + (i % 3) * 0.01, lon: 72.8 + (i % 2) * 0.01 }));
    const built = geoDensityOption(context('geo_density', rows, { x: 'lat', series: 'lon' }));
    const [heat, hover] = seriesOf(built.option);
    expect(heat.type).toBe('heatmap');
    expect(hover.id).toBe('density-hover');
    // Sixty stacked points must not each glow full on their own.
    expect((built.option as Loose).visualMap.max).toBeGreaterThan(1);
  });

  it('combines flows with the same ends and keeps the largest', () => {
    const rows: Row[] = [
      { a: 19, b: 72, c: 28, d: 77, v: 5 },
      { a: 19, b: 72, c: 28, d: 77, v: 7 },
      { a: 13, b: 80, c: 28, d: 77, v: -1 },
      { a: 'x', b: 72, c: 28, d: 77, v: 1 }
    ];
    const result = combineFlows(rows, { fromLat: 'a', fromLon: 'b', toLat: 'c', toLon: 'd', value: 'v' });
    expect(result.flows).toEqual([{ from: [72, 19], to: [77, 28], value: 12, rows: 2 }]);
    expect(result.negatives).toBe(1);
    expect(result.missing).toBe(1);
    const config = { x: 'a', series: 'b', geoFlowToLatColumn: 'c', geoFlowToLonColumn: 'd', y: ['v'], geoFlowMax: 1 };
    const built = geoFlowOption(context('geo_flow', rows, config));
    expect(seriesOf(built.option).find((series) => series.id === 'flows')?.data).toHaveLength(1);
  });
});

describe('pivot cube', () => {
  const reply = {
    columns: ['region', 'format', 'revenue', 'profit'],
    rows: [
      { region: 'North', format: 'Mall', revenue: 30, profit: 6 },
      { region: 'North', format: 'Express', revenue: 10, profit: 1 },
      { region: 'South', format: 'Mall', revenue: 20, profit: 4 }
    ]
  };
  const config = { pivotRows: ['region'], pivotColumns: ['format'], y: ['revenue', 'profit'] };

  it('makes one face per value, six at most', () => {
    const faces = cubeFaces(reply, config);
    expect(faces.map((face) => face.label)).toEqual(['revenue', 'profit']);
    expect(faces[1].model.measures).toEqual(['profit']);
    const seven = { ...config, y: ['a', 'b', 'c', 'd', 'e', 'f', 'g'] };
    expect(cubeFaces({ ...reply, columns: ['region', 'format', ...seven.y] }, seven)).toHaveLength(6);
  });

  it('turns to another face and filters by a row', () => {
    const onPick = vi.fn();
    render(<PivotCubeView reply={reply} config={config} theme={LIGHT_CHART_THEME} onPick={onPick} />);
    const profit = screen.getByRole('button', { name: 'profit' });
    expect(profit).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(profit);
    expect(profit).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'North' }));
    expect(onPick).toHaveBeenCalledWith(expect.objectContaining({ name: 'North' }));
  });
});
