import { describe, expect, it } from 'vitest';
import { pageCount, pageItems, pageRange } from './paging';

describe('paging', () => {
  it('counts the rows a page shows from 1; an empty list is 0 to 0', () => {
    expect(pageRange(1, 15, 0)).toEqual({ from: 0, to: 0, total: 0 });
    expect(pageRange(1, 15, 40)).toEqual({ from: 1, to: 15, total: 40 });
    expect(pageRange(3, 15, 40)).toEqual({ from: 31, to: 40, total: 40 });
  });

  it('always has at least one page', () => {
    expect(pageCount(15, 0)).toBe(1);
    expect(pageCount(15, 40)).toBe(3);
  });

  it('shows every page up to 7, then the ends and the neighbours with gaps', () => {
    expect(pageItems(1, 5)).toEqual([1, 2, 3, 4, 5]);
    expect(pageItems(5, 10)).toEqual([1, 'gap', 4, 5, 6, 'gap', 10]);
    expect(pageItems(1, 10)).toEqual([1, 2, 3, 4, 'gap', 10]);
    expect(pageItems(10, 10)).toEqual([1, 'gap', 7, 8, 9, 10]);
  });
});
