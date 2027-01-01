/**
 * The shapes of the Alerts & digests API (plan 10, 6.1): alerts and digests are one resource, told apart by `type`.
 * The server of this phase follows these shapes.
 */
import type { Schemas } from '../../shared/api/client';

export type AlertType = 'alert' | 'report';
export type ChannelKey = 'email' | 'slack' | 'whatsapp' | 'chat';
export type AlertFormat = 'csv' | 'pdf' | 'image' | 'none';
export type AlertStatus = 'active' | 'paused' | 'broken';
export type DeliveryStatus = 'sent' | 'failed' | 'not_fired' | 'skipped';

/** What the row reads from (a chart or dataset; a dashboard for a PDF report). */
export interface IAlertSource {
  kind: 'chart' | 'dataset' | 'dashboard';
  id: number;
  name: string;
}

/** One alert or report, as GET /alerts lists it and GET /alerts/{id} returns it. */
export interface IAlert {
  id: number;
  type: AlertType;
  name: string;
  description: string | null;
  dataset_id: number | null;
  chart_id: number | null;
  dashboard_id: number | null;
  source: IAlertSource | null;
  /** The dashboard a PDF report prints. */
  dashboard?: IAlertSource | null;
  /** `{}` for reports; `{expression, mode, rows}` for alerts (plan 5.1). */
  condition: Record<string, unknown>;
  channel: ChannelKey;
  recipients: string[];
  format: AlertFormat;
  schedule_cron: string;
  timezone: string;
  schedule_description?: string | null;
  active: boolean;
  status: AlertStatus;
  paused_reason: string | null;
  broken_reason: string | null;
  next_run_at: string | null;
  last_run_at?: string | null;
  last_triggered_at: string | null;
  last_status: DeliveryStatus | null;
  last_error: string | null;
  approval_status?: string;
  created_by?: number | null;
  owner_name?: string | null;
  /** False when this person may read it but not change it (not the owner and no alerts.manage on it). */
  can_edit?: boolean;
  created_at?: string;
  updated_at?: string;
  /** Names the dialog shows in the source pickers, when the server sends them. */
  dataset_name?: string | null;
  chart_name?: string | null;
  dashboard_name?: string | null;
}

export interface IAlertListMeta {
  page: number;
  page_size: number;
  total: number;
}

/** GET /alerts/stats: `active` and `paused` count alerts only. */
export interface IAlertStats {
  alerts: number;
  active: number;
  paused: number;
  reports: number;
}

/** One column a condition can name, GET /alerts/columns?chart_id= or ?dataset_id= (kind: number, text, date, boolean). */
export type IAlertColumn = Schemas['AlertColumnOut'];

/** DELETE /alerts/{id}. */
export type IAlertDeleted = Schemas['AlertDeleted'];

/** One channel of GET /alerts/channels. The reply is a list; each item names its channel. */
export interface IChannelInfo {
  channel?: ChannelKey;
  configured: boolean;
  missing_keys: string[];
  recipient_format: string;
  max_recipients: number;
  formats: AlertFormat[];
}

export type ChannelMap = Partial<Record<ChannelKey, IChannelInfo>>;

/** The alert object POST /alerts/test, POST /alerts and PATCH /alerts/{id} take. */
export interface IAlertBody {
  name: string;
  description?: string | null;
  type: AlertType;
  dataset_id: number | null;
  chart_id: number | null;
  dashboard_id: number | null;
  condition: Record<string, unknown>;
  channel: ChannelKey;
  recipients: string[];
  format: AlertFormat;
  schedule_cron: string;
  timezone: string;
}

export interface IAlertIssue {
  path: string;
  code: string;
  message: string;
}

/** POST /alerts/test's reply (the `validate` part; `check` adds `check`). */
export interface ITestReply {
  valid: boolean;
  issues: IAlertIssue[];
  warnings: IAlertIssue[];
  channel_ready: boolean;
  test_message_sent: boolean;
  check?: {
    fires?: boolean;
    rows_read?: number | null;
    matching_rows?: number | null;
    totals?: Record<string, unknown>;
    message: string;
  } | null;
}

/** One row of the delivery log, GET /alerts/{id}/deliveries (plan 5.2 and 6.1). */
export interface IDelivery {
  id: number;
  trigger: 'schedule' | 'send_now' | 'test' | string;
  is_test: boolean;
  status: DeliveryStatus;
  skip_reason?: string | null;
  channel: ChannelKey;
  recipients: string[];
  rows_read?: number | null;
  matching_rows?: number | null;
  attachment_name?: string | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

/** POST /alerts/{id}/send-now (202). */
export interface ISendNowReply {
  delivery_id: number;
  /** Set when the server ran it at once instead of queueing it. */
  status?: DeliveryStatus | null;
}

/** An item of the source pickers (datasets, charts, dashboards lists). */
export interface IPickItem {
  id: number;
  name: string;
  /** Charts: the dataset the chart reads (its columns are offered while the chart's own load). */
  dataset_id?: number | null;
}
