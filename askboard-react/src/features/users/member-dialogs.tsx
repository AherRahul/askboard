/**
 * The Team & roles dialogs (plan 07, 3.1.2, 3.1.3, 3.3 and 3.4): Create new user, Invite User,
 * Edit user details, and "Check their access".
 *
 * Create and Invite swap their form for a result once the server answers: the temporary password (shown
 * once) or the invite link, with a Copy button, so an admin can pass it on when email isn't set up.
 */
import clsx from 'clsx';
import { CircleCheck, Copy, Mail, X } from 'lucide-react';
import { FormEvent, ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select, Switch } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, FormAlert, TextField, TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { fullName } from '../../shared/utils/people';
import { useCatalogue } from '../roles/roles-api';
import { OFF_PILL, rightGroups } from '../roles/roles-logic';
import { createUser, inviteUser, updateMember, useMemberAccess } from './users-api';
import {
  assignableRoles,
  CreatedUser,
  defaultRoleId,
  emailProblem,
  InvitationCreated,
  Member,
  nameProblem,
  REACH_KINDS,
  reachOf,
  Role,
  sortRoles,
  viaText
} from './users-logic';

// ── Small parts ─────────────────────────────────────────────────────────────────────────────────

/** A read-only value with a Copy button (temporary password, invite link). */
export function CopyField({
  label,
  value,
  mono = false
}: {
  label: string;
  value: string;
  mono?: boolean;
}): ReactElement {
  const copy = (): void => {
    navigator.clipboard.writeText(value).then(
      () => toast.success(`${label} copied`),
      () => toast.error("Couldn't copy. Select the text and copy it yourself.")
    );
  };
  return (
    <div>
      <FieldLabel>{label}</FieldLabel>
      <div className="flex gap-2">
        <TextInput
          readOnly
          value={value}
          aria-label={label}
          onFocus={(event) => event.target.select()}
          className={clsx(mono && 'font-mono text-[0.8125rem]')}
        />
        <Button variant="outline" onClick={copy}>
          <Copy className="h-4 w-4" aria-hidden />
          Copy
        </Button>
      </div>
    </div>
  );
}

function ResultHead({ children, mail = false }: { children: ReactNode; mail?: boolean }): ReactElement {
  const Icon = mail ? Mail : CircleCheck;
  return (
    <div className="flex items-start gap-3">
      <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-green-100 text-green-700">
        <Icon className="h-5 w-5" aria-hidden />
      </span>
      <p className="pt-2 text-[0.9375rem] font-semibold text-gray-900">{children}</p>
    </div>
  );
}

/** Errors that belong under the email field whatever their code. */
const EMAIL_CODES = new Set(['access_policy_denied', 'already_member', 'invite_exists']);

interface IFormState {
  alert?: string;
  fields: Record<string, string>;
}

function formState(error: unknown): IFormState {
  if (error instanceof ApiError) {
    if (Object.keys(error.fields).length) return { fields: error.fields };
    if (EMAIL_CODES.has(error.code)) return { fields: { email: error.message } };
    return { alert: error.message, fields: {} };
  }
  return { alert: error instanceof Error ? error.message : String(error), fields: {} };
}

function roleOptions(roles: Role[]): { value: string; label: string }[] {
  return assignableRoles(roles).map((role) => ({ value: String(role.id), label: role.name }));
}

// ── Create new user (3.3) ───────────────────────────────────────────────────────────────────────

export function CreateUserDialog({
  open,
  roles,
  onClose,
  onDone
}: {
  open: boolean;
  roles: Role[];
  onClose: () => void;
  onDone: () => void;
}): ReactElement {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [roleId, setRoleId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<IFormState>({ fields: {} });
  const [result, setResult] = useState<CreatedUser | null>(null);

  // A fresh form each time it opens.
  useEffect(() => {
    if (!open) return;
    setName('');
    setEmail('');
    setRoleId(defaultRoleId(roles));
    setErrors({ fields: {} });
    setResult(null);
    // Only on opening: a roles refresh must not wipe what's typed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const fields: Record<string, string> = {};
    const nameError = nameProblem(name);
    const emailError = emailProblem(email);
    if (nameError) fields.full_name = nameError;
    if (emailError) fields.email = emailError;
    setErrors({ fields });
    if (Object.keys(fields).length) return;
    setBusy(true);
    try {
      const created = await createUser({ full_name: name.trim(), email: email.trim(), role_id: roleId });
      setResult(created);
      onDone();
    } catch (error) {
      setErrors(formState(error));
    } finally {
      setBusy(false);
    }
  };

  const person = result ? fullName(result.member) || result.member.email : '';

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent title="Create new user" width="max-w-[32rem]">
        {result ? (
          <div className="space-y-4 px-6 pt-4 pb-6">
            {result.new_account && result.temporary_password ? (
              <>
                <ResultHead>{person} can sign in now</ResultHead>
                <CopyField label="Temporary password" value={result.temporary_password} mono />
                <FieldHelp>
                  You&apos;ll only see this once. Share it safely and have them pick a new one when they first sign in.
                </FieldHelp>
                <CopyField label="Sign in at" value={result.sign_in_url} />
              </>
            ) : (
              <ResultHead>{person} was added to this workspace. They sign in with their own password.</ResultHead>
            )}
            <div className="flex justify-end pt-1">
              <Button onClick={onClose}>Done</Button>
            </div>
          </div>
        ) : (
          <form
            noValidate
            onSubmit={(event) => void submit(event)}
            className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-4 pb-6"
          >
            <FormAlert>{errors.alert}</FormAlert>
            <TextField
              label="Full Name"
              placeholder="John Doe"
              autoFocus
              value={name}
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
              error={errors.fields.full_name ?? errors.fields.first_name ?? errors.fields.last_name}
            />
            <TextField
              label="Email"
              type="email"
              placeholder="user@example.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              error={errors.fields.email}
            />
            <div>
              <FieldLabel htmlFor="create-user-role">Initial Role</FieldLabel>
              <Select
                id="create-user-role"
                value={roleId === null ? '' : String(roleId)}
                options={roleOptions(roles)}
                onChange={(value) => setRoleId(Number(value))}
              />
              <FieldError>{errors.fields.role_id}</FieldError>
            </div>
            <div className="flex justify-end pt-1">
              <Button type="submit" loading={busy} disabled={!name.trim() || !email.trim()}>
                Create User
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ── Invite User (3.4) ───────────────────────────────────────────────────────────────────────────

export function InviteDialog({
  open,
  roles,
  onClose,
  onDone
}: {
  open: boolean;
  roles: Role[];
  onClose: () => void;
  onDone: () => void;
}): ReactElement {
  const [email, setEmail] = useState('');
  const [roleId, setRoleId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<IFormState>({ fields: {} });
  const [result, setResult] = useState<InvitationCreated | null>(null);

  useEffect(() => {
    if (!open) return;
    setEmail('');
    setRoleId(defaultRoleId(roles));
    setErrors({ fields: {} });
    setResult(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const emailError = emailProblem(email);
    setErrors({ fields: emailError ? { email: emailError } : {} });
    if (emailError) return;
    setBusy(true);
    try {
      setResult(await inviteUser({ email: email.trim(), role_id: roleId }));
      onDone();
    } catch (error) {
      setErrors(formState(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent title="Invite User" width="max-w-[32rem]">
        {result ? (
          <div className="space-y-4 px-6 pt-4 pb-6">
            <ResultHead mail>
              {result.email_sent
                ? `Invite sent to ${result.email}`
                : "Email isn't set up for this workspace. Copy the link and send it yourself."}
            </ResultHead>
            <CopyField label="Invite link" value={result.invite_url} />
            <FieldHelp>The link works once and expires in 7 days.</FieldHelp>
            <div className="flex justify-end pt-1">
              <Button onClick={onClose}>Done</Button>
            </div>
          </div>
        ) : (
          <form
            noValidate
            onSubmit={(event) => void submit(event)}
            className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-4 pb-6"
          >
            <FormAlert>{errors.alert}</FormAlert>
            <TextField
              label="Email"
              type="email"
              placeholder="user@example.com"
              autoFocus
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              error={errors.fields.email}
            />
            <div>
              <FieldLabel htmlFor="invite-role">Role</FieldLabel>
              <Select
                id="invite-role"
                value={roleId === null ? '' : String(roleId)}
                options={roleOptions(roles)}
                onChange={(value) => setRoleId(Number(value))}
              />
              <FieldError>{errors.fields.role_id}</FieldError>
            </div>
            <div className="flex justify-end pt-1">
              <Button type="submit" loading={busy} disabled={!email.trim()}>
                Send invite
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ── Edit user details (3.1.2) ───────────────────────────────────────────────────────────────────

export function EditUserDialog({
  member,
  roles,
  onClose,
  onSaved
}: {
  member: Member | null;
  roles: Role[];
  onClose: () => void;
  onSaved: () => void;
}): ReactElement {
  const [name, setName] = useState('');
  const [roleIds, setRoleIds] = useState<number[]>([]);
  const [active, setActive] = useState(true);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<IFormState>({ fields: {} });

  useEffect(() => {
    if (!member) return;
    setName(fullName(member));
    setRoleIds(member.roles.map((role) => role.id));
    setActive(member.is_active);
    setErrors({ fields: {} });
  }, [member]);

  const byId = useMemo(() => new Map(roles.map((role) => [role.id, role])), [roles]);
  const addable = sortRoles(roles.filter((role) => !roleIds.includes(role.id)));

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!member) return;
    const fields: Record<string, string> = {};
    const nameError = nameProblem(name);
    if (nameError) fields.full_name = nameError;
    if (roleIds.length === 0) fields.role_ids = 'Give them at least one role.';
    setErrors({ fields });
    if (Object.keys(fields).length) return;
    setBusy(true);
    try {
      await updateMember(member.id, { full_name: name.trim(), role_ids: roleIds, is_active: active });
      toast.success('Changes saved.');
      onSaved();
    } catch (error) {
      const state = formState(error);
      // The granting rule and the last-admin rule are about the roles.
      if (error instanceof ApiError && (error.code === 'cannot_grant' || error.code === 'last_admin')) {
        setErrors({ fields: { role_ids: error.message } });
      } else setErrors(state);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={member !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent title="Edit user details" width="max-w-[32.5rem]">
        {member && (
          <form noValidate onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-col">
            <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-4 pb-2">
              <FormAlert>{errors.alert}</FormAlert>
              <TextField
                label="Full Name"
                value={name}
                maxLength={200}
                onChange={(event) => setName(event.target.value)}
                error={errors.fields.full_name ?? errors.fields.first_name ?? errors.fields.last_name}
              />
              <TextField label="Email" value={member.email} readOnly disabled />
              <div>
                <FieldLabel>Roles</FieldLabel>
                <div className="flex flex-wrap gap-1.5">
                  {roleIds.map((id) => {
                    const role = byId.get(id);
                    return (
                      <span
                        key={id}
                        className="inline-flex h-7 items-center gap-1.5 rounded-full bg-blue-50 pr-1 pl-3 text-xs font-bold text-blue-700"
                      >
                        {role?.name ?? `#${id}`}
                        {role && !role.is_active && (
                          <span className="rounded-full bg-gray-200 px-1.5 text-[0.625rem] font-semibold text-gray-600">
                            Switched off
                          </span>
                        )}
                        <button
                          type="button"
                          aria-label={`Take away ${role?.name ?? 'this role'}`}
                          onClick={() => setRoleIds((ids) => ids.filter((item) => item !== id))}
                          className="grid h-5 w-5 place-items-center rounded-full hover:bg-blue-100"
                        >
                          <X className="h-3 w-3" aria-hidden />
                        </button>
                      </span>
                    );
                  })}
                </div>
                {addable.length > 0 && (
                  <div className="mt-2">
                    <Select
                      aria-label="Add a role"
                      value=""
                      placeholder="Add a role..."
                      options={addable.map((role) => ({
                        value: String(role.id),
                        label: role.is_active ? role.name : `${role.name} (switched off)`
                      }))}
                      onChange={(value) => setRoleIds((ids) => [...ids, Number(value)])}
                    />
                  </div>
                )}
                <FieldError>{errors.fields.role_ids}</FieldError>
              </div>
              <div className="flex items-start justify-between gap-4 rounded-lg border border-gray-200 p-3">
                <div>
                  <p className="text-sm font-semibold text-gray-900">Can sign in</p>
                  <p className="mt-0.5 text-[0.8125rem] text-gray-500">
                    An inactive member can&apos;t sign in, but everything they made stays.
                  </p>
                  <FieldError>{errors.fields.is_active}</FieldError>
                </div>
                <Switch label="Can sign in" checked={active} onChange={setActive} />
              </div>
            </div>
            <div className="flex flex-none justify-end gap-2 px-6 pt-3 pb-6">
              <Button variant="outline" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" loading={busy}>
                Save changes
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ── Check their access (3.1.3) ──────────────────────────────────────────────────────────────────

function Block({ title, children }: { title: string; children: ReactNode }): ReactElement {
  return (
    <section className="rounded-xl border border-gray-200 p-4">
      <h3 className="text-sm font-bold text-gray-900">{title}</h3>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function ReachDialog({ member, onClose }: { member: Member | null; onClose: () => void }): ReactElement {
  const access = useMemberAccess(member?.id ?? null);
  const catalogue = useCatalogue();
  const [everyRight, setEveryRight] = useState(false);
  const name = member ? fullName(member) || member.email : '';

  useEffect(() => setEveryRight(false), [member]);

  const data = access.data;
  const roleNames = useMemo(() => new Map((data?.roles ?? []).map((role) => [role.id, role.name])), [data]);
  const held = useMemo(() => new Map((data?.permissions ?? []).map((item) => [item.key, item])), [data]);
  const groups = useMemo(() => (catalogue.data ? rightGroups(catalogue.data) : []), [catalogue.data]);
  // Names of everything reached, so "through {database}" can name the parent.
  const names = useMemo(() => {
    const map = new Map<string, string>();
    REACH_KINDS.forEach(({ kind }) => {
      const of = reachOf(data?.reach ?? {}, kind);
      if (of.mode === 'some') of.items.forEach((item) => map.set(`${kind}:${item.id}`, item.name));
    });
    return map;
  }, [data]);

  let body: ReactNode;
  if (access.isError || catalogue.isError) {
    body = (
      <p role="alert" className="text-sm text-red-700">
        Couldn&apos;t load this.{' '}
        <button type="button" className="font-semibold underline" onClick={() => void access.refetch()}>
          Try again
        </button>
      </p>
    );
  } else if (!data || !catalogue.data) {
    body = (
      <div className="space-y-3" aria-busy>
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    );
  } else {
    const full = data.is_owner || data.is_admin;
    const shownGroups = groups
      .map((group) => ({ ...group, rights: group.rights.filter((right) => everyRight || held.has(right.key)) }))
      .filter((group) => group.rights.length > 0);
    body = (
      <div className="space-y-4">
        <Block title="Roles">
          <div className="flex flex-wrap gap-1.5">
            {data.is_owner && (
              <span className="rounded-full bg-amber-100 px-2.5 py-1 text-[0.6875rem] font-bold text-amber-800 uppercase">
                Owner
              </span>
            )}
            {data.roles.map((role) => (
              <span
                key={role.id}
                className={clsx(
                  'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[0.6875rem] font-bold uppercase',
                  role.is_active ? 'bg-blue-50 text-blue-700' : 'bg-gray-100 text-gray-500'
                )}
              >
                <span className={clsx(!role.is_active && 'line-through')}>{role.name}</span>
                {!role.is_active && <span className="font-semibold normal-case">Switched off</span>}
              </span>
            ))}
          </div>
          {full && (
            <p className="mt-2 text-[0.8125rem] text-gray-500">
              {data.is_owner ? 'The owner' : 'An admin'} holds every right the workspace has switched on, and reaches
              everything.
            </p>
          )}
        </Block>

        <Block title="Rights">
          <div className="mb-3 flex justify-end">
            <Checkbox checked={everyRight} onChange={setEveryRight}>
              <span className="text-[0.8125rem] text-gray-700">Show every right</span>
            </Checkbox>
          </div>
          {shownGroups.length === 0 ? (
            <p className="text-sm text-gray-500">Their roles give no rights.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {shownGroups.map((group) => (
                <div key={group.key} className="rounded-lg border border-gray-200 bg-gray-50 p-3">
                  <p className="text-[0.8125rem] font-bold text-gray-900">{group.title}</p>
                  <ul className="mt-2 space-y-2">
                    {group.rights.map((right) => {
                      const item = held.get(right.key);
                      const off = item?.workspace_off ? 'workspace' : item?.plan_off ? 'plan' : null;
                      const from = (item?.from_roles ?? []).map((id) => roleNames.get(id)).filter(Boolean);
                      return (
                        <li key={right.id} className={clsx('text-[0.8125rem]', !item && 'opacity-50')}>
                          <span className="flex flex-wrap items-center gap-1.5">
                            <span
                              aria-hidden
                              className={clsx(
                                'grid h-4 w-4 flex-none place-items-center rounded-full border',
                                item ? 'border-blue-600 bg-blue-600 text-white' : 'border-gray-300 bg-white'
                              )}
                            >
                              {item && <CircleCheck className="h-3 w-3" />}
                            </span>
                            <span className="font-semibold text-gray-900">{right.label}</span>
                            <span className="sr-only">{item ? '(given)' : '(not given)'}</span>
                            {off && (
                              <span className="rounded-full border border-gray-300 px-1.5 text-[0.625rem] text-gray-500">
                                {OFF_PILL[off]}
                              </span>
                            )}
                          </span>
                          {from.length > 0 && (
                            <span className="mt-0.5 block pl-5.5 text-[0.75rem] text-gray-500">
                              from {from.join(', ')}
                            </span>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </Block>

        <Block title="Reach and rules">
          <ul className="space-y-2 text-[0.8125rem]">
            {REACH_KINDS.map(({ kind, many }) => {
              const of = reachOf(data.reach, kind);
              return (
                <li key={kind} className="flex flex-col gap-1 sm:flex-row sm:gap-3">
                  <span className="w-24 flex-none font-semibold text-gray-900 capitalize">{many}</span>
                  {of.mode === 'all' ? (
                    <span className="text-gray-700">Everything of this kind</span>
                  ) : of.mode === 'none' ? (
                    <span className="text-gray-500">None: no role lets them open {many}</span>
                  ) : (
                    <span className="flex min-w-0 flex-wrap gap-1.5">
                      {of.items.map((item) => {
                        const via = viaText(item, kind, names);
                        return (
                          <span key={item.id} className="rounded-md bg-gray-100 px-2 py-0.5 text-gray-800">
                            {item.name}
                            {via && <span className="text-gray-500"> ({via})</span>}
                          </span>
                        );
                      })}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
          <h4 className="mt-4 text-[0.8125rem] font-bold text-gray-900">Row and column rules that cover them</h4>
          {data.policies.length === 0 ? (
            <p className="mt-1 text-[0.8125rem] text-gray-500">No rules limit them.</p>
          ) : (
            <ul className="mt-2 space-y-1.5 text-[0.8125rem]">
              {data.policies.map((policy) => (
                <li key={policy.id} className="rounded-md border border-gray-200 px-3 py-2">
                  <span className="font-semibold text-gray-900">{policy.name}</span>
                  <span className="text-gray-500"> on {policy.dataset_name}</span>
                  <span className="mt-0.5 block font-mono text-[0.75rem] break-words text-gray-700">
                    {policy.policy_type === 'cls'
                      ? `Hides ${(policy.hidden_columns ?? []).join(', ') || 'no columns'}`
                      : policy.condition}
                  </span>
                  {!policy.is_valid && <span className="text-[0.75rem] text-amber-700">Needs fixing: not applied</span>}
                </li>
              ))}
            </ul>
          )}
        </Block>
      </div>
    );
  }

  return (
    <Dialog open={member !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title={`What ${name} can reach`}
        description="Everything their roles add up to, after workspace switches and plan limits."
        width="max-w-[47.5rem]"
      >
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6">{body}</div>
      </DialogContent>
    </Dialog>
  );
}
