/**
 * OAuth clients (plan 09, 3.16): client ID and secret pairs an admin makes for AI products that need one (Gemini
 * Enterprise). Each row: the name above its client ID (with copy), the redirect URI count, when it was made and
 * last used, "Rotate secret" and Delete.
 *
 *   New OAuth client     Name, Redirect URIs (one per line; https, or http://localhost / http://127.0.0.1), how the
 *                        client sends its secret; Create client
 *   Copy the client ID   the client ID and the secret, shown once (the secret masked on screen, copied for real)
 *   Rotate secret        "Make a new secret? The old one stops working at once." then the same dialog
 *   Delete               "Delete "{name}"? Connections made through it stop working."
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Plus, Trash2 } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, FormAlert } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import {
  createOAuthClient,
  deleteOAuthClient,
  listOAuthClients,
  MCP_QUERY,
  OAUTH_CLIENTS_QUERY,
  rotateOAuthClient
} from './mcp-api';
import {
  maskSecret,
  parseRedirectUris,
  redirectCount,
  redirectProblem,
  relativeInline,
  SECRET_METHOD_OPTIONS
} from './mcp-logic';
import { CopyButton, CopyField, EmptyBox, HeaderIcon } from './mcp-ui';
import type { IMcpOAuthClient, SecretMethod } from './mcp-types';

const NO_NAME = 'Give the client a name.';

/** The client ID and the secret to copy: after Create client or Rotate secret. */
interface IShownSecret {
  clientId: string;
  secret: string;
}

// ── New OAuth client ────────────────────────────────────────────────────────────────────────────

function NewClientForm({ onCreated }: { onCreated: (shown: IShownSecret) => void }): ReactElement {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [uris, setUris] = useState('');
  const [method, setMethod] = useState<SecretMethod>('client_secret_basic');
  const [tried, setTried] = useState(false);
  const [fields, setFields] = useState<Record<string, string>>({});

  const create = useMutation({
    mutationFn: () =>
      createOAuthClient({
        name: name.trim(),
        redirect_uris: parseRedirectUris(uris),
        token_endpoint_auth_method: method
      }),
    onSuccess: (client) => {
      void queryClient.invalidateQueries({ queryKey: OAUTH_CLIENTS_QUERY });
      onCreated({ clientId: client.client_id, secret: client.client_secret });
    },
    onError: (error) => {
      if (error instanceof ApiError) setFields(error.fields);
    }
  });

  const nameError = fields.name ?? (tried && !name.trim() ? NO_NAME : undefined);
  const urisError =
    fields.redirect_uris ?? (tried ? (redirectProblem(parseRedirectUris(uris)) ?? undefined) : undefined);
  const otherError =
    create.error && !(create.error instanceof ApiError && Object.keys(create.error.fields).length > 0)
      ? create.error.message
      : null;

  const submit = (): void => {
    setTried(true);
    setFields({});
    if (!name.trim() || redirectProblem(parseRedirectUris(uris))) return;
    create.mutate();
  };

  return (
    <form
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-5 pb-2">
        <FormAlert>{otherError}</FormAlert>
        <div>
          <FieldLabel htmlFor="mcp-client-name">Name</FieldLabel>
          <input
            id="mcp-client-name"
            autoFocus
            value={name}
            maxLength={120}
            aria-invalid={Boolean(nameError) || undefined}
            onChange={(event) => setName(event.target.value)}
            className="h-11 w-full text-[0.9375rem]"
          />
          <FieldError>{nameError}</FieldError>
        </div>
        <div className="mt-4">
          <FieldLabel htmlFor="mcp-client-uris">Redirect URIs (one per line)</FieldLabel>
          <textarea
            id="mcp-client-uris"
            rows={4}
            value={uris}
            aria-invalid={Boolean(urisError) || undefined}
            onChange={(event) => setUris(event.target.value)}
            className="w-full font-mono text-[0.8125rem]"
          />
          <FieldError>{urisError}</FieldError>
        </div>
        <div className="mt-4">
          <FieldLabel htmlFor="mcp-client-method">Where the client puts its secret</FieldLabel>
          <Select
            id="mcp-client-method"
            value={method}
            options={SECRET_METHOD_OPTIONS}
            onChange={(value) => setMethod(value as SecretMethod)}
          />
        </div>
      </div>
      <div className="flex flex-none justify-end gap-2 px-6 pt-4 pb-6">
        <DialogClose asChild>
          <Button variant="outline">Cancel</Button>
        </DialogClose>
        <Button type="submit" loading={create.isPending}>
          Create client
        </Button>
      </div>
    </form>
  );
}

// ── Secret shown once ───────────────────────────────────────────────────────────────────────────

function SecretDialog({ shown, onClose }: { shown: IShownSecret | null; onClose: () => void }): ReactElement {
  return (
    <Dialog open={shown !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent title="Your client ID and secret" width="max-w-[37.5rem]">
        {shown && (
          <div className="min-h-0 overflow-y-auto px-6 pt-4 pb-6">
            <FieldLabel htmlFor="mcp-shown-client-id">Client ID</FieldLabel>
            <CopyField id="mcp-shown-client-id" value={shown.clientId} copyLabel="Copy the client ID" />
            <div className="mt-4">
              <FieldLabel htmlFor="mcp-shown-secret">Client secret</FieldLabel>
              <CopyField
                id="mcp-shown-secret"
                value={shown.secret}
                shown={maskSecret(shown.secret)}
                copyLabel="Copy the client secret"
              />
            </div>
            <p className="mt-3 text-[0.8125rem] text-gray-500">
              The secret is shown once. Rotate it if you need a new one.
            </p>
            <div className="mt-5 flex justify-end">
              <Button onClick={onClose}>Done</Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ── Confirms ────────────────────────────────────────────────────────────────────────────────────

function ConfirmDialog({
  open,
  title,
  confirm,
  danger = false,
  busy,
  onConfirm,
  onClose
}: {
  open: boolean;
  title: string;
  confirm: string;
  danger?: boolean;
  busy: boolean;
  onConfirm: () => void;
  onClose: () => void;
}): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent title={title} width="max-w-[28rem]">
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm} loading={busy}>
            {confirm}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── The card ────────────────────────────────────────────────────────────────────────────────────

export default function OAuthClientsCard(): ReactElement {
  const queryClient = useQueryClient();
  const clients = useQuery({ queryKey: OAUTH_CLIENTS_QUERY, queryFn: listOAuthClients, retry: false });
  const [creating, setCreating] = useState(false);
  const [shown, setShown] = useState<IShownSecret | null>(null);
  const [rotating, setRotating] = useState<IMcpOAuthClient | null>(null);
  const [deleting, setDeleting] = useState<IMcpOAuthClient | null>(null);
  const now = Date.now();

  const rotate = useMutation({
    mutationFn: (client: IMcpOAuthClient) => rotateOAuthClient(client.id),
    onSuccess: (reply, client) => {
      setRotating(null);
      setShown({ clientId: client.client_id, secret: reply.client_secret });
    },
    onError: (failure) => toast.error(failure)
  });
  const remove = useMutation({
    mutationFn: (client: IMcpOAuthClient) => deleteOAuthClient(client.id),
    onSuccess: (_reply, client) => {
      setDeleting(null);
      toast.success(`Deleted "${client.name}".`);
      // Its connections ended too: Who uses AI connectors follows.
      void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
    },
    onError: (failure) => toast.error(failure)
  });

  const rows = clients.data ?? [];
  return (
    <section id="setting-mcp-oauth-clients" className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex flex-wrap items-start gap-3">
        <HeaderIcon>
          <KeyRound className="h-5 w-5" aria-hidden />
        </HeaderIcon>
        <div className="min-w-0 flex-1 basis-[15rem]">
          <h2 className="text-base font-bold text-gray-900">OAuth clients</h2>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">
            Client ID and secret pairs for AI products that need one (Gemini Enterprise). Each connects only to this
            workspace.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => setCreating(true)}>
          <Plus className="h-4 w-4" aria-hidden />
          New client
        </Button>
      </header>

      <div className="mt-5">
        {clients.isPending ? (
          <Skeleton className="h-14 w-full" />
        ) : clients.isError ? (
          <p role="alert" className="text-sm text-gray-600">
            {clients.error.message}
          </p>
        ) : rows.length === 0 ? (
          <EmptyBox>
            No OAuth clients. Claude, ChatGPT and the CLIs don&apos;t need one - they register themselves.
          </EmptyBox>
        ) : (
          <ul className="divide-y divide-gray-100">
            {rows.map((client) => (
              <li key={client.id} className="flex min-w-0 flex-wrap items-center gap-x-6 gap-y-2 py-3">
                <div className="min-w-0 flex-1 basis-56">
                  <p className="truncate text-sm text-gray-900">{client.name}</p>
                  <p className="flex min-w-0 items-center gap-1">
                    <span className="truncate font-mono text-[0.6875rem] text-gray-500">{client.client_id}</span>
                    <CopyButton text={client.client_id} label={`Copy the client ID of ${client.name}`} framed={false} />
                  </p>
                </div>
                <span className="text-[0.8125rem] text-gray-600">{redirectCount(client.redirect_uris.length)}</span>
                <span className="text-[0.8125rem] text-gray-600">Created {relativeInline(client.created_at, now)}</span>
                <span className="text-[0.8125rem] text-gray-600">
                  Last used {relativeInline(client.last_used_at, now)}
                </span>
                <span className="flex flex-none items-center gap-1.5">
                  <Button size="sm" variant="outline" onClick={() => setRotating(client)}>
                    Rotate secret
                  </Button>
                  <Tooltip label="Delete" side="top">
                    <button
                      type="button"
                      aria-label={`Delete ${client.name}`}
                      onClick={() => setDeleting(client)}
                      className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden />
                    </button>
                  </Tooltip>
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent
          title="New OAuth client"
          description="For AI products that need a client ID and secret, such as Gemini Enterprise. It can only connect to this workspace."
          width="max-w-[37.5rem]"
        >
          <NewClientForm
            onCreated={(next) => {
              setCreating(false);
              setShown(next);
            }}
          />
        </DialogContent>
      </Dialog>
      <SecretDialog shown={shown} onClose={() => setShown(null)} />
      <ConfirmDialog
        open={rotating !== null}
        title="Make a new secret? The old one stops working at once."
        confirm="Make new secret"
        busy={rotate.isPending}
        onConfirm={() => rotating && rotate.mutate(rotating)}
        onClose={() => setRotating(null)}
      />
      <ConfirmDialog
        open={deleting !== null}
        title={deleting ? `Delete "${deleting.name}"? Connections made through it stop working.` : ''}
        confirm="Delete"
        danger
        busy={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting)}
        onClose={() => setDeleting(null)}
      />
    </section>
  );
}
