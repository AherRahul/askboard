/**
 * TV playback (plan 06, 3.15): the TV's boards, full screen, a tab at a time, without anyone signed in.
 *
 * - The playlist call is the heartbeat (every minute): a pause, an edit or a new order arrive with it.
 * - Each tab stays the playlist's page time; a tab taller than the screen plays part by part.
 * - Numbers are read at most every "Read new numbers every" minutes: tile replies are kept per tile, a page
 *   shown again within that time draws from them, and the page on screen re-reads when the time comes.
 * - Offline: the TV keeps playing what it has and says from when the numbers are.
 * - 401 (removed, or another TV connected): back to a code. 409 tv_needs_setup: the member who chose the
 *   boards left; the TV waits until someone saves them again.
 */
import { CSSProperties, ReactElement, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { DashboardBoard } from '../dashboards/dashboard-board';
import type { DataIn, DataReply, TileData } from '../dashboards/dashboards-api';
import { useBrowserZone } from '../dashboards/dashboard-view-page';
import type { IPageState } from '../dashboards/dashboards-logic';
import type { OptionsFetcher } from '../dashboards/filter-bar';
import { themeOf, themeStyle } from '../dashboards/themes';
import { FIRST_TAB } from '../dashboards/view-parts';
import { fetchPlaylist, fetchTvData, TvPlaylist } from './tv-api';
import { nextStep, partsOf, tvPages } from './tv-logic';

const HEARTBEAT_MS = 60_000;
const NO_STATE: IPageState = { filters: {}, cross: [] };
const NEEDS_SETUP = 'This TV needs someone to choose its boards again.';
// A TV has no filter bar: the board gets none to draw, and the server runs every filter at its default.
const noOptions: OptionsFetcher = () => Promise.reject(new Error('A TV has no filters to pick.'));

interface ICached {
  at: number;
  tile: TileData;
}

function useClock(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 15_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

export function TvPlayback({ token, onRevoked }: { token: string; onRevoked: () => void }): ReactElement {
  const [playlist, setPlaylist] = useState<TvPlaylist | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [beatFailed, setBeatFailed] = useState(false);
  const [dataFailed, setDataFailed] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const cache = useRef(new Map<string, ICached>());
  const tz = useBrowserZone();
  const now = useClock();

  // The heartbeat.
  useEffect(() => {
    let stopped = false;
    const beat = (): void => {
      fetchPlaylist(token)
        .then((next) => {
          if (stopped) return;
          setPlaylist(next);
          setNeedsSetup(false);
          setBeatFailed(false);
        })
        .catch((error: unknown) => {
          if (stopped) return;
          if (error instanceof ApiError && error.status === 401) onRevoked();
          else if (error instanceof ApiError && error.code === 'tv_needs_setup') setNeedsSetup(true);
          else setBeatFailed(true);
        });
    };
    beat();
    const timer = window.setInterval(beat, HEARTBEAT_MS);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [token, onRevoked]);

  const refreshMs = (playlist?.screen.refresh_minutes ?? 5) * 60_000;
  const dashboards = useMemo(() => playlist?.dashboards ?? [], [playlist]);
  const pages = useMemo(() => tvPages(dashboards), [dashboards]);

  // Where the TV is: a page (dashboard and tab) and a part of it.
  const [at, setAt] = useState({ page: 0, part: 0 });
  const [parts, setParts] = useState(1);
  const page = pages[at.page] ?? pages[0];
  const item = page ? dashboards[page.dashboard] : undefined;
  const playing = Boolean(playlist?.screen.is_enabled && item);

  // A shorter playlist (an edit) restarts from the top.
  useEffect(() => {
    if (at.page >= pages.length) setAt({ page: 0, part: 0 });
  }, [at.page, pages.length]);

  // The page timer.
  const pageMs = (playlist?.screen.page_seconds ?? 30) * 1000;
  useEffect(() => {
    if (!playing || (pages.length <= 1 && parts <= 1)) return;
    const timer = window.setTimeout(() => setAt((current) => nextStep(current, parts, pages.length)), pageMs);
    return () => window.clearTimeout(timer);
  }, [at, parts, pages.length, pageMs, playing]);

  // Tile replies kept per tile; a call within the refresh time is answered from them, and a failed call too.
  const dashboardId = item?.id ?? 0;
  const fetcher = useCallback(
    async (body: DataIn, signal?: AbortSignal): Promise<DataReply> => {
      const keys = body.tile_keys ?? [];
      const kept = keys.map((key) => cache.current.get(`${dashboardId}:${key}`));
      const reply = (tiles: TileData[]): DataReply => ({
        applied_filters: {},
        ignored_filters: [],
        tz: body.tz ?? tz,
        generated_at: new Date().toISOString(),
        tiles
      });
      const allKept = keys.length > 0 && kept.every((entry): entry is ICached => Boolean(entry));
      if (allKept && !body.force_refresh && kept.every((entry) => Date.now() - entry!.at < refreshMs)) {
        return reply(kept.map((entry) => entry!.tile));
      }
      try {
        const fresh = await fetchTvData(token, dashboardId, body, signal);
        const stamp = Date.now();
        for (const tile of fresh.tiles) cache.current.set(`${dashboardId}:${tile.key}`, { at: stamp, tile });
        setUpdatedAt(new Date(stamp));
        setDataFailed(false);
        return fresh;
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) onRevoked();
        if (error instanceof ApiError && error.status === 0) setDataFailed(true);
        if (allKept) return reply(kept.map((entry) => entry!.tile));
        throw error;
      }
    },
    [dashboardId, refreshMs, token, tz, onRevoked]
  );

  // The page on screen reads new numbers when the refresh time comes.
  const refreshRef = useRef<((keys?: string[]) => void) | null>(null);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => refreshRef.current?.(), refreshMs);
    return () => window.clearInterval(timer);
  }, [playing, refreshMs]);

  // A tab taller than the space under the top bar plays part by part.
  const [view, setView] = useState<HTMLDivElement | null>(null);
  const [content, setContent] = useState<HTMLDivElement | null>(null);
  const [viewHeight, setViewHeight] = useState(0);
  useEffect(() => {
    if (!view || !content) return;
    const measure = (): void => {
      setViewHeight(view.clientHeight);
      setParts(partsOf(content.scrollHeight, view.clientHeight));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(view);
    observer.observe(content);
    return () => observer.disconnect();
  }, [view, content]);

  const offline = beatFailed || dataFailed;

  if (needsSetup) return <DarkScreen title={NEEDS_SETUP} />;
  if (!playlist) {
    return <DarkScreen title={beatFailed ? 'No connection. Trying again...' : 'Starting...'} quiet />;
  }
  if (!playlist.screen.is_enabled) return <DarkScreen title="Paused" note={playlist.screen.name} />;
  if (!item || !page) return <DarkScreen title="Nothing to play yet" note="Choose boards for this TV." />;

  const theme = themeOf(item.dashboard.settings.theme);
  const tabName = page.tab === null ? FIRST_TAB : (item.dashboard.tabs.find((t) => t.key === page.tab)?.name ?? '');
  const hiddenFilters = item.filters.map((filter) => ({ ...filter, hidden: true }));
  const shift: CSSProperties = { transform: `translateY(-${at.part * viewHeight}px)` };
  const time = new Intl.DateTimeFormat(playlist.locale, { hour: '2-digit', minute: '2-digit' });

  return (
    <div className="fixed inset-0 flex flex-col bg-[var(--dash-canvas)]" style={themeStyle(theme)}>
      <header className="flex h-14 flex-none items-center gap-4 border-b border-[var(--dash-border)] bg-[var(--dash-tile)] px-6">
        <div className="flex min-w-0 flex-1 items-baseline gap-3">
          <h1 className="truncate text-xl font-bold text-[var(--dash-ink)]">{item.dashboard.name}</h1>
          {item.dashboard.tabs.length > 0 && (
            <span className="flex-none text-base text-[var(--dash-muted)]">{tabName}</span>
          )}
        </div>
        {dashboards.length > 1 && (
          <div className="flex flex-none gap-1.5" aria-label={`Board ${page.dashboard + 1} of ${dashboards.length}`}>
            {dashboards.map((entry, index) => (
              <span
                key={entry.id}
                className={
                  index === page.dashboard
                    ? 'h-2 w-5 rounded-full bg-[var(--dash-accent)]'
                    : 'h-2 w-2 rounded-full bg-[var(--dash-border)]'
                }
              />
            ))}
          </div>
        )}
        <time className="flex-none text-lg font-semibold tabular-nums text-[var(--dash-ink)]">{time.format(now)}</time>
      </header>

      <div ref={setView} className="relative min-h-0 flex-1 overflow-hidden">
        <div ref={setContent} className="transition-transform duration-700" style={shift}>
          <DashboardBoard
            key={`${item.id}:${page.tab ?? ''}`}
            tiles={item.tiles}
            tab={page.tab}
            filters={hiddenFilters}
            theme={theme}
            state={NO_STATE}
            onState={() => undefined}
            fetcher={fetcher}
            fetchOptions={noOptions}
            documentKey={`tv:${item.id}:${item.dashboard.version}`}
            tz={tz}
            locale={playlist.locale}
            currency={playlist.currency}
            rights={{ refresh: false, openChart: false }}
            refreshRef={refreshRef}
          />
        </div>
      </div>

      {(offline || updatedAt) && (
        <p
          role="status"
          className={
            offline
              ? 'absolute right-4 bottom-3 rounded-full bg-amber-100 px-3 py-1 text-sm font-medium text-amber-900'
              : 'absolute right-4 bottom-3 rounded-full bg-[var(--dash-tile)] px-3 py-1 text-sm text-[var(--dash-muted)] shadow-sm'
          }
        >
          {offline
            ? `Offline · numbers from ${updatedAt ? time.format(updatedAt) : 'earlier'}`
            : `Updated ${updatedAt ? time.format(updatedAt) : ''}`}
        </p>
      )}
    </div>
  );
}

function DarkScreen({ title, note, quiet = false }: { title: string; note?: string; quiet?: boolean }): ReactElement {
  return (
    <main className="fixed inset-0 grid place-items-center bg-gray-950 px-8 text-center">
      <div>
        <h1 className={quiet ? 'text-xl font-medium text-gray-400' : 'text-4xl font-bold text-gray-100'}>{title}</h1>
        {note && <p className="mt-3 text-lg text-gray-400">{note}</p>}
      </div>
    </main>
  );
}
