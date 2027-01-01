/**
 * The frame of every site page (plan 12, 3.0): a "Skip to main content" link, the header, the page in
 * <main id="main">, and the footer. Pages are separate chunks (site-routes.tsx); while one loads, the header and
 * footer stay and the main area shows a quiet spinner.
 *
 * Moving to another page starts at its top (or at the #heading in the address), and focus moves to the main
 * area, so keyboard and screen-reader users start reading the new page rather than the link they followed.
 */
import clsx from 'clsx';
import { ReactElement, Suspense, useEffect, useRef } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { STABLE_GUTTER } from '../../shared/page-frame';
import { Spinner } from '../../shared/ui/spinner';
// the website's own heading and accent faces (only the site's chunks load them)
import '../site-fonts';
import { SiteFooter } from './site-footer';
import { SiteHeader } from './site-header';

function PageLoading(): ReactElement {
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <Spinner className="h-6 w-6 text-ink" />
    </div>
  );
}

/** To the top (or the anchor) on a new page; focus to <main> after the first page. */
function useNewPageFocus(): void {
  const { pathname, hash } = useLocation();
  const first = useRef(true);

  useEffect(() => {
    // the retry timer, cleared when the page changes again or the layout goes away
    let timer: number | undefined;
    if (hash) {
      // the target may be in a page chunk that is still loading: try again for a moment
      let tries = 0;
      const find = (): void => {
        const target = document.getElementById(decodeURIComponent(hash.slice(1)));
        if (target) target.scrollIntoView();
        else if (tries++ < 20) timer = window.setTimeout(find, 100);
      };
      find();
    } else {
      window.scrollTo(0, 0);
    }
    if (first.current) {
      first.current = false;
    } else {
      document.getElementById('main')?.focus({ preventScroll: true });
    }
    return () => window.clearTimeout(timer);
  }, [pathname, hash]);
}

export default function SiteLayout(): ReactElement {
  useNewPageFocus();

  return (
    // STABLE_GUTTER keeps the scrollbar's room on short pages too, so the header never shifts between pages
    <div id="top" className={clsx(STABLE_GUTTER, 'flex min-h-dvh flex-col bg-white text-ink')}>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[70] focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow-md"
      >
        Skip to main content
      </a>
      <SiteHeader />
      <main id="main" tabIndex={-1} className="flex-1 outline-none">
        <Suspense fallback={<PageLoading />}>
          <Outlet />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
