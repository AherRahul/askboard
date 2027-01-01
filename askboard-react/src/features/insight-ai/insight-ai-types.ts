/**
 * The shapes Ask AI's API sends (plan 08, section 6) and the chat's blocks and steps (4.6, 4.10, 4.11).
 * Blocks are JSON the tools write, so every field is read defensively where it is drawn.
 */

export interface IAiStatus {
  enabled: boolean;
  configured: boolean;
  /** Why it isn't configured, shown to admins. */
  detail: string | null;
  tools: string[];
}

export interface IKnowsDatabase {
  connection_id: number;
  name: string;
  described: number;
  total: number;
}

/** The conversation's snapshot counts (3.11): read once when it started. */
export interface IKnows {
  described: number;
  total_tables: number;
  columns: number;
  datasets: number;
  verified_answers: number;
  databases: IKnowsDatabase[];
  read_at?: string | null;
}

export interface IAiConversation {
  id: number;
  title: string;
  is_shared: boolean;
  scope_connection_id: number | null;
  last_message_at: string | null;
  created_at: string;
  /** The member who started it (Agent A's reply: `{id, name}`). */
  created_by?: { id: number; name: string } | null;
  /** Whether the reader started it: only they ask, rename, share or change the scope. */
  is_mine?: boolean;
  title_locked?: boolean;
  question_count?: number;
  question_limit?: number;
  knows?: IKnows | null;
  /** The documents chosen for this chat (plan 13, 3.12): search_documents searches only these. */
  document_ids?: number[];
}

export interface ISourcesSummary {
  queries: number;
  rows: number;
  sources: number;
}

/** One "Sources and steps" row (4.10). */
export interface IAiStep {
  tool?: string;
  source_type?: string;
  source_name?: string | null;
  row_count?: number | null;
  rls_applied?: boolean;
  unfiltered?: boolean;
  code?: string | null;
  verified?: boolean;
  /** search_documents (plan 13, 3.12): what was searched for and the passages found, shown as Sources. */
  query?: string;
  passages?: { file_id: number; file_name: string; page: number; quote: string }[] | null;
}

export interface ISources {
  /** Null when the answer read no data (only documents, plan 13). */
  summary: ISourcesSummary | null;
  steps: IAiStep[];
}

export interface IUsage {
  tokens: number;
  cached_tokens: number;
  model_calls: number;
}

export interface IAiAttachment {
  id: number;
  file_name: string;
  media_type: string;
  size_bytes: number;
}

/** A chat block (4.11 `block` event). */
export type AiBlock = { type: string } & Record<string, unknown>;

export type MessageStatus = 'streaming' | 'complete' | 'stopped' | 'awaiting_user' | 'out_of_steps' | 'error';

export interface IAiMessage {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  blocks: AiBlock[];
  sources: ISources | null;
  unfiltered: boolean;
  out_of_steps: boolean;
  usage: IUsage | null;
  status: MessageStatus | string;
  /** An answer that ended with an error; `detail` (the provider's reason) only for members who configure. */
  error?: IAiError | null;
  attachments?: IAiAttachment[];
  created_at: string;
}

export interface IAiError {
  code: string;
  message: string;
  detail?: string | null;
}

export interface IConversationDetail {
  conversation: IAiConversation;
  messages: IAiMessage[];
  can_ask: boolean;
  /** Why the composer is off: not yours, the chat is full, not configured. */
  ask_blocked?: string | null;
}

/** GET /ai/settings (6.2). */
export interface IAiProviderKey {
  provider: string;
  label: string;
  key_set: boolean;
  key_last4: string | null;
  set_at: string | null;
}

export interface IAiAssistantSettings {
  enabled: boolean;
  provider: string;
  model: string;
  anthropic_workspace_id: string;
  base_url: string;
  api_key_override_set: boolean;
  raw_sql: string;
  answer_mode: string;
  voice: boolean;
}

export interface IAiSettings {
  selected_provider: string;
  providers: IAiProviderKey[];
  assistant: IAiAssistantSettings;
  default_model: string;
}

/** GET /ai/approvals/{token} (6.7). */
export interface IApprovalDetail {
  label: string;
  value?: string | null;
  items?: string[] | null;
}

export interface IApproval {
  title: string;
  summary: string;
  status: string;
  /** Phase 09: `connection_label` names the AI connection that asked ("Claude Code · Laptop"); null for Ask AI. */
  requested_by: { through: string; label: string; connection_label?: string | null };
  requested_at: string;
  reasons: string[];
  details: IApprovalDetail[];
  exact_request: unknown;
  buttons: 'approve' | 'add' | string;
  expires_at: string;
  /** Approved: the message, the tool's own reply (its `url` opens what it made) and the change cards. */
  result: { message?: string; url?: string | null; content?: unknown; changes?: AiBlock[] } | null;
  error_message?: string | null;
  return_url?: string | null;
}

/** GET /ai/changes (6.8). */
export interface IAiChange {
  id: number;
  summary: string;
  through: { type: string; label: string };
  user: { id: number; name: string } | null;
  created_at: string;
  open_url: string | null;
  undo_label: string | null;
  undoable: boolean;
  undone_at: string | null;
}
