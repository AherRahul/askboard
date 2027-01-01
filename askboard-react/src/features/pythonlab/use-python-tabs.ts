/**
 * The script tabs and the staged DataFrames, held in React and kept in localStorage per workspace and member
 * (plan 11, 3.8, 4.2 and 5.7): `pythonlab:{org}:{user}` and `pythonlab:{org}:{user}:inputs`. Typing is written a
 * moment after it stops, and anything pending is written when the page goes away.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { IStagedFrame } from './pythonlab-logic';
import { forgetTab } from './run-store';
import {
  activeTab,
  addTab,
  closeTab,
  initialState,
  inputsKey,
  IPyTab,
  IPyTabsState,
  parseInputs,
  parseTabs,
  tabsKey,
  updateTab
} from './tabs-logic';

const SAVE_DELAY_MS = 300;

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // storage full or blocked: everything still works for this visit
  }
}

/** Keep `value` in localStorage under `key`: shortly after each change, and at once when the page goes away. */
function usePersist(key: string, value: unknown): void {
  const latest = useRef(value);
  latest.current = value;
  useEffect(() => {
    const timer = window.setTimeout(() => write(key, value), SAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [key, value]);
  useEffect(() => {
    const flush = (): void => write(key, latest.current);
    window.addEventListener('pagehide', flush);
    return () => {
      window.removeEventListener('pagehide', flush);
      flush();
    };
  }, [key]);
}

export interface IPyTabs {
  state: IPyTabsState;
  active: IPyTab;
  select: (id: string) => void;
  add: (fields?: Partial<IPyTab>) => IPyTab;
  close: (id: string) => void;
  update: (id: string, patch: Partial<IPyTab>) => void;
  setFormCollapsed: (collapsed: boolean) => void;
}

export function usePythonTabs(organizationId: number, userId: number): IPyTabs {
  const key = tabsKey(organizationId, userId);
  const [state, setState] = useState<IPyTabsState>(() => parseTabs(read(key)) ?? initialState());
  const latest = useRef(state);
  latest.current = state;
  usePersist(key, state);

  const select = useCallback((id: string) => setState((current) => ({ ...current, activeId: id })), []);

  const add = useCallback((fields: Partial<IPyTab> = {}) => {
    const next = addTab(latest.current, fields);
    latest.current = next;
    setState(next);
    return activeTab(next);
  }, []);

  const close = useCallback((id: string) => {
    forgetTab(id);
    setState((current) => closeTab(current, id));
  }, []);

  const update = useCallback(
    (id: string, patch: Partial<IPyTab>) => setState((current) => updateTab(current, id, patch)),
    []
  );

  const setFormCollapsed = useCallback(
    (formCollapsed: boolean) => setState((current) => ({ ...current, formCollapsed })),
    []
  );

  const active = useMemo(() => activeTab(state), [state]);
  return { state, active, select, add, close, update, setFormCollapsed };
}

export interface IStagedList {
  frames: IStagedFrame[];
  set: (frames: IStagedFrame[]) => void;
  add: (frame: IStagedFrame) => void;
  replace: (alias: string, frame: IStagedFrame) => void;
  remove: (alias: string) => void;
}

/** The staged DataFrames: shared by every tab and run on the page (3.5). */
export function useStaged(organizationId: number, userId: number): IStagedList {
  const key = inputsKey(organizationId, userId);
  const [frames, setFrames] = useState<IStagedFrame[]>(() => parseInputs(read(key)));
  usePersist(key, frames);

  const add = useCallback((frame: IStagedFrame) => setFrames((current) => [...current, frame]), []);
  const replace = useCallback(
    (alias: string, frame: IStagedFrame) =>
      setFrames((current) => current.map((item) => (item.alias === alias ? frame : item))),
    []
  );
  const remove = useCallback(
    (alias: string) => setFrames((current) => current.filter((item) => item.alias !== alias)),
    []
  );
  return { frames, set: setFrames, add, replace, remove };
}
