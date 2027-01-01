/**
 * The shapes of the Automations API (plan 10, 5.4 to 5.7 and 6.3), as the server sends them. The generated OpenAPI
 * types describe these replies as `unknown` (the routes return plain JSON), so they are written out here.
 */

export type Layer = 'input' | 'processing' | 'output';
export type WorkflowStatus = 'draft' | 'ready' | 'paused';
export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelling' | 'cancelled' | 'skipped';
export type StepStatus = 'pending' | 'running' | 'succeeded' | 'failed' | 'skipped';
export type ErrorHandling = 'fail' | 'skip' | 'empty';
export type OverlapPolicy = 'skip' | 'queue' | 'allow';

/** One step's own settings: the keys of its catalogue fields (5.4). */
export type StepConfig = Record<string, unknown>;

// ── The graph ───────────────────────────────────────────────────────────────────────────────────

export interface IWfNode {
  id: string;
  type: string;
  layer: Layer;
  name: string;
  description: string;
  position: { x: number; y: number };
  config: StepConfig;
  error_handling: ErrorHandling;
  retries: number | null;
}

/** `order` tells a Join which input is left (0) and right (1). */
export interface IWfEdge {
  id: string;
  source: string;
  target: string;
  order: number;
}

// ── The workflow ────────────────────────────────────────────────────────────────────────────────

export interface IWorkflowSettings {
  timezone: string;
  on_failure: string | null;
  max_retries: number;
  is_published: boolean;
  overlap_policy: OverlapPolicy;
  timeout_seconds: number;
  default_node_retries: number | null;
  retry_interval_seconds: number;
  auto_disable_after_failures: number;
}

export interface IRiskItem {
  node_id: string;
  name: string;
  type: string;
  action: 'sends' | 'writes';
}

export interface IRisk {
  items: IRiskItem[];
  required: boolean;
  approved: boolean;
}

interface IWorkflowCommon {
  id: number;
  organization_id: number;
  name: string;
  description: string | null;
  status: WorkflowStatus;
  paused_reason: string | null;
  risk: IRisk;
  is_published: boolean;
  published: boolean;
  max_retries: number;
  retry_interval_seconds: number;
  schedule_cron: string | null;
  timezone: string;
  next_run_at: string | null;
  last_run_at: string | null;
  last_run_status: RunStatus | null;
  version: number;
  node_count: number;
  edge_count: number;
  created_by: number | null;
  created_at: string;
  updated_at: string;
  settings: IWorkflowSettings;
  updated_by: number | null;
  /** "Every day at 02:00 (UTC)", or null without a schedule. */
  schedule_description: string | null;
  published_at: string | null;
  published_by: number | null;
  published_version: number | null;
}

/** A file uploaded for an Upload step. The step keeps only `file_id`, so its name and size come from here. */
export interface IWorkflowFile {
  id: number;
  node_id: string;
  file_name: string;
  size_bytes: number;
  created_at: string;
}

export interface IWorkflow extends IWorkflowCommon {
  nodes: IWfNode[];
  edges: IWfEdge[];
  graph: { workflow_id: number; version: number; nodes: IWfNode[]; edges: IWfEdge[] };
  files: IWorkflowFile[];
}

/** A row of `GET /workflows`: no graph, but the step names the list shows. */
export interface IWorkflowListItem extends IWorkflowCommon {
  inputs: string[];
  outputs: string[];
  step_count: number;
  is_running: boolean;
}

export interface IWorkflowListMeta {
  page: number;
  page_size: number;
  total: number;
}

export interface IWorkflowStats {
  total: number;
  production_ready: number;
  scheduled: number;
  last_run_failed: number;
}

// ── The step catalogue (GET /workflows/catalog) ─────────────────────────────────────────────────

export type FieldKind =
  | 'text'
  | 'textarea'
  | 'number'
  | 'select'
  | 'switch'
  | 'json'
  | 'sql'
  | 'code'
  | 'secret'
  | 'connection'
  | 'dataset'
  | 'file'
  | 'column'
  | 'columns'
  | 'column_list'
  | 'conditions'
  | 'metrics'
  | 'field_map'
  | 'sort_keys';

export interface ICatalogOption {
  value: string;
  label: string;
}

export interface ICatalogField {
  key: string;
  label: string;
  kind: FieldKind;
  required: boolean;
  placeholder: string | null;
  default: unknown;
  options: ICatalogOption[];
  help?: string;
  /** Shown only while each named field has one of these values. */
  show_when?: Record<string, unknown[]>;
  min?: number;
  max?: number;
  /** Also drawn on the node card (Database, Filter, Join). */
  inline?: boolean;
  /** Help and placeholder that follow another field's value (Visual Transform's Operation). */
  hints?: Record<string, string>;
  hint_from?: string;
  placeholders?: Record<string, string>;
  language?: string;
}

export interface ICatalogStep {
  type: string;
  layer: Layer;
  name: string;
  description: string;
  icon: string;
  fields: ICatalogField[];
  has_error_handling: boolean;
  defaults: StepConfig;
  /** Properties text instead of fields (Filter and Join are set up on their card). */
  note?: string;
  /** Grey italic hint on the card until the columns arrive. */
  card_hint?: string;
  /** A note under the fields. */
  panel_note?: string;
}

export interface ICatalogLayer {
  key: Layer;
  label: string;
  band: string;
  settings_title: string;
  section_title: string;
}

export interface ICatalogMeta {
  layers: ICatalogLayer[];
  node_fields: ICatalogField[];
  error_handling: ICatalogField;
  template_variables: string[];
}

export interface ICatalog {
  steps: ICatalogStep[];
  meta: ICatalogMeta;
}

// ── Validation (4.15) ───────────────────────────────────────────────────────────────────────────

export interface IIssue {
  node_id: string | null;
  field: string | null;
  code: string;
  message: string;
}

export interface IValidation {
  valid: boolean;
  issues: IIssue[];
  warnings: IIssue[];
}

// ── Runs (3.20, 5.6, 5.7) ───────────────────────────────────────────────────────────────────────

export interface IFailedStep {
  node_id: string;
  name: string;
  error: string | null;
}

export interface IRun {
  id: number;
  workflow_id: number;
  number: number;
  version: number;
  trigger: string;
  /** "Manual by Ada Park", "Schedule", "Retry 1 of 3", "API", "Dry run by Ada Park". */
  trigger_label: string;
  is_dry_run: boolean;
  status: RunStatus;
  skip_reason: string | null;
  attempt: number;
  retry_of_run_id: number | null;
  started_by: number | null;
  started_by_name: string | null;
  run_as_user_id: number | null;
  queued_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  rows_written: number | null;
  error: string | null;
  failed_step: IFailedStep | null;
}

export interface ISample {
  columns: string[];
  rows: unknown[][];
}

export interface IRunStep {
  id: number;
  node_id: string;
  node_name: string;
  node_type: string;
  status: StepStatus;
  skip_reason: string | null;
  rows_in: number | null;
  rows_out: number | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  error: string | null;
  has_sample: boolean;
  python_job_id: string | null;
  sample?: ISample | null;
}

export interface IRunDetail extends IRun {
  steps: IRunStep[];
}

export interface IRunsMeta {
  next_cursor: number | null;
  total: number;
  count: number;
}

export interface IRunStarted {
  run_id: number;
  number: number;
  status: RunStatus;
}

// ── Columns and files ───────────────────────────────────────────────────────────────────────────

export interface IColumn {
  name: string;
  type: string | null;
}

export interface IColumnsInput {
  node_id: string;
  name: string;
  known: boolean;
  columns: IColumn[];
}

/** `POST /workflows/{id}/columns`: what arrives at a step, per incoming link (left first). */
export interface IColumnsReply {
  node_id: string;
  columns: IColumn[];
  inputs: IColumnsInput[];
}

export interface IUploadedFile {
  file_id: number;
  file_name: string;
  size_bytes: number;
  columns: IColumn[];
}

/** The workflow-level values the builder edits and saves with PUT (beside the graph). */
export interface IWorkflowDraft {
  name: string;
  description: string;
  max_retries: number;
  retry_interval_seconds: number;
  overlap_policy: OverlapPolicy;
  timeout_seconds: number;
  default_node_retries: number | null;
  auto_disable_after_failures: number;
  on_failure: string | null;
}
