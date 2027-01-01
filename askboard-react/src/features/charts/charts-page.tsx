/**
 * Charts, /app/charts (plan 04, 3.1): four counts, a filter bar, the charts as cards or a list, and the
 * pager. Search, sort, type, scope, view and page live in the address, so Back returns to the same list.
 *
 * A card shows the chart type's illustration (not a render of the data, which would mean a query per card), the facts
 * (source, type, mode, updated), where it's used, its id and five actions: favorite, edit, duplicate,
 * where it's used, delete. "+ Create Chart" opens the type picker; Select opens the editor.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpDown,
  Award,
  ChartColumn,
  Copy,
  Database,
  GitFork,
  LayoutGrid,
  List,
  LucideIcon,
  Pencil,
  Plus,
  Search,
  Star,
  Trash2,
  TriangleAlert,
  User
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSession } from '../session/session';
import { ChartIllustration, ChartTypeIcon } from './chart-illustrations';
import { DeleteChartDialog, UsageDialog } from './chart-dialogs';
import ChartPicker from './chart-picker';
import {
  ChartItem,
  CHARTS_KEY,
  ChartStats,
  duplicateChart,
  setFavorite,
  useCharts,
  useChartStats,
  useChartTypes
} from './charts-api';
import {
  IChartListState,
  isSort,
  listStateFrom,
  modeText,
  PAGE_SIZE,
  paramsFrom,
  Scope,
  SCOPES,
  showingText,
  SORTS,
  updatedText,
  usageText,
  View
} from './charts-logic';

const SUBTITLE = 'Every saved chart in this workspace, ready to refine and place on boards.';
const LABEL = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';

/** The grid/list choice, remembered per person in this browser; `?view=` wins when present. */
function useStoredView(userId: number): [View, (view: View) => void] {
  const key = `dataviz.charts.view.${userId}`;
  const [view, setView] = useState<View>(() => (localStorage.getItem(key) === 'list' ? 'list' : 'grid'));
  const change = (next: View): void => {
    localStorage.setItem(key, next);
    setView(next);
  };
  return [view, change];
}

/** "29m ago" moves on by itself. */
function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

// ── Stat cards ──────────────────────────────────────────────────────────────────────────────────

const STAT_CARDS: { scope: Scope; key: keyof ChartStats; label: string; icon: LucideIcon }[] = [
  { scope: 'all', key: 'total', label: 'Total charts', icon: ChartColumn },
  { scope: 'mine', key: 'mine', label: 'Created by me', icon: User },
  { scope: 'favorites', key: 'favorites', label: 'Favorites', icon: Star },
  { scope: 'certified', key: 'certified', label: 'Certified', icon: Award }
];

function StatCards({ stats }: { stats: ChartStats | undefined }): ReactElement {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {STAT_CARDS.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.key}
            className="flex items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white p-4 sm:p-5"
          >
            <span className="min-w-0">
              <span className={clsx(LABEL, 'block truncate')}>{card.label}</span>
              {stats === undefined ? (
                <Skeleton className="mt-2 h-7 w-10" />
              ) : (
                <span className="mt-1 block text-2xl font-extrabold text-gray-900 sm:text-[1.625rem]">
                  {stats[card.key].toLocaleString()}
                </span>
              )}
            </span>
            <span className="hidden h-11 w-11 flex-none place-items-center rounded-xl bg-blue-50 text-blue-600 sm:grid">
              <Icon className="h-5 w-5" aria-hidden />
            </span>
          </div>
        );
      })}
    </div>
  );
}

// ── Actions ─────────────────────────────────────────────────────────────────────────────────────

interface IActions {
  canManage: boolean;
  busyId: number | null;
  onFavorite: (chart: ChartItem) => void;
  onEdit: (chart: ChartItem) => void;
  onDuplicate: (chart: ChartItem) => void;
  onUsage: (chart: ChartItem) => void;
  onDelete: (chart: ChartItem) => void;
}

function ActionButton({
  label,
  onClick,
  danger = false,
  pressed,
  busy = false,
  children
}: {
  label: string;
  onClick: () => void;
  danger?: boolean;
  pressed?: boolean;
  busy?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        aria-pressed={pressed}
        disabled={busy}
        onClick={(event) => {
          event.stopPropagation();
          event.preventDefault();
          onClick();
        }}
        className={clsx(
          'grid h-8 w-8 place-items-center rounded-md transition-colors disabled:cursor-wait',
          danger ? 'text-red-600 hover:bg-red-50' : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900'
        )}
      >
        {busy ? <Spinner className="h-4 w-4" /> : children}
      </button>
    </Tooltip>
  );
}

function Actions({ chart, actions }: { chart: ChartItem; actions: IActions }): ReactElement {
  return (
    <div className="flex flex-none items-center gap-0.5">
      <ActionButton
        label={chart.is_favorite ? 'Remove from favorites' : 'Add to favorites'}
        pressed={chart.is_favorite}
        onClick={() => actions.onFavorite(chart)}
      >
        <Star className={clsx('h-4 w-4', chart.is_favorite && 'fill-amber-600 text-amber-600')} aria-hidden />
      </ActionButton>
      {actions.canManage && (
        <>
          <ActionButton label="Edit chart" onClick={() => actions.onEdit(chart)}>
            <Pencil className="h-4 w-4" aria-hidden />
          </ActionButton>
          <ActionButton
            label="Duplicate chart"
            busy={actions.busyId === chart.id}
            onClick={() => actions.onDuplicate(chart)}
          >
            <Copy className="h-4 w-4" aria-hidden />
          </ActionButton>
        </>
      )}
      <ActionButton label="Where it's used" onClick={() => actions.onUsage(chart)}>
        <GitFork className="h-4 w-4" aria-hidden />
      </ActionButton>
      {actions.canManage && (
        <ActionButton label="Delete chart" danger onClick={() => actions.onDelete(chart)}>
          <Trash2 className="h-4 w-4" aria-hidden />
        </ActionButton>
      )}
    </div>
  );
}

// ── Grid ────────────────────────────────────────────────────────────────────────────────────────

function Fact({ label, children }: { label: string; children: ReactNode }): ReactElement {
  return (
    <div className="min-w-0">
      <dt className={LABEL}>{label}</dt>
      <dd className="mt-0.5 truncate text-[0.8125rem] font-medium text-gray-900">{children}</dd>
    </div>
  );
}

function TypeBadge({ name }: { name: string }): ReactElement {
  return (
    <span className="flex-none rounded bg-gray-100 px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wide text-gray-600 uppercase">
      {name}
    </span>
  );
}

function ChartCard({
  chart,
  typeName,
  now,
  actions
}: {
  chart: ChartItem;
  typeName: string;
  now: number;
  actions: IActions;
}): ReactElement {
  return (
    <article className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-gray-200 bg-white transition-shadow hover:shadow-md">
      <Link to={`/app/charts/${chart.id}/edit`} className="flex items-start gap-3 px-4 pt-3.5 pb-3">
        <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-blue-50 text-blue-600">
          <ChartTypeIcon type={chart.chart_type} className="h-[1.125rem] w-[1.125rem]" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-bold text-gray-900" title={chart.name}>
            {chart.name}
          </span>
          <span className="mt-0.5 flex items-center gap-1 text-xs text-gray-500">
            <Database className="h-3 w-3 flex-none" aria-hidden />
            <span className="truncate" title={chart.dataset_name ?? undefined}>
              {chart.dataset_name ?? 'Dataset deleted'}
            </span>
          </span>
        </span>
        <TypeBadge name={typeName} />
      </Link>
      <Link
        to={`/app/charts/${chart.id}/edit`}
        aria-hidden
        tabIndex={-1}
        className="mx-4 block h-[5.5rem] rounded-lg bg-gray-50 px-6 py-2"
      >
        <ChartIllustration type={chart.chart_type} />
      </Link>
      <dl className="grid flex-1 grid-cols-2 gap-x-4 gap-y-3 px-4 py-3.5">
        <Fact label="Source">{chart.dataset_name ?? '-'}</Fact>
        <Fact label="Type">{typeName}</Fact>
        <Fact label="Mode">{modeText(chart.cache_timeout)}</Fact>
        <Fact label="Updated">{updatedText(chart.updated_at, now)}</Fact>
      </dl>
      <p className="truncate px-4 pb-3 text-xs text-gray-500">{usageText(chart)}</p>
      <div className="flex items-center justify-between gap-2 border-t border-gray-200 py-1.5 pr-2 pl-4">
        <p className="font-mono text-xs text-gray-500">ID: #{chart.id}</p>
        <Actions chart={chart} actions={actions} />
      </div>
    </article>
  );
}

// ── List ────────────────────────────────────────────────────────────────────────────────────────

function ChartTable({
  charts,
  typeName,
  now,
  actions
}: {
  charts: ChartItem[];
  typeName: (key: string) => string;
  now: number;
  actions: IActions;
}): ReactElement {
  const navigate = useNavigate();
  return (
    <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[60rem] table-fixed text-left">
          <thead className={clsx('border-b border-gray-200 bg-gray-50', LABEL)}>
            <tr>
              <th scope="col" className="w-[28%] px-4 py-3">
                Name
              </th>
              <th scope="col" className="w-[18%] px-4 py-3">
                Dataset
              </th>
              <th scope="col" className="w-[11%] px-4 py-3">
                Type
              </th>
              <th scope="col" className="w-[13%] px-4 py-3">
                Mode
              </th>
              <th scope="col" className="w-[9%] px-4 py-3">
                Updated
              </th>
              <th scope="col" className="w-[14%] px-4 py-3">
                Usage
              </th>
              <th scope="col" className="w-[11rem] px-4 py-3">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {charts.map((chart) => (
              <tr
                key={chart.id}
                onClick={() => navigate(`/app/charts/${chart.id}/edit`)}
                className="h-11 cursor-pointer align-middle hover:bg-gray-50"
              >
                <td className="px-4 py-2">
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="grid h-8 w-8 flex-none place-items-center rounded-lg bg-blue-50 text-blue-600">
                      <ChartTypeIcon type={chart.chart_type} className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                      <Link
                        to={`/app/charts/${chart.id}/edit`}
                        onClick={(event) => event.stopPropagation()}
                        className="block truncate text-sm font-semibold text-gray-900 hover:text-blue-600"
                        title={chart.name}
                      >
                        {chart.name}
                      </Link>
                      <p className="font-mono text-xs text-gray-500">ID: #{chart.id}</p>
                    </div>
                  </div>
                </td>
                <td className="truncate px-4 py-2 text-sm text-gray-700">{chart.dataset_name ?? '-'}</td>
                <td className="truncate px-4 py-2 text-sm text-gray-700">{typeName(chart.chart_type)}</td>
                <td className="truncate px-4 py-2 text-sm text-gray-700">{modeText(chart.cache_timeout)}</td>
                <td className="truncate px-4 py-2 text-sm text-gray-700">{updatedText(chart.updated_at, now)}</td>
                <td className="truncate px-4 py-2 text-sm text-gray-700" title={usageText(chart)}>
                  {usageText(chart)}
                </td>
                <td className="px-4 py-2">
                  <div className="flex justify-end">
                    <Actions chart={chart} actions={actions} />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── States ──────────────────────────────────────────────────────────────────────────────────────

function Notice({ children, dashed = false }: { children: ReactNode; dashed?: boolean }): ReactElement {
  return (
    <div
      className={clsx(
        'flex flex-col items-center rounded-2xl border bg-white px-6 py-12 text-center',
        dashed ? 'border-dashed border-gray-300' : 'border-gray-200'
      )}
    >
      {children}
    </div>
  );
}

function Loading({ view }: { view: View }): ReactElement {
  if (view === 'list') {
    return (
      <div className="space-y-3 rounded-xl border border-gray-200 bg-white p-4" aria-busy>
        {Array.from({ length: 5 }, (_, index) => (
          <Skeleton key={index} className="h-10 w-full" />
        ))}
      </div>
    );
  }
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(15.625rem,1fr))] gap-4" aria-busy>
      {Array.from({ length: 5 }, (_, index) => (
        <Skeleton key={index} className="h-[18rem] w-full rounded-xl" />
      ))}
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function ChartsPage(): ReactElement {
  const { me, can } = useSession();
  const canManage = can('charts.manage');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const state = listStateFrom(params);
  const [storedView, setStoredView] = useStoredView(me.user.id);
  const view = state.view ?? storedView;
  const now = useNow();
  const types = useChartTypes();
  const typeName = (key: string): string => types.data?.find((type) => type.key === key)?.name ?? key;

  const [search, setSearch] = useState(state.q);
  const settled = useDebounced(search.trim(), 300);

  const update = (patch: Partial<IChartListState>, replace = false): void => {
    setParams(paramsFrom({ ...state, ...patch }), { replace });
  };

  useEffect(() => {
    if (settled !== state.q) setParams(paramsFrom({ ...state, q: settled, page: 1 }), { replace: true });
    // Only a settled search moves the address; the rest of `state` is read fresh from it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  useEffect(() => {
    setSearch((current) => (current.trim() === state.q ? current : state.q));
  }, [state.q]);

  const [pickerOpen, setPickerOpen] = useState(false);

  // The quick launcher's "Create a chart" lands on `/app/charts?new=1`: open the picker and drop the flag.
  useEffect(() => {
    if (params.get('new') !== '1') return;
    if (canManage) setPickerOpen(true);
    const next = new URLSearchParams(params);
    next.delete('new');
    setParams(next, { replace: true });
  }, [params, setParams, canManage]);
  const [deleting, setDeleting] = useState<ChartItem | null>(null);
  const [usage, setUsage] = useState<ChartItem | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const stats = useChartStats();
  const list = useCharts({ page: state.page, q: state.q, sort: state.sort, type: state.type, scope: state.scope });
  const rows = list.data?.data ?? [];
  const total = list.data?.meta.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  useEffect(() => {
    if (list.data && rows.length === 0 && state.page > 1) update({ page: Math.max(1, pages) }, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list.data, rows.length]);

  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: CHARTS_KEY });

  const actions: IActions = {
    canManage,
    busyId,
    onFavorite: (chart) => {
      setFavorite(chart.id, !chart.is_favorite)
        .catch((error: unknown) => toast.error(error))
        .finally(() => void refresh());
    },
    onEdit: (chart) => navigate(`/app/charts/${chart.id}/edit`),
    onDuplicate: (chart) => {
      setBusyId(chart.id);
      duplicateChart(chart.id)
        .then(() => {
          toast.success('Chart duplicated');
          update({ page: 1, sort: '-updated_at' });
        })
        .catch((error: unknown) => toast.error(error))
        .finally(() => {
          setBusyId(null);
          void refresh();
        });
    },
    onUsage: setUsage,
    onDelete: setDeleting
  };

  const filtering = state.q !== '' || state.scope !== 'all' || state.type !== '';
  const typeOptions = [
    { value: 'all', label: 'Type: All' },
    ...(types.data ?? []).map((type) => ({ value: type.key, label: type.name }))
  ];

  let body: ReactNode;
  if (list.isError) {
    body = (
      <div role="alert" className="rounded-2xl border border-red-200 bg-white px-5 py-4 text-sm">
        <p className="flex items-center gap-2 font-semibold text-red-700">
          <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
          Couldn&apos;t load charts.
        </p>
        <p className="mt-1 text-gray-700">{list.error.message}</p>
        {list.error instanceof ApiError && list.error.requestId && (
          <p className="mt-1 text-xs text-gray-500">Request ID: {list.error.requestId}</p>
        )}
        <Button variant="outline" size="sm" className="mt-3" onClick={() => void list.refetch()}>
          Try again
        </Button>
      </div>
    );
  } else if (list.isPending) {
    body = <Loading view={view} />;
  } else if (total === 0 && !filtering) {
    body = (
      <Notice dashed>
        <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
          <ChartColumn className="h-6 w-6" aria-hidden />
        </span>
        <h2 className="mt-4 text-lg font-bold text-gray-900">No charts yet</h2>
        <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
          Each chart takes one dataset and answers one question about it. Choose a type, drop columns onto it, then save
          it for use on boards.
        </p>
        {canManage && (
          <Button className="mt-5" onClick={() => setPickerOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden />
            Create Chart
          </Button>
        )}
      </Notice>
    );
  } else if (rows.length === 0) {
    body = (
      <Notice>
        <p className="text-sm text-gray-700">No charts match your filters.</p>
        <button
          type="button"
          onClick={() => {
            setSearch('');
            update({ q: '', scope: 'all', type: '', page: 1 });
          }}
          className="mt-2 text-sm font-semibold text-blue-600 hover:text-blue-700"
        >
          Clear filters
        </button>
      </Notice>
    );
  } else {
    body = (
      <>
        {view === 'grid' ? (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(15.625rem,1fr))] gap-4">
            {rows.map((chart) => (
              <ChartCard
                key={chart.id}
                chart={chart}
                typeName={typeName(chart.chart_type)}
                now={now}
                actions={actions}
              />
            ))}
          </div>
        ) : (
          <ChartTable charts={rows} typeName={typeName} now={now} actions={actions} />
        )}
        <ListFooter className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white px-4 py-3">
          <p className="text-sm text-gray-600">{showingText(state.page, total)}</p>
          <Pager page={state.page} pages={pages} onPage={(page) => update({ page })} />
        </ListFooter>
      </>
    );
  }

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Charts</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">{SUBTITLE}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label="View" className="flex rounded-lg border border-gray-200 bg-gray-100 p-0.5">
            {(
              [
                { value: 'grid', label: 'Grid view', icon: LayoutGrid },
                { value: 'list', label: 'List view', icon: List }
              ] as const
            ).map((option) => {
              const Icon = option.icon;
              const active = view === option.value;
              return (
                <Tooltip key={option.value} label={option.label} side="bottom">
                  <button
                    type="button"
                    aria-label={option.label}
                    aria-pressed={active}
                    onClick={() => {
                      setStoredView(option.value);
                      if (state.view) update({ view: null }, true);
                    }}
                    className={clsx(
                      'grid h-9 w-10 place-items-center rounded-md transition-colors',
                      active ? 'bg-white text-blue-600 shadow-xs' : 'text-gray-500 hover:text-gray-800'
                    )}
                  >
                    <Icon className="h-4 w-4" />
                  </button>
                </Tooltip>
              );
            })}
          </div>
          {canManage && (
            <Button size="lg" onClick={() => setPickerOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              Create Chart
            </Button>
          )}
        </div>
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        <StatCards stats={stats.data} />

        <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-4 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search charts"
              placeholder="Search charts..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full sm:w-[11.5rem]">
              <ArrowUpDown
                className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-gray-600"
                aria-hidden
              />
              <Select
                value={state.sort}
                options={SORTS.map((option) => ({ value: option.value, label: option.label }))}
                onChange={(value) => isSort(value) && update({ sort: value, page: 1 })}
                aria-label="Sort"
                className="!h-10 !pl-9 !text-sm"
              />
            </div>
            <div className="w-full sm:w-[11.5rem]">
              <Select
                value={state.type || 'all'}
                options={typeOptions}
                onChange={(value) => update({ type: value === 'all' ? '' : value, page: 1 })}
                aria-label="Type"
                className="!h-10 !text-sm"
              />
            </div>
            <span className="hidden h-6 w-px bg-gray-200 sm:block" aria-hidden />
            <div role="group" aria-label="Show" className="flex flex-wrap gap-1.5">
              {SCOPES.map((chip) => {
                const active = state.scope === chip.value;
                return (
                  <button
                    key={chip.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => update({ scope: chip.value, page: 1 })}
                    className={clsx(
                      'h-8 rounded-full px-3.5 text-[0.8125rem] font-semibold transition-colors',
                      active ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-800 hover:bg-gray-200'
                    )}
                  >
                    {chip.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className={LIST_FILL}>{body}</div>
      </div>

      {types.data && (
        <ChartPicker
          open={pickerOpen}
          types={types.data}
          onClose={() => setPickerOpen(false)}
          onSelect={(key) => navigate(`/app/charts/new/edit?chart_type=${key}`)}
        />
      )}
      <DeleteChartDialog
        chart={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={() => {
          setDeleting(null);
          void refresh();
        }}
      />
      <UsageDialog chart={usage} onClose={() => setUsage(null)} />
    </div>
  );
}
