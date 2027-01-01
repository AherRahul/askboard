/**
 * The schedule picker's rules (plan 10, 3.5.4 and 4.5), apart from the component so they can be tested: the
 * Repeats options, the picker's fields as a cron and back, time zones, and how the next runs read.
 *
 * The server owns the truth (`POST /schedules/preview` reads the cron or phrase, describes it and lists the next
 * runs); this file only turns the controls into a cron and opens a saved cron on the right Repeats option.
 */

export type Repeat = 'minutes' | 'hourly' | 'daily' | 'weekdays' | 'weekly' | 'monthly' | 'custom';

/** The Repeat options, shortest interval first (a hyphen between Mon and Fri). */
export const REPEAT_OPTIONS: { value: Repeat; label: string }[] = [
  { value: 'minutes', label: 'Every few minutes' },
  { value: 'hourly', label: 'Hourly' },
  { value: 'daily', label: 'Daily' },
  { value: 'weekdays', label: 'Weekdays (Mon-Fri)' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'custom', label: 'Custom (cron)' }
];

export const INTERVALS = [5, 10, 15, 30];
export const MINUTES = Array.from({ length: 12 }, (_, i) => i * 5);
/** Monday first, as the toggles show them; the numbers are cron's (Sunday 0). */
export const WEEK_DAYS: { day: number; short: string; name: string }[] = [
  { day: 1, short: 'Mon', name: 'Monday' },
  { day: 2, short: 'Tue', name: 'Tuesday' },
  { day: 3, short: 'Wed', name: 'Wednesday' },
  { day: 4, short: 'Thu', name: 'Thursday' },
  { day: 5, short: 'Fri', name: 'Friday' },
  { day: 6, short: 'Sat', name: 'Saturday' },
  { day: 0, short: 'Sun', name: 'Sunday' }
];
export const MONTH_DAYS = Array.from({ length: 28 }, (_, i) => i + 1);

export const CUSTOM_PLACEHOLDER = '0 9 * * 1-5 or every monday at 8:30';
export const DRAFT_NOTE = "Drafts don't run on their schedule. Publish the automation to start it.";

export interface IScheduleValue {
  /** A 5-field cron; in Custom it may also be a phrase the server reads ("every monday at 8:30"). */
  cron: string;
  timezone: string;
}

export interface IScheduleForm {
  repeat: Repeat;
  /** Every few minutes: 5, 10, 15 or 30. */
  interval: number;
  /** Hourly: the minute, 0 to 55 by 5. */
  minute: number;
  /** Daily, weekdays, weekly, monthly: "HH:MM", 24-hour. */
  time: string;
  /** Weekly: cron day numbers (Sunday 0). */
  days: number[];
  /** Monthly: 1 to 28, or the last day. */
  dayOfMonth: number | 'last';
  /** Custom: the cron or phrase as typed. */
  custom: string;
}

/** A new alert's schedule: Daily at 09:00; the other fields hold their defaults. */
export const DEFAULT_FORM: IScheduleForm = {
  repeat: 'daily',
  interval: 15,
  minute: 0,
  time: '09:00',
  days: [1],
  dayOfMonth: 1,
  custom: ''
};

export const DEFAULT_CRON = '0 9 * * *';

function hourMinute(time: string): [number, number] {
  const match = /^(\d{1,2}):(\d{2})$/.exec(time.trim());
  if (!match) return [9, 0];
  return [Math.min(23, Number(match[1])), Math.min(59, Number(match[2]))];
}

const pad = (n: number): string => String(n).padStart(2, '0');

/** The picker's fields as the cron the server stores (Custom: the text as typed, a cron or a phrase). */
export function formToCron(form: IScheduleForm): string {
  const [hour, minute] = hourMinute(form.time);
  switch (form.repeat) {
    case 'minutes':
      return `*/${form.interval} * * * *`;
    case 'hourly':
      return `${form.minute} * * * *`;
    case 'daily':
      return `${minute} ${hour} * * *`;
    case 'weekdays':
      return `${minute} ${hour} * * 1-5`;
    case 'weekly': {
      const days = [...new Set(form.days)].sort((a, b) => a - b);
      return `${minute} ${hour} * * ${(days.length > 0 ? days : [1]).join(',')}`;
    }
    case 'monthly':
      return `${minute} ${hour} ${form.dayOfMonth === 'last' ? 'L' : form.dayOfMonth} * *`;
    default:
      return form.custom.trim();
  }
}

function whole(text: string, low: number, high: number): number | null {
  if (!/^\d+$/.test(text)) return null;
  const value = Number(text);
  return value >= low && value <= high ? value : null;
}

/** A day-of-week field as sorted cron days (Sunday 0), or null when it isn't a plain list or range. */
export function daysOf(field: string): number[] | null {
  const days = new Set<number>();
  for (const part of field.split(',')) {
    const range = /^(\d)-(\d)$/.exec(part);
    if (range) {
      const low = whole(range[1], 0, 7);
      const high = whole(range[2], 0, 7);
      if (low === null || high === null || low > high) return null;
      for (let day = low; day <= high; day += 1) days.add(day % 7);
    } else {
      const day = whole(part, 0, 7);
      if (day === null) return null;
      days.add(day % 7);
    }
  }
  return [...days].sort((a, b) => a - b);
}

/**
 * A saved cron opened on the Repeats option that writes it (the server's `spec` says the same); anything the
 * controls can't show opens as Custom (cron) with the cron typed in.
 */
export function cronToForm(cron: string): IScheduleForm {
  const text = cron.trim();
  const custom: IScheduleForm = { ...DEFAULT_FORM, repeat: 'custom', custom: text };
  const parts = text.split(/\s+/);
  if (parts.length !== 5) return custom;
  const [minuteField, hourField, domField, monthField, dowField] = parts;
  const every = /^\*\/(\d+)$/.exec(minuteField);
  const restEmpty = hourField === '*' && domField === '*' && monthField === '*' && dowField === '*';
  if (every && restEmpty) {
    const interval = Number(every[1]);
    return INTERVALS.includes(interval) ? { ...DEFAULT_FORM, repeat: 'minutes', interval } : custom;
  }
  const minute = whole(minuteField, 0, 59);
  if (minute !== null && restEmpty) {
    return MINUTES.includes(minute) ? { ...DEFAULT_FORM, repeat: 'hourly', minute } : custom;
  }
  const hour = whole(hourField, 0, 23);
  if (minute === null || hour === null || monthField !== '*') return custom;
  const time = `${pad(hour)}:${pad(minute)}`;
  if (domField === '*' && dowField === '*') return { ...DEFAULT_FORM, repeat: 'daily', time };
  if (domField === '*') {
    const days = daysOf(dowField);
    if (days && days.join(',') === '1,2,3,4,5') return { ...DEFAULT_FORM, repeat: 'weekdays', time };
    if (days && days.length > 0) return { ...DEFAULT_FORM, repeat: 'weekly', time, days };
    return custom;
  }
  if (dowField === '*') {
    if (domField === 'L') return { ...DEFAULT_FORM, repeat: 'monthly', time, dayOfMonth: 'last' };
    const day = whole(domField, 1, 28);
    if (day !== null) return { ...DEFAULT_FORM, repeat: 'monthly', time, dayOfMonth: day };
  }
  return custom;
}

/** Repeats choices that hide the Time field (they run within the hour). */
export const hasTime = (repeat: Repeat): boolean => repeat !== 'minutes' && repeat !== 'hourly' && repeat !== 'custom';

// ── Time zones ──────────────────────────────────────────────────────────────────────────────────

/** The browser's zone: the default of a new alert or digest (an Indian browser may report "Asia/Calcutta"). */
export function browserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  } catch {
    return 'UTC';
  }
}

/** The select shows "America/New York" for readability; the description keeps the zone id "America/New_York". */
export const zoneLabel = (zone: string): string => zone.replace(/_/g, ' ');

/** Every IANA zone the browser knows, plus any zone in use that it lists under another name, sorted. */
export function timeZones(extra: string[] = []): string[] {
  const intl = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
  let zones: string[] = [];
  try {
    zones = intl.supportedValuesOf ? intl.supportedValuesOf('timeZone') : [];
  } catch {
    zones = [];
  }
  return [...new Set([...zones, 'UTC', ...extra.filter(Boolean)])].sort((a, b) => a.localeCompare(b));
}

// ── The preview box ─────────────────────────────────────────────────────────────────────────────

/**
 * One next run in the browser's locale, on the schedule zone's clock: "Mon 4 Jan, 08:30" (en-GB) or
 * "Mon, Jan 4, 08:30 AM" (en-US).
 */
export function formatRun(iso: string, zone: string, locale?: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const options: Intl.DateTimeFormatOptions = {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit'
  };
  try {
    return date.toLocaleString(locale, { ...options, timeZone: zone });
  } catch {
    return date.toLocaleString(locale, options);
  }
}

/** "Next: Mon 4 Jan, 08:30 · Tue 5 Jan, 08:30 · Wed 6 Jan, 08:30": the coming runs, joined by middle dots. */
export function nextLine(runs: string[], zone: string, locale?: string): string {
  return `Next: ${runs.map((run) => formatRun(run, zone, locale)).join(' · ')}`;
}
