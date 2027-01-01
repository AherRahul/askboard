/**
 * The workspace's look on every page (plan 07, 3.20 and 4.15): GET /workspace/appearance (any member) painted as
 * theme tokens on <html>. The sidebar's logo reads the same query (workspace-logo.tsx).
 *
 * The last look is kept per workspace in localStorage, so the shell paints right on the next page load before the
 * server answers. Leaving the app (sign-out, the sign-in page) takes the look off again.
 */
import { useQuery } from '@tanstack/react-query';
import { useLayoutEffect } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { useSession } from '../session/session';
import {
  appearanceCacheKey,
  appearanceOf,
  applyAppearance,
  clearAppearance,
  DEFAULT_APPEARANCE,
  readCachedAppearance
} from './appearance-logic';

export const APPEARANCE_KEY = ['workspace', 'appearance'];

export function useWorkspaceAppearance() {
  return useQuery({
    queryKey: APPEARANCE_KEY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/appearance')),
    staleTime: 5 * 60_000
  });
}

function readCache(slug: string) {
  try {
    return readCachedAppearance(window.localStorage.getItem(appearanceCacheKey(slug)));
  } catch {
    return null; // storage blocked
  }
}

function writeCache(slug: string, text: string): void {
  try {
    window.localStorage.setItem(appearanceCacheKey(slug), text);
  } catch {
    // storage blocked: the next load paints the default until the server answers
  }
}

/** Paint the workspace's look on <html> while the app is open (called once, by the app shell). */
export function useApplyAppearance(): void {
  const { me } = useSession();
  const slug = me.organization?.slug ?? '';
  const { data } = useWorkspaceAppearance();

  // Before paint, so a saved dark theme never flashes light (the cached look first, then the server's).
  useLayoutEffect(() => {
    const look = data ? appearanceOf(data) : (readCache(slug) ?? DEFAULT_APPEARANCE);
    applyAppearance(document.documentElement, look);
    if (data) writeCache(slug, JSON.stringify(look));
  }, [data, slug]);

  useLayoutEffect(() => () => clearAppearance(document.documentElement), []);
}
