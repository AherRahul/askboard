/**
 * TV screens as plain functions (plan 06, 3.14 to 3.17 and 4.9): codes, the labels of the TV screens page,
 * and the order a TV plays its pages in.
 */
import { formatWhen } from '../sharing/sharing-logic';
import type { TvPlaylistDashboard, TvScreen } from './tv-api';

export const CODE_LENGTH = 6;
/** The letters and digits a code uses: none that look alike across a room (0, O, 1, I, L). */
export const CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';

/** The code as stored: upper case, only characters a code can have, at most 6. */
export function cleanCode(text: string): string {
  return [...text.toUpperCase()]
    .filter((ch) => CODE_ALPHABET.includes(ch))
    .join('')
    .slice(0, CODE_LENGTH);
}

// ── Labels ──────────────────────────────────────────────────────────────────────────────────────

export function pageLabel(seconds: number): string {
  return seconds < 60 ? `${seconds} s` : `${seconds / 60} min`;
}

export function refreshLabel(minutes: number): string {
  return minutes === 60 ? '1 hour' : `${minutes} min`;
}

/** "Playing", "Paused", "Offline since Dec 28, 2026, 10:57 AM", "Waiting for a TV", ... */
export function statusText(screen: Pick<TvScreen, 'status' | 'last_seen_at' | 'paired_at'>): string {
  switch (screen.status) {
    case 'playing':
      return 'Playing';
    case 'paused':
      return 'Paused';
    case 'waiting':
      return 'Waiting for a TV';
    case 'needs_setup':
      return 'Stopped: save its boards again';
    case 'offline': {
      const since = screen.last_seen_at ?? screen.paired_at;
      return since ? `Offline since ${formatWhen(since)}` : 'Offline';
    }
  }
}

/** "4 boards · 30 s a page · every 5 min". */
export function playlistSummary(screen: Pick<TvScreen, 'dashboards' | 'page_seconds' | 'refresh_minutes'>): string {
  const count = screen.dashboards.length;
  return [
    `${count} ${count === 1 ? 'board' : 'boards'}`,
    `${pageLabel(screen.page_seconds)} a page`,
    `every ${refreshLabel(screen.refresh_minutes)}`
  ].join(' · ');
}

/** A list with one item moved (the dialog's drag and arrow buttons). */
export function moveItem<T>(items: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= items.length || to >= items.length) return items;
  const out = [...items];
  const [item] = out.splice(from, 1);
  out.splice(to, 0, item);
  return out;
}

// ── Playback ────────────────────────────────────────────────────────────────────────────────────

/** One tab of one dashboard; a tab taller than the screen then plays part by part. */
export interface ITvPage {
  dashboard: number;
  /** null is the first ("Board") tab */
  tab: string | null;
}

/** Every dashboard, tab by tab, skipping empty tabs (a dashboard with nothing at all keeps one page). */
export function tvPages(dashboards: Pick<TvPlaylistDashboard, 'dashboard' | 'tiles'>[]): ITvPage[] {
  const pages: ITvPage[] = [];
  dashboards.forEach((item, index) => {
    const keys: (string | null)[] = [null, ...item.dashboard.tabs.map((tab) => tab.key)];
    const used = keys.filter((key) => item.tiles.some((tile) => (tile.tab ?? null) === key));
    for (const tab of used.length > 0 ? used : [null]) pages.push({ dashboard: index, tab });
  });
  return pages;
}

/** Where the TV goes after a page part: the next part of a tall tab, else the next page, looping. */
export function nextStep(
  at: { page: number; part: number },
  parts: number,
  pageCount: number
): { page: number; part: number } {
  if (at.part + 1 < parts) return { page: at.page, part: at.part + 1 };
  return { page: pageCount > 0 ? (at.page + 1) % pageCount : 0, part: 0 };
}

/** How many screens a tab needs: its height over the space under the TV's top bar. */
export function partsOf(contentHeight: number, viewHeight: number): number {
  if (viewHeight <= 0 || contentHeight <= viewHeight + 8) return 1;
  return Math.min(10, Math.ceil(contentHeight / viewHeight));
}
