/**
 * The website's signature pieces: the things that make an Askboard page look like Askboard.
 *
 * The idea behind them is the product's name: you ask, and the answer lands on a board. So the site draws a
 * faint dot grid (the board), an "ask bar" that types real questions, and answers as tiles pinned on the board.
 *
 * - Accent: the one phrase of a headline set in Instrument Serif italic over a saffron marker stroke.
 * - Band: a full-width section in one of four tones (paper, white, ink, grid).
 * - AskBar: a pill that types example questions one after another, with a caret. Decorative: screen readers get
 *   the current question as plain text instead.
 * - BoardTile: a card pinned on the board (a small saffron pin, a mono caption, the content).
 * - StatRow: big numbers in the heading face, with a line under each.
 * - Drift: a row that drifts sideways forever (questions, connectors); it stands still for reduced motion.
 *
 * Colours and fonts come from src/index.css (paper, ink, saffron, font-brand, font-serif).
 */
import clsx from 'clsx';
import { ArrowUp, Sparkles } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { Container } from './primitives';

// Accent lives with the headings in primitives.tsx (PageTitle uses it); it is re-exported here with the rest.
export { Accent } from './primitives';

// ── Band ────────────────────────────────────────────────────────────────────────────────────────

export type BandTone = 'paper' | 'white' | 'ink' | 'grid';

const BAND_TONES: Record<BandTone, string> = {
  paper: 'bg-paper text-ink',
  white: 'bg-white text-ink',
  ink: 'bg-ink text-white',
  // paper with the board's dot grid
  grid: 'dot-grid bg-paper text-ink'
};

/**
 * A full-width section with the page frame inside. `label` names it for screen readers when it has no heading
 * of its own; otherwise pass `labelledBy` with the heading's id.
 */
export function Band({
  children,
  tone = 'white',
  className,
  inner,
  id,
  label,
  labelledBy
}: {
  children: ReactNode;
  tone?: BandTone;
  className?: string;
  inner?: string;
  id?: string;
  label?: string;
  labelledBy?: string;
}): ReactElement {
  return (
    <section
      id={id}
      aria-label={label}
      aria-labelledby={labelledBy}
      className={clsx(BAND_TONES[tone], 'py-20 sm:py-28', className)}
    >
      <Container className={inner}>{children}</Container>
    </section>
  );
}

// ── Ask bar ─────────────────────────────────────────────────────────────────────────────────────

/**
 * The ask bar: a wide pill with the sparkle, the question being typed, a caret and a round send button.
 * `text` and `done` come from useTypedQuestions (the hero shares them with its board). Purely visual: the
 * sr-only line carries the whole question.
 */
export function AskBar({
  text,
  fullQuestion,
  done,
  tone = 'light',
  className
}: {
  text: string;
  fullQuestion: string;
  done: boolean;
  tone?: 'light' | 'dark';
  className?: string;
}): ReactElement {
  const dark = tone === 'dark';
  return (
    <div
      className={clsx(
        'flex min-w-0 items-center gap-3 rounded-full border py-2 pr-2 pl-5',
        dark ? 'border-white/15 bg-white/[0.06] text-white' : 'border-ink/12 bg-white text-ink shadow-md',
        className
      )}
    >
      <Sparkles className={clsx('h-5 w-5 flex-none', dark ? 'text-saffron' : 'text-saffron-ink')} aria-hidden="true" />
      <p className="sr-only">Example question: {fullQuestion}</p>
      <p aria-hidden="true" className="min-w-0 flex-1 truncate text-[0.98rem] sm:text-[1.06rem]">
        {text}
        <span
          className={clsx(
            'ml-0.5 inline-block h-[1.1em] w-[2px] translate-y-[0.18em] motion-safe:animate-[site-caret_1s_steps(1)_infinite]',
            dark ? 'bg-saffron' : 'bg-ink'
          )}
        />
      </p>
      <span
        aria-hidden="true"
        className={clsx(
          'grid h-10 w-10 flex-none place-items-center rounded-full transition-colors',
          done ? (dark ? 'bg-saffron text-ink' : 'bg-ink text-white') : dark ? 'bg-white/10 text-white/60' : 'bg-paper-deep text-gray-500'
        )}
      >
        <ArrowUp className="h-[1.1rem] w-[1.1rem]" />
      </span>
    </div>
  );
}

// ── Board tiles ─────────────────────────────────────────────────────────────────────────────────

/** A card pinned on the board: a saffron pin, a small mono caption, then the content. */
export function BoardTile({
  caption,
  children,
  className,
  tone = 'light',
  as: Tag = 'div'
}: {
  caption?: ReactNode;
  children: ReactNode;
  className?: string;
  tone?: 'light' | 'dark';
  as?: 'div' | 'li' | 'article';
}): ReactElement {
  const dark = tone === 'dark';
  return (
    <Tag
      className={clsx(
        'relative min-w-0 rounded-xl border p-5',
        dark ? 'border-white/10 bg-ink-soft text-white' : 'border-ink/10 bg-white text-ink shadow-xs',
        className
      )}
    >
      <span aria-hidden="true" className="absolute top-3 right-3 h-2 w-2 rounded-full bg-saffron" />
      {caption ? (
        <p
          className={clsx(
            'pr-5 font-mono text-[0.7rem] font-semibold tracking-[0.12em] uppercase',
            dark ? 'text-white/55' : 'text-gray-500'
          )}
        >
          {caption}
        </p>
      ) : null}
      <div className={clsx(caption && 'mt-3')}>{children}</div>
    </Tag>
  );
}

// ── Numbers ─────────────────────────────────────────────────────────────────────────────────────

export interface IStat {
  value: string;
  label: string;
}

/** Big numbers in a row (two columns on phones), each over a short line. */
export function StatRow({
  items,
  tone = 'light',
  className
}: {
  items: IStat[];
  tone?: 'light' | 'dark';
  className?: string;
}): ReactElement {
  const dark = tone === 'dark';
  return (
    <dl className={clsx('grid grid-cols-2 gap-x-6 gap-y-10 lg:grid-cols-4', className)}>
      {items.map((item) => (
        <div key={item.label} className={clsx('min-w-0 border-t pt-5', dark ? 'border-white/15' : 'border-ink/15')}>
          <dt className="sr-only">{item.label}</dt>
          <dd className="font-brand text-[2.6rem] leading-none font-bold tracking-tight sm:text-[3.2rem]">
            {item.value}
          </dd>
          <dd className={clsx('mt-3 text-[0.95rem] leading-snug', dark ? 'text-white/70' : 'text-gray-600')}>
            {item.label}
          </dd>
        </div>
      ))}
    </dl>
  );
}

// ── Drift ───────────────────────────────────────────────────────────────────────────────────────

/**
 * A row that drifts sideways forever: the items twice in a row, the second copy hidden from screen readers.
 * For reduced motion it stands still and scrolls by hand instead. The edges fade out.
 */
export function Drift({
  children,
  copy,
  seconds = 60,
  reverse = false,
  className,
  label
}: {
  children: ReactNode;
  /** the same items again (rendered hidden from screen readers) */
  copy: ReactNode;
  seconds?: number;
  reverse?: boolean;
  className?: string;
  label: string;
}): ReactElement {
  return (
    <div
      role="group"
      aria-label={label}
      className={clsx(
        'no-scrollbar relative overflow-hidden motion-reduce:overflow-x-auto',
        '[mask-image:linear-gradient(90deg,transparent,#000_8%,#000_92%,transparent)]',
        className
      )}
    >
      <div
        className="flex w-max gap-3 motion-safe:animate-[site-drift_var(--drift)_linear_infinite] hover:[animation-play-state:paused]"
        style={{ ['--drift' as string]: `${seconds}s`, animationDirection: reverse ? 'reverse' : undefined }}
      >
        <div className="flex gap-3">{children}</div>
        <div className="flex gap-3 motion-reduce:hidden" aria-hidden="true">
          {copy}
        </div>
      </div>
    </div>
  );
}
