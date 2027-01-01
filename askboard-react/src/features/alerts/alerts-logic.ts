/**
 * The Alerts & digests page's rules (plan 10, 3.1 to 3.9, 4.6, 4.12), kept apart from the page so they can be tested:
 * the pills and their `?filter=` value, the list's query parameters, how a row reads, the recipients each channel
 * takes, the dialog's labels and texts, and the toasts.
 */
import type {
  AlertFormat,
  AlertType,
  ChannelKey,
  ChannelMap,
  DeliveryStatus,
  IAlert,
  IAlertColumn,
  IAlertStats,
  IChannelInfo,
  IDelivery
} from './alerts-types';

// ── Pills, cards and the address (3.1) ──────────────────────────────────────────────────────────

export type AlertFilter = 'alerts' | 'active' | 'paused' | 'reports';

export const FILTERS: { value: AlertFilter; label: string }[] = [
  { value: 'alerts', label: 'Alerts' },
  { value: 'active', label: 'Active' },
  { value: 'paused', label: 'Paused' },
  { value: 'reports', label: 'Digests' }
];

/** The four stat cards, each tied to a pill and a field of GET /alerts/stats. */
export const STAT_CARDS: { filter: AlertFilter; label: string; stat: keyof IAlertStats }[] = [
  { filter: 'alerts', label: 'ALERTS', stat: 'alerts' },
  { filter: 'active', label: 'ACTIVE ALERTS', stat: 'active' },
  { filter: 'paused', label: 'PAUSED ALERTS', stat: 'paused' },
  { filter: 'reports', label: 'DIGESTS', stat: 'reports' }
];

/** `?filter=` as a pill: none (or anything unknown) is Alerts. */
export function filterFrom(search: URLSearchParams): AlertFilter {
  const value = search.get('filter');
  return value === 'active' || value === 'paused' || value === 'reports' ? value : 'alerts';
}

/** The address for a pill: Alerts drops `filter`, the others set it; other parameters stay. */
export function searchFor(search: URLSearchParams, filter: AlertFilter): URLSearchParams {
  const next = new URLSearchParams(search);
  if (filter === 'alerts') next.delete('filter');
  else next.set('filter', filter);
  return next;
}

// ── The list's request (GET /alerts parameters) ─────────────────────────────────────────────────

export type AlertSort = '-updated_at' | 'name' | 'next_run_at' | '-last_triggered_at';

export const SORTS: { value: AlertSort; label: string }[] = [
  { value: '-updated_at', label: 'Last modified' },
  { value: 'name', label: 'Name' },
  { value: 'next_run_at', label: 'Next run' },
  { value: '-last_triggered_at', label: 'Last triggered' }
];

export function isSort(value: string): value is AlertSort {
  return SORTS.some((option) => option.value === value);
}

/** 12 a page for the alert pills, 9 for Digests (`page_size`): whole rows of cards at each width. */
export function pageSizeFor(filter: AlertFilter): number {
  return filter === 'reports' ? 9 : 12;
}

export interface IAlertListState {
  filter: AlertFilter;
  q: string;
  sort: AlertSort;
  page: number;
}

/** GET /alerts's query: `type`, `active` for Active and Paused, paging, sort, and `q` when something is typed. */
export function listParams(state: IAlertListState): Record<string, string | number | boolean> {
  const params: Record<string, string | number | boolean> = {
    page: state.page,
    page_size: pageSizeFor(state.filter),
    sort: state.sort,
    type: state.filter === 'reports' ? 'report' : 'alert'
  };
  if (state.filter === 'active') params.active = true;
  if (state.filter === 'paused') params.active = false;
  const q = state.q.trim();
  if (q) params.q = q;
  return params;
}

/** "1-2 of 2 alerts"; "... digests" on the Digests pill. */
export function showingText(page: number, pageSize: number, total: number, filter: AlertFilter): string {
  const noun = filter === 'reports' ? 'digests' : 'alerts';
  if (total <= 0) return `0 of 0 ${noun}`;
  const from = Math.min((page - 1) * pageSize + 1, total);
  const to = Math.min(page * pageSize, total);
  return `${from}-${to} of ${total} ${noun}`;
}

/** What the content area shows with no rows (3.3): an empty state with its button, or the one grey line. */
export type EmptyKind = 'no-alerts' | 'no-reports' | 'no-match';

export function emptyKind(filter: AlertFilter, q: string): EmptyKind {
  if (q.trim()) return 'no-match';
  if (filter === 'alerts') return 'no-alerts';
  if (filter === 'reports') return 'no-reports';
  return 'no-match';
}

export const NO_MATCH = 'No results. Change the search or the filter and try again.';

// ── How a row reads (3.4) ───────────────────────────────────────────────────────────────────────

const FORMAT_LABELS: Record<AlertFormat, string> = { csv: 'CSV', pdf: 'PDF', image: 'Image', none: 'No attachment' };

/** The Format select's label for a value. */
export function formatLabel(format: AlertFormat): string {
  return FORMAT_LABELS[format] ?? format.toUpperCase();
}

/** The condition text of an alert (`condition.expression`), '' when it has none. */
export function expressionOf(alert: Pick<IAlert, 'condition'>): string {
  const expression = (alert.condition as { expression?: unknown } | null)?.expression;
  return typeof expression === 'string' ? expression.trim() : '';
}

/** The name the row and the dialog show for the source (the server's `source`, else the picker names). */
export function sourceName(alert: IAlert): string {
  if (alert.source?.name) return alert.source.name;
  return alert.chart_name || alert.dataset_name || alert.dashboard_name || '';
}

/**
 * The row's italic second line: "{condition} · on {source}" for an alert, "{FORMAT} · on {source}" for a
 * report. A missing part is left out.
 */
export function detailLine(alert: IAlert): string {
  const first = alert.type === 'report' ? formatLabel(alert.format) : expressionOf(alert);
  const source = sourceName(alert);
  if (first && source) return `${first} · on ${source}`;
  if (source) return `on ${source}`;
  return first;
}

/** The red third line: why a broken alert stopped, else the last delivery's error. */
export function problemLine(alert: IAlert): string | null {
  if (alert.status === 'broken')
    return alert.broken_reason || 'This alert stopped: its condition no longer fits its source.';
  if (alert.last_status === 'failed' && alert.last_error) return alert.last_error;
  return null;
}

export type StatusTone = 'active' | 'paused' | 'broken';

/** The STATUS pill: ACTIVE, PAUSED, BROKEN. */
export function statusOf(alert: Pick<IAlert, 'status' | 'active'>): { tone: StatusTone; label: string } {
  if (alert.status === 'broken') return { tone: 'broken', label: 'BROKEN' };
  if (alert.status === 'paused' || !alert.active) return { tone: 'paused', label: 'PAUSED' };
  return { tone: 'active', label: 'ACTIVE' };
}

/** A date and time in the browser's locale, "12/04/2026, 10:36 PM" in en-US. */
export function formatWhen(iso: string, locale?: string, timeZone?: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale, {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    timeZone
  });
}

export interface ILastTriggered {
  /** The date, or "Never triggered" / "Never sent". */
  main: string;
  never: boolean;
  /** The tiny line under it: FAILED, SENT, Paused or NEXT: date. */
  note: string | null;
  noteTone: 'bad' | 'good' | 'muted';
}

/**
 * The LAST TRIGGERED cell: the last time it fired (a digest: sent) or "Never triggered", and under it the last
 * delivery's result (FAILED or SENT), "Paused" for a paused row, else the next run
 * ("NEXT: 11/30/2026, 09:00 AM").
 */
export function lastTriggered(alert: IAlert, locale?: string, timeZone?: string): ILastTriggered {
  const never = !alert.last_triggered_at;
  const main = alert.last_triggered_at
    ? formatWhen(alert.last_triggered_at, locale, timeZone)
    : alert.type === 'report'
      ? 'Never sent'
      : 'Never triggered';
  if (statusOf(alert).tone === 'paused') return { main, never, note: 'Paused', noteTone: 'muted' };
  if (alert.last_status === 'failed') return { main, never, note: 'FAILED', noteTone: 'bad' };
  if (alert.last_triggered_at && alert.last_status === 'sent') return { main, never, note: 'SENT', noteTone: 'good' };
  if (alert.next_run_at && alert.status !== 'broken') {
    return { main, never, note: `NEXT: ${formatWhen(alert.next_run_at, locale, timeZone)}`, noteTone: 'muted' };
  }
  return { main, never, note: null, noteTone: 'muted' };
}

/** "1 recipient", "3 recipients". */
export function recipientsText(count: number): string {
  return `${count} ${count === 1 ? 'recipient' : 'recipients'}`;
}

// ── Toasts and confirmations (3.5 to 3.9) ───────────────────────────────────────────────────────

const NOUN: Record<AlertType, string> = { alert: 'Alert', report: 'Digest' };

export function nounOf(type: AlertType): string {
  return NOUN[type];
}

export type AlertEvent = 'created' | 'saved' | 'paused' | 'resumed' | 'deleted' | 'duplicated';

/** "Alert created", "Digest paused", "Alert deleted"... */
export function eventToast(type: AlertType, event: AlertEvent): string {
  return `${NOUN[type]} ${event}`;
}

export function deleteTitle(name: string): string {
  return `Delete ${name}?`;
}

export const DELETE_TEXT = "It stops at once and its delivery log is deleted. This can't be undone.";

/** The toast after "Send now" (3.9): a digest sends; an alert checks and says whether it fired. */
export function sendNowToast(type: AlertType, name: string, status: DeliveryStatus | null): string {
  if (type === 'report') return `Sending ${name} now`;
  if (status === 'sent') return 'Checked: it fired and was sent';
  if (status === 'not_fired') return "Checked: it didn't fire, nothing was sent";
  if (status === 'failed') return 'Checked: it fired, but the message could not be sent. See the delivery log.';
  if (status === 'skipped') return 'Checked: it was skipped. See the delivery log.';
  return `Checking ${name} now`;
}

/** The query key of the Team chat channels the Recipients picker lists (GET /alerts/chat-channels). */
export const CHAT_CHANNELS_KEY = ['alerts', 'chat-channels'];

/** "#supply-chain" for a picked channel id, from the picker's list (the id itself if it isn't there). */
export function chatChannelLabel(channels: { id: number | string; name: string }[] | undefined, id: string): string {
  const channel = channels?.find((item) => String(item.id) === id);
  return channel ? `#${channel.name}` : id;
}

/**
 * "Test sent to a@x.com", "Test sent to #supply-chain" or "Test sent to 3 recipients" (3.5.6). `label` turns a
 * stored recipient into what people know it by: Team chat stores channel ids, so the dialog passes their names.
 */
export function testSentToast(recipients: string[], label: (recipient: string) => string = (r) => r): string {
  if (recipients.length === 1) return `Test sent to ${label(recipients[0])}`;
  return `Test sent to ${recipients.length} recipients`;
}

// ── Channels, formats and recipients (3.5.5, 4.12) ──────────────────────────────────────────────

export const CHANNEL_LABELS: Record<ChannelKey, string> = {
  email: 'Email',
  slack: 'Slack',
  whatsapp: 'WhatsApp',
  chat: 'Team chat'
};

/**
 * GET /alerts/channels as a map by channel. The server replies with a list in its order (each item has `channel`);
 * a reply that is already a map is kept as is.
 */
export function toChannelMap(reply: IChannelInfo[] | ChannelMap | null | undefined): ChannelMap {
  if (!reply) return {};
  if (!Array.isArray(reply)) return reply;
  const map: ChannelMap = {};
  for (const item of reply) if (item.channel) map[item.channel] = item;
  return map;
}

/** The channels in the order GET /alerts/channels lists them. */
const CHANNEL_ORDER: ChannelKey[] = ['email', 'slack', 'whatsapp', 'chat'];

/**
 * The Channel select's options in the reply's order; a channel that isn't set up keeps its place with " - Not set up".
 * Team chat (phase 13) is listed like the others; its recipients are chat channel ids picked from a list.
 */
export function channelOptions(channels: ChannelMap | undefined): { value: ChannelKey; label: string }[] {
  const keys = channels ? (Object.keys(channels) as ChannelKey[]) : ['email' as ChannelKey];
  const ordered = [...keys].sort((a, b) => CHANNEL_ORDER.indexOf(a) - CHANNEL_ORDER.indexOf(b));
  return ordered.map((key) => ({
    value: key,
    label: channels?.[key] && !channels[key]?.configured ? `${CHANNEL_LABELS[key]} - Not set up` : CHANNEL_LABELS[key]
  }));
}

/** The Format select: the channel's formats; a channel without attachments shows one disabled "Summary only". */
export function formatOptions(
  channel: ChannelKey,
  channels: ChannelMap | undefined
): { value: AlertFormat; label: string }[] {
  const formats = channels?.[channel]?.formats ?? (channel === 'email' ? ['csv', 'pdf', 'image', 'none'] : ['none']);
  if (channel !== 'email') return [{ value: 'none', label: 'Summary only' }];
  return formats.map((format) => ({ value: format, label: formatLabel(format) }));
}

/** The format a channel starts with: CSV for email, none for the others. */
export function defaultFormat(channel: ChannelKey, channels: ChannelMap | undefined): AlertFormat {
  const formats = channels?.[channel]?.formats;
  if (channel !== 'email') return 'none';
  return formats?.includes('csv') || !formats?.length ? 'csv' : formats[0];
}

export const RECIPIENT_PLACEHOLDERS: Record<ChannelKey, string> = {
  email: 'a@x.com, b@x.com',
  slack: '#sales, C0123456, U0123456',
  whatsapp: '+14155550134, +919812345678',
  chat: 'Choose a channel'
};

/** The entries of the Recipients field: split on commas, semicolons and new lines; blanks dropped. */
export function splitRecipients(text: string): string[] {
  return text
    .split(/[,;\n]/)
    .map((entry) => entry.trim())
    .filter(Boolean);
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const SLACK = /^(#[a-z0-9][a-z0-9._-]{0,79}|[CGDUW][A-Z0-9]{6,})$/;
const PHONE = /^\+[1-9]\d{7,14}$/;

/** A WhatsApp number as E.164: spaces, dashes, dots and brackets dropped. */
export function normalisePhone(entry: string): string {
  return entry.replace(/[\s\-().]/g, '');
}

/** Why one entry can't be a recipient of the channel, or null (e.g. "Invalid email address: a"). */
export function recipientProblem(channel: ChannelKey, entry: string): string | null {
  switch (channel) {
    case 'email':
      return EMAIL.test(entry) ? null : `Invalid email address: ${entry}`;
    case 'slack':
      return SLACK.test(entry) ? null : `Not a Slack channel or user: ${entry}`;
    case 'whatsapp':
      return PHONE.test(normalisePhone(entry)) ? null : `Not a phone number in international format: ${entry}`;
    case 'chat':
      // Team chat channels are picked from GET /alerts/chat-channels and stored by id (plan 13, 3.19).
      return /^\d+$/.test(entry) ? null : `Not a Team chat channel: ${entry}`;
    default:
      return null;
  }
}

export interface IRecipients {
  /** The entries that pass the channel's check, as they are sent (WhatsApp numbers normalised). */
  valid: string[];
  /** Every entry as typed, for saving (the server refuses bad ones with their issue). */
  all: string[];
  /** The first bad entry's message, shown under the field as it is typed. */
  problem: string | null;
}

export function parseRecipients(channel: ChannelKey, text: string): IRecipients {
  const all = splitRecipients(text);
  const valid: string[] = [];
  let problem: string | null = null;
  for (const entry of all) {
    const message = recipientProblem(channel, entry);
    if (message) problem ??= message;
    else valid.push(channel === 'whatsapp' ? normalisePhone(entry) : entry);
  }
  return { valid, all: channel === 'whatsapp' ? all.map(normalisePhone) : all, problem };
}

// ── The delivery log (3.8) ──────────────────────────────────────────────────────────────────────

export type ResultTone = 'amber' | 'grey' | 'green' | 'red';

const SKIP_REASONS: Record<string, string> = {
  paused: 'paused',
  feature_off: 'feature off',
  already_running: 'already running',
  owner_inactive: 'owner left'
};

/** The RESULT pill: "Fired" (an alert that fired), "Sent" (a digest), "Didn't fire", "Failed", "Skipped (why)". */
export function deliveryResult(
  type: AlertType,
  delivery: Pick<IDelivery, 'status' | 'skip_reason'>
): {
  label: string;
  tone: ResultTone;
} {
  switch (delivery.status) {
    case 'sent':
      return type === 'report' ? { label: 'Sent', tone: 'green' } : { label: 'Fired', tone: 'amber' };
    case 'not_fired':
      return { label: "Didn't fire", tone: 'grey' };
    case 'failed':
      return { label: 'Failed', tone: 'red' };
    default: {
      const why = delivery.skip_reason ? (SKIP_REASONS[delivery.skip_reason] ?? delivery.skip_reason) : null;
      return { label: why ? `Skipped (${why})` : 'Skipped', tone: 'grey' };
    }
  }
}

/** The TO cell: the first two recipients, then "+{n} more". */
export function recipientsCell(recipients: string[], shown = 2): string {
  if (recipients.length === 0) return '-';
  const head = recipients.slice(0, shown).join(', ');
  const rest = recipients.length - shown;
  return rest > 0 ? `${head} +${rest} more` : head;
}

/** "1 row", "4 rows". */
const rowCount = (count: number): string => `${count} ${count === 1 ? 'row' : 'rows'}`;

/** The DETAIL cell (without the Test badge): the error for a failure, the matches for a fire, the rows for a digest. */
export function deliveryDetail(type: AlertType, delivery: IDelivery, expression: string): string {
  if (delivery.status === 'failed') return delivery.error || 'The message could not be sent.';
  if (delivery.status === 'skipped') return delivery.error || '';
  if (type === 'alert') {
    if (delivery.status === 'not_fired') {
      return delivery.rows_read != null ? `No row matched (read ${rowCount(delivery.rows_read)})` : 'No row matched';
    }
    const matches =
      delivery.matching_rows != null
        ? `${delivery.matching_rows} matching ${delivery.matching_rows === 1 ? 'row' : 'rows'}`
        : '';
    return [expression, matches].filter(Boolean).join(' · ');
  }
  if (delivery.attachment_name) return delivery.attachment_name;
  return delivery.rows_read != null ? rowCount(delivery.rows_read) : '';
}

/** The empty log (3.8): "Nothing has run yet. The first check is {next run}." */
export function emptyLogText(type: AlertType, nextRun: string | null, locale?: string): string {
  if (!nextRun) return 'Nothing has run yet.';
  const when = formatWhen(nextRun, locale);
  return type === 'report'
    ? `Nothing has run yet. The first send is ${when}.`
    : `Nothing has run yet. The first check is ${when}.`;
}

export const DELIVERY_PAGE_SIZE = 20;

// ── The builder's columns (4.2) ─────────────────────────────────────────────────────────────────

/**
 * GET /alerts/columns as the builder's choices, in the server's order (a chart's group-by columns then its measures;
 * a dataset's columns A to Z). Only `number` columns are numeric: a value typed for them goes in bare.
 */
export function columnChoices(columns: IAlertColumn[] | undefined): { name: string; numeric: boolean }[] {
  return (columns ?? []).map((column) => ({ name: column.name, numeric: column.kind === 'number' }));
}
