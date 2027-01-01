/**
 * Approve AI action (plan 08, 3.16), /app/ai-approvals/:token, inside the app shell. The server decides who may
 * see a request (the member the AI acted for); anyone else gets "This request isn't available to you."
 *
 *   Card 1   the request: title and status pill, the summary, "Requested by ...", "Why it needs approval", the
 *            details, and the "Exact request" disclosure with the tool's arguments
 *   Card 2   the decision: "Expires in 29:56" counting down, Approve and Reject ("Yes, add it" / "No, don't add
 *            it" for a board or a copy); once decided, the result in its place
 *
 * Under the cards, "Back to the app" returns to the conversation the request came from. A request from an AI
 * connector (plan 09, 3.19) names its connection after "Requested by", and has no conversation, so the server's
 * `return_url` is /app/home.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpRight,
  CheckCircle2,
  ChevronRight,
  Clock,
  ShieldCheck,
  ShieldAlert,
  TriangleAlert,
  XCircle
} from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { appPath } from '../insight-ai/blocks-logic';
import { approvalQuery, decideApproval, getApproval } from '../insight-ai/insight-ai-api';
import { countdown } from '../insight-ai/insight-ai-logic';
import type { IApproval } from '../insight-ai/insight-ai-types';
import { useCountdown } from '../insight-ai/use-countdown';

const PILL: Record<string, string> = {
  pending: 'border-amber-600/60 text-amber-700',
  approved: 'border-green-200 bg-green-100 text-green-800',
  failed: 'border-red-200 bg-red-100 text-red-700'
};

/** What card 2 says once the request is no longer pending. */
const ENDED: Record<string, string> = {
  rejected: 'Rejected - nothing was changed.',
  expired: 'This request expired. Ask the AI again if you still want it.',
  cancelled:
    'Something changed after the AI asked, so nothing ran. Ask again and the AI will work from how things are now.'
};

function StatusPill({ status }: { status: string }): ReactElement {
  return (
    <span
      className={clsx(
        'flex-none rounded-full border px-2.5 py-0.5 text-xs font-semibold',
        PILL[status] ?? 'border-gray-200 bg-gray-50 text-gray-600'
      )}
    >
      {status}
    </span>
  );
}

function RequestCard({ approval, status }: { approval: IApproval; status: string }): ReactElement {
  const [open, setOpen] = useState(false);
  const requestedAt = new Date(approval.requested_at).toLocaleString();
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-6 shadow-xs">
      <div className="flex items-start justify-between gap-3">
        <h2 className="min-w-0 text-lg font-bold text-gray-900">{approval.title}</h2>
        <StatusPill status={status} />
      </div>
      {approval.summary && <p className="mt-2 text-[0.9375rem] text-gray-600">{approval.summary}</p>}
      <p className="mt-2 text-xs break-words text-gray-500">
        Requested by {approval.requested_by.label}
        {approval.requested_by.connection_label && ` · ${approval.requested_by.connection_label}`} · {requestedAt}
      </p>

      {approval.reasons.length > 0 && (
        <div className="mt-5 rounded-xl border border-amber-600/30 bg-amber-50 px-4 py-3">
          <p className="flex items-center gap-2 text-sm font-bold text-amber-900">
            <ShieldAlert className="h-4 w-4 text-amber-600" aria-hidden />
            Why it needs approval
          </p>
          <ul className="mt-2 space-y-1.5 text-sm text-amber-900">
            {approval.reasons.map((reason) => (
              <li key={reason} className="flex items-start gap-2">
                <TriangleAlert className="mt-0.5 h-3.5 w-3.5 flex-none text-amber-600" aria-hidden />
                {reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      {approval.details.length > 0 && (
        <dl className="mt-5 space-y-3 text-sm">
          {approval.details.map((detail) => (
            <div key={detail.label} className="grid gap-1 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
              <dt className="text-gray-500">{detail.label}</dt>
              <dd className="min-w-0 text-gray-900">
                {detail.items && detail.items.length > 0 ? (
                  <ul className="list-disc space-y-0.5 pl-5">
                    {detail.items.map((item) => (
                      <li key={item} className="break-words">
                        {item}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <span className="break-words">{detail.value}</span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}

      <div className="mt-5 rounded-lg border border-gray-200">
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          className="flex w-full items-center gap-1.5 px-3 py-2.5 text-left text-sm font-semibold text-gray-700 hover:text-gray-900"
        >
          <ChevronRight className={clsx('h-4 w-4 transition-transform', open && 'rotate-90')} aria-hidden />
          Exact request
        </button>
        {open && (
          <pre className="max-h-80 overflow-auto border-t border-gray-200 bg-gray-50 p-3 font-mono text-xs leading-relaxed text-gray-800">
            {JSON.stringify(approval.exact_request, null, 2)}
          </pre>
        )}
      </div>
    </section>
  );
}

function DecisionCard({ approval, token }: { approval: IApproval; token: string }): ReactElement {
  const queryClient = useQueryClient();
  const left = useCountdown(approval.status === 'pending' ? approval.expires_at : null);
  const status = approval.status === 'pending' && left === 0 ? 'expired' : approval.status;

  const decide = useMutation({
    mutationFn: (decision: 'approve' | 'reject') => decideApproval(token, decision),
    onSuccess: (next) => {
      queryClient.setQueryData(approvalQuery(token), next);
      if (next.status === 'rejected') toast.success(ENDED.rejected);
      else if (next.status === 'approved') toast.success(next.result?.message || 'Approved');
      else if (next.status === 'failed')
        toast.error(next.error_message || 'It could not be done. Nothing was changed.');
    },
    onError: (error) => {
      toast.error(error);
      // Expired, cancelled or decided elsewhere: show how it stands now.
      if (error instanceof ApiError && error.status === 409)
        void queryClient.invalidateQueries({ queryKey: approvalQuery(token) });
    }
  });

  if (status === 'approved') {
    const content = approval.result?.content;
    const url =
      approval.result?.url ??
      (content && typeof content === 'object' && typeof (content as { url?: unknown }).url === 'string'
        ? (content as { url: string }).url
        : null);
    return (
      <section className="flex flex-wrap items-center gap-3 rounded-2xl border border-gray-200 bg-white p-6 shadow-xs">
        <CheckCircle2 className="h-5 w-5 flex-none text-green-500" aria-hidden />
        <p className="min-w-0 flex-1 text-sm text-gray-900">{approval.result?.message || 'Approved and done.'}</p>
        {url && (
          <Link
            to={appPath(url)}
            className="inline-flex items-center gap-1 text-sm font-bold text-blue-600 hover:text-blue-800"
          >
            Open
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
          </Link>
        )}
      </section>
    );
  }
  if (status === 'failed') {
    return (
      <section role="alert" className="flex items-start gap-3 rounded-2xl border border-red-200 bg-white p-6 shadow-xs">
        <XCircle className="h-5 w-5 flex-none text-red-600" aria-hidden />
        <p className="text-sm text-gray-900">
          {approval.error_message || 'It could not be done. Nothing was changed.'}
        </p>
      </section>
    );
  }
  if (status !== 'pending') {
    return (
      <section className="rounded-2xl border border-gray-200 bg-white p-6 text-sm text-gray-700 shadow-xs">
        {ENDED[status] ?? status}
      </section>
    );
  }

  const adds = approval.buttons === 'add';
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-6 shadow-xs">
      <p className="flex items-center gap-2 text-sm text-gray-600">
        <Clock className="h-4 w-4" aria-hidden />
        Expires in {countdown(left)}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          onClick={() => decide.mutate('approve')}
          loading={decide.isPending && decide.variables === 'approve'}
          disabled={decide.isPending}
        >
          {!(decide.isPending && decide.variables === 'approve') && <ShieldCheck className="h-4 w-4" aria-hidden />}
          {adds ? 'Yes, add it' : 'Approve'}
        </Button>
        <Button
          variant="outline"
          onClick={() => decide.mutate('reject')}
          loading={decide.isPending && decide.variables === 'reject'}
          disabled={decide.isPending}
        >
          {!(decide.isPending && decide.variables === 'reject') && <XCircle className="h-4 w-4" aria-hidden />}
          {adds ? "No, don't add it" : 'Reject'}
        </Button>
      </div>
    </section>
  );
}

export default function ApprovalPage(): ReactElement {
  const token = useParams().token ?? '';
  const approval = useQuery({
    queryKey: approvalQuery(token),
    queryFn: () => getApproval(token),
    enabled: Boolean(token),
    retry: false
  });

  const header = (
    <div>
      <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-[2rem]">Approve AI action</h1>
      <p className="mt-1 text-[0.9375rem] text-gray-500">
        An AI assistant asked to do something that needs your confirmation.
      </p>
    </div>
  );

  if (approval.isPending && token) {
    return (
      <div className="space-y-6">
        {header}
        <p className="flex items-center justify-center gap-2 py-16 text-sm text-gray-500">
          <Spinner className="h-4 w-4 text-blue-600" />
          Loading request...
        </p>
      </div>
    );
  }

  if (!approval.data) {
    return (
      <div className="space-y-6">
        {header}
        <p className="mx-auto max-w-[46.5rem] rounded-2xl border border-gray-200 bg-white p-6 text-sm text-gray-600">
          This request isn&apos;t available to you.
        </p>
      </div>
    );
  }

  const data = approval.data;
  const back = data.return_url ? appPath(data.return_url) : '/app/home';
  return (
    <div className="space-y-6">
      {header}
      <div className="mx-auto w-full max-w-[46.5rem] space-y-4">
        <RequestCard approval={data} status={data.status} />
        <DecisionCard approval={data} token={token} />
        <p className="text-center">
          <Link to={back} className="text-[0.8125rem] text-gray-500 underline hover:text-gray-700">
            Back to the app
          </Link>
        </p>
      </div>
    </div>
  );
}
