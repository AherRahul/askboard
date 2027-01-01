/**
 * One dataset, /app/datasets/:id (plan 03, 3.14 to 3.25): the header with its chips, Create chart and
 * Delete, then six tabs chosen by `?tab=` (the Source tab has none).
 *
 * Source and Settings edit one draft. Any change shows the unsaved bar; Save changes sends only what
 * changed (PATCH). When a new source would break charts or formulas the server answers 409
 * breaking_change and the breaking-change dialog lists what would break; "Save anyway" resends with
 * confirm_breaking. Columns and metrics save themselves. Without datasets.manage the page is read-only
 * and says so.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ChartColumn,
  ChevronRight,
  Code,
  Columns3,
  Eye,
  Info,
  LucideIcon,
  SearchX,
  SlidersHorizontal,
  Trash2,
  Waypoints
} from 'lucide-react';
import { ReactElement, ReactNode, useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { LeaveDialog, UnsavedChangesBar, useLeaveGuard } from '../../shared/ui/unsaved';
import { useSession } from '../session/session';
import BreakingDialog from './breaking-dialog';
import ColumnsTab from './columns-tab';
import {
  Dataset,
  DATASETS_KEY,
  datasetKeys,
  patchDataset,
  useColumns,
  useDataset,
  useDependencies,
  useMetrics
} from './datasets-api';
import {
  draftErrors,
  draftFrom,
  IDraft,
  IReport,
  isDirty,
  kindOf,
  modeText,
  patchFrom,
  readReport,
  SOURCE_FIELDS,
  sourceText,
  statusOf,
  usedByCount
} from './datasets-logic';
import { DatasetIcon, StatusBadge } from './dataset-visuals';
import DeleteDatasetDialog from './delete-dataset-dialog';
import MetricsTab from './metrics-tab';
import PreviewTab from './preview-tab';
import SettingsTab from './settings-tab';
import SourceTab from './source-tab';
import UsedByTab from './used-by-tab';

type Tab = 'source' | 'columns' | 'metrics' | 'preview' | 'settings' | 'usage';

const TABS: { value: Tab; label: string; icon: LucideIcon }[] = [
  { value: 'source', label: 'Source', icon: Code },
  { value: 'columns', label: 'Columns', icon: Columns3 },
  { value: 'metrics', label: 'Metrics', icon: ChartColumn },
  { value: 'preview', label: 'Preview', icon: Eye },
  { value: 'settings', label: 'Settings', icon: SlidersHorizontal },
  { value: 'usage', label: 'Used by', icon: Waypoints }
];

function tabFrom(value: string | null): Tab {
  return TABS.some((tab) => tab.value === value) ? (value as Tab) : 'source';
}

function Chip({ children }: { children: ReactNode }): ReactElement {
  return (
    <span className="inline-flex h-6 max-w-[16rem] items-center truncate rounded-full border border-gray-300 px-2.5 text-[0.6875rem] font-semibold text-gray-700">
      {children}
    </span>
  );
}

function NotFoundState(): ReactElement {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-20 text-center">
      <span className="grid h-14 w-14 place-items-center rounded-full bg-gray-100 text-gray-600">
        <SearchX className="h-6 w-6" aria-hidden />
      </span>
      <h1 className="mt-5 text-2xl font-bold text-gray-900">Dataset not found</h1>
      <p className="mt-2 text-sm text-gray-500">This dataset doesn&apos;t exist or you can&apos;t see it.</p>
      <Link
        to="/app/datasets"
        className="mt-6 inline-flex h-10 items-center rounded-md bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
      >
        Back to datasets
      </Link>
    </div>
  );
}

export default function DatasetPage(): ReactElement {
  const params = useParams();
  const id = Number(params.id);
  if (!Number.isInteger(id) || id <= 0) return <NotFoundState />;
  // A new id is a new page: its draft and dialogs start over.
  return <DatasetView key={id} id={id} />;
}

function DatasetView({ id }: { id: number }): ReactElement {
  const { can } = useSession();
  const canManage = can('datasets.manage');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useSearchParams();
  const tab = tabFrom(search.get('tab'));

  const datasetQuery = useDataset(id);
  const columnsQuery = useColumns(id);
  const metricsQuery = useMetrics(id);
  const dependenciesQuery = useDependencies(id);
  const dataset = datasetQuery.data;

  // ── The Source and Settings draft ─────────────────────────────────────────────────────────

  const [saved, setSaved] = useState<IDraft | null>(null);
  const [draft, setDraft] = useState<IDraft | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [breaking, setBreaking] = useState<IReport | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleted, setDeleted] = useState(false);

  // A newer copy of the dataset (a save, an import finishing) becomes the saved state; the draft
  // follows it unless the person has changes of their own.
  const savedRef = useRef<IDraft | null>(null);
  useEffect(() => {
    if (!dataset) return;
    const next = draftFrom(dataset);
    const previous = savedRef.current;
    savedRef.current = next;
    setSaved(next);
    setDraft((current) => (current === null || previous === null || !isDirty(previous, current) ? next : current));
  }, [dataset]);

  // After a delete, leave once the guard has heard the page is gone.
  useEffect(() => {
    if (deleted) navigate('/app/datasets', { replace: true });
  }, [deleted, navigate]);

  const dirty = canManage && saved !== null && draft !== null && isDirty(saved, draft);
  const blocker = useLeaveGuard(dirty && !deleted);

  const changeDraft = useCallback((patch: Partial<IDraft>) => {
    setDraft((current) => (current ? { ...current, ...patch } : current));
    setErrors((current) => {
      const keys = Object.keys(patch);
      if (!Object.keys(current).some((key) => keys.some((changed) => key === changed || key.endsWith(`.${changed}`)))) {
        return current;
      }
      const copy = { ...current };
      for (const key of Object.keys(copy)) {
        if (keys.some((changed) => key === changed || key.endsWith(`.${changed}`))) delete copy[key];
      }
      return copy;
    });
  }, []);

  const chooseTab = useCallback(
    (next: Tab) => {
      setSearch(
        (current) => {
          const copy = new URLSearchParams(current);
          if (next === 'source') copy.delete('tab');
          else copy.set('tab', next);
          return copy;
        },
        { replace: true }
      );
    },
    [setSearch]
  );

  const showErrors = useCallback(
    (fields: Record<string, string>) => {
      setErrors(fields);
      const onSource = Object.keys(fields).some((key) => SOURCE_FIELDS.includes(key));
      chooseTab(onSource ? 'source' : 'settings');
    },
    [chooseTab]
  );

  const save = useCallback(
    async (confirm = false): Promise<void> => {
      if (!saved || !draft || saving) return;
      const found = draftErrors(draft);
      if (Object.keys(found).length > 0) {
        showErrors(found);
        return;
      }
      setSaving(true);
      try {
        const body = { ...patchFrom(saved, draft), confirm_breaking: confirm };
        const next = await patchDataset(id, body);
        setBreaking(null);
        savedRef.current = draftFrom(next);
        setSaved(savedRef.current);
        setDraft(savedRef.current);
        queryClient.setQueryData<Dataset>(datasetKeys.one(id), next);
        setErrors({});
        toast.success('Dataset saved');
        void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
      } catch (failure) {
        if (failure instanceof ApiError && failure.code === 'breaking_change') {
          setBreaking(readReport(failure.details));
        } else if (failure instanceof ApiError && Object.keys(failure.fields).length > 0) {
          setBreaking(null);
          showErrors(failure.fields);
        } else {
          setBreaking(null);
          toast.error(failure);
        }
      } finally {
        setSaving(false);
      }
    },
    [draft, id, queryClient, saved, saving, showErrors]
  );

  const discard = (): void => {
    setDraft(saved);
    setErrors({});
  };

  // Ctrl+S / Cmd+S saves Source and Settings changes (and keeps the browser's save dialog away).
  useEffect(() => {
    if (!dirty) return;
    const onKey = (event: KeyboardEvent): void => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        void save();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [dirty, save]);

  // ── Loading and errors ────────────────────────────────────────────────────────────────────

  if (datasetQuery.isError) {
    const error = datasetQuery.error;
    if (error instanceof ApiError && (error.status === 404 || error.status === 403)) return <NotFoundState />;
    return (
      <div
        role="alert"
        className="mx-auto max-w-[87.5rem] rounded-2xl border border-red-200 bg-white px-5 py-4 text-sm"
      >
        <p className="font-semibold text-red-700">Couldn&apos;t load this dataset.</p>
        <p className="mt-1 text-gray-700">{error.message}</p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => void datasetQuery.refetch()}>
          Try again
        </Button>
      </div>
    );
  }

  if (!dataset || !draft || !saved) {
    return (
      <div className="mx-auto max-w-[87.5rem] space-y-4" aria-busy>
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-11 w-96" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  const columns = columnsQuery.data ?? [];
  const usage = dependenciesQuery.data ? usedByCount(dependenciesQuery.data) : null;
  const sourceColumns = columns.filter((column) => !column.is_calculated).map((column) => column.column_name);

  return (
    <div className={clsx('mx-auto max-w-[87.5rem]', dirty && 'pb-20')}>
      <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-sm text-gray-500">
        <Link to="/app/datasets" className="hover:text-gray-900 hover:underline">
          Datasets
        </Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden />
        <span className="max-w-[24rem] truncate text-gray-700">{dataset.name}</span>
      </nav>

      <header className="mt-3 flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3.5">
          <DatasetIcon kind={kindOf(dataset)} size="lg" />
          <div className="min-w-0">
            <Tooltip label={dataset.name} side="bottom">
              <h1 className="max-w-[24.375rem] truncate text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:max-w-[36rem]">
                {dataset.name}
              </h1>
            </Tooltip>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              {dataset.connection_name &&
                (can('databases.read') && dataset.connection_id !== null ? (
                  <Link to={`/app/databases?highlight=${dataset.connection_id}`} className="hover:opacity-80">
                    <Chip>{dataset.connection_name}</Chip>
                  </Link>
                ) : (
                  <Chip>{dataset.connection_name}</Chip>
                ))}
              <Chip>{sourceText(dataset)}</Chip>
              <Chip>{modeText(dataset.query_mode)}</Chip>
              <StatusBadge status={statusOf(dataset)} error={dataset.import_error} />
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button onClick={() => navigate(`/app/charts/new/edit?chart_type=table&dataset_id=${dataset.id}`)}>
            <ChartColumn className="h-4 w-4" aria-hidden />
            Create chart
          </Button>
          {canManage && (
            <Tooltip label="Delete dataset" side="bottom">
              <button
                type="button"
                aria-label="Delete dataset"
                onClick={() => setDeleteOpen(true)}
                className="grid h-10 w-10 place-items-center rounded-md border border-gray-200 bg-white text-red-600 hover:bg-red-50"
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </button>
            </Tooltip>
          )}
        </div>
      </header>

      {!canManage && (
        <p className="mt-4 flex items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 px-4 py-2.5 text-sm text-gray-700">
          <Info className="h-4 w-4 flex-none text-gray-500" aria-hidden />
          You can view this dataset but not change it. Changing datasets needs the Manage datasets permission.
        </p>
      )}

      <div
        role="tablist"
        aria-label="Dataset"
        className="no-scrollbar mt-6 flex gap-1 overflow-x-auto border-b border-gray-200"
      >
        {TABS.map((item) => {
          const active = tab === item.value;
          const Icon = item.icon;
          const badge = item.value === 'columns' ? columns.length || null : item.value === 'usage' ? usage : null;
          return (
            <button
              key={item.value}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => chooseTab(item.value)}
              className={clsx(
                '-mb-px flex flex-none items-center gap-2 rounded-t-md border-b-2 px-3.5 py-3 text-[0.8125rem] font-bold tracking-[0.06em] uppercase transition-colors',
                active
                  ? 'border-blue-600 text-gray-900'
                  : 'border-transparent text-gray-500 hover:bg-slate-100 hover:text-gray-800'
              )}
            >
              <Icon className="h-4 w-4" aria-hidden />
              {item.label}
              {badge !== null && badge > 0 && (
                <span className="rounded-full bg-blue-50 px-1.5 py-px text-[0.6875rem] font-bold text-blue-700">
                  {badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="mt-6">
        {tab === 'source' && (
          <SourceTab
            dataset={dataset}
            draft={draft}
            onDraft={changeDraft}
            errors={errors}
            canManage={canManage}
            columns={sourceColumns}
            onSynced={() => chooseTab('columns')}
          />
        )}
        {tab === 'columns' && <ColumnsTab dataset={dataset} query={columnsQuery} canManage={canManage} />}
        {tab === 'metrics' && <MetricsTab dataset={dataset} query={metricsQuery} canManage={canManage} />}
        {tab === 'preview' && <PreviewTab dataset={dataset} />}
        {tab === 'settings' && (
          <SettingsTab dataset={dataset} draft={draft} onDraft={changeDraft} errors={errors} canManage={canManage} />
        )}
        {tab === 'usage' && <UsedByTab query={dependenciesQuery} />}
      </div>

      {dirty && <UnsavedChangesBar bar={{ dirty, saving, onSave: () => void save(), onDiscard: discard }} />}
      <LeaveDialog blocker={blocker} />
      <BreakingDialog
        report={breaking}
        action="save"
        busy={saving}
        onCancel={() => setBreaking(null)}
        onConfirm={() => void save(true)}
      />
      <DeleteDatasetDialog
        dataset={deleteOpen ? dataset : null}
        onClose={() => setDeleteOpen(false)}
        onDeleted={() => {
          setDeleteOpen(false);
          setDeleted(true);
        }}
      />
    </div>
  );
}
