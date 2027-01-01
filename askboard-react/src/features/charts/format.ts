/**
 * How charts write numbers and dates (plan 04, section 4.12).
 *
 * - Grouping follows the locale ("4,189,380"); INR uses Indian grouping ("12,34,567") whatever the locale.
 *   Lakh and crore are for rupees only: any other currency is grouped in threes even in an en-IN (or any
 *   other *-IN) workspace ("$9,671,977", never "$96,71,977"). Plain numbers keep the locale's own grouping.
 * - Compact: K, M and B with at most one decimal and ".0" dropped ("973.2K", "1.5M", "6M"); INR uses lakh
 *   and crore ("₹9.7 L", "₹1.2 Cr"), and only INR ("$9.7M" in an en-IN workspace, never "$96.7 L").
 * - Percent: values are ratios (0.232 is "23.2%"); one decimal in pie labels, whole percents in funnels.
 * - Signed values: "+877,530" and "-1,051,088.4" (the ASCII minus of axis ticks); Big Number deltas use the
 *   true minus sign and an arrow ("↘ −16.9%").
 * - Axis ticks use the fewest decimals that keep them apart ("250,000", "447,896.4").
 * - Dates by time grain: day "1 Jan" or "28 Sept" inside one year and "21 Dec 2026" across years; month
 *   "Dec 25"; quarter "Q4 2026"; year "2026". Dates arrive as ISO text ("2026-01-01T00:00:00") and are read
 *   as written (wall time), never shifted by the browser's time zone.
 * - Long labels are cut with "…" ("Latin Ameri…").
 *
 * Every function takes the workspace locale (default en-US) and currency (default USD).
 */

export type NumberStyle = 'number' | 'compact' | 'currency' | 'percent';

export interface IFormatOptions {
  locale?: string;
  /** ISO currency code for the currency style. */
  currency?: string;
  /** Fixed decimals; null or undefined picks them automatically. */
  decimals?: number | null;
}

/** The true minus sign (U+2212), for deltas. */
export const MINUS = '\u2212';
export const ELLIPSIS = '…';

const DEFAULT_LOCALE = 'en-US';
const DEFAULT_CURRENCY = 'USD';

/** A cell or field as a finite number, or null (text that is not a number, blanks, NaN). */
export function toNumber(value: unknown): number | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  if (typeof value === 'boolean') return value ? 1 : 0;
  return null;
}

function clampDecimals(decimals: number | null | undefined): number | null {
  if (decimals === null || decimals === undefined || !Number.isFinite(decimals)) return null;
  return Math.max(0, Math.min(6, Math.round(decimals)));
}

/** INR is always grouped the Indian way (12,34,567). */
function groupingLocale(locale: string, currency?: string): string {
  return currency === 'INR' ? 'en-IN' : locale;
}

const formatters = new Map<string, Intl.NumberFormat>();

function numberFormat(locale: string, options: Intl.NumberFormatOptions): Intl.NumberFormat {
  const key = `${locale}|${JSON.stringify(options)}`;
  let found = formatters.get(key);
  if (!found) {
    try {
      found = new Intl.NumberFormat(locale, options);
    } catch {
      found = new Intl.NumberFormat(DEFAULT_LOCALE, { ...options, currency: options.currency && DEFAULT_CURRENCY });
    }
    formatters.set(key, found);
  }
  return found;
}

// Locale -> whether it groups digits the Indian way (12,34,567), found once per locale.
const lakhLocales = new Map<string, boolean>();

/**
 * Whether the locale writes 1234567 with lakh grouping ("12,34,567"): en-IN, hi-IN and the other Indian
 * locales. Asked of Intl itself (any integer group but the first not three digits long), so a locale is
 * never guessed from its name.
 */
function groupsInLakhs(locale: string): boolean {
  let found = lakhLocales.get(locale);
  if (found === undefined) {
    const integers = numberFormat(locale, { maximumFractionDigits: 0 })
      .formatToParts(1234567)
      .filter((part) => part.type === 'integer');
    found = integers.slice(1).some((part) => Array.from(part.value).length !== 3);
    lakhLocales.set(locale, found);
  }
  return found;
}

/** Digits in groups of three from the right ("9671977" -> "9,671,977"), with the locale's own separator. */
function inThrees(digits: string, separator: string): string {
  // Array.from keeps digits of any numbering system whole (Devanagari digits included).
  const chars = Array.from(digits);
  const groups: string[] = [];
  for (let end = chars.length; end > 0; end -= 3) groups.unshift(chars.slice(Math.max(0, end - 3), end).join(''));
  return groups.join(separator);
}

/**
 * A formatted amount with its whole part regrouped in threes, everything else (sign, symbol, decimals) as the
 * locale wrote it: en-IN's "$96,71,977.50" becomes "$9,671,977.50".
 */
function formatInThrees(format: Intl.NumberFormat, value: number): string {
  const parts = format.formatToParts(value);
  const digits = parts
    .filter((part) => part.type === 'integer')
    .map((part) => part.value)
    .join('');
  const separator = parts.find((part) => part.type === 'group')?.value ?? ',';
  let out = '';
  let placed = false;
  for (const part of parts) {
    // The integer digits and their separators sit together: write them once, regrouped.
    if (part.type === 'integer' || part.type === 'group') {
      if (!placed) out += inThrees(digits, separator);
      placed = true;
    } else out += part.value;
  }
  return out;
}

// ── Numbers ─────────────────────────────────────────────────────────────────────────────────────

/** "4,189,380", "447,896.4"; automatic decimals keep up to three ("4,198.789"). */
export function formatNumber(value: number, options: IFormatOptions = {}): string {
  const decimals = clampDecimals(options.decimals);
  const locale = groupingLocale(options.locale ?? DEFAULT_LOCALE, options.currency);
  const format = numberFormat(
    locale,
    decimals === null
      ? { maximumFractionDigits: 3 }
      : { minimumFractionDigits: decimals, maximumFractionDigits: decimals }
  );
  return format.format(value);
}

interface ICompactStep {
  size: number;
  suffix: string;
}

const COMPACT_STEPS: ICompactStep[] = [
  { size: 1e9, suffix: 'B' },
  { size: 1e6, suffix: 'M' },
  { size: 1e3, suffix: 'K' }
];
// Lakh and crore for rupees, with a space as written in India ("₹9.7 L", "₹1.2 Cr").
const INDIAN_STEPS: ICompactStep[] = [
  { size: 1e7, suffix: ' Cr' },
  { size: 1e5, suffix: ' L' },
  { size: 1e3, suffix: 'K' }
];

/** "973.2K", "1.5M", "6M": at most one decimal, ".0" dropped; rounding up moves to the next unit (1M, not 1000K). */
export function formatCompact(value: number, options: IFormatOptions & { indian?: boolean } = {}): string {
  const locale = options.locale ?? DEFAULT_LOCALE;
  const decimals = clampDecimals(options.decimals) ?? 1;
  const steps = options.indian ? INDIAN_STEPS : COMPACT_STEPS;
  const size = Math.abs(value);
  const mantissa = numberFormat(locale, { maximumFractionDigits: decimals });
  const factor = 10 ** decimals;
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    if (size >= step.size) {
      const rounded = Math.round((size / step.size) * factor) / factor;
      // 999,960 rounds to 1000K: write it with the next unit up instead.
      const bigger = steps[i - 1];
      if (bigger && rounded * step.size >= bigger.size) {
        return `${value < 0 ? '-' : ''}${mantissa.format(Math.round((size / bigger.size) * factor) / factor)}${bigger.suffix}`;
      }
      return `${value < 0 ? '-' : ''}${mantissa.format(rounded)}${step.suffix}`;
    }
  }
  const small = Math.round(size * factor) / factor;
  if (small >= 1000) return `${value < 0 ? '-' : ''}${mantissa.format(small / 1000)}${steps[steps.length - 1].suffix}`;
  return `${value < 0 ? '-' : ''}${mantissa.format(small)}`;
}

/** The currency's symbol in this locale ("$", "₹", "€"). */
export function currencySymbol(currency: string = DEFAULT_CURRENCY, locale: string = DEFAULT_LOCALE): string {
  const parts = numberFormat(locale, { style: 'currency', currency, maximumFractionDigits: 0 }).formatToParts(0);
  return parts.find((part) => part.type === 'currency')?.value ?? currency;
}

/**
 * "$877,530", "$1,234.50", "₹12,34,567"; cents only when the value has them (or decimals are set). Rupees
 * are grouped in lakhs everywhere; any other currency in threes, even where the locale groups in lakhs
 * (en-IN writes dollars "$9,671,977", not "$96,71,977").
 */
export function formatCurrency(value: number, options: IFormatOptions = {}): string {
  const currency = options.currency ?? DEFAULT_CURRENCY;
  const locale = groupingLocale(options.locale ?? DEFAULT_LOCALE, currency);
  const fixed = clampDecimals(options.decimals);
  const decimals = fixed ?? (Number.isInteger(Math.round(value * 100) / 100) ? 0 : 2);
  const format = numberFormat(locale, {
    style: 'currency',
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals
  });
  return currency !== 'INR' && groupsInLakhs(locale) ? formatInThrees(format, value) : format.format(value);
}

/** "$973.2K", "₹9.7 L", "₹1.2 Cr". */
export function formatCompactCurrency(value: number, options: IFormatOptions = {}): string {
  const currency = options.currency ?? DEFAULT_CURRENCY;
  const symbol = currencySymbol(currency, options.locale);
  const compact = formatCompact(Math.abs(value), { ...options, indian: currency === 'INR' });
  return `${value < 0 ? '-' : ''}${symbol}${compact}`;
}

/** A ratio as a percent: 0.232 is "23.2%" (one decimal by default; whole percents with decimals 0). */
export function formatPercent(ratio: number, options: IFormatOptions = {}): string {
  const fixed = clampDecimals(options.decimals);
  const decimals = fixed ?? 1;
  // Asked-for decimals are always written ("14.0%" in pie labels); the default drops a ".0".
  const format = numberFormat(options.locale ?? DEFAULT_LOCALE, {
    minimumFractionDigits: fixed ?? 0,
    maximumFractionDigits: decimals
  });
  return `${format.format(Math.round(ratio * 100 * 10 ** decimals) / 10 ** decimals)}%`;
}

/** A value in one of the four styles of the "Number" select (C2). */
export function formatStyled(value: number, style: NumberStyle, options: IFormatOptions = {}): string {
  switch (style) {
    case 'compact':
      return options.currency && options.currency === 'INR'
        ? formatCompact(value, { ...options, indian: true })
        : formatCompact(value, options);
    case 'currency':
      return formatCurrency(value, options);
    case 'percent':
      return formatPercent(value, options);
    default:
      return formatNumber(value, options);
  }
}

/** "+877,530", "-1,051,088.4"; `minus` picks the sign used below zero (true minus for deltas). */
export function formatSigned(
  value: number,
  format: (absolute: number) => string = (absolute) => formatNumber(absolute),
  minus: string = '-'
): string {
  if (value > 0) return `+${format(value)}`;
  if (value < 0) return `${minus}${format(-value)}`;
  return format(0);
}

/** "↘ −16.9%", "↗ +4.2%", "→ 0%": a ratio of change with its arrow and the true minus sign. */
export function formatDelta(ratio: number, options: IFormatOptions = {}): string {
  const arrow = ratio > 0 ? '↗' : ratio < 0 ? '↘' : '→';
  return `${arrow} ${formatSigned(ratio, (absolute) => formatPercent(absolute, options), MINUS)}`;
}

/** The fewest decimals (0 to 6) that keep every tick's text distinct ("250,000"; "447,896.4"). */
export function axisDecimals(ticks: number[], locale: string = DEFAULT_LOCALE): number {
  const finite = ticks.filter((tick) => Number.isFinite(tick));
  for (let decimals = 0; decimals <= 6; decimals++) {
    const texts = finite.map((tick) => formatNumber(tick, { locale, decimals }));
    const exact = finite.every(
      (tick) => Math.abs(Number(tick.toFixed(decimals)) - tick) < 1e-9 * Math.max(1, Math.abs(tick))
    );
    if (new Set(texts).size === texts.length && exact) return decimals;
  }
  return 6;
}

// ── The config's value format ───────────────────────────────────────────────────────────────────

/** The settings formatValue reads from a chart config (C2: yFormat, currencyCode, yDecimals). */
export interface IValueFormat {
  style: NumberStyle;
  currency: string;
  decimals: number | null;
}

const STYLES: NumberStyle[] = ['number', 'compact', 'currency', 'percent'];

export function valueFormatOf(
  config: Record<string, unknown>,
  fallbackCurrency: string = DEFAULT_CURRENCY,
  fallbackStyle: NumberStyle = 'number'
): IValueFormat {
  const style = STYLES.includes(config.yFormat as NumberStyle) ? (config.yFormat as NumberStyle) : fallbackStyle;
  const currency =
    typeof config.currencyCode === 'string' && config.currencyCode ? config.currencyCode : fallbackCurrency;
  const decimals = toNumber(config.yDecimals);
  return { style, currency, decimals };
}

/** A value as the chart's format says; '' for blanks and text as it is. */
export function formatValue(
  value: unknown,
  config: Record<string, unknown> = {},
  options: { locale?: string; currency?: string; style?: NumberStyle } = {}
): string {
  const number = toNumber(value);
  if (number === null) return value === null || value === undefined ? '' : String(value);
  const format = valueFormatOf(config, options.currency, options.style);
  return formatStyled(number, format.style, {
    locale: options.locale,
    currency: format.currency,
    decimals: format.decimals
  });
}

/**
 * A short form for axes and tight labels: compact for big numbers, the chosen style otherwise. `reach` is
 * the largest magnitude on the axis: given, every tick takes the same form ("₹8,00,000" and "₹10,00,000",
 * or "₹8 L" and "₹10 L", never a mix of the two); left out, each value decides by its own size.
 */
/**
 * The fewest decimals (two at most) that write a percent axis tick exactly: "92%", "92.5%", "91.75%". A
 * narrow range (attendance from 91.5% to 94%) has ticks a quarter point apart, which whole percents would
 * write twice over ("92%, 92%, 93%").
 */
export function percentTickDecimals(ratio: number): number {
  const percent = ratio * 100;
  for (let decimals = 0; decimals < 2; decimals++) {
    const step = 10 ** decimals;
    if (Math.abs(Math.round(percent * step) / step - percent) < 1e-6) return decimals;
  }
  return 2;
}

/**
 * The decimals a money tick needs: none for a whole amount, else the currency's own minor units (2 for most,
 * 0 for the yen, 3 for the dinar). Forcing none wrote ticks half a dollar apart as "$1, $1, $2, $2".
 */
export function currencyTickDecimals(value: number, currency: string = DEFAULT_CURRENCY): number {
  if (Math.abs(Math.round(value) - value) < 1e-6) return 0;
  return minorUnits(currency);
}

/** How many decimals the currency is written with (ISO 4217 minor units, as Intl knows them). */
export function minorUnits(currency: string = DEFAULT_CURRENCY): number {
  return numberFormat(DEFAULT_LOCALE, { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2;
}

export function formatAxisValue(
  value: number,
  config: Record<string, unknown> = {},
  options: { locale?: string; currency?: string; decimals?: number | null; reach?: number | null } = {}
): string {
  const format = valueFormatOf(config, options.currency);
  const decimals = format.decimals ?? options.decimals ?? null;
  if (format.style === 'percent') {
    return formatPercent(value, { locale: options.locale, decimals: decimals ?? percentTickDecimals(value) });
  }
  if (format.style === 'currency') {
    return (options.reach ?? Math.abs(value)) >= 1e6
      ? formatCompactCurrency(value, { locale: options.locale, currency: format.currency })
      : formatCurrency(value, {
          locale: options.locale,
          currency: format.currency,
          decimals: decimals ?? currencyTickDecimals(value, format.currency)
        });
  }
  if (format.style === 'compact')
    return formatCompact(value, { locale: options.locale, indian: format.currency === 'INR' });
  return formatNumber(value, { locale: options.locale, currency: format.currency, decimals });
}

/**
 * A dataset metric's own format (`format_pattern`, d3-format text such as ",.2f", ".1%", "$,.0f" or ".2s"),
 * read in a small subset: "$" for currency, "," for grouping, ".N" for decimals, and the types f, d, %, s,
 * e. A unit may follow after a space (",.1f h" writes "18.3 h", ",.0f km" writes "1,240 km"), so a metric
 * such as hours to resolve says what it counts. Anything else is written as a plain number.
 */
export function formatPattern(value: number, pattern: string, options: IFormatOptions = {}): string {
  const match = /^([$])?(,)?(?:\.(\d+))?(~)?([fdes%rg])?(?:\s+(\S.*))?$/.exec(pattern.trim());
  if (!match) return formatNumber(value, options);
  const [, dollar, , precision, , type, unit] = match;
  return unit
    ? `${patternNumber(value, dollar, precision, type, options)} ${unit}`
    : patternNumber(value, dollar, precision, type, options);
}

/** A pattern's d3 text without the unit after it: ",.1f h" is ",.1f" (for its % and $ marks). */
export function patternSpec(pattern: string | null | undefined): string {
  return (pattern ?? '').trim().split(/\s+/)[0] ?? '';
}

/** The number part of a pattern, from its pieces (formatPattern). */
function patternNumber(
  value: number,
  dollar: string | undefined,
  precision: string | undefined,
  type: string | undefined,
  options: IFormatOptions
): string {
  const decimals = precision === undefined ? null : Number(precision);
  const base = { ...options, decimals };
  if (type === '%') return formatPercent(value, { ...base, decimals: decimals ?? 0 });
  if (type === 's') return dollar ? formatCompactCurrency(value, options) : formatCompact(value, options);
  if (type === 'e') return value.toExponential(decimals ?? 2);
  if (type === 'd')
    return dollar ? formatCurrency(value, { ...base, decimals: 0 }) : formatNumber(value, { ...base, decimals: 0 });
  return dollar ? formatCurrency(value, base) : formatNumber(value, base);
}

// ── Dates ───────────────────────────────────────────────────────────────────────────────────────

export type TimeGrain = 'day' | 'week' | 'month' | 'quarter' | 'year';

// Day ticks write September as "Sept"; months on a month axis use three letters.
const DAY_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sept', 'Oct', 'Nov', 'Dec'];
const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export interface IDateParts {
  year: number;
  month: number; // 1 to 12
  day: number;
  hour: number;
  minute: number;
}

const ISO_RE = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/;

/** The parts of an ISO date as written (no time zone shift), or null when the text is not a date. */
export function dateParts(value: unknown): IDateParts | null {
  if (typeof value === 'number' && Number.isFinite(value)) {
    // Milliseconds made by dateValue(): the wall time stored as UTC.
    const date = new Date(value);
    return {
      year: date.getUTCFullYear(),
      month: date.getUTCMonth() + 1,
      day: date.getUTCDate(),
      hour: date.getUTCHours(),
      minute: date.getUTCMinutes()
    };
  }
  if (typeof value !== 'string') return null;
  const match = ISO_RE.exec(value.trim());
  if (!match) return null;
  return {
    year: Number(match[1]),
    month: Number(match[2]),
    day: Number(match[3]),
    hour: Number(match[4] ?? 0),
    minute: Number(match[5] ?? 0)
  };
}

/** An ISO date as milliseconds for a time axis (wall time stored as UTC), or null. */
export function dateValue(value: unknown): number | null {
  const parts = typeof value === 'string' ? dateParts(value) : null;
  if (!parts) return null;
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute);
}

/** Whether every non-blank value is ISO date text (a column to draw on a time axis). */
export function looksLikeDates(values: unknown[]): boolean {
  const present = values.filter((value) => value !== null && value !== undefined && value !== '');
  return present.length > 0 && present.every((value) => typeof value === 'string' && ISO_RE.test(value));
}

/**
 * A date by its grain: day "1 Jan" ("21 Dec 2026" when `withYear`), week as its first day, month "Dec 25",
 * quarter "Q4 2026", year "2026". Text that is not a date comes back as it is.
 */
export function formatDate(value: unknown, grain: TimeGrain | string | null = 'day', withYear = false): string {
  const parts = dateParts(value);
  if (!parts) return value === null || value === undefined ? '' : String(value);
  switch (grain) {
    case 'year':
      return String(parts.year);
    case 'quarter':
      return `Q${Math.floor((parts.month - 1) / 3) + 1} ${parts.year}`;
    case 'month':
      return `${SHORT_MONTHS[parts.month - 1]} ${String(parts.year % 100).padStart(2, '0')}`;
    default: {
      const day = `${parts.day} ${DAY_MONTHS[parts.month - 1]}`;
      return withYear ? `${day} ${parts.year}` : day;
    }
  }
}

/** Whether a set of dates crosses a year boundary (day labels then carry the year). */
export function crossesYears(values: unknown[]): boolean {
  const years = new Set(values.map((value) => dateParts(value)?.year).filter((year) => year !== undefined));
  return years.size > 1;
}

/** "1 Jan 2026" for a date, "1 Jan 2026, 14:05" when it has a time of day (tables and tooltips). */
export function formatDateTime(value: unknown): string {
  const parts = dateParts(value);
  if (!parts) return value === null || value === undefined ? '' : String(value);
  const day = `${parts.day} ${DAY_MONTHS[parts.month - 1]} ${parts.year}`;
  if (parts.hour === 0 && parts.minute === 0) return day;
  return `${day}, ${String(parts.hour).padStart(2, '0')}:${String(parts.minute).padStart(2, '0')}`;
}

// ── Labels ──────────────────────────────────────────────────────────────────────────────────────

/** "Latin Ameri…": text longer than `max` characters is cut and ends with an ellipsis. */
export function cutLabel(text: string, max: number | null | undefined): string {
  if (!max || max < 2 || text.length <= max) return text;
  return `${text.slice(0, max - 1)}${ELLIPSIS}`;
}

/** A category value as a label: blanks read "(Blank)", dates use the grain. */
export function categoryLabel(value: unknown, grain?: string | null, withYear = false, blank = '(Blank)'): string {
  if (value === null || value === undefined || value === '') return blank;
  if (grain && typeof value === 'string' && ISO_RE.test(value)) return formatDate(value, grain, withYear);
  if (typeof value === 'string' && ISO_RE.test(value) && value.length > 10) return formatDateTime(value);
  return String(value);
}
