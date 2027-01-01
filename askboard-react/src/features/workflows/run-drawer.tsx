/**
 * The run panel (plan 10, 3.28): a 260 px drawer along the bottom of the canvas after Dry run or Run, "Run #{n}" with
 * the step list at the left (state, name, rows in and out, duration) and, for the picked step, the first rows it
 * made at the right (dry runs keep them). The builder page asks for the run every 2 seconds while it is active.
 */
import clsx from 'clsx';
import { X } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { RunStatusPill, SampleTable, StepStatusIcon } from './run-history-sheet';
import { stepFacts } from './workflows-logic';
import type { IRunDetail } from './workflow-types';

interface IRunDrawerProps {
  number: number;
  detail: IRunDetail | undefined;
  error: string | null;
  onClose: () => void;
  onOpenHistory: () => void;
}

export default function RunDrawer({ number, detail, error, onClose, onOpenHistory }: IRunDrawerProps): ReactElement {
  const [picked, setPicked] = useState<string | null>(null);
  const steps = detail?.steps ?? [];
  const chosen = steps.find((step) => step.node_id === picked) ?? steps.find((step) => step.sample) ?? null;

  return (
    <section
      aria-label={`Run #${number}`}
      className="absolute inset-x-0 bottom-0 z-20 flex h-[16.25rem] flex-col border-t border-gray-200 bg-white shadow-[0_-8px_24px_-12px_rgb(10_22_51/0.25)]"
    >
      <div className="flex flex-none items-center gap-3 border-b border-gray-100 px-4 py-2.5">
        <h2 className="text-sm font-bold text-gray-900">Run #{number}</h2>
        {detail && <RunStatusPill status={detail.status} />}
        {detail?.is_dry_run && <span className="text-xs text-gray-600">Dry run: nothing was sent or written.</span>}
        <span className="flex-1" />
        <button type="button" onClick={onOpenHistory} className="text-xs font-semibold text-blue-700 hover:underline">
          Run history
        </button>
        <button
          type="button"
          aria-label="Close run panel"
          onClick={onClose}
          className="grid h-7 w-7 place-items-center rounded-md text-gray-600 hover:bg-gray-100"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>
      {error ? (
        <p className="px-4 py-3 text-sm text-red-700">{error}</p>
      ) : !detail ? (
        <div className="grid flex-1 place-items-center">
          <Spinner className="h-5 w-5 text-blue-600" />
        </div>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,18rem)_minmax(0,1fr)]">
          <ul className="min-h-0 overflow-y-auto border-r border-gray-100 py-1.5" aria-label="Steps">
            {steps.length === 0 && <li className="px-4 py-2 text-sm text-gray-600">Waiting for a worker...</li>}
            {steps.map((step) => (
              <li key={step.id}>
                <button
                  type="button"
                  onClick={() => setPicked(step.node_id)}
                  aria-current={chosen?.id === step.id || undefined}
                  className={clsx(
                    'flex w-full min-w-0 items-start gap-2 px-4 py-1.5 text-left hover:bg-gray-50',
                    chosen?.id === step.id && 'bg-blue-50'
                  )}
                >
                  <span className="mt-0.5">
                    <StepStatusIcon status={step.status} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold text-gray-900">{step.node_name}</span>
                    <span className="block truncate text-xs text-gray-600">
                      {step.error ?? step.skip_reason ?? stepFacts(step)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div className="flex min-h-0 min-w-0 flex-col px-4 py-3">
            {detail.status === 'failed' && detail.error && !chosen?.error && (
              <p className="mb-2 flex-none text-xs break-words text-red-700">{detail.error}</p>
            )}
            {chosen?.sample ? (
              <>
                <p className="mb-2 flex-none text-xs font-semibold text-gray-700">
                  {chosen.node_name}: the first {chosen.sample.rows.length.toLocaleString()} rows
                </p>
                <SampleTable sample={chosen.sample} />
              </>
            ) : (
              <p className="text-sm text-gray-600">
                {detail.is_dry_run
                  ? 'Pick a step to see the rows it made.'
                  : 'Real runs keep no rows. Use Dry run to see what each step makes.'}
              </p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
