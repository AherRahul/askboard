/**
 * Quick Launcher rules without React (plan 00, 3.15), so they can be tested on their own.
 *
 * Groups, in order: ACTIONS, BOARDS, CHARTS, DATASETS, PAGES. Actions and pages are filtered here
 * by the typed text (case-insensitive substring on the label) and by permission; boards, charts
 * and datasets come from the server (phases 03 to 05) already filtered. Empty groups are hidden.
 */
import { LucideIcon } from 'lucide-react';

export interface ILauncherRow {
  id: string;
  label: string;
  /** Grey text after the label (a description, a dataset name, a page's group). */
  hint?: string;
  icon: LucideIcon;
  /** Where Enter goes (an in-app path). */
  path: string;
}

export interface ILauncherGroup {
  heading: string;
  rows: ILauncherRow[];
}

/** Case-insensitive substring match on the label; an empty query matches everything. */
export function matches(label: string, query: string): boolean {
  const needle = query.trim().toLowerCase();
  return needle === '' || label.toLowerCase().includes(needle);
}

/** Drop empty groups; the result keeps the order given. */
export function nonEmpty(groups: ILauncherGroup[]): ILauncherGroup[] {
  return groups.filter((group) => group.rows.length > 0);
}

/** All rows in display order, for the highlight index. */
export function flatRows(groups: ILauncherGroup[]): ILauncherRow[] {
  return groups.flatMap((group) => group.rows);
}

/** Arrow keys move the highlight and wrap at both ends. */
export function moveHighlight(index: number, delta: 1 | -1, count: number): number {
  if (count === 0) return 0;
  return (index + delta + count) % count;
}

/** "Ctrl+K" / "⌘K" anywhere, also inside text fields and editors. */
export function isLauncherShortcut(
  event: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey' | 'shiftKey'>
): boolean {
  return (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'k';
}

/**
 * True when the key went to a code editor that has its own Ctrl+K chords (Monaco), so the launcher stays shut.
 * An editor inside `[data-pass-ctrl-k]` (the Python editor's, plan 11 3.21) leaves Ctrl+K to the launcher.
 */
export function ownsCtrlK(target: EventTarget | null): boolean {
  return (
    typeof Element !== 'undefined' &&
    target instanceof Element &&
    target.closest('.monaco-editor') !== null &&
    target.closest('[data-pass-ctrl-k]') === null
  );
}

/** Ctrl+Enter / ⌘+Enter opens the row in a new browser tab. */
export function opensNewTab(event: Pick<KeyboardEvent, 'ctrlKey' | 'metaKey'>): boolean {
  return event.ctrlKey || event.metaKey;
}
