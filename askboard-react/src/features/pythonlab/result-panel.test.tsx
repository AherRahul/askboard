import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { ReactElement } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '../../shared/ui/overlays';
import type { IArtifact, IJob, ILogItem } from './pythonlab-api';
import ResultPanel from './result-panel';
import { resetRuns, selectOutput, startRun, stopRun, useRuntime } from './run-store';

// The python-lab routes the run store calls (6.6 to 6.11), scripted per test, and the toasts.
const server = vi.hoisted(() => ({
  submitted: [] as unknown[],
  /** The job's status on each poll; the last one repeats. */
  statuses: [] as string[],
  job: {} as Record<string, unknown>,
  cancelled: false,
  logs: [] as { ts: string; stream: string; text: string; cell_id: string | null }[],
  artifacts: [] as unknown[],
  data: null as unknown,
  toasts: [] as string[]
}));

vi.mock('./pythonlab-api', () => ({
  DATA_PAGE: 500,
  FINISHED: new Set(['succeeded', 'failed', 'cancelled']),
  submitRun: (body: unknown) => {
    server.submitted.push(body);
    return Promise.resolve({ job_id: 'job-1', status: 'queued', queue_position: 1 });
  },
  getJob: () => {
    const status = server.cancelled ? 'cancelled' : (server.statuses.shift() ?? 'running');
    if (server.statuses.length === 0 && !server.cancelled) server.statuses.push(status);
    return Promise.resolve({ ...server.job, id: 'job-1', status });
  },
  cancelJob: () => {
    server.cancelled = true;
    return Promise.resolve({ ...server.job, id: 'job-1', status: 'running', cancel_requested: true });
  },
  getLogs: () =>
    Promise.resolve({ items: server.logs, next_after: server.logs.length, finished: true, truncated: false }),
  listArtifacts: () => Promise.resolve(server.artifacts),
  getArtifactData: () => Promise.resolve(server.data),
  isNotFound: () => false,
  artifactDownloadUrl: (id: string) => `/download/${id}`,
  getArtifactText: () => Promise.resolve('')
}));

vi.mock('../../shared/ui/toast', () => ({
  toast: {
    success: (text: string) => server.toasts.push(text),
    error: (error: unknown) => server.toasts.push(`error: ${error instanceof Error ? error.message : String(error)}`)
  }
}));

const TAB = 'tab-1';

const job = (fields: Partial<IJob>): Partial<IJob> => ({
  user_id: 1,
  script_id: null,
  script_name: null,
  script_version: null,
  environment_id: 1,
  error_message: null,
  error: null,
  duration_ms: null,
  cancel_requested: false,
  created_at: '2026-12-25T10:00:00.000000Z',
  started_at: '2026-12-25T10:00:00.500000Z',
  finished_at: null,
  artifact_count: 0,
  ...fields
});

const log = (text: string, stream: ILogItem['stream'] = 'stdout'): ILogItem => ({
  ts: '2026-12-25T10:00:01.000000Z',
  stream,
  text,
  cell_id: null
});

const summary: IArtifact = {
  id: 'art-1',
  job_id: 'job-1',
  kind: 'dataframe',
  name: 'summary',
  mime_type: 'application/vnd.apache.parquet',
  byte_size: 2048,
  row_count: 2,
  schema: [
    { name: 'region', type: 'object' },
    { name: 'revenue', type: 'int64' }
  ],
  preview: null,
  contains_pii: false,
  created_at: '2026-12-25T10:00:01.000000Z',
  expires_at: null
};

function Panel({ onDataset = () => undefined }: { onDataset?: (artifact: IArtifact) => void }): ReactElement {
  const runtime = useRuntime(TAB);
  return (
    <ResultPanel
      tabId={TAB}
      runtime={runtime}
      expanded={false}
      onToggleExpand={() => undefined}
      onRun={() => undefined}
      runDisabled={false}
      onStop={() => void stopRun(TAB)}
      canDataset
      onDataset={onDataset}
      canDownload
      onDownloadOutput={() => undefined}
      maxLogBytes={20_000}
    />
  );
}

function show(onDataset?: (artifact: IArtifact) => void): void {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <Panel onDataset={onDataset} />
      </TooltipProvider>
    </QueryClientProvider>
  );
}

const run = (): Promise<void> =>
  startRun(TAB, { code: 'print(1)', environment_id: 1 }, { onJob: () => undefined, maxConcurrent: 5 });

const tab = (name: RegExp): HTMLElement => screen.getByRole('tab', { name });

beforeEach(() => {
  resetRuns();
  Object.assign(server, {
    submitted: [],
    statuses: [],
    job: {},
    cancelled: false,
    logs: [],
    artifacts: [],
    data: null,
    toasts: []
  });
});

afterEach(() => resetRuns());

describe('the result panel', () => {
  it('is ready to run before the first run', () => {
    show();
    expect(screen.getByText('Ready to run')).toBeInTheDocument();
    expect(tab(/^Results \(0\)$/)).toHaveAttribute('aria-selected', 'true');
    expect(tab(/^Execution log$/)).toBeInTheDocument();
  });

  it('shows the running state, then the starter run: 2 rows, 1 log line and Took', async () => {
    server.statuses = ['running', 'succeeded'];
    server.job = job({ duration_ms: 460, artifact_count: 1 });
    server.logs = [log('[system] Completed with 1 artifact(s)')];
    server.artifacts = [summary];
    server.data = {
      columns: summary.schema,
      rows: [
        ['North', 1200],
        ['South', 950]
      ],
      offset: 0,
      limit: 500,
      row_count: 2,
      has_more: false,
      masked_columns: []
    };
    show();
    const done = run();

    expect(await screen.findByText(/Running in the sandbox/)).toBeInTheDocument();
    expect(tab(/^Execution log$/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument();

    await done;
    await waitFor(() => expect(tab(/^Results \(2\)$/)).toHaveAttribute('aria-selected', 'true'));
    expect(server.submitted).toEqual([{ code: 'print(1)', environment_id: 1 }]);
    expect(tab(/^Execution log \(1\)$/)).toBeInTheDocument();
    expect(screen.getByText('Took 460ms')).toBeInTheDocument();
    expect(screen.getByText('Rows 1\u20132 of 2')).toBeInTheDocument();
    expect(server.toasts).toEqual(['Run finished: 1 output']);

    fireEvent.click(tab(/^Execution log/));
    const console = screen.getByRole('list', { name: 'Console lines' });
    expect(
      within(console)
        .getAllByRole('listitem')
        .map((item) => item.textContent)
    ).toEqual(['1[system] Completed with 1 artifact(s)']);
    expect(screen.getByText('1 line')).toBeInTheDocument();
  }, 10_000);

  it('opens Save Dataset for the table output', async () => {
    server.statuses = ['succeeded'];
    server.job = job({ duration_ms: 207, artifact_count: 1 });
    server.artifacts = [summary];
    server.data = {
      columns: summary.schema,
      rows: [],
      offset: 0,
      limit: 500,
      row_count: 2,
      has_more: false,
      masked_columns: []
    };
    const onDataset = vi.fn();
    show(onDataset);
    await run();
    fireEvent.click(await screen.findByRole('button', { name: /Dataset/ }));
    expect(onDataset).toHaveBeenCalledWith(summary);
  }, 10_000);

  it('drops the row count from the Results tab while a non-table output is selected', async () => {
    const note: IArtifact = {
      ...summary,
      id: 'art-2',
      kind: 'text',
      name: 'note',
      mime_type: 'text/plain',
      row_count: null,
      schema: null
    };
    server.statuses = ['succeeded'];
    server.job = job({ duration_ms: 120, artifact_count: 2 });
    server.artifacts = [summary, note];
    server.data = {
      columns: summary.schema,
      rows: [
        ['North', 1200],
        ['South', 950]
      ],
      offset: 0,
      limit: 500,
      row_count: 2,
      has_more: false,
      masked_columns: []
    };
    show();
    await run();
    await waitFor(() => expect(tab(/^Results \(2\)$/)).toBeInTheDocument());
    expect(server.toasts).toEqual(['Run finished: 2 outputs']);

    act(() => selectOutput(TAB, 'art-2'));
    await waitFor(() => expect(tab(/^Results$/)).toHaveAttribute('aria-selected', 'true'));

    act(() => selectOutput(TAB, 'art-1'));
    await waitFor(() => expect(tab(/^Results \(2\)$/)).toBeInTheDocument());
  }, 10_000);

  it('shows an error run in the Execution log, with the [ERROR] line and a red box', async () => {
    server.statuses = ['failed'];
    server.job = job({
      duration_ms: 208,
      error_message: 'ValueError: no rows for this region (line 2)',
      error: { type: 'ValueError', message: 'no rows for this region', line: 2 }
    });
    server.logs = [
      log("[system] Loaded table 'sales' (500 rows)"),
      log('before the error'),
      log('Traceback (most recent call last):', 'stderr'),
      log('  File "<python_lab>", line 2, in <module>', 'stderr'),
      log('ValueError: no rows for this region', 'stderr'),
      log('[system] Failed', 'stdout'),
      log('[system] Removed the sandbox', 'stdout')
    ];
    show();
    await run();

    await waitFor(() => expect(tab(/^Execution log \(7\)$/)).toHaveAttribute('aria-selected', 'true'));
    expect(tab(/^Results \(0\)$/)).toBeInTheDocument();
    expect(screen.getByText('Took 208ms')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Copy table' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Dataset/ })).not.toBeInTheDocument();
    const lines = within(screen.getByRole('list', { name: 'Console lines' })).getAllByRole('listitem');
    expect(lines).toHaveLength(8);
    expect(lines[2]).toHaveTextContent('[STDERR] Traceback (most recent call last):');
    expect(lines[7]).toHaveTextContent('[ERROR] ValueError: no rows for this region (line 2)');
    expect(screen.getByText('8 lines')).toBeInTheDocument();
    expect(server.toasts).toEqual(['error: Run failed: ValueError']);

    fireEvent.click(tab(/^Results/));
    const box = screen.getByRole('alert');
    expect(box).toHaveTextContent('ValueError');
    expect(box).toHaveTextContent('no rows for this region');
    expect(box).toHaveTextContent('Line 2');
  }, 10_000);

  it('stops a run', async () => {
    server.statuses = ['running'];
    server.job = job({ duration_ms: 1500 });
    show();
    const done = run();
    fireEvent.click(await screen.findByRole('button', { name: 'Stop' }));
    await done;
    expect(await screen.findByText('Run stopped.')).toBeInTheDocument();
    expect(server.toasts).toEqual(['Run stopped']);
  }, 10_000);
});
