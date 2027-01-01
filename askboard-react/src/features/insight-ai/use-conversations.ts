/**
 * The conversation list's query and cache helpers (plan 08, 3.14), shared by the list and the page's header.
 */
import { InfiniteData, useInfiniteQuery, useQuery } from '@tanstack/react-query';
import {
  CONVERSATIONS_QUERY,
  getKnows,
  IConversationPage,
  knowsQuery,
  listConversations,
  PAGE_SIZE
} from './insight-ai-api';
import type { IAiConversation } from './insight-ai-types';

export const MAX_TITLE = 120;

export function useConversationList() {
  return useInfiniteQuery({
    queryKey: CONVERSATIONS_QUERY,
    queryFn: ({ pageParam }) => listConversations(pageParam),
    initialPageParam: 1,
    getNextPageParam: (last: IConversationPage) =>
      last.meta.page * (last.meta.page_size || PAGE_SIZE) < last.meta.total ? last.meta.page + 1 : undefined
  });
}

/** Put a changed conversation into every cached page of the list. */
export function patchListCache(
  data: InfiniteData<IConversationPage> | undefined,
  next: IAiConversation
): InfiniteData<IConversationPage> | undefined {
  if (!data) return data;
  return {
    ...data,
    pages: data.pages.map((page) => ({
      ...page,
      data: page.data.map((item) => (item.id === next.id ? { ...item, ...next } : item))
    }))
  };
}

/** The conversation's Knows snapshot (3.11), seeded from the counts it was created with. */
export function useKnows(conversation: IAiConversation | null) {
  return useQuery({
    queryKey: knowsQuery(conversation?.id ?? 0),
    queryFn: () => getKnows(conversation!.id),
    enabled: conversation !== null,
    initialData: conversation?.knows ?? undefined,
    staleTime: 60_000
  });
}
