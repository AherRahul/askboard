/**
 * Settings > Integrations' requests (plan 10, 6.2): the workspace settings (shared cache with the other settings
 * sections), the plan's features for the "NOT IN PLAN" badge, and the three channel tests.
 *
 * The tests send the dialog's values; a secret left empty is filled in by the server from the saved one, so a
 * channel can be tried before Save. They store nothing.
 */
import { useQuery } from '@tanstack/react-query';
import { api, requestJson, unwrap } from '../../shared/api/client';
import { usePlan } from '../plans/plan-api';
import { SETTINGS_QUERY } from '../settings/governance-logic';
import type { ChannelCard, ISettingChange, ITestResult } from './integrations-logic';

export function useWorkspaceSettings(enabled = true) {
  return useQuery({
    queryKey: SETTINGS_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/settings')),
    enabled
  });
}

/** The plan's features for the badges: the shared plan query (plan 12). */
export function useWorkspacePlan() {
  return usePlan();
}

/** One PUT with every staged change (`null` deletes a key). */
export function putIntegrationSettings(changes: ISettingChange[]) {
  return unwrap(api.PUT('/api/v2/workspace/settings', { body: changes }));
}

export function testIntegration(card: ChannelCard, body: object) {
  return requestJson<ITestResult>('POST', `/api/v2/integrations/${card}/test`, body);
}
