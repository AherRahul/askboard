/**
 * Data glossary (plan 08, 3.17 to 3.19): /app/data-context. Document a database's tables and columns once; Ask
 * AI reads these definitions when it writes SQL.
 *
 * The header ("Notes for Ask AI"), four cards (active source, total tables, described tables, AI readiness),
 * the source select, then the tables list at the left (search, All / Done / Todo) and the table editor at the
 * right (table-editor.tsx). Opening needs databases.read (the route checks); reading columns and saving need
 * databases.manage (the API checks again).
 *
 * Unsaved edits: switching table or database asks "Discard unsaved changes?"; leaving the page asks too (and the
 * browser asks before closing the tab).
 */
import clsx from 'clsx';
import { CircleCheck, Database, Layers, Search, Sparkles, Table2 } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { LeaveDialog, useLeaveGuard } from '../../shared/ui/unsaved';
import { useConnections } from '../databases/databases-api';
import { useSession } from '../session/session';
import { useContextTables } from './data-context-api';
import {
  ContextTableItem,
  DEFAULT_SCHEMA_LABEL,
  filterTables,
  readinessView,
  ReadinessTone,
  TableFilter,
  tableCounts,
  tableKey
} from './data-context-logic';
import TableEditor from './table-editor';

const READINESS_TONES: Record<ReadinessTone, string> = {
  orange: 'text-orange-600',
  amber: 'text-amber-600',
  green: 'text-green-600'
};

function StatCard({
  label,
  icon,
  children
}: {
  label: string;
  icon: ReactElement;
  children: ReactElement | ReactElement[];
}): ReactElement {
  return (
    <div className="min-w-0 rounded-xl border border-gray-200 bg-white p-4 shadow-xs">
      <div className="flex items-start justify-between gap-2">
        <p className="text-[0.6875rem] font-semibold tracking-[0.08em] text-gray-600 uppercase">{label}</p>
        {icon}
      </div>
      {children}
    </div>
  );
}

/** What waits for "Discard unsaved changes?": another table or another database. */
type Pending = { kind: 'table'; key: string } | { kind: 'connection'; id: number } | null;

export default function DataContextPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('databases.manage');
  const connections = useConnections();
  const [connectionId, setConnectionId] = useState<number | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<TableFilter>('all');
  const [dirty, setDirty] = useState(false);
  const [pending, setPending] = useState<Pending>(null);
  const blocker = useLeaveGuard(dirty);

  const all = useMemo(() => connections.data ?? [], [connections.data]);
  // The first database is active until another is chosen (or when the chosen one is gone).
  useEffect(() => {
    if (all.length > 0 && !all.some((c) => c.id === connectionId)) setConnectionId(all[0].id);
  }, [all, connectionId]);
  const connection = all.find((c) => c.id === connectionId) ?? null;

  const tables = useContextTables(connection ? connection.id : null);
  const items = useMemo(() => tables.data?.tables ?? [], [tables.data]);
  // The first table is open until another is chosen.
  useEffect(() => {
    if (items.length > 0 && !items.some((t) => tableKey(t) === selected)) setSelected(tableKey(items[0]));
  }, [items, selected]);
  const current = items.find((t) => tableKey(t) === selected) ?? null;

  const onDirty = useCallback((value: boolean) => setDirty(value), []);

  const chooseTable = (item: ContextTableItem): void => {
    const key = tableKey(item);
    if (key === selected) return;
    if (dirty) setPending({ kind: 'table', key });
    else setSelected(key);
  };
  const chooseConnection = (id: number): void => {
    if (id === connectionId) return;
    if (dirty) setPending({ kind: 'connection', id });
    else switchConnection(id);
  };
  function switchConnection(id: number): void {
    setConnectionId(id);
    setSelected(null);
    setSearch('');
    setFilter('all');
  }
  const discard = (): void => {
    if (pending?.kind === 'table') setSelected(pending.key);
    if (pending?.kind === 'connection') switchConnection(pending.id);
    setDirty(false);
    setPending(null);
  };

  const counts = tableCounts(items);
  const shown = filterTables(items, search, filter);
  const readiness = tables.data?.readiness;
  const ready = readiness ? readinessView(readiness) : null;
  const manySchemas = (tables.data?.schemas.length ?? 0) > 1;
  const schemaLabel = (schema: string | null): string => schema ?? tables.data?.default_schema ?? DEFAULT_SCHEMA_LABEL;

  return (
    <div className="mx-auto max-w-[87.5rem]">
      <div className="border-b border-gray-200 pb-5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Data glossary</h1>
          <span className="inline-flex items-center gap-1 rounded-full border border-highlight bg-highlight/40 px-2.5 py-0.5 text-xs font-semibold text-highlight-ink">
            <Sparkles className="h-3.5 w-3.5" aria-hidden /> Notes for Ask AI
          </span>
        </div>
        <p className="mt-2 max-w-[50rem] text-[0.9375rem] text-gray-600">
          Describe each table and column once for this database. Ask AI reads these notes whenever it writes SQL, so it
          sticks to the real schema and its answers stay grounded.
        </p>
      </div>

      {connections.isPending ? (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-28 w-full rounded-xl" />
          ))}
        </div>
      ) : connections.isError ? (
        <p className="mt-6 rounded-xl border border-gray-200 bg-white px-6 py-10 text-center text-sm text-red-600">
          {connections.error.message}
        </p>
      ) : all.length === 0 ? (
        <div className="mt-6 rounded-xl border border-dashed border-gray-300 bg-white px-6 py-12 text-center text-sm text-gray-600">
          Add a source first.{' '}
          <Link to="/app/databases" className="font-semibold text-blue-600 hover:underline">
            Go to Sources
          </Link>
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Active source" icon={<Database className="h-4 w-4 text-blue-600" aria-hidden />}>
              <p className="mt-2 truncate text-[1.375rem] font-bold text-gray-900">{connection?.name ?? '-'}</p>
              <p className="mt-1 text-xs text-gray-600">{all.length} source(s) connected</p>
            </StatCard>
            <StatCard label="Total tables" icon={<Layers className="h-4 w-4 text-blue-600" aria-hidden />}>
              <p className="mt-2 text-[1.375rem] font-bold text-gray-900">
                {readiness?.total ?? '-'} <span className="text-sm font-normal text-gray-600">discovered</span>
              </p>
              <p className="mt-1 truncate text-xs text-gray-600">Schemas: {tables.data?.schemas.join(', ') || '-'}</p>
            </StatCard>
            <StatCard label="Described tables" icon={<CircleCheck className="h-4 w-4 text-green-600" aria-hidden />}>
              <p className="mt-2 text-[1.375rem] font-bold text-gray-900">
                {readiness?.described ?? '-'}{' '}
                <span className="text-sm font-semibold text-green-600">({readiness?.percent ?? 0}%)</span>
              </p>
              <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-gray-100" aria-hidden>
                <div className="h-full rounded-full bg-green-500" style={{ width: `${readiness?.percent ?? 0}%` }} />
              </div>
            </StatCard>
            <StatCard label="AI readiness" icon={<Sparkles className="h-4 w-4 text-amber-600" aria-hidden />}>
              <p
                className={clsx(
                  'mt-2 text-[1.375rem] font-bold',
                  ready ? READINESS_TONES[ready.tone] : 'text-gray-900'
                )}
              >
                {ready?.label ?? '-'}
              </p>
              <p className="mt-1 text-xs text-gray-600">{ready?.note ?? ''}</p>
            </StatCard>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-gray-200 bg-white px-4 py-3 shadow-xs">
            <span className="text-xs font-semibold tracking-[0.08em] text-gray-600 uppercase">Source:</span>
            <div className="relative w-full max-w-[18rem]">
              <span
                className="pointer-events-none absolute top-1/2 left-3 z-10 h-2 w-2 -translate-y-1/2 rounded-full bg-green-500"
                aria-hidden
              />
              <Database
                className="pointer-events-none absolute top-1/2 left-6 z-10 h-4 w-4 -translate-y-1/2 text-gray-700"
                aria-hidden
              />
              <Select
                aria-label="Source"
                value={connection ? String(connection.id) : ''}
                options={all.map((c) => ({ value: String(c.id), label: c.name }))}
                onChange={(value) => chooseConnection(Number(value))}
                className="h-10 !pl-12 text-sm font-semibold"
              />
            </div>
          </div>

          <div className="mt-4 grid items-start gap-5 lg:grid-cols-[19rem_minmax(0,1fr)]">
            <aside
              aria-label="Tables and views"
              className="flex flex-col gap-3 rounded-xl border border-gray-200 bg-white p-3 shadow-xs lg:sticky lg:top-4"
            >
              <div className="flex items-center justify-between px-1">
                <p className="flex items-center gap-1.5 text-xs font-bold tracking-wide text-gray-800 uppercase">
                  <Table2 className="h-4 w-4 text-blue-600" aria-hidden /> Tables &amp; views
                </p>
                <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-700">
                  {shown.length} / {items.length}
                </span>
              </div>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
                  aria-hidden
                />
                <input
                  type="search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search tables..."
                  aria-label="Search tables"
                  className="h-9 w-full rounded-lg !pl-9 text-sm"
                />
              </div>
              <div role="group" aria-label="Which tables" className="grid grid-cols-3 gap-1 rounded-lg bg-gray-100 p-1">
                {(
                  [
                    { id: 'all', label: 'All' },
                    { id: 'done', label: 'Done' },
                    { id: 'todo', label: 'Todo' }
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    aria-pressed={filter === tab.id}
                    onClick={() => setFilter(tab.id)}
                    className={clsx(
                      'h-8 rounded-md text-sm font-semibold',
                      filter === tab.id ? 'bg-blue-600 text-white shadow-xs' : 'text-gray-700 hover:bg-white'
                    )}
                  >
                    {tab.label} ({counts[tab.id]})
                  </button>
                ))}
              </div>
              {tables.isPending ? (
                <div className="flex flex-col gap-2">
                  {[0, 1, 2].map((index) => (
                    <Skeleton key={index} className="h-9 w-full" />
                  ))}
                </div>
              ) : tables.isError ? (
                <p className="px-2 py-6 text-center text-sm text-red-600">{tables.error.message}</p>
              ) : shown.length === 0 ? (
                <p className="px-2 py-6 text-center text-sm text-gray-500">No tables found.</p>
              ) : (
                <ul className="flex max-h-[34rem] flex-col gap-1 overflow-y-auto">
                  {shown.map((item) => {
                    const key = tableKey(item);
                    const active = key === selected;
                    return (
                      <li key={key}>
                        <button
                          type="button"
                          aria-current={active ? 'true' : undefined}
                          onClick={() => chooseTable(item)}
                          className={clsx(
                            'flex w-full items-center gap-2 rounded-lg border px-3 py-2 text-left',
                            active
                              ? 'border-highlight bg-highlight/30 text-highlight-ink'
                              : 'border-transparent hover:bg-gray-50'
                          )}
                        >
                          <Table2 className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                          <span className="min-w-0 flex-1">
                            <span className="block truncate font-mono text-sm text-gray-900">{item.table}</span>
                            {manySchemas && (
                              <span className="block truncate text-xs text-gray-500">{schemaLabel(item.schema)}</span>
                            )}
                          </span>
                          <span
                            className={clsx(
                              'h-2 w-2 flex-none rounded-full',
                              item.described ? 'bg-green-500' : 'bg-gray-300'
                            )}
                            aria-label={item.described ? 'Described' : 'Not described'}
                          />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </aside>

            {connection && current ? (
              <TableEditor
                key={`${connection.id}:${tableKey(current)}`}
                connectionId={connection.id}
                connectionName={connection.name}
                schema={current.schema}
                schemaLabel={schemaLabel(current.schema)}
                table={current.table}
                canManage={canManage}
                onDirty={onDirty}
              />
            ) : (
              <div className="rounded-xl border border-dashed border-gray-300 bg-white px-6 py-12 text-center text-sm text-gray-500">
                {tables.isPending ? 'Loading tables...' : 'Pick a table to describe it.'}
              </div>
            )}
          </div>
        </>
      )}

      <Dialog open={pending !== null} onOpenChange={(open) => !open && setPending(null)}>
        <DialogContent
          title="Discard unsaved changes?"
          description="Your edits to this table haven't been saved."
          width="max-w-[26.25rem]"
        >
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <DialogClose asChild>
              <Button variant="outline">Keep editing</Button>
            </DialogClose>
            <Button variant="danger" onClick={discard}>
              Discard
            </Button>
          </div>
        </DialogContent>
      </Dialog>
      <LeaveDialog blocker={blocker} />
    </div>
  );
}
