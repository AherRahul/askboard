/**
 * Which kind of host this page is on (plan 00, 3.0), and the addresses of the others.
 *
 *   site       localhost              the marketing website (landing page)
 *   root       app.localhost          /signup, /login, /find-workspace
 *   workspace  <slug>.localhost       /login, /forgot-password, /continue, /app/...
 *
 * Session cookies are host-only, so a session made on the root host does not exist on a workspace
 * host; the one-time handoff (/continue) carries it across.
 */
import { ROOT_HOST, SITE_HOST, WORKSPACE_HOST_SUFFIX } from './brand';

export type HostKind = 'site' | 'root' | 'workspace';

export interface IHostInfo {
  kind: HostKind;
  /** The workspace slug on a workspace host, otherwise null. */
  slug: string | null;
}

const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

// ── Reading a host name ─────────────────────────────────────────────────────────────────────────

export function parseHost(hostname: string): IHostInfo {
  const host = hostname.toLowerCase();
  if (host === ROOT_HOST) return { kind: 'root', slug: null };

  const suffix = `.${WORKSPACE_HOST_SUFFIX}`;
  if (host.endsWith(suffix)) {
    const label = host.slice(0, -suffix.length);
    // One label only: a.b.localhost is not a workspace.
    if (SLUG_RE.test(label)) return { kind: 'workspace', slug: label };
  }
  return { kind: 'site', slug: null };
}

/** The host of the page we are on. */
export function currentHost(): IHostInfo {
  return parseHost(window.location.hostname);
}

// ── Building addresses ──────────────────────────────────────────────────────────────────────────

/** ":5173" in development (the port of the page we are on); empty on the standard ports. */
function portSuffix(): string {
  const port = window.location.port;
  return port ? `:${port}` : '';
}

function origin(host: string): string {
  return `${window.location.protocol}//${host}${portSuffix()}`;
}

/** The address people type, without the scheme: "acme-marketing-2.localhost:5173". */
export function workspaceAddress(slug: string): string {
  return `${slug}.${WORKSPACE_HOST_SUFFIX}${portSuffix()}`;
}

/** The address of a workspace page: workspaceUrl('acme', '/login'). */
export function workspaceUrl(slug: string, path = ''): string {
  return `${origin(`${slug}.${WORKSPACE_HOST_SUFFIX}`)}${path}`;
}

/** The address of a root-host page: rootUrl('/signup'). */
export function rootUrl(path = ''): string {
  return `${origin(ROOT_HOST)}${path}`;
}

/** The address of a website page. */
export function siteUrl(path = ''): string {
  return `${origin(SITE_HOST)}${path}`;
}

/** Only same-host paths inside the app may be a "next" target: /app, /app/..., never //host. */
export function isAppPath(path: string | null | undefined): path is string {
  if (!path) return false;
  const inApp = path === '/app' || ['/app/', '/app?', '/app#'].some((start) => path.startsWith(start));
  return inApp && !path.includes('//') && !path.includes('\\');
}
