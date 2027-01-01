/**
 * A dashboard as viewers see it (plan 05, 3.23 to 3.35): the filter bar, the grid of the current tab, the
 * tile menu (Expand, View data, Refresh data, Open chart, and the CSV downloads "Chart data" and "Dataset
 * rows" of plan 06, 3.13), the Expand and View data dialogs, and the cross-filters a click on a bar, slice,
 * point or region makes. The view page and the public page both draw it; they differ in where data comes
 * from and in the menu. A dashboard with what-if parameters (plan 05 4.12) shows their controls under the
 * filter bar and sends their values with every data call.
 */
import clsx from 'clsx';
import { Database, Download, ExternalLink, Maximize2, MoreVertical, RotateCw, Table2 } from 'lucide-react';
import { lazy, MutableRefObject, ReactElement, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Dialog, DialogContent, Menu, MenuContent, MenuItem, MenuTrigger } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { LIGHT_CHART_THEME } from '../../shared/utils/chart-theme';
import type { IChartPick } from '../charts/renderers/echart-box';
import { columnLabel, firstDim, planColumns } from '../charts/renderers/columns';
import { buildXY } from '../charts/renderers/options';
import { downloadCsv } from '../exports/exports-api';
import { currencyBody } from './board-currency';
import { DashboardGrid } from './dashboard-grid';
import type { DashboardFilter, Tile, TileData } from './dashboards-api';
import { ICrossFilter, IPageState, isEmptyValue, shownValue, toggleCross } from './dashboards-logic';
import { FilterBar, OptionsFetcher } from './filter-bar';
import { IDashboardTheme, themeStyle } from './themes';
import { DATA_KINDS, ITileModel, TileFrame } from './tile';
import { DataFetcher, useTileData } from './use-tile-data';
import type { IParameter } from './what-if-logic';
import { ParameterBar } from './what-if-parts';

const DataTable = lazy(() =>
  import('../charts/renderers/data-table').then((module) => ({ default: module.DataTable }))
);

/** "29m ago" moves on by itself. */
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

/** Under 768 px the filter bar folds into one button and the tiles stack (3.35). */
export function useNarrow(maxWidth = 767): boolean {
  const query = `(max-width: ${maxWidth}px)`;
  const [narrow, setNarrow] = useState(() => typeof window !== 'undefined' && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const list = window.matchMedia?.(query);
    if (!list) return;
    const change = (): void => setNarrow(list.matches);
    change();
    list.addEventListener('change', change);
    return () => list.removeEventListener('change', change);
  }, [query]);
  return narrow;
}

export function tileModel(tile: Tile): ITileModel {
  return {
    key: tile.key,
    kind: tile.kind,
    title: tile.title,
    description: tile.description,
    chartType: tile.chart_type,
    config: tile.config,
    meta: tile.meta,
    chartId: tile.chart_id,
    datasetId: tile.dataset_id,
    missing: tile.missing,
    forbidden: tile.forbidden
  };
}

/** What a tile's data depends on besides the page state: its chart, or its KPI settings. */
export function signatureOf(tile: {
  kind: string;
  chart_id?: number | null;
  config?: Record<string, unknown>;
  meta?: Record<string, unknown>;
}): string {
  if (tile.kind === 'kpi')
    return JSON.stringify({ dataset: tile.meta?.dataset_id ?? null, chart: tile.meta?.chart ?? null });
  return `chart:${tile.chart_id ?? ''}`;
}

/**
 * A click on a mark as a cross-filter (3.28): the clicked category's raw value under the source tile's first
 * dimension. Labels are matched back to the values they were drawn from; on a time axis the clicked time is
 * matched to the date it came from and the tile's grain goes along, so a month filters the whole month.
 */
export function crossFromPick(tile: ITileModel, data: TileData, pick: IChartPick): ICrossFilter | null {
  if (!tile.chartType || tile.chartType === 'big_number') return null;
  const columns = data.columns ?? [];
  const rows = data.rows ?? [];
  const xy = buildXY({ chartType: tile.chartType, rows, columns, config: tile.config, theme: LIGHT_CHART_THEME });
  let column: string | null = xy?.xColumn ?? null;
  let value: unknown = pick.name;
  let grain: string | null = null;
  if (xy) {
    const index = xy.labels.indexOf(pick.name);
    if (index >= 0) value = xy.xValues[index];
    else if (xy.dates && Array.isArray(pick.value) && typeof pick.value[0] === 'number') {
      const at = pick.value[0];
      const found = xy.xValues.find((v) => new Date(String(v)).getTime() === at);
      if (found !== undefined) value = found;
    } else {
      const found = xy.xValues.find((v) => String(v) === pick.name);
      if (found !== undefined) value = found;
    }
    grain = xy.dates ? xy.grain : null;
  } else {
    // Pie, funnel, maps: the first dimension of the chart.
    const plan = planColumns(tile.chartType, tile.config, columns);
    column = firstDim(plan, 'x') ?? Object.values(plan.dims).find((list) => list.length > 0)?.[0] ?? null;
    if (column) {
      const found = rows.find((row) => String(row[column as string]) === pick.name);
      if (found) value = found[column];
    }
  }
  if (!column || pick.name === '') return null;
  return {
    source_key: tile.key,
    column: columnLabel(tile.config, column),
    label: columnLabel(tile.config, column),
    value,
    grain,
    dataset_id: tile.datasetId
  };
}

// ── The tile menu ───────────────────────────────────────────────────────────────────────────────

export interface IMenuRights {
  refresh: boolean;
  openChart: boolean;
}

/** The tile menu's CSV downloads (plan 06, 3.13): which the person may use, on which dashboard. */
export interface ITileDownloads {
  dashboardId: number;
  /** "Chart data": charts.export.data */
  data: boolean;
  /** "Dataset rows": charts.export.raw */
  rows: boolean;
}

type CsvKind = 'data' | 'rows';

function TileMenu({
  tile,
  rights,
  downloads,
  onExpand,
  onData,
  onRefresh,
  onDownload
}: {
  tile: ITileModel;
  rights: IMenuRights;
  downloads?: ITileDownloads;
  onExpand: () => void;
  onData: () => void;
  onRefresh: () => void;
  onDownload: (kind: CsvKind) => void;
}): ReactElement {
  const isChart = tile.kind === 'chart' && !!tile.chartId;
  const title = tile.title ?? 'Untitled';
  return (
    <Menu>
      <MenuTrigger asChild>
        <button
          type="button"
          aria-label={`Options for ${title}`}
          className="dash-no-drag grid h-7 w-7 flex-none place-items-center rounded-md text-[var(--dash-muted)] opacity-0 transition-opacity group-focus-within/tile:opacity-100 group-hover/tile:opacity-100 hover:bg-black/5 focus:opacity-100 data-[state=open]:opacity-100"
        >
          <MoreVertical className="h-4 w-4" aria-hidden />
        </button>
      </MenuTrigger>
      <MenuContent>
        <MenuItem onSelect={onExpand}>
          <Maximize2 className="h-4 w-4 text-gray-500" aria-hidden />
          Expand
        </MenuItem>
        <MenuItem onSelect={onData}>
          <Table2 className="h-4 w-4 text-gray-500" aria-hidden />
          View data
        </MenuItem>
        {rights.refresh && (
          <MenuItem onSelect={onRefresh}>
            <RotateCw className="h-4 w-4 text-gray-500" aria-hidden />
            Refresh data
          </MenuItem>
        )}
        {rights.openChart && tile.chartId && tile.kind === 'chart' && (
          <MenuItem onSelect={() => window.open(`/app/charts/${tile.chartId}/edit`, '_blank', 'noopener')}>
            <ExternalLink className="h-4 w-4 text-gray-500" aria-hidden />
            Open chart
          </MenuItem>
        )}
        {isChart && downloads?.data && (
          <MenuItem onSelect={() => onDownload('data')}>
            <Download className="h-4 w-4 text-gray-500" aria-hidden />
            Chart data
          </MenuItem>
        )}
        {isChart && downloads?.rows && (
          <MenuItem onSelect={() => onDownload('rows')}>
            <Database className="h-4 w-4 text-gray-500" aria-hidden />
            Dataset rows
          </MenuItem>
        )}
      </MenuContent>
    </Menu>
  );
}

// ── View data (3.31) ────────────────────────────────────────────────────────────────────────────

function ViewDataDialog({
  tile,
  data,
  locale,
  currency,
  showSql,
  onClose
}: {
  tile: ITileModel;
  data: TileData | undefined;
  locale?: string;
  currency?: string;
  showSql: boolean;
  onClose: () => void;
}): ReactElement {
  const [tab, setTab] = useState<'data' | 'query'>('data');
  const summary = data?.summary;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={tile.title ?? 'Untitled'}
        width="max-w-[min(64rem,calc(100vw-2rem))]"
        className="max-h-[85dvh]"
      >
        <div className="flex min-h-0 flex-1 flex-col px-6 pb-5">
          <div role="tablist" className="flex gap-4 border-b border-gray-200">
            {([['data', 'Chart data'], ...(showSql ? [['query', 'Query'] as const] : [])] as const).map(
              ([key, label]) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={tab === key}
                  onClick={() => setTab(key)}
                  className={clsx(
                    '-mb-px border-b-2 px-0.5 pb-2 text-sm font-semibold',
                    tab === key
                      ? 'border-blue-600 text-blue-700'
                      : 'border-transparent text-gray-500 hover:text-gray-800'
                  )}
                >
                  {label}
                </button>
              )
            )}
          </div>
          <div className="mt-3 min-h-[12rem] flex-1 overflow-auto">
            {!data ? (
              <Skeleton className="h-40 w-full" />
            ) : tab === 'data' ? (
              <Suspense fallback={<Skeleton className="h-40 w-full" />}>
                <div className="h-[55dvh]">
                  <DataTable
                    reply={{
                      rows: data.rows ?? [],
                      columns: data.columns ?? [],
                      metricFormats: data.metricFormats,
                      notAdditive: data.notAdditive,
                      labels: data.labels,
                      currency: data.currency,
                      fx: data.fx
                    }}
                    config={tile.config}
                    locale={locale}
                    currency={currency}
                  />
                </div>
              </Suspense>
            ) : (
              <pre className="rounded-md bg-gray-50 p-3 font-mono text-xs whitespace-pre-wrap text-gray-800">
                {summary?.generated_sql || 'No query for this tile.'}
              </pre>
            )}
          </div>
          {data && (
            <p className="mt-3 flex flex-wrap items-center gap-x-1.5 text-xs text-gray-500">
              <Database className="h-3.5 w-3.5" aria-hidden />
              {(data.row_count ?? 0).toLocaleString(locale)} rows
              {summary && <span>· {summary.duration_ms.toLocaleString(locale)} ms</span>}
              {data.cached && <span>· cached</span>}
              {data.freshness?.label && <span>· {data.freshness.label}</span>}
            </p>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── The board ───────────────────────────────────────────────────────────────────────────────────

export interface IBoardProps {
  tiles: Tile[];
  /** the tab shown: null is the first ("Board") tab */
  tab: string | null;
  filters: DashboardFilter[];
  theme: IDashboardTheme;
  state: IPageState;
  onState: (next: IPageState) => void;
  fetcher: DataFetcher;
  fetchOptions: OptionsFetcher;
  /** changes when the shown document does (a new version), so tiles reload */
  documentKey: string;
  tz: string;
  locale?: string;
  currency?: string;
  rights: IMenuRights;
  showSql?: boolean;
  /** the toolbar's "Refresh data" calls this */
  refreshRef?: MutableRefObject<((keys?: string[]) => void) | null>;
  /** the tile menu's CSV downloads; left out, the menu has none (the public page) */
  downloads?: ITileDownloads;
  /** the dashboard's what-if parameters (`settings.parameters`) */
  parameters?: IParameter[];
  /**
   * The viewer's currency switcher pick, sent as `currency` with every data call (board-currency.ts); null
   * or left out sends none, and the server uses the board's default, each chart's own, then the workspace's.
   */
  amountsIn?: string | null;
}

export function DashboardBoard({
  tiles,
  tab,
  filters,
  theme,
  state,
  onState,
  fetcher,
  fetchOptions,
  documentKey,
  tz,
  locale,
  currency,
  rights,
  showSql = false,
  refreshRef,
  downloads,
  parameters = [],
  amountsIn = null
}: IBoardProps): ReactElement {
  const now = useNow();
  const narrow = useNarrow();
  const [expanded, setExpanded] = useState<string | null>(null);
  const [dataOf, setDataOf] = useState<string | null>(null);

  const models = useMemo(() => new Map(tiles.map((tile) => [tile.key, tileModel(tile)])), [tiles]);
  const shown = useMemo(() => tiles.filter((tile) => (tile.tab ?? null) === tab), [tiles, tab]);

  // The values the data call sends: each filter's pick, else its default.
  const values = useMemo(() => {
    const out: Record<string, unknown> = {};
    for (const filter of filters) {
      const value = shownValue(filter, state.filters);
      if (!isEmptyValue(value)) out[filter.key] = value;
    }
    return out;
  }, [filters, state.filters]);

  const signatures = useMemo(() => {
    const out: Record<string, string> = {};
    for (const tile of shown)
      if (DATA_KINDS.has(tile.kind) && !tile.forbidden && !tile.missing) out[tile.key] = signatureOf(tile);
    return out;
  }, [shown]);

  const body = useMemo(
    () => ({
      filters: values,
      cross_filters: state.cross as unknown as Record<string, unknown>[],
      parameters: state.params ?? {},
      tz,
      // in the page state, so a new pick reloads the tiles
      ...currencyBody(amountsIn)
    }),
    [values, state.cross, state.params, tz, amountsIn]
  );
  const stateKey = `${documentKey}|${JSON.stringify(body)}`;
  // The filter lists ask in the same currency as the tiles, so a money filter's values match the amounts shown.
  // A new pick is a new fetcher, which reloads an open list.
  const optionsInCurrency = useCallback<OptionsFetcher>(
    (key, request, signal) => fetchOptions(key, { ...request, ...currencyBody(amountsIn) }, signal),
    [fetchOptions, amountsIn]
  );
  const data = useTileData(fetcher, body, stateKey, signatures);

  useEffect(() => {
    if (refreshRef) refreshRef.current = data.refresh;
  }, [refreshRef, data.refresh]);

  const pick = useCallback(
    (tile: ITileModel, chosen: IChartPick) => {
      const reply = data.tiles[tile.key]?.data;
      if (!reply) return;
      const cross = crossFromPick(tile, reply, chosen);
      if (!cross) return;
      onState({ ...state, cross: toggleCross(state.cross, cross, chosen.additive) });
    },
    [data.tiles, onState, state]
  );

  // The CSV runs the tile's own query with the page's filters and cross-filters, as the tile did (4.8).
  const download = (tile: ITileModel, kind: CsvKind): void => {
    if (!downloads || !tile.chartId) return;
    const pageState = {
      tab,
      filters: values,
      cross_filters: body.cross_filters,
      parameters: body.parameters,
      tz,
      ...(amountsIn ? { currency: amountsIn } : {})
    };
    downloadCsv({
      chartId: tile.chartId,
      kind,
      dashboardId: downloads.dashboardId,
      itemKey: tile.key,
      state: pageState
    }).catch((error: unknown) => toast.error(error));
  };

  const renderTile = (key: string, large = false): ReactElement => {
    const tile = models.get(key)!;
    const tileState = data.tiles[key];
    return (
      <TileFrame
        tile={tile}
        state={tileState ?? { loading: true, refreshing: false }}
        palette={theme.series}
        locale={locale}
        currency={currency}
        now={now}
        className={large ? 'border-0' : undefined}
        menu={
          !large && DATA_KINDS.has(tile.kind) && !tile.forbidden && !tile.missing ? (
            <TileMenu
              tile={tile}
              rights={rights}
              downloads={downloads}
              onExpand={() => setExpanded(key)}
              onData={() => setDataOf(key)}
              onRefresh={() => data.refresh([key])}
              onDownload={(kind) => download(tile, kind)}
            />
          ) : undefined
        }
        onRetry={() => data.refresh([key])}
        onPick={tile.kind === 'chart' ? (chosen) => pick(tile, chosen) : undefined}
      />
    );
  };

  const titleOf = (key: string): string => models.get(key)?.title ?? 'a tile';
  const expandedTile = expanded ? models.get(expanded) : null;
  const dataTile = dataOf ? models.get(dataOf) : null;

  return (
    <>
      {(filters.some((f) => !f.hidden) || state.cross.length > 0) && (
        <div className="px-3 pt-3 sm:px-4">
          <FilterBar
            filters={filters}
            picked={state.filters}
            cross={state.cross}
            tileTitle={titleOf}
            onPick={(key, value) => onState({ ...state, filters: { ...state.filters, [key]: value } })}
            onRemoveCross={(index) => onState({ ...state, cross: state.cross.filter((_, i) => i !== index) })}
            onClearAll={() => onState({ ...state, filters: {}, cross: [] })}
            fetchOptions={optionsInCurrency}
            tz={tz}
            locale={locale}
            compact={narrow}
            themeVars={themeStyle(theme)}
          />
        </div>
      )}
      {parameters.length > 0 && (
        <div className="px-3 pt-3 sm:px-4">
          <ParameterBar
            parameters={parameters}
            picked={state.params}
            onChange={(params) => onState({ ...state, params })}
            locale={locale}
          />
        </div>
      )}
      <DashboardGrid
        tiles={shown.map((tile) => ({ key: tile.key, kind: tile.kind, x: tile.x, y: tile.y, w: tile.w, h: tile.h }))}
        renderTile={(key) => renderTile(key)}
        register={data.register}
        empty={
          <div className="grid h-[18rem] place-items-center text-center">
            <p className="text-sm text-[var(--dash-muted)]">Nothing on this tab yet.</p>
          </div>
        }
      />
      {expandedTile && (
        <Dialog open onOpenChange={(open) => !open && setExpanded(null)}>
          <DialogContent title={expandedTile.title ?? 'Untitled'} width="max-w-[90vw]" className="h-[90dvh]">
            <div className="min-h-0 flex-1 px-6 pb-6" style={{ ...themeStyle(theme), background: 'var(--dash-tile)' }}>
              {renderTile(expandedTile.key, true)}
            </div>
          </DialogContent>
        </Dialog>
      )}
      {dataTile && (
        <ViewDataDialog
          tile={dataTile}
          data={data.tiles[dataTile.key]?.data}
          locale={locale}
          currency={currency}
          showSql={showSql}
          onClose={() => setDataOf(null)}
        />
      )}
    </>
  );
}
