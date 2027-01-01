/** A converted reply's currency wins over the chart's and the workspace's, and its note reads plainly. */
import { describe, expect, it } from 'vitest';
import { formatValue } from '../format';
import { formatCell, tableColumns } from './table-model';
import {
  fxSentence,
  fxText,
  noRateMessage,
  readFx,
  replyCurrencyOf,
  withReplyCurrency,
  type IFxNote
} from './reply-currency';

const NOTE: IFxNote = {
  to: 'EUR',
  from: ['USD'],
  per_row: false,
  mode: 'row_date',
  as_of: '2026-12-01',
  missing: [],
  note: "Converted from USD to EUR at each month's average rate."
};

describe('withReplyCurrency', () => {
  it('leaves an unconverted reply exactly as it was (the same objects)', () => {
    const config = { yFormat: 'currency', currencyCode: 'USD' };
    for (const value of [null, undefined, '', 'euro', 42]) {
      const shown = withReplyCurrency(config, 'INR', value);
      expect(shown.config).toBe(config);
      expect(shown.currency).toBe('INR');
    }
  });

  it("writes a converted reply in its currency, over the chart's own and the workspace's", () => {
    const config = { yFormat: 'currency', currencyCode: 'USD' };
    const shown = withReplyCurrency(config, 'INR', 'EUR');
    expect(shown.currency).toBe('EUR');
    expect(shown.config.currencyCode).toBe('EUR');
    expect(config.currencyCode).toBe('USD'); // never changed in place
    expect(formatValue(1234567, shown.config, { locale: 'en-IN', currency: shown.currency })).toBe('€1,234,567');
  });

  it("replaces every table column's own currency code", () => {
    const config = {
      y: ['revenue', 'cost'],
      tableColumnFormats: {
        revenue: { spec: { style: 'currency', currencyCode: 'JPY', decimals: 0 } },
        cost: { spec: { style: 'currency' } },
        units: { spec: { style: 'number' } }
      }
    };
    const shown = withReplyCurrency(config, 'USD', 'GBP');
    const formats = shown.config.tableColumnFormats as Record<string, { spec: Record<string, unknown> }>;
    expect(formats.revenue.spec).toEqual({ style: 'currency', currencyCode: 'GBP', decimals: 0 });
    expect(formats.cost.spec).toEqual({ style: 'currency' }); // follows currencyCode already
    expect(formats.units).toBe(config.tableColumnFormats.units);
    const rows = [{ revenue: 1500, cost: 900 }];
    const [revenue, cost] = tableColumns(['revenue', 'cost'], rows, shown.config);
    expect(formatCell(1500, revenue, shown.config, { currency: shown.currency })).toBe('£1,500');
    expect(formatCell(900, cost, shown.config, { currency: shown.currency })).toBe('£900');
  });

  it('reads only three-letter codes as a reply currency', () => {
    expect(replyCurrencyOf('EUR')).toBe('EUR');
    expect(replyCurrencyOf('eur')).toBeNull();
    expect(replyCurrencyOf(null)).toBeNull();
  });
});

describe('the conversion note', () => {
  it('reads the reply fx loosely and keeps the codes', () => {
    expect(readFx(null)).toBeNull();
    expect(readFx({ note: 'x' })).toBeNull();
    expect(readFx({ ...NOTE, missing: ['GBP', '?', 7] })?.missing).toEqual(['GBP']);
    expect(readFx({ to: 'EUR' })).toEqual({
      to: 'EUR',
      from: [],
      per_row: false,
      mode: 'row_date',
      as_of: null,
      missing: [],
      note: ''
    });
  });

  it("uses the server's sentence, or says which currency the amounts are in", () => {
    expect(fxText(NOTE)).toEqual({
      short: 'In EUR',
      note: "Converted from USD to EUR at each month's average rate.",
      missing: null
    });
    expect(fxText({ ...NOTE, note: '' }).note).toBe('Amounts in EUR.');
  });

  it('names the currencies without a rate', () => {
    expect(fxText({ ...NOTE, missing: ['GBP'] }).missing).toBe(
      'No exchange rate for GBP, so amounts in GBP are left empty.'
    );
    expect(fxText({ ...NOTE, missing: ['GBP', 'JPY', 'CHF'] }).missing).toBe(
      'No exchange rates for GBP, JPY and CHF, so amounts in those currencies are left empty.'
    );
  });

  it("splits a server note that already names them, so it's said once", () => {
    const fx = {
      ...NOTE,
      missing: ['GBP'],
      note: "Converted from USD, GBP to EUR at each month's average rate. No rate for GBP, so those amounts are empty."
    };
    expect(fxText(fx)).toEqual({
      short: 'In EUR',
      note: "Converted from USD, GBP to EUR at each month's average rate.",
      missing: 'No rate for GBP, so those amounts are empty.'
    });
    expect(fxSentence(fx)).toBe(fx.note);
  });

  it('explains an empty chart only when the shown currency itself has no rate', () => {
    expect(noRateMessage({ ...NOTE, to: 'JPY', missing: ['JPY'] })?.title).toBe('No exchange rate for JPY.');
    // a source currency without a rate leaves some amounts empty, not all of them
    expect(noRateMessage({ ...NOTE, missing: ['GBP'] })).toBeNull();
    expect(noRateMessage(null)).toBeNull();
  });
});
