import { describe, expect, it } from 'vitest';
import { ApiError } from '../../shared/api/client';
import {
  canImport,
  changedBy,
  conversionText,
  csvFileProblem,
  currencyChoices,
  CSV_MAX_BYTES,
  feedRunText,
  filterCurrencies,
  formatDay,
  formatMoney,
  formatRate,
  importDone,
  importPreview,
  isDay,
  moneyLocale,
  parseDecimal,
  rateErrorsFrom,
  rateProblems,
  rateSentence,
  shownCurrency,
  switchableCodes,
  todayIn
} from './currencies-logic';
import type { CurrencyOption, IFxCurrency, IFxImportResult } from './fx-api';

const option = (code: string, name: string, symbol: string, minor_units = 2): CurrencyOption => ({
  code,
  name,
  symbol,
  label: `${code} (${symbol} - ${name})`,
  minor_units
});

const ISO: CurrencyOption[] = [
  option('EUR', 'Euro', '€'),
  option('GBP', 'Pound Sterling', '£'),
  option('INR', 'Indian Rupee', '₹'),
  option('JPY', 'Yen', '¥', 0),
  option('USD', 'US Dollar', '$')
];

const currency = (code: string, name: string, extra: Partial<IFxCurrency> = {}): IFxCurrency => ({
  code,
  name,
  symbol: '',
  minor_units: 2,
  latest_rate: 1,
  latest_on: '2026-12-01',
  rate_count: 1,
  ...extra
});

const result = (extra: Partial<IFxImportResult> = {}): IFxImportResult => ({
  written: false,
  added: 0,
  updated: 0,
  unchanged: 0,
  errors: [],
  ...extra
});

describe('rates as text', () => {
  it('shows enough decimals for small rates and four for the rest', () => {
    expect(formatRate(0.92, 'en-US')).toBe('0.92');
    expect(formatRate(90.123456, 'en-US')).toBe('90.1235');
    expect(formatRate(0.0000123456, 'en-US')).toBe('0.0000123456');
    expect(formatRate(25000, 'en-US')).toBe('25,000');
  });

  it('reads "1 <base> = <rate> <currency>"', () => {
    expect(rateSentence('USD', 'EUR', 0.92, 'en-US')).toBe('1 USD = 0.92 EUR');
  });

  it('reads what was typed with a decimal point or comma', () => {
    expect(parseDecimal('0.92')).toBe(0.92);
    expect(parseDecimal(' 0,92 ')).toBe(0.92);
    expect(parseDecimal('1,234.5')).toBe(1234.5);
    expect(parseDecimal('1.234,5')).toBe(1234.5);
    expect(parseDecimal('1,234')).toBe(1234);
    expect(parseDecimal('1 234,5')).toBe(1234.5);
    expect(parseDecimal('.5')).toBe(0.5);
    expect(parseDecimal('-2')).toBe(-2);
    expect(parseDecimal('')).toBeNull();
    expect(parseDecimal('abc')).toBeNull();
    expect(parseDecimal('1.2.3')).toBeNull();
  });
});

describe('days', () => {
  it('knows a real day', () => {
    expect(isDay('2026-12-01')).toBe(true);
    expect(isDay('2026-02-30')).toBe(false);
    expect(isDay('01/12/2026')).toBe(false);
  });

  it('formats a day without moving it across timezones', () => {
    expect(formatDay('2026-12-01', 'en-GB')).toBe('1 Dec 2026');
    expect(formatDay('2026-12-01T23:30:00Z', 'en-GB')).toBe('1 Dec 2026');
    expect(formatDay('not a day')).toBe('not a day');
  });

  it("takes today in the workspace's timezone", () => {
    const late = new Date('2026-12-26T20:00:00Z');
    expect(todayIn('UTC', late)).toBe('2026-12-26');
    expect(todayIn('Asia/Kolkata', late)).toBe('2026-12-27');
    expect(todayIn('Not/AZone', late)).toBe('2026-12-26');
  });
});

describe('money in the converter', () => {
  it('keeps lakh grouping for INR only', () => {
    expect(moneyLocale('en-IN', 'INR')).toBe('en-IN');
    expect(moneyLocale('en-IN', 'USD')).toBe('en-US');
    expect(moneyLocale('hi-IN', 'EUR')).toBe('en-US');
    expect(moneyLocale('de-DE', 'USD')).toBe('de-DE');
    expect(formatMoney(9671977, 'USD', 'en-IN')).toBe('9,671,977.00 USD');
    expect(formatMoney(9671977, 'INR', 'en-IN')).toBe('96,71,977.00 INR');
  });

  it("uses each currency's own decimals", () => {
    expect(formatMoney(1234.5, 'JPY', 'en-US', 0)).toBe('1,235 JPY');
  });

  it('says what it converted, at which rate', () => {
    const units = (code: string): number => (code === 'JPY' ? 0 : 2);
    expect(
      conversionText(
        { amount: 100, from: 'EUR', to: 'INR', on: '2026-12-01', rate: 90.1, converted: 9010, missing: [] },
        'en-US',
        units
      )
    ).toEqual({ headline: '100.00 EUR = 9,010.00 INR', detail: '1 EUR = 90.1 INR, the rate for Dec 1, 2026.' });
    expect(
      conversionText(
        { amount: 1, from: 'USD', to: 'JPY', on: null, rate: 150, converted: 150, missing: [] },
        'en-US',
        units
      )
    ).toEqual({ headline: '1.00 USD = 150 JPY', detail: '1 USD = 150 JPY, the latest rate.' });
  });

  it("names the currencies it can't convert", () => {
    expect(
      conversionText(
        { amount: 5, from: 'GBP', to: 'INR', on: null, rate: null, converted: null, missing: ['GBP'] },
        'en-US',
        () => 2
      )
    ).toEqual({ missing: "There is no GBP rate yet, so this amount can't be converted." });
  });
});

describe('currency lists', () => {
  const fx = {
    base: 'USD',
    workspace_currency: 'INR',
    currencies: [currency('EUR', 'Euro'), currency('INR', 'Indian Rupee'), currency('GBP', 'Pound Sterling')]
  };

  it('offers the workspace currency, the base, then each with rates, once each', () => {
    expect(switchableCodes(fx)).toEqual(['INR', 'USD', 'EUR', 'GBP']);
    expect(switchableCodes({ base: null, workspace_currency: 'INR', currencies: [] })).toEqual(['INR']);
  });

  it('builds picker options from the ISO list, limited or not', () => {
    expect(currencyChoices(ISO)).toHaveLength(5);
    expect(currencyChoices(ISO, { exclude: ['USD'] }).map((choice) => choice.value)).toEqual([
      'EUR',
      'GBP',
      'INR',
      'JPY'
    ]);
    const only = currencyChoices(ISO, { only: ['INR', 'USD', 'XYZ', 'INR'] });
    expect(only.map((choice) => choice.value)).toEqual(['INR', 'USD', 'XYZ']);
    expect(only[0]).toMatchObject({ label: 'INR (₹ - Indian Rupee)', keywords: 'Indian Rupee ₹' });
    expect(only[2]).toEqual({ value: 'XYZ', label: 'XYZ' });
  });

  it('filters the overview by code or name', () => {
    expect(filterCurrencies(fx.currencies, 'pound').map((item) => item.code)).toEqual(['GBP']);
    expect(filterCurrencies(fx.currencies, 'inr').map((item) => item.code)).toEqual(['INR']);
    expect(filterCurrencies(fx.currencies, '')).toHaveLength(3);
  });

  it('shows the picked history while it has rates, else the first', () => {
    expect(shownCurrency(fx.currencies, 'GBP')).toBe('GBP');
    expect(shownCurrency(fx.currencies, 'JPY')).toBe('EUR');
    expect(shownCurrency(fx.currencies, null)).toBe('EUR');
    expect(shownCurrency([], 'EUR')).toBeNull();
  });
});

describe('the rate dialog', () => {
  const good = { currency: 'EUR', rate: '0.92', effective_on: '2026-12-01' };

  it('has nothing to say about a good rate', () => {
    expect(rateProblems(good, 'USD')).toEqual({});
  });

  it('asks for a currency other than the base, a positive rate and a day', () => {
    expect(rateProblems({ currency: '', rate: '', effective_on: '' }, 'USD')).toEqual({
      currency: 'Choose a currency.',
      rate: 'Enter the rate.',
      effective_on: 'Choose the day the rate starts.'
    });
    expect(rateProblems({ ...good, currency: 'USD' }, 'USD').currency).toMatch(/against USD/);
    expect(rateProblems({ ...good, rate: 'abc' }, 'USD').rate).toBe('Enter a number, like 0.92.');
    expect(rateProblems({ ...good, rate: '0' }, 'USD').rate).toBe('The rate must be more than 0.');
    expect(rateProblems({ ...good, rate: '-1' }, 'USD').rate).toBe('The rate must be more than 0.');
  });

  it("turns the server's answers into field messages", () => {
    const message = "There's already a EUR rate for 1 Dec 2026. Edit that one instead.";
    expect(rateErrorsFrom(new ApiError(409, 'rate_exists', message), good)).toEqual({ effective_on: message });
    expect(rateErrorsFrom(new ApiError(409, 'rate_exists', ''), good, 'en-GB')).toEqual({
      effective_on: 'EUR already has a rate on 1 Dec 2026. Edit that one instead.'
    });
    const fields = new ApiError(400, 'validation_error', 'Invalid.', { fields: { rate: 'Must be more than 0.' } });
    expect(rateErrorsFrom(fields, good)).toEqual({ rate: 'Must be more than 0.' });
    expect(rateErrorsFrom(new ApiError(500, 'internal_error', 'Oops'), good)).toBeNull();
    expect(rateErrorsFrom(new Error('network'), good)).toBeNull();
  });

  it('says who changed a rate', () => {
    expect(changedBy('Asha Rao', 'manual')).toBe('Asha Rao');
    expect(changedBy(null, 'feed')).toBe('Daily feed');
    expect(changedBy(null, 'import')).toBe('Not recorded');
  });
});

describe('CSV import', () => {
  it('checks the file before sending it', () => {
    expect(csvFileProblem({ name: 'rates.csv', size: 120 })).toBeNull();
    expect(csvFileProblem({ name: 'RATES.CSV', size: 120 })).toBeNull();
    expect(csvFileProblem({ name: 'rates.xlsx', size: 120 })).toBe('Choose a .csv file.');
    expect(csvFileProblem({ name: 'rates.csv', size: 0 })).toBe('This file is empty.');
    expect(csvFileProblem({ name: 'rates.csv', size: CSV_MAX_BYTES + 1 })).toMatch(/over 2 MB/);
  });

  it('previews what a dry run found', () => {
    expect(importPreview(result({ added: 20, updated: 4, unchanged: 1 }))).toBe(
      '20 new rates to add, 4 rates to update, 1 unchanged.'
    );
    expect(importPreview(result({ added: 1 }))).toBe('1 new rate to add.');
    expect(importPreview(result({ unchanged: 3 }))).toMatch(/nothing to import/);
    expect(importPreview(result({ added: 5, errors: [{ line: 3, message: 'Unknown currency XXX.' }] }))).toMatch(
      /^1 line can't be read\. Fix it/
    );
  });

  it('imports only a clean file with something to write', () => {
    expect(canImport(null)).toBe(false);
    expect(canImport(result({ added: 2 }))).toBe(true);
    expect(canImport(result({ updated: 1 }))).toBe(true);
    expect(canImport(result({ unchanged: 4 }))).toBe(false);
    expect(canImport(result({ added: 2, errors: [{ line: 2, message: 'Bad rate.' }] }))).toBe(false);
  });

  it('says what was imported', () => {
    expect(importDone(result({ written: true, added: 20, updated: 4 }))).toBe('Imported: 20 rates added, 4 updated.');
    expect(importDone(result({ written: true, added: 1 }))).toBe('Imported: 1 rate added.');
  });
});

describe('the daily feed', () => {
  it('says what Run now added', () => {
    expect(feedRunText({ added: 30, updated: 0, as_of: '2026-12-24' }, 'en-GB')).toBe(
      '30 rates added (rates of 24 Dec 2026).'
    );
    expect(feedRunText({ added: 2, updated: 3, as_of: null })).toBe('2 rates added, 3 updated.');
    expect(feedRunText({ added: 0, updated: 0, as_of: '2026-12-24' }, 'en-GB')).toBe(
      'The feed had no new rates (rates of 24 Dec 2026).'
    );
  });
});
