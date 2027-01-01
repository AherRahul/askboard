/**
 * Datasets, /app/datasets (plan 03, 3.1 to 3.7): counts, a filter bar, the datasets as cards or a list,
 * and the pager. Filter, search, sort, view and page live in the address, so Back returns to the same
 * list. Create Dataset, Refresh import and Delete need datasets.manage.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpDown,
  ChartColumn,
  ChevronRight,
  Cloud,
  CloudDownload,
  Database,
  LayoutGrid,
  List,
  LucideIcon,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Search,
  Table2,
  Trash2,
  TriangleAlert
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Menu, MenuContent, MenuItem, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useConnections } from '../databases/databases-api';
import { formatCreated, timeAgo } from '../databases/databases-logic';
import { useSession } from '../session/session';
import { DATASETS_KEY, DatasetItem, DatasetStats, refreshImport, useDatasets, useDatasetStats } from './datasets-api';
import {
  Filter,
  FILTERS,
  footerText,
  IListState,
  isImporting,
  isSort,
  kindOf,
  listStateFrom,
  modeText,
  PAGE_SIZE,
  paramsFrom,
  rowsText,
  showingText,
  SORTS,
  sourceText,
  statusOf,
  usedByText,
  View
} from './datasets-logic';
import { DatasetIcon, LABEL, StatusBadge } from './dataset-visuals';
import DeleteDatasetDialog from './delete-dataset-dialog';
import NewDatasetDialog from './new-dataset-dialog';

const SUBTITLE = 'Browse and manage the tables and saved queries your charts read from.';

/** The grid/list choice, remembered per person in this browser; `?view=` wins when present. */
function useStoredView(userId: number): [View, (view: View) => void] {
  const key = `dataviz.datasets.view.${userId}`;
  const [view, setView] = useState<View>(() => (localStorage.getItem(key) === 'list' ? 'list' : 'grid'));
  const change = (next: View): void => {
    localStorage.setItem(key, next);
    setView(next);
  };
  return [view, change];
}

/** "Imported 2h ago" moves on by itself. */
function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

// ── Stat cards (3.2) ────────────────────────────────────────────────────────────────────────────

const STAT_CARDS: { filter: Filter; key: keyof DatasetStats; label: string; icon: LucideIcon }[] = [
  { filter: 'all', key: 'total', label: 'Total datasets', icon: Database },
  { filter: 'physical', key: 'table', label: 'Physical tables', icon: Table2 },
  { filter: 'virtual', key: 'sql', label: 'Virtual views', icon: Cloud },
  { filter: 'imported', key: 'import', label: 'Imported', icon: CloudDownload }
];

function StatCards({
  stats,
  filter,
  onFilter
}: {
  stats: DatasetStats | undefined;
  filter: Filter;
  onFilter: (filter: Filter) => void;
}): ReactElement {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {STAT_CARDS.map((card) => {
        const active = filter === card.filter;
        const Icon = card.icon;
        return (
          <button
            key={card.key}
            type="button"
            aria-pressed={active}
            onClick={() => onFilter(card.filter)}
            className={clsx(
              'flex items-center justify-between gap-3 rounded-2xl border bg-white p-4 text-left transition-colors sm:p-5',
              active ? 'border-blue-600 ring-1 ring-blue-600' : 'border-gray-200 hover:border-gray-300'
            )}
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
          </button>
        );
      })}
    </div>
  );
}

// ── Actions on a card or row (3.4) ──────────────────────────────────────────────────────────────

interface IActions {
  canManage: boolean;
  refreshingId: number | null;
  onChart: (dataset: DatasetItem) => void;
  onRefresh: (dataset: DatasetItem) => void;
  onDelete: (dataset: DatasetItem) => void;
}

function ActionButton({
  label,
  onClick,
  danger = false,
  busy = false,
  children
}: {
  label: string;
  onClick: () => void;
  danger?: boolean;
  busy?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        disabled={busy}
        onClick={(event) => {
          event.stopPropagation();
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

function Actions({ dataset, actions }: { dataset: DatasetItem; actions: IActions }): ReactElement {
  return (
    <div className="flex flex-none items-center gap-0.5">
      <ActionButton label="Create chart from dataset" onClick={() => actions.onChart(dataset)}>
        <ChartColumn className="h-4 w-4" aria-hidden />
      </ActionButton>
      {actions.canManage && dataset.query_mode === 'import' && (
        <ActionButton
          label="Refresh import"
          busy={actions.refreshingId === dataset.id || isImporting(dataset)}
          onClick={() => actions.onRefresh(dataset)}
        >
          <RefreshCw className="h-4 w-4" aria-hidden />
        </ActionButton>
      )}
      {actions.canManage && (
        <ActionButton label="Delete dataset" danger onClick={() => actions.onDelete(dataset)}>
          <Trash2 className="h-4 w-4" aria-hidden />
        </ActionButton>
      )}
    </div>
  );
}

// ── Grid (3.4) ──────────────────────────────────────────────────────────────────────────────────

function Fact({ label, children }: { label: string; children: ReactNode }): ReactElement {
  return (
    <div className="min-w-0">
      <dt className={LABEL}>{label}</dt>
      <dd className="mt-0.5 truncate text-[0.8125rem] font-medium text-gray-900">{children}</dd>
    </div>
  );
}

function DatasetCard({
  dataset,
  now,
  actions
}: {
  dataset: DatasetItem;
  now: number;
  actions: IActions;
}): ReactElement {
  const footer = footerText(dataset, now);
  return (
    <article className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-gray-200 bg-white transition-shadow hover:shadow-md">
      <Link
        to={`/app/datasets/${dataset.id}`}
        className="flex items-center gap-3 border-b border-gray-200 bg-slate-50 px-4 py-3"
      >
        <DatasetIcon kind={kindOf(dataset)} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-bold text-gray-900" title={dataset.name}>
            {dataset.name}
          </span>
          <span className="block truncate text-xs text-gray-500">{dataset.connection_name ?? 'No connection'}</span>
        </span>
        <StatusBadge status={statusOf(dataset)} error={dataset.import_error} />
      </Link>
      <dl className="grid flex-1 grid-cols-2 gap-x-4 gap-y-3 px-4 py-3.5">
        <Fact label="Source">{sourceText(dataset)}</Fact>
        <Fact label="Mode">{modeText(dataset.query_mode)}</Fact>
        <Fact label="Rows">{rowsText(dataset)}</Fact>
        <Fact label="Used by">{usedByText(dataset.charts_count)}</Fact>
      </dl>
      <div className="flex items-center justify-between gap-2 border-t border-gray-200 py-1.5 pr-2 pl-4">
        <p className="min-w-0 truncate text-xs text-gray-500" title={footer}>
          {footer}
        </p>
        <Actions dataset={dataset} actions={actions} />
      </div>
    </article>
  );
}

function DatasetGrid({
  datasets,
  now,
  actions
}: {
  datasets: DatasetItem[];
  now: number;
  actions: IActions;
}): ReactElement {
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(15.625rem,1fr))] gap-4">
      {datasets.map((dataset) => (
        <DatasetCard key={dataset.id} dataset={dataset} now={now} actions={actions} />
      ))}
    </div>
  );
}

// ── List (3.5) ──────────────────────────────────────────────────────────────────────────────────

function DatasetTable({
  datasets,
  now,
  actions
}: {
  datasets: DatasetItem[];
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
              <th scope="col" className="w-[26%] px-4 py-3">
                Name
              </th>
              <th scope="col" className="w-[14%] px-4 py-3">
                Source
              </th>
              <th scope="col" className="w-[11%] px-4 py-3">
                Mode
              </th>
              <th scope="col" className="w-[8%] px-4 py-3">
                Rows
              </th>
              <th scope="col" className="w-[9%] px-4 py-3">
                Used by
              </th>
              <th scope="col" className="w-[14%] px-4 py-3">
                Freshness
              </th>
              <th scope="col" className="w-[9%] px-4 py-3">
                Updated
              </th>
              <th scope="col" className="w-[9rem] px-4 py-3">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {datasets.map((dataset) => {
              const freshness = footerText(dataset, now).replace(/^Freshness: /, '');
              return (
                <tr
                  key={dataset.id}
                  onClick={() => navigate(`/app/datasets/${dataset.id}`)}
                  className="h-11 cursor-pointer align-middle hover:bg-gray-50"
                >
                  <td className="px-4 py-2">
                    <div className="flex min-w-0 items-center gap-3">
                      <DatasetIcon kind={kindOf(dataset)} />
                      <div className="min-w-0">
                        <Link
                          to={`/app/datasets/${dataset.id}`}
                          onClick={(event) => event.stopPropagation()}
                          className="block truncate text-sm font-semibold text-gray-900 hover:text-blue-600"
                          title={dataset.name}
                        >
                          {dataset.name}
                        </Link>
                        <p className="truncate text-xs text-gray-500">{dataset.connection_name ?? 'No connection'}</p>
                      </div>
                      <StatusBadge status={statusOf(dataset)} error={dataset.import_error} />
                    </div>
                  </td>
                  <td className="truncate px-4 py-2 text-sm text-gray-700">{sourceText(dataset)}</td>
                  <td className="truncate px-4 py-2 text-sm text-gray-700">{modeText(dataset.query_mode)}</td>
                  <td className="truncate px-4 py-2 text-sm text-gray-700">{rowsText(dataset)}</td>
                  <td className="truncate px-4 py-2 text-sm text-gray-700">{usedByText(dataset.charts_count)}</td>
                  <td className="truncate px-4 py-2 text-sm text-gray-700" title={freshness}>
                    {freshness}
                  </td>
                  <td className="px-4 py-2 text-sm text-gray-700">
                    <Tooltip label={formatCreated(dataset.updated_at)} side="top">
                      <span>{timeAgo(dataset.updated_at, now)}</span>
                    </Tooltip>
                  </td>
                  <td className="px-4 py-2">
                    <div className="flex justify-end">
                      <Actions dataset={dataset} actions={actions} />
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── States (3.6) ────────────────────────────────────────────────────────────────────────────────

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
        <Skeleton key={index} className="h-[12.5rem] w-full rounded-xl" />
      ))}
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function DatasetsPage(): ReactElement {
  const { me, can } = useSession();
  const canManage = can('datasets.manage');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const state = listStateFrom(params);
  const [storedView, setStoredView] = useStoredView(me.user.id);
  const view = state.view ?? storedView;
  const now = useNow();

  // The search box answers each key at once; the list follows 300 ms after the last one.
  const [search, setSearch] = useState(state.q);
  const settled = useDebounced(search.trim(), 300);

  const update = (patch: Partial<IListState>, replace = false): void => {
    setParams(paramsFrom({ ...state, ...patch }), { replace });
  };

  useEffect(() => {
    if (settled !== state.q) setParams(paramsFrom({ ...state, q: settled, page: 1 }), { replace: true });
    // Only a settled search moves the address; the rest of `state` is read fresh from it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  // Back or a link changed `?q=`: show it in the box.
  useEffect(() => {
    setSearch((current) => (current.trim() === state.q ? current : state.q));
  }, [state.q]);

  const [createOpen, setCreateOpen] = useState(false);
  const [deleting, setDeleting] = useState<DatasetItem | null>(null);
  const [refreshingId, setRefreshingId] = useState<number | null>(null);

  const stats = useDatasetStats();
  const list = useDatasets({ page: state.page, q: state.q, sort: state.sort, filter: state.filter });
  // Only someone who may open Sources can learn there are none (the empty state's wording).
  const connections = useConnections(can('databases.read'));
  const noConnections = connections.data !== undefined && connections.data.length === 0;

  const rows = list.data?.data ?? [];
  const total = list.data?.meta.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  // The last dataset of a page was deleted: step back a page.
  useEffect(() => {
    if (list.data && rows.length === 0 && state.page > 1) update({ page: Math.max(1, pages) }, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list.data, rows.length]);

  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: DATASETS_KEY });

  const actions: IActions = {
    canManage,
    refreshingId,
    onChart: (dataset) => navigate(`/app/charts/new/edit?chart_type=table&dataset_id=${dataset.id}`),
    onRefresh: (dataset) => {
      setRefreshingId(dataset.id);
      refreshImport(dataset.id)
        .then(() => toast.success('Import started'))
        .catch((error: unknown) => toast.error(error))
        .finally(() => {
          setRefreshingId(null);
          void refresh();
        });
    },
    onDelete: setDeleting
  };

  const filtering = state.q !== '' || state.filter !== 'all';
  const createButton = canManage && (
    <Button size="lg" onClick={() => setCreateOpen(true)}>
      <Plus className="h-4 w-4" aria-hidden />
      Create Dataset
    </Button>
  );

  let body: ReactNode;
  if (list.isError) {
    body = (
      <div role="alert" className="rounded-2xl border border-red-200 bg-white px-5 py-4 text-sm">
        <p className="flex items-center gap-2 font-semibold text-red-700">
          <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
          Couldn&apos;t load datasets.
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
          <Database className="h-6 w-6" aria-hidden />
        </span>
        <h2 className="mt-4 text-lg font-bold text-gray-900">No datasets yet</h2>
        <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
          {noConnections
            ? 'First add a source. Then you can turn any of its tables into a dataset.'
            : 'Datasets are the tables and queries your charts read. Create one from a table or a SQL query.'}
        </p>
        <div className="mt-5 flex flex-wrap justify-center gap-2">
          {noConnections ? (
            can('databases.manage') && (
              <Button onClick={() => navigate('/app/databases')}>
                <Plus className="h-4 w-4" aria-hidden />
                Add a source
              </Button>
            )
          ) : (
            <>
              {canManage && (
                <Button onClick={() => setCreateOpen(true)}>
                  <Plus className="h-4 w-4" aria-hidden />
                  Create Dataset
                </Button>
              )}
              {can('sqllab.execute') && (
                <Button variant="outline" onClick={() => navigate('/app/sqllab')}>
                  Open SQL editor
                </Button>
              )}
            </>
          )}
        </div>
      </Notice>
    );
  } else if (rows.length === 0) {
    body = (
      <Notice>
        <p className="text-sm text-gray-700">No datasets match your search.</p>
        <button
          type="button"
          onClick={() => {
            setSearch('');
            update({ q: '', filter: 'all', page: 1 });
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
          <DatasetGrid datasets={rows} now={now} actions={actions} />
        ) : (
          <DatasetTable datasets={rows} now={now} actions={actions} />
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
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Datasets</h1>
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
          {can('sqllab.execute') && (
            <Button
              variant="outline"
              size="lg"
              className="hidden 2xl:inline-flex"
              onClick={() => navigate('/app/sqllab')}
            >
              Open SQL editor
              <ChevronRight className="h-4 w-4" aria-hidden />
            </Button>
          )}
          <Menu>
            <MenuTrigger asChild>
              <Button variant="outline" size="lg" aria-label="More" className="!w-11 !px-0">
                <MoreHorizontal className="h-5 w-5" aria-hidden />
              </Button>
            </MenuTrigger>
            <MenuContent>
              <MenuItem onSelect={() => navigate('/app/sqllab')}>Open SQL editor</MenuItem>
              <MenuItem onSelect={() => navigate('/app/pythonlab')}>Open Python editor</MenuItem>
            </MenuContent>
          </Menu>
          {createButton}
        </div>
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        <StatCards stats={stats.data} filter={state.filter} onFilter={(filter) => update({ filter, page: 1 })} />

        <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-4 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search datasets"
              placeholder="Search datasets…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full sm:w-[12.5rem]">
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
            <span className="hidden h-6 w-px bg-gray-200 sm:block" aria-hidden />
            <div role="group" aria-label="Show" className="flex flex-wrap gap-1.5">
              {FILTERS.map((chip) => {
                const active = state.filter === chip.value;
                return (
                  <button
                    key={chip.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => update({ filter: chip.value, page: 1 })}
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

      <NewDatasetDialog open={createOpen} onClose={() => setCreateOpen(false)} />
      <DeleteDatasetDialog
        dataset={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={() => {
          setDeleting(null);
          void refresh();
        }}
      />
    </div>
  );
}
