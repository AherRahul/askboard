/**
 * The chart editor's "Show amounts in" (currencies and exchange rates): the shared searchable select
 * (shared/ui/search-select.tsx) over every currency, with an empty choice first ("Workspace currency (INR)") so a
 * chart can go back to the workspace currency. A saved code the list doesn't have still shows by its own name.
 */
import { ReactElement, useMemo } from 'react';
import { SearchSelect, type ISearchOption } from '../../shared/ui/search-select';
import { findCurrency, type ICurrencyOption } from './currency-options';

export interface ICurrencyPickerProps {
  id?: string;
  /** the chosen code; '' is the empty choice */
  value: string;
  onChange: (code: string) => void;
  options: ICurrencyOption[];
  /** the empty choice's text ("Workspace currency (INR)") */
  emptyLabel: string;
  /** the field's name for screen readers */
  label: string;
  disabled?: boolean;
}

export function CurrencyPicker({
  id,
  value,
  onChange,
  options,
  emptyLabel,
  label,
  disabled = false
}: ICurrencyPickerProps): ReactElement {
  const choices = useMemo<ISearchOption[]>(() => {
    const list =
      value && !options.some((option) => option.code === value) ? [...options, findCurrency(options, value)] : options;
    return [
      { value: '', label: emptyLabel },
      // The name and symbol find a currency without being shown twice ("rupee", "€").
      ...list.map((option) => ({
        value: option.code,
        label: option.label,
        keywords: `${option.name} ${option.symbol}`
      }))
    ];
  }, [options, value, emptyLabel]);
  const chosen = choices.find((choice) => choice.value === value);

  return (
    <SearchSelect
      id={id}
      value={value}
      options={choices}
      onChange={onChange}
      disabled={disabled}
      placeholder={emptyLabel}
      searchPlaceholder="Search currencies..."
      noMatch="No currencies match."
      aria-label={`${label}: ${chosen ? chosen.label : emptyLabel}`}
      listLabel={label}
    />
  );
}
