/**
 * A chart reply's own currency (currencies and exchange rates).
 *
 * Money columns tagged with a currency are converted on the server, into the chart's "Show amounts in"
 * (`currencyCode`), a board's default currency or the viewer's board switcher. The reply then says which
 * currency its amounts are in (`currency`) and how they were converted (`fx`, for a small note). When it
 * does, every currency-style value of that reply is written in that currency: it wins over the chart's
 * `currencyCode`, the table's per-column currency codes and the workspace currency. A reply whose
 * `currency` is null converted nothing (untagged data) and is written exactly as before.
 *
 * ChartView applies this once for every chart type (axes, labels, tooltips, Big Number, tables, pivots,
 * gauges and maps all read the config and the currency it hands them); DataTable applies it too, because the
 * board's "View data" and the editor's "View as table" draw a table without ChartView.
 */

/** How a reply's amounts were converted (the reply's `fx`). */
export interface IFxNote {
  /** the currency the amounts are now in */
  to: string;
  /** the currencies they were converted from */
  from: string[];
  /** true when each row carried its own currency (a currency column) */
  per_row: boolean;
  /** `row_date` (each row at its month's average rate) or `latest` */
  mode: string;
  /** the newest rate used, "2026-12-01" */
  as_of: string | null;
  /** currencies with no rate: their amounts came back empty */
  missing: string[];
  /** one plain sentence, "Converted from USD to EUR at each month's average rate." */
  note: string;
}

/** The two fields every chart reply and board tile may carry. */
export interface IReplyCurrency {
  /** when amounts were converted: the currency they are now in; null: nothing was converted */
  currency?: string | null;
  fx?: IFxNote | null;
}

const CODE = /^[A-Z]{3}$/;

/** The reply's currency when it is a three-letter code, else null (nothing converted). */
export function replyCurrencyOf(value: unknown): string | null {
  return typeof value === 'string' && CODE.test(value) ? value : null;
}

/** A table's per-column formats with every column's currency code replaced by `currency`. */
function columnFormatsIn(formats: unknown, currency: string): unknown {
  if (!formats || typeof formats !== 'object' || Array.isArray(formats)) return formats;
  const out: Record<string, unknown> = {};
  for (const [key, entry] of Object.entries(formats as Record<string, { spec?: Record<string, unknown> } | null>)) {
    const spec = entry?.spec;
    // Only columns that chose a currency of their own change; the rest already follow `currencyCode`.
    out[key] =
      entry && spec && typeof spec.currencyCode === 'string'
        ? { ...entry, spec: { ...spec, currencyCode: currency } }
        : entry;
  }
  return out;
}

/**
 * The config and fallback currency a reply is written with. A converted reply (`replyCurrency` set) writes
 * every amount in that currency: `currencyCode` and each table column's own currency code become it, and so
 * does the fallback (metric patterns such as "$,.0f" read it). Otherwise both come back as they were, the
 * same objects, so memoised charts don't redraw.
 */
export function withReplyCurrency(
  config: Record<string, unknown>,
  currency: string | undefined,
  replyCurrency: unknown
): { config: Record<string, unknown>; currency: string | undefined } {
  const converted = replyCurrencyOf(replyCurrency);
  if (!converted) return { config, currency };
  const next: Record<string, unknown> = { ...config, currencyCode: converted };
  if (config.tableColumnFormats !== undefined)
    next.tableColumnFormats = columnFormatsIn(config.tableColumnFormats, converted);
  return { config: next, currency: converted };
}

/** "GBP", "GBP and JPY", "GBP, JPY and CHF". */
function listCodes(codes: string[]): string {
  if (codes.length <= 1) return codes.join('');
  return `${codes.slice(0, -1).join(', ')} and ${codes[codes.length - 1]}`;
}

/** The reply's `fx` when it has the parts a note needs, else null (the reply types it loosely). */
export function readFx(value: unknown): IFxNote | null {
  if (!value || typeof value !== 'object') return null;
  const raw = value as Record<string, unknown>;
  const to = replyCurrencyOf(raw.to);
  if (!to) return null;
  const codes = (list: unknown): string[] =>
    Array.isArray(list) ? list.filter((code): code is string => replyCurrencyOf(code) !== null) : [];
  return {
    to,
    from: codes(raw.from),
    per_row: raw.per_row === true,
    mode: typeof raw.mode === 'string' ? raw.mode : 'row_date',
    as_of: typeof raw.as_of === 'string' && raw.as_of ? raw.as_of : null,
    missing: codes(raw.missing),
    note: typeof raw.note === 'string' ? raw.note.trim() : ''
  };
}

export interface IFxText {
  /** a short tag for a tile's footer: "In EUR" */
  short: string;
  /** how the amounts were converted: the server's sentence, else "Amounts in EUR." */
  note: string;
  /** which currencies had no rate (their amounts are empty), or null when every amount converted */
  missing: string | null;
}

// Where the server's note goes on to name the currencies without a rate ("No rate for GBP, so those amounts are
// empty."): that part is split off and shown as the warning, so it is never said twice.
const NAMES_MISSING = /\bno (exchange )?rates? for\b/i;

/** The words a chart or tile shows for a converted reply. */
export function fxText(fx: IFxNote): IFxText {
  const at = fx.note.search(NAMES_MISSING);
  const said = at >= 0 ? fx.note.slice(at).trim() : null;
  const note = (at >= 0 ? fx.note.slice(0, at) : fx.note).trim() || `Amounts in ${fx.to}.`;
  let missing: string | null = said;
  if (!missing && fx.missing.length === 1) {
    const [code] = fx.missing;
    missing = `No exchange rate for ${code}, so amounts in ${code} are left empty.`;
  } else if (!missing && fx.missing.length > 1) {
    missing = `No exchange rates for ${listCodes(fx.missing)}, so amounts in those currencies are left empty.`;
  }
  return { short: `In ${fx.to}`, note, missing };
}

/** The whole note in one line: how the amounts were converted, then any currency without a rate. */
export function fxSentence(fx: IFxNote): string {
  const text = fxText(fx);
  return [text.note, text.missing].filter(Boolean).join(' ');
}

/**
 * When the currency shown has no rate itself, every converted amount comes back empty, and a chart of them has
 * nothing to draw. Its message then says why (and the way out) in place of "no numbers in the rows these filters
 * return", which would send the reader to the filters. Null when the shown currency has a rate.
 */
export function noRateMessage(fx: IFxNote | null): { title: string; lines: string[] } | null {
  if (!fx || !fx.missing.includes(fx.to)) return null;
  return {
    title: `No exchange rate for ${fx.to}.`,
    lines: [
      `The amounts are shown in ${fx.to}, which has no rate yet.`,
      'Add one in Settings, under Currencies & exchange rates, or show the amounts in another currency.'
    ]
  };
}
