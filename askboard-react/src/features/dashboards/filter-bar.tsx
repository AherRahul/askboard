/**
 * The filter bar and its popovers (plan 05, 3.23 to 3.26).
 *
 * Bar: "FILTERS" with a count badge, one chip per visible filter ("Category All"), the cross-filter chips
 * ("Payment method = UPI · from Orders by payment method ×"), "Clear all", and in the editor "Preview: not
 * saved". On a phone the chips move into a bottom sheet behind one "Filters" button.
 *
 * Popovers: multi-select (counts, search, "Select all (N)", "Clear", "Show all", "Apply"), single select
 * (applies on click), search (type-ahead chips), date range (presets, From / To, calendar, open-ended) and
 * number range (Min / Max). Options come from the server with row counts under the other filters.
 */
import clsx from 'clsx';
import { Calendar, ChevronDown, ChevronLeft, ChevronRight, ListFilter, Lock, SlidersHorizontal, X } from 'lucide-react';
import { CSSProperties, ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { useDebounced } from '../../shared/utils/use-debounced';
import type { DashboardFilter, FilterOptions, FilterOptionsIn } from './dashboards-api';
import {
  activeCount,
  crossChipText,
  DATE_PRESETS,
  dmy,
  ICrossFilter,
  IDateValue,
  INumberValue,
  isEmptyValue,
  isoFromDmy,
  shownValue,
  valueSummary
} from './dashboards-logic';

export type OptionsFetcher = (key: string, body: FilterOptionsIn, signal?: AbortSignal) => Promise<FilterOptions>;

export interface IFilterBarProps {
  filters: DashboardFilter[];
  picked: Record<string, unknown>;
  cross: ICrossFilter[];
  tileTitle: (key: string) => string;
  onPick: (key: string, value: unknown) => void;
  onRemoveCross: (index: number) => void;
  onClearAll: () => void;
  fetchOptions: OptionsFetcher;
  tz: string;
  locale?: string;
  editing?: boolean;
  /** the theme's CSS variables, for the phone sheet (it draws outside the page) */
  themeVars?: CSSProperties;
  /** phone layout: one "Filters" button and a bottom sheet */
  compact?: boolean;
}

const CHIP =
  'inline-flex h-8 max-w-[18rem] items-center gap-1.5 rounded-full border px-3 text-[0.8125rem] transition-colors';

// ── Option lists ────────────────────────────────────────────────────────────────────────────────

function useOptions(
  open: boolean,
  filter: DashboardFilter,
  fetchOptions: OptionsFetcher,
  others: Record<string, unknown>,
  cross: ICrossFilter[],
  tz: string,
  q: string,
  showAll: boolean
): { data: FilterOptions | null; loading: boolean; error: string | null } {
  const [state, setState] = useState<{ data: FilterOptions | null; loading: boolean; error: string | null }>({
    data: null,
    loading: false,
    error: null
  });
  const othersKey = JSON.stringify(others);
  const crossKey = JSON.stringify(cross);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setState((current) => ({ ...current, loading: true, error: null }));
    fetchOptions(
      filter.key,
      {
        q,
        values: JSON.parse(othersKey) as Record<string, unknown>,
        cross_filters: JSON.parse(crossKey) as Record<string, unknown>[],
        limit: 100,
        show_all: showAll,
        tz
      },
      controller.signal
    )
      .then((data) => setState({ data, loading: false, error: null }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          data: null,
          loading: false,
          error: error instanceof Error ? error.message : 'Couldn\u2019t load the values.'
        });
      });
    return () => controller.abort();
  }, [open, filter.key, fetchOptions, othersKey, crossKey, tz, q, showAll]);
  return state;
}

function PopoverHead({ filter }: { filter: DashboardFilter }): ReactElement {
  const count = filter.resolved_targets?.length ?? 0;
  return (
    <div className="flex items-baseline justify-between gap-3 px-3.5 pt-3">
      <p className="truncate text-sm font-bold text-gray-900">{filter.name}</p>
      <p className="flex-none text-xs text-gray-500">
        Affects {count} chart{count === 1 ? '' : 's'}
      </p>
    </div>
  );
}

interface IPopoverProps {
  filter: DashboardFilter;
  value: unknown;
  others: Record<string, unknown>;
  cross: ICrossFilter[];
  fetchOptions: OptionsFetcher;
  tz: string;
  locale?: string;
  onApply: (value: unknown) => void;
}

/** Multi-select and single select (3.24). */
function ListPopover({ filter, value, others, cross, fetchOptions, tz, locale, onApply }: IPopoverProps): ReactElement {
  const single = filter.kind === 'single_value';
  const start = useMemo(() => (isEmptyValue(value) ? [] : Array.isArray(value) ? value : [value]), [value]);
  const [chosen, setChosen] = useState<unknown[]>(start);
  const [search, setSearch] = useState('');
  const [showAll, setShowAll] = useState(false);
  const q = useDebounced(search.trim(), 250);
  const options = useOptions(true, filter, fetchOptions, others, cross, tz, q, showAll);
  const list = options.data?.options ?? [];
  const has = (item: unknown): boolean => chosen.some((v) => String(v) === String(item));
  const changed = JSON.stringify([...chosen].map(String).sort()) !== JSON.stringify([...start].map(String).sort());

  return (
    <div className="flex w-[18rem] flex-col">
      <PopoverHead filter={filter} />
      {filter.searchable && (
        <div className="px-3.5 pt-2.5">
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={`Search ${filter.column}...`}
            aria-label={`Search ${filter.column}`}
            className="h-8 w-full text-sm"
          />
        </div>
      )}
      {!single && (
        <div className="flex items-center justify-between px-3.5 pt-2 text-xs">
          <button
            type="button"
            className="font-semibold text-blue-600 hover:underline disabled:text-gray-400"
            disabled={list.length === 0}
            onClick={() => setChosen(list.map((option) => option.value))}
          >
            Select all ({list.length.toLocaleString(locale)})
          </button>
          <button type="button" className="font-semibold text-gray-600 hover:underline" onClick={() => setChosen([])}>
            Clear
          </button>
        </div>
      )}
      <div
        className="mt-2 max-h-[15rem] min-h-[4rem] overflow-y-auto border-y border-gray-100 py-1"
        role="listbox"
        aria-multiselectable={!single}
      >
        {options.loading && list.length === 0 ? (
          <div className="grid h-16 place-items-center">
            <Spinner className="h-4 w-4 text-gray-400" />
          </div>
        ) : options.error ? (
          <p className="px-3.5 py-3 text-xs text-red-600">{options.error}</p>
        ) : list.length === 0 ? (
          <p className="px-3.5 py-3 text-xs text-gray-500">{q ? `No values match "${q}".` : 'No values.'}</p>
        ) : (
          list.map((option) => {
            const label = option.value === null ? '(empty)' : String(option.value);
            const on = has(option.value);
            return (
              <label
                key={label}
                className="flex cursor-pointer items-center gap-2.5 px-3.5 py-1.5 text-sm hover:bg-gray-50"
                role="option"
                aria-selected={on}
              >
                <input
                  type={single ? 'radio' : 'checkbox'}
                  name={`filter-${filter.key}`}
                  checked={on}
                  onChange={() => {
                    if (single) {
                      onApply(on ? null : option.value);
                      return;
                    }
                    setChosen((current) =>
                      on ? current.filter((v) => String(v) !== String(option.value)) : [...current, option.value]
                    );
                  }}
                  className="h-4 w-4 flex-none accent-blue-600"
                />
                <span className="min-w-0 flex-1 truncate">{label}</span>
                <span className="flex-none text-xs text-gray-500 tabular-nums">
                  {option.count.toLocaleString(locale)}
                </span>
              </label>
            );
          })
        )}
      </div>
      <div className="flex items-center justify-between px-3.5 py-2.5">
        <button
          type="button"
          className="text-xs font-semibold text-gray-600 hover:underline disabled:text-gray-400"
          aria-pressed={showAll}
          onClick={() => setShowAll((current) => !current)}
        >
          {showAll ? 'Only values with rows' : 'Show all'}
        </button>
        {!single && (
          <Button size="sm" disabled={!changed} onClick={() => onApply(chosen.length ? chosen : null)}>
            Apply
          </Button>
        )}
      </div>
    </div>
  );
}

/** Search filter (3.26): type-ahead over the top 20 values; chosen values build a chip list. */
function SearchPopover({ filter, value, others, cross, fetchOptions, tz, onApply }: IPopoverProps): ReactElement {
  const [chosen, setChosen] = useState<unknown[]>(isEmptyValue(value) ? [] : Array.isArray(value) ? value : [value]);
  const [search, setSearch] = useState('');
  const q = useDebounced(search.trim(), 250);
  const options = useOptions(q.length > 0, filter, fetchOptions, others, cross, tz, q, false);
  const suggestions = (options.data?.options ?? [])
    .slice(0, 20)
    .filter((option) => !chosen.some((v) => String(v) === String(option.value)));
  return (
    <div className="flex w-[18rem] flex-col">
      <PopoverHead filter={filter} />
      <div className="flex flex-wrap gap-1.5 px-3.5 pt-2.5">
        {chosen.map((item) => (
          <span
            key={String(item)}
            className="inline-flex items-center gap-1 rounded-full bg-gray-100 py-0.5 pr-1 pl-2.5 text-xs"
          >
            {String(item)}
            <button
              type="button"
              aria-label={`Remove ${String(item)}`}
              className="grid h-4 w-4 place-items-center rounded-full hover:bg-gray-200"
              onClick={() => setChosen((current) => current.filter((v) => v !== item))}
            >
              <X className="h-3 w-3" aria-hidden />
            </button>
          </span>
        ))}
      </div>
      <div className="px-3.5 pt-2">
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder={`Search ${filter.column}...`}
          aria-label={`Search ${filter.column}`}
          className="h-8 w-full text-sm"
          autoFocus
        />
      </div>
      <div className="mt-1 max-h-[12rem] overflow-y-auto py-1">
        {suggestions.map((option) => (
          <button
            key={String(option.value)}
            type="button"
            className="flex w-full items-center justify-between px-3.5 py-1.5 text-left text-sm hover:bg-gray-50"
            onClick={() => {
              setChosen((current) => [...current, option.value]);
              setSearch('');
            }}
          >
            <span className="truncate">{String(option.value)}</span>
            <span className="text-xs text-gray-500">{option.count}</span>
          </button>
        ))}
      </div>
      <div className="flex justify-end border-t border-gray-100 px-3.5 py-2.5">
        <Button size="sm" onClick={() => onApply(chosen.length ? chosen : null)}>
          Apply
        </Button>
      </div>
    </div>
  );
}

// ── Date range (3.25) ───────────────────────────────────────────────────────────────────────────

const WEEKDAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];

function isoOf(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

function MonthCalendar({
  from,
  to,
  onPick
}: {
  from?: string;
  to?: string;
  onPick: (iso: string) => void;
}): ReactElement {
  const today = isoOf(new Date());
  const [month, setMonth] = useState(() => {
    const base = new Date(`${(from ?? to ?? today).slice(0, 10)}T00:00:00`);
    return new Date(base.getFullYear(), base.getMonth(), 1);
  });
  const first = (month.getDay() + 6) % 7; // Monday first
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const cells: (string | null)[] = [
    ...Array<null>(first).fill(null),
    ...Array.from({ length: days }, (_, index) => isoOf(new Date(month.getFullYear(), month.getMonth(), index + 1)))
  ];
  const label = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(month);
  return (
    <div className="w-[15rem]">
      <div className="flex items-center justify-between">
        <button
          type="button"
          aria-label="Previous month"
          className="grid h-7 w-7 place-items-center rounded hover:bg-gray-100"
          onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}
        >
          <ChevronLeft className="h-4 w-4" aria-hidden />
        </button>
        <p className="text-sm font-semibold text-gray-900">{label}</p>
        <button
          type="button"
          aria-label="Next month"
          className="grid h-7 w-7 place-items-center rounded hover:bg-gray-100"
          onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}
        >
          <ChevronRight className="h-4 w-4" aria-hidden />
        </button>
      </div>
      <div className="mt-1 grid grid-cols-7 text-center text-[0.6875rem] text-gray-500">
        {WEEKDAYS.map((day) => (
          <span key={day} className="py-1">
            {day}
          </span>
        ))}
        {cells.map((iso, index) => {
          if (!iso) return <span key={`gap-${index}`} />;
          const inRange = from && to && iso >= from && iso <= to;
          const edge = iso === from || iso === to;
          return (
            <button
              key={iso}
              type="button"
              onClick={() => onPick(iso)}
              className={clsx(
                'm-0.5 grid h-7 place-items-center rounded text-xs',
                edge
                  ? 'bg-blue-600 font-semibold text-white'
                  : inRange
                    ? 'bg-blue-50 text-blue-800'
                    : 'text-gray-800 hover:bg-gray-100',
                iso === today && !edge && 'ring-1 ring-blue-600'
              )}
              aria-label={dmy(iso)}
            >
              {Number(iso.slice(8))}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function DatePopover({ filter, value, onApply }: IPopoverProps): ReactElement {
  const start = (typeof value === 'string' ? { preset: value } : ((value ?? {}) as IDateValue)) satisfies IDateValue;
  const [choice, setChoice] = useState<IDateValue>(
    start.preset || start.from || start.to ? start : { preset: 'all_time' }
  );
  const [fromText, setFromText] = useState(dmy(start.from));
  const [toText, setToText] = useState(dmy(start.to));
  const fromIso = fromText ? isoFromDmy(fromText) : null;
  const toIso = toText ? isoFromDmy(toText) : null;
  const badDates = (fromText && !fromIso) || (toText && !toIso) || (fromIso && toIso && fromIso > toIso);

  const setRange = (from: string, to: string): void => {
    setFromText(from ? dmy(from) : '');
    setToText(to ? dmy(to) : '');
    setChoice({ from: from || undefined, to: to || undefined });
  };

  return (
    <div className="flex w-[34rem] max-w-[calc(100vw-2rem)] flex-col">
      <PopoverHead filter={filter} />
      <div className="flex gap-3 px-3.5 pt-3">
        <div className="max-h-[17rem] w-[9.5rem] flex-none overflow-y-auto border-r border-gray-100 pr-2">
          {DATE_PRESETS.map((preset) => (
            <button
              key={preset.value}
              type="button"
              onClick={() => {
                setChoice({ preset: preset.value });
                setFromText('');
                setToText('');
              }}
              className={clsx(
                'block w-full rounded px-2 py-1 text-left text-[0.8125rem]',
                choice.preset === preset.value
                  ? 'bg-blue-50 font-semibold text-blue-700'
                  : 'text-gray-700 hover:bg-gray-50'
              )}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex gap-2">
            {(
              [
                ['From', fromText, setFromText],
                ['To', toText, setToText]
              ] as const
            ).map(([label, text, setText]) => (
              <label key={label} className="min-w-0 flex-1 text-xs font-semibold text-gray-700">
                {label}
                <input
                  value={text}
                  placeholder="dd-mm-yyyy"
                  onChange={(event) => {
                    setText(event.target.value);
                    const other = label === 'From' ? toText : fromText;
                    const iso = isoFromDmy(event.target.value);
                    const otherIso = other ? isoFromDmy(other) : null;
                    setChoice({
                      from: (label === 'From' ? iso : otherIso) ?? undefined,
                      to: (label === 'To' ? iso : otherIso) ?? undefined
                    });
                  }}
                  className="mt-1 h-8 w-full text-sm font-normal"
                />
              </label>
            ))}
          </div>
          <div className="mt-3">
            <MonthCalendar
              from={choice.from}
              to={choice.to}
              onPick={(iso) => {
                if (!choice.from || choice.to || iso < choice.from) setRange(iso, '');
                else setRange(choice.from, iso);
              }}
            />
          </div>
          <p className="mt-2 text-xs text-gray-500">Leave one side empty for an open-ended range.</p>
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between border-t border-gray-100 px-3.5 py-2.5">
        <p className="truncate text-xs text-gray-600">
          {valueSummary('date_range', choice) === 'All' ? 'All time' : valueSummary('date_range', choice)}
        </p>
        <Button
          size="sm"
          disabled={!!badDates}
          onClick={() =>
            onApply(
              choice.preset
                ? choice.preset === 'all_time'
                  ? null
                  : { preset: choice.preset }
                : isEmptyValue(choice)
                  ? null
                  : choice
            )
          }
        >
          Apply
        </Button>
      </div>
    </div>
  );
}

function NumberPopover({ filter, value, onApply }: IPopoverProps): ReactElement {
  const start = (value ?? {}) as INumberValue;
  const [min, setMin] = useState(start.min === undefined ? '' : String(start.min));
  const [max, setMax] = useState(start.max === undefined ? '' : String(start.max));
  const minN = min.trim() === '' ? undefined : Number(min);
  const maxN = max.trim() === '' ? undefined : Number(max);
  const bad =
    (minN !== undefined && Number.isNaN(minN)) ||
    (maxN !== undefined && Number.isNaN(maxN)) ||
    (minN !== undefined && maxN !== undefined && minN > maxN);
  return (
    <div className="flex w-[17rem] flex-col">
      <PopoverHead filter={filter} />
      <div className="flex gap-2 px-3.5 pt-3">
        {(
          [
            ['Min', min, setMin],
            ['Max', max, setMax]
          ] as const
        ).map(([label, text, setText]) => (
          <label key={label} className="min-w-0 flex-1 text-xs font-semibold text-gray-700">
            {label}
            <input
              type="number"
              value={text}
              onChange={(event) => setText(event.target.value)}
              className="mt-1 h-8 w-full text-sm font-normal"
            />
          </label>
        ))}
      </div>
      <p className="px-3.5 pt-2 text-xs text-gray-500">Leave one side empty for an open-ended range.</p>
      <div className="mt-2 flex justify-end border-t border-gray-100 px-3.5 py-2.5">
        <Button
          size="sm"
          disabled={bad}
          onClick={() => {
            const next: INumberValue = {};
            if (minN !== undefined) next.min = minN;
            if (maxN !== undefined) next.max = maxN;
            onApply(isEmptyValue(next) ? null : next);
          }}
        >
          Apply
        </Button>
      </div>
    </div>
  );
}

// ── Chips ───────────────────────────────────────────────────────────────────────────────────────

function FilterChip({
  filter,
  value,
  props
}: {
  filter: DashboardFilter;
  value: unknown;
  props: IFilterBarProps;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const locked = filter.locked || !filter.editable;
  const summary = valueSummary(filter.kind, value, props.locale);
  const isDate = filter.kind === 'date_range';
  const Icon = isDate ? Calendar : ListFilter;
  const set = !isEmptyValue(value);
  const chip = (
    <>
      {locked ? (
        <Lock className="h-3.5 w-3.5 flex-none" aria-hidden />
      ) : (
        <Icon className="h-3.5 w-3.5 flex-none" aria-hidden />
      )}
      <span className="truncate">{filter.name}</span>
      <strong className="truncate font-bold">{summary}</strong>
      {!locked && <ChevronDown className="h-3.5 w-3.5 flex-none" aria-hidden />}
    </>
  );
  const chipClass = clsx(
    CHIP,
    set
      ? 'border-[var(--dash-accent)] bg-[var(--dash-accent-soft)] text-[var(--dash-accent-ink)]'
      : 'border-gray-200 bg-white text-gray-700 hover:border-gray-300'
  );
  if (locked)
    return (
      <span className={chipClass} title="Viewers see this value but can't change it.">
        {chip}
      </span>
    );

  const others: Record<string, unknown> = {};
  for (const f of props.filters) if (f.key !== filter.key) others[f.key] = shownValue(f, props.picked);
  const popoverProps: IPopoverProps = {
    filter,
    value,
    others,
    cross: props.cross,
    fetchOptions: props.fetchOptions,
    tz: props.tz,
    locale: props.locale,
    onApply: (next) => {
      props.onPick(filter.key, next);
      setOpen(false);
    }
  };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" className={chipClass} aria-label={`${filter.name}: ${summary}`}>
          {chip}
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="p-0">
        {open &&
          (filter.kind === 'date_range' ? (
            <DatePopover {...popoverProps} />
          ) : filter.kind === 'numeric_range' ? (
            <NumberPopover {...popoverProps} />
          ) : filter.kind === 'search' ? (
            <SearchPopover {...popoverProps} />
          ) : (
            <ListPopover {...popoverProps} />
          ))}
      </PopoverContent>
    </Popover>
  );
}

function Chips(props: IFilterBarProps): ReactNode[] {
  const shown = props.filters.filter((f) => !f.hidden);
  return [
    ...shown.map((filter) => (
      <FilterChip key={filter.key} filter={filter} value={shownValue(filter, props.picked)} props={props} />
    )),
    ...props.cross.map((cross, index) => (
      <span
        key={`cross-${cross.source_key}-${index}`}
        className={clsx(CHIP, 'border-[var(--dash-accent)] bg-white text-[var(--dash-accent-ink)]')}
      >
        <span className="truncate">{crossChipText(cross, props.tileTitle(cross.source_key))}</span>
        <button
          type="button"
          aria-label="Remove this cross-filter"
          className="grid h-5 w-5 flex-none place-items-center rounded-full hover:bg-black/5"
          onClick={() => props.onRemoveCross(index)}
        >
          <X className="h-3.5 w-3.5" aria-hidden />
        </button>
      </span>
    ))
  ];
}

export function FilterBar(props: IFilterBarProps): ReactElement | null {
  const [sheet, setSheet] = useState(false);
  const shown = props.filters.filter((f) => !f.hidden);
  const count = activeCount(props.filters, props.picked, props.cross.length);
  const anything = count > 0 || Object.keys(props.picked).length > 0;
  if (shown.length === 0 && props.cross.length === 0) return null;

  const label = (
    <span className="inline-flex flex-none items-center gap-1.5 text-[0.6875rem] font-bold tracking-[0.08em] text-[var(--dash-muted)] uppercase">
      <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden />
      Filters
      {count > 0 && (
        <span className="grid h-4 min-w-4 place-items-center rounded-full bg-[var(--dash-accent)] px-1 text-[0.625rem] text-white">
          {count}
        </span>
      )}
    </span>
  );
  const clear = anything && (
    <button
      type="button"
      onClick={props.onClearAll}
      className="flex-none text-xs font-semibold text-[var(--dash-accent)] hover:underline"
    >
      Clear all
    </button>
  );

  if (props.compact) {
    return (
      <div className="flex items-center justify-between gap-2">
        <Button variant="outline" size="sm" onClick={() => setSheet(true)}>
          <SlidersHorizontal className="h-4 w-4" aria-hidden />
          Filters
          {count > 0 && (
            <span className="rounded-full bg-[var(--dash-accent)] px-1.5 text-[0.625rem] text-white">{count}</span>
          )}
        </Button>
        {clear}
        <Dialog open={sheet} onOpenChange={setSheet}>
          <DialogContent title="Filters" width="max-w-[32rem]">
            <div className="flex flex-col items-start gap-2 px-5 pb-5" style={props.themeVars}>
              {Chips(props)}
            </div>
          </DialogContent>
        </Dialog>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filters">
      {label}
      {Chips(props)}
      <span className="flex-1" />
      {props.editing && <span className="text-xs text-[var(--dash-muted)] italic">Preview: not saved</span>}
      {clear}
    </div>
  );
}

export function FilterNotice({ children }: { children: ReactNode }): ReactElement {
  return <p className="text-xs text-[var(--dash-muted)]">{children}</p>;
}
