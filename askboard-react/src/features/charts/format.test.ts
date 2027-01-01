/** The number and date formats of plan 04, section 4.12 (Tests: "Formatting units"). */
import { describe, expect, it } from 'vitest';
import {
  axisDecimals,
  crossesYears,
  cutLabel,
  formatAxisValue,
  formatCompact,
  formatCompactCurrency,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatDelta,
  formatNumber,
  formatPattern,
  formatPercent,
  formatSigned,
  formatValue,
  MINUS
} from './format';

describe('numbers', () => {
  it('groups thousands and keeps automatic decimals', () => {
    expect(formatNumber(4189380)).toBe('4,189,380');
    expect(formatNumber(447896.4)).toBe('447,896.4');
    expect(formatNumber(4198.789)).toBe('4,198.789');
    expect(formatNumber(41893.8, { decimals: 1 })).toBe('41,893.8');
  });

  it('writes compact numbers with one decimal at most and no ".0"', () => {
    expect(formatCompact(973230)).toBe('973.2K');
    expect(formatCompact(1500000)).toBe('1.5M');
    expect(formatCompact(6000000)).toBe('6M');
    expect(formatCompact(4100)).toBe('4.1K');
    expect(formatCompact(2_400_000_000)).toBe('2.4B');
    expect(formatCompact(999_960)).toBe('1M');
    expect(formatCompact(486.5)).toBe('486.5');
    expect(formatCompact(-1_051_088)).toBe('-1.1M');
  });

  it('writes percents from ratios', () => {
    expect(formatPercent(0.232)).toBe('23.2%');
    expect(formatPercent(0.9, { decimals: 0 })).toBe('90%');
    expect(formatPercent(0.2349, { decimals: 0 })).toBe('23%');
    expect(formatPercent(0.14, { decimals: 1 })).toBe('14.0%');
    expect(formatPercent(0.14)).toBe('14%');
  });

  it('signs values and deltas', () => {
    expect(formatSigned(48911.6)).toBe('+48,911.6');
    expect(formatSigned(-1051088.4)).toBe('-1,051,088.4');
    expect(formatSigned(877530)).toBe('+877,530');
    expect(formatDelta(-0.169)).toBe(`↘ ${MINUS}16.9%`);
    expect(formatDelta(-0.169)).toBe('↘ −16.9%');
    expect(formatDelta(0.042)).toBe('↗ +4.2%');
  });

  it('writes currencies, rupees the Indian way', () => {
    expect(formatCurrency(877530)).toBe('$877,530');
    expect(formatCurrency(12.5)).toBe('$12.50');
    expect(formatCurrency(1234567, { currency: 'INR' })).toBe('₹12,34,567');
    expect(formatNumber(1234567, { currency: 'INR' })).toBe('12,34,567');
    expect(formatCompactCurrency(970000, { currency: 'INR' })).toBe('₹9.7 L');
    expect(formatCompactCurrency(12_000_000, { currency: 'INR' })).toBe('₹1.2 Cr');
    expect(formatCompactCurrency(973230)).toBe('$973.2K');
  });

  it('keeps lakh and crore for rupees: other currencies in an en-IN workspace group in threes', () => {
    const india = { locale: 'en-IN' };
    // en-IN + USD: Western grouping and M, never "$96,71,977" or "$96.7 L"
    expect(formatCurrency(9671977, { ...india, currency: 'USD' })).toBe('$9,671,977');
    expect(formatCurrency(-1234567.5, { ...india, currency: 'EUR' })).toBe('-€1,234,567.50');
    expect(formatCurrency(999, { ...india, currency: 'USD' })).toBe('$999');
    expect(formatCompactCurrency(9671977, { ...india, currency: 'USD' })).toBe('$9.7M');
    const dollars = { yFormat: 'currency', currencyCode: 'USD' };
    expect(formatAxisValue(800000, dollars, india)).toBe('$800,000');
    expect(formatAxisValue(9671977, dollars, india)).toBe('$9.7M');
    expect(formatValue(9671977, dollars, india)).toBe('$9,671,977');
    expect(formatPattern(9671977, '$,.0f', { ...india, currency: 'USD' })).toBe('$9,671,977');
    // Plain numbers keep the locale's own grouping.
    expect(formatNumber(9671977, { ...india, currency: 'USD' })).toBe('96,71,977');
    expect(formatValue(9671977, { currencyCode: 'USD' }, india)).toBe('96,71,977');
  });

  it('writes rupees in lakhs and crores in an en-IN workspace', () => {
    const india = { locale: 'en-IN', currency: 'INR' };
    expect(formatCurrency(9671977, india)).toBe('₹96,71,977');
    expect(formatCompactCurrency(9671977, india)).toBe('₹96.7 L');
    expect(formatCompactCurrency(120_000_000, india)).toBe('₹12 Cr');
    expect(formatValue(9671977, { yFormat: 'currency', currencyCode: 'INR' }, { locale: 'en-IN' })).toBe('₹96,71,977');
  });

  it('writes rupees in lakhs and crores in an en-US workspace too', () => {
    const us = { locale: 'en-US', currency: 'INR' };
    expect(formatCurrency(9671977, us)).toBe('₹96,71,977');
    expect(formatCompactCurrency(9671977, us)).toBe('₹96.7 L');
    expect(formatAxisValue(800000, { yFormat: 'currency', currencyCode: 'INR' }, { locale: 'en-US' })).toBe(
      '₹8,00,000'
    );
    // and dollars there stay as they were
    expect(formatCurrency(9671977, { locale: 'en-US', currency: 'USD' })).toBe('$9,671,977');
    expect(formatNumber(9671977, { locale: 'en-US' })).toBe('9,671,977');
  });

  it('picks the fewest decimals that keep ticks apart', () => {
    expect(axisDecimals([0, 250000, 500000, 750000])).toBe(0);
    expect(axisDecimals([447896.4, 447896.8])).toBe(1);
    expect(axisDecimals([0, 0.25, 0.5])).toBe(2);
  });

  it("reads a dataset metric's d3-style pattern", () => {
    expect(formatPattern(1234.5, ',.2f')).toBe('1,234.50');
    expect(formatPattern(0.232, '.1%')).toBe('23.2%');
    expect(formatPattern(877530, '$,.0f')).toBe('$877,530');
    expect(formatPattern(973230, '.2s')).toBe('973.2K');
    // a unit after a space says what the number counts
    expect(formatPattern(18.34, ',.1f h')).toBe('18.3 h');
    expect(formatPattern(1240, ',.0f km')).toBe('1,240 km');
    expect(formatPattern(0.5, '.0% of target')).toBe('50% of target');
    expect(formatPattern(42.7, ',d')).toBe('43');
    expect(formatPattern(42.75, 'something odd')).toBe('42.75');
  });

  it('follows the config value format', () => {
    expect(formatValue(4189380, {})).toBe('4,189,380');
    expect(formatValue(973230, { yFormat: 'compact' })).toBe('973.2K');
    expect(formatValue(877530, { yFormat: 'currency', currencyCode: 'USD' })).toBe('$877,530');
    expect(formatValue(0.232, { yFormat: 'percent' })).toBe('23.2%');
    expect(formatValue(1234.5678, { yDecimals: 2 })).toBe('1,234.57');
    expect(formatValue(null, {})).toBe('');
    expect(formatValue('Europe', {})).toBe('Europe');
  });

  it('writes every currency tick of one axis in the same form', () => {
    const rupees = { yFormat: 'currency', currencyCode: 'INR' };
    // On its own, each value picks by its size, so an axis crossing 10 L would mix the two forms.
    expect(formatAxisValue(800000, rupees)).toBe('₹8,00,000');
    expect(formatAxisValue(1000000, rupees)).toBe('₹10 L');
    // With the axis's reach, the ticks agree.
    expect(formatAxisValue(800000, rupees, { reach: 2400000 })).toBe('₹8 L');
    expect(formatAxisValue(0, rupees, { reach: 2400000 })).toBe('₹0');
    expect(formatAxisValue(1000000, rupees, { reach: 980000 })).toBe('₹10,00,000');
  });
});

describe('dates', () => {
  it('writes each grain', () => {
    expect(formatDate('2026-01-01T00:00:00', 'day')).toBe('1 Jan');
    expect(formatDate('2026-09-28T00:00:00', 'day')).toBe('28 Sept');
    expect(formatDate('2026-12-21T00:00:00', 'day', true)).toBe('21 Dec 2026');
    expect(formatDate('2025-12-01T00:00:00', 'month')).toBe('Dec 25');
    expect(formatDate('2026-11-01', 'quarter')).toBe('Q4 2026');
    expect(formatDate('2026-03-01T00:00:00+00:00', 'year')).toBe('2026');
    expect(formatDate('Europe', 'day')).toBe('Europe');
  });

  it('reads dates as written, whatever the time zone', () => {
    expect(formatDateTime('2026-01-01T00:00:00')).toBe('1 Jan 2026');
    expect(formatDateTime('2026-01-01T14:05:00+05:30')).toBe('1 Jan 2026, 14:05');
    expect(crossesYears(['2025-12-30', '2026-01-02'])).toBe(true);
    expect(crossesYears(['2026-01-01', '2026-02-02'])).toBe(false);
  });
});

describe('labels', () => {
  it('cuts long labels with an ellipsis', () => {
    // The limit counts the ellipsis too.
    expect(cutLabel('Latin America', 12)).toBe('Latin Ameri…');
    expect(cutLabel('Latin America', 13)).toBe('Latin America');
    expect(cutLabel('Europe', 11)).toBe('Europe');
  });
});
