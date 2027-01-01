import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  createOpenTimer,
  neverOpenedNote,
  OPEN_AFTER_MS,
  opensLabel,
  pageKeyOf,
  PUBLIC_ROW,
  sortUsageRows,
  sparkBars,
  whoRows
} from './usage-logic';

describe('createOpenTimer (the 3-second rule, plan 13 4.13)', () => {
  let visible = true;
  let sent: (string | null)[] = [];
  const make = () =>
    createOpenTimer({
      send: (page) => sent.push(page),
      isVisible: () => visible
    });

  beforeEach(() => {
    vi.useFakeTimers();
    visible = true;
    sent = [];
  });
  afterEach(() => vi.useRealTimers());

  it('sends a page after 3 seconds on screen, once', () => {
    const timer = make();
    timer.show('');
    vi.advanceTimersByTime(OPEN_AFTER_MS - 1);
    expect(sent).toEqual([]);
    vi.advanceTimersByTime(1);
    expect(sent).toEqual(['']);
    timer.show('t1');
    timer.show('');
    vi.advanceTimersByTime(OPEN_AFTER_MS * 2);
    expect(sent).toEqual(['']); // flipping back starts again; the first tab was already sent
  });

  it('sends nothing for a page left before 3 seconds', () => {
    const timer = make();
    timer.show('t1');
    vi.advanceTimersByTime(2000);
    timer.show('t2');
    vi.advanceTimersByTime(OPEN_AFTER_MS);
    expect(sent).toEqual(['t2']);
  });

  it('waits while the browser tab is hidden and starts over when it comes back', () => {
    const timer = make();
    visible = false;
    timer.show('');
    vi.advanceTimersByTime(OPEN_AFTER_MS * 2);
    expect(sent).toEqual([]);
    visible = true;
    timer.visibility(true);
    vi.advanceTimersByTime(2000);
    timer.visibility(false);
    vi.advanceTimersByTime(OPEN_AFTER_MS);
    expect(sent).toEqual([]);
    timer.visibility(true);
    vi.advanceTimersByTime(OPEN_AFTER_MS);
    expect(sent).toEqual(['']);
  });

  it('counts a cover page as null and ignores pages not loaded yet', () => {
    const timer = make();
    timer.show(undefined);
    vi.advanceTimersByTime(OPEN_AFTER_MS);
    expect(sent).toEqual([]);
    timer.show(null);
    vi.advanceTimersByTime(OPEN_AFTER_MS);
    expect(sent).toEqual([null]);
    timer.stop();
  });

  it('showing the same page again does not restart its wait', () => {
    const timer = make();
    timer.show('t1');
    vi.advanceTimersByTime(2000);
    timer.show('t1');
    vi.advanceTimersByTime(1000);
    expect(sent).toEqual(['t1']);
  });
});

describe('pageKeyOf', () => {
  it('maps the view state tab to the counted page', () => {
    expect(pageKeyOf(null, '~cover')).toBe('');
    expect(pageKeyOf('t1', '~cover')).toBe('t1');
    expect(pageKeyOf('~cover', '~cover')).toBeNull();
  });
});

describe('usage panel helpers', () => {
  it('lists people, then one unnamed public row', () => {
    const rows = whoRows(
      [{ user_id: 4, name: 'Priya Shah', opens: 3, last_opened_at: '2026-12-20T10:00:00Z' }],
      5,
      '2026-12-21T10:00:00Z'
    );
    expect(rows.map((r) => [r.name, r.opens, r.isPublic])).toEqual([
      ['Priya Shah', 3, false],
      [PUBLIC_ROW, 5, true]
    ]);
    expect(whoRows([], 0, null)).toEqual([]);
  });

  it('words the never-opened wait and open counts', () => {
    expect(neverOpenedNote(1)).toBe('This list appears after 90 days of counting (1 day so far).');
    expect(neverOpenedNote(12)).toBe('This list appears after 90 days of counting (12 days so far).');
    expect(opensLabel(1)).toBe('1 open');
    expect(opensLabel(0)).toBe('0 opens');
  });
});

describe('sparkBars', () => {
  it('scales to the tallest day and keeps a stub for empty days', () => {
    const bars = sparkBars([0, 2, 4], 32, 20, 1);
    expect(bars.map((b) => b.height)).toEqual([1, 10, 20]);
    expect(bars[2].y).toBe(0);
    expect(bars[1].x).toBeCloseTo(10 + 1);
    expect(sparkBars([], 10, 10)).toEqual([]);
    expect(sparkBars([0, 0], 10, 10).every((b) => b.height === 1)).toBe(true);
  });
});

describe('sortUsageRows', () => {
  const rows = [
    { dashboard_id: 1, name: 'beta', opens: 3, people: 1, last_opened_at: '2026-12-01T00:00:00Z' },
    { dashboard_id: 2, name: 'Alpha', opens: 3, people: 2, last_opened_at: null },
    { dashboard_id: 3, name: 'gamma', opens: 9, people: 1, last_opened_at: '2026-12-20T00:00:00Z' }
  ];
  const names = (key: Parameters<typeof sortUsageRows>[1], desc: boolean) =>
    sortUsageRows(rows, key, desc).map((r) => r.name);

  it('sorts by each column with ties A to Z', () => {
    expect(names('opens', true)).toEqual(['gamma', 'Alpha', 'beta']);
    expect(names('opens', false)).toEqual(['Alpha', 'beta', 'gamma']);
    expect(names('name', false)).toEqual(['Alpha', 'beta', 'gamma']);
    expect(names('last_opened_at', true)).toEqual(['gamma', 'beta', 'Alpha']);
    expect(names('people', true)).toEqual(['Alpha', 'beta', 'gamma']);
  });
});
