/**
 * The website footer, on the ink band with the board's faint dot grid.
 *
 * Top: a closing line in the heading face ("Your data already knows. Ask it.") with the sign-up and live-board
 * buttons. Middle: the logo with a one-line description at the left, then four link columns (Product, Compare,
 * Learn, Company). Bottom: the copyright with the maker's byline ("Askboard by AlgoInsight": the only place the
 * byline appears on the site), the YouTube link when one is set, and the legal links.
 *
 * Phone: the columns become a two-by-two grid; the bottom row stacks.
 */
import { Youtube } from 'lucide-react';
import { ReactElement } from 'react';
import { Link } from 'react-router-dom';
import { PRODUCT_FULL_NAME, PRODUCT_NAME } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { Accent, ButtonLink, Container, StartFreeButton } from '../components/primitives';
import { YOUTUBE_URL } from '../content/site-config';
import { FOOTER_COLUMNS, LEGAL_LINKS } from './navigation';

/** The year the copyright shows: the year this bundle runs in. */
const YEAR = new Date().getFullYear();

function Column({ column }: { column: (typeof FOOTER_COLUMNS)[number] }): ReactElement {
  return (
    <div className="min-w-0">
      <h2 className="font-mono text-[0.7rem] font-semibold tracking-[0.16em] text-white/50 uppercase">
        {column.heading}
      </h2>
      <ul className="mt-4 space-y-2.5">
        {column.links.map((link) => (
          <li key={link.href}>
            <Link
              to={link.href}
              className="text-[0.9375rem] text-white/80 underline-offset-4 hover:text-white hover:underline hover:decoration-saffron"
            >
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SiteFooter(): ReactElement {
  return (
    <footer className="dot-grid-dark bg-ink text-white print:hidden">
      <Container className="pt-20 pb-10 sm:pt-24">
        {/* the closing line */}
        <div className="flex flex-col gap-8 border-b border-white/10 pb-14 lg:flex-row lg:items-end lg:justify-between">
          <p className="max-w-[700px] font-brand text-[2.2rem] leading-[1.05] font-bold tracking-[-0.02em] text-balance sm:text-[3.2rem]">
            Your data already knows. <Accent dark>Ask it.</Accent>
          </p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <StartFreeButton size="lg" variant="white" />
            <ButtonLink href="/examples" variant="ghost-dark" size="lg">
              Open a live board
            </ButtonLink>
          </div>
        </div>

        <div className="grid gap-12 pt-14 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,2.1fr)]">
          <div className="min-w-0">
            <Link to="/" aria-label={`${PRODUCT_NAME} home`} className="inline-block rounded-md">
              <BrandLogo tone="dark" />
            </Link>
            <p className="mt-4 max-w-[300px] text-sm leading-relaxed text-white/60">
              Ask questions of your databases and spreadsheets in plain English, and keep the answers on boards your
              team shares.
            </p>
          </div>
          <nav aria-label="Footer" className="grid grid-cols-2 gap-x-8 gap-y-10 sm:grid-cols-4">
            {FOOTER_COLUMNS.map((column) => (
              <Column key={column.heading} column={column} />
            ))}
          </nav>
        </div>

        <div className="mt-16 flex flex-col gap-4 border-t border-white/10 pt-6 text-sm text-white/55 md:flex-row md:items-center md:justify-between">
          <p>
            © {YEAR} {PRODUCT_FULL_NAME}. All rights reserved.
          </p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <ul className="flex flex-wrap items-center gap-x-6 gap-y-2">
              {LEGAL_LINKS.map((link) => (
                <li key={link.href}>
                  <Link to={link.href} className="hover:text-white">
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
            {YOUTUBE_URL ? (
              <a
                href={YOUTUBE_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-grid h-9 w-9 place-items-center rounded-full border border-white/15 text-white/70 hover:text-white"
              >
                <Youtube className="h-4 w-4" aria-hidden="true" />
                <span className="sr-only">{PRODUCT_NAME} on YouTube (opens in a new tab)</span>
              </a>
            ) : null}
          </div>
        </div>
      </Container>
    </footer>
  );
}
