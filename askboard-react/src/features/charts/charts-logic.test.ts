import { describe, expect, it } from 'vitest';
import type { ChartType, Slot } from './charts-api';
import {
  addToSlot,
  dateDimensions,
  dateRangeText,
  defaultDateFilter,
  fieldsFrom,
  FILL_IN,
  hasDateRange,
  IField,
  isEmptyFilter,
  keepKnownColumns,
  listStateFrom,
  modeText,
  paramsFrom,
  placedColumns,
  querySignature,
  removeFromSlot,
  setAggregation,
  setSlot,
  showingText,
  slotValues,
  stableKey,
  switchType,
  toCsv,
  updatedText,
  usageText,
  usedText,
  visibleSlots,
  waitingNotice,
  withoutEmptyFilters,
  withShownGrains
} from './charts-logic';

// ── Fixtures: the registry entries as GET /charts/types sends them ──

function slot(partial: Partial<Slot> & Pick<Slot, 'key' | 'kind'>): Slot {
  return {
    path: partial.key.split('.')[0],
    label: partial.key,
    required: false,
    multiple: false,
    message: null,
    noun: '',
    needs: null,
    role: null,
    aria: '',
    placeholder: '',
    helper: '',
    helper_filled: '',
    max_items: null,
    mode: null,
    shown_after: null,
    ...partial
  };
}

function chartType(partial: Partial<ChartType> & Pick<ChartType, 'key' | 'slots'>): ChartType {
  return {
    name: partial.key,
    category: 'Ranking',
    description: '',
    row_limit: 500,
    batch: 'A',
    hint: 'Add an X axis field and a Y metric.',
    initial: {},
    featured: false,
    query_mode: 'aggregate',
    day_grain: false,
    min_measures: 0,
    extra_messages: {},
    ...partial
  };
}

const BAR = chartType({
  key: 'bar',
  name: 'Bar',
  initial: { showGrid: true, barWidth: 0.7 },
  slots: [
    slot({ key: 'x', kind: 'dimension', required: true, noun: 'X axis' }),
    slot({ key: 'y', kind: 'metric', required: true, multiple: true, noun: 'Y metric' }),
    slot({ key: 'series', kind: 'dimension' })
  ]
});

const GAUGE = chartType({
  key: 'gauge',
  name: 'Gauge',
  hint: 'Add the value field.',
  initial: { gaugeShowTarget: true },
  slots: [
    slot({ key: 'y.0', kind: 'metric', required: true, noun: 'value' }),
    slot({ key: 'y.1', kind: 'metric', shown_after: 'y.0' })
  ]
});

const TABLE = chartType({
  key: 'table',
  name: 'Table',
  query_mode: 'table',
  hint: 'Add the dimension and metric fields.',
  initial: { queryMode: 'aggregate', showSummaryRow: true },
  slots: [
    slot({ key: 'dimensions', kind: 'dimension', multiple: true, mode: 'aggregate' }),
    slot({ key: 'y', kind: 'metric', multiple: true, mode: 'aggregate' }),
    slot({ key: 'rawColumns', kind: 'dimension', multiple: true, mode: 'raw' }),
    slot({ key: 'drillthroughColumns', kind: 'dimension', multiple: true })
  ]
});

const CALENDAR = chartType({
  key: 'calendar_heatmap',
  day_grain: true,
  slots: [slot({ key: 'x', kind: 'dimension', required: true }), slot({ key: 'y', kind: 'metric', required: true })]
});

const FIELDS: IField[] = [
  { name: 'order_date', label: 'order_date', kind: 'date', formula: false },
  { name: 'region', label: 'region', kind: 'text', formula: false },
  { name: 'revenue', label: 'revenue', kind: 'number', formula: false }
];

// ── The list ──

describe('the list address', () => {
  it('reads defaults for anything unknown and writes only what differs', () => {
    const state = listStateFrom(new URLSearchParams('sort=bogus&scope=nope&page=-2&view=tiles'));
    expect(state).toEqual({ q: '', sort: '-updated_at', type: '', scope: 'all', view: null, page: 1 });
    expect(paramsFrom(state).toString()).toBe('');
    const busy = listStateFrom(new URLSearchParams('q=rev&sort=name&type=bar&scope=mine&view=list&page=3'));
    expect(paramsFrom(busy).toString()).toBe('q=rev&sort=name&type=bar&scope=mine&view=list&page=3');
  });

  it('says what the page shows', () => {
    expect(showingText(1, 0)).toBe('0-0 of 0 charts');
    expect(showingText(1, 1)).toBe('1-1 of 1 charts');
    expect(showingText(2, 14)).toBe('11-14 of 14 charts');
  });
});

describe('card texts', () => {
  const now = Date.parse('2026-12-22T12:00:00Z');
  it('ages a date the way the cards show it', () => {
    expect(updatedText('2026-12-22T11:59:30Z', now)).toBe('Just now');
    expect(updatedText('2026-12-22T11:31:00Z', now)).toBe('29m ago');
    expect(updatedText('2026-12-22T09:00:00Z', now)).toBe('3h ago');
    expect(updatedText('2026-12-20T12:00:00Z', now)).toBe('2d ago');
    expect(updatedText('2026-11-15T12:00:00Z', now)).toBe('Nov 15');
    expect(updatedText('2025-11-15T12:00:00Z', now)).toBe('Nov 15, 2025');
  });

  it('describes usage, mode and the usage chip', () => {
    expect(usageText({ dashboards_count: 0, alerts_count: 0 })).toBe('Not on a board or in an alert');
    expect(usageText({ dashboards_count: 1, alerts_count: 0 })).toBe('On 1 board');
    expect(usageText({ dashboards_count: 2, alerts_count: 1 })).toBe('On 2 boards and in 1 alert');
    expect(usageText({ dashboards_count: 0, alerts_count: 3 })).toBe('In 3 alerts');
    expect(modeText(null)).toBe('Dataset freshness');
    expect(modeText(0)).toBe('Always fresh');
    expect(modeText(3600)).toBe('Hourly');
    expect(modeText(900)).toBe('15 min');
    expect(usedText(0)).toBe('Not used yet');
    expect(usedText(1)).toBe('Used 1 time');
    expect(usedText(2)).toBe('Used 2 times');
  });
});

// ── Columns ──

describe('fieldsFrom', () => {
  it('lists columns alphabetically, then the measures with their formulas', () => {
    const fields = fieldsFrom(
      [
        { column_name: 'revenue', label: null, data_type: 'float64', is_temporal: false, description: null },
        { column_name: 'Region', label: null, data_type: 'object', is_temporal: false, description: null },
        { column_name: 'day', label: 'Order day', data_type: 'datetime64[ns]', is_temporal: true, description: null }
      ],
      [{ metric_name: 'new_metric', label: 'COUNT(*)', description: null }],
      [
        { name: 'margin', formula: 'DIVIDE(SUM([p]), SUM([s]))', data_type: 'number', kind: 'measure' },
        { name: 'double', formula: '[revenue] * 2', data_type: 'number', kind: 'column' }
      ]
    );
    expect(fields.map((field) => [field.name, field.kind, field.formula])).toEqual([
      ['double', 'number', true],
      ['day', 'date', false],
      ['Region', 'text', false],
      ['revenue', 'number', false],
      ['new_metric', 'measure', true],
      ['margin', 'measure', true]
    ]);
  });
});

// ── Slots ──

describe('slots', () => {
  it('places one column on a single slot and many on a list slot', () => {
    let config = addToSlot({}, BAR.slots[0], 'region');
    config = addToSlot(config, BAR.slots[0], 'order_date');
    expect(config.x).toBe('order_date');
    config = addToSlot(config, BAR.slots[1], 'revenue');
    config = addToSlot(config, BAR.slots[1], 'cost');
    expect(config.y).toEqual(['revenue', 'cost']);
    expect(placedColumns(BAR, config)).toEqual(['order_date', 'revenue', 'cost']);
  });

  it('drops the aggregation of a removed metric', () => {
    let config = addToSlot({}, BAR.slots[1], 'revenue');
    config = setAggregation(config, 'revenue', 'avg');
    expect(config.metricAggregations).toEqual({ revenue: 'avg' });
    config = removeFromSlot(config, BAR.slots[1], 'revenue');
    expect(config.y).toEqual([]);
    expect(config.metricAggregations).toEqual({});
  });

  it("keeps Gauge's value and target in y, and the target needs the value", () => {
    let config = setSlot({}, GAUGE.slots[0], ['revenue']);
    expect(visibleSlots(GAUGE, config).map((item) => item.key)).toEqual(['y.0', 'y.1']);
    config = setSlot(config, GAUGE.slots[1], ['target']);
    expect(config.y).toEqual(['revenue', 'target']);
    expect(slotValues(config, 'y.1')).toEqual(['target']);
    config = setSlot(config, GAUGE.slots[0], []);
    expect(config.y).toEqual([]);
    expect(visibleSlots(GAUGE, {}).map((item) => item.key)).toEqual(['y.0']);
  });

  it("shows Table's slots by query mode", () => {
    expect(visibleSlots(TABLE, { queryMode: 'aggregate' }).map((item) => item.key)).toEqual([
      'dimensions',
      'y',
      'drillthroughColumns'
    ]);
    expect(visibleSlots(TABLE, { queryMode: 'raw' }).map((item) => item.key)).toEqual([
      'rawColumns',
      'drillthroughColumns'
    ]);
  });
});

describe('time grains', () => {
  it('gives each date dimension a grain row and sends Day when none was picked', () => {
    const config = { x: 'order_date', y: ['revenue'] };
    expect(dateDimensions(BAR, config, FIELDS)).toEqual(['order_date']);
    expect(withShownGrains(BAR, config, FIELDS).timeGrains).toEqual({ order_date: 'day' });
    expect(withShownGrains(BAR, { ...config, timeGrains: { order_date: 'month' } }, FIELDS).timeGrains).toEqual({
      order_date: 'month'
    });
    expect(dateDimensions(BAR, { x: 'region' }, FIELDS)).toEqual([]);
    expect(dateDimensions(CALENDAR, config, FIELDS)).toEqual([]);
  });
});

// ── Checks and hints ──

describe('waitingNotice', () => {
  it('names only what is still missing', () => {
    expect(waitingNotice(BAR, {}, [])).toEqual({ title: FILL_IN, lines: ['Add an X axis field and a Y metric.'] });
    expect(waitingNotice(BAR, { x: 'region' }, []).lines).toEqual(['Add the Y metric field.']);
    expect(waitingNotice(BAR, { y: ['revenue'] }, []).lines).toEqual(['Add the X axis field.']);
  });

  it("says the fields can't make the chart, with every reason, once nothing is missing", () => {
    const issues = [
      { path: 'y', code: 'wrong_kind', message: 'Y Metrics needs a number column.', severity: 'error' },
      { path: 'x', code: 'wrong_kind', message: 'X Axis needs a date column.', severity: 'error' },
      { path: 'y', code: 'wrong_kind', message: 'Y Metrics needs a number column.', severity: 'error' }
    ];
    expect(waitingNotice(BAR, { x: 'region', y: ['region'] }, issues)).toEqual({
      title: "These fields can't make a Bar chart",
      lines: ['Y Metrics needs a number column.', 'X Axis needs a date column.']
    });
  });

  it("keeps the type's hint when every slot is placed and nothing is wrong", () => {
    expect(waitingNotice(BAR, { x: 'region', y: ['revenue'] }, [])).toEqual({
      title: FILL_IN,
      lines: ['Add an X axis field and a Y metric.']
    });
  });
});

// ── Filters ──

describe('filters', () => {
  it('treats an empty value as no filter', () => {
    expect(isEmptyFilter({ column: 'region', op: '=', value: '' })).toBe(true);
    expect(isEmptyFilter({ column: 'region', op: 'in', value: [] })).toBe(true);
    expect(isEmptyFilter({ column: 'region', op: 'is_null', value: '' })).toBe(false);
    expect(isEmptyFilter({ column: 'order_date', op: 'date_range', value: { preset: 'last_30_days' } })).toBe(false);
    const config = {
      filters: [
        { column: 'order_date', op: 'date_range', value: '' },
        { column: 'region', op: '=', value: 'Europe' }
      ]
    };
    expect(withoutEmptyFilters(config).filters).toEqual([{ column: 'region', op: '=', value: 'Europe' }]);
  });

  it('picks the default date column for the automatic card', () => {
    const dates: IField[] = [...FIELDS, { name: 'shipped_at', label: 'shipped_at', kind: 'date', formula: false }];
    expect(defaultDateFilter(dates, 'shipped_at')).toEqual({ column: 'shipped_at', op: 'date_range', value: '' });
    expect(defaultDateFilter(dates, null)?.column).toBe('order_date');
    expect(defaultDateFilter(FIELDS.slice(1), null)).toBeNull();
  });

  it('reads date ranges and enables Compare to only with one', () => {
    expect(dateRangeText('')).toBe('No filter applied');
    expect(dateRangeText({ preset: 'last_90_days' })).toBe('Last 90 days');
    expect(dateRangeText({ start: '2026-01-01', end: '2026-03-31' })).toBe('2026-01-01 - 2026-03-31');
    expect(hasDateRange({ filters: [{ column: 'order_date', op: 'date_range', value: '' }] })).toBe(false);
    expect(hasDateRange({ filters: [{ column: 'order_date', op: 'date_range', value: { preset: 'today' } }] })).toBe(
      true
    );
  });
});

// ── Switching ──

describe('switchType', () => {
  it('moves dimensions and measures to the new slots and keeps shared settings', () => {
    const config = {
      x: 'region',
      y: ['revenue', 'cost'],
      series: 'channel',
      barWidth: 0.5,
      yFormat: 'currency',
      filters: [{ column: 'region', op: '=', value: 'Europe' }]
    };
    const next = switchType(BAR, TABLE, config);
    expect(next.dimensions).toEqual(['region', 'channel']);
    expect(next.y).toEqual(['revenue', 'cost']);
    expect(next.barWidth).toBeUndefined();
    expect(next.yFormat).toBe('currency');
    expect(next.queryMode).toBe('aggregate');
    expect(next.filters).toEqual(config.filters);

    const gauge = switchType(BAR, GAUGE, config);
    expect(gauge.y).toEqual(['revenue']);
    expect(gauge.gaugeShowTarget).toBe(true);
  });

  it('keeps only the columns a new source has', () => {
    const config = {
      x: 'region',
      y: ['revenue', 'cost'],
      metricAggregations: { revenue: 'sum', cost: 'avg' },
      filters: [
        { column: 'region', op: '=', value: '' },
        { column: 'channel', op: '=', value: '' }
      ]
    };
    const next = keepKnownColumns(BAR, config, new Set(['region', 'revenue']));
    expect(next.x).toBe('region');
    expect(next.y).toEqual(['revenue']);
    expect(next.metricAggregations).toEqual({ revenue: 'sum' });
    expect(next.filters).toEqual([{ column: 'region', op: '=', value: '' }]);
  });
});

// ── What runs the query again ──

describe('querySignature', () => {
  it('ignores drawing settings and empty filters', () => {
    const base = { x: 'region', y: ['revenue'], filters: [{ column: 'order_date', op: 'date_range', value: '' }] };
    const signature = querySignature(BAR, base);
    expect(querySignature(BAR, { ...base, barWidth: 0.4, title: 'Sales' })).toBe(signature);
    expect(querySignature(BAR, { ...base, filters: [] })).toBe(signature);
    expect(querySignature(BAR, { ...base, topN: 5 })).not.toBe(signature);
    expect(querySignature(BAR, { ...base, metricAggregations: { revenue: 'avg' } })).not.toBe(signature);
    // the server converts tagged money columns into "Show amounts in", so a new currency is a new query
    expect(querySignature(BAR, { ...base, currencyCode: 'EUR' })).not.toBe(signature);
  });

  it('compares configs without caring about key order', () => {
    expect(stableKey({ a: 1, b: { d: [1, { f: 2, e: 1 }], c: 0 } })).toBe(
      stableKey({ b: { c: 0, d: [1, { e: 1, f: 2 }] }, a: 1 })
    );
  });
});

describe('toCsv', () => {
  it('quotes what needs quoting and keeps the reply column order', () => {
    expect(
      toCsv(
        ['region', 'revenue'],
        [
          { revenue: 1200.5, region: 'Europe' },
          { region: 'Latin "LatAm", South', revenue: null }
        ]
      )
    ).toBe('region,revenue\r\nEurope,1200.5\r\n"Latin ""LatAm"", South",\r\n');
  });
});
