/**
 * "Create new automation" (plan 10, 3.16): a name (required), an optional description and the execution trigger,
 * "Manual Trigger" or "Automated Schedule". Create sends `POST /workflows` (`schedule_cron: null`,
 * `status: "Draft"`, no steps) and opens the builder; with "Automated Schedule" chosen the builder opens with the
 * Automation schedule dialog already open and switched on.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { CalendarClock, LucideIcon, Play, Workflow } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FormAlert } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { WORKFLOW_DESCRIPTION_MAX, WORKFLOW_NAME_MAX } from './workflow-forms';
import { createWorkflow, WORKFLOWS_KEY } from './workflows-api';

type Trigger = 'manual' | 'schedule';

const LABEL = 'mb-1.5 block text-xs font-bold tracking-[0.06em] text-gray-700';

const TRIGGERS: { value: Trigger; title: string; text: string; icon: LucideIcon }[] = [
  { value: 'manual', title: 'Manual Trigger', text: 'Start it yourself, in the app or through the API', icon: Play },
  {
    value: 'schedule',
    title: 'Automated Schedule',
    text: 'Runs by itself on a repeating schedule',
    icon: CalendarClock
  }
];

function Form({ onClose }: { onClose: () => void }): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [trigger, setTrigger] = useState<Trigger>('manual');

  const create = useMutation({
    mutationFn: () =>
      createWorkflow({
        name: name.trim(),
        ...(description.trim() ? { description: description.trim() } : {}),
        schedule_cron: null,
        status: 'Draft',
        nodes: [],
        edges: []
      }),
    onSuccess: (workflow) => {
      void queryClient.invalidateQueries({ queryKey: WORKFLOWS_KEY });
      onClose();
      navigate(`/app/workflows/${workflow.id}${trigger === 'schedule' ? '?schedule=1' : ''}`);
    }
  });

  const error = create.error instanceof ApiError ? create.error : null;
  const fields = error?.fields ?? {};
  const formError = create.error && !fields.name && !fields.description ? create.error.message : null;

  return (
    <form
      className="flex min-h-0 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !create.isPending) create.mutate();
      }}
    >
      <div className="min-h-0 space-y-5 overflow-y-auto px-6 pt-2 pb-1">
        <FormAlert>{formError}</FormAlert>
        <div>
          <label htmlFor="wf-new-name" className={LABEL}>
            AUTOMATION NAME <span className="text-red-600">*</span>
          </label>
          <input
            id="wf-new-name"
            autoFocus
            value={name}
            maxLength={WORKFLOW_NAME_MAX}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Daily Customer Sync Pipeline"
            aria-invalid={Boolean(fields.name) || undefined}
            className="h-11 w-full text-[0.9375rem]"
          />
          <FieldError>{fields.name}</FieldError>
        </div>
        <div>
          <label htmlFor="wf-new-description" className={LABEL}>
            DESCRIPTION <span className="font-semibold text-gray-400">(OPTIONAL)</span>
          </label>
          <textarea
            id="wf-new-description"
            rows={3}
            value={description}
            maxLength={WORKFLOW_DESCRIPTION_MAX}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Briefly describe what this automation ingests, transforms, or outputs..."
            className="w-full resize-y text-[0.9375rem]"
          />
          <FieldError>{fields.description}</FieldError>
        </div>
        <fieldset>
          <legend className={LABEL}>EXECUTION TRIGGER</legend>
          <div role="radiogroup" aria-label="Execution trigger" className="grid gap-2.5 sm:grid-cols-2">
            {TRIGGERS.map((item) => {
              const Icon = item.icon;
              const chosen = trigger === item.value;
              return (
                <button
                  key={item.value}
                  type="button"
                  role="radio"
                  aria-checked={chosen}
                  onClick={() => setTrigger(item.value)}
                  className={clsx(
                    'flex min-w-0 items-center gap-3 rounded-xl border px-3.5 py-3 text-left transition-colors',
                    chosen ? 'border-blue-600 bg-blue-50' : 'border-gray-200 bg-white hover:border-gray-300'
                  )}
                >
                  <span
                    className={clsx(
                      'grid h-8 w-8 flex-none place-items-center rounded-lg',
                      chosen ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-600'
                    )}
                  >
                    <Icon className="h-4 w-4" aria-hidden />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-bold text-gray-900">{item.title}</span>
                    <span className="block text-xs text-gray-600">{item.text}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </fieldset>
      </div>
      <div className="flex flex-none justify-end gap-2 px-6 pt-5 pb-6">
        <DialogClose asChild>
          <Button variant="ghost" disabled={create.isPending}>
            Cancel
          </Button>
        </DialogClose>
        <Button type="submit" disabled={!name.trim()} loading={create.isPending}>
          Create automation
        </Button>
      </div>
    </form>
  );
}

export default function CreateWorkflowDialog({ open, onClose }: { open: boolean; onClose: () => void }): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      {open && (
        <DialogContent
          title="Create new automation"
          // Drawn below with DialogDescription; given here so the dialog keeps its description link.
          description="Name your pipeline and choose what starts it"
          bare
          width="max-w-[35rem]"
        >
          <div className="flex flex-none items-start gap-3 px-6 pt-6 pr-14 pb-4">
            <span className="grid h-11 w-11 flex-none place-items-center rounded-xl bg-blue-600 text-white">
              <Workflow className="h-5 w-5" aria-hidden />
            </span>
            <div className="min-w-0">
              <DialogTitle className="text-xl font-bold text-gray-900">Create new automation</DialogTitle>
              <DialogDescription className="mt-0.5 text-sm text-gray-600">
                Name your pipeline and choose what starts it
              </DialogDescription>
            </div>
          </div>
          <Form onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  );
}
