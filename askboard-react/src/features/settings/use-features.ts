/**
 * GET /workspace/features (any member may read it; plan 07, 6.9): the Workspace features section, and the shell's
 * "switched off" page, which tells a part an admin switched off from one the person's role lacks (3.25).
 */
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from '../../shared/api/client';
import { FEATURES_QUERY } from './features-logic';

export function useWorkspaceFeatures(enabled = true) {
  return useQuery({
    queryKey: FEATURES_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/features')),
    enabled
  });
}
