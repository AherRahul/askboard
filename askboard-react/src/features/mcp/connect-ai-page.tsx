/**
 * Connect an AI app (OAuth consent), /app/connect-ai?request={id} (plan 09, 3.18; 4.7 step 4). The AI client's
 * sign-in sends the browser here; the session gate has already sent a signed-out person to sign in and back.
 *
 * No app sidebar: a centred card on the app background, under the workspace's logo or name.
 *
 *   consent   "Connect {client} to {workspace}", what it will do, the Access cards and Toolsets grid starting at the
 *             workspace defaults, "Confirm it's you", "Signed in for up to {n} days", Cancel and Allow access
 *   allowed   "Connected. You can go back to {client}." while the browser goes back to the client
 *   cancelled "Nothing was connected. You can close this tab." (the client hears access_denied)
 *   refused   a warning card with one line (connectors off, no right, host not allowed, CLI sign-in off, already in
 *             use, expired request) and "Open Askboard"
 */
import { useMutation, useQuery } from '@tanstack/react-query';
import { CheckCircle2, TriangleAlert } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FormAlert } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import WorkspaceLogo from '../appearance/workspace-logo';
import { useSession } from '../session/session';
import ConfirmCodeBox from './confirm-code-box';
import { allowConnect, connectQuery, denyConnect, getConnectRequest } from './mcp-api';
import {
  choiceSummary,
  CODE_ERRORS,
  connectStart,
  EXPIRED_REQUEST,
  inOrder,
  isFullCode,
  LEVEL_ORDER,
  pickCards,
  signedInFor,
  toggled
} from './mcp-logic';
import { CardGrid } from './mcp-ui';
import type { IMcpConnectRequest } from './mcp-types';

/** Errors after Allow access that end the consent and show a refusal card instead. */
const REFUSALS = new Set(['already_in_use', 'connectors_off', 'request_expired', 'feature_disabled', 'forbidden']);

/** How long "Connected." shows before the browser goes back to the client. */
const BACK_AFTER_MS = 900;

function Shell({ children }: { children: ReactNode }): ReactElement {
  const { me } = useSession();
  const workspace = me.organization?.name ?? 'Askboard';
  return (
    <div className="min-h-dvh bg-gray-50 px-4 py-10">
      <div className="mx-auto w-full max-w-[38.75rem]">
        <div className="mb-6 flex justify-center">
          <WorkspaceLogo
            className="h-10 max-w-[12rem]"
            fallback={<p className="font-display text-lg font-extrabold text-gray-900">{workspace}</p>}
          />
        </div>
        {children}
      </div>
    </div>
  );
}

function Card({ children }: { children: ReactNode }): ReactElement {
  return <section className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">{children}</section>;
}

/** A line and a way back into the app: refusals, and "Nothing was connected". */
function Notice({
  tone,
  children,
  settingsLink = false
}: {
  tone: 'warning' | 'done';
  children: ReactNode;
  settingsLink?: boolean;
}): ReactElement {
  return (
    <Card>
      <div className="flex items-start gap-3">
        {tone === 'warning' ? (
          <TriangleAlert className="mt-0.5 h-5 w-5 flex-none text-amber-600" aria-hidden />
        ) : (
          <CheckCircle2 className="mt-0.5 h-5 w-5 flex-none text-green-600" aria-hidden />
        )}
        <p role={tone === 'warning' ? 'alert' : 'status'} className="min-w-0 text-[0.9375rem] text-gray-800">
          {children}
        </p>
      </div>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        {settingsLink && (
          <Link
            to="/app/settings/mcp?section=keys"
            className="inline-flex h-10 items-center rounded-md border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-900 hover:bg-gray-50"
          >
            Open AI connectors settings
          </Link>
        )}
        <Link
          to="/app"
          className="inline-flex h-10 items-center rounded-md bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
        >
          Open Askboard
        </Link>
      </div>
    </Card>
  );
}

type Outcome =
  | { kind: 'consent' }
  | { kind: 'allowed' }
  | { kind: 'cancelled' }
  | { kind: 'refused'; code: string; message: string };

function Consent({ requestId, request }: { requestId: string; request: IMcpConnectRequest }): ReactElement {
  const { me } = useSession();
  const start = connectStart(request);
  const order = request.toolsets.map((toolset) => toolset.key);
  const client = request.client.name;

  const [access, setAccess] = useState<string[]>(start.access);
  const [toolsets, setToolsets] = useState<string[]>(start.toolsets);
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome>(
    request.refusal ? { kind: 'refused', ...request.refusal } : { kind: 'consent' }
  );
  const [redirect, setRedirect] = useState<string | null>(null);

  // Go back to the client a moment after saying so.
  useEffect(() => {
    if (!redirect) return;
    const timer = window.setTimeout(() => window.location.assign(redirect), BACK_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [redirect]);

  const allow = useMutation({
    mutationFn: () =>
      allowConnect(requestId, { access: inOrder(access, LEVEL_ORDER), toolsets: inOrder(toolsets, order), code }),
    onSuccess: (reply) => {
      setOutcome({ kind: 'allowed' });
      setRedirect(reply.redirect_to);
    },
    onError: (error) => {
      if (error instanceof ApiError && CODE_ERRORS.has(error.code)) setCodeError(error.message);
      else if (error instanceof ApiError && REFUSALS.has(error.code)) {
        setOutcome({ kind: 'refused', code: error.code, message: error.message });
      } else setFormError(error instanceof Error ? error.message : String(error));
    }
  });
  const deny = useMutation({
    mutationFn: () => denyConnect(requestId),
    onSuccess: (reply) => {
      setOutcome({ kind: 'cancelled' });
      setRedirect(reply.redirect_to);
    },
    // An expired request has nowhere to go back to; nothing was connected either way.
    onError: () => setOutcome({ kind: 'cancelled' })
  });

  if (outcome.kind === 'refused') {
    return (
      <Notice tone="warning" settingsLink={outcome.code === 'already_in_use'}>
        {outcome.message}
      </Notice>
    );
  }
  if (outcome.kind === 'cancelled') return <Notice tone="done">Nothing was connected. You can close this tab.</Notice>;
  if (outcome.kind === 'allowed') {
    return (
      <Card>
        <div role="status" className="flex items-center gap-3">
          <CheckCircle2 className="h-6 w-6 flex-none text-green-600" aria-hidden />
          <p className="text-[0.9375rem] font-semibold text-gray-900">Connected. You can go back to {client}.</p>
        </div>
      </Card>
    );
  }

  const busy = allow.isPending || deny.isPending;
  return (
    <Card>
      <h1 className="text-xl font-bold text-gray-900">
        Connect {client} to {request.workspace.name}
      </h1>
      <p className="mt-2 text-sm text-gray-600">
        {client} will work in this workspace as you ({me.user.email}), with your permissions and data rules. Risky
        actions will still ask you first.
      </p>

      <div className="mt-5">
        <FormAlert>{formError}</FormAlert>
      </div>
      <CardGrid
        label="Access"
        layout="row"
        cards={pickCards(request.levels, access, 'read')}
        onChange={(key, on) => setAccess((current) => toggled(current, key, on, LEVEL_ORDER))}
      />
      <div className="mt-5">
        <CardGrid
          label="Toolsets"
          layout="two"
          cards={pickCards(request.toolsets, toolsets, 'core')}
          onChange={(key, on) => setToolsets((current) => toggled(current, key, on, order))}
        />
      </div>

      <div className="mt-5">
        <ConfirmCodeBox
          method={request.code_method}
          emailMasked={request.email_masked}
          purpose={{ purpose: 'connect_ai', request: requestId }}
          code={code}
          onCode={(next) => {
            setCode(next);
            setCodeError(null);
          }}
          error={codeError}
          disabled={busy}
        />
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 pt-4">
        <p className="text-[0.8125rem] text-gray-600" aria-live="polite">
          {choiceSummary(access, toolsets, signedInFor(request.stay_signed_in_days))}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => deny.mutate()} loading={deny.isPending} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => allow.mutate()} loading={allow.isPending} disabled={busy || !isFullCode(code)}>
            Allow access
          </Button>
        </div>
      </div>
    </Card>
  );
}

export default function ConnectAiPage(): ReactElement {
  const [params] = useSearchParams();
  const requestId = params.get('request') ?? '';
  const request = useQuery({
    queryKey: connectQuery(requestId),
    queryFn: () => getConnectRequest(requestId),
    enabled: Boolean(requestId),
    retry: false,
    // The consent is one decision: don't re-read it while the person types the code.
    refetchOnWindowFocus: false,
    staleTime: Infinity
  });

  let body: ReactElement;
  if (!requestId) body = <Notice tone="warning">{EXPIRED_REQUEST}</Notice>;
  else if (request.isPending) {
    body = (
      <Card>
        <div className="grid place-items-center py-10">
          <Spinner className="h-6 w-6 text-blue-600" />
        </div>
      </Card>
    );
  } else if (request.isError) {
    const error = request.error;
    // request_expired carries the client's name; any other 404 (an unknown id) says the same without it.
    const message =
      error instanceof ApiError && error.status === 404 && error.code !== 'request_expired'
        ? EXPIRED_REQUEST
        : error.message;
    body = <Notice tone="warning">{message}</Notice>;
  } else body = <Consent requestId={requestId} request={request.data} />;

  return <Shell>{body}</Shell>;
}
