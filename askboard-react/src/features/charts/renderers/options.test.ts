/** The pure ECharts option builders: what each chart type draws from a reply and a config. */
import { describe, expect, it } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import { planColumns } from './columns';
import { geoOption, loadWorldMap, regionKey, someNames, worldMatcher } from './geo';
import type { IRenderContext, Row } from './option-kit';
import {
  barOption,
  buildXY,
  carriedOn,
  funnelOption,
  funnelStages,
  lineOption,
  pieLabel,
  pieOption,
  pieSlices,
  smallShare,
  trendLine
} from './options';
import { gaugeOption, niceMax } from './options-gauge';
import { namedPoints, quadrantSplit, scatterOption } from './options-scatter';
import { waterfallOption, waterfallSteps } from './options-waterfall';

// Sample data: revenue for six world regions (total 4,189,380), none of them a country on the world map.
const REGIONS: Row[] = [
  { region: 'Europe', revenue: 877530 },
  { region: 'Latin America', revenue: 585810 },
  { region: 'Africa', revenue: 486810 },
  { region: 'North America', revenue: 973230 },
  { region: 'Asia Pacific', revenue: 779190 },
  { region: 'Middle East', revenue: 486810 }
];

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

/** A built option's series, typed loosely for the checks. */
function seriesOf(option: unknown): Record<string, Loose>[] {
  return (option as { series: Record<string, Loose>[] }).series;
}

describe('column plan', () => {
  it('names measures the way the server does', () => {
    expect(planColumns('bar', { x: 'region', y: ['revenue'], series: 'category' }, []).measures.y[0].alias).toBe(
      'revenue'
    );
    const clash = planColumns('bar', { x: 'revenue', y: ['revenue'], metricAggregations: { revenue: 'avg' } }, []);
    expect(clash.measures.y[0].alias).toBe('revenue__avg');
    const big = planColumns('big_number', { y: ['revenue'], freshnessColumn: 'updated_at' }, []);
    expect(big.measures.freshnessColumn[0]).toMatchObject({ alias: 'updated_at', aggregation: 'max' });
  });

  it('reads Scatter without EACH POINT and raw Tables as raw rows', () => {
    const plan = planColumns('scatter', { x: 'revenue', y: ['profit'] }, []);
    expect(plan.raw).toBe(true);
    expect(plan.dims.x).toEqual(['revenue']);
    expect(planColumns('table', { queryMode: 'raw', rawColumns: ['a', 'b'] }, []).dims.rawColumns).toEqual(['a', 'b']);
  });

  it('falls back to the reply column in the same place when a name differs', () => {
    const plan = planColumns('bar', { x: 'region', y: ['revenue'] }, ['REGION', 'sum_revenue']);
    expect(plan.dims.x).toEqual(['REGION']);
    expect(plan.measures.y[0].alias).toBe('sum_revenue');
  });
});

describe('Bar', () => {
  it('draws one rounded bar per category in the order the rows came', () => {
    const built = barOption(context('bar', REGIONS, { x: 'region', y: ['revenue'], barRadius: 4 }));
    const option = built.option as Record<string, Loose>;
    expect(option.xAxis.data).toEqual(REGIONS.map((row) => row.region));
    const [series] = seriesOf(option);
    expect(series.data[0]).toMatchObject({ value: 877530, itemStyle: { borderRadius: [4, 4, 0, 0] } });
    expect(series.itemStyle.color).toBe('#003edd');
    expect(option.legend.show).toBe(false);
    expect(option.grid.outerBoundsMode).toBe('same');
  });

  it('folds series past eight into a grey "Other", named A to Z', () => {
    const rows: Row[] = [];
    for (let i = 0; i < 10; i += 1) rows.push({ region: 'Europe', category: `C${i}`, revenue: 100 + i });
    const xy = buildXY(context('bar', rows, { x: 'region', y: ['revenue'], series: 'category' }));
    expect(xy?.series).toHaveLength(8);
    expect(xy?.series[7]).toMatchObject({ name: 'Other', color: LIGHT_CHART_THEME.other });
    // The seven largest keep their own series; the three smallest fold: C0, C1 and C2 (100 + 101 + 102).
    expect(xy?.series[7].values[0]).toBe(303);
    expect(xy?.series.map((item) => item.name).slice(0, 7)).toEqual(['C3', 'C4', 'C5', 'C6', 'C7', 'C8', 'C9']);
  });

  it('stacks to 100% with the rounded end only on the outer segment', () => {
    const rows = [
      { region: 'Europe', category: 'A', revenue: 30 },
      { region: 'Europe', category: 'B', revenue: 70 }
    ];
    const option = barOption(
      context('bar', rows, { x: 'region', y: ['revenue'], series: 'category', stackMode: 'percent' })
    ).option;
    const [a, b] = seriesOf(option);
    expect(a.data[0].value).toBeCloseTo(0.3);
    expect(b.data[0].value).toBeCloseTo(0.7);
    expect(a.data[0].itemStyle).toBeUndefined();
    expect(b.data[0].itemStyle.borderRadius).toEqual([4, 4, 0, 0]);
    expect(a.itemStyle.borderColor).toBe(LIGHT_CHART_THEME.surface);
    expect((option as Record<string, Loose>).yAxis.max).toBe(1);
  });

  it('writes every value-axis tick in one form, from the extent ECharts reports', () => {
    const config = { x: 'region', y: ['revenue'], yFormat: 'currency', currencyCode: 'INR' };
    const axis = (barOption(context('bar', REGIONS, config)).option as Record<string, Loose>).yAxis;
    // Before ECharts reports the extent, each tick decides by its own size.
    expect(axis.axisLabel.formatter(800000)).toBe('₹8,00,000');
    // The max callback learns the extent and leaves the scale automatic.
    expect(axis.max({ min: 0, max: 2400000 })).toBeNull();
    expect(axis.axisLabel.formatter(800000)).toBe('₹8 L');
    expect(axis.max({ min: 0, max: 980000 })).toBeNull();
    expect(axis.axisLabel.formatter(1000000)).toBe('₹10,00,000');
  });

  it('lays bars on their side and draws target lines', () => {
    const option = barOption(
      context('bar', REGIONS, {
        x: 'region',
        y: ['revenue'],
        horizontal: true,
        referenceLines: [{ type: 'target', value: 800000, label: 'Goal' }, { type: 'average' }]
      })
    ).option as Record<string, Loose>;
    expect(option.yAxis.type).toBe('category');
    expect(option.yAxis.inverse).toBe(true);
    expect(option.xAxis.type).toBe('value');
    const marks = seriesOf(option)[0].markLine.data;
    expect(marks[0]).toMatchObject({ xAxis: 800000, label: { formatter: 'Goal' } });
    expect(marks[1].type).toBe('average');
  });

  it('keeps category names out of tooltip markup', () => {
    const option = barOption(context('bar', [{ region: '<b>x</b>', revenue: 1 }], { x: 'region', y: ['revenue'] }))
      .option as Record<string, Loose>;
    const html = option.tooltip.formatter([
      { seriesName: 'revenue', color: '#000', dataIndex: 0, value: 1, data: { raw: 1 } }
    ]);
    expect(html).toContain('&lt;b&gt;x&lt;/b&gt;');
    expect(html).not.toContain('<b>x</b>');
  });

  it('asks for its fields when X or Y is missing', () => {
    expect(barOption(context('bar', REGIONS, { y: ['revenue'] })).message?.title).toBe(
      'Add an X axis field and a Y metric.'
    );
  });
});

describe('Line', () => {
  const daily: Row[] = [
    { order_date: '2026-01-02T00:00:00', region: 'Europe', revenue: 30 },
    { order_date: '2026-01-01T00:00:00', region: 'Europe', revenue: 10 },
    { order_date: '2026-01-01T00:00:00', region: 'Africa', revenue: 5 },
    { order_date: '2026-01-03T00:00:00', region: 'Europe', revenue: 20 }
  ];

  it('puts dates on a time axis, in date order, with gaps where a series has no row', () => {
    const option = lineOption(
      context('line', daily, { x: 'order_date', y: ['revenue'], series: 'region', timeGrains: { order_date: 'day' } })
    ).option as Record<string, Loose>;
    expect(option.xAxis.type).toBe('time');
    expect(option.useUTC).toBe(true);
    const [africa, europe] = seriesOf(option);
    expect(africa.name).toBe('Africa');
    expect(europe.data.map((point: number[]) => point[1])).toEqual([10, 30, 20]);
    expect(africa.data.map((point: number[]) => point[1])).toEqual([5, null, null]);
    expect(option.xAxis.axisLabel.formatter(Date.UTC(2026, 8, 28))).toBe('28 Sept');
    expect(option.xAxis.minInterval).toBe(86_400_000);
  });

  it('never ticks finer than the time grain, so a month is labelled once', () => {
    const monthly: Row[] = [
      { order_date: '2026-01-01T00:00:00', revenue: 10 },
      { order_date: '2026-02-01T00:00:00', revenue: 30 },
      { order_date: '2026-03-01T00:00:00', revenue: 20 }
    ];
    const config = { x: 'order_date', y: ['revenue'], timeGrains: { order_date: 'month' } };
    const option = lineOption(context('line', monthly, config)).option as Record<string, Loose>;
    expect(option.xAxis.minInterval).toBe(28 * 86_400_000);
    const yearly = { ...config, timeGrains: { order_date: 'year' } };
    expect((lineOption(context('line', monthly, yearly)).option as Record<string, Loose>).xAxis.minInterval).toBe(
      365 * 86_400_000
    );
  });

  it('connects or drops missing points as "Missing values" says', () => {
    const config = { x: 'order_date', y: ['revenue'], series: 'region', nullValueMode: 'connect' };
    const [africa] = seriesOf(lineOption(context('line', daily, config)).option);
    expect(africa.data).toHaveLength(1);
    expect(africa.connectNulls).toBe(true);
    const zero = seriesOf(lineOption(context('line', daily, { ...config, nullValueMode: 'zero' })).option)[0];
    expect(zero.data.map((point: number[]) => point[1])).toEqual([5, 0, 0]);
  });

  it('adds a dashed least-squares trend line that the tooltip leaves out', () => {
    expect(
      trendLine(
        [
          [0, 1],
          [1, 3],
          [2, 5]
        ],
        [0, 2]
      )
    ).toEqual([1, 5]);
    const option = lineOption(context('line', REGIONS, { x: 'region', y: ['revenue'], trendLineEnabled: true }))
      .option as Record<string, Loose>;
    const series = seriesOf(option);
    expect(series.map((item) => item.id)).toEqual(['line-0', 'trend-0']);
    expect(series[1].lineStyle.type).toBe('dashed');
    expect(option.legend.show).toBe(false);
    const html = option.tooltip.formatter([
      { seriesName: 'revenue', seriesId: 'line-0', color: '#000', dataIndex: 0, value: 877530, data: 877530 },
      { seriesName: 'revenue trend', seriesId: 'trend-0', color: '#000', dataIndex: 0, value: 1, data: 1 }
    ]);
    expect(html).toContain('877,530');
    expect(html).not.toContain('trend');
  });
});

describe('Pie', () => {
  it('sorts slices largest first and labels them with name and share', () => {
    const { slices } = pieSlices(REGIONS, 'region', 'revenue', {});
    expect(slices.map((slice) => slice.name)).toEqual([
      'North America',
      'Europe',
      'Asia Pacific',
      'Latin America',
      'Africa',
      'Middle East'
    ]);
    const option = pieOption(context('pie', REGIONS, { x: 'region', y: ['revenue'], pieMaxLabelChars: 12 })).option;
    const data = seriesOf(option)[0].data;
    expect(data[0].label.formatter).toBe('North Ameri… 23.2%');
    expect(data[1].label.formatter).toBe('Europe 20.9%');
    expect(data[3].label.formatter).toBe('Latin Ameri… 14.0%');
    expect(seriesOf(option)[0].itemStyle.borderColor).toBe(LIGHT_CHART_THEME.surface);
  });

  it('shows only the share when the names would not fit beside a narrow pie', () => {
    const config = { x: 'region', y: ['revenue'] };
    const label = (width: number) =>
      seriesOf(pieOption(context('pie', REGIONS, config, { size: { width, height: 380 } })).option)[0].data[0].label
        .formatter;
    expect(label(420)).toBe('23.2%');
    expect(label(900)).toBe('North America 23.2%');
  });

  it('folds past eight slices, by Top N and under a share into "Other"', () => {
    const rows = Array.from({ length: 10 }, (_, i) => ({ name: `S${i}`, value: 10 - i }));
    const folded = pieSlices(rows, 'name', 'value', {}).slices;
    expect(folded).toHaveLength(8);
    expect(folded[7]).toEqual({ name: 'Other', value: 3 + 2 + 1, other: true });
    expect(
      pieSlices(rows, 'name', 'value', { pieTopN: 2, pieOtherLabel: 'Rest' }).slices.map((slice) => slice.name)
    ).toEqual(['S0', 'S1', 'Rest']);
    expect(pieSlices(REGIONS, 'region', 'revenue', { pieOtherPercent: 15 }).slices.at(-1)?.name).toBe('Other');
  });

  it('handles blanks and negatives as SLICE HANDLING says', () => {
    const rows = [
      { name: 'A', value: 5 },
      { name: null, value: 3 },
      { name: 'B', value: -2 }
    ];
    expect(pieSlices(rows, 'name', 'value', {}).slices.map((slice) => slice.name)).toEqual(['A', '(Blank)']);
    expect(pieSlices(rows, 'name', 'value', { pieBlankMode: 'hide', pieNegativeMode: 'absolute' }).slices).toEqual([
      { name: 'A', value: 5 },
      { name: 'B', value: 2 }
    ]);
    expect(pieSlices(rows, 'name', 'value', { pieNegativeMode: 'error' }).error).toBe(
      'A pie cannot show negative values: 1 slice is below zero.'
    );
  });

  it('writes each label mode', () => {
    expect(pieLabel('name_value', 'Europe', '877.5K', '20.9%')).toBe('Europe 877.5K');
    expect(pieLabel('percent', 'Europe', '877.5K', '20.9%')).toBe('20.9%');
    expect(pieLabel('none', 'Europe', '877.5K', '20.9%')).toBe('');
  });

  it('puts the total in the donut hole', () => {
    const option = pieOption(
      context('pie', REGIONS, { x: 'region', y: ['revenue'], pieInnerRadius: 50, pieCenterTotal: true })
    ).option;
    const center = seriesOf(option)[1];
    expect(center.id).toBe('center-total');
    expect(center.label.formatter).toBe('{total|4,189,380}\n{caption|Total}');
  });
});

describe('Scatter and Bubble', () => {
  it('splits quadrants at the averages, the medians or typed values', () => {
    expect(quadrantSplit({}, [1, 2, 6], [3, 3, 9])).toEqual({ x: 3, y: 5 });
    expect(quadrantSplit({ quadrantMode: 'median' }, [1, 2, 6], [3, 3, 9])).toEqual({ x: 2, y: 3 });
    expect(quadrantSplit({ quadrantMode: 'fixed', quadrantX: 4, quadrantY: 1 }, [1], [1])).toEqual({ x: 4, y: 1 });
    expect(quadrantSplit({ quadrantMode: 'none' }, [1], [1])).toBeNull();
  });

  it('names every point up to 12, else the five furthest from the centre', () => {
    expect(
      namedPoints(
        Array.from({ length: 12 }, (_, i) => ({ x: i, y: i })),
        'auto'
      ).size
    ).toBe(12);
    const many = Array.from({ length: 20 }, (_, i) => ({ x: i, y: 0 }));
    // Ties keep the data order: 2 is named before 17.
    expect([...namedPoints(many, 'auto')].sort((a, b) => a - b)).toEqual([0, 1, 2, 18, 19]);
    expect(namedPoints(many, 'none').size).toBe(0);
  });

  it('colours by group A to Z, sizes by area and keys the size in the legend', () => {
    const rows = [
      { city: 'Mumbai', region: 'Asia Pacific', revenue: 300, profit: 50, units: 10 },
      { city: 'Berlin', region: 'Europe', revenue: 400, profit: 80, units: 40 },
      { city: 'Lagos', region: 'Africa', revenue: 250, profit: 40, units: 20 }
    ];
    const config = { scatterPointColumn: 'city', x: 'revenue', y: ['profit'], size: 'units', series: 'region' };
    const option = scatterOption(context('bubble', rows, config)).option as Record<string, Loose>;
    const series = seriesOf(option);
    expect(series.map((item) => item.name)).toEqual(['Africa', 'Asia Pacific', 'Europe', 'Size: units']);
    expect(series[2].data[0].symbolSize).toBe(60);
    expect(series[1].data[0].symbolSize).toBe(30);
    expect(series[0].markLine.data).toEqual([{ xAxis: 950 / 3 }, { yAxis: 170 / 3 }]);
    expect(option.legend.data).toEqual(['Africa', 'Asia Pacific', 'Europe', 'Size: units']);
    expect(option.xAxis.name).toBe('revenue');
  });
});

describe('Funnel', () => {
  it('keeps a decimal on a small share instead of writing 0%', () => {
    expect([1, 0.9, 0.02, 0.00115, 0.00031, 0.00004, 0].map(smallShare)).toEqual([
      '100%',
      '90%',
      '2%',
      '0.1%',
      '0.03%',
      '<0.01%',
      '0%'
    ]);
  });

  it('orders stages largest first, as a share of the first and carried on from the one above', () => {
    const ctx = context('funnel', REGIONS, { x: 'region', y: ['revenue'] });
    const stages = funnelStages(ctx) ?? [];
    expect(stages.map((stage) => stage.name).slice(0, 2)).toEqual(['North America', 'Europe']);
    expect(carriedOn(stages, 1)).toBe('90% carried on');
    expect(carriedOn(stages, 0)).toBe('');
    // A step under 1% keeps its decimals: clicks that became leads.
    const leads = [
      { name: 'Clicks', value: 12000000 },
      { name: 'Leads', value: 41300 }
    ] as typeof stages;
    expect(carriedOn(leads, 1)).toBe('0.3% carried on');
    const option = funnelOption(ctx).option;
    const [offset, bars] = seriesOf(option);
    expect(offset.data[0]).toBe(0);
    expect(offset.data[1]).toBeCloseTo((973230 - 877530) / 2);
    expect(bars.data[0].label.formatter).toBe('973.2K  100%');
    expect(bars.data[1].label.formatter).toBe('877.5K  90%');
  });

  it('makes each measure a stage without a stage field', () => {
    const ctx = context('funnel', [{ visits: 100, carts: 40, orders: 10 }], {
      y: ['visits', 'orders', 'carts'],
      funnelSortByValue: false
    });
    expect(funnelStages(ctx)?.map((stage) => stage.name)).toEqual(['visits', 'orders', 'carts']);
  });
});

describe('Waterfall', () => {
  it('floats each change from the running total and ends with the total', () => {
    const steps = waterfallSteps(REGIONS, 'region', 'revenue', {});
    expect(steps).toHaveLength(7);
    expect(steps[1]).toMatchObject({ kind: 'rise', low: 877530, high: 1463340 });
    expect(steps[6]).toMatchObject({ label: 'Total', kind: 'total', value: 4189380, low: 0, high: 4189380 });
  });

  it('reads marked totals and falls', () => {
    const rows = [
      { step: 'Opening stock', change: 100 },
      { step: 'Sold', change: -30 },
      { step: 'Restocked', change: 10 },
      { step: 'Closing stock', change: 80 }
    ];
    const steps = waterfallSteps(rows, 'step', 'change', {
      waterfallFirstIsTotal: true,
      waterfallTotals: ['Closing stock'],
      waterfallShowTotal: false
    });
    expect(steps.map((step) => step.kind)).toEqual(['total', 'fall', 'rise', 'total']);
    expect(steps[1]).toMatchObject({ low: 70, high: 100, end: 70 });
  });

  it('draws bars, connectors and signed labels in its colours', () => {
    const option = waterfallOption(context('waterfall', REGIONS, { x: 'region', y: ['revenue'] })).option;
    const [series] = seriesOf(option);
    const api = {
      value: (dimension: number) => (dimension === 0 ? 0 : 0),
      coord: ([x, y]: [number, number]) => [x * 100 + 50, 500 - y / 10000] as [number, number],
      size: () => [100, 0]
    };
    const drawn = series.renderItem({}, api);
    const [bar, connector, label] = drawn.children;
    expect(bar.style.fill).toBe(LIGHT_CHART_THEME.rise);
    expect(connector.style.lineDash).toEqual([4, 3]);
    expect(label.style.text).toBe('+877,530');
  });
});

describe('Gauge', () => {
  it('rounds the automatic scale end up from the value', () => {
    expect(niceMax(4189380)).toBe(6000000);
    expect(niceMax(80)).toBe(100);
    expect(niceMax(0)).toBe(1);
  });

  it('shows the value, its share of the target and a target mark', () => {
    const rows = [{ revenue: 4189380, goal: 5000000 }];
    const option = gaugeOption(
      context('gauge', rows, { y: ['revenue', 'goal'] }, { size: { width: 400, height: 260 } })
    ).option as Record<string, Loose>;
    const [value, target] = seriesOf(option);
    // The scale ends a quarter above the larger of the value and the target (5M -> 7M).
    expect(value.max).toBe(7000000);
    expect(value.detail.formatter()).toBe('{value|4,189,380}\n{under|84% of target 5M}');
    expect(target.id).toBe('gauge-target');
    expect(target.data[0].value).toBe(5000000);
    expect(option.graphic.map((item: Record<string, Loose>) => item.style.text)).toEqual(['0', '7M']);
    const alone = gaugeOption(context('gauge', [{ revenue: 4189380 }], { y: ['revenue'] })).option;
    expect(seriesOf(alone)).toHaveLength(1);
    expect(seriesOf(alone)[0].max).toBe(6000000);
  });

  it('reads a share metric as percent at both ends', () => {
    const option = gaugeOption(
      context('gauge', [{ on_time_rate: 0.723 }], { y: ['on_time_rate'] }, { metricFormats: { on_time_rate: '.1%' } })
    ).option as Record<string, Loose>;
    expect(seriesOf(option)[0].detail.formatter()).toBe('{value|72.3%}');
    expect(option.graphic.map((item: Record<string, Loose>) => item.style.text)).toEqual(['0%', '100%']);
  });

  it('says when the value is empty', () => {
    expect(gaugeOption(context('gauge', [{ revenue: null }], { y: ['revenue'] })).message?.title).toBe(
      'The value is empty for these filters.'
    );
  });
});

describe('Filled map', () => {
  const map = {
    names: ['Germany', 'United States of America', 'Dem. Rep. Congo', 'India', "Côte d'Ivoire"],
    byNumber: {
      '276': 'Germany',
      '840': 'United States of America',
      '180': 'Dem. Rep. Congo',
      '356': 'India',
      '384': "Côte d'Ivoire"
    }
  };

  it('matches names, common names and ISO codes', () => {
    const match = worldMatcher(map);
    expect(match('DE')).toBe('Germany');
    expect(match('deu')).toBe('Germany');
    expect(match(276)).toBe('Germany');
    expect(match('USA')).toBe('United States of America');
    expect(match('United States')).toBe('United States of America');
    expect(match('DR Congo')).toBe('Dem. Rep. Congo');
    expect(match('Cote d’Ivoire')).toBe("Côte d'Ivoire");
    expect(match('IN')).toBe('India');
    expect(match('Atlantis')).toBeNull();
    expect(regionKey('  The Bahamas ')).toBe('bahamas');
  });

  it('gives way to a message when no region is on the map', () => {
    const built = geoOption(context('geo', REGIONS, { x: 'region', y: ['revenue'] }), worldMatcher(map));
    expect(built.option).toBeNull();
    expect(built.message?.title).toBe('This map has none of the 6 regions in your data.');
    expect(built.message?.lines).toEqual([
      'Europe, Latin America, Africa, North America and 2 more',
      'Make sure World (countries) is the right map for this data, and check how the region column spells its values.'
    ]);
    expect(someNames(['A', 'B'])).toBe('A, B');
  });

  it('draws the matches and lists the rest under the map', () => {
    const rows = [
      { country: 'DE', revenue: 10 },
      { country: 'Ladakh', revenue: 3 },
      { country: 'India', revenue: 7 },
      { country: 'Telangana', revenue: 2 }
    ];
    const built = geoOption(
      context('geo', rows, { x: 'country', y: ['revenue'], geoScale: 'sqrt' }),
      worldMatcher(map)
    );
    expect(built.note).toBe('2 regions are not on this map: Ladakh, Telangana.');
    const [series] = seriesOf(built.option);
    expect(series.data).toEqual([
      { name: 'Germany', value: Math.sqrt(10), raw: 10, shown: 'DE' },
      { name: 'India', value: Math.sqrt(7), raw: 7, shown: 'India' }
    ]);
  });

  it("says the India map isn't bundled", () => {
    const built = geoOption(
      context('geo', REGIONS, { x: 'region', y: ['revenue'], geoMap: 'india_states' }),
      () => null
    );
    expect(built.message?.title).toBe("The India map isn't bundled yet.");
  });

  it('loads the bundled world map', async () => {
    const world = await loadWorldMap();
    expect(world.names).toContain('Germany');
    expect(world.names).not.toContain('Antarctica');
    const match = worldMatcher(world);
    expect(match('CIV')).toBe("Côte d'Ivoire");
    expect(match('GB')).toBe('United Kingdom');
    expect(match('Kosovo')).toBe('Kosovo');
  });
});
