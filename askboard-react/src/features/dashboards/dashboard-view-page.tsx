/**
 * A board in view mode, /app/dashboards/:slug (plan 05, 3.22 to 3.35).
 *
 * Header: back, the name, a "Draft" badge, the favourite star, the toolbar (Refresh data, Fullscreen, Share,
 * Download as PDF, presentation mode, Data lineage, and Usage for editors, plan 13 3.16) and "Edit board".
 * Each page shown for 3 seconds counts toward the dashboard's usage (plan 13 4.13). Below: the tab bar (2+ tabs or a
 * cover page), the Saved Views ribbon (when there are views, story slides, or for editors), then the board.
 * The board carries the what-if controls (plan 05 4.12); the ribbon's Story Deck row plays the slides full
 * screen (3.10). `?present=story` (the editor's "Present") opens the story at once.
 *
 * The tab and the filter state live in the address (`?tab=` and `?f=`), so a link keeps the view; a default
 * saved view applies when the address carries none. When the workspace has exchange rates, a currency switcher
 * sits before the toolbar: its pick lives in the address too (`?currency=EUR`), goes with every data call and
 * with the PDF (board-currency.ts).
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowLeft,
  BarChart3,
  Expand,
  GitBranch,
  Minimize2,
  Pencil,
  Play,
  Printer,
  RotateCw,
  Share2,
  Star
} from 'lucide-react';
import { ReactElement, ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import DashboardComments from '../chat/dashboard-comments';
import { DownloadPdfTrigger } from '../exports/download-pdf-dialog';
import { useSession } from '../session/session';
import { ShareDialog } from '../sharing/share-dialog';
import { usePreferences } from '../shell/app-layout';
import { countMemberOpen, usePageOpens } from '../usage/usage-api';
import { pageKeyOf } from '../usage/usage-logic';
import { UsageDialog } from '../usage/usage-panel';
import {
  boardCurrencyOf,
  hasSwitcher,
  pickedCurrency,
  shownCurrency,
  switcherChoices,
  withPickedCurrency
} from './board-currency';
import { CurrencySwitcher } from './currency-switcher';
import { DashboardBoard } from './dashboard-board';
import {
  DASHBOARDS_KEY,
  DataIn,
  fetchFilterOptions,
  fetchTileData,
  FilterOptionsIn,
  refreshDashboard,
  SavedView,
  setDashboardFavorite,
  useDashboardView,
  useFxSummary,
  useSavedViews
} from './dashboards-api';
import {
  canPresent,
  coverOf,
  decodeState,
  encodeState,
  IPageState,
  pageFromView,
  viewStateOf
} from './dashboards-logic';
import { StoryDeckRow, StoryPresenter } from './story-deck';
import { slidePage, slidesOf } from './story-logic';
import { themeOf, themeStyle } from './themes';
import {
  COVER,
  CoverPage,
  FIRST_TAB,
  IPresentPage,
  LineageDialog,
  Presentation,
  SavedViewsRibbon,
  TabBar
} from './view-parts';
import { parametersOf } from './what-if-logic';

function ToolButton({
  label,
  onClick,
  disabled = false,
  busy = false,
  children
}: {
  label: string;
  onClick?: () => void;
  disabled?: boolean;
  busy?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="bottom">
      {/* A disabled button gets no hover events: the span keeps the tooltip working. */}
      <span className="inline-flex">
        <button
          type="button"
          aria-label={label}
          disabled={disabled || busy}
          onClick={onClick}
          className="grid h-9 w-9 place-items-center text-gray-600 transition-colors hover:bg-gray-100 hover:text-gray-900 disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-transparent"
        >
          {busy ? <Spinner className="h-4 w-4" /> : children}
        </button>
      </span>
    </Tooltip>
  );
}

export function useBrowserZone(): string {
  return useMemo(() => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC', []);
}

export default function DashboardViewPage(): ReactElement {
  const { slug = '' } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { can } = useSession();
  const preferences = usePreferences().data;
  const browserZone = useBrowserZone();
  const tz = preferences?.timezone || browserZone;
  const [params, setParams] = useSearchParams();
  const view = useDashboardView(slug, null, null);
  const dashboard = view.data;
  const savedViews = useSavedViews(dashboard?.id ?? null);
  // The currency switcher: what the workspace can convert into, and the viewer's pick from the address.
  const fx = useFxSummary(Boolean(dashboard));
  const currencyChoices = useMemo(() => switcherChoices(fx.data), [fx.data]);
  const amountsIn = pickedCurrency(params, currencyChoices);

  const [lineage, setLineage] = useState(false);
  const [usageOpen, setUsageOpen] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [presenting, setPresenting] = useState(false);
  const [storyStart, setStoryStart] = useState<number | null>(null);
  const [storyOpen, setStoryOpen] = useState(false);
  const [activeSlide, setActiveSlide] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [activeView, setActiveView] = useState<number | null>(null);
  const [favoriteBusy, setFavoriteBusy] = useState(false);
  const refreshRef = useRef<((keys?: string[]) => void) | null>(null);
  const areaRef = useRef<HTMLDivElement | null>(null);

  const settings = useMemo(() => dashboard?.dashboard.settings ?? {}, [dashboard]);
  const shownIn = shownCurrency(
    amountsIn,
    boardCurrencyOf(settings),
    fx.data?.workspace_currency ?? preferences?.currency ?? null
  );
  const theme = themeOf(settings.theme);
  const cover = coverOf(settings);
  const tabs = dashboard?.dashboard.tabs ?? [];
  const parameters = useMemo(() => parametersOf(settings), [settings]);
  const slides = useMemo(() => slidesOf(settings), [settings]);
  const state = useMemo(() => decodeState(params.get('f')), [params]);
  const rawTab = params.get('tab');
  // No `tab` in the address: the cover page when there is one, else the first tab. `tab=` is the first tab.
  const tab: string | null =
    rawTab === null || rawTab === COVER
      ? cover.enabled
        ? COVER
        : null
      : tabs.some((t) => t.key === rawTab)
        ? rawTab
        : null;

  const setPage = useCallback(
    (nextTab: string | null, next: IPageState) => {
      setParams(
        (current) => {
          const out = new URLSearchParams(current);
          const encoded = encodeState(next);
          if (encoded) out.set('f', encoded);
          else out.delete('f');
          if (nextTab === COVER) out.delete('tab');
          else if (nextTab === null) {
            if (cover.enabled) out.set('tab', '');
            else out.delete('tab');
          } else out.set('tab', nextTab);
          return out;
        },
        { replace: true }
      );
    },
    [setParams, cover.enabled]
  );

  // Usage (plan 13 4.13): each page shown for 3 visible seconds counts; the server drops repeats within 30 minutes.
  const dashboardId = dashboard?.id ?? null;
  usePageOpens(dashboard ? pageKeyOf(tab, COVER) : undefined, dashboardId !== null, (page) =>
    countMemberOpen(dashboardId ?? 0, page)
  );

  // The default saved view applies once, when the address carries no tab and no filters.
  const appliedDefault = useRef(false);
  useEffect(() => {
    if (appliedDefault.current || !savedViews.data || params.has('f') || params.has('tab')) return;
    appliedDefault.current = true;
    const chosen = savedViews.data.find((v) => v.is_default);
    if (!chosen) return;
    const page = pageFromView(chosen.state);
    setActiveView(chosen.id);
    setPage(page.tab, page.state);
  }, [savedViews.data, params, setPage]);

  useEffect(() => {
    const onChange = (): void => setFullscreen(document.fullscreenElement === areaRef.current && !!areaRef.current);
    document.addEventListener('fullscreenchange', onChange);
    return () => document.removeEventListener('fullscreenchange', onChange);
  }, []);

  useEffect(() => {
    if (dashboard) document.title = `${dashboard.dashboard.name} | Askboard`;
  }, [dashboard]);

  // The editor's "Present" opens this page with `?present=story`: play the story once, then drop the flag.
  useEffect(() => {
    if (!dashboard || params.get('present') !== 'story') return;
    if (slides.length > 0) setStoryStart(0);
    setParams(
      (current) => {
        const out = new URLSearchParams(current);
        out.delete('present');
        return out;
      },
      { replace: true }
    );
  }, [dashboard, params, setParams, slides.length]);

  const fetcher = useCallback(
    (body: DataIn, signal?: AbortSignal) => fetchTileData(dashboard?.id ?? 0, body, signal),
    [dashboard?.id]
  );
  const fetchOptions = useCallback(
    (key: string, body: FilterOptionsIn, signal?: AbortSignal) =>
      fetchFilterOptions(dashboard?.id ?? 0, key, body, signal),
    [dashboard?.id]
  );

  if (view.isError) {
    const missing = view.error instanceof ApiError && view.error.status === 404;
    return (
      <div className="grid flex-1 place-items-center p-8 text-center">
        <div>
          <p className="text-lg font-bold text-gray-900">
            {missing ? 'This board doesn’t exist' : 'This board couldn’t load'}
          </p>
          <p className="mt-1 text-sm text-gray-500">
            {missing ? 'It may have been deleted, or the link is wrong.' : 'Try again in a moment.'}
          </p>
          <div className="mt-4 flex justify-center gap-2">
            <Button variant="outline" onClick={() => navigate('/app/dashboards')}>
              Back to boards
            </Button>
            {!missing && <Button onClick={() => void view.refetch()}>Try again</Button>}
          </div>
        </div>
      </div>
    );
  }

  if (!dashboard) {
    return (
      <div className="flex flex-1 flex-col gap-4 p-6">
        <Skeleton className="h-9 w-72" />
        <div className="grid grid-cols-2 gap-4">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    );
  }

  const name = dashboard.dashboard.name;
  const isDraft =
    !dashboard.is_published ||
    (dashboard.can.edit && dashboard.showing === 'latest' && dashboard.publish_state !== 'published');
  const presentable = canPresent(settings, tabs.length);

  const toggleFavorite = async (): Promise<void> => {
    setFavoriteBusy(true);
    try {
      await setDashboardFavorite(dashboard.id, !dashboard.is_favorite);
      await queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.message : 'Couldn’t change the favourite.');
    } finally {
      setFavoriteBusy(false);
    }
  };

  const refresh = async (): Promise<void> => {
    setRefreshing(true);
    try {
      await refreshDashboard(dashboard.id);
      refreshRef.current?.();
      await queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.message : 'Couldn’t refresh the data.');
    } finally {
      setRefreshing(false);
    }
  };

  const toggleFullscreen = (): void => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void areaRef.current?.requestFullscreen?.();
  };

  const applyView = (chosen: SavedView): void => {
    const page = pageFromView(chosen.state);
    setActiveView(chosen.id);
    setActiveSlide(null);
    setPage(page.tab, page.state);
  };

  const showRibbon = (savedViews.data?.length ?? 0) > 0 || dashboard.can.edit || slides.length > 0;
  const board = (
    pageTab: string | null,
    pageState: IPageState,
    onState: (next: IPageState) => void,
    withRefresh = true
  ): ReactElement =>
    pageTab === COVER ? (
      <CoverPage
        name={name}
        cover={cover}
        description={dashboard.dashboard.description}
        tabs={tabs}
        onPick={(key) => setPage(key, state)}
      />
    ) : (
      <DashboardBoard
        tiles={dashboard.tiles}
        tab={pageTab}
        filters={dashboard.filters}
        theme={theme}
        state={pageState}
        onState={onState}
        fetcher={fetcher}
        fetchOptions={fetchOptions}
        documentKey={`${dashboard.id}:${dashboard.dashboard.version}`}
        tz={tz}
        locale={preferences?.locale}
        currency={preferences?.currency}
        rights={{ refresh: dashboard.can.refresh, openChart: can('charts.manage') }}
        showSql={dashboard.can.edit}
        refreshRef={withRefresh ? refreshRef : undefined}
        downloads={{ dashboardId: dashboard.id, data: can('charts.export.data'), rows: can('charts.export.raw') }}
        parameters={parameters}
        amountsIn={amountsIn}
      />
    );

  const pages: IPresentPage[] = [
    ...(cover.enabled ? [{ key: COVER, name: 'Cover' }] : []),
    { key: null, name: FIRST_TAB },
    ...tabs.map((t) => ({ key: t.key, name: t.name }))
  ];

  return (
    <div
      ref={areaRef}
      className="flex min-h-0 flex-1 flex-col overflow-auto bg-[var(--dash-canvas)]"
      style={themeStyle(theme)}
    >
      {/* Header */}
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-gray-200 bg-white px-3 py-3 sm:px-5">
        {!fullscreen && (
          <Link
            to="/app/dashboards"
            aria-label="Back to boards"
            className="grid h-9 w-9 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100"
          >
            <ArrowLeft className="h-5 w-5" aria-hidden />
          </Link>
        )}
        <h1 className="min-w-0 truncate text-[1.5rem] font-bold text-gray-900 sm:text-[1.75rem]" title={name}>
          {name}
        </h1>
        {isDraft && (
          <span className="inline-flex flex-none items-center gap-1.5 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-700">
            <span className="h-1.5 w-1.5 rounded-full bg-gray-500" aria-hidden />
            Draft
          </span>
        )}
        <button
          type="button"
          aria-label={dashboard.is_favorite ? 'Remove from favorites' : 'Add to favorites'}
          aria-pressed={dashboard.is_favorite}
          disabled={favoriteBusy}
          onClick={() => void toggleFavorite()}
          className="grid h-9 w-9 flex-none place-items-center rounded-md text-gray-500 hover:bg-gray-100"
        >
          <Star className={clsx('h-5 w-5', dashboard.is_favorite && 'fill-amber-500 text-amber-500')} aria-hidden />
        </button>
        <span className="flex-1" />
        {hasSwitcher(currencyChoices) && (
          <CurrencySwitcher
            choices={currencyChoices}
            value={shownIn}
            onPick={(code) => setParams((current) => withPickedCurrency(current, code), { replace: true })}
          />
        )}
        <div className="flex flex-none items-center divide-x divide-gray-200 overflow-hidden rounded-lg border border-gray-200 bg-white">
          {dashboard.can.refresh && (
            <ToolButton label="Refresh data" busy={refreshing} onClick={() => void refresh()}>
              <RotateCw className="h-4 w-4" aria-hidden />
            </ToolButton>
          )}
          <ToolButton label={fullscreen ? 'Exit full screen' : 'Fullscreen'} onClick={toggleFullscreen}>
            {fullscreen ? <Minimize2 className="h-4 w-4" aria-hidden /> : <Expand className="h-4 w-4" aria-hidden />}
          </ToolButton>
          {dashboard.can.share && (
            <ToolButton label="Share" onClick={() => setSharing(true)}>
              <Share2 className="h-4 w-4" aria-hidden />
            </ToolButton>
          )}
          {/* Team chat comments (plan 13, 3.9): toolbar button 4 "Discuss" and its panel */}
          <DashboardComments dashboardId={dashboard.id} name={name} filters={state.filters} />
          {dashboard.can.export && (
            <DownloadPdfTrigger
              dashboardId={dashboard.id}
              name={name}
              hasCover={cover.enabled}
              tab={tab === COVER ? null : tab}
              filters={dashboard.filters}
              state={state}
              tz={tz}
              currency={amountsIn}
            >
              {(open) => (
                <ToolButton label="Download as PDF" onClick={open}>
                  <Printer className="h-4 w-4" aria-hidden />
                </ToolButton>
              )}
            </DownloadPdfTrigger>
          )}
          <ToolButton
            label={presentable ? 'Presentation mode' : 'To present, add a cover page or a second tab'}
            disabled={!presentable}
            onClick={() => setPresenting(true)}
          >
            <Play className="h-4 w-4" aria-hidden />
          </ToolButton>
          <ToolButton label="Data lineage" onClick={() => setLineage(true)}>
            <GitBranch className="h-4 w-4" aria-hidden />
          </ToolButton>
          {dashboard.can.usage && (
            <ToolButton label="Usage" onClick={() => setUsageOpen(true)}>
              <BarChart3 className="h-4 w-4" aria-hidden />
            </ToolButton>
          )}
        </div>
        {dashboard.can.edit && !fullscreen && (
          <Button onClick={() => navigate(`/app/dashboards/${dashboard.slug}/edit`)}>
            <Pencil className="h-4 w-4" aria-hidden />
            Edit board
          </Button>
        )}
      </header>

      {(tabs.length > 0 || cover.enabled) && (
        <div className="bg-white">
          <TabBar tabs={tabs} current={tab} cover={cover.enabled} onPick={(key) => setPage(key, state)} />
        </div>
      )}
      {showRibbon && tab !== COVER && (
        <SavedViewsRibbon
          dashboardId={dashboard.id}
          views={savedViews.data ?? []}
          loading={savedViews.isLoading}
          canManage={dashboard.can.edit}
          currentState={() => viewStateOf(state, tab)}
          activeId={activeView}
          onApply={applyView}
          storyDeck={
            slides.length > 0
              ? {
                  open: storyOpen,
                  onToggle: () => setStoryOpen((current) => !current),
                  row: (
                    <StoryDeckRow
                      slides={slides}
                      tabs={tabs}
                      editable={false}
                      activeId={activeSlide}
                      onOpen={(slide) => {
                        const page = slidePage(slide, tabs);
                        setActiveView(null);
                        setActiveSlide(slide.id);
                        setPage(page.tab, page.state);
                      }}
                      onPresent={() => setStoryStart(0)}
                    />
                  )
                }
              : undefined
          }
        />
      )}

      <main className="min-h-0 flex-1">
        {board(tab, state, (next) => {
          setActiveView(null);
          setActiveSlide(null);
          setPage(tab, next);
        })}
      </main>

      {lineage && <LineageDialog dashboardId={dashboard.id} name={name} onClose={() => setLineage(false)} />}
      {usageOpen && <UsageDialog dashboardId={dashboard.id} name={name} onClose={() => setUsageOpen(false)} />}
      {sharing && (
        <ShareDialog
          target={{ id: dashboard.id, name, slug: dashboard.slug }}
          viewUrl={window.location.href}
          filters={state.filters}
          onClose={() => setSharing(false)}
        />
      )}
      {presenting && (
        <Presentation
          pages={pages}
          style={themeStyle(theme)}
          onClose={() => setPresenting(false)}
          render={(page) => board(page.key, state, (next) => setPage(tab, next), false)}
        />
      )}
      {storyStart !== null && slides.length > 0 && (
        <StoryPresenter
          slides={slides}
          tabs={tabs}
          start={storyStart}
          style={themeStyle(theme)}
          onClose={() => setStoryStart(null)}
          render={(pageTab, pageState, onState) => board(pageTab, pageState, onState, false)}
        />
      )}
    </div>
  );
}
