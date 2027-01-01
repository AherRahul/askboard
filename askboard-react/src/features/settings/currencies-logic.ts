/**
 * Settings > Currencies & exchange rates: the page's rules and wording, kept apart from the page so they can be
 * tested.
 *
 * A workspace keeps its rates against one base currency: a rate says "1 <base> = <rate> <currency>" from its day on.
 * The first rate sets the base to the workspace currency of that moment; Change base re-bases every stored rate.
 */
import { ApiError } from '../../shared/api/client';
import { ISearchOption, searchOptions } from '../../shared/utils/option-search';
import type {
  CurrencyOption,
  IFxConversion,
  IFxCurrency,
  IFxFeedRun,
  IFxImportResult,
  IFxOverview,
  RateMode,
  RateSource
} from './fx-api';

/** Rates per page of a currency's history. */
export const HISTORY_PAGE = 15;

/** Above this many currencies the overview gets a search field. */
export const OVERVIEW_SEARCH_FROM = 8;

// ── Wording ─────────────────────────────────────────────────────────────────────────────────────

/** The two rate modes with the sentence each one shows. */
export const RATE_MODES: { value: RateMode; title: string; sentence: string }[] = [
  {
    value: 'row_date',
    title: "The row's month average",
    sentence:
      "Each row converts at the average rate of its month, taken from the dataset's main date column. A dataset without a main date column uses the latest rate."
  },
  {
    value: 'latest',
    title: 'The latest rate',
    sentence: 'Every row converts at the newest rate, whatever its date.'
  }
];

export const SOURCE_LABELS: Record<RateSource, string> = {
  manual: 'Added by hand',
  import: 'CSV import',
  feed: 'Daily feed'
};

/** Who changed a rate last: the member's name, or what the change came from. */
export function changedBy(name: string | null, source: RateSource): string {
  if (name) return name;
  return source === 'feed' ? 'Daily feed' : 'Not recorded';
}

// ── Numbers and days ────────────────────────────────────────────────────────────────────────────

/** A rate with enough decimals to tell small rates apart: 90.1235, 0.92, 0.0000123. Locale grouping. */
export function formatRate(rate: number, locale?: string): string {
  const size = Math.abs(rate);
  const decimals = size >= 1 || size === 0 ? 4 : Math.min(10, Math.max(4, 5 - Math.floor(Math.log10(size))));
  return new Intl.NumberFormat(locale, { maximumFractionDigits: decimals }).format(rate);
}

/** "1 USD = 0.92 EUR". */
export function rateSentence(base: string, code: string, rate: number, locale?: string): string {
  return `1 ${base} = ${formatRate(rate, locale)} ${code}`;
}

/**
 * A number from what was typed: "0.92", "0,92" (a decimal comma), "1,234.5" or "1 234,5". Null for anything else.
 */
export function parseDecimal(text: string): number | null {
  let clean = text.trim().replace(/[\s\u00a0\u202f]/g, '');
  if (!clean) return null;
  const comma = clean.lastIndexOf(',');
  const dot = clean.lastIndexOf('.');
  if (comma >= 0 && dot >= 0) {
    // The later mark is the decimal one: "1,234.5" or "1.234,5".
    clean = comma > dot ? clean.replace(/\./g, '').replace(',', '.') : clean.replace(/,/g, '');
  } else if (comma >= 0) {
    // One comma followed by exactly three digits reads as grouping ("1,234"), any other as a decimal comma.
    clean = /^-?\d{1,3}(,\d{3})+$/.test(clean) ? clean.replace(/,/g, '') : clean.replace(',', '.');
  }
  if (!/^-?(\d+\.?\d*|\.\d+)$/.test(clean)) return null;
  const value = Number(clean);
  return Number.isFinite(value) ? value : null;
}

const DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** A real calendar day written YYYY-MM-DD. */
export function isDay(text: string): boolean {
  const match = DAY.exec(text);
  if (!match) return false;
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return date.toISOString().slice(0, 10) === text;
}

/** "2026-12-01" as "1 Dec 2026" in the workspace's locale. A date-time uses its own day. */
export function formatDay(day: string, locale?: string): string {
  const text = day.slice(0, 10);
  if (!isDay(text)) return day;
  return new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(
    new Date(`${text}T00:00:00Z`)
  );
}

/** A moment ("2026-12-26T10:00:00Z") as "26 Dec 2026, 10:00" in the workspace's timezone. */
export function formatWhen(iso: string, locale?: string, timeZone?: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const options: Intl.DateTimeFormatOptions = {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  };
  try {
    return new Intl.DateTimeFormat(locale, { ...options, timeZone }).format(date);
  } catch {
    return new Intl.DateTimeFormat(locale, options).format(date);
  }
}

/** Today as YYYY-MM-DD in the workspace's timezone (the rate dialog's default day). */
export function todayIn(timeZone?: string, now: Date = new Date()): string {
  try {
    return new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(
      now
    );
  } catch {
    return now.toISOString().slice(0, 10);
  }
}

// ── Money in the converter ──────────────────────────────────────────────────────────────────────

/**
 * The locale to group an amount in: lakh and crore grouping are for INR only, so a non-INR amount in an en-IN (or any
 * *-IN) workspace uses Western grouping ("9,671,977 USD", never "96,71,977 USD").
 */
export function moneyLocale(locale: string | undefined, currency: string): string | undefined {
  if (locale && /-IN$/i.test(locale) && currency.toUpperCase() !== 'INR') return 'en-US';
  return locale;
}

/** "9,010.00 INR": the currency's own decimals, then its code (the code can't be mistaken, unlike "$"). */
export function formatMoney(amount: number, currency: string, locale?: string, minorUnits = 2): string {
  const digits = Math.max(0, Math.min(4, minorUnits));
  const number = new Intl.NumberFormat(moneyLocale(locale, currency), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits
  }).format(amount);
  return `${number} ${currency}`;
}

/** The converter's answer: the headline and the line under it, or why it can't convert. */
export function conversionText(
  result: IFxConversion,
  locale: string | undefined,
  minorUnitsOf: (code: string) => number
): { headline: string; detail: string } | { missing: string } {
  if (result.converted === null || result.rate === null) {
    const codes = result.missing.length ? result.missing : [result.from, result.to];
    const day = result.on ? ` for ${formatDay(result.on, locale)}` : '';
    return { missing: `There is no ${codes.join(' or ')} rate${day} yet, so this amount can't be converted.` };
  }
  const headline = `${formatMoney(result.amount, result.from, locale, minorUnitsOf(result.from))} = ${formatMoney(
    result.converted,
    result.to,
    locale,
    minorUnitsOf(result.to)
  )}`;
  const rate = rateSentence(result.from, result.to, result.rate, locale);
  const detail = result.on ? `${rate}, the rate for ${formatDay(result.on, locale)}.` : `${rate}, the latest rate.`;
  return { headline, detail };
}

// ── Currency lists ──────────────────────────────────────────────────────────────────────────────

/** The base, or the one the first rate will set (the workspace currency). */
export function baseOrPending(fx: Pick<IFxOverview, 'base' | 'workspace_currency'>): string {
  return fx.base ?? fx.workspace_currency;
}

/**
 * The currencies a chart or board can show, and the converter offers: the workspace currency, the base, then each
 * currency that has rates (unique, in that order).
 */
export function switchableCodes(fx: Pick<IFxOverview, 'base' | 'workspace_currency' | 'currencies'>): string[] {
  const codes = [fx.workspace_currency, fx.base, ...fx.currencies.map((currency) => currency.code)];
  return [...new Set(codes.filter((code): code is string => Boolean(code)))];
}

/**
 * The picker's options from the full ISO list: `only` keeps those codes in its own order (a code missing from the
 * list still shows, by its code), `exclude` drops some. Each option is found by its code, symbol and name.
 */
export function currencyChoices(
  all: CurrencyOption[],
  filter: { only?: string[]; exclude?: string[] } = {}
): ISearchOption[] {
  const byCode = new Map(all.map((currency) => [currency.code, currency]));
  const excluded = new Set(filter.exclude ?? []);
  const codes = filter.only ? [...new Set(filter.only)] : all.map((currency) => currency.code);
  return codes
    .filter((code) => !excluded.has(code))
    .map((code) => {
      const currency = byCode.get(code);
      return currency
        ? { value: code, label: currency.label, keywords: `${currency.name} ${currency.symbol}` }
        : { value: code, label: code };
    });
}

/** The overview rows that match the search field (code or name, any order of words). */
export function filterCurrencies(list: IFxCurrency[], query: string): IFxCurrency[] {
  const options = list.map((currency) => ({ value: currency.code, label: currency.name, currency }));
  return searchOptions(options, query).map((option) => option.currency);
}

/** The currency the history shows: the one picked if it still has rates, else the first. */
export function shownCurrency(list: IFxCurrency[], picked: string | null): string | null {
  if (picked && list.some((currency) => currency.code === picked)) return picked;
  return list[0]?.code ?? null;
}

// ── The rate dialog ─────────────────────────────────────────────────────────────────────────────

export interface IRateForm {
  currency: string;
  rate: string;
  effective_on: string;
}

export type RateProblems = Partial<Record<keyof IRateForm, string>>;

/** What stops a rate from being saved, by field; empty when it can go. */
export function rateProblems(form: IRateForm, base: string): RateProblems {
  const problems: RateProblems = {};
  if (!form.currency) problems.currency = 'Choose a currency.';
  else if (form.currency === base) problems.currency = `Rates are written against ${base}: choose another currency.`;
  const rate = parseDecimal(form.rate);
  if (!form.rate.trim()) problems.rate = 'Enter the rate.';
  else if (rate === null) problems.rate = 'Enter a number, like 0.92.';
  else if (rate <= 0) problems.rate = 'The rate must be more than 0.';
  if (!isDay(form.effective_on)) problems.effective_on = 'Choose the day the rate starts.';
  return problems;
}

/**
 * A failed save as field messages: a 400 validation_error's `details.fields`, or 409 rate_exists (that currency
 * already has a rate on that day), shown under the day with the server's own sentence. Null when the error isn't about
 * a field (the page shows it as a toast).
 */
export function rateErrorsFrom(error: unknown, form: IRateForm, locale?: string): RateProblems | null {
  if (!(error instanceof ApiError)) return null;
  if (error.code === 'rate_exists') {
    return {
      effective_on:
        error.message ||
        `${form.currency} already has a rate on ${formatDay(form.effective_on, locale)}. Edit that one instead.`
    };
  }
  const fields = error.fields;
  const problems: RateProblems = {};
  for (const key of ['currency', 'rate', 'effective_on'] as const) if (fields[key]) problems[key] = fields[key];
  return Object.keys(problems).length ? problems : null;
}

// ── CSV import ──────────────────────────────────────────────────────────────────────────────────

export const CSV_MAX_BYTES = 2 * 1024 * 1024;

/** Why a picked file can't be sent, or null. */
export function csvFileProblem(file: { name: string; size: number }): string | null {
  if (!/\.csv$/i.test(file.name)) return 'Choose a .csv file.';
  if (file.size === 0) return 'This file is empty.';
  if (file.size > CSV_MAX_BYTES) return 'This file is over 2 MB. Split it into smaller files.';
  return null;
}

const plural = (count: number, one: string, many = `${one}s`): string => `${count} ${count === 1 ? one : many}`;

/** The dry run's preview line. */
export function importPreview(result: IFxImportResult): string {
  if (result.errors.length) {
    return `${plural(result.errors.length, 'line')} can't be read. Fix ${result.errors.length === 1 ? 'it' : 'them'} and choose the file again: nothing is written while the file has errors.`;
  }
  if (result.added + result.updated === 0)
    return 'Every rate in this file is already stored. There is nothing to import.';
  const parts = [`${plural(result.added, 'new rate')} to add`];
  if (result.updated) parts.push(`${plural(result.updated, 'rate')} to update`);
  if (result.unchanged) parts.push(`${result.unchanged} unchanged`);
  return `${parts.join(', ')}.`;
}

/** Import is offered once a dry run found no errors and something to write. */
export function canImport(result: IFxImportResult | null): boolean {
  return Boolean(result && result.errors.length === 0 && result.added + result.updated > 0);
}

/** The toast after an import. */
export function importDone(result: IFxImportResult): string {
  const parts = [`${plural(result.added, 'rate')} added`];
  if (result.updated) parts.push(`${result.updated} updated`);
  return `Imported: ${parts.join(', ')}.`;
}

// ── The daily feed ──────────────────────────────────────────────────────────────────────────────

/** The toast after Run now. */
export function feedRunText(result: IFxFeedRun, locale?: string): string {
  const day = result.as_of ? ` (rates of ${formatDay(result.as_of, locale)})` : '';
  if (result.added + result.updated === 0) return `The feed had no new rates${day}.`;
  const parts = [`${plural(result.added, 'rate')} added`];
  if (result.updated) parts.push(`${result.updated} updated`);
  return `${parts.join(', ')}${day}.`;
}
