import { describe, expect, it } from 'vitest';
import {
  exportState,
  fileNameFrom,
  gridScale,
  IPrintBox,
  layoutPages,
  paginate,
  place,
  readChoices,
  requestValues,
  rowsIn,
  sheetOf
} from './exports-logic';

const box = (key: string, x: number, y: number, w: number, h: number): IPrintBox => ({ key, x, y, w, h });

describe('the dialog choices', () => {
  it('fall back to the defaults, one value at a time', () => {
    expect(readChoices(null)).toEqual({
      paper: 'a4',
      orientation: 'landscape',
      colors: 'theme',
      cover: true,
      filtersInWords: true
    });
    expect(readChoices('{"paper":"letter","orientation":"sideways","colors":"light","filtersInWords":false}')).toEqual({
      paper: 'letter',
      orientation: 'landscape',
      colors: 'light',
      cover: true,
      filtersInWords: false
    });
    expect(readChoices('not json').paper).toBe('a4');
  });
});

describe('the values a download sends', () => {
  const filter = { kind: 'multi_value', hidden: false, locked: false, editable: true, required: false };
  it('are the picks, else the defaults, without empty ones (as the tiles send them)', () => {
    const filters = [
      { ...filter, key: 'region', default: ['Europe'] },
      { ...filter, key: 'category' },
      { ...filter, key: 'fixed', locked: true, default: 'A' }
    ];
    expect(requestValues(filters, {})).toEqual({ region: ['Europe'], fixed: 'A' });
    expect(requestValues(filters, { region: ['Asia'], category: [], fixed: 'B' })).toEqual({
      region: ['Asia'],
      fixed: 'A'
    });
  });
});

describe('sheets', () => {
  it('are the paper less 12 mm margins, turned for landscape', () => {
    const a4 = sheetOf('a4', 'landscape');
    expect(Math.round(a4.width)).toBe(1123);
    expect(Math.round(a4.height)).toBe(794);
    expect(Math.round(a4.margin)).toBe(45);
    const letter = sheetOf('letter', 'portrait');
    expect(Math.round(letter.width)).toBe(816);
    expect(Math.round(letter.bodyHeight)).toBe(Math.round(1056 - 2 * letter.margin));
  });

  it('scale the screen grid to the page width', () => {
    const scale = gridScale(620);
    expect(scale.rowHeight).toBeCloseTo(23);
    expect(scale.gap).toBeCloseTo(6);
    expect(scale.column * 12 + 11 * scale.gap).toBeCloseTo(620);
    expect(place(box('a', 6, 2, 6, 3), scale)).toEqual({
      key: 'a',
      left: 6 * (scale.column + scale.gap),
      top: 2 * (23 + 6),
      width: 6 * scale.column + 5 * scale.gap,
      height: 3 * 23 + 2 * 6
    });
    expect(rowsIn(100, scale)).toBe(3);
  });
});

describe('pages', () => {
  it('never split a tile: a page ends above the first tile that would cross its bottom', () => {
    const tiles = [box('a', 0, 0, 6, 6), box('b', 6, 0, 6, 4), box('c', 6, 4, 6, 6), box('d', 0, 10, 12, 3)];
    const pages = paginate(tiles, 8);
    // c would cross row 8, so page 1 ends above it; on page 2, d would cross c's row 4 + 8
    expect(pages.map((page) => page.map((tile) => tile.key))).toEqual([['a', 'b'], ['c'], ['d']]);
    expect(pages[1][0].y).toBe(0);
    // with room for 10 rows, c fits on the first page
    expect(paginate(tiles, 10).map((page) => page.map((tile) => tile.key))).toEqual([['a', 'b', 'c'], ['d']]);
  });

  it('shorten a tile taller than a page to the page', () => {
    const pages = paginate([box('tall', 0, 0, 12, 30), box('next', 0, 30, 12, 2)], 10);
    expect(pages).toEqual([[box('tall', 0, 0, 12, 10)], [box('next', 0, 0, 12, 2)]]);
  });

  it('start each tab on a new page, leave out empty tabs, add the cover and stop at the limit', () => {
    const sheet = sheetOf('a4', 'landscape');
    const tabs = [
      { key: null, name: 'Board', tiles: [box('a', 0, 0, 12, 4)] },
      { key: 'empty', name: 'Nothing here', tiles: [] },
      { key: 'more', name: 'More', tiles: [box('b', 0, 0, 6, 4)] }
    ];
    const options = { sheet, cover: true, filtersLine: true, tabHeadings: true, maxPages: 50 };
    const { pages, cut } = layoutPages(tabs, options);
    expect(cut).toBe(false);
    expect(pages.map((page) => (page.kind === 'cover' ? 'cover' : page.tabName))).toEqual(['cover', 'Board', 'More']);
    const long = {
      key: null,
      name: 'Board',
      tiles: Array.from({ length: 120 }, (_, i) => box(`t${i}`, 0, i * 6, 12, 6))
    };
    const limited = layoutPages([long], { ...options, cover: false, maxPages: 50 });
    expect(limited.pages).toHaveLength(50);
    expect(limited.cut).toBe(true);
  });
});

describe('file names', () => {
  it('prefer the UTF-8 form of Content-Disposition', () => {
    expect(fileNameFrom(`attachment; filename="Sales - rows.csv"; filename*=UTF-8''Ventes%20%E2%82%B9.csv`, 'x')).toBe(
      'Ventes ₹.csv'
    );
    expect(fileNameFrom('attachment; filename="Sales.pdf"', 'x')).toBe('Sales.pdf');
    expect(fileNameFrom(null, 'export.csv')).toBe('export.csv');
  });
});

describe('the export state', () => {
  it('carries the what-if values on screen', () => {
    const state = { filters: {}, cross: [], params: { discount: 0.2 } };
    expect(exportState(null, [], state, 'UTC').parameters).toEqual({ discount: 0.2 });
    expect(exportState(null, [], { filters: {}, cross: [] }, null).parameters).toEqual({});
  });

  it('carries the currency switcher pick, and no currency key without one', () => {
    const state = { filters: {}, cross: [] };
    expect(exportState(null, [], state, 'UTC', 'EUR').currency).toBe('EUR');
    expect('currency' in exportState(null, [], state, 'UTC')).toBe(false);
    expect('currency' in exportState(null, [], state, 'UTC', null)).toBe(false);
  });
});
