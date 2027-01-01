/**
 * TV screens' calls (plan 06, sections 3.14 to 3.17 and 6.6).
 *
 * Signed in: the TV screens page and its dialogs. No sign-in: the /tv page's code and claim, then the TV's own
 * calls with its device token in `Authorization: TV {token}`.
 */
import { useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap } from '../../shared/api/client';
import type { DataIn, DataReply } from '../dashboards/dashboards-api';

export type TvScreen = Schemas['TvScreenOut'];
export type TvStatus = TvScreen['status'];
export type TvOptions = Schemas['TvOptionsOut'];
export type TvScreenIn = Schemas['TvScreenIn'];
export type TvScreenPatch = Schemas['TvScreenPatch'];
export type TvCode = Schemas['TvCodeOut'];
export type TvPlaylist = Schemas['TvPlaylistOut'];
export type TvPlaylistDashboard = Schemas['TvPlaylistDashboardOut'];

export const TV_KEY = ['tv-screens'] as const;

const byId = (id: number) => ({ params: { path: { screen_id: id } } });

// ── The TV screens page ─────────────────────────────────────────────────────────────────────────

/** The list; polled every 30 s so "Playing", "Offline since ..." and a newly paired TV show up by themselves. */
export function useTvScreens(enabled = true) {
  return useQuery({
    queryKey: [...TV_KEY, 'list'],
    queryFn: () => unwrap(api.GET('/api/v2/tv-screens')),
    refetchInterval: 30_000,
    enabled
  });
}

export function useTvOptions(enabled = true) {
  return useQuery({
    queryKey: [...TV_KEY, 'options'],
    queryFn: () => unwrap(api.GET('/api/v2/tv-screens/options')),
    enabled
  });
}

export function addTv(body: TvScreenIn): Promise<TvScreen> {
  return unwrap(api.POST('/api/v2/tv-screens', { body }));
}

export function updateTv(id: number, body: TvScreenPatch): Promise<TvScreen> {
  return unwrap(api.PATCH('/api/v2/tv-screens/{screen_id}', { ...byId(id), body }));
}

export function connectTv(id: number, code: string): Promise<TvScreen> {
  return unwrap(api.POST('/api/v2/tv-screens/{screen_id}/connect', { ...byId(id), body: { code } }));
}

export function removeTv(id: number): Promise<{ id: number; deleted: boolean }> {
  return unwrap(api.DELETE('/api/v2/tv-screens/{screen_id}', byId(id)));
}

// ── The TV itself ───────────────────────────────────────────────────────────────────────────────

const asTv = (token: string) => ({ headers: { Authorization: `TV ${token}` } });

export function newTvCode(): Promise<TvCode> {
  return unwrap(api.POST('/api/v2/public/tv/code'));
}

/** The device token once someone has added this TV; null until then. */
export async function claimTv(claim: string): Promise<string | null> {
  const reply = await unwrap(api.POST('/api/v2/public/tv/claim', { body: { claim } }));
  return reply.token ?? null;
}

/** The heartbeat: what to play (nothing while paused). */
export function fetchPlaylist(token: string): Promise<TvPlaylist> {
  return unwrap(api.GET('/api/v2/public/tv/playlist', asTv(token)));
}

export function fetchTvData(
  token: string,
  dashboardId: number,
  body: DataIn,
  signal?: AbortSignal
): Promise<DataReply> {
  return unwrap(
    api.POST('/api/v2/public/tv/dashboards/{dashboard_id}/data', {
      params: { path: { dashboard_id: dashboardId } },
      body,
      signal,
      ...asTv(token)
    })
  );
}
