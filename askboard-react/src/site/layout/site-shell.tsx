/**
 * The website's outer element (plan 12, 7.3 step 1): it loads the layout chunk (header, footer, page focus), and
 * shows a blank page with a spinner until that chunk arrives. Kept apart from site-routes.tsx so the route list
 * holds no components of its own.
 */
import { lazy, ReactElement, Suspense } from 'react';
import { Spinner } from '../../shared/ui/spinner';

const SiteLayout = lazy(() => import('./site-layout'));

export function SiteShell(): ReactElement {
  return (
    <Suspense
      fallback={
        <div className="grid min-h-dvh place-items-center bg-white">
          <Spinner className="h-6 w-6 text-ink" />
        </div>
      }
    >
      <SiteLayout />
    </Suspense>
  );
}
