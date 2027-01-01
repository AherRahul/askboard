/**
 * The Query library page's calls (plan 02, 6.10 to 6.14).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { PAGE_SIZE, SortValue } from './saved-queries-logic';

export type SavedQueryItem = Schemas['SavedQueryItem'];
export type SavedQuery = Schemas['SavedQueryOut'];

export const SAVED_KEY = ['saved-queries'] as const;

export interface ISavedFilters {
  page: number;
  search: string;
  sort: SortValue;
  mine: boolean;
}

export function useSavedQueries(filters: ISavedFilters) {
  return useQuery({
    queryKey: [...SAVED_KEY, filters],
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/saved-queries', {
          params: {
            query: {
              page: filters.page,
              page_size: PAGE_SIZE,
              sort: filters.sort,
              search: filters.search || undefined,
              mine: filters.mine || undefined
            }
          }
        })
      ),
    placeholderData: keepPreviousData
  });
}

export function getSavedQuery(id: number): Promise<SavedQuery> {
  return unwrap(api.GET('/api/v2/saved-queries/{saved_query_id}', { params: { path: { saved_query_id: id } } }));
}

export function patchSavedQuery(id: number, body: Schemas['SavedQueryPatch']): Promise<SavedQuery> {
  return unwrap(
    api.PATCH('/api/v2/saved-queries/{saved_query_id}', { params: { path: { saved_query_id: id } }, body })
  );
}

export function deleteSavedQuery(id: number): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/saved-queries/{saved_query_id}', { params: { path: { saved_query_id: id } } }));
}
