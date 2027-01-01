/**
 * The pure parts of PDF and CSV exports (plan 06 sections 3.12, 3.13 and 4.7): the dialog's remembered
 * choices, the page state a download carries, and how the print page cuts a dashboard into sheets.
 *
 * Print layout: each sheet is the paper size with 12 mm margins. A header (the dashboard's name, and the
 * filters in words) and a footer ("Made ..." and "Page N of M") take fixed strips; the tiles fill the rest.
 * Tiles keep their grid proportions, scaled from the screen grid to the page width. A tile never splits: a
 * page ends above the first tile that would cross its bottom edge, and a tile taller than a page is shortened
 * to fit one. Each tab starts a new page; an empty tab is left out.
 */
import {
  COLUMNS,
  GAP,
  IFilterLike,
  IPageState,
  isEmptyValue,
  ROW_HEIGHT,
  shownValue
} from '../dashboards/dashboards-logic';

// ── The dialog's choices ────────────────────────────────────────────────────────────────────────

export type Paper = 'a4' | 'letter';
export type Orientation = 'landscape' | 'portrait';
export type Colors = 'theme' | 'light';

export interface IPdfChoices {
  paper: Paper;
  orientation: Orientation;
  colors: Colors;
  cover: boolean;
  filtersInWords: boolean;
}

export const PDF_DEFAULTS: IPdfChoices = {
  paper: 'a4',
  orientation: 'landscape',
  colors: 'theme',
  cover: true,
  filtersInWords: true
};

/** Remembered per person (3.12): one key per user, or one for public pages. */
export function choicesKey(userId: number | null | undefined): string {
  return `dv.pdf-choices.${userId ?? 'public'}`;
}

/** The stored choices, each one checked; anything unreadable falls back to the defaults. */
export function readChoices(raw: string | null): IPdfChoices {
  let stored: Record<string, unknown> = {};
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) stored = parsed as Record<string, unknown>;
  } catch {
    // not JSON: the defaults
  }
  return {
    paper: stored.paper === 'letter' ? 'letter' : 'a4',
    orientation: stored.orientation === 'portrait' ? 'portrait' : 'landscape',
    colors: stored.colors === 'light' ? 'light' : 'theme',
    cover: stored.cover !== false,
    filtersInWords: stored.filtersInWords !== false
  };
}

// ── The page state a download carries ───────────────────────────────────────────────────────────

/** The filter values the tiles' data call sends: each filter's pick, else its default (the board's rule). */
export function requestValues(filters: IFilterLike[], picked: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const filter of filters) {
    const value = shownValue(filter, picked);
    if (!isEmptyValue(value)) out[filter.key] = value;
  }
  return out;
}

export interface IExportState {
  tab: string | null;
  filters: Record<string, unknown>;
  cross_filters: Record<string, unknown>[];
  /** what-if values on screen (plan 05 4.12), so the file shows the same numbers */
  parameters: Record<string, unknown>;
  tz: string | null;
  /**
   * The board's currency switcher pick, so the PDF shows the amounts in the same currency; left out when the
   * viewer picked none (the print data then uses the board's default, as the page did).
   */
  currency?: string;
}

export function exportState(
  tab: string | null,
  filters: IFilterLike[],
  state: IPageState,
  tz: string | null,
  currency: string | null = null
): IExportState {
  return {
    tab,
    filters: requestValues(filters, state.filters),
    cross_filters: state.cross as unknown as Record<string, unknown>[],
    parameters: state.params ?? {},
    tz,
    // only when picked, so a server without currencies never sees the key
    ...(currency ? { currency } : {})
  };
}

// ── Sheets ──────────────────────────────────────────────────────────────────────────────────────

export const MARGIN_MM = 12;
export const PX_PER_MM = 96 / 25.4;
const PAPERS_MM: Record<Paper, [number, number]> = { a4: [210, 297], letter: [215.9, 279.4] };
/** The screen grid width tiles are scaled from (a laptop's dashboard area). */
export const SCREEN_GRID_WIDTH = 1240;
/** The strips above and below the tiles: the name, the filters in words (up to 2 lines), a tab's name, the footer. */
export const HEADER_PX = 40;
export const FILTERS_LINE_PX = 36;
export const TAB_HEADING_PX = 32;
export const FOOTER_PX = 24;

export interface ISheet {
  /** the whole sheet, px at 96 per inch */
  width: number;
  height: number;
  margin: number;
  /** inside the margins */
  bodyWidth: number;
  bodyHeight: number;
}

export function sheetOf(paper: Paper, orientation: Orientation): ISheet {
  const [short, long] = PAPERS_MM[paper] ?? PAPERS_MM.a4;
  const [wMm, hMm] = orientation === 'landscape' ? [long, short] : [short, long];
  const margin = MARGIN_MM * PX_PER_MM;
  const width = wMm * PX_PER_MM;
  const height = hMm * PX_PER_MM;
  return { width, height, margin, bodyWidth: width - 2 * margin, bodyHeight: height - 2 * margin };
}

export interface IGridScale {
  rowHeight: number;
  gap: number;
  column: number;
}

/** The screen grid's 46 px rows and 12 px gaps, scaled to the page width. */
export function gridScale(bodyWidth: number): IGridScale {
  const s = Math.min(1, bodyWidth / SCREEN_GRID_WIDTH);
  const gap = GAP * s;
  return { rowHeight: ROW_HEIGHT * s, gap, column: (bodyWidth - (COLUMNS - 1) * gap) / COLUMNS };
}

export interface IPrintBox {
  key: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface IPlacedTile {
  key: string;
  left: number;
  top: number;
  width: number;
  height: number;
}

export type PrintPage =
  | { kind: 'cover' }
  | { kind: 'tiles'; tab: string | null; tabName: string | null; tiles: IPlacedTile[]; height: number };

export interface IPrintTab {
  key: string | null;
  name: string;
  tiles: IPrintBox[];
}

/** How many grid rows fit in `space` px. */
export function rowsIn(space: number, scale: IGridScale): number {
  return Math.max(1, Math.floor((space + scale.gap) / (scale.rowHeight + scale.gap)));
}

/**
 * One tab's tiles cut into pages of at most `capacity` rows. A page ends above the first tile that would
 * cross its bottom edge; a tile taller than a page is shortened to the page.
 */
export function paginate(tiles: IPrintBox[], capacity: number): IPrintBox[][] {
  let remaining = tiles
    .map((tile) => ({ ...tile, h: Math.min(Math.max(1, tile.h), capacity) }))
    .sort((a, b) => a.y - b.y || a.x - b.x);
  const pages: IPrintBox[][] = [];
  while (remaining.length > 0) {
    const start = remaining[0].y;
    const bottom = start + capacity;
    const crossing = remaining.filter((tile) => tile.y < bottom && tile.y + tile.h > bottom);
    const cut = crossing.length > 0 ? Math.min(...crossing.map((tile) => tile.y)) : bottom;
    pages.push(remaining.filter((tile) => tile.y < cut).map((tile) => ({ ...tile, y: tile.y - start })));
    remaining = remaining.filter((tile) => tile.y >= cut);
  }
  return pages;
}

export function place(tile: IPrintBox, scale: IGridScale): IPlacedTile {
  return {
    key: tile.key,
    left: tile.x * (scale.column + scale.gap),
    top: tile.y * (scale.rowHeight + scale.gap),
    width: tile.w * scale.column + (tile.w - 1) * scale.gap,
    height: tile.h * scale.rowHeight + (tile.h - 1) * scale.gap
  };
}

export interface ILayoutOptions {
  sheet: ISheet;
  cover: boolean;
  filtersLine: boolean;
  /** headings only when the dashboard has more than one tab */
  tabHeadings: boolean;
  maxPages: number;
}

/** Every sheet of the PDF, in order; `cut` says the page limit stopped it early. */
export function layoutPages(tabs: IPrintTab[], options: ILayoutOptions): { pages: PrintPage[]; cut: boolean } {
  const { sheet, cover, filtersLine, tabHeadings, maxPages } = options;
  const scale = gridScale(sheet.bodyWidth);
  const top = HEADER_PX + (filtersLine ? FILTERS_LINE_PX : 0) + (tabHeadings ? TAB_HEADING_PX : 0);
  const capacity = rowsIn(sheet.bodyHeight - top - FOOTER_PX, scale);
  const pages: PrintPage[] = cover ? [{ kind: 'cover' }] : [];
  for (const tab of tabs) {
    for (const boxes of paginate(tab.tiles, capacity)) {
      const tiles = boxes.map((box) => place(box, scale));
      const height = Math.max(0, ...tiles.map((tile) => tile.top + tile.height));
      pages.push({ kind: 'tiles', tab: tab.key, tabName: tabHeadings ? tab.name : null, tiles, height });
    }
  }
  const cut = pages.length > maxPages;
  return { pages: cut ? pages.slice(0, maxPages) : pages, cut };
}

// ── CSV ─────────────────────────────────────────────────────────────────────────────────────────

export const ROWS_CUT = 'First 100,000 rows downloaded.';

/** The file name from a Content-Disposition header (the UTF-8 form first), or the fallback. */
export function fileNameFrom(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (encoded) {
    try {
      return decodeURIComponent(encoded[1].trim());
    } catch {
      // a broken escape: try the plain form
    }
  }
  const plain = /filename="([^"]*)"/i.exec(header);
  return plain?.[1] || fallback;
}
