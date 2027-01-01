import { describe, expect, it } from 'vitest';
import {
  actorLabel,
  auditParams,
  changedKeys,
  customRangeProblem,
  dateLabel,
  dateRange,
  entityLabel,
  entityTypeLabel,
  exportUrl,
  jsonLines,
  NO_FILTERS,
  showingText
} from './audit-logic';

// A fixed "now" in the browser's own zone (the test runner's), so the presets are predictable.
const NOW = new Date(2026, 11, 21, 21, 52, 30);

describe('dates', () => {
  it('sends nothing for All dates', () => {
    expect(dateRange({ preset: 'all' }, NOW)).toEqual({});
  });

  it("starts Today at the browser's midnight", () => {
    expect(dateRange({ preset: 'today' }, NOW)).toEqual({ from: new Date(2026, 11, 21).toISOString() });
  });

  it('counts the last days back from now', () => {
    expect(dateRange({ preset: '7d' }, NOW)).toEqual({
      from: new Date(NOW.getTime() - 7 * 86_400_000).toISOString()
    });
    expect(dateRange({ preset: '90d' }, NOW).from).toBe(new Date(NOW.getTime() - 90 * 86_400_000).toISOString());
  });

  it('runs a custom range to the midnight after its last day', () => {
    expect(dateRange({ preset: 'custom', start: '2026-12-01', end: '2026-12-05' }, NOW)).toEqual({
      from: new Date(2026, 11, 1).toISOString(),
      to: new Date(2026, 11, 6).toISOString()
    });
    expect(dateRange({ preset: 'custom', end: '2026-12-31' }, NOW)).toEqual({ to: new Date(2027, 0, 1).toISOString() });
  });

  it('checks a custom range before applying it', () => {
    expect(customRangeProblem()).toBe('Pick a first day, a last day, or both.');
    expect(customRangeProblem('2026-12-05', '2026-12-01')).toBe('Pick a last day on or after the first.');
    expect(customRangeProblem('2026-12-01', '2026-12-01')).toBeUndefined();
  });

  it('names the chosen dates on the button', () => {
    expect(dateLabel({ preset: 'all' })).toBe('All dates');
    expect(dateLabel({ preset: '30d' })).toBe('Last 30 days');
    expect(dateLabel({ preset: 'custom', start: '2026-12-01' })).toMatch(/2026 - \.\.\.$/);
  });
});

describe('query parameters', () => {
  it('leaves out empty filters', () => {
    expect(auditParams(NO_FILTERS, NOW)).toEqual({});
    expect(exportUrl(NO_FILTERS, NOW)).toBe('/api/v2/audit/events/export');
  });

  it('sends each filter under the API name', () => {
    const filters = {
      q: '  dashboard ',
      action: 'create',
      entityType: 'dashboard',
      actorUserId: 18,
      dates: { preset: 'today' as const }
    };
    expect(auditParams(filters, NOW)).toEqual({
      q: 'dashboard',
      action: 'create',
      entity_type: 'dashboard',
      actor_user_id: '18',
      from: new Date(2026, 11, 21).toISOString()
    });
    expect(exportUrl(filters, NOW)).toContain(
      '/api/v2/audit/events/export?q=dashboard&action=create&entity_type=dashboard'
    );
  });
});

describe('an entry', () => {
  it('shows the actor by email, and says when AI or the system acted', () => {
    expect(actorLabel({ actor_type: 'user', actor_email: 'leela@plover.example', actor_name: 'Leela Varma' })).toBe(
      'leela@plover.example'
    );
    expect(actorLabel({ actor_type: 'ai', actor_email: 'leela@plover.example', actor_name: null })).toBe(
      'Ask AI for leela@plover.example'
    );
    expect(actorLabel({ actor_type: 'system', actor_email: null, actor_name: null })).toBe('System');
  });

  it('names the entity with its id', () => {
    expect(entityLabel({ entity_type: 'dashboard', entity_id: '16' })).toBe('dashboard#16');
    expect(entityLabel({ entity_type: 'workspace_features', entity_id: null })).toBe('workspace_features');
  });

  it('names entity types for the select', () => {
    expect(entityTypeLabel('dashboard')).toBe('Boards');
    expect(entityTypeLabel('security_policy')).toBe('Access rules');
    expect(entityTypeLabel('workspace_settings')).toBe('Workspace settings');
    expect(entityTypeLabel('role')).toBe('Roles');
  });

  it('counts the rows shown', () => {
    expect(showingText(3, 3)).toBe('3 of 3 events');
    expect(showingText(1, 1)).toBe('1 of 1 event');
    expect(showingText(25, 1200)).toBe(`25 of ${(1200).toLocaleString()} events`);
  });
});

describe('before and after', () => {
  it('marks the keys that changed', () => {
    const before = { name: 'Sales', version: 1, tags: ['a'] };
    const after = { name: 'Sales', version: 2, tags: ['a', 'b'], owner: 3 };
    expect([...changedKeys(before, after)].sort()).toEqual(['owner', 'tags', 'version']);
    // A create has nothing before: every key is new.
    expect([...changedKeys(null, { id: 1 })]).toEqual(['id']);
  });

  it('prints each key as its own block', () => {
    const lines = jsonLines({ name: 'Sales', limits: { rows: 10 } }, new Set(['limits']));
    expect(lines).toEqual([
      { key: 'name', text: '"name": "Sales"', changed: false },
      { key: 'limits', text: '"limits": {\n  "rows": 10\n}', changed: true }
    ]);
    expect(jsonLines(null, new Set())).toEqual([]);
  });
});
