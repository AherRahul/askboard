/**
 * The Alerts & digests requests (plan 10, 6.1) and their query keys.
 *
 * The list reads `["alerts", filters]` and the four cards `["alerts", "stats"]`; every change (create, save, pause,
 * resume, send, duplicate, delete) invalidates everything under `["alerts"]`, so both read again. The dialog's
 * pickers load the datasets, charts and dashboards only when they open.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { requestJson, requestPage } from '../../shared/api/client';
import type {
  ChannelMap,
  IAlertColumn,
  IAlertDeleted,
  IAlert,
  IAlertBody,
  IAlertListMeta,
  IAlertStats,
  IChannelInfo,
  IDelivery,
  IPickItem,
  ISendNowReply,
  ITestReply
} from './alerts-types';
import { DELIVERY_PAGE_SIZE, IAlertListState, listParams, toChannelMap } from './alerts-logic';

const BASE = '/api/v2/alerts';

/** A query string from a flat object (undefined and '' left out). */
function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : '';
}

// ── Query keys ──────────────────────────────────────────────────────────────────────────────────

export const ALERTS_KEY = ['alerts'] as const;
export const ALERT_STATS_KEY = ['alerts', 'stats'] as const;
export const ALERT_CHANNELS_KEY = ['alerts', 'channels'] as const;
export const alertsListKey = (state: IAlertListState) => ['alerts', state] as const;
export const deliveriesKey = (id: number, page: number) => ['alerts', id, 'deliveries', page] as const;

// ── Reading ─────────────────────────────────────────────────────────────────────────────────────

export function listAlerts(state: IAlertListState) {
  return requestPage<IAlert[], IAlertListMeta>(`${BASE}${query(listParams(state))}`);
}

export function useAlertList(state: IAlertListState, enabled = true) {
  return useQuery({
    queryKey: alertsListKey(state),
    queryFn: () => listAlerts(state),
    placeholderData: keepPreviousData,
    enabled
  });
}

export function useAlertStats(enabled = true) {
  return useQuery({
    queryKey: ALERT_STATS_KEY,
    queryFn: () => requestJson<IAlertStats>('GET', `${BASE}/stats`),
    enabled
  });
}

/** What each channel can carry and whether it is set up; read when the dialog opens. */
export function useAlertChannels(enabled: boolean) {
  return useQuery({
    queryKey: ALERT_CHANNELS_KEY,
    queryFn: async (): Promise<ChannelMap> =>
      toChannelMap(await requestJson<IChannelInfo[] | ChannelMap>('GET', `${BASE}/channels`)),
    enabled,
    staleTime: 30_000
  });
}

export function getAlert(id: number) {
  return requestJson<IAlert>('GET', `${BASE}/${id}`);
}

export function listDeliveries(id: number, page: number) {
  return requestPage<IDelivery[], IAlertListMeta>(
    `${BASE}/${id}/deliveries${query({ page, page_size: DELIVERY_PAGE_SIZE })}`
  );
}

export function useDeliveries(id: number | null, page: number) {
  return useQuery({
    queryKey: deliveriesKey(id ?? 0, page),
    queryFn: () => listDeliveries(id ?? 0, page),
    enabled: id !== null,
    placeholderData: keepPreviousData
  });
}

// ── Checks and tests (POST /alerts/test) ────────────────────────────────────────────────────────

export function testAlert(mode: 'validate' | 'check' | 'send', alert: IAlertBody) {
  return requestJson<ITestReply>('POST', `${BASE}/test`, { mode, alert });
}

// ── Changing ────────────────────────────────────────────────────────────────────────────────────

export function createAlert(body: IAlertBody) {
  return requestJson<IAlert>('POST', BASE, body);
}

export function updateAlert(id: number, body: Partial<IAlertBody> & { active?: boolean }) {
  return requestJson<IAlert>('PATCH', `${BASE}/${id}`, body);
}

export function deleteAlert(id: number) {
  return requestJson<IAlertDeleted>('DELETE', `${BASE}/${id}`);
}

export function duplicateAlert(id: number) {
  return requestJson<IAlert>('POST', `${BASE}/${id}/duplicate`);
}

export function sendNow(id: number) {
  return requestJson<ISendNowReply>('POST', `${BASE}/${id}/send-now`);
}

// ── The dialog's pickers ────────────────────────────────────────────────────────────────────────

export type PickKind = 'dataset' | 'chart' | 'dashboard';

const PICK_PATHS: Record<PickKind, string> = {
  dataset: '/api/v2/datasets',
  chart: '/api/v2/charts',
  dashboard: '/api/v2/dashboards'
};

/** The first 100 datasets, charts or dashboards the person can read, matching what is typed (plan 3.5). */
export async function listPickItems(kind: PickKind, q: string): Promise<IPickItem[]> {
  const page = await requestPage<IPickItem[], unknown>(
    `${PICK_PATHS[kind]}${query({ page_size: 100, page: 1, q: q.trim() })}`
  );
  return page.data.map((item) => ({ id: item.id, name: item.name, dataset_id: item.dataset_id ?? null }));
}

export function usePickItems(kind: PickKind, q: string, enabled: boolean) {
  return useQuery({
    queryKey: ['alerts', 'pick', kind, q.trim()],
    queryFn: () => listPickItems(kind, q),
    enabled,
    staleTime: 30_000,
    placeholderData: keepPreviousData
  });
}

/** What a condition can name on the chart or dataset (GET /alerts/columns): the chart's result columns, or the dataset's. */
export function useAlertColumns(source: { chartId: number | null; datasetId: number | null }) {
  const params = source.chartId !== null ? { chart_id: source.chartId } : { dataset_id: source.datasetId ?? undefined };
  return useQuery({
    queryKey: ['alerts', 'columns', params],
    queryFn: () => requestJson<IAlertColumn[]>('GET', `${BASE}/columns${query(params)}`),
    enabled: source.chartId !== null || source.datasetId !== null,
    staleTime: 60_000,
    retry: false
  });
}
