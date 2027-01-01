/**
 * The calendar date filter's rules (plan 08, 3.22 "Date popover"), kept apart from the control so they can be
 * tested: the presets, a range picked with two clicks on the calendar, the month grid, the button's text and the
 * range as the API's `from` and `to`.
 *
 * Days are the browser's own days, written YYYY-MM-DD; they go to the API as UTC instants: `from` is the first
 * day's midnight and `to` the midnight after the last day (not included).
 */

export type RangePreset = 'all' | 'today' | 'yesterday' | '7d' | '30d' | 'this_month' | 'last_month' | 'ytd' | 'custom';

export interface IDateRange {
  preset: RangePreset;
  /** A custom range's first and last day (YYYY-MM-DD). */
  start?: string;
  end?: string;
}

export const ALL_DATES: IDateRange = { preset: 'all' };

/** The popover's PRESETS column, the nearest ranges first. */
export const RANGE_PRESETS: { value: Exclude<RangePreset, 'all' | 'custom'>; label: string }[] = [
  { value: 'today', label: 'Today' },
  { value: 'yesterday', label: 'Yesterday' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: 'this_month', label: 'This month' },
  { value: 'last_month', label: 'Last month' },
  { value: 'ytd', label: 'Year to date' }
];

export const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];

// ── Days ────────────────────────────────────────────────────────────────────────────────────────

const pad = (value: number): string => String(value).padStart(2, '0');

/** A date's day in the browser's zone, as YYYY-MM-DD. */
export function dayKey(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** YYYY-MM-DD as the browser's midnight that day, or null. */
export function parseDay(day: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (!match) return null;
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

const shift = (date: Date, days: number): Date => new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);

/** The first and last day a range covers, or `{}` for all dates. */
export function rangeDays(range: IDateRange, now: Date = new Date()): { start?: string; end?: string } {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  switch (range.preset) {
    case 'today':
      return { start: dayKey(today), end: dayKey(today) };
    case 'yesterday':
      return { start: dayKey(shift(today, -1)), end: dayKey(shift(today, -1)) };
    case '7d':
      return { start: dayKey(shift(today, -6)), end: dayKey(today) };
    case '30d':
      return { start: dayKey(shift(today, -29)), end: dayKey(today) };
    case 'this_month':
      return { start: dayKey(new Date(today.getFullYear(), today.getMonth(), 1)), end: dayKey(today) };
    case 'last_month':
      return {
        start: dayKey(new Date(today.getFullYear(), today.getMonth() - 1, 1)),
        end: dayKey(new Date(today.getFullYear(), today.getMonth(), 0))
      };
    case 'ytd':
      return { start: dayKey(new Date(today.getFullYear(), 0, 1)), end: dayKey(today) };
    case 'custom':
      return { start: range.start, end: range.end ?? range.start };
    default:
      return {};
  }
}

/** The range as the API's `from` and `to` (UTC instants; `to` not included). */
export function rangeParams(range: IDateRange, now: Date = new Date()): { from?: string; to?: string } {
  const { start, end } = rangeDays(range, now);
  const first = start ? parseDay(start) : null;
  const last = end ? parseDay(end) : null;
  return {
    ...(first ? { from: first.toISOString() } : {}),
    ...(last ? { to: shift(last, 1).toISOString() } : {})
  };
}

const dayFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

/** The button's and the popover footer's text: "All dates", a preset's name, or the days picked. */
export function rangeLabel(range: IDateRange): string {
  if (range.preset === 'all') return 'All dates';
  if (range.preset !== 'custom') return RANGE_PRESETS.find((p) => p.value === range.preset)?.label ?? 'All dates';
  const first = range.start ? parseDay(range.start) : null;
  const last = range.end ? parseDay(range.end) : null;
  if (!first) return 'All dates';
  if (!last || range.end === range.start) return dayFormat.format(first);
  return `${dayFormat.format(first)} - ${dayFormat.format(last)}`;
}

// ── Picking on the calendar ─────────────────────────────────────────────────────────────────────

/**
 * A click on a day: the first click starts a range, the second ends it (either order); a click after a finished
 * range (or a preset) starts a new one.
 */
export function pickDay(draft: IDateRange, day: string): IDateRange {
  if (draft.preset === 'custom' && draft.start && !draft.end) {
    return day < draft.start ? { preset: 'custom', start: day, end: draft.start } : { ...draft, end: day };
  }
  return { preset: 'custom', start: day };
}

/** What Apply keeps: a range with only its first day picked covers that one day. */
export function finished(draft: IDateRange): IDateRange {
  if (draft.preset === 'custom' && draft.start && !draft.end) return { ...draft, end: draft.start };
  return draft;
}

/** Whether a day is the range's edge or inside it, for the calendar's shading. */
export function dayState(day: string, days: { start?: string; end?: string }): 'edge' | 'inside' | null {
  if (!days.start) return null;
  const end = days.end ?? days.start;
  if (day === days.start || day === end) return 'edge';
  return day > days.start && day < end ? 'inside' : null;
}

/** The weeks shown for a month: Sunday first, from the week holding the 1st to the week holding the last day. */
export function monthWeeks(year: number, month: number): Date[][] {
  const first = new Date(year, month, 1);
  const last = new Date(year, month + 1, 0);
  const weeks: Date[][] = [];
  let cursor = shift(first, -first.getDay());
  while (cursor <= last) {
    weeks.push(Array.from({ length: 7 }, (_, index) => shift(cursor, index)));
    cursor = shift(cursor, 7);
  }
  return weeks;
}
