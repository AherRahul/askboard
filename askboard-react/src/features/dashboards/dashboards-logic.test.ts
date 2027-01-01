import { describe, expect, it } from 'vitest';
import {
  activeCount,
  canPresent,
  cardDate,
  chartCountText,
  coverOf,
  crossChipText,
  cronOf,
  decodeState,
  dmy,
  docFrom,
  encodeState,
  freeSpot,
  ICrossFilter,
  IFilterLike,
  isEmptyValue,
  isoFromDmy,
  listStateFrom,
  nearestFree,
  newKey,
  newTabName,
  pageFromView,
  paramsFrom,
  previewBody,
  readDraft,
  readingOrder,
  saveBody,
  scheduleOf,
  showingText,
  shownValue,
  tileHeight,
  toggleCross,
  updatedAgo,
  valueSummary,
  viewStateOf
} from './dashboards-logic';

describe('the list address', () => {
  it('reads defaults from an empty address and writes nothing back', () => {
    const state = listStateFrom(new URLSearchParams());
    expect(state).toEqual({ q: '', sort: '-updated_at', scope: 'all', view: null, page: 1 });
    expect(paramsFrom(state).toString()).toBe('');
  });

  it('keeps known values and drops unknown ones', () => {
    const state = listStateFrom(new URLSearchParams('q=sales&sort=name&scope=archived&view=list&page=3'));
    expect(state).toEqual({ q: 'sales', sort: 'name', scope: 'archived', view: 'list', page: 3 });
    expect(listStateFrom(new URLSearchParams('sort=bogus&scope=x&view=tiles&page=-2'))).toEqual({
      q: '',
      sort: '-updated_at',
      scope: 'all',
      view: null,
      page: 1
    });
  });

  it('round-trips through the address', () => {
    const state = listStateFrom(new URLSearchParams('q=a b&scope=favorites&page=2'));
    expect(listStateFrom(paramsFrom(state))).toEqual(state);
  });
});

describe('list text', () => {
  it('says what the page shows', () => {
    expect(showingText(1, 0)).toBe('0-0 of 0 boards');
    expect(showingText(1, 1)).toBe('1-1 of 1 boards');
    expect(showingText(2, 11)).toBe('9-11 of 11 boards');
  });

  it('counts charts', () => {
    expect(chartCountText(0)).toBe('0 charts');
    expect(chartCountText(1)).toBe('1 chart');
    expect(chartCountText(8)).toBe('8 charts');
  });

  it('writes card dates as dd-mm-yyyy HH:mm in local time', () => {
    const local = new Date(2026, 11, 21, 21, 8).toISOString();
    expect(cardDate(local)).toBe('21-12-2026 21:08');
    expect(cardDate('not a date')).toBe('');
  });

  it('says how long ago a tile updated', () => {
    const now = Date.parse('2026-12-23T12:00:00Z');
    expect(updatedAgo(null, now)).toBe('');
    expect(updatedAgo('2026-12-23T11:59:40Z', now)).toBe('Updated just now');
    expect(updatedAgo('2026-12-23T11:54:00Z', now)).toBe('Updated 6 min ago');
    expect(updatedAgo('2026-12-23T09:00:00Z', now)).toBe('Updated 3 h ago');
    expect(updatedAgo('2026-12-22T11:00:00Z', now)).toBe('Updated 1 day ago');
    expect(updatedAgo('2026-12-20T11:00:00Z', now)).toBe('Updated 3 days ago');
  });
});

describe('the grid', () => {
  it('places a new tile top-left first, then right, then below', () => {
    expect(freeSpot([], 6, 6)).toEqual({ x: 0, y: 0 });
    expect(freeSpot([{ x: 0, y: 0, w: 6, h: 6 }], 6, 6)).toEqual({ x: 6, y: 0 });
    const full = [
      { x: 0, y: 0, w: 6, h: 6 },
      { x: 6, y: 0, w: 6, h: 6 }
    ];
    expect(freeSpot(full, 6, 6)).toEqual({ x: 0, y: 6 });
    // A gap big enough is used before the bottom.
    expect(
      freeSpot(
        [
          { x: 0, y: 0, w: 12, h: 2 },
          { x: 0, y: 2, w: 3, h: 3 }
        ],
        3,
        3
      )
    ).toEqual({ x: 3, y: 2 });
  });

  it('moves an overlapping tile to the nearest free cell', () => {
    const items = [{ x: 0, y: 0, w: 6, h: 4 }];
    expect(nearestFree(items, { x: 8, y: 0, w: 4, h: 4 })).toEqual({ x: 8, y: 0 });
    expect(nearestFree(items, { x: 4, y: 0, w: 4, h: 4 })).toEqual({ x: 6, y: 0 });
    expect(nearestFree([{ x: 0, y: 0, w: 12, h: 4 }], { x: 3, y: 1, w: 4, h: 2 })).toEqual({ x: 3, y: 4 });
  });

  it('orders tiles by row, then column', () => {
    const order = readingOrder([
      { id: 'c', x: 6, y: 4, w: 6, h: 2 },
      { id: 'b', x: 6, y: 0, w: 6, h: 2 },
      { id: 'a', x: 0, y: 0, w: 6, h: 2 }
    ]);
    expect(order.map((t) => t.id)).toEqual(['a', 'b', 'c']);
  });

  it('measures tile height with the gaps between rows', () => {
    expect(tileHeight(1)).toBe(46);
    expect(tileHeight(6)).toBe(6 * 46 + 5 * 12);
  });

  it('makes keys that are not taken, and the first free tab name', () => {
    const taken = ['aaaaaaaa'];
    const key = newKey(taken);
    expect(key).toMatch(/^[a-z0-9]{8}$/);
    expect(taken).not.toContain(key);
    expect(newTabName([])).toBe('Tab 1');
    expect(newTabName(['Tab 1', 'Tab 3'])).toBe('Tab 2');
  });
});

const DOCUMENT = {
  dashboard: { name: 'Sales', description: null },
  settings: { theme: 'ocean' },
  tabs: [{ key: 't1', name: 'Detail' }],
  layout_items: [
    { item_key: 'k1', tab: null, kind: 'chart', chart_id: 7, title_override: null, x: 0, y: 0, w: 6, h: 6, config: {} },
    { item_key: 'k2', kind: 'text', x: 6, y: 0, w: 6, h: 3, config: { markdown: 'Hi' } }
  ],
  filters: [
    {
      key: 'region',
      name: 'Region',
      kind: 'odd_kind',
      dataset_id: 3,
      column: 'region',
      required: false,
      hidden: false,
      locked: false,
      editable: true,
      options: [],
      searchable: true,
      targets: ['k1']
    }
  ]
};

describe('the editable document', () => {
  it('copies a document reply and fills the optional fields', () => {
    const doc = docFrom(DOCUMENT);
    expect(doc.items[1]).toMatchObject({ item_key: 'k2', tab: null, chart_id: null, title_override: null });
    expect(doc.filters[0]).toMatchObject({ kind: 'multi_value', default: null, dependency: null });
  });

  it('builds the save body with ref_id and a fallback name', () => {
    const doc = { ...docFrom(DOCUMENT), name: '  ', description: '  ' };
    const body = saveBody(doc, 4, true);
    expect(body.base_version).toBe(4);
    expect(body.name).toBe('Untitled board');
    expect(body.description).toBeNull();
    expect(body.publish).toBe(true);
    expect(body.layout_items[0]).toMatchObject({ item_key: 'k1', ref_id: 7 });
    expect(body.filters[0]).toMatchObject({ key: 'region', applies_to: 'dashboard' });
  });

  it('reads a stored draft only when it has the right shape', () => {
    expect(readDraft(null)).toBeNull();
    expect(readDraft('{oops')).toBeNull();
    expect(readDraft(JSON.stringify({ baseVersion: 'x', doc: { items: [] } }))).toBeNull();
    const stored = readDraft(JSON.stringify({ baseVersion: 2, savedAt: 'now', doc: docFrom(DOCUMENT) }));
    expect(stored?.baseVersion).toBe(2);
    expect(stored?.doc.items).toHaveLength(2);
  });
});

describe('filter values', () => {
  it('converts between dd-mm-yyyy and ISO dates', () => {
    expect(dmy('2026-10-01')).toBe('01-10-2026');
    expect(dmy(undefined)).toBe('');
    expect(isoFromDmy('1-10-2026')).toBe('2026-10-01');
    expect(isoFromDmy('31-02-2026')).toBeNull();
    expect(isoFromDmy('2026-10-01')).toBeNull();
  });

  it('treats empty values as All', () => {
    for (const value of [null, undefined, '', [], {}, { preset: 'all_time' }, { from: '', to: null }]) {
      expect(isEmptyValue(value)).toBe(true);
    }
    for (const value of [0, ['a'], { preset: 'today' }, { min: 0 }]) expect(isEmptyValue(value)).toBe(false);
  });

  it('summarises each kind of value for its chip', () => {
    expect(valueSummary('multi_value', [])).toBe('All');
    expect(valueSummary('multi_value', ['Europe'])).toBe('Europe');
    expect(valueSummary('multi_value', ['Europe', 'Asia', 'Africa'])).toBe('Europe +2');
    expect(valueSummary('single_value', 'North')).toBe('North');
    expect(valueSummary('date_range', { preset: 'last_30_days' })).toBe('Last 30 days');
    expect(valueSummary('date_range', 'this_month')).toBe('This month');
    expect(valueSummary('date_range', { from: '2026-10-01', to: '2026-12-31' })).toBe('01-10-2026 - 31-12-2026');
    expect(valueSummary('date_range', { from: '2026-10-01' })).toBe('From 01-10-2026');
    expect(valueSummary('date_range', { to: '2026-12-31' })).toBe('Until 31-12-2026');
    expect(valueSummary('numeric_range', { min: 10, max: 50 }, 'en-US')).toBe('10 - 50');
    expect(valueSummary('numeric_range', { min: 10 }, 'en-US')).toBe('≥ 10');
    expect(valueSummary('numeric_range', { max: 50 }, 'en-US')).toBe('≤ 50');
  });

  const filter = (patch: Partial<IFilterLike> = {}): IFilterLike => ({
    key: 'region',
    kind: 'multi_value',
    default: ['North'],
    hidden: false,
    locked: false,
    editable: true,
    required: false,
    ...patch
  });

  it('shows the pick, else the default; locked and hidden filters always use the default', () => {
    expect(shownValue(filter(), {})).toEqual(['North']);
    expect(shownValue(filter(), { region: ['South'] })).toEqual(['South']);
    expect(shownValue(filter(), { region: [] })).toEqual([]);
    expect(shownValue(filter({ required: true }), { region: [] })).toEqual(['North']);
    expect(shownValue(filter({ locked: true }), { region: ['South'] })).toEqual(['North']);
    expect(shownValue(filter({ hidden: true }), { region: ['South'] })).toEqual(['North']);
    expect(shownValue(filter({ editable: false }), { region: ['South'] })).toEqual(['North']);
  });

  it('counts the filters that narrow the page, plus cross-filters', () => {
    const filters = [filter(), filter({ key: 'city', default: null }), filter({ key: 'secret', hidden: true })];
    expect(activeCount(filters, {}, 0)).toBe(1);
    expect(activeCount(filters, { city: ['Pune'] }, 2)).toBe(4);
  });
});

describe('cross-filters', () => {
  const pick = (value: unknown, source = 'k1', column = 'region'): ICrossFilter => ({
    source_key: source,
    column,
    label: 'Region',
    value
  });

  it('adds, replaces and removes a tile’s cross-filter', () => {
    let list = toggleCross([], pick('North'), false);
    expect(list).toEqual([pick('North')]);
    list = toggleCross(list, pick('South'), false);
    expect(list).toEqual([pick('South')]);
    list = toggleCross(list, pick('South'), false);
    expect(list).toEqual([]);
  });

  it('builds a list with Ctrl+click and keeps other tiles’ cross-filters', () => {
    let list = toggleCross([pick('A', 'k2')], pick('North'), true);
    list = toggleCross(list, pick('South'), true);
    expect(list[1].value).toEqual(['North', 'South']);
    list = toggleCross(list, pick('North'), true);
    expect(list[1].value).toBe('South');
    list = toggleCross(list, pick('South'), true);
    expect(list).toEqual([pick('A', 'k2')]);
  });

  it('writes the chip text', () => {
    expect(crossChipText(pick('UPI'), 'Orders by payment method')).toBe('Region = UPI · from Orders by payment method');
    expect(crossChipText(pick(['A', 'B']), 'X')).toBe('Region = A, B · from X');
  });
});

describe('the address state', () => {
  it('leaves the address empty when nothing is picked', () => {
    expect(encodeState({ filters: {}, cross: [] })).toBeNull();
    expect(decodeState(null)).toEqual({ filters: {}, cross: [] });
  });

  it('round-trips filters and cross-filters, including non-ASCII text', () => {
    const state = {
      filters: { city: ['Pune', 'Zürich'], date: { preset: 'last_7_days' } },
      cross: [{ source_key: 'k1', column: 'region', label: 'Region', value: 'Nord' }]
    };
    const encoded = encodeState(state);
    expect(encoded).toMatch(/^[A-Za-z0-9_-]+$/);
    expect(decodeState(encoded)).toEqual(state);
  });

  it('ignores a damaged address', () => {
    expect(decodeState('%%%')).toEqual({ filters: {}, cross: [] });
    const bad = btoa(JSON.stringify({ f: [1], c: [{ nope: true }], p: ['x'] }));
    expect(decodeState(bad)).toEqual({ filters: {}, cross: [] });
  });

  it('carries what-if values, alone or with filters', () => {
    const only = { filters: {}, cross: [], params: { discount: 0.2 } };
    expect(decodeState(encodeState(only))).toEqual(only);
    const both = { filters: { region: ['Europe'] }, cross: [], params: { region: 'Asia' } };
    expect(decodeState(encodeState(both))).toEqual(both);
    expect(encodeState({ filters: {}, cross: [], params: {} })).toBeNull();
  });
});

describe('refresh schedules', () => {
  it('turns each choice into cron and back', () => {
    expect(cronOf({ often: '15m', at: '06:00', cron: '' })).toBe('*/15 * * * *');
    expect(cronOf({ often: 'hour', at: '06:00', cron: '' })).toBe('0 * * * *');
    expect(cronOf({ often: 'day', at: '07:30', cron: '' })).toBe('30 7 * * *');
    expect(cronOf({ often: 'weekday', at: '18:05', cron: '' })).toBe('5 18 * * 1-5');
    expect(cronOf({ often: 'custom', at: '', cron: ' 0 */2 * * * ' })).toBe('0 */2 * * *');
    expect(scheduleOf('30 7 * * *')).toMatchObject({ often: 'day', at: '07:30' });
    expect(scheduleOf('5 18 * * 1-5')).toMatchObject({ often: 'weekday', at: '18:05' });
    expect(scheduleOf('*/30 * * * *').often).toBe('30m');
    expect(scheduleOf('0 */2 * * *')).toMatchObject({ often: 'custom', cron: '0 */2 * * *' });
    expect(scheduleOf(null).often).toBe('hour');
  });
});

describe('settings and saved views', () => {
  it('reads the cover page settings', () => {
    expect(coverOf({})).toEqual({ enabled: false, subtitle: '', showAgenda: true });
    expect(coverOf({ cover: { enabled: true, subtitle: 'Q4', show_agenda: false } })).toEqual({
      enabled: true,
      subtitle: 'Q4',
      showAgenda: false
    });
  });

  it('allows presentation mode with a cover page or a second tab', () => {
    expect(canPresent({}, 0)).toBe(false);
    expect(canPresent({}, 1)).toBe(true);
    expect(canPresent({ cover: { enabled: true } }, 0)).toBe(true);
  });

  it('stores and restores a view', () => {
    const state = { filters: { region: ['North'] }, cross: [{ source_key: 'k1', column: 'c', label: 'C', value: 1 }] };
    const stored = viewStateOf(state, 't1');
    expect(stored).toEqual({ tab: 't1', filters: state.filters, cross_filters: state.cross, parameters: {} });
    expect(pageFromView(stored)).toEqual({ tab: 't1', state });
    expect(pageFromView({ tab: '', filters: 'x', cross_filters: [null] })).toEqual({
      tab: null,
      state: { filters: {}, cross: [] }
    });
  });

  it('keeps what-if values in a view', () => {
    const state = { filters: {}, cross: [], params: { discount: 0.3 } };
    const stored = viewStateOf(state, null);
    expect(stored.parameters).toEqual({ discount: 0.3 });
    expect(pageFromView(stored)).toEqual({ tab: null, state });
  });

  it('sends the unsaved parameters with the editor data calls', () => {
    const doc = docFrom({ dashboard: { name: 'A' }, settings: {}, tabs: [], layout_items: [], filters: [] });
    expect(previewBody(doc).settings).toEqual({ parameters: [] });
    const withParams = { ...doc, settings: { parameters: [{ key: 'd' }] } };
    expect(previewBody(withParams).settings).toEqual({ parameters: [{ key: 'd' }] });
  });
});
