/**
 * The calendar date filter (plan 08, 3.22 "Date popover"): a button with a calendar icon ("All dates") that opens
 * a popover with the PRESETS column at the left and a month calendar at the right; a range is two clicks on the
 * calendar and is shaded. The footer shows the choice and Reset, Cancel and Apply: nothing changes until Apply.
 *
 * The rules live in shared/utils/date-range.ts. The AI log uses it; the plan says the Audit trail uses the same
 * control, which can switch to it without changing its API (both send `from` and `to`).
 */
import clsx from 'clsx';
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, Clock } from 'lucide-react';
import { ReactElement, useState } from 'react';
import {
  ALL_DATES,
  dayKey,
  dayState,
  finished,
  IDateRange,
  monthWeeks,
  parseDay,
  pickDay,
  RANGE_PRESETS,
  rangeDays,
  rangeLabel,
  WEEKDAYS
} from '../utils/date-range';
import { Button } from './button';
import { Popover, PopoverContent, PopoverTrigger } from './overlays';

const monthFormat = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' });

interface IDateRangeFilterProps {
  value: IDateRange;
  onChange: (range: IDateRange) => void;
  className?: string;
}

export function DateRangeFilter({ value, onChange, className }: IDateRangeFilterProps): ReactElement {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<IDateRange>(value);
  const [month, setMonth] = useState(() => new Date());

  // Opening starts from the applied choice, showing the month of its last day (or this month).
  const onOpenChange = (next: boolean): void => {
    if (next) {
      setDraft(value);
      const end = rangeDays(value).end;
      setMonth((end && parseDay(end)) || new Date());
    }
    setOpen(next);
  };

  const apply = (): void => {
    onChange(finished(draft));
    setOpen(false);
  };

  const label = rangeLabel(value);
  const days = rangeDays(draft);
  const today = dayKey(new Date());
  const weeks = monthWeeks(month.getFullYear(), month.getMonth());
  const moveMonth = (step: number): void =>
    setMonth((current) => new Date(current.getFullYear(), current.getMonth() + step, 1));

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`Dates: ${label}`}
          title={`${label} (click to filter)`}
          className={clsx(
            'flex h-10 w-full items-center gap-2 rounded-md border border-gray-300 bg-white px-3 text-left text-sm text-gray-900 shadow-xs hover:bg-gray-50',
            'focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none data-[state=open]:border-blue-600 data-[state=open]:ring-3 data-[state=open]:ring-blue-600/15',
            className
          )}
        >
          <CalendarDays className="h-4 w-4 flex-none text-gray-500" aria-hidden />
          <span className="min-w-0 flex-1 truncate">{label}</span>
          <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(37.5rem,calc(100vw-2rem))] p-0">
        <div className="flex flex-col sm:flex-row">
          <div className="border-b border-gray-200 p-3 sm:w-[11rem] sm:flex-none sm:border-r sm:border-b-0">
            <p className="flex items-center gap-1.5 px-2 pb-2 text-xs font-semibold tracking-wide text-gray-500 uppercase">
              <Clock className="h-3.5 w-3.5" aria-hidden /> Presets
            </p>
            <ul aria-label="Presets" className="flex flex-wrap gap-1 sm:flex-col">
              {RANGE_PRESETS.map((preset) => (
                <li key={preset.value}>
                  <button
                    type="button"
                    aria-pressed={draft.preset === preset.value}
                    onClick={() => {
                      setDraft({ preset: preset.value });
                      const end = rangeDays({ preset: preset.value }).end;
                      if (end) setMonth(parseDay(end) ?? new Date());
                    }}
                    className={clsx(
                      'w-full rounded-md px-2 py-1.5 text-left text-sm hover:bg-gray-100',
                      draft.preset === preset.value ? 'bg-blue-50 font-semibold text-blue-700' : 'text-gray-700'
                    )}
                  >
                    {preset.label}
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <div className="min-w-0 flex-1 p-4">
            <div className="flex items-center justify-between">
              <button
                type="button"
                aria-label="Previous month"
                onClick={() => moveMonth(-1)}
                className="grid h-8 w-8 place-items-center rounded-md text-gray-700 hover:bg-gray-100"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <p className="text-sm font-semibold text-gray-900" aria-live="polite">
                {monthFormat.format(month)}
              </p>
              <button
                type="button"
                aria-label="Next month"
                onClick={() => moveMonth(1)}
                className="grid h-8 w-8 place-items-center rounded-md text-gray-700 hover:bg-gray-100"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
            <table role="grid" className="mt-2 w-full table-fixed text-center text-sm">
              <thead>
                <tr>
                  {WEEKDAYS.map((weekday) => (
                    <th key={weekday} scope="col" className="pb-1 text-xs font-medium text-gray-500">
                      {weekday}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {weeks.map((week) => (
                  <tr key={dayKey(week[0])}>
                    {week.map((date) => {
                      const key = dayKey(date);
                      const state = dayState(key, days);
                      const outside = date.getMonth() !== month.getMonth();
                      return (
                        <td key={key} className={clsx('py-0.5', state === 'inside' && 'bg-blue-50')}>
                          <button
                            type="button"
                            aria-label={key}
                            aria-pressed={state !== null}
                            onClick={() => setDraft((current) => pickDay(current, key))}
                            className={clsx(
                              'mx-auto grid h-9 w-9 place-items-center rounded-full',
                              state === 'edge'
                                ? 'bg-blue-600 font-semibold text-white'
                                : key === today
                                  ? 'bg-highlight/60 font-semibold text-highlight-ink'
                                  : outside
                                    ? 'text-gray-400 hover:bg-gray-100'
                                    : 'text-gray-800 hover:bg-gray-100'
                            )}
                          >
                            {date.getDate()}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <div className="border-t border-gray-200 px-4 pt-3 pb-3">
          <p className="text-center text-sm font-medium text-gray-800" aria-live="polite">
            {rangeLabel(finished(draft))}
          </p>
          <div className="mt-2 flex items-center justify-between gap-2">
            <Button variant="ghost" size="sm" onClick={() => setDraft(ALL_DATES)}>
              Reset
            </Button>
            <div className="flex gap-2">
              <Button variant="outline" size="sm" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button size="sm" onClick={apply}>
                Apply
              </Button>
            </div>
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}
