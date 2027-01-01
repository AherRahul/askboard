/**
 * The web app's only way to the API (plan 00, 7.2 step 1).
 *
 * - Typed from the server's OpenAPI document (`npm run api:types` writes schema.d.ts).
 * - Same-origin requests to /api/v2, so the session cookies go along by themselves.
 * - Changing requests (POST, PUT, PATCH, DELETE) carry the X-CSRF-Token the last sign-in or refresh gave.
 * - Replies come wrapped as {success, data, meta?}; `unwrap` hands back `data` or throws an ApiError
 *   with the server's code, message, details and request id.
 * - When the 15-minute access cookie has run out, a request answers 401 not_authenticated: the client
 *   refreshes the session once (shared by every request waiting at that moment) and tries again.
 *   If the session itself is over, listeners hear about it and the app goes to sign-in.
 * - A 403 that says the workspace is locked or a plan limit is full is announced to plan listeners, so the
 *   shell can show the locked screen and refresh the plan card (plan 12, 3.4 and 3.5).
 */
import createClient from 'openapi-fetch';
import type { components, paths } from './schema';

export type Schemas = components['schemas'];
export type RefreshReply = Schemas['RefreshOut'];

const REFRESH_PATH = '/api/v2/auth/refresh';
const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

// ── Errors ──────────────────────────────────────────────────────────────────────────────────────

export const NETWORK_MESSAGE = "Can't reach the server. Check your connection and try again.";
export const UNKNOWN_MESSAGE = 'Something went wrong on our side. Try again in a moment.';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | null;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
    requestId: string | null = null
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }

  /** Field errors from a 400 validation_error, keyed by field name ("user.email", "password"...). */
  get fields(): Record<string, string> {
    const fields = this.details.fields;
    return fields && typeof fields === 'object' ? (fields as Record<string, string>) : {};
  }

  /** Seconds to wait, from a 429. */
  get retryAfter(): number | null {
    const value = this.details.retry_after;
    return typeof value === 'number' ? value : null;
  }
}

interface IErrorBody {
  error?: { code?: string; message?: string; details?: Record<string, unknown>; request_id?: string };
}

function errorFrom(status: number, body: unknown, requestIdHeader: string | null): ApiError {
  const error = (body as IErrorBody | null)?.error;
  const requestId = error?.request_id ?? requestIdHeader;
  if (error?.code && error.message) {
    return new ApiError(status, error.code, error.message, error.details ?? {}, requestId);
  }
  return new ApiError(status, 'internal_error', UNKNOWN_MESSAGE, {}, requestId);
}

function toApiError(response: Response, body: unknown): ApiError {
  return errorFrom(response.status, body, response.headers.get('x-request-id'));
}

async function readErrorCode(response: Response): Promise<{ code: string | null; body: unknown }> {
  try {
    const body: unknown = await response.json();
    return { code: (body as IErrorBody).error?.code ?? null, body };
  } catch {
    return { code: null, body: null };
  }
}

// ── Session events ──────────────────────────────────────────────────────────────────────────────

export type SessionEvent = { type: 'refreshed'; reply: RefreshReply } | { type: 'ended'; error: ApiError };

const listeners = new Set<(event: SessionEvent) => void>();

/** The session provider listens here: a refresh brings a new `me`; an end sends the person to sign-in. */
export function onSessionEvent(listener: (event: SessionEvent) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit(event: SessionEvent): void {
  listeners.forEach((listener) => listener(event));
}

// ── Plan signals ────────────────────────────────────────────────────────────────────────────────

/** The two 403 codes the plan screens react to, whichever request met them. */
export type PlanSignal = 'workspace_locked' | 'plan_limit_reached';

const PLAN_SIGNALS = new Set<string>(['workspace_locked', 'plan_limit_reached']);
const planListeners = new Set<(signal: PlanSignal) => void>();

export function onPlanSignal(listener: (signal: PlanSignal) => void): () => void {
  planListeners.add(listener);
  return () => planListeners.delete(listener);
}

/** Reads a copy of a 403 reply; the caller still gets the original to handle as usual. */
function announcePlanSignal(response: Response): void {
  void readErrorCode(response.clone()).then(({ code }) => {
    if (code && PLAN_SIGNALS.has(code)) planListeners.forEach((listener) => listener(code as PlanSignal));
  });
}

// ── CSRF token ──────────────────────────────────────────────────────────────────────────────────

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

function withCsrf(request: Request): Request {
  if (csrfToken && UNSAFE_METHODS.has(request.method)) request.headers.set('X-CSRF-Token', csrfToken);
  return request;
}

// ── Refresh, once at a time ─────────────────────────────────────────────────────────────────────

let refreshing: Promise<RefreshReply> | null = null;

/**
 * POST /auth/refresh: renew the session from the refresh cookie. Every page load starts here, and a
 * request whose access cookie ran out waits on the same call. Throws ApiError (401 = not signed in).
 */
export function refreshSession(): Promise<RefreshReply> {
  refreshing ??= (async () => {
    try {
      const response = await rawFetch(new Request(REFRESH_PATH, { method: 'POST' }));
      const body = (await response.json().catch(() => null)) as { data?: RefreshReply } | null;
      if (!response.ok || !body?.data) throw toApiError(response, body);
      setCsrfToken(body.data.csrf_token);
      emit({ type: 'refreshed', reply: body.data });
      return body.data;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

async function rawFetch(request: Request): Promise<Response> {
  try {
    return await fetch(request);
  } catch {
    throw new ApiError(0, 'network_error', NETWORK_MESSAGE);
  }
}

/** The fetch the typed client uses: CSRF header, then one refresh-and-retry on an expired access cookie. */
/**
 * A sign-in reply (login, magic link, handoff redeem) starts a session and carries its CSRF token: keep
 * it, so the next changing request (the handoff, sign out, a save) passes the server's check.
 */
async function keepCsrfFrom(response: Response): Promise<void> {
  try {
    const body = (await response.clone().json()) as { data?: { csrf_token?: unknown } } | null;
    const token = body?.data?.csrf_token;
    if (typeof token === 'string') setCsrfToken(token);
  } catch {
    // not JSON: nothing to keep
  }
}

async function sessionFetch(input: Request): Promise<Response> {
  const spare = input.clone();
  const response = await rawFetch(withCsrf(input));
  if (response.status === 403) announcePlanSignal(response);
  const isAuth = new URL(input.url).pathname.startsWith('/api/v2/auth/');
  if (isAuth && response.ok && input.method === 'POST') await keepCsrfFrom(response);
  if (response.status !== 401 || isAuth) return response;

  const { code, body } = await readErrorCode(response.clone());
  if (code === 'session_revoked') {
    emit({ type: 'ended', error: toApiError(response, body) });
    return response;
  }
  if (code !== 'not_authenticated') return response;

  try {
    await refreshSession();
  } catch (error) {
    emit({ type: 'ended', error: error instanceof ApiError ? error : toApiError(response, body) });
    return response;
  }
  return rawFetch(withCsrf(spare));
}

// ── The typed client ────────────────────────────────────────────────────────────────────────────

export const api = createClient<paths>({ baseUrl: '', fetch: sessionFetch });

interface IResult<D> {
  data?: D;
  error?: unknown;
  response: Response;
}

/** The reply's `data`, or an ApiError: `const me = await unwrap(api.GET('/api/v2/me'))`. */
export async function unwrap<T>(request: Promise<IResult<{ data: T }>>): Promise<T> {
  const result = await request;
  if (!result.response.ok || result.data === undefined) throw toApiError(result.response, result.error);
  return result.data.data;
}

/** The whole reply of a paged list, `{data, meta}`, or an ApiError. */
export async function unwrapPage<T, M>(request: Promise<IResult<{ data: T; meta: M }>>): Promise<{ data: T; meta: M }> {
  const result = await request;
  if (!result.response.ok || result.data === undefined) throw toApiError(result.response, result.error);
  return result.data;
}

// ── Raw requests ────────────────────────────────────────────────────────────────────────────────

/**
 * A request whose reply isn't the JSON envelope, or is read as it arrives (Ask AI's answer stream): the same
 * CSRF header and one refresh-and-retry as the typed client, but the Response comes back as it is.
 */
export function sessionRequest(path: string, init: RequestInit = {}): Promise<Response> {
  return sessionFetch(new Request(path, { credentials: 'same-origin', ...init }));
}

/** The ApiError of a reply that isn't ok (its JSON error envelope, or the generic message). */
export async function errorOf(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  return toApiError(response, body);
}

/** JSON in, the envelope's `data` out, for endpoints the generated types don't describe (yet). */
export async function requestJson<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method };
  if (body !== undefined) {
    init.headers = { 'Content-Type': 'application/json' };
    init.body = JSON.stringify(body);
  }
  const response = await sessionRequest(path, init);
  if (!response.ok) throw await errorOf(response);
  const reply = (await response.json().catch(() => null)) as { data?: T } | null;
  if (!reply || reply.data === undefined) throw toApiError(response, reply);
  return reply.data;
}

/** The whole `{data, meta}` of a paged list read with requestJson's rules. */
export async function requestPage<T, M>(path: string): Promise<{ data: T; meta: M }> {
  const response = await sessionRequest(path);
  if (!response.ok) throw await errorOf(response);
  const reply = (await response.json().catch(() => null)) as { data?: T; meta?: M } | null;
  if (!reply || reply.data === undefined) throw toApiError(response, reply);
  return { data: reply.data, meta: reply.meta as M };
}

// ── Requests that outlive the page ──────────────────────────────────────────────────────────────

/**
 * POST without waiting for the reply, in a way that survives the page closing (the SQL editor stops its
 * running queries on `pagehide`). navigator.sendBeacon would too, but it can't carry the CSRF header.
 */
export function sendKeepalive(path: string): void {
  const headers: Record<string, string> = csrfToken ? { 'X-CSRF-Token': csrfToken } : {};
  void fetch(path, { method: 'POST', keepalive: true, credentials: 'same-origin', headers }).catch(() => undefined);
}

// ── Uploads with progress ───────────────────────────────────────────────────────────────────────

export interface IUploadOptions {
  /** 0 to 1, as the browser sends the body. */
  onProgress?: (fraction: number) => void;
}

interface IXhrReply {
  status: number;
  body: unknown;
  requestId: string | null;
}

function sendXhr(path: string, form: FormData, onProgress?: (fraction: number) => void): Promise<IXhrReply> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', path);
    if (csrfToken) xhr.setRequestHeader('X-CSRF-Token', csrfToken);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // not JSON: the error below says so
      }
      resolve({ status: xhr.status, body, requestId: xhr.getResponseHeader('x-request-id') });
    };
    xhr.onerror = () => reject(new ApiError(0, 'network_error', NETWORK_MESSAGE));
    xhr.send(form);
  });
}

/**
 * POST a multipart form (a file upload) and hand back the reply's `data`. fetch can't report upload
 * progress, so this one request type goes through XMLHttpRequest, with the same CSRF header and the
 * same one refresh-and-retry on an expired access cookie as the typed client.
 */
export async function postForm<T>(path: string, form: FormData, options: IUploadOptions = {}): Promise<T> {
  let reply = await sendXhr(path, form, options.onProgress);
  const code = (reply.body as IErrorBody | null)?.error?.code;
  if (reply.status === 401 && code === 'not_authenticated') {
    try {
      await refreshSession();
    } catch (error) {
      const ended = error instanceof ApiError ? error : errorFrom(reply.status, reply.body, reply.requestId);
      emit({ type: 'ended', error: ended });
      throw ended;
    }
    reply = await sendXhr(path, form, options.onProgress);
  }
  const data = (reply.body as { data?: T } | null)?.data;
  if (reply.status < 200 || reply.status >= 300 || data === undefined)
    throw errorFrom(reply.status, reply.body, reply.requestId);
  return data;
}
