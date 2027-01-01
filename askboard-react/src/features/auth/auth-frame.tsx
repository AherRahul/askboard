/**
 * The frame around sign-up, sign-in, reset and find (plan 00, 3.1): site header, a hero column (hidden
 * below 1024 px), the form card, and the footer. "Confirm your details" uses only the background.
 *
 * These pages are the website's front door, so they wear the website's look rather than the app's: paper with
 * the dot grid, ink and saffron, the brand heading face and the serif accent, and an ink footer strip. The app's
 * shared form parts (Button, TextField, Checkbox) take the workspace's accent; inside `.dv-auth` (index.css) their
 * colour variables are pinned to the site's ink and paper, so every sign-in screen matches the website even on a
 * workspace that picked another theme, without a second set of components.
 */
import * as MenuPrimitive from '@radix-ui/react-dropdown-menu';
import clsx from 'clsx';
import { ChevronDown, Menu as MenuIcon, ShieldCheck, Sparkles } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { PRODUCT_FULL_NAME, PRODUCT_NAME } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { rootUrl, siteUrl } from '../../shared/hosts';
import { PAGE_FRAME, STABLE_GUTTER } from '../../shared/page-frame';
// the website's heading face, so the header and the hero here read like the site's
import '../../site/site-fonts';

/**
 * The frame's width: the one page frame of the website and docs (shared/page-frame.ts), so the logo, the header's
 * buttons, the hero and the card stand where the website's header and content do, and nothing jumps sideways
 * between a site page and Sign in.
 */
const FRAME_WIDTH = PAGE_FRAME;

// ── Header ──────────────────────────────────────────────────────────────────────────────────────

// The website's header items (site/layout/site-header.tsx): its menus open on the site itself, so here each
// menu label goes to its index page.
const SITE_LINKS: { label: string; href: string; menu?: boolean }[] = [
  { label: 'Features', href: siteUrl('/features'), menu: true },
  { label: 'Live boards', href: siteUrl('/examples') },
  { label: 'Pricing', href: siteUrl('/pricing') },
  { label: 'Docs', href: siteUrl('/docs') },
  { label: 'More', href: siteUrl('/resources'), menu: true }
];

function SiteHeader({ current }: { current: 'login' | 'signup' }): ReactElement {
  return (
    <header className="relative z-10 border-b border-ink/10 bg-paper">
      <div className={clsx(FRAME_WIDTH, 'relative flex h-[4.25rem] items-center gap-6')}>
        <a href={siteUrl('/')} aria-label={`${PRODUCT_NAME} home`} className="min-w-0 flex-none">
          <BrandLogo />
        </a>

        {/* the same type, colours and place as the website's header, so the two read as one header */}
        <nav aria-label="Website" className="hidden items-center gap-0.5 lg:flex">
          {SITE_LINKS.map((link) => (
            <a
              key={link.label}
              href={link.href}
              className="inline-flex items-center gap-1 rounded-full px-3 py-2 text-[0.9375rem] font-medium text-gray-600 hover:text-ink"
            >
              {link.label}
              {link.menu && <ChevronDown className="h-3.5 w-3.5" aria-hidden />}
            </a>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-1.5">
          <a
            href={rootUrl('/login')}
            aria-current={current === 'login' ? 'page' : undefined}
            className={clsx(
              'hidden items-center rounded-full px-4 py-2 text-[0.9375rem] font-semibold lg:inline-flex',
              current === 'login' ? 'bg-ink/[0.07] text-ink' : 'text-ink hover:bg-ink/[0.06]'
            )}
          >
            Sign in
          </a>
          <a
            href={rootUrl('/signup')}
            aria-current={current === 'signup' ? 'page' : undefined}
            className="inline-flex items-center rounded-full bg-ink px-4 py-2 text-sm font-semibold text-white hover:bg-ink-soft lg:px-5"
          >
            Try it free
          </a>

          {/* phone: the website links and "Sign in" move into a menu */}
          <MenuPrimitive.Root>
            <MenuPrimitive.Trigger aria-label="Menu" className="grid h-10 w-10 place-items-center rounded-full text-ink hover:bg-ink/[0.06] lg:hidden">
              <MenuIcon className="h-5 w-5" />
            </MenuPrimitive.Trigger>
            <MenuPrimitive.Portal>
              <MenuPrimitive.Content align="end" sideOffset={8} className="z-50 min-w-[12.5rem] rounded-xl border border-ink/10 bg-white p-1.5 shadow-lg">
                {[...SITE_LINKS, { label: 'Sign in', href: rootUrl('/login') }].map((link) => (
                  <MenuPrimitive.Item key={link.label} asChild>
                    <a href={link.href} className="block rounded-lg px-3 py-2 text-sm font-medium text-ink outline-none data-[highlighted]:bg-paper">
                      {link.label}
                    </a>
                  </MenuPrimitive.Item>
                ))}
              </MenuPrimitive.Content>
            </MenuPrimitive.Portal>
          </MenuPrimitive.Root>
        </div>
      </div>
    </header>
  );
}

// ── Hero column ─────────────────────────────────────────────────────────────────────────────────

function Hero(): ReactElement {
  return (
    <div className="hidden max-w-[33rem] lg:block">
      {/* the website's kicker: a saffron dot, then small mono capitals */}
      <p className="flex items-center gap-2 font-mono text-[0.7rem] font-semibold tracking-[0.16em] text-gray-600 uppercase">
        <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-saffron" />
        {PRODUCT_NAME}
      </p>
      <h1 className="mt-5 font-brand text-[2.6rem] leading-[1.04] font-bold tracking-[-0.03em] text-balance text-ink">
        Boards you can question in{' '}
        {/* the site's accent phrase (site/components/primitives.tsx, Accent): serif italic on the saffron stroke */}
        <span className="marker font-serif text-[1.08em] font-normal tracking-normal italic">plain English.</span>
      </h1>
      <p className="mt-5 text-[1.0625rem] leading-relaxed text-gray-600">
        Bring in a database or a spreadsheet, turn it into boards for your team, ask about it here or from Claude and ChatGPT, and control
        which rows and columns each person sees.
      </p>
      {/* two points as flat rows under a rule, the way the website lists things (not cards) */}
      <ul className="mt-9 border-t-2 border-ink">
        {[
          { icon: Sparkles, title: 'Every answer shows its SQL', text: 'Ask in plain English, here or from Claude and ChatGPT, and see the SQL behind each answer.' },
          { icon: ShieldCheck, title: 'Same rules for people and AI', text: 'Your own roles, row-level rules and hidden columns apply to people and AI in the same way.' }
        ].map(({ icon: Icon, title, text }) => (
          <li key={title} className="flex items-start gap-4 border-b border-ink/10 py-5">
            <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
              <Icon className="h-[1.1rem] w-[1.1rem]" aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block font-brand text-[1.05rem] font-bold text-ink">{title}</span>
              <span className="mt-1 block text-[0.875rem] leading-relaxed text-gray-600">{text}</span>
            </span>
          </li>
        ))}
      </ul>
      <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-2 text-[0.8125rem] text-gray-600">
        <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
          <ShieldCheck className="h-4 w-4 text-saffron-ink" aria-hidden />
          Two-step sign-in
        </span>
        <span>Audit trail</span>
        <span>Encrypted credentials</span>
      </div>
    </div>
  );
}

// ── Footer ──────────────────────────────────────────────────────────────────────────────────────

/** The website footer's bottom row, on ink: the logo and copyright, then the legal and help links. */
function SiteFooter(): ReactElement {
  const links = [
    { label: 'Privacy', href: siteUrl('/privacy') },
    { label: 'Terms', href: siteUrl('/terms') },
    { label: 'Security', href: siteUrl('/security') },
    { label: 'Support', href: siteUrl('/support') },
    { label: 'Contact', href: siteUrl('/contact') }
  ];
  return (
    <footer className="dot-grid-dark bg-ink text-white">
      <div className={clsx(FRAME_WIDTH, 'flex flex-col items-center gap-4 py-6 text-center md:flex-row md:justify-between md:text-left')}>
        <div className="flex flex-col items-center gap-2 md:flex-row md:gap-5">
          <a href={siteUrl('/')} aria-label={`${PRODUCT_NAME} home`}>
            <BrandLogo tone="dark" size="sm" />
          </a>
          <p className="text-[0.8125rem] text-white/60">
            © {new Date().getFullYear()} {PRODUCT_FULL_NAME}. All rights reserved.
          </p>
        </div>
        <nav aria-label="Legal" className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-[0.8125rem] text-white/70">
          {links.map((link) => (
            <a key={link.label} href={link.href} className="rounded-sm hover:text-white focus-visible:ring-2 focus-visible:ring-saffron focus-visible:outline-none">
              {link.label}
            </a>
          ))}
        </nav>
      </div>
    </footer>
  );
}

// ── The frame ───────────────────────────────────────────────────────────────────────────────────

/**
 * The page background: the website's paper with its dot grid. `dv-auth` (index.css) points the app's form colours
 * at ink and paper for everything inside, so pages that use only the background ("Confirm your details") match too.
 */
export function AuthBackground({ children, className }: { children: ReactNode; className?: string }): ReactElement {
  return <div className={clsx('dv-auth dot-grid relative flex-1 bg-paper', className)}>{children}</div>;
}

/** The form card: white on the paper, a fine ink border, a soft long shadow and the site's saffron corner dot. */
export function AuthCard({ children, wide = false }: { children: ReactNode; wide?: boolean }): ReactElement {
  return (
    <div
      id="main"
      tabIndex={-1}
      className={clsx(
        'relative w-full rounded-2xl border border-ink/10 bg-white p-6 shadow-[0_28px_60px_-32px_rgb(11_18_34_/_0.35)] focus:outline-none sm:p-8',
        wide ? 'max-w-[32.5rem]' : 'max-w-[27.875rem]'
      )}
    >
      <span aria-hidden className="absolute top-4 right-4 h-1.5 w-1.5 rounded-full bg-saffron" />
      {children}
    </div>
  );
}

export function CardTitle({ title, subtitle }: { title: ReactNode; subtitle?: ReactNode }): ReactElement {
  return (
    <div className="mb-6">
      <h2 className="font-brand text-[1.75rem] leading-tight font-bold tracking-[-0.02em] text-ink">{title}</h2>
      {subtitle && <p className="mt-1.5 text-[0.9375rem] text-gray-600">{subtitle}</p>}
    </div>
  );
}

/** A line with a word in the middle ("or", "Know the address?"). */
export function Divider({ children }: { children: ReactNode }): ReactElement {
  return (
    <div className="my-5 flex items-center gap-3 text-[0.8125rem] text-gray-500">
      <span className="h-px flex-1 bg-ink/10" />
      {children}
      <span className="h-px flex-1 bg-ink/10" />
    </div>
  );
}

/** A note above a form: paper for information ("Your session ended..."), saffron for good news ("Your password has been changed..."). */
export function Note({ children, tone = 'info' }: { children?: ReactNode; tone?: 'info' | 'success' }): ReactElement | null {
  if (!children) return null;
  return (
    <div
      role="status"
      className={clsx(
        'mb-4 rounded-xl border px-3.5 py-2.5 text-sm',
        tone === 'success' ? 'border-saffron/40 bg-saffron-soft text-saffron-ink' : 'border-ink/10 bg-paper-deep text-ink'
      )}
    >
      {children}
    </div>
  );
}

export default function AuthFrame({ current, children }: { current: 'login' | 'signup'; children: ReactNode }): ReactElement {
  return (
    <div className={clsx(STABLE_GUTTER, 'flex min-h-dvh flex-col bg-paper')}>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow-md">
        Skip to main content
      </a>
      <SiteHeader current={current} />
      <AuthBackground className="flex items-center">
        <div className={clsx(FRAME_WIDTH, 'flex items-center justify-center gap-16 py-10 lg:justify-between lg:py-16')}>
          <Hero />
          {children}
        </div>
      </AuthBackground>
      <SiteFooter />
    </div>
  );
}
