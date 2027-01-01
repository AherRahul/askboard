import { describe, expect, it } from 'vitest';
import type { Dataset, Dependencies } from './datasets-api';
import {
  breakingTitle,
  cascadeText,
  cellText,
  columnNameFrom,
  documentedText,
  draftErrors,
  draftFrom,
  filterColumns,
  footerText,
  freshnessHelp,
  freshnessOptions,
  isDirty,
  isHttpUrl,
  listStateFrom,
  metricKeyError,
  paramsFrom,
  patchFrom,
  previewLimits,
  readReport,
  rowsText,
  showingText,
  sourceText,
  statusOf,
  syncText,
  tagsFrom,
  timingText,
  usedByCount,
  usedByText
} from './datasets-logic';

const NOW = Date.parse('2026-12-22T12:00:00Z');

function dataset(overrides: Partial<Dataset> = {}): Dataset {
  return {
    id: 22,
    name: 'Revenue by region and category',
    description: 'Demo sales',
    connection_id: 3,
    connection_name: 'demo sales',
    source_type: 'sql',
    schema_name: 'public',
    table_name: null,
    sql_text: 'SELECT region, SUM(revenue) AS revenue FROM sales GROUP BY 1',
    query_mode: 'direct_query',
    refresh_schedule: 'manual',
    schedule: { type: 'manual', every: null, time: null, timezone: 'UTC' },
    cache_timeout: 0,
    import_status: null,
    import_error: null,
    imported_at: null,
    imported_row_count: 0,
    imported_bytes: 0,
    import_schema_drift: [],
    import_incremental_key: null,
    import_key_columns: null,
    import_partition_column: null,
    autocomplete_filters: false,
    autocomplete_query_predicate: null,
    freshness: { seconds: 0, source: 'dataset', label: 'Always fresh' },
    extra_json: { certification: 'draft', preview_row_limit: 100, chart_row_limit: 10000, query_timeout_seconds: 120 },
    ...overrides
  } as Dataset;
}

describe('the list address', () => {
  it('reads filter, search, sort, view and page, falling back to defaults', () => {
    const state = listStateFrom(new URLSearchParams('filter=virtual&q=sal&sort=name&view=list&page=3'));
    expect(state).toEqual({ filter: 'virtual', q: 'sal', sort: 'name', view: 'list', page: 3 });
    expect(listStateFrom(new URLSearchParams('filter=nope&sort=bad&page=-2'))).toEqual({
      filter: 'all',
      q: '',
      sort: '-updated_at',
      view: null,
      page: 1
    });
  });

  it('writes only what differs from the default', () => {
    expect(paramsFrom({ filter: 'all', q: '', sort: '-updated_at', view: null, page: 1 }).toString()).toBe('');
    expect(paramsFrom({ filter: 'imported', q: 'x', sort: '-name', view: 'grid', page: 2 }).toString()).toBe(
      'filter=imported&q=x&sort=-name&view=grid&page=2'
    );
  });

  it('says what the page shows', () => {
    expect(showingText(1, 1)).toBe('1-1 of 1 datasets');
    expect(showingText(2, 23)).toBe('11-20 of 23 datasets');
  });
});

describe('card labels', () => {
  it('names the source', () => {
    expect(sourceText(dataset())).toBe('Virtual view (SQL)');
    expect(sourceText(dataset({ source_type: 'table', schema_name: 'Orders', table_name: 'Orders' }))).toBe(
      'Orders.Orders'
    );
    expect(sourceText(dataset({ source_type: 'python' }))).toBe('Python editor');
  });

  it('shows rows as Live for direct queries and the count for imports', () => {
    expect(rowsText(dataset())).toBe('Live');
    expect(rowsText(dataset({ query_mode: 'import' }))).toBe('-');
    expect(
      rowsText(
        dataset({ query_mode: 'import', imported_at: '2026-12-22T10:00:00Z', imported_row_count: 12480 }),
        'en-US'
      )
    ).toBe('12,480');
  });

  it('counts charts in the singular on the card', () => {
    expect(usedByText(0)).toBe('Not used');
    expect(usedByText(1)).toBe('1 chart');
    expect(usedByText(8)).toBe('8 charts');
  });

  it('shows freshness, or when an import last ran', () => {
    expect(footerText(dataset(), NOW)).toBe('Freshness: Always fresh');
    expect(footerText(dataset({ query_mode: 'import', imported_at: '2026-12-22T10:00:00Z' }), NOW)).toBe(
      'Imported 2h ago'
    );
    expect(footerText(dataset({ query_mode: 'import' }), NOW)).toBe('Not imported yet');
  });

  it('picks the status badge', () => {
    expect(statusOf(dataset())).toBe('synced');
    expect(statusOf(dataset({ import_status: 'running' }))).toBe('importing');
    expect(statusOf(dataset({ import_status: 'failed' }))).toBe('failed');
    expect(statusOf(dataset({ import_schema_drift: [{}] }))).toBe('changed');
    expect(statusOf(dataset({ connection_id: null }))).toBe('no_connection');
  });
});

describe('freshness', () => {
  it('lists Inherit with the workspace default first, and keeps an unknown stored value', () => {
    const options = freshnessOptions(300, 'inherit');
    expect(options[0].label).toBe('Inherit · workspace default: Standard (5 min)');
    expect(options.map((option) => option.label)).toContain('Always fresh');
    expect(freshnessOptions(300, '7200').at(-1)).toEqual({ value: '7200', label: 'Every 2 hours' });
  });

  it('explains the choice', () => {
    expect(freshnessHelp('inherit')).toBe('Uses the setting above it: chart → dataset → workspace.');
    expect(freshnessHelp('0')).toBe('Runs every time. Slowest.');
  });
});

describe('the Source and Settings draft', () => {
  it('starts from the dataset and is clean', () => {
    const saved = draftFrom(dataset());
    expect(saved.freshness).toBe('0');
    expect(saved.preview_row_limit).toBe('100');
    expect(isDirty(saved, { ...saved })).toBe(false);
    expect(isDirty(saved, { ...saved, import_key_columns: ['id'] })).toBe(true);
  });

  it('sends only what changed', () => {
    const saved = draftFrom(dataset());
    expect(patchFrom(saved, { ...saved })).toEqual({ confirm_breaking: false });
    const patch = patchFrom(saved, {
      ...saved,
      sql_text: 'SELECT 1 AS one',
      freshness: 'inherit',
      tags: 'Sales, revenue, sales',
      preview_row_limit: ''
    });
    expect(patch).toEqual({
      confirm_breaking: false,
      sql_text: 'SELECT 1 AS one',
      cache_timeout: null,
      extra_json: { tags: ['sales', 'revenue'], preview_row_limit: null }
    });
  });

  it('sends the schedule with its time and day', () => {
    const saved = draftFrom(dataset({ query_mode: 'import' }));
    const patch = patchFrom(saved, { ...saved, refresh_schedule: 'weekly', schedule_time: '06:30', schedule_day: '3' });
    expect(patch.refresh_schedule).toBe('weekly');
    expect(patch.schedule).toEqual({ type: 'weekly', time: '06:30', every: 3 });
  });

  it('catches bad numbers, links and key columns without a key', () => {
    const saved = draftFrom(dataset());
    const errors = draftErrors({
      ...saved,
      preview_row_limit: '5000',
      query_timeout_seconds: '1.5',
      documentation_url: 'docs.example.com',
      import_key_columns: ['id']
    });
    expect(errors['extra_json.preview_row_limit']).toBe('Enter a whole number from 1 to 1,000.');
    expect(errors['extra_json.query_timeout_seconds']).toBeDefined();
    expect(errors['extra_json.documentation_url']).toBe('Enter a full link starting with https://');
    expect(errors.import_key_columns).toBe('Pick an incremental key first.');
    expect(draftErrors(saved)).toEqual({});
  });

  it('cleans tags and checks links', () => {
    expect(tagsFrom(' Sales, ,REVENUE,sales ')).toEqual(['sales', 'revenue']);
    expect(isHttpUrl('https://docs.example.com/x')).toBe(true);
    expect(isHttpUrl('ftp://x.y')).toBe(false);
  });
});

describe('columns and metrics', () => {
  it('names a calculated column like the server', () => {
    expect(columnNameFrom('Gross margin')).toBe('gross_margin');
    expect(columnNameFrom('  2024 Revenue (€) ')).toBe('c_2024_revenue');
  });

  it('counts documented columns', () => {
    expect(
      documentedText([{ description: null }, { description: 'x' }, { description: ' ' }, { description: null }])
    ).toBe('1 of 4 documented. Ask AI has to guess what the others mean.');
    expect(documentedText([{ description: 'a' }])).toBe('Every column is documented. Ask AI has what it needs.');
  });

  it('finds columns by name, label or description, or only undocumented ones', () => {
    const columns = [
      { column_name: 'region', label: null, description: 'Sales region' },
      { column_name: 'revenue', label: 'Revenue (USD)', description: null }
    ];
    expect(filterColumns(columns, 'usd', false).map((column) => column.column_name)).toEqual(['revenue']);
    expect(filterColumns(columns, 'SALES', false).map((column) => column.column_name)).toEqual(['region']);
    expect(filterColumns(columns, '', true).map((column) => column.column_name)).toEqual(['revenue']);
  });

  it('checks metric keys', () => {
    expect(metricKeyError('total_revenue', ['order_count'])).toBeNull();
    expect(metricKeyError('Total', [])).toBe(
      'Start with a lowercase letter, then use only lowercase letters, digits and underscores.'
    );
    expect(metricKeyError('order_count', ['order_count'])).toBe('Another metric already uses this key.');
  });
});

describe('preview', () => {
  it('hides row choices above the limit', () => {
    expect(previewLimits(100)).toEqual([10, 50, 100]);
    expect(previewLimits(20)).toEqual([10]);
    expect(previewLimits(5)).toEqual([5]);
  });

  it('describes the run and formats cells', () => {
    expect(timingText(50, true, 29.4)).toBe('50+ rows, 29 ms');
    expect(timingText(4, false, 3)).toBe('4 rows, 3 ms');
    expect(cellText(134610, 'int64', 'en-US')).toBe('134,610');
    expect(cellText(null, 'object')).toBe('');
    expect(cellText('2025-01-05T00:00:00', 'object')).toBe('2025-01-05T00:00:00');
  });
});

describe('dependencies, sync and breaking changes', () => {
  const group = (count: number, names: string[] = []) => ({ count, items: names.map((name, id) => ({ id, name })) });
  const deps = {
    charts: group(2, ['Revenue', 'Days']),
    dashboards: group(1, ['Sales']),
    alerts: group(1),
    workflows: group(0),
    security_policies: group(1),
    verified_queries: group(0),
    relationships: group(0),
    can_delete: false,
    can_delete_with_force: false,
    can_delete_with_cascade: true
  } as Dependencies;

  it('counts what the Used by tab counts, without rules', () => {
    expect(usedByCount(deps)).toBe(4);
  });

  it('explains a cascading delete', () => {
    expect(cascadeText(deps)).toBe(
      '2 charts are built on this dataset and 1 board shows them. Deleting the dataset also deletes those charts and removes them from their boards.'
    );
  });

  it('titles the breaking-change dialog and the sync toast', () => {
    const report = readReport({
      added: [{ column_name: 'margin', data_type: 'float64' }],
      removed: [{ column_name: 'days', data_type: 'int64' }],
      type_changed: [],
      used_by_charts: [{ id: 1, name: 'Days' }],
      dashboards: [],
      calculated_columns: [],
      security_policies: []
    });
    expect(breakingTitle(report, 'save')).toBe('This change would break 1 chart');
    expect(breakingTitle({ ...report, charts: [] }, 'sync')).toBe('Syncing affects other things');
    expect(syncText(report)).toBe('Columns synced: 1 added, 1 removed, 0 changed type.');
    expect(syncText(readReport({}))).toBe('Columns are up to date.');
  });
});
