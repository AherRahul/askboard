/**
 * Documents for Ask AI: the calls (plan 13, 6.11) as TanStack Query hooks and plain functions.
 *
 *   GET    /documents/collections                  the DOCUMENTS tab's cards
 *   POST   /documents/collections                  step 1 of the dialog
 *   PATCH  /documents/collections/{id}             rename
 *   DELETE /documents/collections/{id}             delete with its files
 *   GET    /documents/collections/{id}/files       the expanded card's table
 *   POST   /documents/collections/{id}/files       step 2: one file per request, with progress
 *   DELETE /documents/files/{id}                   remove a file
 *   GET    /documents/searchable                   Ask AI's "Documents" select
 */
import { QueryClient, useQuery } from '@tanstack/react-query';
import { api, postForm, unwrap } from '../../shared/api/client';
import { anyPending, DocumentCollection, DocumentFile, DocumentUpload, isPending } from './documents-logic';

export const DOCUMENTS_KEY = ['documents'] as const;
const COLLECTIONS_KEY = ['documents', 'collections'] as const;
export const SEARCHABLE_KEY = ['documents', 'searchable'] as const;
const filesKey = (collectionId: number) => ['documents', 'files', collectionId] as const;

/** How often the tab asks again while files are being indexed. */
const POLL_MS = 2000;

export function useDocumentCollections(enabled = true) {
  return useQuery({
    queryKey: COLLECTIONS_KEY,
    queryFn: () => unwrap(api.GET('/api/v2/documents/collections')),
    enabled,
    refetchInterval: (query) => (anyPending(query.state.data) ? POLL_MS : false)
  });
}

export function useCollectionFiles(collectionId: number, enabled: boolean) {
  return useQuery({
    queryKey: filesKey(collectionId),
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/documents/collections/{collection_id}/files', {
          params: { path: { collection_id: collectionId } }
        })
      ),
    enabled,
    refetchInterval: (query) => ((query.state.data ?? []).some(isPending) ? POLL_MS : false)
  });
}

/** The chosen-documents list for Ask AI; `[]` for a member who can't read sources. */
export function useSearchable(enabled: boolean) {
  return useQuery({
    queryKey: SEARCHABLE_KEY,
    queryFn: () => unwrap(api.GET('/api/v2/documents/searchable')),
    enabled
  });
}

export function refreshDocuments(queryClient: QueryClient): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: DOCUMENTS_KEY });
}

export function createCollection(body: { name: string; description: string }): Promise<DocumentCollection> {
  return unwrap(api.POST('/api/v2/documents/collections', { body }));
}

export function updateCollection(
  id: number,
  body: { name?: string; description?: string }
): Promise<DocumentCollection> {
  return unwrap(
    api.PATCH('/api/v2/documents/collections/{collection_id}', { params: { path: { collection_id: id } }, body })
  );
}

export function deleteCollection(id: number): Promise<unknown> {
  return unwrap(
    api.DELETE('/api/v2/documents/collections/{collection_id}', { params: { path: { collection_id: id } } })
  );
}

/** One file to a collection; the reply lists it as added or as refused (with the reason). */
export function uploadDocument(
  collectionId: number,
  file: File,
  onProgress: (fraction: number) => void
): Promise<DocumentUpload> {
  const form = new FormData();
  form.append('files', file);
  return postForm<DocumentUpload>(`/api/v2/documents/collections/${collectionId}/files`, form, { onProgress });
}

export function deleteDocument(id: number): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/documents/files/{file_id}', { params: { path: { file_id: id } } }));
}

export type { DocumentCollection, DocumentFile };
