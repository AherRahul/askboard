/**
 * "Add a dashboard chart" (plan 13, 3.2 "Chart picker", 6.10): opened by the composer's "#" button or by typing "#".
 * A search field "Search dashboards and charts" over the dashboards the member can open, each expandable to its
 * charts (name and type icon). Picking one hands back the card: the dashboard's current filters when the picker was
 * opened from that dashboard (its Comments panel), otherwise its default filters (none sent).
 */
import clsx from 'clsx';
import {
  ChartColumn,
  ChartLine,
  ChartPie,
  ChevronDown,
  ChevronRight,
  LayoutDashboard,
  Search,
  Table,
  X
} from 'lucide-react';
import { KeyboardEvent, ReactElement, useEffect, useRef, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useChartCandidates } from './chat-api';
import type { IChartCandidate, IChartCandidateTile, IChartCard } from './chat-types';

function TypeIcon({ type }: { type: string | null }): ReactElement {
  const Icon =
    type === 'line' || type === 'area'
      ? ChartLine
      : type === 'pie' || type === 'donut'
        ? ChartPie
        : type === 'table' || type === 'pivot'
          ? Table
          : ChartColumn;
  return <Icon className="h-4 w-4 flex-none text-gray-500" aria-hidden />;
}

export interface IPickedChart {
  card: IChartCard;
  dashboardName: string;
}

export default function ChartPicker({
  current,
  onPick,
  onClose
}: {
  /** The dashboard the picker was opened from, with the member's filters on it now. */
  current?: { dashboardId: number; filters: Record<string, unknown> } | null;
  onPick: (picked: IPickedChart) => void;
  onClose: () => void;
}): ReactElement {
  const [q, setQ] = useState('');
  const settled = useDebounced(q, 200);
  const candidates = useChartCandidates(settled, true);
  const [open, setOpen] = useState<Set<number>>(new Set());
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => input.current?.focus(), []);

  // With a search, every dashboard shows its matching charts; without, the one it was opened from is open.
  const isOpen = (dashboard: IChartCandidate): boolean =>
    open.has(dashboard.dashboard_id) || Boolean(settled.trim()) || dashboard.dashboard_id === current?.dashboardId;

  const toggle = (id: number): void =>
    setOpen((before) => {
      const next = new Set(before);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const pick = (dashboard: IChartCandidate, tile: IChartCandidateTile): void => {
    const filters = current && current.dashboardId === dashboard.dashboard_id ? current.filters : {};
    onPick({
      card: {
        dashboard_id: dashboard.dashboard_id,
        item_key: tile.item_key,
        chart_id: tile.chart_id,
        filters,
        title: tile.title
      },
      dashboardName: dashboard.dashboard_name
    });
  };

  const onKeyDown = (event: KeyboardEvent): void => {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      onClose();
    }
  };

  const list = candidates.data ?? [];
  return (
    <div
      role="dialog"
      aria-label="Add a board chart"
      onKeyDown={onKeyDown}
      className="absolute right-0 bottom-full left-0 z-20 mb-2 flex max-h-[22rem] flex-col overflow-hidden rounded-xl border border-gray-200 bg-white shadow-lg sm:left-auto sm:w-[24rem]"
    >
      <div className="flex flex-none items-center justify-between gap-2 border-b border-gray-200 px-3 py-2">
        <p className="text-sm font-bold text-gray-900">Add a board chart</p>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-100"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="relative flex-none px-3 pt-2.5 pb-2">
        <Search
          className="pointer-events-none absolute top-1/2 left-6 h-4 w-4 -translate-y-1/2 text-gray-500"
          aria-hidden
        />
        <input
          ref={input}
          type="search"
          value={q}
          onChange={(event) => setQ(event.target.value)}
          placeholder="Search boards and charts"
          aria-label="Search boards and charts"
          className="h-9 w-full !pl-9 text-sm"
        />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-1.5 pb-2">
        {candidates.isLoading ? (
          <div className="grid place-items-center py-6">
            <Spinner className="h-5 w-5 text-blue-600" />
          </div>
        ) : candidates.isError ? (
          <p className="px-3 py-6 text-center text-sm text-gray-500">{candidates.error.message}</p>
        ) : list.length === 0 ? (
          <p className="px-3 py-6 text-center text-sm text-gray-500">
            {settled.trim() ? `No boards or charts match "${settled.trim()}".` : 'No boards to share charts from yet.'}
          </p>
        ) : (
          <ul>
            {list.map((dashboard) => {
              const expanded = isOpen(dashboard);
              return (
                <li key={dashboard.dashboard_id}>
                  <button
                    type="button"
                    onClick={() => toggle(dashboard.dashboard_id)}
                    aria-expanded={expanded}
                    className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-sm font-semibold text-gray-900 hover:bg-gray-100"
                  >
                    {expanded ? (
                      <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                    ) : (
                      <ChevronRight className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                    )}
                    <LayoutDashboard className="h-4 w-4 flex-none text-blue-700" aria-hidden />
                    <span className="min-w-0 truncate">{dashboard.dashboard_name}</span>
                  </button>
                  {expanded && (
                    <ul className="mb-1 ml-6">
                      {dashboard.tiles.length === 0 && (
                        <li className="px-2 py-1.5 text-xs text-gray-500">No charts on this board.</li>
                      )}
                      {dashboard.tiles.map((tile) => (
                        <li key={tile.item_key}>
                          <button
                            type="button"
                            onClick={() => pick(dashboard, tile)}
                            className={clsx(
                              'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-gray-800 hover:bg-highlight/30'
                            )}
                          >
                            <TypeIcon type={tile.chart_type} />
                            <span className="min-w-0 truncate">{tile.title}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
