/**
 * Currencies and exchange rates: the calls and their types (Settings > Currencies & exchange rates, the converter,
 * and the currency pickers).
 *
 * The generated API types don't describe /fx yet, so these go through requestJson and postForm with the types below,
 * written from the feature's contract. A rate says "1 <base> = <rate> <currency>" from `effective_on` on. Every key
 * starts with FX_KEY, so one invalidation refreshes the overview, the histories and the converter after a change.
 *
 * Errors: a field's message comes back as 400 validation_error with `details.fields` (ApiError.fields); a rate on a
 * day that already has one is 409 rate_exists; Run now is 409 feed_unavailable without a feed, 502 feed_failed when
 * the fetch fails.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, errorOf, postForm, requestJson, Schemas, sessionRequest, unwrap } from '../../shared/api/client';

// ── Types ───────────────────────────────────────────────────────────────────────────────────────

/** row_date: each row at its month's average rate (the dataset's main date column); latest: every row at the newest. */
export type RateMode = 'row_date' | 'latest';
export type RateSource = 'manual' | 'import' | 'feed';

/** The daily rate feed. `available`: the server is set up for it (off unless its env turns it on). */
export interface IFxFeed {
  available: boolean;
  enabled: boolean;
  source: string;
  last_run_at: string | null;
  last_error: string | null;
}

/** A currency that has at least one rate (never the base). */
export interface IFxCurrency {
  code: string;
  name: string;
  symbol: string;
  minor_units: number;
  latest_rate: number;
  latest_on: string;
  rate_count: number;
}

/** GET /fx and PUT /fx/settings. `base` is null until the first rate exists. */
export interface IFxOverview {
  base: string | null;
  workspace_currency: string;
  rate_mode: RateMode;
  can_manage: boolean;
  feed: IFxFeed;
  currencies: IFxCurrency[];
}

export interface IFxRate {
  id: number;
  currency: string;
  rate: number;
  effective_on: string;
  source: RateSource;
  updated_at: string;
  updated_by_name: string | null;
}

export interface IFxRatePage {
  items: IFxRate[];
  total: number;
}

export interface IFxRateIn {
  currency: string;
  rate: number;
  effective_on: string;
}

export interface IFxImportError {
  line: number;
  message: string;
}

/** POST /fx/rates/import: what the file adds and updates; `written` false on a dry run or when a row has an error. */
export interface IFxImportResult {
  written: boolean;
  added: number;
  updated: number;
  unchanged: number;
  errors: IFxImportError[];
}

export interface IFxSettingsIn {
  base?: string;
  rate_mode?: RateMode;
  feed_enabled?: boolean;
}

export interface IFxFeedRun {
  added: number;
  updated: number;
  as_of: string | null;
}

export interface IFxConvertQuery {
  amount: number;
  from: string;
  to: string;
  /** A day (YYYY-MM-DD); empty for the latest rate. */
  on: string;
}

/** GET /fx/convert: `rate` and `converted` are null, and `missing` names the codes without rates, when it can't. */
export interface IFxConversion {
  amount: number;
  from: string;
  to: string;
  on: string | null;
  rate: number | null;
  converted: number | null;
  missing: string[];
}

export type CurrencyOption = Schemas['CurrencyOption'];

// ── Keys ────────────────────────────────────────────────────────────────────────────────────────

export const FX_KEY = ['fx'] as const;

export const fxKeys = {
  overview: [...FX_KEY, 'overview'] as const,
  rates: (currency: string, offset: number) => [...FX_KEY, 'rates', currency, offset] as const,
  convert: (query: IFxConvertQuery) => [...FX_KEY, 'convert', query] as const
};

/** The same key General & regional reads its option lists under, so the lists load once. */
export const PREFERENCE_OPTIONS_KEY = ['workspace', 'preferences', 'options'] as const;

// ── Reads ───────────────────────────────────────────────────────────────────────────────────────

/** The option lists of General & regional; the currency pickers use its ~155 currencies. */
export function usePreferenceOptions() {
  return useQuery({
    queryKey: PREFERENCE_OPTIONS_KEY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/preferences/options')),
    staleTime: Infinity
  });
}

export function useFx() {
  return useQuery({ queryKey: fxKeys.overview, queryFn: () => requestJson<IFxOverview>('GET', '/api/v2/fx') });
}

/** One page of a currency's rates, newest day first. */
export function useFxRates(currency: string | null, offset: number, limit: number) {
  return useQuery({
    queryKey: fxKeys.rates(currency ?? '', offset),
    queryFn: () => {
      const query = new URLSearchParams({ currency: currency ?? '', offset: String(offset), limit: String(limit) });
      return requestJson<IFxRatePage>('GET', `/api/v2/fx/rates?${query.toString()}`);
    },
    enabled: Boolean(currency),
    placeholderData: keepPreviousData
  });
}

export function useConversion(query: IFxConvertQuery, enabled: boolean) {
  return useQuery({
    queryKey: fxKeys.convert(query),
    queryFn: () => {
      const params = new URLSearchParams({ amount: String(query.amount), from: query.from, to: query.to });
      if (query.on) params.set('on', query.on);
      return requestJson<IFxConversion>('GET', `/api/v2/fx/convert?${params.toString()}`);
    },
    enabled,
    placeholderData: keepPreviousData,
    retry: false
  });
}

// ── Changes ─────────────────────────────────────────────────────────────────────────────────────

export function addRate(body: IFxRateIn): Promise<IFxRate> {
  return requestJson<IFxRate>('POST', '/api/v2/fx/rates', body);
}

export function updateRate(id: number, body: Partial<Pick<IFxRateIn, 'rate' | 'effective_on'>>): Promise<IFxRate> {
  return requestJson<IFxRate>('PUT', `/api/v2/fx/rates/${id}`, body);
}

export function deleteRate(id: number): Promise<{ id: number; deleted: boolean }> {
  return requestJson<{ id: number; deleted: boolean }>('DELETE', `/api/v2/fx/rates/${id}`);
}

/** A dry run reports what the file would write and writes nothing; a real run writes it all, or nothing on an error. */
export function importRates(file: File, dryRun: boolean): Promise<IFxImportResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('dry_run', dryRun ? 'true' : 'false');
  return postForm<IFxImportResult>('/api/v2/fx/rates/import', form);
}

export function saveFxSettings(body: IFxSettingsIn): Promise<IFxOverview> {
  return requestJson<IFxOverview>('PUT', '/api/v2/fx/settings', body);
}

export function runFeed(): Promise<IFxFeedRun> {
  return requestJson<IFxFeedRun>('POST', '/api/v2/fx/feed/run');
}

/** Saves every rate as exchange-rates.csv (currency, rate, effective_on, source). */
export async function exportRates(): Promise<void> {
  const response = await sessionRequest('/api/v2/fx/rates/export');
  if (!response.ok) throw await errorOf(response);
  const disposition = response.headers.get('content-disposition') ?? '';
  const name = /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? 'exchange-rates.csv';
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
