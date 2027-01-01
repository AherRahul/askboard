/**
 * Chart cards (plan 13, 3.2 "Chart picker and chart cards" and 4.5).
 *
 * In a message the card shows the chart title, the dashboard's name, a line with its filters, the live chart drawn
 * with the Phase 04 renderer (about 360 x 220 px) and "Open in dashboard". The server draws it for each reader as
 * themselves (`GET /chat/messages/{id}/card`: their rights, row rules and column rules), so two readers can see two
 * different charts. A gone dashboard or tile says "This chart is no longer available."; a reader who can't open the
 * dashboard sees "You don't have access to this chart."; with chart cards switched off the card is only a link.
 *
 * In the composer the picked card shows as a small preview with a remove button until the message is sent.
 */
import { ChartColumn, ExternalLink, Lock, X } from 'lucide-react';
import { lazy, ReactElement, Suspense } from 'react';
import { useNavigate } from 'react-router-dom';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { appChartMode } from '../../shared/utils/chart-theme';
import { findDashboardSlug, useCardRender } from './chat-api';
import { cardDashboardPath, filterSummary } from './chat-logic';
import type { IChartCard } from './chat-types';
import type { IFxNote } from '../charts/renderers/reply-currency';

// ECharts and the maps load with the first card on screen, not with the chat page.
const ChartView = lazy(() => import('../charts/renderers/chart-view'));

interface ITileData {
  status?: string;
  columns?: string[];
  rows?: Record<string, unknown>[];
  metricFormats?: Record<string, string>;
  notAdditive?: string[];
  labels?: Record<string, string>;
  periodToDate?: unknown;
  /** when its amounts were converted: their currency and how (reply-currency.ts) */
  currency?: string | null;
  fx?: IFxNote | null;
  error?: { message?: string } | null;
}

/** The one tile's data from a Phase 05 data reply (`{tiles: [...]}`), or the tile data itself. */
function tileDataOf(data: Record<string, unknown> | null): ITileData | null {
  if (!data) return null;
  const tiles = data.tiles;
  if (Array.isArray(tiles)) return (tiles[0] as ITileData | undefined) ?? null;
  return data as ITileData;
}

/** Opens the dashboard with the card's filters (its slug looked up when the reply didn't carry it). */
function useOpenDashboard(): (card: IChartCard, slug: string | null | undefined, name: string | null) => void {
  const navigate = useNavigate();
  return (card, slug, name) => {
    const go = (found: string | null): void => {
      if (found) navigate(cardDashboardPath(found, card.filters));
      else toast.error('This board is no longer available.');
    };
    if (slug) go(slug);
    else void findDashboardSlug(card.dashboard_id, name).then(go, () => go(null));
  };
}

function CardShell({
  title,
  subtitle,
  children
}: {
  title: string;
  subtitle?: string | null;
  children: ReactElement | ReactElement[];
}): ReactElement {
  return (
    <div className="mt-1.5 w-full max-w-[24.5rem] rounded-xl border border-gray-200 bg-white p-3">
      <div className="flex min-w-0 items-start gap-2">
        <span className="mt-0.5 grid h-6 w-6 flex-none place-items-center rounded-md bg-highlight/45 text-blue-800">
          <ChartColumn className="h-3.5 w-3.5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-gray-900">{title}</p>
          {subtitle && <p className="truncate text-xs text-gray-500">{subtitle}</p>}
        </div>
      </div>
      {children}
    </div>
  );
}

/** A card inside a posted message, drawn for this reader. */
export function MessageChartCard({ messageId, card }: { messageId: number; card: IChartCard }): ReactElement {
  const render = useCardRender(messageId);
  const open = useOpenDashboard();
  const reply = render.data;
  const dashboardName = reply?.dashboard_name ?? null;
  const filters = filterSummary(card.filters ?? {});
  const openButton = (
    <button
      type="button"
      onClick={() => open(card, reply?.dashboard_slug, dashboardName)}
      className="mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:underline"
    >
      <ExternalLink className="h-3.5 w-3.5" aria-hidden />
      Open in board
    </button>
  );

  if (render.isLoading) {
    return (
      <CardShell title={card.title}>
        <Skeleton className="mt-2 h-[13.75rem] w-full" />
      </CardShell>
    );
  }
  if (render.isError || !reply) {
    return (
      <CardShell title={card.title}>
        <p className="mt-2 text-xs text-gray-500">This chart couldn&apos;t load.</p>
      </CardShell>
    );
  }
  if (reply.status === 'gone') {
    return (
      <CardShell title={card.title}>
        <p className="mt-2 text-xs text-gray-500">This chart is no longer available.</p>
      </CardShell>
    );
  }
  if (reply.status === 'no_access') {
    return (
      <CardShell title={card.title}>
        <p className="mt-2 flex items-center gap-1.5 text-xs text-gray-500">
          <Lock className="h-3.5 w-3.5" aria-hidden />
          You don&apos;t have access to this chart.
        </p>
      </CardShell>
    );
  }
  if (reply.status === 'off') {
    // Chart cards switched off: old cards stay as a link to the dashboard (4.5).
    return (
      <CardShell title={card.title} subtitle={dashboardName}>
        {openButton}
      </CardShell>
    );
  }

  const tile = reply.tile ?? {};
  const data = tileDataOf(reply.data);
  const chartType = typeof tile.chart_type === 'string' ? tile.chart_type : null;
  const config = (tile.config && typeof tile.config === 'object' ? tile.config : {}) as Record<string, unknown>;
  let body: ReactElement;
  if (!data || !chartType) body = <p className="text-xs text-gray-500">This chart couldn&apos;t load.</p>;
  else if (data.status === 'error')
    body = <p className="text-xs text-gray-500">{data.error?.message || "This chart couldn't load."}</p>;
  else if ((data.rows ?? []).length === 0) body = <p className="text-xs text-gray-500">No data for these filters.</p>;
  else
    body = (
      <Suspense fallback={<Skeleton className="h-full w-full" />}>
        <ChartView
          chartType={chartType}
          reply={{
            rows: data.rows ?? [],
            columns: data.columns ?? [],
            metricFormats: data.metricFormats,
            notAdditive: data.notAdditive,
            labels: data.labels,
            periodToDate: data.periodToDate,
            currency: data.currency,
            fx: data.fx
          }}
          config={{ ...config, title: '', subtitle: '' }}
          theme={appChartMode()}
        />
      </Suspense>
    );

  return (
    <CardShell title={card.title || String(tile.title ?? '')} subtitle={dashboardName}>
      {filters ? <p className="mt-1 truncate text-xs text-gray-500">{filters}</p> : <></>}
      <div className="mt-2 grid h-[13.75rem] w-full place-items-stretch [&>p]:place-self-center">{body}</div>
      {openButton}
    </CardShell>
  );
}

/** The card waiting in the composer, with its remove button. */
export function DraftChartCard({
  card,
  dashboardName,
  onRemove
}: {
  card: IChartCard;
  dashboardName: string | null;
  onRemove: () => void;
}): ReactElement {
  const filters = filterSummary(card.filters ?? {});
  return (
    <div className="flex max-w-full min-w-0 items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-1.5">
      <ChartColumn className="h-4 w-4 flex-none text-blue-700" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs font-semibold text-gray-900">{card.title}</p>
        <p className="truncate text-[0.6875rem] text-gray-500">
          {[dashboardName, filters].filter(Boolean).join(' · ')}
        </p>
      </div>
      <button
        type="button"
        onClick={onRemove}
        aria-label="Remove the chart"
        className="grid h-6 w-6 flex-none place-items-center rounded text-gray-500 hover:bg-gray-200 hover:text-gray-900"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
