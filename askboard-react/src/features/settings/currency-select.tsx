/**
 * A currency picker with search (code, symbol or name) over the full ISO list the server offers (~155 currencies):
 * General & regional's workspace currency, the exchange rate pages, and a dataset column's currency.
 *
 * `only` limits it to some codes in their own order (the currencies that have rates); `exclude` leaves some out
 * (the base, which never has a rate of its own). While the list loads it shows a skeleton of the same height.
 */
import { ReactElement, useMemo } from 'react';
import { SearchSelect } from '../../shared/ui/search-select';
import { Skeleton } from '../../shared/ui/spinner';
import { currencyChoices } from './currencies-logic';
import { usePreferenceOptions } from './fx-api';

export default function CurrencySelect({
  id,
  value,
  onChange,
  only,
  exclude,
  disabled,
  invalid,
  placeholder = 'Choose a currency',
  className,
  ...aria
}: {
  id?: string;
  value: string;
  onChange: (code: string) => void;
  only?: string[];
  exclude?: string[];
  disabled?: boolean;
  invalid?: boolean;
  placeholder?: string;
  className?: string;
  'aria-label'?: string;
  'aria-describedby'?: string;
}): ReactElement {
  const options = usePreferenceOptions();
  const onlyKey = only?.join(',');
  const excludeKey = exclude?.join(',');
  const choices = useMemo(
    () => currencyChoices(options.data?.currencies ?? [], { only, exclude }),
    // The lists are compared by their codes: callers build them fresh on each render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [options.data, onlyKey, excludeKey]
  );

  if (options.isPending) return <Skeleton className={className ? `h-11 ${className}` : 'h-11 w-full'} />;
  return (
    <SearchSelect
      id={id}
      value={value}
      options={choices}
      onChange={onChange}
      disabled={disabled}
      invalid={invalid}
      placeholder={placeholder}
      searchPlaceholder="Search currencies..."
      noMatch="No currency matches."
      className={className}
      {...aria}
    />
  );
}
