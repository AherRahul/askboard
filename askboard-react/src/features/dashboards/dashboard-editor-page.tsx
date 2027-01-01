/**
 * A dashboard in edit mode, /app/dashboards/:slug/edit (plan 05, 3.7 to 3.21).
 *
 * Header: back, the title, the save status, "Editing", undo / redo, the Draft switch, "Discard changes",
 * "Save" and "Done" / "Save & close" (Ctrl+S saves). Ribbon: the tabs with "+ Add Tab", then Saved Views
 * and Story Deck, with "Parameters" on the right. Canvas: the live grid of the current tab, with the filter bar
 * and the what-if controls in preview mode. Side panel: Add, Selected, Board, and the What-if parameters
 * panel that "Parameters" opens (plan 13 3.17).
 *
 * Story Deck (plan 05 3.10): "+ Add Slide" captures the canvas's tab, filters and what-if values; the cards
 * edit, reorder, duplicate and delete slides as part of the document (undo works). "Present" plays the saved
 * story on the view page, so it needs the changes saved first.
 *
 * Every edit is kept in local storage too, so a crash or a closed tab offers "Restore" next time. A save
 * sends `base_version`; when someone else saved first, the conflict dialog offers to overwrite.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, ChevronDown, ChevronLeft, Monitor, Plus, Redo2, Save, Undo2, Variable } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useLeaveGuard } from '../../shared/ui/unsaved';
import { createChart, getChart } from '../charts/charts-api';
import { useSession } from '../session/session';
import { usePreferences } from '../shell/app-layout';
import { boardCurrencyOf, currencyBody } from './board-currency';
import { signatureOf, useNarrow, useNow } from './dashboard-board';
import { DashboardGrid, IDropPayload } from './dashboard-grid';
import { useBrowserZone } from './dashboard-view-page';
import {
  ChartSummary,
  Dashboard,
  DASHBOARDS_KEY,
  DashboardDocument,
  DashboardFilter,
  fetchFilterOptions,
  fetchTileData,
  FilterOptionsIn,
  getDocument,
  getVersion,
  patchDashboard,
  restoreVersion,
  saveDocument,
  SavedView,
  useChartChoices,
  useDashboardDocument,
  useSavedViews,
  VersionItem
} from './dashboards-api';
import {
  autoArrangeOf,
  cardDate,
  coverOf,
  docFrom,
  draftStorageKey,
  FILTER_TYPES,
  IEditorDoc,
  IEditorFilter,
  IEditorItem,
  IPageState,
  isEmptyValue,
  ItemKind,
  pageFromView,
  previewBody,
  readDraft,
  saveBody,
  shownValue,
  viewStateOf
} from './dashboards-logic';
import {
  addItem,
  addTab,
  applyBoxes,
  deleteTab,
  duplicateItem,
  duplicateTab,
  mergeDraft,
  moveFilter,
  moveTab,
  nudgeItem,
  placeItem,
  removeFilter,
  removeItem,
  renameTab,
  saveFilter,
  setBoardCurrency,
  setNested,
  setSetting,
  updateItem,
  updateItemConfig
} from './editor-logic';
import {
  ConfirmDialog,
  ConflictDialog,
  conflictOf,
  EditorLeaveDialog,
  FilterDialog,
  IConflict,
  ScheduleDialog,
  VersionsDrawer
} from './editor-dialogs';
import { EditorPanel, IChartOption, PanelTab } from './editor-panel';
import { FilterBar } from './filter-bar';
import { themeOf, themeStyle } from './themes';
import { DATA_KINDS, ITileModel, TileFrame } from './tile';
import { useTileData } from './use-tile-data';
import { StoryDeckRow } from './story-deck';
import { captureSlide, slidePage, slidesOf, withSlides } from './story-logic';
import { COVER, CoverPage, FIRST_TAB, SavedViewsRibbon } from './view-parts';
import { editorParameters, parametersHaveErrors, parametersOf } from './what-if-logic';
import { ParameterBar, ParametersPanel } from './what-if-parts';
import { useEditorDoc } from './use-editor-doc';

type ChartInfo = Pick<ChartSummary, 'id' | 'name' | 'description' | 'chart_type' | 'dataset_id' | 'config'>;

/** An editor tile as the frame draws it: a chart's name and config come from the chart. */
function modelOf(item: IEditorItem, charts: Record<number, ChartInfo>, loaded: boolean): ITileModel {
  if (item.kind === 'chart') {
    const chart = item.chart_id ? charts[item.chart_id] : undefined;
    return {
      key: item.item_key,
      kind: 'chart',
      title: item.title_override || chart?.name || null,
      description:
        (typeof item.config.description === 'string' && item.config.description) || chart?.description || null,
      chartType: chart?.chart_type ?? null,
      config: chart?.config ?? {},
      meta: item.config,
      chartId: item.chart_id,
      datasetId: chart?.dataset_id ?? null,
      missing: loaded && !chart,
      forbidden: false
    };
  }
  const datasetId = item.kind === 'kpi' && typeof item.config.dataset_id === 'number' ? item.config.dataset_id : null;
  return {
    key: item.item_key,
    kind: item.kind,
    title: (typeof item.config.title === 'string' && item.config.title) || (item.kind === 'kpi' ? 'KPI' : null),
    description: typeof item.config.description === 'string' ? item.config.description : null,
    chartType: item.kind === 'kpi' ? 'big_number' : null,
    config: item.kind === 'kpi' ? ((item.config.chart ?? {}) as Record<string, unknown>) : {},
    meta: item.config,
    chartId: null,
    datasetId,
    missing: false,
    forbidden: false
  };
}

/** The editor's filters in the shape the filter bar reads. */
function barFilters(doc: IEditorDoc, charts: Record<number, ChartInfo>): DashboardFilter[] {
  return doc.filters.map((f) => {
    const sameDataset = doc.items.filter((item) => {
      if (item.kind === 'chart') return item.chart_id !== null && charts[item.chart_id]?.dataset_id === f.dataset_id;
      return item.kind === 'kpi' && item.config.dataset_id === f.dataset_id;
    });
    return {
      ...f,
      ui_type: FILTER_TYPES.find((t) => t.kind === f.kind)?.ui ?? 'select',
      applies_to: 'dashboard',
      resolved_targets: f.targets.length ? f.targets : sameDataset.map((item) => item.item_key)
    };
  });
}

function isTyping(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null;
  if (!element) return false;
  return (
    element.isContentEditable ||
    ['INPUT', 'TEXTAREA', 'SELECT'].includes(element.tagName) ||
    !!element.closest('[role="dialog"]')
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function DashboardEditorPage(): ReactElement {
  const { slug = '' } = useParams();
  const document = useDashboardDocument(slug);
  const wide = !useNarrow(1023);
  const navigate = useNavigate();

  if (document.isError) {
    const missing = document.error instanceof ApiError && document.error.status === 404;
    return (
      <div className="grid flex-1 place-items-center p-8 text-center">
        <p className="text-sm text-gray-600">
          {missing ? 'This board doesn’t exist.' : 'This board couldn’t load. Try again in a moment.'}
        </p>
      </div>
    );
  }
  if (!document.data) {
    return (
      <div className="flex flex-1 flex-col gap-4 p-6">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-[60dvh] w-full" />
      </div>
    );
  }
  if (!document.data.can.edit) return <NoEdit slug={slug} />;
  if (!wide) {
    return (
      // Laid out like the other empty states (icon, one line, the way back) so the screen isn't a lone sentence.
      <div className="grid flex-1 place-items-center p-8 text-center">
        <div className="flex max-w-xs flex-col items-center">
          <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
            <Monitor className="h-6 w-6" aria-hidden />
          </span>
          <p className="mt-4 text-sm text-pretty text-gray-600">Open this board on a larger screen to edit it.</p>
          <Button variant="outline" className="mt-5" onClick={() => navigate(`/app/dashboards/${slug}`)}>
            <ChevronLeft className="h-4 w-4" aria-hidden />
            Back to the board
          </Button>
        </div>
      </div>
    );
  }
  return <Editor key={document.data.dashboard.id} initial={document.data} />;
}

/** Without edit rights the route goes back to view mode, with a note. */
function NoEdit({ slug }: { slug: string }): ReactElement {
  useEffect(() => {
    toast.error('You can’t edit this board.');
  }, []);
  return <Navigate to={`/app/dashboards/${slug}`} replace />;
}

interface IPreviewVersion {
  version: number;
  createdAt: string;
  doc: IEditorDoc;
}

function Editor({ initial }: { initial: DashboardDocument }): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { me } = useSession();
  const preferences = usePreferences().data;
  const browserZone = useBrowserZone();
  const tz = preferences?.timezone || browserZone;
  const now = useNow();

  const [meta, setMeta] = useState<Dashboard>(initial.dashboard);
  const [charts, setCharts] = useState<Record<number, ChartInfo>>(() =>
    Object.fromEntries(Object.values(initial.charts).map((chart) => [chart.id, chart]))
  );
  const initialDoc = useMemo(() => docFrom(initial), [initial]);
  const store = useEditorDoc(initialDoc);
  const { doc } = store;
  const baseVersion = meta.version;

  const [tab, setTab] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [panel, setPanel] = useState<PanelTab>(initial.layout_items.length ? 'dashboard' : 'add');
  const [preview, setPreview] = useState<IPageState>({ filters: {}, cross: [] });
  const [saving, setSaving] = useState(false);
  const [justSaved, setJustSaved] = useState(false);
  const [dropping, setDropping] = useState<IDropPayload | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [filterDialog, setFilterDialog] = useState<{ editing: IEditorFilter | null } | null>(null);
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [discardOpen, setDiscardOpen] = useState(false);
  const [confirm, setConfirm] = useState<{
    title: string;
    body: string;
    confirm: string;
    run: () => void | Promise<void>;
  } | null>(null);
  const [conflict, setConflict] = useState<IConflict | null>(null);
  const [versionView, setVersionView] = useState<IPreviewVersion | null>(null);
  const [storyOpen, setStoryOpen] = useState(false);
  const [activeSlide, setActiveSlide] = useState<string | null>(null);
  const [exitAfterSave, setExitAfterSave] = useState(false);
  const [activeView, setActiveView] = useState<number | null>(null);
  const savedViews = useSavedViews(meta.id);
  const chartChoices = useChartChoices();

  // ── Local recovery (3.21) ─────────────────────────────────────────────────────────────────────
  const storageKey = draftStorageKey(me.user.id, meta.id);
  const [recovery, setRecovery] = useState(() => {
    const stored = readDraft(localStorage.getItem(storageKey));
    return stored && JSON.stringify(stored.doc) !== JSON.stringify(initialDoc) ? stored : null;
  });
  useEffect(() => {
    if (recovery) return; // keep the old copy until they choose
    if (store.dirty)
      localStorage.setItem(storageKey, JSON.stringify({ baseVersion, savedAt: new Date().toISOString(), doc }));
    else localStorage.removeItem(storageKey);
  }, [doc, store.dirty, baseVersion, storageKey, recovery]);

  // ── Leaving ───────────────────────────────────────────────────────────────────────────────────
  const blocker = useLeaveGuard(store.dirty);
  useEffect(() => {
    if (exitAfterSave && !store.dirty) navigate(`/app/dashboards/${meta.slug}`);
  }, [exitAfterSave, store.dirty, navigate, meta.slug]);

  // ── Charts used by new tiles ──────────────────────────────────────────────────────────────────
  const [chartsLoaded, setChartsLoaded] = useState(true);
  useEffect(() => {
    const wanted = [
      ...new Set(
        doc.items
          .filter((i) => i.kind === 'chart' && i.chart_id && !charts[i.chart_id])
          .map((i) => i.chart_id as number)
      )
    ];
    if (wanted.length === 0) return;
    setChartsLoaded(false);
    Promise.allSettled(wanted.map((id) => getChart(id))).then((results) => {
      setCharts((current) => {
        const next = { ...current };
        for (const result of results) if (result.status === 'fulfilled') next[result.value.id] = result.value;
        return next;
      });
      setChartsLoaded(true);
    });
  }, [doc.items, charts]);

  // ── Saving ────────────────────────────────────────────────────────────────────────────────────
  const save = useCallback(
    async (options: { publish?: boolean | null; base?: number } = {}): Promise<boolean> => {
      const sent = store.doc;
      if (parametersHaveErrors(editorParameters(sent.settings))) {
        // The server would refuse them; show where instead.
        setPanel('parameters');
        toast.error('Fix the what-if parameters before saving.');
        return false;
      }
      setSaving(true);
      try {
        const reply = await saveDocument(meta.id, saveBody(sent, options.base ?? baseVersion, options.publish ?? null));
        setMeta(reply.document.dashboard);
        setCharts((current) => ({
          ...current,
          ...Object.fromEntries(Object.values(reply.document.charts).map((c) => [c.id, c]))
        }));
        store.markSaved(sent);
        for (const warning of reply.warnings) toast.error(warning);
        setJustSaved(true);
        window.setTimeout(() => setJustSaved(false), 2000);
        void queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });
        return true;
      } catch (caught) {
        const clash = conflictOf(caught);
        if (clash) setConflict(clash);
        else if (caught instanceof ApiError) toast.error(Object.values(caught.fields)[0] ?? caught.message);
        else toast.error('Couldn’t save the board. Try again.');
        return false;
      } finally {
        setSaving(false);
      }
    },
    [store, meta.id, baseVersion, queryClient]
  );

  const setPublished = async (on: boolean): Promise<void> => {
    if (on && store.dirty) {
      if (await save({ publish: true })) toast.success('Board published');
      return;
    }
    try {
      const reply = await patchDashboard(meta.id, { version: baseVersion, publish: on });
      setMeta(reply);
      toast.success(on ? 'Board published' : 'Board unpublished');
      void queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });
    } catch (caught) {
      const clash = conflictOf(caught);
      if (clash) setConflict(clash);
      else toast.error(caught instanceof ApiError ? caught.message : 'Couldn’t change the publish state.');
    }
  };

  // ── Edits ─────────────────────────────────────────────────────────────────────────────────────
  const add = (kind: ItemKind, chartId: number | null = null, at: { x: number; y: number } | null = null): void => {
    // Built here rather than inside the store's updater, so the new key is known before the tile is selected.
    const result = addItem(store.doc, tab === COVER ? null : tab, kind, chartId, at);
    store.change(() => result.doc);
    if (tab === COVER) setTab(null);
    if (kind !== 'chart') {
      setSelected(result.key);
      setPanel('selected');
    }
  };

  // The chart editor's "Save and add" (3.10) lands here with `?add_chart=<id>`: the chart goes on the first
  // tab at the first free 6×6 spot as an unsaved change, and the address loses the parameter, so a reload
  // doesn't add it twice.
  const [params, setParams] = useSearchParams();
  const addedFromChart = useRef(false);
  useEffect(() => {
    const raw = params.get('add_chart');
    if (raw === null || addedFromChart.current) return;
    addedFromChart.current = true;
    const chartId = Number(raw);
    if (Number.isInteger(chartId) && chartId > 0) {
      store.change((current) => addItem(current, null, 'chart', chartId).doc);
      setTab(null);
      setPanel('add');
    }
    const next = new URLSearchParams(params);
    next.delete('add_chart');
    setParams(next, { replace: true });
  }, [params, setParams, store]);

  const remove = (key: string): void => {
    store.change((current) => removeItem(current, key));
    if (selected === key) setSelected(null);
  };

  const duplicate = (key: string): void => {
    let copy = key;
    store.change((current) => {
      const result = duplicateItem(current, key);
      copy = result.key;
      return result.doc;
    });
    setSelected(copy);
  };

  const selectedItem = doc.items.find((item) => item.item_key === selected) ?? null;

  // ── Keyboard (3.7 and 3.11) ───────────────────────────────────────────────────────────────────
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      const mod = event.ctrlKey || event.metaKey;
      if (mod && event.key.toLowerCase() === 's') {
        event.preventDefault();
        if (store.dirty && !saving) void save();
        return;
      }
      if (isTyping(event.target)) return;
      if (mod && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        if (event.shiftKey) store.redo();
        else store.undo();
        return;
      }
      if (mod && event.key.toLowerCase() === 'y') {
        event.preventDefault();
        store.redo();
        return;
      }
      if (event.key === 'Escape') {
        setSelected(null);
        return;
      }
      if (!selected || versionView) return;
      const arrows: Record<string, [number, number]> = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1]
      };
      if (arrows[event.key]) {
        event.preventDefault();
        const [dx, dy] = arrows[event.key];
        store.change((current) => nudgeItem(current, selected, dx, dy, event.shiftKey), `nudge-${selected}`);
      } else if (event.key === 'Delete' || event.key === 'Backspace') {
        event.preventDefault();
        remove(selected);
      } else if (mod && event.key.toLowerCase() === 'd') {
        event.preventDefault();
        duplicate(selected);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  // ── Data for the canvas ───────────────────────────────────────────────────────────────────────
  const shownDoc = versionView?.doc ?? doc;
  const shownTab = tab === COVER ? null : tab;
  const tabItems = shownDoc.items.filter((item) => item.tab === shownTab);
  const loaded = chartsLoaded;
  const models = useMemo(
    () => new Map(shownDoc.items.map((item) => [item.item_key, modelOf(item, charts, loaded)])),
    [shownDoc.items, charts, loaded]
  );
  const filters = useMemo(() => barFilters(shownDoc, charts), [shownDoc, charts]);
  const values = useMemo(() => {
    const out: Record<string, unknown> = {};
    for (const filter of filters) {
      const value = shownValue(filter, preview.filters);
      if (!isEmptyValue(value)) out[filter.key] = value;
    }
    return out;
  }, [filters, preview.filters]);
  const signatures = useMemo(() => {
    const out: Record<string, string> = {};
    for (const item of tabItems) {
      const model = models.get(item.item_key);
      if (
        DATA_KINDS.has(item.kind) &&
        model &&
        !model.missing &&
        (item.kind === 'chart' ? !!model.chartType : !!model.datasetId)
      )
        out[item.item_key] = signatureOf({ kind: item.kind, chart_id: item.chart_id, meta: item.config });
    }
    return out;
  }, [tabItems, models]);
  // The canvas shows the board's own default currency as it stands in the editor (the Board panel's Currency),
  // saved or not: sent as the data call's currency, which the server puts before each chart's own.
  const boardCurrency = boardCurrencyOf(shownDoc.settings);
  const dataBody = versionView
    ? {
        filters: values,
        cross_filters: preview.cross as unknown as Record<string, unknown>[],
        parameters: preview.params ?? {},
        tz,
        version: versionView.version,
        ...currencyBody(boardCurrency)
      }
    : {
        filters: values,
        cross_filters: preview.cross as unknown as Record<string, unknown>[],
        parameters: preview.params ?? {},
        tz,
        document: previewBody(doc),
        ...currencyBody(boardCurrency)
      };
  const stateKey = JSON.stringify({
    v: versionView?.version ?? null,
    values,
    cross: preview.cross,
    f: shownDoc.filters,
    // A moved control or a changed definition draws the charts again.
    p: preview.params ?? null,
    d: shownDoc.settings.parameters ?? null,
    c: boardCurrency
  });
  const fetcher = useCallback(
    (body: Parameters<typeof fetchTileData>[1], signal?: AbortSignal) => fetchTileData(meta.id, body, signal),
    [meta.id]
  );
  const data = useTileData(fetcher, dataBody, stateKey, signatures);

  const docRef = useRef(doc);
  docRef.current = doc;
  const fetchOptions = useCallback(
    (key: string, body: FilterOptionsIn, signal?: AbortSignal) =>
      fetchFilterOptions(
        meta.id,
        key,
        {
          ...body,
          document: previewBody(docRef.current),
          ...currencyBody(boardCurrencyOf(docRef.current.settings))
        },
        signal
      ),
    [meta.id]
  );
  const optionsFor = useCallback(
    (filter: IEditorFilter, q: string, signal?: AbortSignal) => {
      const key = filter.key || '__draft__';
      const withFilter = {
        ...docRef.current,
        filters: [...docRef.current.filters.filter((f) => f.key !== key), { ...filter, key }]
      };
      return fetchFilterOptions(
        meta.id,
        key,
        { q, values: {}, limit: 100, show_all: true, tz, document: previewBody(withFilter) },
        signal
      );
    },
    [meta.id, tz]
  );

  // ── Pieces ────────────────────────────────────────────────────────────────────────────────────
  const theme = themeOf(shownDoc.settings.theme);
  const cover = coverOf(shownDoc.settings);
  const barParameters = parametersOf(shownDoc.settings);
  const slides = slidesOf(shownDoc.settings);
  const tabName = (key: string | null): string =>
    key === null ? FIRST_TAB : (doc.tabs.find((t) => t.key === key)?.name ?? FIRST_TAB);
  const tileTitle = (key: string): string => models.get(key)?.title ?? 'Untitled';
  const chartOptions: IChartOption[] = (chartChoices.data?.data ?? []).map((c) => ({
    id: c.id,
    name: c.name,
    chart_type: c.chart_type,
    dataset_id: c.dataset_id
  }));
  const onThisTab = new Set(tabItems.filter((i) => i.kind === 'chart' && i.chart_id).map((i) => i.chart_id as number));
  const usedDatasets = [
    ...new Set(
      doc.items
        .map((i) => (i.kind === 'chart' && i.chart_id ? charts[i.chart_id]?.dataset_id : i.config.dataset_id))
        .filter((id): id is number => typeof id === 'number')
    )
  ];
  const published = meta.publish_state === 'published';
  const status = saving ? 'Saving...' : store.dirty ? 'Unsaved changes' : 'All changes saved';

  const openVersion = async (version: VersionItem): Promise<void> => {
    try {
      const detail = await getVersion(meta.id, version.version);
      const stored = detail.document as Record<string, unknown>;
      const versionDoc = docFrom({
        dashboard: { name: String(stored.name ?? ''), description: (stored.description as string | null) ?? null },
        settings: (stored.settings as Record<string, unknown>) ?? {},
        tabs: (stored.tabs as IEditorDoc['tabs']) ?? [],
        layout_items: (stored.layout_items as Parameters<typeof docFrom>[0]['layout_items']) ?? [],
        filters: (stored.filters as Parameters<typeof docFrom>[0]['filters']) ?? []
      });
      setVersionView({ version: version.version, createdAt: detail.created_at, doc: versionDoc });
      setSelected(null);
      setVersionsOpen(false);
      if (tab !== null && tab !== COVER && !versionDoc.tabs.some((t) => t.key === tab)) setTab(null);
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.message : 'Couldn’t open that version.');
    }
  };

  const afterRestore = async (restored: Dashboard): Promise<void> => {
    setVersionView(null);
    setVersionsOpen(false);
    const fresh = await queryClient.fetchQuery({
      queryKey: ['dashboards', 'document', restored.slug, restored.version],
      queryFn: () => getDocument(restored.slug)
    });
    setMeta(fresh.dashboard);
    setCharts((current) => ({ ...current, ...Object.fromEntries(Object.values(fresh.charts).map((c) => [c.id, c])) }));
    store.reset(docFrom(fresh));
    toast.success(`Version restored as version ${fresh.dashboard.version}`);
    void queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });
  };

  const applyView = (view: SavedView): void => {
    const page = pageFromView(view.state);
    setActiveView(view.id);
    setActiveSlide(null);
    setTab(page.tab && doc.tabs.some((t) => t.key === page.tab) ? page.tab : null);
    setPreview(page.state);
  };

  const renderTile = (key: string): ReactElement => {
    const model = models.get(key)!;
    return (
      <div
        className="h-full w-full"
        onClick={(event) => {
          if (versionView) return;
          event.stopPropagation();
          setSelected(key);
          setPanel('selected');
        }}
      >
        <TileFrame
          tile={model}
          state={data.tiles[key] ?? { loading: DATA_KINDS.has(model.kind), refreshing: false }}
          palette={theme.series}
          locale={preferences?.locale}
          currency={preferences?.currency}
          now={now}
          editing={!versionView}
          selected={selected === key}
          onRemove={versionView ? undefined : () => remove(key)}
          onRetry={() => data.refresh([key])}
        />
      </div>
    );
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Header (3.7) */}
      <header className="flex flex-none flex-wrap items-center gap-2 border-b border-gray-200 bg-white px-3 py-2.5">
        <button
          type="button"
          aria-label="Back to the board"
          onClick={() => navigate(`/app/dashboards/${meta.slug}`)}
          className="grid h-9 w-9 place-items-center rounded-md text-gray-600 hover:bg-gray-100"
        >
          <ChevronLeft className="h-5 w-5" aria-hidden />
        </button>
        <input
          value={doc.name}
          maxLength={120}
          aria-label="Board name"
          onChange={(event) => store.change((current) => ({ ...current, name: event.target.value }), 'name')}
          onBlur={() => {
            if (!doc.name.trim())
              store.change((current) => ({ ...current, name: store.saved.name || 'Untitled board' }));
          }}
          className="h-9 w-[clamp(12rem,24vw,22rem)] rounded-md border border-transparent bg-gray-100 px-3 text-base font-bold text-gray-900 focus:border-blue-600 focus:bg-white"
        />
        <span className="inline-flex items-center gap-1.5 text-xs text-gray-600" aria-live="polite">
          <span className={clsx('h-2 w-2 rounded-full', store.dirty ? 'bg-amber-500' : 'bg-emerald-500')} aria-hidden />
          {status}
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700">
          <span className="h-1.5 w-1.5 rounded-full bg-blue-600" aria-hidden />
          Editing
        </span>
        <div className="flex items-center">
          <button
            type="button"
            aria-label="Undo"
            disabled={!store.canUndo}
            onClick={store.undo}
            className="grid h-9 w-9 place-items-center rounded-md text-gray-600 hover:bg-gray-100 disabled:text-gray-300 disabled:hover:bg-transparent"
          >
            <Undo2 className="h-4 w-4" aria-hidden />
          </button>
          <button
            type="button"
            aria-label="Redo"
            disabled={!store.canRedo}
            onClick={store.redo}
            className="grid h-9 w-9 place-items-center rounded-md text-gray-600 hover:bg-gray-100 disabled:text-gray-300 disabled:hover:bg-transparent"
          >
            <Redo2 className="h-4 w-4" aria-hidden />
          </button>
        </div>
        <span className="flex-1" />
        <label className="inline-flex items-center gap-2 text-sm font-semibold text-gray-700">
          {published ? 'Published' : 'Draft'}
          <Switch
            checked={published}
            onChange={(on) => void setPublished(on)}
            label={published ? 'Published' : 'Draft'}
          />
        </label>
        <button
          type="button"
          disabled={!store.dirty || saving}
          onClick={() => setDiscardOpen(true)}
          className="px-2 text-sm font-semibold text-gray-600 hover:text-gray-900 disabled:text-gray-300"
        >
          Discard changes
        </button>
        <Button
          variant="outline"
          disabled={!store.dirty && !justSaved}
          loading={saving && !exitAfterSave}
          onClick={() => void save()}
        >
          {justSaved && !store.dirty ? (
            <Check className="h-4 w-4 text-emerald-600" aria-hidden />
          ) : (
            <Save className="h-4 w-4" aria-hidden />
          )}
          {justSaved && !store.dirty ? 'Saved' : 'Save'}
        </Button>
        <Button
          loading={saving && exitAfterSave}
          onClick={async () => {
            if (!store.dirty) {
              navigate(`/app/dashboards/${meta.slug}`);
              return;
            }
            setExitAfterSave(true);
            if (!(await save())) setExitAfterSave(false);
          }}
        >
          {store.dirty ? 'Save & close' : 'Done'}
        </Button>
      </header>

      {recovery && (
        <div
          className="flex flex-none flex-wrap items-center gap-3 border-b border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900"
          role="status"
        >
          <span>
            You have unsaved changes from {cardDate(recovery.savedAt)}.
            {recovery.baseVersion !== baseVersion && ' Someone saved a newer version since then.'}
          </span>
          <span className="flex-1" />
          <Button
            size="sm"
            onClick={() => {
              const restored =
                recovery.baseVersion === baseVersion ? recovery.doc : mergeDraft(initialDoc, recovery.doc);
              store.change(() => restored);
              setRecovery(null);
            }}
          >
            Restore
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              localStorage.removeItem(storageKey);
              setRecovery(null);
            }}
          >
            Discard
          </Button>
        </div>
      )}

      <div className="flex min-h-0 flex-1">
        <div className="flex min-w-0 flex-1 flex-col" style={themeStyle(theme)}>
          {/* Ribbon row 1: tabs (3.8) */}
          <div className="flex flex-none items-end gap-1 border-b border-gray-200 bg-white px-3">
            {[
              ...(cover.enabled ? [{ key: COVER, name: 'Cover' }] : []),
              { key: null as string | null, name: FIRST_TAB },
              ...doc.tabs
            ].map((item) => {
              const on = item.key === tab;
              if (renaming !== null && item.key === renaming)
                return (
                  <input
                    key={item.key ?? '__first__'}
                    defaultValue={item.name}
                    autoFocus
                    maxLength={60}
                    aria-label="Tab name"
                    onFocus={(event) => event.target.select()}
                    onBlur={(event) => {
                      store.change((current) => renameTab(current, renaming, event.target.value));
                      setRenaming(null);
                    }}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter') (event.target as HTMLInputElement).blur();
                      if (event.key === 'Escape') setRenaming(null);
                    }}
                    className="mb-1 h-8 w-36 rounded border border-blue-600 px-2 text-sm"
                  />
                );
              const extra = item.key !== null && item.key !== COVER;
              return (
                <div
                  key={item.key ?? '__first__'}
                  className={clsx('-mb-px flex items-center border-b-2', on ? 'border-blue-600' : 'border-transparent')}
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={on}
                    onClick={() => {
                      setTab(item.key);
                      setSelected(null);
                    }}
                    onDoubleClick={() => extra && setRenaming(item.key)}
                    className={clsx(
                      'px-3 pt-2 pb-2.5 text-sm font-semibold',
                      on ? 'text-blue-700' : 'text-gray-500 hover:text-gray-800'
                    )}
                  >
                    {item.name}
                  </button>
                  {on && item.key !== COVER && (
                    <Menu>
                      <MenuTrigger asChild>
                        <button
                          type="button"
                          aria-label={`Options for the tab ${item.name}`}
                          className="grid h-6 w-6 place-items-center rounded text-gray-500 hover:bg-gray-100"
                        >
                          <ChevronDown className="h-3.5 w-3.5" aria-hidden />
                        </button>
                      </MenuTrigger>
                      <MenuContent align="start">
                        {extra && <MenuItem onSelect={() => setRenaming(item.key)}>Rename</MenuItem>}
                        <MenuItem
                          onSelect={() => {
                            let key = '';
                            store.change((current) => {
                              const result = duplicateTab(current, item.key, FIRST_TAB);
                              key = result.key;
                              return result.doc;
                            });
                            setTab(key);
                          }}
                        >
                          Duplicate tab
                        </MenuItem>
                        {extra && (
                          <MenuItem
                            onSelect={() => store.change((current) => moveTab(current, item.key as string, -1))}
                          >
                            Move left
                          </MenuItem>
                        )}
                        {extra && (
                          <MenuItem onSelect={() => store.change((current) => moveTab(current, item.key as string, 1))}>
                            Move right
                          </MenuItem>
                        )}
                        {extra && (
                          <>
                            <MenuSeparator />
                            <MenuItem
                              danger
                              onSelect={() => {
                                const count = doc.items.filter((i) => i.tab === item.key).length;
                                const run = (): void => {
                                  store.change((current) => deleteTab(current, item.key as string));
                                  setTab(null);
                                };
                                if (count === 0) run();
                                else
                                  setConfirm({
                                    title: `Delete "${item.name}" and its ${count} tile${count === 1 ? '' : 's'}?`,
                                    body: 'The charts themselves are not deleted.',
                                    confirm: 'Delete tab',
                                    run
                                  });
                              }}
                            >
                              Delete tab
                            </MenuItem>
                          </>
                        )}
                      </MenuContent>
                    </Menu>
                  )}
                </div>
              );
            })}
            <Button
              variant="ghost"
              size="sm"
              className="mb-1"
              onClick={() => {
                let key = '';
                store.change((current) => {
                  const result = addTab(current);
                  key = result.key;
                  return result.doc;
                });
                setTab(key);
                setRenaming(key);
              }}
            >
              <Plus className="h-4 w-4" aria-hidden />
              Add Tab
            </Button>
          </div>

          {/* Ribbon rows 2 and 3: Saved Views and Story Deck (3.9, 3.10) */}
          <SavedViewsRibbon
            dashboardId={meta.id}
            views={savedViews.data ?? []}
            loading={savedViews.isLoading}
            canManage
            currentState={() => viewStateOf(preview, tab === COVER ? null : tab)}
            activeId={activeView}
            onApply={applyView}
            storyDeck={{
              open: storyOpen,
              onToggle: () => setStoryOpen((current) => !current),
              row: (
                <StoryDeckRow
                  slides={slides}
                  tabs={shownDoc.tabs}
                  editable={!versionView}
                  activeId={activeSlide}
                  onAdd={() => {
                    const pageTab = tab === COVER ? null : tab;
                    const slide = captureSlide(
                      preview,
                      pageTab,
                      tabName(pageTab),
                      slides.map((s) => s.id)
                    );
                    store.change((current) => ({
                      ...current,
                      settings: withSlides(current.settings, [...slidesOf(current.settings), slide])
                    }));
                    setActiveSlide(slide.id);
                  }}
                  onChange={(next, group) =>
                    store.change((current) => ({ ...current, settings: withSlides(current.settings, next) }), group)
                  }
                  onOpen={(slide) => {
                    const page = slidePage(slide, shownDoc.tabs);
                    setActiveView(null);
                    setActiveSlide(slide.id);
                    setTab(page.tab);
                    setPreview(page.state);
                    setSelected(null);
                  }}
                  onPresent={() => navigate(`/app/dashboards/${meta.slug}?present=story`)}
                  presentBlocked={store.dirty ? 'Save your changes to present the story.' : undefined}
                />
              )
            }}
            actions={
              !versionView && (
                <Button
                  variant={panel === 'parameters' ? 'soft' : 'ghost'}
                  size="sm"
                  aria-pressed={panel === 'parameters'}
                  onClick={() => setPanel(panel === 'parameters' ? 'dashboard' : 'parameters')}
                >
                  <Variable className="h-4 w-4" aria-hidden />
                  Parameters
                  {editorParameters(doc.settings).length > 0 && (
                    <span className="rounded-full bg-gray-200 px-1.5 text-[0.6875rem] text-gray-700">
                      {editorParameters(doc.settings).length}
                    </span>
                  )}
                </Button>
              )
            }
          />

          {versionView && (
            <div
              className="flex flex-none flex-wrap items-center gap-3 border-b border-blue-200 bg-blue-50 px-4 py-2 text-sm text-blue-900"
              role="status"
            >
              <span>
                Viewing version {versionView.version} from {cardDate(versionView.createdAt)}
              </span>
              <span className="flex-1" />
              <Button
                size="sm"
                onClick={() => {
                  const number = versionView.version;
                  setConfirm({
                    title: `Restore version ${number}?`,
                    body: `It becomes a new version; nothing is lost.${store.dirty ? ' Your unsaved changes here are discarded.' : ''}`,
                    confirm: 'Restore',
                    run: async () => {
                      try {
                        await afterRestore(await restoreVersion(meta.id, number, baseVersion));
                      } catch (caught) {
                        toast.error(caught instanceof ApiError ? caught.message : 'Couldn’t restore that version.');
                      }
                    }
                  });
                }}
              >
                Restore this version
              </Button>
              <Button size="sm" variant="outline" onClick={() => setVersionView(null)}>
                Back to current
              </Button>
            </div>
          )}

          {/* Canvas (3.11) */}
          <div className="min-h-0 flex-1 overflow-auto bg-[var(--dash-canvas)]" onClick={() => setSelected(null)}>
            {tab === COVER ? (
              <CoverPage
                name={shownDoc.name}
                cover={cover}
                description={shownDoc.description}
                tabs={shownDoc.tabs}
                onPick={setTab}
              />
            ) : (
              <>
                {filters.some((f) => !f.hidden) || preview.cross.length > 0 ? (
                  <div className="px-3 pt-3" onClick={(event) => event.stopPropagation()}>
                    <FilterBar
                      filters={filters}
                      picked={preview.filters}
                      cross={preview.cross}
                      tileTitle={tileTitle}
                      onPick={(key, value) => setPreview({ ...preview, filters: { ...preview.filters, [key]: value } })}
                      onRemoveCross={(index) =>
                        setPreview({ ...preview, cross: preview.cross.filter((_, i) => i !== index) })
                      }
                      onClearAll={() => setPreview({ ...preview, filters: {}, cross: [] })}
                      fetchOptions={fetchOptions}
                      tz={tz}
                      locale={preferences?.locale}
                      editing
                    />
                  </div>
                ) : null}
                {barParameters.length > 0 && (
                  <div className="px-3 pt-3" onClick={(event) => event.stopPropagation()}>
                    <ParameterBar
                      parameters={barParameters}
                      picked={preview.params}
                      onChange={(params) => setPreview({ ...preview, params })}
                      locale={preferences?.locale}
                    />
                  </div>
                )}
                <DashboardGrid
                  tiles={tabItems.map((item) => ({
                    key: item.item_key,
                    kind: item.kind,
                    x: item.x,
                    y: item.y,
                    w: item.w,
                    h: item.h
                  }))}
                  renderTile={renderTile}
                  register={data.register}
                  editing={!versionView}
                  autoArrange={autoArrangeOf(doc.settings)}
                  onLayout={(boxes) => store.change((current) => applyBoxes(current, boxes))}
                  dropping={dropping}
                  onDrop={(payload, at) => {
                    add(payload.kind as ItemKind, payload.chartId ?? null, at);
                    setDropping(null);
                  }}
                  onBackground={() => setSelected(null)}
                  empty={
                    <div className="grid h-[24rem] place-items-center text-center">
                      <div>
                        <p className="text-base font-bold text-[var(--dash-ink)]">Nothing here yet</p>
                        <p className="mt-1 text-sm text-[var(--dash-muted)]">
                          Pick a chart or block from Add, or drag it straight onto the canvas.
                        </p>
                      </div>
                    </div>
                  }
                />
              </>
            )}
          </div>
        </div>

        <EditorPanel
          tab={panel}
          onTab={setPanel}
          parameters={
            <ParametersPanel
              parameters={editorParameters(doc.settings)}
              onChange={(next, group) =>
                store.change((current) => ({ ...current, settings: { ...current.settings, parameters: next } }), group)
              }
              onClose={() => setPanel('dashboard')}
            />
          }
          add={{
            charts: chartOptions,
            loading: chartChoices.isLoading,
            onTab: onThisTab,
            onAdd: (kind, chartId) => add(kind, chartId ?? null),
            onDrag: setDropping
          }}
          selected={{
            item: versionView ? null : selectedItem,
            chartName: selectedItem?.chart_id ? (charts[selectedItem.chart_id]?.name ?? null) : null,
            onPlace: (box) => selectedItem && store.change((current) => placeItem(current, selectedItem.item_key, box)),
            onItem: (patch, group) =>
              selectedItem && store.change((current) => updateItem(current, selectedItem.item_key, patch), group),
            onConfig: (patch, group) =>
              selectedItem && store.change((current) => updateItemConfig(current, selectedItem.item_key, patch), group),
            onDuplicate: () => selectedItem && duplicate(selectedItem.item_key),
            onRemove: () => selectedItem && remove(selectedItem.item_key),
            onSaveAsChart:
              selectedItem?.kind === 'kpi'
                ? async () => {
                    const item = selectedItem;
                    const datasetId = typeof item.config.dataset_id === 'number' ? item.config.dataset_id : null;
                    if (!datasetId) return;
                    try {
                      const chart = await createChart({
                        name: (typeof item.config.title === 'string' && item.config.title) || 'KPI',
                        chart_type: 'big_number',
                        dataset_id: datasetId,
                        config: (item.config.chart ?? {}) as Record<string, unknown>
                      });
                      setCharts((current) => ({ ...current, [chart.id]: chart }));
                      const { chart: _chart, dataset_id: _dataset, title: _title, ...frame } = item.config;
                      void _chart;
                      void _dataset;
                      void _title;
                      store.change((current) =>
                        updateItem(current, item.item_key, { kind: 'chart', chart_id: chart.id, config: frame })
                      );
                      toast.success('Saved as a chart');
                    } catch (caught) {
                      toast.error(caught instanceof ApiError ? caught.message : 'Couldn’t save the chart.');
                    }
                  }
                : undefined
          }}
          dashboard={{
            doc,
            onDoc: (patch, group) =>
              store.change((current) => {
                let next = current;
                if ('description' in patch) next = { ...next, description: patch.description ?? null };
                if (patch.theme) next = setSetting(next, 'theme', patch.theme);
                if (patch.cover) next = setNested(next, 'cover', patch.cover);
                if (patch.autoArrange !== undefined)
                  next = setNested(next, 'layout', { auto_arrange: patch.autoArrange });
                if ('currency' in patch) next = setBoardCurrency(next, patch.currency ?? null);
                return next;
              }, group),
            onAddFilter: () => setFilterDialog({ editing: null }),
            onEditFilter: (key) => setFilterDialog({ editing: doc.filters.find((f) => f.key === key) ?? null }),
            onRemoveFilter: (key) => {
              const filter = doc.filters.find((f) => f.key === key);
              setConfirm({
                title: `Remove the filter "${filter?.name ?? key}"?`,
                body: 'Viewers no longer see it. The charts stay as they are.',
                confirm: 'Remove',
                run: () => store.change((current) => removeFilter(current, key))
              });
            },
            onMoveFilter: (key, by) => store.change((current) => moveFilter(current, key, by)),
            onToggleHidden: (key) =>
              store.change((current) => ({
                ...current,
                filters: current.filters.map((f) => (f.key === key ? { ...f, hidden: !f.hidden } : f))
              })),
            onSchedule: () => setScheduleOpen(true),
            onVersions: () => setVersionsOpen(true)
          }}
        />
      </div>

      {filterDialog && (
        <FilterDialog
          doc={doc}
          editing={filterDialog.editing}
          usedDatasets={usedDatasets}
          tileTitle={tileTitle}
          tabName={tabName}
          optionsFor={optionsFor}
          onSave={(filter) => {
            store.change((current) => saveFilter(current, filter, filterDialog.editing?.key ?? null));
            setFilterDialog(null);
          }}
          onClose={() => setFilterDialog(null)}
        />
      )}
      {scheduleOpen && (
        <ScheduleDialog
          dashboard={meta}
          workspaceZone={tz}
          onSaved={(saved) => setMeta((current) => ({ ...current, ...saved }))}
          onClose={() => setScheduleOpen(false)}
        />
      )}
      {versionsOpen && (
        <VersionsDrawer
          dashboardId={meta.id}
          baseVersion={baseVersion}
          dirty={store.dirty}
          onOpen={(version) => void openVersion(version)}
          onRestored={(restored) => void afterRestore(restored)}
          onClose={() => setVersionsOpen(false)}
        />
      )}
      {discardOpen && (
        <ConfirmDialog
          title="Discard your changes?"
          body="This puts the board back the way it was last saved."
          confirm="Discard"
          onClose={() => setDiscardOpen(false)}
          onConfirm={() => {
            store.reset(store.saved);
            localStorage.removeItem(storageKey);
            setSelected(null);
            setDiscardOpen(false);
          }}
        />
      )}
      {confirm && (
        <ConfirmDialog
          title={confirm.title}
          body={confirm.body}
          confirm={confirm.confirm}
          onClose={() => setConfirm(null)}
          onConfirm={async () => {
            await confirm.run();
            setConfirm(null);
          }}
        />
      )}
      {conflict && (
        <ConflictDialog
          conflict={conflict}
          slug={meta.slug}
          onClose={() => setConflict(null)}
          onOverwrite={() => {
            const base = conflict.version;
            setConflict(null);
            void save({ base });
          }}
        />
      )}
      <EditorLeaveDialog blocker={blocker} saving={saving} onSave={() => save()} />
    </div>
  );
}
