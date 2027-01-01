/**
 * The two ways the Sources page shows connections (plan 01, 3.4 and 3.5): a card grid (the default)
 * and a table. Both carry the same four actions: Test, Duplicate, Edit, Delete (3.7). Clicking a card
 * does nothing; clicking a row only highlights it (there is no connection detail page).
 * Phase 13 app connections add their copy's status line, "Update now" and, for TallyPrime through the
 * program, "Get the Tally program" (plan 13, 3.14 and 3.15).
 */
import clsx from 'clsx';
import { CircleCheck, Clock, Copy, Download, Pencil, RefreshCw, Trash2 } from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { Tooltip } from '../../shared/ui/overlays';
import { canUpdateNow, usesTallyProgram } from '../app-connectors/app-connectors-logic';
import SyncStatus from '../app-connectors/sync-status';
import { IconTile, StatusBadge, TypeIcon } from './connection-visuals';
import { Connection, engineLabel, formatCreated, statusOf, testedText, timeAgo, TypeMap } from './databases-logic';

export interface IConnectionActions {
  canManage: boolean;
  /** The id whose test is running (its Test icon spins). */
  testingId: number | null;
  /** The id whose duplicate is running. */
  duplicatingId: number | null;
  onTest: (connection: Connection) => void;
  onDuplicate: (connection: Connection) => void;
  onEdit: (connection: Connection) => void;
  onDelete: (connection: Connection) => void;
  /** Phase 13: the id whose "Update now" request is on its way. */
  updatingId?: number | null;
  onUpdateNow?: (connection: Connection) => void;
  onTallyProgram?: (connection: Connection) => void;
}

function ActionButton({
  label,
  onClick,
  busy = false,
  danger = false,
  children
}: {
  label: string;
  onClick: () => void;
  busy?: boolean;
  danger?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        onClick={(event) => {
          event.stopPropagation();
          onClick();
        }}
        disabled={busy}
        className={clsx(
          'grid h-8 w-8 place-items-center rounded-md text-gray-600 transition-colors disabled:cursor-wait',
          danger ? 'hover:bg-red-100 hover:text-red-700' : 'hover:bg-gray-100 hover:text-gray-900'
        )}
      >
        {busy ? <Spinner className="h-4 w-4" /> : children}
      </button>
    </Tooltip>
  );
}

/** Test for everyone who can see the page; Duplicate, Edit and Delete only with databases.manage. */
function Actions({ connection, actions }: { connection: Connection; actions: IConnectionActions }): ReactElement {
  return (
    <div className="flex flex-none items-center gap-0.5">
      <ActionButton
        label="Test connection"
        busy={actions.testingId === connection.id}
        onClick={() => actions.onTest(connection)}
      >
        <CircleCheck className="h-4 w-4" aria-hidden />
      </ActionButton>
      {actions.canManage && (
        <>
          {actions.onUpdateNow && canUpdateNow(connection.sync) && (
            <ActionButton
              label="Update now"
              busy={actions.updatingId === connection.id || connection.sync?.status === 'running'}
              onClick={() => actions.onUpdateNow?.(connection)}
            >
              <RefreshCw className="h-4 w-4" aria-hidden />
            </ActionButton>
          )}
          {actions.onTallyProgram && usesTallyProgram(connection.sync) && (
            <ActionButton label="Get the Tally program" onClick={() => actions.onTallyProgram?.(connection)}>
              <Download className="h-4 w-4" aria-hidden />
            </ActionButton>
          )}
          <ActionButton
            label="Duplicate"
            busy={actions.duplicatingId === connection.id}
            onClick={() => actions.onDuplicate(connection)}
          >
            <Copy className="h-4 w-4" aria-hidden />
          </ActionButton>
          <ActionButton label="Edit" onClick={() => actions.onEdit(connection)}>
            <Pencil className="h-4 w-4" aria-hidden />
          </ActionButton>
          <ActionButton label="Delete" danger onClick={() => actions.onDelete(connection)}>
            <Trash2 className="h-4 w-4" aria-hidden />
          </ActionButton>
        </>
      )}
    </div>
  );
}

/** A file connection shows its file name under the name; a server shows its engine label. */
function subtitleOf(connection: Connection, types: TypeMap): string {
  return connection.file_name ?? engineLabel(connection, types);
}

// ── Cards ───────────────────────────────────────────────────────────────────────────────────────

function Row({ label, children }: { label: string; children: ReactNode }): ReactElement {
  return (
    <div className="flex items-center justify-between gap-3 py-1">
      <dt className="text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">{label}</dt>
      <dd className="min-w-0 truncate text-right text-[0.8125rem] font-medium text-gray-900">{children}</dd>
    </div>
  );
}

function ConnectionCard({
  connection,
  types,
  now,
  actions
}: {
  connection: Connection;
  types: TypeMap;
  now: number;
  actions: IConnectionActions;
}): ReactElement {
  const type = types.get(connection.db_type);
  return (
    <article
      aria-label={connection.name}
      className="flex min-w-0 flex-col rounded-2xl border border-gray-200 bg-white shadow-xs"
    >
      <header className="flex items-start gap-3 border-b border-gray-200 p-4">
        <IconTile icon={type?.icon} />
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-[0.9375rem] font-bold text-gray-900" title={connection.name}>
            {connection.name}
          </h3>
          <p className="truncate text-[0.8125rem] text-gray-500">{subtitleOf(connection, types)}</p>
        </div>
        <StatusBadge status={statusOf(connection)} />
      </header>
      <dl className="flex-1 px-4 py-3">
        <Row label="Engine">{engineLabel(connection, types)}</Row>
        <Row label="Datasets">{connection.datasets_count.toLocaleString()}</Row>
        <Row label="Created">{formatCreated(connection.created_at)}</Row>
      </dl>
      <SyncStatus sync={connection.sync} now={now} className="-mt-1 px-4 pb-3" />
      <footer className="flex items-center justify-between gap-2 border-t border-gray-200 py-2 pr-2 pl-4">
        <span className="flex min-w-0 items-center gap-1.5 text-[0.78125rem] text-gray-500">
          <Clock className="h-3.5 w-3.5 flex-none" aria-hidden />
          <span className="truncate">{testedText(connection.last_tested_at, now)}</span>
        </span>
        <Actions connection={connection} actions={actions} />
      </footer>
    </article>
  );
}

export function ConnectionGrid({
  connections,
  types,
  now,
  actions
}: {
  connections: Connection[];
  types: TypeMap;
  now: number;
  actions: IConnectionActions;
}): ReactElement {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {connections.map((connection) => (
        <ConnectionCard key={connection.id} connection={connection} types={types} now={now} actions={actions} />
      ))}
    </div>
  );
}

// ── Table ───────────────────────────────────────────────────────────────────────────────────────

const TH = 'px-4 py-3 text-left text-[0.6875rem] font-bold tracking-[0.08em] whitespace-nowrap text-gray-500 uppercase';

export function ConnectionTable({
  connections,
  types,
  now,
  actions
}: {
  connections: Connection[];
  types: TypeMap;
  now: number;
  actions: IConnectionActions;
}): ReactElement {
  const [selected, setSelected] = useState<number | null>(null);
  return (
    <div className="relative overflow-x-auto rounded-2xl border border-gray-200 bg-white">
      <table className="w-full min-w-[53.75rem] border-collapse">
        <thead className="border-b border-gray-200">
          <tr>
            <th className={TH}>Source</th>
            <th className={TH}>Status</th>
            <th className={TH}>Engine</th>
            <th className={TH}>Datasets</th>
            <th className={TH}>Last checked</th>
            <th className={TH}>Created</th>
            <th className={TH}>
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {connections.map((connection) => {
            const active = selected === connection.id;
            return (
              <tr
                key={connection.id}
                onClick={() => setSelected(connection.id)}
                aria-selected={active}
                className={clsx('border-b border-gray-100 last:border-b-0', active ? 'bg-blue-50' : 'hover:bg-gray-50')}
              >
                <td className="max-w-[20rem] px-4 py-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <TypeIcon icon={types.get(connection.db_type)?.icon} className="h-5 w-5 flex-none text-blue-600" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-gray-900">{connection.name}</p>
                      <p className="truncate text-xs text-gray-500">{subtitleOf(connection, types)}</p>
                      <SyncStatus sync={connection.sync} now={now} className="mt-0.5" />
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={statusOf(connection)} wide />
                </td>
                <td className="px-4 py-3 text-sm whitespace-nowrap text-gray-800">{engineLabel(connection, types)}</td>
                <td className="px-4 py-3 text-sm text-gray-800">{connection.datasets_count.toLocaleString()}</td>
                <td className="px-4 py-3 text-[0.8125rem] whitespace-nowrap text-gray-500">
                  {connection.last_tested_at ? timeAgo(connection.last_tested_at, now) : 'Never tested'}
                </td>
                <td className="px-4 py-3 text-[0.8125rem] whitespace-nowrap text-gray-800">
                  {formatCreated(connection.created_at)}
                </td>
                <td className="px-2 py-2">
                  <div className="flex justify-end">
                    <Actions connection={connection} actions={actions} />
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
