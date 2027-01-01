/**
 * The opening band of the inner pages (compare, live boards, blog, videos, resources, about, contact): the
 * kicker, the one H1 with its serif accent phrase, the lead, an optional row of actions, and an optional `aside`
 * that sits beside the text on wide screens (a pinned tile, a price, a filter) and under it on phones.
 *
 * Everything is set left, on the dot-grid board by default. Without an aside the text keeps a readable width
 * instead of stretching across the page.
 */
import clsx from 'clsx';
import { ReactElement, ReactNode } from 'react';
import { Band, BandTone } from './brand';
import { Eyebrow, PageTitle } from './primitives';

export function PageIntro({
  kicker,
  title,
  accent,
  lead,
  actions,
  aside,
  tone = 'grid',
  className,
  asideClassName
}: {
  /** The small mono label over the H1; may hold a link (the breadcrumb on template pages). */
  kicker: ReactNode;
  title: ReactNode;
  /** The phrase after the title, in serif italic over the saffron marker. */
  accent?: ReactNode;
  lead?: ReactNode;
  actions?: ReactNode;
  aside?: ReactNode;
  tone?: BandTone;
  className?: string;
  asideClassName?: string;
}): ReactElement {
  return (
    <Band tone={tone} label="Introduction" className={clsx('pt-14! pb-16! sm:pt-20! sm:pb-24!', className)}>
      <div
        className={clsx(
          'grid gap-12',
          aside ? 'lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-end lg:gap-16' : 'max-w-[860px]'
        )}
      >
        <div className="min-w-0">
          <Eyebrow>{kicker}</Eyebrow>
          <PageTitle className="mt-5" accent={accent}>
            {title}
          </PageTitle>
          {lead ? (
            <div className="mt-6 max-w-[640px] text-[1.125rem] leading-relaxed text-pretty text-gray-600">{lead}</div>
          ) : null}
          {actions ? <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-4">{actions}</div> : null}
        </div>
        {aside ? <div className={clsx('min-w-0', asideClassName)}>{aside}</div> : null}
      </div>
    </Band>
  );
}
