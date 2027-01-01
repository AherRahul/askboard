/**
 * A dataset column's currency (the Columns tab): which columns can carry one, the three choices (none, a fixed
 * currency, the code in another column), the PATCH body each pick sends, and the badge a tagged column shows.
 *
 * Tagged money columns are converted into the currency a chart or board shows, with the workspace's exchange rates
 * (Settings > Currencies & exchange rates). Untagged columns are never converted. Only non-calculated number columns
 * can carry a currency, and setting one kind clears the other on the server.
 */
import type { DatasetColumn } from './datasets-api';
import { isNumericType } from './datasets-logic';

export type CurrencyMode = 'none' | 'fixed' | 'column';

type Tagged = Pick<DatasetColumn, 'currency_code' | 'currency_column'>;

export const CURRENCY_MODES: { value: CurrencyMode; label: string }[] = [
  { value: 'none', label: 'None' },
  { value: 'fixed', label: 'A fixed currency' },
  { value: 'column', label: 'From another column' }
];

/** The line under the choice, saying what it does. */
export const CURRENCY_MODE_HELP: Record<CurrencyMode, string> = {
  none: 'Amounts are shown as they are, never converted.',
  fixed: 'Every amount is in this currency and is converted into the one a chart or board shows.',
  column: "Each row's amount is in the currency its row names (a code like EUR) in the column picked here."
};

/** Only a column of the data itself that holds numbers can carry a currency. */
export function canCarryCurrency(column: Pick<DatasetColumn, 'is_calculated' | 'data_type'>): boolean {
  return !column.is_calculated && isNumericType(column.data_type);
}

export function currencyModeOf(column: Tagged): CurrencyMode {
  if (column.currency_code) return 'fixed';
  if (column.currency_column) return 'column';
  return 'none';
}

const NOT_TEXT = /^(bool|datetime|date|time)/i;

/** The columns that can hold each row's currency code: the dataset's other text columns, in the dataset's order. */
export function codeColumns<T extends Pick<DatasetColumn, 'id' | 'data_type' | 'is_temporal'>>(
  columns: T[],
  column: Pick<DatasetColumn, 'id'>
): T[] {
  return columns.filter(
    (other) =>
      other.id !== column.id && !other.is_temporal && !isNumericType(other.data_type) && !NOT_TEXT.test(other.data_type)
  );
}

export interface ICurrencyPatch {
  currency_code?: string | null;
  currency_column?: string | null;
}

/**
 * The PATCH body for a pick, or null when there is nothing to send yet (a mode picked without its currency or
 * column) or nothing changes. "None" clears whichever kind the column has; a pick sends only its own field (the
 * server clears the other kind).
 */
export function currencyPatch(column: Tagged, mode: CurrencyMode, value: string): ICurrencyPatch | null {
  if (mode === 'none') {
    if (column.currency_code) return { currency_code: null };
    if (column.currency_column) return { currency_column: null };
    return null;
  }
  if (!value) return null;
  if (mode === 'fixed') return value === column.currency_code ? null : { currency_code: value };
  return value === column.currency_column ? null : { currency_column: value };
}

/** The small badge in a tagged column's header: "EUR", or "Currency from currency_code". Null when untagged. */
export function currencyBadge(column: Tagged): string | null {
  if (column.currency_code) return column.currency_code;
  if (column.currency_column) return `Currency from ${column.currency_column}`;
  return null;
}

/** The toast after a save. */
export function currencySaved(column: Tagged): string {
  if (column.currency_code) return `Amounts are now in ${column.currency_code}`;
  if (column.currency_column) return `Each row's currency now comes from ${column.currency_column}`;
  return 'Currency removed';
}
