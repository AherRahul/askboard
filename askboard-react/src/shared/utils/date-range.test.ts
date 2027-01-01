import { describe, expect, it } from 'vitest';
import {
  ALL_DATES,
  dayKey,
  dayState,
  finished,
  monthWeeks,
  pickDay,
  rangeDays,
  rangeLabel,
  rangeParams,
  RANGE_PRESETS
} from './date-range';

// A fixed "now" in the browser's own zone (the test runner's), so the presets are predictable.
const NOW = new Date(2026, 11, 21, 21, 52, 30);

describe('presets', () => {
  it('lists the presets in the order the popover shows them', () => {
    expect(RANGE_PRESETS.map((p) => p.label)).toEqual([
      'Today',
      'Yesterday',
      'Last 7 days',
      'Last 30 days',
      'This month',
      'Last month',
      'Year to date'
    ]);
  });

  it('turns each preset into the days it covers', () => {
    expect(rangeDays(ALL_DATES, NOW)).toEqual({});
    expect(rangeDays({ preset: 'today' }, NOW)).toEqual({ start: '2026-12-21', end: '2026-12-21' });
    expect(rangeDays({ preset: 'yesterday' }, NOW)).toEqual({ start: '2026-12-20', end: '2026-12-20' });
    expect(rangeDays({ preset: '7d' }, NOW)).toEqual({ start: '2026-12-15', end: '2026-12-21' });
    expect(rangeDays({ preset: '30d' }, NOW)).toEqual({ start: '2026-11-22', end: '2026-12-21' });
    expect(rangeDays({ preset: 'this_month' }, NOW)).toEqual({ start: '2026-12-01', end: '2026-12-21' });
    expect(rangeDays({ preset: 'last_month' }, NOW)).toEqual({ start: '2026-11-01', end: '2026-11-30' });
    expect(rangeDays({ preset: 'ytd' }, NOW)).toEqual({ start: '2026-01-01', end: '2026-12-21' });
  });

  it('crosses the year for last month in January', () => {
    expect(rangeDays({ preset: 'last_month' }, new Date(2027, 0, 5))).toEqual({
      start: '2026-12-01',
      end: '2026-12-31'
    });
  });
});

describe('the API range', () => {
  it('sends nothing for all dates', () => {
    expect(rangeParams(ALL_DATES, NOW)).toEqual({});
  });

  it("runs from the first day's midnight to the midnight after the last", () => {
    expect(rangeParams({ preset: 'custom', start: '2026-12-01', end: '2026-12-05' }, NOW)).toEqual({
      from: new Date(2026, 11, 1).toISOString(),
      to: new Date(2026, 11, 6).toISOString()
    });
    expect(rangeParams({ preset: 'today' }, NOW)).toEqual({
      from: new Date(2026, 11, 21).toISOString(),
      to: new Date(2026, 11, 22).toISOString()
    });
  });
});

describe('picking on the calendar', () => {
  it('starts a range, then ends it in either order', () => {
    const first = pickDay(ALL_DATES, '2026-12-10');
    expect(first).toEqual({ preset: 'custom', start: '2026-12-10' });
    expect(pickDay(first, '2026-12-14')).toEqual({ preset: 'custom', start: '2026-12-10', end: '2026-12-14' });
    expect(pickDay(first, '2026-12-03')).toEqual({ preset: 'custom', start: '2026-12-03', end: '2026-12-10' });
  });

  it('starts again after a finished range or a preset', () => {
    const done = { preset: 'custom' as const, start: '2026-12-01', end: '2026-12-05' };
    expect(pickDay(done, '2026-12-20')).toEqual({ preset: 'custom', start: '2026-12-20' });
    expect(pickDay({ preset: '7d' }, '2026-12-20')).toEqual({ preset: 'custom', start: '2026-12-20' });
  });

  it('keeps one day when only the first was picked', () => {
    expect(finished({ preset: 'custom', start: '2026-12-10' })).toEqual({
      preset: 'custom',
      start: '2026-12-10',
      end: '2026-12-10'
    });
    expect(finished({ preset: '7d' })).toEqual({ preset: '7d' });
  });

  it('shades the edges and the days between', () => {
    const days = { start: '2026-12-10', end: '2026-12-14' };
    expect(dayState('2026-12-10', days)).toBe('edge');
    expect(dayState('2026-12-12', days)).toBe('inside');
    expect(dayState('2026-12-14', days)).toBe('edge');
    expect(dayState('2026-12-15', days)).toBeNull();
    expect(dayState('2026-12-15', {})).toBeNull();
  });
});

describe('the month grid', () => {
  it('shows December 2026 in five Sunday-first weeks (29 Nov to 2 Jan)', () => {
    const weeks = monthWeeks(2026, 11);
    expect(weeks).toHaveLength(5);
    expect(dayKey(weeks[0][0])).toBe('2026-11-29');
    expect(dayKey(weeks[4][6])).toBe('2027-01-02');
  });

  it('uses six weeks when the month needs them', () => {
    expect(monthWeeks(2026, 7)).toHaveLength(6); // August 2026 starts on a Saturday
  });
});

describe('labels', () => {
  it('names presets and all dates', () => {
    expect(rangeLabel(ALL_DATES)).toBe('All dates');
    expect(rangeLabel({ preset: '30d' })).toBe('Last 30 days');
  });

  it('shows the picked days', () => {
    const one = rangeLabel({ preset: 'custom', start: '2026-12-05', end: '2026-12-05' });
    const two = rangeLabel({ preset: 'custom', start: '2026-12-01', end: '2026-12-05' });
    expect(one).toMatch(/2026/);
    expect(two).toContain(' - ');
    expect(two.split(' - ')[1]).toBe(one);
  });
});
