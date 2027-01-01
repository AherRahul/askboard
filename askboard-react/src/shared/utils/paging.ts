/**
 * Page maths for the list footers ("1-15 of 40", the page buttons), kept apart so it can be tested.
 */

export interface IRange {
  from: number;
  to: number;
  total: number;
}

/** The rows a page shows, counted from 1; an empty list is 0 to 0. */
export function pageRange(page: number, pageSize: number, total: number): IRange {
  if (total <= 0) return { from: 0, to: 0, total: 0 };
  const from = (page - 1) * pageSize + 1;
  return { from: Math.min(from, total), to: Math.min(page * pageSize, total), total };
}

export function pageCount(pageSize: number, total: number): number {
  return Math.max(1, Math.ceil(total / pageSize));
}

/** Page buttons: every page up to 7; beyond that the first, the last and the current one's neighbours, with gaps. */
export function pageItems(current: number, pages: number): (number | 'gap')[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, index) => index + 1);
  const keep = new Set([1, pages, current - 1, current, current + 1].filter((page) => page >= 1 && page <= pages));
  if (current <= 3) [2, 3, 4].forEach((page) => keep.add(page));
  if (current >= pages - 2) [pages - 3, pages - 2, pages - 1].forEach((page) => keep.add(page));
  const sorted = [...keep].sort((a, b) => a - b);
  const items: (number | 'gap')[] = [];
  sorted.forEach((page, index) => {
    if (index > 0 && page - sorted[index - 1] > 1) items.push('gap');
    items.push(page);
  });
  return items;
}
