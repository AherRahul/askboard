/**
 * AI changes (plan 08, 3.23): what AI clients created, changed or deleted, newest first, each with its undo
 * button ("Delete it", "Put it back", "Restore it"). Undo runs at once and says what it did in a toast; the
 * button then becomes "Undone · just now". "Mine" is the default; "Everyone's" shows only with mcp.manage.
 *
 * Phase 09 owns the page this card sits on (Settings > AI connectors, "Activity and changes"); it is built here
 * because undo belongs to the AI change record, and exported for that page.
 */
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowUpRight, History, Undo2 } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { timeAgo } from '../databases/databases-logic';
import { useSession } from '../session/session';
import { appPath } from './blocks-logic';
import { changesQuery, IChangesPage, listChanges, undoChange } from './insight-ai-api';
import type { IAiChange } from './insight-ai-types';

type Who = 'mine' | 'everyone';

function ChangeRow({ change, who }: { change: IAiChange; who: Who }): ReactElement {
  const queryClient = useQueryClient();
  const [undoneAt, setUndoneAt] = useState<string | null>(change.undone_at);
  const undo = useMutation({
    mutationFn: () => undoChange(change.id),
    onSuccess: (reply) => {
      setUndoneAt(new Date().toISOString());
      toast.success(reply.message);
      void queryClient.invalidateQueries({ queryKey: changesQuery(who) });
    },
    onError: (error) => toast.error(error)
  });
  const now = Date.now();
  const by = who === 'everyone' && change.user ? `${change.through.label} · ${change.user.name}` : change.through.label;
  return (
    <li className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2 py-3">
      <div className="min-w-0 flex-1">
        <p className="text-sm font-bold break-words text-gray-900">{change.summary}</p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-gray-500">
          <span>{by}</span>
          <span aria-hidden>·</span>
          <span>{timeAgo(change.created_at, now)}</span>
          {change.open_url && !undoneAt && (
            <>
              <span aria-hidden>·</span>
              <Link
                to={appPath(change.open_url)}
                className="inline-flex items-center gap-0.5 font-semibold text-blue-600 hover:text-blue-800"
              >
                Open
                <ArrowUpRight className="h-3 w-3" aria-hidden />
              </Link>
            </>
          )}
        </p>
      </div>
      {undoneAt ? (
        <span className="flex-none text-xs text-gray-500">Undone · {timeAgo(undoneAt, now)}</span>
      ) : (
        change.undoable &&
        change.undo_label && (
          <Button size="sm" variant="outline" onClick={() => undo.mutate()} loading={undo.isPending}>
            {!undo.isPending && <Undo2 className="h-3.5 w-3.5" aria-hidden />}
            {change.undo_label}
          </Button>
        )
      )}
    </li>
  );
}

export default function AiChangesCard(): ReactElement {
  const { can } = useSession();
  const canSeeEveryone = can('mcp.manage');
  const [who, setWho] = useState<Who>('mine');
  const changes = useInfiniteQuery({
    queryKey: changesQuery(who),
    queryFn: ({ pageParam }) => listChanges(who, pageParam),
    initialPageParam: 1,
    getNextPageParam: (last: IChangesPage) =>
      last.meta.page * last.meta.page_size < last.meta.total ? last.meta.page + 1 : undefined
  });
  const rows = changes.data?.pages.flatMap((page) => page.data) ?? [];

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex flex-wrap items-start gap-3">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-highlight/45 text-blue-800">
          <History className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold text-gray-900">AI changes</h2>
          <p className="mt-0.5 text-sm text-gray-500">
            What AI clients created, changed or deleted here. Undo reverses a change, using the permissions you have now.
          </p>
        </div>
        {canSeeEveryone && (
          <div
            role="group"
            aria-label="Whose changes"
            className="flex flex-none rounded-lg border border-gray-200 p-0.5"
          >
            {(['mine', 'everyone'] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={who === value}
                onClick={() => setWho(value)}
                className={clsx(
                  'rounded-md px-3 py-1 text-sm font-semibold',
                  who === value ? 'bg-blue-600 text-white' : 'text-gray-600 hover:text-gray-900'
                )}
              >
                {value === 'mine' ? 'Mine' : "Everyone's"}
              </button>
            ))}
          </div>
        )}
      </header>

      <div className="mt-4">
        {changes.isPending ? (
          <div className="grid place-items-center py-8">
            <Spinner className="h-5 w-5 text-blue-600" />
          </div>
        ) : changes.isError ? (
          <p role="alert" className="py-4 text-sm text-gray-600">
            {changes.error.message}
          </p>
        ) : rows.length === 0 ? (
          <p className="py-4 text-sm text-gray-500">No AI changes yet.</p>
        ) : (
          <ul className="divide-y divide-gray-100">
            {rows.map((change) => (
              <ChangeRow key={change.id} change={change} who={who} />
            ))}
          </ul>
        )}
        {changes.hasNextPage && (
          <div className="mt-3 flex justify-center">
            <Button
              size="sm"
              variant="outline"
              onClick={() => void changes.fetchNextPage()}
              loading={changes.isFetchingNextPage}
            >
              Show more
            </Button>
          </div>
        )}
      </div>
    </section>
  );
}
