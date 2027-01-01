/**
 * The alert and digest dialog's form (plan 10, 3.5 to 3.7), kept apart from the dialog so it can be tested: a new
 * form's defaults, an existing alert as a form, the body POST /alerts/test, POST /alerts and PATCH /alerts/{id} take,
 * whether the form has unsaved changes, and when each footer button is enabled.
 */
import { DEFAULT_CRON } from '../schedules/schedule-logic';
import { defaultFormat, expressionOf, parseRecipients } from './alerts-logic';
import type { AlertFormat, AlertType, ChannelKey, ChannelMap, IAlert, IAlertBody, IAlertIssue } from './alerts-types';
import { conditionBody, conditionState, IColumnChoice, IConditionRow } from './condition-logic';

/** A picked chart, dataset or dashboard: its id and the name the picker shows. */
export interface IPicked {
  id: number;
  name: string;
}

export interface IAlertForm {
  name: string;
  type: AlertType;
  channel: ChannelKey;
  dataset: IPicked | null;
  chart: IPicked | null;
  dashboard: IPicked | null;
  conditionMode: 'builder' | 'text';
  rows: IConditionRow[];
  typed: string;
  cron: string;
  timezone: string;
  format: AlertFormat;
  recipients: string;
}

/** A new alert or report: Email, CSV, daily at 09:00 in the browser's zone. */
export function newForm(type: AlertType, timezone: string): IAlertForm {
  return {
    name: '',
    type,
    channel: 'email',
    dataset: null,
    chart: null,
    dashboard: null,
    conditionMode: 'builder',
    rows: [],
    typed: '',
    cron: DEFAULT_CRON,
    timezone,
    format: 'csv',
    recipients: ''
  };
}

/** The name a picker shows for a saved id: the server's name for it, else "#id". */
function picked(id: number | null, ...names: (string | null | undefined)[]): IPicked | null {
  if (id === null || id === undefined) return null;
  return { id, name: names.find((name) => Boolean(name)) || `#${id}` };
}

/** An existing alert or report as the dialog's form (3.7). */
export function formFromAlert(alert: IAlert): IAlertForm {
  const condition = conditionState(alert.condition);
  const sourceName = (kind: string): string | null => (alert.source?.kind === kind ? alert.source.name : null);
  return {
    name: alert.name,
    type: alert.type,
    channel: alert.channel,
    dataset: picked(alert.dataset_id, alert.dataset_name, sourceName('dataset')),
    chart: picked(alert.chart_id, alert.chart_name, sourceName('chart')),
    dashboard: picked(alert.dashboard_id, alert.dashboard?.name, alert.dashboard_name, sourceName('dashboard')),
    conditionMode: condition.mode,
    rows: condition.rows,
    typed: condition.typed || expressionOf(alert),
    cron: alert.schedule_cron,
    timezone: alert.timezone,
    format: alert.format,
    recipients: alert.recipients.join(', ')
  };
}

/** A different channel keeps the recipients typed and takes the channel's own format. */
export function withChannel(form: IAlertForm, channel: ChannelKey, channels: ChannelMap | undefined): IAlertForm {
  return { ...form, channel, format: defaultFormat(channel, channels) };
}

/** One source at a time (4.2): picking a dataset clears the chart, and the other way round. */
export function withDataset(form: IAlertForm, dataset: IPicked | null): IAlertForm {
  return { ...form, dataset, chart: dataset ? null : form.chart };
}

export function withChart(form: IAlertForm, chart: IPicked | null): IAlertForm {
  return { ...form, chart: chart ? { id: chart.id, name: chart.name } : null, dataset: chart ? null : form.dataset };
}

/**
 * The alert object the API takes. For the live check (`validate`) an empty name goes as "Untitled alert"
 * and only the recipients that pass the channel's check are sent, so the box doesn't repeat the line under the
 * field; Create and Save send every entry and let the server refuse the bad ones.
 */
export function formBody(form: IAlertForm, columns: IColumnChoice[], forValidate = false): IAlertBody {
  const name = form.name.trim();
  const recipients = parseRecipients(form.channel, form.recipients);
  return {
    name: forValidate && !name ? `Untitled ${WORD[form.type]}` : name,
    type: form.type,
    dataset_id: form.dataset?.id ?? null,
    chart_id: form.chart?.id ?? null,
    dashboard_id: form.format === 'pdf' ? (form.dashboard?.id ?? null) : null,
    condition: form.type === 'alert' ? conditionBody(form.conditionMode, form.rows, form.typed, columns) : {},
    channel: form.channel,
    recipients: forValidate ? recipients.valid : recipients.all,
    format: form.format,
    schedule_cron: form.cron.trim(),
    timezone: form.timezone
  };
}

/** What the form would save, as one comparable text (unsaved changes, and when a check result goes stale). */
export function formKey(form: IAlertForm): string {
  return JSON.stringify({
    ...formBody(form, []),
    mode: form.type === 'alert' ? form.conditionMode : null,
    rows: form.type === 'alert' && form.conditionMode === 'builder' ? form.rows : [],
    typed: form.type === 'alert' && form.conditionMode === 'text' ? form.typed.trim() : ''
  });
}

export function formDirty(initial: IAlertForm, form: IAlertForm): boolean {
  return formKey(initial) !== formKey(form);
}

/** "Create" is on once a name is typed, even while issues remain (4.18). */
export function canCreate(form: IAlertForm): boolean {
  return form.name.trim().length > 0;
}

/** Whether a source is chosen for what the form sends: a chart or dataset, or the dashboard of a PDF report. */
export function hasSource(form: IAlertForm): boolean {
  if (form.type === 'report' && form.format === 'pdf') return form.dashboard !== null;
  return form.chart !== null || form.dataset !== null;
}

/**
 * "Check against the data" (3.5.6): a source is chosen and, for an alert, there is a condition the server could read
 * (no condition issue in the live check).
 */
export function canCheck(form: IAlertForm, columns: IColumnChoice[], issues: IAlertIssue[]): boolean {
  if (!hasSource(form)) return false;
  if (form.type === 'report') return true;
  const condition = conditionBody(form.conditionMode, form.rows, form.typed, columns) as { expression?: string };
  if (!condition.expression) return false;
  return !issues.some((issue) => issue.path === 'condition');
}

/** "Send a test": the channel is set up and at least one recipient passes its check. */
export function canSendTest(form: IAlertForm, channels: ChannelMap | undefined): boolean {
  if (!channels?.[form.channel]?.configured) return false;
  return parseRecipients(form.channel, form.recipients).valid.length > 0;
}

/** What a person calls each type: a scheduled report is a digest. */
const WORD: Record<AlertType, string> = { alert: 'alert', report: 'digest' };

/** The dialog's title: "New alert", "New digest", "Edit alert", "Edit digest". */
export function dialogTitle(editing: boolean, type: AlertType): string {
  return `${editing ? 'Edit' : 'New'} ${WORD[type]}`;
}

/** The discard question: "Discard this alert?" for a new one, "Discard your changes?" while editing. */
export function discardTitle(editing: boolean, type: AlertType): string {
  return editing ? 'Discard your changes?' : `Discard this ${WORD[type]}?`;
}

/** The issues a failed save carries (400 validation_error with `details.issues`), or null. */
export function issuesFromError(details: Record<string, unknown> | undefined): IAlertIssue[] | null {
  const issues = details?.issues;
  if (!Array.isArray(issues)) return null;
  return issues
    .filter((issue): issue is IAlertIssue => Boolean(issue) && typeof (issue as IAlertIssue).message === 'string')
    .map((issue) => ({ path: String(issue.path ?? ''), code: String(issue.code ?? ''), message: issue.message }));
}
