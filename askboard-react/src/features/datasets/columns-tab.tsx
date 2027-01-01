/**
 * The Columns tab (plan 03, 3.17, 3.18, 3.23): column documentation that saves itself, calculated
 * columns, and Sync from source.
 *
 * - A card per column, A to Z. Display name and description save 800 ms after the last key
 *   ("Saving...", then "Saved" for 2 s; a failure retries once). Leaving the tab sends what is waiting.
 * - Calculated columns carry their formula, with edit and delete.
 * - A number column of the data can carry a currency (column-currency.tsx), shown as a badge in its header.
 * - Sync from source applies new, removed and retyped columns, or shows what it would break first.
 */
import { useQueryClient, UseQueryResult } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, Coins, Pencil, Plus, RefreshCw, Search, ShieldCheck, Trash2 } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, TextField } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import BreakingDialog from './breaking-dialog';
import ColumnCurrency from './column-currency';
import { canCarryCurrency, currencyBadge } from './column-currency-logic';
import {
  createColumn,
  Dataset,
  DatasetColumn,
  DATASETS_KEY,
  datasetKeys,
  deleteColumn,
  patchColumn,
  syncColumns
} from './datasets-api';
import {
  columnNameFrom,
  documentedText,
  filterColumns,
  IReport,
  isDocumented,
  readReport,
  syncText
} from './datasets-logic';
import { Card } from './source-tab';

const AUTOSAVE_MS = 800;

// ── One column ──────────────────────────────────────────────────────────────────────────────────

type SaveState = 'idle' | 'saving' | 'saved' | 'retrying' | 'failed';

interface IColumnCardProps {
  dataset: Dataset;
  column: DatasetColumn;
  /** Every column of the dataset: a currency can come from another column. */
  columns: DatasetColumn[];
  canManage: boolean;
  onEdit: (column: DatasetColumn) => void;
  onDelete: (column: DatasetColumn) => void;
}

function ColumnCard({ dataset, column, columns, canManage, onEdit, onDelete }: IColumnCardProps): ReactElement {
  const queryClient = useQueryClient();
  const [label, setLabel] = useState(column.label ?? '');
  const [description, setDescription] = useState(column.description ?? '');
  const [state, setState] = useState<SaveState>('idle');
  // What the server has, and what waits to be sent.
  const stored = useRef({ label: column.label ?? '', description: column.description ?? '' });
  const pending = useRef<{ label?: string | null; description?: string | null } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const live = useRef(true);

  const send = async (attempt = 1): Promise<void> => {
    const body = pending.current;
    if (!body) return;
    pending.current = null;
    if (live.current) setState(attempt === 1 ? 'saving' : 'retrying');
    try {
      const next = await patchColumn(dataset.id, column.id, body);
      stored.current = { label: next.label ?? '', description: next.description ?? '' };
      queryClient.setQueryData<DatasetColumn[]>(datasetKeys.columns(dataset.id), (list) =>
        list?.map((item) => (item.id === next.id ? next : item))
      );
      if (!live.current) return;
      setState('saved');
      window.setTimeout(() => live.current && setState((current) => (current === 'saved' ? 'idle' : current)), 2000);
    } catch {
      pending.current = { ...body, ...(pending.current ?? {}) };
      if (attempt === 1) {
        if (live.current) setState('retrying');
        window.setTimeout(() => void send(2), 1500);
      } else if (live.current) {
        setState('failed');
      }
    }
  };

  const queue = (patch: { label?: string | null; description?: string | null }): void => {
    pending.current = { ...(pending.current ?? {}), ...patch };
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void send(), AUTOSAVE_MS);
  };

  // Leaving the tab (or the page) sends a change that is still waiting.
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
      window.clearTimeout(timer.current);
      void send();
    };
    // `send` reads refs only; it is the same for the card's whole life.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const protectedBy = column.protected_by;
  const undocumented = !isDocumented({ description });
  const currency = currencyBadge(column);

  return (
    <article className="rounded-xl border border-gray-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-md bg-gray-100 px-2 py-0.5 font-mono text-[0.8125rem] font-bold text-gray-900">
          {column.column_name}
        </span>
        <span className="rounded-full border border-gray-300 px-2 py-px text-[0.6875rem] font-medium text-gray-600">
          {column.data_type}
        </span>
        {currency && (
          <span
            title={
              column.currency_code
                ? `Amounts in ${column.currency_code}`
                : "Each row's currency comes from another column"
            }
            className="inline-flex max-w-[16rem] items-center gap-1 rounded-full bg-gray-100 px-2 py-px text-[0.6875rem] font-semibold text-gray-700"
          >
            <Coins className="h-3 w-3 flex-none" aria-hidden />
            <span className="truncate">{currency}</span>
          </span>
        )}
        {undocumented && (
          <span className="text-[0.6875rem] font-bold tracking-[0.08em] text-gray-400 uppercase">Undocumented</span>
        )}
        {protectedBy.length > 0 && (
          <Tooltip label={protectedBy.map((rule) => String(rule.name ?? rule.id)).join(', ')} side="top">
            <span className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2 py-px text-[0.6875rem] font-semibold text-gray-700">
              <ShieldCheck className="h-3 w-3" aria-hidden />
              Protected by {protectedBy.length} rule{protectedBy.length === 1 ? '' : 's'}
            </span>
          </Tooltip>
        )}
        {column.is_calculated && (
          <>
            <span className="rounded-full bg-blue-50 px-2 py-px text-[0.6875rem] font-bold tracking-[0.06em] text-blue-700 uppercase">
              Calculated
            </span>
            <code className="max-w-[24rem] truncate font-mono text-xs text-gray-500" title={column.expression ?? ''}>
              {column.expression}
            </code>
            {canManage && (
              <span className="flex items-center">
                <Tooltip label="Edit formula" side="top">
                  <button
                    type="button"
                    aria-label={`Edit ${column.column_name}`}
                    onClick={() => onEdit(column)}
                    className="grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                </Tooltip>
                <Tooltip label="Delete column" side="top">
                  <button
                    type="button"
                    aria-label={`Delete ${column.column_name}`}
                    onClick={() => onDelete(column)}
                    className="grid h-7 w-7 place-items-center rounded-md text-red-600 hover:bg-red-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </Tooltip>
              </span>
            )}
          </>
        )}
        <span className="ml-auto text-xs" aria-live="polite">
          {state === 'saving' && <span className="text-gray-500">Saving…</span>}
          {state === 'saved' && (
            <span className="inline-flex items-center gap-1 text-green-700">
              <Check className="h-3.5 w-3.5" aria-hidden /> Saved
            </span>
          )}
          {state === 'retrying' && <span className="text-red-600">Couldn&apos;t save. Retrying…</span>}
          {state === 'failed' && <span className="text-red-600">Couldn&apos;t save.</span>}
        </span>
      </div>
      {column.formula_error && <p className="mt-2 text-xs text-red-600">{column.formula_error}</p>}

      {canManage ? (
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            aria-label={`Display name of ${column.column_name}`}
            value={label}
            onChange={(event) => {
              setLabel(event.target.value);
              queue({ label: event.target.value.trim() || null });
            }}
            placeholder="Display name"
            maxLength={255}
            className="h-10 w-full flex-none text-sm sm:w-[13.75rem]"
          />
          <textarea
            aria-label={`Description of ${column.column_name}`}
            rows={2}
            value={description}
            onChange={(event) => {
              setDescription(event.target.value);
              queue({ description: event.target.value.trim() || null });
            }}
            placeholder="What does this column mean? Units, grain, and anything ambiguous about it."
            maxLength={5000}
            className="min-w-0 flex-1 resize-y text-sm"
          />
        </div>
      ) : (
        <div className="mt-3 grid gap-1 text-sm sm:grid-cols-[13.75rem_1fr] sm:gap-3">
          <p className={label ? 'text-gray-900' : 'text-gray-400'}>{label || 'No display name'}</p>
          <p className={description ? 'whitespace-pre-wrap text-gray-700' : 'text-gray-400'}>
            {description || 'No description'}
          </p>
        </div>
      )}
      {canManage && canCarryCurrency(column) && <ColumnCurrency dataset={dataset} column={column} columns={columns} />}
    </article>
  );
}

// ── New / edit calculated column (3.18) ─────────────────────────────────────────────────────────

const EXAMPLES = [
  '[revenue] - [discount]',
  'DIVIDE([margin], [revenue])',
  "IF([units] >= 50, 'Large order', 'Small order')",
  'LOWER([country])'
];

function CalculatedColumnDialog({
  dataset,
  columns,
  editing,
  open,
  onClose
}: {
  dataset: Dataset;
  columns: DatasetColumn[];
  editing: DatasetColumn | null;
  open: boolean;
  onClose: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const formulaRef = useRef<HTMLTextAreaElement>(null);
  const [name, setName] = useState('');
  const [formula, setFormula] = useState('');
  const [description, setDescription] = useState('');
  const [errors, setErrors] = useState<{ name?: string; formula?: string }>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(editing ? (editing.label ?? editing.column_name) : '');
    setFormula(editing?.expression ?? '');
    setDescription(editing?.description ?? '');
    setErrors({});
  }, [open, editing]);

  const others = columns.filter((column) => column.id !== editing?.id);

  const insert = (text: string): void => {
    const area = formulaRef.current;
    const start = area?.selectionStart ?? formula.length;
    const end = area?.selectionEnd ?? formula.length;
    const next = formula.slice(0, start) + text + formula.slice(end);
    setFormula(next);
    setErrors((current) => ({ ...current, formula: undefined }));
    window.requestAnimationFrame(() => {
      area?.focus();
      area?.setSelectionRange(start + text.length, start + text.length);
    });
  };

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!name.trim() || !formula.trim() || saving) return;
    const columnName = columnNameFrom(name);
    if (!editing && others.some((column) => column.column_name === columnName)) {
      setErrors({ name: `A column called ${columnName} already exists.` });
      return;
    }
    setSaving(true);
    try {
      if (editing) {
        await patchColumn(dataset.id, editing.id, {
          label: name.trim(),
          expression: formula.trim(),
          description: description.trim() || null
        });
      } else {
        await createColumn(dataset.id, {
          label: name.trim(),
          expression: formula.trim(),
          description: description.trim() || null
        });
      }
      toast.success(editing ? 'Column saved' : 'Column added');
      void queryClient.invalidateQueries({ queryKey: datasetKeys.one(dataset.id) });
      void queryClient.invalidateQueries({ queryKey: DATASETS_KEY, predicate: (query) => query.queryKey[1] !== 'one' });
      onClose();
    } catch (failure) {
      if (failure instanceof ApiError) {
        const fields = failure.fields;
        const nameError = fields.label ?? fields.column_name ?? fields.name;
        const formulaError = fields.expression;
        if (nameError || formulaError) {
          setErrors({ name: nameError, formula: formulaError });
          return;
        }
        if (failure.status === 400 || failure.code === 'breaking_change') {
          setErrors({ formula: failure.message });
          return;
        }
      }
      toast.error(failure);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !next && !saving && onClose()}>
      <DialogContent
        title={editing ? 'Edit calculated column' : 'New calculated column'}
        description="Define a new column from this dataset's columns once, and every chart on the dataset can use it. Write column names in [brackets], Power BI style."
        width="max-w-[42rem]"
      >
        <form onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-col">
          <div className="min-h-0 space-y-4 overflow-y-auto px-6 pt-5">
            <TextField
              label="Name"
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                setErrors((current) => ({ ...current, name: undefined }));
              }}
              placeholder="Gross margin"
              maxLength={255}
              autoFocus
              error={errors.name}
            />
            <div>
              <label htmlFor="calc-formula" className="mb-1.5 block text-sm font-semibold text-gray-900">
                Formula
              </label>
              <textarea
                ref={formulaRef}
                id="calc-formula"
                rows={3}
                value={formula}
                onChange={(event) => {
                  setFormula(event.target.value);
                  setErrors((current) => ({ ...current, formula: undefined }));
                }}
                placeholder="[revenue] - [discount]"
                aria-invalid={Boolean(errors.formula) || undefined}
                className={clsx('w-full resize-y font-mono text-sm', errors.formula && '!border-red-500')}
              />
              {errors.formula && <FieldError>{errors.formula}</FieldError>}
            </div>
            <div>
              <p className="text-sm font-semibold text-gray-900">Insert a column</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {others.map((column) => (
                  <button
                    key={column.id}
                    type="button"
                    onClick={() => insert(`[${column.column_name}]`)}
                    className="h-7 rounded-md border border-gray-300 bg-white px-2 font-mono text-xs text-gray-800 hover:border-blue-600 hover:text-blue-700"
                  >
                    {column.column_name}
                  </button>
                ))}
              </div>
            </div>
            <div className="rounded-lg bg-slate-100 px-4 py-3 text-[0.8125rem] text-gray-700">
              <p className="font-semibold text-gray-900">You can use</p>
              <p className="mt-1">
                Arithmetic (+ − * / and brackets), comparisons (= &lt;&gt; &lt; &gt;), AND, OR and NOT, IF(test, then,
                else), CASE WHEN, DIVIDE(a, b), ROUND, ABS, COALESCE, UPPER, LOWER, plus any function your database
                supports.
              </p>
              <div className="mt-2 grid gap-1 sm:grid-cols-2">
                {EXAMPLES.map((example) => (
                  <button
                    key={example}
                    type="button"
                    onClick={() => {
                      setFormula(example);
                      setErrors((current) => ({ ...current, formula: undefined }));
                    }}
                    className="truncate rounded px-1 text-left font-mono text-xs text-gray-600 hover:bg-white hover:text-gray-900"
                  >
                    {example}
                  </button>
                ))}
              </div>
            </div>
            <TextField
              label="Description (optional)"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="What it means, so Ask AI and your team read it right"
              maxLength={5000}
            />
          </div>
          <div className="flex flex-none justify-end gap-3 px-6 pt-6 pb-6">
            <DialogClose asChild>
              <Button variant="outline" disabled={saving}>
                Cancel
              </Button>
            </DialogClose>
            <Button type="submit" disabled={!name.trim() || !formula.trim()} loading={saving}>
              {editing ? 'Save column' : 'Add column'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ── The tab ─────────────────────────────────────────────────────────────────────────────────────

export default function ColumnsTab({
  dataset,
  query,
  canManage
}: {
  dataset: Dataset;
  query: UseQueryResult<DatasetColumn[]>;
  canManage: boolean;
}): ReactElement {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [undocumentedOnly, setUndocumentedOnly] = useState(false);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<DatasetColumn | null>(null);
  const [deleting, setDeleting] = useState<DatasetColumn | null>(null);
  const [busy, setBusy] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [breaking, setBreaking] = useState<{ report: IReport; action: 'sync' | 'delete' } | null>(null);

  const columns = query.data ?? [];
  const shown = filterColumns(columns, search, undocumentedOnly);

  const reload = (): void => {
    void queryClient.invalidateQueries({ queryKey: datasetKeys.one(dataset.id) });
    void queryClient.invalidateQueries({ queryKey: DATASETS_KEY, predicate: (item) => item.queryKey[1] !== 'one' });
  };

  const sync = (confirm: boolean): void => {
    setSyncing(true);
    syncColumns(dataset.id, confirm)
      .then((reply) => {
        const report = readReport(reply);
        if (reply.breaking && !reply.applied) {
          setBreaking({ report, action: 'sync' });
          return;
        }
        setBreaking(null);
        toast.success(syncText(report));
        reload();
      })
      .catch((error: unknown) => toast.error(error))
      .finally(() => setSyncing(false));
  };

  const remove = (column: DatasetColumn, confirm: boolean): void => {
    setBusy(true);
    deleteColumn(dataset.id, column.id, confirm)
      .then(() => {
        setDeleting(null);
        setBreaking(null);
        toast.success('Column deleted');
        reload();
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.code === 'breaking_change') {
          setBreaking({ report: readReport(error.details), action: 'delete' });
        } else {
          toast.error(error);
        }
      })
      .finally(() => setBusy(false));
  };

  return (
    <div className="space-y-3">
      <Card
        title="Column documentation"
        subtitle={query.data ? documentedText(columns) : ' '}
        aside={
          canManage && (
            <>
              <Button
                size="sm"
                onClick={() => {
                  setEditing(null);
                  setDialogOpen(true);
                }}
              >
                <Plus className="h-4 w-4" aria-hidden />
                New calculated column
              </Button>
              <Button variant="outline" size="sm" onClick={() => sync(false)} loading={syncing}>
                {!syncing && <RefreshCw className="h-4 w-4" aria-hidden />}
                {syncing ? 'Syncing…' : 'Sync from source'}
              </Button>
            </>
          )
        }
      >
        <div className="flex flex-col gap-2 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Find a column"
              placeholder="Find a column…"
              // Column names (net_amount, order_id) are not words: no red spellcheck underline.
              spellCheck={false}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-10 w-full !pl-10 text-sm"
            />
          </div>
          <Button
            variant="outline"
            aria-pressed={undocumentedOnly}
            onClick={() => setUndocumentedOnly((value) => !value)}
            className={clsx(undocumentedOnly && '!border-blue-600 !bg-blue-50 !text-blue-800')}
          >
            Undocumented only
          </Button>
        </div>
      </Card>

      {query.isPending ? (
        Array.from({ length: 3 }, (_, index) => <Skeleton key={index} className="h-28 w-full rounded-xl" />)
      ) : query.isError ? (
        <p className="rounded-xl border border-red-200 bg-white px-4 py-3 text-sm text-red-600">
          {query.error.message}
        </p>
      ) : shown.length === 0 ? (
        <p className="rounded-xl border border-gray-200 bg-white px-4 py-8 text-center text-sm text-gray-500">
          {columns.length === 0 ? 'This dataset has no columns yet.' : 'No column matches.'}
        </p>
      ) : (
        shown.map((column) => (
          <ColumnCard
            key={column.id}
            dataset={dataset}
            column={column}
            columns={columns}
            canManage={canManage}
            onEdit={(item) => {
              setEditing(item);
              setDialogOpen(true);
            }}
            onDelete={setDeleting}
          />
        ))
      )}

      <CalculatedColumnDialog
        dataset={dataset}
        columns={columns}
        editing={editing}
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
      />

      <Dialog
        open={deleting !== null && breaking === null}
        onOpenChange={(open) => !open && !busy && setDeleting(null)}
      >
        <DialogContent
          title={`Delete ${deleting?.column_name ?? ''}?`}
          description="Charts that use this column will show an error."
          width="max-w-[25rem]"
        >
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <DialogClose asChild>
              <Button variant="soft" disabled={busy}>
                Cancel
              </Button>
            </DialogClose>
            <Button variant="danger" loading={busy} onClick={() => deleting && remove(deleting, false)}>
              Delete
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <BreakingDialog
        report={breaking?.report ?? null}
        action={breaking?.action === 'sync' ? 'sync' : 'save'}
        busy={syncing || busy}
        onCancel={() => {
          setBreaking(null);
          setDeleting(null);
        }}
        onConfirm={() => {
          if (breaking?.action === 'sync') sync(true);
          else if (deleting) remove(deleting, true);
        }}
      />
    </div>
  );
}
