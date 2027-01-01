/**
 * The Charts pages' calls (plan 04, section 6): the chart type registry, the list and its counts, one
 * chart with its dependencies, and the editor's checks, preview, save and the small actions (favorite,
 * duplicate, delete).
 *
 * Every key starts with CHARTS_KEY, so one invalidation refreshes the list, the counts and an open chart
 * after a change. The registry is code on the server and never changes while the app runs.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { datasetKeys, DATASETS_KEY } from '../datasets/datasets-api';
import { IChartFilters, PAGE_SIZE } from './charts-logic';
import { currencyOptionsOf, type ICurrencyOption } from './currency-options';
import type { IReplyCurrency } from './renderers/reply-currency';

export type ChartItem = Schemas['ChartItem'];
export type Chart = Schemas['ChartDetail'];
export type ChartStats = Schemas['ChartStats'];
export type ChartDependencies = Schemas['ChartDependencies'];
export type ChartType = Schemas['ChartTypeOut'];
export type Slot = Schemas['SlotOut'];
export type Issue = Schemas['Issue'];
export type Checks = Schemas['ChartValidateOut'];
/** A preview or a saved chart's data; `currency` and `fx` say when its amounts were converted. */
export type ChartReply = Schemas['ChartPreviewOut'] & IReplyCurrency;
export type RunSummary = Schemas['RunSummary'];
export type FormulaCheck = Schemas['FormulaCheckOut'];
export type ChartIn = Schemas['ChartIn'];
export type ChartPatch = Schemas['ChartPatch'];
export type ChartConfig = Record<string, unknown>;

export const CHARTS_KEY = ['charts'] as const;

export const chartKeys = {
  types: [...CHARTS_KEY, 'types'] as const,
  stats: [...CHARTS_KEY, 'stats'] as const,
  list: (filters: IChartFilters) => [...CHARTS_KEY, 'list', filters] as const,
  one: (id: number) => [...CHARTS_KEY, 'one', id] as const,
  dependencies: (id: number) => [...CHARTS_KEY, 'one', id, 'dependencies'] as const
};

const path = (id: number) => ({ params: { path: { chart_id: id } } });

// ── The registry ────────────────────────────────────────────────────────────────────────────────

/** The 35 chart types in picker order: names, slots, messages, hints, initial configs, row limits. */
export function useChartTypes() {
  return useQuery({
    queryKey: chartKeys.types,
    queryFn: () => unwrap(api.GET('/api/v2/charts/types')),
    staleTime: Infinity,
    gcTime: Infinity
  });
}

// ── The list ────────────────────────────────────────────────────────────────────────────────────

export function useChartStats() {
  return useQuery({ queryKey: chartKeys.stats, queryFn: () => unwrap(api.GET('/api/v2/charts/stats')) });
}

export function useCharts(filters: IChartFilters) {
  return useQuery({
    queryKey: chartKeys.list(filters),
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/charts', {
          params: {
            query: {
              page: filters.page,
              page_size: PAGE_SIZE,
              sort: filters.sort,
              search: filters.q || undefined,
              chart_type: filters.type || undefined,
              scope: filters.scope === 'all' ? undefined : filters.scope
            }
          }
        })
      ),
    placeholderData: keepPreviousData
  });
}

// ── One chart ───────────────────────────────────────────────────────────────────────────────────

export function getChart(id: number): Promise<Chart> {
  return unwrap(api.GET('/api/v2/charts/{chart_id}', path(id)));
}

export function useChart(id: number | null) {
  return useQuery({
    queryKey: chartKeys.one(id ?? 0),
    queryFn: () => getChart(id ?? 0),
    enabled: id !== null,
    // The editor keeps its own copy once loaded; a refetch would not replace unsaved work.
    staleTime: Infinity
  });
}

export function getDependencies(id: number): Promise<ChartDependencies> {
  return unwrap(api.GET('/api/v2/charts/{chart_id}/dependencies', path(id)));
}

export function useChartDependencies(id: number | null) {
  return useQuery({
    queryKey: chartKeys.dependencies(id ?? 0),
    queryFn: () => getDependencies(id ?? 0),
    enabled: id !== null
  });
}

// ── Changes ─────────────────────────────────────────────────────────────────────────────────────

export function createChart(body: ChartIn): Promise<Chart> {
  return unwrap(api.POST('/api/v2/charts', { body }));
}

export function updateChart(id: number, body: ChartPatch): Promise<Chart> {
  return unwrap(api.PUT('/api/v2/charts/{chart_id}', { ...path(id), body }));
}

export function deleteChart(id: number, force: boolean): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/charts/{chart_id}', { params: { path: { chart_id: id }, query: { force } } }));
}

export function duplicateChart(id: number): Promise<Chart> {
  return unwrap(api.POST('/api/v2/charts/{chart_id}/duplicate', { ...path(id), body: {} }));
}

export function setFavorite(id: number, on: boolean): Promise<{ is_favorite: boolean }> {
  return on
    ? unwrap(api.PUT('/api/v2/charts/{chart_id}/favorite', path(id)))
    : unwrap(api.DELETE('/api/v2/charts/{chart_id}/favorite', path(id)));
}

// ── The editor's calls ──────────────────────────────────────────────────────────────────────────

export function validateChart(datasetId: number, chartType: string, config: ChartConfig, signal?: AbortSignal) {
  return unwrap(
    api.POST('/api/v2/charts/validate', {
      body: { dataset_id: datasetId, chart_type: chartType, config },
      signal
    })
  );
}

export interface IPreviewBody {
  datasetId: number;
  chartType: string;
  config: ChartConfig;
  rowLimit: number;
  forceRefresh?: boolean;
}

/** `POST /charts/preview` with the slot state; the server reshapes it (plan 9 #15 h). */
export function previewChart(body: IPreviewBody, signal?: AbortSignal): Promise<ChartReply> {
  return unwrap(
    api.POST('/api/v2/charts/preview', {
      body: {
        dataset_id: body.datasetId,
        chart_type: body.chartType,
        mode: 'aggregate',
        config: body.config,
        source_limit: 10000,
        row_limit: body.rowLimit,
        force_refresh: body.forceRefresh ?? false
      },
      signal
    })
  );
}

/** A saved chart's rows as it is stored (`charts.read`): the editor uses it for members who can't edit. */
export function chartData(id: number, forceRefresh: boolean, signal?: AbortSignal): Promise<ChartReply> {
  return unwrap(
    api.POST('/api/v2/charts/{chart_id}/data', {
      ...path(id),
      body: { include_chart: false, force_refresh: forceRefresh },
      signal
    })
  );
}

export function checkFormula(
  datasetId: number,
  name: string,
  dataType: string,
  formula: string
): Promise<FormulaCheck> {
  return unwrap(
    api.POST('/api/v2/charts/calculated-fields/check', {
      body: { dataset_id: datasetId, name, data_type: dataType, formula }
    })
  );
}

// ── Currencies ("Show amounts in") ─────────────────────────────────────────────────────────────────

/**
 * Every currency the workspace can show amounts in, from `GET /workspace/preferences/options` (about 155 ISO
 * codes), cleaned (currency-options.ts). The key is the one Settings reads the options with, so the list is
 * fetched once; it never changes while the app runs.
 */
export function useCurrencyOptions() {
  return useQuery({
    queryKey: ['workspace', 'preferences', 'options'],
    queryFn: () => unwrap(api.GET('/api/v2/workspace/preferences/options')),
    staleTime: Infinity,
    select: (options): ICurrencyOption[] => currencyOptionsOf(options.currencies)
  });
}

// ── The chart source (3.4) ──────────────────────────────────────────────────────────────────────

/** CHART SOURCE options: `GET /datasets?page_size=100&page=1`. */
export function useSourceOptions() {
  return useQuery({
    queryKey: [...DATASETS_KEY, 'chart-sources'],
    queryFn: () => unwrapPage(api.GET('/api/v2/datasets', { params: { query: { page: 1, page_size: 100 } } }))
  });
}

/** The source's columns and metrics, under the Datasets keys so both pages share one copy. */
export function useSourceColumns(id: number | null) {
  return useQuery({
    queryKey: datasetKeys.columns(id ?? 0),
    queryFn: () =>
      unwrap(api.GET('/api/v2/datasets/{dataset_id}/columns', { params: { path: { dataset_id: id ?? 0 } } })),
    enabled: id !== null
  });
}

export function useSourceMetrics(id: number | null) {
  return useQuery({
    queryKey: datasetKeys.metrics(id ?? 0),
    queryFn: () =>
      unwrap(api.GET('/api/v2/datasets/{dataset_id}/metrics', { params: { path: { dataset_id: id ?? 0 } } })),
    enabled: id !== null
  });
}

/** "Save on the dataset" (3.5): a measure becomes a dataset metric, a row formula a calculated column. */
export function saveFieldOnDataset(
  datasetId: number,
  name: string,
  formula: string,
  measure: boolean
): Promise<unknown> {
  const params = { path: { dataset_id: datasetId } };
  if (measure) {
    const metricName =
      name
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '_')
        .replace(/^_+|_+$/g, '') || 'new_metric';
    return unwrap(
      api.POST('/api/v2/datasets/{dataset_id}/metrics', {
        params,
        body: {
          metric_name: metricName,
          label: name.trim(),
          expression: formula,
          metric_type: 'custom',
          is_active: true
        }
      })
    );
  }
  return unwrap(
    api.POST('/api/v2/datasets/{dataset_id}/columns', { params, body: { label: name.trim(), expression: formula } })
  );
}
