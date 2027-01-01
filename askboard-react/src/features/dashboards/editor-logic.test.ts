import { describe, expect, it } from 'vitest';
import { IEditorDoc, IEditorFilter, IEditorItem } from './dashboards-logic';
import {
  addItem,
  addTab,
  applyBoxes,
  blockDefaults,
  clampBox,
  deleteTab,
  duplicateItem,
  duplicateTab,
  filterKeyFor,
  makesLoop,
  mergeDraft,
  moveFilter,
  moveTab,
  nudgeItem,
  parseOptions,
  placeItem,
  removeFilter,
  removeItem,
  renameTab,
  setBoardCurrency,
  setNested
} from './editor-logic';

const item = (key: string, box: Partial<IEditorItem> = {}): IEditorItem => ({
  item_key: key,
  tab: null,
  kind: 'chart',
  chart_id: 1,
  title_override: null,
  x: 0,
  y: 0,
  w: 6,
  h: 6,
  config: {},
  ...box
});

const filter = (key: string, patch: Partial<IEditorFilter> = {}): IEditorFilter => ({
  key,
  name: key,
  kind: 'multi_value',
  dataset_id: 1,
  column: key,
  default: null,
  required: false,
  hidden: false,
  locked: false,
  editable: true,
  options: [],
  searchable: true,
  dependency: null,
  targets: [],
  ...patch
});

const doc = (patch: Partial<IEditorDoc> = {}): IEditorDoc => ({
  name: 'Sales',
  description: null,
  settings: {},
  tabs: [],
  items: [],
  filters: [],
  ...patch
});

describe('adding tiles', () => {
  it('places a chart at the next free 6×6 spot on its tab', () => {
    const start = doc({ items: [item('a'), item('b', { tab: 't1' })] });
    const { doc: next, key } = addItem(start, null, 'chart', 9);
    const added = next.items.find((i) => i.item_key === key);
    expect(added).toMatchObject({ kind: 'chart', chart_id: 9, x: 6, y: 0, w: 6, h: 6, tab: null });
    expect(start.items).toHaveLength(2); // the old document is untouched (undo keeps it)
  });

  it('gives blocks their own size and content, and no chart', () => {
    const { doc: next, key } = addItem(doc(), null, 'header', 5);
    expect(next.items.find((i) => i.item_key === key)).toMatchObject({
      kind: 'header',
      chart_id: null,
      w: 12,
      h: 2,
      config: blockDefaults('header')
    });
  });

  it('drops a tile where it was let go, moved off any tile there', () => {
    const start = doc({ items: [item('a')] });
    const { doc: next, key } = addItem(start, null, 'kpi', null, { x: 2, y: 0 });
    expect(next.items.find((i) => i.item_key === key)).toMatchObject({ x: 6, y: 0, w: 3, h: 3 });
  });
});

describe('moving and sizing', () => {
  it('keeps a box inside the grid and the kind’s limits', () => {
    expect(clampBox('chart', { x: 10, y: -2, w: 6, h: 1 })).toEqual({ x: 6, y: 0, w: 6, h: 2 });
    expect(clampBox('divider', { x: 0, y: 0, w: 0.4, h: 99 })).toEqual({ x: 0, y: 0, w: 1, h: 40 });
  });

  it('moves a placed tile to the nearest free space', () => {
    const start = doc({ items: [item('a'), item('b', { x: 6 })] });
    // Same row first: it slides clear of "a" to the right.
    expect(placeItem(start, 'b', { x: 3, y: 0, w: 6, h: 6 }).items[1]).toMatchObject({ x: 6, y: 0 });
    // No room on the row: the next row down where it fits.
    const wide = doc({ items: [item('a', { w: 12 }), item('b', { y: 6 })] });
    expect(placeItem(wide, 'b', { x: 0, y: 2, w: 6, h: 6 }).items[1]).toMatchObject({ x: 0, y: 6 });
  });

  it('applies the grid’s boxes', () => {
    const next = applyBoxes(doc({ items: [item('a'), item('b', { x: 6 })] }), { b: { x: 6, y: 6, w: 4, h: 3 } });
    expect(next.items[1]).toMatchObject({ x: 6, y: 6, w: 4, h: 3 });
    expect(next.items[0]).toMatchObject({ x: 0, y: 0 });
  });

  it('nudges with the arrow keys and stays put when blocked', () => {
    const start = doc({ items: [item('a', { w: 4 }), item('b', { x: 8, w: 4 })] });
    expect(nudgeItem(start, 'a', 1, 0, false).items[0].x).toBe(1);
    expect(nudgeItem(start, 'a', 0, 0, false)).toEqual(start);
    expect(nudgeItem(start, 'a', 1, 0, true).items[0].w).toBe(5);
    expect(nudgeItem(start, 'a', 5, 0, false)).toBe(start); // would overlap b
  });
});

describe('copying and removing', () => {
  it('duplicates a tile to the next free spot with its own config', () => {
    const start = doc({ items: [item('a', { config: { nested: { n: 1 } } })] });
    const { doc: next, key } = duplicateItem(start, 'a');
    const copy = next.items.find((i) => i.item_key === key)!;
    expect(copy).toMatchObject({ chart_id: 1, x: 6, y: 0 });
    (copy.config.nested as { n: number }).n = 2;
    expect((start.items[0].config.nested as { n: number }).n).toBe(1);
  });

  it('removes a tile and takes it out of filter targets', () => {
    const start = doc({ items: [item('a'), item('b', { x: 6 })], filters: [filter('f', { targets: ['a', 'b'] })] });
    const next = removeItem(start, 'a');
    expect(next.items.map((i) => i.item_key)).toEqual(['b']);
    expect(next.filters[0].targets).toEqual(['b']);
  });
});

describe('tabs', () => {
  it('adds, renames and moves tabs', () => {
    const { doc: one, key } = addTab(doc());
    expect(one.tabs).toEqual([{ key, name: 'Tab 1' }]);
    expect(renameTab(one, key, '  Detail  ').tabs[0].name).toBe('Detail');
    expect(renameTab(one, key, '   ')).toBe(one);
    const two = addTab(one).doc;
    const moved = moveTab(two, key, 1);
    expect(moved.tabs[1].key).toBe(key);
    expect(moveTab(moved, key, 1)).toBe(moved);
  });

  it('deletes a tab with its tiles', () => {
    const start = doc({
      tabs: [{ key: 't1', name: 'Detail' }],
      items: [item('a'), item('b', { tab: 't1' })],
      filters: [filter('f', { targets: ['a', 'b'] })]
    });
    const next = deleteTab(start, 't1');
    expect(next.tabs).toEqual([]);
    expect(next.items.map((i) => i.item_key)).toEqual(['a']);
    expect(next.filters[0].targets).toEqual(['a']);
  });

  it('duplicates a tab and its tiles right after it', () => {
    const start = doc({
      tabs: [
        { key: 't1', name: 'Detail' },
        { key: 't2', name: 'Other' }
      ],
      items: [item('a', { tab: 't1' })]
    });
    const { doc: next, key } = duplicateTab(start, 't1', 'Board');
    expect(next.tabs.map((t) => t.name)).toEqual(['Detail', 'Detail (copy)', 'Other']);
    const copies = next.items.filter((i) => i.tab === key);
    expect(copies).toHaveLength(1);
    expect(copies[0].item_key).not.toBe('a');
  });

  it('duplicates the first tab as the first extra tab', () => {
    const { doc: next } = duplicateTab(doc({ items: [item('a')] }), null, 'Board');
    expect(next.tabs[0].name).toBe('Board (copy)');
    expect(next.items).toHaveLength(2);
  });
});

describe('filters', () => {
  it('makes keys from column names', () => {
    expect(filterKeyFor('Order Region', [])).toBe('order_region');
    expect(filterKeyFor('region', ['region', 'region_2'])).toBe('region_3');
    expect(filterKeyFor('—', [])).toBe('filter');
  });

  it('reorders and removes filters, clearing dependencies on the removed one', () => {
    const start = doc({ filters: [filter('a'), filter('b', { dependency: 'a' })] });
    expect(moveFilter(start, 'b', -1).filters.map((f) => f.key)).toEqual(['b', 'a']);
    expect(moveFilter(start, 'a', -1)).toBe(start);
    const next = removeFilter(start, 'a');
    expect(next.filters).toEqual([filter('b')]);
  });

  it('spots dependency loops', () => {
    const start = doc({ filters: [filter('a', { dependency: 'b' }), filter('b'), filter('c')] });
    expect(makesLoop(start, 'b', 'a')).toBe(true);
    expect(makesLoop(start, 'b', 'b')).toBe(true);
    expect(makesLoop(start, 'c', 'a')).toBe(false);
    expect(makesLoop(start, 'c', null)).toBe(false);
  });

  it('parses an options list', () => {
    expect(parseOptions(' North, South ,, North,East ')).toEqual(['North', 'South', 'East']);
    expect(parseOptions('')).toEqual([]);
  });
});

describe('settings and recovery', () => {
  it('merges nested settings', () => {
    const start = doc({ settings: { cover: { enabled: true, subtitle: 'Q4' } } });
    expect(setNested(start, 'cover', { subtitle: 'Q1' }).settings.cover).toEqual({ enabled: true, subtitle: 'Q1' });
    expect(setNested(doc(), 'layout', { auto_arrange: true }).settings.layout).toEqual({ auto_arrange: true });
  });

  it("sets the board's default currency, and takes it away with null", () => {
    const set = setBoardCurrency(doc(), 'eur');
    expect(set.settings.currency).toBe('EUR');
    const cleared = setBoardCurrency(set, null);
    expect('currency' in cleared.settings).toBe(false);
    expect(setBoardCurrency(set, 'euro').settings).not.toHaveProperty('currency');
    const plain = doc();
    expect(setBoardCurrency(plain, null)).toBe(plain);
  });

  it('restores stored edits and keeps tiles only the server has, without overlaps', () => {
    const server = doc({ items: [item('a'), item('new', { x: 0, y: 0 })] });
    const stored = doc({ name: 'Edited', items: [item('a', { x: 0, w: 12 })] });
    const merged = mergeDraft(server, stored);
    expect(merged.name).toBe('Edited');
    expect(merged.items.find((i) => i.item_key === 'a')?.w).toBe(12);
    expect(merged.items.find((i) => i.item_key === 'new')).toMatchObject({ x: 0, y: 6 });
  });

  it('drops server tiles whose tab the stored copy deleted', () => {
    const server = doc({ tabs: [{ key: 't1', name: 'T' }], items: [item('x', { tab: 't1' })] });
    expect(mergeDraft(server, doc()).items).toEqual([]);
  });
});
