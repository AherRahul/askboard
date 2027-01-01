/**
 * The docs sidebar (plan 12, 3.30): the "Search the docs" field with its Ctrl K hint, "Documentation home", then
 * the groups of guides with small mono headings and indented links. The current page is marked like a ledger
 * row: a paper fill with a saffron rule at its left.
 *
 * Desktop shows it as a sticky column (docs-layout.tsx); phones show the same list in the "Guides" drawer.
 */
import clsx from 'clsx';
import { Search } from 'lucide-react';
import { forwardRef, ReactElement } from 'react';
import { NavLink } from 'react-router-dom';
import { DOC_NAV } from './docs-content';

/** "⌘ K" on a Mac, "Ctrl K" elsewhere. */
function shortcutLabel(): string {
  const platform = typeof navigator === 'undefined' ? '' : navigator.platform || navigator.userAgent;
  return /Mac|iPhone|iPad/i.test(platform) ? '⌘ K' : 'Ctrl K';
}

/** A button drawn as a search field: it opens the search dialog. */
export const SearchField = forwardRef<
  HTMLButtonElement,
  { onOpen: () => void; onWarm?: () => void; className?: string; showShortcut?: boolean }
>(function SearchField({ onOpen, onWarm, className, showShortcut = true }, ref): ReactElement {
  return (
    <button
      ref={ref}
      type="button"
      onClick={onOpen}
      onPointerEnter={onWarm}
      onFocus={onWarm}
      aria-haspopup="dialog"
      aria-keyshortcuts="Control+K Meta+K"
      className={clsx(
        'flex h-10 w-full min-w-0 items-center gap-2 rounded-full border border-ink/15 bg-white px-4 text-left text-sm text-gray-500 transition-colors hover:border-ink hover:text-ink',
        className
      )}
    >
      <Search aria-hidden="true" className="h-4 w-4 shrink-0" />
      <span className="min-w-0 flex-1 truncate">Search the docs</span>
      {showShortcut && (
        <kbd className="shrink-0 rounded-full border border-ink/10 bg-paper px-2 py-0.5 font-mono text-[0.6875rem] text-gray-500">
          {shortcutLabel()}
        </kbd>
      )}
    </button>
  );
});

function linkLook({ isActive }: { isActive: boolean }): string {
  return clsx(
    '-ml-px block rounded-r-md border-l-2 px-3 py-1.5 text-[0.9375rem] leading-snug transition-colors',
    isActive
      ? 'border-saffron bg-paper-deep font-semibold text-ink'
      : 'border-transparent text-gray-600 hover:bg-paper hover:text-ink'
  );
}

/** "Documentation home" and the groups of guides. `onNavigate` closes the phone drawer after a pick. */
export function DocsNav({ onNavigate }: { onNavigate?: () => void }): ReactElement {
  return (
    <div className="space-y-6">
      <NavLink to="/docs" end onClick={onNavigate} className={(state) => clsx(linkLook(state), 'font-semibold')}>
        Documentation home
      </NavLink>
      {DOC_NAV.map((group, index) => {
        const headingId = `docs-nav-group-${index}`;
        return (
          <div key={group.label}>
            <p id={headingId} className="mb-2 px-3 font-mono text-[0.72rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">
              {group.label}
            </p>
            <ul aria-labelledby={headingId} className="ml-3 space-y-0.5 border-l border-ink/10">
              {group.pages.map((page) => (
                <li key={page.slug}>
                  <NavLink to={`/docs/${page.slug}`} onClick={onNavigate} className={linkLook}>
                    {page.navTitle}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
