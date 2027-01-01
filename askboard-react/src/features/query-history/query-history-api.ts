/**
 * The Run history page's calls (plan 02, 6.15 to 6.19).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { filterParams, IHistoryFilters, PAGE_SIZE } from './query-history-logic';

export type HistoryRow = Schemas['HistoryOut'];

export const HISTORY_KEY = ['query-history'] as const;

export function useHistoryList(filters: IHistoryFilters) {
  const params = filterParams(filters);
  return useQuery({
    queryKey: [...HISTORY_KEY, 'list', filters],
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/query-history', {
          params: {
            query: {
              page: filters.page,
              page_size: PAGE_SIZE,
              timeframe: params.timeframe,
              status: params.status,
              user_id: params.user_id ? Number(params.user_id) : undefined,
              search: params.search
            }
          }
        })
      ),
    placeholderData: keepPreviousData
  });
}

/** The three cards: always the last 24 hours, whatever the filters. */
export function useHistorySummary() {
  return useQuery({
    queryKey: [...HISTORY_KEY, 'summary'],
    queryFn: () => unwrap(api.GET('/api/v2/query-history/summary'))
  });
}

/** Everyone who has run queries here, for the USER filter. */
export function useHistoryUsers(enabled: boolean) {
  return useQuery({
    queryKey: [...HISTORY_KEY, 'users'],
    queryFn: () => unwrap(api.GET('/api/v2/query-history/users')),
    enabled,
    staleTime: 60_000
  });
}

export function deleteHistoryRow(id: number): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/query-history/{history_id}', { params: { path: { history_id: id } } }));
}
