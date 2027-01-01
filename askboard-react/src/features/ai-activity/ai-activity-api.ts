/**
 * The AI log's call (plan 08, 6.9): GET /ai/activity with the filters, 25 a page, newest first. The meta carries
 * the filters' options (kinds, results, tools, members) and whether the reader may see arguments.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, unwrapPage } from '../../shared/api/client';
import { AI_ACTIVITY_KEY, PAGE_SIZE } from './ai-activity-logic';

export function useAiActivity(params: Record<string, string | number>, page: number) {
  return useQuery({
    queryKey: [...AI_ACTIVITY_KEY, params, page],
    queryFn: () =>
      unwrapPage(api.GET('/api/v2/ai/activity', { params: { query: { ...params, page, page_size: PAGE_SIZE } } })),
    placeholderData: keepPreviousData
  });
}
