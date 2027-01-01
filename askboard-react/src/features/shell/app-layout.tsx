/**
 * The app shell around every /app page (plan 00, 7.2 steps 11 to 13): sidebar, top bar (phone header
 * below 768 px), banners, the page, and the Quick Launcher on Ctrl+K / ⌘K.
 *
 * A locked workspace (plan 12, 3.5) gets the locked screen instead of the whole shell; any request refused with
 * `workspace_locked` or `plan_limit_reached` refreshes the plan, which is how the screen appears mid-session.
 *
 * A route can ask for the whole area under the top bar (`handle: { fullBleed: true }`): no padding and no
 * page scroll, for work surfaces such as the SQL editor whose panels scroll on their own.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { ReactElement, useEffect, useState } from 'react';
import { Outlet, useMatches } from 'react-router-dom';
import { api, unwrap } from '../../shared/api/client';
import { STABLE_GUTTER } from '../../shared/page-frame';
import { TooltipProvider } from '../../shared/ui/overlays';
import { useApplyAppearance } from '../appearance/use-appearance';
import ChatLive from '../chat/chat-live';
import LockedScreen from '../plans/locked-screen';
import { usePlan, usePlanSignals } from '../plans/plan-api';
import { isLocked } from '../plans/plan-logic';
import Banners from './banners';
import { isLauncherShortcut, ownsCtrlK } from './launcher-logic';
import QuickLauncher from './quick-launcher';
import { Sidebar, usePinnedSidebar } from './sidebar';
import { PhoneHeader, TopBar } from './top-bar';

/** The workspace's regional preferences; every page that formats dates or money reads them. */
export function usePreferences() {
  return useQuery({
    queryKey: ['workspace', 'preferences'],
    queryFn: () => unwrap(api.GET('/api/v2/workspace/preferences')),
    staleTime: 5 * 60_000
  });
}

export default function AppLayout(): ReactElement {
  const [pinned, setPinned] = usePinnedSidebar();
  const [launcherOpen, setLauncherOpen] = useState(false);
  usePreferences();
  // The workspace's theme, accent and density (plan 07, 3.20), for everyone in it.
  useApplyAppearance();

  const fullBleed = useMatches().some((match) => (match.handle as { fullBleed?: boolean } | undefined)?.fullBleed);

  // Ctrl+K / ⌘K anywhere, in the capture phase so text fields can't swallow it first. Pressing it again
  // closes the launcher. The SQL editor keeps it: Monaco uses Ctrl+K chords (plan 02, 3.4).
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (!isLauncherShortcut(event) || ownsCtrlK(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
      setLauncherOpen((open) => !open);
    };
    window.addEventListener('keydown', onKey, { capture: true });
    return () => window.removeEventListener('keydown', onKey, { capture: true });
  }, []);

  const openLauncher = (): void => setLauncherOpen(true);

  // The lock check rides on the plan query the Upgrade button and the grace banner share.
  const plan = usePlan();
  usePlanSignals();
  if (plan.data && isLocked(plan.data)) return <LockedScreen plan={plan.data} />;

  return (
    <TooltipProvider delayDuration={150}>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[70] focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow-md"
      >
        Skip to main content
      </a>
      {/* STABLE_GUTTER keeps the scrollbar's room on every screen, so the top bar sits at the same x whether the
          page scrolls or not (full-height screens such as the SQL editor get a slim empty strip at the right instead). */}
      <div className={clsx(STABLE_GUTTER, 'flex bg-gray-50', fullBleed ? 'h-dvh overflow-hidden' : 'min-h-dvh')}>
        <Sidebar pinned={pinned} onPinnedChange={setPinned} />
        <div className={clsx('flex min-w-0 flex-1 flex-col', fullBleed && 'min-h-0')}>
          <TopBar onOpenLauncher={openLauncher} />
          <PhoneHeader onOpenLauncher={openLauncher} />
          <Banners />
          <main
            id="main"
            tabIndex={-1}
            className={clsx(
              'min-w-0 flex-1 focus:outline-none',
              fullBleed ? 'flex min-h-0 flex-col' : 'px-4 py-6 md:px-6',
              // A list page (LIST_PAGE in shared/page-frame) fills the height, so its pager sits at the bottom.
              'has-[>.dv-list-page]:flex has-[>.dv-list-page]:flex-col'
            )}
          >
            <Outlet />
          </main>
        </div>
      </div>
      <QuickLauncher open={launcherOpen} onOpenChange={setLauncherOpen} />
      {/* Team chat's live stream, or polling when it is down (plan 13, 4.7) */}
      <ChatLive />
    </TooltipProvider>
  );
}
