/**
 * Page buttons for list footers. "numbers" shows previous, each page and next (Query library);
 * "compact" shows previous, the current page, "/ {pages}" and next (Run history).
 * The current page is a filled brand square.
 */
import clsx from 'clsx';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { ReactElement } from 'react';
import { pageItems } from '../utils/paging';

interface IPagerProps {
  page: number;
  pages: number;
  onPage: (page: number) => void;
  mode?: 'numbers' | 'compact';
}

const SQUARE = 'grid h-8 min-w-8 place-items-center rounded-md px-2 text-sm font-semibold';
const EDGE =
  'grid h-8 w-8 place-items-center rounded-md border border-gray-200 bg-white text-gray-600 shadow-xs hover:bg-gray-50 disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-white';

export function Pager({ page, pages, onPage, mode = 'numbers' }: IPagerProps): ReactElement {
  return (
    <nav aria-label="Pages" className="flex items-center gap-1.5">
      <button
        type="button"
        aria-label="Previous page"
        onClick={() => onPage(page - 1)}
        disabled={page <= 1}
        className={EDGE}
      >
        <ChevronLeft className="h-4 w-4" />
      </button>
      {mode === 'compact' ? (
        <>
          <span aria-current="page" className={clsx(SQUARE, 'bg-blue-600 text-white')}>
            {page}
          </span>
          <span className="text-sm text-gray-500">/ {pages}</span>
        </>
      ) : (
        pageItems(page, pages).map((item, index) =>
          item === 'gap' ? (
            <span key={`gap-${index}`} className="px-1 text-sm text-gray-400">
              ...
            </span>
          ) : (
            <button
              key={item}
              type="button"
              onClick={() => onPage(item)}
              aria-current={item === page ? 'page' : undefined}
              className={clsx(SQUARE, item === page ? 'bg-blue-600 text-white' : 'text-gray-700 hover:bg-gray-100')}
            >
              {item}
            </button>
          )
        )
      )}
      <button
        type="button"
        aria-label="Next page"
        onClick={() => onPage(page + 1)}
        disabled={page >= pages}
        className={EDGE}
      >
        <ChevronRight className="h-4 w-4" />
      </button>
    </nav>
  );
}
