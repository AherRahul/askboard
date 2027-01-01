/**
 * Boards, /app/dashboards (plan 05, 3.1 to 3.6): the header with the view toggle, the "..." menu and
 * "+ New board"; a filter card (search, sort, All Assets / Favorites / Archived); the boards as
 * cards or a table; the pager. Search, sort, scope, view and page live in the address.
 *
 * A card's "DRAFT" badge publishes the board in one click ("PUBLISHED" takes it back to draft). Its
 * icons: favourite and archive (on hover), export (the file "Import board" accepts), share (Phase 06)
 * and delete.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  Archive,
  ArchiveRestore,
  ArrowUpDown,
  BarChart3,
  Download,
  FileUp,
  LayoutDashboard,
  LayoutGrid,
  List,
  MoreHorizontal,
  Plus,
  Search,
  Share2,
  Star,
  Trash2,
  TriangleAlert,
  Tv
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Dialog, DialogContent, Menu, MenuContent, MenuItem, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSourceOptions } from '../charts/charts-api';
import { useSession } from '../session/session';
import { ShareDialog } from '../sharing/share-dialog';
import {
  createDashboard,
  DashboardItem,
  DASHBOARDS_KEY,
  deleteDashboard,
  exportDashboard,
  importDashboard,
  patchDashboard,
  setDashboardFavorite,
  useDashboards
} from './dashboards-api';
import {
  cardDate,
  chartCountText,
  IDashboardListState,
  isSort,
  listStateFrom,
  PAGE_SIZE,
  paramsFrom,
  SCOPES,
  showingText,
  SORTS,
  View
} from './dashboards-logic';

const SUBTITLE = 'Find, open and organise your boards.';

function useStoredView(userId: number): [View, (view: View) => void] {
  const key = `dataviz.dashboards.view.${userId}`;
  const [view, setView] = useState<View>(() => (localStorage.getItem(key) === 'list' ? 'list' : 'grid'));
  return [
    view,
    (next: View) => {
      localStorage.setItem(key, next);
      setView(next);
    }
  ];
}

// ── Actions ─────────────────────────────────────────────────────────────────────────────────────

interface IActions {
  canManage: boolean;
  busyId: number | null;
  onFavorite: (item: DashboardItem) => void;
  onArchive: (item: DashboardItem) => void;
  onPublish: (item: DashboardItem) => void;
  onExport: (item: DashboardItem) => void;
  onShare: (item: DashboardItem) => void;
  onDelete: (item: DashboardItem) => void;
}

function IconAction({
  label,
  onClick,
  danger = false,
  pressed,
  disabled = false,
  className,
  children
}: {
  label: string;
  onClick?: () => void;
  danger?: boolean;
  pressed?: boolean;
  disabled?: boolean;
  className?: string;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <span className={clsx('inline-flex', className)}>
        <button
          type="button"
          aria-label={label}
          aria-pressed={pressed}
          disabled={disabled}
          onClick={(event) => {
            event.preventDefault();
            event.stopPropagation();
            onClick?.();
          }}
          className={clsx(
            'grid h-8 w-8 place-items-center rounded-md transition-colors disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-transparent',
            danger ? 'text-red-600 hover:bg-red-50' : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900'
          )}
        >
          {children}
        </button>
      </span>
    </Tooltip>
  );
}

function StatusBadge({ item, actions }: { item: DashboardItem; actions: IActions }): ReactElement {
  const published = item.publish_state !== 'draft-only';
  const label = published ? 'PUBLISHED' : 'DRAFT';
  const className = clsx(
    'inline-flex h-6 items-center rounded-full px-2.5 text-[0.6875rem] font-bold tracking-wide',
    published ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-600'
  );
  if (!actions.canManage) return <span className={className}>{label}</span>;
  return (
    <button
      type="button"
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        actions.onPublish(item);
      }}
      disabled={actions.busyId === item.id}
      title={published ? 'Take it back to draft' : 'Publish it'}
      className={clsx(className, 'hover:ring-1 hover:ring-current disabled:opacity-60')}
    >
      {actions.busyId === item.id ? <Spinner className="mr-1 h-3 w-3" /> : null}
      {label}
    </button>
  );
}

function Owner({ item }: { item: DashboardItem }): ReactElement {
  const person = item.created_by_user;
  return (
    <span className="flex min-w-0 items-center gap-1.5">
      <span className="grid h-6 w-6 flex-none place-items-center rounded-full bg-blue-100 text-[0.625rem] font-bold text-blue-700">
        {person?.initials ?? '?'}
      </span>
      <span className="truncate text-[0.8125rem] text-gray-700">{person?.name ?? 'Unknown'}</span>
    </span>
  );
}

function RowIcons({ item, actions }: { item: DashboardItem; actions: IActions }): ReactElement {
  return (
    <div className="flex flex-none items-center gap-0.5">
      <IconAction label="Export board" onClick={() => actions.onExport(item)}>
        <Download className="h-4 w-4" aria-hidden />
      </IconAction>
      {actions.canManage && (
        <IconAction label="Share" onClick={() => actions.onShare(item)}>
          <Share2 className="h-4 w-4" aria-hidden />
        </IconAction>
      )}
      {actions.canManage && (
        <IconAction label="Delete board" danger onClick={() => actions.onDelete(item)}>
          <Trash2 className="h-4 w-4" aria-hidden />
        </IconAction>
      )}
    </div>
  );
}

function DashboardCard({ item, actions }: { item: DashboardItem; actions: IActions }): ReactElement {
  return (
    <article className="group relative flex min-w-0 flex-col rounded-xl border border-gray-200 bg-white transition-all hover:-translate-y-0.5 hover:border-blue-400 hover:shadow-md">
      {/* The title's link covers the whole card (its ::after); the badge and the icons sit above it, so no
          button is nested inside the link. */}
      <div className="flex flex-1 flex-col p-4">
        <span className="grid h-10 w-10 place-items-center rounded-lg bg-blue-600 text-white">
          <LayoutDashboard className="h-5 w-5" aria-hidden />
        </span>
        <Link
          to={`/app/dashboards/${item.slug}`}
          title={item.name}
          className="mt-3 block truncate text-[0.9375rem] font-bold text-blue-700 after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-blue-600"
        >
          {item.name}
        </Link>
        <span className="relative z-10 mt-2 flex w-fit items-center gap-2">
          <StatusBadge item={item} actions={actions} />
          <span className="text-xs text-gray-500">{chartCountText(item.chart_count)}</span>
        </span>
      </div>
      {/* Favourite and archive show on hover (and keep showing while focused or a favourite). */}
      <div className="absolute top-3 right-3 z-10 flex gap-0.5">
        <IconAction
          label={item.is_favorite ? 'Remove from favorites' : 'Add to favorites'}
          pressed={item.is_favorite}
          onClick={() => actions.onFavorite(item)}
          className={clsx(!item.is_favorite && 'opacity-0 group-focus-within:opacity-100 group-hover:opacity-100')}
        >
          <Star className={clsx('h-4 w-4', item.is_favorite && 'fill-amber-500 text-amber-500')} aria-hidden />
        </IconAction>
        {actions.canManage && (
          <IconAction
            label={item.is_archived ? 'Restore' : 'Archive'}
            onClick={() => actions.onArchive(item)}
            className="opacity-0 group-focus-within:opacity-100 group-hover:opacity-100"
          >
            {item.is_archived ? (
              <ArchiveRestore className="h-4 w-4" aria-hidden />
            ) : (
              <Archive className="h-4 w-4" aria-hidden />
            )}
          </IconAction>
        )}
      </div>
      <div className="flex items-center gap-2 border-t border-gray-100 px-4 py-2.5">
        <div className="min-w-0 flex-1">
          <Owner item={item} />
          <p className="mt-0.5 text-[0.6875rem] text-gray-500">{cardDate(item.updated_at)}</p>
        </div>
        <div className="relative z-10">
          <RowIcons item={item} actions={actions} />
        </div>
      </div>
    </article>
  );
}

function DashboardTable({ items, actions }: { items: DashboardItem[]; actions: IActions }): ReactElement {
  const navigate = useNavigate();
  return (
    <div className="relative overflow-x-auto rounded-2xl border border-gray-200 bg-white">
      <table className="w-full min-w-[52rem] text-left text-sm">
        <thead className="border-b border-gray-200 text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">
          <tr>
            <th className="px-4 py-3">Name</th>
            <th className="px-4 py-3">Charts</th>
            <th className="px-4 py-3">Owner</th>
            <th className="px-4 py-3">Last changed</th>
            <th className="px-4 py-3">Refresh</th>
            <th className="px-4 py-3 text-right">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {items.map((item) => {
            const schedule = item.refresh_schedule as { enabled?: boolean };
            return (
              <tr
                key={item.id}
                onClick={() => navigate(`/app/dashboards/${item.slug}`)}
                className="cursor-pointer hover:bg-gray-50"
              >
                <td className="max-w-[20rem] px-4 py-3">
                  <span className="flex items-center gap-2">
                    <Link
                      to={`/app/dashboards/${item.slug}`}
                      onClick={(event) => event.stopPropagation()}
                      className="truncate font-semibold text-blue-700 hover:underline"
                    >
                      {item.name}
                    </Link>
                    <StatusBadge item={item} actions={actions} />
                  </span>
                </td>
                <td className="px-4 py-3 text-gray-700">{item.chart_count}</td>
                <td className="px-4 py-3">
                  <Owner item={item} />
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-gray-700">{cardDate(item.updated_at)}</td>
                <td className="px-4 py-3 whitespace-nowrap text-gray-700">
                  {schedule.enabled && item.next_refresh_at ? cardDate(item.next_refresh_at) : 'Off'}
                </td>
                <td className="px-4 py-3">
                  <div className="flex justify-end gap-0.5">
                    <IconAction
                      label={item.is_favorite ? 'Remove from favorites' : 'Add to favorites'}
                      pressed={item.is_favorite}
                      onClick={() => actions.onFavorite(item)}
                    >
                      <Star
                        className={clsx('h-4 w-4', item.is_favorite && 'fill-amber-500 text-amber-500')}
                        aria-hidden
                      />
                    </IconAction>
                    {actions.canManage && (
                      <IconAction
                        label={item.is_archived ? 'Restore' : 'Archive'}
                        onClick={() => actions.onArchive(item)}
                      >
                        {item.is_archived ? (
                          <ArchiveRestore className="h-4 w-4" aria-hidden />
                        ) : (
                          <Archive className="h-4 w-4" aria-hidden />
                        )}
                      </IconAction>
                    )}
                    <RowIcons item={item} actions={actions} />
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ── Import board (3.5) ──────────────────────────────────────────────────────────────────────────

interface IExportFile {
  dashboard: { name?: string };
  charts: { name: string; dataset_index: number }[];
  datasets: { name: string; columns: string[] }[];
}

function readExport(text: string): IExportFile | null {
  try {
    const data = JSON.parse(text) as Record<string, unknown>;
    if (data.format !== 'algoinsight-dashboard' || !data.dashboard || typeof data.dashboard !== 'object') return null;
    return {
      dashboard: data.dashboard as IExportFile['dashboard'],
      charts: Array.isArray(data.charts) ? (data.charts as IExportFile['charts']) : [],
      datasets: Array.isArray(data.datasets) ? (data.datasets as IExportFile['datasets']) : []
    };
  } catch {
    return null;
  }
}

function ImportDialog({ open, onClose }: { open: boolean; onClose: () => void }): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const datasets = useSourceOptions();
  const input = useRef<HTMLInputElement | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [parsed, setParsed] = useState<IExportFile | null>(null);
  const [name, setName] = useState('');
  const [map, setMap] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const local = datasets.data?.data ?? [];

  const take = async (picked: File | undefined): Promise<void> => {
    if (!picked) return;
    setError(null);
    const data = readExport(await picked.text());
    if (!data) {
      setFile(null);
      setParsed(null);
      setError('This file isn’t a board export.');
      return;
    }
    setFile(picked);
    setParsed(data);
    setName(data.dashboard.name ?? picked.name.replace(/\.dashboard\.json$|\.json$/i, ''));
    const guessed: Record<string, number> = {};
    data.datasets.forEach((dataset, index) => {
      const same = local.find((d) => d.name.toLowerCase() === dataset.name.toLowerCase());
      if (same) guessed[String(index)] = same.id;
    });
    setMap(guessed);
  };

  const reset = (): void => {
    setFile(null);
    setParsed(null);
    setName('');
    setMap({});
    setError(null);
  };

  const submit = async (): Promise<void> => {
    if (!file || !parsed) return;
    if (parsed.datasets.some((_, index) => map[String(index)] === undefined)) {
      setError('Choose a dataset for every chart.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await importDashboard(file, name.trim(), map);
      await queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });
      toast.success('Board imported');
      reset();
      onClose();
      navigate(`/app/dashboards/${created.slug}/edit`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Couldn’t import the board.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          reset();
          onClose();
        }
      }}
    >
      <DialogContent title="Import board" width="max-w-[34rem]" className="max-h-[90dvh]">
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-2 pb-2">
          <div
            onDragOver={(event) => {
              event.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(event) => {
              event.preventDefault();
              setOver(false);
              void take(event.dataTransfer.files[0]);
            }}
            className={clsx(
              'rounded-xl border-2 border-dashed px-4 py-6 text-center text-sm',
              over ? 'border-blue-600 bg-blue-50' : 'border-gray-300'
            )}
          >
            <FileUp className="mx-auto h-6 w-6 text-gray-400" aria-hidden />
            <p className="mt-2 text-gray-700">
              {file ? (
                file.name
              ) : (
                <>
                  Drop a board file (.json) here or{' '}
                  <button
                    type="button"
                    onClick={() => input.current?.click()}
                    className="font-semibold text-blue-700 hover:underline"
                  >
                    browse
                  </button>
                </>
              )}
            </p>
            <input
              ref={input}
              type="file"
              accept=".json,application/json"
              className="hidden"
              onChange={(event) => void take(event.target.files?.[0])}
            />
          </div>
          {parsed && (
            <>
              <label className="block">
                <span className="text-sm font-semibold text-gray-800">Name</span>
                <input
                  value={name}
                  maxLength={120}
                  onChange={(event) => setName(event.target.value)}
                  className="mt-1.5 h-10 w-full rounded-md border border-gray-300 px-3 text-sm"
                />
              </label>
              <div>
                <p className="text-sm font-semibold text-gray-800">Charts</p>
                <p className="text-xs text-gray-500">Pick the dataset each group of charts reads in this workspace.</p>
                <div className="mt-2 space-y-3">
                  {parsed.datasets.map((dataset, index) => {
                    const charts = parsed.charts
                      .filter((chart) => chart.dataset_index === index)
                      .map((chart) => chart.name);
                    return (
                      <div key={index} className="rounded-lg border border-gray-200 p-3">
                        <p className="text-xs text-gray-500">
                          From &quot;{dataset.name || 'a dataset'}&quot;{charts.length ? `: ${charts.join(', ')}` : ''}
                        </p>
                        <Select
                          value={map[String(index)] !== undefined ? String(map[String(index)]) : ''}
                          placeholder="Choose a dataset"
                          options={local.map((d) => ({ value: String(d.id), label: d.name }))}
                          onChange={(value) => setMap({ ...map, [String(index)]: Number(value) })}
                          className="mt-1.5 h-10 text-sm"
                          aria-label={`Dataset for ${dataset.name || `dataset ${index + 1}`}`}
                        />
                      </div>
                    );
                  })}
                  {parsed.datasets.length === 0 && <p className="text-xs text-gray-500">This board has no charts.</p>}
                </div>
              </div>
            </>
          )}
          {error && (
            <p role="alert" className="text-sm font-medium text-red-600">
              {error}
            </p>
          )}
        </div>
        <div className="flex flex-none justify-end gap-2 border-t border-gray-200 px-6 py-4">
          <Button
            variant="outline"
            onClick={() => {
              reset();
              onClose();
            }}
          >
            Cancel
          </Button>
          <Button disabled={!parsed || !name.trim()} loading={busy} onClick={() => void submit()}>
            Import
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function DashboardsPage(): ReactElement {
  const { me, can } = useSession();
  const canManage = can('dashboards.manage');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const state = listStateFrom(params);
  const [storedView, setStoredView] = useStoredView(me.user.id);
  const view = state.view ?? storedView;

  const [search, setSearch] = useState(state.q);
  const settled = useDebounced(search.trim(), 300);
  const [creating, setCreating] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [deleting, setDeleting] = useState<DashboardItem | null>(null);
  const [sharing, setSharing] = useState<DashboardItem | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const list = useDashboards(state);
  const rows = list.data?.data ?? [];
  const total = (list.data?.meta as { total?: number } | undefined)?.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  const update = (patch: Partial<IDashboardListState>, replace = false): void => {
    setParams(paramsFrom({ ...state, ...patch }), { replace });
  };

  useEffect(() => {
    if (settled !== state.q) setParams(paramsFrom({ ...state, q: settled, page: 1 }), { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  useEffect(() => {
    setSearch((current) => (current.trim() === state.q ? current : state.q));
  }, [state.q]);

  useEffect(() => {
    if (list.data && rows.length === 0 && state.page > 1) update({ page: Math.max(1, pages) }, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list.data, rows.length]);

  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: DASHBOARDS_KEY });

  const newDashboard = async (): Promise<void> => {
    if (creating) return;
    setCreating(true);
    try {
      const created = await createDashboard();
      void refresh();
      navigate(`/app/dashboards/${created.slug}/edit`);
    } catch (caught) {
      toast.error(caught);
    } finally {
      setCreating(false);
    }
  };

  // The quick launcher's "Create a board" lands on `/app/dashboards?new=1`.
  const handledNew = useRef(false);
  useEffect(() => {
    if (params.get('new') !== '1' || handledNew.current) return;
    handledNew.current = true;
    const next = new URLSearchParams(params);
    next.delete('new');
    setParams(next, { replace: true });
    if (canManage) void newDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  const actions: IActions = {
    canManage,
    busyId,
    onFavorite: (item) => {
      setDashboardFavorite(item.id, !item.is_favorite)
        .catch((error: unknown) => toast.error(error))
        .finally(() => void refresh());
    },
    onArchive: (item) => {
      patchDashboard(item.id, { is_archived: !item.is_archived })
        .then(() => toast.success(item.is_archived ? 'Board restored' : 'Board archived'))
        .catch((error: unknown) => toast.error(error))
        .finally(() => void refresh());
    },
    onPublish: (item) => {
      const publish = item.publish_state === 'draft-only';
      setBusyId(item.id);
      patchDashboard(item.id, { version: item.version, publish })
        .then(() => toast.success(publish ? 'Board published' : 'Board unpublished'))
        .catch((error: unknown) => toast.error(error))
        .finally(() => {
          setBusyId(null);
          void refresh();
        });
    },
    onExport: (item) => {
      exportDashboard(item.id, item.slug).catch((error: unknown) => toast.error(error));
    },
    onShare: setSharing,
    onDelete: setDeleting
  };

  const filtering = state.q !== '' || state.scope !== 'all';
  let body: ReactNode;
  if (list.isError) {
    body = (
      <div role="alert" className="rounded-2xl border border-red-200 bg-white px-5 py-4 text-sm">
        <p className="flex items-center gap-2 font-semibold text-red-700">
          <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
          Couldn&apos;t load boards.
        </p>
        <p className="mt-1 text-gray-700">{list.error.message}</p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => void list.refetch()}>
          Try again
        </Button>
      </div>
    );
  } else if (list.isPending) {
    body =
      view === 'grid' ? (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-4" aria-busy>
          {Array.from({ length: PAGE_SIZE }, (_, index) => (
            <Skeleton key={index} className="h-[11.5rem] w-full rounded-xl" />
          ))}
        </div>
      ) : (
        <Skeleton className="h-72 w-full rounded-2xl" />
      );
  } else if (total === 0 && !filtering) {
    body = (
      <div className="flex flex-col items-center rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-14 text-center">
        <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
          <LayoutDashboard className="h-6 w-6" aria-hidden />
        </span>
        <h2 className="mt-4 text-lg font-bold text-gray-900">No boards yet</h2>
        <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
          Put your charts on one page, add filters, and share the view with your team.
        </p>
        {canManage && (
          <Button className="mt-5" loading={creating} onClick={() => void newDashboard()}>
            <Plus className="h-4 w-4" aria-hidden />
            New board
          </Button>
        )}
      </div>
    );
  } else if (rows.length === 0) {
    body = (
      <div className="rounded-2xl border border-gray-200 bg-white px-6 py-10 text-center">
        <p className="text-sm text-gray-700">{state.q ? `No boards match "${state.q}"` : 'No boards here yet.'}</p>
        <button
          type="button"
          onClick={() => {
            setSearch('');
            update({ q: '', scope: state.q ? state.scope : 'all', page: 1 });
          }}
          className="mt-2 text-sm font-semibold text-blue-600 hover:text-blue-700"
        >
          {state.q ? 'Clear search' : 'Show all boards'}
        </button>
      </div>
    );
  } else {
    body = (
      <>
        {view === 'grid' ? (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-4">
            {rows.map((item) => (
              <DashboardCard key={item.id} item={item} actions={actions} />
            ))}
          </div>
        ) : (
          <DashboardTable items={rows} actions={actions} />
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
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Boards</h1>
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
          {/* Every item needs dashboards.manage. */}
          {canManage && (
            <Menu>
              <MenuTrigger asChild>
                <button
                  type="button"
                  aria-label="More"
                  className="grid h-10 w-10 place-items-center rounded-lg border border-gray-200 bg-white text-gray-600 hover:bg-gray-50"
                >
                  <MoreHorizontal className="h-4 w-4" aria-hidden />
                </button>
              </MenuTrigger>
              <MenuContent>
                <MenuItem onSelect={() => setImportOpen(true)}>
                  <FileUp className="h-4 w-4 text-gray-500" aria-hidden />
                  Import board
                </MenuItem>
                <MenuItem onSelect={() => navigate('/app/dashboards/tv')}>
                  <Tv className="h-4 w-4 text-gray-500" aria-hidden />
                  TV screens
                </MenuItem>
                <MenuItem onSelect={() => navigate('/app/dashboards/usage')}>
                  <BarChart3 className="h-4 w-4 text-gray-500" aria-hidden />
                  Usage
                </MenuItem>
              </MenuContent>
            </Menu>
          )}
          {canManage && (
            <Button size="lg" loading={creating} onClick={() => void newDashboard()}>
              <Plus className="h-4 w-4" aria-hidden />
              New board
            </Button>
          )}
        </div>
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-4 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search boards"
              placeholder="Search boards..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full sm:w-[13.5rem]">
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

      <ImportDialog open={importOpen} onClose={() => setImportOpen(false)} />
      {sharing && <ShareDialog target={sharing} onClose={() => setSharing(null)} />}
      <Dialog open={!!deleting} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent
          title="Delete board?"
          description={deleting ? `"${deleting.name}" will be deleted. Its charts stay in Charts.` : undefined}
          width="max-w-[28rem]"
        >
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="outline" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={deleteBusy}
              onClick={async () => {
                if (!deleting) return;
                setDeleteBusy(true);
                try {
                  await deleteDashboard(deleting.id);
                  toast.success('Board deleted');
                  setDeleting(null);
                  void refresh();
                } catch (caught) {
                  toast.error(caught);
                } finally {
                  setDeleteBusy(false);
                }
              }}
            >
              Delete
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
