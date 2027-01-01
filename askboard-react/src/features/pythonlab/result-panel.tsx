/**
 * The result panel under the run row (plan 11, 3.11 to 3.14).
 *
 *   Results (12)  Execution log (3)                   Took 318ms  ⧉  + Dataset  ⤓  ⤢
 *   ───────────────────────────────────────────────────────────────────────────────
 *   [Search rows...]  Rows 1-12 of 12
 *   # month orders ...
 *
 * While a run goes the counts disappear and the right side shows "⟳ 6s" and a red Stop. After a success the
 * Results tab is selected, after a failure the Execution log; a failed run shows only "Took" and the expand
 * button. A re-run keeps the previous results on screen under a "Running..." chip. While a chart, image or text
 * output is selected the tab reads just "Results" (its row count only means something for a table).
 */
import clsx from 'clsx';
import { Copy, Download, FileText, Maximize2, Minimize2, Play, Plus, RefreshCw, Square } from 'lucide-react';
import { ReactElement, ReactNode, useCallback, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { modKeyLabel } from '../../shared/utils/people';
import OutputTable from './output-table';
import { OtherOutput, OutputChips } from './output-views';
import { IArtifact } from './pythonlab-api';
import {
  copiedRowsText,
  elapsedText,
  formatTook,
  ILogLine,
  lineCountText,
  logText,
  MONO_STACK,
  tableTsv
} from './pythonlab-logic';
import {
  consoleLines,
  ITabRuntime,
  loadTable,
  resultsLabel,
  ResultTab,
  selectedOutput,
  selectOutput,
  setResultTab
} from './run-store';

/** The hint on a Dataset button that can't save the selected output. */
export const ONLY_TABLES = 'Only table results can be saved as a dataset.';

/** Re-render every half second while a run goes, for the elapsed seconds. */
function useNow(running: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, [running]);
  return now;
}

interface IResultPanelProps {
  tabId: string;
  runtime: ITabRuntime;
  expanded: boolean;
  onToggleExpand: () => void;
  onRun: () => void;
  runDisabled: boolean;
  onStop: () => void;
  /** Save Dataset allowed (artifact.save_dataset and datasets.manage). */
  canDataset: boolean;
  onDataset: (artifact: IArtifact) => void;
  /** Download outputs (artifact.download); the log can always be downloaded. */
  canDownload: boolean;
  onDownloadOutput: (artifact: IArtifact) => void;
  maxLogBytes: number;
}

export default function ResultPanel({
  tabId,
  runtime,
  expanded,
  onToggleExpand,
  onRun,
  runDisabled,
  onStop,
  canDataset,
  onDataset,
  canDownload,
  onDownloadOutput,
  maxLogBytes
}: IResultPanelProps): ReactElement {
  const { active, result, resultTab } = runtime;
  const now = useNow(active !== null);
  const elapsed = active ? now - active.startedAt : 0;
  const output = selectedOutput(runtime);
  const table = output?.kind === 'dataframe' ? (runtime.tables[output.id] ?? null) : null;
  const lines = consoleLines(runtime, maxLogBytes);
  const succeeded = !active && result?.status === 'succeeded';
  const hasTable = succeeded && result.artifacts.some((item) => item.kind === 'dataframe');

  const tabs: { id: ResultTab; label: string }[] = [
    { id: 'results', label: resultsLabel(runtime) },
    { id: 'log', label: active || !result ? 'Execution log' : `Execution log (${result.logs.length})` }
  ];

  const copyTable = async (): Promise<void> => {
    if (!table) return;
    try {
      await navigator.clipboard.writeText(tableTsv(table.columns, table.rows));
      toast.success(copiedRowsText(table.rows.length));
    } catch {
      toast.error("Couldn't copy to the clipboard");
    }
  };

  const downloadLog = (): void => {
    const url = URL.createObjectURL(new Blob([logText(lines)], { type: 'text/plain;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'python-lab-log.txt';
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const onMore = useCallback(() => {
    if (output) void loadTable(tabId, output.id);
  }, [tabId, output]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-11 flex-none items-center gap-4 border-b border-gray-200 bg-gray-50 px-6">
        <div role="tablist" aria-label="Result" className="no-scrollbar flex h-full min-w-0 items-stretch gap-6 overflow-x-auto">
          {tabs.map((tab) => {
            const selected = tab.id === resultTab;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setResultTab(tabId, tab.id)}
                className={clsx(
                  'relative flex h-full items-center px-1 text-sm whitespace-nowrap transition-colors',
                  selected ? 'font-semibold text-blue-600' : 'text-gray-600 hover:text-gray-900'
                )}
              >
                {tab.label}
                {selected && (
                  <span aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 rounded-full bg-blue-600" />
                )}
              </button>
            );
          })}
        </div>

        <div className="ml-auto flex flex-none items-center gap-1">
          {active ? (
            <>
              <span className="mr-2 flex items-center gap-1.5 text-xs text-gray-500 tabular-nums">
                <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden />
                {elapsedText(elapsed)}
              </span>
              <button
                type="button"
                onClick={onStop}
                disabled={active.stopping}
                className="flex h-8 items-center gap-1.5 rounded-md px-2 text-sm font-medium text-red-600 hover:bg-red-100/60 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <Square className="h-3.5 w-3.5" aria-hidden /> {active.stopping ? 'Stopping...' : 'Stop'}
              </button>
            </>
          ) : (
            result && (
              <>
                {result.durationMs !== null && (
                  <span className="mr-2 text-xs text-gray-600 tabular-nums">Took {formatTook(result.durationMs)}</span>
                )}
                {succeeded && resultTab === 'results' && table && (
                  <IconButton label="Copy table" onClick={() => void copyTable()}>
                    <Copy className="h-4 w-4" />
                  </IconButton>
                )}
                {hasTable && canDataset && <DatasetLink output={output} onDataset={onDataset} />}
                {succeeded && (resultTab === 'log' || (canDownload && output)) && (
                  <IconButton
                    label={resultTab === 'log' ? 'Download log' : 'Download'}
                    onClick={() => (resultTab === 'log' ? downloadLog() : output && onDownloadOutput(output))}
                  >
                    <Download className="h-4 w-4" />
                  </IconButton>
                )}
              </>
            )
          )}
          <IconButton label={expanded ? 'Restore' : 'Expand'} onClick={onToggleExpand}>
            {expanded ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </IconButton>
        </div>
      </div>

      <div
        role="tabpanel"
        aria-label={resultTab === 'log' ? 'Execution log' : 'Results'}
        className="relative flex min-h-0 flex-1 flex-col"
      >
        {resultTab === 'log' ? (
          <ExecutionLog lines={lines} running={active !== null} />
        ) : (
          <ResultsBody
            tabId={tabId}
            runtime={runtime}
            output={output}
            onMore={onMore}
            elapsed={elapsed}
            onRun={onRun}
            runDisabled={runDisabled}
            onStop={onStop}
          />
        )}
      </div>
    </div>
  );
}

function DatasetLink({
  output,
  onDataset
}: {
  output: IArtifact | null;
  onDataset: (artifact: IArtifact) => void;
}): ReactElement {
  const ready = output?.kind === 'dataframe';
  const button = (
    <button
      type="button"
      onClick={() => output && ready && onDataset(output)}
      disabled={!ready}
      className="flex h-8 items-center gap-1.5 rounded-md px-2 text-sm font-medium text-blue-600 hover:bg-blue-50 disabled:cursor-not-allowed disabled:text-gray-400 disabled:hover:bg-transparent"
    >
      <Plus className="h-4 w-4" aria-hidden /> Dataset
    </button>
  );
  if (ready) return button;
  return (
    <Tooltip label={ONLY_TABLES} side="top">
      <span tabIndex={0} className="inline-flex">
        {button}
      </span>
    </Tooltip>
  );
}

function IconButton({
  label,
  onClick,
  children
}: {
  label: string;
  onClick: () => void;
  children: ReactElement;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-white hover:text-gray-900"
      >
        {children}
      </button>
    </Tooltip>
  );
}

function Centred({ children }: { children: ReactNode }): ReactElement {
  return (
    <div className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-auto px-6 py-8 text-center">
      {children}
    </div>
  );
}

function ResultsBody({
  tabId,
  runtime,
  output,
  onMore,
  elapsed,
  onRun,
  runDisabled,
  onStop
}: {
  tabId: string;
  runtime: ITabRuntime;
  output: IArtifact | null;
  onMore: () => void;
  elapsed: number;
  onRun: () => void;
  runDisabled: boolean;
  onStop: () => void;
}): ReactElement {
  const { active, result, restoring } = runtime;

  if (!result) {
    if (active) {
      return (
        <Centred>
          <Spinner className="h-6 w-6 text-blue-600" />
          <p className="mt-3 text-sm font-semibold text-gray-900 tabular-nums">
            Running in the sandbox &middot; {elapsedText(elapsed)}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={onStop}
            disabled={active.stopping}
            className="mt-3 text-red-600 hover:bg-red-100/40"
          >
            {active.stopping ? 'Stopping...' : 'Stop the run'}
          </Button>
        </Centred>
      );
    }
    if (restoring) {
      return (
        <Centred>
          <Spinner className="h-5 w-5 text-blue-600" />
        </Centred>
      );
    }
    return (
      <Centred>
        <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
          <Play className="h-5 w-5" aria-hidden />
        </span>
        <p className="mt-3 text-sm font-semibold text-gray-900">Ready to run</p>
        <p className="mt-2 max-w-[26rem] text-xs leading-relaxed text-gray-600">
          Press <strong className="font-semibold text-gray-800">Run Script</strong> or{' '}
          <strong className="font-semibold text-gray-800">{modKeyLabel()} + Enter</strong> to start it in the
          sandbox. Any DataFrame you pass to lab.output(&quot;name&quot;, df) appears here.
        </p>
        <Button onClick={onRun} disabled={runDisabled} size="sm" className="mt-3 rounded-lg px-4">
          <Play className="h-4 w-4" /> Run Script
        </Button>
      </Centred>
    );
  }

  const runningChip = active && (
    <span className="absolute top-2.5 right-6 z-30 flex items-center gap-1.5 rounded-full border border-blue-200 bg-white px-2.5 py-1 text-xs font-semibold text-blue-600 shadow-sm">
      <Spinner className="h-3 w-3" /> Running...
    </span>
  );

  let body: ReactElement;
  if (result.status === 'failed') {
    const error = result.error;
    body = (
      <div className="min-h-0 flex-1 overflow-auto p-6">
        <div role="alert" className="rounded-lg border border-red-200 bg-red-100/60 p-4 text-sm text-red-700">
          <p className="font-semibold">{error?.type ?? 'Error'}</p>
          <p className="mt-1 break-words whitespace-pre-wrap">{error?.message ?? result.errorMessage}</p>
          {error?.line ? <p className="mt-2 text-xs font-semibold">Line {error.line}</p> : null}
        </div>
      </div>
    );
  } else if (result.status === 'cancelled') {
    body = (
      <Centred>
        <p className="text-sm text-gray-600">Run stopped.</p>
      </Centred>
    );
  } else if (result.artifacts.length === 0 || !output) {
    body = (
      <Centred>
        <p className="text-sm font-semibold text-gray-900">No outputs</p>
        <p className="mt-1 max-w-[26rem] text-xs text-gray-600">
          The script ran but put nothing here. Call lab.output(&quot;name&quot;, df) to see a DataFrame in this panel.
        </p>
      </Centred>
    );
  } else {
    const table = output.kind === 'dataframe' ? runtime.tables[output.id] : null;
    body = (
      <>
        {result.artifacts.length > 1 && (
          <OutputChips artifacts={result.artifacts} selected={output.id} onSelect={(id) => selectOutput(tabId, id)} />
        )}
        {output.kind === 'dataframe' ? (
          table && (table.rows.length > 0 || !table.loading) ? (
            <OutputTable key={output.id} table={table} onMore={onMore} />
          ) : table?.error ? (
            <div className="p-4">
              <p role="alert" className="rounded-lg border border-red-200 bg-red-100/60 p-4 text-sm text-red-700">
                {table.error}
              </p>
            </div>
          ) : (
            <Centred>
              <Spinner className="h-5 w-5 text-blue-600" />
            </Centred>
          )
        ) : (
          <OtherOutput key={output.id} artifact={output} />
        )}
      </>
    );
  }

  return (
    <div className={clsx('flex min-h-0 flex-1 flex-col', active && 'opacity-70')}>
      {runningChip}
      {body}
    </div>
  );
}

function ExecutionLog({ lines, running }: { lines: ILogLine[]; running: boolean }): ReactElement {
  const copy = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(logText(lines));
      toast.success('Log copied');
    } catch {
      toast.error("Couldn't copy to the clipboard");
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex h-10 flex-none items-center gap-2 border-b border-gray-200 px-6">
        <FileText className="h-4 w-4 text-blue-600" aria-hidden />
        <span className="text-[0.8125rem] font-semibold text-gray-900">Console</span>
        <span className="text-xs text-gray-500">{lineCountText(lines.length)}</span>
        <button
          type="button"
          onClick={() => void copy()}
          disabled={lines.length === 0}
          className="ml-auto flex h-8 items-center gap-1.5 rounded-md px-2 text-sm text-gray-800 hover:bg-gray-100 disabled:cursor-not-allowed disabled:text-gray-400 disabled:hover:bg-transparent"
        >
          <Copy className="h-4 w-4" aria-hidden /> Copy log
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto px-6 py-3">
        {lines.length === 0 ? (
          <p className="flex items-center gap-2 py-4 text-sm text-gray-500">
            {running ? (
              <>
                <Spinner className="h-3.5 w-3.5 text-blue-600" /> Waiting for the script&apos;s output...
              </>
            ) : (
              'Run the script to see its output here.'
            )}
          </p>
        ) : (
          <ol aria-label="Console lines" style={{ fontFamily: MONO_STACK }} className="text-[0.8125rem] leading-6">
            {lines.map((line, index) => (
              <li key={index} className="flex gap-4">
                <span aria-hidden className="w-8 flex-none text-right text-xs leading-6 text-gray-400 select-none">
                  {index + 1}
                </span>
                <span
                  className={clsx(
                    'min-w-0 whitespace-pre',
                    line.tone === 'system' && 'text-blue-600',
                    line.tone === 'stdout' && 'text-gray-900',
                    (line.tone === 'stderr' || line.tone === 'error') && 'text-red-600'
                  )}
                >
                  {line.text}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}
