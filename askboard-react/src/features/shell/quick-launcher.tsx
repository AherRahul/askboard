/**
 * The Quick Launcher (plan 00, 3.15): Ctrl+K / ⌘K anywhere in the app, the top-bar search box or the
 * phone search icon. A centred modal with a search field, grouped results and a key-hint footer.
 *
 * Enter opens the highlighted row, Ctrl+Enter opens it in a new tab, the arrows move (and wrap),
 * Esc or a click outside closes. Boards, charts and datasets come from their list endpoints once
 * phases 03 to 05 add them; until then those groups stay empty and hidden.
 */
import * as DialogPrimitive from '@radix-ui/react-dialog';
import { useQueries } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowRight, ChartColumn, LayoutDashboard, Plus, Search, Sparkles, Table, Terminal, X } from 'lucide-react';
import { KeyboardEvent, ReactElement, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { modKeyLabel } from '../../shared/utils/people';
import { useChatLauncherGroups } from '../chat/chat-launcher';
import { useSession } from '../session/session';
import { flatRows, ILauncherGroup, ILauncherRow, matches, moveHighlight, nonEmpty, opensNewTab } from './launcher-logic';
import { visibleGroups } from './nav';

// ── Server lists (phases 03 to 05) ──────────────────────────────────────────────────────────────

interface IListSource {
  heading: string;
  /** The list endpoint; it doesn't exist before its phase, and a 404 just means "no rows". */
  path: string;
  icon: typeof LayoutDashboard;
  permission: string;
  toRow: (item: Record<string, unknown>) => ILauncherRow;
}

const LIST_SOURCES: IListSource[] = [
  {
    heading: 'BOARDS',
    path: '/api/v2/dashboards',
    icon: LayoutDashboard,
    permission: 'dashboards.read',
    toRow: (item) => ({ id: `dashboard-${item.id}`, label: String(item.name ?? ''), hint: String(item.description ?? ''), icon: LayoutDashboard, path: `/app/dashboards/${item.slug ?? item.id}` })
  },
  {
    heading: 'CHARTS',
    path: '/api/v2/charts',
    icon: ChartColumn,
    permission: 'charts.read',
    toRow: (item) => ({ id: `chart-${item.id}`, label: String(item.name ?? ''), hint: String(item.dataset_name ?? ''), icon: ChartColumn, path: `/app/charts/${item.id}/edit` })
  },
  {
    heading: 'DATASETS',
    path: '/api/v2/datasets',
    icon: Table,
    permission: 'datasets.read',
    toRow: (item) => ({ id: `dataset-${item.id}`, label: String(item.name ?? ''), hint: String(item.description ?? ''), icon: Table, path: `/app/datasets/${item.id}` })
  }
];

async function fetchList(source: IListSource, query: string): Promise<ILauncherRow[]> {
  const params = new URLSearchParams({ page_size: '5', sort: '-updated_at' });
  if (query.trim()) params.set('q', query.trim());
  const response = await fetch(`${source.path}?${params}`);
  if (!response.ok) return [];
  const body = (await response.json()) as { data?: Record<string, unknown>[] };
  return (body.data ?? []).map(source.toRow);
}

/** The typed text, settled for 200 ms. */
function useDebounced(value: string, ms = 200): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return settled;
}

// ── The modal ───────────────────────────────────────────────────────────────────────────────────

export default function QuickLauncher({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }): ReactElement {
  const navigate = useNavigate();
  const { can } = useSession();
  const [query, setQuery] = useState('');
  const [highlight, setHighlight] = useState(0);
  const listRef = useRef<HTMLDivElement>(null);
  const debounced = useDebounced(query);

  // Start fresh each time it opens.
  useEffect(() => {
    if (open) {
      setQuery('');
      setHighlight(0);
    }
  }, [open]);

  const sources = LIST_SOURCES.filter((source) => can(source.permission));
  const lists = useQueries({
    queries: sources.map((source) => ({
      queryKey: ['launcher', source.path, debounced],
      queryFn: () => fetchList(source, debounced),
      enabled: open,
      staleTime: 30_000,
      retry: false
    }))
  });

  // Team chat's channels and conversations (plan 13, 3.19), matched in the browser.
  const chatGroups = useChatLauncherGroups(open, query);

  const groups = useMemo<ILauncherGroup[]>(() => {
    const actions: ILauncherRow[] = [
      { id: 'create-chart', label: 'Create a chart', icon: Plus, path: '/app/charts?new=1', need: 'charts.manage' },
      { id: 'create-dashboard', label: 'Create a board', icon: Plus, path: '/app/dashboards?new=1', need: 'dashboards.manage' },
      { id: 'open-sqllab', label: 'Open SQL editor', icon: Terminal, path: '/app/sqllab', need: 'sqllab.execute' },
      { id: 'open-pythonlab', label: 'Open Python editor', icon: Terminal, path: '/app/pythonlab', need: 'python_lab.run.execute' }
    ]
      .filter((row) => can(row.need) && matches(row.label, query))
      .map(({ id, label, icon, path }) => ({ id, label, icon, path }));

    const pages: ILauncherRow[] = visibleGroups(can).flatMap((group) =>
      group.items
        .filter((item) => matches(item.label, query))
        .map((item) => ({ id: `page-${item.path}`, label: item.label, hint: group.title, icon: item.icon, path: item.path }))
    );

    // The lists follow the typed text 200 ms late. Until they catch up their rows answer an older search
    // (the empty one, just after typing), so they stay out: Enter must never open a row the text no
    // longer asks for.
    const settled = debounced === query;
    const listGroups = sources.map((source, index) => ({
      heading: source.heading,
      rows: settled ? (lists[index]?.data ?? []) : []
    }));
    return nonEmpty([{ heading: 'ACTIONS', rows: actions }, ...listGroups, ...chatGroups, { heading: 'PAGES', rows: pages }]);
  }, [can, chatGroups, debounced, lists, query, sources]);

  const rows = flatRows(groups);
  const safeHighlight = Math.min(highlight, Math.max(rows.length - 1, 0));

  // Keep the highlighted row in view.
  useEffect(() => {
    listRef.current?.querySelector('[data-highlighted="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [safeHighlight]);

  const openRow = (row: ILauncherRow, newTab: boolean): void => {
    if (newTab) window.open(row.path, '_blank', 'noopener');
    else navigate(row.path);
    onOpenChange(false);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      setHighlight(moveHighlight(safeHighlight, event.key === 'ArrowDown' ? 1 : -1, rows.length));
    } else if (event.key === 'Enter' && rows[safeHighlight]) {
      event.preventDefault();
      openRow(rows[safeHighlight], opensNewTab(event));
    }
  };

  let rowIndex = -1;
  const mod = modKeyLabel();

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-scrim/35 backdrop-blur-[3px]" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className="fixed top-[12vh] left-1/2 z-50 flex w-[min(670px,calc(100vw-2rem))] -translate-x-1/2 flex-col overflow-hidden rounded-lg bg-white shadow-xl focus:outline-none"
        >
          <DialogPrimitive.Title className="sr-only">Quick Launcher</DialogPrimitive.Title>

          {/* header: search icon, field, "ESC to close", close X */}
          <div className="flex items-center gap-3 border-b border-gray-200 px-4 py-3">
            <Search className="h-5 w-5 flex-none text-gray-400" aria-hidden />
            <input
              autoFocus
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setHighlight(0);
              }}
              onKeyDown={onKeyDown}
              placeholder="Search the workspace..."
              aria-label="Search the workspace"
              role="combobox"
              aria-expanded
              aria-controls="launcher-list"
              className="!h-9 min-w-0 flex-1 !border-0 !bg-transparent !p-0 text-[0.9375rem] !shadow-none"
            />
            <span className="hidden rounded-md border border-gray-200 bg-gray-50 px-2 py-0.5 font-mono text-[0.6875rem] text-gray-500 sm:inline">ESC to close</span>
            <DialogPrimitive.Close aria-label="Close" className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100">
              <X className="h-4 w-4" />
            </DialogPrimitive.Close>
          </div>

          {/* grouped results */}
          <div ref={listRef} id="launcher-list" role="listbox" aria-label="Results" className="max-h-[23.75rem] overflow-y-auto px-2 py-2">
            {rows.length === 0 ? (
              <p className="px-3 py-10 text-center text-sm text-gray-500">No results for &ldquo;{query.trim()}&rdquo;</p>
            ) : (
              groups.map((group) => (
                <div key={group.heading} className="mb-1">
                  <p className="px-3 pt-2 pb-1 text-[0.6875rem] font-semibold tracking-[0.12em] text-gray-400">{group.heading}</p>
                  {group.rows.map((row) => {
                    rowIndex += 1;
                    const index = rowIndex;
                    const active = index === safeHighlight;
                    const Icon = row.icon;
                    return (
                      <button
                        key={row.id}
                        type="button"
                        role="option"
                        aria-selected={active}
                        data-highlighted={active}
                        onMouseMove={() => setHighlight(index)}
                        onClick={(event) => openRow(row, opensNewTab(event.nativeEvent))}
                        className={clsx(
                          'flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left text-sm',
                          active ? 'bg-blue-600 font-semibold text-white' : 'text-gray-800'
                        )}
                      >
                        <Icon className={clsx('h-4 w-4 flex-none', active ? 'text-white' : 'text-gray-500')} aria-hidden />
                        <span className="flex-none">{row.label}</span>
                        {row.hint && <span className={clsx('min-w-0 truncate font-normal', active ? 'text-white/75' : 'text-gray-400')}>{row.hint}</span>}
                        {active && <ArrowRight className="ml-auto h-4 w-4 flex-none" aria-hidden />}
                      </button>
                    );
                  })}
                </div>
              ))
            )}
          </div>

          {/* footer: key hints and the name */}
          <div className="flex items-center justify-between gap-3 border-t border-gray-200 bg-gray-50 px-4 py-2.5 text-xs text-gray-500">
            <div className="flex flex-wrap items-center gap-4">
              <span><b className="text-gray-700">↑↓</b> Navigate</span>
              <span><b className="text-gray-700">↵</b> Open</span>
              <span><b className="text-gray-700">{mod}+↵</b> New tab</span>
            </div>
            <span className="flex items-center gap-1.5 font-semibold text-blue-600">
              <Sparkles className="h-3.5 w-3.5" aria-hidden />
              Quick Launcher
            </span>
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
