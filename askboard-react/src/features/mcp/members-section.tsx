/**
 * Who uses AI connectors (plan 09, 3.15), for Manage AI Connectors only: every member's connected apps and personal
 * keys from GET /mcp/connections?scope=all. A summary line ("1 member, 1 active connection") with "Show ended
 * connections"; a table of Member, Connected app, Connected, Last used (with the last IP), Calls, 30 days and a red
 * "Revoke" (ended rows are grey and say why they stopped instead); 50 rows a page. "See what they did" opens AI
 * Activity filtered to AI clients.
 *
 * Under it, the OAuth clients card (3.16).
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Users } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { pageCount } from '../../shared/utils/paging';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { allConnectionsQuery, listAllConnections, MCP_QUERY, MEMBERS_PAGE_SIZE, stopConnection } from './mcp-api';
import { appSubline, endedText, isEnded, lastUsedText, membersSummary, relativeTime } from './mcp-logic';
import { EmptyBox, HeaderIcon } from './mcp-ui';
import OAuthClientsCard from './oauth-clients-card';
import type { IMcpConnection } from './mcp-types';

const TH = 'px-3 py-2.5 text-[0.8125rem] font-medium whitespace-nowrap text-gray-500';
const TD = 'px-3 py-3 align-middle';
const COLUMNS = ['Member', 'Connected app', 'Connected', 'Last used', 'Calls, 30 days', 'Access'];

function ConnectionRow({
  row,
  meId,
  now,
  revoking,
  onRevoke
}: {
  row: IMcpConnection;
  meId: number;
  now: number;
  revoking: boolean;
  onRevoke: () => void;
}): ReactElement {
  const ended = isEnded(row, now);
  const sub = appSubline(row);
  return (
    <tr className={clsx('border-b border-gray-100 last:border-0', ended && 'text-gray-400')}>
      <td className={TD}>
        <span className={clsx('block truncate text-sm', ended ? 'text-gray-400' : 'text-gray-900')}>
          {row.user?.name || row.user?.email}
        </span>
        <span className="block truncate text-xs text-gray-500">{row.user?.email}</span>
      </td>
      <td className={TD}>
        <span className={clsx('block truncate text-sm', ended ? 'text-gray-400' : 'text-gray-900')}>{row.name}</span>
        <span className="block truncate text-xs text-gray-500">
          {sub.label}
          {sub.mono && <span className="ml-1 font-mono text-[0.6875rem]">{sub.mono}</span>}
        </span>
      </td>
      <td className={clsx(TD, 'text-[0.8125rem]', ended ? 'text-gray-400' : 'text-gray-600')}>
        {relativeTime(row.created_at, now)}
      </td>
      <td className={clsx(TD, 'text-[0.8125rem] break-words', ended ? 'text-gray-400' : 'text-gray-600')}>
        {lastUsedText(row, now)}
      </td>
      <td className={clsx(TD, 'text-right text-sm tabular-nums', ended ? 'text-gray-400' : 'text-gray-900')}>
        {row.calls_30d ?? 0}
      </td>
      <td className={clsx(TD, 'text-right')}>
        {ended ? (
          <span className="text-[0.8125rem] text-gray-500">{endedText(row, meId)}</span>
        ) : (
          <Button
            size="sm"
            variant="outline"
            className="!text-red-600 hover:!bg-red-50"
            aria-label={`Revoke ${row.name}`}
            onClick={onRevoke}
            loading={revoking}
          >
            Revoke
          </Button>
        )}
      </td>
    </tr>
  );
}

function WhoUsesCard(): ReactElement {
  const { me } = useSession();
  const queryClient = useQueryClient();
  const [includeEnded, setIncludeEnded] = useState(false);
  const [page, setPage] = useState(1);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const list = useQuery({
    queryKey: allConnectionsQuery(includeEnded, page),
    queryFn: () => listAllConnections(includeEnded, page),
    placeholderData: keepPreviousData
  });
  const rows = list.data?.data ?? [];
  const meta = list.data?.meta;
  const pages = pageCount(MEMBERS_PAGE_SIZE, meta?.total ?? 0);

  const revoke = useMutation({
    mutationFn: (row: IMcpConnection) => stopConnection(row.id),
    onSuccess: (reply, row) => {
      toast.success(reply.message || `Revoked "${row.name}". Clients using it stop working now.`);
      void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
    },
    onError: (failure) => toast.error(failure)
  });

  return (
    <section id="setting-mcp-members" className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex flex-wrap items-start gap-3">
        <HeaderIcon>
          <Users className="h-5 w-5" aria-hidden />
        </HeaderIcon>
        <div className="min-w-0 flex-1 basis-[15rem]">
          <h2 className="text-base font-bold text-gray-900">Who uses AI connectors</h2>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">
            Every member&apos;s connected AI apps and personal keys. Revoking one stops it at once. Each member can
            link a single account per AI app at any one time.
          </p>
        </div>
        <Link
          to="/app/ai-activity?through=mcp"
          className="inline-flex h-8 flex-none items-center rounded-md border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-900 hover:bg-gray-50"
        >
          See what they did
        </Link>
      </header>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-700">
          {meta ? membersSummary(meta.members ?? 0, meta.active ?? 0) : <Skeleton className="h-4 w-48" />}
        </p>
        <Checkbox
          id="mcp-show-ended"
          round
          checked={includeEnded}
          onChange={(on) => {
            setIncludeEnded(on);
            setPage(1);
          }}
        >
          Show ended connections
        </Checkbox>
      </div>

      {list.isPending ? (
        <div className="mt-4 flex flex-col gap-2">
          {Array.from({ length: 3 }, (_, index) => (
            <Skeleton key={index} className="h-12 w-full" />
          ))}
        </div>
      ) : list.isError ? (
        <p role="alert" className="mt-4 text-sm text-gray-600">
          {list.error.message}
        </p>
      ) : rows.length === 0 ? (
        <div className="mt-4">
          <EmptyBox>No one has connected an AI client yet.</EmptyBox>
        </div>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[50rem] table-fixed text-left">
            <colgroup>
              <col className="w-[24%]" />
              <col className="w-[24%]" />
              <col className="w-[11%]" />
              <col />
              <col className="w-[10%]" />
              <col className="w-[9.5rem]" />
            </colgroup>
            <thead className="border-b border-gray-200">
              <tr>
                {COLUMNS.map((heading, index) => (
                  <th key={heading} scope="col" className={clsx(TH, index >= 4 && 'text-right')}>
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <ConnectionRow
                  key={row.id}
                  row={row}
                  meId={me.user.id}
                  now={now}
                  revoking={revoke.isPending && revoke.variables?.id === row.id}
                  onRevoke={() => revoke.mutate(row)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 && (
        <div className="mt-4 flex justify-end">
          <Pager page={page} pages={pages} onPage={setPage} />
        </div>
      )}
    </section>
  );
}

export default function MembersSection(): ReactElement {
  return (
    <div className="flex flex-col gap-4">
      <WhoUsesCard />
      <OAuthClientsCard />
    </div>
  );
}
