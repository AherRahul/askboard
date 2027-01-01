/**
 * The SQL editor's left panel (plan 02, 3.2): the SOURCE picker and the SCHEMA BROWSER.
 *
 * - SOURCE lists the connections shown in the SQL editor, by name; SCHEMA lists the connection's schemas.
 * - The tree: the schema (folder, bold), its tables (views get an eye), and a table's columns with a type
 *   badge and the database type at the right. Columns load the first time a table opens.
 * - Click a table name: its name goes into the editor. Double-click it, or press "Query": a ready-made
 *   SELECT * query. Click a column: its name goes into the editor.
 * - Refresh reloads schemas and tables past the server's cache and forgets the loaded columns.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ChevronDown, ChevronRight, Eye, FolderOpen, RefreshCw, Search, Table2 } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Select } from '../../shared/ui/controls';
import { Spinner } from '../../shared/ui/spinner';
import { Tooltip } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import {
  ColumnMeta,
  fetchColumns,
  refreshMetadata,
  sqlKeys,
  SqlConnection,
  TableInfo,
  useSchemas,
  useTables
} from './sqllab-api';
import { BADGE, typeFamily } from './sqllab-logic';

interface ISchemaBrowserProps {
  connections: SqlConnection[];
  connectionsLoading: boolean;
  connectionsError: Error | null;
  onRetryConnections: () => void;
  connectionId: number | null;
  schema: string | null;
  onConnection: (id: number) => void;
  onSchema: (schema: string) => void;
  /** The tab's database was deleted and the first one stands in (4.10). */
  databaseGone: boolean;
  canManageDatabases: boolean;
  /** Text for the editor at the cursor. */
  onInsert: (text: string) => void;
  /** Double-click or "Query": a ready-made SELECT * on this table. */
  onQueryTable: (table: string, defaultSchema: string | null) => void;
}

const LABEL = 'mb-1.5 block text-xs font-semibold tracking-wide text-gray-700 uppercase';

export default function SchemaBrowser(props: ISchemaBrowserProps): ReactElement {
  const { connections, connectionId, schema, onSchema } = props;
  const queryClient = useQueryClient();
  const schemas = useSchemas(connectionId);
  const tables = useTables(connectionId, schema);
  const [search, setSearch] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [rootOpen, setRootOpen] = useState(true);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<string | null>(null);

  // A connection's schemas arrive: keep the tab's schema when it exists, else the connection's default.
  const defaultSchema = schemas.data?.defaultSchema ?? null;
  useEffect(() => {
    const names = schemas.data?.names;
    if (!names) return;
    if (!schema || !names.includes(schema)) {
      const pick = defaultSchema && names.includes(defaultSchema) ? defaultSchema : names[0];
      if (pick) onSchema(pick);
    }
  }, [schemas.data, schema, defaultSchema, onSchema]);

  // Another database or schema: start the tree afresh.
  useEffect(() => {
    setExpanded(new Set());
    setSelected(null);
    setRootOpen(true);
  }, [connectionId, schema]);

  const refresh = async (): Promise<void> => {
    if (connectionId === null) return;
    setRefreshing(true);
    try {
      await refreshMetadata(queryClient, connectionId, schema);
      setExpanded(new Set());
    } catch (error) {
      toast.error(error);
    } finally {
      setRefreshing(false);
    }
  };

  const visibleTables = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const all = tables.data ?? [];
    return needle ? all.filter((table) => table.name.toLowerCase().includes(needle)) : all;
  }, [tables.data, search]);

  const toggle = (name: string): void =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });

  const connectionOptions = connections.map((item) => ({ value: String(item.id), label: item.name }));
  const schemaOptions = (schemas.data?.names ?? []).map((name) => ({ value: name, label: name }));

  return (
    <div className="flex flex-col gap-4 p-4">
      <div>
        <label htmlFor="sqllab-database" className={LABEL}>
          Source
        </label>
        {props.connectionsLoading ? (
          <div className="flex h-10 items-center gap-2 text-sm text-gray-500">
            <Spinner className="h-4 w-4" /> Loading sources...
          </div>
        ) : props.connectionsError ? (
          <MetadataError message={props.connectionsError.message} onRetry={props.onRetryConnections} />
        ) : connections.length === 0 ? (
          <div className="rounded-lg border border-dashed border-gray-300 bg-white px-3 py-4 text-sm">
            <p className="font-semibold text-gray-900">No sources yet</p>
            {props.canManageDatabases && (
              <Link to="/app/databases" className="mt-1 inline-block font-medium text-blue-600 hover:underline">
                Add a source
              </Link>
            )}
          </div>
        ) : (
          <Select
            id="sqllab-database"
            value={connectionId === null ? '' : String(connectionId)}
            options={connectionOptions}
            onChange={(value) => props.onConnection(Number(value))}
            placeholder="Choose a source"
            className="h-10 rounded-lg text-sm"
          />
        )}
        {props.databaseGone && (
          <p className="mt-1.5 text-xs text-gray-500">This tab&apos;s source is gone. Pick another.</p>
        )}
      </div>

      {connectionId !== null && connections.length > 0 && (
        <>
          <div className="flex items-center justify-between">
            <h2 className="font-sans text-sm font-bold tracking-wide text-gray-900 uppercase">Schema browser</h2>
            <Tooltip label="Refresh" side="left">
              <button
                type="button"
                onClick={() => void refresh()}
                disabled={refreshing}
                aria-label="Refresh"
                className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-white hover:text-gray-900"
              >
                <RefreshCw className={clsx('h-4 w-4', refreshing && 'animate-spin')} />
              </button>
            </Tooltip>
          </div>

          <div className="-mt-1">
            <label htmlFor="sqllab-schema" className={LABEL}>
              Schema
            </label>
            {schemas.isPending ? (
              <div className="flex h-10 items-center gap-2 text-sm text-gray-500">
                <Spinner className="h-4 w-4" /> Loading schemas...
              </div>
            ) : schemas.isError ? (
              <MetadataError message={schemas.error.message} onRetry={() => void schemas.refetch()} />
            ) : (
              <Select
                id="sqllab-schema"
                value={schema ?? ''}
                options={schemaOptions}
                onChange={onSchema}
                placeholder="Choose a schema"
                className="h-10 rounded-lg text-sm"
              />
            )}
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500" />
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search tables..."
              aria-label="Search tables"
              className="h-10 w-full rounded-lg !pl-9 text-sm"
            />
          </div>

          {schema && (
            <div className="-mx-1 text-sm">
              <button
                type="button"
                onClick={() => setRootOpen((open) => !open)}
                aria-expanded={rootOpen}
                className="flex w-full items-center gap-1.5 rounded-md px-1 py-1.5 text-left hover:bg-white"
              >
                {rootOpen ? (
                  <ChevronDown className="h-4 w-4 flex-none text-gray-500" />
                ) : (
                  <ChevronRight className="h-4 w-4 flex-none text-gray-500" />
                )}
                <FolderOpen className="h-4 w-4 flex-none text-blue-600" aria-hidden />
                <span className="truncate font-semibold text-gray-900">{schema}</span>
              </button>

              {rootOpen && (
                <div className="mt-0.5">
                  {tables.isPending ? (
                    <p className="flex items-center gap-2 py-2 pl-6 text-gray-500">
                      <Spinner className="h-3.5 w-3.5" /> Loading tables...
                    </p>
                  ) : tables.isError ? (
                    <div className="pl-6">
                      <MetadataError message={tables.error.message} onRetry={() => void tables.refetch()} />
                    </div>
                  ) : (tables.data ?? []).length === 0 ? (
                    <p className="py-2 pl-6 text-gray-500">No tables in this schema.</p>
                  ) : visibleTables.length === 0 ? (
                    <p className="py-2 pl-6 break-words text-gray-500">No tables match &quot;{search.trim()}&quot;.</p>
                  ) : (
                    <ul role="tree" aria-label={`Tables in ${schema}`}>
                      {visibleTables.map((table) => (
                        <TableNode
                          key={table.name}
                          connectionId={connectionId}
                          schema={schema}
                          table={table}
                          open={expanded.has(table.name)}
                          selected={selected === table.name}
                          onToggle={() => toggle(table.name)}
                          onSelect={() => setSelected(table.name)}
                          onInsert={props.onInsert}
                          onQuery={() => props.onQueryTable(table.name, defaultSchema)}
                        />
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function MetadataError({ message, onRetry }: { message: string; onRetry: () => void }): ReactElement {
  return (
    <div role="alert" className="text-sm text-red-600">
      <p className="break-words">{message}</p>
      <button type="button" onClick={onRetry} className="mt-1 font-semibold text-blue-600 hover:underline">
        Try again
      </button>
    </div>
  );
}

// ── A table and its columns ─────────────────────────────────────────────────────────────────────

/** How long a click waits to see whether it becomes a double-click. */
const DOUBLE_CLICK_MS = 230;

interface ITableNodeProps {
  connectionId: number;
  schema: string;
  table: TableInfo;
  open: boolean;
  selected: boolean;
  onToggle: () => void;
  onSelect: () => void;
  onInsert: (text: string) => void;
  onQuery: () => void;
}

function TableNode({
  connectionId,
  schema,
  table,
  open,
  selected,
  onToggle,
  onSelect,
  onInsert,
  onQuery
}: ITableNodeProps): ReactElement {
  const columns = useQuery({
    queryKey: sqlKeys.columns(connectionId, schema, table.name),
    queryFn: () => fetchColumns(connectionId, schema, table.name),
    enabled: open,
    staleTime: 5 * 60_000
  });
  const clickTimer = useRef<number | null>(null);
  useEffect(() => () => window.clearTimeout(clickTimer.current ?? undefined), []);

  // A single click inserts the name, but only once it is clear the click isn't the start of a double-click.
  const onClickName = (): void => {
    onSelect();
    window.clearTimeout(clickTimer.current ?? undefined);
    clickTimer.current = window.setTimeout(() => onInsert(table.name), DOUBLE_CLICK_MS);
  };
  const onDoubleClickName = (): void => {
    window.clearTimeout(clickTimer.current ?? undefined);
    onQuery();
  };

  const Icon = table.type === 'view' ? Eye : Table2;
  return (
    <li role="treeitem" aria-expanded={open} aria-selected={selected}>
      <div
        className={clsx(
          'group flex items-center gap-1 rounded-md py-1 pr-1 pl-5',
          selected ? 'bg-white shadow-xs' : 'hover:bg-white'
        )}
      >
        <button
          type="button"
          onClick={onToggle}
          aria-label={open ? `Hide the columns of ${table.name}` : `Show the columns of ${table.name}`}
          className="grid h-5 w-5 flex-none place-items-center rounded text-gray-500 hover:text-gray-900"
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </button>
        <button
          type="button"
          onClick={onClickName}
          onDoubleClick={onDoubleClickName}
          title={table.name}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
        >
          <Icon className="h-3.5 w-3.5 flex-none text-gray-500" aria-hidden />
          <span className="truncate text-[0.8125rem] font-medium text-gray-900">{table.name}</span>
        </button>
        <button
          type="button"
          onClick={onQuery}
          className={clsx(
            'flex-none rounded px-1.5 text-[0.8125rem] font-semibold text-blue-600 hover:underline focus:opacity-100',
            selected ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
          )}
        >
          Query
        </button>
      </div>

      {open && (
        <ul role="group" className="ml-[2.125rem] border-l border-gray-200 py-0.5 pl-2">
          {columns.isPending ? (
            <li className="flex items-center gap-2 py-1 text-xs text-gray-500">
              <Spinner className="h-3 w-3" /> Loading columns...
            </li>
          ) : columns.isError ? (
            <li className="py-1 text-xs text-red-600">{columns.error.message}</li>
          ) : (
            columns.data.map((column) => <ColumnNode key={column.name} column={column} onInsert={onInsert} />)
          )}
        </ul>
      )}
    </li>
  );
}

function ColumnNode({ column, onInsert }: { column: ColumnMeta; onInsert: (text: string) => void }): ReactElement {
  const family = typeFamily(column.type);
  return (
    <li role="treeitem" aria-selected={false}>
      <button
        type="button"
        onClick={() => onInsert(column.name)}
        title={`${column.name}: ${column.type}`}
        className="flex w-full items-center gap-2 rounded px-1 py-[0.1875rem] text-left hover:bg-white"
      >
        <span
          aria-hidden
          className="grid h-4 w-4 flex-none place-items-center rounded-[0.1875rem] bg-blue-50 text-[0.625rem] leading-none font-bold text-blue-600"
        >
          {BADGE[family]}
        </span>
        <span className="min-w-0 flex-1 truncate text-xs text-gray-900">{column.name}</span>
        <span className="max-w-[45%] flex-none truncate text-[0.625rem] text-gray-500 uppercase">{column.type}</span>
      </button>
    </li>
  );
}
