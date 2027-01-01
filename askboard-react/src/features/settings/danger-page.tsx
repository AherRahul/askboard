/**
 * Settings > Danger zone, /app/settings/danger (plan 07, 3.21 and 4.16): "Suspend or delete this workspace" with
 * two rows, Suspend workspace and Permanently delete workspace.
 *
 * Only a member the platform allowed (GET /workspace/danger: the membership's danger flags, not a role right) sees
 * the buttons enabled. Each opens a dialog that needs the workspace's exact name and a reason. Both answers clear
 * the session cookies, so afterwards the person goes to sign-in: the workspace's own page after a suspension, the
 * root host's after a delete (the workspace's address is gone).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { PauseCircle, Trash2, TriangleAlert } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, setCsrfToken, unwrap } from '../../shared/api/client';
import { rootUrl } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { ILoginState, useSession } from '../session/session';
import { canConfirm, dangerProblems, IDangerForm, REASON_MAX, suspendedNote } from './danger-logic';
import SectionCard from './section-card';

type Action = 'suspend' | 'delete';

const TEXT: Record<Action, { title: string; body: string; reason: string; confirm: string }> = {
  suspend: {
    title: 'Suspend this workspace?',
    body: 'Everyone is signed out at once, admins included, and nobody can sign in until Askboard support reactivates it. Nothing is changed or deleted.',
    reason: 'Reason',
    confirm: 'Suspend workspace'
  },
  delete: {
    title: 'Delete this workspace for good?',
    body: "Every dataset, chart, board, run history entry and setting is destroyed. This can't be undone. Export anything you need first.",
    reason: 'Reason for deleting',
    confirm: 'Delete workspace'
  }
};

// The outlined red buttons of the two rows (pale while this member may not use them).
const OUTLINE_RED =
  'inline-flex h-10 items-center gap-2 rounded-md border border-red-300 bg-white px-4 text-sm font-semibold whitespace-nowrap text-red-600 hover:bg-red-50 disabled:cursor-not-allowed disabled:border-red-200 disabled:text-red-300 disabled:hover:bg-white';

function DangerDialog({
  action,
  workspaceName,
  onClose,
  onDone
}: {
  action: Action;
  workspaceName: string;
  onClose: () => void;
  onDone: () => void;
}): ReactElement {
  const text = TEXT[action];
  const [form, setForm] = useState<IDangerForm>({ name: '', reason: '' });
  const [touched, setTouched] = useState({ name: false, reason: false });
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const problems = dangerProblems(form, workspaceName);

  const run = useMutation({
    mutationFn: () => {
      const body = { confirm_name: form.name, reason: form.reason.trim() };
      return unwrap(
        action === 'suspend'
          ? api.POST('/api/v2/workspace/suspend', { body })
          : api.POST('/api/v2/workspace/delete', { body })
      );
    },
    onSuccess: onDone,
    onError: (error: unknown) => {
      const fields = (error as { fields?: Record<string, string> }).fields ?? {};
      setServerErrors(fields);
      toast.error(error);
    }
  });

  const set = (key: keyof IDangerForm, value: string): void => {
    setForm((current) => ({ ...current, [key]: value }));
    setServerErrors({});
  };

  const nameError = (touched.name && form.name && problems.name) || serverErrors.confirm_name;
  const reasonError = (touched.reason && problems.reason) || serverErrors.reason;

  return (
    <Dialog open onOpenChange={(open) => !open && !run.isPending && onClose()}>
      <DialogContent title={text.title} description={text.body} width="max-w-[30rem]">
        <form
          className="flex flex-col gap-4 px-6 pt-5"
          onSubmit={(event) => {
            event.preventDefault();
            if (canConfirm(form, workspaceName)) run.mutate();
          }}
        >
          {action === 'delete' ? (
            <>
              <NameField
                action={action}
                workspaceName={workspaceName}
                value={form.name}
                error={nameError}
                onChange={(value) => set('name', value)}
                onBlur={() => setTouched((t) => ({ ...t, name: true }))}
              />
              <ReasonField
                label={text.reason}
                value={form.reason}
                error={reasonError}
                onChange={(value) => set('reason', value)}
                onBlur={() => setTouched((t) => ({ ...t, reason: true }))}
              />
            </>
          ) : (
            <>
              <ReasonField
                label={text.reason}
                value={form.reason}
                error={reasonError}
                onChange={(value) => set('reason', value)}
                onBlur={() => setTouched((t) => ({ ...t, reason: true }))}
              />
              <NameField
                action={action}
                workspaceName={workspaceName}
                value={form.name}
                error={nameError}
                onChange={(value) => set('name', value)}
                onBlur={() => setTouched((t) => ({ ...t, name: true }))}
              />
            </>
          )}
          <div className="flex justify-end gap-2 pt-1 pb-6">
            <DialogClose asChild>
              <Button variant="outline" disabled={run.isPending}>
                Cancel
              </Button>
            </DialogClose>
            <Button type="submit" variant="danger" disabled={!canConfirm(form, workspaceName)} loading={run.isPending}>
              {text.confirm}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function NameField({
  action,
  workspaceName,
  value,
  error,
  onChange,
  onBlur
}: {
  action: Action;
  workspaceName: string;
  value: string;
  error?: string | false;
  onChange: (value: string) => void;
  onBlur: () => void;
}): ReactElement {
  const label = action === 'delete' ? 'Workspace name' : 'Type the workspace name to confirm';
  return (
    <div>
      <FieldLabel htmlFor="danger-name">{label}</FieldLabel>
      <TextInput
        id="danger-name"
        value={value}
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        invalid={Boolean(error)}
        aria-describedby="danger-name-hint"
      />
      {error ? (
        <FieldError id="danger-name-hint">{error}</FieldError>
      ) : (
        <p id="danger-name-hint" className="mt-1.5 text-[0.8125rem] text-gray-500">
          Type <strong className="font-semibold text-gray-900">{workspaceName}</strong>
        </p>
      )}
    </div>
  );
}

function ReasonField({
  label,
  value,
  error,
  onChange,
  onBlur
}: {
  label: string;
  value: string;
  error?: string | false;
  onChange: (value: string) => void;
  onBlur: () => void;
}): ReactElement {
  return (
    <div>
      <FieldLabel htmlFor="danger-reason">{label}</FieldLabel>
      <textarea
        id="danger-reason"
        rows={3}
        maxLength={REASON_MAX + 50}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        aria-invalid={Boolean(error) || undefined}
        aria-describedby={error ? 'danger-reason-error' : undefined}
        className="w-full resize-y text-[0.9375rem]"
      />
      <FieldError id="danger-reason-error">{error}</FieldError>
    </div>
  );
}

export default function DangerPage(): ReactElement {
  const { me } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const rights = useQuery({
    queryKey: ['workspace', 'danger'],
    queryFn: () => unwrap(api.GET('/api/v2/workspace/danger'))
  });
  const [open, setOpen] = useState<Action | null>(null);
  const workspaceName = me.organization?.name ?? '';

  /** The server signed everyone out: forget this session and go to sign-in. */
  const leave = (action: Action): void => {
    queryClient.clear();
    setCsrfToken(null);
    if (action === 'delete') {
      window.location.replace(rootUrl('/login'));
      return;
    }
    navigate('/login', { replace: true, state: { note: suspendedNote(workspaceName) } satisfies ILoginState });
  };

  return (
    <>
      <SectionCard
        icon={TriangleAlert}
        tone="danger"
        title="Suspend or delete this workspace"
        subtitle="Pause access to this workspace for a while, or delete it for good."
      >
        <div className="flex flex-col gap-4">
          <div
            id="setting-suspend"
            className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-gray-200 bg-white px-5 py-4"
          >
            <div className="min-w-0 flex-1 basis-64">
              <h3 className="text-sm font-bold text-gray-900">Suspend workspace</h3>
              <p className="mt-0.5 text-[0.8125rem] text-gray-600">
                Signs out every member, admins too, and keeps them out until Askboard support turns the workspace back
                on. Only for emergencies.
              </p>
            </div>
            <button
              type="button"
              className={OUTLINE_RED}
              disabled={!rights.data?.can_suspend}
              onClick={() => setOpen('suspend')}
            >
              <PauseCircle className="h-4 w-4" aria-hidden /> Suspend Workspace
            </button>
          </div>
          <div
            id="setting-delete"
            className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-red-200 bg-red-50 px-5 py-4"
          >
            <div className="min-w-0 flex-1 basis-64">
              <h3 className="text-sm font-bold text-red-700">Permanently delete workspace</h3>
              <p className="mt-0.5 text-[0.8125rem] text-gray-600">
                This can&apos;t be undone. Every dataset, chart, board and run history entry is erased for good.
              </p>
            </div>
            <button
              type="button"
              className={OUTLINE_RED}
              disabled={!rights.data?.can_delete}
              onClick={() => setOpen('delete')}
            >
              <Trash2 className="h-4 w-4" aria-hidden /> Delete Workspace
            </button>
          </div>
          {rights.data && !rights.data.can_suspend && !rights.data.can_delete && (
            <p className="text-xs text-gray-500">
              Only members Askboard support has allowed to suspend or delete this workspace can use these.
            </p>
          )}
        </div>
      </SectionCard>
      {open && (
        <DangerDialog
          action={open}
          workspaceName={workspaceName}
          onClose={() => setOpen(null)}
          onDone={() => leave(open)}
        />
      )}
    </>
  );
}
