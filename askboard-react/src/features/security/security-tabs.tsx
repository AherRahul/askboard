/**
 * The security tab row (plan 07, 3.10): a white strip under the top bar with the four tabs, each its
 * own route. Tabs the viewer can't open are hidden; the right-hand slot holds a page's own button
 * ("Who's covered" on Access rules). The sidebar item "Access rules" stays active on every tab.
 */
import clsx from 'clsx';
import { ReactElement, ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import { useSession } from '../session/session';
// The tab list lives with the sidebar's table, which also needs it (the "Access rules" item stands for all four).
import { DATA_SECURITY_TABS } from '../shell/nav';

export default function SecurityTabs({ right }: { right?: ReactNode }): ReactElement {
  const { can } = useSession();
  const tabs = DATA_SECURITY_TABS.filter((tab) => tab.anyOf.some(can));
  return (
    // Bleeds over the page padding so the strip runs edge to edge under the top bar; inside, the tabs keep the page's
    // own width so they line up with the title below (like the Sources strip). Pages render it outside that width.
    <div className="-mx-4 -mt-6 mb-6 border-b border-gray-200 bg-white px-4 md:-mx-6 md:px-6">
      <div className="mx-auto flex min-h-12 max-w-[87.5rem] items-center gap-4">
        {/* on a phone the four tabs scroll sideways, without a bar */}
        <nav aria-label="Security" className="no-scrollbar flex min-w-0 flex-1 gap-6 overflow-x-auto">
          {tabs.map((tab) => (
            <NavLink
              key={tab.path}
              to={tab.path}
              className={({ isActive }) =>
                clsx(
                  'flex h-12 flex-none items-center border-b-2 text-[0.9375rem] font-semibold whitespace-nowrap transition-colors',
                  isActive ? 'border-blue-600 text-blue-700' : 'border-transparent text-gray-500 hover:text-gray-800'
                )
              }
            >
              {tab.label}
            </NavLink>
          ))}
        </nav>
        {right && <div className="flex flex-none items-center gap-2">{right}</div>}
      </div>
    </div>
  );
}
