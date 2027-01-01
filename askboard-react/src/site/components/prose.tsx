/**
 * Long-text pieces (plan 12, 3.11):
 *
 * - `Prose`: the long-text style of the legal pages: 16 px Inter at a 1.7 line height, about 680 px wide, with
 *   section headings in the heading face and links in cobalt.
 * - `OnThisPage`: the folding "On this page" box that lists a page's section anchors (a native <details>, so it
 *   needs no script). `open` starts it open; the legal pages' wide-screen column lists the same anchors without
 *   the box (OnThisPageList).
 * - `BackToTop`: "Back to top", which moves focus to the main area too.
 * - `LogoTile`: a data source with its kind (the home page).
 */
import clsx from 'clsx';
import { ArrowUp, ChevronRight } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { IconName } from '../content/types';
import { SiteIcon } from './icons';

export function Prose({ children, className }: { children: ReactNode; className?: string }): ReactElement {
  return (
    <div
      className={clsx(
        'max-w-[680px] text-base leading-[1.7] text-gray-700',
        '[&_h2]:mt-12 [&_h2]:mb-3 [&_h2]:font-brand [&_h2]:text-[1.5rem] [&_h2]:leading-snug [&_h2]:font-bold [&_h2]:tracking-[-0.01em] [&_h2]:text-ink',
        '[&_h3]:mt-7 [&_h3]:mb-2 [&_h3]:font-brand [&_h3]:text-lg [&_h3]:font-semibold [&_h3]:text-ink',
        '[&_p]:my-3.5 [&_ul]:my-3.5 [&_ul]:list-disc [&_ul]:pl-6 [&_li]:my-1.5 [&_li]:marker:text-gray-400',
        '[&_a]:font-semibold [&_a]:text-ink [&_a]:underline [&_a]:decoration-saffron [&_a]:decoration-2 [&_a]:underline-offset-2 [&_a:hover]:decoration-ink',
        className
      )}
    >
      {children}
    </div>
  );
}

export interface IAnchor {
  id: string;
  label: string;
}

/** The anchors as a plain list (the legal pages' wide-screen column, and the inside of OnThisPage). */
export function OnThisPageList({ anchors, className }: { anchors: IAnchor[]; className?: string }): ReactElement {
  return (
    <ul className={clsx('space-y-0.5 border-l border-ink/10 text-sm', className)}>
      {anchors.map((anchor) => (
        <li key={anchor.id}>
          <a
            href={`#${anchor.id}`}
            className="-ml-px block border-l-2 border-transparent py-1.5 pl-3 leading-snug text-gray-600 transition-colors hover:border-saffron hover:text-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
          >
            {anchor.label}
          </a>
        </li>
      ))}
    </ul>
  );
}

/** A box, closed by default, listing the page's sections. */
export function OnThisPage({
  anchors,
  className,
  open = false
}: {
  anchors: IAnchor[];
  className?: string;
  open?: boolean;
}): ReactElement {
  return (
    <details open={open} className={clsx('group rounded-xl border border-ink/10 bg-white', className)}>
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-xl px-4 py-3 font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-ink uppercase marker:hidden hover:bg-paper [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden="true"
          className="h-3.5 w-3.5 transition-transform group-open:rotate-90 motion-reduce:transition-none"
        />
        On this page
      </summary>
      <nav aria-label="On this page" className="border-t border-ink/10 px-4 py-3">
        <OnThisPageList anchors={anchors} />
      </nav>
    </details>
  );
}

export function BackToTop({ className }: { className?: string }): ReactElement {
  return (
    <a
      href="#top"
      onClick={(event) => {
        // the page's top, without leaving "#top" in the address
        event.preventDefault();
        window.scrollTo({ top: 0 });
        document.getElementById('main')?.focus({ preventScroll: true });
      }}
      className={clsx(
        'inline-flex items-center gap-1.5 text-sm font-semibold text-gray-600 hover:text-ink hover:underline',
        className
      )}
    >
      Back to top <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
    </a>
  );
}

export function LogoTile({ name, kind, icon }: { name: string; kind: string; icon: IconName }): ReactElement {
  return (
    // h-full: tiles in one grid row stay the same height when one name or kind runs to two lines
    <div className="flex h-full min-w-0 items-center gap-3 rounded-xl border border-ink/10 bg-white px-4 py-3.5">
      <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
        <SiteIcon name={icon} className="h-5 w-5" />
      </span>
      <span className="min-w-0">
        <span className="block truncate font-brand text-[0.98rem] font-semibold text-ink">{name}</span>
        <span className="block text-xs text-gray-500">{kind}</span>
      </span>
    </div>
  );
}
