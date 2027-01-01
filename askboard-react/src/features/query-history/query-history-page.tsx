/**
 * Run history (plan 02, 3.16): /app/queryhistory.
 *
 * Breadcrumb, title, Export CSV and New SQL Query; three cards about the last 24 hours; a search box;
 * the filter card (STATUS pills, USER, TIMEFRAME, refresh, column picker); the table of runs, where a
 * row opens to show all of its SQL; and the footer with the pager.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ChartColumn,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleStop,
  CircleX,
  Copy,
  Download,
  Plus,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Timer,
  Trash2,
  CalendarDays
} from 'lucide-react';
import { Fragment, ReactElement, ReactNode, useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select } from '../../shared/ui/controls';
import {
  Dialog,
  DialogClose,
  DialogContent,
  Popover,
  PopoverContent,
  PopoverTrigger,
  Tooltip
} from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSession } from '../session/session';
import { collapseSql, previewSql } from '../sqllab/sqllab-logic';
import {
  deleteHistoryRow,
  HISTORY_KEY,
  HistoryRow,
  useHistoryList,
  useHistorySummary,
  useHistoryUsers
} from './query-history-api';
import {
  canDelete,
  ColumnKey,
  COLUMNS,
  columnsKey,
  exportUrl,
  FIXED_COLUMNS,
  formatAverage,
  formatDurationCell,
  formatExecutedAt,
  formatRate,
  initialsOf,
  isTimeframe,
  PAGE_SIZE,
  parseHidden,
  showingParts,
  STATUS_FILTERS,
  StatusFilter,
  statusKind,
  Timeframe,
  TIMEFRAMES
} from './query-history-logic';

export default function QueryHistoryPage(): ReactElement {
  const { me, can } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState('');
  const [status, setStatus] = useState<StatusFilter>('all');
  const [userId, setUserId] = useState<number | null>(null);
  // A week by default: the last 24 hours read as empty on a Monday morning or after a quiet day.
  const [timeframe, setTimeframe] = useState<Timeframe>('7d');
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<ReadonlySet<number>>(new Set());
  const [deleting, setDeleting] = useState<HistoryRow | null>(null);
  const settled = useDebounced(search.trim(), 300);

  useEffect(() => setPage(1), [settled, status, userId, timeframe]);

  const filters = { page, search: settled, status, userId, timeframe };
  const list = useHistoryList(filters);
  const summary = useHistorySummary();
  const canReadAll = list.data?.meta.can_read_all ?? can('query_history.read');
  const users = useHistoryUsers(canReadAll);
  const rows = list.data?.data ?? [];
  const total = list.data?.meta.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  useEffect(() => {
    if (list.data && rows.length === 0 && page > 1) setPage(pages);
  }, [list.data, rows.length, page, pages]);

  // The column picker's choice, per person and workspace.
  const storageKey = columnsKey(me.organization?.id ?? 0, me.user.id);
  const [hidden, setHidden] = useState<ColumnKey[]>(() => {
    try {
      return parseHidden(window.localStorage.getItem(storageKey));
    } catch {
      return [];
    }
  });
  const toggleColumn = (key: ColumnKey): void =>
    setHidden((current) => {
      const next = current.includes(key) ? current.filter((item) => item !== key) : [...current, key];
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(next));
      } catch {
        // storage blocked: the choice lasts for this visit
      }
      return next;
    });
  const shows = (key: ColumnKey): boolean => !hidden.includes(key);
  const visibleCount = COLUMNS.filter((column) => shows(column.key)).length;

  const refresh = useCallback(() => void queryClient.invalidateQueries({ queryKey: HISTORY_KEY }), [queryClient]);

  const toggleRow = (id: number): void =>
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const copySql = async (row: HistoryRow): Promise<void> => {
    try {
      await navigator.clipboard.writeText(row.sql_text);
      toast.success('SQL copied');
    } catch {
      toast.error("Couldn't copy the SQL");
    }
  };

  const exportCsv = (): void => {
    const link = document.createElement('a');
    link.href = exportUrl({ search: settled, status, userId, timeframe });
    link.download = 'query-history.csv';
    document.body.appendChild(link);
    link.click();
    link.remove();
  };

  const userOptions = useMemo(
    () => [
      { value: 'everyone', label: 'Everyone' },
      ...(users.data ?? []).map((user) => ({ value: String(user.id), label: user.name || user.email }))
    ],
    [users.data]
  );

  const range = showingParts(page, total);
  const canRun = can('sqllab.execute');

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <nav
        aria-label="Breadcrumb"
        className="flex items-center gap-2 text-xs font-semibold tracking-wide text-gray-600 uppercase"
      >
        <span>Workspace</span>
        <ChevronRight className="h-3.5 w-3.5 text-gray-400" aria-hidden />
        <span aria-current="page" className="text-blue-600">
          History
        </span>
      </nav>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Run history</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">
            Every SQL query run in this workspace, with how long it took and whether it worked.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="outline" onClick={exportCsv} className="rounded-lg shadow-xs">
            <Download className="h-4 w-4" /> Export CSV
          </Button>
          {canRun && (
            <Button onClick={() => navigate('/app/sqllab?new=1')} className="rounded-lg">
              <Plus className="h-4 w-4" /> New SQL Query
            </Button>
          )}
        </div>
      </div>

      {/* the last 24 hours, whatever the filters */}
      <div className="mt-6 grid gap-4 md:grid-cols-3">
        <SummaryCard
          icon={<ChartColumn className="h-5 w-5" />}
          label="Total Queries (24h)"
          value={summary.data ? String(summary.data.total_24h) : null}
        />
        <SummaryCard
          icon={<Timer className="h-5 w-5" />}
          label="Avg Execution Time"
          value={summary.data ? formatAverage(summary.data.avg_duration_ms_24h) : null}
        />
        <SummaryCard
          icon={<CircleAlert className="h-5 w-5" />}
          label="Failure Rate"
          value={summary.data ? formatRate(summary.data.failure_rate_24h) : null}
          danger
        />
      </div>

      <div className="relative mt-6 max-w-[35.9375rem]">
        <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500" />
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search run history..."
          aria-label="Search run history"
          className="h-10 w-full rounded-lg !pl-10 text-sm shadow-xs"
        />
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3 rounded-xl border border-gray-200 bg-white px-5 py-4 shadow-xs">
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold tracking-wide text-gray-700 uppercase">Status:</span>
          <div role="group" aria-label="Status" className="flex rounded-lg bg-gray-100 p-1">
            {STATUS_FILTERS.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={status === item.value}
                onClick={() => setStatus(item.value)}
                className={clsx(
                  'h-7 rounded-md px-3 text-sm font-medium',
                  status === item.value ? 'bg-white text-gray-900 shadow-xs' : 'text-gray-600 hover:text-gray-900'
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
        {canReadAll && (
          <div className="flex items-center gap-3 border-gray-200 lg:border-l lg:pl-5">
            <span className="text-xs font-semibold tracking-wide text-gray-700 uppercase">User:</span>
            <div className="w-[10rem]">
              <Select
                value={userId === null ? 'everyone' : String(userId)}
                options={userOptions}
                onChange={(value) => setUserId(value === 'everyone' ? null : Number(value))}
                aria-label="User"
                className="!h-9 rounded-lg !text-sm"
              />
            </div>
          </div>
        )}
        <div className="flex items-center gap-3 border-gray-200 lg:border-l lg:pl-5">
          <span className="text-xs font-semibold tracking-wide text-gray-700 uppercase">Timeframe:</span>
          <div className="relative w-[11rem]">
            <CalendarDays className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-gray-600" />
            <Select
              value={timeframe}
              options={TIMEFRAMES.map((item) => ({ value: item.value, label: item.label }))}
              onChange={(value) => isTimeframe(value) && setTimeframe(value)}
              aria-label="Timeframe"
              className="!h-9 rounded-lg !pl-9 !text-sm"
            />
          </div>
        </div>
        <div className="ml-auto flex items-center gap-1">
          <Tooltip label="Refresh" side="top">
            <button
              type="button"
              aria-label="Refresh"
              onClick={refresh}
              className="grid h-9 w-9 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
            >
              <RefreshCw className={clsx('h-4 w-4', list.isFetching && 'animate-spin')} />
            </button>
          </Tooltip>
          <Popover>
            <Tooltip label="Columns" side="top">
              <PopoverTrigger asChild>
                <button
                  type="button"
                  aria-label="Columns"
                  className="grid h-9 w-9 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
                >
                  <SlidersHorizontal className="h-4 w-4" />
                </button>
              </PopoverTrigger>
            </Tooltip>
            <PopoverContent className="w-56 p-3">
              <p className="mb-2 text-xs font-semibold tracking-wide text-gray-500 uppercase">Columns</p>
              <div className="flex flex-col gap-2">
                {COLUMNS.filter((column) => !FIXED_COLUMNS.has(column.key)).map((column) => (
                  <Checkbox
                    key={column.key}
                    id={`history-column-${column.key}`}
                    checked={shows(column.key)}
                    onChange={() => toggleColumn(column.key)}
                  >
                    {column.label}
                  </Checkbox>
                ))}
              </div>
            </PopoverContent>
          </Popover>
        </div>
      </div>

      <div className={`mt-6 overflow-clip rounded-xl border border-gray-200 bg-white shadow-xs ${LIST_FILL}`}>
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[68.75rem] text-left">
            <thead className="border-b border-gray-200 bg-gray-50 text-xs font-semibold tracking-wide text-gray-700 uppercase">
              <tr>
                {shows('status') && (
                  <th scope="col" className="w-[5.25rem] px-4 py-4">
                    Status
                  </th>
                )}
                <th scope="col" className="px-4 py-4">
                  SQL Query Preview
                </th>
                {shows('user') && (
                  <th scope="col" className="w-[15.625rem] px-4 py-4">
                    User
                  </th>
                )}
                {shows('database') && (
                  <th scope="col" className="w-[10rem] px-4 py-4 whitespace-nowrap">
                    Source / Schema
                  </th>
                )}
                {shows('duration') && (
                  <th scope="col" className="w-[6rem] px-4 py-4">
                    Duration
                  </th>
                )}
                {shows('rows') && (
                  <th scope="col" className="w-[4.5rem] px-4 py-4">
                    Rows
                  </th>
                )}
                {shows('executed') && (
                  <th scope="col" className="w-[10.625rem] px-4 py-4">
                    Executed At
                  </th>
                )}
                <th scope="col" className="w-[10rem] px-4 py-4">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {list.isPending ? (
                [0, 1, 2].map((index) => (
                  <tr key={index}>
                    <td colSpan={visibleCount} className="px-4 py-5">
                      <Skeleton className="h-6 w-full" />
                    </td>
                  </tr>
                ))
              ) : list.isError ? (
                <tr>
                  <td colSpan={visibleCount} className="px-4 py-10">
                    <div
                      role="alert"
                      className="mx-auto flex max-w-md items-center justify-center gap-2 text-sm text-red-600"
                    >
                      <CircleAlert className="h-4 w-4" /> Couldn&apos;t load run history.
                      <button
                        type="button"
                        onClick={() => void list.refetch()}
                        className="font-semibold text-blue-600 hover:underline"
                      >
                        Try again
                      </button>
                    </div>
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={visibleCount} className="px-4 py-12 text-center text-sm text-gray-500">
                    No queries in this timeframe.
                  </td>
                </tr>
              ) : (
                rows.map((row) => {
                  const kind = statusKind(row.status);
                  const failed = kind === 'failed';
                  const expanded = open.has(row.id);
                  return (
                    <Fragment key={row.id}>
                      <tr
                        onClick={() => toggleRow(row.id)}
                        aria-expanded={expanded}
                        className={clsx('cursor-pointer align-middle', expanded ? 'bg-gray-50' : 'hover:bg-gray-50/60')}
                      >
                        {shows('status') && (
                          <td className="px-4 py-5">
                            <StatusIcon kind={kind} />
                          </td>
                        )}
                        <td className="max-w-0 px-4 py-5">
                          <code
                            className={clsx(
                              'block truncate rounded px-2 py-1 font-mono text-[0.8125rem]',
                              failed ? 'border border-red-200 bg-red-100/60 text-red-700' : 'bg-gray-100 text-gray-900'
                            )}
                          >
                            {previewSql(row.sql_text)}
                          </code>
                          {failed && row.error_message && (
                            <p className="mt-1.5 flex items-start gap-1 text-xs text-red-600">
                              <CircleAlert className="mt-px h-3.5 w-3.5 flex-none" aria-hidden />
                              <span className={clsx(!expanded && 'truncate')}>{row.error_message}</span>
                            </p>
                          )}
                        </td>
                        {shows('user') && (
                          <td className="px-4 py-5">
                            <div className="flex min-w-0 items-center gap-2.5">
                              <span className="grid h-7 w-7 flex-none place-items-center rounded-full bg-blue-50 text-[0.625rem] font-bold text-blue-600">
                                {initialsOf(row.user_name, row.user_email)}
                              </span>
                              <span className="min-w-0">
                                <span className="block truncate text-sm font-semibold text-gray-900">
                                  {row.user_name || row.user_email}
                                </span>
                                <span className="block truncate text-xs text-gray-500">{row.user_email}</span>
                              </span>
                            </div>
                          </td>
                        )}
                        {shows('database') && (
                          <td className="px-4 py-5 text-sm break-words text-gray-900">
                            {row.connection_name}
                            {row.schema_name && (
                              <>
                                {' '}
                                / <span className="text-xs text-gray-500">{row.schema_name}</span>
                              </>
                            )}
                          </td>
                        )}
                        {shows('duration') && (
                          <td className="px-4 py-5 font-mono text-[0.8125rem] text-gray-900">
                            {formatDurationCell(row.duration_ms)}
                          </td>
                        )}
                        {shows('rows') && (
                          <td className="px-4 py-5 font-mono text-[0.8125rem] text-gray-900">{row.row_count}</td>
                        )}
                        {shows('executed') && (
                          <td className="px-4 py-5 font-mono text-xs whitespace-nowrap text-gray-700">
                            {formatExecutedAt(row.created_at)}
                          </td>
                        )}
                        <td className="px-4 py-5" onClick={(event) => event.stopPropagation()}>
                          <div className="flex items-center gap-1">
                            {canRun && (
                              <button
                                type="button"
                                onClick={() => navigate(`/app/sqllab?history=${row.id}`)}
                                className="h-7 rounded-md bg-blue-50 px-2.5 text-xs font-semibold text-blue-600 hover:bg-blue-100"
                              >
                                SQL editor
                              </button>
                            )}
                            <RowIcon label="Copy SQL" onClick={() => void copySql(row)}>
                              <Copy className="h-4 w-4" />
                            </RowIcon>
                            {canDelete(row, me.user.id, can) && (
                              <RowIcon label="Delete" onClick={() => setDeleting(row)}>
                                <Trash2 className="h-4 w-4" />
                              </RowIcon>
                            )}
                          </div>
                        </td>
                      </tr>
                      {expanded && (
                        <tr className="bg-gray-50">
                          <td colSpan={visibleCount} className="px-4 pt-0 pb-5">
                            <pre className="max-h-80 overflow-auto rounded-lg border border-gray-200 bg-white p-4 font-mono text-[0.8125rem] leading-relaxed whitespace-pre-wrap text-gray-900">
                              {row.sql_text}
                            </pre>
                            {failed && row.error_message && (
                              <p className="mt-2 text-sm break-words text-red-600">{row.error_message}</p>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        {total > 0 && (
          <ListFooter
            variant="card"
            className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 bg-white px-4 py-4"
          >
            <p className="text-sm text-gray-700">
              <strong className="text-gray-900">{`${range.from}-${range.to}`}</strong> of{' '}
              <strong className="text-gray-900">{range.total}</strong> queries
            </p>
            <Pager page={page} pages={pages} onPage={setPage} mode="compact" />
          </ListFooter>
        )}
      </div>

      <DeleteRowDialog row={deleting} onClose={() => setDeleting(null)} onDeleted={refresh} />
    </div>
  );
}

function SummaryCard({
  icon,
  label,
  value,
  danger = false
}: {
  icon: ReactNode;
  label: string;
  value: string | null;
  danger?: boolean;
}): ReactElement {
  return (
    <div className="flex items-center gap-4 rounded-xl border border-gray-200 bg-white px-4 py-4 shadow-xs">
      <span
        className={clsx(
          'grid h-10 w-10 flex-none place-items-center rounded-lg',
          danger ? 'bg-red-100 text-red-600' : 'bg-blue-50 text-blue-600'
        )}
      >
        {icon}
      </span>
      <div className="min-w-0">
        <p className="text-[0.8125rem] font-semibold text-gray-700">{label}</p>
        {value === null ? (
          <Skeleton className="mt-1 h-7 w-16" />
        ) : (
          <p className="font-display text-2xl font-bold text-gray-900">{value}</p>
        )}
      </div>
    </div>
  );
}

function StatusIcon({ kind }: { kind: ReturnType<typeof statusKind> }): ReactElement {
  if (kind === 'success') return <CircleCheck aria-label="Success" className="h-5 w-5 fill-green-500 text-white" />;
  if (kind === 'running') return <Spinner className="h-4 w-4 text-blue-600" />;
  if (kind === 'stopped') return <CircleStop aria-label="Stopped" className="h-5 w-5 text-gray-500" />;
  return <CircleX aria-label="Failed" className="h-5 w-5 fill-red-600 text-white" />;
}

function RowIcon({
  label,
  onClick,
  children
}: {
  label: string;
  onClick: () => void;
  children: ReactElement;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        className="grid h-7 w-7 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
      >
        {children}
      </button>
    </Tooltip>
  );
}

function DeleteRowDialog({
  row,
  onClose,
  onDeleted
}: {
  row: HistoryRow | null;
  onClose: () => void;
  onDeleted: () => void;
}): ReactElement {
  const [busy, setBusy] = useState(false);
  const confirm = async (): Promise<void> => {
    if (!row) return;
    setBusy(true);
    try {
      await deleteHistoryRow(row.id);
      onDeleted();
      toast.success('Removed from history');
      onClose();
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={row !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title="Remove this query from the history?"
        description="Only failed queries can be removed. This can't be undone."
        width="max-w-[28.75rem]"
      >
        {row && (
          <p className="mx-6 mt-4 truncate rounded bg-gray-100 px-2 py-1 font-mono text-xs text-gray-700">
            {collapseSql(row.sql_text)}
          </p>
        )}
        <div className="flex justify-end gap-3 px-6 pt-6 pb-6">
          <DialogClose asChild>
            <Button variant="soft">Cancel</Button>
          </DialogClose>
          <Button variant="danger" onClick={() => void confirm()} loading={busy}>
            Remove
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
