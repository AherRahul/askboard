/**
 * A board's currency (currencies and exchange rates): the viewer's switcher, the board's default and the
 * PDF, all sending one `currency` with the data calls.
 *
 * - The switcher offers the workspace currency, the base currency and every currency with a rate (`GET /fx`
 *   in the app, the public link's `currencies`), and only shows when there is more than one to pick.
 * - A pick lives in the address as `?currency=EUR`, so a shared link opens in it. A board opened without
 *   one sends no currency: the server then uses the board's default, else each chart's own "Show amounts
 *   in", else the workspace currency.
 * - The board's default is `settings.currency` in its document, set in the editor's Board panel.
 */
import { currencyName } from '../charts/currency-options';

/** One currency the switcher (or the board default) offers. */
export interface ICurrencyChoice {
  code: string;
  name: string;
}

/** A currency with at least one rate, as `GET /fx` lists it. */
export interface IFxCurrency {
  code: string;
  name?: string | null;
  symbol?: string | null;
  minor_units?: number | null;
  latest_rate?: number | null;
  latest_on?: string | null;
  rate_count?: number | null;
}

/** `GET /fx`: the workspace's rates in short. `base` is null until the first rate exists. */
export interface IFxSummary {
  base: string | null;
  workspace_currency: string;
  rate_mode: string;
  can_manage: boolean;
  feed?: {
    available: boolean;
    enabled: boolean;
    source?: string | null;
    last_run_at?: string | null;
    last_error?: string | null;
  } | null;
  currencies: IFxCurrency[];
}

/** The address key the switcher keeps its pick in. */
export const CURRENCY_PARAM = 'currency';

const CODE = /^[A-Z]{3}$/;

/** A three-letter currency code in capitals, or null for anything else ("eur" reads as "EUR"). */
export function currencyCode(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  const code = value.trim().toUpperCase();
  return CODE.test(code) ? code : null;
}

/** Adds each code once, in order, skipping blanks; a name given later never replaces one already there. */
function uniqueChoices(entries: { code: unknown; name?: unknown }[]): ICurrencyChoice[] {
  const out: ICurrencyChoice[] = [];
  const seen = new Set<string>();
  for (const entry of entries) {
    const code = currencyCode(entry.code);
    if (!code || seen.has(code)) continue;
    seen.add(code);
    const name = typeof entry.name === 'string' && entry.name.trim() ? entry.name.trim() : currencyName(code);
    out.push({ code, name });
  }
  return out;
}

/**
 * What the board switcher offers in the app: the workspace currency, the base, then every currency with a
 * rate (unique, in that order). One choice or none means the workspace has no rates: no switcher.
 */
export function switcherChoices(fx: IFxSummary | null | undefined): ICurrencyChoice[] {
  if (!fx) return [];
  const named = new Map((fx.currencies ?? []).map((currency) => [currencyCode(currency.code), currency.name]));
  return uniqueChoices([
    { code: fx.workspace_currency, name: named.get(currencyCode(fx.workspace_currency)) },
    { code: fx.base, name: named.get(currencyCode(fx.base)) },
    ...(fx.currencies ?? []).map((currency) => ({ code: currency.code, name: currency.name }))
  ]);
}

/** What a public link's switcher offers: its reply's `currencies`, as sent (each code once). */
export function publicChoices(currencies: unknown): ICurrencyChoice[] {
  if (!Array.isArray(currencies)) return [];
  return uniqueChoices(
    currencies.map((entry) => {
      const item = (entry ?? {}) as { code?: unknown; name?: unknown };
      return { code: item.code, name: item.name };
    })
  );
}

/** Whether to show a switcher at all: only with something to switch between. */
export function hasSwitcher(choices: ICurrencyChoice[]): boolean {
  return choices.length > 1;
}

/**
 * The viewer's pick from the address (`?currency=EUR`), or null when there is none or it isn't a code. Once
 * the choices are known, a code they don't offer (an old link, a hand-typed address) is no pick either: the
 * server would ignore it anyway, and the switcher would otherwise name a currency the board isn't shown in.
 */
export function pickedCurrency(params: URLSearchParams, choices: ICurrencyChoice[] = []): string | null {
  const code = currencyCode(params.get(CURRENCY_PARAM));
  if (!code || choices.length === 0) return code;
  return choices.some((choice) => choice.code === code) ? code : null;
}

/** The address with the pick set (or removed for null), every other key kept. */
export function withPickedCurrency(params: URLSearchParams, code: string | null): URLSearchParams {
  const out = new URLSearchParams(params);
  const valid = currencyCode(code);
  if (valid) out.set(CURRENCY_PARAM, valid);
  else out.delete(CURRENCY_PARAM);
  return out;
}

/** A board document's default currency (`settings.currency`), or null when it has none. */
export function boardCurrencyOf(settings: Record<string, unknown> | null | undefined): string | null {
  return currencyCode(settings?.currency);
}

/**
 * The currency the switcher shows as chosen: the viewer's pick, else the board's default, else the
 * workspace's (or the public link's default). Only the pick is sent with the data calls.
 */
export function shownCurrency(picked: string | null, boardDefault: string | null, fallback: string | null): string {
  return picked ?? boardDefault ?? currencyCode(fallback) ?? '';
}

/**
 * The data call's `currency`, only when the viewer picked one: a board opened without a pick leaves the
 * choice to the server (board default, then each chart's own, then the workspace's). Sent as a separate key
 * only when set, so a server without currencies never sees it.
 */
export function currencyBody(picked: string | null): { currency?: string } {
  return picked ? { currency: picked } : {};
}
