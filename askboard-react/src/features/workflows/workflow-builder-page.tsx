/**
 * The automation builder (plan 10, 3.17 to 3.29): /app/workflows/:id, full bleed under the top bar.
 *
 * A header strip (breadcrumb, the name, the state pill, "Unsaved changes", Runs, the schedule, More, Validate, Save,
 * Dry run, Run), then three columns: the palette, the canvas and the Properties panel. The graph is edited in a
 * local store with 50 steps of undo; Save sends it with the version it was read at. Leaving with unsaved changes asks
 * first.
 *
 * Keys (3.22): Ctrl+S saves, Ctrl+Z and Ctrl+Shift+Z (or Ctrl+Y) undo and redo, Delete or Backspace removes the
 * selected step or link, Esc clears the selection, the arrow keys nudge the selected step by 10 px. None of them act
 * while you type in a field or a code editor.
 */
import * as MenuPrimitive from '@radix-ui/react-dropdown-menu';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ReactFlowProvider } from '@xyflow/react';
import {
  ArrowLeftRight,
  Calendar,
  ChevronRight,
  Copy,
  Download,
  Ellipsis,
  History,
  LayoutGrid,
  Play,
  Save,
  Upload,
  Workflow
} from 'lucide-react';
import { ReactElement, ReactNode, useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogClose, DialogContent, Menu, MenuContent, MenuTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useLeaveGuard } from '../../shared/ui/unsaved';
import { useSession } from '../session/session';
import BuilderCanvas, { IMeasured } from './builder-canvas';
import { BuilderContext, IBuilderContext } from './builder-context';
import BuilderPalette from './builder-palette';
import PropertiesPanel from './properties-panel';
import RunDrawer from './run-drawer';
import RunHistorySheet from './run-history-sheet';
import ScheduleDialog from './schedule-dialog';
import {
  draftFrom,
  publicationOf,
  saveBody,
  saveUnpublishes,
  scheduleShort,
  snapshotOf,
  UNPUBLISH_TEXT,
  UNPUBLISH_TITLE,
  WORKFLOW_NAME_MAX
} from './workflow-forms';
import {
  arrangeByStage,
  canConnectInOrder,
  clearForeignRefs,
  connectInOrder,
  etlTemplate,
  exportFileName,
  exportWorkflow,
  graphReducer,
  IGraph,
  initialGraphState,
  makeNode,
  newId,
  parseImport,
  placeInLayer
} from './workflow-graph';
import type { ICatalog, IIssue, IRisk, IWorkflow, IWorkflowDraft, Layer, StepStatus } from './workflow-types';
import { issuesByNode, NO_INPUT_OR_OUTPUT, VALID, validateGraph } from './workflow-validate';
import {
  duplicateWorkflow,
  getRun,
  getWorkflow,
  lifecycle,
  publishWorkflow,
  runKey,
  saveBlob,
  saveWorkflow,
  startRun,
  useCatalog,
  useConnectionOptions,
  useDatasetOptions,
  useWorkflow,
  validateUnsaved,
  WORKFLOW_LIST_KEY,
  WORKFLOW_STATS_KEY,
  workflowKey
} from './workflows-api';
import { isActiveRun, runEndText } from './workflows-logic';

const MAX_STEPS = 50;
const POLL_MS = 2000;
const LEAVE_TEXT = 'This automation has unsaved changes. Leaving now throws them away.';

const graphOf = (workflow: IWorkflow): IGraph => ({ nodes: workflow.nodes ?? [], edges: workflow.edges ?? [] });

/** Keys typed into a field, a code editor, a list or a dialog belong to it, not to the canvas. */
function typingIn(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return true;
  return Boolean(target.closest('.monaco-editor, [role="combobox"], [role="listbox"], [role="menu"], [role="dialog"]'));
}

// ── The page: loads the workflow and the catalogue ──────────────────────────────────────────────

export default function WorkflowBuilderPage(): ReactElement {
  const params = useParams();
  const id = Number(params.id);
  const workflow = useWorkflow(id);
  const catalog = useCatalog();

  if (!Number.isInteger(id) || id <= 0 || workflow.isError || catalog.isError) {
    const missing = !Number.isInteger(id) || (workflow.error instanceof ApiError && workflow.error.status === 404);
    return (
      <div className="grid flex-1 place-items-center p-6">
        <div className="max-w-md text-center">
          <h1 className="text-xl font-bold text-gray-900">
            {missing ? "This automation doesn't exist" : "The automation couldn't load"}
          </h1>
          <p className="mt-2 text-sm text-gray-600">
            {missing
              ? 'It may have been deleted, or it belongs to another workspace.'
              : (workflow.error ?? catalog.error)?.message}
          </p>
          <Link to="/app/workflows" className="mt-4 inline-block text-sm font-semibold text-blue-700 hover:underline">
            Back to Automations
          </Link>
        </div>
      </div>
    );
  }
  if (!workflow.data || !catalog.data) {
    return (
      <div className="grid flex-1 place-items-center">
        <Spinner className="h-7 w-7 text-blue-600" />
      </div>
    );
  }
  return (
    <ReactFlowProvider>
      <Builder key={id} initial={workflow.data} catalog={catalog.data} />
    </ReactFlowProvider>
  );
}

// ── The builder ─────────────────────────────────────────────────────────────────────────────────

interface IActiveRun {
  id: number;
  number: number;
}

function Builder({ initial, catalog }: { initial: IWorkflow; catalog: ICatalog }): ReactElement {
  const { can } = useSession();
  const canManage = can('workflows.manage');
  const readOnly = !canManage;
  const navigate = useNavigate();
  const client = useQueryClient();
  const [search, setSearch] = useSearchParams();

  // The server's copy (what was last read or saved) and the local edits.
  const [workflow, setWorkflow] = useState(initial);
  const [store, dispatch] = useReducer(graphReducer, graphOf(initial), initialGraphState);
  const graph = useMemo<IGraph>(() => ({ nodes: store.nodes, edges: store.edges }), [store.nodes, store.edges]);
  const [draft, setDraft] = useState<IWorkflowDraft>(() => draftFrom(initial));
  const dirty = useMemo(
    () => snapshotOf(draft, graph) !== snapshotOf(draftFrom(workflow), graphOf(workflow)),
    [draft, graph, workflow]
  );

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<string | null>(null);
  const selected = graph.nodes.find((node) => node.id === selectedId) ?? null;
  const [lastAdded, setLastAdded] = useState<string | null>(null);
  const [measured, setMeasured] = useState<Record<string, IMeasured>>({});
  const [busy, setBusy] = useState<string | null>(null);
  // Runs whose end has had its toast.
  const announced = useRef(new Set<number>());

  // Validate's problems, and the graph they were found on.
  const [checked, setChecked] = useState<{ issues: IIssue[]; graph: IGraph } | null>(null);

  const steps = catalog.steps;
  const stepsByType = useMemo(() => new Map(steps.map((step) => [step.type, step])), [steps]);
  const connections = useConnectionOptions(canManage);
  const datasets = useDatasetOptions(canManage);
  // Upload steps keep only a file id; the server's list of the workflow's files names them after a reload.
  const files = useMemo(() => new Map((workflow.files ?? []).map((file) => [file.id, file])), [workflow.files]);

  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [scheduleStartOn, setScheduleStartOn] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [focusRun, setFocusRun] = useState<number | null>(null);
  const [activeRun, setActiveRun] = useState<IActiveRun | null>(null);
  const [confirmSave, setConfirmSave] = useState<((go: boolean) => void) | null>(null);
  const [approval, setApproval] = useState<IRisk | null>(null);
  const [importing, setImporting] = useState<{ graph: IGraph; file: string } | null>(null);
  const importInput = useRef<HTMLInputElement>(null);

  // ?schedule=1 (Create new automation with Automated Schedule) and ?runs=1 (the list's Run history).
  useEffect(() => {
    if (search.get('schedule') === '1' && canManage) {
      setScheduleStartOn(true);
      setScheduleOpen(true);
    }
    if (search.get('runs') === '1') setHistoryOpen(true);
    if (search.has('schedule') || search.has('runs')) {
      const next = new URLSearchParams(search);
      next.delete('schedule');
      next.delete('runs');
      setSearch(next, { replace: true });
    }
    // Read once, when the builder opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const blocker = useLeaveGuard(dirty);

  const heights = useMemo(
    () => Object.fromEntries(Object.entries(measured).map(([key, size]) => [key, size.height])),
    [measured]
  );

  /** A workflow the server sent back (save, publish, schedule): the page and the cache follow it. */
  const applyServer = useCallback(
    (next: IWorkflow) => {
      setWorkflow(next);
      client.setQueryData(workflowKey(next.id), next);
      void client.invalidateQueries({ queryKey: WORKFLOW_LIST_KEY });
      void client.invalidateQueries({ queryKey: WORKFLOW_STATS_KEY });
    },
    [client]
  );

  // ── Problems from Validate ────────────────────────────────────────────────────────────────────

  const issues = useMemo<IIssue[]>(() => {
    if (!checked) return [];
    if (checked.graph.nodes === graph.nodes && checked.graph.edges === graph.edges) return checked.issues;
    // After an edit, keep only the problems the browser still finds (fixed ones clear at once).
    const still = new Set(validateGraph(graph, steps).issues.map((issue) => issue.message));
    return checked.issues.filter((issue) => still.has(issue.message));
  }, [checked, graph, steps]);
  const issueMap = useMemo(() => issuesByNode(issues), [issues]);

  const showProblems = (found: IIssue[]): void => {
    setChecked({ issues: found, graph });
    toast.error(found[0]?.message ?? NO_INPUT_OR_OUTPUT);
    const first = found.find((issue) => issue.node_id && graph.nodes.some((node) => node.id === issue.node_id));
    if (first?.node_id) {
      setSelectedId(first.node_id);
      setSelectedEdge(null);
    }
  };

  /** The browser's checks, then the server's (SQL, connections, files) on the unsaved graph. */
  const validate = async (quiet = false): Promise<boolean> => {
    const local = validateGraph(graph, steps);
    if (!local.valid) {
      showProblems(local.issues);
      return false;
    }
    setBusy('validate');
    try {
      const server = await validateUnsaved(graph.nodes, graph.edges);
      if (!server.valid) {
        showProblems(server.issues);
        return false;
      }
      setChecked({ issues: [], graph });
      if (!quiet) toast.success(VALID);
      for (const warning of server.warnings) toast.error(warning.message);
      return true;
    } catch (error) {
      toast.error(error);
      return false;
    } finally {
      setBusy(null);
    }
  };

  // ── Save ──────────────────────────────────────────────────────────────────────────────────────

  const graphRef = useRef(graph);
  graphRef.current = graph;
  const draftRef = useRef(draft);
  draftRef.current = draft;

  const reload = (): void => {
    getWorkflow(workflow.id)
      .then((fresh) => {
        applyServer(fresh);
        dispatch({ type: 'load', graph: graphOf(fresh) });
        setDraft(draftFrom(fresh));
        setChecked(null);
      })
      .catch((error: unknown) => toast.error(error));
  };

  const save = async (): Promise<IWorkflow | null> => {
    if (readOnly || busy === 'save') return null;
    if (!draft.name.trim()) {
      toast.error('Give the automation a name.');
      return null;
    }
    const sentGraph = graph;
    const sentDraft = draft;
    if (saveUnpublishes(workflow, draftFrom(workflow), sentDraft, graphOf(workflow), sentGraph)) {
      const go = await new Promise<boolean>((resolve) => setConfirmSave(() => resolve));
      setConfirmSave(null);
      if (!go) return null;
    }
    setBusy('save');
    try {
      const next = await saveWorkflow(workflow.id, saveBody(workflow.version, sentDraft, sentGraph));
      applyServer(next);
      // The server's copy has secrets moved out and unknown keys dropped: take it, unless the canvas moved on.
      if (graphRef.current === sentGraph) dispatch({ type: 'sync', graph: graphOf(next) });
      if (draftRef.current === sentDraft) setDraft(draftFrom(next));
      toast.success('Automation saved');
      return next;
    } catch (error) {
      if (error instanceof ApiError && error.code === 'version_conflict')
        toast.action(error.message, { label: 'Reload', onClick: reload });
      else toast.error(error);
      return null;
    } finally {
      setBusy(null);
    }
  };

  // ── Runs ──────────────────────────────────────────────────────────────────────────────────────

  const run = async (dryRun: boolean): Promise<void> => {
    if (busy) return;
    if (!dryRun) {
      const local = validateGraph(graph, steps);
      if (!local.valid) {
        showProblems(local.issues);
        return;
      }
    }
    if (dirty && canManage && !(await save())) return;
    setBusy(dryRun ? 'dry' : 'run');
    try {
      const started = await startRun(workflow.id, dryRun);
      toast.success(dryRun ? 'Dry run started' : 'Run started');
      announced.current.delete(started.run_id);
      setActiveRun({ id: started.run_id, number: started.number });
      void client.invalidateQueries({ queryKey: ['workflows', workflow.id, 'runs'] });
    } catch (error) {
      if (error instanceof ApiError && error.code === 'validation_error') {
        const found = (error.details.issues as IIssue[] | undefined) ?? [];
        if (found.length) setChecked({ issues: found, graph });
      }
      toast.error(error);
    } finally {
      setBusy(null);
    }
  };

  const runQuery = useQuery({
    queryKey: runKey(workflow.id, activeRun?.id ?? 0),
    queryFn: () => getRun(workflow.id, activeRun!.id, true),
    enabled: activeRun !== null,
    refetchInterval: (query) => (query.state.data && !isActiveRun(query.state.data.status) ? false : POLL_MS)
  });
  const runDetail = activeRun && runQuery.data?.id === activeRun.id ? runQuery.data : undefined;
  const runActive = activeRun !== null && (!runDetail || isActiveRun(runDetail.status));

  const outputTypes = useMemo(() => steps.filter((step) => step.layer === 'output').map((step) => step.type), [steps]);

  const openHistory = useCallback((runId: number | null) => {
    setFocusRun(runId);
    setHistoryOpen(true);
  }, []);

  // The toast when the open run ends (3.28).
  useEffect(() => {
    if (!runDetail || isActiveRun(runDetail.status) || announced.current.has(runDetail.id)) return;
    announced.current.add(runDetail.id);
    const end = runEndText(runDetail, outputTypes);
    if (end.ok) toast.success(end.text);
    else toast.action(end.text, { label: 'View', onClick: () => openHistory(runDetail.id) });
    void client.invalidateQueries({ queryKey: ['workflows', workflow.id, 'runs'] });
    void client.invalidateQueries({ queryKey: WORKFLOW_LIST_KEY });
  }, [runDetail, outputTypes, client, workflow.id, openHistory]);

  const runSteps = useMemo(
    () => new Map<string, StepStatus>((runDetail?.steps ?? []).map((step) => [step.node_id, step.status])),
    [runDetail]
  );

  // ── Graph edits ───────────────────────────────────────────────────────────────────────────────

  const selectNode = useCallback((nodeId: string | null) => {
    setSelectedId(nodeId);
    if (nodeId) setSelectedEdge(null);
  }, []);
  const selectEdge = useCallback((edgeId: string | null) => {
    setSelectedEdge(edgeId);
    if (edgeId) setSelectedId(null);
  }, []);
  const removeNode = useCallback((nodeId: string) => {
    dispatch({ type: 'remove_node', id: nodeId });
    setSelectedId((current) => (current === nodeId ? null : current));
  }, []);
  const onMeasured = useCallback((nodeId: string, size: IMeasured) => {
    setMeasured((current) => {
      const known = current[nodeId];
      if (known && known.width === size.width && known.height === size.height) return current;
      return { ...current, [nodeId]: size };
    });
  }, []);

  const addStep = (type: string, position?: { x: number; y: number }): void => {
    const step = stepsByType.get(type);
    if (readOnly || !step) return;
    if (graph.nodes.length >= MAX_STEPS) {
      toast.error(`An automation can have up to ${MAX_STEPS} steps.`);
      return;
    }
    const id = newId(
      'n',
      graph.nodes.map((node) => node.id)
    );
    const node = makeNode(step, id, position ?? placeInLayer(graph, step.layer, heights));
    dispatch({ type: 'add_node', node });
    setSelectedId(id);
    setSelectedEdge(null);
    setLastAdded(type);
  };
  const addOfLayer = (layer: Layer, type: string): void => {
    const step = stepsByType.get(type) ?? steps.find((item) => item.layer === layer);
    if (step) addStep(step.type);
  };

  const connectAll = (): void => {
    if (!canConnectInOrder(graph)) {
      toast.error(NO_INPUT_OR_OUTPUT);
      return;
    }
    dispatch({ type: 'replace', graph: { nodes: graph.nodes, edges: connectInOrder(graph) } });
    setSelectedEdge(null);
  };
  const arrange = (): void => {
    dispatch({ type: 'replace', graph: { nodes: arrangeByStage(graph, heights), edges: graph.edges } });
  };
  const applyTemplate = (): void => {
    dispatch({ type: 'replace', graph: etlTemplate(steps) });
    setSelectedId(null);
    setSelectedEdge(null);
  };

  const secretKeysOf = (type: string): string[] =>
    stepsByType
      .get(type)
      ?.fields.filter((field) => field.kind === 'secret')
      .map((field) => field.key) ?? [];

  const exportJson = (): void => {
    const settings = saveBody(workflow.version, draft, graph).settings as Record<string, unknown>;
    const data = exportWorkflow(
      draft.name,
      draft.description,
      {
        ...settings,
        max_retries: draft.max_retries,
        retry_interval_seconds: draft.retry_interval_seconds,
        timezone: workflow.timezone
      },
      graph,
      secretKeysOf
    );
    saveBlob(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), exportFileName(draft.name));
  };

  const readImport = (file: File): void => {
    file
      .text()
      .then((text) => {
        const parsed = parseImport(text, steps);
        const connectionIds = new Set((connections.data ?? []).map((item) => item.id));
        const datasetIds = new Set((datasets.data ?? []).map((item) => item.id));
        const nodes = clearForeignRefs(parsed.graph.nodes, connectionIds, datasetIds).slice(0, MAX_STEPS);
        const kept = new Set(nodes.map((node) => node.id));
        const next = {
          nodes,
          edges: parsed.graph.edges.filter((edge) => kept.has(edge.source) && kept.has(edge.target))
        };
        if (graph.nodes.length === 0) applyImport(next);
        else setImporting({ graph: next, file: file.name });
      })
      .catch((error: unknown) => toast.error(error));
  };
  const applyImport = (next: IGraph): void => {
    dispatch({ type: 'replace', graph: next });
    setSelectedId(null);
    setSelectedEdge(null);
    setImporting(null);
    toast.success('Automation imported. Save to keep it.');
  };

  const duplicate = (): void => {
    duplicateWorkflow(workflow.id)
      .then((copy) => {
        void client.invalidateQueries({ queryKey: WORKFLOW_LIST_KEY });
        toast.action(`Duplicated as ${copy.name}`, {
          label: 'Open',
          onClick: () => navigate(`/app/workflows/${copy.id}`)
        });
      })
      .catch((error: unknown) => toast.error(error));
  };

  // ── Publication ───────────────────────────────────────────────────────────────────────────────

  const publish = async (approve = false): Promise<void> => {
    if (dirty && !(await save())) return;
    const local = validateGraph(graph, steps);
    if (!local.valid) {
      showProblems(local.issues);
      return;
    }
    setBusy('publish');
    try {
      const next = await publishWorkflow(workflow.id, approve);
      applyServer(next);
      setApproval(null);
      toast.success('Automation published');
    } catch (error) {
      if (error instanceof ApiError && error.code === 'approval_required') {
        setApproval((error.details.risk as IRisk | undefined) ?? { items: [], required: true, approved: false });
      } else if (error instanceof ApiError && error.code === 'validation_error') {
        const found = (error.details.issues as IIssue[] | undefined) ?? [];
        if (found.length) showProblems(found);
        else toast.error(error);
      } else toast.error(error);
    } finally {
      setBusy(null);
    }
  };

  const changeState = (action: 'unpublish' | 'pause' | 'resume'): void => {
    setBusy(action);
    lifecycle(workflow.id, action)
      .then((next) => {
        applyServer(next);
        toast.success(
          action === 'pause'
            ? 'Automation paused'
            : action === 'resume'
              ? 'Automation resumed'
              : 'Automation unpublished'
        );
      })
      .catch((error: unknown) => toast.error(error))
      .finally(() => setBusy(null));
  };

  // ── Keys ──────────────────────────────────────────────────────────────────────────────────────

  const saveRef = useRef(save);
  saveRef.current = save;
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      const mod = event.ctrlKey || event.metaKey;
      const typing = typingIn(event.target);
      const inDialog = event.target instanceof HTMLElement && Boolean(event.target.closest('[role="dialog"]'));
      if (mod && event.key.toLowerCase() === 's') {
        if (inDialog) return;
        event.preventDefault();
        void saveRef.current();
        return;
      }
      if (typing || readOnly) return;
      if (mod && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        dispatch({ type: event.shiftKey ? 'redo' : 'undo' });
        return;
      }
      if (mod && event.key.toLowerCase() === 'y') {
        event.preventDefault();
        dispatch({ type: 'redo' });
        return;
      }
      if (event.key === 'Delete' || event.key === 'Backspace') {
        if (selectedId) {
          event.preventDefault();
          removeNode(selectedId);
        } else if (selectedEdge) {
          event.preventDefault();
          dispatch({ type: 'remove_edge', id: selectedEdge });
          setSelectedEdge(null);
        }
        return;
      }
      if (event.key === 'Escape') {
        setSelectedId(null);
        setSelectedEdge(null);
        return;
      }
      const moves: Record<string, [number, number]> = {
        ArrowUp: [0, -10],
        ArrowDown: [0, 10],
        ArrowLeft: [-10, 0],
        ArrowRight: [10, 0]
      };
      if (selectedId && moves[event.key]) {
        event.preventDefault();
        const [dx, dy] = moves[event.key];
        dispatch({ type: 'nudge', id: selectedId, dx, dy });
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [readOnly, selectedId, selectedEdge, removeNode]);

  // ── What the parts share ──────────────────────────────────────────────────────────────────────

  const context = useMemo<IBuilderContext>(
    () => ({
      workflowId: workflow.id,
      steps: stepsByType,
      meta: catalog.meta,
      graph,
      dispatch,
      readOnly,
      issues: issueMap,
      runSteps,
      connections: connections.data,
      datasets: datasets.data,
      files,
      selectNode,
      removeNode
    }),
    [
      workflow.id,
      stepsByType,
      catalog.meta,
      graph,
      readOnly,
      issueMap,
      runSteps,
      connections.data,
      datasets.data,
      files,
      selectNode,
      removeNode
    ]
  );

  const publication = publicationOf(workflow);

  return (
    <BuilderContext.Provider value={context}>
      <div className="flex min-h-0 flex-1 flex-col bg-white">
        <header className="flex flex-none flex-wrap items-center gap-x-4 gap-y-2 border-b border-gray-200 px-5 py-3">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-blue-600 text-white">
              <Workflow className="h-5 w-5" aria-hidden />
            </span>
            <div className="min-w-0">
              <nav
                aria-label="Breadcrumb"
                className="flex items-center gap-1 text-xs font-bold tracking-wide text-gray-700 uppercase"
              >
                <Link to="/app/workflows" className="hover:text-blue-700 hover:underline">
                  Automations
                </Link>
                <ChevronRight className="h-3 w-3" aria-hidden />
                <span aria-current="page">Builder</span>
              </nav>
              <NameEditor
                name={draft.name}
                readOnly={readOnly}
                onChange={(name) => setDraft((current) => ({ ...current, name }))}
              />
            </div>
            <div className="ml-2 flex flex-none items-center gap-2">
              <span className="rounded-md bg-gray-100 px-2 py-0.5 text-xs font-bold tracking-wide text-gray-800">
                {publication.pill}
              </span>
              {dirty && <span className="text-[0.8125rem] text-gray-600">Unsaved changes</span>}
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button variant="outline" onClick={() => openHistory(null)}>
              <History className="h-4 w-4" aria-hidden />
              Runs
            </Button>
            {!readOnly && (
              <>
                <Button
                  variant="outline"
                  aria-label={`Schedule: ${scheduleShort(workflow.schedule_cron)}`}
                  onClick={() => {
                    setScheduleStartOn(false);
                    setScheduleOpen(true);
                  }}
                >
                  <Calendar className="h-4 w-4" aria-hidden />
                  {scheduleShort(workflow.schedule_cron)}
                </Button>
                <MoreMenu
                  empty={graph.nodes.length === 0}
                  onConnect={connectAll}
                  onArrange={arrange}
                  onExport={exportJson}
                  onImport={() => importInput.current?.click()}
                  onDuplicate={duplicate}
                />
                <Button variant="outline" loading={busy === 'validate'} onClick={() => void validate()}>
                  Validate
                </Button>
                <Button variant="outline" loading={busy === 'save'} onClick={() => void save()}>
                  <Save className="h-4 w-4" aria-hidden />
                  Save
                </Button>
              </>
            )}
            <Button
              variant="outline"
              loading={busy === 'dry'}
              disabled={busy !== null && busy !== 'dry'}
              onClick={() => void run(true)}
            >
              Dry run
            </Button>
            {!readOnly && (
              <Button
                loading={busy === 'run'}
                disabled={busy !== null && busy !== 'run'}
                onClick={() => void run(false)}
              >
                <Play className="h-4 w-4" aria-hidden />
                Run
              </Button>
            )}
          </div>
        </header>

        {/* From md up: palette | canvas | properties side by side. A phone has no room for three columns, so
            they stack in one scroll: the canvas first, then the properties, then the palette (order-last). */}
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto md:flex-row md:overflow-visible">
          {!readOnly && <BuilderPalette steps={steps} lastAdded={lastAdded} onAdd={(type) => addStep(type)} />}
          <div className="relative h-[26rem] flex-none md:h-auto md:min-w-0 md:flex-1">
            <BuilderCanvas
              selectedNode={selectedId}
              selectedEdge={selectedEdge}
              onSelectNode={selectNode}
              onSelectEdge={selectEdge}
              measured={measured}
              onMeasured={onMeasured}
              runActive={runActive}
              onAddStep={addStep}
              onTemplate={applyTemplate}
            />
            {activeRun && (
              <RunDrawer
                number={activeRun.number}
                detail={runDetail}
                error={runQuery.isError ? runQuery.error.message : null}
                onClose={() => setActiveRun(null)}
                onOpenHistory={() => openHistory(activeRun.id)}
              />
            )}
          </div>
          <PropertiesPanel
            workflow={workflow}
            draft={draft}
            onDraft={(patch) => setDraft((current) => ({ ...current, ...patch }))}
            selected={selected}
            fieldIssues={issues}
            busy={busy}
            onPublish={() => void publish()}
            onLifecycle={changeState}
            onValidate={() => void validate()}
            onAddInput={() => addOfLayer('input', 'dataset')}
            onAddOutput={() => addOfLayer('output', 'email')}
            onAutoConnect={connectAll}
            onScheduleSaved={applyServer}
            onClearSelection={() => {
              setSelectedId(null);
              setSelectedEdge(null);
            }}
          />
        </div>
      </div>

      <input
        ref={importInput}
        type="file"
        accept=".json,application/json"
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) readImport(file);
          event.target.value = '';
        }}
      />

      <ScheduleDialog
        open={scheduleOpen}
        onClose={() => setScheduleOpen(false)}
        workflow={workflow}
        startOn={scheduleStartOn}
        onSaved={applyServer}
        readOnly={readOnly}
      />
      <RunHistorySheet
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        workflowId={workflow.id}
        focusRun={focusRun}
        canManage={canManage}
      />

      <ConfirmDialog
        open={blocker.state === 'blocked'}
        title="Leave without saving?"
        text={LEAVE_TEXT}
        cancel="Keep editing"
        confirm="Leave without saving"
        onCancel={() => blocker.reset?.()}
        onConfirm={() => blocker.proceed?.()}
      />
      <ConfirmDialog
        open={confirmSave !== null}
        title={UNPUBLISH_TITLE}
        text={UNPUBLISH_TEXT}
        cancel="Cancel"
        confirm="Save as draft"
        onCancel={() => confirmSave?.(false)}
        onConfirm={() => confirmSave?.(true)}
      />
      <ConfirmDialog
        open={importing !== null}
        title="Replace the canvas?"
        text={`The steps and links in ${importing?.file ?? 'this file'} replace the ones on the canvas. Undo brings them back.`}
        cancel="Cancel"
        confirm="Replace canvas"
        onCancel={() => setImporting(null)}
        onConfirm={() => importing && applyImport(importing.graph)}
      />
      <ConfirmDialog
        open={approval !== null}
        title="Approve this automation?"
        text="Ask AI or an AI client made or changed this automation, and it sends or writes data. Review its outputs and approve it to publish."
        cancel="Cancel"
        confirm="Approve and publish"
        busy={busy === 'publish'}
        onCancel={() => setApproval(null)}
        onConfirm={() => void publish(true)}
      >
        {approval && approval.items.length > 0 && (
          <ul className="list-disc space-y-1 px-6 pt-3 pl-11 text-sm text-gray-800">
            {approval.items.map((item) => (
              <li key={item.node_id}>
                {item.name} {item.action === 'sends' ? 'sends messages' : 'writes to a database'}
              </li>
            ))}
          </ul>
        )}
      </ConfirmDialog>
    </BuilderContext.Provider>
  );
}

// ── The header's pieces ─────────────────────────────────────────────────────────────────────────

/** The name under the breadcrumb: click to rename (Enter keeps, Esc puts it back). */
function NameEditor({
  name,
  readOnly,
  onChange
}: {
  name: string;
  readOnly: boolean;
  onChange: (name: string) => void;
}): ReactElement {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(name);
  const finish = (keep: boolean): void => {
    setEditing(false);
    if (keep && text.trim()) onChange(text.trim());
  };
  if (editing) {
    return (
      <input
        autoFocus
        aria-label="Automation name"
        value={text}
        maxLength={WORKFLOW_NAME_MAX}
        onChange={(event) => setText(event.target.value)}
        onBlur={() => finish(true)}
        onKeyDown={(event) => {
          if (event.key === 'Enter') finish(true);
          if (event.key === 'Escape') finish(false);
        }}
        className="mt-0.5 h-8 w-[min(28rem,40vw)] px-2 text-lg font-bold"
      />
    );
  }
  return (
    <h1 className="min-w-0">
      {readOnly ? (
        <span className="block truncate text-[1.375rem] leading-tight font-bold text-gray-900">{name}</span>
      ) : (
        <button
          type="button"
          title="Rename"
          onClick={() => {
            setText(name);
            setEditing(true);
          }}
          className="block max-w-full truncate rounded text-left text-[1.375rem] leading-tight font-bold text-gray-900 hover:bg-gray-50"
        >
          {name}
        </button>
      )}
    </h1>
  );
}

const MENU_ITEM =
  'flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-2 text-sm text-gray-800 outline-none select-none data-[disabled]:cursor-default data-[disabled]:text-gray-400 data-[highlighted]:bg-gray-100';

function MoreItem({
  icon,
  children,
  onSelect,
  disabled
}: {
  icon: ReactNode;
  children: ReactNode;
  onSelect: () => void;
  disabled?: boolean;
}): ReactElement {
  return (
    <MenuPrimitive.Item className={MENU_ITEM} onSelect={onSelect} disabled={disabled}>
      {icon}
      {children}
    </MenuPrimitive.Item>
  );
}

/** "..." (3.18): Connect in order, Arrange by stage, Export as JSON, Import from JSON and Duplicate workflow. */
function MoreMenu({
  empty,
  onConnect,
  onArrange,
  onExport,
  onImport,
  onDuplicate
}: {
  empty: boolean;
  onConnect: () => void;
  onArrange: () => void;
  onExport: () => void;
  onImport: () => void;
  onDuplicate: () => void;
}): ReactElement {
  const icon = 'h-4 w-4 text-gray-600';
  return (
    <Menu>
      <MenuTrigger asChild>
        <Button variant="outline" aria-label="More" className="!px-3">
          <Ellipsis className="h-4 w-4" aria-hidden />
        </Button>
      </MenuTrigger>
      <MenuContent>
        <MoreItem icon={<ArrowLeftRight className={icon} aria-hidden />} onSelect={onConnect}>
          Connect in order
        </MoreItem>
        <MoreItem icon={<LayoutGrid className={icon} aria-hidden />} onSelect={onArrange} disabled={empty}>
          Arrange by stage
        </MoreItem>
        <MoreItem icon={<Download className={icon} aria-hidden />} onSelect={onExport}>
          Export as JSON
        </MoreItem>
        <MoreItem icon={<Upload className={icon} aria-hidden />} onSelect={onImport}>
          Import from JSON
        </MoreItem>
        <MoreItem icon={<Copy className={icon} aria-hidden />} onSelect={onDuplicate}>
          Duplicate automation
        </MoreItem>
      </MenuContent>
    </Menu>
  );
}

function ConfirmDialog({
  open,
  title,
  text,
  cancel,
  confirm,
  onCancel,
  onConfirm,
  busy = false,
  children
}: {
  open: boolean;
  title: string;
  text: string;
  cancel: string;
  confirm: string;
  onCancel: () => void;
  onConfirm: () => void;
  busy?: boolean;
  /** Shown under the text (the approval's list of outputs). */
  children?: ReactNode;
}): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onCancel()}>
      {open && (
        <DialogContent title={title} description={text} width="max-w-[32rem]" showClose={false}>
          {children}
          <div className="flex flex-none justify-end gap-2 px-6 pt-5 pb-6">
            <DialogClose asChild>
              <Button variant="outline" disabled={busy}>
                {cancel}
              </Button>
            </DialogClose>
            <Button onClick={onConfirm} loading={busy}>
              {confirm}
            </Button>
          </div>
        </DialogContent>
      )}
    </Dialog>
  );
}
