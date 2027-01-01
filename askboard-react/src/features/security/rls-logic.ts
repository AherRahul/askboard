/**
 * The Access rules page's rules that need no screen (plan 07, sections 3.11 to 3.13): which rules the search,
 * filter and sort show, how a row reads (status, the chips under APPLIED TO, the two-line date), the
 * condition builder's "+ Add", the variables inserted at the cursor, the Security Health sentence and the
 * "Test as a member" summary line.
 */

/** The fields of a policy the list needs (the API's PolicyOut has them all). */
export interface IPolicyRow {
  id: number;
  name: string;
  policy_type: string;
  status: string;
  is_valid: boolean;
  invalid_reason?: string | null;
  condition?: string | null;
  hidden_columns?: string[] | null;
  applies_to_everyone: boolean;
  targets: { type: string; id: number; name: string }[];
  dataset: { id: number; name: string };
  updated_at: string;
}

export type PolicyType = 'rls' | 'cls';
export type StatusFilter = 'all' | 'active' | 'draft' | 'broken';
export type SortKey = 'modified' | 'name' | 'dataset';
export type RowStatus = 'active' | 'draft' | 'broken';

export const PAGE_SIZE = 10;

export const FILTER_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'active', label: 'Active' },
  { value: 'draft', label: 'Draft' },
  { value: 'broken', label: "Can't be applied" }
];

export const SORT_OPTIONS: { value: SortKey; label: string }[] = [
  { value: 'modified', label: 'Last Modified' },
  { value: 'name', label: 'Name' },
  { value: 'dataset', label: 'Dataset' }
];

export const TYPE_OPTIONS: { value: PolicyType; label: string }[] = [
  { value: 'rls', label: 'Row-level rule' },
  { value: 'cls', label: 'Column-level rule' }
];

// The two status labels keep the long dash the product shows (plan 3.12, field 4).
export const STATUS_OPTIONS: { value: 'draft' | 'active'; label: string }[] = [
  { value: 'draft', label: 'Draft - not enforced' },
  { value: 'active', label: 'Active - enforced' }
];

export const VARIABLES = ['${user.email}', '${user.id}', '${user.name}', '${user.roles}'];

// ── The list ────────────────────────────────────────────────────────────────────────────────────

/** "Can't be applied" wins over the saved status: an active rule that can't be applied lets nothing through. */
export function rowStatus(policy: Pick<IPolicyRow, 'status' | 'is_valid'>): RowStatus {
  if (!policy.is_valid) return 'broken';
  return policy.status === 'active' ? 'active' : 'draft';
}

/** Who a policy covers, in words: for the search, the chips' tooltip and the dialog. */
export function coveredNames(policy: Pick<IPolicyRow, 'applies_to_everyone' | 'targets'>): string[] {
  return [...(policy.applies_to_everyone ? ['Everyone'] : []), ...policy.targets.map((target) => target.name)];
}

/** Search matches the name, the dataset and who it covers (plan 3.11), case ignored. */
export function matchesSearch(policy: IPolicyRow, query: string): boolean {
  const wanted = query.trim().toLowerCase();
  if (!wanted) return true;
  const haystack = [policy.name, policy.dataset.name, ...coveredNames(policy)].join('\n').toLowerCase();
  return haystack.includes(wanted);
}

export function matchesFilter(policy: IPolicyRow, filter: StatusFilter): boolean {
  return filter === 'all' || rowStatus(policy) === filter;
}

const byText = (a: string, b: string): number => a.localeCompare(b, undefined, { sensitivity: 'base' });

/** Newest change first, or A to Z by name or dataset (then by name). */
export function sortPolicies<T extends IPolicyRow>(policies: T[], sort: SortKey): T[] {
  const sorted = [...policies];
  if (sort === 'name') sorted.sort((a, b) => byText(a.name, b.name) || a.id - b.id);
  else if (sort === 'dataset') sorted.sort((a, b) => byText(a.dataset.name, b.dataset.name) || byText(a.name, b.name));
  else sorted.sort((a, b) => b.updated_at.localeCompare(a.updated_at) || b.id - a.id);
  return sorted;
}

/** What the table shows: one type, then the search and the status filter, sorted. */
export function visiblePolicies<T extends IPolicyRow>(
  policies: T[],
  { type, filter, query, sort }: { type: PolicyType; filter: StatusFilter; query: string; sort: SortKey }
): T[] {
  return sortPolicies(
    policies.filter((p) => p.policy_type === type && matchesFilter(p, filter) && matchesSearch(p, query)),
    sort
  );
}

/** Two letters for a name ("Regional analyst" -> "RA", "admin" -> "AD"). */
export function initialsOf(name: string): string {
  const words = name
    .trim()
    .split(/[\s._@-]+/)
    .filter(Boolean);
  if (words.length === 0) return '?';
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

export interface IChip {
  key: string;
  label: string;
  title: string;
}

/** The chips under APPLIED TO: "Everyone", then initials per role or member; empty means "Nobody". */
export function appliedChips(policy: Pick<IPolicyRow, 'applies_to_everyone' | 'targets'>, max = 4): IChip[] {
  const chips: IChip[] = policy.applies_to_everyone ? [{ key: 'everyone', label: 'Everyone', title: 'Everyone' }] : [];
  for (const target of policy.targets) {
    chips.push({ key: `${target.type}-${target.id}`, label: initialsOf(target.name), title: target.name });
  }
  if (chips.length <= max) return chips;
  const rest = chips.slice(max - 1);
  return [
    ...chips.slice(0, max - 1),
    { key: 'more', label: `+${rest.length}`, title: rest.map((chip) => chip.title).join(', ') }
  ];
}

/** The line under the name: the condition, or "Hides: a, b" for a column rule. */
export function ruleSummary(policy: Pick<IPolicyRow, 'policy_type' | 'condition' | 'hidden_columns'>): string {
  if (policy.policy_type === 'cls') return `Hides: ${(policy.hidden_columns ?? []).join(', ')}`;
  return (policy.condition ?? '').replace(/\s+/g, ' ').trim();
}

const two = (value: number): string => String(value).padStart(2, '0');

/** LAST MODIFIED in the browser's time: ["2026-11-15", "15:07"]. */
export function modifiedParts(iso: string): [string, string] {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return ['', ''];
  const day = `${when.getFullYear()}-${two(when.getMonth() + 1)}-${two(when.getDate())}`;
  return [day, `${two(when.getHours())}:${two(when.getMinutes())}`];
}

/**
 * The table footer: which rules this page shows, "11-20 of 23 rules" ("1-1 of 1 rules" too, kept
 * plural), like the other lists. The search card above already says "{n} of {total} rules", so the footer
 * gives the page's range rather than the same count again.
 */
export function showingText(page: number, total: number, pageSize = PAGE_SIZE): string {
  if (total <= 0) return '0-0 of 0 rules';
  const from = Math.min((page - 1) * pageSize + 1, total);
  return `${from}-${Math.min(page * pageSize, total)} of ${total} rules`;
}

export function pageOf<T>(items: T[], page: number, size = PAGE_SIZE): T[] {
  return items.slice((page - 1) * size, page * size);
}

// ── Security Health ─────────────────────────────────────────────────────────────────────────────

/** "{n} of {total} dataset is covered by an active rule that works." (singular when the total is 1). */
export function healthSentence(protectedCount: number, total: number): string {
  return `${protectedCount} of ${total} ${total === 1 ? 'dataset is' : 'datasets are'} covered by an active rule that works.`;
}

// ── The condition builder (3.12) ────────────────────────────────────────────────────────────────

export const OPERATORS = [
  '=',
  '<>',
  '<',
  '<=',
  '>',
  '>=',
  'IN',
  'NOT IN',
  'LIKE',
  'ILIKE',
  'BETWEEN',
  'IS NULL',
  'IS NOT NULL'
] as const;
export type Operator = (typeof OPERATORS)[number];

/** IS NULL and IS NOT NULL take no value; BETWEEN takes two. */
export function valueCount(operator: Operator): 0 | 1 | 2 {
  if (operator === 'IS NULL' || operator === 'IS NOT NULL') return 0;
  return operator === 'BETWEEN' ? 2 : 1;
}

/** A column as a condition writes it: bare when it can be, otherwise in double quotes. */
export function columnRef(name: string): string {
  return /^[a-z_][a-z0-9_]*$/.test(name) ? name : `"${name.replace(/"/g, '""')}"`;
}

/** One value: numbers, variables, TRUE/FALSE/NULL and already-quoted text stay; other text is quoted. */
export function valueRef(raw: string): string {
  const value = raw.trim();
  if (/^-?\d+(\.\d+)?$/.test(value)) return value;
  if (/^\$\{\s*user\.(email|id|name|roles)\s*\}$/.test(value)) return value;
  if (/^(true|false|null)$/i.test(value)) return value.toUpperCase();
  if (value.length >= 2 && value.startsWith("'") && value.endsWith("'")) return value;
  return `'${value.replace(/'/g, "''")}'`;
}

/** Split "Europe, Africa" into values, keeping quoted text (with its commas) whole. */
export function splitList(raw: string): string[] {
  const out: string[] = [];
  let current = '';
  let quoted = false;
  for (const char of raw) {
    if (char === "'") quoted = !quoted;
    if (char === ',' && !quoted) {
      out.push(current);
      current = '';
    } else current += char;
  }
  out.push(current);
  return out.map((part) => part.trim()).filter(Boolean);
}

/** The piece "+ Add" appends, or null while a needed value is missing. */
export function buildCondition(column: string, operator: Operator, value = '', second = ''): string | null {
  if (!column) return null;
  const ref = columnRef(column);
  const count = valueCount(operator);
  if (count === 0) return `${ref} ${operator}`;
  if (!value.trim() || (count === 2 && !second.trim())) return null;
  if (count === 2) return `${ref} BETWEEN ${valueRef(value)} AND ${valueRef(second)}`;
  if (operator === 'IN' || operator === 'NOT IN') {
    const items = splitList(value);
    if (items.length === 0) return null;
    return `${ref} ${operator} (${items.map(valueRef).join(', ')})`;
  }
  return `${ref} ${operator} ${valueRef(value)}`;
}

/** The textarea after "+ Add": joined with " AND " when it isn't empty. */
export function appendCondition(text: string, piece: string): string {
  const current = text.trim();
  return current ? `${current} AND ${piece}` : piece;
}

/** `insert` put in place of the selection; returns the new text and where the cursor goes. */
export function insertAt(text: string, start: number, end: number, insert: string): { text: string; cursor: number } {
  const from = Math.max(0, Math.min(start, text.length));
  const to = Math.max(from, Math.min(end, text.length));
  return { text: text.slice(0, from) + insert + text.slice(to), cursor: from + insert.length };
}

/**
 * How many members the dialog's choice covers today: everyone, or members picked by name plus members holding a
 * picked role (the options list members with their role names; role names are unique in a workspace).
 */
export function coveredCount(
  everyone: boolean,
  targets: { type: string; id: number }[],
  roles: { id: number; name: string }[],
  members: { id: number; roles: string[] }[]
): number {
  if (everyone) return members.length;
  const userIds = new Set(targets.filter((t) => t.type === 'user').map((t) => t.id));
  const roleIds = new Set(targets.filter((t) => t.type === 'role').map((t) => t.id));
  const roleNames = new Set(roles.filter((role) => roleIds.has(role.id)).map((role) => role.name));
  return members.filter((member) => userIds.has(member.id) || member.roles.some((name) => roleNames.has(name))).length;
}

/** The helper under "Applies to". */
export function coverageHelp(everyone: boolean, chosen: number, covered: number | null): string {
  if (!everyone && chosen === 0) return 'No one yet. A draft applies to nobody until you pick who it covers.';
  if (covered === null) return '';
  return `Covers ${covered} ${covered === 1 ? 'member' : 'members'} now.`;
}

/** The editor's error line; an unknown column gets "Did you mean ...?" when there's a close one. */
export function conditionMessage(error: { message: string; suggestion?: string | null } | null | undefined): string {
  if (!error) return '';
  return error.suggestion ? `${error.message} Did you mean "${error.suggestion}"?` : error.message;
}

// ── Test as a member ────────────────────────────────────────────────────────────────────────────

/** "{n} rows of {total} · as {name} · rules applied: {names}". */
export function previewSummary(reply: {
  visible_rows: number;
  total_rows: number;
  user: { name: string };
  applied_policies: { name: string }[];
}): string {
  const rules = reply.applied_policies.map((policy) => policy.name).join(', ') || 'none';
  const rows = reply.visible_rows === 1 ? 'row' : 'rows';
  return `${reply.visible_rows.toLocaleString()} ${rows} of ${reply.total_rows.toLocaleString()} · as ${reply.user.name} · rules applied: ${rules}`;
}

// ── Who's covered (3.13) ────────────────────────────────────────────────────────────────────────

export function coverageFooter(total: number, members: number): string {
  return `${total} of ${members} ${members === 1 ? 'member is' : 'members are'} limited`;
}
