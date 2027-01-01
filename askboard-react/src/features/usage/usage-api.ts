/**
 * Board usage calls (plan 13 6.13) and the hook that counts opens (4.13).
 *
 * - useDashboardUsage / useWorkspaceUsage / useLinkUsage: the numbers, for people who can change dashboards.
 * - countMemberOpen: a signed-in member saw a dashboard page for 3 seconds (the server de-duplicates).
 * - usePageOpens: runs the 3-second timer of usage-logic.ts against the Page Visibility API and sends each
 *   page shown; the member view page and the public link and embed page both use it.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';
import { api, Schemas, unwrap } from '../../shared/api/client';
import { createOpenTimer, IOpenTimer } from './usage-logic';

export type DashboardUsage = Schemas['DashboardUsageOut'];
export type WorkspaceUsage = Schemas['WorkspaceUsageOut'];
export type WorkspaceUsageItem = Schemas['WorkspaceUsageItem'];
export type LinkUsage = Schemas['LinkUsageOut'];

export const usageKeys = {
  all: ['usage'] as const,
  dashboard: (id: number, days: number) => ['usage', 'dashboard', id, days] as const,
  workspace: (days: number) => ['usage', 'workspace', days] as const,
  link: (id: number) => ['usage', 'link', id] as const
};

export function useDashboardUsage(id: number, days: number) {
  return useQuery({
    queryKey: usageKeys.dashboard(id, days),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/dashboards/{dashboard_id}/usage', { params: { path: { dashboard_id: id }, query: { days } } })
      ),
    placeholderData: keepPreviousData
  });
}

export function useWorkspaceUsage(days: number) {
  return useQuery({
    queryKey: usageKeys.workspace(days),
    queryFn: () => unwrap(api.GET('/api/v2/dashboards/usage', { params: { query: { days } } })),
    placeholderData: keepPreviousData
  });
}

/** A public link's last 30 days, for its card's sparkline. */
export function useLinkUsage(linkId: number, enabled = true) {
  return useQuery({
    queryKey: usageKeys.link(linkId),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/share-links/{link_id}/usage', { params: { path: { link_id: linkId }, query: { days: 30 } } })
      ),
    enabled,
    staleTime: 60_000
  });
}

export function countMemberOpen(dashboardId: number, page: string | null): Promise<{ counted: boolean }> {
  return unwrap(
    api.POST('/api/v2/dashboards/{dashboard_id}/views', {
      params: { path: { dashboard_id: dashboardId } },
      body: { tab_key: page }
    })
  );
}

/**
 * Sends each page shown for 3 visible seconds. `page` is `""` for the first tab, a tab key, null for a cover
 * page, or undefined while there is nothing to count yet; `enabled` false stops counting (a draft preview, a
 * link that doesn't count opens). A failed send is dropped: counting never gets in the viewer's way.
 */
export function usePageOpens(
  page: string | null | undefined,
  enabled: boolean,
  send: (page: string | null) => Promise<unknown>
): void {
  const sendRef = useRef(send);
  sendRef.current = send;
  const timer = useRef<IOpenTimer | null>(null);

  useEffect(() => {
    if (!enabled) return;
    const made = createOpenTimer({
      send: (shown) => void sendRef.current(shown).catch(() => undefined),
      isVisible: () => document.visibilityState === 'visible'
    });
    timer.current = made;
    const onVisibility = (): void => made.visibility(document.visibilityState === 'visible');
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      made.stop();
      timer.current = null;
    };
  }, [enabled]);

  useEffect(() => {
    timer.current?.show(enabled ? page : undefined);
  }, [page, enabled]);
}
