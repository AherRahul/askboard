/**
 * The print page (plan 06, 4.7): what headless Chromium opens to make a PDF.
 *
 *   /print/dashboards/{id}?job={job}#token={render token}
 *
 * It has no session. The token (after `#`, so it never reaches a server log) goes with the page's two calls
 * as `X-Render-Token`; it carries nothing but the job, so the dashboard, its version, the filters and who the
 * tiles run as all come from the server. The page lays the tiles out on sheets of the chosen paper
 * (exports-logic), loads every tile's data (4 tiles a call, 60 seconds at most; a tile still waiting then
 * prints "This chart couldn't load."), waits for the fonts and the charts to draw, then tells the renderer
 * through `window.__dvPrint` = {done, pages} or {done, error}.
 */
import { ReactElement, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import type { TileData } from '../dashboards/dashboards-api';
import { tileModel } from '../dashboards/dashboard-board';
import { coverOf } from '../dashboards/dashboards-logic';
import { themeOf, themeStyle, type IDashboardTheme } from '../dashboards/themes';
import { DATA_KINDS, ITileState, TileFrame } from '../dashboards/tile';
import { CoverPage, FIRST_TAB } from '../dashboards/view-parts';
import { fetchPrintData, fetchPrintDocument, type PrintDocument } from './exports-api';
import {
  FILTERS_LINE_PX,
  FOOTER_PX,
  HEADER_PX,
  IPrintTab,
  layoutPages,
  Orientation,
  Paper,
  PrintPage as Sheet,
  sheetOf,
  TAB_HEADING_PX
} from './exports-logic';

declare global {
  interface Window {
    /** read by app/exports/pdf.py */
    __dvPrint?: { done: boolean; pages?: number; error?: string };
  }
}

const BATCH = 4;
const DATA_LIMIT_MS = 60_000;
const CHARTS_SETTLE_MS = 1200; // ECharts' entry animations
const PAGE_LIMIT_NOTE = 'The PDF stops at 50 pages.';

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

function report(status: { done: boolean; pages?: number; error?: string }): void {
  window.__dvPrint = status;
}

/** "Printer-friendly": white pages and tiles, a hairline border; the series colours stay. */
function paperTheme(theme: IDashboardTheme): IDashboardTheme {
  return { ...theme, canvas: '#ffffff', tile: '#ffffff', border: '#e5e7eb' };
}

/** A tile the 60 seconds ran out on: printed as one that couldn't load. */
function timedOut(key: string): TileData {
  return {
    key,
    chart_id: null,
    tab: null,
    dataset_id: null,
    chart_type: null,
    status: 'error',
    row_count: 0,
    truncated: false,
    cached: false,
    filtered: false,
    error: null
  };
}

function needsData(tile: PrintDocument['tiles'][number]): boolean {
  if (!DATA_KINDS.has(tile.kind) || tile.forbidden || tile.missing) return false;
  return !(tile.kind === 'kpi' && !tile.dataset_id);
}

export default function PrintDashboardPage(): ReactElement {
  const { id = '' } = useParams();
  const [params] = useSearchParams();
  const dashboardId = Number(id);
  const jobId = Number(params.get('job'));
  const token = useMemo(() => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '', []);
  const [doc, setDoc] = useState<PrintDocument | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [tiles, setTiles] = useState<Record<string, ITileState>>({});
  const [dataDone, setDataDone] = useState(false);
  const root = useRef<HTMLDivElement | null>(null);
  const now = useMemo(() => Date.now(), []);

  // 1. The document.
  useEffect(() => {
    report({ done: false });
    if (!dashboardId || !jobId || !token) {
      setFailed('This print page has expired. Make the PDF again.');
      return;
    }
    fetchPrintDocument(dashboardId, jobId, token)
      .then(setDoc)
      .catch((error: unknown) => setFailed(error instanceof ApiError ? error.message : String(error)));
  }, [dashboardId, jobId, token]);

  // 2. Every tile's data, 4 tiles a call, all calls at once; whatever hasn't come in 60 s couldn't load.
  useEffect(() => {
    if (!doc) return;
    const keys = doc.tiles.filter(needsData).map((tile) => tile.key);
    let over = false;
    let active = true; // React's development double run starts the calls twice: only the last one counts
    const settled = new Set<string>();
    const put = (key: string, data: TileData): void => {
      if (!active || over || settled.has(key)) return;
      settled.add(key);
      setTiles((current) => ({ ...current, [key]: { data, loading: false, refreshing: false } }));
    };
    const batches: string[][] = [];
    for (let i = 0; i < keys.length; i += BATCH) batches.push(keys.slice(i, i + BATCH));
    const calls = batches.map((batch) =>
      fetchPrintData(dashboardId, jobId, token, batch)
        .then((reply) => reply.tiles.forEach((tile) => put(tile.key, tile)))
        .catch(() => undefined)
        .finally(() => batch.forEach((key) => put(key, timedOut(key))))
    );
    const limit = window.setTimeout(() => {
      keys.forEach((key) => put(key, timedOut(key)));
      over = true;
      if (active) setDataDone(true);
    }, DATA_LIMIT_MS);
    void Promise.all(calls).then(() => {
      window.clearTimeout(limit);
      over = true;
      if (active) setDataDone(true);
    });
    return () => {
      active = false;
      window.clearTimeout(limit);
    };
  }, [doc, dashboardId, jobId, token]);

  const theme = useMemo(() => {
    const own = themeOf(doc?.dashboard.settings.theme);
    return doc?.options.colors === 'light' ? paperTheme(own) : own;
  }, [doc]);

  const layout = useMemo(() => {
    if (!doc) return null;
    const sheet = sheetOf(doc.options.paper as Paper, doc.options.orientation as Orientation);
    const extraTabs = doc.dashboard.tabs;
    const tabs: IPrintTab[] = [{ key: null, name: FIRST_TAB }, ...extraTabs].map((tab) => ({
      key: tab.key,
      name: tab.name,
      tiles: doc.tiles
        .filter((tile) => (tile.tab ?? null) === tab.key)
        .map((tile) => ({ key: tile.key, x: tile.x, y: tile.y, w: tile.w, h: tile.h }))
    }));
    const cover = doc.options.cover && coverOf(doc.dashboard.settings).enabled;
    const { pages, cut } = layoutPages(tabs, {
      sheet,
      cover,
      filtersLine: doc.options.filters_in_words,
      tabHeadings: extraTabs.length > 0,
      maxPages: doc.max_pages
    });
    return { sheet, pages, cut };
  }, [doc]);

  // 3. Fonts, lazy chart code and chart animations, then tell the renderer.
  useEffect(() => {
    if (failed) report({ done: true, error: failed });
  }, [failed]);
  useEffect(() => {
    if (!dataDone || !layout) return;
    let stopped = false;
    void (async () => {
      await document.fonts.ready;
      const began = Date.now();
      while (!stopped && root.current?.querySelector('.animate-pulse') && Date.now() - began < 20_000) await sleep(200);
      await sleep(CHARTS_SETTLE_MS);
      if (!stopped) report({ done: true, pages: layout.pages.length });
    })();
    return () => {
      stopped = true;
    };
  }, [dataDone, layout]);

  useEffect(() => {
    if (doc) document.title = `${doc.dashboard.name} | Askboard`;
  }, [doc]);

  if (failed) {
    return (
      <div className="grid min-h-dvh place-items-center p-8 text-center text-sm text-gray-600" role="alert">
        {failed}
      </div>
    );
  }
  if (!doc || !layout) return <div className="min-h-dvh bg-white" />;

  const { sheet, pages, cut } = layout;
  const models = new Map(doc.tiles.map((tile) => [tile.key, tileModel(tile)]));
  const cover = coverOf(doc.dashboard.settings);
  const wMm = (sheet.width * 25.4) / 96;
  const hMm = (sheet.height * 25.4) / 96;
  const sheetStyle: CSSProperties = {
    ...themeStyle(theme),
    width: sheet.width,
    // a hair under the paper, so rounding never spills a sheet onto a blank page
    height: sheet.height - 2,
    padding: sheet.margin,
    background: theme.canvas,
    color: theme.ink
  };
  const filtersShown = doc.options.filters_in_words;

  const renderSheet = (page: Sheet, index: number): ReactElement => {
    const last = index === pages.length - 1;
    return (
      <section
        key={index}
        className="relative box-border overflow-hidden"
        style={{ ...sheetStyle, breakAfter: last ? 'auto' : 'page', breakInside: 'avoid' }}
        data-print-page={index + 1}
      >
        {page.kind === 'cover' ? (
          <div className="flex h-full flex-col justify-center">
            <CoverPage
              name={doc.dashboard.name}
              cover={cover}
              description={doc.dashboard.description}
              tabs={doc.dashboard.tabs}
              onPick={() => undefined}
            />
          </div>
        ) : (
          <>
            <header style={{ height: HEADER_PX + (filtersShown ? FILTERS_LINE_PX : 0) }}>
              <h1 className="truncate text-[1.25rem] leading-7 font-bold" style={{ color: theme.ink }}>
                {doc.dashboard.name}
              </h1>
              {filtersShown && (
                <p className="mt-1 line-clamp-2 text-xs leading-[1.0625rem]" style={{ color: theme.muted }}>
                  {doc.filters_text}
                </p>
              )}
            </header>
            {page.tabName && (
              <h2 className="truncate text-sm font-bold" style={{ height: TAB_HEADING_PX, color: theme.ink }}>
                {page.tabName}
              </h2>
            )}
            <div className="relative" style={{ height: page.height }}>
              {page.tiles.map((box) => {
                const tile = models.get(box.key);
                if (!tile) return null;
                return (
                  <div
                    key={box.key}
                    className="absolute"
                    style={{ left: box.left, top: box.top, width: box.width, height: box.height, breakInside: 'avoid' }}
                  >
                    <TileFrame
                      tile={tile}
                      state={tiles[box.key] ?? { loading: true, refreshing: false }}
                      palette={theme.series}
                      locale={doc.locale}
                      currency={doc.currency}
                      now={now}
                    />
                  </div>
                );
              })}
            </div>
          </>
        )}
        <footer
          className="absolute flex items-end justify-between gap-4 text-[0.6875rem]"
          style={{
            left: sheet.margin,
            right: sheet.margin,
            bottom: sheet.margin,
            height: FOOTER_PX,
            color: theme.muted
          }}
        >
          <span className="truncate">{doc.made}</span>
          {cut && last && <span className="truncate">{PAGE_LIMIT_NOTE}</span>}
          <span className="flex-none">
            Page {index + 1} of {pages.length}
          </span>
        </footer>
      </section>
    );
  };

  return (
    <div ref={root} className="bg-white print:bg-transparent">
      <style>{`@page { size: ${wMm.toFixed(1)}mm ${hMm.toFixed(1)}mm; margin: 0; }
html, body { margin: 0; padding: 0; background: #ffffff; }
* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }`}</style>
      {pages.map(renderSheet)}
    </div>
  );
}
