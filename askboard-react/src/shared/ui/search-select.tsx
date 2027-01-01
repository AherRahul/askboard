/**
 * A select with a search box, for long lists (the ~155 currencies): the same white field and chevron as Select, and
 * the list opens under it with a search field at the top. Typing filters by value, label and keywords (best match
 * first, shared/utils/option-search.ts); the arrows move through the matches, Enter picks, Esc closes.
 *
 * The closed field is a button with role="combobox" and the field's id, and each row a role="option" whose name is
 * the option's label, so tests and screen readers find them as they find Select's.
 */
import clsx from 'clsx';
import { Check, ChevronDown, Search } from 'lucide-react';
import { KeyboardEvent, ReactElement, useEffect, useId, useMemo, useState } from 'react';
import { ISearchOption, searchOptions } from '../utils/option-search';
import { Popover, PopoverContent, PopoverTrigger } from './overlays';

export type { ISearchOption };

interface ISearchSelectProps {
  id?: string;
  value: string;
  options: ISearchOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  /** Shown while nothing is picked. */
  placeholder?: string;
  /** The search field's placeholder ("Search currencies..."). */
  searchPlaceholder?: string;
  /** The line when nothing matches. */
  noMatch?: string;
  invalid?: boolean;
  /** The open list's name for screen readers, when it differs from the field's (default: the field's aria-label). */
  listLabel?: string;
  'aria-label'?: string;
  'aria-describedby'?: string;
  className?: string;
}

export function SearchSelect({
  id,
  value,
  options,
  onChange,
  disabled = false,
  placeholder = 'Choose...',
  searchPlaceholder = 'Search...',
  noMatch = 'Nothing matches.',
  invalid = false,
  listLabel,
  className,
  ...aria
}: ISearchSelectProps): ReactElement {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [highlight, setHighlight] = useState(0);
  const listId = useId();
  const matches = useMemo(() => searchOptions(options, query), [options, query]);
  const selected = options.find((option) => option.value === value);

  // Each opening starts a fresh search on the picked row.
  useEffect(() => {
    if (!open) return;
    setQuery('');
    setHighlight(
      Math.max(
        0,
        options.findIndex((option) => option.value === value)
      )
    );
    // Only on opening: the options and value don't change while the list is open.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  // Keep the highlighted row in sight as the arrows move it (jsdom has no scrollIntoView).
  useEffect(() => {
    if (!open) return;
    const frame = window.requestAnimationFrame(() =>
      document.getElementById(`${listId}-${highlight}`)?.scrollIntoView?.({ block: 'nearest' })
    );
    return () => window.cancelAnimationFrame(frame);
  }, [open, highlight, listId]);

  const choose = (option: ISearchOption | undefined): void => {
    if (!option || option.disabled) return;
    onChange(option.value);
    setOpen(false);
  };

  const onKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    const last = matches.length - 1;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setHighlight((current) => Math.min(current + 1, last));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setHighlight((current) => Math.max(current - 1, 0));
    } else if (event.key === 'Home' && !query) {
      event.preventDefault();
      setHighlight(0);
    } else if (event.key === 'End' && !query) {
      event.preventDefault();
      setHighlight(Math.max(last, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      choose(matches[highlight]);
    }
  };

  return (
    <Popover open={open} onOpenChange={(next) => !disabled && setOpen(next)}>
      <PopoverTrigger asChild>
        <button
          id={id}
          type="button"
          role="combobox"
          aria-expanded={open}
          aria-haspopup="listbox"
          aria-controls={listId}
          aria-label={aria['aria-label']}
          aria-describedby={aria['aria-describedby']}
          aria-invalid={invalid || undefined}
          disabled={disabled}
          className={clsx(
            'flex h-11 w-full items-center justify-between gap-2 rounded-md border bg-white px-3 text-left text-[0.9375rem] shadow-xs',
            'focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none disabled:cursor-not-allowed disabled:bg-gray-50 disabled:text-gray-500',
            invalid ? 'border-red-500' : 'border-gray-300',
            selected || value ? 'text-gray-900' : 'text-gray-500',
            className
          )}
        >
          <span className="min-w-0 truncate">{selected?.label ?? (value || placeholder)}</span>
          <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
        </button>
      </PopoverTrigger>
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
            placeholder={searchPlaceholder}
            aria-label={searchPlaceholder.replace(/\.+$/, '')}
            aria-controls={listId}
            aria-activedescendant={matches.length ? `${listId}-${highlight}` : undefined}
            className="h-9 w-full !pl-8 text-sm"
          />
        </div>
        <ul
          id={listId}
          role="listbox"
          aria-label={listLabel ?? aria['aria-label']}
          className="mt-1.5 max-h-64 overflow-y-auto"
        >
          {matches.length === 0 ? (
            <li className="px-2.5 py-2 text-sm text-gray-500">{noMatch}</li>
          ) : (
            matches.map((option, index) => {
              const isSelected = option.value === value;
              return (
                <li
                  key={option.value}
                  id={`${listId}-${index}`}
                  role="option"
                  aria-selected={isSelected}
                  aria-disabled={option.disabled || undefined}
                  onMouseEnter={() => setHighlight(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(option)}
                  className={clsx(
                    'flex items-center gap-2 rounded-sm px-2.5 py-2 text-sm',
                    option.disabled ? 'cursor-not-allowed text-gray-400' : 'cursor-pointer text-gray-800',
                    index === highlight && !option.disabled && 'bg-gray-100',
                    isSelected && 'font-semibold'
                  )}
                >
                  <span className="grid w-4 flex-none place-items-center">
                    {isSelected && <Check className="h-4 w-4 text-blue-600" aria-hidden />}
                  </span>
                  <span className="min-w-0 flex-1 truncate">{option.label}</span>
                  {option.hint && <span className="flex-none text-xs font-normal text-gray-500">{option.hint}</span>}
                </li>
              );
            })
          )}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
