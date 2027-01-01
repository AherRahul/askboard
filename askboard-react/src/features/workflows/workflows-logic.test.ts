import { describe, expect, it } from 'vitest';
import type { IRun, IRunDetail, IRunStep, IWorkflowListItem } from './workflow-types';
import {
  durationText,
  filterFrom,
  lastRunText,
  matchesFilter,
  matchesSearch,
  metaLine,
  namesText,
  relativeTime,
  runEndText,
  runMatches,
  runRows,
  searchWith,
  showingText,
  sortWorkflows,
  stateOf,
  statsFrom,
  stepFacts,
  viewFrom
} from './workflows-logic';

function item(id: number, patch: Partial<IWorkflowListItem> = {}): IWorkflowListItem {
  return {
    id,
    organization_id: 1,
    name: `Workflow ${id}`,
    description: null,
    status: 'draft',
    paused_reason: null,
    risk: { items: [], required: false, approved: true },
    is_published: false,
    published: false,
    max_retries: 3,
    retry_interval_seconds: 60,
    schedule_cron: null,
    timezone: 'UTC',
    next_run_at: null,
    last_run_at: null,
    last_run_status: null,
    version: 1,
    node_count: 0,
    edge_count: 0,
    created_by: 1,
    created_at: '2026-11-15T06:44:00Z',
    updated_at: '2026-11-15T06:44:00Z',
    settings: {
      timezone: 'UTC',
      on_failure: null,
      max_retries: 3,
      is_published: false,
      overlap_policy: 'skip',
      timeout_seconds: 3600,
      default_node_retries: null,
      retry_interval_seconds: 60,
      auto_disable_after_failures: 0
    },
    updated_by: 1,
    schedule_description: null,
    published_at: null,
    published_by: null,
    published_version: null,
    inputs: [],
    outputs: [],
    step_count: 0,
    is_running: false,
    ...patch
  };
}

const runStep = (patch: Partial<IRunStep>): IRunStep => ({
  id: 1,
  node_id: 'n',
  node_name: 'Step',
  node_type: 'filter',
  status: 'succeeded',
  skip_reason: null,
  rows_in: null,
  rows_out: null,
  started_at: null,
  finished_at: null,
  duration_ms: null,
  error: null,
  has_sample: false,
  python_job_id: null,
  ...patch
});

function run(patch: Partial<IRunDetail> = {}): IRunDetail {
  return {
    id: 9,
    workflow_id: 1,
    number: 3,
    version: 1,
    trigger: 'manual',
    trigger_label: 'Manual by Ada Park',
    is_dry_run: false,
    status: 'succeeded',
    skip_reason: null,
    attempt: 1,
    retry_of_run_id: null,
    started_by: 1,
    started_by_name: 'Ada Park',
    run_as_user_id: 1,
    queued_at: null,
    started_at: null,
    finished_at: null,
    duration_ms: null,
    rows_written: null,
    error: null,
    failed_step: null,
    steps: [],
    ...patch
  };
}

describe('the list', () => {
  const list = [
    item(1, {
      name: 'Orders',
      status: 'ready',
      is_published: true,
      schedule_cron: '0 2 * * *',
      inputs: ['Shopify API']
    }),
    item(2, { name: 'billing', last_run_status: 'failed', outputs: ['Slack alerts'] }),
    item(3, { name: 'Archive', status: 'paused', is_published: true })
  ];

  it('reads the pill and the view from the URL', () => {
    expect(filterFrom(new URLSearchParams('filter=failed'))).toBe('failed');
    expect(filterFrom(new URLSearchParams('filter=nope'))).toBe('all');
    expect(viewFrom(new URLSearchParams('view=grid'))).toBe('grid');
    expect(searchWith(new URLSearchParams('view=grid&filter=draft'), 'filter', null).toString()).toBe('view=grid');
  });

  it('filters by the pills', () => {
    const ids = (filter: Parameters<typeof matchesFilter>[1]) =>
      list.filter((workflow) => matchesFilter(workflow, filter)).map((workflow) => workflow.id);
    expect(ids('all')).toEqual([1, 2, 3]);
    expect(ids('draft')).toEqual([2]);
    expect(ids('ready')).toEqual([1]);
    expect(ids('scheduled')).toEqual([1]);
    expect(ids('failed')).toEqual([2]);
  });

  it('searches names and step names', () => {
    expect(list.filter((workflow) => matchesSearch(workflow, 'shopify')).map((workflow) => workflow.id)).toEqual([1]);
    expect(list.filter((workflow) => matchesSearch(workflow, 'slack BILLING')).map((workflow) => workflow.id)).toEqual([
      2
    ]);
  });

  it('sorts by name, A to Z, any case', () => {
    expect(sortWorkflows(list, 'name').map((workflow) => workflow.name)).toEqual(['Archive', 'billing', 'Orders']);
  });

  it('sorts dates newest first, with the undated last', () => {
    const dated = [
      item(1, { last_run_at: '2026-12-01T00:00:00Z' }),
      item(2),
      item(3, { last_run_at: '2026-12-05T00:00:00Z' })
    ];
    expect(sortWorkflows(dated, '-last_run_at').map((workflow) => workflow.id)).toEqual([3, 1, 2]);
  });

  it('counts the stat cards as the server does', () => {
    expect(statsFrom(list)).toEqual({ total: 3, production_ready: 2, scheduled: 1, last_run_failed: 1 });
  });

  it('writes the row lines', () => {
    expect(metaLine(item(1, { step_count: 1, inputs: ['A'] }), 'en-US', 'UTC')).toBe(
      '1 in · 1 step · 0 out · updated Nov 15, 06:44 AM'
    );
    expect(namesText([])).toBe('-');
    expect(namesText(['A', 'B', 'C', 'D'])).toBe('A, B +2');
    expect(stateOf(item(1, { is_running: true, status: 'ready' }))).toEqual({ label: 'RUNNING', tone: 'running' });
    expect(stateOf(list[2]).label).toBe('PAUSED');
    expect(showingText(1, 12, 1)).toBe('1-1 of 1 automations');
    expect(showingText(2, 12, 30)).toBe('13-24 of 30 automations');
  });

  it('says when it last ran', () => {
    const now = Date.parse('2026-12-20T12:00:00Z');
    expect(lastRunText(item(1), now)).toBe('Not run yet');
    expect(lastRunText(item(1, { last_run_at: '2026-12-20T09:00:00Z', last_run_status: 'succeeded' }), now)).toBe(
      'Succeeded · 3 h ago'
    );
    expect(relativeTime('2026-12-20T11:59:50Z', now)).toBe('just now');
    expect(relativeTime('2026-12-18T12:00:00Z', now)).toBe('2 d ago');
  });
});

describe('runs', () => {
  it('writes durations', () => {
    expect(durationText(null)).toBe('-');
    expect(durationText(850)).toBe('850 ms');
    expect(durationText(72_000)).toBe('1 min 12 s');
    expect(durationText(3_780_000)).toBe('1 h 3 min');
  });

  it('writes the toast when a run ends', () => {
    expect(runEndText(run({ rows_written: 12 }), ['email'])).toEqual({ ok: true, text: 'Run succeeded: 12 rows' });
    const dry = run({ is_dry_run: true, steps: [runStep({ node_type: 'email', rows_in: 5 })] });
    expect(runEndText(dry, ['email'])).toEqual({ ok: true, text: 'Dry run succeeded: 5 rows' });
    const failed = run({ status: 'failed', failed_step: { node_id: 'j', name: 'Join', error: 'No key' } });
    expect(runEndText(failed, [])).toEqual({ ok: false, text: 'Run failed at Join' });
  });

  it('counts rows from what was written, else what reached the outputs', () => {
    const detail = run({ steps: [runStep({ rows_out: 40 }), runStep({ node_type: 'email', rows_in: 7 })] });
    expect(runRows(detail, ['email'])).toBe(7);
    expect(runRows(run({ steps: [runStep({ rows_out: 40 })] }), ['email'])).toBe(40);
  });

  it('searches runs by status and trigger', () => {
    const one: IRun = run({ trigger_label: 'Dry run by Ada Park', is_dry_run: true });
    expect(runMatches(one, 'succeeded')).toBe(true);
    expect(runMatches(one, 'dry')).toBe(true);
    expect(runMatches(one, 'schedule')).toBe(false);
  });

  it('writes a step line', () => {
    expect(stepFacts(runStep({ rows_in: 1200, rows_out: 80, duration_ms: 1000 }))).toBe('1,200 in · 80 out · 1 s');
    expect(stepFacts(runStep({}))).toBe('');
  });
});
