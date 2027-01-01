/**
 * Alerts & digests (plan 10, 3.1 to 3.4, 3.8, 3.9): /app/alerts-reports. Conditions checked on a schedule (alerts)
 * and data sent on a schedule (digests): one list, told apart by the pills.
 *
 * Top to bottom: the title and the "New" menu (New alert, New digest); four stat cards, each tied to a pill (the
 * current one has a brand border); the toolbar (search, "Last modified" sort, the pills Alerts / Active / Paused /
 * Digests, kept in `?filter=`); then the empty state, or the table (NAME & DESCRIPTION, STATUS, LAST TRIGGERED,
 * RECIPIENTS, ACTIONS) with the paging card under it. A row opens the edit dialog; its actions are the delivery log,
 * send now, pause or resume, and delete (asks first).
 *
 * Needs `alerts.read`; `alerts.manage` shows New and the changing actions.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpDown,
  Bell,
  BellRing,
  ChevronDown,
  CirclePause,
  CirclePlay,
  FileText,
  History,
  LucideIcon,
  Plus,
  Radio,
  Search,
  Send,
  Trash2,
  TriangleAlert
} from 'lucide-react';
import { ReactElement, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Dialog, DialogContent, Menu, MenuContent, MenuItem, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { browserTimezone } from '../schedules/schedule-logic';
import { useSession } from '../session/session';
import AlertDialog, { AlertDialogTarget } from './alert-dialog';
import {
  ALERTS_KEY,
  deleteAlert,
  listDeliveries,
  sendNow,
  updateAlert,
  useAlertList,
  useAlertStats
} from './alerts-api';
import {
  AlertFilter,
  AlertSort,
  DELETE_TEXT,
  deleteTitle,
  detailLine,
  emptyKind,
  eventToast,
  FILTERS,
  filterFrom,
  isSort,
  lastTriggered,
  NO_MATCH,
  pageSizeFor,
  problemLine,
  recipientsText,
  searchFor,
  sendNowToast,
  showingText,
  SORTS,
  STAT_CARDS,
  statusOf,
  StatusTone
} from './alerts-logic';
import type { AlertType, DeliveryStatus, IAlert, IAlertStats } from './alerts-types';
import DeliveryLogDialog from './delivery-log-dialog';

const SUBTITLE = 'Alerts check your data on a schedule; digests send it to people and channels.';
const LABEL = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-600 uppercase';

const CARD_ICONS: Record<AlertFilter, LucideIcon> = {
  alerts: BellRing,
  active: Radio,
  paused: CirclePause,
  reports: FileText
};

const STATUS_TONES: Record<StatusTone, { pill: string; dot: string }> = {
  active: { pill: 'border-green-200 bg-green-100/70 text-green-800', dot: 'bg-green-500' },
  paused: { pill: 'border-gray-200 bg-gray-100 text-gray-600', dot: 'bg-gray-400' },
  broken: { pill: 'border-red-200 bg-red-100/70 text-red-700', dot: 'bg-red-500' }
};

const COLUMNS = ['Name & description', 'Status', 'Last triggered', 'Recipients', 'Actions'];

// ── Header and cards ────────────────────────────────────────────────────────────────────────────

function NewMenu({ onNew }: { onNew: (type: AlertType) => void }): ReactElement {
  return (
    <Menu>
      <MenuTrigger asChild>
        <Button size="lg">
          New
          <ChevronDown className="h-4 w-4" aria-hidden />
        </Button>
      </MenuTrigger>
      <MenuContent className="!min-w-[11rem]">
        <MenuItem onSelect={() => onNew('alert')}>
          <Bell className="h-4 w-4 text-gray-600" aria-hidden />
          New alert
        </MenuItem>
        <MenuItem onSelect={() => onNew('report')}>
          <FileText className="h-4 w-4 text-gray-600" aria-hidden />
          New digest
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}

function StatCards({
  stats,
  filter,
  onFilter
}: {
  stats: IAlertStats | undefined;
  filter: AlertFilter;
  onFilter: (filter: AlertFilter) => void;
}): ReactElement {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {STAT_CARDS.map((card) => {
        const Icon = CARD_ICONS[card.filter];
        const selected = card.filter === filter;
        return (
          <button
            key={card.filter}
            type="button"
            aria-pressed={selected}
            onClick={() => onFilter(card.filter)}
            className={clsx(
              'flex min-w-0 items-center justify-between gap-3 rounded-2xl border bg-white p-4 text-left transition-colors sm:p-5',
              selected ? 'border-blue-600' : 'border-gray-200 hover:border-gray-300'
            )}
          >
            <span className="min-w-0">
              <span className={clsx(LABEL, 'block truncate')}>{card.label}</span>
              <span className="mt-1 block text-2xl font-extrabold text-gray-900">
                {stats === undefined ? '-' : stats[card.stat].toLocaleString()}
              </span>
            </span>
            <span className="hidden h-11 w-11 flex-none place-items-center rounded-xl bg-highlight/45 text-blue-800 sm:grid">
              <Icon className="h-5 w-5" aria-hidden />
            </span>
          </button>
        );
      })}
    </div>
  );
}

// ── Empty states (3.3) ──────────────────────────────────────────────────────────────────────────

function EmptyState({
  filter,
  q,
  canManage,
  onNew
}: {
  filter: AlertFilter;
  q: string;
  canManage: boolean;
  onNew: (type: AlertType) => void;
}): ReactElement {
  const kind = emptyKind(filter, q);
  if (kind === 'no-match') {
    return (
      <div className="rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-10 text-center text-[0.9375rem] text-gray-600">
        {NO_MATCH}
      </div>
    );
  }
  const alerts = kind === 'no-alerts';
  const Icon = alerts ? BellRing : FileText;
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-14 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
        <Icon className="h-6 w-6" aria-hidden />
      </span>
      <h2 className="mt-4 text-lg font-bold text-gray-900">{alerts ? 'No alerts yet' : 'No digests yet'}</h2>
      <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
        {alerts
          ? 'Get told as soon as a condition you set comes true.'
          : 'Send a chart or board to people on a schedule.'}
      </p>
      {canManage && (
        <Button className="mt-5" onClick={() => onNew(alerts ? 'alert' : 'report')}>
          <Plus className="h-4 w-4" aria-hidden />
          {alerts ? 'New alert' : 'New digest'}
        </Button>
      )}
    </div>
  );
}

// ── The table ───────────────────────────────────────────────────────────────────────────────────

function ActionButton({
  label,
  icon: Icon,
  onClick,
  busy = false,
  disabled = false,
  danger = false
}: {
  label: string;
  icon: LucideIcon;
  onClick: () => void;
  busy?: boolean;
  disabled?: boolean;
  danger?: boolean;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        disabled={disabled || busy}
        onClick={(event) => {
          event.stopPropagation();
          onClick();
        }}
        className={clsx(
          'grid h-8 w-8 place-items-center rounded-full text-gray-600 transition-colors disabled:cursor-not-allowed disabled:opacity-50',
          danger ? 'hover:bg-red-100 hover:text-red-700' : 'hover:bg-blue-50 hover:text-blue-700'
        )}
      >
        {busy ? <Spinner className="h-4 w-4" /> : <Icon className="h-4 w-4" aria-hidden />}
      </button>
    </Tooltip>
  );
}

interface IRowActions {
  canManage: boolean;
  busy: { id: number; action: string } | null;
  onOpen: (alert: IAlert) => void;
  onLog: (alert: IAlert) => void;
  onSend: (alert: IAlert) => void;
  onToggle: (alert: IAlert) => void;
  onDelete: (alert: IAlert) => void;
}

function AlertRow({ alert, actions }: { alert: IAlert; actions: IRowActions }): ReactElement {
  const status = statusOf(alert);
  const tone = STATUS_TONES[status.tone];
  const problem = problemLine(alert);
  const last = lastTriggered(alert);
  const detail = detailLine(alert);
  const paused = status.tone === 'paused';
  const busy = (action: string): boolean => actions.busy?.id === alert.id && actions.busy.action === action;
  const rowBusy = actions.busy?.id === alert.id;

  return (
    <tr
      onClick={() => actions.onOpen(alert)}
      className="cursor-pointer border-b border-gray-100 align-middle last:border-0 hover:bg-gray-50"
    >
      <td className="min-w-0 px-6 py-4">
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            actions.onOpen(alert);
          }}
          className="block max-w-full truncate text-left text-[0.9375rem] font-bold text-gray-900 hover:text-blue-700"
        >
          {alert.name}
        </button>
        {detail && <p className="mt-1 truncate text-sm text-gray-600 italic">{detail}</p>}
        {problem && (
          <p className="mt-1 flex items-start gap-1.5 text-[0.8125rem] text-red-600">
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 flex-none" aria-hidden />
            <span className="min-w-0 break-words">{problem}</span>
          </p>
        )}
      </td>
      <td className="px-4 py-4">
        <span
          className={clsx(
            'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.6875rem] font-bold tracking-wide',
            tone.pill
          )}
        >
          <span className={clsx('h-1.5 w-1.5 rounded-full', tone.dot)} aria-hidden />
          {status.label}
        </span>
      </td>
      <td className="px-4 py-4">
        <p className={clsx('text-[0.9375rem]', last.never ? 'text-gray-600' : 'text-gray-900')}>{last.main}</p>
        {last.note && (
          <p
            className={clsx(
              'mt-0.5 text-[0.625rem] font-bold tracking-wide uppercase',
              last.noteTone === 'bad' ? 'text-red-600' : last.noteTone === 'good' ? 'text-green-600' : 'text-gray-600'
            )}
          >
            {last.note}
          </p>
        )}
      </td>
      <td className="px-4 py-4">
        <Tooltip label={alert.recipients.join(', ') || 'No recipients'} side="top">
          <span className="inline-block rounded bg-gray-100 px-2 py-1 text-xs text-gray-700">
            {recipientsText(alert.recipients.length)}
          </span>
        </Tooltip>
      </td>
      <td className="px-6 py-4">
        <div className="flex justify-end gap-1">
          <ActionButton label="Delivery log" icon={History} onClick={() => actions.onLog(alert)} />
          {actions.canManage && alert.can_edit !== false && (
            <>
              <ActionButton
                label="Send now"
                icon={Send}
                busy={busy('send')}
                disabled={rowBusy || alert.status === 'broken'}
                onClick={() => actions.onSend(alert)}
              />
              <ActionButton
                label={paused ? 'Resume' : 'Pause'}
                icon={paused ? CirclePlay : CirclePause}
                busy={busy('toggle')}
                disabled={rowBusy}
                onClick={() => actions.onToggle(alert)}
              />
              <ActionButton
                label="Delete"
                icon={Trash2}
                danger
                disabled={rowBusy}
                onClick={() => actions.onDelete(alert)}
              />
            </>
          )}
        </div>
      </td>
    </tr>
  );
}

// ── Delete (3.9) ────────────────────────────────────────────────────────────────────────────────

function DeleteDialog({
  alert,
  onClose,
  onDeleted
}: {
  alert: IAlert | null;
  onClose: () => void;
  onDeleted: (alert: IAlert) => void;
}): ReactElement {
  const remove = useMutation({
    mutationFn: (target: IAlert) => deleteAlert(target.id),
    onSuccess: (_reply, target) => onDeleted(target),
    onError: (error) => toast.error(error)
  });
  return (
    <Dialog open={alert !== null} onOpenChange={(open) => !open && !remove.isPending && onClose()}>
      {alert && (
        <DialogContent title={deleteTitle(alert.name)} description={DELETE_TEXT} width="max-w-[28rem]">
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="outline" onClick={onClose} disabled={remove.isPending}>
              Cancel
            </Button>
            <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(alert)}>
              Delete
            </Button>
          </div>
        </DialogContent>
      )}
    </Dialog>
  );
}

// ── Send now: wait a little for the run, so the toast can say what happened ─────────────────────

const POLL_MS = 1000;
const POLL_TRIES = 15;

async function sendAndWait(alert: IAlert): Promise<DeliveryStatus | null> {
  const reply = await sendNow(alert.id);
  if (alert.type === 'report') return null;
  if (reply.status) return reply.status;
  for (let attempt = 0; attempt < POLL_TRIES; attempt++) {
    await new Promise((resolve) => window.setTimeout(resolve, POLL_MS));
    const log = await listDeliveries(alert.id, 1).catch(() => null);
    const run = log?.data.find((delivery) => delivery.id === reply.delivery_id);
    if (run?.finished_at) return run.status;
  }
  return null;
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function AlertsPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('alerts.manage');
  const queryClient = useQueryClient();
  const [search, setSearch] = useSearchParams();
  const filter = filterFrom(search);
  const [typed, setTyped] = useState('');
  const q = useDebounced(typed, 300);
  const [sort, setSort] = useState<AlertSort>('-updated_at');
  // The page goes back to 1 whenever the pill, the search or the sort changes.
  const listKey = `${filter}|${q.trim()}|${sort}`;
  const [paging, setPaging] = useState({ key: listKey, page: 1 });
  const page = paging.key === listKey ? paging.page : 1;

  const [dialog, setDialog] = useState<AlertDialogTarget | null>(null);
  const [logOf, setLogOf] = useState<IAlert | null>(null);
  const [deleting, setDeleting] = useState<IAlert | null>(null);
  const [busy, setBusy] = useState<{ id: number; action: string } | null>(null);

  const state = { filter, q, sort, page };
  const list = useAlertList(state);
  const stats = useAlertStats();
  const rows = list.data?.data ?? [];
  const total = list.data?.meta.total ?? 0;
  const pageSize = pageSizeFor(filter);
  const pages = pageCount(pageSize, total);

  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: ALERTS_KEY });
  const setFilter = (next: AlertFilter): void => setSearch(searchFor(search, next));
  const openNew = (type: AlertType): void => setDialog({ kind: 'new', type, timezone: browserTimezone() });

  const toggle = useMutation({
    mutationFn: (alert: IAlert) => updateAlert(alert.id, { active: statusOf(alert).tone === 'paused' }),
    onMutate: (alert) => setBusy({ id: alert.id, action: 'toggle' }),
    onSuccess: (_updated, alert) => {
      const resumed = statusOf(alert).tone === 'paused';
      toast.success(eventToast(alert.type, resumed ? 'resumed' : 'paused'));
    },
    onError: (error) => toast.error(error),
    onSettled: () => {
      setBusy(null);
      void refresh();
    }
  });

  const send = useMutation({
    mutationFn: (alert: IAlert) => sendAndWait(alert),
    onMutate: (alert) => setBusy({ id: alert.id, action: 'send' }),
    onSuccess: (status, alert) => {
      const message = sendNowToast(alert.type, alert.name, status);
      if (status === 'failed') toast.error(message);
      else toast.success(message);
    },
    onError: (error) => toast.error(error),
    onSettled: () => {
      setBusy(null);
      void refresh();
    }
  });

  const actions: IRowActions = {
    canManage,
    busy,
    onOpen: (alert) => setDialog({ kind: 'edit', alert }),
    onLog: setLogOf,
    onSend: (alert) => send.mutate(alert),
    onToggle: (alert) => toggle.mutate(alert),
    onDelete: setDeleting
  };

  let body: ReactElement;
  if (list.isError && !list.data) {
    const requestId = list.error instanceof ApiError ? list.error.requestId : null;
    body = (
      <div role="alert" className="rounded-2xl border border-red-200 bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-red-200 bg-red-100/60 px-4 py-3">
          <p className="text-sm text-red-700">Alerts couldn&apos;t load. Try again.</p>
          <Button variant="outline" size="sm" onClick={() => void list.refetch()}>
            Retry
          </Button>
        </div>
        {requestId && <p className="mt-2 font-mono text-xs text-gray-500">Request ID: {requestId}</p>}
      </div>
    );
  } else if (!list.isPending && rows.length === 0) {
    body = <EmptyState filter={filter} q={q} canManage={canManage} onNew={openNew} />;
  } else {
    body = (
      <>
        <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[60rem] table-fixed text-left">
              <colgroup>
                <col />
                <col className="w-[9.5rem]" />
                <col className="w-[15rem]" />
                <col className="w-[11rem]" />
                <col className="w-[12.5rem]" />
              </colgroup>
              <thead className="border-b border-gray-200 text-xs font-bold tracking-wide text-gray-600 uppercase">
                <tr>
                  {COLUMNS.map((heading, index) => (
                    <th
                      key={heading}
                      scope="col"
                      className={clsx(
                        'py-4',
                        index === 0 ? 'px-6' : index === COLUMNS.length - 1 ? 'px-6 text-right' : 'px-4'
                      )}
                    >
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {list.isPending
                  ? Array.from({ length: 4 }, (_, index) => (
                      <tr key={index} className="border-b border-gray-100 last:border-0">
                        <td colSpan={COLUMNS.length} className="px-6 py-4">
                          <Skeleton className="h-10 w-full" />
                        </td>
                      </tr>
                    ))
                  : rows.map((alert) => <AlertRow key={alert.id} alert={alert} actions={actions} />)}
              </tbody>
            </table>
          </div>
        </div>
        {!list.isPending && total > 0 && (
          <ListFooter className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white px-6 py-4">
            <p className="text-[0.9375rem] text-gray-700">{showingText(page, pageSize, total, filter)}</p>
            <Pager page={page} pages={pages} onPage={(next) => setPaging({ key: listKey, page: next })} />
          </ListFooter>
        )}
      </>
    );
  }

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">
            Alerts &amp; digests
          </h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">{SUBTITLE}</p>
        </div>
        {canManage && <NewMenu onNew={openNew} />}
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        <StatCards stats={stats.data} filter={filter} onFilter={setFilter} />

        <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-4 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search alerts and digests"
              placeholder="Search alerts and digests..."
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full sm:w-[11.5rem]">
              <ArrowUpDown
                className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-gray-600"
                aria-hidden
              />
              <Select
                value={sort}
                options={SORTS}
                onChange={(value) => isSort(value) && setSort(value)}
                aria-label="Sort"
                className="!h-10 !pl-9 !text-sm"
              />
            </div>
            <span className="hidden h-6 w-px bg-gray-200 sm:block" aria-hidden />
            <div role="group" aria-label="Show" className="flex flex-wrap gap-1.5">
              {FILTERS.map((pill) => {
                const active = pill.value === filter;
                return (
                  <button
                    key={pill.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setFilter(pill.value)}
                    className={clsx(
                      'h-8 rounded-full px-3.5 text-[0.8125rem] transition-colors',
                      active
                        ? 'bg-blue-600 font-bold text-white'
                        : 'bg-gray-100 font-semibold text-gray-800 hover:bg-gray-200'
                    )}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className={LIST_FILL}>{body}</div>
      </div>

      <AlertDialog
        target={dialog}
        // The server says per alert whether this person may change it (owner, or alerts.manage over it).
        canManage={canManage && (dialog?.kind !== 'edit' || dialog.alert.can_edit !== false)}
        onClose={() => setDialog(null)}
        onOpen={(alert) => setDialog({ kind: 'edit', alert })}
        onSaved={(alert, created) => {
          setDialog(null);
          // A new digest shows under Digests; a new alert under Alerts unless its pill already lists it.
          if (created && alert.type === 'report' && filter !== 'reports') setFilter('reports');
          if (created && alert.type === 'alert' && (filter === 'reports' || filter === 'paused')) setFilter('alerts');
        }}
      />
      <DeliveryLogDialog alert={logOf} onClose={() => setLogOf(null)} />
      <DeleteDialog
        alert={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={(alert) => {
          setDeleting(null);
          toast.success(eventToast(alert.type, 'deleted'));
          void refresh();
        }}
      />
    </div>
  );
}
