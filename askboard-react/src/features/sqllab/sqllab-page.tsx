/**
 * SQL editor (plan 02, section 3): /app/sqllab.
 *
 *   ┌ left panel 320 px ┐┌ toolbar: Save, Dataset, query tabs, +, Share, Export ───────────────┐
 *   │ DATABASE          ││ Monaco editor                                                      │
 *   │ SCHEMA BROWSER    ││ Run Query · Ctrl + Enter │ Format · Explain             warnings  │
 *   │ SCHEMA, search    ││ ═ drag handle ═                                                    │
 *   │ tree              ││ result panel: Results, Execution log, Query stats, Plan, History   │
 *   └───────────────────┘└────────────────────────────────────────────────────────────────────┘
 *
 * The page never scrolls; the tree, the editor and the grid scroll inside their areas. Runs are
 * background jobs (run-store.ts); tabs live in localStorage (use-sql-tabs.ts). Other pages open a query
 * here with ?saved=, ?history=, ?link=, ?dataset=, ?new=1 or ?connection=&schema=; each adds a tab, then the
 * address goes back to plain /app/sqllab.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Play, ScanSearch, Square, TriangleAlert, WandSparkles } from 'lucide-react';
import {
  lazy,
  PointerEvent as ReactPointerEvent,
  ReactElement,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState
} from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { modKeyLabel } from '../../shared/utils/people';
import { getDatasetForLab } from '../datasets/datasets-api';
import SaveDatasetDialog from '../datasets/save-dataset-dialog';
import { useSession } from '../session/session';
import { setCompletionSource } from './completion-source';
import { exportAll, explain, hasPlan, runningJobs, runtimeOf, startRun, stopRun, useRuntime } from './run-store';
import SaveQueryDialog from './save-query-dialog';
import SchemaBrowser from './schema-browser';
import type { ISqlEditorHandle } from './sql-editor';
import {
  cancelOnUnload,
  ColumnMeta,
  createLink,
  createSavedQuery,
  formatSql,
  getHistoryItem,
  getLink,
  getSavedQuery,
  HistoryItem,
  loadColumns,
  sqlKeys,
  SqlConnection,
  TableInfo,
  updateSavedQuery,
  useSqlConnections
} from './sqllab-api';
import { fileName, ISqlTab, isUntouched, selectStar, tableRef, toCsv } from './sqllab-logic';
import ResultPanel from './result-panel';
import SqlLabToolbar from './sqllab-toolbar';
import { useSqlTabs } from './use-sql-tabs';

const SqlEditor = lazy(() => import('./sql-editor'));

const TOOLBAR_PX = 48;
const ACTION_ROW_PX = 52;
const MIN_PANEL_PX = 240;
const MIN_EDITOR_PX = 96;

/** The SQL dialect a connection speaks: uploaded files are queried through DuckDB. */
function dialectOf(connection: SqlConnection): string {
  return connection.is_file ? 'duckdb' : connection.engine;
}

function saveBlob(content: string, name: string, type: string): void {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function SqlLabPage(): ReactElement {
  const { me, can } = useSession();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const tabs = useSqlTabs(me.organization?.id ?? 0, me.user.id);
  const { active, update: updateTab, add: addTab } = tabs;
  // The active tab as of now, for work that finishes later (a run's parser error).
  const activeId = useRef(active.id);
  activeId.current = active.id;
  const runtime = useRuntime(active.id);
  const connectionsQuery = useSqlConnections();
  const connections = useMemo(() => connectionsQuery.data ?? [], [connectionsQuery.data]);
  const connection = connections.find((item) => item.id === active.connectionId) ?? null;

  const editor = useRef<ISqlEditorHandle | null>(null);
  const [goneTabs, setGoneTabs] = useState<ReadonlySet<string>>(new Set());
  const [expanded, setExpanded] = useState(false);
  const [saveOpen, setSaveOpen] = useState(false);
  const [datasetOpen, setDatasetOpen] = useState(false);
  const [browserOpen, setBrowserOpen] = useState(false);
  const [sharing, setSharing] = useState(false);

  const canSave = can('saved_queries.manage');
  const running = runtime.run.status === 'running';
  const hasSql = active.sql.trim() !== '';

  // ── Which database each tab uses (4.10) ─────────────────────────────────────────────────────
  // A tab with no database takes the first one by name; a tab whose database was deleted does too,
  // with a note in the left panel until another is picked.
  useEffect(() => {
    if (!connectionsQuery.isSuccess || connections.length === 0) return;
    if (active.connectionId === null) {
      updateTab(active.id, { connectionId: connections[0].id, schema: null });
    } else if (!connections.some((item) => item.id === active.connectionId)) {
      updateTab(active.id, { connectionId: connections[0].id, schema: null });
      setGoneTabs((current) => new Set(current).add(active.id));
    }
  }, [connectionsQuery.isSuccess, connections, active.id, active.connectionId, updateTab]);

  const chooseConnection = useCallback(
    (id: number) => {
      updateTab(active.id, { connectionId: id, schema: null });
      setGoneTabs((current) => {
        const next = new Set(current);
        next.delete(active.id);
        return next;
      });
    },
    [active.id, updateTab]
  );
  const chooseSchema = useCallback((schema: string) => updateTab(active.id, { schema }), [active.id, updateTab]);

  // ── Autocomplete reads the schema browser's tables and the columns loaded so far ────────────
  useEffect(() => {
    if (!connection || !active.schema) {
      setCompletionSource(null);
      return;
    }
    const connectionId = connection.id;
    const schema = active.schema;
    const tablesOf = (): TableInfo[] =>
      queryClient.getQueryData<TableInfo[]>(sqlKeys.tables(connectionId, schema)) ?? [];
    setCompletionSource({
      tables: tablesOf,
      loaded: () =>
        queryClient
          .getQueriesData<ColumnMeta[]>({ queryKey: [...sqlKeys.columnsOf(connectionId), schema] })
          .flatMap(([key, columns]) => (columns ? [{ table: String(key[4]), columns }] : [])),
      columnsOf: async (table) => {
        const match = tablesOf().find((item) => item.name.toLowerCase() === table.toLowerCase());
        return match ? loadColumns(queryClient, connectionId, schema, match.name) : [];
      }
    });
    return () => setCompletionSource(null);
  }, [connection, active.schema, queryClient]);

  // ── Run, page, Stop ─────────────────────────────────────────────────────────────────────────

  const refreshHistory = useCallback(
    () => void queryClient.invalidateQueries({ queryKey: sqlKeys.history }),
    [queryClient]
  );

  /** Run SQL in a tab; parser errors get a red squiggle when that tab is still on screen. */
  const runIn = useCallback(
    (tab: ISqlTab, sql: string, base: { line: number; col: number } = { line: 1, col: 1 }) => {
      if (tab.connectionId === null) return;
      editor.current?.markError(null);
      updateTab(tab.id, { lastRunAt: new Date().toISOString() });
      void startRun(tab.id, {
        connectionId: tab.connectionId,
        sql,
        schema: tab.schema,
        offset: 0,
        recordHistory: true
      }).then(() => {
        refreshHistory();
        const { run } = runtimeOf(tab.id);
        if (run.errorAt && run.error && activeId.current === tab.id) {
          const line = base.line + run.errorAt.line - 1;
          const col = run.errorAt.line === 1 ? base.col + run.errorAt.col - 1 : run.errorAt.col;
          editor.current?.markError({ line, col, message: run.error });
        }
      });
    },
    [updateTab, refreshHistory]
  );

  /** Run Query: the selection when there is one, else the whole editor. */
  const runQuery = useCallback(() => {
    if (!connection || running) return;
    const selection = editor.current?.selection();
    const sql = selection?.text.trim() ? selection.text : active.sql;
    if (!sql.trim()) return;
    runIn(active, sql, selection?.text.trim() ? selection : undefined);
  }, [connection, running, active, runIn]);

  const runPage = (offset: number): void => {
    const { run } = runtime;
    if (run.connectionId === null || running) return;
    void startRun(active.id, {
      connectionId: run.connectionId,
      sql: run.sql,
      schema: run.schema,
      offset,
      recordHistory: false
    });
  };

  // ── Format, Explain ─────────────────────────────────────────────────────────────────────────

  const format = useCallback(async () => {
    if (!connection) return;
    const selection = editor.current?.selection();
    const text = selection?.text.trim() ? selection.text : active.sql;
    if (!text.trim()) return;
    try {
      editor.current?.replace(await formatSql(connection.id, text));
    } catch (error) {
      toast.error(error);
    }
  }, [connection, active.sql]);

  const explainQuery = (): void => {
    if (!connection) return;
    const selection = editor.current?.selection();
    const sql = selection?.text.trim() ? selection.text : active.sql;
    if (sql.trim()) void explain(active.id, connection.id, sql, active.schema);
  };

  // ── Save, Share, Export ─────────────────────────────────────────────────────────────────────

  const save = useCallback(async () => {
    if (!canSave || !connection) return;
    if (active.savedQueryId === null) {
      setSaveOpen(true);
      return;
    }
    // A tab from a saved query: Save updates it, no dialog.
    try {
      await updateSavedQuery(active.savedQueryId, {
        sql_text: active.sql,
        connection_id: connection.id,
        schema_name: active.schema
      });
      void queryClient.invalidateQueries({ queryKey: ['saved-queries'] });
      toast.success('Query saved');
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        updateTab(active.id, { savedQueryId: null });
        setSaveOpen(true);
      } else {
        toast.error(error);
      }
    }
  }, [canSave, connection, active, queryClient, updateTab]);

  const saveNew = async (name: string): Promise<void> => {
    if (!connection) return;
    const saved = await createSavedQuery({
      name,
      connection_id: connection.id,
      schema_name: active.schema,
      sql_text: active.sql
    });
    updateTab(active.id, { title: saved.name, savedQueryId: saved.id });
    void queryClient.invalidateQueries({ queryKey: ['saved-queries'] });
    toast.success('Query saved');
  };

  const share = async (): Promise<void> => {
    if (!connection) return;
    setSharing(true);
    try {
      const link = await createLink(connection.id, active.sql, active.schema);
      try {
        await navigator.clipboard.writeText(`${window.location.origin}${link.url}`);
        toast.success('Link copied');
      } catch {
        toast.error("Couldn't copy the link");
      }
    } catch (error) {
      toast.error(error);
    } finally {
      setSharing(false);
    }
  };

  const exportSql = (): void => saveBlob(active.sql, fileName(active.title, 'sql'), 'application/sql;charset=utf-8');

  const downloadPage = (): void => {
    const { run } = runtime;
    if (run.rows.length > 0)
      saveBlob(toCsv(run.columns, run.rows), fileName(active.title, 'csv'), 'text/csv;charset=utf-8');
  };

  const downloadAll = (): void => {
    const { run } = runtime;
    if (run.connectionId !== null) void exportAll(active.id, run.connectionId, run.sql, run.schema);
  };

  // ── The schema browser's actions ────────────────────────────────────────────────────────────

  const insert = useCallback((text: string) => editor.current?.insert(text), []);

  /** Double-click or "Query": SELECT * into an untouched tab, else into a new one; runs unless previews are off. */
  const queryTable = useCallback(
    (table: string, schemaDefault: string | null) => {
      if (!connection) return;
      const sql = selectStar(
        tableRef(table, active.schema, schemaDefault, dialectOf(connection)),
        dialectOf(connection)
      );
      let tab: ISqlTab;
      if (isUntouched(active.sql)) {
        updateTab(active.id, { sql });
        tab = { ...active, sql };
      } else {
        tab = addTab({ sql, connectionId: connection.id, schema: active.schema });
      }
      if (!connection.disable_sql_lab_preview_queries) runIn(tab, sql);
      setBrowserOpen(false);
    },
    [connection, active, updateTab, addTab, runIn]
  );

  /** A History row: its SQL and database go back into this tab (3.11). */
  const pickHistory = (item: HistoryItem): void => {
    const target = connections.find((entry) => entry.id === item.connection_id);
    updateTab(active.id, {
      sql: item.sql_text,
      ...(target ? { connectionId: target.id, schema: target.is_file ? null : item.schema_name } : {})
    });
  };

  // ── Opening the SQL editor from another page ────────────────────────────────────────────────
  const handledSearch = useRef<string | null>(null);
  useEffect(() => {
    const search = location.search;
    if (!search || handledSearch.current === search || !connectionsQuery.isSuccess) return;
    handledSearch.current = search;
    const params = new URLSearchParams(search);
    const known = (id: number | null): boolean => id !== null && connections.some((item) => item.id === id);
    const schemaFor = (id: number | null, schema: string | null): string | null =>
      connections.find((item) => item.id === id)?.is_file ? null : schema;

    const open = async (): Promise<void> => {
      try {
        const saved = Number(params.get('saved'));
        const history = Number(params.get('history'));
        const link = params.get('link');
        const datasetParam = Number(params.get('dataset'));
        const connectionParam = Number(params.get('connection'));
        if (datasetParam > 0) {
          // A dataset's "Open in SQL editor" (plan 03, 3.15): its query in a new tab.
          const item = await getDatasetForLab(datasetParam);
          const connectionId = known(item.connection_id) ? item.connection_id : null;
          addTab({
            title: item.name,
            sql: item.sql_text ?? '',
            connectionId,
            schema: schemaFor(connectionId, item.schema_name)
          });
        } else if (saved > 0) {
          const item = await getSavedQuery(saved);
          addTab({
            title: item.name,
            sql: item.sql_text,
            connectionId: item.connection_id,
            schema: item.schema_name,
            savedQueryId: item.id
          });
        } else if (history > 0) {
          const item = await getHistoryItem(history);
          const connectionId = known(item.connection_id) ? item.connection_id : null;
          addTab({ sql: item.sql_text, connectionId, schema: schemaFor(connectionId, item.schema_name) });
        } else if (link) {
          const item = await getLink(link);
          addTab({ sql: item.sql, connectionId: item.connection_id, schema: item.schema });
        } else if (params.get('new') === '1') {
          addTab({ connectionId: active.connectionId, schema: active.schema });
        } else if (known(connectionParam)) {
          const fields = { connectionId: connectionParam, schema: params.get('schema') };
          if (isUntouched(active.sql)) updateTab(active.id, fields);
          else addTab(fields);
        }
      } catch (error) {
        toast.error(error);
      } finally {
        navigate('/app/sqllab', { replace: true });
      }
    };
    void open();
    // Runs once per address; `active` is read at that moment on purpose.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search, connectionsQuery.isSuccess, connections, addTab, updateTab, navigate]);

  // ── Keyboard and leaving ────────────────────────────────────────────────────────────────────

  // Ctrl+S anywhere on the page saves instead of the browser's "save page" (the editor has its own).
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (event.defaultPrevented || !(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 's') return;
      event.preventDefault();
      void save();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [save]);

  // A connection that asks for it has its running queries stopped when the window closes (4.2 step 8).
  useEffect(() => {
    const onHide = (): void => {
      for (const job of runningJobs(tabs.state.tabs.map((tab) => tab.id))) {
        if (connections.find((item) => item.id === job.connectionId)?.cancel_query_on_window_unload) {
          cancelOnUnload(job.jobId);
        }
      }
    };
    window.addEventListener('pagehide', onHide);
    return () => window.removeEventListener('pagehide', onHide);
  }, [tabs.state.tabs, connections]);

  const closeTab = (id: string): void => {
    editor.current?.dispose(`sqllab/${id}.sql`);
    tabs.close(id);
  };

  // ── The result panel's height ───────────────────────────────────────────────────────────────
  const mainRef = useRef<HTMLDivElement>(null);
  const [mainHeight, setMainHeight] = useState(0);
  useEffect(() => {
    const node = mainRef.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setMainHeight(entry.contentRect.height));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const maxPanel = Math.max(MIN_PANEL_PX, mainHeight - TOOLBAR_PX - ACTION_ROW_PX - MIN_EDITOR_PX);
  const panelHeight = Math.min(
    maxPanel,
    Math.max(MIN_PANEL_PX, tabs.state.panelHeight ?? Math.round((mainHeight - TOOLBAR_PX) * 0.4))
  );

  const startDrag = (event: ReactPointerEvent): void => {
    event.preventDefault();
    const startY = event.clientY;
    const from = panelHeight;
    const move = (moveEvent: PointerEvent): void =>
      tabs.setPanelHeight(Math.min(maxPanel, Math.max(MIN_PANEL_PX, from - (moveEvent.clientY - startY))));
    const stop = (): void => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', stop);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', stop);
  };

  const browser = (
    <SchemaBrowser
      connections={connections}
      connectionsLoading={connectionsQuery.isPending}
      connectionsError={connectionsQuery.error}
      onRetryConnections={() => void connectionsQuery.refetch()}
      connectionId={connection?.id ?? null}
      schema={active.schema}
      onConnection={chooseConnection}
      onSchema={chooseSchema}
      databaseGone={goneTabs.has(active.id)}
      canManageDatabases={can('databases.manage')}
      onInsert={insert}
      onQueryTable={queryTable}
    />
  );

  const planActive = runtime.resultTab === 'plan' && hasPlan(runtime);
  return (
    <div className="flex min-h-0 flex-1">
      <aside
        aria-label="Schema browser"
        className="hidden w-[20rem] flex-none overflow-y-auto border-r border-gray-200 bg-gray-50 md:block"
      >
        {browser}
      </aside>

      <section ref={mainRef} aria-label="SQL editor" className="flex min-w-0 flex-1 flex-col bg-white">
        <SqlLabToolbar
          tabs={tabs.state.tabs}
          activeId={active.id}
          canSave={canSave}
          canDataset={can('datasets.manage')}
          onSave={() => void save()}
          onDataset={() => setDatasetOpen(true)}
          onSelect={tabs.select}
          onClose={closeTab}
          onRename={(id, title) => updateTab(id, { title })}
          onAdd={() => addTab({ connectionId: active.connectionId, schema: active.schema })}
          onShare={() => void share()}
          onExport={exportSql}
          onOpenBrowser={() => setBrowserOpen(true)}
          busy={{ share: sharing }}
        />

        {!expanded && (
          <>
            <div className="relative min-h-0 flex-1">
              <Suspense
                fallback={
                  <div className="grid h-full place-items-center">
                    <Spinner className="h-5 w-5 text-blue-600" />
                  </div>
                }
              >
                <SqlEditor
                  path={`sqllab/${active.id}.sql`}
                  value={active.sql}
                  onChange={(sql) => updateTab(active.id, { sql })}
                  onReady={(handle) => {
                    editor.current = handle;
                  }}
                  onRun={runQuery}
                  onSave={() => void save()}
                  onFormat={() => void format()}
                  onCursor={(cursor) => updateTab(active.id, { cursor })}
                  initialCursor={active.cursor}
                />
              </Suspense>
            </div>

            <div className="flex h-[3.25rem] flex-none items-center gap-3 border-t border-gray-200 px-4 sm:px-6">
              {running ? (
                <Button
                  variant="outline"
                  onClick={() => void stopRun(active.id)}
                  className="!h-9 rounded-lg border-red-600 px-4 text-red-600 hover:bg-red-100/50"
                >
                  <Square className="h-3.5 w-3.5 fill-current" /> Stop
                </Button>
              ) : (
                <Button onClick={runQuery} disabled={!connection || !hasSql} className="!h-9 rounded-lg px-5">
                  <Play className="h-4 w-4" /> Run Query
                </Button>
              )}
              <span className="hidden text-xs text-gray-500 sm:inline">{modKeyLabel()} + Enter</span>
              <span aria-hidden className="h-6 w-px bg-gray-200" />
              {/* Grey like the toolbar's buttons (captures); icons only on a phone. */}
              <Button
                variant="soft"
                size="sm"
                onClick={() => void format()}
                disabled={!connection || !hasSql}
                aria-label="Format"
                className="!h-9 rounded-lg px-2.5 !font-medium shadow-xs sm:px-3.5"
              >
                <WandSparkles className="h-4 w-4" />
                <span className="hidden sm:inline">Format</span>
              </Button>
              <Button
                variant="soft"
                size="sm"
                onClick={explainQuery}
                disabled={!connection || !hasSql}
                aria-pressed={planActive}
                aria-label="Explain"
                className={clsx(
                  '!h-9 rounded-lg px-2.5 !font-medium shadow-xs sm:px-3.5',
                  planActive && '!bg-blue-50 !text-blue-600 hover:!bg-blue-100'
                )}
              >
                <ScanSearch className="h-4 w-4" />
                <span className="hidden sm:inline">Explain</span>
              </Button>
              {runtime.run.warnings.length > 0 && (
                <p className="ml-auto flex min-w-0 items-center gap-1.5 text-sm text-amber-700">
                  <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
                  <span className="truncate">{runtime.run.warnings[0]}</span>
                </p>
              )}
            </div>
          </>
        )}

        <div
          className={clsx('relative flex flex-col', expanded ? 'min-h-0 flex-1' : 'flex-none')}
          style={expanded ? undefined : { height: panelHeight }}
        >
          {!expanded && (
            <div
              role="separator"
              aria-orientation="horizontal"
              aria-label="Resize the result panel"
              onPointerDown={startDrag}
              onDoubleClick={() => tabs.setPanelHeight(null)}
              className="absolute inset-x-0 -top-[0.1875rem] z-10 h-1.5 cursor-row-resize hover:bg-blue-600/20"
            />
          )}
          <ResultPanel
            tabId={active.id}
            runtime={runtime}
            expanded={expanded}
            onToggleExpand={() => setExpanded((value) => !value)}
            onPage={runPage}
            onDownloadPage={downloadPage}
            onDownloadAll={downloadAll}
            onPickHistory={pickHistory}
          />
        </div>
      </section>

      <SaveQueryDialog open={saveOpen} onOpenChange={setSaveOpen} onSave={saveNew} />

      <SaveDatasetDialog
        open={datasetOpen}
        onOpenChange={setDatasetOpen}
        connectionId={active.connectionId}
        schema={active.schema}
        sql={active.sql}
        knownColumns={
          // The last run counts only if it ran this whole SQL, here, and succeeded.
          runtime.run.status === 'success' &&
          runtime.run.sql === active.sql &&
          runtime.run.connectionId === active.connectionId &&
          runtime.run.schema === active.schema
            ? runtime.run.columns.map((column) => column.name)
            : null
        }
      />

      <Dialog open={browserOpen} onOpenChange={setBrowserOpen}>
        <DialogContent
          title="Source and schema"
          hideTitle
          width="max-w-[22.5rem]"
          className="overflow-y-auto bg-gray-50"
        >
          {browser}
        </DialogContent>
      </Dialog>
    </div>
  );
}
