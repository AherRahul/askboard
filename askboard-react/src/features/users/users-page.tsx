/**
 * Team & roles, /app/users (plan 07, 3.1 to 3.4): who's in the workspace, what each person can do, and who's
 * invited, in one table.
 *
 * Loads up to 100 members, the open invitations and the roles, then counts, searches, sorts and pages in
 * the browser (10 rows a page). Readers see the list, Export and Roles; Create user, Invite user and the
 * row menus need members.manage. The signed-in person's own row has no menu.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpDown,
  Clock,
  Download,
  Eye,
  KeyRound,
  Link2,
  LucideIcon,
  Mail,
  MoreHorizontal,
  Pencil,
  Search,
  Send,
  Shield,
  Smartphone,
  Trash2,
  TriangleAlert,
  UserCheck,
  UserPlus,
  Users,
  UserX
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { initials } from '../../shared/utils/people';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { useRoles } from '../roles/roles-api';
import { useSession } from '../session/session';
import { CountCards } from './count-cards';
import { CreateUserDialog, EditUserDialog, InviteDialog, ReachDialog } from './member-dialogs';
import {
  cancelInvite,
  exportMembers,
  inviteLink,
  refreshUsers,
  removeMember,
  resendInvite,
  resetTwoStep,
  sendPasswordReset,
  useMembers,
  usePendingInvites
} from './users-api';
import {
  countUsers,
  filterRows,
  ICounts,
  IInviteRow,
  IMemberRow,
  inviteRow,
  isSortKey,
  Member,
  memberRow,
  pageOf,
  RowStatus,
  shortDate,
  showingText,
  SortKey,
  SORTS,
  STATUS_CHIPS,
  StatusChip,
  UserRow
} from './users-logic';

const SUBTITLE = "Who's in this workspace, what each person can do, and who's been invited.";

// ── Count cards ─────────────────────────────────────────────────────────────────────────────────

const CARDS: { chip: StatusChip; key: keyof ICounts; label: string; icon: LucideIcon }[] = [
  { chip: 'all', key: 'members', label: 'Members', icon: Users },
  { chip: 'active', key: 'active', label: 'Active', icon: UserCheck },
  { chip: 'inactive', key: 'inactive', label: 'Sign-in off', icon: UserX },
  { chip: 'pending', key: 'pending', label: 'Pending invites', icon: Clock }
];

// ── Row parts ───────────────────────────────────────────────────────────────────────────────────

const STATUS_PILL: Record<RowStatus, { label: string; className: string }> = {
  active: { label: 'Active', className: 'bg-green-50 text-green-700' },
  inactive: { label: 'Sign-in off', className: 'bg-gray-100 text-gray-600' },
  pending: { label: 'Pending', className: 'bg-amber-50 text-amber-700' },
  expired: { label: 'Expired', className: 'bg-gray-100 text-gray-500' }
};

function StatusPill({ status }: { status: RowStatus }): ReactElement {
  const pill = STATUS_PILL[status];
  return (
    <span className={clsx('inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold', pill.className)}>
      {pill.label}
    </span>
  );
}

function RolePills({ roles }: { roles: { id: number; name: string }[] }): ReactElement {
  return (
    <span className="flex flex-wrap gap-1">
      {roles.map((role) => (
        <span
          key={role.id}
          className="rounded-full bg-blue-50 px-2 py-0.5 text-[0.6875rem] font-bold tracking-wide text-blue-700 uppercase"
        >
          {role.name}
        </span>
      ))}
    </span>
  );
}

function Who({ row, me }: { row: UserRow; me: number }): ReactElement {
  if (row.kind === 'invite') {
    return (
      <span className="flex min-w-0 items-center gap-3">
        <span className="grid h-9 w-9 flex-none place-items-center rounded-full bg-gray-100 text-gray-500">
          <Mail className="h-4 w-4" aria-hidden />
        </span>
        <span className="min-w-0">
          <span className="block truncate text-sm font-bold text-gray-900">{row.email}</span>
          <span className="block truncate text-xs text-gray-500">
            Invited by {row.invite.invited_by?.name ?? 'someone who has left'}
          </span>
        </span>
      </span>
    );
  }
  const member = row.member;
  return (
    <span className="flex min-w-0 items-center gap-3">
      <span className="grid h-9 w-9 flex-none place-items-center rounded-full bg-blue-600 text-xs font-bold text-white">
        {initials(member.first_name, member.last_name)}
      </span>
      <span className="min-w-0">
        <span className="block truncate text-sm font-bold text-gray-900">
          {row.name}
          {member.id === me && <span className="font-normal text-gray-500"> (you)</span>}
          {member.is_owner && <span className="ml-1.5 text-[0.6875rem] font-semibold text-amber-700">Owner</span>}
        </span>
        <span className="block truncate text-xs text-gray-500">{row.email}</span>
      </span>
    </span>
  );
}

interface IRowActions {
  canRead: boolean;
  canManage: boolean;
  me: number;
  onEdit: (member: Member) => void;
  onReach: (member: Member) => void;
  onPasswordReset: (member: Member) => void;
  onResetTwoStep: (member: Member) => void;
  onRemove: (member: Member) => void;
  onCopyLink: (row: IInviteRow) => void;
  onResend: (row: IInviteRow) => void;
  onCancel: (row: IInviteRow) => void;
}

function MemberMenu({ row, actions }: { row: IMemberRow; actions: IRowActions }): ReactElement | null {
  const member = row.member;
  if (member.id === actions.me || (!actions.canManage && !actions.canRead)) return null;
  return (
    <Menu>
      <MenuTrigger asChild>
        <button
          type="button"
          aria-label={`Actions for ${row.name}`}
          className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>
      </MenuTrigger>
      <MenuContent className="w-60">
        {actions.canManage && (
          <MenuItem onSelect={() => actions.onEdit(member)}>
            <Pencil className="h-4 w-4" aria-hidden />
            Edit user details
          </MenuItem>
        )}
        <MenuItem onSelect={() => actions.onReach(member)}>
          <Eye className="h-4 w-4" aria-hidden />
          Check their access
        </MenuItem>
        {actions.canManage && (
          <MenuItem onSelect={() => actions.onPasswordReset(member)}>
            <KeyRound className="h-4 w-4" aria-hidden />
            Send password reset link
          </MenuItem>
        )}
        {actions.canManage && member.two_step_enabled && (
          <MenuItem onSelect={() => actions.onResetTwoStep(member)}>
            <Smartphone className="h-4 w-4" aria-hidden />
            Reset two-step sign-in (lost phone)
          </MenuItem>
        )}
        {actions.canManage && !member.is_owner && (
          <>
            <MenuSeparator />
            <MenuItem danger onSelect={() => actions.onRemove(member)}>
              <Trash2 className="h-4 w-4" aria-hidden />
              Remove member
            </MenuItem>
          </>
        )}
      </MenuContent>
    </Menu>
  );
}

function InviteMenu({ row, actions }: { row: IInviteRow; actions: IRowActions }): ReactElement | null {
  if (!actions.canManage) return null;
  return (
    <Menu>
      <MenuTrigger asChild>
        <button
          type="button"
          aria-label={`Actions for the invite to ${row.email}`}
          className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>
      </MenuTrigger>
      <MenuContent className="w-60">
        {row.status === 'pending' && (
          <MenuItem onSelect={() => actions.onCopyLink(row)}>
            <Link2 className="h-4 w-4" aria-hidden />
            Copy invite link
          </MenuItem>
        )}
        <MenuItem onSelect={() => actions.onResend(row)}>
          <Send className="h-4 w-4" aria-hidden />
          Resend invite
        </MenuItem>
        <MenuSeparator />
        <MenuItem danger onSelect={() => actions.onCancel(row)}>
          <Trash2 className="h-4 w-4" aria-hidden />
          Cancel invite
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}

function RowMenu({ row, actions }: { row: UserRow; actions: IRowActions }): ReactElement | null {
  return row.kind === 'member' ? (
    <MemberMenu row={row} actions={actions} />
  ) : (
    <InviteMenu row={row} actions={actions} />
  );
}

// ── Table (wide screens) and cards (phones, 3.2) ────────────────────────────────────────────────

function UsersTable({ rows, actions }: { rows: UserRow[]; actions: IRowActions }): ReactElement {
  const head = 'px-4 py-3 text-left text-xs font-semibold tracking-wide text-gray-500 uppercase';
  return (
    <div className="hidden overflow-hidden rounded-2xl border border-gray-200 bg-white md:block">
      <table className="w-full table-fixed">
        <thead className="bg-gray-50">
          <tr>
            <th className={clsx(head, 'w-[34%]')}>Member</th>
            <th className={clsx(head, 'w-[28%]')}>Roles</th>
            <th className={clsx(head, 'w-[14%]')}>Status</th>
            <th className={clsx(head, 'w-[16%]')}>Joined</th>
            <th className={clsx(head, 'w-[8%]')}>
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {rows.map((row) => (
            <tr key={row.key} className="hover:bg-gray-50/60">
              <td className="px-4 py-3">
                <Who row={row} me={actions.me} />
              </td>
              <td className="px-4 py-3">
                <RolePills roles={row.roles} />
              </td>
              <td className="px-4 py-3">
                <StatusPill status={row.status} />
              </td>
              <td className="px-4 py-3 text-sm text-gray-700">{shortDate(row.date)}</td>
              <td className="px-4 py-3 text-right">
                <RowMenu row={row} actions={actions} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function UserCards({ rows, actions }: { rows: UserRow[]; actions: IRowActions }): ReactElement {
  return (
    <ul className="space-y-3 md:hidden">
      {rows.map((row) => (
        <li key={row.key} className="rounded-2xl border border-gray-200 bg-white p-4">
          <div className="flex items-start justify-between gap-2">
            <Who row={row} me={actions.me} />
            <RowMenu row={row} actions={actions} />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <RolePills roles={row.roles} />
            <StatusPill status={row.status} />
            <span className="text-xs text-gray-500">{shortDate(row.date)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

function Notice({ children }: { children: ReactNode }): ReactElement {
  return (
    <div className="rounded-2xl border border-gray-200 bg-white px-6 py-10 text-center text-sm text-gray-500">
      {children}
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

type Confirming =
  | { kind: 'remove'; member: Member }
  | { kind: 'two-step'; member: Member }
  | { kind: 'cancel'; row: IInviteRow }
  | null;

export default function UsersPage(): ReactElement {
  const { me, can } = useSession();
  const canRead = can('members.read');
  const canManage = can('members.manage');
  const canRoles = can('roles.read');
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const members = useMembers(canRead);
  const invites = usePendingInvites(canRead);
  const roles = useRoles();

  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<SortKey>('newest');
  const [chip, setChip] = useState<StatusChip>('all');
  const [pageNumber, setPageNumber] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [editing, setEditing] = useState<Member | null>(null);
  const [reaching, setReaching] = useState<Member | null>(null);
  const [confirming, setConfirming] = useState<Confirming>(null);
  const [exporting, setExporting] = useState(false);

  // Home's Invite button opens the dialog straight away: /app/users?invite=1.
  const [params, setParams] = useSearchParams();
  useEffect(() => {
    if (params.get('invite') !== '1') return;
    if (canManage) setInviteOpen(true);
    const next = new URLSearchParams(params);
    next.delete('invite');
    setParams(next, { replace: true });
  }, [params, setParams, canManage]);

  const ready = members.data !== undefined && invites.data !== undefined;
  const rows = useMemo<UserRow[]>(
    () => [...(members.data ?? []).map(memberRow), ...(invites.data?.invites ?? []).map(inviteRow)],
    [members.data, invites.data]
  );
  const counts = ready ? countUsers(members.data ?? [], invites.data?.total ?? 0) : null;
  const filtered = useMemo(() => filterRows(rows, { search, status: chip, sort }), [rows, search, chip, sort]);
  const page = pageOf(filtered, pageNumber);
  const roleList = roles.data ?? [];

  const refresh = (): Promise<void> => refreshUsers(queryClient);
  const pickChip = (next: StatusChip): void => {
    setChip(next);
    setPageNumber(1);
  };

  const run = (work: Promise<unknown>, message: string): void => {
    work
      .then(() => {
        toast.success(message);
        void refresh();
      })
      .catch((error: unknown) => toast.error(error));
  };

  const actions: IRowActions = {
    canRead,
    canManage,
    me: me.user.id,
    onEdit: setEditing,
    onReach: setReaching,
    onPasswordReset: (member) => run(sendPasswordReset(member.id), `Reset link sent to ${member.email}.`),
    onResetTwoStep: (member) => setConfirming({ kind: 'two-step', member }),
    onRemove: (member) => setConfirming({ kind: 'remove', member }),
    onCopyLink: (row) => {
      inviteLink(row.invite.id)
        .then((url) => navigator.clipboard.writeText(url))
        .then(() => toast.success('Invite link copied'))
        .catch((error: unknown) => toast.error(error));
    },
    onResend: (row) => run(resendInvite(row.invite.id), 'Invite sent again'),
    onCancel: (row) => setConfirming({ kind: 'cancel', row })
  };

  const download = (): void => {
    setExporting(true);
    exportMembers({ q: search, status: chip })
      .catch((error: unknown) => toast.error(error))
      .finally(() => setExporting(false));
  };

  let body: ReactNode;
  if (!canRead) {
    body = <Notice>You don&apos;t have access to the member list.</Notice>;
  } else if (members.isError || invites.isError) {
    body = (
      <div
        role="alert"
        className="flex flex-wrap items-center gap-2 rounded-2xl border border-red-200 bg-red-100/60 px-4 py-3 text-sm text-red-700"
      >
        <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
        Couldn&apos;t load this.
        <button
          type="button"
          className="font-semibold underline"
          onClick={() => {
            void members.refetch();
            void invites.refetch();
          }}
        >
          Try again
        </button>
      </div>
    );
  } else if (!ready) {
    body = (
      <div className="space-y-3 rounded-2xl border border-gray-200 bg-white p-4" aria-busy>
        {Array.from({ length: 5 }, (_, index) => (
          <Skeleton key={index} className="h-11 w-full" />
        ))}
      </div>
    );
  } else if (filtered.length === 0) {
    body = <Notice>{search ? 'No members match your search.' : 'Nobody here yet.'}</Notice>;
  } else {
    body = (
      <>
        <UsersTable rows={page.items} actions={actions} />
        <UserCards rows={page.items} actions={actions} />
        <ListFooter className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white px-4 py-3">
          <p className="text-sm text-gray-600">{showingText(page, 'members')}</p>
          <Pager page={page.page} pages={page.pages} onPage={setPageNumber} />
        </ListFooter>
      </>
    );
  }

  const confirmDialog = (() => {
    if (!confirming) return null;
    if (confirming.kind === 'remove') {
      const name = memberRow(confirming.member).name;
      return (
        <ConfirmDialog
          title={`Remove ${name}?`}
          body="They can no longer open this workspace, and AI apps they connected here stop working. Their account isn't deleted, since they may be in another organization. To bring them back, invite them again."
          confirm="Remove member"
          onClose={() => setConfirming(null)}
          onConfirm={async () => {
            try {
              await removeMember(confirming.member.id);
              toast.success(`${name} was removed.`);
              setConfirming(null);
              void refresh();
            } catch (error) {
              toast.error(error);
            }
          }}
        />
      );
    }
    if (confirming.kind === 'two-step') {
      const name = memberRow(confirming.member).name;
      return (
        <ConfirmDialog
          title="Reset two-step sign-in?"
          body={`${name} sets it up again at their next sign-in. Their recovery codes stop working.`}
          confirm="Reset"
          onClose={() => setConfirming(null)}
          onConfirm={async () => {
            try {
              await resetTwoStep(confirming.member.id);
              toast.success('Two-step sign-in reset.');
              setConfirming(null);
              void refresh();
            } catch (error) {
              toast.error(error);
            }
          }}
        />
      );
    }
    return (
      <ConfirmDialog
        title="Cancel invite?"
        body={`Cancel the invite to ${confirming.row.email}? The link stops working.`}
        confirm="Cancel invite"
        onClose={() => setConfirming(null)}
        onConfirm={async () => {
          try {
            await cancelInvite(confirming.row.invite.id);
            toast.success('Invite cancelled.');
            setConfirming(null);
            void refresh();
          } catch (error) {
            toast.error(error);
          }
        }}
      />
    );
  })();

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Team &amp; roles</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">{SUBTITLE}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canRead && (
            <Tooltip label="Download the list as CSV" side="bottom">
              <Button variant="outline" onClick={download} loading={exporting} disabled={!ready}>
                <Download className="h-4 w-4" aria-hidden />
                Export
              </Button>
            </Tooltip>
          )}
          {canRoles && (
            <Button variant="outline" onClick={() => navigate('/app/users/roles')}>
              <Shield className="h-4 w-4" aria-hidden />
              Roles
            </Button>
          )}
          {canManage && (
            <>
              <Button variant="outline" onClick={() => setCreateOpen(true)} disabled={!roles.data}>
                <UserPlus className="h-4 w-4" aria-hidden />
                Create user
              </Button>
              <Button onClick={() => setInviteOpen(true)} disabled={!roles.data}>
                <UserPlus className="h-4 w-4" aria-hidden />
                Invite user
              </Button>
            </>
          )}
        </div>
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        {canRead && <CountCards cards={CARDS} counts={counts ? { ...counts } : null} active={chip} onPick={pickChip} />}
        {canRead && (
          <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-3 lg:flex-row lg:items-center">
            <div className="relative min-w-0 flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
                aria-hidden
              />
              <input
                type="search"
                aria-label="Search name, email or role"
                placeholder="Search name, email or role..."
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPageNumber(1);
                }}
                className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
              />
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative w-full sm:w-[12.5rem]">
                <ArrowUpDown
                  className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-gray-600"
                  aria-hidden
                />
                <Select
                  value={sort}
                  options={SORTS}
                  onChange={(value) => {
                    if (isSortKey(value)) setSort(value);
                    setPageNumber(1);
                  }}
                  aria-label="Sort"
                  className="!h-10 !pl-9 !text-sm"
                />
              </div>
              <span className="hidden h-6 w-px bg-gray-200 sm:block" aria-hidden />
              <div role="group" aria-label="Status" className="flex flex-wrap gap-1.5">
                {STATUS_CHIPS.map((item) => (
                  <button
                    key={item.value}
                    type="button"
                    aria-pressed={chip === item.value}
                    onClick={() => pickChip(item.value)}
                    className={clsx(
                      'h-8 rounded-full px-3.5 text-[0.8125rem] font-semibold transition-colors',
                      chip === item.value ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-800 hover:bg-gray-200'
                    )}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}
        <div className={LIST_FILL}>{body}</div>
      </div>

      <CreateUserDialog
        open={createOpen}
        roles={roleList}
        onClose={() => setCreateOpen(false)}
        onDone={() => void refresh()}
      />
      <InviteDialog
        open={inviteOpen}
        roles={roleList}
        onClose={() => setInviteOpen(false)}
        onDone={() => void refresh()}
      />
      <EditUserDialog
        member={editing}
        roles={roleList}
        onClose={() => setEditing(null)}
        onSaved={() => {
          setEditing(null);
          void refresh();
        }}
      />
      <ReachDialog member={reaching} onClose={() => setReaching(null)} />
      {confirmDialog}
    </div>
  );
}
