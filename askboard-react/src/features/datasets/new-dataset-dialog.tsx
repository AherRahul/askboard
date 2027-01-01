/**
 * New dataset (plan 03, 3.8 to 3.11): three steps in one fixed-height dialog.
 *
 *   1 Source      a connection, Table or SQL query, the schema, then a table or the SQL. Next checks the
 *                 source with POST /datasets/validate and keeps its columns for step 2.
 *   2 Query mode  Direct query or Import query (the workspace default first); an import gets its refresh,
 *                 incremental key and partition column, checked against those columns.
 *   3 Name        prefilled with the table's name; Create dataset posts it and opens the dataset.
 *
 * Esc and the X ask before throwing away what was entered. Enter moves on (not inside the SQL editor,
 * where Ctrl+Enter does).
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowLeft, ArrowRight, Check, Cloud, CloudDownload, Eye, Search, Table2, Zap } from 'lucide-react';
import { FormEvent, lazy, ReactElement, Suspense, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useConnections } from '../databases/databases-api';
import { usePreferences } from '../shell/app-layout';
import { completionSource, ICompletionSource, setCompletionSource } from '../sqllab/completion-source';
import { loadColumns, useSchemas, useTables } from '../sqllab/sqllab-api';
import { createDataset, DATASETS_KEY, validateSource } from './datasets-api';
import { Refresh, REFRESH_OPTIONS, isRefresh } from './datasets-logic';
import { ChoiceCard } from './dataset-visuals';

const SqlEditor = lazy(() => import('../sqllab/sql-editor'));

const STEPS = ['Source', 'Query mode', 'Name'] as const;
const NOT_A_COLUMN = 'Pick a column from this table or query.';

type Step = 1 | 2 | 3;
type SourceKind = 'table' | 'sql';
type Mode = 'direct_query' | 'import';

interface IForm {
  connectionId: number | null;
  kind: SourceKind;
  schema: string | null;
  table: string | null;
  sql: string;
  mode: Mode;
  refresh: Refresh;
  incrementalKey: string;
  partition: string;
  name: string;
  description: string;
}

const EMPTY: IForm = {
  connectionId: null,
  kind: 'table',
  schema: null,
  table: null,
  sql: '',
  mode: 'direct_query',
  refresh: 'daily',
  incrementalKey: '',
  partition: '',
  name: '',
  description: ''
};

// ── Stepper ─────────────────────────────────────────────────────────────────────────────────────

function Stepper({ step, onStep }: { step: Step; onStep: (step: Step) => void }): ReactElement {
  return (
    <ol className="flex items-center gap-3">
      {STEPS.map((label, index) => {
        const number = (index + 1) as Step;
        const done = number < step;
        const current = number === step;
        return (
          <li key={label} className="flex items-center gap-3">
            {index > 0 && <span aria-hidden className="h-px w-6 bg-gray-300 sm:w-10" />}
            <button
              type="button"
              disabled={!done}
              onClick={() => onStep(number)}
              aria-current={current ? 'step' : undefined}
              className="flex items-center gap-2 disabled:cursor-default"
            >
              <span
                className={clsx(
                  'grid h-7 w-7 place-items-center rounded-full text-xs font-bold',
                  done && 'bg-blue-600 text-white',
                  current && 'bg-blue-50 text-blue-700 ring-2 ring-blue-600',
                  !done && !current && 'text-gray-400 ring-1 ring-gray-300'
                )}
              >
                {done ? <Check className="h-3.5 w-3.5" strokeWidth={3} aria-hidden /> : number}
              </span>
              <span
                className={clsx(
                  'text-sm',
                  current ? 'font-bold text-gray-900' : done ? 'text-gray-500' : 'text-gray-400'
                )}
              >
                {label}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

// ── A column box that takes typing and offers the source's columns ─────────────────────────────

function ColumnInput({
  id,
  label,
  value,
  placeholder,
  columns,
  error,
  onChange
}: {
  id: string;
  label: string;
  value: string;
  placeholder: string;
  columns: string[];
  error?: string;
  onChange: (value: string) => void;
}): ReactElement {
  return (
    <div className="min-w-0">
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <input
        id={id}
        list={`${id}-columns`}
        value={value}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={Boolean(error) || undefined}
        className={clsx('h-10 w-full text-sm', error && '!border-red-500')}
        autoComplete="off"
      />
      <datalist id={`${id}-columns`}>
        {columns.map((column) => (
          <option key={column} value={column} />
        ))}
      </datalist>
      {error && <FieldError>{error}</FieldError>}
    </div>
  );
}

// ── The dialog ──────────────────────────────────────────────────────────────────────────────────

export default function NewDatasetDialog({ open, onClose }: { open: boolean; onClose: () => void }): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const preferences = usePreferences();
  const defaultMode: Mode = preferences.data?.default_dataset_mode === 'import' ? 'import' : 'direct_query';

  const [step, setStep] = useState<Step>(1);
  const [form, setForm] = useState<IForm>(EMPTY);
  const [tableSearch, setTableSearch] = useState('');
  const [columns, setColumns] = useState<string[]>([]);
  const [suggestedName, setSuggestedName] = useState<string | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirmDiscard, setConfirmDiscard] = useState(false);

  // Each opening starts clean, on the workspace's default mode.
  useEffect(() => {
    if (!open) return;
    setStep(1);
    setForm({ ...EMPTY, mode: defaultMode });
    setTableSearch('');
    setColumns([]);
    setSuggestedName(null);
    setSourceError(null);
    setErrors({});
    // The default is read once per opening; a later change of preference doesn't reset the form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const set = <K extends keyof IForm>(key: K, value: IForm[K]): void => {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      if (!(key in current)) return current;
      const copy = { ...current };
      delete copy[key];
      return copy;
    });
  };

  const connections = useConnections(open);
  const schemas = useSchemas(open ? form.connectionId : null);
  const tables = useTables(open ? form.connectionId : null, form.schema);

  // The connection's usual schema is picked for you (docs).
  useEffect(() => {
    if (!schemas.data || form.schema !== null) return;
    const schema = schemas.data.defaultSchema ?? schemas.data.names[0] ?? null;
    if (schema) setForm((current) => ({ ...current, schema }));
  }, [schemas.data, form.schema]);

  // The SQL editor completes this connection's tables and their columns while the dialog is open.
  useEffect(() => {
    if (!open || form.connectionId === null || !form.schema) return;
    const previous = completionSource();
    const connectionId = form.connectionId;
    const schema = form.schema;
    const loaded = new Map<string, { name: string; type: string }[]>();
    const source: ICompletionSource = {
      tables: () => tables.data ?? [],
      loaded: () => [...loaded].map(([table, list]) => ({ table, columns: list })),
      columnsOf: async (table) => {
        if (!(tables.data ?? []).some((item) => item.name === table)) return [];
        const list = (await loadColumns(queryClient, connectionId, schema, table)).map((column) => ({
          name: column.name,
          type: column.type
        }));
        loaded.set(table, list);
        return list;
      }
    };
    setCompletionSource(source);
    return () => setCompletionSource(previous);
  }, [open, form.connectionId, form.schema, tables.data, queryClient]);

  const connectionOptions = useMemo(
    () =>
      (connections.data ?? []).map((connection) => ({
        value: String(connection.id),
        label: `${connection.name} · ${connection.db_type}${connection.status === 'error' ? " (can't connect)" : ''}`,
        disabled: connection.status === 'error'
      })),
    [connections.data]
  );

  const visibleTables = useMemo(() => {
    const needle = tableSearch.trim().toLowerCase();
    return (tables.data ?? []).filter((table) => !needle || table.name.toLowerCase().includes(needle));
  }, [tables.data, tableSearch]);

  const touched =
    form.connectionId !== null || form.sql.trim() !== '' || form.name.trim() !== '' || form.description.trim() !== '';

  const requestClose = (): void => {
    if (saving) return;
    if (touched) setConfirmDiscard(true);
    else onClose();
  };

  const sourceReady =
    form.connectionId !== null && (form.kind === 'table' ? form.table !== null : form.sql.trim() !== '');

  // ── Steps ───────────────────────────────────────────────────────────────────────────────────

  const checkSource = async (): Promise<void> => {
    if (!sourceReady || form.connectionId === null || checking) return;
    setChecking(true);
    setSourceError(null);
    try {
      const result = await validateSource({
        connection_id: form.connectionId,
        schema_name: form.schema,
        table_name: form.kind === 'table' ? form.table : null,
        sql_text: form.kind === 'sql' ? form.sql : null
      });
      if (!result.valid) {
        setSourceError(result.error?.message ?? "This source couldn't be read.");
        return;
      }
      setColumns(result.columns.map((column) => column.name));
      setSuggestedName(form.kind === 'table' ? (result.suggested_name ?? form.table) : null);
      setStep(2);
    } catch (failure) {
      setSourceError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setChecking(false);
    }
  };

  const checkMode = (): void => {
    const next: Record<string, string> = {};
    if (form.mode === 'import') {
      if (form.incrementalKey.trim() && !columns.includes(form.incrementalKey.trim()))
        next.incrementalKey = NOT_A_COLUMN;
      if (form.partition.trim() && !columns.includes(form.partition.trim())) next.partition = NOT_A_COLUMN;
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    // Step 3 starts from the table's name the first time it opens.
    if (!form.name.trim() && suggestedName) set('name', suggestedName);
    setStep(3);
  };

  const create = async (): Promise<void> => {
    if (form.connectionId === null || !form.name.trim() || saving) return;
    setSaving(true);
    try {
      const imported = form.mode === 'import';
      const dataset = await createDataset({
        name: form.name.trim(),
        description: form.description.trim() || null,
        connection_id: form.connectionId,
        source_type: form.kind,
        schema_name: form.schema,
        table_name: form.kind === 'table' ? form.table : null,
        sql_text: form.kind === 'sql' ? form.sql : null,
        query_mode: form.mode,
        cache_timeout: null,
        refresh_schedule: imported ? form.refresh : 'manual',
        import_incremental_key: imported ? form.incrementalKey.trim() || null : null,
        import_partition_column: imported ? form.partition.trim() || null : null
      });
      toast.success(`Dataset "${dataset.name}" created`);
      void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
      onClose();
      navigate(`/app/datasets/${dataset.id}`);
    } catch (failure) {
      if (failure instanceof ApiError) {
        const fields = failure.fields;
        if (failure.code === 'name_taken' || fields.name) {
          setErrors({ name: fields.name ?? failure.message });
          setStep(3);
          return;
        }
        if (fields.import_incremental_key || fields.import_partition_column) {
          setErrors({
            ...(fields.import_incremental_key ? { incrementalKey: fields.import_incremental_key } : {}),
            ...(fields.import_partition_column ? { partition: fields.import_partition_column } : {})
          });
          setStep(2);
          return;
        }
      }
      toast.error(failure);
    } finally {
      setSaving(false);
    }
  };

  const submit = (event: FormEvent): void => {
    event.preventDefault();
    if (step === 1) void checkSource();
    else if (step === 2) checkMode();
    else void create();
  };

  // ── Render ──────────────────────────────────────────────────────────────────────────────────

  return (
    <>
      <Dialog open={open} onOpenChange={(next) => !next && requestClose()}>
        <DialogContent
          title="New dataset"
          bare
          width="max-w-[42rem]"
          className="h-[41rem]"
          onEscapeKeyDown={(event) => {
            event.preventDefault();
            requestClose();
          }}
          onInteractOutside={(event) => event.preventDefault()}
        >
          <form onSubmit={submit} className="flex min-h-0 flex-1 flex-col">
            <div className="flex-none px-6 pt-6 pr-14">
              <DialogTitle className="text-xl font-semibold text-gray-900">New dataset</DialogTitle>
              <DialogDescription className="mt-1 text-sm text-gray-500">
                A dataset is where charts get their rows: either a table or the output of a SQL query.
              </DialogDescription>
              <div className="mt-5">
                <Stepper step={step} onStep={setStep} />
              </div>
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-5 pb-2">
              {step === 1 && (
                <div className="space-y-4">
                  <div>
                    <FieldLabel htmlFor="new-dataset-connection">Connection</FieldLabel>
                    <Select
                      id="new-dataset-connection"
                      value={form.connectionId === null ? '' : String(form.connectionId)}
                      options={connectionOptions}
                      placeholder={connections.isPending ? 'Loading connections…' : 'Pick a connection'}
                      onChange={(value) => {
                        setForm((current) => ({ ...current, connectionId: Number(value), schema: null, table: null }));
                        setSourceError(null);
                      }}
                    />
                    {connections.isError && <FieldError>{connections.error.message}</FieldError>}
                  </div>

                  <div role="radiogroup" aria-label="Source" className="grid gap-3 sm:grid-cols-2">
                    <ChoiceCard
                      icon={Table2}
                      title="Table"
                      description="Use a table or view directly."
                      selected={form.kind === 'table'}
                      onSelect={() => {
                        set('kind', 'table');
                        setSourceError(null);
                      }}
                    />
                    <ChoiceCard
                      icon={Cloud}
                      title="SQL query"
                      description="A virtual view built from a query's output."
                      selected={form.kind === 'sql'}
                      onSelect={() => {
                        set('kind', 'sql');
                        setSourceError(null);
                      }}
                    />
                  </div>

                  {form.connectionId !== null && (
                    <div>
                      <FieldLabel htmlFor="new-dataset-schema">Schema</FieldLabel>
                      <Select
                        id="new-dataset-schema"
                        value={form.schema ?? ''}
                        options={(schemas.data?.names ?? []).map((name) => ({ value: name, label: name }))}
                        placeholder={schemas.isPending ? 'Loading schemas…' : 'Pick a schema'}
                        onChange={(value) => setForm((current) => ({ ...current, schema: value, table: null }))}
                      />
                      {schemas.isError && <FieldError>{schemas.error.message}</FieldError>}
                    </div>
                  )}

                  {form.connectionId !== null && form.kind === 'table' && (
                    <div>
                      <div className="relative">
                        <Search
                          className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
                          aria-hidden
                        />
                        <input
                          type="search"
                          aria-label="Find a table"
                          placeholder="Find a table…"
                          value={tableSearch}
                          onChange={(event) => setTableSearch(event.target.value)}
                          className="h-10 w-full !pl-10 text-sm"
                        />
                      </div>
                      <div
                        role="listbox"
                        aria-label="Tables"
                        className="mt-2 h-[15rem] overflow-y-auto rounded-lg border border-gray-200 bg-white p-1"
                      >
                        {tables.isPending && form.schema ? (
                          <div className="space-y-2 p-2" aria-busy>
                            {Array.from({ length: 6 }, (_, index) => (
                              <Skeleton key={index} className="h-6 w-full" />
                            ))}
                          </div>
                        ) : tables.isError ? (
                          <p className="p-3 text-sm text-red-600">{tables.error.message}</p>
                        ) : visibleTables.length === 0 ? (
                          <p className="p-3 text-sm text-gray-500">
                            {tableSearch ? 'No table matches.' : 'No tables in this schema.'}
                          </p>
                        ) : (
                          visibleTables.map((table) => {
                            const selected = form.table === table.name;
                            const Icon = table.type === 'view' ? Eye : Table2;
                            return (
                              <button
                                key={table.name}
                                type="button"
                                role="option"
                                aria-selected={selected}
                                onClick={() => {
                                  set('table', table.name);
                                  setSourceError(null);
                                }}
                                onDoubleClick={() => void checkSource()}
                                className={clsx(
                                  'flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm',
                                  selected ? 'bg-blue-50 font-semibold text-blue-900' : 'text-gray-800 hover:bg-gray-50'
                                )}
                              >
                                <Icon className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                                <span className="min-w-0 flex-1 truncate">{table.name}</span>
                                {selected && <Check className="h-4 w-4 flex-none text-blue-600" aria-hidden />}
                              </button>
                            );
                          })
                        )}
                      </div>
                    </div>
                  )}

                  {form.kind === 'sql' && (
                    <div>
                      <FieldLabel>SQL</FieldLabel>
                      <div className="h-[13.75rem] overflow-hidden rounded-lg border border-gray-300 bg-white">
                        <Suspense
                          fallback={
                            <div className="grid h-full place-items-center">
                              <Spinner className="h-5 w-5 text-blue-600" />
                            </div>
                          }
                        >
                          <SqlEditor
                            path="datasets/new.sql"
                            value={form.sql}
                            onChange={(value) => {
                              set('sql', value);
                              setSourceError(null);
                            }}
                            onRun={() => void checkSource()}
                            ariaLabel="SQL of the new dataset"
                            compact
                          />
                        </Suspense>
                      </div>
                    </div>
                  )}

                  {sourceError && (
                    <p
                      role="alert"
                      className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
                    >
                      {sourceError}
                    </p>
                  )}
                </div>
              )}

              {step === 2 && (
                <div className="space-y-4">
                  <div role="radiogroup" aria-label="Query mode" className="grid gap-3 sm:grid-cols-2">
                    <ChoiceCard
                      icon={Zap}
                      title="Direct query"
                      description="Charts read from the database when they run: always current."
                      selected={form.mode === 'direct_query'}
                      onSelect={() => set('mode', 'direct_query')}
                    />
                    <ChoiceCard
                      icon={CloudDownload}
                      title="Import query"
                      description="A snapshot is stored and read with DuckDB: fast, refreshed on a schedule."
                      selected={form.mode === 'import'}
                      onSelect={() => set('mode', 'import')}
                    />
                  </div>
                  {form.mode === 'import' && (
                    <div className="rounded-xl border border-gray-200 bg-white p-4">
                      <div className="grid gap-3 sm:grid-cols-3">
                        <div>
                          <FieldLabel htmlFor="new-dataset-refresh">Refresh</FieldLabel>
                          <Select
                            id="new-dataset-refresh"
                            value={form.refresh}
                            options={REFRESH_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
                            onChange={(value) => isRefresh(value) && set('refresh', value)}
                            className="!h-10 !text-sm"
                          />
                        </div>
                        <ColumnInput
                          id="new-dataset-key"
                          label="Incremental key"
                          value={form.incrementalKey}
                          placeholder="id or updated_at"
                          columns={columns}
                          error={errors.incrementalKey}
                          onChange={(value) => set('incrementalKey', value)}
                        />
                        <ColumnInput
                          id="new-dataset-partition"
                          label="Partition column"
                          value={form.partition}
                          placeholder="created_date"
                          columns={columns}
                          error={errors.partition}
                          onChange={(value) => set('partition', value)}
                        />
                      </div>
                      <p className="mt-3 text-[0.8125rem] text-gray-500">
                        Optional. With an incremental key, a refresh adds only the rows newer than the last snapshot.
                      </p>
                    </div>
                  )}
                </div>
              )}

              {step === 3 && (
                <div className="space-y-4">
                  <TextField
                    label="Name"
                    value={form.name}
                    onChange={(event) => set('name', event.target.value)}
                    placeholder="e.g. Orders or Monthly revenue by region"
                    maxLength={255}
                    autoFocus
                    error={errors.name}
                  />
                  <div>
                    <FieldLabel htmlFor="new-dataset-description">Description (optional)</FieldLabel>
                    <textarea
                      id="new-dataset-description"
                      rows={3}
                      maxLength={2000}
                      value={form.description}
                      onChange={(event) => set('description', event.target.value)}
                      className="w-full resize-y text-sm"
                    />
                  </div>
                  <p className="text-[0.8125rem] text-gray-500">
                    Choose a name that says what one row holds, like Orders or Monthly revenue by region.
                  </p>
                </div>
              )}
            </div>

            <div className="flex flex-none items-center justify-between gap-3 border-t border-gray-200 px-6 py-4">
              {step === 1 ? (
                <Button variant="ghost" onClick={requestClose}>
                  Cancel
                </Button>
              ) : (
                <Button variant="ghost" onClick={() => setStep((step - 1) as Step)} disabled={saving}>
                  <ArrowLeft className="h-4 w-4" aria-hidden />
                  Back
                </Button>
              )}
              {step < 3 ? (
                <Button type="submit" disabled={step === 1 && !sourceReady} loading={checking}>
                  Next
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Button>
              ) : (
                <Button type="submit" disabled={!form.name.trim()} loading={saving}>
                  {saving ? 'Creating…' : 'Create dataset'}
                </Button>
              )}
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={confirmDiscard} onOpenChange={setConfirmDiscard}>
        <DialogContent
          title="Discard this dataset?"
          description="What you entered in this dialog will be lost."
          width="max-w-[25rem]"
        >
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="soft" onClick={() => setConfirmDiscard(false)}>
              Keep editing
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                setConfirmDiscard(false);
                onClose();
              }}
            >
              Discard
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
