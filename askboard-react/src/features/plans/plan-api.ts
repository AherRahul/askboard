/**
 * The workspace's plan, GET /workspace/plan (plan 12, 6.1): one shared query for the plan card, the Upgrade Plan
 * button, the grace banner, the lock check and the Integrations "NOT IN PLAN" badges.
 *
 * It refetches by itself whenever any request is refused with `plan_limit_reached` (a count went up to its max) or
 * `workspace_locked` (the shell then switches to the locked screen), whichever screen made that request.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { api, onPlanSignal, unwrap } from '../../shared/api/client';

export const PLAN_QUERY = ['workspace', 'plan'] as const;

export function usePlan() {
  return useQuery({
    queryKey: PLAN_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/plan')),
    staleTime: 60_000
  });
}

/** Mounted once by the shell: a refused create or a lock anywhere makes the plan fetch again. */
export function usePlanSignals(): void {
  const queryClient = useQueryClient();
  useEffect(() => onPlanSignal(() => void queryClient.invalidateQueries({ queryKey: PLAN_QUERY })), [queryClient]);
}
