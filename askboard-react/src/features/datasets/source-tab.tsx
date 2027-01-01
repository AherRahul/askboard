/**
 * The Source tab (plan 03, 3.15): the query mode, an imported dataset's settings and import status,
 * and the source itself: the SQL (editable with datasets.manage), the table, or the Python editor run.
 * Every change goes into the page's draft and is saved through the unsaved bar.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Copy, CloudDownload, ExternalLink, RefreshCw, TriangleAlert, Zap } from 'lucide-react';
import { lazy, ReactElement, ReactNode, Suspense, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { formatBytes, formatCreated, timeAgo } from '../databases/databases-logic';
import BreakingDialog from './breaking-dialog';
import { Dataset, DATASETS_KEY, refreshImport, syncColumns } from './datasets-api';
import {
  DAYS,
  IDraft,
  IReport,
  isImporting,
  isRefresh,
  readReport,
  REFRESH_OPTIONS,
  syncText,
  TIMES
} from './datasets-logic';
import { ChoiceCard, LABEL } from './dataset-visuals';

const SqlEditor = lazy(() => import('../sqllab/sql-editor'));

const NONE = '__none__';

interface ISourceTabProps {
  dataset: Dataset;
  draft: IDraft;
  onDraft: (patch: Partial<IDraft>) => void;
  errors: Record<string, string>;
  canManage: boolean;
  /** The dataset's own (not calculated) columns, for the import keys. */
  columns: string[];
  /** A sync from the drift warning finished: show the Columns tab. */
  onSynced: () => void;
}

export function Card({
  title,
  subtitle,
  aside,
  children,
  className
}: {
  title: string;
  subtitle?: ReactNode;
  aside?: ReactNode;
  children?: ReactNode;
  className?: string;
}): ReactElement {
  return (
    <section className={clsx('rounded-xl border border-gray-200 bg-white p-5', className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-base font-bold text-gray-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-gray-500">{subtitle}</p>}
        </div>
        {aside && <div className="flex flex-none flex-wrap items-center gap-2">{aside}</div>}
      </div>
      {children && <div className="mt-4">{children}</div>}
    </section>
  );
}

function Field({
  id,
  label,
  error,
  children
}: {
  id?: string;
  label: string;
  error?: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className={clsx(LABEL, 'mb-1.5 block')}>
        {label}
      </label>
      {children}
      {error && <FieldError>{error}</FieldError>}
    </div>
  );
}

/** `SELECT *` / `FROM schema.table`, quoting a name only when it needs it. */
function generatedSql(dataset: Dataset): string {
  const quote = (name: string): string =>
    /^[A-Za-z_][A-Za-z0-9_]*$/.test(name) ? name : `"${name.replace(/"/g, '""')}"`;
  const table = dataset.table_name ?? '';
  const from = dataset.schema_name ? `${quote(dataset.schema_name)}.${quote(table)}` : quote(table);
  return `SELECT *\nFROM ${from}`;
}

function copy(text: string): void {
  void navigator.clipboard
    .writeText(text)
    .then(() => toast.success('Query copied'))
    .catch(() => toast.error("Couldn't copy the query."));
}

// ── Import settings ─────────────────────────────────────────────────────────────────────────────

function ImportSettings({ dataset, draft, onDraft, errors, canManage, columns }: ISourceTabProps): ReactElement {
  const queryClient = useQueryClient();
  const [starting, setStarting] = useState(false);
  const importing = isImporting(dataset);
  const latest = dataset.latest_import;
  const columnOptions = [{ value: NONE, label: 'None' }, ...columns.map((name) => ({ value: name, label: name }))];
  const savedAsImport = dataset.query_mode === 'import';

  const refreshNow = (): void => {
    setStarting(true);
    refreshImport(dataset.id)
      .then(() => toast.success('Import started'))
      .catch((error: unknown) => toast.error(error))
      .finally(() => {
        setStarting(false);
        void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
      });
  };

  let status: ReactNode = 'Not imported yet';
  if (dataset.import_status === 'failed') {
    status = <span className="text-red-600">Last import failed: {dataset.import_error ?? 'unknown error'}</span>;
  } else if (importing) {
    status = 'Importing…';
  } else if (dataset.imported_at) {
    status = `Last import ${timeAgo(dataset.imported_at, Date.now())} · ${dataset.imported_row_count.toLocaleString()} rows · ${formatBytes(dataset.imported_bytes)}`;
  }

  return (
    <Card
      title="Import settings"
      subtitle="How the snapshot is stored and refreshed."
      aside={
        canManage &&
        savedAsImport && (
          <Button variant="outline" size="sm" onClick={refreshNow} disabled={importing} loading={starting}>
            {!starting && <RefreshCw className={clsx('h-4 w-4', importing && 'animate-spin')} aria-hidden />}
            {importing ? 'Importing…' : 'Refresh now'}
          </Button>
        )
      }
    >
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field id="source-refresh" label="Refresh" error={errors.refresh_schedule || errors.schedule}>
          <Select
            id="source-refresh"
            value={draft.refresh_schedule}
            options={REFRESH_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
            onChange={(value) => isRefresh(value) && onDraft({ refresh_schedule: value })}
            disabled={!canManage}
            className="!h-10 !text-sm"
          />
        </Field>
        {(draft.refresh_schedule === 'daily' || draft.refresh_schedule === 'weekly') && (
          <Field id="source-time" label={`Time (${dataset.schedule.timezone})`}>
            <Select
              id="source-time"
              value={draft.schedule_time}
              options={TIMES}
              onChange={(value) => onDraft({ schedule_time: value })}
              disabled={!canManage}
              className="!h-10 !text-sm"
            />
          </Field>
        )}
        {draft.refresh_schedule === 'weekly' && (
          <Field id="source-day" label="Day">
            <Select
              id="source-day"
              value={draft.schedule_day}
              options={DAYS}
              onChange={(value) => onDraft({ schedule_day: value })}
              disabled={!canManage}
              className="!h-10 !text-sm"
            />
          </Field>
        )}
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field id="source-key" label="Incremental key" error={errors.import_incremental_key}>
          <Select
            id="source-key"
            value={draft.import_incremental_key || NONE}
            options={columnOptions}
            onChange={(value) =>
              onDraft({
                import_incremental_key: value === NONE ? '' : value,
                ...(value === NONE ? { import_key_columns: [] } : {})
              })
            }
            disabled={!canManage}
            className="!h-10 !text-sm"
          />
        </Field>
        <Field id="source-partition" label="Partition column" error={errors.import_partition_column}>
          <Select
            id="source-partition"
            value={draft.import_partition_column || NONE}
            options={columnOptions}
            onChange={(value) => onDraft({ import_partition_column: value === NONE ? '' : value })}
            disabled={!canManage}
            className="!h-10 !text-sm"
          />
        </Field>
      </div>

      {draft.import_incremental_key && (
        <div className="mt-4">
          <p className={clsx(LABEL, 'mb-1.5')}>Unique key columns</p>
          <div role="group" aria-label="Unique key columns" className="flex flex-wrap gap-1.5">
            {columns.map((column) => {
              const on = draft.import_key_columns.includes(column);
              return (
                <button
                  key={column}
                  type="button"
                  aria-pressed={on}
                  disabled={!canManage}
                  onClick={() =>
                    onDraft({
                      import_key_columns: on
                        ? draft.import_key_columns.filter((item) => item !== column)
                        : [...draft.import_key_columns, column]
                    })
                  }
                  className={clsx(
                    'h-7 rounded-full border px-2.5 font-mono text-xs disabled:cursor-not-allowed',
                    on ? 'border-blue-600 bg-blue-50 text-blue-800' : 'border-gray-300 bg-white text-gray-700'
                  )}
                >
                  {column}
                </button>
              );
            })}
          </div>
          <p className="mt-1.5 text-xs text-gray-500">
            Optional. Rows with the same key are replaced instead of added.
          </p>
          {errors.import_key_columns && <FieldError>{errors.import_key_columns}</FieldError>}
        </div>
      )}

      {savedAsImport && (
        <div className="mt-5 space-y-1 border-t border-gray-100 pt-4 text-sm text-gray-600">
          <p>{status}</p>
          {latest?.status === 'failed' && latest.error && dataset.import_status !== 'failed' && (
            <p className="text-red-600">Last import failed: {latest.error}</p>
          )}
          {dataset.next_refresh_at && <p>Next refresh {formatCreated(dataset.next_refresh_at)}</p>}
        </div>
      )}
    </Card>
  );
}

// ── Drift: the source changed under the dataset (an import or a replaced file found it) ─────────

function DriftWarning({ dataset, canManage, onSynced }: ISourceTabProps): ReactElement | null {
  const queryClient = useQueryClient();
  const [syncing, setSyncing] = useState(false);
  const [breaking, setBreaking] = useState<IReport | null>(null);
  // Each entry is the sync report of the change that was found.
  const reports = dataset.import_schema_drift.map((item) => readReport((item ?? {}) as Record<string, unknown>));
  if (reports.length === 0) return null;
  const added = reports.reduce((sum, report) => sum + report.added.length, 0);
  const removed = reports.reduce((sum, report) => sum + report.removed.length, 0);
  const lead = dataset.query_mode === 'import' ? 'The source changed since the last import' : 'The source changed';

  const sync = (confirm: boolean): void => {
    setSyncing(true);
    syncColumns(dataset.id, confirm)
      .then((reply) => {
        const report = readReport(reply);
        if (reply.breaking && !reply.applied) {
          setBreaking(report);
          return;
        }
        setBreaking(null);
        toast.success(syncText(report));
        void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
        onSynced();
      })
      .catch((error: unknown) => toast.error(error))
      .finally(() => setSyncing(false));
  };

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <p className="flex items-center gap-2">
        <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
        {lead}: {added} column{added === 1 ? '' : 's'} added, {removed} removed.
      </p>
      {canManage && (
        <Button variant="outline" size="sm" onClick={() => sync(false)} loading={syncing}>
          Sync columns
        </Button>
      )}
      <BreakingDialog
        report={breaking}
        action="sync"
        busy={syncing}
        onCancel={() => setBreaking(null)}
        onConfirm={() => sync(true)}
      />
    </div>
  );
}

// ── The tab ─────────────────────────────────────────────────────────────────────────────────────

export default function SourceTab(props: ISourceTabProps): ReactElement {
  const { dataset, draft, onDraft, errors, canManage } = props;
  const navigate = useNavigate();
  const { can } = useSession();
  const python = dataset.source_type === 'python';

  return (
    <div className="space-y-4">
      <DriftWarning {...props} />
      <Card
        title="Query mode"
        subtitle="Query the connection live, or import a snapshot that charts query with DuckDB."
      >
        <div role="radiogroup" aria-label="Query mode" className="grid gap-3 sm:grid-cols-2">
          <ChoiceCard
            icon={Zap}
            title="Direct query"
            description="Each chart queries the database as it loads; results can be cached."
            selected={draft.query_mode === 'direct_query'}
            onSelect={() => onDraft({ query_mode: 'direct_query' })}
            disabled={!canManage || python}
          />
          <ChoiceCard
            icon={CloudDownload}
            title="Import query"
            description="The data is copied into a Parquet file, and charts query that file with DuckDB."
            selected={draft.query_mode === 'import'}
            onSelect={() => onDraft({ query_mode: 'import' })}
            disabled={!canManage}
          />
        </div>
        {errors.query_mode && <FieldError>{errors.query_mode}</FieldError>}
      </Card>

      {draft.query_mode === 'import' && <ImportSettings {...props} />}

      {dataset.source_type === 'sql' && (
        <Card
          title="SQL query"
          subtitle="A virtual view: charts use whatever this query returns."
          aside={
            <>
              {can('sqllab.execute') && (
                <Button variant="outline" size="sm" onClick={() => navigate(`/app/sqllab?dataset=${dataset.id}`)}>
                  <ExternalLink className="h-4 w-4" aria-hidden />
                  Open in SQL editor
                </Button>
              )}
              <Button variant="ghost" size="sm" onClick={() => copy(draft.sql_text)}>
                <Copy className="h-4 w-4" aria-hidden />
                Copy query
              </Button>
            </>
          }
        >
          <div
            className={clsx(
              'h-[17.5rem] overflow-hidden rounded-lg border bg-white',
              errors.sql_text ? 'border-red-500' : 'border-gray-300'
            )}
          >
            <Suspense
              fallback={
                <div className="grid h-full place-items-center">
                  <Spinner className="h-5 w-5 text-blue-600" />
                </div>
              }
            >
              <SqlEditor
                path={`datasets/${dataset.id}.sql`}
                value={draft.sql_text}
                onChange={(value) => onDraft({ sql_text: value })}
                ariaLabel="SQL of the dataset"
                readOnly={!canManage}
              />
            </Suspense>
          </div>
          {errors.sql_text && <FieldError>{errors.sql_text}</FieldError>}
        </Card>
      )}

      {dataset.source_type === 'table' && (
        <Card
          title="Table"
          subtitle="Charts read this table as it is."
          aside={
            <Button variant="ghost" size="sm" onClick={() => copy(generatedSql(dataset))}>
              <Copy className="h-4 w-4" aria-hidden />
              Copy query
            </Button>
          }
        >
          <div className="grid gap-4 sm:grid-cols-2">
            {(
              [
                ['Schema', dataset.schema_name ?? ''],
                ['Table', dataset.table_name ?? '']
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <p className={clsx(LABEL, 'mb-1.5')}>{label}</p>
                <p className="flex h-10 items-center truncate rounded-md border border-gray-200 bg-gray-50 px-3 font-mono text-sm text-gray-800">
                  {value || '-'}
                </p>
              </div>
            ))}
          </div>
          <div className="mt-4 h-[6.5rem] overflow-hidden rounded-lg border border-gray-300 bg-white">
            <Suspense fallback={null}>
              <SqlEditor
                path={`datasets/${dataset.id}-table.sql`}
                value={generatedSql(dataset)}
                onChange={() => undefined}
                ariaLabel="SQL the dataset runs"
                readOnly
              />
            </Suspense>
          </div>
        </Card>
      )}

      {python && (
        <Card
          title="Python editor result"
          subtitle="A snapshot of a Python editor run. Run the script again in the Python editor and save to update it."
          aside={
            <Button variant="outline" size="sm" onClick={() => navigate('/app/pythonlab')}>
              Open in Python editor
            </Button>
          }
        />
      )}
    </div>
  );
}
