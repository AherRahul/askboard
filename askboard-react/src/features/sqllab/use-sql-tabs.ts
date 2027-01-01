/**
 * The query tabs (plan 02, 3.3 and 4.10): kept in localStorage per person and workspace
 * (`sqllab:{org}:{user}`), so they're still there tomorrow. Typing is saved a moment after it stops,
 * and anything pending is written when the page goes away.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { forgetTab } from './run-store';
import {
  activeTab,
  addTab,
  closeTab,
  initialState,
  ISqlTab,
  ITabsState,
  parseStored,
  storageKey,
  updateTab
} from './sqllab-logic';

const SAVE_DELAY_MS = 300;

function readStored(key: string): ITabsState {
  try {
    return parseStored(window.localStorage.getItem(key)) ?? initialState();
  } catch {
    return initialState();
  }
}

function writeStored(key: string, state: ITabsState): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(state));
  } catch {
    // storage full or blocked: the tabs still work for this visit
  }
}

export interface ISqlTabs {
  state: ITabsState;
  active: ISqlTab;
  select: (id: string) => void;
  add: (fields?: Partial<ISqlTab>) => ISqlTab;
  close: (id: string) => void;
  update: (id: string, patch: Partial<ISqlTab>) => void;
  setPanelHeight: (height: number | null) => void;
}

export function useSqlTabs(organizationId: number, userId: number): ISqlTabs {
  const key = storageKey(organizationId, userId);
  const [state, setState] = useState<ITabsState>(() => readStored(key));
  const latest = useRef(state);
  latest.current = state;

  // Save shortly after the last change; write at once when the page is hidden or the SQL editor closes.
  useEffect(() => {
    const timer = window.setTimeout(() => writeStored(key, state), SAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [key, state]);
  useEffect(() => {
    const flush = (): void => writeStored(key, latest.current);
    window.addEventListener('pagehide', flush);
    return () => {
      window.removeEventListener('pagehide', flush);
      flush();
    };
  }, [key]);

  const select = useCallback((id: string) => setState((current) => ({ ...current, activeId: id })), []);

  const add = useCallback((fields: Partial<ISqlTab> = {}) => {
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
    (id: string, patch: Partial<ISqlTab>) => setState((current) => updateTab(current, id, patch)),
    []
  );

  const setPanelHeight = useCallback(
    (panelHeight: number | null) => setState((current) => ({ ...current, panelHeight })),
    []
  );

  const active = useMemo(() => activeTab(state), [state]);
  return { state, active, select, add, close, update, setPanelHeight };
}
