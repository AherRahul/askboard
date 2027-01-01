/**
 * The public link and embed pages' behaviour beyond drawing the dashboard (plan 06, 3.11, 4.4 and 4.5):
 *
 * - useViewerToken: the embed's viewer token from `#viewer=`, renewed through postMessage. A minute before
 *   it runs out the page posts `{type: "dataviz:viewer-expiring"}` to the trusted parent; a
 *   `{type: "dataviz:viewer", token}` answer from a trusted site is checked with the server and used from
 *   then on, without a reload. No answer by the time it runs out: the "session ran out" state.
 * - useResizeMessages: the embed posts its content height (`{type: "dataviz:resize", height}`), so the
 *   host page can size the iframe.
 * - useOpenPing: one open, after the page has been visible for 3 seconds, and each tab shown for 3 seconds
 *   (plan 13 4.13), with a visitor id kept in local storage for the link (the server counts each visitor once
 *   per 30 minutes).
 */
import { MutableRefObject, useEffect, useRef, useState } from 'react';
import { checkPublicViewer, countPublicOpen } from '../dashboards/dashboards-api';
import { usePageOpens } from '../usage/usage-api';
import {
  readViewerToken,
  RENEW_BEFORE_MS,
  renewedToken,
  tokenExpiry,
  trustedParent,
  withViewerToken
} from './embed-logic';

function framed(): boolean {
  try {
    return window.parent !== window;
  } catch {
    return true;
  }
}

/** The trusted parent's origin, for messages (null when not framed or the parent isn't trusted). */
export function useParentOrigin(sites: string[] | null): string | null {
  const key = (sites ?? []).join(' ');
  const [origin, setOrigin] = useState<string | null>(null);
  useEffect(() => {
    const ancestors = Array.from(window.location.ancestorOrigins ?? []);
    setOrigin(sites && framed() ? trustedParent(ancestors, document.referrer, sites) : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the list is compared by its text
  }, [key]);
  return origin;
}

export interface IViewerToken {
  /** The token every call sends now (a ref, so fetchers keep their identity across renewals). */
  ref: MutableRefObject<string | null>;
  /** The first token (the page's definition is loaded with it). */
  initial: string | null;
  /** It ran out with no renewal. */
  expired: boolean;
}

/** The token in the address when the page opened (read before the first call). */
export function useInitialViewerToken(enabled: boolean): string | null {
  const [token] = useState(() => (enabled ? readViewerToken(window.location.hash) : null));
  return token;
}

export function useViewerToken(
  pageToken: string,
  initial: string | null,
  sites: string[] | null,
  parent: string | null
): IViewerToken {
  const [current, setCurrent] = useState(initial);
  const [expired, setExpired] = useState(false);
  // Renewals write the ref and the state together, so calls already use the new token.
  const ref = useRef(initial);

  // Ask for a new token a minute before this one runs out; give up when it has.
  useEffect(() => {
    if (!current) return;
    const exp = tokenExpiry(current);
    if (exp === null) return;
    const now = Date.now();
    const ask = window.setTimeout(
      () => {
        if (parent) window.parent.postMessage({ type: 'dataviz:viewer-expiring' }, parent);
      },
      Math.max(exp - RENEW_BEFORE_MS - now, 0)
    );
    const end = window.setTimeout(() => setExpired(true), Math.max(exp - now, 0));
    return () => {
      window.clearTimeout(ask);
      window.clearTimeout(end);
    };
  }, [current, parent]);

  // Accept a renewal only from a trusted site, and only once the server takes it.
  useEffect(() => {
    if (!sites || sites.length === 0) return;
    const onMessage = (event: MessageEvent): void => {
      if (event.source !== window.parent) return;
      const next = renewedToken(event.origin, event.data, sites);
      if (!next || next === ref.current) return;
      checkPublicViewer(pageToken, next)
        .then(() => {
          ref.current = next;
          setCurrent(next);
          setExpired(false);
          window.history.replaceState(window.history.state, '', withViewerToken(window.location.hash, next));
        })
        .catch(() => undefined); // a refused token changes nothing; the old one runs out as planned
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [sites, pageToken]);

  return { ref, initial, expired };
}

/** Posts the content's height to the trusted parent whenever it changes. */
export function useResizeMessages(element: HTMLElement | null, parent: string | null): void {
  useEffect(() => {
    if (!element || !parent) return;
    let last = 0;
    const post = (): void => {
      const height = Math.ceil(element.scrollHeight);
      if (height === last) return;
      last = height;
      window.parent.postMessage({ type: 'dataviz:resize', height }, parent);
    };
    post();
    const observer = new ResizeObserver(post);
    observer.observe(element);
    return () => observer.disconnect();
  }, [element, parent]);
}

function visitorId(token: string): string {
  const key = `dv:visitor:${token}`;
  const fresh = (): string =>
    typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  try {
    const stored = window.localStorage.getItem(key);
    if (stored) return stored;
    const made = fresh();
    window.localStorage.setItem(key, made);
    return made;
  } catch {
    return fresh(); // storage blocked (a third-party frame): counted per page load instead
  }
}

/**
 * Counts an open once a page has been visible for 3 seconds, and each tab shown for 3 seconds after that
 * (plan 13 4.13: `page` is `""` for the first tab, a tab key, or null for the cover page). The server counts
 * the link's open once per visitor per 30 minutes and keeps the per-day numbers without the visitor's identity.
 */
export function useOpenPing(token: string, enabled: boolean, page: string | null | undefined): void {
  usePageOpens(page, enabled, (shown) => countPublicOpen(token, visitorId(token), shown));
}
