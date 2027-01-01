/**
 * The share dialog's calls (plan 06, sections 6.1 to 6.3): people with access, share options, public links
 * and embeds, embed secrets and "Open as this viewer".
 *
 * Every key starts with SHARING_KEY and the dashboard id, so one invalidation refreshes the open dialog.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap } from '../../shared/api/client';

export type Access = Schemas['AccessOut'];
export type AccessPerson = Schemas['AccessPersonOut'];
export type ShareOptions = Schemas['ShareOptionsOut'];
export type ShareRole = Schemas['ShareRoleOut'];
export type ViewerColumn = Schemas['ViewerColumnOut'];
export type ShareLink = Schemas['ShareLinkOut'];
export type ShareLinkSaved = Schemas['ShareLinkSavedOut'];
export type ShareLinkIn = Schemas['ShareLinkIn'];
export type ShareLinkPatch = Schemas['ShareLinkPatch'];
export type AccessLevel = 'view' | 'edit';

export const SHARING_KEY = ['sharing'] as const;

export const sharingKeys = {
  all: (id: number) => [...SHARING_KEY, id] as const,
  access: (id: number) => [...SHARING_KEY, id, 'access'] as const,
  candidates: (id: number, q: string) => [...SHARING_KEY, id, 'candidates', q] as const,
  options: (id: number) => [...SHARING_KEY, id, 'options'] as const,
  links: (id: number) => [...SHARING_KEY, id, 'links'] as const
};

const byId = (id: number) => ({ params: { path: { dashboard_id: id } } });
const byLink = (id: number) => ({ params: { path: { link_id: id } } });

// ── Reading (the dialog loads all three when it opens, 3.1) ─────────────────────────────────────

export function useAccess(id: number) {
  return useQuery({
    queryKey: sharingKeys.access(id),
    queryFn: () => unwrap(api.GET('/api/v2/dashboards/{dashboard_id}/access', byId(id)))
  });
}

/** "Add people by name or email": up to 5 members, asked once the typing settles. */
export function useCandidates(id: number, q: string, enabled: boolean) {
  return useQuery({
    queryKey: sharingKeys.candidates(id, q),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/dashboards/{dashboard_id}/access/candidates', {
          params: { path: { dashboard_id: id }, query: { q } }
        })
      ),
    enabled,
    placeholderData: keepPreviousData
  });
}

export function useShareOptions(id: number) {
  return useQuery({
    queryKey: sharingKeys.options(id),
    queryFn: () => unwrap(api.GET('/api/v2/dashboards/{dashboard_id}/share-options', byId(id)))
  });
}

export function useShareLinks(id: number) {
  return useQuery({
    queryKey: sharingKeys.links(id),
    queryFn: () => unwrap(api.GET('/api/v2/dashboards/{dashboard_id}/share-links', byId(id)))
  });
}

// ── People ──────────────────────────────────────────────────────────────────────────────────────

export function grantAccess(id: number, userId: number, level: AccessLevel): Promise<AccessPerson> {
  return unwrap(
    api.PUT('/api/v2/dashboards/{dashboard_id}/access/users/{user_id}', {
      params: { path: { dashboard_id: id, user_id: userId } },
      body: { level }
    })
  );
}

export function removeAccess(id: number, userId: number): Promise<unknown> {
  return unwrap(
    api.DELETE('/api/v2/dashboards/{dashboard_id}/access/users/{user_id}', {
      params: { path: { dashboard_id: id, user_id: userId } }
    })
  );
}

// ── Links and embeds ────────────────────────────────────────────────────────────────────────────

export function createLink(id: number, body: ShareLinkIn): Promise<ShareLinkSaved> {
  return unwrap(api.POST('/api/v2/dashboards/{dashboard_id}/share-links', { ...byId(id), body }));
}

/** Edit, or turn off and on (`is_enabled`). `secret` is set when per-viewer rows were just switched on. */
export function updateLink(linkId: number, body: ShareLinkPatch): Promise<ShareLinkSaved> {
  return unwrap(api.PATCH('/api/v2/share-links/{link_id}', { ...byLink(linkId), body }));
}

export function replaceLink(linkId: number): Promise<ShareLink> {
  return unwrap(api.POST('/api/v2/share-links/{link_id}/replace', byLink(linkId)));
}

export function deleteLink(linkId: number): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/share-links/{link_id}', byLink(linkId)));
}

export function fetchSecret(linkId: number): Promise<Schemas['EmbedSecretOut']> {
  return unwrap(api.GET('/api/v2/share-links/{link_id}/secret', byLink(linkId)));
}

export function rotateSecret(linkId: number): Promise<Schemas['EmbedSecretOut']> {
  return unwrap(api.POST('/api/v2/share-links/{link_id}/secret', byLink(linkId)));
}

/** The embed address with a 10-minute viewer token for the typed values (opened in a new tab). */
export function previewViewer(linkId: number, rows: Record<string, unknown>): Promise<{ url: string }> {
  return unwrap(api.POST('/api/v2/share-links/{link_id}/preview-viewer', { ...byLink(linkId), body: { rows } }));
}
