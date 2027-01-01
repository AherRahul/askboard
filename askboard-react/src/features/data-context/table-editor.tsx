/**
 * The Data glossary table editor (plan 08, 3.19): the right-hand panel for one table.
 *
 * Top card: the breadcrumb (database / schema), the table name with its "Columns not read yet" or "N columns read"
 * pill, "Read Columns" (or "Re-sync Columns") and the save button ("Saved ⌘S", "Save Changes ⌘S", "Saving...";
 * Ctrl+S and ⌘S both save). Then the table's business purpose with the quick templates and, once columns are
 * read, how many are documented. Below: before a read, the "What's in this table?" panel; after it, the
 * "Column descriptions" with each column's type, label, business meaning and sample values.
 *
 * The draft lives here; the page hears whether it changed (`onDirty`) to guard switching tables and leaving.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, CircleCheck, Database, FileText, Lightbulb, Plus, RefreshCw, ScanSearch, Search } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { contextKeys, saveTable, syncTable, useContextTable } from './data-context-api';
import {
  appendTemplate,
  ContextColumn,
  DESCRIPTION_MAX,
  documentedCount,
  draftFrom,
  filterColumns,
  IDraft,
  isDirty,
  LABEL_MAX,
  MEANING_MAX,
  mergeDraft,
  percentOf,
  sampleView,
  saveBody,
  TEMPLATES,
  typeTone
} from './data-context-logic';

const TYPE_TONES = {
  blue: 'border-blue-200 bg-blue-50 text-blue-700',
  orange: 'border-orange-200 bg-orange-50 text-orange-700',
  gray: 'border-gray-200 bg-gray-100 text-gray-700'
};

interface ITableEditorProps {
  connectionId: number;
  connectionName: string;
  schema: string | null;
  schemaLabel: string;
  table: string;
  canManage: boolean;
  onDirty: (dirty: boolean) => void;
}

const EMPTY: IDraft = { description: '', columns: {} };

export default function TableEditor({
  connectionId,
  connectionName,
  schema,
  schemaLabel,
  table,
  canManage,
  onDirty
}: ITableEditorProps): ReactElement {
  const queryClient = useQueryClient();
  const detail = useContextTable(connectionId, schema, table);
  const [saved, setSaved] = useState<IDraft>(EMPTY);
  const [draft, setDraft] = useState<IDraft>(EMPTY);
  const [saving, setSaving] = useState(false);
  const [reading, setReading] = useState(false);
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [columnFilter, setColumnFilter] = useState('');
  const description = useRef<HTMLTextAreaElement>(null);
  // The latest draft and saved text, for merging when the table arrives again (after a read or a save).
  const latest = useRef({ draft, saved });
  latest.current = { draft, saved };

  const data = detail.data;
  useEffect(() => {
    if (!data) return;
    const next = draftFrom(data);
    setDraft(mergeDraft(next, latest.current.draft, latest.current.saved));
    setSaved(next);
  }, [data]);

  const dirty = isDirty(draft, saved);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  useEffect(() => () => onDirty(false), [onDirty]);

  const refreshList = useCallback(
    () => queryClient.invalidateQueries({ queryKey: contextKeys.tables(connectionId) }),
    [queryClient, connectionId]
  );

  const save = useCallback(async (): Promise<void> => {
    if (!canManage || saving || !isDirty(latest.current.draft, latest.current.saved)) return;
    setSaving(true);
    setProblems({});
    try {
      const reply = await saveTable(connectionId, table, saveBody(latest.current.draft, schema));
      const next = draftFrom(reply);
      setSaved(next);
      setDraft(next);
      queryClient.setQueryData(contextKeys.table(connectionId, schema, table), reply);
      void refreshList();
      toast.success('Saved.');
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fields).length > 0) setProblems(error.fields);
      toast.error(error);
    } finally {
      setSaving(false);
    }
  }, [canManage, saving, connectionId, table, schema, queryClient, refreshList]);

  // Ctrl+S and ⌘S save from anywhere on the page.
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 's') {
        event.preventDefault();
        void save();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [save]);

  const read = async (): Promise<void> => {
    setReading(true);
    try {
      const result = await syncTable(connectionId, schema, table);
      await queryClient.invalidateQueries({ queryKey: contextKeys.table(connectionId, schema, table) });
      void refreshList();
      toast.success(`Read ${result.columns} columns.`);
    } catch (error) {
      toast.error(error);
    } finally {
      setReading(false);
    }
  };

  const addTemplate = (line: string): void => {
    const text = appendTemplate(draft.description, line);
    setDraft((current) => ({ ...current, description: text }));
    // Put the cursor after the new line once the text is in the box.
    window.requestAnimationFrame(() => {
      const box = description.current;
      if (!box) return;
      box.focus();
      box.setSelectionRange(text.length, text.length);
    });
  };

  const setColumn = (name: string, field: 'label' | 'description', value: string): void =>
    setDraft((current) => ({
      ...current,
      columns: { ...current.columns, [name]: { ...current.columns[name], [field]: value } }
    }));

  if (detail.isPending) {
    return (
      <div className="flex flex-col gap-4 rounded-xl border border-gray-200 bg-white p-5 shadow-xs">
        <Skeleton className="h-6 w-1/3" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-6 w-1/2" />
      </div>
    );
  }
  if (detail.isError || !data) {
    return (
      <div className="rounded-xl border border-gray-200 bg-white px-6 py-12 text-center text-sm text-red-600 shadow-xs">
        {detail.error?.message ?? "Couldn't load this table."}{' '}
        <button
          type="button"
          onClick={() => void detail.refetch()}
          className="font-semibold text-blue-600 hover:underline"
        >
          Try again
        </button>
      </div>
    );
  }

  const columns = data.columns;
  const columnsRead = data.columns_read_at !== null;
  const documented = documentedCount(draft);
  const percent = percentOf(documented, columns.length);
  const shownColumns = filterColumns(columns, columnFilter);

  return (
    <div className="flex min-w-0 flex-col gap-5">
      <section aria-label={`Table ${table}`} className="rounded-xl border border-gray-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-gray-100 pb-4">
          <div className="min-w-0">
            <p className="truncate font-mono text-xs text-gray-500">
              {connectionName} / <span className="font-semibold text-gray-800">{schemaLabel}</span>
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <h2 className="truncate font-mono text-lg font-bold text-gray-900">{table}</h2>
              {columnsRead ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-green-200 bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">
                  <Check className="h-3 w-3" aria-hidden /> {columns.length} columns read
                </span>
              ) : (
                <span className="rounded-full border border-orange-200 bg-orange-50 px-2 py-0.5 text-xs font-semibold text-orange-700">
                  Columns not read yet
                </span>
              )}
            </div>
          </div>
          {canManage && (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" onClick={() => void read()} loading={reading}>
                {!reading && <RefreshCw className="h-4 w-4" aria-hidden />}
                {reading ? 'Reading...' : columnsRead ? 'Re-sync Columns' : 'Read Columns'}
              </Button>
              <Button
                onClick={() => void save()}
                disabled={!dirty && !saving}
                loading={saving}
                aria-keyshortcuts="Control+S Meta+S"
                className={clsx(!dirty && !saving && '!bg-blue-100 !text-blue-700')}
              >
                {!saving && !dirty && <Check className="h-4 w-4" aria-hidden />}
                {saving ? 'Saving...' : dirty ? 'Save Changes' : 'Saved'}
                {!saving && <kbd className="ml-1 font-sans text-xs opacity-70">⌘S</kbd>}
              </Button>
            </div>
          )}
        </div>

        <div className="mt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label
              htmlFor="table-description"
              className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-gray-700 uppercase"
            >
              <FileText className="h-4 w-4 text-gray-500" aria-hidden /> Table business purpose &amp; granularity
            </label>
            {canManage && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-gray-500">Quick template:</span>
                {TEMPLATES.map((template) => (
                  <button
                    key={template.label}
                    type="button"
                    onClick={() => addTemplate(template.text)}
                    className="inline-flex items-center gap-1 rounded-md border border-gray-200 bg-white px-2 py-1 text-xs font-semibold text-gray-800 hover:bg-gray-50"
                  >
                    <Plus className="h-3 w-3" aria-hidden /> {template.label}
                  </button>
                ))}
              </div>
            )}
          </div>
          <textarea
            id="table-description"
            ref={description}
            value={draft.description}
            onChange={(event) => setDraft((current) => ({ ...current, description: event.target.value }))}
            readOnly={!canManage}
            maxLength={DESCRIPTION_MAX}
            rows={5}
            placeholder="Explain what this table represents, what each row records, primary keys, and common business rules. E.g. 'Stores completed customer orders. One row per order line. Filter by status = completed for realized gross revenue calculations.'"
            className="mt-2 block max-h-[18rem] min-h-[7.5rem] w-full resize-y rounded-lg text-sm [field-sizing:content]"
          />
          <FieldError>{problems.description}</FieldError>
          {columnsRead && columns.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
              <p className="text-xs text-gray-600">
                <span className="font-semibold text-gray-900">{documented}</span> of{' '}
                <span className="font-semibold text-gray-900">{columns.length}</span> columns documented ({percent}%)
              </p>
              {percent < 100 && (
                <p className="flex items-center gap-1 text-xs text-orange-600">
                  <Lightbulb className="h-3.5 w-3.5" aria-hidden /> Without descriptions, the AI has to guess
                </p>
              )}
              <div className="ml-auto h-1.5 w-full max-w-[12rem] overflow-hidden rounded-full bg-gray-100" aria-hidden>
                <div className="h-full rounded-full bg-green-500" style={{ width: `${percent}%` }} />
              </div>
            </div>
          )}
        </div>
      </section>

      {!columnsRead ? (
        <section className="flex flex-col items-center rounded-xl border-2 border-dashed border-gray-300 bg-white px-6 py-12 text-center">
          <ScanSearch className="h-9 w-9 text-blue-600" aria-hidden />
          <h3 className="mt-3 text-base font-bold text-gray-900">What&apos;s in &quot;{table}&quot;?</h3>
          <p className="mt-2 max-w-[35rem] text-sm text-gray-600">
            Read Columns asks the database for each column&apos;s type, whether it can hold nulls, and some of the
            different values it holds. Ask AI then filters on values that are really there rather than guessing.
          </p>
          {canManage ? (
            <Button className="mt-5" onClick={() => void read()} loading={reading}>
              {!reading && <ScanSearch className="h-4 w-4" aria-hidden />}
              {reading ? 'Reading...' : 'Fetch columns and sample values'}
            </Button>
          ) : (
            <p className="mt-4 text-sm text-gray-500">Someone who can manage sources can read its columns.</p>
          )}
        </section>
      ) : (
        <section aria-label="Column descriptions" className="min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="flex items-center gap-2 text-base font-bold text-gray-900">
              <Database className="h-4 w-4 text-blue-600" aria-hidden /> Column descriptions
              <span className="text-sm font-semibold text-gray-500">{columns.length} columns</span>
            </h3>
            <div className="relative w-full sm:w-[16rem]">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
                aria-hidden
              />
              <input
                type="search"
                value={columnFilter}
                onChange={(event) => setColumnFilter(event.target.value)}
                placeholder="Filter columns or types..."
                aria-label="Filter columns or types"
                className="h-9 w-full rounded-lg !pl-9 text-sm"
              />
            </div>
          </div>
          <div className="mt-3 overflow-hidden rounded-xl border border-gray-200 bg-white shadow-xs">
            <div className="relative overflow-x-auto">
              <table className="w-full min-w-[56rem] table-fixed text-left">
                <colgroup>
                  <col className="w-[22%]" />
                  <col className="w-[22%]" />
                  <col className="w-[30%]" />
                  <col />
                </colgroup>
                <thead className="border-b border-gray-200 bg-gray-50 text-xs font-semibold tracking-wide text-gray-700 uppercase">
                  <tr>
                    <th scope="col" className="px-4 py-3">
                      Column name &amp; type
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Display label
                    </th>
                    <th scope="col" className="px-4 py-3">
                      What it means
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Sample values
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {shownColumns.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-4 py-8 text-center text-sm text-gray-500">
                        No columns match this filter.
                      </td>
                    </tr>
                  ) : (
                    shownColumns.map((column) => (
                      <ColumnRow
                        key={column.name}
                        column={column}
                        label={draft.columns[column.name]?.label ?? ''}
                        meaning={draft.columns[column.name]?.description ?? ''}
                        readOnly={!canManage}
                        problem={problems[`columns.${column.name}.description`] ?? problems[`columns.${column.name}`]}
                        onLabel={(value) => setColumn(column.name, 'label', value)}
                        onMeaning={(value) => setColumn(column.name, 'description', value)}
                      />
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

function ColumnRow({
  column,
  label,
  meaning,
  readOnly,
  problem,
  onLabel,
  onMeaning
}: {
  column: ContextColumn;
  label: string;
  meaning: string;
  readOnly: boolean;
  problem?: string;
  onLabel: (value: string) => void;
  onMeaning: (value: string) => void;
}): ReactElement {
  const samples = sampleView(column);
  const documented = meaning.trim() !== '';
  return (
    <tr className="align-top">
      <td className="px-4 py-3">
        <p className="flex min-w-0 items-center gap-1.5 font-mono text-sm font-bold text-gray-900">
          {documented && <CircleCheck className="h-4 w-4 flex-none text-green-600" aria-label="Documented" />}
          <span className="truncate" title={column.name}>
            {column.name}
          </span>
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-1.5">
          <span
            className={clsx(
              'rounded-full border px-1.5 py-px text-[0.625rem] font-bold tracking-wide uppercase',
              TYPE_TONES[typeTone(column.type)]
            )}
          >
            {column.type}
          </span>
          {column.nullable && <span className="text-[0.6875rem] text-gray-500">nullable</span>}
        </p>
      </td>
      <td className="px-4 py-3">
        <input
          type="text"
          value={label}
          onChange={(event) => onLabel(event.target.value)}
          readOnly={readOnly}
          maxLength={LABEL_MAX}
          placeholder="e.g. Order Total"
          aria-label={`Display label of ${column.name}`}
          className="h-9 w-full rounded-lg text-sm"
        />
      </td>
      <td className="px-4 py-3">
        <textarea
          value={meaning}
          onChange={(event) => onMeaning(event.target.value)}
          readOnly={readOnly}
          maxLength={MEANING_MAX}
          rows={1}
          placeholder="What does this column measure or represent?"
          aria-label={`Business meaning of ${column.name}`}
          className={clsx(
            'block max-h-[10rem] min-h-9 w-full resize-none rounded-lg py-1.5 text-sm [field-sizing:content]',
            !documented && '!border-orange-300'
          )}
        />
        <FieldError>{problem}</FieldError>
      </td>
      <td className="px-4 py-3">
        {samples.text ? (
          <p className="text-sm text-gray-600">{samples.text}</p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {samples.chips.map((value, index) => (
              <span
                key={`${index}-${value}`}
                className="max-w-[10rem] truncate rounded-md border border-gray-200 bg-gray-50 px-1.5 py-0.5 font-mono text-xs text-gray-700"
                title={value}
              >
                {value}
              </span>
            ))}
            {samples.more.length > 0 && (
              <span className="px-1 py-0.5 text-xs text-blue-600" title={samples.more.join(', ')}>
                +{samples.more.length} more
              </span>
            )}
          </div>
        )}
      </td>
    </tr>
  );
}
