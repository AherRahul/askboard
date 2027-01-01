/**
 * A live board's card (plan 12, 3.17), on the live boards gallery and under "More boards" on each board's page.
 *
 * The picture leads: a preview of the example's real board, rendered by `npm run site:thumbnails`
 * (scripts/example-thumbnails.mjs) into public/site/examples/<slug>.jpg, in a rounded frame. Under it sit the
 * team (with a "Live" mark beside it, never on the picture, where it would hide the first figure), the name, the
 * one-line summary and a round arrow. The whole card is one link, named by the board's name.
 *
 * If the picture is missing, the frame shows a drawn stand-in instead (the board's icon and its headline
 * measures on the dot grid), so a new example still gets a tidy card before its preview is rendered.
 *
 * `feature` is the wide version at the top of the gallery: the picture on the left two thirds, the words beside it.
 */
import clsx from 'clsx';
import { ArrowUpRight } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { EXAMPLE_ICONS, EXAMPLE_PREVIEW_SIZE, examplePreviewSrc, IExample } from '../content/examples';
import { SiteIcon } from './icons';
import { SiteLink } from './primitives';

export function ExampleCard({
  example,
  feature = false,
  headingLevel = 3
}: {
  example: IExample;
  feature?: boolean;
  headingLevel?: 2 | 3;
}): ReactElement {
  const [previewFailed, setPreviewFailed] = useState(false);
  const Heading = headingLevel === 2 ? 'h2' : 'h3';
  return (
    <article
      className={clsx(
        'group relative flex h-full min-w-0 flex-col',
        feature && 'lg:grid lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] lg:items-center lg:gap-12'
      )}
    >
      <div
        className="relative aspect-[16/10] overflow-hidden rounded-xl border border-ink/10 bg-paper shadow-xs transition-shadow group-hover:shadow-lg group-focus-within:shadow-lg"
        aria-hidden="true"
      >
        {/* the drawn stand-in: seen only while the picture loads, or if it is missing */}
        <div className="dot-grid absolute inset-0 flex flex-col justify-between p-5">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-ink text-white">
            <SiteIcon name={EXAMPLE_ICONS[example.slug] ?? 'layout-dashboard'} />
          </span>
          <p className="line-clamp-2 font-mono text-xs font-semibold text-gray-500">{example.answers[0].charts}</p>
        </div>
        {!previewFailed && (
          <img
            src={examplePreviewSrc(example.slug)}
            alt=""
            width={EXAMPLE_PREVIEW_SIZE.width}
            height={EXAMPLE_PREVIEW_SIZE.height}
            loading={feature ? 'eager' : 'lazy'}
            decoding="async"
            onError={() => setPreviewFailed(true)}
            className="absolute inset-0 h-full w-full object-cover object-top transition-transform duration-500 ease-out motion-safe:group-hover:scale-[1.025]"
          />
        )}
      </div>
      <div className={clsx('flex min-w-0 flex-1 items-start justify-between gap-4', feature ? 'mt-6 lg:mt-0' : 'mt-5')}>
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
            <span>{example.category}</span>
            <span className="inline-flex items-center gap-1.5 text-ink">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-green-600" />
              Live
            </span>
          </p>
          <Heading
            className={clsx(
              'mt-2 font-brand font-bold tracking-[-0.015em] text-ink',
              feature ? 'text-[1.9rem] leading-tight sm:text-[2.3rem]' : 'text-[1.3rem] leading-snug'
            )}
          >
            <SiteLink
              href={`/examples/${example.slug}`}
              className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink focus-visible:after:ring-offset-4"
            >
              {example.name}
            </SiteLink>
          </Heading>
          <p className={clsx('mt-2 leading-relaxed text-gray-600', feature ? 'text-[1.0625rem]' : 'text-[0.9375rem]')}>
            {feature ? example.description : example.line}
          </p>
          {feature ? (
            // looks like a button; the heading's link (stretched over the card) is the real target
            <p
              aria-hidden="true"
              className="mt-6 inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-white transition-colors group-hover:bg-saffron group-hover:text-ink"
            >
              Open the board
              <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
            </p>
          ) : null}
        </div>
        {feature ? null : (
          <span
            aria-hidden="true"
            className="grid h-10 w-10 flex-none place-items-center rounded-full border border-ink/15 text-ink transition-colors group-hover:border-ink group-hover:bg-ink group-hover:text-white"
          >
            <ArrowUpRight className="h-4 w-4" />
          </span>
        )}
      </div>
    </article>
  );
}
