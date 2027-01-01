import { describe, expect, it } from 'vitest';
import {
  canCarryCurrency,
  codeColumns,
  currencyBadge,
  currencyModeOf,
  currencyPatch,
  currencySaved
} from './column-currency-logic';

const column = (id: number, data_type: string, extra: Record<string, unknown> = {}) => ({
  id,
  column_name: `col_${id}`,
  data_type,
  is_temporal: false,
  is_calculated: false,
  currency_code: null as string | null,
  currency_column: null as string | null,
  ...extra
});

describe('which columns carry a currency', () => {
  it('takes number columns of the data, not calculated ones or others', () => {
    expect(canCarryCurrency(column(1, 'float64'))).toBe(true);
    expect(canCarryCurrency(column(1, 'int64'))).toBe(true);
    expect(canCarryCurrency(column(1, 'decimal(12,2)'))).toBe(true);
    expect(canCarryCurrency(column(1, 'float64', { is_calculated: true }))).toBe(false);
    expect(canCarryCurrency(column(1, 'object'))).toBe(false);
    expect(canCarryCurrency(column(1, 'datetime64[ns]'))).toBe(false);
  });

  it('offers the other text columns to read codes from', () => {
    const columns = [
      column(1, 'float64'),
      column(2, 'object'),
      column(3, 'datetime64[ns]'),
      column(4, 'object', { is_temporal: true }),
      column(5, 'bool'),
      column(6, 'int64'),
      column(7, 'object')
    ];
    expect(codeColumns(columns, columns[0]).map((item) => item.id)).toEqual([2, 7]);
  });
});

describe('the three choices', () => {
  it('reads the stored choice', () => {
    expect(currencyModeOf(column(1, 'float64'))).toBe('none');
    expect(currencyModeOf(column(1, 'float64', { currency_code: 'EUR' }))).toBe('fixed');
    expect(currencyModeOf(column(1, 'float64', { currency_column: 'currency' }))).toBe('column');
  });

  it('sends only the field picked, and nothing until there is something to send', () => {
    const plain = column(1, 'float64');
    expect(currencyPatch(plain, 'fixed', 'EUR')).toEqual({ currency_code: 'EUR' });
    expect(currencyPatch(plain, 'column', 'currency')).toEqual({ currency_column: 'currency' });
    expect(currencyPatch(plain, 'fixed', '')).toBeNull();
    expect(currencyPatch(plain, 'column', '')).toBeNull();
    expect(currencyPatch(plain, 'none', '')).toBeNull();
  });

  it('clears whichever kind the column has', () => {
    expect(currencyPatch(column(1, 'float64', { currency_code: 'EUR' }), 'none', '')).toEqual({ currency_code: null });
    expect(currencyPatch(column(1, 'float64', { currency_column: 'cur' }), 'none', '')).toEqual({
      currency_column: null
    });
  });

  it('sends nothing when the pick is already stored', () => {
    expect(currencyPatch(column(1, 'float64', { currency_code: 'EUR' }), 'fixed', 'EUR')).toBeNull();
    expect(currencyPatch(column(1, 'float64', { currency_column: 'cur' }), 'column', 'cur')).toBeNull();
    // Switching kinds sends the new one; the server clears the old.
    expect(currencyPatch(column(1, 'float64', { currency_code: 'EUR' }), 'column', 'cur')).toEqual({
      currency_column: 'cur'
    });
  });
});

describe('badge and toast', () => {
  it('names the currency or its column', () => {
    expect(currencyBadge(column(1, 'float64'))).toBeNull();
    expect(currencyBadge(column(1, 'float64', { currency_code: 'EUR' }))).toBe('EUR');
    expect(currencyBadge(column(1, 'float64', { currency_column: 'cur' }))).toBe('Currency from cur');
  });

  it('says what changed', () => {
    expect(currencySaved({ currency_code: 'EUR', currency_column: null })).toBe('Amounts are now in EUR');
    expect(currencySaved({ currency_code: null, currency_column: 'cur' })).toBe(
      "Each row's currency now comes from cur"
    );
    expect(currencySaved({ currency_code: null, currency_column: null })).toBe('Currency removed');
  });
});
