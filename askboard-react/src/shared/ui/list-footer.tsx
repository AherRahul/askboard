/**
 * A list's footer: the "Showing 1-20 of 84" line and the Pager. It sticks to the bottom of the screen while a long
 * list scrolls under it, and its mt-auto keeps it at the bottom of the screen under a short list on pages built
 * with LIST_PAGE and LIST_FILL (src/shared/page-frame.ts).
 *
 * "band" (the default) is a row of its own on the page's grey, with a strip of that grey around it so rows
 * scrolling under it don't show. "card" is the last row inside a card: give the row a solid fill, and the card
 * overflow-clip rather than overflow-hidden, which would stop the row sticking.
 */
import clsx from 'clsx';
import { ReactElement, ReactNode } from 'react';

interface IListFooterProps {
  /** The row's own look: its border, fill, padding and layout. */
  className: string;
  variant?: 'band' | 'card';
  children: ReactNode;
}

const STICK = 'dv-list-footer sticky bottom-0 z-10 mt-auto';

export function ListFooter({ className, variant = 'band', children }: IListFooterProps): ReactElement {
  if (variant === 'card') return <div className={clsx(STICK, className)}>{children}</div>;
  return (
    <div className={clsx(STICK, 'bg-gray-50 pt-4 pb-3')}>
      <div className={className}>{children}</div>
    </div>
  );
}
