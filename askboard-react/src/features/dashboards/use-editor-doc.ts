/**
 * The editor's document state (plan 05, 3.7 and 3.21): the document being edited, the last saved one, and
 * undo / redo over this session's changes.
 *
 * - `change(fn, group?)` applies one edit. Edits with the same `group` within 800 ms make one undo step, so
 *   typing a title is one step, not one per key.
 * - Dirty means "differs from the last save"; undoing back to the saved document is clean again.
 */
import { useCallback, useRef, useState } from 'react';
import { IEditorDoc, sameDoc } from './dashboards-logic';

const MAX_UNDO = 100;
const GROUP_MS = 800;

interface IHistory {
  doc: IEditorDoc;
  saved: IEditorDoc;
  past: IEditorDoc[];
  future: IEditorDoc[];
}

export interface IEditorDocState {
  doc: IEditorDoc;
  saved: IEditorDoc;
  dirty: boolean;
  canUndo: boolean;
  canRedo: boolean;
  change: (fn: (doc: IEditorDoc) => IEditorDoc, group?: string) => void;
  undo: () => void;
  redo: () => void;
  /** a fresh load (or a discard): the document and its saved copy, no history */
  reset: (doc: IEditorDoc) => void;
  /** after a save: what was sent is the saved copy now (later edits stay dirty) */
  markSaved: (doc: IEditorDoc) => void;
}

export function useEditorDoc(initial: IEditorDoc): IEditorDocState {
  const [history, setHistory] = useState<IHistory>({ doc: initial, saved: initial, past: [], future: [] });
  const lastGroup = useRef<{ group: string; at: number } | null>(null);

  const change = useCallback((fn: (doc: IEditorDoc) => IEditorDoc, group?: string) => {
    const now = Date.now();
    const joins = !!group && lastGroup.current?.group === group && now - lastGroup.current.at < GROUP_MS;
    lastGroup.current = group ? { group, at: now } : null;
    setHistory((current) => {
      const next = fn(current.doc);
      if (next === current.doc || sameDoc(next, current.doc)) return current;
      const past = joins ? current.past : [...current.past, current.doc].slice(-MAX_UNDO);
      return { ...current, doc: next, past, future: [] };
    });
  }, []);

  const undo = useCallback(() => {
    lastGroup.current = null;
    setHistory((current) => {
      const previous = current.past[current.past.length - 1];
      if (!previous) return current;
      return { ...current, doc: previous, past: current.past.slice(0, -1), future: [current.doc, ...current.future] };
    });
  }, []);

  const redo = useCallback(() => {
    lastGroup.current = null;
    setHistory((current) => {
      const [next, ...rest] = current.future;
      if (!next) return current;
      return { ...current, doc: next, past: [...current.past, current.doc], future: rest };
    });
  }, []);

  const reset = useCallback((doc: IEditorDoc) => {
    lastGroup.current = null;
    setHistory({ doc, saved: doc, past: [], future: [] });
  }, []);

  const markSaved = useCallback((doc: IEditorDoc) => {
    setHistory((current) => ({ ...current, saved: doc }));
  }, []);

  return {
    doc: history.doc,
    saved: history.saved,
    dirty: !sameDoc(history.doc, history.saved),
    canUndo: history.past.length > 0,
    canRedo: history.future.length > 0,
    change,
    undo,
    redo,
    reset,
    markSaved
  };
}
