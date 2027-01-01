/**
 * The Data glossary page's rules (plan 08, 3.17 to 3.19 and 4.13), kept apart from the page so they can be tested:
 * the readiness card, the tables list's search and All / Done / Todo filter, the editor's draft and whether it
 * changed, the quick templates, the column filter, type pills and sample value chips.
 */
import type { Schemas } from '../../shared/api/client';

export type ContextTables = Schemas['DataContextTablesOut'];
export type ContextTableItem = Schemas['DataContextTableItem'];
export type ContextTable = Schemas['DataContextTableOut'];
export type ContextColumn = Schemas['DataContextColumnOut'];
export type Readiness = Schemas['DataContextReadinessOut'];

export const DESCRIPTION_MAX = 4000;
export const LABEL_MAX = 120;
export const MEANING_MAX = 1000;
/** The name shown for the connection's default schema: the API sends `schema: null`, and Postgres calls it "public". */
export const DEFAULT_SCHEMA_LABEL = 'public';

// ── The readiness cards ─────────────────────────────────────────────────────────────────────────

export type ReadinessTone = 'orange' | 'amber' | 'green';

export function readinessView(readiness: Readiness): { label: string; tone: ReadinessTone; note: string } {
  const note =
    readiness.total > 0 && readiness.need_context === 0
      ? 'All tables fully described'
      : `${readiness.need_context} table(s) need context`;
  switch (readiness.level) {
    case 'production_ready':
      return { label: 'Production Ready', tone: 'green', note };
    case 'partially_grounded':
      return { label: 'Partially Grounded', tone: 'amber', note };
    default:
      return { label: 'Needs Context', tone: 'orange', note };
  }
}

// ── The tables list ─────────────────────────────────────────────────────────────────────────────

export type TableFilter = 'all' | 'done' | 'todo';

/** A table's key in the page (the schema matters when the database has several). */
export const tableKey = (item: { schema: string | null; table: string }): string =>
  `${item.schema ?? ''}.${item.table}`;

export function tableCounts(tables: ContextTableItem[]): Record<TableFilter, number> {
  const done = tables.filter((t) => t.described).length;
  return { all: tables.length, done, todo: tables.length - done };
}

/** The list under the search and the filter tabs: names containing the text (case ignored). */
export function filterTables(tables: ContextTableItem[], search: string, filter: TableFilter): ContextTableItem[] {
  const text = search.trim().toLowerCase();
  return tables.filter(
    (t) =>
      (filter === 'all' || (filter === 'done' ? t.described : !t.described)) &&
      (!text || t.table.toLowerCase().includes(text) || (t.schema ?? '').toLowerCase().includes(text))
  );
}

// ── The editor's draft ──────────────────────────────────────────────────────────────────────────

export interface IColumnText {
  label: string;
  description: string;
}

export interface IDraft {
  description: string;
  columns: Record<string, IColumnText>;
}

export function draftFrom(table: ContextTable): IDraft {
  const columns: Record<string, IColumnText> = {};
  table.columns.forEach((column) => {
    columns[column.name] = { label: column.label ?? '', description: column.description ?? '' };
  });
  return { description: table.description ?? '', columns };
}

const same = (a: string, b: string): boolean => a.trim() === b.trim();

/** Whether the draft differs from what was saved (spaces at the ends don't count: the server trims them). */
export function isDirty(draft: IDraft, saved: IDraft): boolean {
  if (!same(draft.description, saved.description)) return true;
  return Object.entries(draft.columns).some(([name, text]) => {
    const before = saved.columns[name] ?? { label: '', description: '' };
    return !same(text.label, before.label) || !same(text.description, before.description);
  });
}

/**
 * The draft after the table was read again (Re-sync while editing): the new saved text, with the person's unsaved
 * edits kept where they still apply (columns that are gone take their edits with them).
 */
export function mergeDraft(nextSaved: IDraft, previousDraft: IDraft, previousSaved: IDraft): IDraft {
  const description = same(previousDraft.description, previousSaved.description)
    ? nextSaved.description
    : previousDraft.description;
  const columns: Record<string, IColumnText> = {};
  Object.entries(nextSaved.columns).forEach(([name, saved]) => {
    const edited = previousDraft.columns[name];
    const before = previousSaved.columns[name] ?? { label: '', description: '' };
    columns[name] = {
      label: edited && !same(edited.label, before.label) ? edited.label : saved.label,
      description: edited && !same(edited.description, before.description) ? edited.description : saved.description
    };
  });
  return { description, columns };
}

/** PUT .../context/tables/{table}: the description and every column's label and meaning. */
export function saveBody(draft: IDraft, schema: string | null): Schemas['DataContextSaveIn'] {
  return {
    schema,
    description: draft.description,
    columns: Object.entries(draft.columns).map(([name, text]) => ({
      name,
      label: text.label,
      description: text.description
    }))
  };
}

/** Documented = a business meaning (a label alone doesn't count, 4.13). */
export function documentedCount(draft: IDraft): number {
  return Object.values(draft.columns).filter((text) => text.description.trim() !== '').length;
}

export const percentOf = (part: number, total: number): number => (total > 0 ? Math.round((part * 100) / total) : 0);

/** The quick templates: each adds a new line at the end of the text. */
export const TEMPLATES = [
  { label: 'Granularity', text: 'Granularity: one row per ' },
  { label: 'Primary Key', text: 'Primary key: ' },
  { label: 'Business Rules', text: 'Business rules: ' }
];

export function appendTemplate(text: string, line: string): string {
  if (!text) return line;
  return text.endsWith('\n') ? `${text}${line}` : `${text}\n${line}`;
}

// ── The columns table ───────────────────────────────────────────────────────────────────────────

/** "Filter columns or types...": by name or type, case ignored. */
export function filterColumns(columns: ContextColumn[], text: string): ContextColumn[] {
  const wanted = text.trim().toLowerCase();
  if (!wanted) return columns;
  return columns.filter((c) => c.name.toLowerCase().includes(wanted) || c.type.toLowerCase().includes(wanted));
}

export type TypeTone = 'blue' | 'orange' | 'gray';

/** The type pill: text and numbers in blue, dates and times in orange, anything else grey. */
export function typeTone(type: string): TypeTone {
  const name = type.toUpperCase();
  if (/DATE|TIME/.test(name)) return 'orange';
  if (/CHAR|TEXT|STRING|INT|DOUBLE|FLOAT|DECIMAL|NUMERIC|REAL|NUMBER|SERIAL|MONEY/.test(name)) return 'blue';
  return 'gray';
}

/** SAMPLE VALUES: up to four chips and "+N more", the distinct count, or why there is none. */
export function sampleView(
  column: Pick<ContextColumn, 'is_pii' | 'values' | 'distinct_values'>,
  shown = 4
): { chips: string[]; more: string[]; text: string | null } {
  if (column.is_pii) return { chips: [], more: [], text: 'Not sampled (personal data)' };
  if (column.values) {
    const all = column.values.map((value) => (typeof value === 'string' ? value : JSON.stringify(value)));
    if (all.length === 0) return { chips: [], more: [], text: 'No values in the sample' };
    return { chips: all.slice(0, shown), more: all.slice(shown), text: null };
  }
  if (column.distinct_values !== null) {
    return { chips: [], more: [], text: `${column.distinct_values.toLocaleString()} distinct values` };
  }
  return { chips: [], more: [], text: null };
}
