/**
 * Board usage, the pure parts (plan 13 part D: 3.16 and 4.13).
 *
 * - createOpenTimer: a dashboard or tab counts as opened after about 3 seconds on screen. Each page shown starts a
 *   3-second timer that runs only while the browser tab is visible (Page Visibility API); when it ends, the
 *   page is sent once. Flipping away before 3 seconds sends nothing. The server de-duplicates the same person
 *   within 30 minutes, so a page is sent at most once per mount here and the server decides the rest.
 * - pageKeyOf: the page as the server counts it. The address writes the first tab as `tab=` (null in the
 *   view state), a cover page as no tab; usage rows use `""` for the first tab and null for a cover page.
 * - The usage panel and page helpers: periods, the "Who opened it" rows, the never-opened note, sparkline
 *   geometry and table sorting.
 */

export const OPEN_AFTER_MS = 3000;

export const PERIODS = [
  { value: '7', label: 'Last 7 days' },
  { value: '30', label: 'Last 30 days' },
  { value: '90', label: 'Last 90 days' },
  { value: '365', label: 'Last 365 days' }
];

export const COUNTING_NOTE =
  'An open is counted after about 3 seconds on the page. The same person within 30 minutes counts once. Kept for 400 days.';

export const PUBLIC_ROW = 'Public link or embed (no names)';
export const NEVER_OPENED_DAYS = 90;

// ── Counting opens ───────────────────────────────────────────────────────────────────────────────

export interface IOpenTimerDeps {
  /** Sends one page (`""` first tab, a tab key, or null for a cover page). */
  send: (page: string | null) => void;
  isVisible: () => boolean;
  delayMs?: number;
  setTimer?: (fn: () => void, ms: number) => number;
  clearTimer?: (id: number) => void;
}

export interface IOpenTimer {
  /** The page now on screen (undefined while the dashboard hasn't loaded). */
  show: (page: string | null | undefined) => void;
  /** The browser tab became visible or hidden. */
  visibility: (visible: boolean) => void;
  stop: () => void;
}

/** Sends each page once it has been on screen, visible, for 3 seconds without interruption. */
export function createOpenTimer({
  send,
  isVisible,
  delayMs = OPEN_AFTER_MS,
  setTimer = (fn, ms) => window.setTimeout(fn, ms),
  clearTimer = (id) => window.clearTimeout(id)
}: IOpenTimerDeps): IOpenTimer {
  const sent = new Set<string>();
  let current: string | null | undefined;
  let timer: number | null = null;

  const keyOf = (page: string | null): string => (page === null ? '\u0000cover' : page);
  const cancel = (): void => {
    if (timer !== null) clearTimer(timer);
    timer = null;
  };
  const arm = (): void => {
    cancel();
    if (current === undefined || !isVisible()) return;
    const page = current;
    if (sent.has(keyOf(page))) return;
    timer = setTimer(() => {
      timer = null;
      sent.add(keyOf(page));
      send(page);
    }, delayMs);
  };

  return {
    show(page) {
      if (page === current && timer !== null) return; // same page, already waiting
      current = page;
      arm();
    },
    visibility(visible) {
      if (visible) arm();
      else cancel();
    },
    stop: cancel
  };
}

/** The view state's tab (`null` first tab, a key, or the cover marker) as the page the server counts. */
export function pageKeyOf(tab: string | null, cover: string): string | null {
  if (tab === cover) return null;
  return tab ?? '';
}

// ── Reading the numbers ──────────────────────────────────────────────────────────────────────────

/** "2026-12-25" as a local date (no time zone shift). */
export function dayDate(day: string): Date {
  const [y, m, d] = day.split('-').map(Number);
  return new Date(y, (m ?? 1) - 1, d ?? 1);
}

const WHEN = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

/** A last-opened time ("25 Dec, 2:30 pm"), or "-" when never. */
export function formatWhen(value: string | null | undefined): string {
  return value ? WHEN.format(new Date(value)) : '-';
}

export interface IUsagePerson {
  user_id: number;
  name: string;
  opens: number;
  last_opened_at: string;
}

export interface IWhoRow {
  key: string;
  name: string;
  opens: number;
  lastOpenedAt: string | null;
  isPublic: boolean;
}

/** "Who opened it": people by opens, then one unnamed row for public links and embeds when they opened it. */
export function whoRows(people: IUsagePerson[], publicOpens: number, publicLast: string | null): IWhoRow[] {
  const rows: IWhoRow[] = people.map((p) => ({
    key: `u${p.user_id}`,
    name: p.name,
    opens: p.opens,
    lastOpenedAt: p.last_opened_at,
    isPublic: false
  }));
  if (publicOpens > 0) {
    rows.push({ key: 'public', name: PUBLIC_ROW, opens: publicOpens, lastOpenedAt: publicLast, isPublic: true });
  }
  return rows;
}

/** The grey line shown until the "Not opened in 90 days" list can be trusted. */
export function neverOpenedNote(countingDays: number): string {
  return `This list appears after ${NEVER_OPENED_DAYS} days of counting (${countingDays} ${
    countingDays === 1 ? 'day' : 'days'
  } so far).`;
}

/** "1 open", "12 opens". */
export function opensLabel(n: number): string {
  return `${n.toLocaleString()} ${n === 1 ? 'open' : 'opens'}`;
}

export interface ISparkBar {
  x: number;
  y: number;
  width: number;
  height: number;
  value: number;
}

/**
 * Bars for a small sparkline: one per value, a 1px gap between them, the tallest value reaching the top.
 * Zero days get a 1px stub so the row of days stays readable. Heights are rounded to whole pixels.
 */
export function sparkBars(values: number[], width: number, height: number, gap = 1): ISparkBar[] {
  if (values.length === 0) return [];
  const max = Math.max(...values, 0);
  const barWidth = Math.max((width - gap * (values.length - 1)) / values.length, 1);
  return values.map((value, i) => {
    const h = max === 0 || value === 0 ? 1 : Math.max(Math.round((value / max) * height), 2);
    return { x: i * (barWidth + gap), y: height - h, width: barWidth, height: h, value };
  });
}

export type UsageSortKey = 'name' | 'opens' | 'people' | 'last_opened_at';

export interface IUsageRow {
  dashboard_id: number;
  name: string;
  opens: number;
  people: number;
  last_opened_at: string | null;
}

/** The workspace table's sort: numbers and dates largest first by default, names A to Z; ties by name. */
export function sortUsageRows<T extends IUsageRow>(rows: T[], key: UsageSortKey, descending: boolean): T[] {
  const byName = (a: T, b: T): number => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' });
  const time = (row: T): number => (row.last_opened_at ? Date.parse(row.last_opened_at) : -Infinity);
  const primary = (a: T, b: T): number => {
    if (key === 'name') return byName(a, b);
    if (key === 'last_opened_at') {
      const [av, bv] = [time(a), time(b)];
      return av === bv ? 0 : av < bv ? -1 : 1; // -Infinity - -Infinity is NaN, so compare instead
    }
    return a[key] - b[key];
  };
  // Ties always read A to Z, whichever way the column is sorted.
  return [...rows].sort((a, b) => (descending ? -primary(a, b) : primary(a, b)) || byName(a, b));
}
