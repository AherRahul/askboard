import { describe, expect, it } from 'vitest';
import {
  cleanCode,
  moveItem,
  nextStep,
  pageLabel,
  partsOf,
  playlistSummary,
  refreshLabel,
  statusText,
  tvPages
} from './tv-logic';

describe('codes', () => {
  it('keeps the characters a code can have, upper case, at most six', () => {
    expect(cleanCode(' z26 dwb ')).toBe('Z26DWB');
    expect(cleanCode('k7-pq2m9')).toBe('K7PQ2M');
    // 0, O, 1, I and L are never in a code.
    expect(cleanCode('O0I1L')).toBe('');
  });
});

describe('labels', () => {
  it('names page times and refresh intervals', () => {
    expect([10, 45, 60, 120, 300].map(pageLabel)).toEqual(['10 s', '45 s', '1 min', '2 min', '5 min']);
    expect([5, 30, 60].map(refreshLabel)).toEqual(['5 min', '30 min', '1 hour']);
  });

  it('sums up a playlist', () => {
    const one = { dashboards: [{ id: 1, name: 'Sales', slug: 'sales' }], page_seconds: 30, refresh_minutes: 5 };
    expect(playlistSummary(one)).toBe('1 board · 30 s a page · every 5 min');
    expect(playlistSummary({ ...one, dashboards: [...one.dashboards, ...one.dashboards], refresh_minutes: 60 })).toBe(
      '2 boards · 30 s a page · every 1 hour'
    );
  });

  it('says what a TV is doing', () => {
    const base = { last_seen_at: null, paired_at: null };
    expect(statusText({ ...base, status: 'playing' })).toBe('Playing');
    expect(statusText({ ...base, status: 'waiting' })).toBe('Waiting for a TV');
    expect(statusText({ ...base, status: 'offline', last_seen_at: '2026-12-28T05:27:00Z' })).toMatch(
      /^Offline since Dec 28, 2026, /
    );
  });
});

describe('ordering', () => {
  it('moves one item', () => {
    expect(moveItem(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a']);
    expect(moveItem(['a', 'b', 'c'], 2, 0)).toEqual(['c', 'a', 'b']);
    expect(moveItem(['a', 'b'], 0, 5)).toEqual(['a', 'b']);
  });
});

describe('playback order', () => {
  const tile = (tab: string | null) => ({ tab }) as never;
  const board = (tabs: string[], tiles: (string | null)[]) => ({
    dashboard: { tabs: tabs.map((key) => ({ key, name: key })) } as never,
    tiles: tiles.map(tile)
  });

  it('plays every dashboard tab by tab, skipping empty tabs', () => {
    const pages = tvPages([board(['t1', 't2'], [null, 't2']), board([], [])]);
    expect(pages).toEqual([
      { dashboard: 0, tab: null },
      { dashboard: 0, tab: 't2' },
      { dashboard: 1, tab: null }
    ]);
  });

  it('shows a tall tab part by part, then loops', () => {
    expect(nextStep({ page: 0, part: 0 }, 2, 3)).toEqual({ page: 0, part: 1 });
    expect(nextStep({ page: 0, part: 1 }, 2, 3)).toEqual({ page: 1, part: 0 });
    expect(nextStep({ page: 2, part: 0 }, 1, 3)).toEqual({ page: 0, part: 0 });
    expect(partsOf(900, 1000)).toBe(1);
    expect(partsOf(2500, 1000)).toBe(3);
  });
});
