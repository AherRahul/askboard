/**
 * The Team & roles page's calls (plan 07, 6.3 and 6.4), as TanStack Query hooks and plain functions.
 *
 *   GET    /members, /members/{id}/access, /members/export          the list, one person's reach, the CSV
 *   POST   /members                                                 Create user (temporary password, once)
 *   PATCH  /members/{id}, DELETE /members/{id}                      Edit user details, Remove member
 *   POST   /members/{id}/password-reset, /members/{id}/two-step/reset
 *   GET    /invitations?status=pending                              the open invitations
 *   POST   /invitations, /invitations/{id}/resend; GET /{id}/link; DELETE /invitations/{id}
 *
 * Roles come from the Roles page's own hooks (roles-api), which this page shares.
 */
import { QueryClient, useQuery } from '@tanstack/react-query';
import { api, ApiError, unwrap, unwrapPage } from '../../shared/api/client';
import type { Access, CreatedUser, Invitation, InvitationCreated, Member, MemberDetail } from './users-logic';

export const USERS_KEY = ['users'] as const;
const MEMBERS_KEY = ['users', 'members'] as const;
const INVITES_KEY = ['users', 'invitations', 'pending'] as const;

const PAGE_SIZE = 100;
const MAX_PAGES = 20;

/** Every member, 100 at a time (the page filters, sorts and pages in the browser). */
async function fetchMembers(): Promise<Member[]> {
  const all: Member[] = [];
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const body = await unwrapPage(api.GET('/api/v2/members', { params: { query: { page, page_size: PAGE_SIZE } } }));
    all.push(...body.data);
    if (all.length >= body.meta.total || body.data.length < PAGE_SIZE) break;
  }
  return all;
}

export function useMembers(enabled = true) {
  return useQuery({ queryKey: MEMBERS_KEY, queryFn: fetchMembers, enabled });
}

export interface IPendingInvites {
  invites: Invitation[];
  /** The pending call's total: the PENDING INVITES card, even past the first 100. */
  total: number;
}

export function usePendingInvites(enabled = true) {
  return useQuery({
    queryKey: INVITES_KEY,
    enabled,
    queryFn: async (): Promise<IPendingInvites> => {
      const body = await unwrapPage(
        api.GET('/api/v2/invitations', { params: { query: { status: 'pending', page: 1, page_size: PAGE_SIZE } } })
      );
      return { invites: body.data, total: body.meta.total };
    }
  });
}

export function useMemberAccess(userId: number | null) {
  return useQuery({
    queryKey: ['users', 'access', userId],
    enabled: userId !== null,
    queryFn: (): Promise<Access> =>
      unwrap(api.GET('/api/v2/members/{user_id}/access', { params: { path: { user_id: userId ?? 0 } } }))
  });
}

/** After any change: the list, the counts, the access views, and Home's member tiles. */
export async function refreshUsers(queryClient: QueryClient): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: USERS_KEY }),
    queryClient.invalidateQueries({ queryKey: ['roles'] }),
    // Home's member tiles and workspace counts.
    queryClient.invalidateQueries({ queryKey: ['members'] }),
    queryClient.invalidateQueries({ queryKey: ['workspace', 'stats'] })
  ]);
}

// ── Members ─────────────────────────────────────────────────────────────────────────────────────

export function createUser(body: { full_name: string; email: string; role_id: number | null }): Promise<CreatedUser> {
  return unwrap(api.POST('/api/v2/members', { body }));
}

export function updateMember(
  userId: number,
  body: { full_name?: string; role_ids?: number[]; is_active?: boolean }
): Promise<MemberDetail> {
  return unwrap(api.PATCH('/api/v2/members/{user_id}', { params: { path: { user_id: userId } }, body }));
}

export async function removeMember(userId: number): Promise<void> {
  await unwrap(api.DELETE('/api/v2/members/{user_id}', { params: { path: { user_id: userId } } }));
}

export async function sendPasswordReset(userId: number): Promise<void> {
  await unwrap(api.POST('/api/v2/members/{user_id}/password-reset', { params: { path: { user_id: userId } } }));
}

export async function resetTwoStep(userId: number): Promise<void> {
  await unwrap(api.POST('/api/v2/members/{user_id}/two-step/reset', { params: { path: { user_id: userId } } }));
}

// ── Invitations ─────────────────────────────────────────────────────────────────────────────────

export function inviteUser(body: { email: string; role_id: number | null }): Promise<InvitationCreated> {
  return unwrap(api.POST('/api/v2/invitations', { body }));
}

export function resendInvite(invitationId: number): Promise<Invitation> {
  return unwrap(
    api.POST('/api/v2/invitations/{invitation_id}/resend', { params: { path: { invitation_id: invitationId } } })
  );
}

export async function inviteLink(invitationId: number): Promise<string> {
  const reply = await unwrap(
    api.GET('/api/v2/invitations/{invitation_id}/link', { params: { path: { invitation_id: invitationId } } })
  );
  return reply.invite_url;
}

export async function cancelInvite(invitationId: number): Promise<void> {
  await unwrap(
    api.DELETE('/api/v2/invitations/{invitation_id}', { params: { path: { invitation_id: invitationId } } })
  );
}

// ── Export (3.1.4) ──────────────────────────────────────────────────────────────────────────────

const EXPORT_FAILED = "Couldn't export the members. Try again.";

/** The file name the server picked ("members-acme-2026-12-21.csv"), or a plain one. */
function fileName(disposition: string | null): string {
  const match = /filename="?([^";]+)"?/i.exec(disposition ?? '');
  return match?.[1] ?? 'members.csv';
}

/** Downloads `members-{slug}-{date}.csv` of the current chip and search; the server writes it to the Audit trail. */
export async function exportMembers(filter: {
  q: string;
  status: 'all' | 'active' | 'inactive' | 'pending';
}): Promise<void> {
  const query = {
    q: filter.q.trim(),
    // The server's own status names; "all" means members of both kinds plus the open invitations.
    status: filter.status === 'all' ? undefined : filter.status,
    include_invites: filter.status === 'all'
  };
  const result = await api.GET('/api/v2/members/export', { params: { query }, parseAs: 'blob' });
  if (!result.response.ok || !result.data) {
    const error = (result.error ?? null) as { error?: { code?: string; message?: string; request_id?: string } } | null;
    throw new ApiError(
      result.response.status,
      error?.error?.code ?? 'download_failed',
      error?.error?.message ?? EXPORT_FAILED,
      {},
      error?.error?.request_id ?? null
    );
  }
  const url = URL.createObjectURL(result.data as Blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName(result.response.headers.get('content-disposition'));
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
