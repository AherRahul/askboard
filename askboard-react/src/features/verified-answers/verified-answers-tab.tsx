/**
 * The Verified Answers tab of the Query library page (plan 08, 3.20): /app/savedqueries?tab=verified.
 *
 * A heading and a line on what they are, the toolbar (search on questions and SQL, "N of M verified", "+ Add
 * answer"), then one card per answer: the question with its Verified or Not verified pill, what it applies to, the
 * SQL and the note; at the top right Withdraw or Verify and a delete button. Clicking a card opens the edit dialog.
 * Reading needs saved_queries.read (the page's right); changes need saved_queries.manage.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { CircleCheck, Database, Plus, Search, Table2, Trash2 } from 'lucide-react';
import { KeyboardEvent, ReactElement, useCallback, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogClose, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSession } from '../session/session';
import VerifiedAnswerDialog from './verified-answer-dialog';
import { deleteAnswer, setVerified, useVerifiedAnswers, VERIFIED_KEY } from './verified-answers-api';
import { countText, PAGE_SIZE, VerifiedAnswer } from './verified-answers-logic';

function AnswerCard({
  answer,
  canManage,
  busy,
  onOpen,
  onToggle,
  onDelete
}: {
  answer: VerifiedAnswer;
  canManage: boolean;
  busy: boolean;
  onOpen: () => void;
  onToggle: () => void;
  onDelete: () => void;
}): ReactElement {
  const onKey = (event: KeyboardEvent<HTMLElement>): void => {
    if (canManage && event.target === event.currentTarget && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      onOpen();
    }
  };
  const TargetIcon = answer.applies_to.type === 'connection' ? Database : Table2;
  return (
    <article
      aria-label={answer.question}
      tabIndex={canManage ? 0 : undefined}
      onClick={canManage ? onOpen : undefined}
      onKeyDown={onKey}
      className={clsx(
        'rounded-xl border border-gray-200 bg-white p-4 shadow-xs',
        canManage && 'cursor-pointer hover:border-gray-300 focus-visible:border-blue-600 focus-visible:outline-none'
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[0.9375rem] font-bold break-words text-gray-900">{answer.question}</h3>
            {answer.is_verified ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-green-200 bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">
                <CircleCheck className="h-3.5 w-3.5" aria-hidden /> Verified
              </span>
            ) : (
              <span className="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-600">
                Not verified
              </span>
            )}
          </div>
          <p className="mt-1 inline-flex max-w-full items-center gap-1.5 text-sm text-gray-600">
            <TargetIcon className="h-3.5 w-3.5 flex-none text-gray-500" aria-hidden />
            <span className="truncate">{answer.applies_to.name}</span>
          </p>
        </div>
        {canManage && (
          <div className="flex flex-none items-center gap-1" onClick={(event) => event.stopPropagation()}>
            <Button
              variant="outline"
              size="sm"
              onClick={onToggle}
              loading={busy}
              className={clsx(!answer.is_verified && '!border-blue-600 !text-blue-700')}
            >
              {answer.is_verified ? 'Withdraw' : 'Verify'}
            </Button>
            <Tooltip label="Delete" side="top">
              <button
                type="button"
                aria-label={`Delete "${answer.question}"`}
                onClick={onDelete}
                className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </Tooltip>
          </div>
        )}
      </div>
      <pre className="mt-3 max-h-[15rem] overflow-auto rounded-lg bg-gray-50 px-3 py-2.5 font-mono text-xs leading-relaxed whitespace-pre-wrap text-gray-800">
        {answer.sql}
      </pre>
      {answer.note && <p className="mt-3 text-[0.8125rem] break-words text-gray-600">{answer.note}</p>}
    </article>
  );
}

export default function VerifiedAnswersTab(): ReactElement {
  const { can } = useSession();
  const canManage = can('saved_queries.manage');
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const settled = useDebounced(search.trim(), 300);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<VerifiedAnswer | 'new' | null>(null);
  const [deleting, setDeleting] = useState<VerifiedAnswer | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [removing, setRemoving] = useState(false);

  useEffect(() => setPage(1), [settled]);
  const list = useVerifiedAnswers(settled, page);
  const rows = list.data?.data ?? [];
  const meta = list.data?.meta;
  const total = meta?.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  // The last answer of a page was deleted: step back a page.
  useEffect(() => {
    if (list.data && rows.length === 0 && page > 1) setPage(pages);
  }, [list.data, rows.length, page, pages]);

  const refresh = useCallback(() => queryClient.invalidateQueries({ queryKey: VERIFIED_KEY }), [queryClient]);
  const closeDialog = useCallback(() => setEditing(null), []);

  const toggle = async (answer: VerifiedAnswer): Promise<void> => {
    setBusy(answer.id);
    try {
      await setVerified(answer.id, !answer.is_verified);
      await refresh();
      toast.success(answer.is_verified ? 'Answer withdrawn.' : 'Answer verified.');
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(null);
    }
  };

  const remove = async (): Promise<void> => {
    if (!deleting) return;
    setRemoving(true);
    try {
      await deleteAnswer(deleting.id);
      await refresh();
      toast.success('Answer deleted.');
      setDeleting(null);
    } catch (error) {
      toast.error(error);
    } finally {
      setRemoving(false);
    }
  };

  return (
    <div className={`mt-6 ${LIST_FILL}`}>
      <h2 className="text-[1.375rem] font-bold text-gray-900">Verified answers</h2>
      <p className="mt-1 max-w-[46rem] text-sm text-gray-600">
        Everyday questions, each with the SQL that gives the right answer. Ask AI uses these rather than guessing.
      </p>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <div className="relative w-full sm:w-[24rem]">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search questions or SQL..."
            aria-label="Search questions or SQL"
            className="h-10 w-full rounded-lg !pl-9 text-sm"
          />
        </div>
        {meta && <p className="text-sm text-gray-600">{countText(meta.verified, total)}</p>}
        {canManage && (
          <Button className="ml-auto" onClick={() => setEditing('new')}>
            <Plus className="h-4 w-4" aria-hidden /> Add answer
          </Button>
        )}
      </div>

      <div className="mt-4 flex flex-col gap-3">
        {list.isPending ? (
          [0, 1].map((index) => <Skeleton key={index} className="h-36 w-full rounded-xl" />)
        ) : list.isError ? (
          <p className="rounded-xl border border-gray-200 bg-white px-6 py-10 text-center text-sm text-red-600">
            {list.error.message}{' '}
            <button
              type="button"
              onClick={() => void list.refetch()}
              className="font-semibold text-blue-600 hover:underline"
            >
              Try again
            </button>
          </p>
        ) : rows.length === 0 ? (
          settled ? (
            <p className="rounded-xl border border-gray-200 bg-white px-6 py-10 text-center text-sm text-gray-500">
              No answers match your search.
            </p>
          ) : (
            <div className="rounded-xl border border-dashed border-gray-300 bg-white px-6 py-12 text-center">
              <p className="text-sm font-semibold text-gray-900">No verified answers yet.</p>
              <p className="mt-1 text-sm text-gray-600">
                Add the questions your team asks most, with the SQL that answers them.
              </p>
              {canManage && (
                <Button className="mt-4" onClick={() => setEditing('new')}>
                  <Plus className="h-4 w-4" aria-hidden /> Add answer
                </Button>
              )}
            </div>
          )
        ) : (
          rows.map((answer) => (
            <AnswerCard
              key={answer.id}
              answer={answer}
              canManage={canManage}
              busy={busy === answer.id}
              onOpen={() => setEditing(answer)}
              onToggle={() => void toggle(answer)}
              onDelete={() => setDeleting(answer)}
            />
          ))
        )}
      </div>

      {pages > 1 && (
        <ListFooter className="flex justify-end">
          <Pager page={page} pages={pages} onPage={setPage} />
        </ListFooter>
      )}

      <VerifiedAnswerDialog answer={editing} onClose={closeDialog} onSaved={refresh} />

      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent
          title="Delete this verified answer?"
          description="Ask AI stops using it."
          width="max-w-[27.5rem]"
        >
          <div className="flex justify-end gap-3 px-6 pt-6 pb-6">
            <DialogClose asChild>
              <Button variant="soft">Cancel</Button>
            </DialogClose>
            <Button variant="danger" onClick={() => void remove()} loading={removing}>
              Delete
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
