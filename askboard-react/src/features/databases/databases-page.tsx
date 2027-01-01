/**
 * Sources, /app/databases (plan 01, 3.1 to 3.9): the workspace's connections with their health, as
 * cards or a table, and the DOCUMENTS tab (`?tab=documents`).
 *
 * The list comes in pages of 100 and is counted, searched, sorted, filtered and paged in the browser, so
 * each change is instant. Add source, Duplicate, Edit and Delete need databases.manage; anyone who
 * can open the page may test a connection.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Database,
  Download,
  FileSpreadsheet,
  LayoutGrid,
  List,
  LucideIcon,
  Plus,
  Search,
  Server,
  TriangleAlert
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { ConnectDialog, EditDialog } from './connect-dialog';
import { ConnectionGrid, ConnectionTable, IConnectionActions } from './connection-list';
import {
  duplicateConnection,
  refreshConnections,
  testSaved,
  useConnections,
  useConnectionTypes
} from './databases-api';
import {
  CHIPS,
  Connection,
  countGroups,
  filterConnections,
  Group,
  IPage,
  IStats,
  isSortKey,
  PAGE_SIZES,
  pageButtons,
  pageOf,
  showingText,
  SortKey,
  SORTS,
  toCsv,
  typeMap
} from './databases-logic';
import DeleteDialog from './delete-dialog';
import DocumentsDialog from '../documents/documents-dialog';
import DocumentsTab from '../documents/documents-tab';
import { syncNow } from '../app-connectors/app-connectors-api';
import { updatingToast } from '../app-connectors/app-connectors-logic';
import TallyProgramDialog from '../app-connectors/tally-program-dialog';

type View = 'grid' | 'table';

const SUBTITLE = 'The sources this workspace draws data from, and the health of each connection.';
const labelClass = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';

/** The grid/table choice, remembered per person in this browser. */
function useView(userId: number): [View, (view: View) => void] {
  const key = `dataviz.databases.view.${userId}`;
  const [view, setView] = useState<View>(() => (localStorage.getItem(key) === 'table' ? 'table' : 'grid'));
  const change = (next: View): void => {
    localStorage.setItem(key, next);
    setView(next);
  };
  return [view, change];
}

/** "Tested 5m ago" moves on by itself. */
function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

function downloadCsv(text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'databases.csv';
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// ── Tabs ────────────────────────────────────────────────────────────────────────────────────────

function Tabs({
  tab,
  onChange
}: {
  tab: 'databases' | 'documents';
  onChange: (tab: 'databases' | 'documents') => void;
}): ReactElement {
  const tabs = [
    { value: 'databases', label: 'Sources' },
    { value: 'documents', label: 'Documents' }
  ] as const;
  return (
    <div className="-mx-4 -mt-6 mb-6 border-b border-gray-200 bg-white px-4 md:-mx-6 md:px-6">
      <div role="tablist" aria-label="Sources and documents" className="mx-auto flex max-w-[87.5rem] gap-6">
        {tabs.map((item) => {
          const active = tab === item.value;
          return (
            <button
              key={item.value}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(item.value)}
              className={clsx(
                '-mb-px border-b-2 py-3.5 text-[0.8125rem] font-bold tracking-[0.08em] uppercase transition-colors',
                active ? 'border-blue-600 text-gray-900' : 'border-transparent text-gray-500 hover:text-gray-800'
              )}
            >
              {item.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ── Stat cards ──────────────────────────────────────────────────────────────────────────────────

const STAT_CARDS: { group: Group; key: keyof IStats; label: string; icon: LucideIcon }[] = [
  { group: 'all', key: 'all', label: 'Connections', icon: Database },
  { group: 'servers', key: 'servers', label: 'Servers & warehouses', icon: Server },
  { group: 'apps_files', key: 'apps_files', label: 'Apps & files', icon: FileSpreadsheet },
  { group: 'errors', key: 'errors', label: 'Need attention', icon: TriangleAlert }
];

function StatCards({
  stats,
  group,
  onGroup
}: {
  stats: IStats | null;
  group: Group;
  onGroup: (group: Group) => void;
}): ReactElement {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {STAT_CARDS.map((card) => {
        const active = group === card.group;
        const Icon = card.icon;
        return (
          <button
            key={card.key}
            type="button"
            aria-pressed={active}
            onClick={() => onGroup(card.group)}
            className={clsx(
              'flex items-center justify-between gap-3 rounded-2xl border bg-white p-4 text-left transition-colors sm:p-5',
              active ? 'border-blue-600 ring-1 ring-blue-600' : 'border-gray-200 hover:border-gray-300'
            )}
          >
            <span className="min-w-0">
              {/* wraps on a phone ("Servers & warehouses" was cut short), one line from sm up */}
              <span className={clsx(labelClass, 'block sm:truncate')}>{card.label}</span>
              {stats === null ? (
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

// ── Filter bar ──────────────────────────────────────────────────────────────────────────────────

function FilterBar({
  search,
  sort,
  group,
  onSearch,
  onSort,
  onGroup
}: {
  search: string;
  sort: SortKey;
  group: Group;
  onSearch: (value: string) => void;
  onSort: (value: SortKey) => void;
  onGroup: (value: Group) => void;
}): ReactElement {
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-3 lg:flex-row lg:items-center">
      <div className="relative min-w-0 flex-1">
        <Search
          className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
          aria-hidden
        />
        <input
          type="search"
          aria-label="Search by name, engine or file"
          placeholder="Search by name, engine or file…"
          value={search}
          onChange={(event) => onSearch(event.target.value)}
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
            value={sort}
            options={SORTS}
            onChange={(value) => isSortKey(value) && onSort(value)}
            aria-label="Sort"
            className="!h-10 !pl-9 !text-sm"
          />
        </div>
        <span className="hidden h-6 w-px bg-gray-200 sm:block" aria-hidden />
        <div role="group" aria-label="Show" className="flex flex-wrap gap-1.5">
          {CHIPS.map((chip) => {
            const active = group === chip.value;
            return (
              <button
                key={chip.value}
                type="button"
                aria-pressed={active}
                onClick={() => onGroup(chip.value)}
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
  );
}

// ── Pagination ──────────────────────────────────────────────────────────────────────────────────

function Pagination({ page, onPage }: { page: IPage<unknown>; onPage: (page: number) => void }): ReactElement {
  const arrow =
    'grid h-8 w-8 place-items-center rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40';
  return (
    <nav
      aria-label="Pages"
      className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white px-4 py-3"
    >
      <p className="text-sm text-gray-600">{showingText(page)}</p>
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          aria-label="Previous page"
          className={arrow}
          disabled={page.page <= 1}
          onClick={() => onPage(page.page - 1)}
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        {pageButtons(page.page, page.pages).map((item, index) =>
          item === 'gap' ? (
            <span key={`gap-${index}`} className="px-1 text-gray-400">
              …
            </span>
          ) : (
            <button
              key={item}
              type="button"
              aria-current={item === page.page ? 'page' : undefined}
              onClick={() => onPage(item)}
              className={clsx(
                'h-8 min-w-8 rounded-md px-2 text-sm font-semibold',
                item === page.page ? 'bg-blue-600 text-white' : 'text-gray-700 hover:bg-gray-100'
              )}
            >
              {item}
            </button>
          )
        )}
        <button
          type="button"
          aria-label="Next page"
          className={arrow}
          disabled={page.page >= page.pages}
          onClick={() => onPage(page.page + 1)}
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </nav>
  );
}

// ── States ──────────────────────────────────────────────────────────────────────────────────────

function LoadingList({ view }: { view: View }): ReactElement {
  if (view === 'table') {
    return (
      <div className="space-y-3 rounded-2xl border border-gray-200 bg-white p-4" aria-busy>
        {Array.from({ length: 5 }, (_, index) => (
          <Skeleton key={index} className="h-10 w-full" />
        ))}
      </div>
    );
  }
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" aria-busy>
      {Array.from({ length: 4 }, (_, index) => (
        <Skeleton key={index} className="h-[13.375rem] w-full rounded-2xl" />
      ))}
    </div>
  );
}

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

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function DatabasesPage(): ReactElement {
  const { me, can } = useSession();
  const canManage = can('databases.manage');
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') === 'documents' ? 'documents' : 'databases';

  const typesQuery = useConnectionTypes();
  const list = useConnections();
  const types = useMemo(() => typeMap(typesQuery.data ?? []), [typesQuery.data]);
  const now = useNow();
  const [view, setView] = useView(me.user.id);

  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<SortKey>('name');
  const [group, setGroup] = useState<Group>('all');
  const [pageNumber, setPageNumber] = useState(1);

  const [connectOpen, setConnectOpen] = useState(false);
  const [documentsOpen, setDocumentsOpen] = useState(false);
  const [editing, setEditing] = useState<Connection | null>(null);
  const [deleting, setDeleting] = useState<Connection | null>(null);
  const [testingId, setTestingId] = useState<number | null>(null);
  const [duplicatingId, setDuplicatingId] = useState<number | null>(null);
  // Phase 13 app connections (plan 13, 3.14 and 3.15).
  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [tallyFor, setTallyFor] = useState<Connection | null>(null);

  const ready = list.data !== undefined && typesQuery.data !== undefined;
  const connections = useMemo(() => list.data ?? [], [list.data]);
  const stats = ready ? countGroups(connections, types) : null;
  const filtered = useMemo(
    () => filterConnections(connections, { search, group, sort }, types),
    [connections, search, group, sort, types]
  );
  const page = pageOf(filtered, pageNumber, PAGE_SIZES[view]);

  const refresh = (): Promise<void> => refreshConnections(queryClient);
  const resetPage = (): void => setPageNumber(1);

  const saved = (message: string): void => {
    toast.success(message);
    void refresh();
  };

  const actions: IConnectionActions = {
    canManage,
    testingId,
    duplicatingId,
    onTest: (connection) => {
      setTestingId(connection.id);
      testSaved(connection.id)
        .then((result) => {
          if (result.ok)
            toast.success(
              result.warnings.length ? `Connection works. ${result.warnings.join(' ')}` : 'Connection works'
            );
          else toast.error(`Connection failed: ${result.message}`);
        })
        .catch((error: unknown) => toast.error(error))
        .finally(() => {
          setTestingId(null);
          void refresh();
        });
    },
    onDuplicate: (connection) => {
      setDuplicatingId(connection.id);
      duplicateConnection(connection.id)
        .then(() => saved('Source duplicated'))
        .catch((error: unknown) => toast.error(error))
        .finally(() => setDuplicatingId(null));
    },
    onEdit: setEditing,
    onDelete: setDeleting,
    updatingId,
    onUpdateNow: (connection) => {
      setUpdatingId(connection.id);
      syncNow(connection.id)
        .then(() => toast.success(updatingToast(connection.name)))
        .catch((error: unknown) => toast.error(error))
        .finally(() => {
          setUpdatingId(null);
          void refresh();
        });
    },
    onTallyProgram: setTallyFor
  };

  const chooseGroup = (next: Group): void => {
    setGroup(next);
    resetPage();
  };

  const clearFilters = (): void => {
    setSearch('');
    setGroup('all');
    resetPage();
  };

  const connectButton = canManage && (
    <Button onClick={() => setConnectOpen(true)}>
      <Plus className="h-4 w-4" aria-hidden />
      Add source
    </Button>
  );

  let body: ReactNode;
  if (list.isError || typesQuery.isError) {
    body = (
      <div
        role="alert"
        className="flex flex-wrap items-center gap-2 rounded-2xl border border-red-200 bg-red-100/60 px-4 py-3 text-sm text-red-700"
      >
        <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
        Couldn&apos;t load sources.
        <button
          type="button"
          className="font-semibold underline"
          onClick={() => {
            void list.refetch();
            void typesQuery.refetch();
          }}
        >
          Try again
        </button>
      </div>
    );
  } else if (!ready) {
    body = <LoadingList view={view} />;
  } else if (connections.length === 0) {
    body = (
      <Notice dashed>
        <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
          <Database className="h-6 w-6" aria-hidden />
        </span>
        <h2 className="mt-4 text-lg font-bold text-gray-900">No sources yet</h2>
        <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">Add a source or upload a file to start.</p>
        {connectButton && <div className="mt-5">{connectButton}</div>}
      </Notice>
    );
  } else if (filtered.length === 0) {
    body = (
      <Notice>
        <p className="text-sm text-gray-700">No sources match your filters.</p>
        <button
          type="button"
          onClick={clearFilters}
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
          <ConnectionGrid connections={page.items} types={types} now={now} actions={actions} />
        ) : (
          <ConnectionTable connections={page.items} types={types} now={now} actions={actions} />
        )}
        <Pagination page={page} onPage={setPageNumber} />
      </>
    );
  }

  return (
    <>
      <Tabs
        tab={tab}
        onChange={(next) => {
          const nextParams = new URLSearchParams(params);
          if (next === 'documents') nextParams.set('tab', 'documents');
          else nextParams.delete('tab');
          setParams(nextParams, { replace: true });
        }}
      />

      <div className="mx-auto max-w-[87.5rem]">
        {tab === 'documents' ? (
          <DocumentsTab canManage={canManage} onNewCollection={() => setDocumentsOpen(true)} />
        ) : (
          <>
            <header className="flex flex-wrap items-center justify-between gap-4">
              <div className="min-w-0">
                <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Sources</h1>
                <p className="mt-1.5 text-[0.9375rem] text-gray-600">{SUBTITLE}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div
                  role="group"
                  aria-label="View"
                  className="flex rounded-lg border border-gray-200 bg-gray-100 p-0.5"
                >
                  {(
                    [
                      { value: 'grid', label: 'Grid view', icon: LayoutGrid },
                      { value: 'table', label: 'List view', icon: List }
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
                            setView(option.value);
                            resetPage();
                          }}
                          className={clsx(
                            'grid h-8 w-9 place-items-center rounded-md transition-colors',
                            active ? 'bg-white text-blue-600 shadow-xs' : 'text-gray-500 hover:text-gray-800'
                          )}
                        >
                          <Icon className="h-4 w-4" />
                        </button>
                      </Tooltip>
                    );
                  })}
                </div>
                <Button variant="outline" disabled={!ready} onClick={() => downloadCsv(toCsv(filtered, types))}>
                  <Download className="h-4 w-4" aria-hidden />
                  Export CSV
                </Button>
                {connectButton}
              </div>
            </header>

            <div className="mt-6 space-y-4">
              <StatCards stats={stats} group={group} onGroup={chooseGroup} />
              <FilterBar
                search={search}
                sort={sort}
                group={group}
                onSearch={(value) => {
                  setSearch(value);
                  resetPage();
                }}
                onSort={(value) => {
                  setSort(value);
                  resetPage();
                }}
                onGroup={chooseGroup}
              />
              <div>{body}</div>
            </div>
          </>
        )}
      </div>

      {typesQuery.data && (
        <ConnectDialog
          open={connectOpen}
          types={typesQuery.data}
          onClose={() => setConnectOpen(false)}
          onSaved={saved}
          onOpenDocuments={() => setDocumentsOpen(true)}
        />
      )}
      <EditDialog
        connection={editing}
        types={types}
        onClose={() => setEditing(null)}
        onSaved={saved}
        onTested={() => void refresh()}
      />
      <DeleteDialog
        connection={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={() => {
          setDeleting(null);
          saved('Source deleted');
        }}
        onError={(error) => toast.error(error)}
      />
      <DocumentsDialog open={documentsOpen} onClose={() => setDocumentsOpen(false)} />
      <TallyProgramDialog connection={tallyFor} onClose={() => setTallyFor(null)} onDownloaded={() => void refresh()} />
    </>
  );
}
