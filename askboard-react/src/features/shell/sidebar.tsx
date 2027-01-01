/**
 * The app sidebar (plan 00, 3.13), in three states:
 *
 *   rail     64 px of icons in four groups; hovering an icon names it; "»" opens the overlay.
 *   overlay  256 px over the page (the page does not move), with a shadow; closes when the pointer
 *            leaves or on Esc. Its pin button docks it.
 *   pinned   256 px and the page starts after it. The pin button (now "pin off") returns to the rail.
 *            The choice is kept per browser (localStorage "sidebar:pinned").
 *
 * The phone drawer (below 768 px) reuses <NavList> with labels.
 */
import clsx from 'clsx';
import { ChevronsRight, Crown, Pin, PinOff } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { LOGO_SRC } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { siteUrl } from '../../shared/hosts';
import WorkspaceLogo from '../appearance/workspace-logo';
import ChatDot from '../chat/chat-dot';
import { Tooltip } from '../../shared/ui/overlays';
import { usePlan } from '../plans/plan-api';
import { PLAN_ADMIN_PERMISSION, upgradeVisible } from '../plans/plan-logic';
import { useSession } from '../session/session';
import { INavGroup, INavItem, navItemFor, visibleGroups } from './nav';

const PIN_KEY = 'sidebar:pinned';

export function usePinnedSidebar(): [boolean, (pinned: boolean) => void] {
  const [pinned, setPinned] = useState(() => localStorage.getItem(PIN_KEY) === 'true');
  const save = (value: boolean): void => {
    localStorage.setItem(PIN_KEY, String(value));
    setPinned(value);
  };
  return [pinned, save];
}

// ── One row ─────────────────────────────────────────────────────────────────────────────────────

function NavRow({ item, expanded, active, onNavigate }: { item: INavItem; expanded: boolean; active: boolean; onNavigate?: () => void }): ReactElement {
  const Icon = item.icon;
  const link = (
    <NavLink
      to={item.path}
      end={item.path === '/app'}
      onClick={onNavigate}
      aria-label={expanded ? undefined : item.label}
      aria-current={active ? 'page' : undefined}
      className={clsx(
        'relative flex items-center rounded-md transition-colors',
        expanded ? 'h-10 gap-3 px-3 text-[0.9375rem]' : 'mx-auto h-10 w-10 justify-center',
        active ? 'bg-highlight/55 font-semibold text-blue-800' : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900'
      )}
    >
      {/* the short bar on the sidebar's left edge marks the current page */}
      {active && <span aria-hidden className={clsx('absolute top-1.5 bottom-1.5 w-[0.1875rem] rounded-r bg-blue-600', expanded ? '-left-3' : '-left-[0.8125rem]')} />}
      <Icon className="h-5 w-5 flex-none" aria-hidden />
      {expanded && <span className="truncate">{item.label}</span>}
      {/* Team chat's unread dot (plan 13, 3.6) */}
      {item.path === '/app/chat' && <ChatDot expanded={expanded} />}
    </NavLink>
  );
  return expanded ? link : <Tooltip label={item.label}>{link}</Tooltip>;
}

/** The groups and their rows; used by the sidebar (both widths) and the phone drawer. */
export function NavList({ groups, expanded, onNavigate }: { groups: INavGroup[]; expanded: boolean; onNavigate?: () => void }): ReactElement {
  const { pathname } = useLocation();
  const current = navItemFor(pathname);
  return (
    <nav aria-label="Main" className="flex flex-col">
      {groups.map((group, index) => (
        <div key={group.heading} className={clsx(index > 0 && (expanded ? 'mt-5' : 'mt-3 border-t border-gray-200 pt-3'), !expanded && 'mx-3')}>
          {expanded && <p className="mb-1.5 px-3 text-[0.6875rem] font-semibold tracking-[0.12em] text-gray-400">{group.heading}</p>}
          <ul className="flex flex-col gap-1">
            {group.items.map((item) => (
              <li key={item.path}>
                <NavRow item={item} expanded={expanded} active={current?.label === item.label} onNavigate={onNavigate} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/**
 * Upgrade Plan (plan 12, 3.2): the website's pricing page in a new tab (there is no checkout in the app). Shown to
 * everyone on the trial or in grace, and on a paid plan to admins once a count limit is full.
 */
/** Whether the Upgrade Plan button shows (the sidebar leaves out its footer when there is nothing in it). */
function useUpgradeVisible(): boolean {
  const { can } = useSession();
  const plan = usePlan();
  return upgradeVisible(plan.data, can(PLAN_ADMIN_PERMISSION));
}

export function UpgradeButton({ expanded }: { expanded: boolean }): ReactElement | null {
  if (!useUpgradeVisible()) return null;
  const button = (
    <a
      href={siteUrl('/pricing')}
      target="_blank"
      rel="noreferrer"
      aria-label={expanded ? undefined : 'Upgrade Plan'}
      className={clsx(
        'flex items-center justify-center gap-2 rounded-md bg-blue-600 font-semibold text-white hover:bg-blue-700',
        expanded ? 'h-10 w-full text-sm' : 'mx-auto h-10 w-10'
      )}
    >
      <Crown className="h-5 w-5" aria-hidden />
      {expanded && 'Upgrade Plan'}
    </a>
  );
  return expanded ? button : <Tooltip label="Upgrade Plan">{button}</Tooltip>;
}

// ── The desktop sidebar ─────────────────────────────────────────────────────────────────────────

export function Sidebar({ pinned, onPinnedChange }: { pinned: boolean; onPinnedChange: (pinned: boolean) => void }): ReactElement {
  const { can } = useSession();
  const groups = visibleGroups(can);
  const [overlay, setOverlay] = useState(false);
  const expanded = pinned || overlay;
  const showUpgrade = useUpgradeVisible();

  // Esc closes the overlay.
  useEffect(() => {
    if (!overlay) return;
    const onKey = (event: KeyboardEvent): void => {
      if (event.key === 'Escape') setOverlay(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [overlay]);

  const togglePin = (): void => {
    onPinnedChange(!pinned);
    setOverlay(false);
  };

  return (
    // The rail keeps its 64 px in the layout; when pinned the layout gives 256 px.
    <div className={clsx('relative hidden flex-none md:block', pinned ? 'w-64' : 'w-16')}>
      <aside
        onMouseLeave={() => setOverlay(false)}
        className={clsx(
          'fixed inset-y-0 left-0 z-40 flex flex-col border-r border-gray-200 bg-white transition-[width] duration-150',
          expanded ? 'w-64' : 'w-16',
          overlay && !pinned && 'shadow-xl'
        )}
      >
        {/* header: the logo, as tall as the top bar so their bottom lines meet; expanded, the wordmark and the pin
            button. The rail's "»" sits in the footer: under the logo it made this header taller than the top bar. */}
        {expanded ? (
          <div className="flex h-16 flex-none items-center justify-between gap-2 border-b border-gray-200 px-4">
            <WorkspaceLogo className="h-8 max-w-[10rem] min-w-0" fallback={<BrandLogo size="sm" className="min-w-0" />} />
            <button
              type="button"
              onClick={togglePin}
              aria-label={pinned ? 'Unpin the sidebar' : 'Pin the sidebar open'}
              className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
            >
              {pinned ? <PinOff className="h-4 w-4" /> : <Pin className="h-4 w-4" />}
            </button>
          </div>
        ) : (
          <div className="flex h-16 flex-none items-center justify-center border-b border-gray-200">
            <WorkspaceLogo className="h-8 w-8" fallback={<img src={LOGO_SRC} alt="" className="h-8 w-8 rounded-lg" />} />
          </div>
        )}

        {/* The nav still scrolls on short screens (wheel, touch, keyboard focus), but without a visible bar: a bar
            here sat between the nav and the page and looked like a stray line. */}
        <div className={clsx('no-scrollbar min-h-0 flex-1 overflow-y-auto py-4', expanded && 'px-3')}>
          <NavList groups={groups} expanded={expanded} />
        </div>

        {/* footer: Upgrade Plan when it shows, and in the rail the "»" that opens the overlay; left out when empty
            (an empty footer drew a stray line above the bottom edge) */}
        {(showUpgrade || !expanded) && (
          <div className={clsx('flex flex-none flex-col items-center gap-2 border-t border-gray-200 py-3', expanded && 'px-3')}>
            <UpgradeButton expanded={expanded} />
            {!expanded && (
              <Tooltip label="Expand the sidebar">
                <button
                  type="button"
                  onClick={() => setOverlay(true)}
                  aria-label="Expand the sidebar"
                  className="grid h-10 w-10 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
                >
                  <ChevronsRight className="h-5 w-5" />
                </button>
              </Tooltip>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
