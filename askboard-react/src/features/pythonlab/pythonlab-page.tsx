/**
 * Python editor (plan 11): /app/pythonlab. Stage SQL results as DataFrames, write Python against them, run it in the
 * sandbox and look at the outputs, then save the script or an output as a dataset.
 *
 *   left        DATAFRAMES & SOURCES (3.2 to 3.6): the source form and the staged frames (a sheet on a phone)
 *   main        toolbar (3.7, 3.8), the Monaco editor (3.9), the run row (3.10), the result panel (3.11 to 3.14)
 *
 * The page owns the wiring: which tab is active, the live checks (validate, 800 ms after typing stops), the run
 * request, saving and opening scripts, Format and Export, and the address's `?script=` and `?connection=&schema=`.
 * Runs themselves live in run-store.ts, so they keep going while the person is elsewhere.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, ChevronDown, Play, Square } from 'lucide-react';
import { lazy, ReactElement, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import {
  Dialog,
  DialogContent,
  Menu,
  MenuContent,
  MenuItem,
  MenuSeparator,
  MenuTrigger
} from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { modKeyLabel } from '../../shared/utils/people';
import { useSession } from '../session/session';
import { setCompletionFrames } from './completion-source';
import ConfirmDialog from './confirm-dialog';
import EnvironmentsDialog from './environments-dialog';
import type { IMarker, IPythonEditorHandle } from './python-editor';
import {
  artifactDownloadUrl,
  createScript,
  createScriptVersion,
  formatCode,
  getScript,
  IArtifact,
  IEnvironment,
  IRunRequest,
  IScript,
  isNotFound,
  IValidation,
  pyKeys,
  useConnections,
  useEnvironments,
  useLimits,
  validateCode
} from './pythonlab-api';
import { formatErrorText, limitsLine, outputFileName, runInputs, scriptFileName, tableCsv } from './pythonlab-logic';
import PythonLabToolbar from './pythonlab-toolbar';
import ResultPanel from './result-panel';
import { restoreRun, runtimeOf, selectedOutput, startRun, stopRun, useRunningTabs, useRuntime } from './run-store';
import SaveDatasetDialog from './save-dataset-dialog';
import SaveScriptDialog from './save-script-dialog';
import ScriptsDialog from './scripts-dialog';
import SourcesPanel from './sources-panel';
import { hasUnsavedChanges, IPyTab, isUntouched, MAX_TABS, mergeInputs } from './tabs-logic';
import { usePythonTabs, useStaged } from './use-python-tabs';

const PythonEditor = lazy(() => import('./python-editor'));

/** Live checks wait this long after the last key (3.9). */
const VALIDATE_DELAY_MS = 800;

const modelPath = (tabId: string): string => `pythonlab/${tabId}.py`;

/** The file a download gets, by output kind (6.17). */
const EXTENSIONS: Record<string, string> = {
  dataframe: 'csv',
  image: 'png',
  plotly: 'html',
  text: 'txt',
  json: 'json'
};

function saveBlob(content: string, name: string, type: string): void {
  const url = URL.createObjectURL(new Blob([content], { type }));
  saveFrom(url, name);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** A download through a link: the session cookie goes with it. */
function saveFrom(url: string, name: string): void {
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

/** The marker list of a validate reply: errors red, warnings orange (4.6). */
function validationMarkers(result: IValidation): IMarker[] {
  return [
    ...result.errors.map((item) => ({
      line: item.line,
      col: item.col,
      message: item.message,
      severity: 'error' as const
    })),
    ...result.warnings.map((item) =>
      typeof item === 'string'
        ? { line: 1, message: item, severity: 'warning' as const }
        : { line: item.line, col: item.col, message: item.message, severity: 'warning' as const }
    )
  ];
}

interface IValidated {
  tabId: string;
  code: string;
  markers: IMarker[];
  hasErrors: boolean;
}

interface ISaveDialog {
  /** The tab being saved: the dialog may outlive a tab switch. */
  tabId: string;
  initialName: string;
}

export default function PythonLabPage(): ReactElement {
  const { me, can } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const organizationId = me.organization?.id ?? 0;

  // ── Permissions (4.13) ──────────────────────────────────────────────────────────────────────
  const canRun = can('python_lab.run.execute');
  const canCreate = can('python_lab.script.create');
  const canEdit = can('python_lab.script.edit');
  const canScripts = can('python_lab.script.view');
  const canDeleteScripts = can('python_lab.script.delete');
  const canDataset = can('python_lab.artifact.save_dataset') && can('datasets.manage');
  const canDownload = can('python_lab.artifact.download');
  const canEnvironments = can('python_lab.environment.view');

  // ── Tabs, staged frames and what the server says ────────────────────────────────────────────
  const tabs = usePythonTabs(organizationId, me.user.id);
  const staged = useStaged(organizationId, me.user.id);
  const { active } = tabs;
  const runtime = useRuntime(active.id);
  const running = useRunningTabs(tabs.state.tabs.map((tab) => tab.id));

  const connectionsQuery = useConnections();
  const connections = useMemo(() => connectionsQuery.data ?? [], [connectionsQuery.data]);
  const environmentsQuery = useEnvironments(canRun || canEnvironments);
  const environments = useMemo(() => environmentsQuery.data ?? [], [environmentsQuery.data]);
  const readyEnvironments = environments.filter((item) => item.status === 'ready');

  /** The environment a tab runs in: its own choice while that is ready, else the workspace default. */
  const environmentOf = useCallback(
    (tab: Pick<IPyTab, 'environmentId'>): IEnvironment | null => {
      const chosen = environments.find((item) => item.id === tab.environmentId && item.status === 'ready');
      return chosen ?? environments.find((item) => item.is_default) ?? null;
    },
    [environments]
  );
  const environment = environmentOf(active);
  // First `GET /limits`, then `?environment_id={default}` once the environments are in, so the line soon shows
  // the default environment's own limits.
  const limitsQuery = useLimits(environment?.id ?? null, canRun);
  const limits = limitsQuery.data ?? null;

  // The latest values for handlers that keyboard shortcuts and timers call.
  const activeRef = useRef(active);
  activeRef.current = active;
  const stagedRef = useRef(staged.frames);
  stagedRef.current = staged.frames;

  const editor = useRef<IPythonEditorHandle | null>(null);
  const [editorReady, setEditorReady] = useState(false);

  const [expanded, setExpanded] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [formatting, setFormatting] = useState(false);
  const [saveDialog, setSaveDialog] = useState<ISaveDialog | null>(null);
  const [scriptsOpen, setScriptsOpen] = useState(false);
  const [datasetArtifact, setDatasetArtifact] = useState<IArtifact | null>(null);
  const [environmentsOpen, setEnvironmentsOpen] = useState(false);
  const [closing, setClosing] = useState<IPyTab | null>(null);

  // `?connection={id}&schema={name}` starts the source form there (3.1); read once, then the address is cleaned.
  const [initialSource] = useState(() => {
    const params = new URLSearchParams(location.search);
    const id = Number(params.get('connection'));
    return Number.isInteger(id) && id > 0 ? { connectionId: id, schema: params.get('schema') || null } : null;
  });

  // ── Autocomplete: the staged frames and their columns ───────────────────────────────────────
  useEffect(() => {
    setCompletionFrames(
      staged.frames.map((frame) => ({
        alias: frame.alias,
        connection: frame.connection_name,
        columns: frame.columns ?? []
      }))
    );
  }, [staged.frames]);
  useEffect(() => () => setCompletionFrames([]), []);

  // ── Live checks (3.9, 4.6) ──────────────────────────────────────────────────────────────────
  const [validated, setValidated] = useState<IValidated | null>(null);
  const lastValidatedTab = useRef<string | null>(null);
  // The tab's environment goes with the check; a change of it alone needs no new check (the server checks
  // against the base image either way).
  const environmentIdRef = useRef<number | null>(null);
  environmentIdRef.current = environment?.id ?? null;
  useEffect(() => {
    if (!canRun) return;
    const tabId = active.id;
    const code = active.code;
    // At once on load and on a tab switch; 800 ms after the last key otherwise.
    const delay = lastValidatedTab.current === tabId ? VALIDATE_DELAY_MS : 0;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      lastValidatedTab.current = tabId;
      validateCode(code, environmentIdRef.current)
        .then((result) => {
          if (cancelled) return;
          setValidated({ tabId, code, markers: validationMarkers(result), hasErrors: result.errors.length > 0 });
        })
        .catch(() => {
          // A check that fails says nothing about the code; the run itself is checked again on the server.
        });
    }, delay);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [active.id, active.code, canRun]);

  useEffect(() => {
    if (!editorReady || !validated) return;
    editor.current?.setMarkers(modelPath(validated.tabId), 'validate', validated.markers);
  }, [validated, editorReady]);

  // A syntax error (the last check of this very code) keeps Run Script disabled (3.10).
  const syntaxError = validated?.tabId === active.id && validated.code === active.code && validated.hasErrors;
  const runDisabled = !canRun || !active.code.trim() || syntaxError;

  // ── The failing line of an error run (3.14) ─────────────────────────────────────────────────
  useEffect(() => {
    if (!editorReady) return;
    const { active: activeRun, result } = runtime;
    const line = !activeRun && result?.status === 'failed' ? result.error?.line : null;
    editor.current?.setMarkers(
      modelPath(active.id),
      'run',
      line && result?.error
        ? [{ line, message: `${result.error.type}: ${result.error.message}`, severity: 'error' }]
        : []
    );
  }, [runtime, active.id, editorReady]);

  // ── A reload shows each tab's last run again (when the tab is shown) ────────────────────────
  useEffect(() => {
    const tabId = active.id;
    const jobId = active.lastJobId;
    if (!jobId) return;
    void restoreRun(tabId, jobId, () => tabs.update(tabId, { lastJobId: null }));
    // Only when another tab (or job) is shown.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active.id, active.lastJobId]);

  // ── Run and Stop (4.1, 3.10) ────────────────────────────────────────────────────────────────
  const run = useCallback((): void => {
    const tab = activeRef.current;
    if (!canRun || runtimeOf(tab.id).active || !tab.code.trim()) return;
    if (validated?.tabId === tab.id && validated.code === tab.code && validated.hasErrors) return;
    const frames = stagedRef.current;
    const request: IRunRequest = { code: tab.code, environment_id: environmentOf(tab)?.id ?? null };
    // With nothing staged the request carries no `inputs` key at all.
    if (frames.length > 0) request.inputs = runInputs(frames);
    if (tab.scriptId !== null) {
      request.script_id = tab.scriptId;
      request.script_name = tab.title;
      request.script_version = tab.scriptVersion;
    }
    void startRun(tab.id, request, {
      onJob: (jobId) => tabs.update(tab.id, { lastJobId: jobId }),
      maxConcurrent: limits?.max_concurrent_jobs ?? 5
    });
  }, [canRun, validated, environmentOf, limits, tabs]);

  // ── Save, Save as, open (3.15, 3.16) ────────────────────────────────────────────────────────
  const save = useCallback(
    async (copy = false): Promise<void> => {
      const tab = activeRef.current;
      if (tab.scriptId !== null && !copy && canEdit) {
        try {
          const script = await createScriptVersion(tab.scriptId, {
            code: tab.code,
            inputs: runInputs(stagedRef.current),
            environment_id: tab.environmentId
          });
          tabs.update(tab.id, { scriptVersion: script.version, savedCode: tab.code });
          void queryClient.invalidateQueries({ queryKey: pyKeys.scripts });
          toast.success('Script saved');
          return;
        } catch (error) {
          if (!isNotFound(error)) {
            toast.error(error);
            return;
          }
          // The script was deleted meanwhile: the tab forgets it and saves as a new one.
          tabs.update(tab.id, { scriptId: null, scriptVersion: null, savedCode: null });
        }
      }
      if (!canCreate) return;
      setSaveDialog({ tabId: tab.id, initialName: copy && tab.scriptId !== null ? `${tab.title} copy` : '' });
    },
    [canCreate, canEdit, queryClient, tabs]
  );

  const saveNew = async (name: string, description: string | null): Promise<void> => {
    if (!saveDialog) return;
    const tab = tabs.state.tabs.find((item) => item.id === saveDialog.tabId);
    if (!tab) return;
    const script = await createScript({
      name,
      description,
      code: tab.code,
      environment_id: tab.environmentId,
      inputs: runInputs(staged.frames)
    });
    tabs.update(tab.id, {
      title: script.name,
      scriptId: script.id,
      scriptVersion: script.version,
      savedCode: tab.code
    });
    void queryClient.invalidateQueries({ queryKey: pyKeys.scripts });
    toast.success(`Script "${script.name}" saved`);
  };

  /** Open a saved script: into this tab when it holds the untouched starter script, else a new tab (3.16). */
  const openScript = useCallback(
    async (script: Pick<IScript, 'id'>, version: number | null): Promise<void> => {
      const full = await getScript(script.id, version);
      const code = full.code ?? '';
      const fields: Partial<IPyTab> = {
        title: full.name,
        code,
        scriptId: full.id,
        scriptVersion: version ?? full.version,
        savedCode: code,
        environmentId: full.environment_id,
        lastJobId: null
      };
      const tab = activeRef.current;
      if (isUntouched(tab) && !runtimeOf(tab.id).active) {
        tabs.update(tab.id, fields);
      } else if (tabs.state.tabs.length >= MAX_TABS) {
        toast.error(`Close a tab first: at most ${MAX_TABS} tabs can be open.`);
        return;
      } else {
        tabs.add(fields);
      }
      // Its staged inputs join the list when their names are free (3.16).
      staged.set(
        mergeInputs(stagedRef.current, full.inputs, (id) => connections.find((item) => item.id === id)?.name ?? '')
      );
    },
    [connections, staged, tabs]
  );

  const forgetScript = (id: number): void => {
    for (const tab of tabs.state.tabs) {
      if (tab.scriptId === id) tabs.update(tab.id, { scriptId: null, scriptVersion: null, savedCode: null });
    }
  };

  // `?script={id}` opens a saved script (3.1), once the connections are known (for the staged inputs' names).
  const scriptParam = new URLSearchParams(location.search).get('script');
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    if (!params.has('script') && !params.has('connection')) return;
    const id = Number(scriptParam);
    if (scriptParam && !(Number.isInteger(id) && id > 0)) {
      navigate('/app/pythonlab', { replace: true });
      return;
    }
    if (scriptParam && connectionsQuery.isPending) return;
    const open = async (): Promise<void> => {
      try {
        if (scriptParam) await openScript({ id }, null);
      } catch (error) {
        toast.error(error);
      } finally {
        navigate('/app/pythonlab', { replace: true });
      }
    };
    void open();
    // Once per address.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search, connectionsQuery.isPending]);

  // ── Format and Export (3.18, 3.19) ──────────────────────────────────────────────────────────
  const format = useCallback(async (): Promise<void> => {
    if (formatting) return;
    const tab = activeRef.current;
    setFormatting(true);
    try {
      const code = await formatCode(tab.code);
      // One undoable edit in the editor; a tab switched away from meanwhile just takes the text.
      if (activeRef.current.id === tab.id && editor.current) editor.current.replace(code);
      else tabs.update(tab.id, { code });
      toast.success('Code formatted with Black');
    } catch (error) {
      if (error instanceof ApiError && error.code === 'invalid_code') {
        const line = typeof error.details.line === 'number' ? error.details.line : null;
        toast.error(error.message.startsWith('Format needs') ? error.message : formatErrorText(error.message, line));
      } else {
        toast.error(error);
      }
    } finally {
      setFormatting(false);
    }
  }, [formatting, tabs]);

  const exportScript = (): void => saveBlob(active.code, scriptFileName(active.title), 'text/x-python;charset=utf-8');

  // ── Outputs: Save Dataset and downloads ─────────────────────────────────────────────────────
  const tableOutputs = useMemo(
    () =>
      !runtime.active && runtime.result?.status === 'succeeded'
        ? runtime.result.artifacts.filter((item) => item.kind === 'dataframe')
        : [],
    [runtime]
  );
  const openDataset = (): void => {
    const shown = selectedOutput(runtime);
    setDatasetArtifact(shown?.kind === 'dataframe' ? shown : (tableOutputs[0] ?? null));
  };

  const downloadOutput = (artifact: IArtifact): void => {
    const name = outputFileName(artifact.name, EXTENSIONS[artifact.kind] ?? 'txt');
    const table = runtime.tables[artifact.id];
    // A table read to the end is written here; a longer one comes from the server as CSV.
    if (artifact.kind === 'dataframe' && table && !table.hasMore && table.rows.length > 0) {
      saveBlob(tableCsv(table.columns, table.rows), name, 'text/csv;charset=utf-8');
      return;
    }
    saveFrom(artifactDownloadUrl(artifact.id), name);
  };

  // ── Tabs ────────────────────────────────────────────────────────────────────────────────────
  const closeNow = (id: string): void => {
    editor.current?.dispose(modelPath(id));
    tabs.close(id);
  };
  const requestClose = (id: string): void => {
    const tab = tabs.state.tabs.find((item) => item.id === id);
    if (tab && hasUnsavedChanges(tab)) setClosing(tab);
    else closeNow(id);
  };

  const pickEnvironment = (item: IEnvironment): void =>
    tabs.update(active.id, { environmentId: item.is_default ? null : item.id });

  // ── Keyboard (3.21) ─────────────────────────────────────────────────────────────────────────
  // Ctrl+Enter runs and Ctrl+S saves anywhere on the page; the editor has its own (Monaco handles them first).
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (event.defaultPrevented || !(event.ctrlKey || event.metaKey) || event.altKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest('.monaco-editor, [role="dialog"], [role="alertdialog"]')) return;
      if (event.key === 'Enter') {
        event.preventDefault();
        run();
      } else if (event.key.toLowerCase() === 's') {
        event.preventDefault();
        if (canCreate || canEdit) void save(event.shiftKey);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [run, save, canCreate, canEdit]);

  // ── Layout ──────────────────────────────────────────────────────────────────────────────────
  const isRunning = runtime.active !== null;
  const showEnvironment = readyEnvironments.length > 1 || (canEnvironments && Boolean(limits?.can_manage_environments));

  const sources = (
    <SourcesPanel
      connections={connections}
      connectionsLoading={connectionsQuery.isPending}
      connectionsError={connectionsQuery.error}
      staged={staged.frames}
      onStage={staged.add}
      onReplace={staged.replace}
      onRemove={staged.remove}
      collapsed={tabs.state.formCollapsed}
      onCollapsed={tabs.setFormCollapsed}
      maxInputs={limits?.max_inputs ?? 20}
      canManageDatabases={can('databases.manage')}
      initialSource={initialSource}
    />
  );

  return (
    <div className="flex min-h-0 flex-1">
      <aside
        aria-label="DataFrames and sources"
        className="hidden w-[20rem] flex-none overflow-y-auto border-r border-gray-200 bg-gray-50 md:block"
      >
        {sources}
      </aside>

      <section aria-label="Python editor" className="flex min-w-0 flex-1 flex-col bg-white">
        <PythonLabToolbar
          tabs={tabs.state.tabs}
          activeId={active.id}
          running={running}
          canSave={canCreate || canEdit}
          canScripts={canScripts}
          canDataset={canDataset}
          datasetReady={tableOutputs.length > 0}
          datasetHint={isRunning ? null : 'Run a script that outputs a table first.'}
          formatting={formatting}
          onSave={(copy) => void save(copy)}
          onDataset={openDataset}
          onScripts={() => setScriptsOpen(true)}
          onSelect={tabs.select}
          onClose={requestClose}
          onRename={(id, title) => tabs.update(id, { title })}
          onAdd={() => tabs.add()}
          onFormat={() => void format()}
          onExport={exportScript}
          onOpenSources={() => setSourcesOpen(true)}
        />

        {/* Expanded, the result panel covers the editor; the editor stays mounted (its models, undo). */}
        <div className={clsx('relative min-h-0 flex-1', expanded && 'hidden')}>
          <Suspense
            fallback={
              <div className="grid h-full place-items-center">
                <Spinner className="h-5 w-5 text-blue-600" />
              </div>
            }
          >
            <PythonEditor
              path={modelPath(active.id)}
              value={active.code}
              onChange={(code) => tabs.update(active.id, { code })}
              onReady={(handle) => {
                editor.current = handle;
                setEditorReady(true);
              }}
              onRun={run}
              onSave={() => void save(false)}
              onFormat={() => void format()}
            />
          </Suspense>
        </div>

        <div
          className={clsx(
            'flex h-14 flex-none items-center gap-3 border-t border-gray-200 px-4 sm:px-6',
            expanded && 'hidden'
          )}
        >
          {isRunning ? (
            <>
              <Button disabled className="h-9 rounded-lg px-5 disabled:!bg-blue-100 disabled:!text-blue-600">
                <Spinner className="h-4 w-4" /> Running...
              </Button>
              <Button
                variant="outline"
                onClick={() => void stopRun(active.id)}
                disabled={runtime.active?.stopping}
                className="h-9 rounded-lg border-red-600 px-4 text-red-600 hover:bg-red-100/50"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                {runtime.active?.stopping ? 'Stopping...' : 'Stop'}
              </Button>
            </>
          ) : (
            <Button onClick={run} disabled={runDisabled} className="!h-9 rounded-lg px-5">
              <Play className="h-4 w-4" /> Run Script
            </Button>
          )}
          <span className="hidden flex-none text-xs text-gray-500 sm:inline">{modKeyLabel()} + Enter</span>
          {limits && (
            <span className="hidden min-w-0 truncate text-xs text-gray-500 lg:inline" title={limitsLine(limits)}>
              {limitsLine(limits)}
            </span>
          )}
          {showEnvironment && (
            <Menu>
              <MenuTrigger asChild>
                <button
                  type="button"
                  className="ml-auto flex flex-none items-center gap-1 rounded-md px-2 py-1 text-xs text-gray-600 hover:bg-gray-100 hover:text-gray-900"
                >
                  Environment: {environment?.name ?? 'Default'}
                  <ChevronDown className="h-3.5 w-3.5" aria-hidden />
                </button>
              </MenuTrigger>
              <MenuContent align="end">
                {readyEnvironments.map((item) => (
                  <MenuItem key={item.id} onSelect={() => pickEnvironment(item)}>
                    <Check
                      className={clsx('h-4 w-4', item.id === environment?.id ? 'text-blue-600' : 'invisible')}
                      aria-hidden
                    />
                    <span className="min-w-0 truncate">{item.name}</span>
                  </MenuItem>
                ))}
                {canEnvironments && (
                  <>
                    <MenuSeparator />
                    <MenuItem onSelect={() => setEnvironmentsOpen(true)}>Manage environments</MenuItem>
                  </>
                )}
              </MenuContent>
            </Menu>
          )}
        </div>

        <div
          className={clsx(
            'flex flex-col border-t border-gray-200',
            expanded ? 'min-h-0 flex-1' : 'h-[min(23.75rem,50%)] flex-none'
          )}
        >
          <ResultPanel
            tabId={active.id}
            runtime={runtime}
            expanded={expanded}
            onToggleExpand={() => setExpanded((value) => !value)}
            onRun={run}
            runDisabled={runDisabled}
            onStop={() => void stopRun(active.id)}
            canDataset={canDataset}
            onDataset={setDatasetArtifact}
            canDownload={canDownload}
            onDownloadOutput={downloadOutput}
            maxLogBytes={limits?.max_log_bytes ?? 20_000}
          />
        </div>
      </section>

      <SaveScriptDialog
        open={saveDialog !== null}
        onOpenChange={(open) => !open && setSaveDialog(null)}
        initialName={saveDialog?.initialName ?? ''}
        onSave={saveNew}
      />

      <ScriptsDialog
        open={scriptsOpen}
        onOpenChange={setScriptsOpen}
        onOpen={(script, version) => {
          setScriptsOpen(false);
          openScript(script, version).catch((error: unknown) => toast.error(error));
        }}
        canDelete={canDeleteScripts}
        onDeleted={forgetScript}
      />

      <SaveDatasetDialog artifact={datasetArtifact} onClose={() => setDatasetArtifact(null)} />

      <EnvironmentsDialog open={environmentsOpen} onOpenChange={setEnvironmentsOpen} limits={limits} />

      <ConfirmDialog
        open={closing !== null}
        title={`Close ${closing?.title ?? ''} without saving?`}
        confirmLabel="Close"
        onConfirm={() => {
          if (closing) closeNow(closing.id);
          setClosing(null);
        }}
        onCancel={() => setClosing(null)}
      />

      <Dialog open={sourcesOpen} onOpenChange={setSourcesOpen}>
        <DialogContent
          title="DataFrames and sources"
          hideTitle
          width="max-w-[22.5rem]"
          className="overflow-y-auto bg-gray-50"
        >
          {sources}
        </DialogContent>
      </Dialog>
    </div>
  );
}
