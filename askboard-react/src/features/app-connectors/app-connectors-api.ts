/**
 * App connectors' own calls (plan 13, section 6.12):
 *
 *   POST /connections/{id}/sync             "Update now" (202; 409 sync_running while one runs)
 *   POST /connections/{id}/tally-program    "Get the Tally program": a zip with a new key, the old key stops
 *   GET  /connectors/oauth/grants/{id}      who a saved "Your own account" sign-in belongs to
 *
 * The sign-in pop-up itself opens GET /connectors/oauth/{provider}/start (a page, not a fetch).
 */
import { useQuery } from '@tanstack/react-query';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { ConnectorGrant, SyncStarted, TALLY_ZIP_NAME } from './app-connectors-logic';

export function syncNow(connectionId: number): Promise<SyncStarted> {
  return unwrap(
    api.POST('/api/v2/connections/{connection_id}/sync', { params: { path: { connection_id: connectionId } } })
  );
}

function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Give the browser a moment to start the download before the address goes.
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Downloads the program's zip (a new key each time). */
export async function downloadTallyProgram(connectionId: number): Promise<void> {
  const result = await api.POST('/api/v2/connections/{connection_id}/tally-program', {
    params: { path: { connection_id: connectionId } },
    parseAs: 'blob'
  });
  const { response } = result;
  if (!response.ok || !result.data) {
    const body = (result.error ?? null) as {
      error?: { code?: string; message?: string; request_id?: string };
    } | null;
    throw new ApiError(
      response.status,
      body?.error?.code ?? 'download_failed',
      body?.error?.message ?? "The program couldn't be downloaded. Try again.",
      {},
      body?.error?.request_id ?? null
    );
  }
  saveBlob(result.data as Blob, TALLY_ZIP_NAME);
}

/** The saved sign-in's account, for "Signed in as {email}" in the edit form. */
export function useConnectorGrant(grantId: number | null) {
  return useQuery<ConnectorGrant>({
    queryKey: ['connectors', 'grant', grantId],
    queryFn: () =>
      unwrap(api.GET('/api/v2/connectors/oauth/grants/{grant_id}', { params: { path: { grant_id: grantId! } } })),
    enabled: grantId !== null,
    staleTime: Infinity,
    retry: false
  });
}
