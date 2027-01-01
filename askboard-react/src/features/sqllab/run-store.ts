/**
 * What each query tab is doing right now (plan 02, 4.2 and 4.10): its run, its plan, the selected
 * result tab and a running Download all.
 *
 * It lives outside React on purpose. Results, plans and logs are kept for the browser session, not
 * stored, so leaving the SQL editor for another page and coming back still shows them, and a query that is
 * still running keeps being polled while the person is elsewhere.
 */
import { useSyncExternalStore } from 'react';
import { ApiError } from '../../shared/api/client';
import { toast } from '../../shared/ui/toast';
import {
  cancelJob,
  downloadUrl,
  explainSql,
  getJob,
  getResults,
  IRunRequest,
  Job,
  submitExport,
  submitRun
} from './sqllab-api';
import { IDLE_RUN, IRunState, pollDelay, REFUSAL_CODES } from './sqllab-logic';

export type ResultTab = 'results' | 'log' | 'stats' | 'plan' | 'history';

export interface IPlanState {
  status: 'idle' | 'loading' | 'ready' | 'error';
  plan: string;
  error: string | null;
}

export interface ITabRuntime {
  run: IRunState;
  plan: IPlanState;
  resultTab: ResultTab;
  exporting: boolean;
}

const IDLE_PLAN: IPlanState = { status: 'idle', plan: '', error: null };
const EMPTY: ITabRuntime = { run: IDLE_RUN, plan: IDLE_PLAN, resultTab: 'results', exporting: false };

// ── The store ───────────────────────────────────────────────────────────────────────────────────

const runtimes = new Map<string, ITabRuntime>();
const listeners = new Set<() => void>();
/** The run each tab is waiting for; an older poll that finishes late is ignored. */
const currentRun = new Map<string, symbol>();
/** Stop pressed before the server had answered the run with a job id. */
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

function patchRun(tabId: string, change: Partial<IRunState>): void {
  patch(tabId, { run: { ...runtimeOf(tabId).run, ...change } });
}

export function useRuntime(tabId: string): ITabRuntime {
  return useSyncExternalStore(subscribe, () => runtimeOf(tabId));
}

export function setResultTab(tabId: string, resultTab: ResultTab): void {
  patch(tabId, { resultTab });
}

/** Jobs still running, for the cancel-on-close rule (4.2 step 8). */
export function runningJobs(tabIds: string[]): { tabId: string; jobId: string; connectionId: number | null }[] {
  return tabIds.flatMap((tabId) => {
    const { run } = runtimeOf(tabId);
    return run.status === 'running' && run.jobId ? [{ tabId, jobId: run.jobId, connectionId: run.connectionId }] : [];
  });
}

/** A closed tab forgets its results; a query it was still running is stopped. */
export function forgetTab(tabId: string): void {
  const { run } = runtimeOf(tabId);
  if (run.status === 'running' && run.jobId) void cancelJob(run.jobId).catch(() => undefined);
  currentRun.delete(tabId);
  runtimes.delete(tabId);
  emit();
}

// ── Polling ─────────────────────────────────────────────────────────────────────────────────────

const sleep = (ms: number): Promise<void> => new Promise((resolve) => window.setTimeout(resolve, ms));

/** Poll GET /jobs/{id} with the 4.2 backoff until it is done; null when the run was replaced meanwhile. */
async function waitForJob(job: Job, stillWanted: () => boolean): Promise<Job | null> {
  const started = Date.now();
  let latest = job;
  while (!latest.done) {
    await sleep(pollDelay(Date.now() - started));
    if (!stillWanted()) return null;
    latest = await getJob(latest.id);
  }
  return latest;
}

function failure(error: unknown): Partial<IRunState> {
  if (error instanceof ApiError) {
    const line = Number(error.details.line);
    const col = Number(error.details.col);
    return {
      status: REFUSAL_CODES.has(error.code) ? 'refused' : 'error',
      error: error.message,
      errorAt: Number.isFinite(line) && Number.isFinite(col) && line > 0 ? { line, col } : null
    };
  }
  return { status: 'error', error: error instanceof Error ? error.message : String(error) };
}

// ── Run, Stop ───────────────────────────────────────────────────────────────────────────────────

/**
 * Run a page of a query as a background job and fill the tab's results. Resolves when the run is over
 * (whatever its outcome), so the caller can refresh History.
 */
export async function startRun(tabId: string, request: IRunRequest): Promise<void> {
  const token = Symbol('run');
  currentRun.set(tabId, token);
  stopWanted.delete(tabId);
  const stillWanted = (): boolean => currentRun.get(tabId) === token;

  patch(tabId, {
    resultTab: 'results',
    run: {
      ...IDLE_RUN,
      status: 'running',
      startedAt: Date.now(),
      connectionId: request.connectionId,
      schema: request.schema,
      sql: request.sql,
      offset: request.offset
    }
  });

  try {
    const job = await submitRun(request);
    if (!stillWanted()) return;
    patchRun(tabId, { jobId: job.id });
    if (stopWanted.delete(tabId)) await stopRun(tabId);
    const done = await waitForJob(job, stillWanted);
    if (!done || !stillWanted()) return;

    if (done.status === 'succeeded') {
      const results = await getResults(done.id);
      if (!stillWanted()) return;
      patchRun(tabId, {
        status: 'success',
        columns: results.columns,
        rows: results.rows,
        hasMore: done.has_more,
        limited: done.limited_by_workspace,
        durationMs: done.duration_ms,
        warnings: done.warnings,
        logs: done.logs
      });
    } else if (done.status === 'cancelled') {
      patchRun(tabId, { status: 'stopped', durationMs: done.duration_ms, logs: done.logs });
    } else {
      patchRun(tabId, {
        status: 'error',
        error: done.error ?? 'The query failed.',
        durationMs: done.duration_ms,
        warnings: done.warnings,
        logs: done.logs
      });
    }
  } catch (error) {
    if (stillWanted()) patchRun(tabId, failure(error));
  }
}

/** Stop: the server marks the job cancelled at once and stops it on the database. */
export async function stopRun(tabId: string): Promise<void> {
  const { run } = runtimeOf(tabId);
  if (run.status !== 'running') return;
  if (!run.jobId) {
    stopWanted.add(tabId);
    return;
  }
  try {
    const job = await cancelJob(run.jobId);
    if (job.done && runtimeOf(tabId).run.jobId === job.id) {
      currentRun.delete(tabId);
      patchRun(tabId, { status: 'stopped', durationMs: job.duration_ms });
    }
  } catch (error) {
    toast.error(error);
  }
}

// ── Explain (4.7) ───────────────────────────────────────────────────────────────────────────────

export async function explain(tabId: string, connectionId: number, sql: string, schema: string | null): Promise<void> {
  patch(tabId, { resultTab: 'plan', plan: { status: 'loading', plan: runtimeOf(tabId).plan.plan, error: null } });
  try {
    const plan = await explainSql(connectionId, sql, schema);
    patch(tabId, { plan: { status: 'ready', plan, error: null } });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    patch(tabId, { plan: { status: 'error', plan: '', error: message } });
  }
}

/** The Plan tab shows once Explain has run in this tab; before that it would have nothing to show. */
export function hasPlan(runtime: ITabRuntime): boolean {
  return runtime.plan.status !== 'idle';
}

// ── Download all (4.9) ──────────────────────────────────────────────────────────────────────────

function saveFrom(url: string): void {
  const link = document.createElement('a');
  link.href = url;
  link.download = 'query-results.csv';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

/** Every row as CSV: an export job writes the file, then the browser fetches it. */
export async function exportAll(
  tabId: string,
  connectionId: number,
  sql: string,
  schema: string | null
): Promise<void> {
  if (runtimeOf(tabId).exporting) return;
  patch(tabId, { exporting: true });
  try {
    const job = await waitForJob(await submitExport(connectionId, sql, schema), () => true);
    if (!job) return;
    if (job.status !== 'succeeded') {
      toast.error(job.error ?? 'The download failed.');
      return;
    }
    saveFrom(downloadUrl(job.id));
    if (job.truncated) {
      toast.success(
        `Downloaded the first ${job.row_count.toLocaleString('en-US')} rows, the most a download can hold.`
      );
    }
  } catch (error) {
    toast.error(error);
  } finally {
    patch(tabId, { exporting: false });
  }
}
