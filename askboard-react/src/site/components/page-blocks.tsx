/**
 * Blocks the product pages share (features, solutions, enterprise, security), built on the site's primitives:
 *
 * - StepTimeline: numbered steps along a rule, each with a big number in the heading face and a saffron pin on
 *   the rule. Three across on wide screens, a stack on phones.
 * - FaqSplit: a questions section with the heading held at the left while the answers scroll at the right
 *   (sticky on wide screens), and room under the heading for a link or a button.
 * - KeyPanel: a small pinned tile of label and value rows, for "this is what it looks like" moments (the values
 *   are examples; the caption says so).
 */
import clsx from 'clsx';
import { ReactElement, ReactNode } from 'react';
import { IFaq, ILink } from '../content/types';
import { Accordion } from './accordion';
import { BoardTile } from './brand';
import { ArrowLink, RichText, SectionHeading } from './primitives';

// ── Step timeline ───────────────────────────────────────────────────────────────────────────────

export interface ITimelineItem {
  /** a short title over the text (optional: some steps are one sentence) */
  title?: string;
  text: string;
  link?: ILink;
}

/** Numbered steps along a rule. Numbers are decorative; screen readers hear "Step 1:" before each one. */
export function StepTimeline({
  steps,
  dark = false,
  surface = 'paper',
  className
}: {
  steps: ITimelineItem[];
  dark?: boolean;
  /** the band it sits on, so the ring around each pin matches it (paper or white; ink when `dark`) */
  surface?: 'paper' | 'white';
  className?: string;
}): ReactElement {
  return (
    <ol className={clsx('grid gap-10 md:grid-cols-3 md:gap-8', className)}>
      {steps.map((step, index) => (
        <li
          key={step.title ?? step.text}
          className={clsx('relative min-w-0 border-t-2 pt-7 md:pr-4', dark ? 'border-white/25' : 'border-ink')}
        >
          {/* the pin on the rule */}
          <span
            aria-hidden="true"
            className={clsx(
              'absolute -top-[7px] left-0 h-3 w-3 rounded-full bg-saffron ring-4',
              dark ? 'ring-ink' : surface === 'white' ? 'ring-white' : 'ring-paper'
            )}
          />
          <span
            aria-hidden="true"
            className={clsx(
              'block font-brand text-[3.6rem] leading-none font-bold tracking-tight tabular-nums sm:text-[4.4rem]',
              dark ? 'text-white' : 'text-ink'
            )}
          >
            {String(index + 1).padStart(2, '0')}
          </span>
          {step.title ? (
            <h3 className={clsx('mt-5 font-brand text-[1.2rem] font-semibold', dark ? 'text-white' : 'text-ink')}>
              <span className="sr-only">Step {index + 1}: </span>
              {step.title}
            </h3>
          ) : null}
          <p
            className={clsx(
              'text-[1rem] leading-relaxed',
              step.title ? 'mt-2' : 'mt-5',
              dark ? 'text-white/70' : 'text-gray-700'
            )}
          >
            {step.title ? null : <span className="sr-only">Step {index + 1}: </span>}
            <RichText text={step.text} />
          </p>
          {step.link ? (
            <ArrowLink href={step.link.href} dark={dark} className="mt-5">
              {step.link.label}
            </ArrowLink>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

// ── Questions, split ────────────────────────────────────────────────────────────────────────────

/**
 * The questions section's inside (the page puts it in a Band): heading at the left, sticky on wide screens,
 * the Accordion at the right. `children` go under the heading (a guide link, a sales button).
 */
export function FaqSplit({
  id,
  eyebrow,
  title,
  lead,
  items,
  children
}: {
  id: string;
  eyebrow?: string;
  title: ReactNode;
  lead?: ReactNode;
  items: IFaq[];
  children?: ReactNode;
}): ReactElement {
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.35fr)] lg:gap-20">
      <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
        <SectionHeading align="left" eyebrow={eyebrow} title={title} lead={lead} id={id} />
        {children ? <div className="mt-7">{children}</div> : null}
      </div>
      <Accordion items={items} className="min-w-0" />
    </div>
  );
}

// ── Key panel ───────────────────────────────────────────────────────────────────────────────────

/** A pinned tile of label and value rows (a definition list). `dark` for ink bands. */
export function KeyPanel({
  caption,
  rows,
  dark = false,
  className
}: {
  caption: ReactNode;
  rows: [string, string][];
  dark?: boolean;
  className?: string;
}): ReactElement {
  return (
    <BoardTile caption={caption} tone={dark ? 'dark' : 'light'} className={clsx('sm:p-7', className)}>
      <dl className={clsx('divide-y', dark ? 'divide-white/10' : 'divide-ink/10')}>
        {rows.map(([label, value]) => (
          <div key={label} className="grid gap-1 py-3.5 first:pt-1 last:pb-0 sm:grid-cols-[9.5rem_minmax(0,1fr)] sm:gap-5">
            <dt
              className={clsx(
                'font-mono text-[0.72rem] font-semibold tracking-[0.12em] uppercase sm:pt-0.5',
                dark ? 'text-saffron' : 'text-gray-500'
              )}
            >
              {label}
            </dt>
            <dd className={clsx('min-w-0 text-[0.98rem] [overflow-wrap:anywhere]', dark ? 'text-white' : 'text-ink')}>
              {value}
            </dd>
          </div>
        ))}
      </dl>
    </BoardTile>
  );
}
