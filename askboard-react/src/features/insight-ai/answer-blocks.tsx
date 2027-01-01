/**
 * The cards an answer can hold besides its text (plan 08, 3.8 to 3.10), in the order the tools ran:
 *
 *   chart     a render_chart card: small upper-case title, then the phase 04 chart about 260 px tall
 *   proposal  a chart, dataset or board the assistant proposed, with "Save chart", "Create dataset" or
 *             "Add board" (which always asks first, so it opens the approval page)
 *   change    a write that ran: a check, the sentence, "Open" and the undo button
 *   approval  a write waiting for the member: "Waiting for your approval", the countdown, "Review and approve";
 *             it follows the decision while it is pending
 *   refused   a write that was refused, with the reason
 *   question  an ask_user card: the question, up to four choices, "Or type your answer below."
 */
import { useMutation, useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpRight,
  Ban,
  CheckCircle2,
  ChevronRight,
  Clock,
  Database,
  LayoutDashboard,
  BarChart3,
  ShieldAlert,
  Undo2
} from 'lucide-react';
import { lazy, ReactElement, Suspense, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { appChartMode } from '../../shared/utils/chart-theme';
import { usePreferences } from '../shell/app-layout';
import { appPath, approvalToken, chartBlock, columnNames, entityUrl, list, num, record, str } from './blocks-logic';
import { approvalQuery, getApproval, saveProposal, undoChange } from './insight-ai-api';
import { countdown } from './insight-ai-logic';
import type { AiBlock } from './insight-ai-types';
import { useCountdown } from './use-countdown';

// ECharts is heavy: load it with the first chart, not with the page.
const ChartView = lazy(() => import('../charts/renderers/chart-view'));

function CardTitle({ children }: { children: string }): ReactElement {
  return <p className="text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">{children}</p>;
}

// ── Chart ───────────────────────────────────────────────────────────────────────────────────────

export function ChartCard({ block }: { block: AiBlock }): ReactElement {
  const chart = chartBlock(block);
  const preferences = usePreferences().data;
  return (
    <figure className="min-w-0 rounded-xl border border-gray-200 bg-white p-4">
      {chart.title && (
        <figcaption>
          <CardTitle>{chart.title}</CardTitle>
        </figcaption>
      )}
      <div className="mt-3 h-[16.25rem] min-w-0">
        {chart.reply.rows.length === 0 ? (
          <p className="grid h-full place-items-center text-sm text-gray-500">No rows to draw.</p>
        ) : (
          <Suspense
            fallback={
              <div className="grid h-full place-items-center">
                <Spinner className="h-5 w-5 text-blue-600" />
              </div>
            }
          >
            <ChartView
              chartType={chart.chartType}
              reply={chart.reply}
              config={chart.config}
              theme={appChartMode()}
              locale={preferences?.locale}
              currency={preferences?.currency}
            />
          </Suspense>
        )}
      </div>
    </figure>
  );
}

// ── Proposal ────────────────────────────────────────────────────────────────────────────────────

const PROPOSAL_LOOK: Record<string, { label: string; button: string; icon: typeof BarChart3 }> = {
  chart: { label: 'Proposed chart', button: 'Save chart', icon: BarChart3 },
  dataset: { label: 'Proposed dataset', button: 'Create dataset', icon: Database },
  dashboard: { label: 'Proposed board', button: 'Add board', icon: LayoutDashboard }
};

export function ProposalCard({ block, canAct }: { block: AiBlock; canAct: boolean }): ReactElement {
  const navigate = useNavigate();
  const kind = str(block.kind) || 'chart';
  const look = PROPOSAL_LOOK[kind] ?? PROPOSAL_LOOK.chart;
  const Icon = look.icon;
  const spec = record(block.spec);
  const problems = list(block.problems).map(str).filter(Boolean);
  const valid = block.valid !== false && problems.length === 0;
  const proposalId = num(block.proposal_id);
  const [saved, setSaved] = useState<{ url: string | null } | null>(null);
  const [showSql, setShowSql] = useState(false);

  const save = useMutation({
    mutationFn: () => saveProposal(proposalId ?? 0),
    onSuccess: (reply) => {
      if (reply.status === 'needs_approval' && reply.approval_url) {
        navigate(appPath(reply.approval_url));
        return;
      }
      const entity = reply.entity;
      setSaved({ url: entity ? entityUrl(entity.type, entity.id, entity.url) : null });
      toast.success(kind === 'dataset' ? 'Dataset created' : kind === 'dashboard' ? 'Board added' : 'Chart saved');
    },
    onError: (error) => toast.error(error)
  });

  const preview = record(block.preview);
  // Each kind's preview (dataset: sql and columns; board: tiles), with the spec as a fallback.
  const columns = columnNames(list(preview.columns).length > 0 ? preview.columns : spec.columns);
  const tiles = list(list(preview.tiles).length > 0 ? preview.tiles : spec.tiles)
    .map((tile) => str(record(tile).title) || str(record(tile).name))
    .filter(Boolean);
  const sql = str(preview.sql) || str(spec.sql);

  return (
    <div className="min-w-0 rounded-xl border border-gray-200 bg-white p-4">
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-highlight/45 text-blue-800">
          <Icon className="h-4.5 w-4.5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <CardTitle>{look.label}</CardTitle>
          <p className="mt-0.5 truncate text-sm font-bold text-gray-900">{str(block.title) || str(spec.name)}</p>
          {kind === 'chart' && (
            <p className="mt-0.5 text-[0.8125rem] text-gray-500">
              {[str(block.dataset_name) || str(spec.dataset_name), str(block.chart_type) || str(spec.chart_type)]
                .filter(Boolean)
                .join(' · ')}
            </p>
          )}
          {kind === 'dataset' && (
            <p className="mt-0.5 text-[0.8125rem] text-gray-500">
              {preview.source === 'description'
                ? 'Built from a description'
                : [str(block.connection_name), str(spec.table) || str(spec.source_name)].filter(Boolean).join(' · ') ||
                  'Built from a description'}
            </p>
          )}
        </div>
      </div>

      {kind === 'chart' && list(preview.rows).length > 0 && (
        <div className="mt-3">
          <ChartCard
            block={{
              type: 'chart',
              title: '',
              chart_type: str(block.chart_type) || str(spec.chart_type),
              config: Object.keys(record(block.config)).length > 0 ? block.config : spec.config,
              columns: preview.columns,
              rows: preview.rows
            }}
          />
        </div>
      )}

      {kind === 'dataset' && columns.length > 0 && (
        <p className="mt-3 text-[0.8125rem] text-gray-600">
          {columns.slice(0, 8).join(', ')}
          {columns.length > 8 && <span className="text-gray-500"> +{columns.length - 8} more</span>}
        </p>
      )}
      {kind === 'dataset' && sql && (
        <div className="mt-2">
          <button
            type="button"
            onClick={() => setShowSql((value) => !value)}
            aria-expanded={showSql}
            className="inline-flex items-center gap-1 text-[0.8125rem] font-semibold text-gray-700 hover:text-gray-900"
          >
            <ChevronRight className={clsx('h-3.5 w-3.5 transition-transform', showSql && 'rotate-90')} aria-hidden />
            SQL
          </button>
          {showSql && (
            <pre className="mt-1.5 max-h-60 overflow-auto rounded-md bg-gray-50 p-3 font-mono text-xs text-gray-800">
              {sql}
            </pre>
          )}
        </div>
      )}
      {kind === 'dashboard' && tiles.length > 0 && (
        <ul className="mt-3 space-y-1 text-[0.8125rem] text-gray-700">
          {tiles.map((title, index) => (
            <li key={`${title}-${index}`} className="flex items-center gap-2">
              <BarChart3 className="h-3.5 w-3.5 flex-none text-gray-500" aria-hidden />
              <span className="truncate">{title}</span>
            </li>
          ))}
        </ul>
      )}

      {problems.length > 0 && (
        <ul className="mt-3 space-y-1 rounded-md bg-amber-50 px-3 py-2 text-[0.8125rem] text-amber-900">
          {problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}

      {canAct && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {saved ? (
            <>
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-green-800">
                <CheckCircle2 className="h-4 w-4 text-green-500" aria-hidden />
                Saved
              </span>
              {saved.url && (
                <Link
                  to={saved.url}
                  className="inline-flex items-center gap-1 text-sm font-bold text-blue-600 hover:text-blue-800"
                >
                  Open
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
                </Link>
              )}
            </>
          ) : (
            <Button
              size="sm"
              onClick={() => save.mutate()}
              loading={save.isPending}
              disabled={!valid || proposalId === null}
            >
              {look.button}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

// ── Change done ─────────────────────────────────────────────────────────────────────────────────

export function ChangeCard({ block, canAct }: { block: AiBlock; canAct: boolean }): ReactElement {
  const entity = record(block.entity);
  const url = entityUrl(str(entity.type), num(entity.id), str(block.url) || str(block.open_url) || null);
  const changeId = num(block.change_id);
  const [undone, setUndone] = useState(Boolean(block.undone_at));
  const undo = useMutation({
    mutationFn: () => undoChange(changeId ?? 0),
    onSuccess: (reply) => {
      setUndone(true);
      toast.success(reply.message || 'Undone');
    },
    onError: (error) => toast.error(error)
  });
  const label = str(block.undo_label) || 'Undo';
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-gray-200 bg-white px-4 py-3">
      <CheckCircle2 className="h-4.5 w-4.5 flex-none text-green-500" aria-hidden />
      <p className="min-w-0 flex-1 text-sm text-gray-900">{str(block.summary)}</p>
      {url && !undone && (
        <Link to={url} className="inline-flex items-center gap-1 text-sm font-bold text-blue-600 hover:text-blue-800">
          Open
          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
        </Link>
      )}
      {undone ? (
        <span className="text-[0.8125rem] text-gray-500">Undone</span>
      ) : (
        canAct &&
        block.undoable !== false &&
        changeId !== null && (
          <Button size="sm" variant="outline" onClick={() => undo.mutate()} loading={undo.isPending}>
            {!undo.isPending && <Undo2 className="h-3.5 w-3.5" aria-hidden />}
            {label}
          </Button>
        )
      )}
    </div>
  );
}

// ── Waiting for approval ────────────────────────────────────────────────────────────────────────

const DECIDED: Record<string, string> = {
  approved: 'Approved',
  rejected: 'Rejected',
  expired: 'Expired',
  cancelled: 'Cancelled',
  failed: 'Failed'
};

export function ApprovalCard({ block, canAct }: { block: AiBlock; canAct: boolean }): ReactElement {
  const navigate = useNavigate();
  const token = approvalToken(block);
  const initial = str(block.status) || 'pending';
  // Follow the decision while it is pending (the member may decide in another tab or an AI client).
  const status = useQuery({
    queryKey: approvalQuery(token),
    queryFn: () => getApproval(token),
    enabled: Boolean(token) && initial === 'pending',
    refetchInterval: (query) => (query.state.data && query.state.data.status !== 'pending' ? false : 10_000),
    retry: false
  });
  const current = status.data?.status ?? initial;
  const left = useCountdown(current === 'pending' ? (status.data?.expires_at ?? str(block.expires_at)) : null);
  const pending = current === 'pending' && left > 0;
  const shown = current === 'pending' && left === 0 ? 'expired' : current;

  return (
    <div
      className={clsx('min-w-0 rounded-xl border bg-white p-4', pending ? 'border-amber-600/60' : 'border-gray-200')}
    >
      <div className="flex items-start gap-3">
        <ShieldAlert
          className={clsx('mt-0.5 h-5 w-5 flex-none', pending ? 'text-amber-600' : 'text-gray-500')}
          aria-hidden
        />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-bold text-gray-900">
            {pending ? 'Waiting for your approval' : (DECIDED[shown] ?? shown)}
          </p>
          <p className="mt-0.5 text-sm text-gray-700">{status.data?.title ?? str(block.title)}</p>
          {pending && (
            <p className="mt-1.5 inline-flex items-center gap-1.5 text-[0.8125rem] text-gray-500">
              <Clock className="h-3.5 w-3.5" aria-hidden />
              Expires in {countdown(left)}
            </p>
          )}
        </div>
      </div>
      {pending && canAct && token && (
        <div className="mt-3">
          <Button size="sm" onClick={() => navigate(`/app/ai-approvals/${encodeURIComponent(token)}`)}>
            Review and approve
          </Button>
        </div>
      )}
    </div>
  );
}

// ── Refused ─────────────────────────────────────────────────────────────────────────────────────

export function RefusedCard({ block }: { block: AiBlock }): ReactElement {
  return (
    <div className="flex min-w-0 items-start gap-2.5 rounded-xl border border-gray-200 bg-gray-50 px-4 py-3 text-sm text-gray-700">
      <Ban className="mt-0.5 h-4 w-4 flex-none text-gray-500" aria-hidden />
      <p className="min-w-0">{str(block.reason) || 'This was refused.'}</p>
    </div>
  );
}

// ── Question (ask_user) ─────────────────────────────────────────────────────────────────────────

export function QuestionCard({
  block,
  active,
  onChoose
}: {
  block: AiBlock;
  /** Only the last answer's open question takes a choice. */
  active: boolean;
  onChoose: (choice: string, toolUseId: string) => void;
}): ReactElement {
  const choices = list(block.choices).map(str).filter(Boolean).slice(0, 4);
  // Once answered, the server keeps the reply on the block: the chosen button stays marked.
  const answer = str(block.answer);
  return (
    <div className="min-w-0 rounded-xl border border-gray-200 bg-white p-4">
      <p className="text-sm font-bold text-gray-900">{str(block.question)}</p>
      {choices.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {choices.map((choice) => (
            <button
              key={choice}
              type="button"
              disabled={!active || Boolean(answer)}
              aria-pressed={answer ? answer === choice : undefined}
              onClick={() => onChoose(choice, str(block.tool_use_id))}
              className={clsx(
                'rounded-full border px-3.5 py-1.5 text-sm disabled:cursor-not-allowed',
                answer === choice
                  ? 'border-blue-600 bg-blue-50 font-semibold text-blue-800'
                  : 'border-gray-300 bg-white text-gray-900 hover:border-blue-600 hover:text-blue-800 disabled:opacity-60'
              )}
            >
              {choice}
            </button>
          ))}
        </div>
      )}
      {answer && !choices.includes(answer) && <p className="mt-3 text-[0.8125rem] text-gray-600">Answered: {answer}</p>}
      {active && !answer && <p className="mt-3 text-[0.8125rem] text-gray-500">Or type your answer below.</p>}
    </div>
  );
}
