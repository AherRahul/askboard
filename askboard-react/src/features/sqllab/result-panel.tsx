/**
 * The result panel under the editor (plan 02, 3.6 to 3.11).
 *
 * A grey band of tabs ("Results (n)", "Execution log", "Query stats", "Plan" once Explain has run,
 * "History") with "Query took Nms", Download (this page as CSV), Download all and Expand at the right;
 * then the selected tab's content. Each query tab keeps its own selected result tab.
 */
import clsx from 'clsx';
import {
  ChevronLeft,
  ChevronRight,
  CloudDownload,
  Download,
  History as HistoryIcon,
  Maximize2,
  Minimize2,
  Search,
  TriangleAlert
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { Tooltip } from '../../shared/ui/overlays';
import ResultsGrid from './results-grid';
import { hasPlan, ITabRuntime, ResultTab, setResultTab } from './run-store';
import { HistoryItem, useMyHistory } from './sqllab-api';
import {
  collapseSql,
  executionLog,
  filterRows,
  formatDuration,
  historyBadge,
  IRunState,
  pageLimitNote,
  rowsRange
} from './sqllab-logic';

interface IResultPanelProps {
  tabId: string;
  runtime: ITabRuntime;
  expanded: boolean;
  onToggleExpand: () => void;
  /** Previous / Next: run the same SQL again from another offset. */
  onPage: (offset: number) => void;
  onDownloadPage: () => void;
  onDownloadAll: () => void;
  /** A History row chosen: its SQL goes back into the editor. */
  onPickHistory: (item: HistoryItem) => void;
}

const TAB_CLASS = 'relative flex h-full items-center gap-1.5 px-1 text-sm whitespace-nowrap transition-colors';

export default function ResultPanel({
  tabId,
  runtime,
  expanded,
  onToggleExpand,
  onPage,
  onDownloadPage,
  onDownloadAll,
  onPickHistory
}: IResultPanelProps): ReactElement {
  const { run, plan } = runtime;
  // The Plan tab is chosen but this query tab never explained anything: show Results instead.
  const selected: ResultTab = runtime.resultTab === 'plan' && !hasPlan(runtime) ? 'results' : runtime.resultTab;
  const hasRows = run.status === 'success' && run.rows.length > 0;

  const tabs: { id: ResultTab; label: ReactNode }[] = [
    { id: 'results', label: `Results (${run.status === 'success' ? run.rows.length : 0})` },
    { id: 'log', label: 'Execution log' },
    { id: 'stats', label: 'Query stats' },
    ...(hasPlan(runtime) ? [{ id: 'plan' as const, label: 'Plan' }] : []),
    {
      id: 'history',
      label: (
        <>
          <HistoryIcon className="h-4 w-4" aria-hidden /> History
        </>
      )
    }
  ];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-11 flex-none items-center gap-4 border-y border-gray-200 bg-gray-50 px-6">
        <div
          role="tablist"
          aria-label="Result"
          className="no-scrollbar flex h-full min-w-0 items-stretch gap-6 overflow-x-auto"
        >
          {tabs.map((tab) => {
            const active = tab.id === selected;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setResultTab(tabId, tab.id)}
                className={clsx(
                  TAB_CLASS,
                  active ? 'font-semibold text-blue-600' : 'text-gray-600 hover:text-gray-900'
                )}
              >
                {tab.label}
                {active && <span aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 rounded-full bg-blue-600" />}
              </button>
            );
          })}
        </div>
        <div className="ml-auto flex flex-none items-center gap-1">
          <span className="mr-2 hidden text-xs text-gray-600 sm:inline">
            Query took {formatDuration(run.status === 'running' ? 0 : run.durationMs)}
          </span>
          <IconButton label="Download" onClick={onDownloadPage} disabled={!hasRows}>
            <Download className="h-4 w-4" />
          </IconButton>
          <IconButton label="Download all" onClick={onDownloadAll} disabled={!hasRows || runtime.exporting}>
            {runtime.exporting ? <Spinner className="h-4 w-4" /> : <CloudDownload className="h-4 w-4" />}
          </IconButton>
          <IconButton label={expanded ? 'Restore' : 'Expand'} onClick={onToggleExpand}>
            {expanded ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </IconButton>
        </div>
      </div>

      <div role="tabpanel" className="flex min-h-0 flex-1 flex-col">
        {selected === 'results' && <ResultsTab key={tabId} run={run} onPage={onPage} />}
        {selected === 'log' && <ExecutionLog run={run} />}
        {selected === 'stats' && <QueryStats run={run} />}
        {selected === 'plan' && (
          <div className="min-h-0 flex-1 overflow-auto p-4">
            {plan.status === 'loading' ? (
              <Busy text="Explaining query..." />
            ) : plan.status === 'error' ? (
              <ErrorBox>{plan.error}</ErrorBox>
            ) : (
              <pre
                // The system monospace fonts, not the theme's JetBrains Mono: the web font has no box-drawing
                // characters, and borrowed ones of another width break the plan's boxes.
                style={{ fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace" }}
                className="min-h-full overflow-auto rounded-xl border border-gray-200 bg-gray-50 p-4 text-xs leading-relaxed whitespace-pre text-gray-900"
              >
                {plan.plan}
              </pre>
            )}
          </div>
        )}
        {selected === 'history' && <HistoryTab onPick={onPickHistory} />}
      </div>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  disabled,
  children
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: ReactElement;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        disabled={disabled}
        className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-white hover:text-gray-900 disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-transparent"
      >
        {children}
      </button>
    </Tooltip>
  );
}

function ErrorBox({ children }: { children: ReactNode }): ReactElement {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-200 bg-red-100/60 p-4 text-sm break-words whitespace-pre-wrap text-red-700"
    >
      {children}
    </div>
  );
}

function Busy({ text, startedAt }: { text: string; startedAt?: number | null }): ReactElement {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!startedAt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [startedAt]);
  const seconds = startedAt ? Math.max(0, Math.floor((now - startedAt) / 1000)) : null;
  return (
    <div role="status" className="flex flex-1 items-center justify-center gap-2 py-10 text-sm text-gray-600">
      <Spinner className="h-4 w-4 text-blue-600" />
      {text}
      {seconds !== null && <span className="tabular-nums text-gray-500">{seconds}s</span>}
    </div>
  );
}

// ── Results (3.7) ───────────────────────────────────────────────────────────────────────────────

const PAGE_BUTTON =
  'flex items-center gap-1 rounded-md px-2 py-1 font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-transparent';

function ResultsTab({ run, onPage }: { run: IRunState; onPage: (offset: number) => void }): ReactElement {
  const [search, setSearch] = useState('');

  if (run.status === 'idle') {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-[22.5rem] rounded-xl border border-dashed border-gray-300 bg-gray-50 px-6 py-5 text-center">
          <p className="text-sm font-bold text-gray-900">No results yet</p>
          <p className="mt-1 text-xs text-gray-500">Pick a table or type some SQL, then select Run Query.</p>
        </div>
      </div>
    );
  }
  if (run.status === 'running') return <Busy text="Running query..." startedAt={run.startedAt} />;
  if (run.status === 'error' || run.status === 'refused') {
    return (
      <div className="min-h-0 flex-1 overflow-auto p-4">
        <ErrorBox>{run.error}</ErrorBox>
      </div>
    );
  }
  if (run.status === 'stopped') {
    return (
      <div className="p-4">
        <div className="rounded-lg border border-gray-200 bg-gray-50 p-4 text-sm text-gray-600">Query stopped.</div>
      </div>
    );
  }

  const rows = filterRows(run.rows, run.columns, search);
  const note = pageLimitNote(run);
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-none flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
        <div className="relative w-full max-w-[15.9375rem]">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search rows..."
            aria-label="Search rows"
            className="h-9 w-full rounded-lg !pl-9 text-sm"
          />
        </div>
        <span className="text-xs text-gray-500">{rowsRange(run.offset, run.rows.length)}</span>
        {note && <span className="text-xs text-gray-500">{note}</span>}
        <div className="ml-auto flex items-center gap-1 text-sm">
          <button
            type="button"
            onClick={() => onPage(Math.max(0, run.offset - 500))}
            disabled={run.offset === 0}
            className={PAGE_BUTTON}
          >
            <ChevronLeft className="h-4 w-4" aria-hidden /> Previous
          </button>
          <button
            type="button"
            onClick={() => onPage(run.offset + run.rows.length)}
            disabled={!run.hasMore}
            className={PAGE_BUTTON}
          >
            Next <ChevronRight className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>
      {run.warnings.length > 0 && (
        <p className="mx-4 mb-2 flex items-start gap-1.5 text-xs text-amber-700">
          <TriangleAlert className="mt-px h-3.5 w-3.5 flex-none" aria-hidden /> {run.warnings.join(' ')}
        </p>
      )}
      <div className="flex min-h-0 flex-1 flex-col border-t border-gray-200">
        <ResultsGrid
          columns={run.columns}
          rows={rows}
          offset={run.offset}
          emptyText={run.rows.length === 0 ? 'No rows returned.' : 'No rows on this page match your search.'}
        />
      </div>
    </div>
  );
}

// ── Execution log (3.8) and Query stats (3.9) ───────────────────────────────────────────────────

function ExecutionLog({ run }: { run: IRunState }): ReactElement {
  return (
    <div className="min-h-0 flex-1 overflow-auto p-4">
      <div className="rounded-xl border border-gray-200 bg-gray-50 px-4 py-5 text-xs leading-[1.125rem] text-gray-900">
        {executionLog(run).map((line, index) => (
          <p key={index} className="break-words whitespace-pre-wrap">
            {line}
          </p>
        ))}
      </div>
    </div>
  );
}

function QueryStats({ run }: { run: IRunState }): ReactElement {
  const done = run.status === 'success';
  const cards = [
    { label: 'Duration', value: formatDuration(done || run.status === 'stopped' ? run.durationMs : 0) },
    { label: 'Rows', value: String(done ? run.rows.length : 0) },
    { label: 'Columns', value: String(done ? run.columns.length : 0) }
  ];
  return (
    // The three cards fill the panel's height, so the empty state sits in the middle of the space.
    <div className="grid min-h-0 flex-1 grid-cols-3 gap-4 p-4">
      {cards.map((card) => (
        <div key={card.label} className="rounded-xl border border-gray-200 bg-gray-50 p-4">
          <p className="text-xs tracking-wide text-gray-700 uppercase">{card.label}</p>
          <p className="mt-1.5 text-2xl font-semibold text-gray-900 tabular-nums">{card.value}</p>
        </div>
      ))}
    </div>
  );
}

// ── History (3.11) ──────────────────────────────────────────────────────────────────────────────

const BADGE_TONE = {
  good: 'bg-green-100 text-green-600',
  bad: 'bg-red-100 text-red-600',
  busy: 'bg-blue-50 text-blue-600',
  muted: 'bg-gray-100 text-gray-600'
} as const;

function HistoryTab({ onPick }: { onPick: (item: HistoryItem) => void }): ReactElement {
  const history = useMyHistory();
  if (history.isPending) return <Busy text="Loading history..." />;
  if (history.isError) {
    return (
      <div className="p-4">
        <ErrorBox>{history.error.message}</ErrorBox>
      </div>
    );
  }
  if (history.data.length === 0) {
    return (
      <p className="p-6 text-center text-sm text-gray-500">No queries yet. Runs from the SQL editor show up here.</p>
    );
  }
  return (
    <ul className="min-h-0 flex-1 divide-y divide-gray-100 overflow-auto">
      {history.data.map((item) => {
        const badge = historyBadge(item.status);
        const failed = badge.tone === 'bad';
        return (
          <li key={item.id}>
            <button
              type="button"
              onClick={() => onPick(item)}
              className="flex w-full flex-col gap-0.5 px-6 py-2.5 text-left hover:bg-gray-50"
            >
              <span className="flex w-full min-w-0 items-center gap-3">
                <span
                  className={clsx(
                    'flex-none rounded px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wide',
                    BADGE_TONE[badge.tone]
                  )}
                >
                  {badge.label}
                </span>
                <span className="min-w-0 flex-1 truncate text-[0.8125rem] text-gray-900">
                  {collapseSql(item.sql_text)}
                </span>
                <span className="flex-none text-xs text-gray-500">
                  {failed || item.status === 'running'
                    ? item.connection_name
                    : `${item.connection_name} \u00b7 ${item.row_count} rows`}
                </span>
              </span>
              {failed && item.error_message && (
                <span className="truncate pl-[4.625rem] text-xs text-gray-500">{item.error_message}</span>
              )}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
