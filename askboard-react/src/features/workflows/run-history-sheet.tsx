/**
 * Run History (plan 10, 3.20): a 480 px sheet from the right with the workflow's runs, newest first, 20 a page
 * (cursor paging). A run card shows its status and number, its trigger, when it started, how long it took and the
 * rows it wrote, and for a failure the step that failed. Open a card to see each step; "View output" shows the rows
 * a dry run (or a failed step) kept. Active runs are asked again every 2 seconds and can be cancelled.
 *
 * Also the pieces the run drawer shares: the status pill, the step state icon and the sample rows dialog.
 */
import * as SheetPrimitive from '@radix-ui/react-dialog';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, ChevronDown, ChevronLeft, ChevronRight, Clock, LoaderCircle, Minus, Search, X } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import type { IRun, IRunStep, ISample, RunStatus, StepStatus } from './workflow-types';
import { cancelRun, getRun, listRuns, runKey, runsKey } from './workflows-api';
import { isActiveRun, RUN_STATUS, runFacts, runMatches, RunTone, STEP_LABELS, stepFacts } from './workflows-logic';

const POLL_MS = 2000;

// ── Shared pieces ───────────────────────────────────────────────────────────────────────────────

const TONES: Record<RunTone, string> = {
  good: 'bg-green-100 text-green-800',
  bad: 'bg-red-100 text-red-700',
  busy: 'bg-blue-50 text-blue-700',
  quiet: 'bg-gray-100 text-gray-700'
};

export function RunStatusPill({ status }: { status: RunStatus }): ReactElement {
  const { label, tone } = RUN_STATUS[status];
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-bold', TONES[tone])}>
      {tone === 'busy' && <LoaderCircle className="h-3 w-3 animate-spin" aria-hidden />}
      {label}
    </span>
  );
}

export function StepStatusIcon({ status }: { status: StepStatus }): ReactElement {
  const common = 'h-4 w-4 flex-none';
  const label = STEP_LABELS[status];
  if (status === 'succeeded') return <Check className={clsx(common, 'text-green-600')} aria-label={label} />;
  if (status === 'failed') return <X className={clsx(common, 'text-red-600')} aria-label={label} />;
  if (status === 'running')
    return <LoaderCircle className={clsx(common, 'animate-spin text-blue-600')} aria-label={label} />;
  if (status === 'skipped') return <Minus className={clsx(common, 'text-gray-500')} aria-label={label} />;
  return <Clock className={clsx(common, 'text-gray-400')} aria-label={label} />;
}

const cellText = (value: unknown): string =>
  value === null || value === undefined ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value);

/** The kept rows of one step, as a scrolling table. */
export function SampleTable({ sample }: { sample: ISample }): ReactElement {
  if (!sample.columns.length) return <p className="text-sm text-gray-600">This step kept no rows.</p>;
  return (
    <div className="min-h-0 overflow-auto rounded-lg border border-gray-200">
      <table className="min-w-full border-collapse text-left text-xs">
        <thead className="sticky top-0 bg-gray-50">
          <tr>
            {sample.columns.map((column) => (
              <th
                key={column}
                scope="col"
                className="border-b border-gray-200 px-3 py-2 font-semibold whitespace-nowrap text-gray-800"
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sample.rows.map((row, index) => (
            <tr key={index} className="border-b border-gray-100 last:border-0">
              {sample.columns.map((column, at) => (
                <td
                  key={column}
                  className="max-w-64 truncate px-3 py-1.5 whitespace-nowrap text-gray-700"
                  title={cellText(row[at])}
                >
                  {cellText(row[at])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SampleDialog({ step, onClose }: { step: IRunStep | null; onClose: () => void }): ReactElement {
  const sample = step?.sample;
  return (
    <Dialog open={step !== null} onOpenChange={(next) => !next && onClose()}>
      {step && (
        <DialogContent
          title={`${step.node_name} output`}
          description={sample ? `The first ${sample.rows.length.toLocaleString()} rows this step made.` : undefined}
          width="max-w-[60rem]"
        >
          <div className="flex min-h-0 flex-1 flex-col px-6 pt-4">
            {sample ? (
              <SampleTable sample={sample} />
            ) : (
              <p className="text-sm text-gray-600">This step kept no rows.</p>
            )}
          </div>
          <div className="flex flex-none justify-end px-6 pt-4 pb-6">
            <DialogClose asChild>
              <Button variant="outline">Close</Button>
            </DialogClose>
          </div>
        </DialogContent>
      )}
    </Dialog>
  );
}

// ── The sheet ───────────────────────────────────────────────────────────────────────────────────

interface IRunHistoryProps {
  open: boolean;
  onClose: () => void;
  workflowId: number;
  /** Open this run's card (a failure toast's "View"). */
  focusRun: number | null;
  canManage: boolean;
}

export default function RunHistorySheet({
  open,
  onClose,
  workflowId,
  focusRun,
  canManage
}: IRunHistoryProps): ReactElement {
  return (
    <SheetPrimitive.Root open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetPrimitive.Portal>
        <SheetPrimitive.Overlay className="fixed inset-0 z-40 bg-scrim/20" />
        <SheetPrimitive.Content
          aria-describedby={undefined}
          className="fixed top-0 right-0 z-50 flex h-dvh w-full max-w-[30rem] flex-col bg-white shadow-2xl focus:outline-none"
        >
          <div className="flex flex-none items-center justify-between gap-3 border-b border-gray-200 px-5 py-4">
            <SheetPrimitive.Title className="text-lg font-bold text-gray-900">Run History</SheetPrimitive.Title>
            <SheetPrimitive.Close
              aria-label="Close"
              className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
            >
              <X className="h-4 w-4" aria-hidden />
            </SheetPrimitive.Close>
          </div>
          {open && <RunList workflowId={workflowId} focusRun={focusRun} canManage={canManage} />}
        </SheetPrimitive.Content>
      </SheetPrimitive.Portal>
    </SheetPrimitive.Root>
  );
}

function RunList({ workflowId, focusRun, canManage }: Omit<IRunHistoryProps, 'open' | 'onClose'>): ReactElement {
  const [q, setQ] = useState('');
  // The cursors of the pages seen so far: Previous goes back one.
  const [cursors, setCursors] = useState<(number | null)[]>([null]);
  const cursor = cursors[cursors.length - 1];
  const runs = useQuery({
    queryKey: runsKey(workflowId, cursor),
    queryFn: () => listRuns(workflowId, cursor),
    placeholderData: keepPreviousData,
    refetchInterval: (query) => (query.state.data?.data.some((run) => isActiveRun(run.status)) ? POLL_MS : false)
  });
  const items = (runs.data?.data ?? []).filter((run) => runMatches(run, q));
  const next = runs.data?.meta.next_cursor ?? null;

  return (
    <>
      <div className="flex-none px-5 pt-4">
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            value={q}
            onChange={(event) => setQ(event.target.value)}
            placeholder="Search by status or trigger..."
            aria-label="Search runs"
            className="h-10 w-full pl-9 text-sm"
          />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        {runs.isPending ? (
          <div className="grid place-items-center py-10">
            <Spinner className="h-6 w-6 text-blue-600" />
          </div>
        ) : runs.isError ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <p>{runs.error.message}</p>
            <button type="button" className="mt-1 font-semibold underline" onClick={() => void runs.refetch()}>
              Try again
            </button>
          </div>
        ) : items.length === 0 ? (
          <p className="py-8 text-center text-sm text-gray-600">
            {q.trim() && runs.data?.data.length ? 'No runs match.' : "This automation hasn't run yet."}
          </p>
        ) : (
          <ul className="space-y-3">
            {items.map((run) => (
              <RunCard
                key={run.id}
                run={run}
                workflowId={workflowId}
                startOpen={run.id === focusRun}
                canManage={canManage}
              />
            ))}
          </ul>
        )}
      </div>
      <div className="flex flex-none items-center justify-between gap-2 border-t border-gray-200 px-5 py-3">
        <Button
          variant="outline"
          size="sm"
          disabled={cursors.length === 1}
          onClick={() => setCursors((list) => list.slice(0, -1))}
        >
          <ChevronLeft className="h-4 w-4" aria-hidden />
          Previous
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={next === null}
          onClick={() => setCursors((list) => [...list, next])}
        >
          Next
          <ChevronRight className="h-4 w-4" aria-hidden />
        </Button>
      </div>
    </>
  );
}

function RunCard({
  run,
  workflowId,
  startOpen,
  canManage
}: {
  run: IRun;
  workflowId: number;
  startOpen: boolean;
  canManage: boolean;
}): ReactElement {
  const [open, setOpen] = useState(startOpen);
  const [viewing, setViewing] = useState<IRunStep | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const client = useQueryClient();
  const active = isActiveRun(run.status);
  const detail = useQuery({
    queryKey: runKey(workflowId, run.id),
    queryFn: () => getRun(workflowId, run.id, true),
    enabled: open,
    refetchInterval: (query) => (query.state.data && isActiveRun(query.state.data.status) ? POLL_MS : false)
  });
  const facts = runFacts(run);
  const panelId = `wf-run-${run.id}`;

  const cancel = (): void => {
    setCancelling(true);
    cancelRun(workflowId, run.id)
      .then(() => {
        toast.success(`Cancelling run #${run.number}`);
        void client.invalidateQueries({ queryKey: ['workflows', workflowId, 'runs'] });
        void client.invalidateQueries({ queryKey: runKey(workflowId, run.id) });
      })
      .catch((error: unknown) => toast.error(error))
      .finally(() => setCancelling(false));
  };

  return (
    <li className="rounded-xl border border-gray-200 bg-white" aria-label={`Run #${run.number}`}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full min-w-0 items-start gap-3 px-4 py-3 text-left"
      >
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex items-center gap-2">
            <RunStatusPill status={run.status} />
            <span className="text-sm font-bold text-gray-900">Run #{run.number}</span>
          </div>
          <p className="truncate text-sm text-gray-700">{run.trigger_label}</p>
          {facts && <p className="text-xs text-gray-600">{facts}</p>}
          {run.status === 'failed' && (run.failed_step || run.error) && (
            <p className="text-xs break-words text-red-700">
              {run.failed_step
                ? `${run.failed_step.name}: ${run.failed_step.error ?? run.error ?? 'Failed'}`
                : run.error}
            </p>
          )}
          {run.status === 'skipped' && run.skip_reason && <p className="text-xs text-gray-600">{run.skip_reason}</p>}
        </div>
        <ChevronDown
          className={clsx('mt-1 h-4 w-4 flex-none text-gray-500 transition-transform', open && 'rotate-180')}
          aria-hidden
        />
      </button>
      {open && (
        <div id={panelId} className="border-t border-gray-100 px-4 py-3">
          {detail.isPending ? (
            <Spinner className="h-5 w-5 text-blue-600" />
          ) : detail.isError ? (
            <p className="text-sm text-red-700">{detail.error.message}</p>
          ) : detail.data.steps.length === 0 ? (
            <p className="text-sm text-gray-600">No steps ran yet.</p>
          ) : (
            <ul className="space-y-2">
              {detail.data.steps.map((step) => (
                <li key={step.id} className="flex min-w-0 items-start gap-2.5">
                  <span className="mt-0.5">
                    <StepStatusIcon status={step.status} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-gray-900">{step.node_name}</p>
                    <p className="text-xs text-gray-600">{stepFacts(step) || STEP_LABELS[step.status]}</p>
                    {(step.error || step.skip_reason) && (
                      <p className={clsx('text-xs break-words', step.error ? 'text-red-700' : 'text-gray-600')}>
                        {step.error ?? step.skip_reason}
                      </p>
                    )}
                  </div>
                  {step.has_sample && step.sample && (
                    <button
                      type="button"
                      onClick={() => setViewing(step)}
                      className="flex-none text-xs font-semibold text-blue-700 hover:underline"
                    >
                      View output
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {active && canManage && (
            <Button variant="outline" size="sm" className="mt-3" loading={cancelling} onClick={cancel}>
              Cancel run
            </Button>
          )}
        </div>
      )}
      <SampleDialog step={viewing} onClose={() => setViewing(null)} />
    </li>
  );
}
