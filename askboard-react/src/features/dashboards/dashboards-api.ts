/**
 * The Boards pages' calls (plan 05, section 6): the list, the editor's document and save, the view,
 * the batch tile data and filter options, lifecycle actions, versions, saved views, refresh, lineage,
 * export and import, and the public page's three calls (which need no session).
 *
 * Every key starts with DASHBOARDS_KEY, so one invalidation refreshes the list and an open dashboard.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, ApiError, postForm, requestJson, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import type { IReplyCurrency } from '../charts/renderers/reply-currency';
import type { IFxSummary } from './board-currency';
import { IDashboardListState, PAGE_SIZE } from './dashboards-logic';

export type DashboardItem = Schemas['DashboardListItem'];
export type Dashboard = Schemas['DashboardOut'];
export type DashboardDocument = Schemas['DashboardDocumentOut'];
export type DashboardView = Schemas['DashboardViewOut'];
export type Tile = Schemas['DashboardTileOut'];
export type DashboardFilter = Schemas['DashboardFilterOut'];
/** One tile's data; `currency` and `fx` say when its amounts were converted (reply-currency.ts). */
export type TileData = Schemas['DashboardTileData'] & IReplyCurrency;
export type DataReply = Schemas['DashboardDataOut'];
export type FilterOptions = Schemas['DashboardFilterOptionsOut'];
export type SavedView = Schemas['SavedViewOut'];
export type VersionItem = Schemas['DashboardVersionItem'];
export type VersionDetail = Schemas['DashboardVersionDetail'];
export type Dependencies = Schemas['DashboardDependencies'];
/**
 * A public link's page. `currencies` are the choices of its currency switcher and `default_currency` the one it
 * starts in (the board's default, else the workspace currency).
 */
export type PublicDashboard = Schemas['PublicDashboardOut'] & {
  currencies?: { code: string; name?: string | null; symbol?: string | null }[];
  default_currency?: string | null;
};
export type DocumentIn = Schemas['DashboardDocumentIn'];
export type ItemIn = Schemas['DashboardItemIn'];
export type FilterIn = Schemas['DashboardFilterIn'];
export type ChartSummary = Schemas['DashboardChartSummary'];
/** A data call; `currency` (the viewer's switcher) wins over the board's default and each chart's own. */
export type DataIn = Schemas['DashboardDataIn'] & { currency?: string };
/** A filter's option list; `currency` is the board's switcher pick, as with the data call. */
export type FilterOptionsIn = Schemas['DashboardFilterOptionsIn'] & { currency?: string };

export const DASHBOARDS_KEY = ['dashboards'] as const;

export const dashboardKeys = {
  list: (state: IDashboardListState) => [...DASHBOARDS_KEY, 'list', state] as const,
  picker: [...DASHBOARDS_KEY, 'picker'] as const,
  document: (slug: string) => [...DASHBOARDS_KEY, 'document', slug] as const,
  view: (slug: string, draft: boolean | null, version: number | null) =>
    [...DASHBOARDS_KEY, 'view', slug, draft, version] as const,
  views: (id: number) => [...DASHBOARDS_KEY, 'saved-views', id] as const,
  versions: (id: number, page: number) => [...DASHBOARDS_KEY, 'versions', id, page] as const,
  version: (id: number, version: number) => [...DASHBOARDS_KEY, 'version', id, version] as const,
  dependencies: (id: number) => [...DASHBOARDS_KEY, 'dependencies', id] as const,
  public: (token: string) => ['public-dashboard', token] as const
};

const byId = (id: number) => ({ params: { path: { dashboard_id: id } } });

// ── The list ────────────────────────────────────────────────────────────────────────────────────

export function useDashboards(state: IDashboardListState) {
  return useQuery({
    queryKey: dashboardKeys.list(state),
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/dashboards', {
          params: {
            query: {
              page: state.page,
              page_size: PAGE_SIZE,
              sort: state.sort,
              q: state.q || undefined,
              favorites: state.scope === 'favorites' || undefined,
              archived: state.scope === 'archived' || undefined
            }
          }
        })
      ),
    placeholderData: keepPreviousData
  });
}

/** The chart editor's "Add to board" list: the 20 most recently changed (its search filters these). */
export function useDashboardPicker(enabled: boolean) {
  return useQuery({
    queryKey: dashboardKeys.picker,
    queryFn: () =>
      unwrap(api.GET('/api/v2/dashboards', { params: { query: { page: 1, page_size: 20, sort: '-updated_at' } } })),
    enabled
  });
}

export function createDashboard(name?: string): Promise<Dashboard> {
  return unwrap(
    api.POST('/api/v2/dashboards', {
      body: { name: name ?? null, description: null, settings: {}, refresh_schedule: { enabled: false } }
    })
  );
}

export function patchDashboard(id: number, body: Schemas['DashboardPatchIn']): Promise<Dashboard> {
  return unwrap(api.PATCH('/api/v2/dashboards/{dashboard_id}', { ...byId(id), body }));
}

export function deleteDashboard(id: number): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/dashboards/{dashboard_id}', byId(id)));
}

export function setDashboardFavorite(id: number, on: boolean): Promise<{ is_favorite: boolean }> {
  return on
    ? unwrap(api.PUT('/api/v2/dashboards/{dashboard_id}/favorite', byId(id)))
    : unwrap(api.DELETE('/api/v2/dashboards/{dashboard_id}/favorite', byId(id)));
}

export function duplicateDashboard(id: number, name?: string): Promise<Dashboard> {
  return unwrap(
    api.POST('/api/v2/dashboards/{dashboard_id}/duplicate', {
      ...byId(id),
      body: { name: name ?? null, copy_charts: false }
    })
  );
}

/** Saves the definition file "Import board" accepts, as `<slug>.dashboard.json`. */
export async function exportDashboard(id: number, slug: string): Promise<void> {
  const response = await fetch(`/api/v2/dashboards/${id}/export`, { credentials: 'same-origin' });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const error = (body as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiError(response.status, error?.code ?? 'export_failed', error?.message ?? "Couldn't export it.");
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = `${slug}.dashboard.json`;
  link.click();
  URL.revokeObjectURL(url);
}

export function importDashboard(file: File, name: string, datasetMap: Record<string, number>): Promise<Dashboard> {
  const form = new FormData();
  form.append('file', file);
  form.append('name', name);
  form.append('dataset_map', JSON.stringify(datasetMap));
  return postForm<Dashboard>('/api/v2/dashboards/import', form);
}

// ── The editor ──────────────────────────────────────────────────────────────────────────────────

export function getDocument(slug: string): Promise<DashboardDocument> {
  return unwrap(api.GET('/api/v2/dashboards/by-slug/{slug}/document', { params: { path: { slug } } }));
}

export function useDashboardDocument(slug: string) {
  return useQuery({
    queryKey: dashboardKeys.document(slug),
    queryFn: () => getDocument(slug),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2
  });
}

export interface ISaved {
  document: DashboardDocument;
  warnings: string[];
}

export async function saveDocument(id: number, body: DocumentIn): Promise<ISaved> {
  // The reply's `meta.warnings` isn't in the generated types: the server adds it to the save reply only.
  const request = api.PUT('/api/v2/dashboards/{dashboard_id}/document', { ...byId(id), body }) as unknown as Promise<{
    data?: { data: DashboardDocument; meta: unknown };
    error?: unknown;
    response: Response;
  }>;
  const reply = await unwrapPage(request);
  const warnings = (reply.meta as { warnings?: unknown } | undefined)?.warnings;
  return { document: reply.data, warnings: Array.isArray(warnings) ? warnings.map(String) : [] };
}

export function setSchedule(id: number, body: Schemas['DashboardScheduleIn']): Promise<Dashboard> {
  return unwrap(api.PUT('/api/v2/dashboards/{dashboard_id}/refresh-schedule', { ...byId(id), body }));
}

// ── Reading ─────────────────────────────────────────────────────────────────────────────────────

export function useDashboardView(slug: string, draft: boolean | null, version: number | null) {
  return useQuery({
    queryKey: dashboardKeys.view(slug, draft, version),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/dashboards/by-slug/{slug}/view', {
          params: { path: { slug }, query: { draft: draft ?? undefined, version: version ?? undefined } }
        })
      ),
    placeholderData: keepPreviousData,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2
  });
}

export function fetchTileData(id: number, body: DataIn, signal?: AbortSignal): Promise<DataReply> {
  return unwrap(api.POST('/api/v2/dashboards/{dashboard_id}/data', { ...byId(id), body, signal }));
}

export function fetchFilterOptions(
  id: number,
  key: string,
  body: FilterOptionsIn,
  signal?: AbortSignal
): Promise<FilterOptions> {
  return unwrap(
    api.POST('/api/v2/dashboards/{dashboard_id}/filters/{key}/options', {
      params: { path: { dashboard_id: id, key } },
      body,
      signal
    })
  );
}

export function refreshDashboard(id: number): Promise<Schemas['DashboardRefreshOut']> {
  return unwrap(api.POST('/api/v2/dashboards/{dashboard_id}/refresh', byId(id)));
}

export function useDependencies(id: number | null) {
  return useQuery({
    queryKey: dashboardKeys.dependencies(id ?? 0),
    queryFn: () => unwrap(api.GET('/api/v2/dashboards/{dashboard_id}/dependencies', byId(id ?? 0))),
    enabled: id !== null
  });
}

// ── Versions ────────────────────────────────────────────────────────────────────────────────────

export const VERSIONS_PAGE = 20;

export function useVersions(id: number | null, page: number) {
  return useQuery({
    queryKey: dashboardKeys.versions(id ?? 0, page),
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/dashboards/{dashboard_id}/versions', {
          params: { path: { dashboard_id: id ?? 0 }, query: { page, page_size: VERSIONS_PAGE } }
        })
      ),
    enabled: id !== null
  });
}

export function getVersion(id: number, version: number): Promise<VersionDetail> {
  return unwrap(
    api.GET('/api/v2/dashboards/{dashboard_id}/versions/{version}', {
      params: { path: { dashboard_id: id, version } }
    })
  );
}

export function restoreVersion(id: number, version: number, baseVersion: number): Promise<Dashboard> {
  return unwrap(
    api.POST('/api/v2/dashboards/{dashboard_id}/versions/{version}/restore', {
      params: { path: { dashboard_id: id, version } },
      body: { base_version: baseVersion }
    })
  );
}

// ── Saved views ─────────────────────────────────────────────────────────────────────────────────

export function useSavedViews(id: number | null) {
  return useQuery({
    queryKey: dashboardKeys.views(id ?? 0),
    queryFn: () => unwrap(api.GET('/api/v2/dashboards/{dashboard_id}/saved-views', byId(id ?? 0))),
    enabled: id !== null
  });
}

export function createSavedView(id: number, body: Schemas['SavedViewIn']): Promise<SavedView> {
  return unwrap(api.POST('/api/v2/dashboards/{dashboard_id}/saved-views', { ...byId(id), body }));
}

export function updateSavedView(id: number, viewId: number, body: Schemas['SavedViewPatch']): Promise<SavedView> {
  return unwrap(
    api.PATCH('/api/v2/dashboards/{dashboard_id}/saved-views/{view_id}', {
      params: { path: { dashboard_id: id, view_id: viewId } },
      body
    })
  );
}

export function deleteSavedView(id: number, viewId: number): Promise<unknown> {
  return unwrap(
    api.DELETE('/api/v2/dashboards/{dashboard_id}/saved-views/{view_id}', {
      params: { path: { dashboard_id: id, view_id: viewId } }
    })
  );
}

// ── The public page (no session) ────────────────────────────────────────────────────────────────

/** Embeds that limit rows by viewer send the host site's token with every call (plan 06, 4.4). */
function viewerHeaders(viewerToken?: string | null): { headers?: Record<string, string> } {
  return viewerToken ? { headers: { 'X-Viewer-Token': viewerToken } } : {};
}

export function usePublicDashboard(token: string, viewerToken?: string | null) {
  return useQuery({
    queryKey: dashboardKeys.public(token),
    queryFn: (): Promise<PublicDashboard> =>
      unwrap(
        api.GET('/api/v2/public/dashboards/{token}', { params: { path: { token } }, ...viewerHeaders(viewerToken) })
      ),
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2
  });
}

export function fetchPublicData(
  token: string,
  body: DataIn,
  signal?: AbortSignal,
  viewerToken?: string | null
): Promise<DataReply> {
  return unwrap(
    api.POST('/api/v2/public/dashboards/{token}/data', {
      params: { path: { token } },
      body,
      signal,
      ...viewerHeaders(viewerToken)
    })
  );
}

export function fetchPublicFilterOptions(
  token: string,
  key: string,
  body: FilterOptionsIn,
  signal?: AbortSignal,
  viewerToken?: string | null
): Promise<FilterOptions> {
  return unwrap(
    api.POST('/api/v2/public/dashboards/{token}/filters/{key}/options', {
      params: { path: { token, key } },
      body,
      signal,
      ...viewerHeaders(viewerToken)
    })
  );
}

/** Checks a renewed viewer token before the page switches to it. */
export function checkPublicViewer(token: string, viewerToken: string): Promise<PublicDashboard> {
  return unwrap(
    api.GET('/api/v2/public/dashboards/{token}', { params: { path: { token } }, ...viewerHeaders(viewerToken) })
  );
}

/** A protected link's password; the reply sets the unlock cookie (12 hours). */
export function unlockPublicDashboard(token: string, password: string): Promise<{ unlocked: boolean }> {
  return unwrap(
    api.POST('/api/v2/public/dashboards/{token}/unlock', { params: { path: { token } }, body: { password } })
  );
}

/** One open per visitor per 30 minutes (plan 06, 4.5), with the page shown (plan 13 4.13); the server
 * de-duplicates. `tabKey`: `""` the first tab, a tab key, null the cover page. */
export function countPublicOpen(
  token: string,
  visitorId: string,
  tabKey: string | null = null
): Promise<{ counted: boolean }> {
  return unwrap(
    api.POST('/api/v2/public/dashboards/{token}/opens', {
      params: { path: { token } },
      body: { visitor_id: visitorId, tab_key: tabKey }
    })
  );
}

// ── Currencies (the board's switcher and default) ───────────────────────────────────────────────

/**
 * `GET /fx`: the workspace currency, the base and every currency with a rate (any member may read it). Its
 * key sits under `['fx']`, so a change to the rates in Settings that refreshes `['fx']` refreshes it too. A
 * server without currencies answers with an error: the board then simply shows no switcher.
 */
export function useFxSummary(enabled = true) {
  return useQuery({
    queryKey: ['fx', 'summary'] as const,
    queryFn: () => requestJson<IFxSummary>('GET', '/api/v2/fx'),
    enabled,
    staleTime: 5 * 60_000,
    retry: false
  });
}

// ── The editor's chart list (3.12) ──────────────────────────────────────────────────────────────

/** The Add panel's CHARTS: the 100 most recently changed charts. */
export function useChartChoices() {
  return useQuery({
    queryKey: [...DASHBOARDS_KEY, 'chart-choices'],
    queryFn: () =>
      unwrapPage(api.GET('/api/v2/charts', { params: { query: { page: 1, page_size: 100, sort: '-updated_at' } } }))
  });
}
