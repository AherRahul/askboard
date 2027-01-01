import { describe, expect, it } from 'vitest';
import {
  channelOptions,
  columnChoices,
  toChannelMap,
  defaultFormat,
  deliveryDetail,
  deliveryResult,
  detailLine,
  emptyKind,
  emptyLogText,
  eventToast,
  filterFrom,
  formatOptions,
  lastTriggered,
  listParams,
  pageSizeFor,
  parseRecipients,
  problemLine,
  recipientProblem,
  recipientsCell,
  recipientsText,
  searchFor,
  sendNowToast,
  showingText,
  splitRecipients,
  STAT_CARDS,
  statusOf,
  testSentToast
} from './alerts-logic';
import type { ChannelKey, ChannelMap, IAlert, IDelivery } from './alerts-types';

const alert = (patch: Partial<IAlert> = {}): IAlert => ({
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
  recipients: ['ops@acme.com'],
  format: 'csv',
  schedule_cron: '0 9 * * *',
  timezone: 'America/New_York',
  active: true,
  status: 'active',
  paused_reason: null,
  broken_reason: null,
  next_run_at: '2026-11-30T14:00:00Z',
  last_triggered_at: null,
  last_status: null,
  last_error: null,
  ...patch
});

/** A GET /alerts/channels reply. */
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
  },
  whatsapp: {
    configured: false,
    missing_keys: ['whatsapp.phone_number_id', 'whatsapp.access_token'],
    recipient_format: 'E.164 phone number',
    max_recipients: 20,
    formats: ['none']
  },
  chat: {
    configured: true,
    missing_keys: [],
    recipient_format: 'Team chat channel',
    max_recipients: 5,
    formats: ['none']
  }
};

describe('pills, cards and the address', () => {
  it('reads ?filter= and falls back to Alerts', () => {
    expect(filterFrom(new URLSearchParams(''))).toBe('alerts');
    expect(filterFrom(new URLSearchParams('filter=active'))).toBe('active');
    expect(filterFrom(new URLSearchParams('filter=paused'))).toBe('paused');
    expect(filterFrom(new URLSearchParams('filter=reports'))).toBe('reports');
    expect(filterFrom(new URLSearchParams('filter=nope'))).toBe('alerts');
  });

  it('writes ?filter= for a pill and drops it for Alerts, keeping other parameters', () => {
    expect(searchFor(new URLSearchParams('x=1'), 'reports').toString()).toBe('x=1&filter=reports');
    expect(searchFor(new URLSearchParams('filter=paused&x=1'), 'alerts').toString()).toBe('x=1');
  });

  it('ties each card to a pill, alerts first and digests last', () => {
    expect(STAT_CARDS.map((card) => card.label)).toEqual(['ALERTS', 'ACTIVE ALERTS', 'PAUSED ALERTS', 'DIGESTS']);
    expect(STAT_CARDS.map((card) => card.filter)).toEqual(['alerts', 'active', 'paused', 'reports']);
  });
});

describe("the list's request", () => {
  const state = { filter: 'alerts' as const, q: '', sort: '-updated_at' as const, page: 1 };

  it('sends the right parameters for each pill', () => {
    expect(listParams(state)).toEqual({ page: 1, page_size: 12, sort: '-updated_at', type: 'alert' });
    expect(listParams({ ...state, filter: 'active' })).toMatchObject({ type: 'alert', active: true, page_size: 12 });
    expect(listParams({ ...state, filter: 'paused' })).toMatchObject({ type: 'alert', active: false });
    expect(listParams({ ...state, filter: 'reports', page: 2 })).toEqual({
      page: 2,
      page_size: 9,
      sort: '-updated_at',
      type: 'report'
    });
  });

  it('adds q only when something is typed', () => {
    expect(listParams({ ...state, q: '  revenue ' }).q).toBe('revenue');
    expect('q' in listParams({ ...state, q: '   ' })).toBe(false);
  });

  it('pages 12 alerts or 9 digests', () => {
    expect(pageSizeFor('alerts')).toBe(12);
    expect(pageSizeFor('paused')).toBe(12);
    expect(pageSizeFor('reports')).toBe(9);
  });

  it('writes the paging line', () => {
    expect(showingText(1, 12, 1, 'alerts')).toBe('1-1 of 1 alerts');
    expect(showingText(1, 12, 2, 'active')).toBe('1-2 of 2 alerts');
    expect(showingText(2, 9, 12, 'reports')).toBe('10-12 of 12 digests');
  });

  it('picks the empty state (3.3)', () => {
    expect(emptyKind('alerts', '')).toBe('no-alerts');
    expect(emptyKind('reports', '')).toBe('no-reports');
    expect(emptyKind('active', '')).toBe('no-match');
    expect(emptyKind('paused', '')).toBe('no-match');
    expect(emptyKind('alerts', 'x')).toBe('no-match');
  });
});

describe('how a row reads', () => {
  it('writes the condition and source as an alert’s second line', () => {
    expect(detailLine(alert())).toBe('revenue < 250000 · on Revenue by region');
  });

  it('writes "{FORMAT} · on {source}" for a digest', () => {
    expect(
      detailLine(alert({ type: 'report', condition: {}, source: { kind: 'chart', id: 3, name: 'Revenue by month' } }))
    ).toBe('CSV · on Revenue by month');
    expect(
      detailLine(alert({ type: 'report', format: 'pdf', condition: {}, source: null, dashboard_name: 'Sales' }))
    ).toBe('PDF · on Sales');
  });

  it('shows the last error, or why a broken alert stopped', () => {
    expect(problemLine(alert())).toBeNull();
    expect(problemLine(alert({ last_status: 'failed', last_error: 'SMTP is not configured' }))).toBe(
      'SMTP is not configured'
    );
    expect(problemLine(alert({ status: 'broken', broken_reason: "There's no column revenue in Sales." }))).toBe(
      "There's no column revenue in Sales."
    );
  });

  it('labels the status pill', () => {
    expect(statusOf(alert())).toEqual({ tone: 'active', label: 'ACTIVE' });
    expect(statusOf(alert({ status: 'paused', active: false }))).toEqual({ tone: 'paused', label: 'PAUSED' });
    expect(statusOf(alert({ status: 'broken' }))).toEqual({ tone: 'broken', label: 'BROKEN' });
  });

  it('writes LAST TRIGGERED with the last result or the next run', () => {
    const never = lastTriggered(alert(), 'en-US', 'UTC');
    expect(never).toMatchObject({ main: 'Never triggered', never: true, note: 'NEXT: 11/30/2026, 02:00 PM' });
    const failed = lastTriggered(
      alert({ last_triggered_at: '2026-12-04T22:36:00Z', last_status: 'failed', last_error: 'SMTP is not configured' }),
      'en-US',
      'UTC'
    );
    expect(failed).toMatchObject({ main: '12/04/2026, 10:36 PM', note: 'FAILED', noteTone: 'bad' });
    expect(
      lastTriggered(alert({ last_triggered_at: '2026-12-04T22:36:00Z', last_status: 'sent' }), 'en-US', 'UTC').note
    ).toBe('SENT');
    expect(lastTriggered(alert({ status: 'paused', active: false }), 'en-US', 'UTC').note).toBe('Paused');
    expect(lastTriggered(alert({ type: 'report', condition: {} }), 'en-US', 'UTC').main).toBe('Never sent');
  });

  it('counts recipients', () => {
    expect(recipientsText(1)).toBe('1 recipient');
    expect(recipientsText(3)).toBe('3 recipients');
  });
});

describe('toasts', () => {
  it('says what happened', () => {
    expect(eventToast('alert', 'created')).toBe('Alert created');
    expect(eventToast('report', 'paused')).toBe('Digest paused');
    expect(eventToast('alert', 'deleted')).toBe('Alert deleted');
  });

  it('tells a digest from an alert after Send now', () => {
    expect(sendNowToast('report', 'Daily revenue', null)).toBe('Sending Daily revenue now');
    expect(sendNowToast('alert', 'Low revenue', 'sent')).toBe('Checked: it fired and was sent');
    expect(sendNowToast('alert', 'Low revenue', 'not_fired')).toBe("Checked: it didn't fire, nothing was sent");
    expect(sendNowToast('alert', 'Low revenue', null)).toBe('Checking Low revenue now');
  });

  it('names the test recipients', () => {
    expect(testSentToast(['a@x.com'])).toBe('Test sent to a@x.com');
    expect(testSentToast(['a@x.com', 'b@x.com'])).toBe('Test sent to 2 recipients');
    // Team chat keeps channel ids; the toast shows the channel's name.
    expect(testSentToast(['99'], (id) => (id === '99' ? '#supply-chain' : id))).toBe('Test sent to #supply-chain');
  });
});

describe('channels and formats', () => {
  it('lists the channels in order, team chat included, and marks those not set up', () => {
    expect(channelOptions(CHANNELS)).toEqual([
      { value: 'email', label: 'Email' },
      { value: 'slack', label: 'Slack - Not set up' },
      { value: 'whatsapp', label: 'WhatsApp - Not set up' },
      { value: 'chat', label: 'Team chat' }
    ]);
    expect(channelOptions(undefined)).toEqual([{ value: 'email', label: 'Email' }]);
  });

  it('turns the list reply into a map by channel', () => {
    const list = (Object.keys(CHANNELS) as ChannelKey[]).map((channel) => ({ channel, ...CHANNELS[channel]! }));
    const map = toChannelMap(list);
    expect(Object.keys(map)).toEqual(['email', 'slack', 'whatsapp', 'chat']);
    expect(map.slack?.configured).toBe(false);
    expect(channelOptions(map)).toEqual(channelOptions(CHANNELS));
    expect(toChannelMap(CHANNELS)).toBe(CHANNELS);
    expect(toChannelMap(undefined)).toEqual({});
  });

  it('offers the email formats and "Summary only" elsewhere', () => {
    expect(formatOptions('email', CHANNELS).map((option) => option.label)).toEqual([
      'CSV',
      'PDF',
      'Image',
      'No attachment'
    ]);
    expect(formatOptions('slack', CHANNELS)).toEqual([{ value: 'none', label: 'Summary only' }]);
    expect(defaultFormat('email', CHANNELS)).toBe('csv');
    expect(defaultFormat('whatsapp', CHANNELS)).toBe('none');
  });
});

describe('recipients (3.5.5)', () => {
  it('splits on commas, semicolons and new lines', () => {
    expect(splitRecipients(' a@x.com, b@x.com;\nc@x.com ,, ')).toEqual(['a@x.com', 'b@x.com', 'c@x.com']);
  });

  it('says what is wrong with the first bad entry while typing ("Invalid email address: a")', () => {
    expect(parseRecipients('email', 'a')).toEqual({ valid: [], all: ['a'], problem: 'Invalid email address: a' });
    expect(parseRecipients('email', 'alex@acme-retail.example.com')).toEqual({
      valid: ['alex@acme-retail.example.com'],
      all: ['alex@acme-retail.example.com'],
      problem: null
    });
    expect(parseRecipients('email', 'a@x.com, b').problem).toBe('Invalid email address: b');
    expect(parseRecipients('email', '').problem).toBeNull();
  });

  it('checks Slack channels and users', () => {
    expect(recipientProblem('slack', '#sales')).toBeNull();
    expect(recipientProblem('slack', 'C0123456')).toBeNull();
    expect(recipientProblem('slack', 'U0123456')).toBeNull();
    expect(recipientProblem('slack', 'sales')).toBe('Not a Slack channel or user: sales');
  });

  it('takes Team chat channels by id', () => {
    expect(parseRecipients('chat', '11, 14')).toEqual({ valid: ['11', '14'], all: ['11', '14'], problem: null });
    expect(recipientProblem('chat', '#general')).toBe('Not a Team chat channel: #general');
  });

  it('checks and normalises WhatsApp numbers', () => {
    expect(parseRecipients('whatsapp', '+91 98123-45678, 98123')).toEqual({
      valid: ['+919812345678'],
      all: ['+919812345678', '98123'],
      problem: 'Not a phone number in international format: 98123'
    });
  });
});

describe('the delivery log (3.8)', () => {
  const delivery = (patch: Partial<IDelivery> = {}): IDelivery => ({
    id: 41,
    trigger: 'schedule',
    is_test: false,
    status: 'failed',
    channel: 'email',
    recipients: ['ops@acme.com'],
    rows_read: 4,
    matching_rows: 1,
    error: 'SMTP is not configured',
    started_at: '2026-11-28T14:00:00Z',
    finished_at: '2026-11-28T14:00:02Z',
    ...patch
  });

  it('labels the result', () => {
    expect(deliveryResult('alert', { status: 'sent' })).toEqual({ label: 'Fired', tone: 'amber' });
    expect(deliveryResult('report', { status: 'sent' })).toEqual({ label: 'Sent', tone: 'green' });
    expect(deliveryResult('alert', { status: 'not_fired' })).toEqual({ label: "Didn't fire", tone: 'grey' });
    expect(deliveryResult('alert', { status: 'failed' })).toEqual({ label: 'Failed', tone: 'red' });
    expect(deliveryResult('alert', { status: 'skipped', skip_reason: 'feature_off' })).toEqual({
      label: 'Skipped (feature off)',
      tone: 'grey'
    });
  });

  it('cuts the recipients', () => {
    expect(recipientsCell(['a', 'b', 'c', 'd'])).toBe('a, b +2 more');
    expect(recipientsCell(['a'])).toBe('a');
    expect(recipientsCell([])).toBe('-');
  });

  it('writes the detail', () => {
    expect(deliveryDetail('alert', delivery(), 'revenue < 1')).toBe('SMTP is not configured');
    expect(deliveryDetail('alert', delivery({ status: 'sent', error: null }), 'revenue < 1')).toBe(
      'revenue < 1 · 1 matching row'
    );
    expect(deliveryDetail('alert', delivery({ status: 'not_fired', error: null }), 'revenue < 1')).toBe(
      'No row matched (read 4 rows)'
    );
    expect(deliveryDetail('report', delivery({ status: 'sent', error: null }), '')).toBe('4 rows');
    // One row read is "1 row", not "1 rows".
    expect(deliveryDetail('alert', delivery({ status: 'not_fired', error: null, rows_read: 1 }), 'revenue < 1')).toBe(
      'No row matched (read 1 row)'
    );
    expect(deliveryDetail('report', delivery({ status: 'sent', error: null, rows_read: 1 }), '')).toBe('1 row');
  });

  it('says when the first run is', () => {
    expect(emptyLogText('alert', null)).toBe('Nothing has run yet.');
    expect(emptyLogText('alert', '2026-11-30T14:00:00Z', 'en-US')).toMatch(
      /^Nothing has run yet\. The first check is /
    );
  });
});

describe("the builder's columns", () => {
  it('keeps the server order and marks number columns', () => {
    expect(
      columnChoices([
        { name: 'region', kind: 'text' },
        { name: 'revenue', kind: 'number' },
        { name: 'sold_on', kind: 'date' }
      ])
    ).toEqual([
      { name: 'region', numeric: false },
      { name: 'revenue', numeric: true },
      { name: 'sold_on', numeric: false }
    ]);
    expect(columnChoices(undefined)).toEqual([]);
  });
});
