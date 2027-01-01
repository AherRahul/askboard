/**
 * The CUSTOMIZE tab of the chart editor (plan 04, sections 3.12 and 3.13): "Search settings..." at the
 * top, then the type's sections as cards that fold open and shut (all open to start, GENERAL SETTINGS
 * first). Every control writes config keys through `onChange(patch)`; the renderers read the same keys.
 * The settings themselves are listed in customize-schema.ts.
 *
 * Text and number fields write when they lose focus or on Enter, so typing a title is one change, not one
 * per key. The editor re-runs the query itself when `sort`, `topN` or `queryMode` change.
 *
 * VALUE FORMAT's "Show amounts in" (`currencyCode`) searches every currency the server lists; the editor hands
 * the list and the workspace currency down (MoneyContext), so the tab itself makes no calls.
 */
import clsx from 'clsx';
import { ArrowDown, ArrowUp, ChevronDown, Plus, Search, X } from 'lucide-react';
import {
  createContext,
  useContext,
  useId,
  useMemo,
  useState,
  type KeyboardEvent,
  type ReactElement,
  type ReactNode
} from 'react';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select, Switch } from '../../shared/ui/controls';
import { FieldHelp, FieldLabel, TextInput } from '../../shared/ui/field';
import {
  COLUMN_FORMATS,
  controlPatch,
  controlValue,
  defaultColor,
  FORMAT_OPTIONS,
  searchSections,
  sectionsFor,
  TOTAL_OPTIONS,
  type ChartConfig,
  type IControl,
  type ISection
} from './customize-schema';
import { FALLBACK_CURRENCIES, type ICurrencyOption } from './currency-options';
import { CurrencyPicker } from './currency-picker';

interface ICustomizeTabProps {
  chartType: string;
  config: ChartConfig;
  onChange: (patch: Record<string, unknown>) => void;
  /** every currency "Show amounts in" offers (`GET /workspace/preferences/options`); a short list until it loads */
  currencies?: ICurrencyOption[];
  /** the workspace currency, which an empty "Show amounts in" means */
  workspaceCurrency?: string;
}

/** What VALUE FORMAT's "Show amounts in" offers, handed down from the editor. */
interface IMoney {
  currencies: ICurrencyOption[];
  workspace?: string;
}

const MoneyContext = createContext<IMoney>({ currencies: FALLBACK_CURRENCIES });

export default function CustomizeTab({
  chartType,
  config,
  onChange,
  currencies = FALLBACK_CURRENCIES,
  workspaceCurrency
}: ICustomizeTabProps): ReactElement {
  const money = useMemo(() => ({ currencies, workspace: workspaceCurrency }), [currencies, workspaceCurrency]);
  const [query, setQuery] = useState('');
  const [closed, setClosed] = useState<Set<string>>(() => new Set());
  const sections = useMemo(() => searchSections(sectionsFor(chartType), query), [chartType, query]);
  const searching = query.trim() !== '';

  return (
    <MoneyContext.Provider value={money}>
      <div className="flex flex-col gap-3">
        <TextInput
          icon={Search}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search settings..."
          aria-label="Search settings"
        />
        {sections.length === 0 && <p className="px-1 text-sm text-gray-500">No settings match "{query.trim()}".</p>}
        {sections.map((section) => (
          <SectionCard
            key={section.title}
            section={section}
            open={searching || !closed.has(section.title)}
            onToggle={() =>
              setClosed((current) => {
                const next = new Set(current);
                if (next.has(section.title)) next.delete(section.title);
                else next.add(section.title);
                return next;
              })
            }
          >
            {section.controls
              .filter((control) => !control.when || control.when(config))
              .map((control) => (
                <ControlRow
                  key={`${control.kind}:${control.key}:${control.label}`}
                  chartType={chartType}
                  control={control}
                  config={config}
                  onChange={onChange}
                />
              ))}
          </SectionCard>
        ))}
      </div>
    </MoneyContext.Provider>
  );
}

function SectionCard({
  section,
  open,
  onToggle,
  children
}: {
  section: ISection;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}): ReactElement {
  const id = useId();
  return (
    <section className="rounded-lg border border-gray-200 bg-white">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={id}
        className="flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-left hover:bg-gray-50"
      >
        <span className="text-xs font-semibold tracking-wide text-gray-700">{section.title}</span>
        <ChevronDown
          className={clsx('h-4 w-4 text-gray-500 transition-transform', !open && '-rotate-90')}
          aria-hidden
        />
      </button>
      {open && (
        <div id={id} className="flex flex-col gap-3.5 border-t border-gray-100 px-3 pt-3 pb-3.5">
          {section.help && <p className="text-[0.8125rem] leading-snug text-gray-500">{section.help}</p>}
          {children}
        </div>
      )}
    </section>
  );
}

// ── One control ─────────────────────────────────────────────────────────────────────────────────

interface IRowProps {
  chartType: string;
  control: IControl;
  config: ChartConfig;
  onChange: (patch: Record<string, unknown>) => void;
}

function ControlRow({ chartType, control, config, onChange }: IRowProps): ReactElement {
  const id = `customize-${useId()}`;
  const value = controlValue(control, config);
  const set = (next: unknown) => onChange(controlPatch(control, next, config));
  const help = control.help ? <FieldHelp>{control.help}</FieldHelp> : null;

  switch (control.kind) {
    case 'toggle':
      return (
        <div>
          <div className="flex items-center justify-between gap-3">
            <label htmlFor={id} className="text-sm text-gray-800">
              {control.label}
            </label>
            <Switch id={id} checked={value === true} onChange={set} label={control.label} />
          </div>
          {help}
        </div>
      );
    case 'select':
      return (
        <div>
          <FieldLabel htmlFor={id}>{control.label}</FieldLabel>
          <Select
            id={id}
            value={String(value ?? '')}
            options={control.options ?? []}
            onChange={set}
            aria-label={control.label}
          />
          {help}
        </div>
      );
    case 'color':
      return (
        <div className="flex items-center justify-between gap-3">
          <label htmlFor={id} className="text-sm text-gray-800">
            {control.label}
          </label>
          <ColorInput id={id} value={String(value ?? '')} onChange={set} label={control.label} />
        </div>
      );
    case 'editor':
      return <Editor chartType={chartType} control={control} config={config} onChange={onChange} />;
    default: {
      const shown = value === null || value === undefined ? '' : String(value);
      return (
        <div>
          <FieldLabel htmlFor={id}>{control.label}</FieldLabel>
          <DraftInput
            key={shown}
            id={id}
            value={shown}
            numeric={control.kind === 'number'}
            placeholder={control.placeholder}
            min={control.min}
            max={control.max}
            step={control.step}
            onCommit={(text) => {
              if (control.kind === 'number') {
                const parsed = text.trim() === '' ? null : Number(text);
                set(parsed === null || Number.isFinite(parsed) ? parsed : null);
              } else set(control.kind === 'list' ? text : text.trim() === '' ? null : text);
            }}
          />
          {help}
        </div>
      );
    }
  }
}

/** A text or number field that writes on blur or Enter (Escape puts the old value back). */
function DraftInput({
  id,
  value,
  numeric,
  placeholder,
  min,
  max,
  step,
  ariaLabel,
  onCommit,
  className
}: {
  id?: string;
  value: string;
  numeric?: boolean;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: number;
  ariaLabel?: string;
  onCommit: (text: string) => void;
  className?: string;
}): ReactElement {
  const [draft, setDraft] = useState(value);
  const commit = () => {
    if (draft !== value) onCommit(draft);
  };
  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') commit();
    if (event.key === 'Escape') setDraft(value);
  };
  return (
    <TextInput
      id={id}
      type={numeric ? 'number' : 'text'}
      inputMode={numeric ? 'decimal' : undefined}
      value={draft}
      placeholder={placeholder}
      min={min}
      max={max}
      step={step ?? (numeric ? 'any' : undefined)}
      aria-label={ariaLabel}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={onKey}
      className={clsx('h-9 text-sm', className)}
    />
  );
}

const HEX = /^#[0-9a-f]{6}$/i;

/** A colour swatch (the browser's picker) with its hex code. */
function ColorInput({
  id,
  value,
  onChange,
  label
}: {
  id?: string;
  value: string;
  onChange: (hex: string) => void;
  label: string;
}): ReactElement {
  const shown = HEX.test(value) ? value : '#003edd';
  return (
    <span className="inline-flex items-center gap-2">
      <span className="font-mono text-xs text-gray-500">{shown}</span>
      <input
        id={id}
        type="color"
        value={shown}
        onChange={(event) => onChange(event.target.value)}
        aria-label={label}
        className="h-7 w-9 cursor-pointer rounded border border-gray-300 bg-white p-0.5"
      />
    </span>
  );
}

// ── Editors with more than one field ────────────────────────────────────────────────────────────

function Editor({ chartType, control, config, onChange }: IRowProps): ReactElement | null {
  switch (control.editor) {
    case 'format':
      return <FormatEditor chartType={chartType} config={config} onChange={onChange} />;
    case 'sort':
      return <SortEditor config={config} onChange={onChange} />;
    case 'colors':
      return <ColorsEditor config={config} onChange={onChange} />;
    case 'referenceLines':
      return <ReferenceLinesEditor config={config} onChange={onChange} />;
    case 'tableColumns':
      return <TableColumnsEditor config={config} onChange={onChange} />;
    case 'tableTotals':
      return <TableTotalsEditor config={config} onChange={onChange} />;
    case 'gaugeBands':
      return <GaugeBandsEditor config={config} onChange={onChange} />;
    default:
      return null;
  }
}

interface IEditorProps {
  config: ChartConfig;
  onChange: (patch: Record<string, unknown>) => void;
}

/** The metric names placed in Y, in order. */
function metricsOf(config: ChartConfig): string[] {
  const y = Array.isArray(config.y) ? (config.y as unknown[]) : [];
  return y.filter((item): item is string => typeof item === 'string' && item !== '');
}

/**
 * C2: "Number", "Compact", "Currency", "Percent"; all but Compact add Decimals. All but Percent add "Show
 * amounts in" (`currencyCode`): the currency money is written in, and the one money columns tagged with a
 * currency are converted into on the server. Empty (null) is the workspace currency, as before.
 */
function FormatEditor({ chartType, config, onChange }: IEditorProps & { chartType: string }): ReactElement {
  const id = useId();
  const money = useContext(MoneyContext);
  // Big Number is the only type whose numbers default to Compact.
  const fallback = chartType === 'big_number' ? 'compact' : 'number';
  const style = typeof config.yFormat === 'string' && config.yFormat ? config.yFormat : fallback;
  const decimals = config.yDecimals === null || config.yDecimals === undefined ? '' : String(config.yDecimals);
  return (
    <div className="flex flex-col gap-3">
      <div>
        <FieldLabel htmlFor={`${id}-format`}>Number format</FieldLabel>
        <Select
          id={`${id}-format`}
          value={style}
          options={FORMAT_OPTIONS}
          onChange={(value) => onChange({ yFormat: value })}
          aria-label="Number format"
        />
      </div>
      {style !== 'percent' && (
        <div>
          <FieldLabel htmlFor={`${id}-currency`}>Show amounts in</FieldLabel>
          <CurrencyPicker
            id={`${id}-currency`}
            value={typeof config.currencyCode === 'string' ? config.currencyCode : ''}
            options={money.currencies}
            emptyLabel={money.workspace ? `Workspace currency (${money.workspace})` : 'Workspace currency'}
            label="Show amounts in"
            onChange={(code) => onChange({ currencyCode: code || null })}
          />
          <FieldHelp>Money columns tagged with a currency are converted into this one.</FieldHelp>
        </div>
      )}
      {style !== 'compact' && (
        <div>
          <FieldLabel htmlFor={`${id}-decimals`}>Decimals</FieldLabel>
          <DraftInput
            key={decimals}
            id={`${id}-decimals`}
            value={decimals}
            numeric
            min={0}
            max={6}
            placeholder="Automatic"
            onCommit={(text) =>
              onChange({ yDecimals: text.trim() === '' ? null : Math.max(0, Math.min(6, Math.round(Number(text)))) })
            }
          />
        </div>
      )}
    </div>
  );
}

/** C7: "None", "Largest first", "Smallest first" on the first metric. */
function SortEditor({ config, onChange }: IEditorProps): ReactElement {
  const id = useId();
  const sort = config.sort as { dir?: string } | null | undefined;
  const value = sort?.dir === 'desc' ? 'desc' : sort?.dir === 'asc' ? 'asc' : 'none';
  const first = metricsOf(config)[0];
  return (
    <div>
      <FieldLabel htmlFor={id}>Sort</FieldLabel>
      <Select
        id={id}
        value={value}
        options={[
          { value: 'none', label: 'None' },
          { value: 'desc', label: 'Largest first', disabled: !first },
          { value: 'asc', label: 'Smallest first', disabled: !first }
        ]}
        onChange={(next) => onChange({ sort: next === 'none' || !first ? null : { column: first, dir: next } })}
        aria-label="Sort"
      />
    </div>
  );
}

/** C6: one swatch per metric, the palette colour until one is picked. */
function ColorsEditor({ config, onChange }: IEditorProps): ReactElement {
  const metrics = metricsOf(config);
  const colors = (config.colors as Record<string, string> | undefined) ?? {};
  if (metrics.length === 0) return <p className="text-sm text-gray-500">Add a metric to pick its colour.</p>;
  return (
    <div className="flex flex-col gap-2">
      {metrics.map((metric, index) => (
        <div key={metric} className="flex items-center justify-between gap-3">
          <span className="min-w-0 truncate text-sm text-gray-800">{metric}</span>
          <ColorInput
            value={colors[metric] ?? defaultColor(index)}
            onChange={(hex) => onChange({ colors: { ...colors, [metric]: hex } })}
            label={`Colour for ${metric}`}
          />
        </div>
      ))}
    </div>
  );
}

interface IReferenceLine {
  type: 'target' | 'average';
  value?: number | null;
  label?: string;
  color?: string;
  style?: 'dashed' | 'solid';
}

/** C9: "Target line" rows (value, label, colour, dashed or solid) and "Average line" rows. */
function ReferenceLinesEditor({ config, onChange }: IEditorProps): ReactElement {
  const lines = (Array.isArray(config.referenceLines) ? config.referenceLines : []) as IReferenceLine[];
  const save = (next: IReferenceLine[]) => onChange({ referenceLines: next.length ? next : null });
  const update = (index: number, patch: Partial<IReferenceLine>) =>
    save(lines.map((line, i) => (i === index ? { ...line, ...patch } : line)));
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium text-gray-900">Reference lines</p>
      {lines.map((line, index) => (
        <div key={index} className="flex flex-wrap items-center gap-2 rounded-md bg-gray-50 p-2">
          {line.type === 'average' ? (
            <span className="flex-1 text-sm text-gray-700">Average line</span>
          ) : (
            <>
              <DraftInput
                key={`v${line.value ?? ''}`}
                value={line.value === null || line.value === undefined ? '' : String(line.value)}
                numeric
                placeholder="Value"
                ariaLabel="Target value"
                className="w-24"
                onCommit={(text) => update(index, { value: text.trim() === '' ? null : Number(text) })}
              />
              <DraftInput
                key={`l${line.label ?? ''}`}
                value={line.label ?? ''}
                placeholder="Label"
                ariaLabel="Target label"
                className="w-28"
                onCommit={(text) => update(index, { label: text })}
              />
              <ColorInput
                value={line.color ?? '#0a1633'}
                onChange={(hex) => update(index, { color: hex })}
                label="Target line colour"
              />
              <Select
                value={line.style ?? 'dashed'}
                options={[
                  { value: 'dashed', label: 'Dashed' },
                  { value: 'solid', label: 'Solid' }
                ]}
                onChange={(style) => update(index, { style: style as 'dashed' | 'solid' })}
                aria-label="Target line style"
                className="w-28"
              />
            </>
          )}
          <button
            type="button"
            aria-label="Remove line"
            onClick={() => save(lines.filter((_, i) => i !== index))}
            className="grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-200 hover:text-gray-800"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        </div>
      ))}
      <div className="flex gap-2">
        <Button
          size="sm"
          variant="outline"
          onClick={() => save([...lines, { type: 'target', value: null, label: '', color: '', style: 'dashed' }])}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden />
          Target line
        </Button>
        <Button size="sm" variant="outline" onClick={() => save([...lines, { type: 'average' }])}>
          <Plus className="h-3.5 w-3.5" aria-hidden />
          Average line
        </Button>
      </div>
    </div>
  );
}

/** The Table's placed columns, in their shown order. */
function tableColumnNames(config: ChartConfig): string[] {
  const names = (key: string) =>
    Array.isArray(config[key])
      ? (config[key] as unknown[]).filter((item): item is string => typeof item === 'string' && item !== '')
      : [];
  const placed = config.queryMode === 'raw' ? names('rawColumns') : [...names('dimensions'), ...names('y')];
  const unique = [...new Set(placed)];
  const order = names('tableColumnOrder');
  return [...order.filter((name) => unique.includes(name)), ...unique.filter((name) => !order.includes(name))];
}

/** COLUMNS: one row per placed column with up and down, shown or hidden, format, decimals and a display name. */
function TableColumnsEditor({ config, onChange }: IEditorProps): ReactElement {
  const columns = tableColumnNames(config);
  const hidden = new Set(Array.isArray(config.tableHiddenColumns) ? (config.tableHiddenColumns as string[]) : []);
  const formats = (config.tableColumnFormats as Record<string, { spec?: Record<string, unknown> }> | undefined) ?? {};
  const aliases = (config.columnAliases as Record<string, string> | undefined) ?? {};
  if (columns.length === 0)
    return <p className="text-sm text-gray-500">Add columns in the DATA tab to set them up here.</p>;

  const move = (index: number, by: number) => {
    const next = [...columns];
    const [item] = next.splice(index, 1);
    next.splice(index + by, 0, item);
    onChange({ tableColumnOrder: next });
  };
  const setSpec = (column: string, patch: Record<string, unknown>) => {
    const spec = { ...(formats[column]?.spec ?? {}), ...patch };
    for (const key of Object.keys(spec))
      if (spec[key] === null || spec[key] === '' || spec[key] === 'auto') delete spec[key];
    const next = { ...formats };
    if (Object.keys(spec).length) next[column] = { spec };
    else delete next[column];
    onChange({ tableColumnFormats: next });
  };

  return (
    <div className="flex flex-col gap-2">
      {columns.map((column, index) => {
        const spec = formats[column]?.spec ?? {};
        const decimals = typeof spec.decimals === 'number' ? String(spec.decimals) : '';
        return (
          <div key={column} className="flex flex-col gap-2 rounded-md bg-gray-50 p-2">
            <div className="flex items-center gap-1">
              <div className="min-w-0 flex-1">
                <Checkbox
                  checked={!hidden.has(column)}
                  onChange={(shown) => {
                    const next = new Set(hidden);
                    if (shown) next.delete(column);
                    else next.add(column);
                    onChange({ tableHiddenColumns: [...next] });
                  }}
                >
                  <span className="break-all">{column}</span>
                </Checkbox>
              </div>
              <button
                type="button"
                aria-label={`Move ${column} up`}
                disabled={index === 0}
                onClick={() => move(index, -1)}
                className="grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-200 disabled:opacity-40"
              >
                <ArrowUp className="h-3.5 w-3.5" aria-hidden />
              </button>
              <button
                type="button"
                aria-label={`Move ${column} down`}
                disabled={index === columns.length - 1}
                onClick={() => move(index, 1)}
                className="grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-200 disabled:opacity-40"
              >
                <ArrowDown className="h-3.5 w-3.5" aria-hidden />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Select
                value={typeof spec.style === 'string' ? spec.style : 'auto'}
                options={COLUMN_FORMATS}
                onChange={(style) => setSpec(column, { style })}
                aria-label={`Format for ${column}`}
              />
              <DraftInput
                key={decimals}
                value={decimals}
                numeric
                min={0}
                max={6}
                placeholder="Decimals"
                ariaLabel={`Decimals for ${column}`}
                onCommit={(text) =>
                  setSpec(column, {
                    decimals: text.trim() === '' ? null : Math.max(0, Math.min(6, Math.round(Number(text))))
                  })
                }
              />
            </div>
            <DraftInput
              key={aliases[column] ?? ''}
              value={aliases[column] ?? ''}
              placeholder="Display name"
              ariaLabel={`Display name for ${column}`}
              onCommit={(text) => {
                const next = { ...aliases };
                if (text.trim()) next[column] = text.trim();
                else delete next[column];
                onChange({ columnAliases: next });
              }}
            />
          </div>
        );
      })}
    </div>
  );
}

/** TOTALS: how each metric's total is worked out ("Same as column" by default). */
function TableTotalsEditor({ config, onChange }: IEditorProps): ReactElement | null {
  const metrics = config.queryMode === 'raw' ? [] : metricsOf(config);
  const totals = (config.tableTotals as Record<string, string> | undefined) ?? {};
  if (metrics.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      {metrics.map((metric) => (
        <div key={metric} className="grid grid-cols-2 items-center gap-2">
          <span className="min-w-0 truncate text-sm text-gray-800">{metric}</span>
          <Select
            value={totals[metric] ?? 'same'}
            options={TOTAL_OPTIONS}
            onChange={(value) => {
              const next = { ...totals };
              if (value === 'same') delete next[metric];
              else next[metric] = value;
              onChange({ tableTotals: next });
            }}
            aria-label={`Total for ${metric}`}
          />
        </div>
      ))}
    </div>
  );
}

interface IBand {
  to: number | null;
  label?: string;
  color: string;
}

/** BANDS: rows of "up to" value, label and colour; "+ Add band". */
function GaugeBandsEditor({ config, onChange }: IEditorProps): ReactElement {
  const bands = (Array.isArray(config.gaugeBands) ? config.gaugeBands : []) as IBand[];
  const save = (next: IBand[]) => onChange({ gaugeBands: next.length ? next : null });
  const update = (index: number, patch: Partial<IBand>) =>
    save(bands.map((band, i) => (i === index ? { ...band, ...patch } : band)));
  return (
    <div className="flex flex-col gap-2">
      {bands.map((band, index) => (
        <div key={index} className="flex flex-wrap items-center gap-2 rounded-md bg-gray-50 p-2">
          <DraftInput
            key={`t${band.to ?? ''}`}
            value={band.to === null || band.to === undefined ? '' : String(band.to)}
            numeric
            placeholder="Up to"
            ariaLabel="Band runs up to"
            className="w-24"
            onCommit={(text) => update(index, { to: text.trim() === '' ? null : Number(text) })}
          />
          <DraftInput
            key={`l${band.label ?? ''}`}
            value={band.label ?? ''}
            placeholder="Label"
            ariaLabel="Band label"
            className="w-28"
            onCommit={(text) => update(index, { label: text })}
          />
          <ColorInput value={band.color} onChange={(hex) => update(index, { color: hex })} label="Band colour" />
          <button
            type="button"
            aria-label="Remove band"
            onClick={() => save(bands.filter((_, i) => i !== index))}
            className="grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-200 hover:text-gray-800"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        </div>
      ))}
      <div>
        <Button
          size="sm"
          variant="outline"
          onClick={() => save([...bands, { to: null, label: '', color: defaultColor(bands.length) }])}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden />
          Add band
        </Button>
      </div>
    </div>
  );
}
