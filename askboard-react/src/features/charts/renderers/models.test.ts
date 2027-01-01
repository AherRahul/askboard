/** The table, pivot and Big Number models: columns, cells, sorting, totals, subtotals and deltas. */
import { describe, expect, it } from 'vitest';
import { LIGHT_CHART_THEME } from '../../../shared/utils/chart-theme';
import { bigNumberModel, dayRange } from './big-number-model';
import { readPeriodToDate } from './option-kit';
import { buildPivot, headerSpans } from './pivot';
import {
  combine,
  formatCell,
  nextSort,
  searchRows,
  sortRows,
  splitAlias,
  tableColumns,
  totalsRow,
  type Row
} from './table-model';

const REGIONS: Row[] = [
  { region: 'Europe', revenue: 877530 },
  { region: 'Latin America', revenue: 585810 },
  { region: 'Africa', revenue: 486810 },
  { region: 'North America', revenue: 973230 },
  { region: 'Asia Pacific', revenue: 779190 },
  { region: 'Middle East', revenue: 486810 }
];

describe('table model', () => {
  const config = { dimensions: ['region'], y: ['revenue'], metricAggregations: { revenue: 'sum' } };

  it('orders, hides and names columns', () => {
    const columns = tableColumns(['region', 'revenue'], REGIONS, config);
    expect(columns.map((column) => [column.key, column.kind, column.aggregation])).toEqual([
      ['region', 'text', null],
      ['revenue', 'number', 'sum']
    ]);
    const shaped = tableColumns(['region', 'revenue'], REGIONS, {
      ...config,
      tableColumnOrder: ['revenue'],
      tableHiddenColumns: ['region'],
      columnAliases: { revenue: 'Revenue' }
    });
    expect(shaped.map((column) => column.label)).toEqual(['Revenue']);
    expect(splitAlias('units__avg')).toEqual({ base: 'units', aggregation: 'avg' });
    expect(tableColumns(['units', 'units__avg'], [{ units: 1, units__avg: 2 }], {})[1].label).toBe('units (avg)');
  });

  it('formats cells by the column format, else by kind', () => {
    const [region, revenue] = tableColumns(['region', 'revenue'], REGIONS, config);
    expect(formatCell(877530, revenue, config)).toBe('877,530');
    expect(formatCell('Europe', region, config)).toBe('Europe');
    const hours = {
      ...config,
      tableColumnFormats: { revenue: { spec: { style: 'number', suffix: ' h', decimals: 1 } } }
    };
    expect(formatCell(12.345, revenue, hours)).toBe('12.3 h');
    const money = { ...config, tableColumnFormats: { revenue: { spec: { style: 'currency', currencyCode: 'INR' } } } };
    expect(formatCell(1234567, revenue, money)).toBe('₹12,34,567');
    const [date] = tableColumns(['day'], [{ day: '2026-01-01T00:00:00' }], {});
    expect(formatCell('2026-01-01T00:00:00', date, {})).toBe('1 Jan 2026');
    expect(formatCell(null, revenue, config)).toBe('');
  });

  it("reads a metric by the dataset's own pattern unless the chart chose a format", () => {
    const [, revenue] = tableColumns(['region', 'revenue'], REGIONS, config);
    const inr = { locale: 'en-IN', currency: 'INR' };
    // Revenue saved on the dataset as "$,.0f": the workspace currency, no paise.
    expect(formatCell(9841500.63, revenue, config, { ...inr, metricFormats: { revenue: '$,.0f' } })).toBe('₹98,41,501');
    // "revenue__sum" (a grouped column also measured) finds the pattern by its base.
    const [summed] = tableColumns(['revenue__sum'], [{ revenue__sum: 0.4 }], {});
    expect(formatCell(0.4, summed, {}, { metricFormats: { revenue: '.1%' } })).toBe('40.0%');
    // A number format chosen on the chart wins over the dataset's.
    expect(formatCell(1234, revenue, { ...config, yFormat: 'number' }, { metricFormats: { revenue: '$,.0f' } })).toBe(
      '1,234'
    );
    // No pattern: a plain number, as before.
    expect(formatCell(9841500.63, revenue, config, inr)).toBe('98,41,500.63');
  });

  it('sorts ascending, descending, then not at all, blanks last', () => {
    const [region, revenue] = tableColumns(['region', 'revenue'], REGIONS, config);
    expect(sortRows(REGIONS, revenue, 'desc')[0].region).toBe('North America');
    expect(sortRows(REGIONS, region, 'asc')[0].region).toBe('Africa');
    expect(sortRows([{ revenue: null }, { revenue: 2 }], revenue, 'asc')[0].revenue).toBe(2);
    expect(nextSort(null, 'revenue')).toEqual({ key: 'revenue', dir: 'asc' });
    expect(nextSort({ key: 'revenue', dir: 'asc' }, 'revenue')).toEqual({ key: 'revenue', dir: 'desc' });
    expect(nextSort({ key: 'revenue', dir: 'desc' }, 'revenue')).toBeNull();
  });

  it('searches the shown text and totals the way each column aggregates', () => {
    const columns = tableColumns(['region', 'revenue'], REGIONS, config);
    const read = (row: Row, column: (typeof columns)[number]) => formatCell(row[column.key], column, config);
    expect(searchRows(REGIONS, columns, 'america', read)).toHaveLength(2);
    expect(searchRows(REGIONS, columns, '877,5', read)).toHaveLength(1);
    expect(totalsRow(REGIONS, columns, config, false)).toEqual({ revenue: 4189380 });
    expect(totalsRow(REGIONS, columns, { ...config, tableTotals: { revenue: 'max' } }, false)).toEqual({
      revenue: 973230
    });
    expect(combine([2, 4], 'avg')).toBe(3);
    expect(combine([], 'sum')).toBeNull();
  });

  it('leaves a percent column out of the totals unless tableTotals asks for it', () => {
    const rates = [
      { region: 'North', return_rate: 0.052 },
      { region: 'South', return_rate: 0.053 }
    ];
    const measured = { dimensions: ['region'], y: ['return_rate'] };
    const percent = { ...measured, tableColumnFormats: { return_rate: { spec: { style: 'percent' } } } };
    const columns = tableColumns(['region', 'return_rate'], rates, percent);
    expect(totalsRow(rates, columns, percent, false)).toEqual({});
    expect(totalsRow(rates, columns, { ...percent, tableTotals: { return_rate: 'avg' } }, false)).toEqual({
      return_rate: 0.0525
    });
    const chartPercent = { ...measured, yFormat: 'percent' };
    expect(totalsRow(rates, tableColumns(['region', 'return_rate'], rates, chartPercent), chartPercent, false)).toEqual(
      {}
    );
  });

  it("leaves the reply's notAdditive measures (ratios, averages) out of the totals", () => {
    const rates = [
      { region: 'North', margin_pct: 0.25 },
      { region: 'South', margin_pct: 0.5 }
    ];
    const config = { dimensions: ['region'], y: ['margin_pct'] };
    const columns = tableColumns(['region', 'margin_pct'], rates, config);
    expect(totalsRow(rates, columns, config, false)).toEqual({ margin_pct: 0.75 });
    expect(totalsRow(rates, columns, config, false, ['margin_pct'])).toEqual({});
    expect(totalsRow(rates, columns, { ...config, tableTotals: { margin_pct: 'avg' } }, false, ['margin_pct'])).toEqual(
      {
        margin_pct: 0.375
      }
    );
  });
});

describe('pivot model', () => {
  const rows: Row[] = [
    { region: 'Europe', city: 'Berlin', quarter: 'Q1', revenue: 10 },
    { region: 'Europe', city: 'Paris', quarter: 'Q2', revenue: 30 },
    { region: 'Africa', city: 'Lagos', quarter: 'Q1', revenue: 5 },
    { region: 'Africa', city: 'Lagos', quarter: 'Q2', revenue: 15 }
  ];
  const columns = ['region', 'city', 'quarter', 'revenue'];
  const config = { pivotRows: ['region', 'city'], pivotColumns: ['quarter'], y: ['revenue'] };

  it('nests rows by name with subtotals, a Total column and a Total row', () => {
    const model = buildPivot(rows, columns, config);
    expect(model.rowHeader).toBe('region / city');
    expect(model.columns.map((column) => (column.total ? 'Total' : column.path.join()))).toEqual(['Q1', 'Q2', 'Total']);
    expect(model.rows.map((row) => [row.depth, row.label, row.cells])).toEqual([
      [0, 'Africa', [5, 15, 20]],
      [1, 'Lagos', [5, 15, 20]],
      [0, 'Europe', [10, 30, 40]],
      [1, 'Berlin', [10, null, 10]],
      [1, 'Paris', [null, 30, 30]],
      [0, 'Total', [15, 45, 60]]
    ]);
    expect(headerSpans(model.columns, 0)).toEqual([
      { label: 'Q1', span: 1 },
      { label: 'Q2', span: 1 },
      { label: 'Total', span: 1 }
    ]);
  });

  it('shows a ratio only where one row gives it: its subtotals and totals stay blank', () => {
    const ratios = rows.map((row) => ({ ...row, margin: Number(row.revenue) / 100 }));
    const model = buildPivot(ratios, [...columns, 'margin'], { ...config, y: ['margin'] }, undefined, undefined, [
      'margin'
    ]);
    expect(model.rows.map((row) => [row.label, row.cells])).toEqual([
      ['Africa', [0.05, 0.15, null]],
      ['Lagos', [0.05, 0.15, null]],
      ['Europe', [0.1, 0.3, null]],
      ['Berlin', [0.1, null, 0.1]],
      ['Paris', [null, 0.3, 0.3]],
      ['Total', [null, null, null]]
    ]);
  });

  it('folds groups shut, sorts by total and shows shares', () => {
    const shut = buildPivot(rows, columns, config, new Set(['Europe']));
    expect(shut.rows.map((row) => row.label)).toEqual(['Africa', 'Lagos', 'Europe', 'Total']);
    const byTotal = buildPivot(rows, columns, {
      ...config,
      pivotSortBy: 'total',
      pivotSortDir: 'desc',
      pivotShowSubtotals: false
    });
    expect(byTotal.rows[0]).toMatchObject({ label: 'Europe', cells: [null, null, null] });
    const shares = buildPivot(rows, columns, {
      ...config,
      pivotValueDisplay: 'total_pct',
      pivotShowColumnTotals: false
    });
    expect(shares.share).toBe(true);
    expect(shares.rows[0].cells[2]).toBeCloseTo(20 / 60);
    expect(shares.rows.at(-1)?.label).toBe('Paris');
  });

  it('draws a single grid with one row field and no column fields', () => {
    const model = buildPivot(REGIONS, ['region', 'revenue'], { pivotRows: ['region'], y: ['revenue'] });
    expect(model.columns).toHaveLength(1);
    expect(model.rows.map((row) => row.label)).toEqual([
      'Africa',
      'Asia Pacific',
      'Europe',
      'Latin America',
      'Middle East',
      'North America',
      'Total'
    ]);
    expect(model.rows.at(-1)?.cells).toEqual([4189380]);
  });
});

describe('Big Number model', () => {
  const ctx = (config: Record<string, unknown>) => ({
    chartType: 'big_number',
    rows: REGIONS,
    columns: ['region', 'revenue'],
    config,
    theme: LIGHT_CHART_THEME
  });

  it('shows the last row in Compact with the change from the row before', () => {
    const model = bigNumberModel(ctx({ y: ['revenue'], x: 'region' }));
    expect(model.value).toBe('486.8K');
    expect(model.label).toBe('revenue');
    // Middle East (486,810) against Asia Pacific (779,190).
    expect(model.delta).toEqual({ text: '↘ −37.5%', tone: 'bad', against: 'vs Asia Pacific' });
    expect(model.spark?.values).toHaveLength(6);
  });

  it('writes falls with the true minus and colours them by "Positive is good"', () => {
    const rows = REGIONS.slice(0, 3);
    const model = bigNumberModel({ ...ctx({ y: ['revenue'], x: 'region' }), rows });
    expect(model.delta).toEqual({ text: '↘ −16.9%', tone: 'bad', against: 'vs Latin America' });
    const flipped = bigNumberModel({
      ...ctx({ y: ['revenue'], x: 'region', bigNumberPositiveIsGood: false, bigNumberDeltaFormat: 'absolute' }),
      rows
    });
    expect(flipped.delta).toEqual({ text: '↘ −99K', tone: 'good', against: 'vs Latin America' });
  });

  it('reads prefix, suffix, decimals, target progress and a typed comparison', () => {
    const model = bigNumberModel({
      ...ctx({
        y: ['revenue'],
        yFormat: 'number',
        bigNumberPrefix: '~',
        bigNumberSuffix: ' units',
        bigNumberDecimals: 0,
        bigNumberComparisonMode: 'manual',
        bigNumberComparisonValue: 400000,
        bigNumberShowProgress: true,
        bigNumberTarget: 1000000
      }),
      rows: [{ revenue: 486810 }],
      columns: ['revenue']
    });
    expect(model.value).toBe('~486,810 units');
    expect(model.delta?.text).toBe('↗ +21.7%');
    expect(model.delta?.against).toBe('vs 400,000');
    expect(model.progress).toEqual({ share: 0.48681, text: '49% of the 1,000,000 target' });
    expect(model.spark).toBeNull();
  });

  it('compares a month part-way through with the same days of the month before', () => {
    const rows = [
      { order_date: '2026-11-01T00:00:00', orders: 4211 },
      { order_date: '2026-12-01T00:00:00', orders: 2952 }
    ];
    const config = { y: ['orders'], x: 'order_date', timeGrains: { order_date: 'month' }, yFormat: 'number' };
    const base = { ...ctx(config), rows, columns: ['order_date', 'orders'] };
    // Without it, all of November against 25 days of December.
    expect(bigNumberModel(base).delta).toEqual({ text: '↘ −29.9%', tone: 'bad', against: 'vs Nov 26' });
    const toDate = readPeriodToDate({ through: '2026-12-25', from: '2026-11-01', to: '2026-11-25', previous: 3493 });
    expect(bigNumberModel({ ...base, periodToDate: toDate }).delta).toEqual({
      text: '↘ −15.5%',
      tone: 'bad',
      against: 'vs 1-25 Nov'
    });
    expect(readPeriodToDate({ through: '2026-12-25', previous: 'n/a' })).toBeNull();
  });

  it('writes the matching days short, with the year only when it differs', () => {
    expect(dayRange('2026-11-01', '2026-11-25', '2026-12-25')).toBe('1-25 Nov');
    expect(dayRange('2026-07-01', '2026-08-25', '2026-11-25')).toBe('1 Jul-25 Aug');
    expect(dayRange('2025-01-01', '2025-12-25', '2026-12-25')).toBe('1 Jan-25 Dec 2025');
    // one day is named once, not "1-1 Nov"
    expect(dayRange('2026-11-01', '2026-11-01', '2026-12-01')).toBe('1 Nov');
  });
});
