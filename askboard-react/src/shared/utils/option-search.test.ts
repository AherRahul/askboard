import { describe, expect, it } from 'vitest';
import { foldText, searchOptions } from './option-search';

const CURRENCIES = [
  { value: 'AUD', label: 'AUD ($ - Australian Dollar)', keywords: 'Australian Dollar $' },
  { value: 'EUR', label: 'EUR (€ - Euro)', keywords: 'Euro €' },
  { value: 'INR', label: 'INR (₹ - Indian Rupee)', keywords: 'Indian Rupee ₹' },
  { value: 'PKR', label: 'PKR (₨ - Pakistani Rupee)', keywords: 'Pakistani Rupee ₨' },
  { value: 'PLN', label: 'PLN (zł - Polish Złoty)', keywords: 'Polish Złoty zł' },
  { value: 'USD', label: 'USD ($ - US Dollar)', keywords: 'US Dollar $' },
  { value: 'XEU', label: 'XEU (European unit)' }
];

const codes = (query: string): string[] => searchOptions(CURRENCIES, query).map((option) => option.value);

describe('searchOptions', () => {
  it('keeps the whole list while nothing is typed', () => {
    expect(codes('')).toHaveLength(CURRENCIES.length);
    expect(codes('   ')).toHaveLength(CURRENCIES.length);
  });

  it('puts the exact code first, in any case', () => {
    expect(codes('eur')[0]).toBe('EUR');
    expect(codes('USD')).toEqual(['USD']);
  });

  it('finds by name, symbol and words in any order', () => {
    expect(codes('rupee')).toEqual(['INR', 'PKR']);
    expect(codes('dollar us')).toEqual(['USD']);
    expect(codes('€')).toEqual(['EUR']);
    expect(codes('$')).toEqual(['AUD', 'USD']);
  });

  it('ranks a code that starts with the text before a name that holds it', () => {
    // "eu" starts EUR's code; XEU only holds "eu" inside its code and in "European".
    expect(codes('eu')).toEqual(['EUR', 'XEU']);
  });

  it('ignores accents', () => {
    expect(codes('zloty')).toEqual(['PLN']);
    expect(foldText('Złoty Réal')).toBe('zloty real');
  });

  it('finds nothing when a word is missing', () => {
    expect(codes('rupee dollar')).toEqual([]);
  });
});
