/**
 * The Metrics tab (plan 03, 3.19): named aggregations every chart on the dataset can use.
 *
 * "Add metric" posts a starter metric (new_metric = COUNT(*)) and puts the cursor in its KEY.
 * Each field saves itself 800 ms after the last key; a key that breaks the rule, or a formula the
 * server can't read, is shown in red under the row and not kept. Delete asks in a small popover.
 */
import { useQueryClient, UseQueryResult } from '@tanstack/react-query';
import clsx from 'clsx';
import { ChartColumn, Plus, Trash2 } from 'lucide-react';
import { ReactElement, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { createMetric, Dataset, datasetKeys, deleteMetric, Metric, patchMetric } from './datasets-api';
import { metricKeyError } from './datasets-logic';
import { LABEL } from './dataset-visuals';
import { Card } from './source-tab';

const AUTOSAVE_MS = 800;

type Field = 'metric_name' | 'label' | 'expression';

function MetricRow({
  dataset,
  metric,
  otherKeys,
  canManage,
  focusKey,
  onFocused
}: {
  dataset: Dataset;
  metric: Metric;
  otherKeys: string[];
  canManage: boolean;
  /** Just added: put the cursor in KEY with its text selected. */
  focusKey: boolean;
  onFocused: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [values, setValues] = useState<Record<Field, string>>({
    metric_name: metric.metric_name,
    label: metric.label,
    expression: metric.expression
  });
  const [error, setError] = useState<{ field: Field; message: string } | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const keyRef = useRef<HTMLInputElement>(null);
  const pending = useRef<Partial<Record<Field, string>>>({});
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (!focusKey) return;
    keyRef.current?.focus();
    keyRef.current?.select();
    onFocused();
  }, [focusKey, onFocused]);

  const send = async (): Promise<void> => {
    const body = pending.current;
    pending.current = {};
    if (Object.keys(body).length === 0) return;
    try {
      const next = await patchMetric(dataset.id, metric.id, body);
      queryClient.setQueryData<Metric[]>(datasetKeys.metrics(dataset.id), (list) =>
        list?.map((item) => (item.id === next.id ? next : item))
      );
    } catch (failure) {
      if (failure instanceof ApiError) {
        const field = (Object.keys(failure.fields)[0] as Field | undefined) ?? (Object.keys(body)[0] as Field);
        setError({ field, message: failure.fields[field] ?? failure.message });
      } else {
        toast.error(failure);
      }
    }
  };

  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
      void send();
    },
    // Sends what waits when the row goes away; `send` reads refs only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  const change = (field: Field, value: string): void => {
    setValues((current) => ({ ...current, [field]: value }));
    const problem =
      field === 'metric_name'
        ? metricKeyError(value, otherKeys)
        : value.trim() === ''
          ? field === 'label'
            ? 'Give the metric a label.'
            : 'Write a formula.'
          : null;
    if (problem) {
      setError({ field, message: problem });
      delete pending.current[field];
      window.clearTimeout(timer.current);
      return;
    }
    setError((current) => (current?.field === field ? null : current));
    pending.current = { ...pending.current, [field]: value.trim() };
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void send(), AUTOSAVE_MS);
  };

  const remove = (): void => {
    setDeleting(true);
    deleteMetric(dataset.id, metric.id)
      .then(() => {
        toast.success('Metric deleted');
        setConfirmOpen(false);
        void queryClient.invalidateQueries({ queryKey: datasetKeys.metrics(dataset.id) });
      })
      .catch((failure: unknown) => toast.error(failure))
      .finally(() => setDeleting(false));
  };

  const input = (field: Field, mono: boolean, label: string): ReactElement =>
    canManage ? (
      <input
        ref={field === 'metric_name' ? keyRef : undefined}
        aria-label={label}
        value={values[field]}
        onChange={(event) => change(field, event.target.value)}
        aria-invalid={error?.field === field || undefined}
        className={clsx('h-9 w-full text-sm', mono && 'font-mono', error?.field === field && '!border-red-500')}
      />
    ) : (
      <span className={clsx('block truncate text-sm text-gray-900', mono && 'font-mono')}>{values[field]}</span>
    );

  return (
    <div className="border-t border-gray-100 px-3 py-2 first:border-t-0">
      <div className="grid grid-cols-[11.25rem_12.5rem_1fr_2.5rem] items-center gap-2">
        {input('metric_name', true, `Key of ${metric.metric_name}`)}
        {input('label', false, `Label of ${metric.metric_name}`)}
        {input('expression', true, `Formula of ${metric.metric_name}`)}
        {canManage ? (
          <Popover open={confirmOpen} onOpenChange={setConfirmOpen}>
            <PopoverTrigger asChild>
              <button
                type="button"
                aria-label={`Delete ${metric.metric_name}`}
                className="grid h-9 w-9 place-items-center rounded-md text-red-600 hover:bg-red-50"
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </button>
            </PopoverTrigger>
            <PopoverContent className="w-[17.5rem] p-4">
              <p className="text-sm text-gray-800">Delete this metric? Charts that use it will show an error.</p>
              <div className="mt-3 flex justify-end gap-2">
                <Button variant="soft" size="sm" onClick={() => setConfirmOpen(false)} disabled={deleting}>
                  Cancel
                </Button>
                <Button variant="danger" size="sm" onClick={remove} loading={deleting}>
                  Delete
                </Button>
              </div>
            </PopoverContent>
          </Popover>
        ) : (
          <span />
        )}
      </div>
      {error && <p className="mt-1 text-xs text-red-600">{error.message}</p>}
    </div>
  );
}

export default function MetricsTab({
  dataset,
  query,
  canManage
}: {
  dataset: Dataset;
  query: UseQueryResult<Metric[]>;
  canManage: boolean;
}): ReactElement {
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [focusId, setFocusId] = useState<number | null>(null);
  const metrics = query.data ?? [];

  const add = (): void => {
    setAdding(true);
    createMetric(dataset.id)
      .then(async (metric) => {
        toast.success('Metric added');
        await queryClient.invalidateQueries({ queryKey: datasetKeys.metrics(dataset.id) });
        setFocusId(metric.id);
      })
      .catch((failure: unknown) => toast.error(failure))
      .finally(() => setAdding(false));
  };

  const addButton = (variant: 'primary' | 'outline') =>
    canManage && (
      <Button variant={variant} size="sm" onClick={add} loading={adding}>
        {!adding && <Plus className="h-4 w-4" aria-hidden />}
        Add metric
      </Button>
    );

  return (
    <Card
      title="Metrics"
      subtitle="Named measures that any chart on this dataset can use. Write them in Power BI style, for example SUM([revenue]), DIVIDE(SUM([margin]), SUM([revenue])) or DISTINCTCOUNT([order_id])."
      aside={metrics.length > 0 && addButton('primary')}
    >
      {query.isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : query.isError ? (
        <p className="text-sm text-red-600">{query.error.message}</p>
      ) : metrics.length === 0 ? (
        <div className="flex flex-col items-center rounded-xl border border-dashed border-gray-300 p-4 py-8 text-center">
          <ChartColumn className="h-8 w-8 text-gray-400" aria-hidden />
          <p className="mt-2 text-sm font-bold text-gray-900">No metrics yet</p>
          <p className="mt-0.5 text-sm text-gray-500">Add one so charts get an aggregation that&apos;s already defined.</p>
          {canManage && <div className="mt-4">{addButton('outline')}</div>}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-gray-200">
          <div className="min-w-[42rem]">
            <div className={clsx('grid grid-cols-[11.25rem_12.5rem_1fr_2.5rem] gap-2 bg-gray-50 px-3 py-2', LABEL)}>
              <span>Key</span>
              <span>Label</span>
              <span>Formula</span>
              <span />
            </div>
            {metrics.map((metric) => (
              <MetricRow
                key={metric.id}
                dataset={dataset}
                metric={metric}
                otherKeys={metrics.filter((item) => item.id !== metric.id).map((item) => item.metric_name)}
                canManage={canManage}
                focusKey={focusId === metric.id}
                onFocused={() => setFocusId(null)}
              />
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
