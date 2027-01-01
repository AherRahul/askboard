/**
 * The editor's DATA tab (plan 04, 3.6): one section per slot of the chart type, TIME GRAIN for the date
 * dimensions, FILTERS and COMPARE TO; Table adds QUERY MODE at the top and DETAIL COLUMNS with "Show
 * Summary Row" at the bottom.
 *
 * Every change goes up as a whole new config through `onChange`, which is one undo step.
 */
import clsx from 'clsx';
import { Calendar, ChevronDown, ChevronRight, Hash, Plus, TriangleAlert, X } from 'lucide-react';
import { DragEvent, ReactElement, ReactNode, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Select, Switch } from '../../shared/ui/controls';
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuTrigger,
  Popover,
  PopoverContent,
  PopoverTrigger
} from '../../shared/ui/overlays';
import type { ChartConfig, ChartType, Slot } from './charts-api';
import {
  addToSlot,
  AGGREGATIONS,
  aggregationOf,
  DATE_PRESETS,
  dateDimensions,
  dateRangeText,
  filtersOf,
  GRAINS,
  hasDateRange,
  IField,
  IFilter,
  kindTag,
  NUMBER_OPS,
  removeFromSlot,
  setAggregation,
  slotValues,
  TEXT_OPS,
  visibleSlots
} from './charts-logic';
import { COLUMN_DRAG, FxBadge, KindIcon, PANE_LABEL } from './editor-columns';

interface IDataTab {
  type: ChartType;
  config: ChartConfig;
  fields: IField[];
  readOnly: boolean;
  onChange: (config: ChartConfig) => void;
  /** The slot to scroll to and flash, from the checks popover. */
  flash: { key: string; at: number } | null;
}

export default function DataTab({ type, config, fields, readOnly, onChange, flash }: IDataTab): ReactElement {
  const isTable = type.query_mode === 'table';
  const raw = config.queryMode === 'raw';
  const slots = visibleSlots(type, config);
  const main = slots.filter((slot) => !(isTable && slot.key === 'drillthroughColumns'));
  const detail = slots.find((slot) => isTable && slot.key === 'drillthroughColumns');
  const grains = dateDimensions(type, config, fields);

  return (
    <div className={clsx('space-y-2 p-3', readOnly && 'pointer-events-none opacity-70')} aria-disabled={readOnly}>
      {isTable && (
        <Section title="Query mode">
          <div role="radiogroup" aria-label="Query mode" className="grid grid-cols-2 rounded-lg bg-gray-100 p-0.5">
            {(
              [
                { value: 'aggregate', label: 'Aggregate' },
                { value: 'raw', label: 'Raw records' }
              ] as const
            ).map((option) => {
              const active = (raw ? 'raw' : 'aggregate') === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => onChange({ ...config, queryMode: option.value })}
                  className={clsx(
                    'h-7 rounded-md text-[0.6875rem] font-bold tracking-wide uppercase',
                    active ? 'bg-white text-blue-700 shadow-xs' : 'text-gray-600 hover:text-gray-900'
                  )}
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </Section>
      )}

      {main.map((slot) => (
        <SlotSection
          key={slot.key}
          slot={slot}
          type={type}
          config={config}
          fields={fields}
          onChange={onChange}
          flash={flash?.key === slot.key ? flash.at : null}
        />
      ))}

      {grains.length > 0 && (
        <Section title="Time grain">
          <div className="space-y-2">
            {grains.map((column) => {
              const chosen = (config.timeGrains as Record<string, string> | undefined)?.[column] ?? 'day';
              return (
                <div key={column} className="flex items-center gap-2">
                  <span className="min-w-0 flex-1 truncate text-[0.8125rem] text-gray-800" title={column}>
                    {column}
                  </span>
                  <Select
                    value={chosen}
                    options={GRAINS.map((grain) => ({ value: grain.value, label: grain.label }))}
                    onChange={(value) =>
                      onChange({
                        ...config,
                        timeGrains: { ...((config.timeGrains as Record<string, string>) ?? {}), [column]: value }
                      })
                    }
                    aria-label={`Time grain for ${column}`}
                    className="!h-8 !w-[6.5rem] !text-[0.8125rem]"
                  />
                </div>
              );
            })}
          </div>
        </Section>
      )}

      <FiltersSection config={config} fields={fields} onChange={onChange} />

      {!raw && <CompareSection config={config} />}

      {detail && (
        <SlotSection
          slot={detail}
          type={type}
          config={config}
          fields={fields}
          onChange={onChange}
          flash={flash?.key === detail.key ? flash.at : null}
        />
      )}
      {isTable && (
        <div className="flex items-center justify-between rounded-lg border border-gray-200 bg-white px-3 py-2.5">
          <span className="text-[0.8125rem] font-medium text-gray-800">Show Summary Row</span>
          <Switch
            checked={config.showSummaryRow !== false}
            onChange={(on) => onChange({ ...config, showSummaryRow: on })}
            label="Show Summary Row"
          />
        </div>
      )}
    </div>
  );
}

// ── A collapsible section ───────────────────────────────────────────────────────────────────────

function Section({
  title,
  children,
  id,
  flashAt = null,
  dropProps
}: {
  title: string;
  children: ReactNode;
  id?: string;
  flashAt?: number | null;
  dropProps?: {
    onDragOver: (event: DragEvent) => void;
    onDragLeave: () => void;
    onDrop: (event: DragEvent) => void;
    over: boolean;
  };
}): ReactElement {
  const [open, setOpen] = useState(true);
  const [flashing, setFlashing] = useState(false);

  useEffect(() => {
    if (flashAt === null) return;
    setOpen(true);
    setFlashing(true);
    document.getElementById(id ?? '')?.scrollIntoView({ block: 'center', behavior: 'smooth' });
    const timer = window.setTimeout(() => setFlashing(false), 1600);
    return () => window.clearTimeout(timer);
  }, [flashAt, id]);

  return (
    <section
      id={id}
      onDragOver={dropProps?.onDragOver}
      onDragLeave={dropProps?.onDragLeave}
      onDrop={dropProps?.onDrop}
      className={clsx(
        'rounded-lg border bg-white transition-shadow',
        dropProps?.over ? 'border-blue-600 ring-2 ring-blue-600/20' : 'border-gray-200',
        flashing && 'ring-2 ring-amber-400'
      )}
    >
      <button
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 px-3 py-2.5"
      >
        <span className={PANE_LABEL}>{title}</span>
        <ChevronDown className={clsx('h-3.5 w-3.5 text-gray-500 transition-transform', !open && '-rotate-90')} />
      </button>
      {open && <div className="px-3 pb-3">{children}</div>}
    </section>
  );
}

// ── Slots ───────────────────────────────────────────────────────────────────────────────────────

function SlotSection({
  slot,
  type,
  config,
  fields,
  onChange,
  flash
}: {
  slot: Slot;
  type: ChartType;
  config: ChartConfig;
  fields: IField[];
  onChange: (config: ChartConfig) => void;
  flash: number | null;
}): ReactElement {
  const [over, setOver] = useState(false);
  const values = slotValues(config, slot.key);
  const isMetric = slot.kind === 'metric';
  const many = slot.multiple || slot.key === 'y' || slot.key === 'dimensions' || slot.key === 'rawColumns';
  const full = slot.max_items !== null && values.length >= slot.max_items;
  const canAdd = (many && !full) || values.length === 0;
  const byName = new Map(fields.map((field) => [field.name, field]));

  // Metric lists leave out what the chart's other measure slots already use, except optional ones (3.6).
  const usedAsMeasure = new Set<string>();
  for (const other of visibleSlots(type, config)) {
    if (other.kind === 'metric') for (const name of slotValues(config, other.key)) usedAsMeasure.add(name);
  }

  let options: IField[];
  if (isMetric) {
    const pool = slot.required ? fields.filter((field) => !usedAsMeasure.has(field.name)) : fields;
    options = [
      ...pool.filter((field) => field.kind === 'number'),
      ...pool.filter((field) => field.kind !== 'number' && field.kind !== 'measure'),
      ...pool.filter((field) => field.kind === 'measure')
    ];
  } else {
    options = fields.filter((field) => field.kind !== 'measure' && !values.includes(field.name));
  }

  const place = (name: string): void => {
    if (!byName.has(name)) return;
    onChange(addToSlot(config, slot, name));
  };

  const helper = values.length > 0 && slot.helper_filled ? slot.helper_filled : slot.helper;
  const addText = slot.placeholder || (isMetric ? 'Add metric' : 'Add dimension');

  return (
    <Section
      title={slot.label}
      id={`slot-${slot.key}`}
      flashAt={flash}
      dropProps={{
        over,
        onDragOver: (event) => {
          if (!canAdd || !event.dataTransfer.types.includes(COLUMN_DRAG)) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = 'copy';
          setOver(true);
        },
        onDragLeave: () => setOver(false),
        onDrop: (event) => {
          setOver(false);
          const name = event.dataTransfer.getData(COLUMN_DRAG);
          if (!name || !canAdd) return;
          event.preventDefault();
          place(name);
        }
      }}
    >
      <div className="space-y-1.5">
        {values.map((name) => (
          <FieldChip
            key={name}
            name={name}
            field={byName.get(name)}
            metric={isMetric}
            aggregation={aggregationOf(config, name)}
            onAggregation={(value) => onChange(setAggregation(config, name, value))}
            onRemove={() => onChange(removeFromSlot(config, slot, name))}
          />
        ))}
        {canAdd && (
          <Menu>
            <MenuTrigger asChild>
              <button
                type="button"
                aria-label={`${addText} to ${slot.aria || slot.label}`}
                className="flex h-8 w-full items-center justify-between gap-2 rounded-md border border-dashed border-gray-300 px-2.5 text-[0.8125rem] text-gray-500 hover:border-blue-600 hover:text-blue-700 data-[state=open]:border-blue-600"
              >
                <span className="truncate">{addText}</span>
                <ChevronDown className="h-3.5 w-3.5 flex-none" aria-hidden />
              </button>
            </MenuTrigger>
            <MenuContent
              align="start"
              className="max-h-72 w-[var(--radix-dropdown-menu-trigger-width)] overflow-y-auto"
            >
              {options.length === 0 ? (
                <p className="px-2.5 py-2 text-sm text-gray-500">No more columns to add.</p>
              ) : (
                options.map((field) => (
                  <MenuItem key={`${field.kind}:${field.name}`} onSelect={() => place(field.name)}>
                    <span className="min-w-0 flex-1 truncate">{field.label}</span>
                    {field.kind === 'measure' ? (
                      <FxBadge />
                    ) : (
                      isMetric &&
                      kindTag(field.kind) && (
                        <span className="flex-none text-[0.625rem] font-bold tracking-wide text-gray-500">
                          {kindTag(field.kind)}
                        </span>
                      )
                    )}
                  </MenuItem>
                ))
              )}
            </MenuContent>
          </Menu>
        )}
        {helper && <p className="text-xs leading-snug text-gray-500">{helper}</p>}
      </div>
    </Section>
  );
}

function FieldChip({
  name,
  field,
  metric,
  aggregation,
  onAggregation,
  onRemove
}: {
  name: string;
  field: IField | undefined;
  metric: boolean;
  aggregation: string;
  onAggregation: (value: string) => void;
  onRemove: () => void;
}): ReactElement {
  const missing = field === undefined;
  const label = AGGREGATIONS.find((item) => item.value === aggregation)?.label ?? aggregation.toUpperCase();
  return (
    <div
      className={clsx(
        'flex h-8 items-center gap-1.5 rounded-md border pr-2 pl-1 text-[0.8125rem]',
        missing ? 'border-red-300 bg-red-50 text-red-800' : 'border-blue-100 bg-blue-50 text-gray-900'
      )}
      title={missing ? 'Missing column' : field.description || name}
    >
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Remove ${name}`}
        className="grid h-5 w-5 flex-none place-items-center rounded text-gray-500 hover:bg-white hover:text-gray-900"
      >
        <X className="h-3.5 w-3.5" />
      </button>
      {metric && field?.kind !== 'measure' && !missing && (
        <Menu>
          <MenuTrigger asChild>
            <button
              type="button"
              aria-label={`Aggregation for ${name}`}
              className="flex flex-none items-center gap-0.5 rounded bg-white px-1.5 py-0.5 text-[0.6875rem] font-bold text-blue-700 hover:bg-blue-100"
            >
              {label}
              <ChevronDown className="h-3 w-3" aria-hidden />
            </button>
          </MenuTrigger>
          <MenuContent align="start" className="!min-w-[10rem]">
            {AGGREGATIONS.map((item) => (
              <MenuItem key={item.value} onSelect={() => onAggregation(item.value)}>
                <span className={clsx('flex-1', item.value === aggregation && 'font-bold text-blue-700')}>
                  {item.label}
                </span>
              </MenuItem>
            ))}
          </MenuContent>
        </Menu>
      )}
      {!metric &&
        (field?.kind === 'date' ? (
          <Calendar className="h-3.5 w-3.5 flex-none text-blue-600" aria-hidden />
        ) : (
          <Hash className="h-3.5 w-3.5 flex-none text-blue-600" aria-hidden />
        ))}
      {field?.kind === 'measure' && <FxBadge />}
      <span className="min-w-0 flex-1 truncate">{missing ? `${name} (missing column)` : field.label}</span>
      <ChevronRight className="h-3.5 w-3.5 flex-none text-gray-400" aria-hidden />
    </div>
  );
}

// ── Filters (3.6, 4.8) ──────────────────────────────────────────────────────────────────────────

function FiltersSection({
  config,
  fields,
  onChange
}: {
  config: ChartConfig;
  fields: IField[];
  onChange: (config: ChartConfig) => void;
}): ReactElement {
  const filters = filtersOf(config);
  const byName = new Map(fields.map((field) => [field.name, field]));
  const free = fields.filter(
    (field) => field.kind !== 'measure' && !filters.some((item) => item.column === field.name)
  );

  const replace = (index: number, next: IFilter | null): void => {
    const items = [...filters];
    if (next) items[index] = next;
    else items.splice(index, 1);
    onChange({ ...config, filters: items });
  };

  const add = (name: string): void => {
    const field = byName.get(name);
    if (!field) return;
    const op = field.kind === 'date' ? 'date_range' : '=';
    onChange({ ...config, filters: [...filters, { column: name, op, value: '' }] });
  };

  return (
    <Section title="Filters">
      <div className="space-y-2">
        {filters.map((filter, index) => (
          <FilterCard
            key={`${filter.column}:${index}`}
            filter={filter}
            field={byName.get(filter.column)}
            onChange={(next) => replace(index, next)}
            onRemove={() => replace(index, null)}
          />
        ))}
        <Menu>
          <MenuTrigger asChild>
            <button
              type="button"
              aria-label="Add filter"
              className="flex h-8 w-full items-center gap-1.5 rounded-md border border-gray-200 px-2.5 text-[0.8125rem] font-semibold text-gray-700 hover:border-blue-600 hover:text-blue-700 data-[state=open]:border-blue-600"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden />
              Add filter
            </button>
          </MenuTrigger>
          <MenuContent align="start" className="max-h-72 w-[var(--radix-dropdown-menu-trigger-width)] overflow-y-auto">
            {free.length === 0 ? (
              <p className="px-2.5 py-2 text-sm text-gray-500">Every column has a filter.</p>
            ) : (
              free.map((field) => (
                <MenuItem key={field.name} onSelect={() => add(field.name)}>
                  <KindIcon kind={field.kind} className="text-gray-500" />
                  <span className="min-w-0 flex-1 truncate">{field.label}</span>
                </MenuItem>
              ))
            )}
          </MenuContent>
        </Menu>
      </div>
    </Section>
  );
}

function FilterCard({
  filter,
  field,
  onChange,
  onRemove
}: {
  filter: IFilter;
  field: IField | undefined;
  onChange: (filter: IFilter) => void;
  onRemove: () => void;
}): ReactElement {
  const kind = filter.op === 'date_range' ? 'date' : (field?.kind ?? 'text');
  return (
    <div className="space-y-1.5 rounded-md border border-gray-200 bg-gray-50 p-2">
      <div className="flex items-center gap-1.5">
        <KindIcon kind={kind === 'measure' ? 'number' : kind} className="text-gray-500" />
        <span className="min-w-0 flex-1 truncate text-[0.8125rem] font-semibold text-gray-900" title={filter.column}>
          {field?.label ?? filter.column}
        </span>
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remove the ${filter.column} filter`}
          className="grid h-5 w-5 place-items-center rounded text-gray-500 hover:bg-white hover:text-gray-900"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
      {kind === 'date' ? (
        <DateFilter filter={filter} onChange={onChange} />
      ) : kind === 'number' ? (
        <NumberFilter filter={filter} onChange={onChange} />
      ) : kind === 'bool' ? (
        <Select
          value={filter.value === true ? 'true' : filter.value === false ? 'false' : 'any'}
          options={[
            { value: 'any', label: 'Any value' },
            { value: 'true', label: 'Yes' },
            { value: 'false', label: 'No' }
          ]}
          onChange={(value) => onChange({ ...filter, op: '=', value: value === 'any' ? '' : value === 'true' })}
          aria-label={`Value for ${filter.column}`}
          className="!h-8 !text-[0.8125rem]"
        />
      ) : (
        <TextFilter filter={filter} onChange={onChange} />
      )}
    </div>
  );
}

/** A text box that reports on Enter or leaving it, so typing doesn't make an undo step per letter. */
function CommitInput({
  value,
  onCommit,
  placeholder,
  label,
  type = 'text'
}: {
  value: string;
  onCommit: (value: string) => void;
  placeholder: string;
  label: string;
  type?: 'text' | 'number';
}): ReactElement {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const commit = (): void => {
    if (text !== value) onCommit(text);
  };
  return (
    <input
      type={type}
      value={text}
      aria-label={label}
      placeholder={placeholder}
      onChange={(event) => setText(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === 'Enter') commit();
      }}
      className="h-8 w-full min-w-0 rounded-md border border-gray-300 bg-white px-2 text-[0.8125rem]"
    />
  );
}

function TextFilter({ filter, onChange }: { filter: IFilter; onChange: (filter: IFilter) => void }): ReactElement {
  const many = filter.op === 'in' || filter.op === 'not_in';
  const noValue = filter.op === 'is_null' || filter.op === 'is_not_null';
  const shown = Array.isArray(filter.value) ? filter.value.join(', ') : String(filter.value ?? '');
  return (
    <>
      <Select
        value={filter.op}
        options={TEXT_OPS.map((op) => ({ value: op.value, label: op.label }))}
        onChange={(op) => {
          const wasMany = many;
          const isMany = op === 'in' || op === 'not_in';
          let value: unknown = filter.value;
          if (op === 'is_null' || op === 'is_not_null') value = '';
          else if (isMany && !wasMany) value = shown ? [shown] : [];
          else if (!isMany && wasMany) value = Array.isArray(filter.value) ? (filter.value[0] ?? '') : '';
          onChange({ ...filter, op, value });
        }}
        aria-label={`Operator for ${filter.column}`}
        className="!h-8 !text-[0.8125rem]"
      />
      {!noValue && (
        <CommitInput
          value={shown}
          label={`Value for ${filter.column}`}
          placeholder={many ? 'Any value (comma between values)' : 'Any value'}
          onCommit={(text) =>
            onChange({
              ...filter,
              value: many
                ? text
                    .split(',')
                    .map((item) => item.trim())
                    .filter(Boolean)
                : text.trim()
            })
          }
        />
      )}
    </>
  );
}

function NumberFilter({ filter, onChange }: { filter: IFilter; onChange: (filter: IFilter) => void }): ReactElement {
  const between = filter.op === 'between';
  const pair = Array.isArray(filter.value) ? filter.value : [];
  const toNumber = (text: string): number | '' =>
    text.trim() === '' || Number.isNaN(Number(text)) ? '' : Number(text);
  return (
    <>
      <Select
        value={filter.op}
        options={NUMBER_OPS.map((op) => ({ value: op.value, label: op.label }))}
        onChange={(op) => onChange({ ...filter, op, value: op === 'between' ? ['', ''] : between ? '' : filter.value })}
        aria-label={`Operator for ${filter.column}`}
        className="!h-8 !text-[0.8125rem]"
      />
      {between ? (
        <div className="flex items-center gap-1.5">
          <CommitInput
            type="number"
            value={String(pair[0] ?? '')}
            label={`From for ${filter.column}`}
            placeholder="From"
            onCommit={(text) => onChange({ ...filter, value: [toNumber(text), pair[1] ?? ''] })}
          />
          <span className="text-xs text-gray-500">and</span>
          <CommitInput
            type="number"
            value={String(pair[1] ?? '')}
            label={`To for ${filter.column}`}
            placeholder="To"
            onCommit={(text) => onChange({ ...filter, value: [pair[0] ?? '', toNumber(text)] })}
          />
        </div>
      ) : (
        <CommitInput
          type="number"
          value={String(filter.value ?? '')}
          label={`Value for ${filter.column}`}
          placeholder="Any value"
          onCommit={(text) => onChange({ ...filter, value: toNumber(text) })}
        />
      )}
    </>
  );
}

function DateFilter({ filter, onChange }: { filter: IFilter; onChange: (filter: IFilter) => void }): ReactElement {
  const [open, setOpen] = useState(false);
  const range = (filter.value && typeof filter.value === 'object' ? filter.value : {}) as {
    preset?: string;
    start?: string;
    end?: string;
  };
  const [start, setStart] = useState(range.start ?? '');
  const [end, setEnd] = useState(range.end ?? '');
  useEffect(() => {
    if (!open) return;
    setStart(range.start ?? '');
    setEnd(range.end ?? '');
    // Only when the picker opens: it starts from what is set.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const set = (value: unknown): void => {
    onChange({ ...filter, op: 'date_range', value });
    setOpen(false);
  };

  return (
    <div className="flex items-center gap-1.5">
      <span className="text-xs text-gray-500">in</span>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button
            type="button"
            aria-label={`Date range for ${filter.column}`}
            className="flex h-8 min-w-0 flex-1 items-center justify-between gap-2 rounded-md border border-gray-300 bg-white px-2 text-left text-[0.8125rem] text-gray-800 hover:border-blue-600"
          >
            <span className="truncate">{dateRangeText(filter.value)}</span>
            <Calendar className="h-3.5 w-3.5 flex-none text-gray-500" aria-hidden />
          </button>
        </PopoverTrigger>
        <PopoverContent align="start" className="w-[17rem] p-2">
          <ul className="grid grid-cols-2 gap-1">
            {DATE_PRESETS.map((preset) => (
              <li key={preset.value}>
                <button
                  type="button"
                  onClick={() => set({ preset: preset.value })}
                  className={clsx(
                    'w-full rounded-md px-2 py-1.5 text-left text-[0.8125rem] hover:bg-gray-100',
                    range.preset === preset.value ? 'font-bold text-blue-700' : 'text-gray-800'
                  )}
                >
                  {preset.label}
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-2 border-t border-gray-200 pt-2">
            <p className={PANE_LABEL}>Custom</p>
            <div className="mt-1.5 grid grid-cols-2 gap-1.5">
              <input
                type="date"
                aria-label="Start date"
                value={start}
                onChange={(event) => setStart(event.target.value)}
                className="h-8 rounded-md border border-gray-300 px-1.5 text-xs"
              />
              <input
                type="date"
                aria-label="End date"
                value={end}
                onChange={(event) => setEnd(event.target.value)}
                className="h-8 rounded-md border border-gray-300 px-1.5 text-xs"
              />
            </div>
            <div className="mt-2 flex justify-between gap-2">
              <Button size="sm" variant="ghost" onClick={() => set('')}>
                Clear
              </Button>
              <Button size="sm" disabled={!start && !end} onClick={() => set({ start, end })}>
                Apply
              </Button>
            </div>
          </div>
        </PopoverContent>
      </Popover>
    </div>
  );
}

// ── Compare to (3.6) ────────────────────────────────────────────────────────────────────────────

function CompareSection({ config }: { config: ChartConfig }): ReactElement {
  const ready = hasDateRange(config);
  return (
    <Section title="Compare to">
      {ready ? (
        <p className="mb-2 text-xs leading-snug text-gray-500">
          Comparing with an earlier period isn't available in this version.
        </p>
      ) : (
        <p className="mb-2 flex gap-1.5 rounded-md bg-amber-50 px-2.5 py-2 text-xs leading-snug text-amber-900">
          <TriangleAlert className="mt-px h-3.5 w-3.5 flex-none text-amber-600" aria-hidden />A comparison looks at an
          earlier period, so the chart needs a date range to step back from. Filter on a date range above, then come
          back here.
        </p>
      )}
      <Button size="sm" variant="outline" block disabled>
        <Plus className="h-3.5 w-3.5" aria-hidden />
        Add comparison
      </Button>
    </Section>
  );
}
