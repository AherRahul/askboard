/**
 * The Automation schedule dialog (plan 10, 3.19), opened from the header's schedule button: the "Automated Schedule"
 * switch and, when it is on, the shared schedule picker on the workflow's own timezone. Save writes the schedule with
 * `PUT /workflows/{id}/schedule`.
 */
import { CalendarClock, Clock } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { FormAlert } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { DEFAULT_CRON, DRAFT_NOTE } from '../schedules/schedule-logic';
import SchedulePicker, { IScheduleValue } from '../schedules/schedule-picker';
import type { IWorkflow } from './workflow-types';
import { saveSchedule } from './workflows-api';

export const SCHEDULE_OFF_TEXT =
  'No schedule is set, so this automation runs only when someone starts it from the app, the API or a webhook.';

interface IScheduleDialogProps {
  open: boolean;
  onClose: () => void;
  workflow: IWorkflow;
  /** Opened from "Automated Schedule" in the Create new automation dialog: the switch starts on. */
  startOn?: boolean;
  onSaved: (workflow: IWorkflow) => void;
  readOnly?: boolean;
}

function Form({ workflow, startOn, onClose, onSaved, readOnly }: Omit<IScheduleDialogProps, 'open'>): ReactElement {
  const [enabled, setEnabled] = useState(Boolean(workflow.schedule_cron) || Boolean(startOn));
  const [value, setValue] = useState<IScheduleValue>({
    cron: workflow.schedule_cron ?? DEFAULT_CRON,
    timezone: workflow.timezone || 'UTC'
  });
  const [valid, setValid] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = (): void => {
    setSaving(true);
    setError(null);
    saveSchedule(workflow.id, { enabled, schedule: enabled ? value.cron : null, timezone: value.timezone })
      .then((next) => {
        onSaved(next);
        toast.success('Schedule saved');
        onClose();
      })
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : String(caught)))
      .finally(() => setSaving(false));
  };

  return (
    <>
      <div className="min-h-0 space-y-4 overflow-y-auto px-6 pt-2 pb-1">
        <FormAlert>{error ?? undefined}</FormAlert>
        <div className="flex items-center justify-between gap-4 rounded-xl border border-gray-200 px-4 py-3.5">
          <div className="min-w-0">
            <p className="text-sm font-bold text-gray-900">Automated Schedule</p>
            <p className="mt-0.5 text-sm text-gray-600">Pick when this automation should run on its own</p>
          </div>
          <Switch checked={enabled} onChange={setEnabled} label="Automated Schedule" disabled={readOnly || saving} />
        </div>
        {enabled ? (
          <div>
            <SchedulePicker
              value={value}
              onChange={setValue}
              idPrefix="wf-schedule"
              disabled={readOnly || saving}
              onValidity={setValid}
            />
            {workflow.status === 'draft' && <p className="mt-3 text-sm text-amber-700">{DRAFT_NOTE}</p>}
          </div>
        ) : (
          <div className="flex items-start gap-3 rounded-xl border border-dashed border-gray-300 bg-gray-50 px-4 py-4">
            <Clock className="mt-0.5 h-5 w-5 flex-none text-gray-500" aria-hidden />
            <p className="text-sm text-gray-700">{SCHEDULE_OFF_TEXT}</p>
          </div>
        )}
      </div>
      <div className="flex flex-none justify-end gap-2 px-6 pt-5 pb-6">
        <DialogClose asChild>
          <Button variant="ghost" disabled={saving}>
            Cancel
          </Button>
        </DialogClose>
        {!readOnly && (
          <Button onClick={save} loading={saving} disabled={enabled && !valid}>
            Save Schedule
          </Button>
        )}
      </div>
    </>
  );
}

export default function ScheduleDialog({ open, onClose, ...rest }: IScheduleDialogProps): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      {open && (
        <DialogContent
          title="Automation schedule"
          description={`Configure when ${rest.workflow.name} runs automatically`}
          bare
          width="max-w-[35rem]"
        >
          <div className="flex flex-none items-start gap-3 px-6 pt-6 pr-14 pb-4">
            <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-highlight/45 text-blue-800">
              <CalendarClock className="h-5 w-5" aria-hidden />
            </span>
            <div className="min-w-0">
              <DialogTitle className="text-lg font-bold text-gray-900">Automation schedule</DialogTitle>
              <DialogDescription className="mt-0.5 text-sm break-words text-gray-600">
                Configure when <strong className="font-bold text-gray-900">{rest.workflow.name}</strong> runs
                automatically
              </DialogDescription>
            </div>
          </div>
          <Form {...rest} onClose={onClose} />
        </DialogContent>
      )}
    </Dialog>
  );
}
