/** The board's currency: the switcher's choices, the pick in the address, and what the data calls send. */
import { describe, expect, it } from 'vitest';
import {
  boardCurrencyOf,
  currencyBody,
  currencyCode,
  hasSwitcher,
  pickedCurrency,
  publicChoices,
  shownCurrency,
  switcherChoices,
  withPickedCurrency,
  type IFxSummary
} from './board-currency';

const FX: IFxSummary = {
  base: 'USD',
  workspace_currency: 'INR',
  rate_mode: 'row_date',
  can_manage: true,
  feed: { available: false, enabled: false, source: 'European Central Bank', last_run_at: null, last_error: null },
  currencies: [
    {
      code: 'EUR',
      name: 'Euro',
      symbol: '€',
      minor_units: 2,
      latest_rate: 0.92,
      latest_on: '2026-12-01',
      rate_count: 24
    },
    { code: 'INR', name: 'Indian Rupee', symbol: '₹', minor_units: 2, latest_rate: 84.6, latest_on: '2026-12-01' },
    { code: 'GBP', name: 'Pound Sterling', symbol: '£' }
  ]
};

describe('switcherChoices', () => {
  it('offers the workspace currency, the base, then every currency with a rate, each once', () => {
    expect(switcherChoices(FX)).toEqual([
      { code: 'INR', name: 'Indian Rupee' },
      { code: 'USD', name: 'US Dollar' },
      { code: 'EUR', name: 'Euro' },
      { code: 'GBP', name: 'Pound Sterling' }
    ]);
    expect(hasSwitcher(switcherChoices(FX))).toBe(true);
  });

  it('has no switcher for a workspace without rates', () => {
    const none = { ...FX, base: null, currencies: [] };
    expect(switcherChoices(none)).toEqual([{ code: 'INR', name: 'Indian Rupee' }]);
    expect(hasSwitcher(switcherChoices(none))).toBe(false);
    expect(switcherChoices(undefined)).toEqual([]);
    expect(hasSwitcher([])).toBe(false);
  });

  it("reads a public link's choices as sent", () => {
    const choices = publicChoices([
      { code: 'EUR', name: 'Euro', symbol: '€' },
      { code: 'usd' },
      { code: 'EUR', name: 'again' },
      null,
      { name: 'no code' }
    ]);
    expect(choices).toEqual([
      { code: 'EUR', name: 'Euro' },
      { code: 'USD', name: 'US Dollar' }
    ]);
    expect(publicChoices(undefined)).toEqual([]);
  });
});

describe('the pick in the address', () => {
  it('reads ?currency= as a code, and nothing else', () => {
    expect(pickedCurrency(new URLSearchParams('currency=EUR&tab=sales'))).toBe('EUR');
    expect(pickedCurrency(new URLSearchParams('currency=eur'))).toBe('EUR');
    expect(pickedCurrency(new URLSearchParams('currency=euro'))).toBeNull();
    expect(pickedCurrency(new URLSearchParams('tab=sales'))).toBeNull();
    expect(currencyCode(' gbp ')).toBe('GBP');
  });

  it('drops a pick the choices do not offer, once they are known', () => {
    const offered = [
      { code: 'INR', name: 'Indian Rupee' },
      { code: 'EUR', name: 'Euro' }
    ];
    expect(pickedCurrency(new URLSearchParams('currency=EUR'), offered)).toBe('EUR');
    expect(pickedCurrency(new URLSearchParams('currency=JPY'), offered)).toBeNull();
    // still loading: no choices yet, so the pick stands (the server falls back on one it can't use)
    expect(pickedCurrency(new URLSearchParams('currency=JPY'), [])).toBe('JPY');
  });

  it('sets and clears the pick, keeping the tab and the filters', () => {
    const start = new URLSearchParams('tab=sales&f=abc');
    const picked = withPickedCurrency(start, 'EUR');
    expect(picked.toString()).toBe('tab=sales&f=abc&currency=EUR');
    expect(start.has('currency')).toBe(false);
    expect(withPickedCurrency(picked, null).toString()).toBe('tab=sales&f=abc');
  });

  it("shows the pick, else the board's default, else the workspace's", () => {
    expect(shownCurrency('EUR', 'GBP', 'INR')).toBe('EUR');
    expect(shownCurrency(null, 'GBP', 'INR')).toBe('GBP');
    expect(shownCurrency(null, null, 'INR')).toBe('INR');
    expect(shownCurrency(null, null, null)).toBe('');
  });

  it('sends a currency only when the viewer picked one', () => {
    expect(currencyBody('EUR')).toEqual({ currency: 'EUR' });
    expect(currencyBody(null)).toEqual({});
  });

  it("reads the board's default from its settings", () => {
    expect(boardCurrencyOf({ currency: 'EUR', theme: 'paper' })).toBe('EUR');
    expect(boardCurrencyOf({ currency: '' })).toBeNull();
    expect(boardCurrencyOf({})).toBeNull();
    expect(boardCurrencyOf(undefined)).toBeNull();
  });
});
