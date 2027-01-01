/**
 * The currency lists the app picks from (currencies and exchange rates): the chart editor's "Show amounts in"
 * and anything else that offers every currency. The full list (about 155 active ISO 4217 codes) comes from
 * `GET /workspace/preferences/options`; until it arrives, or on a server that sends the old short list, the
 * picker still works from what it has.
 */
/** One currency as the options call lists it. */
export interface ICurrencyOption {
  code: string;
  /** "$", "₹", "€" */
  symbol: string;
  /** "US Dollar" */
  name: string;
  /** "USD - US Dollar ($)", as the server writes it */
  label: string;
  minor_units?: number | null;
}

const CODE = /^[A-Z]{3}$/;

let displayNames: Intl.DisplayNames | null | undefined;

/** A currency's English name from the browser ("Indian Rupee"), or the code when it has none. */
export function currencyName(code: string): string {
  if (displayNames === undefined) {
    try {
      displayNames = new Intl.DisplayNames(['en'], { type: 'currency' });
    } catch {
      displayNames = null;
    }
  }
  try {
    return displayNames?.of(code) ?? code;
  } catch {
    return code;
  }
}

/** A currency's symbol in English ("$", "€", "CA$"), or the code. */
function symbolOf(code: string): string {
  try {
    const parts = new Intl.NumberFormat('en', { style: 'currency', currency: code }).formatToParts(0);
    return parts.find((part) => part.type === 'currency')?.value ?? code;
  } catch {
    return code;
  }
}

/** An option made from a code alone (the short list, or a saved code the list doesn't have). */
export function optionFor(code: string): ICurrencyOption {
  const name = currencyName(code);
  const symbol = symbolOf(code);
  return { code, name, symbol, label: `${code} - ${name}${symbol !== code ? ` (${symbol})` : ''}` };
}

/** The codes the chart editor offered before the full list existed; the picker's list until the server's arrives. */
const SHORT_LIST = ['INR', 'USD', 'EUR', 'GBP', 'JPY', 'AUD', 'CAD', 'SGD', 'AED', 'CHF', 'CNY'];

/** The short list the picker offers before the server's full list has loaded. */
export const FALLBACK_CURRENCIES: ICurrencyOption[] = SHORT_LIST.map(optionFor);

/**
 * The options call's `currencies`, cleaned: three-letter codes only, each once, in the server's order, with a
 * name and label filled in where one is missing. Anything that isn't a list gives the short fallback list.
 */
export function currencyOptionsOf(list: unknown): ICurrencyOption[] {
  if (!Array.isArray(list) || list.length === 0) return FALLBACK_CURRENCIES;
  const out: ICurrencyOption[] = [];
  const seen = new Set<string>();
  for (const entry of list) {
    const raw = (entry ?? {}) as Record<string, unknown>;
    const code = typeof raw.code === 'string' ? raw.code.trim().toUpperCase() : '';
    if (!CODE.test(code) || seen.has(code)) continue;
    seen.add(code);
    const made = optionFor(code);
    const text = (key: string, fallback: string): string =>
      typeof raw[key] === 'string' && (raw[key] as string).trim() ? (raw[key] as string).trim() : fallback;
    out.push({
      code,
      name: text('name', made.name),
      symbol: text('symbol', made.symbol),
      label: text('label', made.label),
      minor_units: typeof raw.minor_units === 'number' ? raw.minor_units : null
    });
  }
  return out.length ? out : FALLBACK_CURRENCIES;
}

/** The option for a code, from the list or made from the code (a saved code the list doesn't have). */
export function findCurrency(options: ICurrencyOption[], code: string): ICurrencyOption {
  return options.find((option) => option.code === code) ?? optionFor(code);
}
