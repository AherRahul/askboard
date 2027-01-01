/**
 * The schedule picker (plan 10, 3.5.4): Repeats, Timezone, Time, the controls of the chosen Repeats option, and a
 * preview box that reads the schedule back ("Every day at 09:00 (Asia/Calcutta)") with its next three runs.
 *
 * Shared by the alert and digest dialogs and the automation schedule dialog. The value is `{cron, timezone}`; the
 * server checks it as it changes (`POST /schedules/preview`, 300 ms after the last change) and the picker reports
 * whether it can be saved through `onValidity`.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { CalendarClock } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';

import { api, unwrap } from '../../shared/api/client';
import { Select } from '../../shared/ui/controls';
import { FieldLabel, TextInput } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { useDebounced } from '../../shared/utils/use-debounced';
import {
  CUSTOM_PLACEHOLDER,
  cronToForm,
  DEFAULT_CRON,
  formToCron,
  hasTime,
  IScheduleForm,
  IScheduleValue,
  INTERVALS,
  MINUTES,
  MONTH_DAYS,
  nextLine,
  Repeat,
  REPEAT_OPTIONS,
  timeZones,
  WEEK_DAYS,
  zoneLabel
} from './schedule-logic';

export type { IScheduleValue } from './schedule-logic';

interface ISchedulePickerProps {
  value: IScheduleValue;
  onChange: (next: IScheduleValue) => void;
  /** Prefixes the control ids, so two pickers can share a page. */
  idPrefix?: string;
  disabled?: boolean;
  /** False while the server can't read the schedule (or Custom is empty), so the dialog can hold its Save. */
  onValidity?: (valid: boolean) => void;
}

const EMPTY_CUSTOM = 'Type a cron expression or a phrase to see when it runs.';

export default function SchedulePicker({
  value,
  onChange,
  idPrefix = 'schedule',
  disabled = false,
  onValidity
}: ISchedulePickerProps): ReactElement {
  // The controls keep their own fields, so switching Repeats away and back doesn't lose them; a new cron from the
  // parent (another alert opened in the same dialog) opens on the option that writes it.
  const [form, setForm] = useState<IScheduleForm>(() => cronToForm(value.cron || DEFAULT_CRON));
  const [seenCron, setSeenCron] = useState(value.cron);
  if (value.cron !== seenCron) {
    setSeenCron(value.cron);
    if (value.cron !== formToCron(form)) setForm(cronToForm(value.cron));
  }

  const zones = useMemo(
    () => timeZones([value.timezone]).map((zone) => ({ value: zone, label: zoneLabel(zone) })),
    [value.timezone]
  );

  const update = (patch: Partial<IScheduleForm>): void => {
    const next = { ...form, ...patch };
    setForm(next);
    onChange({ cron: formToCron(next), timezone: value.timezone });
  };

  const toggleDay = (day: number): void => {
    const on = form.days.includes(day);
    if (on && form.days.length === 1) return; // a weekly schedule runs on one day at least
    update({ days: on ? form.days.filter((d) => d !== day) : [...form.days, day] });
  };

  // ── Preview ──
  const cron = value.cron.trim();
  const settled = useDebounced(`${cron}\n${value.timezone}`, 300);
  const [settledCron, settledZone] = settled.split('\n');
  const preview = useQuery({
    queryKey: ['schedule-preview', settledCron, settledZone],
    queryFn: () =>
      unwrap(
        api.POST('/api/v2/schedules/preview', { body: { schedule: settledCron, timezone: settledZone, count: 3 } })
      ),
    enabled: settledCron !== '',
    retry: false,
    staleTime: 5 * 60_000,
    placeholderData: keepPreviousData
  });

  const checking = settled !== `${cron}\n${value.timezone}` || preview.isFetching;
  const valid = cron !== '' && !preview.isError;
  useEffect(() => {
    onValidity?.(valid);
  }, [valid, onValidity]);

  const id = (name: string): string => `${idPrefix}-${name}`;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="min-w-0">
          <FieldLabel htmlFor={id('repeat')}>Repeats</FieldLabel>
          <Select
            id={id('repeat')}
            value={form.repeat}
            options={REPEAT_OPTIONS}
            onChange={(repeat) =>
              update({
                repeat: repeat as Repeat,
                custom: repeat === 'custom' && !form.custom ? formToCron(form) : form.custom
              })
            }
            disabled={disabled}
          />
        </div>
        <div className="min-w-0">
          <FieldLabel htmlFor={id('timezone')}>Timezone</FieldLabel>
          <Select
            id={id('timezone')}
            value={value.timezone}
            options={zones}
            onChange={(timezone) => onChange({ cron: value.cron, timezone })}
            disabled={disabled}
          />
        </div>
      </div>

      {form.repeat === 'custom' ? (
        <div>
          <FieldLabel htmlFor={id('custom')}>Cron or phrase</FieldLabel>
          <TextInput
            id={id('custom')}
            value={form.custom}
            onChange={(event) => update({ custom: event.target.value })}
            placeholder={CUSTOM_PLACEHOLDER}
            spellCheck={false}
            autoComplete="off"
            maxLength={200}
            className="font-mono"
            invalid={preview.isError && !checking}
            aria-describedby={id('preview')}
            disabled={disabled}
          />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {form.repeat === 'minutes' && (
            <div className="min-w-0">
              <FieldLabel htmlFor={id('interval')}>Every</FieldLabel>
              <Select
                id={id('interval')}
                value={String(form.interval)}
                options={INTERVALS.map((n) => ({ value: String(n), label: `${n} minutes` }))}
                onChange={(interval) => update({ interval: Number(interval) })}
                disabled={disabled}
              />
            </div>
          )}
          {form.repeat === 'hourly' && (
            <div className="min-w-0">
              <FieldLabel htmlFor={id('minute')}>At minute</FieldLabel>
              <Select
                id={id('minute')}
                value={String(form.minute)}
                options={MINUTES.map((n) => ({ value: String(n), label: `:${String(n).padStart(2, '0')}` }))}
                onChange={(minute) => update({ minute: Number(minute) })}
                disabled={disabled}
              />
            </div>
          )}
          {form.repeat === 'monthly' && (
            <div className="min-w-0">
              <FieldLabel htmlFor={id('day')}>Day of month</FieldLabel>
              <Select
                id={id('day')}
                value={String(form.dayOfMonth)}
                options={[
                  ...MONTH_DAYS.map((n) => ({ value: String(n), label: String(n) })),
                  { value: 'last', label: 'Last day' }
                ]}
                onChange={(day) => update({ dayOfMonth: day === 'last' ? 'last' : Number(day) })}
                disabled={disabled}
              />
            </div>
          )}
          {hasTime(form.repeat) && (
            <div className="min-w-0">
              <FieldLabel htmlFor={id('time')}>Time</FieldLabel>
              <TextInput
                id={id('time')}
                type="time"
                step={60}
                value={form.time}
                onChange={(event) => event.target.value && update({ time: event.target.value })}
                disabled={disabled}
                // The global field style covers text-like inputs only; a time input needs the same border and focus.
                className="rounded-md border border-gray-300 bg-white px-3 text-gray-900 focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none disabled:bg-gray-50"
              />
            </div>
          )}
        </div>
      )}

      {form.repeat === 'weekly' && (
        <div>
          <p id={id('days')} className="mb-1.5 text-sm font-medium text-gray-900">
            On
          </p>
          <div role="group" aria-labelledby={id('days')} className="flex flex-wrap gap-1.5">
            {WEEK_DAYS.map(({ day, short, name }) => {
              const on = form.days.includes(day);
              return (
                <button
                  key={day}
                  type="button"
                  aria-pressed={on}
                  aria-label={name}
                  title={name}
                  onClick={() => toggleDay(day)}
                  disabled={disabled}
                  className={clsx(
                    'h-9 min-w-[3rem] rounded-md border px-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60',
                    on
                      ? 'border-blue-600 bg-blue-600 text-white'
                      : 'border-gray-300 bg-white text-gray-700 hover:bg-gray-50'
                  )}
                >
                  {short}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div
        id={id('preview')}
        aria-live="polite"
        className="flex items-start gap-2.5 rounded-md border border-gray-200 bg-gray-50 px-3 py-2.5 text-sm"
      >
        <CalendarClock className="mt-0.5 h-4 w-4 flex-none text-teal-600" aria-hidden />
        <div className="min-w-0 flex-1 break-words">
          {cron === '' ? (
            <p className="text-gray-500">{EMPTY_CUSTOM}</p>
          ) : preview.isError && !checking ? (
            <p className="text-red-600">{preview.error.message}</p>
          ) : preview.data ? (
            <div className={clsx(checking && 'opacity-60')}>
              <p className="font-semibold text-gray-900">{preview.data.description}</p>
              <p className="mt-0.5 text-gray-600">{nextLine(preview.data.next_runs, preview.data.timezone)}</p>
            </div>
          ) : (
            <Spinner className="h-4 w-4" />
          )}
        </div>
      </div>
    </div>
  );
}
