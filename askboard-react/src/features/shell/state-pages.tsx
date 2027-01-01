/**
 * Pages the shell shows instead of content (plan 00, 3.23): a page from a later phase, a page this
 * role can't open, and an unknown /app address.
 */
import { Construction, Lock, SearchX } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Spinner } from '../../shared/ui/spinner';
import { useSession } from '../session/session';
import { partSwitchedOff } from '../settings/features-logic';
import { useWorkspaceFeatures } from '../settings/use-features';
import { canSee, navItemFor } from './nav';

function StatePage({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }): ReactElement {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-20 text-center">
      <span className="grid h-14 w-14 place-items-center rounded-full bg-gray-100 text-gray-600">{icon}</span>
      <h1 className="mt-5 text-2xl font-bold text-gray-900">{title}</h1>
      {children && <p className="mt-2 text-sm text-gray-500">{children}</p>}
      <Link
        to="/app"
        className="mt-6 inline-flex h-10 items-center rounded-md bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
      >
        Back to Home
      </Link>
    </div>
  );
}

/** Pages not built yet still open, with the phase that builds them (a development-only placeholder). */
export function ComingSoon({ title, phase }: { title: string; phase: number }): ReactElement {
  return (
    <StatePage icon={<Construction className="h-6 w-6" aria-hidden />} title={title}>
      Coming in phase {String(phase).padStart(2, '0')}.
    </StatePage>
  );
}

export function NotFound(): ReactElement {
  return <StatePage icon={<SearchX className="h-6 w-6" aria-hidden />} title="Page not found" />;
}

export function CantOpen({ page, switchedOff = false }: { page: string; switchedOff?: boolean }): ReactElement {
  return (
    <StatePage icon={<Lock className="h-6 w-6" aria-hidden />} title={`You can't open ${page}`}>
      {/* Phase 07 (3.25): a part an admin switched off in Workspace features says so instead. */}
      {switchedOff ? (
        `An admin has switched ${page} off for this workspace.`
      ) : (
        <>Your role doesn&apos;t include it. Ask an admin in Team &amp; roles.</>
      )}
    </StatePage>
  );
}

/** "You can't open": switched off when the workspace's features say this part is off, otherwise the role. */
function FeatureCantOpen({ page, feature }: { page: string; feature: string }): ReactElement {
  const features = useWorkspaceFeatures();
  if (features.isPending) return <></>;
  return <CantOpen page={page} switchedOff={partSwitchedOff(features.data, feature)} />;
}

/**
 * Shows the page only when the session holds one of these rights (pages that aren't sidebar items). `feature`: the
 * Workspace features part the page belongs to ("roles.key_management"), so a switched-off part says so (plan 07).
 */
export function RequirePermission({
  anyOf,
  page,
  feature,
  children
}: {
  anyOf: string[];
  page: string;
  feature?: string;
  children: ReactNode;
}): ReactElement {
  const { can } = useSession();
  if (!anyOf.some(can)) return feature ? <FeatureCantOpen page={page} feature={feature} /> : <CantOpen page={page} />;
  return <>{children}</>;
}

/** Shows the page only when the session may open it (the same rule as the sidebar). */
export function RequirePage({ children }: { children: ReactNode }): ReactElement {
  const { pathname } = useLocation();
  const { can } = useSession();
  const item = navItemFor(pathname);
  if (item && !canSee(item, can)) return <CantOpen page={item.label} />;
  return <>{children}</>;
}

/** The placeholder for a sidebar page from a later phase. */
export function NavPlaceholder(): ReactElement {
  const { pathname } = useLocation();
  const item = navItemFor(pathname);
  if (!item) return <NotFound />;
  return (
    <RequirePage>
      <ComingSoon title={item.label} phase={item.phase} />
    </RequirePage>
  );
}

/** The spinner a lazily loaded page shows while its code arrives. */
export function PageLoading(): ReactElement {
  return (
    <div className="grid flex-1 place-items-center">
      <Spinner className="h-6 w-6 text-blue-600" />
    </div>
  );
}
