/**
 * Query library: saved queries and Verified Answers (plan 02, 3.15): /app/savedqueries.
 *
 * Header, two tabs (Verified Answers, plan 08 3.20, is features/verified-answers), a filter card (search on
 * name and SQL, sort, All / Mine), the table and a footer with the pager. Rows open in the SQL editor; Edit and
 * Delete need saved_queries.manage.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowUpDown, Bookmark, Pencil, Play, Search, SquareCheck, Trash2 } from 'lucide-react';
import { lazy, ReactElement, Suspense, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSession } from '../session/session';
import VerifiedAnswersTab from '../verified-answers/verified-answers-tab';
import {
  deleteSavedQuery,
  getSavedQuery,
  patchSavedQuery,
  SAVED_KEY,
  SavedQuery,
  SavedQueryItem,
  useSavedQueries
} from './saved-queries-api';
import { isSort, PAGE_SIZE, showingText, SORT_OPTIONS, SortValue, tabFrom } from './saved-queries-logic';

const SqlEditor = lazy(() => import('../sqllab/sql-editor'));

export default function SavedQueriesPage(): ReactElement {
  const [params, setParams] = useSearchParams();
  const tab = tabFrom(params.get('tab'));

  const chooseTab = (next: 'saved' | 'verified'): void =>
    setParams((current) => {
      const copy = new URLSearchParams(current);
      if (next === 'verified') copy.set('tab', 'verified');
      else copy.delete('tab');
      return copy;
    });

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Query library</h1>
      <p className="mt-2 text-[0.9375rem] text-gray-600">
        SQL you want to reuse, and the trusted answers Ask AI relies on.
      </p>

      <div
        role="tablist"
        aria-label="Saved queries and verified answers"
        className="mt-6 flex gap-6 border-b border-gray-200"
      >
        {(
          [
            { id: 'saved', label: 'Saved queries', icon: Bookmark },
            { id: 'verified', label: 'Verified Answers', icon: SquareCheck }
          ] as const
        ).map((item) => {
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => chooseTab(item.id)}
              className={clsx(
                'relative -mb-px flex items-center gap-2 border-b-2 px-1 pb-3 text-sm font-semibold',
                active ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-600 hover:text-gray-900'
              )}
            >
              <item.icon className="h-4 w-4" aria-hidden /> {item.label}
            </button>
          );
        })}
      </div>

      {tab === 'saved' ? <SavedQueriesTab /> : <VerifiedAnswersTab />}
    </div>
  );
}

function SavedQueriesTab(): ReactElement {
  const { can } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<SortValue>('-updated_at');
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const settled = useDebounced(search.trim(), 300);
  const [editing, setEditing] = useState<SavedQueryItem | null>(null);
  const [deleting, setDeleting] = useState<SavedQueryItem | null>(null);

  // A new search, sort or filter starts from page 1.
  useEffect(() => setPage(1), [settled, sort, mine]);

  const list = useSavedQueries({ page, search: settled, sort, mine });
  const rows = list.data?.data ?? [];
  const total = list.data?.meta.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  // The last row of a page was deleted: step back a page.
  useEffect(() => {
    if (list.data && rows.length === 0 && page > 1) setPage(pages);
  }, [list.data, rows.length, page, pages]);

  const canManage = can('saved_queries.manage');
  const canOpen = can('sqllab.execute');
  const open = (item: SavedQueryItem): void => {
    if (canOpen) navigate(`/app/sqllab?saved=${item.id}`);
  };
  const refresh = useCallback(() => queryClient.invalidateQueries({ queryKey: SAVED_KEY }), [queryClient]);
  const closeEdit = useCallback(() => setEditing(null), []);
  const closeDelete = useCallback(() => setDeleting(null), []);
  const filtering = settled !== '' || mine;

  return (
    <>
      <div className="mt-6 flex flex-col gap-3 rounded-xl border border-gray-200 bg-white p-4 shadow-xs sm:flex-row sm:items-center">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search name or SQL..."
            aria-label="Search name or SQL"
            className="h-10 w-full rounded-lg !border-gray-200 !bg-gray-50 !pl-10 text-sm"
          />
        </div>
        <div className="relative sm:w-[13.5rem]">
          <ArrowUpDown className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-gray-700" />
          <Select
            value={sort}
            options={SORT_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
            onChange={(value) => isSort(value) && setSort(value)}
            aria-label="Sort"
            className="!h-10 rounded-lg !pl-9 !text-sm"
          />
        </div>
        <div
          role="group"
          aria-label="Whose queries"
          className="flex items-center gap-1.5 sm:border-l sm:border-gray-200 sm:pl-3"
        >
          {[
            { label: 'All', value: false },
            { label: 'Mine', value: true }
          ].map((chip) => (
            <button
              key={chip.label}
              type="button"
              aria-pressed={mine === chip.value}
              onClick={() => setMine(chip.value)}
              className={clsx(
                'h-8 rounded-full px-3.5 text-sm font-semibold',
                mine === chip.value ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
              )}
            >
              {chip.label}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-6 overflow-hidden rounded-xl border border-gray-200 bg-white shadow-xs">
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[55rem] table-fixed text-left">
            <thead className="border-b border-gray-200 bg-gray-50 text-xs font-semibold tracking-wide text-gray-700 uppercase">
              <tr>
                <th scope="col" className="w-[22%] px-5 py-3">
                  Name
                </th>
                <th scope="col" className="w-[15%] px-5 py-3">
                  Saved by
                </th>
                <th scope="col" className="w-[17%] px-5 py-3">
                  Source / Schema
                </th>
                <th scope="col" className="px-5 py-3">
                  SQL
                </th>
                <th scope="col" className="w-[8.75rem] px-5 py-3 text-right">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {list.isPending ? (
                [0, 1, 2].map((index) => (
                  <tr key={index}>
                    <td colSpan={5} className="px-5 py-4">
                      <Skeleton className="h-5 w-full" />
                    </td>
                  </tr>
                ))
              ) : list.isError ? (
                <tr>
                  <td colSpan={5} className="px-5 py-10 text-center text-sm text-red-600">
                    {list.error.message}{' '}
                    <button
                      type="button"
                      onClick={() => void list.refetch()}
                      className="font-semibold text-blue-600 hover:underline"
                    >
                      Try again
                    </button>
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-12 text-center text-sm text-gray-500">
                    {filtering ? (
                      'No saved queries match your search.'
                    ) : (
                      <>
                        No saved queries yet. Save a query in the SQL editor to keep it here.{' '}
                        {canOpen && (
                          <Link to="/app/sqllab" className="font-semibold text-blue-600 hover:underline">
                            Open SQL editor
                          </Link>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              ) : (
                rows.map((item) => (
                  <tr key={item.id} className="align-middle hover:bg-gray-50/60">
                    <td className="px-5 py-3.5">
                      <button
                        type="button"
                        onClick={() => open(item)}
                        disabled={!canOpen}
                        className="max-w-full truncate text-left text-sm font-medium text-gray-900 enabled:hover:text-blue-600 enabled:hover:underline"
                      >
                        {item.name}
                      </button>
                    </td>
                    <td className="truncate px-5 py-3.5 text-sm text-gray-900">{item.created_by_name}</td>
                    <td className="px-5 py-3.5">
                      <p className="truncate text-sm text-gray-900">{item.connection_name}</p>
                      {item.schema_name && <p className="truncate text-xs text-gray-500">{item.schema_name}</p>}
                    </td>
                    <td className="truncate px-5 py-3.5 text-xs text-gray-700" title={item.sql_preview}>
                      {item.sql_preview.replace(/\s+/g, ' ')}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1">
                        {canOpen && (
                          <RowAction label="Open in SQL editor" onClick={() => open(item)}>
                            <Play className="h-4 w-4" />
                          </RowAction>
                        )}
                        {canManage && (
                          <>
                            <RowAction label="Edit" onClick={() => setEditing(item)}>
                              <Pencil className="h-4 w-4" />
                            </RowAction>
                            <RowAction label="Delete" onClick={() => setDeleting(item)}>
                              <Trash2 className="h-4 w-4" />
                            </RowAction>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {total > 0 && (
        <ListFooter className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-200 bg-white px-6 py-4 shadow-xs">
          <p className="text-sm text-gray-600">{showingText(page, total)}</p>
          <Pager page={page} pages={pages} onPage={setPage} />
        </ListFooter>
      )}

      <EditDialog item={editing} onClose={closeEdit} onSaved={refresh} />
      <DeleteDialog item={deleting} onClose={closeDelete} onDeleted={refresh} />
    </>
  );
}

function RowAction({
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
        className="grid h-8 w-8 place-items-center rounded-md text-gray-700 hover:bg-gray-100 hover:text-gray-900"
      >
        {children}
      </button>
    </Tooltip>
  );
}

// ── Edit (name and SQL) ─────────────────────────────────────────────────────────────────────────

function EditDialog({
  item,
  onClose,
  onSaved
}: {
  item: SavedQueryItem | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}): ReactElement {
  const [full, setFull] = useState<SavedQuery | null>(null);
  const [name, setName] = useState('');
  const [sql, setSql] = useState('');
  const [errors, setErrors] = useState<{ name?: string; sql?: string }>({});
  const [saving, setSaving] = useState(false);

  // The list holds only the start of the SQL; fetch the whole query to edit it.
  useEffect(() => {
    setFull(null);
    setErrors({});
    if (!item) return;
    let live = true;
    getSavedQuery(item.id)
      .then((query) => {
        if (!live) return;
        setFull(query);
        setName(query.name);
        setSql(query.sql_text);
      })
      .catch((error: unknown) => {
        toast.error(error);
        onClose();
      });
    return () => {
      live = false;
    };
  }, [item, onClose]);

  const save = async (): Promise<void> => {
    if (!full) return;
    setSaving(true);
    try {
      await patchSavedQuery(full.id, { name: name.trim(), sql_text: sql });
      await onSaved();
      toast.success('Query saved');
      onClose();
    } catch (error) {
      if (error instanceof ApiError && (error.code === 'name_taken' || Object.keys(error.fields).length > 0)) {
        setErrors({
          name: error.fields.name ?? (error.code === 'name_taken' ? error.message : undefined),
          sql: error.fields.sql_text
        });
      } else {
        toast.error(error);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={item !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Edit saved query" description="Rename it or edit the SQL." width="max-w-[40rem]">
        {!full ? (
          <div className="grid h-48 place-items-center">
            <Spinner className="h-5 w-5 text-blue-600" />
          </div>
        ) : (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void save();
            }}
            className="flex min-h-0 flex-col"
          >
            <div className="flex flex-col gap-4 overflow-y-auto px-6 pt-5">
              <TextField
                label="Name"
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setErrors((current) => ({ ...current, name: undefined }));
                }}
                maxLength={255}
                error={errors.name}
              />
              <div>
                <FieldLabel>SQL</FieldLabel>
                <div className="h-[14.375rem] overflow-hidden rounded-md border border-gray-300">
                  <Suspense
                    fallback={
                      <div className="grid h-full place-items-center">
                        <Spinner className="h-5 w-5 text-blue-600" />
                      </div>
                    }
                  >
                    <SqlEditor
                      path={`saved/${full.id}.sql`}
                      value={sql}
                      onChange={(value) => {
                        setSql(value);
                        setErrors((current) => ({ ...current, sql: undefined }));
                      }}
                      onSave={() => void save()}
                      ariaLabel="SQL of the saved query"
                      compact
                    />
                  </Suspense>
                </div>
                <FieldError>{errors.sql}</FieldError>
              </div>
            </div>
            <div className="flex justify-end gap-3 px-6 pt-6 pb-6">
              <DialogClose asChild>
                <Button variant="soft">Cancel</Button>
              </DialogClose>
              <Button type="submit" disabled={!name.trim() || !sql.trim()} loading={saving}>
                Save
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ── Delete ──────────────────────────────────────────────────────────────────────────────────────

function DeleteDialog({
  item,
  onClose,
  onDeleted
}: {
  item: SavedQueryItem | null;
  onClose: () => void;
  onDeleted: () => Promise<void>;
}): ReactElement {
  const [busy, setBusy] = useState(false);
  const confirm = async (): Promise<void> => {
    if (!item) return;
    setBusy(true);
    try {
      await deleteSavedQuery(item.id);
      await onDeleted();
      toast.success('Saved query deleted');
      onClose();
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={item !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={`Delete "${item?.name ?? ''}"?`}
        description="It's removed for everyone. This can't be undone."
        width="max-w-[27.5rem]"
      >
        <div className="flex justify-end gap-3 px-6 pt-6 pb-6">
          <DialogClose asChild>
            <Button variant="soft">Cancel</Button>
          </DialogClose>
          <Button variant="danger" onClick={() => void confirm()} loading={busy}>
            Delete
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
