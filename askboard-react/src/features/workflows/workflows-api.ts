/**
 * The Automations requests (plan 10, 6.3) and their query keys.
 *
 * The list reads `["workflows", "list"]` (100 a page, `page_size=100`), the builder `["workflows", id]`, its
 * runs `["workflows", id, "runs", ...]`. Every change invalidates `["workflows"]`. The palette and the step forms come
 * from `GET /workflows/catalog`, read once and kept.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, errorOf, postForm, requestJson, requestPage, sessionRequest, unwrapPage } from '../../shared/api/client';
import type {
  ICatalog,
  ICatalogMeta,
  ICatalogStep,
  IColumnsReply,
  IRun,
  IRunDetail,
  IRunsMeta,
  IRunStarted,
  IUploadedFile,
  IValidation,
  IWfEdge,
  IWfNode,
  IWorkflow,
  IWorkflowListItem,
  IWorkflowListMeta,
  IWorkflowStats
} from './workflow-types';

const BASE = '/api/v2/workflows';

export const WORKFLOWS_KEY = ['workflows'] as const;
export const WORKFLOW_LIST_KEY = ['workflows', 'list'] as const;
export const WORKFLOW_STATS_KEY = ['workflows', 'stats'] as const;
export const CATALOG_KEY = ['workflows', 'catalog'] as const;
export const workflowKey = (id: number) => ['workflows', id] as const;
export const runsKey = (id: number, cursor: number | null) => ['workflows', id, 'runs', cursor] as const;
export const runKey = (id: number, runId: number) => ['workflows', id, 'run', runId] as const;

/** The list page reads every workflow at once (100 is the most a workspace can have, 4.12). */
export const LIST_PAGE_SIZE = 100;

// ── Reading ─────────────────────────────────────────────────────────────────────────────────────

export function useWorkflowList() {
  return useQuery({
    queryKey: WORKFLOW_LIST_KEY,
    queryFn: () => requestPage<IWorkflowListItem[], IWorkflowListMeta>(`${BASE}?page_size=${LIST_PAGE_SIZE}&page=1`),
    placeholderData: keepPreviousData
  });
}

/** Only when the list holds fewer workflows than the workspace has (3.15). */
export function useWorkflowStats(enabled: boolean) {
  return useQuery({
    queryKey: WORKFLOW_STATS_KEY,
    queryFn: () => requestJson<IWorkflowStats>('GET', `${BASE}/stats`),
    enabled
  });
}

export function useCatalog() {
  return useQuery({
    queryKey: CATALOG_KEY,
    queryFn: async (): Promise<ICatalog> => {
      const reply = await requestPage<ICatalogStep[], ICatalogMeta>(`${BASE}/catalog`);
      return { steps: reply.data, meta: reply.meta };
    },
    staleTime: Infinity
  });
}

export function getWorkflow(id: number): Promise<IWorkflow> {
  return requestJson<IWorkflow>('GET', `${BASE}/${id}`);
}

export function useWorkflow(id: number) {
  return useQuery({
    queryKey: workflowKey(id),
    queryFn: () => getWorkflow(id),
    enabled: Number.isInteger(id) && id > 0,
    // The builder keeps its own copy while it edits: a refetch must not pull the canvas from under it.
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false
  });
}

/** Connections the Database and Store to Database steps can pick (`GET /connections?page_size=100`). */
export function useConnectionOptions(enabled = true) {
  return useQuery({
    queryKey: ['workflows', 'connections'],
    queryFn: async () => {
      const reply = await unwrapPage(
        api.GET('/api/v2/connections', { params: { query: { page: 1, page_size: 100 } } })
      );
      return reply.data.map((item) => ({ id: item.id, name: item.name, engine: item.engine }));
    },
    enabled,
    staleTime: 60_000
  });
}

/** Datasets the Dataset step reads and Store to Database can write (`GET /datasets?page_size=100`). */
export function useDatasetOptions(enabled = true) {
  return useQuery({
    queryKey: ['workflows', 'datasets'],
    queryFn: async () => {
      const reply = await unwrapPage(api.GET('/api/v2/datasets', { params: { query: { page: 1, page_size: 100 } } }));
      return (reply.data as { id: number; name: string }[]).map((item) => ({ id: item.id, name: item.name }));
    },
    enabled,
    staleTime: 60_000
  });
}

export function listRuns(id: number, cursor: number | null): Promise<{ data: IRun[]; meta: IRunsMeta }> {
  return requestPage<IRun[], IRunsMeta>(`${BASE}/${id}/runs?limit=20${cursor ? `&cursor=${cursor}` : ''}`);
}

export function getRun(id: number, runId: number, sample = false): Promise<IRunDetail> {
  return requestJson<IRunDetail>('GET', `${BASE}/${id}/runs/${runId}${sample ? '?include=sample' : ''}`);
}

export function columnsAt(id: number, nodeId: string, nodes: IWfNode[], edges: IWfEdge[]): Promise<IColumnsReply> {
  return requestJson<IColumnsReply>('POST', `${BASE}/${id}/columns`, { node_id: nodeId, nodes, edges });
}

// ── Changing ────────────────────────────────────────────────────────────────────────────────────

export interface ICreateBody {
  name: string;
  description?: string | null;
  schedule_cron: null;
  status: 'Draft';
  nodes: IWfNode[];
  edges: IWfEdge[];
}

export const createWorkflow = (body: ICreateBody): Promise<IWorkflow> => requestJson<IWorkflow>('POST', BASE, body);

export const saveWorkflow = (id: number, body: Record<string, unknown>): Promise<IWorkflow> =>
  requestJson<IWorkflow>('PUT', `${BASE}/${id}`, body);

export const deleteWorkflow = (id: number): Promise<unknown> => requestJson('DELETE', `${BASE}/${id}`);

export const duplicateWorkflow = (id: number): Promise<IWorkflow> =>
  requestJson<IWorkflow>('POST', `${BASE}/${id}/duplicate`);

/** `POST /workflows/validate`: the unsaved graph, checked by the server (SQL, connections, datasets, files). */
export const validateUnsaved = (nodes: IWfNode[], edges: IWfEdge[]): Promise<IValidation> =>
  requestJson<IValidation>('POST', `${BASE}/validate`, { nodes, edges });

export const publishWorkflow = (id: number, approve = false): Promise<IWorkflow> =>
  requestJson<IWorkflow>('POST', `${BASE}/${id}/publish`, approve ? { approve: true } : {});

export const lifecycle = (id: number, action: 'unpublish' | 'pause' | 'resume'): Promise<IWorkflow> =>
  requestJson<IWorkflow>('POST', `${BASE}/${id}/${action}`);

export const saveSchedule = (
  id: number,
  body: { enabled: boolean; schedule: string | null; timezone: string }
): Promise<IWorkflow> => requestJson<IWorkflow>('PUT', `${BASE}/${id}/schedule`, body);

export const startRun = (id: number, dryRun: boolean): Promise<IRunStarted> =>
  requestJson<IRunStarted>('POST', `${BASE}/${id}/run`, { dry_run: dryRun });

export const cancelRun = (id: number, runId: number): Promise<{ run_id: number; status: string }> =>
  requestJson('POST', `${BASE}/${id}/runs/${runId}/cancel`);

export const resetState = (id: number, nodeId: string): Promise<{ reset: number }> =>
  requestJson('POST', `${BASE}/${id}/state/reset`, { node_id: nodeId });

export function uploadFile(
  id: number,
  nodeId: string,
  file: File,
  onProgress?: (fraction: number) => void
): Promise<IUploadedFile> {
  const form = new FormData();
  form.append('node_id', nodeId);
  form.append('file', file);
  return postForm<IUploadedFile>(`${BASE}/${id}/files`, form, { onProgress });
}

/** The saved workflow's `{name}.workflow.json`, from the server (the list's "Export as JSON"). */
export async function downloadExport(id: number): Promise<void> {
  const response = await sessionRequest(`${BASE}/${id}/export`);
  if (!response.ok) throw await errorOf(response);
  const disposition = response.headers.get('content-disposition') ?? '';
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? 'workflow.workflow.json';
  saveBlob(await response.blob(), name);
}

/** Hands a file to the browser's download. */
export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
