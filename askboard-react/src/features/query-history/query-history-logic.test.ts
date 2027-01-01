import { describe, expect, it } from 'vitest';
import {
  canDelete,
  columnsKey,
  exportUrl,
  filterParams,
  formatAverage,
  formatDurationCell,
  formatExecutedAt,
  formatRate,
  initialsOf,
  isTimeframe,
  parseHidden,
  showingParts,
  statusKind
} from './query-history-logic';

describe('run history filters', () => {
  it('sends only the filters that narrow the list', () => {
    expect(filterParams({ search: '  tea ', status: 'all', userId: null, timeframe: '24h' })).toEqual({
      timeframe: '24h',
      search: 'tea'
    });
    expect(filterParams({ search: '', status: 'failed', userId: 3, timeframe: 'all' })).toEqual({
      timeframe: 'all',
      status: 'failed',
      user_id: '3'
    });
  });

  it('exports the filtered list', () => {
    expect(exportUrl({ search: '', status: 'failed', userId: null, timeframe: '7d' })).toBe(
      '/api/v2/query-history/export?timeframe=7d&status=failed'
    );
  });

  it('knows its timeframes', () => {
    expect(isTimeframe('30d')).toBe(true);
    expect(isTimeframe('1y')).toBe(false);
  });
});

describe('run history formats', () => {
  it('shows the run time in the browser time zone', () => {
    const iso = new Date(2026, 11, 21, 21, 34, 20).toISOString();
    expect(formatExecutedAt(iso)).toBe('2026-12-21 21:34:20');
    expect(formatExecutedAt('not a date')).toBe('not a date');
  });

  it('formats durations, the average and the failure rate', () => {
    expect(formatDurationCell(95)).toBe('95ms');
    expect(formatDurationCell(null)).toBe('-');
    expect(formatAverage(104.6)).toBe('105ms');
    expect(formatRate(100 / 3)).toBe('33.3%');
    expect(formatRate(0)).toBe('0.0%');
  });

  it('counts the footer rows', () => {
    expect(showingParts(1, 3)).toEqual({ from: 1, to: 3, total: 3 });
    expect(showingParts(2, 30)).toEqual({ from: 26, to: 30, total: 30 });
  });

  it('makes initials from the name, or the email when there is none', () => {
    expect(initialsOf('Ada Lovelace')).toBe('AL');
    expect(initialsOf('Mary Ann Smith')).toBe('MS');
    expect(initialsOf('grace')).toBe('G');
    expect(initialsOf('', 'zed@example.com')).toBe('Z');
    expect(initialsOf('  ')).toBe('?');
  });

  it('shows failed and refused runs with the same red icon', () => {
    expect(statusKind('success')).toBe('success');
    expect(statusKind('running')).toBe('running');
    expect(statusKind('stopped')).toBe('stopped');
    expect(statusKind('failed')).toBe('failed');
    expect(statusKind('rejected')).toBe('failed');
  });
});

describe('run history rights and columns', () => {
  const both = (permission: string) => permission === 'query_history.read' || permission === 'organization.manage';
  const readOnly = (permission: string) => permission === 'query_history.read';

  it('lets people remove only failed or refused runs, their own or as an admin', () => {
    expect(canDelete({ status: 'success', user_id: 1 }, 1, both)).toBe(false);
    expect(canDelete({ status: 'failed', user_id: 1 }, 1, () => false)).toBe(true);
    expect(canDelete({ status: 'rejected', user_id: 1 }, 1, () => false)).toBe(true);
    expect(canDelete({ status: 'failed', user_id: 2 }, 1, both)).toBe(true);
    expect(canDelete({ status: 'failed', user_id: 2 }, 1, readOnly)).toBe(false);
  });

  it('keeps the hidden columns per person, never SQL or Actions', () => {
    expect(columnsKey(3, 12)).toBe('queryhistory:columns:3:12');
    expect(parseHidden('["status","sql","user","bogus","actions"]')).toEqual(['status', 'user']);
    expect(parseHidden('{"status":true}')).toEqual([]);
    expect(parseHidden('junk')).toEqual([]);
    expect(parseHidden(null)).toEqual([]);
  });
});
