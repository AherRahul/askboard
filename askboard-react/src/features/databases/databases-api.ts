/**
 * The Sources page's calls (plan 01, section 6), as TanStack Query hooks and plain functions.
 *
 *   GET  /connections/types            the registry: picker tiles and form fields
 *   GET  /connections                  the list (every page of 100, filtered in the browser)
 *   GET  /connections/{id}             the edit dialog's prefill
 *   POST /connections, PATCH /{id}     server connections
 *   POST /connections/upload           a file connection (multipart, with progress)
 *   POST /connections/{id}/upload      a new file for a file connection
 *   POST /connections/test, /test/upload, /{id}/test
 *   POST /{id}/duplicate, GET /{id}/dependencies, DELETE /{id}[?force=true]
 */
import { QueryClient, useQuery } from '@tanstack/react-query';
import { api, postForm, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { anySyncRunning, SYNC_POLL_MS } from '../app-connectors/app-connectors-logic';
import type { Connection, ConnectionDetail, ConnectionForm, ConnectionType, TestResult } from './databases-logic';

export const DATABASES_KEY = ['connections'] as const;
const TYPES_KEY = ['connections', 'types'] as const;
const LIST_KEY = ['connections', 'list'] as const;

export function useConnectionTypes() {
  return useQuery({
    queryKey: TYPES_KEY,
    queryFn: () => unwrap(api.GET('/api/v2/connections/types')),
    staleTime: Infinity
  });
}

const PAGE_SIZE = 100;
const MAX_PAGES = 50;

/** Every connection, read 100 at a time; the page then counts, filters and pages them in the browser. */
async function fetchAll(): Promise<Connection[]> {
  const all: Connection[] = [];
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const body = await unwrapPage(
      api.GET('/api/v2/connections', { params: { query: { page, page_size: PAGE_SIZE } } })
    );
    all.push(...body.data);
    if (all.length >= body.meta.total || body.data.length < PAGE_SIZE) break;
  }
  return all;
}

/**
 * Every connection; `enabled` false for a page that may be opened without databases.read. While an app
 * connection's copy is being made the list refreshes itself every 2 s, so its card moves on (plan 13, 3.14).
 */
export function useConnections(enabled = true) {
  return useQuery({
    queryKey: LIST_KEY,
    queryFn: fetchAll,
    enabled,
    refetchInterval: (query) => (anySyncRunning(query.state.data ?? []) ? SYNC_POLL_MS : false)
  });
}

export function refreshConnections(queryClient: QueryClient): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: DATABASES_KEY });
}

export function getConnection(id: number): Promise<ConnectionDetail> {
  return unwrap(api.GET('/api/v2/connections/{connection_id}', { params: { path: { connection_id: id } } }));
}

// ── Servers ─────────────────────────────────────────────────────────────────────────────────────

export function createConnection(body: ConnectionForm): Promise<ConnectionDetail> {
  return unwrap(api.POST('/api/v2/connections', { body }));
}

export function updateConnection(id: number, body: ConnectionForm): Promise<ConnectionDetail> {
  return unwrap(api.PATCH('/api/v2/connections/{connection_id}', { params: { path: { connection_id: id } }, body }));
}

/** Test the form's values; in edit mode `connection_id` lets blank secrets fall back to the saved ones. */
export function testForm(body: ConnectionForm): Promise<TestResult> {
  return unwrap(api.POST('/api/v2/connections/test', { body }));
}

export function testSaved(id: number): Promise<TestResult> {
  return unwrap(api.POST('/api/v2/connections/{connection_id}/test', { params: { path: { connection_id: id } } }));
}

// ── Files ───────────────────────────────────────────────────────────────────────────────────────

export interface IUploadFields {
  name: string;
  type: ConnectionType;
  file: File;
  metadata: Record<string, unknown>;
  extra: Record<string, unknown>;
  secureExtra?: Record<string, unknown>;
}

export function uploadConnection(
  fields: IUploadFields,
  onProgress: (fraction: number) => void
): Promise<ConnectionDetail> {
  const form = new FormData();
  form.append('name', fields.name);
  form.append('db_type', fields.type.db_type);
  form.append('metadata_json', JSON.stringify(fields.metadata));
  form.append('extra_json', JSON.stringify(fields.extra));
  if (fields.secureExtra) form.append('secure_extra', JSON.stringify(fields.secureExtra));
  form.append('file', fields.file);
  return postForm('/api/v2/connections/upload', form, { onProgress });
}

export function testUpload(type: ConnectionType, file: File): Promise<TestResult> {
  const form = new FormData();
  form.append('db_type', type.db_type);
  form.append('file', file);
  return postForm('/api/v2/connections/test/upload', form);
}

export type ReplaceFileReply = Schemas['ReplaceFileOut'];

export function replaceFile(id: number, file: File, onProgress: (fraction: number) => void): Promise<ReplaceFileReply> {
  const form = new FormData();
  form.append('file', file);
  return postForm(`/api/v2/connections/${id}/upload`, form, { onProgress });
}

// ── Card actions ────────────────────────────────────────────────────────────────────────────────

export function duplicateConnection(id: number): Promise<ConnectionDetail> {
  return unwrap(api.POST('/api/v2/connections/{connection_id}/duplicate', { params: { path: { connection_id: id } } }));
}

export type Dependencies = Schemas['DependenciesOut'];

export function getDependencies(id: number): Promise<Dependencies> {
  return unwrap(
    api.GET('/api/v2/connections/{connection_id}/dependencies', { params: { path: { connection_id: id } } })
  );
}

export function deleteConnection(id: number, force: boolean): Promise<unknown> {
  return unwrap(
    api.DELETE('/api/v2/connections/{connection_id}', { params: { path: { connection_id: id }, query: { force } } })
  );
}
