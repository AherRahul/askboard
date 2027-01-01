/**
 * The editor's dialogs (plan 05, 3.16, 3.19, 3.20, 3.21): "Add board filter" / "Edit board filter",
 * the refresh schedule, the version history drawer, and the unsaved-work dialogs (leave, discard, a save
 * conflict) plus a plain confirm.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { History, X } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { useBlocker } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select, Switch } from '../../shared/ui/controls';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSourceColumns, useSourceOptions } from '../charts/charts-api';
import {
  Dashboard,
  dashboardKeys,
  FilterOptions,
  restoreVersion,
  setSchedule,
  useVersions,
  VERSIONS_PAGE,
  VersionItem
} from './dashboards-api';
import {
  cardDate,
  cronOf,
  DATE_PRESETS,
  dmy,
  FILTER_TYPES,
  FilterKind,
  IDateValue,
  IEditorDoc,
  IEditorFilter,
  INumberValue,
  isEmptyValue,
  isoFromDmy,
  OFTEN_OPTIONS,
  Often,
  scheduleOf
} from './dashboards-logic';
import { filterKeyFor, makesLoop, parseOptions } from './editor-logic';

const INPUT = 'h-10 w-full rounded-md border border-gray-300 bg-white px-3 text-sm';

function Row({
  label,
  children,
  error,
  help
}: {
  label: string;
  children: ReactNode;
  error?: string | null;
  help?: ReactNode;
}): ReactElement {
  return (
    <div>
      <p className="text-sm font-semibold text-gray-800">{label}</p>
      <div className="mt-1.5">{children}</div>
      {help && <p className="mt-1 text-xs text-gray-500">{help}</p>}
      {error && <p className="mt-1 text-xs font-medium text-red-600">{error}</p>}
    </div>
  );
}

// ── Plain confirm ───────────────────────────────────────────────────────────────────────────────

export function ConfirmDialog({
  title,
  body,
  confirm,
  danger = true,
  onConfirm,
  onClose
}: {
  title: string;
  body: ReactNode;
  confirm: string;
  danger?: boolean;
  onConfirm: () => void | Promise<void>;
  onClose: () => void;
}): ReactElement {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title={title} description={typeof body === 'string' ? body : undefined} width="max-w-[28rem]">
        {typeof body !== 'string' && <div className="px-6 pt-2 text-sm text-gray-600">{body}</div>}
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            variant={danger ? 'danger' : 'primary'}
            loading={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await onConfirm();
              } finally {
                setBusy(false);
              }
            }}
          >
            {confirm}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── Filter dialog (3.16) ────────────────────────────────────────────────────────────────────────

export type OptionsFor = (filter: IEditorFilter, q: string, signal?: AbortSignal) => Promise<FilterOptions>;

interface IFilterDialogProps {
  doc: IEditorDoc;
  editing: IEditorFilter | null;
  /** datasets the dashboard's charts use, listed first */
  usedDatasets: number[];
  tileTitle: (key: string) => string;
  tabName: (tab: string | null) => string;
  optionsFor: OptionsFor;
  onSave: (filter: IEditorFilter) => void;
  onClose: () => void;
}

function recommended(type: string | undefined, temporal: boolean): FilterKind[] {
  if (temporal) return ['date_range'];
  if (type && /int|float|double|decimal|numeric|number/i.test(type))
    return ['numeric_range', 'single_value', 'multi_value'];
  return ['single_value', 'multi_value', 'search'];
}

function DefaultPicker({
  filter,
  optionsFor,
  onChange
}: {
  filter: IEditorFilter;
  optionsFor: OptionsFor;
  onChange: (value: unknown) => void;
}): ReactElement {
  const [q, setQ] = useState('');
  const search = useDebounced(q.trim(), 250);
  const [options, setOptions] = useState<unknown[] | null>(null);
  const ready = !!filter.column && !!filter.dataset_id;
  const fixed = filter.options.length > 0;
  const filterKey = JSON.stringify({ c: filter.column, d: filter.dataset_id, k: filter.kind, dep: filter.dependency });

  useEffect(() => {
    if (!ready || fixed || filter.kind === 'date_range' || filter.kind === 'numeric_range') return;
    const controller = new AbortController();
    optionsFor(filter, search, controller.signal)
      .then((reply) => setOptions(reply.options.map((option) => option.value)))
      .catch(() => !controller.signal.aborted && setOptions([]));
    return () => controller.abort();
    // filterKey stands for the fields that change the values
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterKey, search, ready, fixed]);

  if (filter.kind === 'date_range') {
    const value = (filter.default ?? {}) as IDateValue;
    return (
      <div className="space-y-2">
        <Select
          value={value.preset ?? (value.from || value.to ? '__range__' : 'all_time')}
          options={[...DATE_PRESETS, { value: '__range__', label: 'Between dates' }]}
          onChange={(preset) =>
            onChange(
              preset === 'all_time' ? null : preset === '__range__' ? { from: undefined, to: undefined } : { preset }
            )
          }
          className="h-10 text-sm"
          aria-label="Default date range"
        />
        {!value.preset && filter.default !== null && filter.default !== undefined && (
          <div className="flex gap-2">
            {(['from', 'to'] as const).map((side) => (
              <input
                key={side}
                defaultValue={dmy(value[side])}
                placeholder="dd-mm-yyyy"
                aria-label={side === 'from' ? 'From' : 'To'}
                onBlur={(event) => {
                  const iso = isoFromDmy(event.target.value);
                  onChange({ ...value, preset: undefined, [side]: iso ?? undefined });
                }}
                className={INPUT}
              />
            ))}
          </div>
        )}
      </div>
    );
  }
  if (filter.kind === 'numeric_range') {
    const value = (filter.default ?? {}) as INumberValue;
    return (
      <div className="flex gap-2">
        {(['min', 'max'] as const).map((side) => (
          <input
            key={side}
            type="number"
            defaultValue={value[side] ?? ''}
            placeholder={side === 'min' ? 'Min' : 'Max'}
            aria-label={side === 'min' ? 'Default minimum' : 'Default maximum'}
            onBlur={(event) => {
              const text = event.target.value.trim();
              const next = { ...value, [side]: text === '' ? undefined : Number(text) };
              onChange(isEmptyValue(next) ? null : next);
            }}
            className={INPUT}
          />
        ))}
      </div>
    );
  }

  const list = fixed ? filter.options : (options ?? []);
  const shown = fixed && search ? list.filter((v) => String(v).toLowerCase().includes(search.toLowerCase())) : list;
  const chosen =
    filter.default === null || filter.default === undefined
      ? []
      : Array.isArray(filter.default)
        ? filter.default
        : [filter.default];
  const single = filter.kind === 'single_value';
  if (!ready && !fixed) return <p className="text-xs text-gray-500">Add allowed values above to choose defaults.</p>;
  return (
    <div className="rounded-md border border-gray-200">
      <input
        type="search"
        value={q}
        onChange={(event) => setQ(event.target.value)}
        placeholder="Search values..."
        aria-label="Search values"
        className="h-9 w-full border-b border-gray-200 px-3 text-sm"
      />
      <div className="flex max-h-[8.5rem] flex-wrap gap-1.5 overflow-y-auto p-2">
        {options === null && !fixed ? (
          <Spinner className="h-4 w-4 text-gray-400" />
        ) : shown.length === 0 ? (
          <p className="text-xs text-gray-500">No values.</p>
        ) : (
          shown.map((value) => {
            const on = chosen.some((v) => String(v) === String(value));
            return (
              <button
                key={String(value)}
                type="button"
                aria-pressed={on}
                onClick={() => {
                  if (single) onChange(on ? null : value);
                  else {
                    const next = on ? chosen.filter((v) => String(v) !== String(value)) : [...chosen, value];
                    onChange(next.length ? next : null);
                  }
                }}
                className={clsx(
                  'rounded-full border px-2.5 py-0.5 text-xs',
                  on
                    ? 'border-blue-600 bg-blue-50 font-semibold text-blue-700'
                    : 'border-gray-200 text-gray-700 hover:border-gray-300'
                )}
              >
                {value === null ? '(empty)' : String(value)}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}

export function FilterDialog({
  doc,
  editing,
  usedDatasets,
  tileTitle,
  tabName,
  optionsFor,
  onSave,
  onClose
}: IFilterDialogProps): ReactElement {
  const datasets = useSourceOptions();
  const [filter, setFilter] = useState<IEditorFilter>(
    () =>
      editing ?? {
        key: '',
        name: '',
        kind: 'single_value',
        dataset_id: 0,
        column: '',
        default: null,
        required: false,
        hidden: false,
        locked: false,
        editable: true,
        options: [],
        searchable: true,
        dependency: null,
        targets: []
      }
  );
  const [optionsText, setOptionsText] = useState(filter.options.map(String).join(', '));
  const [tried, setTried] = useState(false);
  const columns = useSourceColumns(filter.dataset_id || null);
  const column = columns.data?.find((c) => c.column_name === filter.column);
  const rec = recommended(column?.data_type, !!column?.is_temporal);
  const set = (patch: Partial<IEditorFilter>): void => setFilter((current) => ({ ...current, ...patch }));

  const datasetOptions = useMemo(() => {
    const all = datasets.data?.data ?? [];
    const used = all.filter((d) => usedDatasets.includes(d.id));
    const rest = all.filter((d) => !usedDatasets.includes(d.id));
    return [...used, ...rest].map((d) => ({ value: String(d.id), label: d.name }));
  }, [datasets.data, usedDatasets]);

  const chartTiles = doc.items.filter((item) => item.kind === 'chart' || item.kind === 'kpi');
  const parents = doc.filters.filter((f) => f.key !== editing?.key);
  const isRange = filter.kind === 'date_range' || filter.kind === 'numeric_range';
  const errors = {
    name: filter.name.trim() ? null : 'Give the filter a name.',
    column: filter.column ? null : 'Choose a column.',
    default: filter.required && isEmptyValue(filter.default) ? 'A required filter needs a default value.' : null,
    dependency:
      filter.dependency && makesLoop(doc, filter.key || '__new__', filter.dependency)
        ? 'A filter can’t depend on itself.'
        : null
  };
  const invalid = Object.values(errors).some(Boolean);
  const nameTaken = doc.filters.some(
    (f) => f.key !== editing?.key && f.name.trim().toLowerCase() === filter.name.trim().toLowerCase()
  );

  const submit = (): void => {
    setTried(true);
    if (invalid || nameTaken) return;
    const key =
      filter.key ||
      filterKeyFor(
        filter.column,
        doc.filters.map((f) => f.key)
      );
    onSave({ ...filter, key, name: filter.name.trim(), options: isRange ? [] : parseOptions(optionsText) });
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={editing ? 'Edit board filter' : 'Add board filter'}
        width="max-w-[36rem]"
        className="max-h-[90dvh]"
      >
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-2 pb-4">
          <Row
            label="Filter name"
            error={tried ? (errors.name ?? (nameTaken ? 'Another filter has this name.' : null)) : null}
          >
            <input
              value={filter.name}
              maxLength={60}
              onChange={(event) => set({ name: event.target.value })}
              className={INPUT}
              autoFocus
              aria-label="Filter name"
            />
          </Row>
          <Row label="Dataset">
            <Select
              value={filter.dataset_id ? String(filter.dataset_id) : ''}
              placeholder="Choose a dataset"
              options={datasetOptions}
              onChange={(value) => set({ dataset_id: Number(value), column: '', default: null, options: [] })}
              className="h-10 text-sm"
              aria-label="Dataset"
            />
          </Row>
          <Row label="Column" error={tried ? errors.column : null}>
            <Select
              value={filter.column}
              placeholder={filter.dataset_id ? 'Choose a column' : 'Choose a dataset first'}
              disabled={!filter.dataset_id}
              options={(columns.data ?? []).map((c) => ({
                value: c.column_name,
                label: `${c.column_name} (${c.data_type})`
              }))}
              onChange={(value) => {
                const picked = columns.data?.find((c) => c.column_name === value);
                set({
                  column: value,
                  default: null,
                  kind: picked?.is_temporal
                    ? 'date_range'
                    : filter.kind === 'date_range'
                      ? 'single_value'
                      : filter.kind,
                  name:
                    filter.name || (picked?.label ?? value).replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())
                });
              }}
              className="h-10 text-sm"
              aria-label="Column"
            />
          </Row>
          <Row label="Filter type">
            <Select
              value={filter.kind}
              options={[
                ...FILTER_TYPES.filter((t) => rec.includes(t.kind)).map((t) => ({
                  value: t.kind,
                  label: `${t.label} (recommended)`
                })),
                ...FILTER_TYPES.filter((t) => !rec.includes(t.kind)).map((t) => ({ value: t.kind, label: t.label }))
              ]}
              onChange={(value) => set({ kind: value as FilterKind, default: null })}
              className="h-10 text-sm"
              aria-label="Filter type"
            />
          </Row>
          <Checkbox checked={filter.required} onChange={(on) => set({ required: on })}>
            Required - viewers always have a value; needs a default below.
          </Checkbox>
          {!isRange && (
            <Row label="Values it offers (leave empty to use the column's)">
              <input
                value={optionsText}
                onChange={(event) => setOptionsText(event.target.value)}
                onBlur={() => set({ options: parseOptions(optionsText) })}
                placeholder="North, South, East, West"
                className={INPUT}
              />
            </Row>
          )}
          {!isRange && (
            <Checkbox checked={filter.searchable} onChange={(on) => set({ searchable: on })}>
              Allow searching in the dropdown
            </Checkbox>
          )}
          <Row label="Default value" error={tried ? errors.default : null}>
            <DefaultPicker filter={filter} optionsFor={optionsFor} onChange={(value) => set({ default: value })} />
          </Row>
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-gray-800">Locked</p>
              <p className="text-xs text-gray-500">Viewers see this value but can&apos;t change it.</p>
            </div>
            <Switch checked={filter.locked} onChange={(on) => set({ locked: on, editable: !on })} label="Locked" />
          </div>
          <Row
            label="Depends on filter"
            help="Its values are the ones left once the parent filter is applied."
            error={errors.dependency}
          >
            <Select
              value={filter.dependency ?? '__none__'}
              options={[
                { value: '__none__', label: 'No dependency' },
                ...parents.map((f) => ({ value: f.key, label: f.name }))
              ]}
              onChange={(value) => set({ dependency: value === '__none__' ? null : value })}
              className="h-10 text-sm"
              aria-label="Depends on filter"
            />
          </Row>
          <Row label="Applies to">
            <Select
              value="dashboard"
              options={[{ value: 'dashboard', label: 'Entire board' }]}
              onChange={() => undefined}
              className="h-10 text-sm"
              aria-label="Applies to"
            />
          </Row>
          {chartTiles.length > 0 && (
            <div>
              <p className="text-sm font-semibold text-gray-800">Or choose charts:</p>
              <div className="mt-1.5 max-h-[10rem] space-y-1.5 overflow-y-auto rounded-md border border-gray-200 p-2.5">
                {chartTiles.map((item) => (
                  <Checkbox
                    key={item.item_key}
                    checked={filter.targets.includes(item.item_key)}
                    onChange={(on) =>
                      set({
                        targets: on
                          ? [...filter.targets, item.item_key]
                          : filter.targets.filter((t) => t !== item.item_key)
                      })
                    }
                  >
                    {tileTitle(item.item_key)} <span className="text-gray-400">· {tabName(item.tab)}</span>
                  </Checkbox>
                ))}
              </div>
            </div>
          )}
        </div>
        <div className="flex flex-none justify-end gap-2 border-t border-gray-200 px-6 py-4">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={!filter.name.trim() || !filter.dataset_id || !filter.column}>
            {editing ? 'Save filter' : 'Add filter'}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── Refresh schedule (3.19) ─────────────────────────────────────────────────────────────────────

function zones(fallback: string): string[] {
  const supported = (Intl as unknown as { supportedValuesOf?: (key: string) => string[] }).supportedValuesOf;
  const list = supported ? supported('timeZone') : [];
  return [...new Set(['UTC', fallback, ...list])];
}

export function ScheduleDialog({
  dashboard,
  workspaceZone,
  onSaved,
  onClose
}: {
  dashboard: Dashboard;
  workspaceZone: string;
  onSaved: (dashboard: Dashboard) => void;
  onClose: () => void;
}): ReactElement {
  const stored = dashboard.refresh_schedule as { enabled?: boolean; cron?: string | null; timezone?: string };
  const [enabled, setEnabled] = useState(stored.enabled === true);
  const [choice, setChoice] = useState(() => scheduleOf(stored.cron));
  const [zone, setZone] = useState(stored.timezone || workspaceZone || 'UTC');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const zoneList = useMemo(() => zones(workspaceZone), [workspaceZone]);

  const save = async (): Promise<void> => {
    setBusy(true);
    setError(null);
    try {
      const saved = await setSchedule(dashboard.id, {
        enabled,
        cron: enabled ? cronOf(choice) : (stored.cron ?? null),
        timezone: zone
      });
      onSaved(saved);
      onClose();
    } catch (caught) {
      setError(
        caught instanceof ApiError ? (Object.values(caught.fields)[0] ?? caught.message) : 'Couldn’t save the schedule.'
      );
    } finally {
      setBusy(false);
    }
  };

  const daily = choice.often === 'day' || choice.often === 'weekday';
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title="Refresh schedule"
        description="Keep this board current without anyone pressing refresh."
        width="max-w-[30rem]"
      >
        <div className="space-y-4 px-6 pt-2">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-gray-800">Refresh on a schedule</p>
            <Switch checked={enabled} onChange={setEnabled} label="Refresh on a schedule" />
          </div>
          <Row label="How often">
            <Select
              value={choice.often}
              options={OFTEN_OPTIONS}
              disabled={!enabled}
              onChange={(value) => setChoice({ ...choice, often: value as Often })}
              className="h-10 text-sm"
              aria-label="How often"
            />
          </Row>
          {daily && (
            <Row label="At">
              <input
                type="time"
                value={choice.at}
                disabled={!enabled}
                onChange={(event) => setChoice({ ...choice, at: event.target.value })}
                className={INPUT}
                aria-label="At"
              />
            </Row>
          )}
          {choice.often === 'custom' && (
            <Row label="Cron" help="Five fields: minute hour day month weekday. At least 15 minutes apart.">
              <input
                value={choice.cron}
                disabled={!enabled}
                onChange={(event) => setChoice({ ...choice, cron: event.target.value })}
                placeholder="0 6 * * 1-5"
                className={clsx(INPUT, 'font-mono')}
                aria-label="Cron"
              />
            </Row>
          )}
          <Row label="Time zone">
            <Select
              value={zone}
              options={zoneList.map((z) => ({ value: z, label: z }))}
              disabled={!enabled}
              onChange={setZone}
              className="h-10 text-sm"
              aria-label="Time zone"
            />
          </Row>
          {dashboard.last_refresh_status === 'failed' ? (
            <p className="rounded-md bg-red-50 px-3 py-2 text-xs text-red-700">
              Last refresh failed. The next run tries again.
            </p>
          ) : (
            dashboard.next_refresh_at &&
            stored.enabled && (
              <p className="text-xs text-gray-500">Next refresh: {cardDate(dashboard.next_refresh_at)}</p>
            )
          )}
          {error && <p className="text-xs font-medium text-red-600">{error}</p>}
        </div>
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => void save()} loading={busy}>
            Save
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── Version history (3.20) ──────────────────────────────────────────────────────────────────────

function relative(iso: string, now: number): string {
  const minutes = Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000));
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? '' : 's'} ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

function VersionRows({
  dashboardId,
  page,
  onTotal,
  onOpen,
  onRestore
}: {
  dashboardId: number;
  page: number;
  onTotal: (total: number) => void;
  onOpen: (version: VersionItem) => void;
  onRestore: (version: VersionItem) => void;
}): ReactElement {
  const versions = useVersions(dashboardId, page);
  const total = (versions.data?.meta as { total?: number } | undefined)?.total;
  useEffect(() => {
    if (typeof total === 'number') onTotal(total);
  }, [total, onTotal]);
  const now = Date.now();
  if (versions.isLoading) return <Skeleton className="h-16 w-full" />;
  return (
    <>
      {(versions.data?.data ?? []).map((version) => (
        <li key={version.version} className="px-4 py-3">
          <div className="flex items-center gap-2">
            <p className="text-sm font-bold text-gray-900">Version {version.version}</p>
            {version.is_published && (
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[0.625rem] font-bold text-emerald-700">
                Published
              </span>
            )}
            {version.is_current && (
              <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[0.625rem] font-bold text-blue-700">
                Current
              </span>
            )}
          </div>
          <p className="mt-0.5 flex items-center gap-1.5 text-xs text-gray-500">
            {version.created_by && (
              <span className="grid h-5 w-5 place-items-center rounded-full bg-gray-200 text-[0.5625rem] font-bold text-gray-700">
                {version.created_by.initials}
              </span>
            )}
            <span>{version.created_by?.name ?? 'Askboard'}</span>
            <span title={cardDate(version.created_at)}>· {relative(version.created_at, now)}</span>
          </p>
          {version.change_summary && <p className="mt-1 text-xs text-gray-600">{version.change_summary}</p>}
          <div className="mt-2 flex gap-2">
            <Button variant="outline" size="sm" onClick={() => onOpen(version)}>
              Open
            </Button>
            {!version.is_current && (
              <Button variant="ghost" size="sm" onClick={() => onRestore(version)}>
                Restore
              </Button>
            )}
          </div>
        </li>
      ))}
    </>
  );
}

export function VersionsDrawer({
  dashboardId,
  baseVersion,
  dirty,
  onOpen,
  onRestored,
  onClose
}: {
  dashboardId: number;
  baseVersion: number;
  dirty: boolean;
  onOpen: (version: VersionItem) => void;
  onRestored: (dashboard: Dashboard) => void;
  onClose: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [restoring, setRestoring] = useState<VersionItem | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (event.key === 'Escape' && !restoring) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, restoring]);

  return (
    <aside
      className="fixed inset-y-0 right-0 z-40 flex w-[24rem] max-w-full flex-col border-l border-gray-200 bg-white shadow-xl"
      aria-label="Version history"
    >
      <div className="flex flex-none items-center gap-2 border-b border-gray-200 px-4 py-3">
        <History className="h-4 w-4 text-gray-500" aria-hidden />
        <h2 className="flex-1 text-base font-bold text-gray-900">Version history</h2>
        <button
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>
      {error && <p className="mx-4 mt-3 rounded-md bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>}
      <ul className="min-h-0 flex-1 divide-y divide-gray-100 overflow-y-auto">
        {Array.from({ length: pages }, (_, index) => (
          <VersionRows
            key={index}
            dashboardId={dashboardId}
            page={index + 1}
            onTotal={setTotal}
            onOpen={onOpen}
            onRestore={setRestoring}
          />
        ))}
      </ul>
      {total > pages * VERSIONS_PAGE && (
        <div className="flex-none border-t border-gray-200 p-3">
          <Button variant="outline" size="sm" block onClick={() => setPages(pages + 1)}>
            Load older versions
          </Button>
        </div>
      )}
      {restoring && (
        <ConfirmDialog
          title={`Restore version ${restoring.version}?`}
          body={`It becomes a new version; nothing is lost.${dirty ? ' Your unsaved changes here are discarded.' : ''}`}
          confirm="Restore"
          danger={false}
          onClose={() => setRestoring(null)}
          onConfirm={async () => {
            try {
              const restored = await restoreVersion(dashboardId, restoring.version, baseVersion);
              await queryClient.invalidateQueries({ queryKey: dashboardKeys.versions(dashboardId, 1).slice(0, 3) });
              setRestoring(null);
              onRestored(restored);
            } catch (caught) {
              setRestoring(null);
              setError(caught instanceof ApiError ? caught.message : 'Couldn’t restore that version.');
            }
          }}
        />
      )}
    </aside>
  );
}

// ── Unsaved work (3.21) ─────────────────────────────────────────────────────────────────────────

export function EditorLeaveDialog({
  blocker,
  saving,
  onSave
}: {
  blocker: ReturnType<typeof useBlocker>;
  saving: boolean;
  onSave: () => Promise<boolean>;
}): ReactElement {
  return (
    <Dialog open={blocker.state === 'blocked'} onOpenChange={(open) => !open && blocker.reset?.()}>
      <DialogContent
        title="Leave without saving?"
        description="Your changes to this board haven't been saved."
        width="max-w-[30rem]"
      >
        <div className="flex flex-wrap justify-end gap-2 px-6 pt-5 pb-6">
          <DialogClose asChild>
            <Button variant="outline">Stay</Button>
          </DialogClose>
          <Button variant="danger" onClick={() => blocker.proceed?.()}>
            Discard and leave
          </Button>
          <Button
            loading={saving}
            onClick={async () => {
              if (await onSave()) blocker.proceed?.();
              else blocker.reset?.();
            }}
          >
            Save and leave
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export interface IConflict {
  version: number;
  who: string;
  at: string;
}

export function conflictOf(error: unknown): IConflict | null {
  if (!(error instanceof ApiError) || error.code !== 'version_conflict') return null;
  const details = error.details as {
    current_version?: number;
    updated_by?: { name?: string } | null;
    updated_at?: string;
  };
  return {
    version: details.current_version ?? 0,
    who: details.updated_by?.name ?? 'Someone',
    at: details.updated_at ?? new Date().toISOString()
  };
}

export function ConflictDialog({
  conflict,
  slug,
  onOverwrite,
  onClose
}: {
  conflict: IConflict;
  slug: string;
  onOverwrite: () => void;
  onClose: () => void;
}): ReactElement {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title="This board changed while you were editing"
        description={`${conflict.who} saved version ${conflict.version} ${relative(conflict.at, Date.now())}.`}
        width="max-w-[32rem]"
      >
        <div className="flex flex-wrap justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="outline" onClick={() => window.open(`/app/dashboards/${slug}`, '_blank', 'noopener')}>
            Review their version
          </Button>
          <Button onClick={onOverwrite}>Overwrite with mine</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
