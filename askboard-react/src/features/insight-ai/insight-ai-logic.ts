/**
 * Ask AI's rules that don't need the page (plan 08, 3.4 to 3.15 and 4.11), kept apart so they can be tested:
 * the counted labels, the usage line, error cards, attachment checks, the SSE parser and the answer reducer.
 */
import type { AiBlock, IAiStep, ISources, ISourcesSummary, IUsage, MessageStatus } from './insight-ai-types';

// ── Words ───────────────────────────────────────────────────────────────────────────────────────

const number = (n: number): string => n.toLocaleString('en-US');

/** "1 table", "2 tables" (counts with thousands separators). */
export function counted(n: number, one: string, many: string = `${one}s`): string {
  return `${number(n)} ${n === 1 ? one : many}`;
}

/** The header button (3.5): the described tables in scope, or the datasets when no table is described. */
export function knowsLabel(described: number, datasets = 0): string {
  if (described > 0) return `Knows ${counted(described, 'table')}`;
  // A member who can't read the databases still has the datasets: "nothing yet" undersold a chat that knows 21.
  return datasets > 0 ? `Knows ${counted(datasets, 'dataset')}` : 'Knows nothing yet';
}

/** The chip under the empty conversation's paragraph (3.5): each part left out when 0. */
export function readyChip(tables: number, datasets: number, verified: number): string {
  const parts = [
    tables ? counted(tables, 'table') : '',
    datasets ? counted(datasets, 'dataset') : '',
    verified ? counted(verified, 'verified answer') : ''
  ].filter(Boolean);
  return parts.length ? `Ready with ${parts.join(', ')}` : 'Nothing described yet';
}

/** "1 query, 4 rows from 1 source" after "Sources and steps" (3.8). */
export function sourcesLine(summary: ISourcesSummary): string {
  const queries = counted(summary.queries, 'query', 'queries');
  return `${queries}, ${counted(summary.rows, 'row')} from ${counted(summary.sources, 'source')}`;
}

/** "11,625 tokens · 2 model calls"; with the cache: "27,771 tokens · 21,480 from cache · 4 model calls". */
export function usageLine(usage: IUsage): string {
  const parts = [counted(usage.tokens, 'token')];
  if (usage.cached_tokens > 0) parts.push(`${number(usage.cached_tokens)} from cache`);
  parts.push(counted(usage.model_calls, 'model call'));
  return parts.join(' · ');
}

/** Whether the answer has a "Sources and steps" row: only answers that read data (3.8) or documents (plan 13, 3.12). */
export function hasSources(sources: ISources | null | undefined): sources is ISources {
  if (!sources) return false;
  if (sources.summary && sources.summary.queries > 0) return true;
  return (sources.steps ?? []).some((step) => (step.passages ?? []).length > 0);
}

/** "29:56" for the time left (approval countdown). */
export function countdown(msLeft: number): string {
  const total = Math.max(0, Math.floor(msLeft / 1000));
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

// ── Errors in a chat (3.15) ────────────────────────────────────────────────────────────────────

export interface IErrorCard {
  tone: 'limit' | 'failure';
  lines: string[];
  /** whether "Try again" re-sends the question */
  retry: boolean;
}

const PROVIDER_FAILURES = new Set([
  'provider_auth',
  'provider_model',
  'provider_bad_request',
  'provider_unavailable',
  'provider_unreachable'
]);

/**
 * The card for an answer that ended with an error. `detail`: the provider's reason, shown to members who
 * configure Ask AI; `message`: the server's sentence, for codes this list doesn't know.
 */
export function errorCard(
  code: string,
  detail: string | null,
  isAdmin: boolean,
  message: string | null = null
): IErrorCard {
  if (code === 'provider_rate_limited')
    return {
      tone: 'limit',
      lines: [
        'The AI provider is limiting requests from this workspace.',
        'Wait a minute and ask again. Plan first uses fewer requests.'
      ],
      retry: true
    };
  if (PROVIDER_FAILURES.has(code))
    return {
      tone: 'failure',
      lines: ['Something went wrong answering.', ...(isAdmin && detail ? [detail] : [])],
      retry: true
    };
  if (code === 'model_refused')
    return { tone: 'failure', lines: ['The assistant declined to answer this question.'], retry: false };
  if (code === 'answer_timeout')
    return { tone: 'limit', lines: ['This answer took too long and was stopped.'], retry: true };
  if (code === 'ai_question_limit')
    return {
      tone: 'limit',
      lines: ["You've asked a lot of questions in a short time. Try again in a minute."],
      retry: true
    };
  if (code === 'ai_not_configured') return { tone: 'limit', lines: ["Ask AI isn't set up yet"], retry: false };
  if (code === 'connection_lost')
    return { tone: 'failure', lines: ['Connection lost. The answer may be incomplete.'], retry: false };
  return { tone: 'failure', lines: [message || detail || 'Something went wrong answering.'], retry: true };
}

// ── The composer (3.6) ─────────────────────────────────────────────────────────────────────────

export const MAX_QUESTION = 4000;
export const COUNTER_FROM = 3500;
export const MAX_FILES = 5;
export const MAX_FILE_BYTES = 10 * 1024 * 1024;
/** Images go to Claude whole (as base64, a third larger), so they stop at 5 MB; the server checks the same. */
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

const EXTENSIONS = new Set([
  'png',
  'jpg',
  'jpeg',
  'gif',
  'webp',
  'csv',
  'tsv',
  'txt',
  'md',
  'markdown',
  'json',
  'ndjson',
  'jsonl',
  'sql',
  'log',
  'yaml',
  'yml',
  'xml',
  'xlsx',
  'xls'
]);

export function isImage(name: string): boolean {
  return /\.(png|jpe?g|gif|webp)$/i.test(name);
}

/** Why a picked file can't be attached, or null (the server checks the content again). */
export function fileProblem(file: { name: string; size: number }, alreadyAttached: number): string | null {
  if (alreadyAttached >= MAX_FILES) return 'You can attach up to 5 files.';
  const extension = file.name.split('.').pop()?.toLowerCase() ?? '';
  if (!EXTENSIONS.has(extension)) return `"${file.name}" isn't a file type Ask AI can read.`;
  if (file.size > MAX_FILE_BYTES) return `"${file.name}" is larger than 10 MB.`;
  if (isImage(file.name) && file.size > MAX_IMAGE_BYTES)
    return `"${file.name}" is larger than 5 MB, the limit for images.`;
  return null;
}

/** "12 KB", "3.4 MB" for a file chip. */
export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// ── The answer stream (4.11) ───────────────────────────────────────────────────────────────────

export interface ISseEvent {
  event: string;
  data: string;
  id: string | null;
}

/**
 * Reads Server-Sent Events from text chunks. Feed it each decoded chunk; it returns the events completed so far
 * and keeps the unfinished tail. Comment lines (the 15-second keep-alive) are skipped.
 */
export class SseParser {
  private buffer = '';

  push(chunk: string): ISseEvent[] {
    this.buffer += chunk.replace(/\r\n?/g, '\n');
    const events: ISseEvent[] = [];
    let end = this.buffer.indexOf('\n\n');
    while (end >= 0) {
      const raw = this.buffer.slice(0, end);
      this.buffer = this.buffer.slice(end + 2);
      const parsed = parseEvent(raw);
      if (parsed) events.push(parsed);
      end = this.buffer.indexOf('\n\n');
    }
    return events;
  }
}

function parseEvent(raw: string): ISseEvent | null {
  let event = 'message';
  let id: string | null = null;
  const data: string[] = [];
  for (const line of raw.split('\n')) {
    if (!line || line.startsWith(':')) continue;
    const colon = line.indexOf(':');
    const field = colon < 0 ? line : line.slice(0, colon);
    const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '');
    if (field === 'event') event = value;
    else if (field === 'data') data.push(value);
    else if (field === 'id') id = value;
  }
  if (!data.length) return null;
  return { event, data: data.join('\n'), id };
}

export interface ILiveStep {
  id: string;
  tool: string;
  label: string;
  status: 'running' | 'done' | 'error';
}

/** An answer as it streams: what the thread draws until the stored message replaces it. */
export interface ILiveAnswer {
  question: string;
  userMessageId: number | null;
  assistantMessageId: number | null;
  steps: ILiveStep[];
  text: string;
  blocks: AiBlock[];
  sources: ISources | null;
  usage: IUsage | null;
  status: MessageStatus;
  error: { code: string; message: string; detail?: string | null } | null;
  title: string | null;
  lastEventId: string | null;
}

export function startAnswer(question: string): ILiveAnswer {
  return {
    question,
    userMessageId: null,
    assistantMessageId: null,
    steps: [],
    text: '',
    blocks: [],
    sources: null,
    usage: null,
    status: 'streaming',
    error: null,
    title: null,
    lastEventId: null
  };
}

function parse(data: string): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(data);
    return value && typeof value === 'object' ? (value as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

const num = (value: unknown): number | null => (typeof value === 'number' ? value : null);
const str = (value: unknown): string => (typeof value === 'string' ? value : '');

/** One event applied to the live answer (4.11's event list). */
export function applyEvent(state: ILiveAnswer, event: ISseEvent): ILiveAnswer {
  const data = parse(event.data);
  const next: ILiveAnswer = { ...state, lastEventId: event.id ?? state.lastEventId };
  switch (event.event) {
    case 'message':
      return {
        ...next,
        userMessageId: num(data.user_message_id) ?? state.userMessageId,
        assistantMessageId: num(data.assistant_message_id) ?? state.assistantMessageId
      };
    case 'step': {
      const id = str(data.id) || `${state.steps.length}`;
      const step: ILiveStep = {
        id,
        tool: str(data.tool),
        label: str(data.label),
        status: data.status === 'done' || data.status === 'error' ? data.status : 'running'
      };
      const index = state.steps.findIndex((s) => s.id === id);
      const steps = index >= 0 ? state.steps.map((s, i) => (i === index ? step : s)) : [...state.steps, step];
      return { ...next, steps };
    }
    case 'text':
      return { ...next, text: state.text + str(data.delta) };
    case 'block':
      return { ...next, blocks: [...state.blocks, data as AiBlock] };
    case 'sources':
      return { ...next, sources: data as unknown as ISources };
    case 'usage':
      return {
        ...next,
        usage: {
          tokens: num(data.tokens) ?? 0,
          cached_tokens: num(data.cached_tokens) ?? 0,
          model_calls: num(data.model_calls) ?? 0
        }
      };
    case 'title':
      return { ...next, title: str(data.title) || state.title };
    case 'done': {
      const status = str(data.status) as MessageStatus;
      return { ...next, status: status || 'complete' };
    }
    case 'error':
      return {
        ...next,
        status: 'error',
        error: { code: str(data.code) || 'error', message: str(data.message), detail: str(data.detail) || null }
      };
    default:
      return next;
  }
}

/** Steps still running when the answer ended show as done, so no spinner is left behind. */
export function isFinished(status: MessageStatus | string): boolean {
  return status !== 'streaming';
}

/** The steps that read data, for "Sources and steps" while streaming finished without a `sources` event. */
export function dataSteps(steps: IAiStep[]): IAiStep[] {
  return steps.filter((step) => step.row_count !== undefined && step.row_count !== null);
}
