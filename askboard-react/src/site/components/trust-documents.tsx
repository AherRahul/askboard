/**
 * The trust documents (content/trust.ts DOCUMENTS: Privacy, Terms, Cookies, DPA, Security pack, Security) as a
 * list of links, shared by the trust center and the security pack.
 *
 * - `compact`: one line each (the title and an arrow), for a pinned tile beside a headline.
 * - `rows`: an ink icon, the title and its one line, each row one link, in one or two columns between hairlines.
 *
 * `printUrls` adds each document's full address after it, shown only when the page is printed, so a printed copy
 * still says where each document lives.
 */
import clsx from 'clsx';
import { ArrowUpRight } from 'lucide-react';
import { ReactElement } from 'react';
import { siteHref } from '../content/site-config';
import { DOCUMENTS, ITrustDocument } from '../content/trust';
import { SiteIcon } from './icons';
import { SiteLink } from './primitives';

export function TrustDocumentList({
  variant = 'rows',
  columns = 2,
  documents = DOCUMENTS,
  printUrls = false,
  className
}: {
  variant?: 'compact' | 'rows';
  columns?: 1 | 2 | 3;
  documents?: ITrustDocument[];
  printUrls?: boolean;
  className?: string;
}): ReactElement {
  if (variant === 'compact') {
    return (
      <ul className={clsx('divide-y divide-ink/10 border-y border-ink/10', className)}>
        {documents.map((document) => (
          <li key={document.href}>
            <SiteLink
              href={document.href}
              className="group flex items-center gap-3 py-3 text-[0.98rem] font-semibold text-ink outline-none focus-visible:ring-2 focus-visible:ring-ink"
            >
              <SiteIcon name={document.icon} className="h-4 w-4 flex-none text-gray-500 group-hover:text-ink" />
              <span className="min-w-0 flex-1 underline decoration-transparent decoration-2 underline-offset-4 transition-colors group-hover:decoration-saffron">
                {document.title}
              </span>
              <ArrowUpRight className="h-4 w-4 flex-none text-gray-400 group-hover:text-ink" aria-hidden="true" />
            </SiteLink>
          </li>
        ))}
      </ul>
    );
  }
  return (
    <ul
      className={clsx(
        'grid gap-x-12 border-t-2 border-ink',
        columns === 2 && 'md:grid-cols-2',
        columns === 3 && 'md:grid-cols-2 lg:grid-cols-3',
        className
      )}
    >
      {documents.map((document) => (
        <li key={document.href} className="min-w-0 border-b border-ink/12 print:break-inside-avoid">
          <SiteLink
            href={document.href}
            className="group flex items-start gap-4 py-5 outline-none focus-visible:ring-2 focus-visible:ring-ink"
          >
            <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white print:hidden">
              <SiteIcon name={document.icon} className="h-[1.1rem] w-[1.1rem]" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-brand text-[1.1rem] font-bold text-ink underline decoration-transparent decoration-2 underline-offset-4 transition-colors group-hover:decoration-saffron">
                {document.title}
              </span>
              <span className="mt-0.5 block text-[0.9375rem] leading-relaxed text-gray-600">{document.text}</span>
              {printUrls ? (
                <span className="mt-1 hidden font-mono text-xs [overflow-wrap:anywhere] text-gray-600 print:block">
                  {siteHref(document.href)}
                </span>
              ) : null}
            </span>
            <ArrowUpRight
              className="mt-1 h-4 w-4 flex-none text-gray-400 transition-colors group-hover:text-ink print:hidden"
              aria-hidden="true"
            />
          </SiteLink>
        </li>
      ))}
    </ul>
  );
}
