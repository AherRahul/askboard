import { describe, expect, it } from 'vitest';
import {
  canCheck,
  canCreate,
  canSendTest,
  dialogTitle,
  discardTitle,
  formBody,
  formDirty,
  formFromAlert,
  hasSource,
  issuesFromError,
  newForm,
  withChannel,
  withChart,
  withDataset
} from './alert-form-logic';
import type { ChannelMap, IAlert } from './alerts-types';
import type { IColumnChoice } from './condition-logic';

const COLUMNS: IColumnChoice[] = [
  { name: 'region', numeric: false },
  { name: 'revenue', numeric: true }
];

const CHANNELS: ChannelMap = {
  email: {
    configured: true,
    missing_keys: [],
    recipient_format: 'email',
    max_recipients: 50,
    formats: ['csv', 'pdf', 'image', 'none']
  },
  slack: {
    configured: false,
    missing_keys: ['slack.bot_token'],
    recipient_format: 'Channel',
    max_recipients: 20,
    formats: ['none']
  }
};

const KPI = {
  ...newForm('alert', 'America/New_York'),
  name: "A region's revenue is below 200,000",
  chart: { id: 21, name: 'Revenue by region' },
  rows: [{ join: null, quantifier: 'any' as const, column: 'revenue', op: '<' as const, value: '200000' }],
  cron: '0 9 * * 1-5',
  recipients: 'alex.morgan@acme-retail.example.com'
};

describe('a new form', () => {
  it('opens with Email, CSV and daily at 09:00 in the given zone', () => {
    expect(newForm('alert', 'Asia/Calcutta')).toMatchObject({
      name: '',
      type: 'alert',
      channel: 'email',
      dataset: null,
      chart: null,
      cron: '0 9 * * *',
      timezone: 'Asia/Calcutta',
      format: 'csv',
      recipients: ''
    });
  });

  it('sends a validate request for "Untitled alert" on open', () => {
    expect(formBody(newForm('alert', 'Asia/Calcutta'), [], true)).toEqual({
      name: 'Untitled alert',
      type: 'alert',
      dataset_id: null,
      chart_id: null,
      dashboard_id: null,
      condition: {},
      channel: 'email',
      recipients: [],
      format: 'csv',
      schedule_cron: '0 9 * * *',
      timezone: 'Asia/Calcutta'
    });
    expect(formBody(newForm('report', 'UTC'), [], true)).toMatchObject({ name: 'Untitled digest', type: 'report' });
  });
});

describe('the body it sends', () => {
  it("writes the recording's alert", () => {
    expect(formBody(KPI, COLUMNS)).toEqual({
      name: "A region's revenue is below 200,000",
      type: 'alert',
      dataset_id: null,
      chart_id: 21,
      dashboard_id: null,
      condition: { expression: 'revenue < 200000', mode: 'builder', rows: KPI.rows },
      channel: 'email',
      recipients: ['alex.morgan@acme-retail.example.com'],
      format: 'csv',
      schedule_cron: '0 9 * * 1-5',
      timezone: 'America/New_York'
    });
  });

  it('sends only good recipients to the live check, and every entry to Create', () => {
    const form = { ...KPI, recipients: 'a@x.com, b' };
    expect(formBody(form, COLUMNS, true).recipients).toEqual(['a@x.com']);
    expect(formBody(form, COLUMNS).recipients).toEqual(['a@x.com', 'b']);
  });

  it('sends no condition for a report, and the dashboard only for a PDF', () => {
    const report = { ...KPI, type: 'report' as const, dashboard: { id: 5, name: 'Sales' } };
    expect(formBody(report, COLUMNS)).toMatchObject({ condition: {}, dashboard_id: null });
    expect(formBody({ ...report, format: 'pdf' }, COLUMNS).dashboard_id).toBe(5);
  });

  it('sends a typed condition as text', () => {
    expect(formBody({ ...KPI, conditionMode: 'text', typed: ' revenue < 250000 ' }, COLUMNS).condition).toEqual({
      expression: 'revenue < 250000',
      mode: 'text',
      rows: []
    });
  });
});

describe('changing the form', () => {
  it('keeps one source: a dataset clears the chart and the other way round', () => {
    const withSet = withDataset(KPI, { id: 9, name: 'Orders' });
    expect(withSet).toMatchObject({ dataset: { id: 9 }, chart: null });
    expect(withChart(withSet, { id: 3, name: 'Revenue by month' })).toMatchObject({
      dataset: null,
      chart: { id: 3, name: 'Revenue by month' }
    });
    expect(withChart(KPI, null)).toMatchObject({ chart: null });
  });

  it("takes the channel's format", () => {
    expect(withChannel(KPI, 'slack', CHANNELS)).toMatchObject({
      channel: 'slack',
      format: 'none',
      recipients: KPI.recipients
    });
    expect(withChannel({ ...KPI, format: 'none' }, 'email', CHANNELS).format).toBe('csv');
  });

  it('knows when there are unsaved changes', () => {
    const start = newForm('alert', 'UTC');
    expect(formDirty(start, { ...start })).toBe(false);
    expect(formDirty(start, { ...start, name: 'x' })).toBe(true);
    expect(formDirty(start, { ...start, name: '  ' })).toBe(false);
    // An unfinished comparison row is a change even though it compiles to nothing yet.
    expect(formDirty(start, { ...start, rows: [{ ...KPI.rows[0], value: '' }] })).toBe(true);
    // A report doesn't care about the builder.
    const report = newForm('report', 'UTC');
    expect(formDirty(report, { ...report, typed: 'x' })).toBe(false);
  });
});

describe('the footer buttons', () => {
  it('enables Create once a name is typed (4.18)', () => {
    expect(canCreate(newForm('alert', 'UTC'))).toBe(false);
    expect(canCreate({ ...newForm('alert', 'UTC'), name: '  ' })).toBe(false);
    expect(canCreate({ ...newForm('alert', 'UTC'), name: 'A' })).toBe(true);
  });

  it('enables Check with a source and a readable condition', () => {
    expect(canCheck(newForm('alert', 'UTC'), COLUMNS, [])).toBe(false);
    expect(canCheck(KPI, COLUMNS, [])).toBe(true);
    expect(canCheck(KPI, COLUMNS, [{ path: 'condition', code: 'UNKNOWN_COLUMN', message: 'x' }])).toBe(false);
    expect(canCheck({ ...KPI, rows: [] }, COLUMNS, [])).toBe(false);
    expect(canCheck({ ...KPI, type: 'report', rows: [] }, COLUMNS, [])).toBe(true);
  });

  it('needs the dashboard for a PDF report', () => {
    const pdf = { ...KPI, type: 'report' as const, format: 'pdf' as const };
    expect(hasSource(pdf)).toBe(false);
    expect(hasSource({ ...pdf, dashboard: { id: 1, name: 'Sales' } })).toBe(true);
  });

  it('enables Send a test on a channel that is set up, with a good recipient', () => {
    expect(canSendTest(KPI, CHANNELS)).toBe(true);
    expect(canSendTest({ ...KPI, recipients: 'a' }, CHANNELS)).toBe(false);
    expect(canSendTest({ ...KPI, channel: 'slack', recipients: '#sales' }, CHANNELS)).toBe(false);
    expect(canSendTest(KPI, undefined)).toBe(false);
  });
});

describe('titles and errors', () => {
  it('names the dialog and the discard question', () => {
    expect(dialogTitle(false, 'alert')).toBe('New alert');
    expect(dialogTitle(true, 'report')).toBe('Edit digest');
    expect(discardTitle(false, 'alert')).toBe('Discard this alert?');
    expect(discardTitle(true, 'alert')).toBe('Discard your changes?');
  });

  it("reads a failed save's issues", () => {
    expect(issuesFromError({ issues: [{ path: 'recipients', code: 'REQUIRED', message: 'Add one.' }, null] })).toEqual([
      { path: 'recipients', code: 'REQUIRED', message: 'Add one.' }
    ]);
    expect(issuesFromError({})).toBeNull();
    expect(issuesFromError(undefined)).toBeNull();
  });
});

describe('an existing alert', () => {
  const saved: IAlert = {
    id: 7,
    type: 'alert',
    name: 'Region revenue below $250k',
    description: null,
    dataset_id: null,
    chart_id: 21,
    dashboard_id: null,
    source: { kind: 'chart', id: 21, name: 'Revenue by region' },
    condition: { expression: 'revenue < 250000', mode: 'text', rows: [] },
    channel: 'email',
    recipients: ['ops@acme.com', 'cfo@acme.com'],
    format: 'csv',
    schedule_cron: '0 9 * * *',
    timezone: 'America/New_York',
    active: true,
    status: 'active',
    paused_reason: null,
    broken_reason: null,
    next_run_at: null,
    last_triggered_at: null,
    last_status: null,
    last_error: null
  };

  it('opens with its values', () => {
    expect(formFromAlert(saved)).toMatchObject({
      name: 'Region revenue below $250k',
      chart: { id: 21, name: 'Revenue by region' },
      dataset: null,
      conditionMode: 'text',
      typed: 'revenue < 250000',
      recipients: 'ops@acme.com, cfo@acme.com',
      cron: '0 9 * * *',
      timezone: 'America/New_York'
    });
  });

  it('has no changes until something is edited', () => {
    const form = formFromAlert(saved);
    expect(formDirty(form, formFromAlert(saved))).toBe(false);
    expect(formBody(form, COLUMNS).condition).toEqual({ expression: 'revenue < 250000', mode: 'text', rows: [] });
  });

  it('names a source it only knows by id', () => {
    expect(formFromAlert({ ...saved, source: null }).chart).toEqual({ id: 21, name: '#21' });
  });
});
