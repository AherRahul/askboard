/**
 * Personal keys and clients (plan 09, 3.7 to 3.10): two cards over one GET /mcp/connections (the member's own active
 * keys and apps).
 *
 * Personal API keys: "New key" (off, with a tooltip, while AI connectors are off), a table of Name and prefix,
 * Access pills, Toolsets, Last used and Expires (amber within 3 days), and a trash button that revokes at once and
 * says so in a toast (no confirm, as the video shows). Clicking a row opens Edit key, which can only untick.
 *
 * Connected AI clients: the member's approved sessions in Claude, ChatGPT or Gemini, with Access, Toolsets, Last
 * used and "Disconnect".
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Bot, KeyRound, Plus, Trash2 } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { FormAlert } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { listMyConnections, MCP_QUERY, MY_CONNECTIONS_QUERY, narrowConnection, stopConnection } from './mcp-api';
import {
  choiceSummary,
  expiresSoon,
  inOrder,
  LEVEL_ORDER,
  LEVELS,
  narrowCards,
  prefixText,
  relativeInline,
  relativeTime,
  toggled,
  toolsetTitles
} from './mcp-logic';
import { AccessPills, CardGrid, EmptyBox, HeaderIcon } from './mcp-ui';
import { CopyKeyDialog, NewKeyDialog } from './new-key-dialog';
import type { IMcpConnection, IMcpKeyReply, IMcpOverview, IMcpToolset } from './mcp-types';

const CONNECTORS_OFF = 'AI connectors are switched off.';

/** A clock for relative times that moves on once a minute. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

function CardHeader({
  icon,
  title,
  text,
  aside
}: {
  icon: ReactElement;
  title: string;
  text: string;
  aside?: ReactElement;
}): ReactElement {
  return (
    <header className="flex flex-wrap items-start gap-3">
      <HeaderIcon>{icon}</HeaderIcon>
      {/* The basis lets the buttons drop below the text on a phone instead of squeezing it. */}
      <div className="min-w-0 flex-1 basis-[15rem]">
        <h2 className="text-base font-bold text-gray-900">{title}</h2>
        <p className="mt-0.5 text-[0.8125rem] text-gray-500">{text}</p>
      </div>
      {aside && <div className="flex flex-none items-center gap-2">{aside}</div>}
    </header>
  );
}

const TH = 'px-3 py-2.5 text-[0.8125rem] font-medium whitespace-nowrap text-gray-500';
const TD = 'px-3 py-3 align-middle';

function TableSkeleton(): ReactElement {
  return (
    <div className="mt-5 flex flex-col gap-2">
      {Array.from({ length: 2 }, (_, index) => (
        <Skeleton key={index} className="h-12 w-full" />
      ))}
    </div>
  );
}

// ── Edit key (3.7) ──────────────────────────────────────────────────────────────────────────────

function EditKeyForm({
  connection,
  catalogue,
  onDone
}: {
  connection: IMcpConnection;
  catalogue: IMcpToolset[];
  onDone: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const order = catalogue.map((toolset) => toolset.key);
  const [access, setAccess] = useState<string[]>(connection.access);
  const [toolsets, setToolsets] = useState<string[]>(connection.toolsets);
  const changed = access.length !== connection.access.length || toolsets.length !== connection.toolsets.length;

  const save = useMutation({
    mutationFn: () =>
      narrowConnection(connection.id, { access: inOrder(access, LEVEL_ORDER), toolsets: inOrder(toolsets, order) }),
    onSuccess: () => {
      toast.success(`Saved "${connection.name}".`);
      void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
      onDone();
    }
  });

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-5 pb-4">
        <FormAlert>{save.error?.message}</FormAlert>
        <CardGrid
          label="Access"
          layout="row"
          cards={narrowCards(LEVELS, connection.access, access, 'read')}
          onChange={(key, on) => setAccess((current) => toggled(current, key, on, LEVEL_ORDER))}
        />
        <div className="mt-5">
          <CardGrid
            label="Toolsets"
            layout="two"
            cards={narrowCards(catalogue, connection.toolsets, toolsets, 'core')}
            onChange={(key, on) => setToolsets((current) => toggled(current, key, on, order))}
          />
        </div>
      </div>
      <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-gray-200 px-6 pt-4 pb-5">
        <p className="text-[0.8125rem] text-gray-600">
          {choiceSummary(access, toolsets, `expires ${relativeInline(connection.expires_at, Date.now())}`)}
        </p>
        <div className="flex gap-2">
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button onClick={() => save.mutate()} disabled={!changed} loading={save.isPending}>
            Save
          </Button>
        </div>
      </div>
    </>
  );
}

function EditKeyDialog({
  connection,
  catalogue,
  onClose
}: {
  connection: IMcpConnection | null;
  catalogue: IMcpToolset[];
  onClose: () => void;
}): ReactElement {
  return (
    <Dialog open={connection !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title="Edit key"
        description={
          connection
            ? `"${connection.name}" can be narrowed here. For more access or toolsets, make a new key.`
            : undefined
        }
        width="max-w-[37.5rem]"
      >
        {connection && <EditKeyForm connection={connection} catalogue={catalogue} onDone={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

// ── Personal API keys (3.7) ─────────────────────────────────────────────────────────────────────

function KeysCard({
  overview,
  keys,
  loading,
  error
}: {
  overview: IMcpOverview;
  keys: IMcpConnection[];
  loading: boolean;
  error: string | null;
}): ReactElement {
  const queryClient = useQueryClient();
  const now = useNow();
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<IMcpKeyReply | null>(null);
  const [editing, setEditing] = useState<IMcpConnection | null>(null);
  const member = overview.member ?? null;

  const revoke = useMutation({
    mutationFn: (connection: IMcpConnection) => stopConnection(connection.id),
    onSuccess: (reply, connection) => {
      toast.success(reply.message || `Revoked "${connection.name}". Clients using it stop working now.`);
      void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
    },
    onError: (failure) => toast.error(failure)
  });

  const newKey = (
    <Button onClick={() => setCreating(true)} disabled={!overview.enabled || !member}>
      <Plus className="h-4 w-4" aria-hidden />
      New key
    </Button>
  );

  return (
    <section id="setting-mcp-keys" className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <CardHeader
        icon={<KeyRound className="h-5 w-5" aria-hidden />}
        title="Personal API keys"
        text="Keys you created for CLIs and scripts. Revoking one stops it immediately."
        aside={
          overview.enabled ? (
            newKey
          ) : (
            <Tooltip label={CONNECTORS_OFF} side="top">
              {/* A disabled button gets no pointer events: the wrapper carries the tooltip. */}
              <span tabIndex={0} className="inline-flex rounded-md">
                {newKey}
              </span>
            </Tooltip>
          )
        }
      />

      {!overview.enabled && (
        <p className="mt-4 rounded-lg bg-gray-50 px-3.5 py-2.5 text-[0.8125rem] text-gray-600">
          AI connectors are switched off, so keys don&apos;t work until an admin turns them on.
        </p>
      )}

      {loading ? (
        <TableSkeleton />
      ) : error ? (
        <p role="alert" className="mt-5 text-sm text-gray-600">
          {error}
        </p>
      ) : keys.length === 0 ? (
        <div className="mt-5">
          <EmptyBox>No keys yet. Create one for Claude Code, the Gemini CLI or a script.</EmptyBox>
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[44rem] table-fixed text-left">
            <colgroup>
              <col className="w-[28%]" />
              <col className="w-[16%]" />
              <col />
              <col className="w-[12%]" />
              <col className="w-[12%]" />
              <col className="w-12" />
            </colgroup>
            <thead className="border-b border-gray-200">
              <tr>
                <th scope="col" className={TH}>
                  Name
                </th>
                <th scope="col" className={TH}>
                  Access
                </th>
                <th scope="col" className={TH}>
                  Toolsets
                </th>
                <th scope="col" className={TH}>
                  Last used
                </th>
                <th scope="col" className={TH}>
                  Expires
                </th>
                <th scope="col" className={TH}>
                  <span className="sr-only">Revoke</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => (
                <tr
                  key={key.id}
                  onClick={() => setEditing(key)}
                  className="cursor-pointer border-b border-gray-100 last:border-0 hover:bg-gray-50/70"
                >
                  <td className={TD}>
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        setEditing(key);
                      }}
                      aria-label={`Edit ${key.name}`}
                      className="block max-w-full min-w-0 text-left"
                    >
                      <span className="block truncate text-sm text-gray-900">{key.name}</span>
                      <span className="block truncate font-mono text-[0.6875rem] text-gray-500">
                        {prefixText(key.key_prefix)}
                      </span>
                    </button>
                  </td>
                  <td className={TD}>
                    <AccessPills access={key.access} />
                  </td>
                  <td className={clsx(TD, 'text-[0.8125rem] break-words text-gray-600')}>
                    {toolsetTitles(key.toolsets, overview.toolsets)}
                  </td>
                  <td className={clsx(TD, 'text-[0.8125rem] text-gray-600')}>{relativeTime(key.last_used_at, now)}</td>
                  <td
                    className={clsx(
                      TD,
                      'text-[0.8125rem]',
                      expiresSoon(key.expires_at, now) ? 'font-semibold text-amber-700' : 'text-gray-600'
                    )}
                  >
                    {relativeTime(key.expires_at, now)}
                  </td>
                  <td className={clsx(TD, 'text-right')}>
                    <Tooltip label="Revoke" side="top">
                      <button
                        type="button"
                        aria-label={`Revoke ${key.name}`}
                        disabled={revoke.isPending && revoke.variables?.id === key.id}
                        onClick={(event) => {
                          event.stopPropagation();
                          revoke.mutate(key);
                        }}
                        className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden />
                      </button>
                    </Tooltip>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {member && (
        <NewKeyDialog
          open={creating}
          member={member}
          onClose={() => setCreating(false)}
          onCreated={(reply) => {
            setCreating(false);
            setCreated(reply);
            void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
          }}
        />
      )}
      {/* Closing drops the key: it is never shown again. */}
      <CopyKeyDialog created={created} onClose={() => setCreated(null)} />
      <EditKeyDialog connection={editing} catalogue={overview.toolsets} onClose={() => setEditing(null)} />
    </section>
  );
}

// ── Connected AI clients (3.10) ─────────────────────────────────────────────────────────────────

function ClientsCard({
  overview,
  clients,
  loading
}: {
  overview: IMcpOverview;
  clients: IMcpConnection[];
  loading: boolean;
}): ReactElement {
  const queryClient = useQueryClient();
  const now = useNow();
  const disconnect = useMutation({
    mutationFn: (connection: IMcpConnection) => stopConnection(connection.id),
    onSuccess: (reply, connection) => {
      toast.success(
        reply.message || `Disconnected ${connection.client?.name ?? connection.name}. It's signed out now.`
      );
      void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
    },
    onError: (failure) => toast.error(failure)
  });

  return (
    <section id="setting-mcp-clients" className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <CardHeader
        icon={<Bot className="h-5 w-5" aria-hidden />}
        title="Connected AI clients"
        text="Sessions you approved in Claude, ChatGPT or Gemini. Disconnecting one signs that client out straight away."
      />
      {loading ? (
        <TableSkeleton />
      ) : clients.length === 0 ? (
        <div className="mt-5">
          <EmptyBox>
            Nothing connected. Add this workspace&apos;s MCP URL in your AI client and sign in when it asks.
          </EmptyBox>
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[44rem] table-fixed text-left">
            <colgroup>
              <col className="w-[28%]" />
              <col className="w-[16%]" />
              <col />
              <col className="w-[12%]" />
              <col className="w-[8.5rem]" />
            </colgroup>
            <thead className="border-b border-gray-200">
              <tr>
                <th scope="col" className={TH}>
                  Client
                </th>
                <th scope="col" className={TH}>
                  Access
                </th>
                <th scope="col" className={TH}>
                  Toolsets
                </th>
                <th scope="col" className={TH}>
                  Last used
                </th>
                <th scope="col" className={TH}>
                  <span className="sr-only">Disconnect</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {clients.map((client) => (
                <tr key={client.id} className="border-b border-gray-100 last:border-0">
                  <td className={TD}>
                    <span className="flex min-w-0 items-center gap-2.5">
                      <Bot className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                      <span className="min-w-0">
                        <span className="block truncate text-sm text-gray-900">
                          {client.client?.name ?? client.name}
                        </span>
                        <span className="block text-xs text-gray-500">
                          Connected {relativeInline(client.created_at, now)}
                        </span>
                      </span>
                    </span>
                  </td>
                  <td className={TD}>
                    <AccessPills access={client.access} />
                  </td>
                  <td className={clsx(TD, 'text-[0.8125rem] break-words text-gray-600')}>
                    {toolsetTitles(client.toolsets, overview.toolsets)}
                  </td>
                  <td className={clsx(TD, 'text-[0.8125rem] text-gray-600')}>
                    {relativeTime(client.last_used_at, now)}
                  </td>
                  <td className={clsx(TD, 'text-right')}>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => disconnect.mutate(client)}
                      loading={disconnect.isPending && disconnect.variables?.id === client.id}
                    >
                      Disconnect
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function KeysSection({ overview }: { overview: IMcpOverview }): ReactElement {
  const connections = useQuery({ queryKey: MY_CONNECTIONS_QUERY, queryFn: listMyConnections });
  const rows = connections.data ?? [];
  const keys = rows.filter((row) => row.kind === 'personal_key');
  const clients = rows.filter((row) => row.kind === 'oauth');
  return (
    <div className="flex flex-col gap-4">
      <KeysCard
        overview={overview}
        keys={keys}
        loading={connections.isPending}
        error={connections.isError ? connections.error.message : null}
      />
      <ClientsCard overview={overview} clients={clients} loading={connections.isPending} />
    </div>
  );
}
