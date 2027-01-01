/**
 * Roles (plan 07, 3.6 to 3.9): the rules behind the list, the role editor and the scopes dialog, kept apart
 * so they can be tested.
 */
import { Schemas } from '../../shared/api/client';
import { plural, sortRoles } from '../users/users-logic';

export type Role = Schemas['RoleOut'];
export type RoleDetail = Schemas['RoleDetailOut'];
export type Catalogue = Schemas['CatalogueOut'];
export type Scopes = Schemas['ScopesOut'];
export type ScopeItem = Schemas['ScopeItemOut'];

export const PAGE_SIZE = 12;

// ── The list (3.6) ──────────────────────────────────────────────────────────────────────────────

export type RoleCard = 'all' | 'own' | 'builtIn' | 'off';

export interface IRoleCounts {
  all: number;
  own: number;
  builtIn: number;
  off: number;
}

export function countRoles(roles: Role[]): IRoleCounts {
  return {
    all: roles.length,
    own: roles.filter((role) => !role.is_system).length,
    builtIn: roles.filter((role) => role.is_system).length,
    off: roles.filter((role) => !role.is_active).length
  };
}

/** The card filter, then the search on name and description; built-in roles first, then by name. */
export function filterRoles(roles: Role[], card: RoleCard, search: string): Role[] {
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const kept = roles.filter((role) => {
    if (card === 'own' && role.is_system) return false;
    if (card === 'builtIn' && !role.is_system) return false;
    if (card === 'off' && role.is_active) return false;
    const haystack = `${role.name} ${role.description ?? ''}`.toLowerCase();
    return words.every((word) => haystack.includes(word));
  });
  return sortRoles(kept);
}

export function memberCountText(count: number | null | undefined): string {
  return plural(count ?? 0, 'member');
}

/** "1 member has this role." / "3 members have this role." */
export function holdersText(count: number | null | undefined): string {
  const n = count ?? 0;
  return `${plural(n, 'member')} ${n === 1 ? 'has' : 'have'} this role.`;
}

// ── Scope summaries ─────────────────────────────────────────────────────────────────────────────

export const SCOPE_KINDS = [
  { kind: 'database', one: 'source', many: 'sources', tab: 'Sources' },
  { kind: 'dataset', one: 'dataset', many: 'datasets', tab: 'Datasets' },
  { kind: 'chart', one: 'chart', many: 'charts', tab: 'Charts' },
  { kind: 'dashboard', one: 'board', many: 'boards', tab: 'Boards' }
] as const;

export type ScopeKind = (typeof SCOPE_KINDS)[number]['kind'];

/** "2 sources, 1 board": the kinds that have items, in the fixed order. */
export function scopeCountsText(counts: Partial<Record<string, number>>, keepZero = false): string {
  return SCOPE_KINDS.filter((kind) => keepZero || (counts[kind.kind] ?? 0) > 0)
    .map((kind) => {
      const n = counts[kind.kind] ?? 0;
      return `${n.toLocaleString()} ${n === 1 ? kind.one : kind.many}`;
    })
    .join(', ');
}

/** The line under a custom role's subtitle (3.8.2). */
export function scopeLine(summary: Record<string, number> | null | undefined): string {
  const text = summary ? scopeCountsText(summary) : '';
  return text ? `Limited to ${text}` : 'Reaches everything of each kind it has rights to';
}

// ── The rights grid (3.7) ───────────────────────────────────────────────────────────────────────

export interface IRight {
  id: number;
  key: string;
  label: string;
  description: string;
  /** Faded with a pill: the workspace switched its feature off, or the plan doesn't include it. */
  off: 'workspace' | 'plan' | null;
}

export interface IRightGroup {
  key: string;
  title: string;
  rights: IRight[];
  /** The whole group's feature is switched off for the workspace (the grey note under its header). */
  switchedOff: boolean;
}

/** AI Connectors keeps one right usable while the server is off: the one that turns it on (3.7.2). */
const STAYS_ON = new Set(['mcp.mcp.manage']);

/** The catalogue as the editor's 15 groups, in the server's order. */
export function rightGroups(catalogue: Catalogue): IRightGroup[] {
  return catalogue.modules.map((module) => {
    const rights = module.submodules.flatMap((submodule) =>
      submodule.permissions.map((permission): IRight => {
        const workspaceOff =
          (permission.workspace_off || submodule.workspace_off || module.workspace_off) &&
          !STAYS_ON.has(permission.key);
        return {
          id: permission.id,
          key: permission.key,
          label: permission.editor_label,
          description: permission.editor_description,
          off: workspaceOff ? 'workspace' : permission.plan_off ? 'plan' : null
        };
      })
    );
    return { key: module.key, title: module.editor_title, rights, switchedOff: module.workspace_off };
  });
}

export const OFF_PILL: Record<'workspace' | 'plan', string> = {
  workspace: 'Off in this workspace',
  plan: 'Not in your plan'
};

/** The grey note under a switched-off group. AI connectors gets its own sentence, as the name is plural. */
export function switchedOffNote(group: IRightGroup): string {
  if (group.key === 'mcp') {
    return "This workspace has AI connectors switched off, so these rights do nothing until they're back on. The choices are kept.";
  }
  return `${group.title} is switched off for this workspace, so these rights have no effect until it's back on. The choices are kept.`;
}

/** Groups and rights whose label, key or description holds the text; empty groups drop out. */
export function searchRights(groups: IRightGroup[], search: string): IRightGroup[] {
  const text = search.trim().toLowerCase();
  if (!text) return groups;
  return groups
    .map((group) => ({
      ...group,
      rights: group.rights.filter((right) =>
        `${right.label} ${right.key} ${right.description}`.toLowerCase().includes(text)
      )
    }))
    .filter((group) => group.rights.length > 0);
}

export type GroupState = 'none' | 'some' | 'all';

export function groupState(group: IRightGroup, selected: ReadonlySet<number>): GroupState {
  const ticked = group.rights.filter((right) => selected.has(right.id)).length;
  if (ticked === 0) return 'none';
  return ticked === group.rights.length ? 'all' : 'some';
}

/** The group checkbox: ticks every right of the group, or clears them all when every one is ticked already. */
export function toggleGroup(group: IRightGroup, selected: ReadonlySet<number>): Set<number> {
  const next = new Set(selected);
  if (groupState(group, selected) === 'all') group.rights.forEach((right) => next.delete(right.id));
  else group.rights.forEach((right) => next.add(right.id));
  return next;
}

export function toggleRight(id: number, selected: ReadonlySet<number>): Set<number> {
  const next = new Set(selected);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

/** "0/3" beside a group: ticked over all, whatever the search shows. */
export function groupCounter(group: IRightGroup, all: IRightGroup[], selected: ReadonlySet<number>): string {
  const full = all.find((item) => item.key === group.key) ?? group;
  const ticked = full.rights.filter((right) => selected.has(right.id)).length;
  return `${ticked}/${full.rights.length}`;
}

/** The two columns of the masonry grid, filled across (left, right, left, ...) so the groups read row by row. */
export function twoColumns<T>(items: T[]): [T[], T[]] {
  return [items.filter((_, index) => index % 2 === 0), items.filter((_, index) => index % 2 === 1)];
}

export function rightsSelectedText(count: number): string {
  return `${plural(count, 'right')} selected`;
}

// ── The role form ───────────────────────────────────────────────────────────────────────────────

export const RESERVED_NAMES = ['admin', 'member'];

/** Name rules (3.7): 2 to 80 characters, not a built-in name, unique ignoring case. */
export function roleNameProblem(name: string, roles: Role[], ownId: number | null = null): string | null {
  const text = name.trim();
  if (text.length === 0) return 'This field is required.';
  if (text.length < 2 || text.length > 80) return 'Use 2 to 80 characters.';
  const lower = text.toLowerCase();
  if (RESERVED_NAMES.includes(lower)) return 'A role with this name already exists.';
  const taken = roles.some((role) => role.id !== ownId && role.name.toLowerCase() === lower);
  return taken ? 'A role with this name already exists.' : null;
}

export function descriptionProblem(description: string): string | null {
  return description.trim().length > 300 ? 'Use 300 characters or fewer.' : null;
}

export interface IRoleDraft {
  name: string;
  description: string;
  isActive: boolean;
  rights: ReadonlySet<number>;
}

export function sameRights(a: ReadonlySet<number>, b: ReadonlySet<number>): boolean {
  return a.size === b.size && [...a].every((id) => b.has(id));
}

export function draftChanged(draft: IRoleDraft, saved: IRoleDraft): boolean {
  return (
    draft.name.trim() !== saved.name.trim() ||
    draft.description.trim() !== saved.description.trim() ||
    draft.isActive !== saved.isActive ||
    !sameRights(draft.rights, saved.rights)
  );
}

export function draftOf(role: RoleDetail): IRoleDraft {
  return {
    name: role.name,
    description: role.description ?? '',
    isActive: role.is_active,
    rights: new Set(role.permission_ids)
  };
}

export const EMPTY_DRAFT: IRoleDraft = { name: '', description: '', isActive: true, rights: new Set() };

// ── Scopes dialog (3.9) ─────────────────────────────────────────────────────────────────────────

export interface IScopeOption {
  id: number;
  name: string;
  /** The small grey line: connection type, the dataset's database, the chart's dataset, the dashboard's owner. */
  detail: string;
  /** The parent it flows down from, for the greyed ticks: a dataset's database, a chart's dataset. */
  parent: { kind: ScopeKind; id: number } | null;
}

export type ScopeSelection = Record<ScopeKind, Set<number>>;

export function emptySelection(): ScopeSelection {
  return { database: new Set(), dataset: new Set(), chart: new Set(), dashboard: new Set() };
}

export function selectionOf(items: { resource_type: string; resource_id: number }[]): ScopeSelection {
  const selection = emptySelection();
  items.forEach((item) => {
    if (item.resource_type in selection) selection[item.resource_type as ScopeKind].add(item.resource_id);
  });
  return selection;
}

export function selectionItems(selection: ScopeSelection): { resource_type: ScopeKind; resource_id: number }[] {
  return SCOPE_KINDS.flatMap(({ kind }) =>
    [...selection[kind]].sort((a, b) => a - b).map((id) => ({ resource_type: kind, resource_id: id }))
  );
}

/**
 * Items reached through a ticked parent, with the parent's name: a database reaches its datasets, a dataset
 * its charts. (Boards are reached through the charts they show; the server works those out on save.)
 */
export function reachedThrough(
  selection: ScopeSelection,
  options: Record<ScopeKind, IScopeOption[]>
): Map<string, string> {
  const via = new Map<string, string>();
  const nameOf = (kind: ScopeKind, id: number): string =>
    options[kind].find((option) => option.id === id)?.name ?? `#${id}`;
  // Datasets under a ticked database.
  const datasetVia = new Map<number, string>();
  options.dataset.forEach((option) => {
    if (option.parent?.kind === 'database' && selection.database.has(option.parent.id)) {
      datasetVia.set(option.id, nameOf('database', option.parent.id));
    }
  });
  datasetVia.forEach((name, id) => via.set(`dataset:${id}`, name));
  // Charts on a ticked (or reached) dataset.
  options.chart.forEach((option) => {
    if (option.parent?.kind !== 'dataset') return;
    const parentId = option.parent.id;
    if (selection.dataset.has(parentId)) via.set(`chart:${option.id}`, nameOf('dataset', parentId));
    else if (datasetVia.has(parentId)) via.set(`chart:${option.id}`, datasetVia.get(parentId) ?? '');
  });
  return via;
}

export function selectionSummary(selection: ScopeSelection): string {
  const counts = Object.fromEntries(SCOPE_KINDS.map(({ kind }) => [kind, selection[kind].size]));
  return `${scopeCountsText(counts, true)} selected`;
}

export function searchOptions(options: IScopeOption[], search: string): IScopeOption[] {
  const text = search.trim().toLowerCase();
  if (!text) return options;
  return options.filter((option) => `${option.name} ${option.detail}`.toLowerCase().includes(text));
}
