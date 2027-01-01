/**
 * Tile data for a dashboard page (plan 05, 3.27 and section 7 "Lazy loading"): one batch call for the
 * visible tiles, the rest as they scroll into view.
 *
 * - Each tile registers its element; an IntersectionObserver says when it comes into view.
 * - Tiles that need data are queued and sent together 50 ms later, in one `POST .../data` with `tile_keys`.
 * - A tile needs data when the page state (filters, cross-filters, the editor's document) or its own
 *   signature (its chart or KPI settings) changed since it last loaded. Moving or resizing a tile doesn't.
 * - A reply for an older state is dropped; the tile keeps its last data while it reloads ("refreshing").
 * - `refresh(keys?)` re-runs tiles with `force_refresh` (the toolbar and the tile menu's "Refresh data").
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import type { DataIn, DataReply, TileData } from './dashboards-api';
import type { ITileState } from './tile';

export type DataFetcher = (body: DataIn, signal?: AbortSignal) => Promise<DataReply>;

export interface IIgnored {
  filter: string;
  tile: string;
}

export interface ITileData {
  tiles: Record<string, ITileState>;
  ignored: IIgnored[];
  /** a callback ref per tile key */
  register: (key: string) => (element: HTMLElement | null) => void;
  refresh: (keys?: string[]) => void;
}

const BATCH_MS = 50;

export function useTileData(
  fetcher: DataFetcher | null,
  /** filters, cross-filters, tz and (editor) document: everything but tile_keys and force_refresh */
  body: Omit<DataIn, 'tile_keys' | 'force_refresh'>,
  /** changes when the page state does */
  stateKey: string,
  /** tile key -> what its data depends on (chart id, KPI config) */
  signatures: Record<string, string>
): ITileData {
  const [tiles, setTiles] = useState<Record<string, ITileState>>({});
  const [ignored, setIgnored] = useState<IIgnored[]>([]);
  const visible = useRef(new Set<string>());
  const elements = useRef(new Map<string, HTMLElement>());
  const loadedFor = useRef(new Map<string, string>());
  const queue = useRef(new Set<string>());
  const forced = useRef(false);
  const timer = useRef<number | null>(null);
  const latest = useRef({ fetcher, body, stateKey, signatures });
  latest.current = { fetcher, body, stateKey, signatures };

  // Both read refs only, so they never change.
  const wantFor = useCallback(
    (key: string): string => `${latest.current.stateKey}|${latest.current.signatures[key] ?? ''}`,
    []
  );
  const needsLoad = useCallback((key: string): boolean => loadedFor.current.get(key) !== wantFor(key), [wantFor]);

  const flush = useCallback(() => {
    timer.current = null;
    const { fetcher: fetchNow, body: bodyNow } = latest.current;
    const keys = [...queue.current].filter((key) => key in latest.current.signatures);
    const force = forced.current;
    queue.current.clear();
    forced.current = false;
    if (!fetchNow || keys.length === 0) return;
    const wants = new Map(keys.map((key) => [key, wantFor(key)]));
    keys.forEach((key) => loadedFor.current.set(key, wants.get(key)!));
    setTiles((current) => {
      const next = { ...current };
      for (const key of keys) next[key] = { data: current[key]?.data, loading: true, refreshing: !!current[key]?.data };
      return next;
    });
    fetchNow({ ...bodyNow, tile_keys: keys, force_refresh: force })
      .then((reply) => {
        const byKey = new Map<string, TileData>(reply.tiles.map((tile) => [tile.key, tile]));
        setIgnored((current) => [
          ...current.filter((item) => !keys.includes(item.tile)),
          ...reply.ignored_filters.filter((item) => keys.includes(item.tile))
        ]);
        setTiles((current) => {
          const next = { ...current };
          for (const key of keys) {
            if (loadedFor.current.get(key) !== wants.get(key)) continue; // a newer request owns this tile
            const data = byKey.get(key);
            next[key] = { data: data ?? current[key]?.data, loading: false, refreshing: false };
          }
          return next;
        });
      })
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : "This chart couldn't load.";
        setTiles((current) => {
          const next = { ...current };
          for (const key of keys) {
            if (loadedFor.current.get(key) !== wants.get(key)) continue;
            loadedFor.current.delete(key); // try again next time it's needed
            next[key] = {
              loading: false,
              refreshing: false,
              data: {
                key,
                chart_id: null,
                tab: null,
                dataset_id: null,
                chart_type: null,
                status: 'error',
                columns: [],
                rows: [],
                metricFormats: {},
                row_count: 0,
                truncated: false,
                cached: false,
                filtered: false,
                error: { code: 'request_failed', message }
              }
            };
          }
          return next;
        });
      });
  }, [wantFor]);

  const enqueue = useCallback(
    (keys: Iterable<string>, force = false) => {
      for (const key of keys) queue.current.add(key);
      if (force) forced.current = true;
      if (timer.current === null) timer.current = window.setTimeout(flush, BATCH_MS);
    },
    [flush]
  );

  // The observer lives in an effect, not in render: React's StrictMode runs effects twice in development
  // (mount, clean up, mount), and an observer made once in render stayed disconnected after the clean-up,
  // so no tile ever loaded. Each mount makes its own and watches the tiles already registered.
  const observes = typeof IntersectionObserver !== 'undefined';
  const observer = useRef<IntersectionObserver | null>(null);
  useEffect(() => {
    if (!observes) return;
    const watcher = new IntersectionObserver(
      (entries) => {
        const due: string[] = [];
        for (const entry of entries) {
          const key = (entry.target as HTMLElement).dataset.tileKey;
          if (!key) continue;
          if (entry.isIntersecting) {
            visible.current.add(key);
            if (needsLoad(key)) due.push(key);
          } else visible.current.delete(key);
        }
        if (due.length) enqueue(due);
      },
      { rootMargin: '200px 0px' }
    );
    observer.current = watcher;
    for (const element of elements.current.values()) watcher.observe(element);
    const seen = visible.current; // the same Set for the hook's life
    return () => {
      watcher.disconnect();
      observer.current = null;
      seen.clear();
    };
  }, [observes, needsLoad, enqueue]);

  const registered = useRef(new Map<string, (element: HTMLElement | null) => void>());
  const register = useCallback(
    (key: string) => {
      let callback = registered.current.get(key);
      if (!callback) {
        callback = (element: HTMLElement | null) => {
          const previous = elements.current.get(key);
          if (previous && previous !== element) observer.current?.unobserve(previous);
          if (!element) {
            elements.current.delete(key);
            visible.current.delete(key);
            return;
          }
          element.dataset.tileKey = key;
          elements.current.set(key, element);
          if (observes) {
            // Before the first effect there is no observer yet: the effect watches it then.
            observer.current?.observe(element);
          } else {
            // No IntersectionObserver (tests): every tile counts as visible.
            visible.current.add(key);
            if (needsLoad(key)) enqueue([key]);
          }
        };
        registered.current.set(key, callback);
      }
      return callback;
    },
    [observes, needsLoad, enqueue]
  );

  // A new page state or a changed tile reloads the visible tiles now; the others when they scroll in.
  // `stateKey`, `signatureKey` and `fetcher` aren't read here (the refs carry them): they are what to react to.
  const signatureKey = JSON.stringify(signatures);
  useEffect(() => {
    const due = [...visible.current].filter(needsLoad);
    if (due.length) enqueue(due);
  }, [stateKey, signatureKey, enqueue, fetcher, needsLoad]);

  const refresh = useCallback(
    (keys?: string[]) => {
      const wanted = keys ?? Object.keys(latest.current.signatures);
      const now = wanted.filter((key) => visible.current.has(key));
      for (const key of wanted) if (!visible.current.has(key)) loadedFor.current.delete(key);
      if (now.length) enqueue(now, true);
    },
    [enqueue]
  );

  return { tiles, ignored, register, refresh };
}
