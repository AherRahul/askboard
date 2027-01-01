/**
 * Parts the Roles pages share (plan 07, 3.7 and 3.8): the rights grid, the floating save bar, and the
 * delete confirmation.
 */
import clsx from 'clsx';
import { Check, Minus, Save, Search } from 'lucide-react';
import { ReactElement, ReactNode, useMemo, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { deleteRole, useRole } from './roles-api';
import {
  groupCounter,
  groupState,
  IRightGroup,
  OFF_PILL,
  Role,
  searchRights,
  switchedOffNote,
  toggleGroup,
  toggleRight,
  twoColumns
} from './roles-logic';
import { plural } from '../users/users-logic';

// ── A round tick ────────────────────────────────────────────────────────────────────────────────

function Tick({ state }: { state: 'none' | 'some' | 'all' }): ReactElement {
  return (
    <span
      aria-hidden
      className={clsx(
        'grid h-[1.125rem] w-[1.125rem] flex-none place-items-center rounded-full border transition-colors',
        state === 'none' ? 'border-gray-400 bg-white' : 'border-blue-600 bg-blue-600 text-white'
      )}
    >
      {state === 'all' && <Check className="h-3 w-3" strokeWidth={3} />}
      {state === 'some' && <Minus className="h-3 w-3" strokeWidth={3} />}
    </span>
  );
}

// ── The rights card (3.7) ───────────────────────────────────────────────────────────────────────

function GroupBox({
  group,
  all,
  selected,
  readOnly,
  onChange
}: {
  group: IRightGroup;
  all: IRightGroup[];
  selected: ReadonlySet<number>;
  readOnly: boolean;
  onChange: (next: Set<number>) => void;
}): ReactElement {
  const full = all.find((item) => item.key === group.key) ?? group;
  const state = groupState(full, selected);
  return (
    <section
      className="rounded-xl border border-gray-200 bg-gray-50/70"
      aria-label={`${group.title} rights`}
      data-testid={`rights-group-${group.key}`}
    >
      <div className="flex items-center gap-2.5 border-b border-gray-200 px-3.5 py-2.5">
        <button
          type="button"
          role="checkbox"
          aria-checked={state === 'all' ? true : state === 'some' ? 'mixed' : false}
          aria-label={`Every ${group.title} right`}
          disabled={readOnly}
          onClick={() => onChange(toggleGroup(full, selected))}
          className="disabled:cursor-not-allowed disabled:opacity-60"
        >
          <Tick state={state} />
        </button>
        <h3 className="min-w-0 flex-1 truncate text-sm font-bold text-gray-900">{group.title}</h3>
        <span className="font-mono text-xs text-gray-500">{groupCounter(group, all, selected)}</span>
      </div>
      {full.switchedOff && (
        <p className="mx-3.5 mt-3 rounded-lg bg-gray-100 px-3 py-2 text-[0.75rem] text-gray-600">
          {switchedOffNote(full)}
        </p>
      )}
      <div className="grid gap-2 p-3.5 sm:grid-cols-2">
        {group.rights.map((right) => {
          const on = selected.has(right.id);
          return (
            <button
              key={right.id}
              type="button"
              role="checkbox"
              aria-checked={on}
              disabled={readOnly}
              title={right.description}
              onClick={() => onChange(toggleRight(right.id, selected))}
              className={clsx(
                'flex min-w-0 items-start gap-2.5 rounded-lg border bg-white px-3 py-2.5 text-left transition-colors',
                on ? 'border-blue-600' : 'border-gray-200 hover:border-gray-300',
                readOnly && 'cursor-default',
                right.off && 'opacity-60'
              )}
            >
              <span className="mt-0.5">
                <Tick state={on ? 'all' : 'none'} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[0.8125rem] font-bold text-gray-900">{right.label}</span>
                {right.off && (
                  <span className="mt-0.5 inline-block rounded-full border border-gray-300 px-1.5 text-[0.625rem] font-semibold text-gray-500">
                    {OFF_PILL[right.off]}
                  </span>
                )}
                <span className="block truncate font-mono text-[0.6875rem] text-gray-500">{right.key}</span>
                <span className="block truncate text-[0.6875rem] text-gray-500">{right.description}</span>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

export function RightsCard({
  groups,
  selected,
  readOnly,
  onChange
}: {
  groups: IRightGroup[];
  selected: ReadonlySet<number>;
  readOnly: boolean;
  onChange: (next: Set<number>) => void;
}): ReactElement {
  const [search, setSearch] = useState('');
  const shown = useMemo(() => searchRights(groups, search), [groups, search]);
  const [left, right] = twoColumns(shown);
  const column = (items: IRightGroup[]): ReactNode =>
    items.map((group) => (
      <GroupBox
        key={group.key}
        group={group}
        all={groups}
        selected={selected}
        readOnly={readOnly}
        onChange={onChange}
      />
    ));
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-4 sm:p-5" aria-label="Rights">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-gray-900">Rights</h2>
          <p className="text-sm text-gray-500">{selected.size.toLocaleString()} given</p>
        </div>
        <div className="relative w-full sm:w-[18rem]">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            aria-label="Search rights"
            placeholder="Search rights..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="h-9 w-full !pl-9 text-sm"
          />
        </div>
      </div>
      {shown.length === 0 ? (
        <p className="mt-6 text-center text-sm text-gray-500">No rights match your search.</p>
      ) : (
        <>
          {/* Two columns filled across, so the groups read left then right, row by row. */}
          <div className="mt-4 hidden gap-4 lg:grid lg:grid-cols-2">
            <div className="space-y-4">{column(left)}</div>
            <div className="space-y-4">{column(right)}</div>
          </div>
          <div className="mt-4 space-y-4 lg:hidden">{column(shown)}</div>
        </>
      )}
    </section>
  );
}

// ── Floating save bar ───────────────────────────────────────────────────────────────────────────

export function FloatingBar({
  text,
  error,
  cancelLabel,
  saveLabel,
  saving,
  canSave,
  onCancel,
  onSave
}: {
  text: string;
  error?: string | null;
  cancelLabel: string;
  saveLabel: string;
  saving: boolean;
  canSave: boolean;
  onCancel: () => void;
  onSave: () => void;
}): ReactElement {
  return (
    <div
      role="region"
      aria-label="Save the role"
      className="dv-slide-up fixed bottom-5 left-1/2 z-30 w-[min(32rem,calc(100vw-2rem))] -translate-x-1/2 rounded-full border border-gray-200 bg-white px-4 py-2.5 shadow-xl md:ml-10"
    >
      <div className="flex items-center justify-between gap-3">
        <p className="min-w-0 truncate pl-1 text-sm font-semibold text-gray-800">{text}</p>
        <div className="flex flex-none items-center gap-1.5">
          <Button variant="ghost" size="sm" onClick={onCancel} disabled={saving}>
            {cancelLabel}
          </Button>
          <Button size="sm" onClick={onSave} loading={saving} disabled={!canSave}>
            <Save className="h-4 w-4" aria-hidden />
            {saveLabel}
          </Button>
        </div>
      </div>
      {error && (
        <p role="alert" className="px-1 pt-1 pb-0.5 text-[0.8125rem] text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

// ── Delete role (3.8.3) ─────────────────────────────────────────────────────────────────────────

export function DeleteRoleDialog({
  role,
  onClose,
  onDeleted
}: {
  role: Role;
  onClose: () => void;
  onDeleted: () => void;
}): ReactElement {
  // The detail knows how many public links, embeds or TV screens see as this role.
  const detail = useRole(role.id);
  const [busy, setBusy] = useState(false);
  const links = detail.data?.used_by_links ?? 0;
  const holders = detail.data?.holders.length ?? role.user_count ?? 0;

  const remove = async (): Promise<void> => {
    setBusy(true);
    try {
      await deleteRole(role.id);
      toast.success('Role deleted.');
      onDeleted();
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title={`Delete ${role.name}?`} width="max-w-[28rem]">
        <div className="space-y-2 px-6 pt-2 text-sm text-gray-600">
          <p>
            {plural(holders, 'member')} {holders === 1 ? 'holds' : 'hold'} it. They lose its rights; their other roles
            stay. Access rules applied to this role stop covering them.
          </p>
          {links > 0 && (
            <p className="rounded-lg bg-amber-50 px-3 py-2 text-amber-800">
              Public links, embeds or TV screens that see as this role: {links.toLocaleString()}. Pick another role for
              them first.
            </p>
          )}
        </div>
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button variant="danger" loading={busy} disabled={!detail.data || links > 0} onClick={() => void remove()}>
            Delete role
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
