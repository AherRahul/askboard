/**
 * Ask AI's requests (plan 08, section 6) and their query keys. The chat's shapes are mostly JSON the tools
 * write, so these go through requestJson with the hand-written types in insight-ai-types.ts.
 */
import { postForm, requestJson, requestPage } from '../../shared/api/client';
import type {
  IAiAttachment,
  IAiChange,
  IAiConversation,
  IAiSettings,
  IAiStatus,
  IApproval,
  IConversationDetail,
  IKnows
} from './insight-ai-types';

const BASE = '/api/v2/ai';

export const AI_STATUS_QUERY = ['ai', 'status'] as const;
export const AI_SETTINGS_QUERY = ['ai', 'settings'] as const;
export const CONVERSATIONS_QUERY = ['ai', 'conversations'] as const;
export const conversationQuery = (id: number) => ['ai', 'conversation', id] as const;
export const knowsQuery = (id: number) => ['ai', 'knows', id] as const;

export const PAGE_SIZE = 50;

export function getStatus(): Promise<IAiStatus> {
  return requestJson<IAiStatus>('GET', `${BASE}/status`);
}

export function getSettings(): Promise<IAiSettings> {
  return requestJson<IAiSettings>('GET', `${BASE}/settings`);
}

export function putSettings(body: Record<string, unknown>): Promise<IAiSettings> {
  return requestJson<IAiSettings>('PUT', `${BASE}/settings`, body);
}

export interface IConversationPage {
  data: IAiConversation[];
  meta: { page: number; page_size: number; total: number };
}

export function listConversations(page: number): Promise<IConversationPage> {
  return requestPage<IAiConversation[], IConversationPage['meta']>(
    `${BASE}/conversations?page=${page}&page_size=${PAGE_SIZE}`
  );
}

export function createConversation(scopeConnectionId: number | null = null): Promise<IAiConversation> {
  return requestJson<IAiConversation>('POST', `${BASE}/conversations`, { scope_connection_id: scopeConnectionId });
}

export function getConversation(id: number): Promise<IConversationDetail> {
  return requestJson<IConversationDetail>('GET', `${BASE}/conversations/${id}`);
}

export function patchConversation(
  id: number,
  body: { title?: string; is_shared?: boolean; scope_connection_id?: number | null; document_ids?: number[] }
): Promise<IAiConversation> {
  return requestJson<IAiConversation>('PATCH', `${BASE}/conversations/${id}`, body);
}

export function deleteConversation(id: number): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>('DELETE', `${BASE}/conversations/${id}`);
}

export function getKnows(id: number): Promise<IKnows> {
  return requestJson<IKnows>('GET', `${BASE}/conversations/${id}/knows`);
}

export function stopMessage(messageId: number): Promise<{ stopped: boolean }> {
  return requestJson<{ stopped: boolean }>('POST', `${BASE}/messages/${messageId}/stop`);
}

export function deleteAttachment(id: number): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>('DELETE', `${BASE}/attachments/${id}`);
}

export function askPath(conversationId: number): string {
  return `${BASE}/conversations/${conversationId}/messages`;
}

export function resumePath(messageId: number, after: string | null): string {
  return `${BASE}/messages/${messageId}/events${after ? `?after=${encodeURIComponent(after)}` : ''}`;
}

export const ATTACHMENTS_PATH = `${BASE}/attachments`;

/** One file for the next question (6.5); the bar on its chip follows `onProgress`. */
export function uploadAttachment(
  conversationId: number,
  file: File,
  onProgress: (fraction: number) => void
): Promise<IAiAttachment> {
  const form = new FormData();
  form.append('file', file);
  form.append('conversation_id', String(conversationId));
  return postForm<IAiAttachment>(ATTACHMENTS_PATH, form, { onProgress });
}

// ── Proposals, approvals and changes (6.6 to 6.8) ───────────────────────────────────────────────

export interface IProposalSaved {
  status: 'saved' | 'needs_approval' | string;
  entity?: { type: string; id: number; url?: string | null } | null;
  approval_url?: string | null;
}

export function saveProposal(id: number): Promise<IProposalSaved> {
  return requestJson<IProposalSaved>('POST', `${BASE}/proposals/${id}/save`);
}

export const approvalQuery = (token: string) => ['ai', 'approval', token] as const;

export function getApproval(token: string): Promise<IApproval> {
  return requestJson<IApproval>('GET', `${BASE}/approvals/${encodeURIComponent(token)}`);
}

export function decideApproval(token: string, decision: 'approve' | 'reject'): Promise<IApproval> {
  return requestJson<IApproval>('POST', `${BASE}/approvals/${encodeURIComponent(token)}/${decision}`);
}

export const changesQuery = (who: 'mine' | 'everyone') => ['ai', 'changes', who] as const;
export const CHANGES_PAGE_SIZE = 20;

export interface IChangesPage {
  data: IAiChange[];
  meta: { page: number; page_size: number; total: number };
}

export function listChanges(who: 'mine' | 'everyone', page: number): Promise<IChangesPage> {
  return requestPage<IAiChange[], IChangesPage['meta']>(
    `${BASE}/changes?who=${who}&page=${page}&page_size=${CHANGES_PAGE_SIZE}`
  );
}

export function undoChange(id: number): Promise<{ undone: boolean; message: string }> {
  return requestJson<{ undone: boolean; message: string }>('POST', `${BASE}/changes/${id}/undo`);
}
