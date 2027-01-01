/**
 * The small building blocks every site page is made of: the page width, sections, the kicker label and
 * section heading, buttons and links, the trial note, check lists, icon features, cards, and inline rich text.
 *
 * They wear the website's own look (src/index.css): warm paper and white bands with an occasional ink band,
 * Bricolage Grotesque headings with one serif-italic accent phrase (brand.tsx, Accent), headings set left with
 * the lead beside them, pill buttons in cobalt or ink, ink icon tiles, and saffron for small marks. The app's
 * cobalt stays the action colour, so the site and the product still read as one brand.
 */
import clsx from 'clsx';
import { ArrowRight, Check } from 'lucide-react';
import { ComponentPropsWithoutRef, ReactElement, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { rootUrl } from '../../shared/hosts';
import { FRAME_MAX_WIDTH, FRAME_PADDING } from '../../shared/page-frame';
import { IconName, IIconItem } from '../content/types';
import { SiteIcon } from './icons';

// ── Width and sections ──────────────────────────────────────────────────────────────────────────

/** A class list that sets its own max width (a page's narrower column). */
const OWN_WIDTH = /(^|\s)max-w-/;

/**
 * The page width: about 1200 px of content, with side padding that shrinks on phones. A page that wants a
 * narrower column passes its own `max-w-[...]`, which then replaces the default: with two max-w classes on one
 * element the stylesheet's order decides (Tailwind puts the larger arbitrary value last), so the narrower one
 * used to lose and every "narrow" column was 1264 px wide.
 */
export function Container({ children, className }: { children: ReactNode; className?: string }): ReactElement {
  // the shared page frame (shared/page-frame.ts), so content lines up with the header's logo and buttons
  const width = className && OWN_WIDTH.test(className) ? null : FRAME_MAX_WIDTH;
  return <div className={clsx('mx-auto w-full', FRAME_PADDING, width, className)}>{children}</div>;
}

type Tone = 'white' | 'tint' | 'paper' | 'ink' | 'grid';

const TONES: Record<Tone, string> = {
  white: 'bg-white',
  // the warm paper band that alternates with white ones ("tint" is its older name)
  tint: 'bg-paper',
  paper: 'bg-paper',
  // the dark band, for one or two moments of emphasis on a page
  ink: 'bg-ink text-white',
  // paper with the board's dot grid
  grid: 'dot-grid bg-paper'
};

/** A full-width band with the page width inside. Pages alternate paper and white, with the odd ink band. */
export function Section({
  children,
  tone = 'white',
  className,
  inner,
  id,
  labelledBy
}: {
  children: ReactNode;
  tone?: Tone;
  className?: string;
  inner?: string;
  id?: string;
  labelledBy?: string;
}): ReactElement {
  return (
    <section id={id} aria-labelledby={labelledBy} className={clsx(TONES[tone], 'py-20 sm:py-24', className)}>
      <Container className={inner}>{children}</Container>
    </section>
  );
}

// ── Headings ────────────────────────────────────────────────────────────────────────────────────

/**
 * The serif-italic phrase in a headline, with the saffron marker stroke under it (index.css, `marker`). `dark`
 * for ink bands: there the half-clear stroke turns muddy, so the phrase is set in saffron instead.
 */
export function Accent({
  children,
  className,
  dark = false
}: {
  children: ReactNode;
  className?: string;
  dark?: boolean;
}): ReactElement {
  return (
    <span
      className={clsx(
        'font-serif text-[1.08em] font-normal tracking-normal italic',
        dark ? 'text-saffron' : 'marker',
        className
      )}
    >
      {children}
    </span>
  );
}

/**
 * The kicker over a heading: small mono capitals after a saffron dot ("PRICING", "HOW IT WORKS"). `dark` for
 * ink bands.
 */
export function Eyebrow({
  children,
  className,
  dark = false
}: {
  children: ReactNode;
  className?: string;
  dark?: boolean;
}): ReactElement {
  return (
    <p
      className={clsx(
        'inline-flex items-center gap-2 font-mono text-[0.72rem] font-semibold tracking-[0.16em] uppercase',
        dark ? 'text-white/70' : 'text-gray-600',
        className
      )}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 flex-none rounded-full bg-saffron" />
      {children}
    </p>
  );
}

const TITLE_SIZES = {
  // the home hero
  lg: 'text-[2.6rem] sm:text-[3.6rem] lg:text-[4.6rem]',
  // most page heroes
  md: 'text-[2.3rem] sm:text-[3rem] lg:text-[3.7rem]',
  // legal pages, status, not found
  sm: 'text-[2.1rem] sm:text-[2.7rem]'
};

/**
 * The page's one H1, in the heading face. `accent` is the phrase that follows, set in serif italic over the
 * saffron marker (brand.tsx, Accent); `size` is lg for the home hero, md for other heroes, sm for the plain text
 * pages. `dark` for a hero on an ink band.
 */
export function PageTitle({
  children,
  accent,
  className,
  size = 'md',
  dark = false
}: {
  children: ReactNode;
  accent?: ReactNode;
  className?: string;
  size?: keyof typeof TITLE_SIZES;
  dark?: boolean;
}): ReactElement {
  return (
    <h1
      className={clsx(
        // balanced lines: a headline never ends on one stranded word
        'font-brand leading-[1.02] font-bold tracking-[-0.025em] text-balance',
        dark ? 'text-white' : 'text-ink',
        TITLE_SIZES[size],
        className
      )}
    >
      {children}
      {accent ? (
        <>
          {' '}
          <Accent dark={dark}>{accent}</Accent>
        </>
      ) : null}
    </h1>
  );
}

/**
 * An H2 with its optional kicker and lead paragraph. `split` (the default) sets the title at the left and the
 * lead beside it on wide screens, under it on phones; `left` stacks them in a 720 px column; `center` is kept
 * for the closing call to action only. `id` lets the section name itself for screen readers
 * (aria-labelledby); `dark` is for ink bands.
 */
export function SectionHeading({
  eyebrow,
  title,
  lead,
  align = 'split',
  id,
  className,
  level = 2,
  dark = false
}: {
  eyebrow?: string;
  title: ReactNode;
  lead?: ReactNode;
  align?: 'split' | 'left' | 'center';
  id?: string;
  className?: string;
  level?: 2 | 3;
  dark?: boolean;
}): ReactElement {
  const Heading = level === 2 ? 'h2' : 'h3';
  const split = align === 'split' && Boolean(lead);
  const heading = (
    <Heading
      id={id}
      className={clsx(
        'font-brand font-bold tracking-[-0.02em] text-balance',
        dark ? 'text-white' : 'text-ink',
        level === 2 ? 'text-[2rem] leading-[1.06] sm:text-[2.75rem]' : 'text-[1.6rem] leading-tight',
        eyebrow && 'mt-4'
      )}
    >
      {title}
    </Heading>
  );
  const leadText = lead ? (
    <p
      className={clsx(
        'text-[1.0625rem] leading-relaxed text-pretty',
        dark ? 'text-white/70' : 'text-gray-600',
        !split && 'mt-4'
      )}
    >
      {lead}
    </p>
  ) : null;

  if (split) {
    return (
      <div className={clsx('grid gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-end lg:gap-16', className)}>
        <div className="min-w-0">
          {eyebrow ? <Eyebrow dark={dark}>{eyebrow}</Eyebrow> : null}
          {heading}
        </div>
        <div className="min-w-0 lg:pb-1.5">{leadText}</div>
      </div>
    );
  }
  return (
    <div className={clsx(align === 'center' ? 'mx-auto text-center' : 'text-left', 'max-w-[720px]', className)}>
      {eyebrow ? <Eyebrow dark={dark}>{eyebrow}</Eyebrow> : null}
      {heading}
      {leadText}
    </div>
  );
}

// ── Links ───────────────────────────────────────────────────────────────────────────────────────

/** True for an address that leaves the site (another host or scheme). */
function isExternal(href: string): boolean {
  return /^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith('//');
}

/**
 * A link that knows where it goes: site and docs paths stay in the client router; mail links and other hosts
 * are plain anchors; `newTab` opens another site in a new tab, never passing the page on (noopener).
 */
export function SiteLink({
  href,
  children,
  className,
  newTab = false,
  nofollow = false,
  ...rest
}: {
  href: string;
  children: ReactNode;
  className?: string;
  newTab?: boolean;
  nofollow?: boolean;
} & Omit<ComponentPropsWithoutRef<'a'>, 'href'>): ReactElement {
  if (!isExternal(href) && !href.startsWith('#')) {
    return (
      <Link to={href} className={className} {...rest}>
        {children}
      </Link>
    );
  }
  return (
    <a
      href={href}
      className={className}
      target={newTab ? '_blank' : undefined}
      rel={newTab ? (nofollow ? 'noopener nofollow' : 'noopener noreferrer') : undefined}
      {...rest}
    >
      {children}
      {newTab ? <span className="sr-only"> (opens in a new tab)</span> : null}
    </a>
  );
}

const LINK_RE = /\[([^\]]+)\]\(([^)\s]+)\)/g;

/** Text with inline "[label](href)" links, as the content files write them. */
export function RichText({ text, linkClassName }: { text: string; linkClassName?: string }): ReactElement {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(LINK_RE)) {
    const at = match.index ?? 0;
    if (at > last) parts.push(text.slice(last, at));
    const href = match[2];
    parts.push(
      <SiteLink
        key={at}
        href={href}
        newTab={/^https?:/.test(href)}
        className={linkClassName ?? 'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink'}
      >
        {match[1]}
      </SiteLink>
    );
    last = at + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}

// ── Buttons ─────────────────────────────────────────────────────────────────────────────────────

type Variant = 'primary' | 'ink' | 'outline' | 'text' | 'white' | 'ghost-dark';
type Size = 'md' | 'lg' | 'sm';

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-ink text-white shadow-sm hover:bg-ink-soft',
  ink: 'bg-ink text-white hover:bg-ink-soft',
  outline: 'border border-ink/15 bg-white text-ink hover:border-ink/35',
  text: 'text-ink underline decoration-saffron decoration-2 underline-offset-4 hover:decoration-ink',
  white: 'bg-white text-ink hover:bg-paper',
  'ghost-dark': 'border border-white/25 text-white hover:bg-white/10'
};

const SIZES: Record<Size, string> = {
  sm: 'px-4 py-2 text-sm',
  md: 'px-5 py-2.5 text-[0.9375rem]',
  lg: 'px-6 py-3.5 text-base'
};

/** A pill link that looks like a button. `arrow` adds an arrow that nudges right on hover. */
export function ButtonLink({
  href,
  children,
  variant = 'primary',
  size = 'md',
  arrow = false,
  icon,
  className,
  newTab = false
}: {
  href: string;
  children: ReactNode;
  variant?: Variant;
  size?: Size;
  arrow?: boolean;
  icon?: IconName;
  className?: string;
  newTab?: boolean;
}): ReactElement {
  return (
    <SiteLink
      href={href}
      newTab={newTab}
      className={clsx(
        'group/button inline-flex items-center justify-center gap-2 rounded-full font-semibold whitespace-nowrap transition-colors',
        'focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:outline-none',
        // on ink bands (the white and ghost buttons) an ink ring would vanish, so those get a saffron one
        variant === 'white' || variant === 'ghost-dark'
          ? 'focus-visible:ring-saffron focus-visible:ring-offset-ink'
          : 'focus-visible:ring-ink',
        variant !== 'text' && SIZES[size],
        VARIANTS[variant],
        className
      )}
    >
      {icon ? <SiteIcon name={icon} className="h-4 w-4" /> : null}
      {children}
      {arrow ? (
        <ArrowRight
          className="h-4 w-4 transition-transform motion-safe:group-hover/button:translate-x-0.5"
          aria-hidden="true"
        />
      ) : null}
    </SiteLink>
  );
}

/** The label of the sign-up button everywhere on the site. */
export const START_FREE_LABEL = 'Try it free';

/** The sign-up button: sign-up lives on the root app host. */
export function StartFreeButton({
  variant = 'primary',
  size = 'md',
  className,
  arrow = true,
  children = START_FREE_LABEL
}: {
  variant?: Variant;
  size?: Size;
  className?: string;
  arrow?: boolean;
  children?: ReactNode;
}): ReactElement {
  return (
    <ButtonLink href={rootUrl('/signup')} variant={variant} size={size} arrow={arrow} className={className}>
      {children}
    </ButtonLink>
  );
}

/** The grey line under a sign-up button. */
export function TrialNote({ children, className }: { children?: ReactNode; className?: string }): ReactElement {
  return (
    <p className={clsx('text-sm text-gray-500', className)}>
      {children ?? 'Free for 14 days. No card needed.'}
    </p>
  );
}

/** A text link with an arrow and a saffron underline ("How it works ->"). `dark` for ink bands. */
export function ArrowLink({
  href,
  children,
  className,
  dark = false
}: {
  href: string;
  children: ReactNode;
  className?: string;
  dark?: boolean;
}): ReactElement {
  return (
    <SiteLink
      href={href}
      className={clsx(
        'group/arrow inline-flex items-center gap-1.5 text-sm font-semibold underline decoration-saffron decoration-2 underline-offset-[5px] transition-colors',
        dark ? 'text-white hover:decoration-white' : 'text-ink hover:decoration-ink',
        className
      )}
    >
      {children}
      <ArrowRight
        className="h-3.5 w-3.5 transition-transform motion-safe:group-hover/arrow:translate-x-0.5"
        aria-hidden="true"
      />
    </SiteLink>
  );
}

// ── Lists and items ─────────────────────────────────────────────────────────────────────────────

/** Rows of a ticked dot + text, in one, two or three columns. Items may carry inline links. */
export function CheckList({
  items,
  columns = 1,
  className,
  tone = 'default'
}: {
  items: string[];
  columns?: 1 | 2 | 3;
  className?: string;
  tone?: 'default' | 'dark';
}): ReactElement {
  return (
    <ul
      className={clsx(
        'grid gap-x-8 gap-y-2.5',
        columns === 2 && 'sm:grid-cols-2',
        columns === 3 && 'sm:grid-cols-2 lg:grid-cols-3',
        className
      )}
    >
      {items.map((item) => (
        <li
          key={item}
          className={clsx(
            'flex gap-3 text-[0.9375rem] leading-snug',
            tone === 'dark' ? 'text-white/85' : 'text-gray-700'
          )}
        >
          <span
            aria-hidden="true"
            className={clsx(
              'mt-px grid h-[1.15rem] w-[1.15rem] flex-none place-items-center rounded-full',
              tone === 'dark' ? 'bg-saffron text-ink' : 'bg-ink text-white'
            )}
          >
            <Check className="h-3 w-3" strokeWidth={3} />
          </span>
          <span className="min-w-0">
            <RichText text={item} />
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The ink square that holds an icon (36 or 44 px). `dark` turns it into a faint tile with a saffron icon. */
export function IconTile({
  icon,
  size = 'md',
  dark = false
}: {
  icon: IconName;
  size?: 'sm' | 'md';
  dark?: boolean;
}): ReactElement {
  return (
    <span
      className={clsx(
        'grid flex-none place-items-center rounded-xl',
        dark ? 'bg-white/10 text-saffron' : 'bg-ink text-white',
        size === 'sm' ? 'h-9 w-9' : 'h-11 w-11'
      )}
    >
      <SiteIcon name={icon} className={size === 'sm' ? 'h-4 w-4' : 'h-5 w-5'} />
    </span>
  );
}

/** An icon tile, a title and grey text. `inline` puts the icon beside the text instead of above it. */
export function IconFeature({
  item,
  inline = false,
  headingLevel = 3,
  dark = false
}: {
  item: IIconItem;
  inline?: boolean;
  headingLevel?: 3 | 4;
  dark?: boolean;
}): ReactElement {
  const Heading = headingLevel === 3 ? 'h3' : 'h4';
  return (
    <div className={clsx('min-w-0', inline && 'flex gap-4')}>
      <IconTile icon={item.icon} dark={dark} />
      <div className={clsx('min-w-0', !inline && 'mt-5')}>
        <Heading className={clsx('font-brand text-[1.1rem] font-semibold', dark ? 'text-white' : 'text-ink')}>
          {item.title}
        </Heading>
        <p className={clsx('mt-1.5 text-[0.9375rem] leading-relaxed', dark ? 'text-white/65' : 'text-gray-600')}>
          <RichText text={item.text} />
        </p>
      </div>
    </div>
  );
}

// ── Cards ───────────────────────────────────────────────────────────────────────────────────────

/** White, 20 px radius, a faint ink border. */
export function Card({
  children,
  className,
  as: Tag = 'div'
}: {
  children: ReactNode;
  className?: string;
  as?: 'div' | 'article' | 'li';
}): ReactElement {
  return <Tag className={clsx('rounded-xl border border-ink/10 bg-white p-6', className)}>{children}</Tag>;
}

/**
 * A card that is one link: the whole card is the target and lifts on hover. The link's text is the card's
 * title, so a screen reader hears a short name, not the whole card.
 */
export function LinkCard({
  href,
  title,
  children,
  className,
  titleClassName,
  headingLevel = 3,
  before
}: {
  href: string;
  title: ReactNode;
  children?: ReactNode;
  className?: string;
  titleClassName?: string;
  headingLevel?: 2 | 3;
  before?: ReactNode;
}): ReactElement {
  const Heading = headingLevel === 2 ? 'h2' : 'h3';
  return (
    <div
      className={clsx(
        'group relative flex min-w-0 flex-col rounded-xl border border-ink/10 bg-white p-6 transition-[box-shadow,transform] hover:shadow-md focus-within:shadow-md motion-safe:hover:-translate-y-0.5',
        className
      )}
    >
      {before}
      <Heading className={clsx('font-brand font-semibold text-ink', titleClassName ?? 'text-lg')}>
        <SiteLink
          href={href}
          className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink"
        >
          {title}
        </SiteLink>
      </Heading>
      {children}
    </div>
  );
}
