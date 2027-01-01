/**
 * Every drawn type, fed rows that can't make a chart: it says why in words, and never leaves an empty
 * frame or throws. The rows are the awkward ones a real dataset gives: a value field with no numbers
 * (empty, or text such as "n/a"), every value zero, values below zero, a single row.
 */
import { describe, expect, it } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import { SLOTS } from './chart-types';
import { cannotDraw, drawSafely } from './draw-checks';
import type { IBuilt, IRenderContext, Row } from './option-kit';
import { barOption, funnelOption, lineOption, pieOption } from './options';
import { pie3dOption } from './options-3d';
import { bar3dOption } from './options-bar3d';
import { bulletOption } from './options-bullet';
import { controlOption } from './options-control';
import { beeswarmOption, parallelOption } from './options-distribution';
import { bumpOption, slopeOption, streamOption } from './options-evolution';
import { chordOption, circlePackOption } from './options-flow';
import { gaugeOption } from './options-gauge';
import { calendarHeatmapOption } from './options-heat';
import { hexbinOption } from './options-hexbin';
import { dotPlotOption, tornadoOption } from './options-ranking';
import { ridgelineOption } from './options-ridgeline';
import { scatterOption } from './options-scatter';
import { marimekkoOption, waffleOption } from './options-shares';
import { waterfallOption } from './options-waterfall';

/** The ECharts types, as chart-view.tsx draws them (Cohort needs a periods-since number: its own tests). */
const BUILDERS: Record<string, (ctx: IRenderContext) => IBuilt> = {
  bar: barOption,
  line: lineOption,
  pie: pieOption,
  scatter: scatterOption,
  bubble: scatterOption,
  funnel: funnelOption,
  gauge: gaugeOption,
  waterfall: waterfallOption,
  slope: slopeOption,
  bump: bumpOption,
  stream: streamOption,
  control: controlOption,
  calendar_heatmap: calendarHeatmapOption,
  ridgeline: ridgelineOption,
  waffle: waffleOption,
  tornado: tornadoOption,
  dot_plot: dotPlotOption,
  bullet: bulletOption,
  marimekko: marimekkoOption,
  beeswarm: beeswarmOption,
  hexbin: hexbinOption,
  parallel: parallelOption,
  chord: chordOption,
  circle_pack: circlePackOption,
  pie_3d: pie3dOption,
  bar_3d: bar3dOption
};

const MONTHS = ['2026-01-01', '2026-02-01', '2026-03-01', '2026-04-01', '2026-05-01', '2026-06-01'];
const REGIONS = ['North', 'South', 'East', 'West', 'Central', 'Hills'];

/** A config that fills every slot of the type: dimensions `d_<slot>`, measures `m_<slot>`. */
function setUp(chartType: string): { config: Record<string, unknown>; dims: string[]; measures: string[] } {
  const config: Record<string, unknown> = {};
  const dims: string[] = [];
  const measures: string[] = [];
  for (const slot of SLOTS[chartType] ?? []) {
    if (['pieHierarchy', 'pieSmallMultiple', 'scatterPointColumn'].includes(slot.key)) continue;
    if (slot.key === 'y.0' || slot.key === 'y.1') {
      const name = `m_${slot.key.replace('.', '')}`;
      config.y = [...((config.y as string[] | undefined) ?? []), name];
      measures.push(name);
    } else if (slot.kind === 'dimension') {
      config[slot.key] = `d_${slot.key}`;
      dims.push(`d_${slot.key}`);
    } else {
      const names = slot.key === 'y' && chartType === 'parallel' ? ['m_y', 'm_y2'] : [`m_${slot.key}`];
      config[slot.key] = slot.key === 'y' ? names : names[0];
      measures.push(...names);
    }
  }
  return { config, dims, measures };
}

/** Twelve rows: X a month, the series two names, every measure from `value(i)`. */
function contextFor(chartType: string, value: (i: number) => unknown, count = 12): IRenderContext {
  const { config, dims, measures } = setUp(chartType);
  const rows: Row[] = Array.from({ length: count }, (_, i) => {
    const row: Row = {};
    for (const dim of dims) row[dim] = dim === 'd_x' ? MONTHS[i % 6] : REGIONS[i % 2];
    for (const measure of measures) row[measure] = value(i);
    return row;
  });
  return {
    chartType,
    rows,
    columns: [...dims, ...measures],
    config,
    theme: LIGHT_CHART_THEME,
    size: { width: 800, height: 500 },
    px: (pixels) => pixels
  };
}

describe('a chart that the rows cannot make', () => {
  it.each(Object.keys(BUILDERS))('%s says so when its values hold no numbers', (chartType) => {
    for (const value of [null, 'n/a']) {
      const built = drawSafely(
        BUILDERS[chartType],
        contextFor(chartType, () => value)
      );
      expect(built.option, `${chartType} with ${String(value)}`).toBeNull();
      expect(built.message?.title).toBeTruthy();
    }
  });

  it.each(['bar', 'funnel', 'waterfall', 'tornado', 'stream'])('%s says so when every value is zero', (chartType) => {
    const built = drawSafely(
      BUILDERS[chartType],
      contextFor(chartType, () => 0)
    );
    expect(built.option).toBeNull();
    expect(built.message?.title).toBe('Every value is zero.');
  });

  it.each(Object.keys(BUILDERS))('%s never throws on zeros, negatives or one row', (chartType) => {
    for (const [value, count] of [
      [() => 0, 12],
      [(i: number) => -5 - i, 12],
      [() => 42, 1]
    ] as const) {
      const built = drawSafely(BUILDERS[chartType], contextFor(chartType, value, count));
      expect(built.option !== null || Boolean(built.message?.title)).toBe(true);
    }
  });

  it('names the empty field, and both axes of a point chart need numbers', () => {
    const ctx = contextFor('bar', () => null);
    expect(cannotDraw({ ...ctx, labels: { m_y: 'Revenue' } })).toEqual({
      title: 'There are no numbers to draw.',
      lines: [
        'Revenue has no numbers in the rows these filters return.',
        'Choose another value field, or change the filters.'
      ]
    });
    const scatter = contextFor('scatter', (i) => i + 1);
    const rows = scatter.rows.map((row) => ({ ...row, m_x: null }));
    expect(cannotDraw({ ...scatter, rows })?.lines?.[0]).toBe('m_x has no numbers in the rows these filters return.');
  });

  it('refuses a funnel stage below zero', () => {
    const built = drawSafely(
      funnelOption,
      contextFor('funnel', (i) => (i === 3 ? -4 : 10 + i))
    );
    expect(built.message?.title).toBe("A funnel can't show negative values.");
  });

  it('shows a message, not a blank box, when a builder throws or answers with nothing', () => {
    const ctx = contextFor('bar', (i) => i + 1);
    const failing = drawSafely(() => {
      throw new Error('boom');
    }, ctx);
    expect(failing.message?.title).toBe("This chart can't be drawn from this data.");
    expect(drawSafely(() => ({ option: null }), ctx).message?.title).toBe("This chart can't be drawn from this data.");
  });

  it.each(Object.keys(BUILDERS).filter((type) => type !== 'slope'))('%s still draws ordinary rows', (chartType) => {
    const built = drawSafely(
      BUILDERS[chartType],
      contextFor(chartType, (i) => 10 + i * 3)
    );
    expect(built.message ?? null).toBeNull();
    expect(built.option).not.toBeNull();
  });
});
