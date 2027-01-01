/**
 * The chart editor (plan 04, 3.3 to 3.11) at `/app/charts/new/edit?chart_type=<key>[&dataset_id=<id>]`
 * and `/app/charts/<id>/edit`.
 *
 * - Header: back, the title, undo and redo, the save state, the checks ("2 to fix" / "Ready to save"),
 *   the usage chip, "Add to board", "Discard changes", Save.
 * - Three panes: the chart source and its columns; VISUALIZATION TYPE with the DATA and CUSTOMIZE tabs;
 *   the preview. Drag handles between them change their widths, remembered per person.
 *
 * Every change runs `validate` 300 ms after the last one; when nothing needs fixing, the preview runs,
 * but only when a part of the config that changes the query moved (querySignature). Drawing changes
 * redraw the last reply straight away.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  LayoutGrid,
  Layers,
  Redo2,
  Save,
  Search,
  TriangleAlert,
  Undo2
} from 'lucide-react';
import {
  CSSProperties,
  PointerEvent as ReactPointerEvent,
  ReactElement,
  ReactNode,
  useEffect,
  useMemo,
  useRef,
  useState
} from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { LeaveDialog, useLeaveGuard } from '../../shared/ui/unsaved';
import { useDashboardPicker } from '../dashboards/dashboards-api';
import { DATASETS_KEY } from '../datasets/datasets-api';
import { useSession } from '../session/session';
import { usePreferences } from '../shell/app-layout';
import { ChartTypeIcon } from './chart-illustrations';
import ChartPicker from './chart-picker';
import {
  Chart,
  chartData,
  ChartConfig,
  chartKeys,
  CHARTS_KEY,
  ChartType,
  Checks,
  createChart,
  previewChart,
  saveFieldOnDataset,
  updateChart,
  useChart,
  useChartTypes,
  useCurrencyOptions,
  useSourceColumns,
  useSourceMetrics,
  useSourceOptions,
  validateChart
} from './charts-api';
import {
  calculatedFieldsOf,
  defaultDateFilter,
  errorCount,
  fieldsFrom,
  filtersOf,
  HISTORY_LIMIT,
  keepKnownColumns,
  placedColumns,
  querySignature,
  SaveState,
  saveStateText,
  slotValues,
  stableKey,
  switchType,
  untitled,
  usedText,
  visibleSlots,
  cantMake,
  FILL_IN,
  waitingNotice,
  type IWaitingNotice,
  withoutEmptyFilters,
  withShownGrains
} from './charts-logic';
import CustomizeTab from './customize-tab';
import { CalculatedFieldDialog, ColumnsPane, PANE_LABEL } from './editor-columns';
import DataTab from './editor-data';
import PreviewPane, { IPreviewState } from './editor-preview';

// ── The route ───────────────────────────────────────────────────────────────────────────────────

function CenteredNote({ title, children }: { title: string; children?: ReactNode }): ReactElement {
  return (
    <div className="grid flex-1 place-items-center p-6">
      <div className="max-w-sm text-center">
        <p className="text-base font-bold text-gray-900">{title}</p>
        {children}
      </div>
    </div>
  );
}

/**
 * Loads the registry and, for a saved chart, the chart. A new chart's first save replaces the address
 * with its id; the editor stays mounted through that (same key), so nothing on screen resets.
 */
export default function ChartEditorPage(): ReactElement {
  const { id = 'new' } = useParams();
  const isNew = id === 'new';
  const chartId = isNew ? null : Number(id);
  const valid = isNew || (Number.isInteger(chartId) && (chartId ?? 0) > 0);
  const types = useChartTypes();
  const chart = useChart(valid ? chartId : null);
  const created = useRef<number | null>(null);
  const key = useRef(id);
  if (id !== key.current && !(created.current !== null && Number(id) === created.current)) key.current = id;

  if (!valid) {
    return (
      <CenteredNote title="Chart not found.">
        <Link to="/app/charts" className="mt-2 inline-block text-sm font-semibold text-blue-600">
          Back to charts
        </Link>
      </CenteredNote>
    );
  }
  if (types.isError || chart.isError) {
    const error = types.error ?? chart.error;
    const notFound = error instanceof ApiError && error.status === 404;
    return (
      <CenteredNote title={notFound ? 'Chart not found.' : 'This chart couldn’t open.'}>
        {!notFound && <p className="mt-1 text-sm text-gray-600">{error?.message}</p>}
        <Link to="/app/charts" className="mt-3 inline-block text-sm font-semibold text-blue-600">
          Back to charts
        </Link>
      </CenteredNote>
    );
  }
  if (!types.data || (!isNew && !chart.data)) {
    return (
      <div className="grid flex-1 place-items-center">
        <Spinner className="h-6 w-6 text-blue-600" />
      </div>
    );
  }
  return (
    <ChartEditor
      key={key.current}
      types={types.data}
      chart={isNew ? null : (chart.data ?? null)}
      onCreated={(newId) => {
        created.current = newId;
      }}
    />
  );
}

// ── The editor ──────────────────────────────────────────────────────────────────────────────────

interface IDraft {
  name: string;
  chartType: string;
  datasetId: number | null;
  config: ChartConfig;
}

type Tab = 'data' | 'customize';

const draftOf = (chart: Chart): IDraft => ({
  name: chart.name,
  chartType: chart.chart_type,
  datasetId: chart.dataset_id,
  config: chart.config
});

/** Pane widths in px, remembered per person in this browser (3.3). */
function usePaneWidths(
  userId: number
): [{ left: number; middle: number }, (next: { left: number; middle: number }) => void] {
  const storageKey = `dataviz.charts.panes.${userId}`;
  const [widths, setWidths] = useState(() => {
    try {
      const stored = JSON.parse(localStorage.getItem(storageKey) ?? 'null') as {
        left?: number;
        middle?: number;
      } | null;
      return { left: stored?.left ?? 216, middle: stored?.middle ?? 300 };
    } catch {
      return { left: 216, middle: 300 };
    }
  });
  const change = (next: { left: number; middle: number }): void => {
    setWidths(next);
    localStorage.setItem(storageKey, JSON.stringify(next));
  };
  return [widths, change];
}

function ResizeHandle({ onDrag, label }: { onDrag: (dx: number) => void; label: string }): ReactElement {
  const start = useRef<number | null>(null);
  const down = (event: ReactPointerEvent<HTMLDivElement>): void => {
    start.current = event.clientX;
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const move = (event: ReactPointerEvent<HTMLDivElement>): void => {
    if (start.current === null) return;
    onDrag(event.clientX - start.current);
    start.current = event.clientX;
  };
  const up = (): void => {
    start.current = null;
  };
  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
      className="group relative hidden w-px flex-none cursor-col-resize bg-gray-200 md:block"
    >
      <span className="absolute inset-y-0 -left-1 w-2 group-hover:bg-blue-600/20" />
    </div>
  );
}

function isTextField(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null;
  if (!element) return false;
  return element.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(element.tagName);
}

function ChartEditor({
  types,
  chart,
  onCreated
}: {
  types: ChartType[];
  chart: Chart | null;
  onCreated: (id: number) => void;
}): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const { me, can } = useSession();
  const prefs = usePreferences().data;
  // "Show amounts in" lists every currency (the CUSTOMIZE tab's VALUE FORMAT).
  const currencyOptions = useCurrencyOptions();
  const readOnly = !can('charts.manage');
  const byKey = (key: string): ChartType | undefined => types.find((item) => item.key === key);

  // ── The draft, its history and the last saved state ──
  const startedNew = useRef(chart === null).current;
  const urlDataset = Number(params.get('dataset_id'));
  const locked = startedNew && Number.isInteger(urlDataset) && urlDataset > 0;
  const [initial] = useState<IDraft>(() => {
    if (chart) return draftOf(chart);
    const type = byKey(params.get('chart_type') ?? '') ?? byKey('table') ?? types[0];
    return {
      name: untitled(type),
      chartType: type.key,
      datasetId: locked ? urlDataset : null,
      config: { ...type.initial }
    };
  });
  const [draft, setDraft] = useState<IDraft>(initial);
  const [baseline, setBaseline] = useState<IDraft>(initial);
  const [past, setPast] = useState<IDraft[]>([]);
  const [future, setFuture] = useState<IDraft[]>([]);
  const lastPush = useRef<{ tag: string; at: number } | null>(null);
  const [saved, setSaved] = useState<Chart | null>(chart);
  const [saving, setSaving] = useState(false);
  const [pendingPath, setPendingPath] = useState<string | null>(null);
  const type = byKey(draft.chartType) ?? types[0];
  const dirty = stableKey(draft) !== stableKey(baseline);

  /** One undo step; changes tagged alike within a second (typing a title) share one. */
  const apply = (next: IDraft, tag?: string): void => {
    const now = Date.now();
    const joins = tag !== undefined && lastPush.current?.tag === tag && now - lastPush.current.at < 1000;
    if (!joins) {
      setPast((items) => [...items, draft].slice(-HISTORY_LIMIT));
      setFuture([]);
    }
    lastPush.current = tag === undefined ? null : { tag, at: now };
    setDraft(next);
  };
  const setConfig = (config: ChartConfig, tag?: string): void => apply({ ...draft, config }, tag);

  const undo = (): void => {
    const previous = past[past.length - 1];
    if (!previous) return;
    setPast(past.slice(0, -1));
    setFuture([draft, ...future]);
    lastPush.current = null;
    setDraft(previous);
  };
  const redo = (): void => {
    const next = future[0];
    if (!next) return;
    setFuture(future.slice(1));
    setPast([...past, draft]);
    lastPush.current = null;
    setDraft(next);
  };

  // ── The source and its fields ──
  const sources = useSourceOptions();
  const sourceList = sources.data?.data;
  const columns = useSourceColumns(draft.datasetId);
  const metrics = useSourceMetrics(draft.datasetId);
  const fields = useMemo(
    () =>
      columns.data && metrics.data
        ? fieldsFrom(columns.data, metrics.data, calculatedFieldsOf(draft.config))
        : undefined,
    [columns.data, metrics.data, draft.config]
  );
  const datasetName =
    sourceList?.find((item) => item.id === draft.datasetId)?.name ??
    (saved && saved.dataset_id === draft.datasetId ? saved.dataset_name : null);

  // A new chart starts on the first dataset of the list (3.3) unless the address names one.
  useEffect(() => {
    if (!startedNew || draft.datasetId !== null || !sourceList?.length) return;
    const first = sourceList[0].id;
    setDraft((current) => ({ ...current, datasetId: first }));
    setBaseline((current) => ({ ...current, datasetId: first }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceList]);

  // A new chart gets the automatic date filter card once its source's columns are known (3.6).
  const seededFor = useRef<number | null>(null);
  useEffect(() => {
    if (!startedNew || !fields || !columns.data || draft.datasetId === null) return;
    if (seededFor.current === draft.datasetId) return;
    seededFor.current = draft.datasetId;
    if (filtersOf(draft.config).some((filter) => filter.op === 'date_range')) return;
    const defaultDate = columns.data.find((column) => column.default_datetime)?.column_name ?? null;
    const auto = defaultDateFilter(fields, defaultDate);
    if (!auto) return;
    const add = (current: IDraft): IDraft => ({
      ...current,
      config: { ...current.config, filters: [...filtersOf(current.config), auto] }
    });
    if (!dirty) setBaseline(add);
    setDraft(add);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fields, draft.datasetId]);

  /**
   * A new source keeps the slots whose columns it has and empties the rest (4.11). The switch is one undo
   * step; the pruning follows once the new source's columns have loaded.
   */
  const pruneFor = useRef<number | null>(null);
  const changeSource = (id: number): void => {
    if (id === draft.datasetId) return;
    pruneFor.current = id;
    apply({ ...draft, datasetId: id });
  };
  useEffect(() => {
    if (pruneFor.current === null || pruneFor.current !== draft.datasetId || !fields) return;
    pruneFor.current = null;
    const names = new Set(fields.map((field) => field.name));
    const kept = keepKnownColumns(type, draft.config, names);
    if (stableKey(kept) !== stableKey(draft.config)) setDraft((current) => ({ ...current, config: kept }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fields, draft.datasetId]);

  // ── Checks (validate) ──
  const queryKey = stableKey([draft.datasetId, draft.chartType, draft.config]);
  const [settled, setSettled] = useState(queryKey);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(queryKey), 300);
    return () => window.clearTimeout(timer);
  }, [queryKey]);
  const [checks, setChecks] = useState<{ key: string; value: Checks } | null>(null);

  useEffect(() => {
    if (readOnly) return;
    const [datasetId, chartType, config] = JSON.parse(settled) as [number | null, string, ChartConfig];
    if (datasetId === null) return;
    const controller = new AbortController();
    validateChart(datasetId, chartType, config, controller.signal)
      .then((value) => setChecks({ key: settled, value }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof Error ? error.message : String(error);
        setChecks({
          key: settled,
          value: {
            valid: false,
            issues: [{ path: '', code: 'check_failed', message, severity: 'error' }],
            warnings: []
          }
        });
      });
    return () => controller.abort();
  }, [settled, readOnly]);

  const issues = checks?.value.issues ?? [];
  const errors = errorCount(issues);

  // ── The preview ──
  const [preview, setPreview] = useState<IPreviewState>({
    status: chart ? 'loading' : 'waiting',
    reply: null,
    error: null
  });
  const lastRun = useRef('');
  const [refreshes, setRefreshes] = useState(0);
  const force = useRef(false);

  useEffect(() => {
    if (readOnly || !checks || checks.key !== settled || !fields) return;
    if (errorCount(checks.value.issues) > 0) {
      lastRun.current = '';
      setPreview({ status: 'waiting', reply: null, error: null });
      return;
    }
    const [datasetId, chartType, config] = JSON.parse(settled) as [number, string, ChartConfig];
    const runType = byKey(chartType);
    if (!runType) return;
    const body = withShownGrains(runType, withoutEmptyFilters(config), fields);
    const signature = stableKey([datasetId, chartType, querySignature(runType, body), body.timeGrains, refreshes]);
    if (signature === lastRun.current) return;
    lastRun.current = signature;
    const forceRefresh = force.current;
    force.current = false;
    const controller = new AbortController();
    let done = false;
    setPreview((current) => ({ status: 'loading', reply: current.reply, error: null }));
    previewChart({ datasetId, chartType, config: body, rowLimit: runType.row_limit, forceRefresh }, controller.signal)
      .then((reply) => {
        done = true;
        setPreview({ status: 'ready', reply, error: null });
      })
      .catch((error: unknown) => {
        done = true;
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 422 && error.code === 'invalid_chart_config') {
          // The server's reason ("Add a field to see the chart.", a column it can't use) is the notice.
          setPreview({ status: 'waiting', reply: null, error });
        } else {
          setPreview((current) => ({
            status: 'error',
            reply: current.reply,
            error: error instanceof Error ? error : new Error(String(error))
          }));
        }
      });
    return () => {
      if (done) return;
      controller.abort();
      lastRun.current = '';
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checks, settled, fields, refreshes, readOnly]);

  // Members who can't edit see the saved chart through `POST /charts/{id}/data` (4.13).
  useEffect(() => {
    if (!readOnly || !saved) return;
    const controller = new AbortController();
    const forceRefresh = force.current;
    force.current = false;
    setPreview((current) => ({ status: 'loading', reply: current.reply, error: null }));
    chartData(saved.id, forceRefresh, controller.signal)
      .then((reply) => setPreview({ status: 'ready', reply, error: null }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setPreview((current) => ({
          status: 'error',
          reply: current.reply,
          error: error instanceof Error ? error : new Error(String(error))
        }));
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [readOnly, saved?.id, refreshes]);

  const refresh = (): void => {
    force.current = true;
    setRefreshes((count) => count + 1);
  };

  let waiting: IWaitingNotice = waitingNotice(type, draft.config, checks?.key === queryKey ? issues : undefined);
  if (draft.datasetId === null) {
    const line =
      sourceList && sourceList.length === 0 ? 'Create a dataset first, then chart it.' : 'Choose a chart source.';
    waiting = { title: FILL_IN, lines: [line] };
  } else if (preview.status === 'waiting' && preview.error && waiting.title === FILL_IN) {
    // The checks passed but the preview was refused: say why, in the server's words.
    waiting = { title: cantMake(type), lines: [preview.error.message] };
  }

  // ── Saving (3.11) ──
  const [checksOpen, setChecksOpen] = useState(false);
  const [tab, setTab] = useState<Tab>('data');
  const [flash, setFlash] = useState<{ key: string; at: number } | null>(null);

  const save = async (): Promise<Chart | null> => {
    if (readOnly || saving || draft.datasetId === null) return null;
    setSaving(true);
    try {
      const current = await validateChart(draft.datasetId, draft.chartType, draft.config);
      setChecks({ key: queryKey, value: current });
      if (errorCount(current.issues) > 0) {
        setChecksOpen(true);
        return null;
      }
      const body = {
        name: draft.name.trim() || untitled(type),
        chart_type: draft.chartType,
        dataset_id: draft.datasetId,
        config: draft.config
      };
      const result = saved ? await updateChart(saved.id, body) : await createChart({ ...body, cache_timeout: -1 });
      const next = draftOf(result);
      setDraft(next);
      setBaseline(next);
      setPast([]);
      setFuture([]);
      setSaved(result);
      queryClient.setQueryData(chartKeys.one(result.id), result);
      void queryClient.invalidateQueries({ queryKey: chartKeys.stats });
      void queryClient.invalidateQueries({ queryKey: [...CHARTS_KEY, 'list'] });
      void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
      toast.action('Chart saved', { label: 'Back to charts', onClick: () => navigate('/app/charts') });
      if (!saved) {
        onCreated(result.id);
        setPendingPath(`/app/charts/${result.id}/edit`);
      }
      return result;
    } catch (error) {
      toast.error(error);
      return null;
    } finally {
      setSaving(false);
    }
  };

  const discard = (): void => {
    setDraft(baseline);
    setPast([]);
    setFuture([]);
    lastPush.current = null;
  };

  const blocker = useLeaveGuard(dirty && !readOnly);

  // The address moves to the new chart's id once the saved state has rendered. This effect must come
  // after useLeaveGuard: effects run in order, so the guard has already taken the new "not dirty" by now
  // and lets this navigation through instead of asking "Leave without saving?".
  useEffect(() => {
    if (pendingPath === null || dirty) return;
    navigate(pendingPath, { replace: true });
    setPendingPath(null);
  }, [pendingPath, dirty, navigate]);

  // "Save and add" (3.10) opens the board the same way: once the saved state has rendered, so the
  // leave guard doesn't stop it, and after a new chart's own address change above, so Back returns to
  // the saved chart rather than to a blank new one.
  const [dashboardPath, setDashboardPath] = useState<string | null>(null);
  useEffect(() => {
    if (dashboardPath === null || dirty || pendingPath !== null) return;
    navigate(dashboardPath);
    setDashboardPath(null);
  }, [dashboardPath, dirty, pendingPath, navigate]);

  // ── Keys: Ctrl+S, Ctrl+Z, Ctrl+Shift+Z / Ctrl+Y, Ctrl+Enter (3.3) ──
  const keys = useRef({ save, undo, redo, refresh });
  keys.current = { save, undo, redo, refresh };
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (!(event.ctrlKey || event.metaKey)) return;
      const key = event.key.toLowerCase();
      if (key === 's') {
        event.preventDefault();
        void keys.current.save();
      } else if (key === 'enter') {
        event.preventDefault();
        keys.current.refresh();
      } else if (!isTextField(event.target) && !readOnly) {
        if (key === 'z' && !event.shiftKey) {
          event.preventDefault();
          keys.current.undo();
        } else if ((key === 'z' && event.shiftKey) || key === 'y') {
          event.preventDefault();
          keys.current.redo();
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [readOnly]);

  // ── Type switch, calculated fields, dialogs ──
  const [pickerOpen, setPickerOpen] = useState(false);
  const [fieldOpen, setFieldOpen] = useState(false);
  const [dashboardOpen, setDashboardOpen] = useState(false);

  const changeType = (key: string): void => {
    const next = byKey(key);
    if (!next || next.key === type.key) return;
    const name = draft.name === untitled(type) ? untitled(next) : draft.name;
    apply({ ...draft, name, chartType: next.key, config: switchType(type, next, draft.config) });
  };

  const openIssue = (path: string): void => {
    setChecksOpen(false);
    setTab('data');
    const candidates = visibleSlots(type, draft.config).filter((slot) => slot.path === path || slot.key === path);
    const slot = candidates.find((item) => slotValues(draft.config, item.key).length === 0) ?? candidates[0];
    if (slot) setFlash({ key: slot.key, at: Date.now() });
  };

  const placed = useMemo(() => new Set(placedColumns(type, draft.config)), [type, draft.config]);
  const [widths, setWidths] = usePaneWidths(me.user.id);
  const clamp = (value: number, min: number, max: number): number => Math.min(max, Math.max(min, value));

  let saveState: SaveState = saved ? (dirty ? 'dirty' : 'saved') : 'new';
  if (saving) saveState = 'saving';
  const checksReady = checks !== null && checks.key === queryKey;

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col">
      {/* Header */}
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-gray-200 bg-white px-3 py-2">
        <button
          type="button"
          onClick={() => navigate('/app/charts')}
          aria-label="Back to charts"
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
        >
          <ChevronLeft className="h-5 w-5" />
        </button>
        {/* min-w keeps the title readable on a phone: the other header items wrap to a new row first. */}
        <div className="min-w-[12rem] flex-1">
          <TitleInput value={draft.name} readOnly={readOnly} onCommit={(name) => apply({ ...draft, name }, 'title')} />
          <p className="truncate px-1 text-xs text-gray-500">
            {datasetName ?? (draft.datasetId ? '...' : 'No source yet')}
          </p>
        </div>
        {!readOnly && (
          <div className="flex items-center gap-0.5">
            <HeaderIcon label="Undo" onClick={undo} disabled={past.length === 0}>
              <Undo2 className="h-4 w-4" />
            </HeaderIcon>
            <HeaderIcon label="Redo" onClick={redo} disabled={future.length === 0}>
              <Redo2 className="h-4 w-4" />
            </HeaderIcon>
          </div>
        )}
        {!readOnly && <span className="text-xs text-gray-500">{saveStateText(saveState)}</span>}
        {!readOnly && draft.datasetId !== null && (
          <Popover open={checksOpen} onOpenChange={setChecksOpen}>
            <PopoverTrigger asChild>
              <button
                type="button"
                disabled={!checksReady}
                className={clsx(
                  'flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-xs font-semibold disabled:opacity-50',
                  errors > 0
                    ? 'border-red-300 text-red-700 hover:bg-red-50'
                    : 'border-emerald-300 text-emerald-700 hover:bg-emerald-50'
                )}
              >
                {errors > 0 ? (
                  <>
                    <TriangleAlert className="h-3.5 w-3.5" aria-hidden />
                    {errors} to fix
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
                    Ready to save
                  </>
                )}
              </button>
            </PopoverTrigger>
            <PopoverContent className="w-[20rem] p-2">
              {errors === 0 ? (
                <p className="px-2 py-1.5 text-sm text-gray-700">Nothing to fix. The chart can be saved.</p>
              ) : (
                <ul className="space-y-0.5">
                  {issues
                    .filter((issue) => issue.severity === 'error')
                    .map((issue, index) => (
                      <li key={`${issue.path}:${index}`}>
                        <button
                          type="button"
                          onClick={() => openIssue(issue.path)}
                          className="flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-sm text-gray-800 hover:bg-gray-100"
                        >
                          <TriangleAlert className="mt-0.5 h-3.5 w-3.5 flex-none text-red-600" aria-hidden />
                          {issue.message}
                        </button>
                      </li>
                    ))}
                </ul>
              )}
            </PopoverContent>
          </Popover>
        )}
        {saved && (
          <span className="flex h-8 items-center gap-1.5 rounded-full border border-gray-200 px-2.5 text-xs text-gray-700">
            <Layers className="h-3.5 w-3.5 text-gray-500" aria-hidden />
            {usedText(saved.dashboards_count + saved.alerts_count)}
          </span>
        )}
        {!readOnly && (
          <>
            {can('dashboards.manage') && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => setDashboardOpen(true)}
                disabled={draft.datasetId === null}
              >
                <LayoutGrid className="h-3.5 w-3.5" aria-hidden />
                Add to board
              </Button>
            )}
            {dirty && (
              <Button size="sm" variant="ghost" onClick={discard} disabled={saving}>
                Discard changes
              </Button>
            )}
            <Button size="sm" onClick={() => void save()} loading={saving} disabled={draft.datasetId === null}>
              <Save className="h-3.5 w-3.5" aria-hidden />
              Save
            </Button>
          </>
        )}
      </header>

      {/* Panes. From md up: a row with drag-resized widths (the --pane-w variable). On a phone the three
          panes stack, the preview first, in one scroll, each at a fixed height (no room for side by side). */}
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto md:flex-row md:overflow-visible">
        <aside
          style={{ '--pane-w': `${widths.left}px` } as CSSProperties}
          className="h-[22rem] w-full flex-none border-b border-gray-200 bg-white md:h-auto md:min-h-0 md:w-[var(--pane-w)] md:border-b-0"
        >
          <ColumnsPane
            sources={sourceList}
            datasetId={draft.datasetId}
            datasetName={datasetName}
            locked={locked}
            readOnly={readOnly}
            onSource={changeSource}
            fields={draft.datasetId === null ? undefined : fields}
            placed={placed}
            onAddField={() => setFieldOpen(true)}
          />
        </aside>
        <ResizeHandle
          label="Resize the columns pane"
          onDrag={(dx) => setWidths({ ...widths, left: clamp(widths.left + dx, 180, 380) })}
        />
        <section
          style={{ '--pane-w': `${widths.middle}px` } as CSSProperties}
          className="flex h-[30rem] w-full flex-none flex-col border-b border-gray-200 bg-gray-50 md:h-auto md:min-h-0 md:w-[var(--pane-w)] md:border-b-0"
        >
          <div className="border-b border-gray-200 bg-white p-3">
            <p className={PANE_LABEL}>Visualization type</p>
            <button
              type="button"
              onClick={() => setPickerOpen(true)}
              disabled={readOnly}
              aria-label={`Visualization type: ${type.name}`}
              className="mt-1.5 flex h-9 w-full items-center gap-2 rounded-md border border-gray-300 bg-white px-2.5 text-left text-[0.8125rem] font-semibold text-gray-900 hover:border-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <ChartTypeIcon type={type.key} className="h-4 w-4 flex-none text-blue-600" />
              <span className="min-w-0 flex-1 truncate">{type.name}</span>
              <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
            </button>
          </div>
          <div
            role="tablist"
            aria-label="Editor tabs"
            className="grid flex-none grid-cols-2 border-b border-gray-200 bg-white"
          >
            {(['data', 'customize'] as const).map((value) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={tab === value}
                onClick={() => setTab(value)}
                className={clsx(
                  '-mb-px h-9 border-b-2 text-[0.6875rem] font-bold tracking-[0.08em] uppercase',
                  tab === value
                    ? 'border-blue-600 text-blue-700'
                    : 'border-transparent text-gray-500 hover:text-gray-800'
                )}
              >
                {value}
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {tab === 'data' ? (
              fields ? (
                <DataTab
                  type={type}
                  config={draft.config}
                  fields={fields}
                  readOnly={readOnly}
                  onChange={(config) => setConfig(config)}
                  flash={flash}
                />
              ) : (
                <div className="grid place-items-center p-8">
                  {draft.datasetId === null ? (
                    <p className="text-center text-xs text-gray-500">Choose a chart source to place columns.</p>
                  ) : (
                    <Spinner className="h-5 w-5 text-blue-600" />
                  )}
                </div>
              )
            ) : (
              <div className={clsx(readOnly && 'pointer-events-none opacity-70')}>
                <CustomizeTab
                  chartType={type.key}
                  config={draft.config}
                  onChange={(patch) =>
                    setConfig({ ...draft.config, ...patch }, `customize:${Object.keys(patch).join(',')}`)
                  }
                  currencies={currencyOptions.data}
                  workspaceCurrency={prefs?.currency ?? undefined}
                />
              </div>
            )}
          </div>
        </section>
        <ResizeHandle
          label="Resize the settings pane"
          onDrag={(dx) => setWidths({ ...widths, middle: clamp(widths.middle + dx, 240, 520) })}
        />
        <main className="order-first h-[26rem] flex-none border-b border-gray-200 md:order-none md:h-auto md:min-h-0 md:min-w-0 md:flex-1 md:border-b-0">
          <PreviewPane
            type={type}
            name={draft.name}
            state={preview}
            waiting={waiting}
            config={draft.config}
            locale={prefs?.locale ?? undefined}
            currency={prefs?.currency ?? undefined}
            savedId={saved?.id ?? null}
            dirty={dirty}
            canExport={{ data: can('charts.export.data'), rows: can('charts.export.raw') }}
            onRefresh={refresh}
          />
        </main>
      </div>

      <ChartPicker
        open={pickerOpen}
        types={types}
        initial={type.key}
        onClose={() => setPickerOpen(false)}
        onSelect={changeType}
      />
      {draft.datasetId !== null && (
        <CalculatedFieldDialog
          open={fieldOpen}
          datasetId={draft.datasetId}
          columns={(columns.data ?? []).map((column) => column.column_name).sort()}
          takenNames={new Set((fields ?? []).map((field) => field.name.toLowerCase()))}
          canSaveOnDataset={can('datasets.manage')}
          onClose={() => setFieldOpen(false)}
          onAdd={async (field, onDataset) => {
            if (onDataset && draft.datasetId !== null) {
              await saveFieldOnDataset(draft.datasetId, field.name, field.formula, field.kind === 'measure');
              await queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
              toast.success(`${field.name} added to the dataset`);
            } else {
              setConfig({ ...draft.config, calculatedFields: [...calculatedFieldsOf(draft.config), field] });
            }
            setFieldOpen(false);
          }}
        />
      )}
      <AddToDashboardDialog
        open={dashboardOpen}
        onClose={() => setDashboardOpen(false)}
        onSave={() => (saved && !dirty ? Promise.resolve(saved) : save())}
        onOpen={setDashboardPath}
      />
      <LeaveDialog blocker={blocker} />
    </div>
  );
}

// ── Header pieces ───────────────────────────────────────────────────────────────────────────────

function HeaderIcon({
  label,
  onClick,
  disabled,
  children
}: {
  label: string;
  onClick: () => void;
  disabled: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900 disabled:cursor-not-allowed disabled:opacity-35 disabled:hover:bg-transparent"
    >
      {children}
    </button>
  );
}

/** The chart's name: Enter or leaving commits; an empty name goes back to the last one (3.3). */
function TitleInput({
  value,
  readOnly,
  onCommit
}: {
  value: string;
  readOnly: boolean;
  onCommit: (value: string) => void;
}): ReactElement {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const commit = (): void => {
    const trimmed = text.trim();
    if (!trimmed) setText(value);
    else if (trimmed !== value) onCommit(trimmed);
  };
  return (
    <input
      aria-label="Chart name"
      value={text}
      maxLength={255}
      readOnly={readOnly}
      onChange={(event) => setText(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === 'Enter') event.currentTarget.blur();
        if (event.key === 'Escape') {
          setText(value);
          window.requestAnimationFrame(() => (event.target as HTMLInputElement).blur());
        }
      }}
      className="h-7 w-full max-w-[28rem] rounded-md !border-transparent bg-transparent px-1 text-[0.9375rem] font-bold text-gray-900 hover:!border-gray-200 focus:!border-blue-600 focus:bg-white"
    />
  );
}

// ── Add to board (3.10) ─────────────────────────────────────────────────────────────────────────

/**
 * "Add to a board": pick one of the 20 most recently changed boards (the search filters them by
 * name), then "Save and add" saves the chart and opens that board's editor with the chart placed as a
 * new 6×6 tile at the first free spot. The board itself stays unsaved until its own Save.
 */
function AddToDashboardDialog({
  open,
  onClose,
  onSave,
  onOpen
}: {
  open: boolean;
  onClose: () => void;
  /** saves the chart when it is new or changed; null when it couldn't be saved */
  onSave: () => Promise<Chart | null>;
  /** opens the board editor at this address once the editor shows the chart as saved */
  onOpen: (path: string) => void;
}): ReactElement {
  const [search, setSearch] = useState('');
  const [picked, setPicked] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const list = useDashboardPicker(open);
  const needle = search.trim().toLowerCase();
  const rows = (list.data ?? []).filter((item) => item.name.toLowerCase().includes(needle));

  const close = (): void => {
    setSearch('');
    setPicked(null);
    onClose();
  };

  const submit = async (slug: string | null = picked): Promise<void> => {
    if (!slug || busy) return;
    setBusy(true);
    try {
      const chart = await onSave();
      if (!chart) {
        // The checks failed (their popover is open now) or the save failed (a toast says why).
        close();
        return;
      }
      close();
      onOpen(`/app/dashboards/${slug}/edit?add_chart=${chart.id}`);
    } finally {
      setBusy(false);
    }
  };

  let body: ReactNode;
  if (list.isPending) {
    body = (
      <div className="grid h-full place-items-center">
        <Spinner className="h-5 w-5 text-blue-600" />
      </div>
    );
  } else if (list.isError) {
    body = (
      <div className="grid h-full place-items-center px-4 text-center text-sm text-gray-700">
        <div>
          <p>Couldn’t load the boards.</p>
          <button
            type="button"
            onClick={() => void list.refetch()}
            className="mt-1 font-semibold text-blue-600 hover:text-blue-700"
          >
            Try again
          </button>
        </div>
      </div>
    );
  } else if (rows.length === 0) {
    body = (
      <div className="grid h-full place-items-center px-4 text-center">
        <p className="text-sm font-semibold text-gray-800">
          {needle ? `No boards match "${search.trim()}".` : 'No boards yet.'}
        </p>
      </div>
    );
  } else {
    body = (
      <ul role="listbox" aria-label="Boards" className="p-1">
        {rows.map((item) => {
          const active = picked === item.slug;
          return (
            <li key={item.id}>
              <button
                type="button"
                role="option"
                aria-selected={active}
                onClick={() => setPicked(item.slug)}
                onDoubleClick={() => {
                  setPicked(item.slug);
                  void submit(item.slug);
                }}
                className={clsx(
                  'flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm',
                  active ? 'bg-blue-50 font-semibold text-blue-800' : 'text-gray-800 hover:bg-gray-100'
                )}
              >
                <LayoutGrid className={clsx('h-4 w-4 flex-none', active ? 'text-blue-600' : 'text-gray-500')} />
                <span className="min-w-0 truncate">{item.name}</span>
              </button>
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !next && close()}>
      <DialogContent
        title="Add to a board"
        description="We save the chart, then open the board in edit mode with the chart already on it."
        width="max-w-[28rem]"
      >
        <div className="px-6 pt-4">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              autoFocus
              aria-label="Search boards"
              placeholder="Search boards..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-10 w-full !pl-9 text-sm"
            />
          </div>
          <div className="mt-3 h-[11.25rem] overflow-y-auto rounded-lg border border-gray-200 bg-gray-50">{body}</div>
        </div>
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="outline" onClick={close}>
            Cancel
          </Button>
          <Button disabled={!picked} loading={busy} onClick={() => void submit()}>
            Save and add
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
