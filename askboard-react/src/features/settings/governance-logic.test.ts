import { describe, expect, it } from 'vitest';
import {
  freshnessHelp,
  freshnessOptions,
  governanceChanges,
  governanceDraftFrom,
  governanceProblems,
  NUMBER_FIELDS,
  numberProblem,
  shortenedRetention
} from './governance-logic';

// What GET /workspace/settings sends on a new workspace (every key with its default), plus keys of other sections.
const ROWS = [
  { key: 'query_timeout_seconds', value: '30' },
  { key: 'default_freshness', value: 'standard' },
  { key: 'max_rows_enabled', value: 'false' },
  { key: 'max_rows', value: '50000' },
  { key: 'python_timeout_seconds', value: '10' },
  { key: 'python_memory_mb', value: '512' },
  { key: 'python_max_result_rows', value: '100000' },
  { key: 'query_history_retention_days', value: '90' },
  { key: 'audit_log_retention_days', value: '365' },
  { key: 'import_version_retention', value: '3' },
  { key: 'ui_theme', value: 'default' }
];

describe('the draft', () => {
  it('reads the governance keys only', () => {
    const draft = governanceDraftFrom(ROWS);
    expect(draft.query_timeout_seconds).toBe('30');
    expect(draft.max_rows_enabled).toBe('false');
    expect(Object.keys(draft)).not.toContain('ui_theme');
  });

  it('sends only what changed, numbers tidied', () => {
    const saved = governanceDraftFrom(ROWS);
    expect(governanceChanges(saved, { ...saved })).toEqual([]);
    expect(governanceChanges(saved, { ...saved, query_timeout_seconds: ' 060 ', default_freshness: 'hourly' })).toEqual(
      [
        { key: 'query_timeout_seconds', value: '60' },
        { key: 'default_freshness', value: 'hourly' }
      ]
    );
    // "030" is still 30: nothing to send.
    expect(governanceChanges(saved, { ...saved, query_timeout_seconds: '030' })).toEqual([]);
  });
});

describe('ranges', () => {
  it('uses the server wording, with thousands separators', () => {
    expect(numberProblem(NUMBER_FIELDS.query_timeout_seconds, '0')).toBe('Use a value from 1 to 3,600.');
    expect(numberProblem(NUMBER_FIELDS.query_timeout_seconds, '3600')).toBeUndefined();
    expect(numberProblem(NUMBER_FIELDS.audit_log_retention_days, '29')).toBe('Use a value from 30 to 3,650.');
    expect(numberProblem(NUMBER_FIELDS.python_memory_mb, '1024')).toBe('Use a value from 128 to 512.');
    expect(numberProblem(NUMBER_FIELDS.max_rows, '12.5')).toBe('Enter a whole number.');
    expect(numberProblem(NUMBER_FIELDS.max_rows, '')).toBe('Enter a whole number.');
  });

  it('checks the row limit only while the ceiling is on', () => {
    const saved = governanceDraftFrom(ROWS);
    expect(governanceProblems({ ...saved, max_rows: '0' })).toEqual({});
    expect(governanceProblems({ ...saved, max_rows_enabled: 'true', max_rows: '0' })).toEqual({
      max_rows: 'Use a value from 1 to 1,000,000.'
    });
  });
});

describe('shortening retention', () => {
  const saved = governanceDraftFrom(ROWS);

  it('asks with the shortest new day count', () => {
    expect(shortenedRetention(saved, { ...saved, audit_log_retention_days: '180' })).toBe(180);
    expect(
      shortenedRetention(saved, { ...saved, audit_log_retention_days: '180', query_history_retention_days: '30' })
    ).toBe(30);
  });

  it("doesn't ask when retention grows or stays", () => {
    expect(shortenedRetention(saved, { ...saved, audit_log_retention_days: '400' })).toBeNull();
    expect(shortenedRetention(saved, saved)).toBeNull();
  });
});

describe('default data freshness', () => {
  it('marks the product default and explains each choice', () => {
    expect(freshnessOptions().find((option) => option.value === 'standard')?.label).toBe('Standard (5 min) · default');
    expect(freshnessOptions()).toHaveLength(5);
    expect(freshnessHelp('always_fresh')).toBe('Runs every time. Slowest.');
  });
});
