/**
 * The frame of every docs page (plan 12, 3.30 and 3.31), inside the site's header and footer:
 *
 * - Desktop (1024 px and up): the sidebar as a sticky 260 px column with its own scroll, the page beside it.
 * - Narrower: a bar under the site header with a "Guides" button (opening the sidebar as a drawer from the left)
 *   and the search field; the page takes the full width.
 * - Search: Ctrl K (Cmd K on a Mac) anywhere on the docs, or a click on a search field, opens the search dialog.
 *   The dialog and MiniSearch are a separate chunk: they load the first time search opens (or when the pointer
 *   first rests on a search field, so the dialog is usually ready by the click).
 *
 * The sticky parts sit right under the site header (4.25rem tall), the sidebar on paper with a hairline at its
 * right, like the rest of the site's ledgers.
 */
import clsx from 'clsx';
import { BookOpen, Menu, X } from 'lucide-react';
import { lazy, ReactElement, RefObject, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { FRAME_MAX_WIDTH, FRAME_PADDING } from '../../shared/page-frame';
import { useDialogFocus } from '../components/use-dialog-focus';
import { DocsNav, SearchField } from './docs-sidebar';

const loadSearch = () => import('./search/search-dialog');
const SearchDialog = lazy(loadSearch);

/** The phone drawer: the same sidebar list, sliding in from the left over a dimmed page. */
function GuidesDrawer({
  open,
  onClose,
  trigger
}: {
  open: boolean;
  onClose: () => void;
  trigger: RefObject<HTMLButtonElement | null>;
}): ReactElement | null {
  const layer = useRef<HTMLDivElement>(null);
  useDialogFocus(open, layer, trigger, onClose);

  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[60] lg:hidden">
      <div aria-hidden="true" className="absolute inset-0 bg-ink/50" onClick={onClose} />
      <div
        ref={layer}
        id="docs-guides-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Guides"
        className="absolute inset-y-0 left-0 flex w-[min(20rem,86vw)] flex-col bg-white shadow-xl"
      >
        <div className="flex h-14 shrink-0 items-center justify-between border-b border-ink/10 px-4">
          <p className="flex items-center gap-2 font-brand font-bold text-ink">
            <BookOpen aria-hidden="true" className="h-4 w-4 text-saffron" />
            Guides
          </p>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close guides"
            className="rounded-full p-2 text-gray-500 hover:bg-paper hover:text-ink"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </button>
        </div>
        <nav aria-label="Docs" className="min-h-0 flex-1 overflow-y-auto px-3 py-5">
          <DocsNav onNavigate={onClose} />
        </nav>
      </div>
    </div>
  );
}

export default function DocsLayout(): ReactElement {
  const [searchOpen, setSearchOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  // where focus goes back to when search closes: the field that opened it, or whatever had focus for Ctrl K
  const searchOpener = useRef<HTMLElement | null>(null);
  const guidesButton = useRef<HTMLButtonElement>(null);
  const { pathname } = useLocation();

  const openSearch = useCallback((from?: HTMLElement | null) => {
    searchOpener.current = from ?? (document.activeElement as HTMLElement | null);
    setDrawerOpen(false);
    setSearchOpen(true);
  }, []);
  const closeSearch = useCallback(() => setSearchOpen(false), []);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);
  // start loading the dialog's chunk early; a no-op once it has loaded
  const warmSearch = useCallback(() => void loadSearch(), []);

  // Ctrl K / Cmd K anywhere on the docs
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        openSearch();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [openSearch]);

  // a new page closes the drawer
  useEffect(() => setDrawerOpen(false), [pathname]);

  return (
    // The site's one page frame (shared/page-frame.ts), so the header's logo sits right above the sidebar's search
    // field and Start free above the page's right edge. From 1024 px the frame's side padding (px-8) is on this
    // box; narrower, the Guides bar spans the window and the page pads itself the same way.
    <div className={clsx('mx-auto flex w-full lg:px-8', FRAME_MAX_WIDTH)}>
      {/* desktop sidebar: no left padding, so its search field starts where the logo does. It scrolls on its own
          without a visible bar, like the app's sidebar. */}
      <aside className="no-scrollbar sticky top-[4.25rem] hidden h-[calc(100dvh-4.25rem)] w-[260px] shrink-0 self-start overflow-y-auto border-r border-ink/10 pt-6 pr-4 pb-10 lg:block">
        <SearchField onOpen={() => openSearch(document.activeElement as HTMLElement)} onWarm={warmSearch} />
        <nav aria-label="Docs" className="mt-5">
          <DocsNav />
        </nav>
      </aside>

      <div className="min-w-0 flex-1">
        {/* phones and tablets: Guides + search under the site header */}
        <div
          className={clsx(
            'sticky top-[4.25rem] z-30 flex items-center gap-2 border-b border-ink/10 bg-paper/95 py-2.5 backdrop-blur lg:hidden',
            FRAME_PADDING
          )}
        >
          <button
            ref={guidesButton}
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-haspopup="dialog"
            aria-expanded={drawerOpen}
            aria-controls="docs-guides-drawer"
            className="inline-flex h-10 shrink-0 items-center gap-2 rounded-full border border-ink/15 bg-white px-4 text-sm font-semibold text-ink hover:border-ink"
          >
            <Menu aria-hidden="true" className="h-4 w-4" />
            Guides
          </button>
          <SearchField
            onOpen={() => openSearch(document.activeElement as HTMLElement)}
            onWarm={warmSearch}
            showShortcut={false}
          />
        </div>

        <Outlet />
      </div>

      <GuidesDrawer open={drawerOpen} onClose={closeDrawer} trigger={guidesButton} />
      {searchOpen && (
        <Suspense fallback={null}>
          <SearchDialog onClose={closeSearch} opener={searchOpener} />
        </Suspense>
      )}
    </div>
  );
}
