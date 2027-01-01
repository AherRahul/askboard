/**
 * One answer in the thread (plan 08, 3.7, 3.8 and 3.15), stored or still streaming. Top to bottom:
 *
 *   step lines and "Thinking..."   while streaming only (they live on inside Sources and steps)
 *   the text                       Markdown, rendered as it arrives
 *   cards                          charts, proposals, changes, approvals, refusals and questions, in tool order
 *   Sources and steps              " · 2 queries, 31 rows from 1 source"; opened, one row per data step
 *   flags                          "Unfiltered query", "Stopped at the step limit"
 *   Stopped. / the error card      when the answer ended early
 *   the usage line                 "11,625 tokens · 2 model calls"
 */
import clsx from 'clsx';
import { Check, ChevronRight, Copy, RotateCcw, ShieldCheck, Table2, TriangleAlert, X } from 'lucide-react';
import { ReactElement, useCallback, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Spinner } from '../../shared/ui/spinner';
import DocumentSources from '../documents/document-sources';
import { passagesLine, passagesOf } from '../documents/documents-logic';
import { copyText } from '../sharing/clipboard';
import { ApprovalCard, ChangeCard, ChartCard, ProposalCard, QuestionCard, RefusedCard } from './answer-blocks';
import type { IAnswerView } from './blocks-logic';
import { counted, errorCard, hasSources, sourcesLine, usageLine } from './insight-ai-logic';
import type { AiBlock, IAiStep, ISources } from './insight-ai-types';
import { Markdown } from './markdown';

// ── Steps while streaming ───────────────────────────────────────────────────────────────────────

function StepLines({ answer }: { answer: IAnswerView }): ReactElement {
  return (
    <ul className="space-y-1.5 text-sm text-gray-600" aria-live="polite">
      {answer.steps.map((step) => (
        <li key={step.id} className="flex items-center gap-2">
          {step.status === 'running' ? (
            <Spinner className="h-3.5 w-3.5 text-blue-600" />
          ) : step.status === 'error' ? (
            <X className="h-3.5 w-3.5 text-red-600" aria-hidden />
          ) : (
            <Check className="h-3.5 w-3.5 text-blue-600" aria-hidden />
          )}
          {step.label || step.tool}
        </li>
      ))}
      <li className="flex items-center gap-2">
        <Spinner className="h-3.5 w-3.5 text-gray-500" />
        Thinking...
      </li>
    </ul>
  );
}

// ── Sources and steps ───────────────────────────────────────────────────────────────────────────

function StepRow({ step }: { step: IAiStep }): ReactElement {
  return (
    <li className="min-w-0 py-2.5">
      <div className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1.5 text-sm">
        <Table2 className="h-4 w-4 flex-none text-gray-500" aria-hidden />
        <span className="min-w-0 truncate font-medium text-gray-900">{step.source_name || step.tool}</span>
        {typeof step.row_count === 'number' && <span className="text-gray-500">{counted(step.row_count, 'row')}</span>}
        {step.verified && (
          <span className="rounded-full bg-highlight/45 px-2 py-px text-[0.6875rem] font-bold text-blue-800">
            Verified answer
          </span>
        )}
        {step.rls_applied && (
          <span className="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-px text-[0.6875rem] font-bold text-blue-800">
            <ShieldCheck className="h-3 w-3" aria-hidden />
            Row-level security
          </span>
        )}
        {step.unfiltered && (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-600/40 bg-amber-50 px-2 py-px text-[0.6875rem] font-bold text-amber-700">
            <TriangleAlert className="h-3 w-3" aria-hidden />
            Not filtered
          </span>
        )}
      </div>
      {step.code && (
        <div className="relative mt-2">
          <pre className="max-h-72 overflow-auto rounded-md bg-gray-50 p-3 pr-10 font-mono text-xs leading-relaxed text-gray-800">
            {step.code}
          </pre>
          <button
            type="button"
            onClick={() => void copyText(step.code ?? '', 'Copied')}
            aria-label="Copy code"
            className="absolute top-2 right-2 grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
          >
            <Copy className="h-3.5 w-3.5" aria-hidden />
          </button>
        </div>
      )}
    </li>
  );
}

function HowIGotThis({ sources }: { sources: ISources }): ReactElement {
  const [open, setOpen] = useState(false);
  // Document searches show as Sources (plan 13, 3.12), not as data steps.
  const steps = (sources.steps ?? []).filter(
    (step) => !step.passages && (step.source_name || step.code || typeof step.row_count === 'number')
  );
  const passages = passagesOf(sources.steps);
  const line = [
    sources.summary && sources.summary.queries > 0 ? sourcesLine(sources.summary) : '',
    passages.length > 0 ? passagesLine(passages) : ''
  ]
    .filter(Boolean)
    .join(' · ');
  // The last answer's list opens behind the composer, so bring it into view once when it opens. A stable callback
  // ref runs only when the panel mounts, not on every render while it's open.
  const reveal = useCallback((panel: HTMLDivElement | null): void => {
    panel?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
  }, []);
  return (
    <div className="min-w-0">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="inline-flex max-w-full items-center gap-1.5 rounded text-[0.8125rem] text-gray-500 hover:text-gray-700"
      >
        <ChevronRight className={clsx('h-3.5 w-3.5 flex-none transition-transform', open && 'rotate-90')} aria-hidden />
        <span className="font-semibold text-gray-700">Sources and steps</span>
        <span className="truncate">· {line}</span>
      </button>
      {open && (
        <div ref={reveal} className="mt-2 rounded-xl border border-gray-200 bg-white px-4 py-3">
          <span className="inline-block rounded-full bg-highlight/45 px-2.5 py-0.5 text-xs font-bold text-blue-800">
            Sources and steps
          </span>
          {steps.length > 0 && (
            <ul className="mt-1 divide-y divide-gray-100">
              {steps.map((step, index) => (
                <StepRow key={index} step={step} />
              ))}
            </ul>
          )}
          {passages.length > 0 && <DocumentSources passages={passages} />}
        </div>
      )}
    </div>
  );
}

// ── Errors (3.15) ───────────────────────────────────────────────────────────────────────────────

function ErrorCard({
  error,
  isAdmin,
  onRetry
}: {
  error: { code: string; message: string; detail?: string | null };
  isAdmin: boolean;
  onRetry?: () => void;
}): ReactElement {
  const card = errorCard(error.code, error.detail ?? null, isAdmin, error.message || null);
  return (
    <div
      role="alert"
      className={clsx(
        'min-w-0 rounded-lg border border-l-4 border-gray-200 bg-white px-4 py-3',
        card.tone === 'limit' ? 'border-l-amber-600' : 'border-l-red-600'
      )}
    >
      <p className="text-sm font-semibold text-gray-900">{card.lines[0]}</p>
      {card.lines.slice(1).map((line) => (
        <p key={line} className="mt-0.5 text-[0.8125rem] text-gray-600">
          {line}
        </p>
      ))}
      {error.code === 'connection_lost' ? (
        <Button size="sm" variant="outline" className="mt-3" onClick={() => window.location.reload()}>
          Reload
        </Button>
      ) : (
        card.retry &&
        onRetry && (
          <Button size="sm" variant="outline" className="mt-3" onClick={onRetry}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden />
            Try again
          </Button>
        )
      )}
    </div>
  );
}

// ── The answer ──────────────────────────────────────────────────────────────────────────────────

export interface IAnswerProps {
  answer: IAnswerView;
  /** The asker may act on cards (save, undo, approve); a shared chat's reader may not. */
  canAct: boolean;
  isAdmin: boolean;
  /** Whether its question card still takes a choice (the last answer, waiting for the member). */
  questionActive: boolean;
  onChoose: (choice: string, toolUseId: string) => void;
  onRetry?: () => void;
}

function Block({
  block,
  ...props
}: { block: AiBlock } & Omit<IAnswerProps, 'answer' | 'isAdmin' | 'onRetry'>): ReactElement | null {
  switch (block.type) {
    case 'chart':
      return <ChartCard block={block} />;
    case 'proposal':
      return <ProposalCard block={block} canAct={props.canAct} />;
    case 'change':
      return <ChangeCard block={block} canAct={props.canAct} />;
    case 'approval':
      return <ApprovalCard block={block} canAct={props.canAct} />;
    case 'refused':
      return <RefusedCard block={block} />;
    case 'question':
      return <QuestionCard block={block} active={props.questionActive && props.canAct} onChoose={props.onChoose} />;
    default:
      return null;
  }
}

export default function Answer({ answer, isAdmin, onRetry, ...props }: IAnswerProps): ReactElement {
  return (
    <div className="min-w-0 space-y-3">
      {answer.streaming && <StepLines answer={answer} />}
      {answer.text && <Markdown text={answer.text} />}
      {answer.blocks.map((block, index) => (
        <Block key={index} block={block} {...props} />
      ))}
      {!answer.streaming && hasSources(answer.sources) && <HowIGotThis sources={answer.sources} />}
      {(answer.unfiltered || answer.outOfSteps) && (
        <div className="flex flex-wrap items-center gap-2">
          {answer.unfiltered && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-600/40 bg-amber-50 px-2.5 py-0.5 text-xs font-bold text-amber-700">
              <TriangleAlert className="h-3 w-3" aria-hidden />
              Unfiltered query
            </span>
          )}
          {answer.outOfSteps && (
            <span className="text-[0.8125rem] text-amber-700">Stopped at the step limit</span>
          )}
        </div>
      )}
      {answer.status === 'stopped' && <p className="text-sm text-gray-500">Stopped.</p>}
      {answer.error && <ErrorCard error={answer.error} isAdmin={isAdmin} onRetry={onRetry} />}
      {!answer.streaming && answer.usage && answer.usage.model_calls > 0 && (
        <p className="text-xs text-gray-500">{usageLine(answer.usage)}</p>
      )}
    </div>
  );
}
