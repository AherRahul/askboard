/**
 * The Datasets pages' calls (plan 03, section 6): the list and its counts, one dataset with its
 * columns, metrics, dependencies and preview, and the changes to each.
 *
 * Every key starts with DATASETS_KEY, so one invalidation refreshes the list, the counts and any open
 * dataset after a change.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { IListFilters, PAGE_SIZE } from './datasets-logic';

export type DatasetItem = Schemas['DatasetItem'];
export type Dataset = Schemas['DatasetDetail'];
export type DatasetColumn = Schemas['DatasetColumnOut'];
export type Metric = Schemas['MetricOut'];
export type SyncReport = Schemas['SyncReport'];
export type Dependencies = Schemas['Dependencies'];
export type Preview = Schemas['PreviewOut'];
export type Validation = Schemas['ValidateOut'];
export type DatasetIn = Schemas['DatasetIn'];
export type DatasetPatch = Schemas['DatasetPatch'];
export type DatasetStats = Schemas['DatasetStatsOut'];

export const DATASETS_KEY = ['datasets'] as const;

export const datasetKeys = {
  stats: [...DATASETS_KEY, 'stats'] as const,
  list: (filters: IListFilters) => [...DATASETS_KEY, 'list', filters] as const,
  one: (id: number) => [...DATASETS_KEY, 'one', id] as const,
  columns: (id: number) => [...DATASETS_KEY, 'one', id, 'columns'] as const,
  metrics: (id: number) => [...DATASETS_KEY, 'one', id, 'metrics'] as const,
  dependencies: (id: number) => [...DATASETS_KEY, 'one', id, 'dependencies'] as const,
  preview: (id: number, limit: number) => [...DATASETS_KEY, 'one', id, 'preview', limit] as const
};

const path = (id: number) => ({ params: { path: { dataset_id: id } } });

// ── The list ────────────────────────────────────────────────────────────────────────────────────

export function useDatasetStats() {
  return useQuery({ queryKey: datasetKeys.stats, queryFn: () => unwrap(api.GET('/api/v2/datasets/stats')) });
}

/** One page of the list. Chips map to the API's filters: Physical, Virtual, Imported (3.3). */
export function useDatasets(filters: IListFilters) {
  return useQuery({
    queryKey: datasetKeys.list(filters),
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/datasets', {
          params: {
            query: {
              page: filters.page,
              page_size: PAGE_SIZE,
              sort: filters.sort,
              q: filters.q || undefined,
              source_type: filters.filter === 'physical' ? 'table' : filters.filter === 'virtual' ? 'sql' : undefined,
              query_mode: filters.filter === 'imported' ? 'import' : undefined
            }
          }
        })
      ),
    placeholderData: keepPreviousData,
    // An import that is queued or running moves on by itself: look again every few seconds.
    refetchInterval: (query) =>
      query.state.data?.data.some((item) => item.import_status === 'queued' || item.import_status === 'running')
        ? 4000
        : false
  });
}

// ── One dataset ─────────────────────────────────────────────────────────────────────────────────

export function useDataset(id: number) {
  return useQuery({
    queryKey: datasetKeys.one(id),
    queryFn: () => unwrap(api.GET('/api/v2/datasets/{dataset_id}', path(id))),
    refetchInterval: (query) => {
      const status = query.state.data?.import_status;
      return status === 'queued' || status === 'running' ? 3000 : false;
    }
  });
}

export function useColumns(id: number) {
  return useQuery({
    queryKey: datasetKeys.columns(id),
    queryFn: () => unwrap(api.GET('/api/v2/datasets/{dataset_id}/columns', path(id)))
  });
}

export function useMetrics(id: number) {
  return useQuery({
    queryKey: datasetKeys.metrics(id),
    queryFn: () => unwrap(api.GET('/api/v2/datasets/{dataset_id}/metrics', path(id)))
  });
}

export function useDependencies(id: number, enabled = true) {
  return useQuery({
    queryKey: datasetKeys.dependencies(id),
    queryFn: () => getDependencies(id),
    enabled
  });
}

export function getDependencies(id: number): Promise<Dependencies> {
  return unwrap(api.GET('/api/v2/datasets/{dataset_id}/dependencies', path(id)));
}

export function usePreview(id: number, limit: number) {
  return useQuery({
    queryKey: datasetKeys.preview(id, limit),
    queryFn: () => getPreview(id, limit, false),
    // A preview is read when the tab opens, not kept around: rows change under it.
    staleTime: 0,
    gcTime: 60_000,
    retry: false
  });
}

export function getPreview(id: number, limit: number, refresh: boolean): Promise<Preview> {
  return unwrap(
    api.GET('/api/v2/datasets/{dataset_id}/preview', {
      params: { path: { dataset_id: id }, query: { limit, refresh } }
    })
  );
}

// ── Changes ─────────────────────────────────────────────────────────────────────────────────────

export function validateSource(body: Schemas['ValidateIn']): Promise<Validation> {
  return unwrap(api.POST('/api/v2/datasets/validate', { body }));
}

export function createDataset(body: DatasetIn): Promise<Dataset> {
  return unwrap(api.POST('/api/v2/datasets', { body }));
}

export function patchDataset(id: number, body: DatasetPatch): Promise<Dataset> {
  return unwrap(api.PATCH('/api/v2/datasets/{dataset_id}', { ...path(id), body }));
}

export function deleteDataset(id: number, cascade: boolean): Promise<Schemas['DatasetDeleted']> {
  return unwrap(
    api.DELETE('/api/v2/datasets/{dataset_id}', { params: { path: { dataset_id: id }, query: { cascade } } })
  );
}

export function syncColumns(id: number, confirmBreaking: boolean): Promise<SyncReport> {
  return unwrap(
    api.POST('/api/v2/datasets/{dataset_id}/columns/sync', {
      ...path(id),
      body: { dry_run: false, confirm_breaking: confirmBreaking }
    })
  );
}

export function refreshImport(id: number): Promise<Schemas['DatasetRefreshOut']> {
  return unwrap(api.POST('/api/v2/datasets/{dataset_id}/refresh', { ...path(id), body: { strategy: 'auto' } }));
}

export function createColumn(id: number, body: Schemas['ColumnIn']): Promise<DatasetColumn> {
  return unwrap(api.POST('/api/v2/datasets/{dataset_id}/columns', { ...path(id), body }));
}

export function patchColumn(id: number, columnId: number, body: Schemas['ColumnPatch']): Promise<DatasetColumn> {
  return unwrap(
    api.PATCH('/api/v2/datasets/{dataset_id}/columns/{column_id}', {
      params: { path: { dataset_id: id, column_id: columnId } },
      body
    })
  );
}

/** Deleting a calculated column something uses answers 409 breaking_change unless confirmed. */
export function deleteColumn(id: number, columnId: number, confirmBreaking = false): Promise<unknown> {
  return unwrap(
    api.DELETE('/api/v2/datasets/{dataset_id}/columns/{column_id}', {
      params: { path: { dataset_id: id, column_id: columnId }, query: { confirm_breaking: confirmBreaking } }
    })
  );
}

export function createMetric(id: number): Promise<Metric> {
  return unwrap(
    api.POST('/api/v2/datasets/{dataset_id}/metrics', {
      ...path(id),
      // The body "Add metric" sends (3.19); the server picks new_metric_2 when new_metric is taken.
      body: {
        metric_name: 'new_metric',
        label: 'COUNT(*)',
        expression: 'COUNT(*)',
        metric_type: 'custom',
        is_active: true
      }
    })
  );
}

export function patchMetric(id: number, metricId: number, body: Schemas['MetricPatch']): Promise<Metric> {
  return unwrap(
    api.PATCH('/api/v2/datasets/{dataset_id}/metrics/{metric_id}', {
      params: { path: { dataset_id: id, metric_id: metricId } },
      body
    })
  );
}

export function deleteMetric(id: number, metricId: number): Promise<unknown> {
  return unwrap(
    api.DELETE('/api/v2/datasets/{dataset_id}/metrics/{metric_id}', {
      params: { path: { dataset_id: id, metric_id: metricId } }
    })
  );
}

/** The SQL editor's `?dataset=` reads the dataset once to open its query in a tab. */
export function getDatasetForLab(id: number): Promise<Dataset> {
  return unwrap(api.GET('/api/v2/datasets/{dataset_id}', path(id)));
}
