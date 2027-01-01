/**
 * The AI log tab's rules (plan 08, 3.22, 4.16 and 6.9), kept apart from the page so they can be tested: the
 * filters and their labels, the filters as query parameters, and how a row reads.
 */
import type { Schemas } from '../../shared/api/client';
import { ALL_DATES, IDateRange, rangeParams } from '../../shared/utils/date-range';

export type AiActivityRow = Schemas['AiActivityOut'];
export type AiActivityMeta = Schemas['AiActivityMeta'];

export const PAGE_SIZE = 25;
export const AI_ACTIVITY_KEY = ['ai-activity'];

/** The selects' "any" value (Radix Select has no empty value). */
export const ANY = '__any__';

// ── Filters ─────────────────────────────────────────────────────────────────────────────────────

/** Kind: the API's values and the label each one shows. */
export const KIND_LABELS: Record<string, string> = {
  tool_call: 'Tool calls',
  approval: 'Approvals',
  undo: 'Undos',
  connection: 'Connections',
  settings: 'Settings changes'
};

/** Result: the API's values and their labels (the OUTCOME pill says the same). */
export const RESULT_LABELS: Record<string, string> = {
  ok: 'Succeeded',
  needs_approval: 'Waiting for approval',
  refused: 'Refused',
  error: 'Failed'
};

export const THROUGH_OPTIONS = [
  { value: ANY, label: 'Any AI' },
  { value: 'insight_ai', label: 'Ask AI' },
  { value: 'mcp', label: 'AI clients (MCP)' }
];

export interface IActivityFilters {
  kind: string | null;
  result: string | null;
  through: string | null;
  userId: number | null;
  tool: string | null;
  dates: IDateRange;
}

export const NO_FILTERS: IActivityFilters = {
  kind: null,
  result: null,
  through: null,
  userId: null,
  tool: null,
  dates: ALL_DATES
};

/**
 * The filters a link can open the page with (plan 09: the AI connectors' Members tab links to
 * `/app/ai-activity?through=mcp`). Accepts `through`, `kind`, `result`, `tool` and `user_id`; a `through` that
 * isn't one of the options and a `user_id` that isn't a whole number are ignored.
 */
export function filtersFromSearch(search: URLSearchParams): IActivityFilters {
  const text = (key: string): string | null => search.get(key)?.trim() || null;
  const through = text('through');
  const userId = Number(text('user_id'));
  return {
    ...NO_FILTERS,
    kind: text('kind'),
    result: text('result'),
    through: THROUGH_OPTIONS.some((option) => option.value === through && through !== ANY) ? through : null,
    userId: Number.isInteger(userId) && userId > 0 ? userId : null,
    tool: text('tool')
  };
}

/** The Kind options in the meta's order ("All activity" first); unknown kinds keep their value as the label. */
export function kindOptions(kinds: string[] | undefined): { value: string; label: string }[] {
  const values = kinds && kinds.length > 0 ? kinds : Object.keys(KIND_LABELS);
  return [
    { value: ANY, label: 'All activity' },
    ...values.map((kind) => ({ value: kind, label: KIND_LABELS[kind] ?? kind }))
  ];
}

/** The Result options, from the good outcome to the bad: Succeeded, Waiting for approval, Refused, Failed. */
export function resultOptions(results: string[] | undefined): { value: string; label: string }[] {
  const order = ['ok', 'needs_approval', 'refused', 'error'];
  const known = results && results.length > 0 ? results : order;
  const values = [...order.filter((r) => known.includes(r)), ...known.filter((r) => !order.includes(r))];
  return [
    { value: ANY, label: 'Any result' },
    ...values.map((value) => ({ value, label: RESULT_LABELS[value] ?? value }))
  ];
}

/** The filters as GET /ai/activity query parameters; "any" ones are left out. */
export function activityParams(filters: IActivityFilters, now: Date = new Date()): Record<string, string | number> {
  const params: Record<string, string | number> = {};
  if (filters.kind) params.kind = filters.kind;
  if (filters.result) params.result = filters.result;
  if (filters.through) params.through = filters.through;
  if (filters.userId !== null) params.user_id = filters.userId;
  if (filters.tool) params.tool = filters.tool;
  return { ...params, ...rangeParams(filters.dates, now) };
}

/** A select's value back as a filter value. */
export const fromOption = (value: string): string | null => (value === ANY ? null : value);

// ── A row ───────────────────────────────────────────────────────────────────────────────────────

/** WHO: the member the AI acted for; for approvals, undos and settings changes without one, who did it. */
export function whoOf(row: Pick<AiActivityRow, 'user' | 'actor'>): { name: string; email: string } | null {
  const person = row.user ?? row.actor;
  return person ? { name: person.name, email: person.email } : null;
}

/** ACTIVITY: a tool call reads "Called" and the tool in a code chip; everything else is its summary. */
export function activityParts(row: Pick<AiActivityRow, 'kind' | 'tool' | 'summary'>): {
  calledTool: string | null;
  text: string;
} {
  if (row.kind === 'tool_call' && row.tool) return { calledTool: row.tool, text: 'Called' };
  return { calledTool: null, text: row.summary };
}

export type OutcomeTone = 'good' | 'wait' | 'refused' | 'bad';

export function outcomeOf(result: string): { label: string; tone: OutcomeTone } {
  switch (result) {
    case 'ok':
      return { label: 'Succeeded', tone: 'good' };
    case 'needs_approval':
      return { label: 'Waiting for approval', tone: 'wait' };
    case 'refused':
      return { label: 'Refused', tone: 'refused' };
    default:
      return { label: 'Failed', tone: 'bad' };
  }
}

/** The arguments as the DETAILS disclosure shows them: pretty JSON. */
export const argumentsText = (args: unknown): string => JSON.stringify(args ?? {}, null, 2);

/** "1-25 of 40", with a hyphen between the numbers. */
export function showingText(page: number, pageSize: number, total: number): string {
  if (total <= 0) return '0-0 of 0';
  const from = Math.min((page - 1) * pageSize + 1, total);
  const to = Math.min(page * pageSize, total);
  return `${from.toLocaleString()}-${to.toLocaleString()} of ${total.toLocaleString()}`;
}
