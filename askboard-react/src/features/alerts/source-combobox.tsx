/**
 * The dialog's Dataset, Chart and Board pickers (plan 10, 3.5.1 rows 4 and 5, 3.5.5): a white field with up-down
 * chevrons that reads "Optional" (or "Choose a board") until something is picked, then shows its name and an "x"
 * that clears it. The list loads only when the picker opens, and asks the server again as the person types.
 */
import clsx from 'clsx';
import { Check, ChevronsUpDown, Search, X } from 'lucide-react';
import { KeyboardEvent, ReactElement, useEffect, useId, useState } from 'react';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { useDebounced } from '../../shared/utils/use-debounced';
import { PickKind, usePickItems } from './alerts-api';
import type { IPickItem } from './alerts-types';
import type { IPicked } from './alert-form-logic';

const NOUNS: Record<PickKind, string> = { dataset: 'datasets', chart: 'charts', dashboard: 'boards' };

export default function SourceCombobox({
  id,
  kind,
  value,
  onChange,
  placeholder = 'Optional',
  disabled = false,
  label
}: {
  id: string;
  kind: PickKind;
  value: IPicked | null;
  onChange: (item: IPickItem | null) => void;
  placeholder?: string;
  disabled?: boolean;
  /** The field's name for screen readers ("Dataset", "Chart", "Board"). */
  label: string;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [highlight, setHighlight] = useState(0);
  const settled = useDebounced(query, 250);
  const items = usePickItems(kind, settled, open);
  const list = items.data ?? [];
  const listId = useId();

  // A fresh search each time the picker opens.
  useEffect(() => {
    if (open) {
      setQuery('');
      setHighlight(0);
    }
  }, [open]);

  const choose = (item: IPickItem): void => {
    onChange(item);
    setOpen(false);
  };

  const onKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setHighlight((current) => Math.min(current + 1, list.length - 1));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setHighlight((current) => Math.max(current - 1, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const item = list[highlight];
      if (item) choose(item);
    }
  };

  return (
    <Popover open={open} onOpenChange={(next) => !disabled && setOpen(next)}>
      <div className="relative">
        <PopoverTrigger asChild>
          <button
            id={id}
            type="button"
            role="combobox"
            aria-expanded={open}
            aria-controls={listId}
            aria-label={value ? `${label}: ${value.name}` : label}
            disabled={disabled}
            className={clsx(
              'flex h-11 w-full items-center rounded-md border border-gray-300 bg-white pr-16 pl-3 text-left text-[0.9375rem] shadow-xs',
              'focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none disabled:cursor-not-allowed disabled:bg-gray-50',
              value ? 'text-gray-900' : 'text-gray-500'
            )}
          >
            <span className="truncate">{value ? value.name : placeholder}</span>
          </button>
        </PopoverTrigger>
        <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-gray-500">
          <ChevronsUpDown className="h-4 w-4" aria-hidden />
        </span>
        {value && !disabled && (
          <button
            type="button"
            aria-label={`Clear ${label.toLowerCase()}`}
            onClick={() => onChange(null)}
            className="absolute top-1/2 right-8 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-gray-600 hover:bg-gray-100 hover:text-gray-900"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        )}
      </div>
      <PopoverContent align="start" className="w-[var(--radix-popover-trigger-width)] min-w-[16rem] p-1.5">
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            autoFocus
            type="search"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setHighlight(0);
            }}
            onKeyDown={onKey}
            placeholder={`Search ${NOUNS[kind]}...`}
            aria-label={`Search ${NOUNS[kind]}`}
            aria-controls={listId}
            className="h-9 w-full !pl-8 text-sm"
          />
        </div>
        <ul id={listId} role="listbox" aria-label={label} className="mt-1.5 max-h-60 overflow-y-auto">
          {items.isPending || (items.isFetching && list.length === 0) ? (
            <li className="flex items-center gap-2 px-2.5 py-2 text-sm text-gray-500">
              <Spinner className="h-4 w-4" /> Loading...
            </li>
          ) : items.isError ? (
            <li className="px-2.5 py-2 text-sm text-red-600">{items.error.message}</li>
          ) : list.length === 0 ? (
            <li className="px-2.5 py-2 text-sm text-gray-500">No {NOUNS[kind]} match.</li>
          ) : (
            list.map((item, index) => {
              const selected = value?.id === item.id;
              return (
                <li
                  key={item.id}
                  role="option"
                  aria-selected={selected}
                  onMouseEnter={() => setHighlight(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(item)}
                  className={clsx(
                    'flex cursor-pointer items-center gap-2 rounded-sm px-2.5 py-2 text-sm text-gray-800',
                    index === highlight && 'bg-gray-100',
                    selected && 'font-semibold'
                  )}
                >
                  <span className="grid w-4 flex-none place-items-center">
                    {selected && <Check className="h-4 w-4 text-blue-600" aria-hidden />}
                  </span>
                  <span className="min-w-0 truncate">{item.name}</span>
                </li>
              );
            })
          )}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
