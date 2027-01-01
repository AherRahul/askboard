/**
 * The friendly names a chart shows (the reply's `labels`, read through nameOf), and four drawing fixes:
 * pivot headers of a time grain in date order, Bar (3D) dates named by their grain and in date order,
 * Pie (3D) labels that use the room beside the disc, and short currency labels drawn on the chart.
 */
import { describe, expect, it } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import { axisFormatter, nameOf, valueFormatter, type IRenderContext, type Row } from './option-kit';
import { barOption, funnelStages } from './options';
import { pie3dOption } from './options-3d';
import { bar3dOption } from './options-bar3d';
import { scatterOption } from './options-scatter';
import { buildPivot } from './pivot';
import { shortFormatter, textWidth } from './series-grid';
import { tableColumns } from './table-model';

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- ECharts options are loosely typed
type Loose = any;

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

function seriesOf(option: unknown): Record<string, Loose>[] {
  return (option as { series: Record<string, Loose>[] }).series;
}

const LABELS = {
  region_name: 'Region',
  margin_pct: 'Margin %',
  distance_km: 'Distance (km)',
  on_time_rate: 'On-time rate',
  impressions: 'Impressions',
  attributed_orders: 'Attributed orders'
};

describe('friendly names', () => {
  it('reads the chart rename, then the dataset label, then the column', () => {
    const ctx = { config: { columnAliases: { margin_pct: 'Margin' } }, labels: LABELS };
    expect(nameOf(ctx, 'margin_pct')).toBe('Margin');
    expect(nameOf(ctx, 'distance_km')).toBe('Distance (km)');
    expect(nameOf(ctx, 'units')).toBe('units');
    expect(nameOf({ config: {} }, 'distance_km')).toBe('distance_km');
    expect(nameOf(ctx, null)).toBe('');
  });

  it('names series, axis titles and funnel stages by their labels, never the rows', () => {
    const rows = [
      { region_name: 'North', on_time_rate: 0.91, margin_pct: 0.2 },
      { region_name: 'South', on_time_rate: 0.84, margin_pct: 0.3 }
    ];
    const metricFormats = { margin_pct: '.0%' };
    const bar = barOption(
      context('bar', rows, { x: 'region_name', y: ['on_time_rate', 'margin_pct'] }, { labels: LABELS, metricFormats })
    );
    expect(seriesOf(bar.option).map((series) => series.name)).toEqual(['On-time rate', 'Margin %']);
    // Values are still read and formatted by the raw key.
    expect(seriesOf(bar.option)[1].data.map((point: Loose) => point.value ?? point)).toEqual([0.2, 0.3]);
    expect(valueFormatter(context('bar', rows, {}, { labels: LABELS, metricFormats }), 'margin_pct')(0.2)).toBe('20%');

    const points = [
      { distance_km: 3, margin_pct: 0.2 },
      { distance_km: 9, margin_pct: 0.4 }
    ];
    const scatter = scatterOption(
      context('scatter', points, { x: 'distance_km', y: ['margin_pct'] }, { labels: LABELS })
    ).option as Loose;
    expect([scatter.xAxis.name, scatter.yAxis.name]).toEqual(['Distance (km)', 'Margin %']);
    // A title the user typed still wins.
    const typed = scatterOption(
      context('scatter', points, { x: 'distance_km', y: ['margin_pct'], xAxisTitle: 'km' }, { labels: LABELS })
    ).option as Loose;
    expect(typed.xAxis.name).toBe('km');

    const funnel = context(
      'funnel',
      [{ impressions: 1000, attributed_orders: 40 }],
      { y: ['impressions', 'attributed_orders'] },
      { labels: LABELS }
    );
    expect(funnelStages(funnel)?.map((stage) => stage.name)).toEqual(['Impressions', 'Attributed orders']);
  });

  it('heads tables and pivots with the labels', () => {
    const labels = { customer_name: 'Customer', net_sales: 'Net sales', units__avg: 'Units (avg)', units: 'Units' };
    const headers = tableColumns(
      ['customer_name', 'net_sales', 'units', 'units__avg'],
      [{ customer_name: 'A', net_sales: 1, units: 2, units__avg: 2 }],
      {},
      labels
    ).map((column) => column.label);
    expect(headers).toEqual(['Customer', 'Net sales', 'Units', 'Units (avg)']);
    // Without a reply label, an aggregated alias reads "<name> (avg)" as before.
    expect(tableColumns(['units', 'units__avg'], [{ units: 1, units__avg: 2 }], {}, { units: 'Units' })[1].label).toBe(
      'Units (avg)'
    );

    const model = buildPivot(
      [{ region_name: 'North', category: 'Tea', order_date: '2026-01-01T00:00:00', net_sales: 5 }],
      ['region_name', 'category', 'order_date', 'net_sales'],
      { pivotRows: ['region_name', 'category'], pivotColumns: ['order_date'], y: ['net_sales'] },
      new Set(),
      { region_name: 'Region', category: 'Category', order_date: 'Order date', net_sales: 'Net sales' }
    );
    expect([model.rowHeader, model.columnFields, model.measures]).toEqual([
      'Region / Category',
      ['Order date'],
      ['Net sales']
    ]);
  });
});

describe('pivot headers of a time grain', () => {
  const rows: Row[] = [
    { region: 'North', order_date: '2026-01-01T00:00:00', revenue: 1 },
    { region: 'North', order_date: '2025-04-01T00:00:00', revenue: 2 },
    { region: 'North', order_date: '2025-01-01T00:00:00', revenue: 3 }
  ];
  const columns = ['region', 'order_date', 'revenue'];
  const grain = { timeGrains: { order_date: 'quarter' } };

  it('sorts column headers by date, not as text', () => {
    const model = buildPivot(rows, columns, {
      pivotRows: ['region'],
      pivotColumns: ['order_date'],
      y: ['revenue'],
      ...grain
    });
    const names = model.columns.map((column) => (column.total ? 'Total' : column.path.join()));
    expect(names).toEqual(['Q1 2025', 'Q2 2025', 'Q1 2026', 'Total']);
    const down = buildPivot(rows, columns, {
      pivotRows: ['region'],
      pivotColumns: ['order_date'],
      y: ['revenue'],
      pivotColumnSortDir: 'desc',
      ...grain
    });
    expect(down.columns.filter((column) => !column.total).map((column) => column.path.join())).toEqual([
      'Q1 2026',
      'Q2 2025',
      'Q1 2025'
    ]);
  });

  it('sorts row groups by date too', () => {
    const model = buildPivot(rows, columns, { pivotRows: ['order_date'], y: ['revenue'], ...grain });
    expect(model.rows.map((row) => row.label)).toEqual(['Q1 2025', 'Q2 2025', 'Q1 2026', 'Total']);
  });
});

describe('Bar (3D) dates', () => {
  it('names date series by their grain, in date order', () => {
    const rows: Row[] = [
      { region: 'North', order_date: '2026-04-01T00:00:00', revenue: 30 },
      { region: 'North', order_date: '2026-01-01T00:00:00', revenue: 10 },
      { region: 'South', order_date: '2025-10-01T00:00:00', revenue: 20 }
    ];
    const config = { x: 'region', series: 'order_date', y: ['revenue'], timeGrains: { order_date: 'quarter' } };
    const built = bar3dOption(context('bar_3d', rows, config));
    const named = seriesOf(built.option).filter((series) => !series.id);
    expect(named.map((series) => series.name)).toEqual(['Q4 2025', 'Q1 2026', 'Q2 2026']);
  });

  it('puts date categories in date order, whatever the sort', () => {
    const rows: Row[] = [
      { order_date: '2026-04-01T00:00:00', revenue: 30 },
      { order_date: '2025-10-01T00:00:00', revenue: 20 },
      { order_date: '2026-01-01T00:00:00', revenue: 10 }
    ];
    const config = { x: 'order_date', y: ['revenue'], timeGrains: { order_date: 'quarter' } };
    const option = bar3dOption(context('bar_3d', rows, config)).option as Loose;
    expect(option.xAxis.data).toEqual(['Q4 2025', 'Q1 2026', 'Q2 2026']);
    const boxes = seriesOf(option).find((series) => series.id === 'bar3d');
    expect(boxes?.data.map((box: Loose) => [box.name, box.value[2]])).toEqual([
      ['Q4 2025', 20],
      ['Q1 2026', 10],
      ['Q2 2026', 30]
    ]);
  });
});

describe('Pie (3D) labels', () => {
  it('writes a label out when the box has room beside the disc', () => {
    const rows: Row[] = [
      { channel: 'Stores', revenue: 57.6 },
      { channel: 'Ordering app', revenue: 31.2 },
      { channel: 'Marketplace', revenue: 11.2 }
    ];
    const built = pie3dOption(context('pie_3d', rows, { x: 'channel', y: ['revenue'] }));
    const texts = seriesOf(built.option)
      .filter((series) => String(series.id).startsWith('pie3d-top-'))
      .map((series) => (series.renderItem() as Loose).children.find((child: Loose) => child.type === 'text'));
    expect(texts.map((text: Loose) => text.style.text)).toEqual([
      'Stores 57.6%',
      'Ordering app 31.2%',
      'Marketplace 11.2%'
    ]);
    for (const text of texts) expect(text.style.width).toBeGreaterThanOrEqual(textWidth(text.style.text, 12));
  });
});

describe('short labels on the chart', () => {
  const ctx = (config: Record<string, unknown>, extra: Partial<IRenderContext> = {}) =>
    context('dot_plot', [], config, { currency: 'INR', ...extra });

  it('writes currency short from 1 lakh up, in full below it', () => {
    const short = shortFormatter(ctx({ yFormat: 'currency', currencyCode: 'INR' }), 'net_sales');
    expect(short(80342929.73)).toBe('₹8.03 Cr');
    expect(short(250000)).toBe('₹2.5 L');
    expect(short(99999)).toBe('₹99,999');
    // Tooltips keep the full form.
    expect(valueFormatter(ctx({ yFormat: 'currency', currencyCode: 'INR' }), 'net_sales')(80342929.73)).toBe(
      '₹8,03,42,929.73'
    );
  });

  it('treats a metric pattern starting with "$" as currency', () => {
    const short = shortFormatter(ctx({}, { metricFormats: { net_sales: '$,.2f' } }), 'net_sales');
    expect(short(80342929.73)).toBe('₹8.03 Cr');
    expect(short(1200)).toBe('₹1,200.00');
  });

  it('leaves percent and plain numbers as they were', () => {
    expect(shortFormatter(ctx({ yFormat: 'percent' }), 'rate')(0.25)).toBe('25%');
    expect(shortFormatter(ctx({}), 'units')(8034292)).toBe('8M');
    // The chart's Number choice wins over a metric's "$" pattern, written in full as before.
    const plain = ctx({ yFormat: 'number' }, { metricFormats: { units: '$,.0f' } });
    expect(shortFormatter(plain, 'units')(250000)).toBe(valueFormatter(plain, 'units')(250000));
  });

  it("reads a money metric's axis in the currency, short from a million", () => {
    const money = axisFormatter(ctx({}, { metricFormats: { invoiced: '$,.0f' } }), 'invoiced');
    // valueAxis passes the axis reach: every tick in one form.
    expect(money(300000000, 300000000)).toBe('₹30 Cr');
    expect(money(50000000, 300000000)).toBe('₹5 Cr');
    expect(money(200000, 800000)).toBe('₹2,00,000');
    // A plain-number metric stays plain; the chart's own Number choice wins over the "$".
    expect(axisFormatter(ctx({}, { metricFormats: { units: ',.0f' } }), 'units')(1200000, 1200000)).toBe('12,00,000');
    const chosen = ctx({ yFormat: 'number' }, { metricFormats: { invoiced: '$,.0f' } });
    expect(axisFormatter(chosen, 'invoiced')(1200000, 1200000)).toBe('12,00,000');
  });
});

describe('percent axis ticks', () => {
  it('write each tick with the decimals it needs, so a narrow range never repeats a label', () => {
    const ctx = context('line', [], {}, { metricFormats: { rate: '.1%' } });
    const tick = axisFormatter(ctx, 'rate');
    expect([0.9175, 0.92, 0.9225, 0.925, 0.94].map((value) => tick(value))).toEqual([
      '91.75%',
      '92%',
      '92.25%',
      '92.5%',
      '94%'
    ]);
    // A chart's own Percent choice reads the same way; ends of a whole range stay whole.
    const chosen = axisFormatter(context('line', [], { yFormat: 'percent' }), 'rate');
    expect([0, 0.25, 0.915, 1].map((value) => chosen(value))).toEqual(['0%', '25%', '91.5%', '100%']);
  });
});

describe('series past eight', () => {
  // Nine departments' attendance over two months: a rate, so two departments are not one 185% "Other".
  const departments = ['Sales', 'Warehouse', 'Finance', 'HR', 'Marketing', 'Procurement', 'Support', 'Tech', 'Legal'];
  const rows = ['2026-01-01', '2026-02-01'].flatMap((month) =>
    departments.map((department, i) => ({ month, department, rate: 0.9 + i / 100 }))
  );
  const config = { x: 'month', series: 'department', y: ['rate'], timeGrains: { month: 'month' } };

  it('leaves a rate out rather than add it into "Other"', () => {
    const built = barOption(context('line', rows, config, { notAdditive: ['rate'] }));
    const series = seriesOf(built.option);
    expect(series).toHaveLength(8);
    expect(series.map((item) => item.name)).not.toContain('Other');
    // Sales has the smallest rates, so it is the one left out.
    expect(series.map((item) => item.name)).not.toContain('Sales');
    expect(built.note).toBe(
      'Showing the 8 largest; 1 more is left out, as rates and averages can\'t be added together into "Other".'
    );
  });

  it('still adds a sum into "Other"', () => {
    const built = barOption(context('bar', rows, config));
    const other = seriesOf(built.option).find((item) => item.name === 'Other');
    // The two smallest, Sales (0.9) and Warehouse (0.91), make 1.81 in each month.
    expect(other?.data.map((point: Loose) => point.raw ?? point.value ?? point)).toEqual([1.81, 1.81]);
    expect(built.note ?? null).toBeNull();
  });
});
