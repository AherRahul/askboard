import { describe, expect, it } from 'vitest';
import { activityRange, formatSuccessRate, greeting, isHealthy, localDate, newestMembers, roleCounts } from './home-logic';

describe('greeting', () => {
  it('says morning before noon, afternoon from 12:00, evening from 17:00', () => {
    expect(greeting(0)).toBe('Good morning');
    expect(greeting(11)).toBe('Good morning');
    expect(greeting(12)).toBe('Good afternoon');
    expect(greeting(16)).toBe('Good afternoon');
    expect(greeting(17)).toBe('Good evening');
    expect(greeting(21)).toBe('Good evening');
  });
});

describe('formatSuccessRate', () => {
  it('gives whole numbers one decimal and the rest two', () => {
    expect(formatSuccessRate(50)).toBe('50.0%');
    expect(formatSuccessRate(100)).toBe('100.0%');
    expect(formatSuccessRate(66.7)).toBe('66.70%');
    expect(formatSuccessRate(77.3)).toBe('77.30%');
    expect(formatSuccessRate(80.4)).toBe('80.40%');
  });

  it('reads 95% and above as healthy', () => {
    expect(isHealthy(94.99)).toBe(false);
    expect(isHealthy(95)).toBe(true);
    expect(isHealthy(100)).toBe(true);
  });
});

describe('activityRange', () => {
  it('runs from the smallest to the largest count', () => {
    expect(activityRange([2, 1])).toEqual({ min: 1, max: 2 });
  });

  it('pads a flat line so it sits in the middle (1 and 1 -> -1 to 3)', () => {
    expect(activityRange([1, 1])).toEqual({ min: -1, max: 3 });
  });

  it('has a frame with no data', () => {
    expect(activityRange([])).toEqual({ min: 0, max: 1 });
  });
});

describe('localDate', () => {
  it('reads a day as local midnight, not UTC', () => {
    const date = localDate('2026-12-21');
    expect([date.getFullYear(), date.getMonth(), date.getDate(), date.getHours()]).toEqual([2026, 11, 21, 0]);
  });
});

describe('members', () => {
  const people = [
    { id: 1, joined_at: '2026-12-01T10:00:00Z', roles: [{ name: 'admin' }] },
    { id: 2, joined_at: '2026-12-20T10:00:00Z', roles: [{ name: 'member' }] },
    { id: 3, joined_at: '2026-12-10T10:00:00Z', roles: [{ name: 'member' }, { name: 'analyst' }] }
  ];

  it('lists the newest first, up to the limit', () => {
    expect(newestMembers(people).map((person) => person.id)).toEqual([2, 3, 1]);
    expect(newestMembers(people, 2).map((person) => person.id)).toEqual([2, 3]);
  });

  it('counts admins, members and custom roles (every role but the two built-in ones)', () => {
    expect(roleCounts(people, 3)).toEqual({ admins: 1, members: 2, customRoles: 1 });
    expect(roleCounts([], 2)).toEqual({ admins: 0, members: 0, customRoles: 0 });
  });
});
