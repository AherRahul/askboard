/**
 * The Roles pages' calls (plan 07, 6.2 and 6.5), as TanStack Query hooks and plain functions.
 *
 *   GET    /permissions                    the catalogue: 15 groups of rights, with the workspace's switches
 *   GET    /roles, /roles/{id}             the list (any member), one role with its rights, scopes and holders
 *   POST   /roles, PATCH /roles/{id}       create; save name, description, switch and rights in one call
 *   DELETE /roles/{id}
 *   GET    /roles/{id}/scopes, PUT ...     Limit what it reaches
 */
import { QueryClient, useQuery } from '@tanstack/react-query';
import { api, unwrap, unwrapPage } from '../../shared/api/client';
import type { Catalogue, Role, RoleDetail, Scopes } from './roles-logic';

export const ROLES_KEY = ['roles'] as const;
const LIST_KEY = ['roles', 'list'] as const;
const CATALOGUE_KEY = ['roles', 'catalogue'] as const;

const PAGE_SIZE = 100;
const MAX_PAGES = 10;

async function fetchRoles(): Promise<Role[]> {
  const all: Role[] = [];
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const body = await unwrapPage(api.GET('/api/v2/roles', { params: { query: { page, page_size: PAGE_SIZE } } }));
    all.push(...body.data);
    if (all.length >= body.meta.total || body.data.length < PAGE_SIZE) break;
  }
  return all;
}

/** Every role of the workspace (any member may list them; the counts need roles or members read). */
export function useRoles(enabled = true) {
  return useQuery({ queryKey: LIST_KEY, queryFn: fetchRoles, enabled });
}

/** The rights catalogue changes only with a deploy or the workspace's feature switches. */
export function useCatalogue() {
  return useQuery({
    queryKey: CATALOGUE_KEY,
    queryFn: (): Promise<Catalogue> => unwrap(api.GET('/api/v2/permissions')),
    staleTime: 60_000
  });
}

export function useRole(roleId: number | null) {
  return useQuery({
    queryKey: ['roles', 'detail', roleId],
    enabled: roleId !== null,
    queryFn: (): Promise<RoleDetail> =>
      unwrap(api.GET('/api/v2/roles/{role_id}', { params: { path: { role_id: roleId ?? 0 } } }))
  });
}

export function useScopes(roleId: number | null) {
  return useQuery({
    queryKey: ['roles', 'scopes', roleId],
    enabled: roleId !== null,
    queryFn: (): Promise<Scopes> =>
      unwrap(api.GET('/api/v2/roles/{role_id}/scopes', { params: { path: { role_id: roleId ?? 0 } } }))
  });
}

/** Roles feed the Users page (pills, pickers) and the member access views too. */
export async function refreshRoles(queryClient: QueryClient): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: ROLES_KEY }),
    queryClient.invalidateQueries({ queryKey: ['users'] })
  ]);
}

export interface IRoleForm {
  name: string;
  description: string;
  is_active: boolean;
  permission_ids: number[];
}

export function createRole(form: IRoleForm): Promise<RoleDetail> {
  return unwrap(api.POST('/api/v2/roles', { body: form }));
}

/** One PATCH saves the identity, the switch and the rights together, so a failed rights check changes nothing. */
export function saveRole(roleId: number, form: IRoleForm): Promise<RoleDetail> {
  return unwrap(api.PATCH('/api/v2/roles/{role_id}', { params: { path: { role_id: roleId } }, body: form }));
}

export async function deleteRole(roleId: number): Promise<void> {
  await unwrap(api.DELETE('/api/v2/roles/{role_id}', { params: { path: { role_id: roleId } } }));
}

export function saveScopes(
  roleId: number,
  body: { mode: 'all' | 'only'; items: { resource_type: string; resource_id: number }[] }
): Promise<Scopes> {
  return unwrap(api.PUT('/api/v2/roles/{role_id}/scopes', { params: { path: { role_id: roleId } }, body }));
}
