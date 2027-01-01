/**
 * The Columns tab's Currency row for a non-calculated number column (managers only): None, a fixed currency (a
 * picker with search), or "From another column" (the text column holding each row's code). Each pick saves at once
 * with PATCH /datasets/{id}/columns/{column_id}; the column list's cache takes the server's answer.
 */
import { useQueryClient } from '@tanstack/react-query';
import { ReactElement, useEffect, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Select } from '../../shared/ui/controls';
import { FieldError } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import CurrencySelect from '../settings/currency-select';
import {
  codeColumns,
  CURRENCY_MODE_HELP,
  CURRENCY_MODES,
  CurrencyMode,
  currencyModeOf,
  currencyPatch,
  currencySaved
} from './column-currency-logic';
import { Dataset, DatasetColumn, datasetKeys, patchColumn } from './datasets-api';

export default function ColumnCurrency({
  dataset,
  column,
  columns
}: {
  dataset: Dataset;
  column: DatasetColumn;
  /** The dataset's columns, for "From another column". */
  columns: DatasetColumn[];
}): ReactElement {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<CurrencyMode>(currencyModeOf(column));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const choices = codeColumns(columns, column);
  const modeId = `column-currency-${column.id}`;

  // Follow the stored value when it changes under the row (a save, a sync, another tab).
  useEffect(() => {
    setMode(currencyModeOf(column));
  }, [column.currency_code, column.currency_column]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async (next: CurrencyMode, value: string): Promise<void> => {
    const body = currencyPatch(column, next, value);
    if (!body) return;
    setSaving(true);
    setError(null);
    try {
      const saved = await patchColumn(dataset.id, column.id, body);
      queryClient.setQueryData<DatasetColumn[]>(datasetKeys.columns(dataset.id), (list) =>
        list?.map((item) => (item.id === saved.id ? saved : item))
      );
      toast.success(currencySaved(saved));
    } catch (failure) {
      const fields = failure instanceof ApiError ? failure.fields : {};
      const message = fields.currency_code ?? fields.currency_column;
      if (message) setError(message);
      else toast.error(failure);
      setMode(currencyModeOf(column));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mt-3 border-t border-gray-100 pt-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
        <label htmlFor={modeId} className="flex-none text-sm font-medium text-gray-900 sm:w-20">
          Currency
        </label>
        <div className="w-full sm:w-[13.75rem] sm:flex-none">
          <Select
            id={modeId}
            value={mode}
            onChange={(value) => {
              const next = value as CurrencyMode;
              setMode(next);
              setError(null);
              if (next === 'none') void save('none', '');
            }}
            disabled={saving}
            options={CURRENCY_MODES.map((option) => ({
              ...option,
              disabled: option.value === 'column' && choices.length === 0 && mode !== 'column'
            }))}
            className="!h-10 text-sm"
          />
        </div>
        {mode === 'fixed' && (
          <div className="w-full min-w-0 sm:w-72">
            <CurrencySelect
              value={column.currency_code ?? ''}
              onChange={(code) => void save('fixed', code)}
              disabled={saving}
              placeholder="Choose the currency"
              aria-label={`Currency of ${column.column_name}`}
              className="!h-10 text-sm"
            />
          </div>
        )}
        {mode === 'column' && (
          <div className="w-full min-w-0 sm:w-72">
            <Select
              value={column.currency_column ?? ''}
              onChange={(name) => void save('column', name)}
              disabled={saving}
              placeholder="The column with each row's code"
              aria-label={`Column holding the currency of each ${column.column_name}`}
              options={choices.map((other) => ({
                value: other.column_name,
                label: other.label ? `${other.label} (${other.column_name})` : other.column_name
              }))}
              className="!h-10 text-sm"
            />
          </div>
        )}
        {saving && <Spinner className="h-4 w-4 flex-none text-gray-500" />}
      </div>
      {error ? (
        <FieldError>{error}</FieldError>
      ) : (
        <p className="mt-1.5 text-xs text-gray-500 sm:pl-[5.75rem]">
          {mode === 'column' && choices.length === 0
            ? 'This dataset has no other text column to read currency codes from.'
            : CURRENCY_MODE_HELP[mode]}
        </p>
      )}
    </div>
  );
}
