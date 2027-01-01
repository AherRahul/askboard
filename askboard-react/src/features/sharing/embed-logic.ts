/**
 * What the embed page needs to talk to the page around it (plan 06, 3.11 and 4.4), as plain functions:
 * the viewer token from `#viewer=`, when it runs out, and which trusted site the parent page is (messages
 * go only to that origin, never to "*", and are accepted only from it).
 *
 * The site rules mirror the server's (app/sharing/origins.py): lowercase, default ports dropped, and
 * `https://*.example.com` matching any subdomain but not example.com itself.
 */

export const RENEW_BEFORE_MS = 60_000;

/** The viewer token in the address's fragment, if any (`#viewer=eyJ...`). */
export function readViewerToken(hash: string): string | null {
  const fragment = hash.startsWith('#') ? hash.slice(1) : hash;
  const token = new URLSearchParams(fragment).get('viewer');
  return token && token.split('.').length === 3 ? token : null;
}

/** The fragment with the token swapped, so a reload uses the latest one. */
export function withViewerToken(hash: string, token: string): string {
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash);
  params.set('viewer', token);
  return `#${params.toString()}`;
}

/** The token's `exp` in milliseconds (read, not checked: the server checks every call). */
export function tokenExpiry(token: string): number | null {
  try {
    const part = token.split('.')[1] ?? '';
    const base = part.replace(/-/g, '+').replace(/_/g, '/');
    const json = atob(base + '='.repeat((4 - (base.length % 4)) % 4));
    const exp = (JSON.parse(json) as { exp?: unknown }).exp;
    return typeof exp === 'number' ? exp * 1000 : null;
  } catch {
    return null;
  }
}

/** An origin written the one way sites are stored ("https://www.example.com"), or null. */
export function normalizeOrigin(raw: string): string | null {
  const match = /^(https?):\/\/(\*\.)?([a-z0-9.-]+)(?::(\d{1,5}))?\/?$/.exec(raw.trim().toLowerCase());
  if (!match) return null;
  const [, scheme, wild = '', host, port] = match;
  const fallback = scheme === 'https' ? '443' : '80';
  return `${scheme}://${wild}${host}${port && port !== fallback ? `:${port}` : ''}`;
}

/** Whether a page's origin is the trusted site (wildcards cover subdomains only). */
export function matchesSite(origin: string, site: string): boolean {
  const seen = normalizeOrigin(origin);
  if (!seen || seen.includes('*')) return false;
  if (!site.includes('*.')) return seen === site;
  const [scheme, rest] = site.split('://');
  const [seenScheme, seenRest] = seen.split('://');
  if (scheme !== seenScheme) return false;
  const [wantHost, wantPort = ''] = rest.slice(1).split(':'); // ".example.com"
  const [seenHost, seenPort = ''] = seenRest.split(':');
  return seenPort === wantPort && seenHost.endsWith(wantHost) && seenHost.length > wantHost.length;
}

/**
 * The parent page's origin when it is a trusted site, else null. Chrome and Safari list the frame's
 * ancestors; Firefox doesn't, so the referrer (the parent page's address) stands in.
 */
export function trustedParent(ancestors: string[], referrer: string, sites: string[]): string | null {
  let parent: string | null = ancestors[0] ?? null;
  if (!parent && referrer) {
    try {
      parent = new URL(referrer).origin;
    } catch {
      parent = null;
    }
  }
  if (!parent) return null;
  return sites.some((site) => matchesSite(parent, site)) ? (normalizeOrigin(parent) ?? parent) : null;
}

/** Only a `{type: "dataviz:viewer", token}` message from a trusted site renews the token. */
export function renewedToken(origin: string, data: unknown, sites: string[]): string | null {
  if (!sites.some((site) => matchesSite(origin, site))) return null;
  if (!data || typeof data !== 'object') return null;
  const message = data as { type?: unknown; token?: unknown };
  if (message.type !== 'dataviz:viewer' || typeof message.token !== 'string') return null;
  return message.token.split('.').length === 3 ? message.token : null;
}
