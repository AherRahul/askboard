/**
 * Every call the Python editor makes (plan 11, section 6), in one place. The python-lab routes aren't in the generated
 * OpenAPI types yet, so their shapes are written out here from the plan's contract and the calls go through
 * `requestJson` / `requestPage`; once `npm run api:types` has them, these can move to the typed client.
 *
 *   GET  /python-lab/limits[?environment_id=]                       the run row's limits (6.1)
 *   GET  /python-lab/environments, POST, PATCH/DELETE /{id}, POST /{id}/set-default   environments (6.2, 6.3)
 *   POST /python-lab/validate, /python-lab/format                   live checks and Black (6.4, 6.5)
 *   POST /python-lab/run                                            202 {job_id} (6.6)
 *   GET  /python-lab/jobs/{id}, POST /jobs/{id}/cancel, GET /jobs/{id}/logs, GET /jobs/{id}/artifacts   (6.7-6.10)
 *   GET  /python-lab/artifacts/{id}/data, /download; POST /artifacts/{id}/dataset   (6.11, 6.12, 6.17)
 *   POST /sql/run {inline, preview}                                 Preview SQL and the staging check (6.13)
 *   GET  /python-lab/scripts, POST, GET/DELETE /{id}, GET/POST /{id}/versions        scripts (6.14, 6.15)
 *   GET  /connections, /connections/{id}/schemas, /connections/{id}/tables           the source form (phase 01)
 */
import { useQuery } from '@tanstack/react-query';
import { ApiError, errorOf, requestJson, requestPage, sessionRequest } from '../../shared/api/client';
import { fetchSchemas, fetchTables } from '../sqllab/sqllab-api';
import type { IColumnInfo, IRunInput } from './pythonlab-logic';

const BASE = '/api/v2/python-lab';

// ── Shapes ──────────────────────────────────────────────────────────────────────────────────────

export interface ILimits {
  max_code_bytes: number;
  max_timeout_seconds: number;
  max_concurrent_jobs: number;
  max_input_rows: number;
  max_inputs: number;
  max_output_mb: number;
  max_artifacts_per_job: number;
  max_log_bytes: number;
  artifact_retention_days: number;
  cpu: number;
  memory_mb: number;
  network_policy: string;
  can_manage_environments: boolean;
}

export interface IResourceLimits {
  cpu: number;
  memory_mb: number;
  timeout_seconds: number;
  max_output_mb?: number;
}

export type EnvironmentStatus = 'building' | 'ready' | 'failed';

export interface IEnvironment {
  id: number;
  name: string;
  description: string | null;
  python_version: string;
  packages: string[];
  resource_limits: IResourceLimits;
  network_policy: string;
  allowed_hosts: string[];
  status: EnvironmentStatus;
  is_default: boolean;
  is_system: boolean;
  built_at: string | null;
  script_count: number;
  created_at: string;
  updated_at: string;
  build_log?: string | null;
}

export interface IEnvironmentBody {
  name: string;
  description: string | null;
  python_version: string;
  packages: string[];
  resource_limits: IResourceLimits;
}

export interface IIssue {
  line: number;
  col?: number | null;
  message: string;
}

export interface IValidation {
  valid: boolean;
  errors: IIssue[];
  /** Items like errors; plain strings are accepted too (shown on line 1). */
  warnings: (IIssue | string)[];
  imports: string[];
  missing_packages: string[];
  outputs_detected: string[];
}

export interface IRunRequest {
  code: string;
  environment_id?: number | null;
  /** Left out when nothing is staged: the request then has no `inputs` key. */
  inputs?: IRunInput[];
  script_id?: number | null;
  /** The tab title of a linked script, kept on the job for the runs list. */
  script_name?: string | null;
  script_version?: number | null;
}

export interface IRunReply {
  job_id: string;
  status: string;
  queue_position: number | null;
}

export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface IJobError {
  type: string;
  message: string;
  line: number | null;
  cell_id?: string | null;
  traceback?: string | null;
}

export interface IJob {
  id: string;
  status: JobStatus;
  user_id: number;
  script_id: number | null;
  script_name: string | null;
  script_version: number | null;
  environment_id: number | null;
  error_message: string | null;
  error: IJobError | null;
  duration_ms: number | null;
  cancel_requested: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  artifact_count: number;
  queue_position?: number | null;
}

export const FINISHED: ReadonlySet<string> = new Set(['succeeded', 'failed', 'cancelled']);

export interface ILogItem {
  ts: string;
  stream: 'stdout' | 'stderr';
  text: string;
  cell_id: string | null;
}

export interface ILogs {
  items: ILogItem[];
  next_after: number;
  finished: boolean;
  truncated: boolean;
}

export type ArtifactKind = 'dataframe' | 'image' | 'plotly' | 'text' | 'json';

export interface IArtifact {
  id: string;
  job_id: string;
  kind: ArtifactKind;
  name: string;
  mime_type: string;
  byte_size: number;
  row_count: number | null;
  schema: IColumnInfo[] | null;
  preview: { rows?: unknown[][]; columns?: string[]; text?: string } | null;
  contains_pii: boolean;
  created_at: string;
  expires_at: string | null;
}

export interface IArtifactData {
  columns: IColumnInfo[];
  rows: unknown[][];
  offset: number;
  limit: number;
  row_count: number;
  has_more: boolean;
  masked_columns: string[];
}

export interface IScript {
  id: number;
  name: string;
  description: string | null;
  environment_id: number | null;
  version: number;
  inputs: unknown[];
  created_by: number | null;
  created_by_name?: string | null;
  updated_by_name?: string | null;
  updated_at: string | null;
  /** Only in GET /scripts/{id}. */
  code?: string;
}

export interface IScriptVersion {
  version: number;
  created_by: number | null;
  created_by_name?: string | null;
  created_at: string;
}

export interface IScriptBody {
  name: string;
  description: string | null;
  code: string;
  environment_id: number | null;
  inputs: IRunInput[];
}

export interface IConnection {
  id: number;
  name: string;
  engine: string;
  db_type: string;
  file_name: string | null;
}

export interface IPreviewReply {
  rows: Record<string, unknown>[];
  columns?: IColumnInfo[];
  row_count?: number;
  has_more?: boolean;
  duration_ms?: number;
}

export interface IPreview {
  columns: string[];
  rows: Record<string, unknown>[];
  hasMore: boolean;
  durationMs: number;
}

export interface IDatasetSaved {
  id: number;
  name: string;
}

// ── Keys ────────────────────────────────────────────────────────────────────────────────────────

export const pyKeys = {
  all: ['pythonlab'] as const,
  limits: (environmentId: number | null) => ['pythonlab', 'limits', environmentId] as const,
  environments: ['pythonlab', 'environments'] as const,
  connections: ['pythonlab', 'connections'] as const,
  schemas: (connectionId: number) => ['pythonlab', 'schemas', connectionId] as const,
  tables: (connectionId: number, schema: string) => ['pythonlab', 'tables', connectionId, schema] as const,
  scripts: ['pythonlab', 'scripts'] as const,
  scriptList: (q: string) => ['pythonlab', 'scripts', 'list', q] as const,
  versions: (id: number) => ['pythonlab', 'scripts', 'versions', id] as const
};

const query = (params: Record<string, string | number | boolean | null | undefined>): string => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : '';
};

// ── Limits and environments ─────────────────────────────────────────────────────────────────────

export function getLimits(environmentId: number | null = null): Promise<ILimits> {
  return requestJson<ILimits>('GET', `${BASE}/limits${query({ environment_id: environmentId })}`);
}

/** The run row's limits; the last answer stays on screen while another environment's are read. */
export function useLimits(environmentId: number | null, enabled = true) {
  return useQuery({
    queryKey: pyKeys.limits(environmentId),
    queryFn: () => getLimits(environmentId),
    enabled,
    staleTime: 60_000,
    placeholderData: (previous) => previous
  });
}

export async function listEnvironments(): Promise<IEnvironment[]> {
  const page = await requestPage<IEnvironment[], unknown>(`${BASE}/environments?page_size=100&page=1`);
  return page.data;
}

/** The workspace's environments; refreshed every few seconds while one is building. */
export function useEnvironments(enabled = true) {
  return useQuery({
    queryKey: pyKeys.environments,
    queryFn: listEnvironments,
    enabled,
    staleTime: 60_000,
    refetchInterval: (state) => (state.state.data?.some((item) => item.status === 'building') ? 3_000 : false)
  });
}

export function createEnvironment(body: IEnvironmentBody): Promise<IEnvironment> {
  return requestJson<IEnvironment>('POST', `${BASE}/environments`, body);
}

export function updateEnvironment(id: number, body: Partial<IEnvironmentBody>): Promise<IEnvironment> {
  return requestJson<IEnvironment>('PATCH', `${BASE}/environments/${id}`, body);
}

/** A DELETE whose reply may have no body (200 with the envelope, or 204). */
async function remove(path: string): Promise<void> {
  const response = await sessionRequest(path, { method: 'DELETE' });
  if (!response.ok) throw await errorOf(response);
}

export function deleteEnvironment(id: number): Promise<void> {
  return remove(`${BASE}/environments/${id}`);
}

export function setDefaultEnvironment(id: number): Promise<IEnvironment> {
  return requestJson<IEnvironment>('POST', `${BASE}/environments/${id}/set-default`);
}

// ── Validate and format ─────────────────────────────────────────────────────────────────────────

export function validateCode(code: string, environmentId: number | null): Promise<IValidation> {
  const body = environmentId === null ? { code } : { code, environment_id: environmentId };
  return requestJson<IValidation>('POST', `${BASE}/validate`, body);
}

export async function formatCode(code: string): Promise<string> {
  const reply = await requestJson<{ code: string }>('POST', `${BASE}/format`, { code });
  return reply.code;
}

// ── Runs ────────────────────────────────────────────────────────────────────────────────────────

export function submitRun(body: IRunRequest): Promise<IRunReply> {
  return requestJson<IRunReply>('POST', `${BASE}/run`, body);
}

export function getJob(jobId: string): Promise<IJob> {
  return requestJson<IJob>('GET', `${BASE}/jobs/${encodeURIComponent(jobId)}`);
}

export function cancelJob(jobId: string): Promise<IJob> {
  return requestJson<IJob>('POST', `${BASE}/jobs/${encodeURIComponent(jobId)}/cancel`);
}

/** The job's log lines: all of them (limit 5000) after it ends, or those past `after` while it runs. */
export function getLogs(jobId: string, after: number | null = null): Promise<ILogs> {
  return requestJson<ILogs>('GET', `${BASE}/jobs/${encodeURIComponent(jobId)}/logs${query({ limit: 5000, after })}`);
}

export function listArtifacts(jobId: string): Promise<IArtifact[]> {
  return requestJson<IArtifact[]>('GET', `${BASE}/jobs/${encodeURIComponent(jobId)}/artifacts`);
}

export const DATA_PAGE = 500;

export function getArtifactData(artifactId: string, offset = 0, limit = DATA_PAGE): Promise<IArtifactData> {
  return requestJson<IArtifactData>(
    'GET',
    `${BASE}/artifacts/${encodeURIComponent(artifactId)}/data${query({ offset, limit })}`
  );
}

/** The artifact's file: CSV for tables, PNG, HTML for Plotly, text, JSON (6.17). `format` asks for another form. */
export function artifactDownloadUrl(artifactId: string, format: string | null = null): string {
  return `${BASE}/artifacts/${encodeURIComponent(artifactId)}/download${query({ format })}`;
}

async function fetchArtifact(artifactId: string, format: string | null): Promise<Response> {
  const response = await sessionRequest(artifactDownloadUrl(artifactId, format));
  if (!response.ok) throw await errorOf(response);
  return response;
}

/** A text or JSON output's whole content. */
export async function getArtifactText(artifactId: string): Promise<string> {
  return (await fetchArtifact(artifactId, null)).text();
}

/**
 * A Plotly output's figure. The download is a standalone HTML page that carries the figure in a
 * `<script type="application/json" id="figure">` block (6.17); a reply that is the figure JSON itself works too.
 */
export async function getPlotlyFigure(artifactId: string): Promise<unknown> {
  return figureFrom(await (await fetchArtifact(artifactId, null)).text());
}

/** The figure in a Plotly download: the JSON block of the HTML page, or the whole text when it is JSON. */
export function figureFrom(text: string): unknown {
  const block = /<script[^>]*id="figure"[^>]*>([\s\S]*?)<\/script>/i.exec(text);
  return JSON.parse(block ? block[1] : text);
}

export function saveArtifactDataset(
  artifactId: string,
  body: { name: string; description: string | null }
): Promise<IDatasetSaved> {
  return requestJson<IDatasetSaved>('POST', `${BASE}/artifacts/${encodeURIComponent(artifactId)}/dataset`, body);
}

// ── SQL sources ─────────────────────────────────────────────────────────────────────────────────

export async function listConnections(): Promise<IConnection[]> {
  const page = await requestPage<IConnection[], unknown>('/api/v2/connections?page_size=100&page=1');
  return page.data;
}

export function useConnections() {
  return useQuery({ queryKey: pyKeys.connections, queryFn: listConnections, staleTime: 60_000 });
}

export function useSchemas(connectionId: number | null) {
  return useQuery({
    queryKey: pyKeys.schemas(connectionId ?? 0),
    queryFn: () => fetchSchemas(connectionId as number),
    enabled: connectionId !== null,
    staleTime: 5 * 60_000
  });
}

export function useTables(connectionId: number | null, schema: string | null) {
  return useQuery({
    queryKey: pyKeys.tables(connectionId ?? 0, schema ?? ''),
    queryFn: () => fetchTables(connectionId as number, schema as string),
    enabled: connectionId !== null && Boolean(schema),
    staleTime: 5 * 60_000
  });
}

/** Uploaded files are queried through DuckDB (as the SQL editor does). */
export function dialectOf(connection: Pick<IConnection, 'engine' | 'file_name'>): string {
  return connection.file_name ? 'duckdb' : connection.engine;
}

export interface IPreviewRequest {
  connectionId: number;
  schema: string | null;
  sql: string;
  /** 100 for Preview SQL results, 1 for the staging check. */
  fetchSize: number;
}

/**
 * POST /sql/run with `inline` and `preview` (6.13): the rows come back in the reply (200, not a job). Column
 * order comes from `columns` when the server sends it, else from the first row.
 */
export async function previewSql(request: IPreviewRequest): Promise<IPreview> {
  const started = performance.now();
  const reply = await requestJson<IPreviewReply>('POST', '/api/v2/sql/run', {
    connection_id: request.connectionId,
    sql: request.sql,
    ...(request.schema ? { schema: request.schema } : {}),
    fetch_size: request.fetchSize,
    offset: 0,
    inline: true,
    preview: true,
    // so a refusal speaks of the Python editor, not the SQL editor
    source: 'python_lab'
  });
  const rows = Array.isArray(reply.rows) ? reply.rows : [];
  const columns = reply.columns?.length ? reply.columns.map((column) => column.name) : Object.keys(rows[0] ?? {});
  return {
    columns,
    rows,
    hasMore: reply.has_more ?? rows.length >= request.fetchSize,
    durationMs: Math.round(reply.duration_ms ?? performance.now() - started)
  };
}

// ── Scripts ─────────────────────────────────────────────────────────────────────────────────────

export async function listScripts(q: string): Promise<IScript[]> {
  const page = await requestPage<IScript[], unknown>(`${BASE}/scripts${query({ page_size: 100, page: 1, q })}`);
  return page.data;
}

export function useScripts(q: string, enabled: boolean) {
  return useQuery({ queryKey: pyKeys.scriptList(q), queryFn: () => listScripts(q), enabled });
}

export function getScript(id: number, version: number | null = null): Promise<IScript> {
  return requestJson<IScript>('GET', `${BASE}/scripts/${id}${query({ version })}`);
}

export function createScript(body: IScriptBody): Promise<IScript> {
  return requestJson<IScript>('POST', `${BASE}/scripts`, body);
}

/** Save again: a new version of the script (6.15). */
export function createScriptVersion(
  id: number,
  body: { code: string; inputs: IRunInput[]; environment_id: number | null }
): Promise<IScript> {
  return requestJson<IScript>('POST', `${BASE}/scripts/${id}/versions`, body);
}

export function listScriptVersions(id: number): Promise<IScriptVersion[]> {
  return requestJson<IScriptVersion[]>('GET', `${BASE}/scripts/${id}/versions`);
}

export function deleteScript(id: number): Promise<void> {
  return remove(`${BASE}/scripts/${id}`);
}

/** True for a 404 (a route this server doesn't have yet, or a record that's gone). */
export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}
