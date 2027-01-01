/**
 * Which sites may show our pages in a frame (plan 06, 4.4), for the Vite dev server.
 *
 * The browser enforces an embed's trusted sites through `Content-Security-Policy: frame-ancestors`, and
 * that header has to come with the page itself, not only with its API calls. The page is the single-page
 * app's index.html, so before Vite sends it this middleware asks the API which sites may frame it:
 *
 * - `/embed/dashboards/{token}`: `GET /api/v2/public/embeds/{token}/frame-policy`, which answers
 *   "frame-ancestors 'self' {the embed's sites}" (our own pages only for an unknown token);
 * - every other page: `frame-ancestors 'self'`, so no other site can frame the app.
 *
 * If the API can't be reached the embed gets our own pages only: a page that should show stays blank
 * rather than one that shouldn't show appearing. In production the web server in front of the built app
 * does the same job (Phase 14).
 */
import type { IncomingMessage } from 'node:http';
import type { Plugin } from 'vite';

const OWN_PAGES_ONLY = "frame-ancestors 'self'";
const EMBED_PAGE = /^\/embed\/dashboards\/([^/?#]+)\/?$/;

/** Only page loads get the header; scripts, styles, HMR and API calls don't need it. */
function isPageLoad(req: IncomingMessage): boolean {
  const path = (req.url ?? '/').split('?')[0];
  return (
    req.method === 'GET' &&
    (req.headers.accept ?? '').includes('text/html') &&
    !path.startsWith('/api/') &&
    !path.startsWith('/@')
  );
}

async function embedPolicy(apiTarget: string, token: string, req: IncomingMessage): Promise<string> {
  try {
    const reply = await fetch(`${apiTarget}/api/v2/public/embeds/${encodeURIComponent(token)}/frame-policy`, {
      // The API rate-limits this per visitor, so it sees the visitor's address, not Vite's.
      headers: { 'X-Forwarded-For': req.socket.remoteAddress ?? '' },
      signal: AbortSignal.timeout(3000)
    });
    if (!reply.ok) return OWN_PAGES_ONLY;
    const body = (await reply.json()) as { data?: { policy?: unknown } };
    const policy = body.data?.policy;
    return typeof policy === 'string' && policy.startsWith('frame-ancestors') ? policy : OWN_PAGES_ONLY;
  } catch {
    return OWN_PAGES_ONLY;
  }
}

export function framePolicy(apiTarget: string): Plugin {
  return {
    name: 'dataviz-frame-policy',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (!isPageLoad(req)) return next();
        const token = EMBED_PAGE.exec((req.url ?? '/').split('?')[0])?.[1];
        if (!token) {
          res.setHeader('Content-Security-Policy', OWN_PAGES_ONLY);
          return next();
        }
        void embedPolicy(apiTarget, token, req).then((policy) => {
          res.setHeader('Content-Security-Policy', policy);
          next();
        });
      });
    }
  };
}
