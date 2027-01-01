/**
 * What the renderers know about the 35 chart types without asking the server: each type's name (plan 04,
 * section 3.2), which ones this build draws (Batch A), and the slot layout of the drawn ones.
 *
 * The slot layout mirrors the server's registry (`app/charts/registry.py`) so a renderer can tell which
 * reply column came from which slot: the reply names its columns after the slots, not after their roles.
 */

export const TYPE_NAMES: Record<string, string> = {
  line: 'Line',
  slope: 'Slope',
  bump: 'Bump',
  stream: 'Stream',
  control: 'Control chart',
  calendar_heatmap: 'Calendar heatmap',
  cohort: 'Cohort retention',
  ridgeline: 'Ridgeline',
  beeswarm: 'Beeswarm',
  scatter: 'Scatter',
  bubble: 'Bubble',
  hexbin: 'Hexbin',
  parallel: 'Parallel coordinates',
  funnel: 'Funnel',
  chord: 'Chord',
  big_number: 'Big Number',
  gauge: 'Gauge',
  bullet: 'Bullet',
  geo: 'Filled map',
  geo_bubble: 'Bubble map',
  geo_density: 'Density map',
  geo_flow: 'Flow map',
  pie: 'Pie',
  pie_3d: 'Pie (3D)',
  waterfall: 'Waterfall',
  waffle: 'Waffle',
  circle_pack: 'Circle packing',
  marimekko: 'Marimekko',
  bar: 'Bar',
  bar_3d: 'Bar (3D)',
  dot_plot: 'Dot plot',
  tornado: 'Tornado',
  table: 'Table',
  pivot: 'Pivot',
  pivot_3d: 'Pivot cube'
};

/**
 * The types the renderers draw: all 35. A type the server knows but this set doesn't (a newer server)
 * shows its data as a table with a note, rather than nothing.
 */
export const BATCH_A = new Set([
  'bar',
  'line',
  'pie',
  'big_number',
  'table',
  'pivot',
  'scatter',
  'bubble',
  'geo',
  'funnel',
  'gauge',
  'waterfall',
  'slope',
  'bump',
  'stream',
  'control',
  'calendar_heatmap',
  'cohort',
  'ridgeline',
  'waffle',
  'tornado',
  'dot_plot',
  'bullet',
  'marimekko',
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
]);

export function typeName(chartType: string): string {
  return TYPE_NAMES[chartType] ?? chartType;
}

/** One DATA slot: its config key, whether it groups or measures, and `max` for a freshness column. */
export interface ISlotSpec {
  key: string;
  kind: 'dimension' | 'metric';
  role?: 'max';
  /** Table only: the query mode that shows the slot. */
  mode?: 'aggregate' | 'raw';
}

const dim = (key: string, mode?: 'aggregate' | 'raw'): ISlotSpec => ({ key, kind: 'dimension', mode });
const metric = (key: string, mode?: 'aggregate' | 'raw'): ISlotSpec => ({ key, kind: 'metric', mode });

/** The slots of each drawn type, in the registry's order (the order the reply's columns follow). */
export const SLOTS: Record<string, ISlotSpec[]> = {
  bar: [dim('x'), metric('y'), dim('series')],
  line: [dim('x'), metric('y'), dim('series')],
  pie: [dim('x'), dim('pieHierarchy'), dim('pieSmallMultiple'), metric('y')],
  big_number: [
    metric('y'),
    dim('x'),
    metric('secondaryMetric'),
    { key: 'freshnessColumn', kind: 'dimension', role: 'max' }
  ],
  table: [dim('dimensions', 'aggregate'), metric('y', 'aggregate'), dim('rawColumns', 'raw')],
  pivot: [dim('pivotRows'), dim('pivotColumns'), metric('y')],
  scatter: [dim('scatterPointColumn'), metric('x'), metric('y'), metric('size'), dim('series')],
  bubble: [dim('scatterPointColumn'), metric('x'), metric('y'), metric('size'), dim('series')],
  geo: [dim('x'), metric('y')],
  funnel: [dim('x'), metric('y')],
  gauge: [metric('y.0'), metric('y.1')],
  waterfall: [dim('x'), metric('y')],
  slope: [dim('x'), metric('y'), dim('series')],
  bump: [dim('x'), metric('y'), dim('series')],
  stream: [dim('x'), metric('y'), dim('series')],
  control: [dim('x'), metric('y'), dim('series')],
  calendar_heatmap: [dim('x'), metric('y')],
  cohort: [dim('x'), dim('series'), metric('y')],
  ridgeline: [dim('x'), metric('y')],
  waffle: [dim('x'), metric('y')],
  tornado: [dim('x'), metric('y')],
  dot_plot: [dim('x'), metric('y'), dim('series')],
  bullet: [dim('x'), metric('y.0'), metric('y.1')],
  marimekko: [dim('x'), dim('series'), metric('y')],
  beeswarm: [dim('x'), metric('y')],
  hexbin: [metric('x'), metric('y'), metric('size'), dim('series')],
  parallel: [dim('x'), metric('y'), dim('series')],
  chord: [dim('x'), dim('series'), metric('y')],
  circle_pack: [dim('x'), dim('series'), metric('y')],
  pie_3d: [dim('x'), dim('pieHierarchy'), dim('pieSmallMultiple'), metric('y')],
  bar_3d: [dim('x'), metric('y'), dim('series')],
  pivot_3d: [dim('pivotRows'), dim('pivotColumns'), metric('y')],
  geo_bubble: [metric('x'), metric('series'), metric('y'), dim('geoBubbleLabelColumn')],
  geo_density: [metric('x'), metric('series'), metric('y')],
  geo_flow: [metric('x'), metric('series'), metric('geoFlowToLatColumn'), metric('geoFlowToLonColumn'), metric('y')]
};
