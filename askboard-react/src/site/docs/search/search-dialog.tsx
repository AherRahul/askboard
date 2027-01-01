/**
 * The docs search dialog (plan 12, 3.32), opened with Ctrl K (Cmd K on a Mac) or the "Search the docs" field.
 *
 * A centred 560 px dialog: the input, up to 8 results grouped by page (the page title in bold, then each matching
 * heading with a snippet whose matched words are marked), and the hint "↑↓ to move · Enter to open · Esc to
 * close". Enter or a click opens /docs/<slug>#<heading id>.
 *
 * Keyboard: the input is a combobox and the results a listbox (aria-activedescendant follows the arrows), Tab stays
 * inside the dialog, Escape closes it, and focus goes back to what opened it (useDialogFocus).
 *
 * This module is its own chunk (with MiniSearch): docs-layout.tsx loads it the first time search opens.
 */
import clsx from 'clsx';
import { FileText, Hash, Search, X } from 'lucide-react';
import { KeyboardEvent, ReactElement, RefObject, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useDialogFocus } from '../../components/use-dialog-focus';
import { buildSearchIndex, DocsSearch, groupHits, IHit, searchDocs, snippet } from './search-index';

// built once, the first time the dialog opens, and kept for the rest of the visit
let INDEX: DocsSearch | null = null;
function docsIndex(): DocsSearch {
  INDEX ??= buildSearchIndex();
  return INDEX;
}

function hitHref(hit: IHit): string {
  return `/docs/${hit.slug}${hit.headingId ? `#${hit.headingId}` : ''}`;
}

export default function SearchDialog({
  onClose,
  opener
}: {
  onClose: () => void;
  /** Where focus goes back to when the dialog closes. */
  opener: RefObject<HTMLElement | null>;
}): ReactElement {
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const layer = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const location = useLocation();
  const ids = useId();
  useDialogFocus(true, layer, opener, onClose);

  const hits = useMemo(() => searchDocs(docsIndex(), query), [query]);
  const groups = useMemo(() => groupHits(hits), [hits]);
  // the hits in the order they are listed (grouping can move a page's later hit up next to its first)
  const listed = useMemo(() => groups.flatMap((group) => group.hits), [groups]);

  useEffect(() => setActive(0), [query]);

  // the page behind doesn't scroll while the dialog is open
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, []);

  // keep the highlighted result in view as the arrows move it
  useEffect(() => {
    document.getElementById(`${ids}-hit-${active}`)?.scrollIntoView({ block: 'nearest' });
  }, [active, ids]);

  const open = (hit: IHit): void => {
    const href = hitHref(hit);
    onClose();
    if (`${location.pathname}${location.hash}` === href) {
      // already there: the address won't change, so scroll by hand
      document.getElementById(hit.headingId)?.scrollIntoView();
      return;
    }
    navigate(href);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      if (listed.length) setActive((index) => (index + 1) % listed.length);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      if (listed.length) setActive((index) => (index - 1 + listed.length) % listed.length);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const hit = listed[active];
      if (hit) open(hit);
    }
  };

  const listId = `${ids}-results`;
  const q = query.trim();

  return (
    <div
      className="fixed inset-0 z-[60] flex items-start justify-center bg-ink/50 px-4 pt-[10vh] backdrop-blur-[1px]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={layer}
        role="dialog"
        aria-modal="true"
        aria-label="Search the docs"
        className="flex max-h-[75vh] w-full max-w-[560px] flex-col overflow-hidden rounded-xl border border-ink/15 bg-white shadow-[0_30px_70px_-30px_rgba(11,18,34,0.55)]"
      >
        <div className="flex items-center gap-2 border-b border-ink/10 px-4">
          <Search aria-hidden="true" className="h-4 w-4 shrink-0 text-gray-400" />
          <input
            type="search"
            role="combobox"
            aria-expanded={listed.length > 0}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={listed.length > 0 ? `${ids}-hit-${active}` : undefined}
            aria-label="Search the docs"
            placeholder="Search the docs"
            autoComplete="off"
            spellCheck={false}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={onKeyDown}
            className="min-w-0 flex-1 !border-0 !bg-transparent !px-0 py-4 text-base !shadow-none outline-none [&::-webkit-search-cancel-button]:hidden"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close search"
            className="rounded-full p-1.5 text-gray-400 hover:bg-paper hover:text-ink"
          >
            <X aria-hidden="true" className="h-4 w-4" />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {q === '' ? (
            <p className="px-5 py-8 text-center text-sm text-gray-500">Search the guides by title, heading or text.</p>
          ) : listed.length === 0 ? (
            <p className="px-5 py-8 text-center text-sm text-gray-500" role="status">
              No results for "{q}". Try fewer words, or browse the guides on the left.
            </p>
          ) : (
            <ul id={listId} role="listbox" aria-label="Results" className="py-2">
              {groups.map((group) => (
                <li key={group.slug} role="presentation">
                  <p
                    id={`${ids}-page-${group.slug}`}
                    className="flex items-center gap-2 px-4 pt-3 pb-1 font-brand text-sm font-bold text-ink"
                  >
                    <FileText aria-hidden="true" className="h-4 w-4 text-gray-400" />
                    {group.pageTitle}
                  </p>
                  <ul role="group" aria-labelledby={`${ids}-page-${group.slug}`}>
                    {group.hits.map((hit) => {
                      const index = listed.indexOf(hit);
                      const selected = index === active;
                      return (
                        <li
                          key={hit.id}
                          id={`${ids}-hit-${index}`}
                          role="option"
                          aria-selected={selected}
                          onMouseMove={() => setActive(index)}
                          onClick={() => open(hit)}
                          className={clsx(
                            'mx-2 cursor-pointer rounded-lg px-3 py-2',
                            selected ? 'bg-paper-deep ring-1 ring-ink/15' : 'hover:bg-paper'
                          )}
                        >
                          <span className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                            <Hash aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-gray-400" />
                            {hit.heading}
                          </span>
                          <span className="mt-0.5 line-clamp-2 block text-sm leading-6 text-gray-600">
                            {snippet(hit.text, hit.terms).map((part, key) =>
                              part.match ? (
                                <mark key={key} className="rounded-sm bg-saffron-soft px-0.5 text-saffron-ink">
                                  {part.text}
                                </mark>
                              ) : (
                                <span key={key}>{part.text}</span>
                              )
                            )}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </div>

        <p className="border-t border-ink/10 bg-paper px-4 py-2 font-mono text-[0.7rem] text-gray-500">
          <span aria-hidden="true">↑↓</span> to move · Enter to open · Esc to close
        </p>
      </div>
    </div>
  );
}
