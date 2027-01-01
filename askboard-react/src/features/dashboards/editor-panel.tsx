/**
 * The editor's side panel (plan 05, 3.12 to 3.15): "Add" (blocks and charts, click to add or drag onto the
 * canvas), "Selected" (the tile's position, size, title, frame and a block's own settings) and "Board"
 * (description, filters, theme, currency, cover page, auto-arrange, refresh schedule, versions).
 */
import clsx from 'clsx';
import {
  AlignLeft,
  ArrowDown,
  ArrowUp,
  Check,
  Copy,
  ExternalLink,
  Eye,
  EyeOff,
  Heading1,
  History,
  LayoutTemplate,
  Minus,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Square,
  Trash2,
  TrendingUp
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Select, Switch } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { useSourceColumns, useSourceOptions } from '../charts/charts-api';
import { boardCurrencyOf, switcherChoices } from './board-currency';
import type { IDropPayload } from './dashboard-grid';
import { useFxSummary } from './dashboards-api';
import {
  autoArrangeOf,
  BLOCK_SIZES,
  coverOf,
  FILTER_TYPES,
  IEditorDoc,
  IEditorItem,
  ItemKind
} from './dashboards-logic';
import { THEMES, themeOf } from './themes';
import { frameOf } from './tile';

/** 'parameters' is the What-if panel the ribbon's "Parameters" opens (plan 13 3.17); it has no tab of its own. */
export type PanelTab = 'add' | 'selected' | 'dashboard' | 'parameters';

export interface IChartOption {
  id: number;
  name: string;
  chart_type: string;
  dataset_id: number;
}

const HEADING = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';
const INPUT = 'h-9 w-full rounded-md border border-gray-300 bg-white px-2.5 text-sm';

function Field({ label, children, help }: { label: string; children: ReactNode; help?: string }): ReactElement {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-gray-700">{label}</span>
      <span className="mt-1 block">{children}</span>
      {help && <span className="mt-1 block text-xs text-gray-500">{help}</span>}
    </label>
  );
}

function SwitchRow({
  label,
  help,
  checked,
  onChange
}: {
  label: string;
  help?: string;
  checked: boolean;
  onChange: (on: boolean) => void;
}): ReactElement {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-800">{label}</p>
        {help && <p className="mt-0.5 text-xs text-gray-500">{help}</p>}
      </div>
      <Switch checked={checked} onChange={onChange} label={label} />
    </div>
  );
}

function Segmented<T extends string>({
  value,
  options,
  onChange,
  label
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  label: string;
}): ReactElement {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-md border border-gray-300 bg-white p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="radio"
          aria-checked={value === option.value}
          onClick={() => onChange(option.value)}
          className={clsx(
            'rounded px-3 py-1 text-xs font-semibold',
            value === option.value ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-100'
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** A number box that commits on blur or Enter, so typing "12" never lands on "1" first. */
function NumberBox({
  label,
  value,
  min,
  max,
  onCommit
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onCommit: (n: number) => void;
}): ReactElement {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const commit = (): void => {
    const n = Number(text);
    if (!Number.isFinite(n) || text.trim() === '') {
      setText(String(value));
      return;
    }
    const clamped = Math.min(Math.max(Math.round(n), min), max);
    setText(String(clamped));
    if (clamped !== value) onCommit(clamped);
  };
  return (
    <Field label={label}>
      <input
        type="number"
        min={min}
        max={max}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => event.key === 'Enter' && commit()}
        className={INPUT}
      />
    </Field>
  );
}

// ── Add (3.12) ──────────────────────────────────────────────────────────────────────────────────

const BLOCKS: { kind: ItemKind; label: string; icon: ReactElement }[] = [
  { kind: 'header', label: 'Header', icon: <Heading1 className="h-5 w-5" aria-hidden /> },
  { kind: 'text', label: 'Text', icon: <AlignLeft className="h-5 w-5" aria-hidden /> },
  { kind: 'section', label: 'Section', icon: <LayoutTemplate className="h-5 w-5" aria-hidden /> },
  { kind: 'kpi', label: 'KPI card', icon: <TrendingUp className="h-5 w-5" aria-hidden /> },
  { kind: 'divider', label: 'Divider', icon: <Minus className="h-5 w-5" aria-hidden /> },
  { kind: 'spacer', label: 'Spacer', icon: <Square className="h-5 w-5" aria-hidden /> }
];

function startDrag(
  event: React.DragEvent,
  payload: IDropPayload,
  onDrag: (payload: IDropPayload | null) => void
): void {
  // Firefox starts a drag only with some data set.
  event.dataTransfer.setData('text/plain', payload.kind);
  event.dataTransfer.effectAllowed = 'copy';
  onDrag(payload);
}

function AddPanel({
  charts,
  loading,
  onTab,
  onAdd,
  onDrag
}: {
  charts: IChartOption[];
  loading: boolean;
  onTab: Set<number>;
  onAdd: (kind: ItemKind, chartId?: number) => void;
  onDrag: (payload: IDropPayload | null) => void;
}): ReactElement {
  const [q, setQ] = useState('');
  const shown = q.trim() ? charts.filter((chart) => chart.name.toLowerCase().includes(q.trim().toLowerCase())) : charts;
  return (
    <div className="space-y-5">
      <section>
        <h3 className={HEADING}>Blocks</h3>
        <div className="mt-2 grid grid-cols-3 gap-2">
          {BLOCKS.map((block) => (
            <button
              key={block.kind}
              type="button"
              draggable
              onDragStart={(event) => startDrag(event, { kind: block.kind, ...BLOCK_SIZES[block.kind] }, onDrag)}
              onDragEnd={() => onDrag(null)}
              onClick={() => onAdd(block.kind)}
              className="flex flex-col items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-2 py-3 text-xs font-semibold text-gray-700 hover:border-blue-600 hover:text-blue-700"
            >
              {block.icon}
              {block.label}
            </button>
          ))}
        </div>
      </section>
      <section>
        <h3 className={HEADING}>Charts</h3>
        <div className="relative mt-2">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-gray-400"
            aria-hidden
          />
          <input
            type="search"
            value={q}
            onChange={(event) => setQ(event.target.value)}
            placeholder="Search charts..."
            aria-label="Search charts"
            className={clsx(INPUT, 'pl-8')}
          />
        </div>
        <div className="mt-2 space-y-1">
          {loading ? (
            <>
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
            </>
          ) : charts.length === 0 ? (
            <p className="py-3 text-sm text-gray-500">
              No charts yet.{' '}
              <a
                href="/app/charts/new/edit"
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-blue-700 hover:underline"
              >
                Create a chart
              </a>
            </p>
          ) : shown.length === 0 ? (
            <p className="py-3 text-sm text-gray-500">No charts match &quot;{q.trim()}&quot;.</p>
          ) : (
            shown.map((chart) => (
              <button
                key={chart.id}
                type="button"
                draggable
                onDragStart={(event) =>
                  startDrag(event, { kind: 'chart', chartId: chart.id, ...BLOCK_SIZES.chart }, onDrag)
                }
                onDragEnd={() => onDrag(null)}
                onClick={() => onAdd('chart', chart.id)}
                className="flex w-full items-center gap-2 rounded-md border border-transparent px-2 py-2 text-left hover:border-gray-200 hover:bg-white"
              >
                {onTab.has(chart.id) ? (
                  <Check className="h-4 w-4 flex-none text-blue-600" aria-label="On this tab" />
                ) : (
                  <Plus className="h-4 w-4 flex-none text-gray-400" aria-hidden />
                )}
                <span className="min-w-0 flex-1 truncate text-sm text-gray-800">{chart.name}</span>
                <span className="flex-none rounded bg-gray-100 px-1.5 py-0.5 text-[0.625rem] font-semibold text-gray-600">
                  {chart.chart_type}
                </span>
              </button>
            ))
          )}
        </div>
      </section>
    </div>
  );
}

// ── Selected (3.13 and 3.14) ────────────────────────────────────────────────────────────────────

const AGGREGATIONS = [
  { value: 'sum', label: 'Sum' },
  { value: 'avg', label: 'Average' },
  { value: 'count', label: 'Count' },
  { value: 'count_distinct', label: 'Count distinct' },
  { value: 'min', label: 'Min' },
  { value: 'max', label: 'Max' }
];

/** The KPI block's settings (3.13): a light Big Number that lives only in this dashboard. */
function KpiSettings({
  item,
  onConfig
}: {
  item: IEditorItem;
  onConfig: (patch: Record<string, unknown>, group?: string) => void;
}): ReactElement {
  const datasets = useSourceOptions();
  const datasetId = typeof item.config.dataset_id === 'number' ? item.config.dataset_id : null;
  const columns = useSourceColumns(datasetId);
  const chart = (item.config.chart ?? {}) as Record<string, unknown>;
  const metric = Array.isArray(chart.y) && typeof chart.y[0] === 'string' ? chart.y[0] : '';
  const aggregation = (chart.metricAggregations as Record<string, string> | undefined)?.[metric] ?? 'sum';
  const dateColumn = typeof chart.x === 'string' ? chart.x : '';
  const setChart = (patch: Record<string, unknown>, group?: string): void =>
    onConfig({ chart: { ...chart, ...patch } }, group);
  const list = columns.data ?? [];

  return (
    <div className="space-y-3">
      <Field label="Dataset">
        <Select
          value={datasetId ? String(datasetId) : ''}
          placeholder="Choose a dataset"
          options={(datasets.data?.data ?? []).map((d) => ({ value: String(d.id), label: d.name }))}
          onChange={(value) => onConfig({ dataset_id: Number(value), chart: {} })}
          className="h-9 text-sm"
          aria-label="Dataset"
        />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Metric">
          <Select
            value={metric}
            placeholder={datasetId ? 'Choose a column' : 'Choose a dataset first'}
            disabled={!datasetId}
            options={list.map((c) => ({ value: c.column_name, label: c.label || c.column_name }))}
            onChange={(value) => setChart({ y: [value], metricAggregations: { [value]: aggregation } })}
            className="h-9 text-sm"
            aria-label="Metric"
          />
        </Field>
        <Field label="Aggregation">
          <Select
            value={aggregation}
            options={AGGREGATIONS}
            disabled={!metric}
            onChange={(value) => setChart({ metricAggregations: { [metric]: value } })}
            className="h-9 text-sm"
            aria-label="Aggregation"
          />
        </Field>
      </div>
      <Field label="Label">
        <input
          value={typeof item.config.title === 'string' ? item.config.title : ''}
          maxLength={80}
          onChange={(event) =>
            onConfig(
              { title: event.target.value, chart: { ...chart, bigNumberLabel: event.target.value } },
              `kpi-label-${item.item_key}`
            )
          }
          className={INPUT}
        />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Date column">
          <Select
            value={dateColumn || '__none__'}
            disabled={!datasetId}
            options={[
              { value: '__none__', label: 'None' },
              ...list
                .filter((c) => c.is_temporal)
                .map((c) => ({ value: c.column_name, label: c.label || c.column_name }))
            ]}
            onChange={(value) =>
              setChart(
                value === '__none__'
                  ? { x: null, bigNumberComparisonMode: 'none', bigNumberShowDelta: false }
                  : { x: value, timeGrains: { [value]: 'month' } }
              )
            }
            className="h-9 text-sm"
            aria-label="Date column"
          />
        </Field>
        <Field label="Compare to">
          <Select
            value={chart.bigNumberComparisonMode === 'previous_period' ? 'previous_period' : 'none'}
            disabled={!dateColumn}
            options={[
              { value: 'none', label: 'None' },
              { value: 'previous_period', label: 'Previous period' }
            ]}
            onChange={(value) => setChart({ bigNumberComparisonMode: value, bigNumberShowDelta: value !== 'none' })}
            className="h-9 text-sm"
            aria-label="Compare to"
          />
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Format">
          <Select
            value={typeof chart.yFormat === 'string' && chart.yFormat ? chart.yFormat : 'number'}
            options={[
              { value: 'number', label: 'Number' },
              { value: 'currency', label: 'Currency' },
              { value: 'percent', label: 'Percent' },
              { value: 'compact', label: 'Compact (12K)' }
            ]}
            onChange={(value) => setChart({ yFormat: value })}
            className="h-9 text-sm"
            aria-label="Format"
          />
        </Field>
        <NumberBox
          label="Decimals"
          value={typeof chart.bigNumberDecimals === 'number' ? chart.bigNumberDecimals : 0}
          min={0}
          max={6}
          onCommit={(n) => setChart({ bigNumberDecimals: n })}
        />
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Prefix">
          <input
            value={String(chart.bigNumberPrefix ?? '')}
            maxLength={8}
            onChange={(event) => setChart({ bigNumberPrefix: event.target.value }, `kpi-prefix-${item.item_key}`)}
            className={INPUT}
          />
        </Field>
        <Field label="Suffix">
          <input
            value={String(chart.bigNumberSuffix ?? '')}
            maxLength={12}
            onChange={(event) => setChart({ bigNumberSuffix: event.target.value }, `kpi-suffix-${item.item_key}`)}
            className={INPUT}
          />
        </Field>
      </div>
      <SwitchRow
        label="Higher is better"
        checked={chart.bigNumberPositiveIsGood !== false}
        onChange={(on) => setChart({ bigNumberPositiveIsGood: on })}
      />
    </div>
  );
}

function BlockSettings({
  item,
  onConfig
}: {
  item: IEditorItem;
  onConfig: (patch: Record<string, unknown>, group?: string) => void;
}): ReactElement | null {
  const text = (key: string): string => (typeof item.config[key] === 'string' ? (item.config[key] as string) : '');
  const typing = (key: string) => (event: { target: { value: string } }) =>
    onConfig({ [key]: event.target.value }, `${key}-${item.item_key}`);
  switch (item.kind) {
    case 'header':
      return (
        <div className="space-y-3">
          <Field label="Title">
            <input value={text('title')} maxLength={120} onChange={typing('title')} className={INPUT} />
          </Field>
          <Field label="Subtitle">
            <input value={text('subtitle')} maxLength={200} onChange={typing('subtitle')} className={INPUT} />
          </Field>
          <div className="flex flex-wrap gap-4">
            <Field label="Size">
              <Segmented
                label="Size"
                value={item.config.size === 'medium' ? 'medium' : 'large'}
                options={[
                  { value: 'large', label: 'Large' },
                  { value: 'medium', label: 'Medium' }
                ]}
                onChange={(size) => onConfig({ size })}
              />
            </Field>
            <Field label="Align">
              <Segmented
                label="Align"
                value={item.config.align === 'center' ? 'center' : 'left'}
                options={[
                  { value: 'left', label: 'Left' },
                  { value: 'center', label: 'Center' }
                ]}
                onChange={(align) => onConfig({ align })}
              />
            </Field>
          </div>
        </div>
      );
    case 'text':
      return (
        <Field label="Text" help="Markdown: **bold**, *italic*, [links](https://...), lists, ### headings.">
          <textarea
            value={text('markdown')}
            maxLength={10_000}
            rows={8}
            onChange={typing('markdown')}
            className="w-full rounded-md border border-gray-300 p-2.5 font-mono text-xs"
          />
        </Field>
      );
    case 'section':
      return (
        <div className="space-y-3">
          <Field label="Title">
            <input value={text('title')} maxLength={120} onChange={typing('title')} className={INPUT} />
          </Field>
          <Field label="Description">
            <input value={text('description')} maxLength={200} onChange={typing('description')} className={INPUT} />
          </Field>
          <Field label="Color">
            <Segmented
              label="Color"
              value={item.config.color === 'neutral' ? 'neutral' : 'accent'}
              options={[
                { value: 'accent', label: 'Theme accent' },
                { value: 'neutral', label: 'Neutral' }
              ]}
              onChange={(color) => onConfig({ color })}
            />
          </Field>
        </div>
      );
    case 'divider':
      return (
        <div className="space-y-3">
          <Field label="Style">
            <Segmented
              label="Style"
              value={item.config.style === 'dashed' ? 'dashed' : 'line'}
              options={[
                { value: 'line', label: 'Line' },
                { value: 'dashed', label: 'Dashed' }
              ]}
              onChange={(style) => onConfig({ style })}
            />
          </Field>
          <Field label="Label">
            <input value={text('label')} maxLength={60} onChange={typing('label')} className={INPUT} />
          </Field>
        </div>
      );
    case 'kpi':
      return <KpiSettings item={item} onConfig={onConfig} />;
    default:
      return null;
  }
}

function SelectedPanel({
  item,
  chartName,
  onPlace,
  onItem,
  onConfig,
  onDuplicate,
  onRemove,
  onSaveAsChart
}: {
  item: IEditorItem | null;
  chartName: string | null;
  onPlace: (box: { x: number; y: number; w: number; h: number }) => void;
  onItem: (patch: Partial<IEditorItem>, group?: string) => void;
  onConfig: (patch: Record<string, unknown>, group?: string) => void;
  onDuplicate: () => void;
  onRemove: () => void;
  /** KPI blocks: "Save as chart" turns it into a saved Big Number chart */
  onSaveAsChart?: () => void;
}): ReactElement {
  if (!item) return <p className="py-6 text-center text-sm text-gray-500">Select a tile on the canvas to change it.</p>;
  const frame = frameOf(item.config);
  const isData = item.kind === 'chart' || item.kind === 'kpi';
  const box = { x: item.x, y: item.y, w: item.w, h: item.h };
  return (
    <div className="space-y-5">
      <fieldset className="rounded-lg border border-gray-200 p-3">
        <legend className="px-1 text-xs font-bold text-gray-700">Grid position and size</legend>
        <p className="text-xs text-gray-500">A tile that would overlap another is moved to the closest open spot.</p>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <NumberBox
            label="Column"
            value={item.x + 1}
            min={1}
            max={12}
            onCommit={(n) => onPlace({ ...box, x: n - 1 })}
          />
          <NumberBox label="Row" value={item.y + 1} min={1} max={999} onCommit={(n) => onPlace({ ...box, y: n - 1 })} />
          <NumberBox
            label="Width"
            value={item.w}
            min={1}
            max={13 - (item.x + 1)}
            onCommit={(n) => onPlace({ ...box, w: n })}
          />
          <NumberBox label="Height" value={item.h} min={1} max={40} onCommit={(n) => onPlace({ ...box, h: n })} />
        </div>
      </fieldset>

      {item.kind === 'chart' && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <p className="min-w-0 truncate text-sm font-bold text-gray-900">{chartName ?? 'Deleted chart'}</p>
            {item.chart_id && (
              <a
                href={`/app/charts/${item.chart_id}/edit`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex flex-none items-center gap-1 text-xs font-semibold text-blue-700 hover:underline"
              >
                Edit chart
                <ExternalLink className="h-3.5 w-3.5" aria-hidden />
              </a>
            )}
          </div>
          <Field label="Title on this board">
            <input
              value={item.title_override ?? chartName ?? ''}
              maxLength={120}
              onChange={(event) => {
                const value = event.target.value;
                onItem({ title_override: value && value !== chartName ? value : null }, `title-${item.item_key}`);
              }}
              className={INPUT}
            />
          </Field>
        </div>
      )}
      {(isData || item.kind === 'text') && (
        <Field label="Description">
          <input
            value={typeof item.config.description === 'string' ? item.config.description : ''}
            maxLength={500}
            onChange={(event) => onConfig({ description: event.target.value }, `description-${item.item_key}`)}
            className={INPUT}
          />
        </Field>
      )}

      {item.kind !== 'chart' && <BlockSettings item={item} onConfig={onConfig} />}
      {item.kind === 'kpi' && onSaveAsChart && (
        <Button
          variant="outline"
          size="sm"
          disabled={typeof item.config.dataset_id !== 'number'}
          onClick={onSaveAsChart}
        >
          Save as chart
        </Button>
      )}

      <div className="space-y-3 border-t border-gray-200 pt-4">
        {isData && (
          <SwitchRow label="Show the title" checked={frame.showTitle} onChange={(on) => onConfig({ show_title: on })} />
        )}
        <SwitchRow
          label="Border"
          checked={item.config.border === undefined ? isData || item.kind === 'text' : item.config.border !== false}
          onChange={(on) => onConfig({ border: on })}
        />
        <Field label="Padding">
          <Segmented
            label="Padding"
            value={frame.padding}
            options={[
              { value: 'none', label: 'None' },
              { value: 'small', label: 'Small' },
              { value: 'medium', label: 'Medium' }
            ]}
            onChange={(padding) => onConfig({ padding })}
          />
        </Field>
        <Field label="Background">
          <span className="flex items-center gap-2">
            <input
              type="color"
              value={frame.background ?? '#ffffff'}
              onChange={(event) => onConfig({ background: event.target.value }, `background-${item.item_key}`)}
              aria-label="Background colour"
              className="h-8 w-10 cursor-pointer rounded border border-gray-300"
            />
            {frame.background ? (
              <button
                type="button"
                onClick={() => onConfig({ background: null })}
                className="text-xs font-semibold text-blue-700 hover:underline"
              >
                Use the theme&apos;s
              </button>
            ) : (
              <span className="text-xs text-gray-500">The theme&apos;s</span>
            )}
          </span>
        </Field>
      </div>

      <div className="flex gap-2 border-t border-gray-200 pt-4">
        <Button variant="outline" size="sm" onClick={onDuplicate}>
          <Copy className="h-4 w-4" aria-hidden />
          Duplicate
        </Button>
        <Button variant="outline" size="sm" onClick={onRemove} className="border-red-300 text-red-600 hover:bg-red-50">
          <Trash2 className="h-4 w-4" aria-hidden />
          Remove
        </Button>
      </div>
    </div>
  );
}

// ── Board (3.15) ────────────────────────────────────────────────────────────────────────────────

function ThemeCard({
  themeKey,
  active,
  onPick
}: {
  themeKey: string;
  active: boolean;
  onPick: () => void;
}): ReactElement {
  const theme = themeOf(themeKey);
  return (
    <button
      type="button"
      onClick={onPick}
      aria-pressed={active}
      className={clsx(
        'flex min-w-0 flex-col rounded-lg border p-2 text-left transition-colors',
        active ? 'border-blue-600 ring-1 ring-blue-600' : 'border-gray-200 hover:border-gray-300'
      )}
    >
      <span className="flex items-center gap-1">
        <span className="min-w-0 flex-1 truncate text-xs font-bold text-gray-900">{theme.name}</span>
        {active ? (
          <Check className="h-3.5 w-3.5 flex-none text-blue-600" aria-label="Active" />
        ) : (
          <span className="flex-none rounded bg-gray-100 px-1 text-[0.5625rem] font-bold text-gray-500">LIGHT</span>
        )}
      </span>
      <span className="mt-0.5 truncate text-[0.6875rem] text-gray-500" title={theme.description}>
        {theme.description}
      </span>
      {/* A small preview: the canvas, three bars in the series colours and a chip in the accent. */}
      <span className="mt-1.5 flex h-8 items-end gap-1 rounded p-1" style={{ background: theme.canvas }}>
        {[0.55, 0.9, 0.7].map((height, index) => (
          <span
            key={index}
            className="w-2 rounded-sm"
            style={{ height: `${height * 100}%`, background: theme.series[index] }}
          />
        ))}
        <span
          className="ml-auto self-center rounded-full px-1.5 text-[0.5rem] font-bold"
          style={{ background: theme.accentSoft, color: theme.accentInk }}
        >
          All
        </span>
      </span>
    </button>
  );
}

/** The Select's value for "no board default" (Radix Select items can't use an empty value). */
const EACH_CHART = 'each-chart';

/**
 * The board's default currency (`settings.currency`): every converted amount on the board is shown in it,
 * unless the viewer picks another with the board's switcher. Without one, each chart uses its own "Show
 * amounts in", else the workspace currency. The choices are the currencies the workspace can convert into
 * (`GET /fx`); with no exchange rates there is nothing to pick, and the hint says where rates are added.
 */
function BoardCurrency({
  current,
  onPick
}: {
  current: string | null;
  onPick: (currency: string | null) => void;
}): ReactElement {
  const fx = useFxSummary();
  const choices = switcherChoices(fx.data);
  // A default whose rates were since removed still shows, so the field never reads blank.
  const listed =
    current && !choices.some((choice) => choice.code === current) ? [{ code: current, name: current }] : [];
  const workspace = fx.data?.workspace_currency;
  const options = [
    { value: EACH_CHART, label: "Each chart's own setting" },
    ...[...choices, ...listed].map((choice) => ({ value: choice.code, label: `${choice.code} - ${choice.name}` }))
  ];
  const noRates = choices.length <= 1;
  return (
    <section>
      <h3 className={HEADING}>Currency</h3>
      <div className="mt-2">
        <Select
          value={current ?? EACH_CHART}
          options={options}
          onChange={(value) => onPick(value === EACH_CHART ? null : value)}
          disabled={noRates && !current}
          aria-label="Board currency"
          className="h-9 text-sm"
        />
      </div>
      <p className="mt-1.5 text-xs text-gray-500">
        {noRates
          ? 'To show this board in another currency, add exchange rates in Settings, under Currencies & exchange rates.'
          : current
            ? `Money columns tagged with a currency are converted into ${current}. Viewers can still switch it.`
            : `Each chart shows its own "Show amounts in" currency, else the workspace currency${workspace ? ` (${workspace})` : ''}.`}
      </p>
    </section>
  );
}

function DashboardPanel({
  doc,
  onDoc,
  onAddFilter,
  onEditFilter,
  onRemoveFilter,
  onMoveFilter,
  onToggleHidden,
  onSchedule,
  onVersions
}: {
  doc: IEditorDoc;
  onDoc: (
    patch: {
      description?: string | null;
      theme?: string;
      cover?: Record<string, unknown>;
      autoArrange?: boolean;
      /** the board's default currency (`settings.currency`); null clears it */
      currency?: string | null;
    },
    group?: string
  ) => void;
  onAddFilter: () => void;
  onEditFilter: (key: string) => void;
  onRemoveFilter: (key: string) => void;
  onMoveFilter: (key: string, by: -1 | 1) => void;
  onToggleHidden: (key: string) => void;
  onSchedule: () => void;
  onVersions: () => void;
}): ReactElement {
  const active = themeOf(doc.settings.theme);
  const cover = coverOf(doc.settings);
  const icon =
    'grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-100 hover:text-gray-900 disabled:opacity-30 disabled:hover:bg-transparent';
  return (
    <div className="space-y-6">
      <Field label="Description">
        <textarea
          value={doc.description ?? ''}
          maxLength={2000}
          rows={3}
          onChange={(event) => onDoc({ description: event.target.value || null }, 'description')}
          className="w-full resize-y rounded-md border border-gray-300 p-2.5 text-sm"
        />
      </Field>

      <section>
        <div className="flex items-center justify-between">
          <h3 className={HEADING}>Filters</h3>
          <button
            type="button"
            onClick={onAddFilter}
            className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden />
            Add filter
          </button>
        </div>
        {doc.filters.length === 0 ? (
          <p className="mt-2 rounded-lg bg-gray-100 px-3 py-3 text-xs text-gray-500">
            No filters yet. Add one so viewers can narrow down the charts.
          </p>
        ) : (
          <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
            {doc.filters.map((filter, index) => (
              <li key={filter.key} className="flex items-center gap-1 px-2.5 py-2">
                <span className="min-w-0 flex-1">
                  <span
                    className={clsx(
                      'block truncate text-sm font-semibold',
                      filter.hidden ? 'text-gray-400' : 'text-gray-900'
                    )}
                  >
                    {filter.name}
                  </span>
                  <span className="block truncate text-xs text-gray-500">
                    {filter.column} · {FILTER_TYPES.find((t) => t.kind === filter.kind)?.ui ?? filter.kind}
                  </span>
                </span>
                <button
                  type="button"
                  aria-label={`Move ${filter.name} up`}
                  disabled={index === 0}
                  onClick={() => onMoveFilter(filter.key, -1)}
                  className={icon}
                >
                  <ArrowUp className="h-3.5 w-3.5" aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label={`Move ${filter.name} down`}
                  disabled={index === doc.filters.length - 1}
                  onClick={() => onMoveFilter(filter.key, 1)}
                  className={icon}
                >
                  <ArrowDown className="h-3.5 w-3.5" aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label={filter.hidden ? `Show ${filter.name} to viewers` : `Hide ${filter.name} from viewers`}
                  onClick={() => onToggleHidden(filter.key)}
                  className={icon}
                >
                  {filter.hidden ? (
                    <EyeOff className="h-3.5 w-3.5" aria-hidden />
                  ) : (
                    <Eye className="h-3.5 w-3.5" aria-hidden />
                  )}
                </button>
                <button
                  type="button"
                  aria-label={`Edit ${filter.name}`}
                  onClick={() => onEditFilter(filter.key)}
                  className={icon}
                >
                  <Pencil className="h-3.5 w-3.5" aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label={`Remove ${filter.name}`}
                  onClick={() => onRemoveFilter(filter.key)}
                  className={clsx(icon, 'hover:text-red-600')}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3 className={HEADING}>Theme</h3>
        <div className="mt-2 flex items-start gap-2">
          <Sparkles className="mt-0.5 h-4 w-4 flex-none text-blue-600" aria-hidden />
          <div>
            <p className="text-sm font-bold text-gray-900">Board themes</p>
            <p className="text-xs text-gray-500">
              Active: {active.name} · {THEMES.length} light themes
            </p>
          </div>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          {THEMES.map((theme) => (
            <ThemeCard
              key={theme.key}
              themeKey={theme.key}
              active={theme.key === active.key}
              onPick={() => onDoc({ theme: theme.key })}
            />
          ))}
        </div>
        <p className="mt-2 flex justify-between text-[0.6875rem] text-gray-500">
          <span>Themes style layout, filters, KPIs, frames &amp; charts</span>
          <span>{THEMES.length} available</span>
        </p>
      </section>

      <BoardCurrency current={boardCurrencyOf(doc.settings)} onPick={(currency) => onDoc({ currency })} />

      <section className="space-y-4">
        <SwitchRow
          label="Cover page"
          help="A first page ahead of the tabs, with the title, subtitle and a list of the tabs."
          checked={cover.enabled}
          onChange={(on) => onDoc({ cover: { enabled: on } })}
        />
        {cover.enabled && (
          <div className="space-y-3 rounded-lg border border-gray-200 p-3">
            <Field label="Subtitle">
              <input
                value={cover.subtitle}
                maxLength={200}
                onChange={(event) => onDoc({ cover: { subtitle: event.target.value } }, 'cover-subtitle')}
                className={INPUT}
                placeholder="The description, when empty"
              />
            </Field>
            <SwitchRow
              label="Show the agenda"
              checked={cover.showAgenda}
              onChange={(on) => onDoc({ cover: { show_agenda: on } })}
            />
          </div>
        )}
        <SwitchRow
          label="Auto-arrange tiles"
          help="While you drag, tiles slide up into empty space. When off, a tile can only be dropped where it fits."
          checked={autoArrangeOf(doc.settings)}
          onChange={(on) => onDoc({ autoArrange: on })}
        />
      </section>

      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={onSchedule}>
          <RefreshCw className="h-4 w-4" aria-hidden />
          Refresh schedule
        </Button>
        <Button variant="outline" size="sm" onClick={onVersions}>
          <History className="h-4 w-4" aria-hidden />
          Versions
        </Button>
      </div>
    </div>
  );
}

// ── The panel ───────────────────────────────────────────────────────────────────────────────────

export interface IEditorPanelProps {
  tab: PanelTab;
  onTab: (tab: PanelTab) => void;
  add: Parameters<typeof AddPanel>[0];
  selected: Parameters<typeof SelectedPanel>[0];
  dashboard: Parameters<typeof DashboardPanel>[0];
  /** the What-if parameters panel, shown in place of the tabs while it's open */
  parameters?: ReactNode;
}

export function EditorPanel({ tab, onTab, add, selected, dashboard, parameters }: IEditorPanelProps): ReactElement {
  if (tab === 'parameters' && parameters)
    return (
      <aside
        className="flex w-[20rem] flex-none flex-col border-l border-gray-200 bg-gray-50"
        aria-label="Editor panel"
      >
        {parameters}
      </aside>
    );
  const tabs: { key: PanelTab; label: string }[] = [
    { key: 'add', label: 'Add' },
    { key: 'selected', label: 'Selected' },
    { key: 'dashboard', label: 'Board' }
  ];
  return (
    <aside className="flex w-[20rem] flex-none flex-col border-l border-gray-200 bg-gray-50" aria-label="Editor panel">
      <div role="tablist" className="flex flex-none gap-4 border-b border-gray-200 bg-white px-4">
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={tab === item.key}
            onClick={() => onTab(item.key)}
            className={clsx(
              '-mb-px border-b-2 py-2.5 text-sm font-semibold',
              tab === item.key
                ? 'border-blue-600 text-blue-700'
                : 'border-transparent text-gray-500 hover:text-gray-800'
            )}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {tab === 'add' && <AddPanel {...add} />}
        {tab === 'selected' && <SelectedPanel {...selected} />}
        {tab === 'dashboard' && <DashboardPanel {...dashboard} />}
      </div>
    </aside>
  );
}
