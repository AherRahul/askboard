/**
 * One integration as a link tile, for the index's directory and the "related" row of a detail page: the
 * monogram, a mono caption with what it is, the name in the heading face, the one-line summary, and the formats
 * or products a family page covers as small chips. The whole tile is the link; the link's text is the name, so a
 * screen reader hears a short label.
 *
 * Also the site's link and focus styles for these pages: links are ink with a saffron underline, focus rings
 * are ink.
 */
import clsx from 'clsx';
import { ArrowUpRight } from 'lucide-react';
import { ReactElement } from 'react';
import { Link } from 'react-router-dom';
import { IIntegration } from '../content/integrations';
import { IntegrationMark } from './integration-mark';

/** An inline link on the integrations pages (RichText's `linkClassName`, the guide chips' text). */
export const INTEGRATION_LINK =
  'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink';

/** The focus ring for links and buttons on these pages. */
export const INTEGRATION_FOCUS =
  'focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none';

export function IntegrationTile({
  item,
  headingLevel = 3,
  className
}: {
  item: IIntegration;
  headingLevel?: 3 | 4;
  className?: string;
}): ReactElement {
  const Heading = headingLevel === 3 ? 'h3' : 'h4';
  return (
    <div
      className={clsx(
        'group relative flex h-full min-w-0 gap-4 rounded-xl border border-ink/10 bg-white p-4 transition-[border-color,box-shadow] hover:border-ink/25 hover:shadow-md focus-within:ring-2 focus-within:ring-ink sm:p-5',
        className
      )}
    >
      <IntegrationMark item={item} size="sm" />
      <div className="min-w-0 flex-1">
        <p className="font-mono text-[0.66rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">{item.kind}</p>
        <Heading className="mt-1 font-brand text-[1.05rem] leading-snug font-semibold text-pretty text-ink">
          <Link
            to={`/integrations/${item.slug}`}
            className="outline-none after:absolute after:inset-0 after:rounded-xl"
          >
            {item.name}
          </Link>
        </Heading>
        <p className="mt-1.5 text-sm leading-relaxed text-gray-600">{item.summary}</p>
        {item.covers ? (
          <ul className="mt-3 flex flex-wrap gap-1.5" aria-label={`${item.name} covers`}>
            {item.covers.map((cover) => (
              <li key={cover} className="rounded-full bg-paper px-2.5 py-0.5 text-xs font-medium text-gray-700">
                {cover}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      <ArrowUpRight
        className="mt-0.5 h-4 w-4 flex-none text-gray-400 transition-colors group-hover:text-ink"
        aria-hidden="true"
      />
    </div>
  );
}
