/**
 * The Data glossary's calls (plan 08, 6.10):
 *
 *   GET  /connections/{id}/context/tables                    the live tables with their state, and readiness
 *   GET  /connections/{id}/context/tables/{table}?schema=    one table's description and columns
 *   POST /connections/{id}/context/tables/{table}/sync       Read Columns & Sample Values (and Re-sync Columns)
 *   PUT  /connections/{id}/context/tables/{table}            Save Changes
 */
import { useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap } from '../../shared/api/client';

export const CONTEXT_KEY = ['data-context'] as const;

export const contextKeys = {
  tables: (connectionId: number) => [...CONTEXT_KEY, connectionId, 'tables'] as const,
  table: (connectionId: number, schema: string | null, table: string) =>
    [...CONTEXT_KEY, connectionId, 'table', schema ?? '', table] as const
};

export function useContextTables(connectionId: number | null) {
  return useQuery({
    queryKey: contextKeys.tables(connectionId ?? 0),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/connections/{connection_id}/context/tables', {
          params: { path: { connection_id: connectionId ?? 0 } }
        })
      ),
    enabled: connectionId !== null
  });
}

export function useContextTable(connectionId: number | null, schema: string | null, table: string | null) {
  return useQuery({
    queryKey: contextKeys.table(connectionId ?? 0, schema, table ?? ''),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/connections/{connection_id}/context/tables/{table}', {
          params: { path: { connection_id: connectionId ?? 0, table: table ?? '' }, query: { schema } }
        })
      ),
    enabled: connectionId !== null && table !== null
  });
}

export function syncTable(
  connectionId: number,
  schema: string | null,
  table: string
): Promise<Schemas['DataContextSyncOut']> {
  return unwrap(
    api.POST('/api/v2/connections/{connection_id}/context/tables/{table}/sync', {
      params: { path: { connection_id: connectionId, table }, query: { schema } }
    })
  );
}

export function saveTable(
  connectionId: number,
  table: string,
  body: Schemas['DataContextSaveIn']
): Promise<Schemas['DataContextTableOut']> {
  return unwrap(
    api.PUT('/api/v2/connections/{connection_id}/context/tables/{table}', {
      params: { path: { connection_id: connectionId, table }, query: { schema: body.schema ?? null } },
      body
    })
  );
}
