/**
 * Pages with no session, on every host (the site too, so the website's live examples can frame them): public
 * dashboards, embeds, the PDF print page and the TV page. Each is a lazy chunk, so a host that never opens one
 * never loads the chart renderers.
 */
import { lazy } from 'react';
import { RouteObject } from 'react-router-dom';
import { Lazy } from './route-parts';

const PublicDashboardPage = lazy(() => import('./features/dashboards/public-dashboard-page'));
// The page the PDF renderer's Chromium opens (plan 06, 4.7); it needs no session, only the job's token.
const PrintDashboardPage = lazy(() => import('./features/exports/print-page'));
// The page a TV opens (plan 06, 3.14 and 3.15).
const TvPage = lazy(() => import('./features/tv/tv-page'));

// Pages with no session (public dashboards, embeds, the PDF print page, the TV page): outside SessionGate,
// on every host.
export const PUBLIC_ROUTES: RouteObject[] = [
  {
    path: '/s/:token',
    element: (
      <Lazy page>
        <PublicDashboardPage />
      </Lazy>
    )
  },
  {
    path: '/embed/dashboards/:token',
    element: (
      <Lazy page>
        <PublicDashboardPage embed />
      </Lazy>
    )
  },
  {
    path: '/print/dashboards/:id',
    element: (
      <Lazy page>
        <PrintDashboardPage />
      </Lazy>
    )
  },
  {
    path: '/tv',
    element: (
      <Lazy page>
        <TvPage />
      </Lazy>
    )
  }
];
