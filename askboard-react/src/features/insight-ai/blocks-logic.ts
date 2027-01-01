/**
 * Reading the chat's blocks (plan 08, 3.8 to 3.10). Blocks are JSON the tools wrote, so every field is read
 * defensively here and the cards draw only what these helpers return.
 */
import type { AiBlock, IAiMessage, IAiStep, ISources, IUsage } from './insight-ai-types';
import type { ILiveAnswer, ILiveStep } from './insight-ai-logic';

export const str = (value: unknown): string => (typeof value === 'string' ? value : '');
export const num = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null;
export const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
export const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : {};

// ── Chart blocks ────────────────────────────────────────────────────────────────────────────────

/** Column names, whether the block lists names or `{name, type}` objects. */
export function columnNames(columns: unknown): string[] {
  return list(columns)
    .map((column) => (typeof column === 'string' ? column : str(record(column).name)))
    .filter(Boolean);
}

/** Each column's friendly name ("GMV" for gmv_total), when the block sends one: the legend reads it, not the raw name. */
export function columnLabels(columns: unknown): Record<string, string> {
  const labels: Record<string, string> = {};
  for (const column of list(columns)) {
    const name = typeof column === 'string' ? '' : str(record(column).name);
    const label = typeof column === 'string' ? '' : str(record(column).label);
    if (name && label && label !== name) labels[name] = label;
  }
  return labels;
}

/** Rows as objects keyed by column, whether the block sends arrays or objects. */
export function rowObjects(rows: unknown, columns: string[]): Record<string, unknown>[] {
  return list(rows).map((row) => {
    if (Array.isArray(row)) return Object.fromEntries(columns.map((name, index) => [name, row[index]]));
    return record(row);
  });
}

export interface IChartBlock {
  chartType: string;
  title: string;
  reply: { rows: Record<string, unknown>[]; columns: string[]; labels: Record<string, string> };
  config: Record<string, unknown>;
}

/** A render_chart block as ChartView takes it (phase 04's slots: x, y, series). */
export function chartBlock(block: AiBlock): IChartBlock {
  const columns = columnNames(block.columns);
  const rows = rowObjects(block.rows, columns);
  const names = columns.length > 0 ? columns : Object.keys(rows[0] ?? {});
  // The block's own phase 04 config when it sends one (table, pivot and gauge use other slots than x and y).
  const own = record(block.config);
  const y = list(block.y).map(str).filter(Boolean);
  const config: Record<string, unknown> =
    Object.keys(own).length > 0 ? own : { x: str(block.x), y: y.length > 0 ? y : [str(block.y)].filter(Boolean) };
  if (Object.keys(own).length === 0 && str(block.series)) config.series = str(block.series);
  return {
    chartType: str(block.chart_type) || 'bar',
    title: str(block.title),
    reply: { rows, columns: names, labels: columnLabels(block.columns) },
    config
  };
}

// ── Links ───────────────────────────────────────────────────────────────────────────────────────

/** Where "Open" goes for something the AI made: the block's own address when it has one. */
export function entityUrl(type: string, id: number | null, url?: string | null): string | null {
  if (url) return url;
  if (id === null) return null;
  if (type === 'chart') return `/app/charts/${id}/edit`;
  if (type === 'dataset') return `/app/datasets/${id}`;
  return null;
}

/** An approval link as an in-app path, so the page opens in the same tab without a reload. */
export function appPath(url: string): string {
  try {
    const parsed = new URL(url, window.location.origin);
    return parsed.origin === window.location.origin ? `${parsed.pathname}${parsed.search}${parsed.hash}` : url;
  } catch {
    return url;
  }
}

/** The token at the end of an approval link (…/ai-approvals/{token}). */
export function approvalToken(block: AiBlock): string {
  const token = str(block.token);
  if (token) return token;
  const match = /ai-approvals\/([^/?#]+)/.exec(str(block.approval_url));
  return match ? decodeURIComponent(match[1]) : '';
}

// ── One answer, stored or live ──────────────────────────────────────────────────────────────────

export interface IAnswerView {
  text: string;
  blocks: AiBlock[];
  sources: ISources | null;
  usage: IUsage | null;
  status: string;
  error: { code: string; message: string; detail?: string | null } | null;
  unfiltered: boolean;
  outOfSteps: boolean;
  /** Step lines while streaming (they live on inside Sources and steps afterwards). */
  steps: ILiveStep[];
  streaming: boolean;
}

export function storedAnswer(message: IAiMessage): IAnswerView {
  return {
    text: message.content ?? '',
    blocks: Array.isArray(message.blocks) ? message.blocks : [],
    sources: message.sources ?? null,
    usage: message.usage ?? null,
    status: message.status,
    error: message.status === 'error' ? (message.error ?? { code: 'error', message: '' }) : null,
    unfiltered: Boolean(message.unfiltered),
    outOfSteps: Boolean(message.out_of_steps) || message.status === 'out_of_steps',
    steps: [],
    streaming: message.status === 'streaming'
  };
}

export function liveAnswer(state: ILiveAnswer): IAnswerView {
  const steps: IAiStep[] = state.sources?.steps ?? [];
  return {
    text: state.text,
    blocks: state.blocks,
    sources: state.sources,
    usage: state.usage,
    status: state.status,
    error: state.error,
    unfiltered: steps.some((step) => step.unfiltered),
    outOfSteps: state.status === 'out_of_steps',
    steps: state.steps,
    streaming: state.status === 'streaming'
  };
}

/** The `ask_user` card an answer is waiting on, if it is (3.10). */
export function pendingQuestion(message: IAiMessage | undefined): { toolUseId: string; question: string } | null {
  if (!message || message.role !== 'assistant' || message.status !== 'awaiting_user') return null;
  const block = [...(message.blocks ?? [])].reverse().find((item) => item.type === 'question');
  if (!block) return null;
  return { toolUseId: str(block.tool_use_id), question: str(block.question) };
}
