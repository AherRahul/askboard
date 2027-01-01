/**
 * The Automations list (plan 10, 3.15) and the run texts the builder shares with it, kept apart from React so they can
 * be tested: the pills and the URL, search and sort over the loaded list, the four stat cards counted in the
 * browser, and each row's lines ("0 in · 0 steps · 0 out · updated Nov 15, 06:44 AM", "READS → SENDS", the
 * schedule, the last run).
 */
import type {
  IRun,
  IRunDetail,
  IRunStep,
  IWorkflowListItem,
  IWorkflowStats,
  RunStatus,
  StepStatus
} from './workflow-types';

// ── Pills, in the URL as ?filter= ───────────────────────────────────────────────────────────────

export type WorkflowFilter = 'all' | 'draft' | 'ready' | 'scheduled' | 'failed';

export const FILTERS: { value: WorkflowFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'draft', label: 'Draft' },
  { value: 'ready', label: 'Ready' },
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'failed', label: 'Failed' }
];

export function filterFrom(search: URLSearchParams): WorkflowFilter {
  const value = search.get('filter');
  return FILTERS.some((pill) => pill.value === value) ? (value as WorkflowFilter) : 'all';
}

/** The query string for a pill: "All" is the bare page. Other parameters stay. */
export function searchWith(search: URLSearchParams, key: string, value: string | null): URLSearchParams {
  const next = new URLSearchParams(search);
  if (value === null) next.delete(key);
  else next.set(key, value);
  return next;
}

export type WorkflowView = 'list' | 'grid';
export const viewFrom = (search: URLSearchParams): WorkflowView => (search.get('view') === 'grid' ? 'grid' : 'list');

export function matchesFilter(workflow: IWorkflowListItem, filter: WorkflowFilter): boolean {
  switch (filter) {
    case 'all':
      return true;
    case 'draft':
      return workflow.status === 'draft';
    case 'ready':
      return workflow.status === 'ready';
    case 'scheduled':
      return workflow.is_published && Boolean(workflow.schedule_cron);
    case 'failed':
      return workflow.last_run_status === 'failed';
  }
}

/** Search matches the name, the description and the input and output step names (3.15). */
export function matchesSearch(workflow: IWorkflowListItem, q: string): boolean {
  const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const text = [workflow.name, workflow.description ?? '', ...workflow.inputs, ...workflow.outputs]
    .join(' ')
    .toLowerCase();
  return words.every((word) => text.includes(word));
}

// ── Sort ────────────────────────────────────────────────────────────────────────────────────────

export type WorkflowSort = '-updated_at' | 'name' | '-last_run_at' | 'next_run_at';

export const SORTS: { value: WorkflowSort; label: string }[] = [
  { value: '-updated_at', label: 'Last modified' },
  { value: 'name', label: 'Name' },
  { value: '-last_run_at', label: 'Last run' },
  { value: 'next_run_at', label: 'Next run' }
];

export const isSort = (value: string): value is WorkflowSort => SORTS.some((sort) => sort.value === value);

const time = (iso: string | null): number | null => (iso ? Date.parse(iso) : null);

/** Newest first for dates, A to Z for names; workflows without the date go last. */
export function sortWorkflows(list: IWorkflowListItem[], sort: WorkflowSort): IWorkflowListItem[] {
  const byDate =
    (pick: (w: IWorkflowListItem) => string | null, newestFirst: boolean) =>
    (a: IWorkflowListItem, b: IWorkflowListItem) => {
      const left = time(pick(a));
      const right = time(pick(b));
      if (left === null && right === null) return b.id - a.id;
      if (left === null) return 1;
      if (right === null) return -1;
      return newestFirst ? right - left || b.id - a.id : left - right || b.id - a.id;
    };
  const sorted = [...list];
  switch (sort) {
    case 'name':
      return sorted.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }) || b.id - a.id);
    case '-last_run_at':
      return sorted.sort(byDate((w) => w.last_run_at, true));
    case 'next_run_at':
      return sorted.sort(byDate((w) => w.next_run_at, false));
    default:
      return sorted.sort(byDate((w) => w.updated_at, true));
  }
}

// ── Stat cards (3.15): counted from the list ────────────────────────────────────────────────────

export const STAT_CARDS: { key: keyof IWorkflowStats; label: string; filter: WorkflowFilter }[] = [
  { key: 'total', label: 'AUTOMATIONS', filter: 'all' },
  { key: 'production_ready', label: 'PRODUCTION READY', filter: 'ready' },
  { key: 'scheduled', label: 'SCHEDULED', filter: 'scheduled' },
  { key: 'last_run_failed', label: 'LAST RUN FAILED', filter: 'failed' }
];

/** The same counts as `GET /workflows/stats` (published, published with a schedule, last run failed). */
export function statsFrom(list: IWorkflowListItem[]): IWorkflowStats {
  return {
    total: list.length,
    production_ready: list.filter((w) => w.is_published).length,
    scheduled: list.filter((w) => w.is_published && Boolean(w.schedule_cron)).length,
    last_run_failed: list.filter((w) => w.last_run_status === 'failed').length
  };
}

// ── Row texts ───────────────────────────────────────────────────────────────────────────────────

/** "Nov 15, 06:44 AM" in the browser's language and zone (en-IN shows "15 Nov, 06:44 am"). */
export function shortDate(iso: string, locale?: string, timeZone?: string): string {
  return new Date(iso).toLocaleString(locale, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone
  });
}

/** "0 in · 0 steps · 0 out · updated Nov 15, 06:44 AM". */
export function metaLine(workflow: IWorkflowListItem, locale?: string, timeZone?: string): string {
  const steps = workflow.step_count === 1 ? '1 step' : `${workflow.step_count} steps`;
  return `${workflow.inputs.length} in · ${steps} · ${workflow.outputs.length} out · updated ${shortDate(workflow.updated_at, locale, timeZone)}`;
}

/** Step names cut to two with "+{n}"; a hyphen when there are none. */
export function namesText(names: string[]): string {
  if (!names.length) return '-';
  if (names.length <= 2) return names.join(', ');
  return `${names.slice(0, 2).join(', ')} +${names.length - 2}`;
}

export const scheduleText = (workflow: IWorkflowListItem): string =>
  workflow.schedule_cron ? (workflow.schedule_description ?? workflow.schedule_cron) : 'Manual';

export type StateTone = 'draft' | 'ready' | 'paused' | 'running';

export function stateOf(workflow: IWorkflowListItem): { label: string; tone: StateTone } {
  if (workflow.is_running) return { label: 'RUNNING', tone: 'running' };
  if (workflow.status === 'paused') return { label: 'PAUSED', tone: 'paused' };
  if (workflow.status === 'ready') return { label: 'READY', tone: 'ready' };
  return { label: 'DRAFT', tone: 'draft' };
}

/** "just now", "5 min ago", "3 h ago", "2 d ago", then the date. */
export function relativeTime(iso: string, now: number, locale?: string): string {
  const seconds = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (seconds < 45) return 'just now';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} d ago`;
  return new Date(iso).toLocaleDateString(locale, { month: 'short', day: 'numeric', year: 'numeric' });
}

/** "Succeeded · 3 h ago", or "Not run yet". */
export function lastRunText(workflow: IWorkflowListItem, now: number): string {
  if (!workflow.last_run_at || !workflow.last_run_status) return 'Not run yet';
  return `${RUN_STATUS[workflow.last_run_status].label} · ${relativeTime(workflow.last_run_at, now)}`;
}

/** "1-1 of 1 automations" (the plural even for one). */
export function showingText(page: number, pageSize: number, total: number): string {
  if (total === 0) return '0 of 0 automations';
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);
  return `${from}-${to} of ${total} automations`;
}

export const PAGE_SIZE = 12;
export const NO_MATCH = 'No results. Change the search or the filter and try again.';

export const deleteTitle = (name: string): string => `Delete ${name}?`;
export const DELETE_TEXT = "Its runs, versions and uploaded files are deleted too. This can't be undone.";

// ── Runs (3.20, 3.28) ───────────────────────────────────────────────────────────────────────────

export type RunTone = 'good' | 'bad' | 'busy' | 'quiet';

export const RUN_STATUS: Record<RunStatus, { label: string; tone: RunTone }> = {
  succeeded: { label: 'Succeeded', tone: 'good' },
  failed: { label: 'Failed', tone: 'bad' },
  running: { label: 'Running', tone: 'busy' },
  queued: { label: 'Queued', tone: 'quiet' },
  cancelling: { label: 'Cancelling', tone: 'busy' },
  cancelled: { label: 'Cancelled', tone: 'quiet' },
  skipped: { label: 'Skipped', tone: 'quiet' }
};

export const isActiveRun = (status: RunStatus): boolean =>
  status === 'queued' || status === 'running' || status === 'cancelling';

/** "850 ms", "4 s", "1 min 12 s", "1 h 3 min". */
export function durationText(ms: number | null): string {
  if (ms === null || ms === undefined) return '-';
  if (ms < 1000) return `${ms} ms`;
  const seconds = Math.round(ms / 1000);
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return seconds % 60 ? `${minutes} min ${seconds % 60} s` : `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return minutes % 60 ? `${hours} h ${minutes % 60} min` : `${hours} h`;
}

export const rowsText = (count: number): string => `${count.toLocaleString()} ${count === 1 ? 'row' : 'rows'}`;

/**
 * How many rows a run made: what it wrote, else what arrived at its outputs (a dry run sends nothing), else the
 * largest step output.
 */
export function runRows(run: IRunDetail, outputTypes: string[]): number {
  if (run.rows_written !== null && run.rows_written !== undefined) return run.rows_written;
  const outputs = run.steps.filter((step) => outputTypes.includes(step.node_type) && step.rows_in !== null);
  if (outputs.length) return Math.max(...outputs.map((step) => step.rows_in ?? 0));
  const counts = run.steps.map((step) => step.rows_out ?? 0);
  return counts.length ? Math.max(...counts) : 0;
}

/** The toast when a run ends (3.28): "Run succeeded: 12 rows", "Dry run succeeded: 12 rows", "Run failed at Join". */
export function runEndText(run: IRunDetail, outputTypes: string[]): { ok: boolean; text: string } {
  const what = run.is_dry_run ? 'Dry run' : 'Run';
  if (run.status === 'succeeded')
    return { ok: true, text: `${what} succeeded: ${rowsText(runRows(run, outputTypes))}` };
  if (run.status === 'failed') {
    const step = run.failed_step?.name;
    return { ok: false, text: step ? `${what} failed at ${step}` : `${what} failed` };
  }
  if (run.status === 'skipped') return { ok: false, text: `${what} skipped` };
  return { ok: false, text: `${what} cancelled` };
}

/** "Started 12/24/2026, 10:30 AM · 1 min 12 s · 120 rows written". */
export function runFacts(run: IRun, locale?: string, timeZone?: string): string {
  const parts: string[] = [];
  const when = run.started_at ?? run.queued_at;
  if (when) {
    const text = new Date(when).toLocaleString(locale, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      timeZone
    });
    parts.push(`Started ${text}`);
  }
  if (run.duration_ms !== null) parts.push(durationText(run.duration_ms));
  if (run.rows_written !== null) parts.push(`${rowsText(run.rows_written)} written`);
  return parts.join(' · ');
}

export const STEP_LABELS: Record<StepStatus, string> = {
  pending: 'Waiting',
  running: 'Running',
  succeeded: 'Succeeded',
  failed: 'Failed',
  skipped: 'Skipped'
};

/** A step of a run: "120 in · 80 out · 1 s". */
export function stepFacts(step: IRunStep): string {
  const parts: string[] = [];
  if (step.rows_in !== null) parts.push(`${step.rows_in.toLocaleString()} in`);
  if (step.rows_out !== null) parts.push(`${step.rows_out.toLocaleString()} out`);
  if (step.duration_ms !== null) parts.push(durationText(step.duration_ms));
  return parts.join(' · ');
}

/** Run History's search (3.20): matches the status word or the trigger words. */
export function runMatches(run: IRun, q: string): boolean {
  const text = q.trim().toLowerCase();
  if (!text) return true;
  const words = `${RUN_STATUS[run.status].label} ${run.status} ${run.trigger} ${run.trigger_label} ${
    run.is_dry_run ? 'dry run' : ''
  }`.toLowerCase();
  return words.includes(text);
}
