/**
 * What each script tab's run is doing (plan 11, 4.1, 3.10 to 3.14): the run in flight, the last finished run's
 * logs and outputs, the table pages read so far, and the selected result tab and output.
 *
 * It lives outside React on purpose (as the SQL editor's run store): leaving the Python editor and coming back still shows the
 * results, and a run keeps being polled while the person is on another tab or page. Only the last job id per tab
 * is stored (in the tabs' localStorage); a reload reads that job's results again (restoreRun).
 *
 * A re-run keeps the previous results on screen until the new one finishes, so the page never goes blank.
 */
import { useSyncExternalStore } from 'react';
import { toast } from '../../shared/ui/toast';
import {
  cancelJob,
  DATA_PAGE,
  FINISHED,
  getArtifactData,
  getJob,
  getLogs,
  IArtifact,
  IJob,
  IJobError,
  ILogItem,
  IRunRequest,
  isNotFound,
  listArtifacts,
  submitRun
} from './pythonlab-api';
import {
  failedText,
  finishedText,
  IColumnInfo,
  ILogLine,
  logLines,
  LIVE_LOG_AFTER_MS,
  pollDelay,
  queuedText
} from './pythonlab-logic';

export type ResultTab = 'results' | 'log';

/** A run that has been sent and hasn't finished. */
export interface IActiveRun {
  /** Null until POST /run answers. */
  jobId: string | null;
  /** When the run was started, for the elapsed seconds (client clock). */
  startedAt: number;
  stopping: boolean;
  /** Lines read while it runs (after 2 s), shown in the Execution log. */
  liveLogs: ILogItem[];
}

/** A finished run. */
export interface IRunResult {
  jobId: string;
  status: 'succeeded' | 'failed' | 'cancelled';
  durationMs: number | null;
  error: IJobError | null;
  errorMessage: string | null;
  artifactCount: number;
  logs: ILogItem[];
  truncated: boolean;
  artifacts: IArtifact[];
}

/** A table output's rows read so far. */
export interface ITableState {
  columns: IColumnInfo[];
  rows: unknown[][];
  rowCount: number;
  hasMore: boolean;
  loading: boolean;
  error: string | null;
}

export interface ITabRuntime {
  active: IActiveRun | null;
  result: IRunResult | null;
  resultTab: ResultTab;
  /** The selected output (artifact id); the first one after a run. */
  outputId: string | null;
  tables: Record<string, ITableState>;
  /** A reload is reading the last job back. */
  restoring: boolean;
}

const EMPTY: ITabRuntime = {
  active: null,
  result: null,
  resultTab: 'results',
  outputId: null,
  tables: {},
  restoring: false
};

// ── The store ───────────────────────────────────────────────────────────────────────────────────

const runtimes = new Map<string, ITabRuntime>();
const listeners = new Set<() => void>();
/** The run each tab is waiting for; a poll of a replaced run that finishes late is dropped. */
const currentRun = new Map<string, symbol>();
/** Stop pressed before the server answered with a job id. */
const stopWanted = new Set<string>();

function emit(): void {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function runtimeOf(tabId: string): ITabRuntime {
  return runtimes.get(tabId) ?? EMPTY;
}

function patch(tabId: string, change: Partial<ITabRuntime>): void {
  runtimes.set(tabId, { ...runtimeOf(tabId), ...change });
  emit();
}

function patchActive(tabId: string, change: Partial<IActiveRun>): void {
  const { active } = runtimeOf(tabId);
  if (active) patch(tabId, { active: { ...active, ...change } });
}

function patchTable(tabId: string, artifactId: string, change: Partial<ITableState>): void {
  const { tables } = runtimeOf(tabId);
  const table = tables[artifactId] ?? {
    columns: [],
    rows: [],
    rowCount: 0,
    hasMore: false,
    loading: false,
    error: null
  };
  patch(tabId, { tables: { ...tables, [artifactId]: { ...table, ...change } } });
}

export function useRuntime(tabId: string): ITabRuntime {
  return useSyncExternalStore(subscribe, () => runtimeOf(tabId));
}

/** Every tab's runtime, for the toolbar's running spinners. */
export function useRunningTabs(tabIds: string[]): ReadonlySet<string> {
  const key = useSyncExternalStore(subscribe, () => tabIds.filter((id) => runtimeOf(id).active !== null).join('|'));
  return new Set(key ? key.split('|') : []);
}

export function setResultTab(tabId: string, resultTab: ResultTab): void {
  patch(tabId, { resultTab });
}

/** A closed tab forgets its results; a run it was still waiting for is stopped. */
export function forgetTab(tabId: string): void {
  const { active } = runtimeOf(tabId);
  if (active?.jobId) void cancelJob(active.jobId).catch(() => undefined);
  currentRun.delete(tabId);
  stopWanted.delete(tabId);
  runtimes.delete(tabId);
  emit();
}

// ── Reading a runtime ───────────────────────────────────────────────────────────────────────────

/** The selected output, and whether it's a table that can be saved (3.17). */
export function selectedOutput(runtime: ITabRuntime): IArtifact | null {
  const { result, outputId } = runtime;
  if (!result || result.status !== 'succeeded') return null;
  return result.artifacts.find((item) => item.id === outputId) ?? result.artifacts[0] ?? null;
}

/**
 * "Results ({n})": the shown table's row count; 0 before a run, while running, after an error. Null when a
 * finished run is showing a chart, an image or text: a count of 0 there read as "nothing came back".
 */
export function resultsCount(runtime: ITabRuntime): number | null {
  if (runtime.active) return 0;
  const output = selectedOutput(runtime);
  if (!output) return 0;
  if (output.kind !== 'dataframe') return null;
  return output.row_count ?? runtime.tables[output.id]?.rowCount ?? 0;
}

/** The Results tab's label: "Results (54)", or just "Results" while a chart or other non-table output shows. */
export function resultsLabel(runtime: ITabRuntime): string {
  const count = resultsCount(runtime);
  return count === null ? 'Results' : `Results (${count})`;
}

/** The console's lines for the finished run (or the lines read so far while one runs). */
export function consoleLines(runtime: ITabRuntime, maxLogBytes: number): ILogLine[] {
  if (runtime.active) return logLines(runtime.active.liveLogs);
  const { result } = runtime;
  if (!result) return [];
  return logLines(result.logs, {
    truncated: result.truncated,
    maxLogBytes,
    errorMessage:
      result.status === 'failed' ? (result.errorMessage ?? result.error?.message ?? 'The run failed.') : null
  });
}

// ── Outputs ─────────────────────────────────────────────────────────────────────────────────────

const message = (error: unknown): string => (error instanceof Error ? error.message : String(error));

/** Read a table output's next page (the first 500 rows, then 500 more while has_more). */
export async function loadTable(tabId: string, artifactId: string): Promise<void> {
  const table = runtimeOf(tabId).tables[artifactId];
  if (table?.loading || (table && !table.hasMore && table.rows.length > 0)) return;
  const offset = table?.rows.length ?? 0;
  patchTable(tabId, artifactId, { loading: true, error: null });
  try {
    const page = await getArtifactData(artifactId, offset, DATA_PAGE);
    const current = runtimeOf(tabId).tables[artifactId];
    if (!current) return;
    patchTable(tabId, artifactId, {
      columns: page.columns,
      rows: offset === 0 ? page.rows : [...current.rows, ...page.rows],
      rowCount: page.row_count,
      hasMore: page.has_more,
      loading: false
    });
  } catch (error) {
    if (runtimeOf(tabId).tables[artifactId]) patchTable(tabId, artifactId, { loading: false, error: message(error) });
  }
}

/** Show another output; a table's first page is read when it is first shown. */
export function selectOutput(tabId: string, artifactId: string): void {
  patch(tabId, { outputId: artifactId });
  const artifact = runtimeOf(tabId).result?.artifacts.find((item) => item.id === artifactId);
  if (artifact?.kind === 'dataframe' && !runtimeOf(tabId).tables[artifactId]) void loadTable(tabId, artifactId);
}

// ── Finishing a run ─────────────────────────────────────────────────────────────────────────────

/** The job is over: its logs, outputs and first table, in that order (4.1 step 4). */
async function finish(tabId: string, job: IJob, token: symbol | null, announce: boolean): Promise<void> {
  const [logs, artifacts] = await Promise.all([
    getLogs(job.id).catch(() => ({ items: [] as ILogItem[], next_after: 0, finished: true, truncated: false })),
    job.artifact_count > 0 || job.status === 'succeeded' ? listArtifacts(job.id).catch(() => []) : Promise.resolve([])
  ]);
  if (token !== null && currentRun.get(tabId) !== token) return;

  const status = job.status as IRunResult['status'];
  const result: IRunResult = {
    jobId: job.id,
    status,
    durationMs: job.duration_ms,
    error: job.error,
    errorMessage: job.error_message,
    artifactCount: job.artifact_count,
    logs: logs.items,
    truncated: logs.truncated,
    artifacts
  };
  const first = artifacts[0] ?? null;
  const firstTable =
    first?.kind === 'dataframe' ? first : (artifacts.find((item) => item.kind === 'dataframe') ?? null);
  patch(tabId, {
    active: null,
    restoring: false,
    result,
    tables: {},
    outputId: first?.id ?? null,
    // After a success the Results tab, after a failure the Execution log, where the error is.
    resultTab: status === 'failed' ? 'log' : 'results'
  });
  if (firstTable) await loadTable(tabId, firstTable.id);

  if (!announce) return;
  if (status === 'succeeded') toast.success(finishedText(job.artifact_count));
  else if (status === 'failed') toast.error(failedText(job.error?.type));
  else toast.success('Run stopped');
}

const sleep = (ms: number): Promise<void> => new Promise((resolve) => window.setTimeout(resolve, ms));

interface IPollOptions {
  token: symbol;
  startedAt: number;
  announce: boolean;
  maxConcurrent: number;
}

/** Poll the job (500 ms for 5 s, then 1 s), reading log lines once it has run 2 s, until it is over. */
async function follow(tabId: string, jobId: string, options: IPollOptions): Promise<void> {
  const still = (): boolean => currentRun.get(tabId) === options.token;
  let after = 0;
  let queuedToast = false;
  let failures = 0;
  for (;;) {
    await sleep(pollDelay(Date.now() - options.startedAt));
    if (!still()) return;
    let job: IJob;
    try {
      job = await getJob(jobId);
      failures = 0;
    } catch (error) {
      // A blip is retried; a job that's gone (or a server that keeps failing) ends the wait.
      failures += 1;
      if (isNotFound(error) || failures >= 5) {
        if (still()) patch(tabId, { active: null, restoring: false });
        toast.error(error);
        return;
      }
      continue;
    }
    if (!still()) return;
    if (FINISHED.has(job.status)) {
      await finish(tabId, job, options.token, options.announce);
      return;
    }
    const elapsed = Date.now() - options.startedAt;
    if (job.status === 'queued' && elapsed >= LIVE_LOG_AFTER_MS && !queuedToast && options.announce) {
      queuedToast = true;
      toast.success(queuedText(options.maxConcurrent));
    }
    if (job.status === 'running' && elapsed >= LIVE_LOG_AFTER_MS) {
      try {
        const logs = await getLogs(jobId, after);
        if (!still()) return;
        if (logs.items.length > 0) {
          after = logs.next_after;
          const { active } = runtimeOf(tabId);
          patchActive(tabId, { liveLogs: [...(active?.liveLogs ?? []), ...logs.items] });
        }
      } catch {
        // the live log is a nicety; the full log is read at the end
      }
    }
  }
}

// ── Run, Stop, restore ──────────────────────────────────────────────────────────────────────────

export interface IStartOptions {
  /** The job id, as soon as the server gives it (kept as the tab's last job). */
  onJob: (jobId: string) => void;
  /** max_concurrent_jobs, for the "runs are already going" toast. */
  maxConcurrent: number;
}

/** Send a run and follow it. The previous results stay until it finishes. */
export async function startRun(tabId: string, request: IRunRequest, options: IStartOptions): Promise<void> {
  const token = Symbol('run');
  currentRun.set(tabId, token);
  stopWanted.delete(tabId);
  const startedAt = Date.now();
  patch(tabId, { active: { jobId: null, startedAt, stopping: false, liveLogs: [] }, restoring: false });

  let jobId: string;
  try {
    jobId = (await submitRun(request)).job_id;
  } catch (error) {
    if (currentRun.get(tabId) === token) patch(tabId, { active: null });
    toast.error(error);
    return;
  }
  if (currentRun.get(tabId) !== token) return;
  options.onJob(jobId);
  patchActive(tabId, { jobId });
  if (stopWanted.delete(tabId)) void stopRun(tabId);
  await follow(tabId, jobId, { token, startedAt, announce: true, maxConcurrent: options.maxConcurrent });
}

/** Stop: POST /jobs/{id}/cancel; the job then ends `cancelled` and the poll picks that up. */
export async function stopRun(tabId: string): Promise<void> {
  const { active } = runtimeOf(tabId);
  if (!active || active.stopping) return;
  if (!active.jobId) {
    stopWanted.add(tabId);
    patchActive(tabId, { stopping: true });
    return;
  }
  patchActive(tabId, { stopping: true });
  try {
    await cancelJob(active.jobId);
  } catch (error) {
    patchActive(tabId, { stopping: false });
    toast.error(error);
  }
}

/** After a reload: read the tab's last job back (its results, or keep following it if it still runs). */
export async function restoreRun(tabId: string, jobId: string, onGone: () => void): Promise<void> {
  const runtime = runtimeOf(tabId);
  if (runtime.result || runtime.active || runtime.restoring) return;
  const token = Symbol('restore');
  currentRun.set(tabId, token);
  patch(tabId, { restoring: true });
  let job: IJob;
  try {
    job = await getJob(jobId);
  } catch {
    // Gone (deleted, expired, another workspace) or unreachable: start clean.
    if (currentRun.get(tabId) === token) patch(tabId, { restoring: false });
    onGone();
    return;
  }
  if (currentRun.get(tabId) !== token) return;
  if (FINISHED.has(job.status)) {
    await finish(tabId, job, token, false);
    return;
  }
  const startedAt = Date.parse(job.started_at ?? job.created_at) || Date.now();
  patch(tabId, { restoring: false, active: { jobId, startedAt, stopping: false, liveLogs: [] } });
  await follow(tabId, jobId, { token, startedAt, announce: true, maxConcurrent: 0 });
}

/** For tests: forget every tab. */
export function resetRuns(): void {
  runtimes.clear();
  currentRun.clear();
  stopWanted.clear();
  emit();
}
