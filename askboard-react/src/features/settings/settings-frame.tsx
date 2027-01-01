/**
 * The Settings frame, /app/settings/<section> (plan 00, 3.21): title, "Search settings...", the section
 * links (settings-logic SETTINGS_SECTIONS), the section's cards, and the Unsaved changes bar.
 *
 * A section page reports its unsaved state with useUnsavedBar(). The frame then shows the bar, and
 * guards leaving: a link inside the app asks "Leave without saving?" (useBlocker), closing or
 * reloading the tab gets the browser's own prompt (beforeunload).
 */
import clsx from 'clsx';
import { Search } from 'lucide-react';
import { createContext, ReactElement, useContext, useEffect, useRef, useState } from 'react';
import { Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { IUnsavedBar, LeaveDialog, UnsavedChangesBar, useLeaveGuard } from '../../shared/ui/unsaved';
import { useSession } from '../session/session';
import { CantOpen } from '../shell/state-pages';
import { ISettingsSection, openSections, searchSettings, sectionFor, SETTINGS_RIGHTS } from './settings-logic';

// ── The bar a section page drives ───────────────────────────────────────────────────────────────

export type { IUnsavedBar };

/** A section's unsaved state. `ownButtons`: the page draws its own Discard and Save (Workspace features, plan 07
 * 3.19), so the frame only guards leaving and shows no bar. */
export interface ISectionBar extends IUnsavedBar {
  ownButtons?: boolean;
}

const BarContext = createContext<(bar: ISectionBar | null) => void>(() => undefined);

/** Call on a settings section page with its own state; the frame shows the bar and guards leaving. */
export function useUnsavedBar(bar: ISectionBar): void {
  const setBar = useContext(BarContext);
  const latest = useRef(bar);
  latest.current = bar;
  useEffect(() => {
    setBar({
      dirty: bar.dirty,
      saving: bar.saving,
      canSave: bar.canSave,
      ownButtons: bar.ownButtons,
      onSave: () => latest.current.onSave(),
      onDiscard: () => latest.current.onDiscard()
    });
  }, [bar.dirty, bar.saving, bar.canSave, bar.ownButtons, setBar]);
  useEffect(() => () => setBar(null), [setBar]);
}

// ── Search and the section list ─────────────────────────────────────────────────────────────────

/** After a search result opens a section, scroll its field into view and flash it once. */
function useFlashAnchor(): void {
  const { hash, pathname } = useLocation();
  useEffect(() => {
    const id = decodeURIComponent(hash.replace(/^#/, ''));
    if (!id) return;
    let tries = 0;
    let timer = 0;
    // The field may appear only once its section has loaded: look for it for up to two seconds.
    const look = (): void => {
      const element = document.getElementById(id);
      if (!element) {
        if (tries++ < 20) timer = window.setTimeout(look, 100);
        return;
      }
      element.scrollIntoView({ behavior: 'smooth', block: 'center' });
      element.classList.remove('dv-flash');
      void element.offsetWidth; // restart the animation
      element.classList.add('dv-flash');
    };
    look();
    return () => window.clearTimeout(timer);
  }, [hash, pathname]);
}

function SectionNav({ query, sections }: { query: string; sections: ISettingsSection[] }): ReactElement {
  const navigate = useNavigate();
  // Search only finds settings in the sections this member can open.
  const results = searchSettings(query).filter((entry) => sections.some((section) => section.slug === entry.section));
  const { pathname } = useLocation();
  const chips = useRef<HTMLUListElement>(null);

  // The chip row (phones and tablets): centre the current section's chip, e.g. Danger zone at the far end. By hand,
  // not scrollIntoView, which would also scroll the page.
  useEffect(() => {
    const row = chips.current;
    const chip = row?.querySelector('[aria-current="page"]');
    if (!row || !chip) return;
    const rowBox = row.getBoundingClientRect();
    const chipBox = chip.getBoundingClientRect();
    row.scrollLeft += chipBox.left - rowBox.left - (rowBox.width - chipBox.width) / 2;
  }, [pathname]);

  if (query.trim()) {
    return (
      <ul aria-label="Matching settings" className="flex flex-col gap-1">
        {results.length === 0 && <li className="px-3 py-2 text-sm text-gray-500">No settings match.</li>}
        {results.map((entry) => (
          <li key={entry.anchor}>
            <button
              type="button"
              onClick={() => navigate(`/app/settings/${entry.section}#${entry.anchor}`)}
              className="block w-full rounded-lg px-3 py-2 text-left hover:bg-gray-100"
            >
              <span className="block text-sm font-semibold text-gray-900">{entry.label}</span>
              <span className="block text-xs text-gray-500">{sectionFor(entry.section)?.title}</span>
            </button>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <nav aria-label="Settings sections">
      {/* Below lg, one sideways row of chips: the full list with its subtitles filled a phone's first screen and
          pushed the section itself out of sight. It scrolls without a bar, bleeding to the page edges. */}
      <ul ref={chips} className="no-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4 pb-1 md:-mx-6 md:px-6 lg:hidden">
        {sections.map(({ slug, title, icon: Icon }) => (
          <li key={slug} className="flex-none">
            <NavLink
              to={`/app/settings/${slug}`}
              className={({ isActive }) =>
                clsx(
                  'flex h-9 items-center gap-2 rounded-full border px-3.5 text-sm font-semibold whitespace-nowrap',
                  isActive
                    ? 'border-blue-200 bg-highlight/40 text-blue-700'
                    : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-100'
                )
              }
            >
              <Icon className="h-4 w-4 flex-none" aria-hidden />
              {title}
            </NavLink>
          </li>
        ))}
      </ul>
      <ul className="hidden flex-col gap-1 lg:flex">
        {sections.map(({ slug, title, subtitle, icon: Icon }) => (
          <li key={slug}>
            <NavLink
              to={`/app/settings/${slug}`}
              className={({ isActive }) =>
                clsx('flex items-start gap-3 rounded-lg px-3 py-2.5', isActive ? 'bg-highlight/40' : 'hover:bg-gray-100')
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    className={clsx('mt-0.5 h-4 w-4 flex-none', isActive ? 'text-blue-700' : 'text-gray-500')}
                    aria-hidden
                  />
                  <span className="min-w-0">
                    <span className={clsx('block text-sm font-bold', isActive ? 'text-blue-700' : 'text-gray-900')}>
                      {title}
                    </span>
                    <span className="block truncate text-xs text-gray-500">{subtitle}</span>
                  </span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

// ── The frame ───────────────────────────────────────────────────────────────────────────────────

export default function SettingsFrame(): ReactElement {
  const { can } = useSession();
  const [query, setQuery] = useState('');
  const [bar, setBar] = useState<ISectionBar | null>(null);
  const showBar = Boolean(bar?.dirty && !bar.ownButtons);
  const blocker = useLeaveGuard(bar?.dirty ?? false);
  const { pathname } = useLocation();
  useFlashAnchor();

  // A new section clears the search.
  useEffect(() => setQuery(''), [pathname]);

  // A member with no settings right still opens the sections a right of theirs opens on its own (their AI keys under
  // AI connectors); any other section address takes them to the first of those.
  const sections = openSections(can);
  if (sections.length === 0) return <CantOpen page="Settings" />;
  const limited = !SETTINGS_RIGHTS.some((code) => can(code));
  if (limited && !sections.some((section) => section.slug === pathname.split('/')[3])) {
    return <Navigate to={`/app/settings/${sections[0].slug}`} replace />;
  }

  return (
    <BarContext.Provider value={setBar}>
      <div className={clsx('mx-auto max-w-[87.5rem]', showBar && 'pb-20')}>
        <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Settings</h1>
        <p className="mt-1.5 text-[0.9375rem] text-gray-600">
          Set up this workspace: its profile and region, guardrails, security, integrations and appearance.
        </p>

        <div className="mt-6 grid gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
          <aside className="min-w-0">
            <div className="relative mb-3">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
                aria-hidden
              />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search settings..."
                aria-label="Search settings"
                className="h-10 w-full !pl-9 text-sm"
              />
            </div>
            <SectionNav query={query} sections={sections} />
          </aside>
          <div className="min-w-0">
            <Outlet />
          </div>
        </div>
      </div>
      {showBar && bar && <UnsavedChangesBar bar={bar} />}
      <LeaveDialog blocker={blocker} />
    </BarContext.Provider>
  );
}
