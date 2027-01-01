/**
 * Save Dataset, opened from the SQL editor's "Dataset" button (plan 03, 3.12 and 3.13).
 *
 * The SQL editor hands over the tab's connection, schema and whole SQL, and the columns of its last successful
 * run of that same SQL. Without such a run the dialog checks the SQL itself when it opens and shows a
 * parse error above the footer. Save posts a virtual (SQL) dataset that starts as "Always fresh", toasts,
 * and offers "Create Chart"; the person stays in the SQL editor.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Database, Layers, Zap } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { usePreferences } from '../shell/app-layout';
import { createDataset, DATASETS_KEY, validateSource } from './datasets-api';
import { isRefresh, Refresh, REFRESH_OPTIONS } from './datasets-logic';
import { ChoiceCard } from './dataset-visuals';

interface ISaveDatasetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  connectionId: number | null;
  schema: string | null;
  sql: string;
  /** The columns of the tab's last successful run of this SQL; null when it hasn't run since it changed. */
  knownColumns: string[] | null;
}

type Mode = 'direct_query' | 'import';
type Strategy = 'full' | 'semi';

export default function SaveDatasetDialog({
  open,
  onOpenChange,
  connectionId,
  schema,
  sql,
  knownColumns
}: ISaveDatasetProps): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const preferences = usePreferences();

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [mode, setMode] = useState<Mode>('direct_query');
  const [strategy, setStrategy] = useState<Strategy>('full');
  const [incrementalKey, setIncrementalKey] = useState('');
  const [keyColumns, setKeyColumns] = useState<string[]>([]);
  const [refresh, setRefresh] = useState<Refresh>('manual');
  const [columns, setColumns] = useState<string[]>([]);
  const [checking, setChecking] = useState(false);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName('');
    setDescription('');
    setMode(preferences.data?.default_dataset_mode === 'import' ? 'import' : 'direct_query');
    setStrategy('full');
    setIncrementalKey('');
    setKeyColumns([]);
    setRefresh('manual');
    setSqlError(null);
    setErrors({});
    setColumns(knownColumns ?? []);
    if (knownColumns !== null || connectionId === null) return;

    // No successful run of this SQL yet: read its columns (and catch a parse error) now.
    let live = true;
    setChecking(true);
    validateSource({ connection_id: connectionId, schema_name: schema, sql_text: sql })
      .then((result) => {
        if (!live) return;
        if (result.valid) setColumns(result.columns.map((column) => column.name));
        else setSqlError(result.error?.message ?? "This query couldn't be read.");
      })
      .catch((failure: unknown) => live && setSqlError(failure instanceof Error ? failure.message : String(failure)))
      .finally(() => live && setChecking(false));
    return () => {
      live = false;
    };
    // Each opening reads the tab as it is then.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const semi = mode === 'import' && strategy === 'semi';
  const ready = name.trim() !== '' && connectionId !== null && (!semi || incrementalKey !== '');

  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!ready || saving || connectionId === null) return;
    setSaving(true);
    try {
      const imported = mode === 'import';
      const dataset = await createDataset({
        name: name.trim(),
        description: description.trim() || null,
        connection_id: connectionId,
        source_type: 'sql',
        schema_name: schema,
        table_name: null,
        sql_text: sql,
        query_mode: mode,
        // Saved from the SQL editor, a dataset starts as "Always fresh", so it shows the same rows the query did.
        cache_timeout: 0,
        refresh_schedule: imported ? refresh : 'manual',
        import_incremental_key: semi ? incrementalKey : null,
        import_key_columns: semi && keyColumns.length ? keyColumns : null
      });
      onOpenChange(false);
      void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
      toast.success(`Dataset "${dataset.name}" saved successfully!`);
      toast.action('Create a visual chart from your new dataset?', {
        label: 'Create Chart',
        onClick: () => navigate(`/app/charts/new/edit?chart_type=table&dataset_id=${dataset.id}`)
      });
    } catch (failure) {
      if (failure instanceof ApiError) {
        const fields = failure.fields;
        if (failure.code === 'name_taken' || fields.name) {
          setErrors({ name: fields.name ?? failure.message });
          return;
        }
        if (fields.import_incremental_key || fields.import_key_columns) {
          setErrors({
            incrementalKey: fields.import_incremental_key ?? '',
            keyColumns: fields.import_key_columns ?? ''
          });
          return;
        }
        if (failure.code === 'parse_error' || fields.sql_text) {
          setSqlError(fields.sql_text ?? failure.message);
          return;
        }
      }
      toast.error(failure);
    } finally {
      setSaving(false);
    }
  };

  const columnOptions = columns.map((column) => ({ value: column, label: column }));

  return (
    <Dialog open={open} onOpenChange={(next) => !saving && onOpenChange(next)}>
      <DialogContent title="Save Dataset" bare width="max-w-[35rem]">
        <form onSubmit={(event) => void save(event)} className="flex min-h-0 flex-col">
          <div className="min-h-0 overflow-y-auto px-6 pt-6 pb-2">
            <p className="flex items-center gap-1.5 text-xs font-bold tracking-[0.12em] text-blue-600 uppercase">
              <Database className="h-3.5 w-3.5" aria-hidden />
              Dataset
            </p>
            <DialogTitle className="mt-1.5 text-[1.375rem] font-bold text-gray-900">Save Dataset</DialogTitle>
            <DialogDescription className="mt-1 text-sm text-gray-500">
              Save this SQL query as a reusable dataset for charts, boards, and reporting.
            </DialogDescription>

            <div className="mt-5 space-y-4">
              <TextField
                label="Dataset Name *"
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setErrors((current) => ({ ...current, name: '' }));
                }}
                placeholder="e.g. Monthly Revenue by Region"
                maxLength={255}
                autoFocus
                error={errors.name || undefined}
              />
              <div>
                <FieldLabel htmlFor="save-dataset-description">Description and context</FieldLabel>
                <textarea
                  id="save-dataset-description"
                  rows={2}
                  maxLength={2000}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="Describe the business context, metrics, granularity, and grain of this dataset…"
                  className="w-full resize-y text-sm"
                />
              </div>

              <div>
                <FieldLabel>Query Mode</FieldLabel>
                <div role="radiogroup" aria-label="Query Mode" className="grid gap-3 sm:grid-cols-2">
                  <ChoiceCard
                    icon={Zap}
                    iconClass="text-amber-500"
                    title="Direct Query"
                    description="Queries the live source database directly whenever charts load."
                    selected={mode === 'direct_query'}
                    onSelect={() => setMode('direct_query')}
                    radio
                  />
                  <ChoiceCard
                    icon={Layers}
                    title="Import Query"
                    description="Snapshots data into high-performance parquet cache powered by DuckDB."
                    selected={mode === 'import'}
                    onSelect={() => setMode('import')}
                    radio
                  />
                </div>
              </div>

              {mode === 'import' && (
                <div className="space-y-4 rounded-xl border border-gray-200 bg-gray-50 p-4">
                  <div role="radiogroup" aria-label="Refresh strategy" className="grid gap-2 sm:grid-cols-2">
                    {(
                      [
                        { value: 'full', title: 'Full Refresh', text: 'Replace everything on each refresh.' },
                        {
                          value: 'semi',
                          title: 'Semi Refresh',
                          text: 'Add new or changed rows using an incremental key.'
                        }
                      ] as const
                    ).map((option) => (
                      <button
                        key={option.value}
                        type="button"
                        role="radio"
                        aria-checked={strategy === option.value}
                        onClick={() => setStrategy(option.value)}
                        className={clsx(
                          'rounded-lg border bg-white px-3 py-2.5 text-left',
                          strategy === option.value ? 'border-blue-600 ring-1 ring-blue-600' : 'border-gray-200'
                        )}
                      >
                        <span className="block text-sm font-semibold text-gray-900">{option.title}</span>
                        <span className="block text-xs text-gray-500">{option.text}</span>
                      </button>
                    ))}
                  </div>

                  {semi && (
                    <>
                      <div>
                        <FieldLabel htmlFor="save-dataset-key">Incremental key</FieldLabel>
                        <Select
                          id="save-dataset-key"
                          value={incrementalKey}
                          options={columnOptions}
                          placeholder={checking ? 'Reading the columns…' : 'Pick a column'}
                          onChange={(value) => {
                            setIncrementalKey(value);
                            setErrors((current) => ({ ...current, incrementalKey: '' }));
                          }}
                          className="!h-10 !text-sm"
                        />
                        {errors.incrementalKey && <FieldError>{errors.incrementalKey}</FieldError>}
                      </div>
                      <div>
                        <FieldLabel>Unique key columns</FieldLabel>
                        <div role="group" aria-label="Unique key columns" className="flex flex-wrap gap-1.5">
                          {columns.map((column) => {
                            const on = keyColumns.includes(column);
                            return (
                              <button
                                key={column}
                                type="button"
                                aria-pressed={on}
                                onClick={() =>
                                  setKeyColumns((current) =>
                                    on ? current.filter((item) => item !== column) : [...current, column]
                                  )
                                }
                                className={clsx(
                                  'h-7 rounded-full border px-2.5 font-mono text-xs',
                                  on
                                    ? 'border-blue-600 bg-blue-50 text-blue-800'
                                    : 'border-gray-300 bg-white text-gray-700'
                                )}
                              >
                                {column}
                              </button>
                            );
                          })}
                        </div>
                        <p className="mt-1.5 text-xs text-gray-500">
                          Rows with the same key are replaced instead of added.
                        </p>
                        {errors.keyColumns && <FieldError>{errors.keyColumns}</FieldError>}
                      </div>
                    </>
                  )}

                  <div className="sm:w-1/2">
                    <FieldLabel htmlFor="save-dataset-refresh">Refresh</FieldLabel>
                    <Select
                      id="save-dataset-refresh"
                      value={refresh}
                      options={REFRESH_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
                      onChange={(value) => isRefresh(value) && setRefresh(value)}
                      className="!h-10 !text-sm"
                    />
                  </div>
                </div>
              )}

              {checking && !semi && (
                <p className="flex items-center gap-2 text-xs text-gray-500">
                  <Spinner className="h-3 w-3" /> Checking the query…
                </p>
              )}
              {sqlError && (
                <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {sqlError}
                </p>
              )}
            </div>
          </div>
          <div className="flex flex-none items-center justify-between gap-3 px-6 pt-4 pb-6">
            <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={!ready} loading={saving}>
              {saving ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
