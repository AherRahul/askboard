/**
 * The routes, one tree per kind of host (plan 00, 3.0 and 7.2 step 3):
 *
 *   site       localhost         the public website (plan 12); sign-in and sign-up live on the root host
 *   root       app.localhost     /signup, /signup/verify, /login, /find-workspace, password reset, magic link
 *   workspace  <slug>.localhost  /login, /forgot-password, /continue, and the app under /app
 *
 * A data router (createBrowserRouter), so Settings can guard leaving with useBlocker. The site's tree is here; the
 * root and workspace trees load as their own chunk (app-routes.tsx), so the website never downloads the app.
 */
import { createBrowserRouter, Outlet, RouteObject } from 'react-router-dom';
import { PUBLIC_ROUTES } from './public-routes';
import { GoToRoot } from './route-parts';
import { currentHost, HostKind } from './shared/hosts';
import { SITE_PAGE_ROUTES } from './site/site-routes';

// The public website (plan 12, Part B): its pages are lazy chunks under one SiteLayout (src/site/site-routes.tsx),
// unknown paths show the site's Not found page. The public dashboard pages and the sign-in redirects stay here.
const SITE_ROUTES: RouteObject[] = [
  ...PUBLIC_ROUTES,
  ...['/login', '/signup', '/find-workspace', '/forgot-password'].map((path) => ({
    path,
    element: <GoToRoot path={path} />
  })),
  ...SITE_PAGE_ROUTES
];

/** The tree for this kind of host: the site's at once, a sign-in host's after its chunk loads. */
async function routesFor(kind: HostKind): Promise<RouteObject[]> {
  if (kind === 'site') return SITE_ROUTES;
  const { APP_ROUTES } = await import('./app-routes');
  return APP_ROUTES[kind];
}

/** Every tree sits under one bare layout route, so a future error page can wrap them all. */
export async function createAppRouter(kind: HostKind = currentHost().kind) {
  return createBrowserRouter([{ element: <Outlet />, children: await routesFor(kind) }]);
}
