/**
 * The "Fires when" builder's rules (plan 10, 3.5.2, 3.5.3, 4.3 and 4.4), kept apart from the dialog so they can be
 * tested: the quantifier and operator lists, how a comparison row compiles to the condition language, and how a typed
 * condition is read back into rows when the person switches back to "Build it from the columns instead".
 *
 * The builder only ever writes text in the condition language; the server parses and checks it again (4.3).
 */

// ── Rows ────────────────────────────────────────────────────────────────────────────────────────

export type Quantifier =
  'any' | 'sum' | 'avg' | 'min' | 'max' | 'count' | 'count_distinct' | 'first' | 'last' | 'row_count';

export type Operator =
  '>' | '<' | '>=' | '<=' | '=' | '!=' | 'in' | 'between' | 'contains' | 'starts_with' | 'is_null' | 'is_not_null';

export type Join = 'and' | 'or';

/** One comparison row, as the builder shows it and as `condition.rows` saves it (plan 5.1). */
export interface IConditionRow {
  /** null on the first row; "and" or "or" on the rows after it. */
  join: Join | null;
  quantifier: Quantifier;
  column: string;
  op: Operator;
  value: string;
  /** The upper end of "is between". */
  value2?: string;
}

/**
 * What `condition` holds on an alert (plan 5.1, ours): the compiled text, the mode the dialog was in, the rows. A type
 * rather than an interface, so it fits the API body's plain object.
 */
export type ICondition = {
  expression: string;
  mode: 'builder' | 'text';
  rows: IConditionRow[];
};

/** A column the builder offers: its name, and whether its values are numbers (they stay bare when compiled). */
export interface IColumnChoice {
  name: string;
  numeric: boolean;
}

// ── Option lists (3.5.2) ────────────────────────────────────────────────────────────────────────

export const QUANTIFIERS: { value: Quantifier; label: string }[] = [
  { value: 'any', label: "Any row's" },
  { value: 'sum', label: 'Total' },
  { value: 'avg', label: 'Average' },
  { value: 'min', label: 'Minimum' },
  { value: 'max', label: 'Maximum' },
  { value: 'count', label: 'Count of' },
  { value: 'count_distinct', label: 'Distinct count of' },
  { value: 'first', label: 'First' },
  { value: 'last', label: 'Last' },
  { value: 'row_count', label: 'Number of rows' }
];

export const OPERATORS: { value: Operator; label: string }[] = [
  { value: '>', label: 'is above' },
  { value: '<', label: 'is below' },
  { value: '>=', label: 'is at least' },
  { value: '<=', label: 'is at most' },
  { value: '=', label: 'is' },
  { value: '!=', label: 'is not' },
  { value: 'in', label: 'is one of' },
  { value: 'between', label: 'is between' },
  { value: 'contains', label: 'contains' },
  { value: 'starts_with', label: 'starts with' },
  { value: 'is_null', label: 'is empty' },
  { value: 'is_not_null', label: 'is not empty' }
];

export const JOINS: { value: Join; label: string }[] = [
  { value: 'and', label: 'and' },
  { value: 'or', label: 'or' }
];

/** Operators that take no value ("is empty", "is not empty"). */
export function needsValue(op: Operator): boolean {
  return op !== 'is_null' && op !== 'is_not_null';
}

/** "Number of rows" counts the rows, so it has no column. */
export function needsColumn(quantifier: Quantifier): boolean {
  return quantifier !== 'row_count';
}

/** The row "+ Add a comparison" adds: "Any row's" on the first column, "is above", no value yet. */
export function newRow(columns: IColumnChoice[], first: boolean): IConditionRow {
  return { join: first ? null : 'and', quantifier: 'any', column: columns[0]?.name ?? '', op: '>', value: '' };
}

// ── Compiling (4.4) ─────────────────────────────────────────────────────────────────────────────

/** Words of the condition language a bare column name can't be (they are written in double quotes instead). */
const RESERVED = new Set([
  'and',
  'or',
  'not',
  'in',
  'between',
  'like',
  'is',
  'null',
  'true',
  'false',
  'row_count',
  'select',
  'from',
  'where',
  'group',
  'order',
  'by',
  'case',
  'when',
  'then',
  'else',
  'end',
  'as'
]);

const PLAIN_NAME = /^[A-Za-z_][A-Za-z0-9_]*$/;
const NUMBER = /^[-+]?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?$/;

/** A column name as the condition language writes it: bare when it can be, else in double quotes. */
export function columnText(name: string): string {
  if (PLAIN_NAME.test(name) && !RESERVED.has(name.toLowerCase())) return name;
  return `"${name.replace(/"/g, '""')}"`;
}

/** Text in single quotes, with a quote inside written twice. */
export function quoteText(value: string): string {
  return `'${value.replace(/'/g, "''")}'`;
}

/** Totals that are always a number, whatever the column holds. */
const NUMERIC_TOTALS = new Set<Quantifier>(['sum', 'avg', 'count', 'count_distinct', 'row_count']);

/**
 * One value as the condition language writes it: a number stays bare when the compared thing is numeric (a numeric
 * column, or a total that always is), true and false stay bare, anything else is quoted (4.4). A column of unknown
 * type (no source picked) keeps a number bare too.
 */
export function valueText(raw: string, numeric: boolean | null): string {
  const value = raw.trim();
  if (NUMBER.test(value) && numeric !== false) return String(value).replace(/^\+/, '');
  if (/^(true|false)$/i.test(value) && numeric !== true) return value.toLowerCase();
  return quoteText(value);
}

/** The left side of a comparison: the column, a total of it, or `row_count`. */
export function leftText(row: Pick<IConditionRow, 'quantifier' | 'column'>): string {
  if (row.quantifier === 'row_count') return 'row_count';
  const column = columnText(row.column);
  return row.quantifier === 'any' ? column : `${row.quantifier}(${column})`;
}

/** Whether a row has everything it needs to be compiled (an unfinished row is left out of the line). */
export function rowComplete(row: IConditionRow): boolean {
  if (needsColumn(row.quantifier) && !row.column.trim()) return false;
  if (!needsValue(row.op)) return true;
  if (!row.value.trim()) return false;
  if (row.op === 'between' && !(row.value2 ?? '').trim()) return false;
  if (row.op === 'in' && splitList(row.value).length === 0) return false;
  return true;
}

/** "a, b , c" as ["a", "b", "c"]. */
function splitList(value: string): string[] {
  return value
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean);
}

/**
 * Whether the compared thing is numeric: a total that always is a number, else the column's type (null when the
 * builder doesn't know the column, for example with no source picked).
 */
function numericFor(row: IConditionRow, columns: IColumnChoice[]): boolean | null {
  if (NUMERIC_TOTALS.has(row.quantifier)) return true;
  const column = columns.find((item) => item.name.toLowerCase() === row.column.toLowerCase());
  return column ? column.numeric : null;
}

/** One complete row as text, without its join word. */
export function compileRow(row: IConditionRow, columns: IColumnChoice[] = []): string {
  const left = leftText(row);
  const numeric = numericFor(row, columns);
  switch (row.op) {
    case 'is_null':
      return `${left} is null`;
    case 'is_not_null':
      return `${left} is not null`;
    case 'in':
      return `${left} in (${splitList(row.value)
        .map((value) => valueText(value, numeric))
        .join(', ')})`;
    case 'between':
      return `${left} between ${valueText(row.value, numeric)} and ${valueText(row.value2 ?? '', numeric)}`;
    case 'contains':
      return `${left} like ${quoteText(`%${row.value.trim()}%`)}`;
    case 'starts_with':
      return `${left} like ${quoteText(`${row.value.trim()}%`)}`;
    default:
      return `${left} ${row.op} ${valueText(row.value, numeric)}`;
  }
}

/**
 * The rows as one condition: complete rows joined with their "and" / "or" in order, no parentheses (4.4). Unfinished
 * rows are left out, so the line shows only what would be saved; '' when nothing is complete.
 */
export function compileRows(rows: IConditionRow[], columns: IColumnChoice[] = []): string {
  const parts: string[] = [];
  for (const row of rows) {
    if (!rowComplete(row)) continue;
    const text = compileRow(row, columns);
    parts.push(parts.length === 0 ? text : `${row.join ?? 'and'} ${text}`);
  }
  return parts.join(' ');
}

// ── Reading typed text back into rows (3.5.3) ───────────────────────────────────────────────────

type Token =
  | { kind: 'word'; text: string }
  | { kind: 'name'; text: string }
  | { kind: 'number'; text: string }
  | { kind: 'string'; text: string }
  | { kind: 'op'; text: string }
  | { kind: 'punct'; text: string };

/** The typed condition as tokens, or null when it holds something the builder can't read at all. */
function tokenize(text: string): Token[] | null {
  const tokens: Token[] = [];
  let index = 0;
  while (index < text.length) {
    const char = text[index];
    if (/\s/.test(char)) {
      index += 1;
      continue;
    }
    if (char === "'") {
      let value = '';
      index += 1;
      let closed = false;
      while (index < text.length) {
        if (text[index] === "'") {
          if (text[index + 1] === "'") {
            value += "'";
            index += 2;
            continue;
          }
          closed = true;
          index += 1;
          break;
        }
        value += text[index];
        index += 1;
      }
      if (!closed) return null;
      tokens.push({ kind: 'string', text: value });
      continue;
    }
    if (char === '"') {
      let value = '';
      index += 1;
      let closed = false;
      while (index < text.length) {
        if (text[index] === '"') {
          if (text[index + 1] === '"') {
            value += '"';
            index += 2;
            continue;
          }
          closed = true;
          index += 1;
          break;
        }
        value += text[index];
        index += 1;
      }
      if (!closed) return null;
      tokens.push({ kind: 'name', text: value });
      continue;
    }
    const two = text.slice(index, index + 2);
    if (['>=', '<=', '!=', '<>'].includes(two)) {
      tokens.push({ kind: 'op', text: two === '<>' ? '!=' : two });
      index += 2;
      continue;
    }
    if (['>', '<', '='].includes(char)) {
      tokens.push({ kind: 'op', text: char });
      index += 1;
      continue;
    }
    if (['(', ')', ','].includes(char)) {
      tokens.push({ kind: 'punct', text: char });
      index += 1;
      continue;
    }
    const number = /^[-+]?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?/.exec(text.slice(index));
    if (number) {
      tokens.push({ kind: 'number', text: number[0] });
      index += number[0].length;
      continue;
    }
    const word = /^[A-Za-z_][A-Za-z0-9_]*/.exec(text.slice(index));
    if (word) {
      tokens.push({ kind: 'word', text: word[0] });
      index += word[0].length;
      continue;
    }
    return null;
  }
  return tokens;
}

const FUNCTIONS = new Set<Quantifier>(['sum', 'avg', 'min', 'max', 'count', 'count_distinct', 'first', 'last']);

/**
 * The typed condition as builder rows, or null when the builder can't show it: parentheses that group, `not`, a
 * `like` that isn't "contains" or "starts with", column-to-column comparisons, arithmetic. '' gives no rows.
 */
export function parseCondition(text: string): IConditionRow[] | null {
  const tokens = tokenize(text);
  if (!tokens) return null;
  if (tokens.length === 0) return [];

  let position = 0;
  const peek = (): Token | undefined => tokens[position];
  const isWord = (token: Token | undefined, word: string): boolean =>
    token?.kind === 'word' && token.text.toLowerCase() === word;
  const isPunct = (token: Token | undefined, punct: string): boolean => token?.kind === 'punct' && token.text === punct;

  /** A value: a number, a quoted text, true or false. */
  const readValue = (): string | null => {
    const token = peek();
    if (!token) return null;
    if (token.kind === 'number' || token.kind === 'string') {
      position += 1;
      return token.text;
    }
    if (isWord(token, 'true') || isWord(token, 'false')) {
      position += 1;
      return token.text.toLowerCase();
    }
    return null;
  };

  /** The left side: a column, `fn(column)` or `row_count`. */
  const readLeft = (): Pick<IConditionRow, 'quantifier' | 'column'> | null => {
    const token = peek();
    if (!token) return null;
    if (token.kind === 'name') {
      position += 1;
      return { quantifier: 'any', column: token.text };
    }
    if (token.kind !== 'word') return null;
    const lower = token.text.toLowerCase();
    if (lower === 'row_count') {
      position += 1;
      return { quantifier: 'row_count', column: '' };
    }
    if (FUNCTIONS.has(lower as Quantifier) && isPunct(tokens[position + 1], '(')) {
      const inner = tokens[position + 2];
      if (!inner || (inner.kind !== 'word' && inner.kind !== 'name') || !isPunct(tokens[position + 3], ')')) {
        return null;
      }
      if (inner.kind === 'word' && RESERVED.has(inner.text.toLowerCase())) return null;
      position += 4;
      return { quantifier: lower as Quantifier, column: inner.text };
    }
    if (RESERVED.has(lower)) return null;
    position += 1;
    return { quantifier: 'any', column: token.text };
  };

  /** One comparison after its left side. */
  const readComparison = (): Omit<IConditionRow, 'join'> | null => {
    const left = readLeft();
    if (!left) return null;
    const token = peek();
    if (token?.kind === 'op') {
      position += 1;
      const value = readValue();
      if (value === null) return null;
      return { ...left, op: token.text as Operator, value };
    }
    if (isWord(token, 'is')) {
      position += 1;
      if (isWord(peek(), 'not')) {
        position += 1;
        if (!isWord(peek(), 'null')) return null;
        position += 1;
        return { ...left, op: 'is_not_null', value: '' };
      }
      if (!isWord(peek(), 'null')) return null;
      position += 1;
      return { ...left, op: 'is_null', value: '' };
    }
    if (isWord(token, 'in')) {
      position += 1;
      if (!isPunct(peek(), '(')) return null;
      position += 1;
      const values: string[] = [];
      for (;;) {
        const value = readValue();
        if (value === null || value.includes(',')) return null;
        values.push(value);
        if (isPunct(peek(), ',')) {
          position += 1;
          continue;
        }
        if (isPunct(peek(), ')')) {
          position += 1;
          break;
        }
        return null;
      }
      return { ...left, op: 'in', value: values.join(', ') };
    }
    if (isWord(token, 'between')) {
      position += 1;
      const low = readValue();
      if (low === null || !isWord(peek(), 'and')) return null;
      position += 1;
      const high = readValue();
      if (high === null) return null;
      return { ...left, op: 'between', value: low, value2: high };
    }
    if (isWord(token, 'like')) {
      position += 1;
      const pattern = peek();
      if (pattern?.kind !== 'string') return null;
      position += 1;
      const contains = /^%([^%_]*)%$/.exec(pattern.text);
      if (contains && contains[1]) return { ...left, op: 'contains', value: contains[1] };
      const starts = /^([^%_]+)%$/.exec(pattern.text);
      if (starts) return { ...left, op: 'starts_with', value: starts[1] };
      return null;
    }
    return null;
  };

  const rows: IConditionRow[] = [];
  let join: Join | null = null;
  for (;;) {
    const comparison = readComparison();
    if (!comparison) return null;
    rows.push({ join, ...comparison });
    if (position >= tokens.length) break;
    const next = peek();
    if (isWord(next, 'and') || isWord(next, 'or')) {
      join = (next as Token).text.toLowerCase() as Join;
      position += 1;
      continue;
    }
    return null;
  }
  return rows;
}

// ── The condition object the dialog keeps and saves ─────────────────────────────────────────────

/** The condition to save: `{}` while nothing is written, else the text, the mode and the rows. */
export function conditionBody(
  mode: 'builder' | 'text',
  rows: IConditionRow[],
  typed: string,
  columns: IColumnChoice[]
): ICondition | Record<string, never> {
  const expression = mode === 'builder' ? compileRows(rows, columns) : typed.trim();
  if (!expression && rows.length === 0) return {};
  return { expression, mode, rows: mode === 'builder' ? rows : [] };
}

/** A saved condition as the dialog's state: its mode, rows and typed text (older or odd shapes open as text). */
export function conditionState(condition: unknown): { mode: 'builder' | 'text'; rows: IConditionRow[]; typed: string } {
  const saved = (condition ?? {}) as Partial<ICondition>;
  const expression = typeof saved.expression === 'string' ? saved.expression : '';
  if (saved.mode === 'builder' && Array.isArray(saved.rows)) {
    return { mode: 'builder', rows: saved.rows, typed: expression };
  }
  if (!expression) return { mode: 'builder', rows: [], typed: '' };
  return { mode: 'text', rows: [], typed: expression };
}
