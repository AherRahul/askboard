/**
 * Query library rules without React (plan 02, 3.15): sort choices, the footer line, the tab in the address.
 */
import { pageRange } from '../../shared/utils/paging';

export const PAGE_SIZE = 15;

/** The sort choices; "Recently changed" comes first and is the default. */
export const SORT_OPTIONS = [
  { value: '-updated_at', label: 'Recently changed' },
  { value: 'name', label: 'Name (A-Z)' },
  { value: '-created_at', label: 'Recently created' }
] as const;

export type SortValue = (typeof SORT_OPTIONS)[number]['value'];

export function isSort(value: string | null): value is SortValue {
  return SORT_OPTIONS.some((option) => option.value === value);
}

/** "1-1 of 1 saved queries" (the noun stays plural). */
export function showingText(page: number, total: number, pageSize = PAGE_SIZE): string {
  const range = pageRange(page, pageSize, total);
  return `${range.from}-${range.to} of ${range.total} saved queries`;
}

export type SavedTab = 'saved' | 'verified';

/** The page's tab lives in `?tab=verified`; anything else is the saved queries tab. */
export function tabFrom(value: string | null): SavedTab {
  return value === 'verified' ? 'verified' : 'saved';
}
