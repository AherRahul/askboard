/**
 * App connectors (plan 13, 3.13 to 3.15): the sign-in pop-up's reply, the card's status line for the copy, the
 * card actions that apply, and the list's refresh while a copy is made.
 */
import { describe, expect, it } from 'vitest';
import {
  anySyncRunning,
  canUpdateNow,
  copyText,
  cutShortNote,
  cutShortSentence,
  NOT_COPIED,
  oauthReply,
  oauthStartUrl,
  providerOf,
  signedInText,
  signInLabel,
  SyncState,
  syncLine,
  UPDATING,
  usesTallyProgram,
  WAITING_FOR_PROGRAM
} from './app-connectors-logic';

const NOW = Date.parse('2026-12-25T10:00:00Z');

function sync(extra: Partial<SyncState> = {}): SyncState {
  return {
    interval: '15m',
    status: 'success',
    error: null,
    synced_at: '2026-12-25T09:55:00Z',
    next_at: '2026-12-25T10:10:00Z',
    table_count: 2,
    row_count: 1204,
    program: null,
    cut_short: [],
    ...extra
  };
}

describe('"Your own account"', () => {
  it('signs in with Google for Sheets and Forms, Microsoft for Excel, and nothing else', () => {
    expect(providerOf('google_sheets')).toBe('google');
    expect(providerOf('google_forms')).toBe('google');
    expect(providerOf('excel_online')).toBe('microsoft');
    expect(providerOf('tally_forms')).toBeNull();
    expect(signInLabel('google')).toBe('Sign in to Google');
    expect(signInLabel('microsoft')).toBe('Sign in to Microsoft');
    expect(signedInText('asha@example.com')).toBe('Signed in as asha@example.com');
    expect(oauthStartUrl('microsoft')).toBe('/api/v2/connectors/oauth/microsoft/start');
  });

  it("reads only the callback page's own message", () => {
    expect(oauthReply({ type: 'connector-oauth', grant_id: 7, account_email: 'a@b.example' })).toEqual({
      grantId: 7,
      email: 'a@b.example'
    });
    expect(oauthReply({ type: 'something-else', grant_id: 7, account_email: 'a@b.example' })).toBeNull();
    expect(oauthReply({ type: 'connector-oauth', grant_id: '7', account_email: 'a@b.example' })).toBeNull();
    expect(oauthReply('connector-oauth')).toBeNull();
    expect(oauthReply(null)).toBeNull();
  });
});

describe('the status line', () => {
  it('shows nothing for server and file connections', () => {
    expect(syncLine(null, NOW)).toBeNull();
    expect(syncLine(undefined, NOW)).toBeNull();
  });

  it('says what the copy holds and when it was updated', () => {
    expect(copyText({ table_count: 1, row_count: 1 })).toBe('1 table · 1 row');
    expect(syncLine(sync(), NOW)).toEqual({ tone: 'ok', text: '2 tables · 1,204 rows · updated 5m ago' });
    expect(syncLine(sync({ status: 'running' }), NOW)).toEqual({ tone: 'busy', text: UPDATING });
    expect(syncLine(sync({ status: null, synced_at: null }), NOW)).toEqual({ tone: 'muted', text: NOT_COPIED });
  });

  it('shows the reason a failed update gives, with the last copy kept', () => {
    const failed = sync({ status: 'failed', error: "The spreadsheet wasn't found: it was moved or deleted." });
    expect(syncLine(failed, NOW)).toEqual({
      tone: 'error',
      text: "Update failed: The spreadsheet wasn't found: it was moved or deleted."
    });
  });

  it('waits for the Tally program, then says when it last sent data', () => {
    const waiting = sync({ status: null, synced_at: null, program: { has_key: true, last_seen_at: null } });
    expect(syncLine(waiting, NOW)).toEqual({ tone: 'muted', text: WAITING_FOR_PROGRAM });
    const sent = sync({ program: { has_key: true, last_seen_at: '2026-12-25T09:00:00Z' }, table_count: 6 });
    expect(syncLine(sent, NOW)).toEqual({ tone: 'ok', text: 'Last sent 1h ago · 6 tables · 1,204 rows' });
  });
});

describe('a MongoDB copy that stopped early', () => {
  const events = { table: 'app_events', rows: 1_000_000, total: 1_307_086, reason: 'limit', newest: true };

  it('says nothing when every collection was copied in full', () => {
    expect(cutShortNote(sync())).toBeNull();
    expect(cutShortNote(null)).toBeNull();
  });

  it('names the collection, how much of it was copied, and why', () => {
    expect(cutShortSentence(events)).toBe(
      'app_events: only the newest 1,000,000 of 1,307,086 documents were copied, the most one update copies.'
    );
    expect(cutShortSentence({ ...events, rows: 250_000, reason: 'time' })).toBe(
      'app_events: only the newest 250,000 of 1,307,086 documents were copied before the update ran out of time.'
    );
    // A view is read in its own order, and a count that isn't known (or was overtaken) is left out
    expect(cutShortSentence({ ...events, total: null, newest: false })).toBe(
      'app_events: only the first 1,000,000 documents were copied, the most one update copies.'
    );
  });

  it('shows the sentence for one collection and the names for several, every sentence in the tooltip', () => {
    const one = cutShortNote(sync({ cut_short: [events] }));
    expect(one).toEqual({ text: cutShortSentence(events), detail: cutShortSentence(events) });
    const tickets = { ...events, table: 'support_tickets', rows: 5_000, total: 12_919, reason: 'time' };
    const reviews = { ...events, table: 'product_reviews', rows: 5_000, total: 5_200 };
    const three = cutShortNote(sync({ cut_short: [events, tickets, reviews] }));
    expect(three?.text).toBe('3 collections were only partly copied: app_events, support_tickets and product_reviews.');
    expect(three?.detail.split('\n')).toEqual([events, tickets, reviews].map(cutShortSentence));
  });
});

describe('card actions and refreshing', () => {
  it('offers "Update now" to app connections the server reads, "Get the Tally program" to the program', () => {
    const program = sync({ program: { has_key: false, last_seen_at: null } });
    expect(canUpdateNow(sync())).toBe(true);
    expect(canUpdateNow(program)).toBe(false);
    expect(canUpdateNow(null)).toBe(false);
    expect(usesTallyProgram(program)).toBe(true);
    expect(usesTallyProgram(sync())).toBe(false);
  });

  it('refreshes the list only while a copy is being made', () => {
    expect(anySyncRunning([{ sync: null }, { sync: sync() }])).toBe(false);
    expect(anySyncRunning([{ sync: null }, { sync: sync({ status: 'running' }) }])).toBe(true);
    expect(anySyncRunning([])).toBe(false);
  });
});
