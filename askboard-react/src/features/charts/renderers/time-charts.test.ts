/**
 * The time builders added after Batch A (Slope, Bump, Stream, Control chart, Calendar heatmap, Cohort
 * retention) and the helpers they share in series-grid.ts: what each draws from a reply, and what it says
 * instead when the data can't be drawn.
 */
import { describe, expect, it } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import type { IRenderContext, Row } from './option-kit';
import { controlBreaks, controlLimits, controlOption, controlRulesOf } from './options-control';
import {
  bumpOption,
  bumpRanks,
  slopeEmphasis,
  slopeOption,
  streamBaseline,
  streamOption,
  streamOrder
} from './options-evolution';
import { calendarHeatmapOption, calendarYears, cohortOption, cohortTable, weeksSpanned } from './options-heat';
import {
  inkOn,
  mixColor,
  niceCeil,
  niceStep,
  quantile,
  seriesGrid,
  sequentialRamp,
  shortFormatter
} from './series-grid';

function context(
  chartType: string,
  rows: Row[],
  config: Record<string, unknown>,
  extra: Partial<IRenderContext> = {}
): IRenderContext {
  return { chartType, rows, columns: Object.keys(rows[0] ?? {}), config, theme: LIGHT_CHART_THEME, ...extra };
}

/** ECharts option trees are read deep in these checks, so their nodes stay untyped. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- test-only reads into option trees
type Loose = any;

function optionOf(built: { option: unknown }): Record<string, Loose> {
  return built.option as Record<string, Loose>;
}

function seriesOf(built: { option: unknown }): Record<string, Loose>[] {
  return optionOf(built).series as Record<string, Loose>[];
}

// Revenue by region for three years; the rows arrive newest first, as a sort by date descending would send them.
const YEARS: Row[] = [
  { order_date: '2026-01-01', region: 'North', revenue: 900 },
  { order_date: '2026-01-01', region: 'South', revenue: 300 },
  { order_date: '2026-01-01', region: 'East', revenue: 650 },
  { order_date: '2025-01-01', region: 'North', revenue: 700 },
  { order_date: '2025-01-01', region: 'South', revenue: 450 },
  { order_date: '2025-01-01', region: 'East', revenue: 500 },
  { order_date: '2024-01-01', region: 'North', revenue: 500 },
  { order_date: '2024-01-01', region: 'South', revenue: 600 },
  { order_date: '2024-01-01', region: 'East', revenue: 400 }
];
const BY_YEAR = { x: 'order_date', y: ['revenue'], series: 'region', timeGrains: { order_date: 'year' } };

describe('shared helpers', () => {
  it('rounds axis ends up to close round numbers', () => {
    expect(niceCeil(3140)).toBe(3500);
    expect(niceCeil(15_400_000)).toBe(16_000_000);
    expect(niceCeil(0.82)).toBeCloseTo(0.9);
    expect(niceCeil(0)).toBe(1);
    expect(niceStep(2_640_000)).toBe(5_000_000);
    expect(niceStep(2.2)).toBe(2.5);
    expect(niceStep(1)).toBe(1);
  });

  it('mixes theme colours and picks the text that reads on a fill', () => {
    expect(mixColor('#000000', '#ffffff', 0.5)).toBe('#808080');
    expect(mixColor('#003edd', '#ffffff', 0)).toBe('#003edd');
    expect(inkOn('#003edd')).toBe('#ffffff');
    expect(inkOn('#ffffff')).toBe(LIGHT_CHART_THEME.ink);
    const ramp = sequentialRamp(LIGHT_CHART_THEME);
    expect(ramp).toHaveLength(4);
    expect(ramp[ramp.length - 1]).toBe(LIGHT_CHART_THEME.series[0]);
  });

  it('interpolates quantiles of sorted numbers', () => {
    expect(quantile([1, 2, 3, 4], 0.5)).toBe(2.5);
    expect(quantile([5], 0.9)).toBe(5);
    expect(quantile([], 0.5)).toBe(0);
  });

  it('writes on-chart numbers compactly unless a format was chosen', () => {
    expect(shortFormatter(context('slope', YEARS, {}), 'revenue')(7_481_193)).toBe('7.5M');
    expect(shortFormatter(context('slope', YEARS, { yFormat: 'number' }), 'revenue')(7_481_193)).toBe('7,481,193');
  });

  it('puts dates in date order and keeps the largest series when asked', () => {
    const grid = seriesGrid(context('slope', YEARS, BY_YEAR), { max: 2, keep: 'largest' });
    expect(grid?.labels).toEqual(['2024', '2025', '2026']);
    expect(grid?.series.map((item) => item.name)).toEqual(['East', 'North']);
    expect(grid?.dropped).toBe(1);
    expect(grid?.series.find((item) => item.name === 'North')?.values).toEqual([500, 700, 900]);
  });
});

describe('slope', () => {
  it('draws each item from the first period to the last and says the middle is left out', () => {
    const built = slopeOption(context('slope', YEARS, BY_YEAR, { size: { width: 800, height: 400 } }));
    expect(optionOf(built).xAxis.data).toEqual(['2024', '2026']);
    const north = seriesOf(built).find((item) => item.name === 'North');
    expect(north?.data.map((point: Loose) => point.value)).toEqual([500, 900]);
    expect(north?.data[1].label.formatter).toBe('900  North');
    expect(built.note).toContain('1 period between');
  });

  it('shows shares of each period on the share scale', () => {
    const built = slopeOption(
      context('slope', YEARS, { ...BY_YEAR, slopeScale: 'share' }, { size: { width: 800, height: 400 } })
    );
    const south = seriesOf(built).find((item) => item.name === 'South');
    expect(south?.data[0].value).toBeCloseTo(600 / 1500);
    expect(south?.data[1].value).toBeCloseTo(300 / 1850);
  });

  it('refuses a single period', () => {
    const built = slopeOption(context('slope', YEARS.slice(0, 3), BY_YEAR, { size: { width: 800, height: 400 } }));
    expect(built.option).toBeNull();
    expect(built.message?.title).toBe('A slope chart compares two periods.');
  });

  it('picks out the lines that rose, fell or moved most', () => {
    const lines = [
      { shownFrom: 1, shownTo: 5 },
      { shownFrom: 5, shownTo: 4 },
      { shownFrom: 2, shownTo: 2.5 },
      { shownFrom: 9, shownTo: 1 }
    ];
    expect(slopeEmphasis(lines, 'none')).toBeNull();
    expect([...(slopeEmphasis(lines, 'up') ?? [])]).toEqual([0, 2]);
    expect([...(slopeEmphasis(lines, 'down') ?? [])]).toEqual([1, 3]);
    expect([...(slopeEmphasis(lines, 'biggest') ?? [])].sort()).toEqual([0, 1, 3]);
  });
});

describe('bump', () => {
  it('ranks series at every point, highest first, with ties in series order', () => {
    const ranks = bumpRanks([{ values: [5, 1, null] }, { values: [3, 4, 2] }, { values: [5, 2, 1] }], 3);
    expect(ranks).toEqual([
      [1, 3, null],
      [3, 1, 1],
      [2, 2, 2]
    ]);
    expect(bumpRanks([{ values: [5] }, { values: [3] }], 1, false)).toEqual([[2], [1]]);
  });

  it('draws ranks on an inverted axis with names at the line ends', () => {
    const built = bumpOption(context('bump', YEARS, BY_YEAR, { size: { width: 800, height: 400 } }));
    const option = optionOf(built);
    expect(option.yAxis.inverse).toBe(true);
    expect(option.yAxis.max).toBe(3);
    const south = seriesOf(built).find((item) => item.name === 'South');
    expect(south?.data).toEqual([1, 3, 3]);
    expect(south?.endLabel.show).toBe(true);
  });

  it('keeps the top N by their latest rank and says so', () => {
    const built = bumpOption(
      context('bump', YEARS, { ...BY_YEAR, bumpTopN: 2 }, { size: { width: 800, height: 400 } })
    );
    expect(seriesOf(built).map((item) => item.name)).toEqual(['East', 'North']);
    expect(built.note).toContain('top 2 of 3');
  });

  it('needs two series', () => {
    const built = bumpOption(
      context('bump', YEARS, { x: 'order_date', y: ['revenue'] }, { size: { width: 800, height: 400 } })
    );
    expect(built.message?.title).toBe('A bump chart ranks two or more series.');
  });
});

describe('stream', () => {
  it('works out the baselines', () => {
    const layers = [
      [2, 2, 2],
      [4, 4, 4]
    ];
    expect(streamBaseline(layers, 'silhouette')).toEqual([-3, -3, -3]);
    expect(streamBaseline(layers, 'zero')).toEqual([0, 0, 0]);
    // Flat layers have nothing to wiggle: the stream sits centred on zero.
    expect(streamBaseline(layers, 'wiggle')).toEqual([-3, -3, -3]);
  });

  it('orders layers by size or from the inside out', () => {
    const layers = [
      [1, 1, 9],
      [9, 1, 1],
      [1, 9, 1],
      [2, 2, 2]
    ];
    expect(streamOrder(layers, 'descending')).toEqual([0, 1, 2, 3]);
    expect(streamOrder(layers, 'none')).toEqual([0, 1, 2, 3]);
    const inside = streamOrder(layers, 'inside-out');
    expect(new Set(inside)).toEqual(new Set([0, 1, 2, 3]));
    // The earliest peak sits nearest the middle, the latest towards an edge.
    expect(Math.abs(inside.indexOf(1) - 1.5)).toBeLessThan(Math.abs(inside.indexOf(0) - 1.5));
  });

  it('stacks the layers on a hidden base series', () => {
    const built = streamOption(context('stream', YEARS, BY_YEAR));
    const series = seriesOf(built);
    expect(series[0].id).toBe('stream-base');
    expect(series.filter((item) => item.id !== 'stream-base')).toHaveLength(3);
    expect(series.every((item) => item.stack === series[0].stack)).toBe(true);
  });

  it('refuses negative values and a single point', () => {
    const negative = YEARS.map((row, i) => (i === 0 ? { ...row, revenue: -5 } : row));
    expect(streamOption(context('stream', negative, BY_YEAR)).message?.title).toBe(
      "A stream chart can't show negative values."
    );
    expect(streamOption(context('stream', YEARS.slice(0, 3), BY_YEAR)).message?.title).toBe(
      'A stream needs at least two points in time.'
    );
  });
});

describe('control chart', () => {
  it('takes sigma from the moving range or the standard deviation', () => {
    const limits = controlLimits([10, 12, 11, 13], 'moving-range', 3);
    expect(limits.mean).toBe(11.5);
    expect(limits.sigma).toBeCloseTo(5 / 3 / 1.128);
    expect(limits.upper).toBeCloseTo(11.5 + 3 * limits.sigma);
    const sd = controlLimits([2, 4, 4, 4, 5, 5, 7, 9], 'standard-deviation', 2);
    expect(sd.sigma).toBeCloseTo(2.138, 3);
  });

  it('flags the Western Electric rule breaks', () => {
    const values = [10, 10, 10, 10, 10, 10, 10, 10, 10, 30];
    const limits = { mean: 10, sigma: 2, upper: 16, lower: 4 };
    const breaks = controlBreaks(values, limits, [1, 2, 3, 4]);
    expect(breaks[9]).toContain(1);
    const run = [11, 11, 11, 11, 11, 11, 11, 11, 9];
    expect(
      controlBreaks(run, limits, [4])
        .slice(0, 8)
        .every((list) => list.includes(4))
    ).toBe(true);
    expect(controlBreaks(run, limits, [4])[8]).toEqual([]);
    expect(controlBreaks(values, limits, [])).toEqual(values.map(() => []));
  });

  it('reads the rules turned on', () => {
    expect(controlRulesOf({})).toEqual([1, 2, 3, 4]);
    expect(controlRulesOf({ controlRules: [2] })).toEqual([2]);
    expect(controlRulesOf({ controlRules: '1, 3' })).toEqual([1, 3]);
  });

  const DAYS: Row[] = Array.from({ length: 30 }, (_, i) => ({
    order_date: `2026-03-${String(i + 1).padStart(2, '0')}`,
    revenue: i === 20 ? 400 : 100 + (i % 3)
  }));

  it('draws the mean and limits, and marks the point beyond them', () => {
    const built = controlOption(
      context('control', DAYS, { x: 'order_date', y: ['revenue'] }, { size: { width: 900, height: 420 } })
    );
    const series = seriesOf(built);
    const names = series[0].markLine.data.map((line: Loose) => line.label.formatter);
    expect(names[0]).toMatch(/^Mean /);
    expect(names[1]).toMatch(/^UCL /);
    expect(names[2]).toMatch(/^LCL /);
    const beyond = series.find((item) => item.id === 'control-beyond');
    expect(beyond?.data.map((point: Loose) => point.value[0])).toEqual([20]);
    expect(beyond?.itemStyle.color).toBe(LIGHT_CHART_THEME.bad);
  });

  it('adds SERIES values together and needs three points', () => {
    const split = DAYS.flatMap((row) => [
      { ...row, region: 'A', revenue: (row.revenue as number) / 2 },
      { ...row, region: 'B', revenue: (row.revenue as number) / 2 }
    ]);
    const built = controlOption(
      context(
        'control',
        split,
        { x: 'order_date', y: ['revenue'], series: 'region' },
        { size: { width: 900, height: 420 } }
      )
    );
    expect(seriesOf(built)[0].data[20]).toBe(400);
    expect(built.note).toContain('added together');
    const short = controlOption(
      context('control', DAYS.slice(0, 2), { x: 'order_date', y: ['revenue'] }, { size: { width: 900, height: 420 } })
    );
    expect(short.message?.title).toBe('A control chart needs at least three points.');
  });
});

describe('calendar heatmap', () => {
  it('counts the weeks a range spans and lays out one block per year', () => {
    // 1 January 2026 is a Thursday: three days of its Monday week come before it.
    expect(weeksSpanned('2026-01-01', '2026-01-31', 1)).toBe(5);
    expect(calendarYears(['2026-03-04', '2026-05-20'], 1)).toEqual([
      { year: 2026, range: ['2026-03-01', '2026-05-31'], weeks: 14 }
    ]);
    const two = calendarYears(['2025-12-30', '2026-01-02'], 1);
    expect(two.map((year) => year.range)).toEqual([
      ['2025-01-01', '2025-12-31'],
      ['2026-01-01', '2026-12-31']
    ]);
  });

  const DAYS: Row[] = Array.from({ length: 90 }, (_, i) => {
    const day = new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10);
    return { order_date: day, revenue: i === 40 ? 10_000 : 100 + (i % 7) * 10 };
  });

  it('shades days on one ramp and tops the scale out below a record day', () => {
    const built = calendarHeatmapOption(
      context('calendar_heatmap', DAYS, { x: 'order_date', y: ['revenue'] }, { size: { width: 900, height: 320 } })
    );
    const option = optionOf(built);
    expect(option.calendar).toHaveLength(1);
    expect(option.visualMap.text[0]).toMatch(/and above$/);
    const record = option.series[0].data.find((item: Loose) => item.value[0] === '2026-02-10');
    expect(record.value[1]).toBe(option.visualMap.max);
    expect(record.value[2]).toBe(10_000);
  });

  it('gives up the month names and the key in a small tile', () => {
    const built = calendarHeatmapOption(
      context('calendar_heatmap', DAYS, { x: 'order_date', y: ['revenue'] }, { size: { width: 220, height: 90 } })
    );
    const option = optionOf(built);
    expect(option.calendar[0].monthLabel.show).toBe(false);
    expect(option.visualMap.show).toBe(false);
  });

  it("says when the date field doesn't hold dates", () => {
    const built = calendarHeatmapOption(
      context(
        'calendar_heatmap',
        [{ order_date: 'North', revenue: 4 }],
        { x: 'order_date', y: ['revenue'] },
        { size: { width: 900, height: 320 } }
      )
    );
    expect(built.message?.title).toBe("order_date doesn't hold dates.");
  });
});

describe('cohort retention', () => {
  const COHORTS: Row[] = [
    { cohort: '2026-01-01', months: 0, customers: 200 },
    { cohort: '2026-01-01', months: 1, customers: 90 },
    { cohort: '2026-01-01', months: 2, customers: 60 },
    { cohort: '2026-02-01', months: 0, customers: 100 },
    { cohort: '2026-02-01', months: 1, customers: 50 }
  ];
  const CONFIG = { x: 'cohort', series: 'months', y: ['customers'], timeGrains: { cohort: 'month' } };

  it('reads the reply as a cohort table', () => {
    const table = cohortTable(COHORTS, 'cohort', 'months', 'customers', 'month');
    expect(table.cohorts).toHaveLength(2);
    expect(table.periods).toEqual([0, 1, 2]);
    expect(table.cells.get(0)?.get(2)).toBe(60);
  });

  it('shades shares of the first period, with cohort sizes and a weighted average row', () => {
    const built = cohortOption(context('cohort', COHORTS, CONFIG, { size: { width: 900, height: 420 } }));
    const option = optionOf(built);
    expect(option.yAxis.data[2]).toBe('Weighted average');
    const cells = option.series[0].data.map((item: Loose) => item.cell);
    expect(cells.find((cell: Loose) => cell.row === 0 && cell.column === 0).size).toBe(true);
    expect(cells.find((cell: Loose) => cell.row === 0 && cell.column === 1).shown).toBeCloseTo(0.45);
    // Period 1 on average: (90 + 50) of (200 + 100) who started.
    expect(cells.find((cell: Loose) => cell.row === 2 && cell.column === 1).shown).toBeCloseTo(140 / 300);
    expect(option.series[0].type).toBe('custom');
  });

  it('shows values when some are negative', () => {
    const built = cohortOption(
      context('cohort', [...COHORTS, { cohort: '2026-02-01', months: 2, customers: -5 }], CONFIG, {
        size: { width: 900, height: 420 }
      })
    );
    expect(built.note).toContain('values rather than shares');
    expect(optionOf(built).yAxis.data[2]).toBe('Average');
  });

  it("says when PERIODS SINCE isn't a number", () => {
    const built = cohortOption(
      context('cohort', [{ cohort: 'Jan', months: 'first', customers: 4 }], CONFIG, {
        size: { width: 900, height: 420 }
      })
    );
    expect(built.message?.title).toBe("months doesn't hold numbers.");
  });
});
