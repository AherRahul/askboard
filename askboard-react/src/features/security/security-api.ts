/**
 * The Access rules page's calls (plan 07, sections 3.11 to 3.13 and 6.6): the policies, Security Health, what the
 * dialogs pick from (datasets, roles, members), a dataset's columns and suggested conditions, the condition check
 * as the person types, "Test as a member" and Who's covered.
 *
 * Every key starts with POLICIES_KEY, so one invalidation after a save refreshes the list, the health card and
 * the report together. A dataset's columns use the Datasets pages' key: a saved column rule changes which columns
 * they list (and `protected_by`), so both refresh.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { datasetKeys } from '../datasets/datasets-api';

export type Policy = Schemas['PolicyOut'];
export type PolicyIn = Schemas['PolicyIn'];
export type PolicyTarget = Schemas['PolicyTargetIn'];
export type SecurityHealth = Schemas['SecurityHealthOut'];
export type PolicyOptions = Schemas['PolicyOptionsOut'];
export type PolicyTemplate = Schemas['PolicyTemplateOut'];
export type ConditionCheck = Schemas['PolicyValidateOut'];
export type PolicyPreview = Schemas['PolicyPreviewOut'];
export type PolicyPreviewIn = Schemas['PolicyPreviewIn'];
export type CoverageRow = Schemas['PolicyReportRowOut'];
export type CoverageMeta = Schemas['PolicyReportMeta'];
export type DatasetColumn = Schemas['DatasetColumnOut'];

export const POLICIES_KEY = ['security-policies'] as const;
export const REPORT_PAGE_SIZE = 50;

export const policyKeys = {
  list: [...POLICIES_KEY, 'list'] as const,
  health: [...POLICIES_KEY, 'health'] as const,
  options: [...POLICIES_KEY, 'options'] as const,
  templates: (datasetId: number) => [...POLICIES_KEY, 'templates', datasetId] as const,
  report: (datasetId: number, page: number) => [...POLICIES_KEY, 'report', datasetId, page] as const
};

const byId = (id: number) => ({ params: { path: { policy_id: id } } });

// ── The page ────────────────────────────────────────────────────────────────────────────────────

/** Every policy at once (the page searches, filters, sorts and pages on its own). */
export function usePolicies() {
  return useQuery({ queryKey: policyKeys.list, queryFn: () => unwrap(api.GET('/api/v2/security-policies')) });
}

export function useSecurityHealth() {
  return useQuery({
    queryKey: policyKeys.health,
    queryFn: () => unwrap(api.GET('/api/v2/security-policies/health'))
  });
}

/** Datasets, roles (with member counts) and members, for the dialogs' pickers. */
export function usePolicyOptions() {
  return useQuery({
    queryKey: policyKeys.options,
    queryFn: () => unwrap(api.GET('/api/v2/security-policies/options'))
  });
}

// ── The dialog ──────────────────────────────────────────────────────────────────────────────────

export function useDatasetColumns(datasetId: number) {
  return useQuery({
    queryKey: datasetKeys.columns(datasetId),
    queryFn: () =>
      unwrap(api.GET('/api/v2/datasets/{dataset_id}/columns', { params: { path: { dataset_id: datasetId } } })),
    enabled: datasetId > 0
  });
}

export function usePolicyTemplates(datasetId: number) {
  return useQuery({
    queryKey: policyKeys.templates(datasetId),
    queryFn: () =>
      unwrap(api.GET('/api/v2/security-policies/templates', { params: { query: { dataset_id: datasetId } } })),
    enabled: datasetId > 0
  });
}

export function createPolicy(body: PolicyIn): Promise<Policy> {
  return unwrap(api.POST('/api/v2/security-policies', { body }));
}

export function updatePolicy(id: number, body: PolicyIn): Promise<Policy> {
  return unwrap(api.PATCH('/api/v2/security-policies/{policy_id}', { ...byId(id), body }));
}

export function duplicatePolicy(id: number): Promise<Policy> {
  return unwrap(api.POST('/api/v2/security-policies/{policy_id}/duplicate', { ...byId(id), body: {} }));
}

export function deletePolicy(id: number): Promise<{ id: number; deleted: boolean }> {
  return unwrap(api.DELETE('/api/v2/security-policies/{policy_id}', byId(id)));
}

/** The editor's check as the person types: valid, or the parser's message with a position and a suggestion. */
export function checkCondition(datasetId: number, condition: string): Promise<ConditionCheck> {
  return unwrap(api.POST('/api/v2/security-policies/validate', { body: { dataset_id: datasetId, condition } }));
}

/** The check for the (debounced) text in the editor; idle while there is nothing to check. */
export function useConditionCheck(datasetId: number, condition: string, enabled: boolean) {
  return useQuery({
    queryKey: [...POLICIES_KEY, 'check', datasetId, condition] as const,
    queryFn: () => checkCondition(datasetId, condition),
    enabled: enabled && datasetId > 0 && condition.trim() !== '',
    staleTime: 60_000,
    placeholderData: keepPreviousData
  });
}

/** "Test as a member": the dataset's first rows as that member would see them with the dialog's fields applied. */
export function previewAsMember(body: PolicyPreviewIn): Promise<PolicyPreview> {
  return unwrap(api.POST('/api/v2/security-policies/preview', { body }));
}

// ── Who's covered ───────────────────────────────────────────────────────────────────────────────

export function useCoverageReport(datasetId: number, page: number) {
  return useQuery({
    queryKey: policyKeys.report(datasetId, page),
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/security-policies/report', {
          params: { query: { dataset_id: datasetId, page, page_size: REPORT_PAGE_SIZE } }
        })
      ),
    enabled: datasetId > 0,
    placeholderData: keepPreviousData
  });
}
