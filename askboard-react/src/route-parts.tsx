/**
 * Two small route helpers every host's tree uses: a lazy page's spinner, and the hop to a page on the root host.
 * Components only (so fast refresh keeps working); the trees are in router.tsx, public-routes.tsx and app-routes.tsx.
 */
import { ReactElement, ReactNode, Suspense, useEffect } from 'react';
import BootScreen from './features/session/boot-screen';
import { rootUrl } from './shared/hosts';
import { Spinner } from './shared/ui/spinner';

/** A lazy page: a spinner while its code loads. */
export function Lazy({ children, page = false }: { children: ReactNode; page?: boolean }): ReactElement {
  return (
    <Suspense
      fallback={
        <div className={page ? 'grid min-h-dvh place-items-center' : 'grid flex-1 place-items-center'}>
          <Spinner className="h-6 w-6 text-blue-600" />
        </div>
      }
    >
      {children}
    </Suspense>
  );
}

/** A page that lives on another host: go there (keeping the query string and fragment). */
export function GoToRoot({ path }: { path: string }): ReactElement {
  useEffect(() => {
    window.location.replace(`${rootUrl(path)}${window.location.search}${window.location.hash}`);
  }, [path]);
  return <BootScreen />;
}
