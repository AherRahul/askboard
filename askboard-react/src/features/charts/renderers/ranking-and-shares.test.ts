/**
 * The category builders added after Batch A (Ridgeline, Waffle, Marimekko, Tornado, Dot plot, Bullet):
 * what each draws from a reply, and what it says instead when the data can't be drawn.
 */
import { describe, expect, it } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import type { IRenderContext, Row } from './option-kit';
import { bulletOption, bulletRanges } from './options-bullet';
import { dotPlotOption, tornadoOption, tornadoRows } from './options-ranking';
import { bandwidthOf, density, ridgelineOption, ridgesOf, RIDGELINE_MAX } from './options-ridgeline';
import { marimekkoOption, mekkoOf, waffleCounts, waffleOption } from './options-shares';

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

const REGIONS: Row[] = [
  { region: 'North', revenue: 500, last_year: 420, target: 520 },
  { region: 'South', revenue: 300, last_year: 340, target: 280 },
  { region: 'East', revenue: 150, last_year: 100, target: 200 },
  { region: 'West', revenue: 50, last_year: 90, target: null }
];

describe('ridgeline', () => {
  const ORDERS: Row[] = [
    ...[10, 12, 14, 15, 16, 18, 20].map((value) => ({ region: 'North', order_value: value })),
    ...[30, 32, 35, 36, 38, 41, 44].map((value) => ({ region: 'South', order_value: value })),
    { region: 'South', order_value: 'n/a' }
  ];

  it('smooths each group with a density that adds up to one', () => {
    const values = [10, 12, 14, 15, 16, 18, 20];
    const width = bandwidthOf(values, 10);
    expect(width).toBeGreaterThan(0);
    const at = Array.from({ length: 801 }, (_, i) => -40 + i * 0.125);
    const area = density(values, at, width).reduce((sum, value) => sum + value * 0.125, 0);
    expect(area).toBeCloseTo(1, 2);
    // Mirrored at a floor of zero, the mass that would fall below it folds back above.
    const near = [1, 2, 3];
    const above = at.filter((x) => x >= 0);
    const folded = density(near, above, bandwidthOf(near, 2), 0).reduce((sum, value) => sum + value * 0.125, 0);
    expect(folded).toBeCloseTo(1, 1);
  });

  it('groups the values and counts the ones that are not numbers', () => {
    const { ridges, skipped } = ridgesOf(ORDERS, 'region', 'order_value');
    expect(ridges.map((ridge) => ridge.name)).toEqual(['North', 'South']);
    expect(ridges[0].median).toBe(15);
    expect(skipped).toBe(1);
  });

  it('stacks one ridge per category, highest median first, on a shared axis that stays above zero', () => {
    const built = ridgelineOption(context('ridgeline', ORDERS, { x: 'region', y: ['order_value'] }));
    const option = optionOf(built);
    expect(option.series[0].data.map((item: Loose) => item.name)).toEqual(['South', 'North']);
    expect(option.yAxis.axisLabel.formatter(1)).toBe('South');
    expect(option.series[0].data[0].value[0]).toBeGreaterThanOrEqual(0);
    expect(built.note).toBe('1 row without a number is left out.');
  });

  it('refuses too many categories', () => {
    const rows = Array.from({ length: RIDGELINE_MAX + 1 }, (_, i) => ({ region: `R${i}`, order_value: i }));
    expect(ridgelineOption(context('ridgeline', rows, { x: 'region', y: ['order_value'] })).message?.title).toBe(
      'There are too many categories for a ridgeline.'
    );
  });
});

describe('waffle', () => {
  it('shares out the squares by largest remainder so they fill the grid', () => {
    expect(waffleCounts([1, 1, 1], 100)).toEqual([34, 33, 33]);
    expect(waffleCounts([500, 300, 150, 50], 100)).toEqual([50, 30, 15, 5]);
    expect(waffleCounts([0, 0], 100)).toEqual([0, 0]);
  });

  it('draws a series of squares per category with the shares in the legend', () => {
    const built = waffleOption(
      context('waffle', REGIONS, { x: 'region', y: ['revenue'] }, { size: { width: 800, height: 420 } })
    );
    const series = seriesOf(built);
    expect(series.map((item) => item.data.length)).toEqual([50, 30, 15, 5]);
    expect(optionOf(built).legend.formatter('North')).toBe('North  50%');
    expect(optionOf(built).graphic[0].style.text).toBe('Each square is 1% of the total, about 10');
  });

  it('leaves the caption out of a small tile', () => {
    const built = waffleOption(
      context('waffle', REGIONS, { x: 'region', y: ['revenue'] }, { size: { width: 260, height: 160 } })
    );
    expect(optionOf(built).graphic).toEqual([]);
  });

  it('refuses negative values', () => {
    const rows = [...REGIONS, { region: 'Central', revenue: -10 }];
    expect(
      waffleOption(context('waffle', rows, { x: 'region', y: ['revenue'] }, { size: { width: 800, height: 420 } }))
        .message?.title
    ).toBe("A waffle can't show negative values.");
  });
});

describe('marimekko', () => {
  const MIX: Row[] = [
    { region: 'North', product: 'Phones', revenue: 60 },
    { region: 'North', product: 'Laptops', revenue: 40 },
    { region: 'South', product: 'Phones', revenue: 10 },
    { region: 'South', product: 'Laptops', revenue: 90 },
    { region: 'East', product: 'Phones', revenue: 50 }
  ];

  it('makes each column as wide as its share of the total', () => {
    const built = mekkoOf(MIX, 'region', 'product', 'revenue');
    if ('negative' in built) throw new Error('expected a table');
    expect(built.columns.map((column) => [column.name, column.share])).toEqual([
      ['North', 0.4],
      ['South', 0.4],
      ['East', 0.2]
    ]);
    expect(built.columns[2].start).toBeCloseTo(0.8);
    expect(built.rows).toEqual(['Laptops', 'Phones']);
    expect(mekkoOf([{ region: 'North', product: 'Phones', revenue: -1 }], 'region', 'product', 'revenue')).toEqual({
      negative: 1
    });
  });

  it('draws a series per row plus the column names below', () => {
    const built = marimekkoOption(context('marimekko', MIX, { x: 'region', series: 'product', y: ['revenue'] }));
    const ids = seriesOf(built).map((item) => item.id);
    expect(ids).toContain('marimekko-columns');
    expect(
      seriesOf(built)
        .filter((item) => item.id !== 'marimekko-columns')
        .map((item) => item.name)
    ).toEqual(['Laptops', 'Phones']);
  });
});

describe('tornado', () => {
  it('sums each driver and sorts by how far it reaches', () => {
    const rows = tornadoRows(REGIONS, 'region', 'last_year', 'revenue', 0, 'descending');
    expect(rows.map((row) => row.name)).toEqual(['North', 'South', 'East', 'West']);
    expect(rows[0]).toMatchObject({ a: 420, b: 500, size: 920 });
    const one = tornadoRows(
      [
        { driver: 'A', change: -9 },
        { driver: 'B', change: 4 }
      ],
      'driver',
      'change',
      null,
      0,
      'descending'
    );
    expect(one.map((row) => row.name)).toEqual(['A', 'B']);
  });

  it('runs the first value left and the second right, on a symmetric axis', () => {
    const built = tornadoOption(
      context('tornado', REGIONS, { x: 'region', y: ['last_year', 'revenue'] }, { size: { width: 800, height: 400 } })
    );
    const [left, right] = seriesOf(built);
    expect(left.data[0].value).toBe(-420);
    expect(right.data[0].value).toBe(500);
    expect(left.data[0].label.formatter).toBe('420');
    const axis = optionOf(built).xAxis;
    expect(axis.min).toBe(-axis.max);
    expect(axis.max).toBeGreaterThan(500);
  });

  it('colours one value by its sign and can measure from the average', () => {
    const rows = [
      { region: 'North', change: 30 },
      { region: 'South', change: -10 }
    ];
    const built = tornadoOption(
      context('tornado', rows, { x: 'region', y: ['change'] }, { size: { width: 800, height: 400 } })
    );
    const data = seriesOf(built)[0].data;
    expect(data[0].itemStyle.color).not.toBe(data[1].itemStyle.color);
    expect(data[1].label.formatter).toBe('-10');
    const averaged = tornadoOption(
      context(
        'tornado',
        rows,
        { x: 'region', y: ['change'], tornadoBaseline: 'average' },
        { size: { width: 800, height: 400 } }
      )
    );
    expect(seriesOf(averaged)[0].data.map((item: Loose) => item.value)).toEqual([20, -20]);
  });

  it('refuses back-to-back bars below zero', () => {
    const rows = [{ region: 'North', last_year: -5, revenue: 4 }];
    expect(
      tornadoOption(
        context('tornado', rows, { x: 'region', y: ['last_year', 'revenue'] }, { size: { width: 800, height: 400 } })
      ).message?.title
    ).toBe('Back-to-back bars need values of zero or more.');
  });
});

describe('dot plot', () => {
  it('ranks rows by the first value and joins exactly two dots', () => {
    const built = dotPlotOption(context('dot_plot', REGIONS, { x: 'region', y: ['last_year', 'revenue'] }));
    const option = optionOf(built);
    expect(option.yAxis.data).toEqual(['North', 'South', 'East', 'West']);
    const dots = seriesOf(built).filter((item) => item.type === 'scatter');
    expect(dots.map((item) => item.name)).toHaveLength(2);
    expect(dots[0].itemStyle.opacity).toBe(1);
    expect(seriesOf(built).find((item) => item.id === 'dot-rows')).toBeTruthy();
  });
});

describe('bullet', () => {
  it('reads the ranges as shares of the target', () => {
    expect(bulletRanges({})).toEqual([0.6, 0.9]);
    expect(bulletRanges({ bulletRanges: '90, 50, x, 90' })).toEqual([0.5, 0.9]);
    expect(bulletRanges({ bulletRanges: [] })).toEqual([]);
  });

  it('draws each value against its target, falls back to the fixed target and ends the axis on a tick', () => {
    const built = bulletOption(
      context('bullet', REGIONS, { x: 'region', y: ['revenue', 'target'], bulletTarget: 100 })
    );
    const data = seriesOf(built)[0].data;
    expect(data.map((item: Loose) => item.name)).toEqual(['North', 'South', 'East', 'West']);
    // West has no target in the reply, so it takes the fixed one.
    expect(data[3].value[2]).toBe(100);
    const axis = optionOf(built).xAxis;
    expect(axis.max % axis.interval).toBe(0);
    expect(axis.max).toBeGreaterThanOrEqual(520);
  });

  it('says when there is no target at all', () => {
    const built = bulletOption(context('bullet', REGIONS, { x: 'region', y: ['revenue'] }));
    expect(built.note).toContain('Add a TARGET column');
  });
});
