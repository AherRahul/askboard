/**
 * Roles, /app/users/roles (plan 07, 3.6): the workspace's roles as cards, three a row, with count cards
 * that filter, a search, and 12 cards a page. Built-in roles (admin, member) come first and can't be
 * deleted; a custom role's trash icon asks before it deletes.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  Crown,
  Lock,
  LucideIcon,
  Pencil,
  Plus,
  Search,
  ShieldCheck,
  ShieldOff,
  Trash2,
  TriangleAlert,
  Users
} from 'lucide-react';
import { ReactElement, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { useSession } from '../session/session';
import { CountCards } from '../users/count-cards';
import { pageOf, showingText } from '../users/users-logic';
import { refreshRoles, useRoles } from './roles-api';
import { DeleteRoleDialog } from './role-parts';
import { countRoles, filterRoles, memberCountText, PAGE_SIZE, Role, RoleCard } from './roles-logic';

const CARDS: { chip: RoleCard; key: string; label: string; icon: LucideIcon }[] = [
  { chip: 'all', key: 'all', label: 'Roles', icon: ShieldCheck },
  { chip: 'own', key: 'own', label: "The workspace's own", icon: Pencil },
  { chip: 'builtIn', key: 'builtIn', label: 'Built in', icon: Crown },
  { chip: 'off', key: 'off', label: 'Switched off', icon: ShieldOff }
];

function RoleCardView({
  role,
  canManage,
  onDelete
}: {
  role: Role;
  canManage: boolean;
  onDelete: (role: Role) => void;
}): ReactElement {
  const navigate = useNavigate();
  const open = (): void => void navigate(`/app/users/roles/${role.id}`);
  return (
    <article className="flex flex-col rounded-2xl border border-gray-200 bg-white transition-colors hover:border-gray-300">
      {/* The whole top half opens the role, like the pencil. */}
      <button type="button" onClick={open} className="flex min-w-0 flex-1 items-start gap-3 p-4 text-left">
        <span
          className={clsx(
            'grid h-11 w-11 flex-none place-items-center rounded-xl bg-blue-600 text-white',
            !role.is_active && 'opacity-40'
          )}
        >
          <ShieldCheck className="h-5 w-5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-1.5">
            <span className="truncate text-[0.9375rem] font-bold text-gray-900">{role.name}</span>
            {role.is_system && (
              <span className="rounded-full border border-gray-300 px-2 text-[0.6875rem] font-semibold text-gray-600">
                Built in
              </span>
            )}
            {!role.is_active && (
              <span className="rounded-full bg-gray-100 px-2 text-[0.6875rem] font-semibold text-gray-600">
                Switched off
              </span>
            )}
            {role.warnings.length > 0 && (
              <Tooltip label={role.warnings[0]}>
                <span className="text-amber-600" aria-label={role.warnings[0]}>
                  <TriangleAlert className="h-4 w-4" />
                </span>
              </Tooltip>
            )}
          </span>
          <span className="mt-0.5 line-clamp-2 block text-[0.8125rem] text-gray-500">
            {role.description || 'No description'}
          </span>
        </span>
      </button>
      <div className="flex items-center justify-between gap-2 border-t border-gray-100 px-4 py-2.5">
        <span className="flex items-center gap-1.5 text-[0.8125rem] text-gray-600">
          <Users className="h-4 w-4" aria-hidden />
          {memberCountText(role.user_count)}
        </span>
        <span className="flex items-center gap-1">
          <Tooltip label={canManage && !role.is_system ? 'Edit role' : 'Open role'}>
            <button
              type="button"
              aria-label={`Open ${role.name}`}
              onClick={open}
              className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
            >
              <Pencil className="h-4 w-4" />
            </button>
          </Tooltip>
          {role.is_system ? (
            <Tooltip label="Built-in roles can't be deleted">
              <span
                className="grid h-8 w-8 place-items-center text-gray-400"
                aria-label="Built-in roles can't be deleted"
              >
                <Lock className="h-4 w-4" />
              </span>
            </Tooltip>
          ) : (
            canManage && (
              <Tooltip label="Delete role">
                <button
                  type="button"
                  aria-label={`Delete ${role.name}`}
                  onClick={() => onDelete(role)}
                  className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-red-50 hover:text-red-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </Tooltip>
            )
          )}
        </span>
      </div>
    </article>
  );
}

export default function RolesPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('roles.manage');
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const roles = useRoles();

  const [card, setCard] = useState<RoleCard>('all');
  const [search, setSearch] = useState('');
  const [pageNumber, setPageNumber] = useState(1);
  const [deleting, setDeleting] = useState<Role | null>(null);

  const list = useMemo(() => roles.data ?? [], [roles.data]);
  const counts = roles.data ? { ...countRoles(list) } : null;
  const filtered = useMemo(() => filterRoles(list, card, search), [list, card, search]);
  const page = pageOf(filtered, pageNumber, PAGE_SIZE);

  let body: ReactElement;
  if (roles.isError) {
    body = (
      <div role="alert" className="rounded-2xl border border-red-200 bg-red-100/60 px-4 py-3 text-sm text-red-700">
        Couldn&apos;t load this.{' '}
        <button type="button" className="font-semibold underline" onClick={() => void roles.refetch()}>
          Try again
        </button>
      </div>
    );
  } else if (!roles.data) {
    body = (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-busy>
        {Array.from({ length: 3 }, (_, index) => (
          <Skeleton key={index} className="h-36 w-full rounded-2xl" />
        ))}
      </div>
    );
  } else if (filtered.length === 0) {
    body = (
      <div className="rounded-2xl border border-gray-200 bg-white px-6 py-10 text-center text-sm text-gray-500">
        No roles match your search.
      </div>
    );
  } else {
    body = (
      <>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {page.items.map((role) => (
            <RoleCardView key={role.id} role={role} canManage={canManage} onDelete={setDeleting} />
          ))}
        </div>
        <ListFooter className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white px-4 py-3">
          <p className="text-sm text-gray-600">{showingText(page, 'roles')}</p>
          <Pager page={page.page} pages={page.pages} onPage={setPageNumber} />
        </ListFooter>
      </>
    );
  }

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Roles</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">
            A role bundles rights you hand out to members. Owners can always do everything.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {can('members.read') && (
            <Button variant="outline" onClick={() => navigate('/app/users')}>
              <Users className="h-4 w-4" aria-hidden />
              Members
            </Button>
          )}
          {canManage && (
            <Link
              to="/app/users/roles/new"
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <Plus className="h-4 w-4" aria-hidden />
              Create role
            </Link>
          )}
        </div>
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        <CountCards
          cards={CARDS}
          counts={counts}
          active={card}
          onPick={(next) => {
            setCard(next);
            setPageNumber(1);
          }}
        />
        <div className="rounded-2xl border border-gray-200 bg-white p-3">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search roles"
              placeholder="Search roles..."
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPageNumber(1);
              }}
              className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
            />
          </div>
        </div>
        <div className={LIST_FILL}>{body}</div>
      </div>

      {deleting && (
        <DeleteRoleDialog
          role={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={() => {
            setDeleting(null);
            void refreshRoles(queryClient);
          }}
        />
      )}
    </div>
  );
}
