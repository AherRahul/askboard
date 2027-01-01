/**
 * The Properties panel's rules (plan 10, 3.23 to 3.27), kept apart from React so they can be tested:
 *
 * - which catalogue fields a step's form shows (`show_when`; Filter and Join only show their note), and the help and
 *   placeholder that follow another field (Visual Transform's "Format for Filter: status = Done");
 * - how typed text becomes the stored value (comma lists, numbers);
 * - the workflow settings cards: the Schedule Preset list, the retry selects and their sentence, the Advanced card;
 * - what Save sends (`PUT /workflows/{id}`) and whether anything is unsaved.
 */
import { IGraph, stableStringify } from './workflow-graph';
import type {
  ICatalogField,
  ICatalogStep,
  IColumn,
  IWorkflow,
  IWorkflowDraft,
  Layer,
  OverlapPolicy,
  StepConfig
} from './workflow-types';

// ── Which fields a form shows ───────────────────────────────────────────────────────────────────

/** `show_when: {"auth_type": ["bearer"]}`: shown only while Authentication Type is Bearer token. */
export function isShown(field: ICatalogField, config: StepConfig): boolean {
  if (!field.show_when) return true;
  return Object.entries(field.show_when).every(([key, values]) => values.includes(config[key]));
}

/** Fields drawn only on the card: the Database step's table sits beside its schema there (3.22), not in Properties. */
const CARD_ONLY: Record<string, string[]> = { database: ['table'] };

/** The fields of the Properties form (steps with a `note`, Filter and Join, show the note instead). */
export function panelFields(step: ICatalogStep, config: StepConfig): ICatalogField[] {
  if (step.note) return [];
  const hidden = CARD_ONLY[step.type] ?? [];
  return step.fields.filter((field) => !hidden.includes(field.key) && isShown(field, config));
}

/** The inline controls of a card (Database, Filter, Join). */
export function cardFields(step: ICatalogStep, config: StepConfig): ICatalogField[] {
  return step.fields.filter((field) => field.inline && isShown(field, config));
}

/** The help line under a field: the one for the current value of `hint_from` when the field has several. */
export function hintFor(field: ICatalogField, config: StepConfig): string | undefined {
  if (field.hints && field.hint_from) {
    const found = field.hints[String(config[field.hint_from] ?? '')];
    if (found) return found;
  }
  return field.help;
}

export function placeholderFor(field: ICatalogField, config: StepConfig): string {
  if (field.placeholders && field.hint_from) {
    const found = field.placeholders[String(config[field.hint_from] ?? '')];
    if (found) return found;
  }
  return field.placeholder ?? '';
}

/** "Format for Filter: status = Done" -> the words and the example drawn as code. */
export function splitHint(hint: string): { lead: string; code: string | null } {
  const match = /^(Format for [^:]+:)\s*(.+)$/.exec(hint);
  return match ? { lead: match[1], code: match[2] } : { lead: hint, code: null };
}

/** The section header under Description: "Input Configuration" and the subtitle "Input node settings". */
export const SECTION_TITLES: Record<Layer, string> = {
  input: 'Input Configuration',
  processing: 'Processing Configuration',
  output: 'Output Configuration'
};
export const SETTINGS_TITLES: Record<Layer, string> = {
  input: 'Input node settings',
  processing: 'Processing node settings',
  output: 'Output node settings'
};
export const LAYER_LABELS: Record<Layer, string> = { input: 'INPUT', processing: 'PROCESSING', output: 'OUTPUT' };
export const BAND_LABELS: Record<Layer, string> = {
  input: 'INPUT LAYER',
  processing: 'PROCESSING LAYER',
  output: 'OUTPUT LAYER'
};

export const NODE_NAME_MAX = 80;
export const NODE_DESCRIPTION_MAX = 300;
export const WORKFLOW_NAME_MAX = 120;
export const WORKFLOW_DESCRIPTION_MAX = 1000;

// ── Typed text and stored values ────────────────────────────────────────────────────────────────

/** "order_id, customer_id" <-> ["order_id", "customer_id"] (Known Columns). */
export function parseColumnList(text: string): string[] {
  return text
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function columnListText(value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join(', ');
  return typeof value === 'string' ? value : '';
}

/** A JSON field shows what was typed; an object read from the server shows as JSON. */
export function jsonText(value: unknown): string {
  if (value === null || value === undefined) return '';
  return typeof value === 'string' ? value : JSON.stringify(value, null, 2);
}

/** A number input's text as the stored value: empty is null, anything else a number when it reads as one. */
export function numberValue(text: string): number | string | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  const number = Number(trimmed);
  return Number.isFinite(number) ? number : trimmed;
}

/** Ids from a select (connections, datasets) are numbers on the server. */
export const idValue = (text: string): number | null => (text ? Number(text) : null);

export const NO_COLUMNS: { name: string; type: string | null }[] = [];

/** A Field Mapper row: keep the column or not, and the name it gets. */
export interface IMappedField {
  name: string;
  keep: boolean;
  rename: string;
}

/** The stored list first (its order is the output's), then any arriving column it doesn't name yet, kept. */
export function mappedFields(stored: unknown, columns: IColumn[]): IMappedField[] {
  const list = (Array.isArray(stored) ? stored : []) as Partial<IMappedField>[];
  const found: IMappedField[] = list
    .filter((item) => item && typeof item.name === 'string')
    .map((item) => ({ name: String(item.name), keep: item.keep !== false, rename: String(item.rename ?? '') }));
  for (const column of columns)
    if (!found.some((item) => item.name === column.name)) found.push({ name: column.name, keep: true, rename: '' });
  return found;
}

// ── The palette and the state pill ──────────────────────────────────────────────────────────────

/** The palette's search (3.21): name and description, any case. */
export function paletteMatches(step: ICatalogStep, q: string): boolean {
  const words = q.trim().toLowerCase();
  if (!words) return true;
  return `${step.name} ${step.description}`.toLowerCase().includes(words);
}

/** The header's and Publication State's pill, and the card's sentence (3.23, 4.14). */
export function publicationOf(workflow: IWorkflow): { pill: string; text: string } {
  if (workflow.status === 'paused')
    return { pill: 'PAUSED', text: workflow.paused_reason ?? 'Paused. Automation is stopped until you resume it.' };
  if (workflow.status === 'ready' && workflow.is_published)
    return {
      pill: 'READY',
      text: workflow.schedule_cron ? 'Published. Runs on its schedule.' : 'Published. Runs when someone starts it.'
    };
  return { pill: 'DRAFT', text: 'Draft. Nothing runs automatically yet.' };
}

// ── Execution Schedule (3.23) ───────────────────────────────────────────────────────────────────

export const CUSTOM_PRESET = 'custom';
export const MANUAL_PRESET = 'manual';

export const SCHEDULE_PRESETS: { value: string; label: string; cron: string | null }[] = [
  { value: MANUAL_PRESET, label: 'Manual', cron: null },
  { value: '*/15 * * * *', label: 'Every 15 minutes', cron: '*/15 * * * *' },
  { value: '0 * * * *', label: 'Hourly', cron: '0 * * * *' },
  { value: '0 2 * * *', label: 'Daily at 02:00', cron: '0 2 * * *' },
  { value: '0 6 * * 1-5', label: 'Weekdays at 06:00', cron: '0 6 * * 1-5' },
  { value: '0 6 * * 1', label: 'Weekly on Monday at 06:00', cron: '0 6 * * 1' },
  { value: '0 6 1 * *', label: 'Monthly on the 1st at 06:00', cron: '0 6 1 * *' },
  { value: CUSTOM_PRESET, label: 'Custom cron', cron: null }
];

export const MANUAL_HELP = 'Runs only when started by hand. Choose a preset or a cron pattern to run it on a schedule.';
export const CRON_PLACEHOLDER = '0 2 * * *';

/** The preset a saved schedule matches: Manual without one, Custom cron for anything else. */
export function presetOf(cron: string | null): string {
  if (!cron) return MANUAL_PRESET;
  const normal = cron.trim().replace(/\s+/g, ' ');
  return SCHEDULE_PRESETS.find((preset) => preset.cron === normal)?.value ?? CUSTOM_PRESET;
}

const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const pad = (value: string): string => value.padStart(2, '0');

/** The header button's label (3.17): "Manual", or a short form of the schedule such as "Daily 02:00". */
export function scheduleShort(cron: string | null): string {
  if (!cron) return 'Manual';
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return 'Scheduled';
  const [minute, hour, day, month, weekday] = parts;
  const plain = (value: string): boolean => /^\d+$/.test(value);
  const every = /^\*\/(\d+)$/.exec(minute);
  if (every && hour === '*' && day === '*' && month === '*' && weekday === '*') return `Every ${every[1]} min`;
  if (plain(minute) && hour === '*' && day === '*' && month === '*' && weekday === '*') return `Hourly :${pad(minute)}`;
  if (!plain(minute) || !plain(hour) || month !== '*') return 'Scheduled';
  const time = `${pad(hour)}:${pad(minute)}`;
  if (day === '*' && weekday === '*') return `Daily ${time}`;
  if (day === '*' && weekday === '1-5') return `Weekdays ${time}`;
  if (day === '*' && plain(weekday) && Number(weekday) <= 7) return `${DAY_NAMES[Number(weekday)]} ${time}`;
  if (plain(day) && weekday === '*') return `Monthly ${day} ${time}`;
  return 'Scheduled';
}

// ── Failures and retries (3.23) ─────────────────────────────────────────────────────────────────

export const RETRY_OPTIONS = [0, 1, 2, 3, 5];
export const INTERVAL_OPTIONS = [30, 60, 300, 900, 3600];

export const retryLabel = (count: number): string =>
  count === 0 ? 'No retries' : count === 1 ? '1 retry' : `${count} retries`;

/** 30 -> "30 seconds", 60 -> "1 minute", 300 -> "5 minutes", 3600 -> "1 hour". */
export function intervalLabel(seconds: number): string {
  const unit = (value: number, word: string): string => `${value} ${word}${value === 1 ? '' : 's'}`;
  if (seconds % 3600 === 0) return unit(seconds / 3600, 'hour');
  if (seconds % 60 === 0) return unit(seconds / 60, 'minute');
  return unit(seconds, 'second');
}

/** The options of a select, keeping a stored value the list doesn't have (set through the API). */
export function withValue(values: number[], current: number): number[] {
  return values.includes(current) ? values : [...values, current].sort((a, b) => a - b);
}

/** "After a failure, it retries up to 3 time(s), 1 minute apart." */
export function retrySentence(retries: number, interval: number): string {
  if (retries === 0) return "After a failure, it won't retry on its own.";
  return `After a failure, it retries up to ${retries} time(s), ${intervalLabel(interval)} apart.`;
}

// ── The Advanced card (settings seen only in the API object, 3.23) ──────────────────────────────

export const OVERLAP_OPTIONS: { value: OverlapPolicy; label: string }[] = [
  { value: 'skip', label: 'Skip the new run' },
  { value: 'queue', label: 'Wait, then run' },
  { value: 'allow', label: 'Run both at once' }
];
export const TIMEOUT_OPTIONS = [300, 900, 1800, 3600, 7200, 21600];
export const STEP_RETRY_OPTIONS = [0, 1, 2, 3, 5];
export const AUTO_DISABLE_OPTIONS = [0, 3, 5, 10];

export const autoDisableLabel = (count: number): string =>
  count === 0 ? 'Never' : `After ${count} failed runs in a row`;

// ── Save ────────────────────────────────────────────────────────────────────────────────────────

/** The workflow-level values the builder edits, as read from the server. */
export function draftFrom(workflow: IWorkflow): IWorkflowDraft {
  const settings = workflow.settings;
  return {
    name: workflow.name,
    description: workflow.description ?? '',
    max_retries: workflow.max_retries,
    retry_interval_seconds: workflow.retry_interval_seconds,
    overlap_policy: settings.overlap_policy,
    timeout_seconds: settings.timeout_seconds,
    default_node_retries: settings.default_node_retries,
    auto_disable_after_failures: settings.auto_disable_after_failures,
    on_failure: settings.on_failure
  };
}

/** `PUT /workflows/{id}` (6.3). The schedule and timezone have their own call, so they aren't sent. */
export function saveBody(version: number, draft: IWorkflowDraft, graph: IGraph): Record<string, unknown> {
  return {
    version,
    name: draft.name.trim(),
    description: draft.description.trim() || null,
    nodes: graph.nodes,
    edges: graph.edges,
    max_retries: draft.max_retries,
    retry_interval_seconds: draft.retry_interval_seconds,
    settings: {
      overlap_policy: draft.overlap_policy,
      timeout_seconds: draft.timeout_seconds,
      default_node_retries: draft.default_node_retries,
      auto_disable_after_failures: draft.auto_disable_after_failures,
      on_failure: draft.on_failure
    }
  };
}

/** What "Unsaved changes" compares: the graph and the workflow's own values. */
export const snapshotOf = (draft: IWorkflowDraft, graph: IGraph): string =>
  stableStringify({ draft, nodes: graph.nodes, edges: graph.edges });

/**
 * True when a save would put a published workflow back in draft: the server does that when the graph or the run
 * settings change, not for a new name or description (4.14).
 */
export function saveUnpublishes(
  workflow: IWorkflow,
  saved: IWorkflowDraft,
  draft: IWorkflowDraft,
  savedGraph: IGraph,
  graph: IGraph
): boolean {
  if (!workflow.is_published && workflow.status === 'draft') return false;
  const runPart = (value: IWorkflowDraft): string => stableStringify({ ...value, name: '', description: '' });
  return (
    runPart(saved) !== runPart(draft) ||
    stableStringify({ nodes: savedGraph.nodes, edges: savedGraph.edges }) !==
      stableStringify({ nodes: graph.nodes, edges: graph.edges })
  );
}

export const UNPUBLISH_TITLE = 'Save as draft?';
export const UNPUBLISH_TEXT =
  'Saving puts this automation back in draft. Its schedule stops until you publish it again.';
