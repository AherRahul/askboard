/**
 * The AI connectors requests (plan 09, sections 6.1 to 6.6) and their query keys, through the typed client.
 *
 * The settings page loads GET /mcp/overview first (banner, sections, the member's choices), then GET /mcp/settings
 * for managers only and GET /mcp/connections for the section that lists them. Every change invalidates the keys
 * that show it (everything under MCP_QUERY).
 */
import { api, unwrap, unwrapPage } from '../../shared/api/client';
import type { IMcpPolicy, SecretMethod } from './mcp-types';

// ── Query keys ──────────────────────────────────────────────────────────────────────────────────

export const MCP_QUERY = ['mcp'] as const;
export const OVERVIEW_QUERY = ['mcp', 'overview'] as const;
export const POLICY_QUERY = ['mcp', 'settings'] as const;
/** The member's own active keys and apps (Personal keys and clients). */
export const MY_CONNECTIONS_QUERY = ['mcp', 'connections', 'mine'] as const;
/** Everyone's, for Who uses AI connectors. */
export const allConnectionsQuery = (includeEnded: boolean, page: number) =>
  ['mcp', 'connections', 'all', includeEnded, page] as const;
export const OAUTH_CLIENTS_QUERY = ['mcp', 'oauth-clients'] as const;
export const connectQuery = (requestId: string) => ['mcp', 'connect', requestId] as const;

/** Who uses AI connectors: 50 rows a page (ours, 3.15). */
export const MEMBERS_PAGE_SIZE = 50;

// ── Overview and policy ─────────────────────────────────────────────────────────────────────────

export function getOverview() {
  return unwrap(api.GET('/api/v2/mcp/overview'));
}

export function getPolicy() {
  return unwrap(api.GET('/api/v2/mcp/settings'));
}

/** Any subset of the fields plus `version` (409 stale_settings when someone else saved meanwhile). */
export function putPolicy(body: Partial<IMcpPolicy>) {
  return unwrap(api.PUT('/api/v2/mcp/settings', { body }));
}

// ── Connections ─────────────────────────────────────────────────────────────────────────────────

/** The member's own active keys and apps; at most 20 keys, so the first 100 rows are all of them. */
export function listMyConnections() {
  return unwrap(api.GET('/api/v2/mcp/connections', { params: { query: { page_size: 100 } } }));
}

export function listAllConnections(includeEnded: boolean, page: number) {
  return unwrapPage(
    api.GET('/api/v2/mcp/connections', {
      params: { query: { scope: 'all', include_ended: includeEnded, page, page_size: MEMBERS_PAGE_SIZE } }
    })
  );
}

/** Edit key: narrow only (422 cannot_widen otherwise). */
export function narrowConnection(id: number, body: { access: string[]; toolsets: string[] }) {
  return unwrap(
    api.PATCH('/api/v2/mcp/connections/{mcp_connection_id}', { params: { path: { mcp_connection_id: id } }, body })
  );
}

/** Revoke a key, disconnect an app, or (a manager) revoke anyone's; the reply carries the toast text. */
export function stopConnection(id: number) {
  return unwrap(
    api.DELETE('/api/v2/mcp/connections/{mcp_connection_id}', { params: { path: { mcp_connection_id: id } } })
  );
}

// ── Confirm it's you, and keys ──────────────────────────────────────────────────────────────────

/** A key's code email names the key; an app's names the client of the sign-in request. */
export type CodePurpose = { purpose: 'api_key'; name?: string } | { purpose: 'connect_ai'; request: string };

export function sendCode(body: CodePurpose) {
  return unwrap(api.POST('/api/v2/mcp/verification-code', { body }));
}

export interface INewKey {
  name: string;
  expires_in_days: number;
  access: string[];
  toolsets: string[];
  code: string;
}

export function createKey(body: INewKey) {
  return unwrap(api.POST('/api/v2/mcp/keys', { body }));
}

// ── OAuth clients (admin) ───────────────────────────────────────────────────────────────────────

export function listOAuthClients() {
  return unwrap(api.GET('/api/v2/mcp/oauth-clients'));
}

export function createOAuthClient(body: {
  name: string;
  redirect_uris: string[];
  token_endpoint_auth_method: SecretMethod;
}) {
  return unwrap(api.POST('/api/v2/mcp/oauth-clients', { body }));
}

export function rotateOAuthClient(id: number) {
  return unwrap(
    api.POST('/api/v2/mcp/oauth-clients/{oauth_client_id}/rotate', { params: { path: { oauth_client_id: id } } })
  );
}

export function deleteOAuthClient(id: number) {
  return unwrap(
    api.DELETE('/api/v2/mcp/oauth-clients/{oauth_client_id}', { params: { path: { oauth_client_id: id } } })
  );
}

// ── Connect an AI app (consent) ─────────────────────────────────────────────────────────────────

export function getConnectRequest(requestId: string) {
  return unwrap(api.GET('/api/v2/mcp/connect/{request_id}', { params: { path: { request_id: requestId } } }));
}

export function allowConnect(requestId: string, body: { access: string[]; toolsets: string[]; code: string }) {
  return unwrap(
    api.POST('/api/v2/mcp/connect/{request_id}/allow', { params: { path: { request_id: requestId } }, body })
  );
}

export function denyConnect(requestId: string) {
  return unwrap(api.POST('/api/v2/mcp/connect/{request_id}/deny', { params: { path: { request_id: requestId } } }));
}
