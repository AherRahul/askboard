/** The currency list "Show amounts in" picks from: cleaned from the options call, searched best first. */
import { describe, expect, it } from 'vitest';
import { currencyOptionsOf, FALLBACK_CURRENCIES, findCurrency, optionFor } from './currency-options';

const LIST = [
  { code: 'USD', symbol: '$', name: 'US Dollar', label: 'USD - US Dollar ($)', minor_units: 2 },
  { code: 'EUR', symbol: '€', name: 'Euro', label: 'EUR - Euro (€)', minor_units: 2 },
  { code: 'AUD', symbol: 'A$', name: 'Australian Dollar', label: 'AUD - Australian Dollar (A$)', minor_units: 2 },
  { code: 'INR', symbol: '₹', name: 'Indian Rupee', label: 'INR - Indian Rupee (₹)', minor_units: 2 },
  { code: 'JPY', symbol: '¥', name: 'Japanese Yen', label: 'JPY - Japanese Yen (¥)', minor_units: 0 },
  { code: 'EUR', symbol: '€', name: 'Euro again', label: 'duplicate', minor_units: 2 },
  { code: 'euro', symbol: '', name: 'Not a code', label: '' }
];

describe('currencyOptionsOf', () => {
  it("keeps the server's order, each code once, and drops what isn't a code", () => {
    const options = currencyOptionsOf(LIST);
    expect(options.map((option) => option.code)).toEqual(['USD', 'EUR', 'AUD', 'INR', 'JPY']);
    expect(options[4]).toEqual({
      code: 'JPY',
      symbol: '¥',
      name: 'Japanese Yen',
      label: 'JPY - Japanese Yen (¥)',
      minor_units: 0
    });
  });

  it('fills a missing name, symbol and label, and falls back to the short list', () => {
    const [chf] = currencyOptionsOf([{ code: 'chf' }]);
    expect(chf.code).toBe('CHF');
    expect(chf.name).toBe('Swiss Franc');
    expect(chf.label).toMatch(/^CHF - Swiss Franc/);
    expect(currencyOptionsOf(undefined)).toBe(FALLBACK_CURRENCIES);
    expect(currencyOptionsOf([])).toBe(FALLBACK_CURRENCIES);
    expect(FALLBACK_CURRENCIES.map((option) => option.code)).toContain('INR');
  });
});

describe('findCurrency', () => {
  const options = currencyOptionsOf(LIST);

  it('finds a saved code the list lacks by making its option', () => {
    expect(findCurrency(options, 'EUR').name).toBe('Euro');
    expect(findCurrency(options, 'SEK')).toEqual(optionFor('SEK'));
  });
});
