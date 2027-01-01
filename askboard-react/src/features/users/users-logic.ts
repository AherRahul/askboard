/**
 * Team & roles (plan 07, 3.1): the rules behind the page, kept apart so they can be tested.
 *
 * The page loads up to 100 members, 100 open invitations and 100 roles, then counts, searches, sorts and
 * pages them in the browser, so each change is instant. Members and invitations share one table, so both become
 * a `UserRow` here.
 */
import { Schemas } from '../../shared/api/client';
import { pageCount, pageRange } from '../../shared/utils/paging';
import { fullName } from '../../shared/utils/people';

export type Member = Schemas['MemberItemOut'];
export type MemberDetail = Schemas['MemberDetailOut'];
export type Invitation = Schemas['InvitationOut'];
export type Role = Schemas['RoleOut'];
export type Access = Schemas['MemberAccessOut'];
export type CreatedUser = Schemas['CreatedUserOut'];
export type InvitationCreated = Schemas['InvitationCreatedOut'];

export const PAGE_SIZE = 10;

// ── Rows ────────────────────────────────────────────────────────────────────────────────────────

export type RowStatus = 'active' | 'inactive' | 'pending' | 'expired';

interface IRowBase {
  key: string;
  /** The bold line: a member's full name, or an invitation's email. */
  name: string;
  email: string;
  roles: { id: number; name: string }[];
  status: RowStatus;
  /** Joined (members) or invited (invitations), ISO. */
  date: string;
}

export interface IMemberRow extends IRowBase {
  kind: 'member';
  member: Member;
}

export interface IInviteRow extends IRowBase {
  kind: 'invite';
  invite: Invitation;
}

export type UserRow = IMemberRow | IInviteRow;

export function memberRow(member: Member): IMemberRow {
  return {
    kind: 'member',
    key: `m${member.id}`,
    name: fullName(member) || member.email,
    email: member.email,
    roles: member.roles,
    status: member.is_active ? 'active' : 'inactive',
    date: member.joined_at,
    member
  };
}

export function inviteRow(invite: Invitation): IInviteRow {
  return {
    kind: 'invite',
    key: `i${invite.id}`,
    name: invite.email,
    email: invite.email,
    roles: invite.role ? [invite.role] : [],
    // The pending list also carries invitations past their date, reported as "expired".
    status: invite.status === 'expired' ? 'expired' : 'pending',
    date: invite.created_at,
    invite
  };
}

// ── Count cards and chips ───────────────────────────────────────────────────────────────────────

export type StatusChip = 'all' | 'active' | 'inactive' | 'pending';

export const STATUS_CHIPS: { value: StatusChip; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Sign-in off' },
  { value: 'pending', label: 'Pending' }
];

export interface ICounts {
  members: number;
  active: number;
  inactive: number;
  pending: number;
}

/** MEMBERS counts active and sign-in off members; PENDING INVITES is the pending call's total. */
export function countUsers(members: Member[], pendingTotal: number): ICounts {
  const active = members.filter((member) => member.is_active).length;
  return { members: members.length, active, inactive: members.length - active, pending: pendingTotal };
}

// ── Search, filter, sort ────────────────────────────────────────────────────────────────────────

export type SortKey = 'newest' | 'oldest' | 'name' | '-name';

export const SORTS: { value: SortKey; label: string }[] = [
  { value: 'newest', label: 'Newest first' },
  { value: 'oldest', label: 'Oldest first' },
  { value: 'name', label: 'Name A to Z' },
  { value: '-name', label: 'Name Z to A' }
];

export function isSortKey(value: string): value is SortKey {
  return SORTS.some((sort) => sort.value === value);
}

export interface IUserFilter {
  search: string;
  status: StatusChip;
  sort: SortKey;
}

function matches(row: UserRow, words: string[]): boolean {
  const haystack = `${row.name} ${row.email} ${row.roles.map((role) => role.name).join(' ')}`.toLowerCase();
  return words.every((word) => haystack.includes(word));
}

function inChip(row: UserRow, status: StatusChip): boolean {
  if (status === 'all') return true;
  if (status === 'pending') return row.kind === 'invite';
  return row.kind === 'member' && row.status === status;
}

/** The rows the table shows, in order: chip first, then the search (name, email, role names), then the sort. */
export function filterRows(rows: UserRow[], filter: IUserFilter): UserRow[] {
  const words = filter.search.toLowerCase().split(/\s+/).filter(Boolean);
  const kept = rows.filter((row) => inChip(row, filter.status) && matches(row, words));
  const byName = (a: UserRow, b: UserRow): number => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' });
  const byDate = (a: UserRow, b: UserRow): number => a.date.localeCompare(b.date);
  const compare: Record<SortKey, (a: UserRow, b: UserRow) => number> = {
    newest: (a, b) => byDate(b, a) || byName(a, b),
    oldest: (a, b) => byDate(a, b) || byName(a, b),
    name: (a, b) => byName(a, b) || byDate(b, a),
    '-name': (a, b) => byName(b, a) || byDate(b, a)
  };
  return [...kept].sort(compare[filter.sort]);
}

// ── Paging ──────────────────────────────────────────────────────────────────────────────────────

export interface IPage<T> {
  items: T[];
  page: number;
  pages: number;
  from: number;
  to: number;
  total: number;
}

/** One page of a list; a page past the end falls back to the last one (after a row leaves the list). */
export function pageOf<T>(items: T[], page: number, size = PAGE_SIZE): IPage<T> {
  const pages = pageCount(size, items.length);
  const current = Math.min(Math.max(1, page), pages);
  const range = pageRange(current, size, items.length);
  return { items: items.slice((current - 1) * size, current * size), page: current, pages, ...range };
}

/** "1-10 of 12 members"; the noun follows the list ("roles" on the Roles page). */
export function showingText(page: IPage<unknown>, noun: string): string {
  return `${page.from}-${page.to} of ${page.total} ${noun}`;
}

// ── Roles in pickers ────────────────────────────────────────────────────────────────────────────

/** Built-in roles first (admin, then member), then the workspace's own by name. */
export function sortRoles<T extends { name: string; is_system: boolean }>(roles: T[]): T[] {
  const builtIn = (name: string): number => (name === 'admin' ? 0 : name === 'member' ? 1 : 2);
  return [...roles].sort((a, b) => {
    if (a.is_system !== b.is_system) return a.is_system ? -1 : 1;
    if (a.is_system) return builtIn(a.name) - builtIn(b.name);
    return a.name.localeCompare(b.name, undefined, { sensitivity: 'base' });
  });
}

/** The roles Create user and Invite offer: switched-on ones, built-in first. The server checks the granting rule. */
export function assignableRoles(roles: Role[]): Role[] {
  return sortRoles(roles.filter((role) => role.is_active));
}

/** The role a new person gets unless someone picks another: "member" when there is one. */
export function defaultRoleId(roles: Role[]): number | null {
  const member = roles.find((role) => role.is_system && role.name === 'member');
  return member?.id ?? roles[0]?.id ?? null;
}

// ── Small formatting ────────────────────────────────────────────────────────────────────────────

/** "21 Dec 2026" in the browser's own order and month names. */
export function shortDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count.toLocaleString()} ${count === 1 ? one : many}`;
}

/** Name and email checks shared by the dialogs, before anything goes to the server. */
export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function emailProblem(email: string): string | null {
  return EMAIL_RE.test(email.trim()) ? null : 'Enter a valid email address.';
}

export function nameProblem(name: string): string | null {
  const length = name.trim().length;
  if (length === 0) return 'This field is required.';
  return length > 200 ? 'Use 200 characters or fewer.' : null;
}

// ── Check their access (3.1.3) ──────────────────────────────────────────────────────────────────

export type ReachKind = 'database' | 'dataset' | 'chart' | 'dashboard';

export const REACH_KINDS: { kind: ReachKind; one: string; many: string }[] = [
  { kind: 'database', one: 'source', many: 'sources' },
  { kind: 'dataset', one: 'dataset', many: 'datasets' },
  { kind: 'chart', one: 'chart', many: 'charts' },
  { kind: 'dashboard', one: 'board', many: 'boards' }
];

export interface IReachItem {
  id: number;
  name: string;
  /** "database:12" when it was reached through a scoped parent; its own "chart:5" when scoped itself. */
  via: string;
}

/** The access reply's reach for one kind: everything, nothing (no right to read it), or a list of items. */
export type ReachOf = { mode: 'all' } | { mode: 'none' } | { mode: 'some'; items: IReachItem[] };

export function reachOf(reach: Record<string, unknown>, kind: ReachKind): ReachOf {
  const value = reach[kind];
  if (value === 'all') return { mode: 'all' };
  if (!Array.isArray(value) || value.length === 0) return { mode: 'none' };
  const items = value.filter(
    (item): item is IReachItem =>
      typeof item === 'object' && item !== null && typeof (item as IReachItem).id === 'number'
  );
  return items.length ? { mode: 'some', items } : { mode: 'none' };
}

/** "through Sales DB" for an item reached via its parent; nothing when it was scoped itself. */
export function viaText(item: IReachItem, kind: ReachKind, names: Map<string, string>): string | null {
  if (!item.via || item.via === `${kind}:${item.id}`) return null;
  const name = names.get(item.via);
  const [parentKind] = item.via.split(':');
  const parent = REACH_KINDS.find((item) => item.kind === parentKind)?.one ?? parentKind;
  return `through ${name ?? `a ${parent}`}`;
}
