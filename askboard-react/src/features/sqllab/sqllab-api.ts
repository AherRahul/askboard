/**
 * The SQL editor's calls (plan 02, section 6), as plain functions and TanStack Query hooks.
 *
 *   GET  /sql/connections                         the SOURCE list (connections shown in the SQL editor)
 *   GET  /connections/{id}/schemas|tables|columns the schema browser (phase 01 routes)
 *   POST /sql/run, /sql/export                    background jobs; GET /jobs/{id}, /results, /download
 *   POST /jobs/{id}/cancel                        Stop
 *   POST /sql/explain, /sql/format                synchronous
 *   POST /sql/links, GET /sql/links/{key}         Share
 *   GET  /saved-queries/{id}, /query-history/{id} opening the SQL editor from those pages
 */
import { QueryClient, useQuery } from '@tanstack/react-query';
import { api, Schemas, sendKeepalive, unwrap } from '../../shared/api/client';

export type SqlConnection = Schemas['SqlConnectionOut'];
export type Job = Schemas['JobOut'];
export type Results = Schemas['ResultsOut'];
export type TableInfo = Schemas['TableOut'];
export type ColumnMeta = Schemas['ColumnOut'];
export type HistoryItem = Schemas['HistoryOut'];
export type SavedQuery = Schemas['SavedQueryOut'];
export type LinkDetail = Schemas['LinkDetail'];

// ── Metadata ────────────────────────────────────────────────────────────────────────────────────

export const sqlKeys = {
  connections: ['sqllab', 'connections'] as const,
  schemas: (connectionId: number) => ['sqllab', 'schemas', connectionId] as const,
  tables: (connectionId: number, schema: string) => ['sqllab', 'tables', connectionId, schema] as const,
  columnsOf: (connectionId: number) => ['sqllab', 'columns', connectionId] as const,
  columns: (connectionId: number, schema: string, table: string) =>
    ['sqllab', 'columns', connectionId, schema, table] as const,
  history: ['sqllab', 'history'] as const
};

export function useSqlConnections() {
  return useQuery({
    queryKey: sqlKeys.connections,
    queryFn: () => unwrap(api.GET('/api/v2/sql/connections')),
    staleTime: 60_000
  });
}

export interface ISchemas {
  names: string[];
  defaultSchema: string | null;
}

export async function fetchSchemas(connectionId: number, refresh = false): Promise<ISchemas> {
  const result = await api.GET('/api/v2/connections/{connection_id}/schemas', {
    params: { path: { connection_id: connectionId }, query: { refresh } }
  });
  const names = await unwrap(Promise.resolve(result));
  // The reply's meta (not in the typed envelope) names the schema the connection starts in.
  const meta = (result.data as { meta?: { default_schema?: string | null } } | undefined)?.meta;
  return { names, defaultSchema: meta?.default_schema ?? null };
}

export function fetchTables(connectionId: number, schema: string, refresh = false): Promise<TableInfo[]> {
  return unwrap(
    api.GET('/api/v2/connections/{connection_id}/tables', {
      params: { path: { connection_id: connectionId }, query: { schema, refresh } }
    })
  );
}

export function fetchColumns(connectionId: number, schema: string, table: string): Promise<ColumnMeta[]> {
  return unwrap(
    api.GET('/api/v2/connections/{connection_id}/columns', {
      params: { path: { connection_id: connectionId }, query: { schema, table } }
    })
  );
}

export function useSchemas(connectionId: number | null) {
  return useQuery({
    queryKey: sqlKeys.schemas(connectionId ?? 0),
    queryFn: () => fetchSchemas(connectionId as number),
    enabled: connectionId !== null,
    staleTime: 5 * 60_000
  });
}

export function useTables(connectionId: number | null, schema: string | null) {
  return useQuery({
    queryKey: sqlKeys.tables(connectionId ?? 0, schema ?? ''),
    queryFn: () => fetchTables(connectionId as number, schema as string),
    enabled: connectionId !== null && Boolean(schema),
    staleTime: 5 * 60_000
  });
}

/** A table's columns, from the cache when they were loaded before (the tree and autocomplete share them). */
export function loadColumns(
  queryClient: QueryClient,
  connectionId: number,
  schema: string,
  table: string
): Promise<ColumnMeta[]> {
  return queryClient.fetchQuery({
    queryKey: sqlKeys.columns(connectionId, schema, table),
    queryFn: () => fetchColumns(connectionId, schema, table),
    staleTime: 5 * 60_000
  });
}

/** Refresh: reload schemas and tables past the server's cache and forget every loaded column list. */
export async function refreshMetadata(
  queryClient: QueryClient,
  connectionId: number,
  schema: string | null
): Promise<void> {
  const schemas = await fetchSchemas(connectionId, true);
  queryClient.setQueryData(sqlKeys.schemas(connectionId), schemas);
  queryClient.removeQueries({ queryKey: sqlKeys.columnsOf(connectionId) });
  if (schema && schemas.names.includes(schema)) {
    queryClient.setQueryData(sqlKeys.tables(connectionId, schema), await fetchTables(connectionId, schema, true));
  }
}

// ── Runs and jobs ───────────────────────────────────────────────────────────────────────────────

export interface IRunRequest {
  connectionId: number;
  sql: string;
  schema: string | null;
  offset: number;
  recordHistory: boolean;
}

export function submitRun(request: IRunRequest): Promise<Job> {
  // `inline` (the Python editor's preview, phase 11) would answer with rows instead of a job: never set here.
  return unwrap(
    api.POST('/api/v2/sql/run', {
      body: {
        connection_id: request.connectionId,
        sql: request.sql,
        schema: request.schema,
        cache_seconds: 0,
        fetch_size: 500,
        offset: request.offset,
        source: 'sql_lab',
        record_history: request.recordHistory,
        inline: false,
        preview: false
      }
    })
  );
}

export function submitExport(connectionId: number, sql: string, schema: string | null): Promise<Job> {
  return unwrap(api.POST('/api/v2/sql/export', { body: { connection_id: connectionId, sql, schema } }));
}

export function getJob(jobId: string): Promise<Job> {
  return unwrap(api.GET('/api/v2/jobs/{job_id}', { params: { path: { job_id: jobId } } }));
}

export function getResults(jobId: string): Promise<Results> {
  return unwrap(api.GET('/api/v2/jobs/{job_id}/results', { params: { path: { job_id: jobId } } }));
}

export function cancelJob(jobId: string): Promise<Job> {
  return unwrap(api.POST('/api/v2/jobs/{job_id}/cancel', { params: { path: { job_id: jobId } } }));
}

/** Stop a job while the page goes away: a keepalive request outlives the page (sendBeacon can't send CSRF). */
export function cancelOnUnload(jobId: string): void {
  sendKeepalive(`/api/v2/jobs/${encodeURIComponent(jobId)}/cancel`);
}

/** Where the browser fetches a finished Download all. */
export function downloadUrl(jobId: string): string {
  return `/api/v2/jobs/${encodeURIComponent(jobId)}/download`;
}

export async function explainSql(connectionId: number, sql: string, schema: string | null): Promise<string> {
  const reply = await unwrap(api.POST('/api/v2/sql/explain', { body: { connection_id: connectionId, sql, schema } }));
  return reply.plan;
}

export async function formatSql(connectionId: number, sql: string): Promise<string> {
  const reply = await unwrap(api.POST('/api/v2/sql/format', { body: { connection_id: connectionId, sql } }));
  return reply.sql;
}

export function createLink(connectionId: number, sql: string, schema: string | null): Promise<Schemas['LinkOut']> {
  return unwrap(api.POST('/api/v2/sql/links', { body: { connection_id: connectionId, sql, schema } }));
}

export function getLink(key: string): Promise<LinkDetail> {
  return unwrap(api.GET('/api/v2/sql/links/{key}', { params: { path: { key } } }));
}

// ── Saved queries and history, as the SQL editor uses them ──────────────────────────────────────

export function getSavedQuery(id: number): Promise<SavedQuery> {
  return unwrap(api.GET('/api/v2/saved-queries/{saved_query_id}', { params: { path: { saved_query_id: id } } }));
}

export function createSavedQuery(body: Schemas['SavedQueryIn']): Promise<SavedQuery> {
  return unwrap(api.POST('/api/v2/saved-queries', { body }));
}

export function updateSavedQuery(id: number, body: Schemas['SavedQueryPatch']): Promise<SavedQuery> {
  return unwrap(
    api.PATCH('/api/v2/saved-queries/{saved_query_id}', { params: { path: { saved_query_id: id } }, body })
  );
}

export function getHistoryItem(id: number): Promise<HistoryItem> {
  return unwrap(api.GET('/api/v2/query-history/{history_id}', { params: { path: { history_id: id } } }));
}

/** The History tab: this person's last 50 runs on every connection, newest first. */
export function useMyHistory() {
  return useQuery({
    queryKey: sqlKeys.history,
    queryFn: () => unwrap(api.GET('/api/v2/query-history', { params: { query: { mine: true, page_size: 50 } } }))
  });
}
