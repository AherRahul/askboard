/**
 * Verified answers' rules (plan 08, 3.20, 3.21 and 4.14), kept apart from the tab so they can be tested: what an
 * answer applies to as one select value, the counter, the edit's request and the "Run SQL" result line.
 */
import type { Schemas } from '../../shared/api/client';

export type VerifiedAnswer = Schemas['VerifiedAnswerOut'];
export type VerifiedRun = Schemas['VerifiedAnswerRunOut'];

export const PAGE_SIZE = 20;
export const QUESTION_MIN = 5;
export const QUESTION_MAX = 300;
export const NOTE_MAX = 1000;

export const ENTER_QUESTION = 'Enter the question.';
export const CHOOSE_TARGET = 'Choose a dataset or source.';
export const ENTER_SQL = 'Enter the SQL.';

// ── Applies to ──────────────────────────────────────────────────────────────────────────────────

export interface ITarget {
  type: 'dataset' | 'connection';
  id: number;
}

/** "dataset:12" or "connection:3": one value for the grouped select. */
export const targetValue = (target: ITarget): string => `${target.type}:${target.id}`;

export function parseTarget(value: string): ITarget | null {
  const match = /^(dataset|connection):(\d+)$/.exec(value);
  return match ? { type: match[1] as ITarget['type'], id: Number(match[2]) } : null;
}

/** The request's two target fields: exactly one is set. */
export function targetFields(target: ITarget | null): { dataset_id: number | null; connection_id: number | null } {
  return {
    dataset_id: target?.type === 'dataset' ? target.id : null,
    connection_id: target?.type === 'connection' ? target.id : null
  };
}

// ── The list ────────────────────────────────────────────────────────────────────────────────────

/** "1 of 1 verified". */
export const countText = (verified: number, total: number): string =>
  `${verified.toLocaleString()} of ${total.toLocaleString()} verified`;

// ── The dialog ──────────────────────────────────────────────────────────────────────────────────

export interface IAnswerForm {
  question: string;
  target: ITarget | null;
  sql: string;
  note: string;
  verified: boolean;
  /** Whether the person ticked or unticked "Mark as verified" (otherwise new SQL clears it on the server). */
  verifiedTouched: boolean;
}

export function formFrom(answer: VerifiedAnswer | null): IAnswerForm {
  if (!answer) return { question: '', target: null, sql: '', note: '', verified: false, verifiedTouched: false };
  return {
    question: answer.question,
    target: { type: answer.applies_to.type === 'connection' ? 'connection' : 'dataset', id: answer.applies_to.id },
    sql: answer.sql,
    note: answer.note ?? '',
    verified: answer.is_verified,
    verifiedTouched: false
  };
}

/** The checks the dialog runs before it sends (the server runs them again, with the SQL rules). */
export function formProblems(form: IAnswerForm): Record<string, string> {
  const problems: Record<string, string> = {};
  const question = form.question.trim();
  if (question.length < QUESTION_MIN || question.length > QUESTION_MAX) problems.question = ENTER_QUESTION;
  if (!form.target) problems.applies_to = CHOOSE_TARGET;
  if (!form.sql.trim()) problems.sql = ENTER_SQL;
  if (form.note.length > NOTE_MAX) problems.note = `Keep the note under ${NOTE_MAX.toLocaleString()} characters.`;
  return problems;
}

/** Whether the SQL or what it applies to changed (that clears "Verified" until someone verifies it again). */
export function queryChanged(form: IAnswerForm, answer: VerifiedAnswer | null): boolean {
  if (!answer) return false;
  const target = formFrom(answer).target;
  return form.sql.trim() !== answer.sql.trim() || form.target?.type !== target?.type || form.target?.id !== target?.id;
}

/** POST /verified-answers. */
export function createBody(form: IAnswerForm, canVerify: boolean): Schemas['VerifiedAnswerIn'] {
  return {
    question: form.question.trim(),
    sql: form.sql,
    note: form.note.trim() || null,
    ...targetFields(form.target),
    is_verified: canVerify && form.verified
  };
}

/** PATCH /verified-answers/{id}: every field; "Mark as verified" only when the person changed it. */
export function patchBody(form: IAnswerForm): Schemas['VerifiedAnswerPatch'] {
  return {
    question: form.question.trim(),
    sql: form.sql,
    note: form.note.trim() || null,
    ...targetFields(form.target),
    ...(form.verifiedTouched ? { is_verified: form.verified } : {})
  };
}

/** Under the editor after "Run SQL": "5 rows" (and that there are more). */
export function runSummary(run: Pick<VerifiedRun, 'row_count' | 'truncated'>): string {
  const rows = `${run.row_count} ${run.row_count === 1 ? 'row' : 'rows'}`;
  return run.truncated ? `${rows} (first ${run.row_count} shown)` : rows;
}

/** A result cell as text (null as an empty cell). */
export function cellText(value: unknown): string {
  if (value === null || value === undefined) return '';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}
