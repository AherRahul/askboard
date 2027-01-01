/**
 * The Python editor's script tabs and what the browser keeps (plan 11, 3.8 and 5.7).
 *
 *   pythonlab:{org}:{user}          the tabs: code, saved script link, environment, last job; the form's fold
 *   pythonlab:{org}:{user}:inputs   the staged DataFrames (shared by every tab and run)
 *
 * Pure functions over plain objects, so the rules have unit tests (tabs-logic.test.ts); use-python-tabs.ts holds
 * them in React and writes them back.
 */
import { IStagedFrame, ROW_LIMIT, STARTER_SCRIPT } from './pythonlab-logic';

/** More tabs than this and the toolbar stops being usable. */
export const MAX_TABS = 20;

export interface IPyTab {
  id: string;
  title: string;
  code: string;
  /** The saved script this tab holds, and the version it was opened at or last saved as. */
  scriptId: number | null;
  scriptVersion: number | null;
  /** The code as last saved or opened, to tell unsaved changes apart. */
  savedCode: string | null;
  /** The runtime environment chosen for this tab; null uses the workspace default. */
  environmentId: number | null;
  /** The last run, so a reload shows its results again. */
  lastJobId: string | null;
}

export interface IPyTabsState {
  tabs: IPyTab[];
  activeId: string;
  /** The "Add a SQL DataFrame" card is folded (3.3). */
  formCollapsed: boolean;
}

export function tabsKey(organizationId: number, userId: number): string {
  return `pythonlab:${organizationId}:${userId}`;
}

export function inputsKey(organizationId: number, userId: number): string {
  return `pythonlab:${organizationId}:${userId}:inputs`;
}

let counter = 0;

/** A tab id unique in this browser: time plus a counter. */
export function newTabId(): string {
  counter += 1;
  return `py-${Date.now().toString(36)}-${counter.toString(36)}`;
}

/** "Python 1", "Python 2"...: the lowest number no tab uses (3.8). */
export function nextTitle(tabs: Pick<IPyTab, 'title'>[]): string {
  const used = new Set(tabs.map((tab) => tab.title));
  let n = 1;
  while (used.has(`Python ${n}`)) n += 1;
  return `Python ${n}`;
}

export function makeTab(fields: Partial<IPyTab> & Pick<IPyTab, 'title'>): IPyTab {
  return {
    id: newTabId(),
    code: STARTER_SCRIPT,
    scriptId: null,
    scriptVersion: null,
    savedCode: null,
    environmentId: null,
    lastJobId: null,
    ...fields
  };
}

export function initialState(): IPyTabsState {
  const tab = makeTab({ title: 'Python 1' });
  return { tabs: [tab], activeId: tab.id, formCollapsed: false };
}

export function activeTab(state: IPyTabsState): IPyTab {
  return state.tabs.find((tab) => tab.id === state.activeId) ?? state.tabs[0];
}

/** A new tab (the starter script unless `fields` say otherwise), made active. Past MAX_TABS nothing changes. */
export function addTab(state: IPyTabsState, fields: Partial<IPyTab> = {}): IPyTabsState {
  if (state.tabs.length >= MAX_TABS) return state;
  const tab = makeTab({ title: nextTitle(state.tabs), ...fields });
  return { ...state, tabs: [...state.tabs, tab], activeId: tab.id };
}

/** Close a tab; the one before it (or the next) becomes active. The last tab can't be closed. */
export function closeTab(state: IPyTabsState, id: string): IPyTabsState {
  if (state.tabs.length <= 1) return state;
  const index = state.tabs.findIndex((tab) => tab.id === id);
  if (index < 0) return state;
  const tabs = state.tabs.filter((tab) => tab.id !== id);
  const activeId = state.activeId === id ? tabs[Math.max(0, index - 1)].id : state.activeId;
  return { ...state, tabs, activeId };
}

export function updateTab(state: IPyTabsState, id: string, patch: Partial<IPyTab>): IPyTabsState {
  return { ...state, tabs: state.tabs.map((tab) => (tab.id === id ? { ...tab, ...patch } : tab)) };
}

/** A renamed title: trimmed, at most 80 characters; empty keeps the old one. */
export function cleanTitle(title: string, fallback: string): string {
  const text = title.replace(/\s+/g, ' ').trim().slice(0, 80);
  return text || fallback;
}

/** The tab holds the untouched starter script and no saved script (a saved script may open in it, 3.16). */
export function isUntouched(tab: Pick<IPyTab, 'code' | 'scriptId'>): boolean {
  return tab.scriptId === null && (tab.code === STARTER_SCRIPT || tab.code.trim() === '');
}

/** A saved script's tab whose code changed since it was saved or opened (closing it asks first, 3.8). */
export function hasUnsavedChanges(tab: Pick<IPyTab, 'scriptId' | 'savedCode' | 'code'>): boolean {
  return tab.scriptId !== null && tab.savedCode !== null && tab.code !== tab.savedCode;
}

const str = (value: unknown): string | null => (typeof value === 'string' ? value : null);
const num = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/** The stored tabs, or null when the value is missing or not ours. */
export function parseTabs(raw: string | null): IPyTabsState | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<IPyTabsState> | null;
    if (!value || !Array.isArray(value.tabs)) return null;
    const tabs: IPyTab[] = [];
    for (const item of value.tabs.slice(0, MAX_TABS) as unknown[]) {
      if (!item || typeof item !== 'object') continue;
      const tab = item as Record<string, unknown>;
      const id = str(tab.id);
      const title = str(tab.title);
      const code = str(tab.code);
      if (!id || !title || code === null) continue;
      tabs.push({
        id,
        title,
        code,
        scriptId: num(tab.scriptId),
        scriptVersion: num(tab.scriptVersion),
        savedCode: str(tab.savedCode),
        environmentId: num(tab.environmentId),
        lastJobId: str(tab.lastJobId)
      });
    }
    if (tabs.length === 0) return null;
    const activeId = tabs.some((tab) => tab.id === value.activeId) ? (value.activeId as string) : tabs[0].id;
    return { tabs, activeId, formCollapsed: value.formCollapsed === true };
  } catch {
    return null;
  }
}

/** The stored staged frames; anything malformed is dropped. */
export function parseInputs(raw: string | null): IStagedFrame[] {
  if (!raw) return [];
  try {
    const value = JSON.parse(raw) as unknown;
    if (!Array.isArray(value)) return [];
    const frames: IStagedFrame[] = [];
    for (const item of value) {
      if (!item || typeof item !== 'object') continue;
      const frame = item as Record<string, unknown>;
      const alias = str(frame.alias);
      const connectionId = num(frame.connection_id);
      const sql = str(frame.sql);
      if (!alias || connectionId === null || !sql || frames.some((other) => other.alias === alias)) continue;
      const columns = Array.isArray(frame.columns)
        ? frame.columns.filter((c): c is string => typeof c === 'string')
        : [];
      frames.push({
        alias,
        type: 'sql',
        connection_id: connectionId,
        connection_name: str(frame.connection_name) ?? '',
        schema: str(frame.schema),
        sql,
        row_limit: num(frame.row_limit) ?? ROW_LIMIT,
        ...(columns.length ? { columns } : {})
      });
    }
    return frames;
  } catch {
    return [];
  }
}

/**
 * A saved script's inputs merged into the staged list: the ones whose name isn't staged yet are added (3.16).
 * `names` gives the connection name of an id, for the item's source line.
 */
export function mergeInputs(
  staged: IStagedFrame[],
  inputs: unknown,
  names: (connectionId: number) => string
): IStagedFrame[] {
  const incoming = parseInputs(JSON.stringify(Array.isArray(inputs) ? inputs : []));
  const next = [...staged];
  for (const frame of incoming) {
    if (next.some((item) => item.alias === frame.alias)) continue;
    next.push({ ...frame, connection_name: frame.connection_name || names(frame.connection_id) });
  }
  return next;
}
