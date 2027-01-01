/**
 * The role pages (plan 07, 3.7 and 3.8): /app/users/roles/new and /app/users/roles/{id}.
 *
 * - New role: name, description and rights; the floating bar shows the count and "Create role".
 * - Built-in role (admin, member): everything shown read-only under a banner; nothing ticked (admin's rights
 *   are implicit, member's are none), no bar, no scopes, no delete.
 * - Custom role: editable; the bar appears once something changes; "Limit what it reaches" and "Delete role"
 *   sit in the header. Switching a role off asks first.
 *
 * Without roles.manage every role opens read-only.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ChevronRight, Info, ShieldCheck, Target, Trash2, TriangleAlert } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { TextField } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { LeaveDialog, useLeaveGuard } from '../../shared/ui/unsaved';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { NotFound } from '../shell/state-pages';
import { useSession } from '../session/session';
import { createRole, refreshRoles, saveRole, useCatalogue, useRole, useRoles } from './roles-api';
import { DeleteRoleDialog, FloatingBar, RightsCard } from './role-parts';
import {
  descriptionProblem,
  draftChanged,
  draftOf,
  EMPTY_DRAFT,
  holdersText,
  IRoleDraft,
  rightGroups,
  rightsSelectedText,
  RoleDetail,
  roleNameProblem,
  scopeLine
} from './roles-logic';
import ScopesDialog from './scopes-dialog';

function Breadcrumb({ last }: { last: string }): ReactElement {
  const link = 'font-semibold text-gray-600 hover:text-blue-700';
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm">
      <Link to="/app/users" className={link}>
        Users
      </Link>
      <ChevronRight className="h-4 w-4 flex-none text-gray-400" aria-hidden />
      <Link to="/app/users/roles" className={link}>
        Roles
      </Link>
      <ChevronRight className="h-4 w-4 flex-none text-gray-400" aria-hidden />
      <span className="truncate font-semibold text-gray-900" aria-current="page">
        {last}
      </span>
    </nav>
  );
}

interface IErrors {
  name?: string;
  description?: string;
  /** The red line in the bar: the granting rule, or anything else the server says. */
  bar?: string;
}

function errorsFrom(error: unknown): IErrors {
  if (error instanceof ApiError) {
    const fields = error.fields;
    if (fields.name || fields.description) return { name: fields.name, description: fields.description };
    if (error.code === 'role_name_taken') return { name: error.message };
    return { bar: error.message };
  }
  return { bar: error instanceof Error ? error.message : String(error) };
}

export default function RoleEditorPage(): ReactElement {
  const params = useParams();
  const isNew = params.id === undefined;
  const roleId = isNew ? null : Number(params.id);
  if (!isNew && (!Number.isInteger(roleId) || (roleId ?? 0) <= 0)) return <NotFound />;
  return <RoleEditor key={params.id ?? 'new'} roleId={roleId} />;
}

function RoleEditor({ roleId }: { roleId: number | null }): ReactElement {
  const { can } = useSession();
  const canManage = can('roles.manage');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const roles = useRoles();
  const catalogue = useCatalogue();
  const detail = useRole(roleId);

  const role: RoleDetail | undefined = detail.data;
  const isNew = roleId === null;
  const readOnly = !canManage || Boolean(role?.is_system);

  const [saved, setSaved] = useState<IRoleDraft>(EMPTY_DRAFT);
  const [draft, setDraft] = useState<IRoleDraft>(EMPTY_DRAFT);
  const [errors, setErrors] = useState<IErrors>({});
  const [saving, setSaving] = useState(false);
  const [confirmOff, setConfirmOff] = useState(false);
  const [scopesOpen, setScopesOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  // Where to go after a create or delete. Navigation waits for the render that releases the leave guard.
  const [goTo, setGoTo] = useState<string | null>(null);

  // Fill the form from the saved role, and again after each save.
  useEffect(() => {
    if (!role) return;
    const next = draftOf(role);
    setSaved(next);
    setDraft(next);
  }, [role]);

  const groups = useMemo(() => (catalogue.data ? rightGroups(catalogue.data) : []), [catalogue.data]);
  const dirty = !readOnly && draftChanged(draft, saved);
  const blocker = useLeaveGuard(goTo === null && (isNew ? canManage && draftChanged(draft, EMPTY_DRAFT) : dirty));
  // After the guard (its effect registers first), so the blocker already lets this through.
  useEffect(() => {
    if (goTo) navigate(goTo, { replace: true });
  }, [goTo, navigate]);

  if (detail.isError) {
    const missing = detail.error instanceof ApiError && detail.error.status === 404;
    return missing ? (
      <NotFound />
    ) : (
      <div
        role="alert"
        className="mx-auto max-w-[87.5rem] rounded-2xl border border-red-200 bg-red-100/60 p-4 text-sm text-red-700"
      >
        Couldn&apos;t load this.{' '}
        <button type="button" className="font-semibold underline" onClick={() => void detail.refetch()}>
          Try again
        </button>
      </div>
    );
  }

  const loading = !catalogue.data || !roles.data || (!isNew && !role);
  const title = isNew ? 'New role' : (role?.name ?? '');

  const validate = (): boolean => {
    const next: IErrors = {
      name: roleNameProblem(draft.name, roles.data ?? [], roleId) ?? undefined,
      description: descriptionProblem(draft.description) ?? undefined
    };
    setErrors(next);
    return !next.name && !next.description;
  };

  const form = () => ({
    name: draft.name.trim(),
    description: draft.description.trim(),
    is_active: draft.isActive,
    permission_ids: [...draft.rights].sort((a, b) => a - b)
  });

  const create = async (): Promise<void> => {
    if (!validate()) return;
    setSaving(true);
    try {
      const created = await createRole(form());
      toast.success('Role created.');
      await refreshRoles(queryClient);
      setGoTo(`/app/users/roles/${created.id}`);
    } catch (error) {
      setErrors(errorsFrom(error));
    } finally {
      setSaving(false);
    }
  };

  const save = async (): Promise<void> => {
    if (!role || !validate()) return;
    setSaving(true);
    try {
      const next = await saveRole(role.id, form());
      queryClient.setQueryData(['roles', 'detail', role.id], next);
      toast.success('Role saved.');
      void refreshRoles(queryClient);
    } catch (error) {
      setErrors(errorsFrom(error));
    } finally {
      setSaving(false);
    }
  };

  const trySave = (): void => {
    // Switching a role off takes its rights, scopes and rules from everyone holding it: ask first.
    if (saved.isActive && !draft.isActive) setConfirmOff(true);
    else void save();
  };

  return (
    <div className="mx-auto max-w-[87.5rem] pb-28">
      <Breadcrumb last={title || 'Role'} />

      <header className="mt-4 flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          <span className="grid h-12 w-12 flex-none place-items-center rounded-xl bg-blue-600 text-white">
            <ShieldCheck className="h-6 w-6" aria-hidden />
          </span>
          <div className="min-w-0">
            <h1 className="truncate text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">
              {loading && !isNew ? <Skeleton className="h-8 w-48" /> : title}
            </h1>
            <p className="mt-1 text-[0.9375rem] text-gray-600">
              {isNew ? 'Pick what members with this role can do.' : role ? holdersText(role.user_count) : ''}
            </p>
            {role && !role.is_system && (
              <p className="mt-0.5 text-[0.8125rem] text-gray-500">{scopeLine(role.scope_summary)}</p>
            )}
          </div>
        </div>
        {role && !role.is_system && canManage && (
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={() => setScopesOpen(true)}>
              <Target className="h-4 w-4" aria-hidden />
              Limit what it reaches
            </Button>
            <Button
              variant="outline"
              className="!border-red-300 !text-red-600 hover:!bg-red-50"
              onClick={() => setDeleting(true)}
            >
              <Trash2 className="h-4 w-4" aria-hidden />
              Delete role
            </Button>
          </div>
        )}
      </header>

      {role?.is_system && (
        <div className="mt-5 flex items-center gap-2.5 rounded-xl bg-gray-100 px-4 py-3 text-sm text-gray-700">
          <Info className="h-4 w-4 flex-none text-gray-500" aria-hidden />This role comes with Askboard. You can assign
          it to members but not edit it.
        </div>
      )}
      {role && role.warnings.length > 0 && (
        <ul className="mt-5 space-y-1.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {role.warnings.map((warning) => (
            <li key={warning} className="flex items-start gap-2">
              <TriangleAlert className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
              {warning}
            </li>
          ))}
        </ul>
      )}

      {loading ? (
        <div className="mt-5 space-y-4" aria-busy>
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-96 w-full rounded-2xl" />
        </div>
      ) : (
        <div className="mt-5 space-y-4">
          <section className="rounded-2xl border border-gray-200 bg-white p-4 sm:p-5" aria-label="Role details">
            <div className="grid gap-4 md:grid-cols-2">
              <TextField
                label="Name"
                placeholder="e.g. Financial analyst"
                value={draft.name}
                maxLength={80}
                disabled={readOnly}
                onChange={(event) => setDraft({ ...draft, name: event.target.value })}
                error={errors.name}
              />
              <TextField
                label="Description"
                placeholder="What people with this role do"
                value={draft.description}
                maxLength={300}
                disabled={readOnly}
                onChange={(event) => setDraft({ ...draft, description: event.target.value })}
                error={errors.description}
              />
            </div>
            {!isNew && (
              <div className="mt-4 flex items-start justify-between gap-4 rounded-xl border border-gray-200 p-3.5">
                <div>
                  <p className="text-sm font-bold text-gray-900">Switched on</p>
                  <p className="mt-0.5 text-[0.8125rem] text-gray-500">
                    Switching a role off takes its rights, scopes and security rules away from everyone who holds it.
                    Switch it back on to restore them.
                  </p>
                </div>
                <Switch
                  label="Switched on"
                  checked={draft.isActive}
                  disabled={readOnly}
                  onChange={(on) => setDraft({ ...draft, isActive: on })}
                />
              </div>
            )}
          </section>

          <div className={clsx(readOnly && 'select-text')}>
            <RightsCard
              groups={groups}
              selected={draft.rights}
              readOnly={readOnly}
              onChange={(rights) => setDraft({ ...draft, rights })}
            />
          </div>
        </div>
      )}

      {!loading && isNew && canManage && (
        <FloatingBar
          text={rightsSelectedText(draft.rights.size)}
          error={errors.bar}
          cancelLabel="Cancel"
          saveLabel="Create role"
          saving={saving}
          canSave={draft.name.trim().length > 0}
          onCancel={() => navigate('/app/users/roles')}
          onSave={() => void create()}
        />
      )}
      {!loading && !isNew && dirty && (
        <FloatingBar
          text={rightsSelectedText(draft.rights.size)}
          error={errors.bar}
          cancelLabel="Discard"
          saveLabel="Save changes"
          saving={saving}
          canSave={draft.name.trim().length > 0}
          onCancel={() => {
            setDraft(saved);
            setErrors({});
          }}
          onSave={trySave}
        />
      )}

      {confirmOff && role && (
        <ConfirmDialog
          title={`Switch off ${role.name}?`}
          body={`Its ${role.user_count ?? 0} holders lose its rights, scopes and security rules until it's switched on again.`}
          confirm="Switch off"
          onClose={() => setConfirmOff(false)}
          onConfirm={async () => {
            setConfirmOff(false);
            await save();
          }}
        />
      )}
      {scopesOpen && role && <ScopesDialog role={role} onClose={() => setScopesOpen(false)} />}
      {deleting && role && (
        <DeleteRoleDialog
          role={role}
          onClose={() => setDeleting(false)}
          onDeleted={() => {
            setDeleting(false);
            void refreshRoles(queryClient);
            setGoTo('/app/users/roles');
          }}
        />
      )}
      <LeaveDialog blocker={blocker} />
    </div>
  );
}
