/**
 * The New alert / New digest / Edit dialog (plan 10, 3.5 to 3.7): a centred modal about 672 px wide on a light
 * grey-blue fill.
 *
 * Top to bottom: Name (focused), Type and Channel, Dataset and Chart (one source at a time), "Fires when" (alerts
 * only), Schedule, Format (and the board for a PDF) and Recipients, the red issues box, the grey check result, and
 * the footer: "Check against the data", "Send a test", then "Create" (new) or "Duplicate" and "Save changes" (edit).
 *
 * Every change is checked by the server 400 ms after the last one (`POST /alerts/test`, mode `validate`); its issues
 * fill the red box in the server's order. Create is on once a name is typed and the server refuses what is still
 * wrong. Closing with changes asks first. Without `alerts.manage` everything is read-only and the footer is "Close".
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Send, TriangleAlert } from 'lucide-react';
import { ReactElement, ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import SchedulePicker from '../schedules/schedule-picker';
import ChatChannelSelect from './chat-channel-select';
import {
  ALERTS_KEY,
  createAlert,
  duplicateAlert,
  testAlert,
  updateAlert,
  useAlertChannels,
  useAlertColumns
} from './alerts-api';
import {
  CHAT_CHANNELS_KEY,
  channelOptions,
  chatChannelLabel,
  columnChoices,
  eventToast,
  formatOptions,
  parseRecipients,
  RECIPIENT_PLACEHOLDERS,
  testSentToast
} from './alerts-logic';
import type { AlertFormat, AlertType, ChannelKey, IAlert, IAlertBody, IAlertIssue } from './alerts-types';
import {
  canCheck,
  canCreate,
  canSendTest,
  dialogTitle,
  discardTitle,
  formBody,
  formDirty,
  formFromAlert,
  formKey,
  IAlertForm,
  issuesFromError,
  newForm,
  withChannel,
  withChart,
  withDataset
} from './alert-form-logic';
import ConditionBuilder from './condition-builder';
import SourceCombobox from './source-combobox';

/** What the dialog opens on: a new alert or report, or an existing one. */
export type AlertDialogTarget = { kind: 'new'; type: AlertType; timezone: string } | { kind: 'edit'; alert: IAlert };

const TYPE_OPTIONS = [
  { value: 'alert', label: 'Alert' },
  { value: 'report', label: 'Digest' }
];

/** A label above its control, in the app's field label size. */
function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: ReactNode }): ReactElement {
  return (
    <div className="min-w-0">
      <FieldLabel htmlFor={htmlFor}>{label}</FieldLabel>
      {children}
    </div>
  );
}

/** A message the dialog keeps only while the form is the one it was about (a failed save, a check result). */
interface IKept<T> {
  key: string;
  value: T;
}

function AlertDialogBody({
  target,
  canManage,
  onClose,
  onSaved,
  onOpen
}: {
  target: AlertDialogTarget;
  canManage: boolean;
  onClose: () => void;
  onSaved: (alert: IAlert, created: boolean) => void;
  onOpen: (alert: IAlert) => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const editing = target.kind === 'edit';
  const saved = target.kind === 'edit' ? target.alert : null;
  const [initial] = useState<IAlertForm>(() =>
    target.kind === 'edit' ? formFromAlert(target.alert) : newForm(target.type, target.timezone)
  );
  const [form, setForm] = useState<IAlertForm>(initial);
  const [scheduleValid, setScheduleValid] = useState(true);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const [kept, setKept] = useState<IKept<IAlertIssue[]> | null>(null);
  const [check, setCheck] = useState<IKept<string> | null>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const disabled = !canManage;
  const id = (name: string): string => `alert-${name}`;

  const channels = useAlertChannels(true);

  // ── The builder's columns: what the server says a condition can name on the chart or dataset ──
  const alertColumns = useAlertColumns({
    chartId: form.type === 'alert' && form.chart ? form.chart.id : null,
    datasetId: form.type === 'alert' && !form.chart && form.dataset ? form.dataset.id : null
  });
  const columns = useMemo(
    () => (form.chart || form.dataset ? columnChoices(alertColumns.data) : []),
    [form.chart, form.dataset, alertColumns.data]
  );

  // ── Live validation, 400 ms after the last change ──
  const key = formKey(form);
  const validateBody = JSON.stringify(formBody(form, columns, true));
  const settledBody = useDebounced(validateBody, 400);
  const validate = useQuery({
    queryKey: ['alerts', 'validate', settledBody],
    queryFn: () => testAlert('validate', JSON.parse(settledBody)),
    enabled: canManage,
    retry: false,
    staleTime: 30_000,
    placeholderData: keepPreviousData
  });
  const liveIssues = validate.data?.issues ?? [];
  const issues = kept && kept.key === key ? kept.value : liveIssues;
  const warnings = validate.data?.warnings ?? [];
  const checkMessage = check && check.key === key ? check.value : null;

  // The check's answer sits under the fields: bring it into view when it arrives.
  const checkRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (checkMessage) checkRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [checkMessage]);

  const recipients = parseRecipients(form.channel, form.recipients);
  const dirty = canManage && formDirty(initial, form);

  const set = (patch: Partial<IAlertForm>): void => setForm((current) => ({ ...current, ...patch }));
  const onValidity = useCallback((valid: boolean) => setScheduleValid(valid), []);

  // ── Footer actions ──
  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: ALERTS_KEY });

  const save = useMutation({
    mutationFn: () => {
      const body = formBody(form, columns);
      if (saved) {
        // The type can't change once saved, so the edit leaves it out.
        const changes: Partial<IAlertBody> = { ...body };
        delete changes.type;
        return updateAlert(saved.id, changes);
      }
      return createAlert(body);
    },
    onSuccess: (alert) => {
      void refresh();
      toast.success(eventToast(alert.type ?? form.type, editing ? 'saved' : 'created'));
      onSaved(alert, !editing);
    },
    onError: (error) => {
      const fromServer = error instanceof ApiError ? issuesFromError(error.details) : null;
      if (fromServer && fromServer.length > 0) setKept({ key, value: fromServer });
      else toast.error(error);
    }
  });

  const duplicate = useMutation({
    mutationFn: () => duplicateAlert(saved?.id ?? 0),
    onSuccess: (copy) => {
      void refresh();
      toast.success(eventToast(copy.type ?? form.type, 'duplicated'));
      onOpen(copy);
    },
    onError: (error) => toast.error(error)
  });

  const runCheck = useMutation({
    mutationFn: () => testAlert('check', formBody(form, columns)),
    onSuccess: (reply) => {
      if (reply.check?.message) setCheck({ key, value: reply.check.message });
      else if (reply.issues.length > 0) setKept({ key, value: reply.issues });
    },
    onError: (error) => toast.error(error)
  });

  const sendTest = useMutation({
    mutationFn: () => testAlert('send', formBody(form, columns)),
    onSuccess: (reply) => {
      if (reply.test_message_sent) {
        // Team chat recipients are channel ids: name the channel ("#supply-chain"), not its number.
        const chatChannels = queryClient.getQueryData<{ id: number; name: string }[]>(CHAT_CHANNELS_KEY);
        const label = (recipient: string): string =>
          form.channel === 'chat' ? chatChannelLabel(chatChannels, recipient) : recipient;
        toast.success(testSentToast(recipients.valid, label));
      } else {
        setKept({
          key,
          value:
            reply.issues.length > 0
              ? reply.issues
              : [{ path: 'channel', code: 'SEND_FAILED', message: "The test couldn't be sent." }]
        });
      }
    },
    onError: (error) => toast.error(error)
  });

  const requestClose = (): void => {
    if (save.isPending) return;
    if (dirty) setConfirmDiscard(true);
    else onClose();
  };

  const busy = save.isPending || duplicate.isPending;
  const createLabel = editing
    ? save.isPending
      ? 'Saving...'
      : 'Save changes'
    : save.isPending
      ? 'Creating...'
      : 'Create';

  return (
    <Dialog open onOpenChange={(open) => !open && requestClose()}>
      <DialogContent
        title={dialogTitle(editing, form.type)}
        width="max-w-[42rem]"
        className="!bg-gray-50"
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          nameRef.current?.focus();
        }}
      >
        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-6 pt-4 pb-3">
          {saved?.status === 'broken' && (
            <p role="alert" className="flex items-start gap-2 text-sm text-red-700">
              <TriangleAlert className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
              <span>
                {saved.broken_reason
                  ? `${saved.broken_reason} `
                  : 'This alert stopped: its condition no longer fits its source. '}
                Fix the condition and save to turn it back on.
              </span>
            </p>
          )}

          <Field label="Name" htmlFor={id('name')}>
            <TextInput
              ref={nameRef}
              id={id('name')}
              value={form.name}
              onChange={(event) => set({ name: event.target.value })}
              maxLength={120}
              autoComplete="off"
              disabled={disabled}
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Type" htmlFor={id('type')}>
              <Select
                id={id('type')}
                value={form.type}
                options={TYPE_OPTIONS}
                onChange={(value) => set({ type: value as AlertType })}
                disabled={disabled || editing}
              />
            </Field>
            <Field label="Channel" htmlFor={id('channel')}>
              <Select
                id={id('channel')}
                value={form.channel}
                options={channelOptions(channels.data)}
                onChange={(value) => setForm((current) => withChannel(current, value as ChannelKey, channels.data))}
                disabled={disabled}
              />
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Dataset" htmlFor={id('dataset')}>
              <SourceCombobox
                id={id('dataset')}
                kind="dataset"
                label="Dataset"
                value={form.dataset}
                onChange={(item) =>
                  setForm((current) => withDataset(current, item ? { id: item.id, name: item.name } : null))
                }
                disabled={disabled}
              />
            </Field>
            <Field label="Chart" htmlFor={id('chart')}>
              <SourceCombobox
                id={id('chart')}
                kind="chart"
                label="Chart"
                value={form.chart}
                onChange={(item) => setForm((current) => withChart(current, item))}
                disabled={disabled}
              />
            </Field>
          </div>

          {form.type === 'alert' && (
            <div>
              <p className="mb-1.5 text-sm font-medium text-gray-900">Fires when</p>
              <ConditionBuilder
                idPrefix={id('condition')}
                mode={form.conditionMode}
                rows={form.rows}
                typed={form.typed}
                columns={columns}
                disabled={disabled}
                onRows={(rows) => set({ rows })}
                onTyped={(typed) => set({ typed })}
                onMode={(conditionMode, rows, typed) => set({ conditionMode, rows, typed })}
              />
            </div>
          )}

          <div>
            <p className="mb-2 text-sm font-medium text-gray-900">Schedule</p>
            <SchedulePicker
              idPrefix={id('schedule')}
              value={{ cron: form.cron, timezone: form.timezone }}
              onChange={(next) => set({ cron: next.cron, timezone: next.timezone })}
              disabled={disabled}
              onValidity={onValidity}
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="min-w-0 space-y-4">
              <Field label="Format" htmlFor={id('format')}>
                <Select
                  id={id('format')}
                  value={form.channel === 'email' ? form.format : 'none'}
                  options={formatOptions(form.channel, channels.data)}
                  onChange={(value) => set({ format: value as AlertFormat })}
                  disabled={disabled || form.channel !== 'email'}
                />
              </Field>
              {form.format === 'pdf' && form.channel === 'email' && (
                <Field label="Board" htmlFor={id('dashboard')}>
                  <SourceCombobox
                    id={id('dashboard')}
                    kind="dashboard"
                    label="Board"
                    placeholder="Choose a board"
                    value={form.dashboard}
                    onChange={(item) => set({ dashboard: item ? { id: item.id, name: item.name } : null })}
                    disabled={disabled}
                  />
                </Field>
              )}
            </div>
            <div className="min-w-0">
              <FieldLabel htmlFor={id('recipients')}>Recipients</FieldLabel>
              {/* Team chat (plan 13, 3.19): channels picked from a list, kept as ids in the same text */}
              {form.channel === 'chat' ? (
                <ChatChannelSelect
                  id={id('recipients')}
                  value={form.recipients}
                  onChange={(value) => set({ recipients: value })}
                  max={channels.data?.chat?.max_recipients ?? 5}
                  disabled={disabled}
                  invalid={Boolean(recipients.problem)}
                  describedBy={recipients.problem ? id('recipients-error') : undefined}
                />
              ) : (
                <TextInput
                  id={id('recipients')}
                  value={form.recipients}
                  onChange={(event) => set({ recipients: event.target.value })}
                  placeholder={RECIPIENT_PLACEHOLDERS[form.channel]}
                  invalid={Boolean(recipients.problem)}
                  aria-describedby={recipients.problem ? id('recipients-error') : undefined}
                  autoComplete="off"
                  spellCheck={false}
                  disabled={disabled}
                />
              )}
              <FieldError id={id('recipients-error')}>{recipients.problem}</FieldError>
            </div>
          </div>

          {canManage && issues.length > 0 && (
            <div
              role="status"
              aria-label="Issues"
              className="space-y-1 rounded-md border border-red-300 bg-red-100/50 px-4 py-3 text-[0.9375rem] text-red-700"
            >
              {issues.map((issue, index) => (
                <p key={`${issue.code}-${index}`}>{issue.message}</p>
              ))}
            </div>
          )}

          {canManage && warnings.length > 0 && (
            <div
              aria-label="Warnings"
              className="space-y-1 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-[0.9375rem] text-amber-700"
            >
              {warnings.map((warning, index) => (
                <p key={`${warning.code}-${index}`}>{warning.message}</p>
              ))}
            </div>
          )}

          {checkMessage && (
            <p
              ref={checkRef}
              role="status"
              aria-label="Check result"
              className="rounded-md border border-gray-200 bg-gray-100 px-4 py-3 text-[0.9375rem] text-gray-900"
            >
              {checkMessage}
            </p>
          )}
        </div>

        <div className="flex flex-none flex-wrap items-center gap-2 border-t border-gray-200/70 px-6 pt-3 pb-5">
          {canManage ? (
            <>
              <Button
                variant="outline"
                onClick={() => runCheck.mutate()}
                disabled={!canCheck(form, columns, liveIssues) || runCheck.isPending}
              >
                {runCheck.isPending && <Spinner className="h-3.5 w-3.5" />}
                {runCheck.isPending ? 'Checking...' : 'Check against the data'}
              </Button>
              <Button
                variant="outline"
                onClick={() => sendTest.mutate()}
                disabled={!canSendTest(form, channels.data) || sendTest.isPending}
              >
                {sendTest.isPending ? (
                  <Spinner className="h-3.5 w-3.5" />
                ) : (
                  <Send className="h-3.5 w-3.5" aria-hidden />
                )}
                Send a test
              </Button>
              <div className="ml-auto flex gap-2">
                {editing && (
                  <Button
                    variant="outline"
                    onClick={() => duplicate.mutate()}
                    disabled={busy || dirty}
                    title={dirty ? 'Save or discard your changes first' : undefined}
                  >
                    Duplicate
                  </Button>
                )}
                <Button
                  onClick={() => save.mutate()}
                  disabled={!canCreate(form) || !scheduleValid || busy || (editing && !dirty)}
                >
                  {createLabel}
                </Button>
              </div>
            </>
          ) : (
            <Button variant="outline" className="ml-auto" onClick={onClose}>
              Close
            </Button>
          )}
        </div>
      </DialogContent>

      <Dialog open={confirmDiscard} onOpenChange={setConfirmDiscard}>
        <DialogContent
          title={discardTitle(editing, form.type)}
          description="Your changes aren't saved."
          width="max-w-[26.25rem]"
        >
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="outline" onClick={() => setConfirmDiscard(false)}>
              Keep editing
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                setConfirmDiscard(false);
                onClose();
              }}
            >
              Discard
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Dialog>
  );
}

/** The dialog for `target`, or nothing. A new target starts a fresh form. */
export default function AlertDialog({
  target,
  canManage,
  onClose,
  onSaved,
  onOpen
}: {
  target: AlertDialogTarget | null;
  canManage: boolean;
  onClose: () => void;
  onSaved: (alert: IAlert, created: boolean) => void;
  onOpen: (alert: IAlert) => void;
}): ReactElement | null {
  if (!target) return null;
  const key = target.kind === 'edit' ? `edit-${target.alert.id}` : `new-${target.type}`;
  return (
    <AlertDialogBody
      key={key}
      target={target}
      canManage={canManage}
      onClose={onClose}
      onSaved={onSaved}
      onOpen={onOpen}
    />
  );
}
