import { describe, expect, it } from 'vitest';
import { isSort, showingText, tabFrom } from './saved-queries-logic';

describe('saved queries logic', () => {
  it('accepts only the listed sorts', () => {
    expect(isSort('-updated_at')).toBe(true);
    expect(isSort('name')).toBe(true);
    expect(isSort('owner')).toBe(false);
    expect(isSort(null)).toBe(false);
  });

  it('writes the footer line', () => {
    expect(showingText(1, 1)).toBe('1-1 of 1 saved queries');
    expect(showingText(2, 20)).toBe('16-20 of 20 saved queries');
    expect(showingText(1, 0)).toBe('0-0 of 0 saved queries');
  });

  it('reads the tab from the address', () => {
    expect(tabFrom('verified')).toBe('verified');
    expect(tabFrom('anything')).toBe('saved');
    expect(tabFrom(null)).toBe('saved');
  });
});
