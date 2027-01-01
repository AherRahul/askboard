/**
 * The editor's preview pane (plan 04, 3.8 and 3.9): "<Type> Preview" with its badge, "Show query",
 * the download menu ("Chart data" and "Dataset rows", plan 06 section 3.13), full screen and share; the
 * chart or one of its states; the footer with freshness, rows scanned, time and Refresh.
 *
 * Downloads of a saved chart with no unsaved changes come from the server (the chart's own query, row
 * rules applied); while the editor has unsaved changes, "Chart data" is the preview's rows as drawn and
 * "Dataset rows" reads the saved chart; a chart never saved has no "Dataset rows".
 *
 * The drawing comes from the renderers with the editor's current config, so a CUSTOMIZE change redraws
 * at once from the same reply; only the query parts of a config run the query again.
 */
import clsx from 'clsx';
import {
  CheckCircle2,
  Code2,
  Database,
  Download,
  Maximize2,
  RefreshCw,
  Share2,
  Table2,
  TriangleAlert
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { Dialog, DialogContent, Menu, MenuContent, MenuItem, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { appChartMode } from '../../shared/utils/chart-theme';
import { downloadCsv as downloadServerCsv } from '../exports/exports-api';
import type { ChartConfig, ChartReply, ChartType } from './charts-api';
import { downloadCsv, FILL_IN, updatedText, type IWaitingNotice } from './charts-logic';
import ChartView from './renderers/chart-view';
import { DataTable } from './renderers/data-table';

export type PreviewStatus = 'waiting' | 'loading' | 'ready' | 'error';

export interface IPreviewState {
  status: PreviewStatus;
  reply: ChartReply | null;
  error: Error | null;
}

interface IPreviewPane {
  type: ChartType;
  name: string;
  state: IPreviewState;
  /** what shows in place of the chart while it can't run: the fields to fill in, or why they can't */
  waiting: IWaitingNotice;
  config: ChartConfig;
  locale?: string;
  currency?: string;
  savedId: number | null;
  /** the editor has changes the saved chart doesn't */
  dirty: boolean;
  /** "Chart data" (charts.export.data) and "Dataset rows" (charts.export.raw) */
  canExport: { data: boolean; rows: boolean };
  onRefresh: () => void;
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
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="bottom">
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        disabled={disabled}
        className="grid h-8 w-8 place-items-center rounded-md border border-gray-200 bg-white text-gray-600 hover:border-blue-600 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-gray-200 disabled:hover:text-gray-600"
      >
        {children}
      </button>
    </Tooltip>
  );
}

/** Ticks "Cached · 3m ago" on. */
function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

export default function PreviewPane({
  type,
  name,
  state,
  waiting,
  config,
  locale,
  currency,
  savedId,
  dirty,
  canExport,
  onRefresh
}: IPreviewPane): ReactElement {
  const [sqlOpen, setSqlOpen] = useState(false);
  const [fullOpen, setFullOpen] = useState(false);
  const now = useNow();
  const reply = state.status === 'waiting' ? null : state.reply;
  const summary = reply?.summary;
  const hasRows = (reply?.rows.length ?? 0) > 0;

  const fromServer = savedId !== null && !dirty;
  const exportCsv = (kind: 'data' | 'rows' = 'data'): void => {
    if (savedId !== null && (fromServer || kind === 'rows')) {
      void downloadServerCsv({ chartId: savedId, kind }).catch((error: unknown) => toast.error(error));
    } else if (reply) downloadCsv(name, reply.columns, reply.rows);
  };

  const share = (): void => {
    if (savedId === null) return;
    const link = `${window.location.origin}/app/charts/${savedId}/edit`;
    void navigator.clipboard.writeText(link).then(
      () => toast.success('Chart link copied'),
      () => toast.error('The link couldn’t be copied.')
    );
  };

  let body: ReactNode;
  // Fields placed that can't make the chart are a problem to fix, not a step still to take: marked amber.
  const blocked = waiting.title !== FILL_IN;
  if (state.status === 'waiting') {
    body = (
      <div className="grid h-full place-items-center p-6">
        <div
          role={blocked ? 'alert' : undefined}
          className={clsx(
            'max-w-sm rounded-xl border-2 border-dashed px-8 py-10 text-center',
            blocked ? 'border-amber-300 bg-amber-50/60' : 'border-gray-300'
          )}
        >
          <p className="flex items-center justify-center gap-2 text-sm font-bold text-gray-900">
            {blocked && <TriangleAlert className="h-4 w-4 flex-none text-amber-600" aria-hidden />}
            {waiting.title}
          </p>
          {waiting.lines.map((line) => (
            <p key={line} className="mt-1.5 text-[0.8125rem] text-gray-500">
              {line}
            </p>
          ))}
        </div>
      </div>
    );
  } else if (state.status === 'error') {
    body = (
      <div className="grid h-full place-items-center p-6">
        <div role="alert" className="w-full max-w-md rounded-xl border border-red-200 bg-red-50 px-5 py-4">
          <p className="flex items-center gap-2 text-sm font-bold text-red-800">
            <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
            This chart couldn&apos;t load.
          </p>
          <p className="mt-1.5 text-[0.8125rem] break-words text-red-900">{state.error?.message}</p>
          <Button size="sm" variant="outline" className="mt-3" onClick={onRefresh}>
            Retry
          </Button>
        </div>
      </div>
    );
  } else if (!reply) {
    body = (
      <div className="h-full p-6" aria-busy>
        <Skeleton className="h-full w-full rounded-xl" />
      </div>
    );
  } else if (!hasRows) {
    body = (
      <div className="grid h-full place-items-center p-6">
        <p className="text-sm text-gray-500">No data for these filters.</p>
      </div>
    );
  } else {
    body = (
      <div className="flex h-full min-h-0 flex-col">
        <div className={clsx('relative min-h-0 flex-1 p-4', state.status === 'loading' && 'opacity-50')}>
          <ChartView
            chartType={type.key}
            reply={reply}
            config={config}
            theme={appChartMode()}
            locale={locale}
            currency={currency}
          />
        </div>
        {summary?.truncated && (
          <p className="mx-4 mb-2 rounded-md bg-amber-50 px-3 py-1.5 text-xs text-amber-900">
            Showing the first {summary.row_limit.toLocaleString(locale)} rows.
          </p>
        )}
      </div>
    );
  }

  let freshness: ReactNode = blocked ? 'Waiting for a change to the fields' : 'Waiting for required fields';
  if (state.status !== 'waiting' && summary) {
    freshness = (
      <>
        <CheckCircle2 className="h-3.5 w-3.5 flex-none text-emerald-600" aria-hidden />
        <span>{summary.cached ? `Cached · ${updatedText(summary.computed_at, now)}` : 'Live data'}</span>
        <span className="text-gray-300">|</span>
        <span>{summary.source_rows.toLocaleString(locale)} rows scanned</span>
        <span className="text-gray-300">|</span>
        <span>{summary.duration_ms}ms</span>
      </>
    );
  } else if (state.status === 'loading') {
    freshness = 'Running...';
  } else if (state.status === 'error') {
    freshness = 'The last run failed';
  }

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <div className="flex flex-wrap items-center gap-2 border-b border-gray-200 px-4 py-2.5">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <h1 className="truncate text-base font-bold text-gray-900">{type.name} Preview</h1>
          <span className="flex-none rounded bg-emerald-50 px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wide text-emerald-800 uppercase">
            {type.name}
          </span>
          {state.status === 'loading' && reply && <Spinner className="h-4 w-4 text-blue-600" />}
        </div>
        <div className="flex items-center gap-1.5">
          <Button size="sm" variant="outline" disabled={!summary} onClick={() => setSqlOpen(true)}>
            <Code2 className="h-3.5 w-3.5" aria-hidden />
            Show query
          </Button>
          <Menu>
            <Tooltip label="Download" side="bottom">
              <MenuTrigger asChild>
                <button
                  type="button"
                  aria-label="Download"
                  disabled={!hasRows || !(canExport.data || canExport.rows)}
                  className="grid h-8 w-8 place-items-center rounded-md border border-gray-200 bg-white text-gray-600 hover:border-blue-600 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-gray-200 disabled:hover:text-gray-600"
                >
                  <Download className="h-4 w-4" />
                </button>
              </MenuTrigger>
            </Tooltip>
            <MenuContent>
              {canExport.data && (
                <MenuItem onSelect={() => exportCsv('data')}>
                  <Download className="h-4 w-4 text-gray-500" aria-hidden />
                  Chart data
                </MenuItem>
              )}
              {canExport.rows && savedId !== null && (
                <MenuItem onSelect={() => exportCsv('rows')}>
                  <Database className="h-4 w-4 text-gray-500" aria-hidden />
                  Dataset rows
                </MenuItem>
              )}
            </MenuContent>
          </Menu>
          <IconButton label="Maximize preview" onClick={() => setFullOpen(true)} disabled={!hasRows}>
            <Maximize2 className="h-4 w-4" />
          </IconButton>
          <IconButton
            label={savedId === null ? 'Save the chart to share it' : 'Copy chart link'}
            onClick={share}
            disabled={savedId === null}
          >
            <Share2 className="h-4 w-4" />
          </IconButton>
        </div>
      </div>

      <div className="min-h-0 flex-1">{body}</div>

      <div className="flex items-center justify-between gap-3 border-t border-gray-200 px-4 py-2 text-xs text-gray-600">
        <p className="flex min-w-0 items-center gap-1.5 truncate">{freshness}</p>
        {state.status !== 'waiting' && (
          <button
            type="button"
            onClick={onRefresh}
            disabled={state.status === 'loading'}
            className="flex flex-none items-center gap-1 font-semibold text-gray-700 hover:text-blue-700 disabled:opacity-50"
          >
            <RefreshCw className={clsx('h-3.5 w-3.5', state.status === 'loading' && 'animate-spin')} aria-hidden />
            Refresh
          </button>
        )}
      </div>

      <SqlDialog open={sqlOpen} sql={summary?.generated_sql ?? ''} onClose={() => setSqlOpen(false)} />
      {reply && (
        <FullScreenDialog
          open={fullOpen}
          onClose={() => setFullOpen(false)}
          name={name}
          type={type}
          reply={reply}
          config={config}
          locale={locale}
          currency={currency}
          canExport={canExport.data}
          onExport={() => exportCsv('data')}
        />
      )}
    </div>
  );
}

// ── Generated SQL query (3.9) ───────────────────────────────────────────────────────────────────

function SqlDialog({ open, sql, onClose }: { open: boolean; sql: string; onClose: () => void }): ReactElement {
  const [wrap, setWrap] = useState(true);
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title="Generated SQL query"
        description="The exact SQL the last preview ran."
        width="max-w-[45rem]"
      >
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6">
          <div className="flex justify-end">
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                void navigator.clipboard.writeText(sql).then(
                  () => toast.success('SQL copied'),
                  () => toast.error('The SQL couldn’t be copied.')
                )
              }
            >
              Copy SQL
            </Button>
          </div>
          <div className="mt-3 overflow-hidden rounded-lg border border-gray-200 bg-gray-50">
            <div className="flex items-center justify-between border-b border-gray-200 px-3 py-2">
              <span className="text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">
                Executed query
              </span>
              <Checkbox id="wrap-sql" checked={wrap} onChange={setWrap}>
                Wrap SQL
              </Checkbox>
            </div>
            <pre
              className={clsx(
                'max-h-[55vh] overflow-auto p-3 font-mono text-[0.8125rem] leading-relaxed text-gray-900',
                wrap ? 'break-words whitespace-pre-wrap' : 'whitespace-pre'
              )}
            >
              {sql}
            </pre>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── Full screen (3.8) ───────────────────────────────────────────────────────────────────────────

function FullScreenDialog({
  open,
  onClose,
  name,
  type,
  reply,
  config,
  locale,
  currency,
  canExport,
  onExport
}: {
  open: boolean;
  onClose: () => void;
  name: string;
  type: ChartType;
  reply: ChartReply;
  config: ChartConfig;
  locale?: string;
  currency?: string;
  canExport: boolean;
  onExport: () => void;
}): ReactElement {
  const [asTable, setAsTable] = useState(false);
  const rows = reply.summary.returned_rows;
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title={name}
        description={`${rows.toLocaleString(locale)} ${rows === 1 ? 'row' : 'rows'}`}
        width="max-w-[90vw]"
        className="h-[88dvh]"
      >
        <div className="flex flex-none justify-end gap-2 px-6 pt-3">
          <Button size="sm" variant={asTable ? 'soft' : 'outline'} onClick={() => setAsTable((on) => !on)}>
            <Table2 className="h-3.5 w-3.5" aria-hidden />
            {asTable ? 'View as chart' : 'View as table'}
          </Button>
          <Button size="sm" variant="outline" onClick={onExport} disabled={!canExport}>
            <Download className="h-3.5 w-3.5" aria-hidden />
            Export CSV
          </Button>
        </div>
        <div className="min-h-0 flex-1 overflow-auto px-6 pt-3 pb-6">
          {asTable ? (
            <DataTable reply={reply} config={config} locale={locale} currency={currency} />
          ) : (
            <div className="h-full min-h-[20rem]">
              <ChartView
                chartType={type.key}
                reply={reply}
                config={config}
                theme={appChartMode()}
                locale={locale}
                currency={currency}
              />
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
