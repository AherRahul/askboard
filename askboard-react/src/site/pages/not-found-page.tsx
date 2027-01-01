/**
 * The site's Not found page (plan 12, 3.33): any address the site doesn't have, and any example, feature,
 * compare page, post or video that doesn't exist (or isn't published). A client-routed page can't answer
 * with a real 404 status, so it tells search engines not to index it instead.
 *
 * One band on the dot grid: at the left the 404 kicker, the H1 "Page not found", the line under it, the two
 * ways out (home, the docs search) and the site's main places as chips; at the right a pinned tile that runs
 * the address as a query and gets no rows back, the joke in our own data-and-SQL voice.
 */
import { ReactElement } from 'react';
import { useLocation } from 'react-router-dom';
import { BoardTile } from '../components/brand';
import { ButtonLink, Container, Eyebrow, PageTitle, SiteLink } from '../components/primitives';
import { usePageMeta } from '../use-page-meta';

/** The places most people were looking for. */
const PLACES = [
  { label: 'Features', href: '/features' },
  { label: 'Pricing', href: '/pricing' },
  { label: 'Live boards', href: '/examples' },
  { label: 'Docs', href: '/docs' },
  { label: 'Blog', href: '/blog' },
  { label: 'Contact', href: '/contact' }
];

export default function NotFoundPage(): ReactElement {
  const { pathname } = useLocation();
  usePageMeta({
    title: 'Page not found',
    description: "The page you're looking for isn't here. It may have moved.",
    path: pathname,
    noindex: true
  });
  return (
    <section aria-label="Page not found" className="dot-grid bg-paper py-20 sm:py-28">
      <Container>
        <div className="grid gap-12 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-center lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>Error 404</Eyebrow>
            <PageTitle size="md" className="mt-5">
              Page not found
            </PageTitle>
            <p className="mt-6 max-w-[560px] text-[1.125rem] leading-relaxed text-gray-600">
              The page you&apos;re looking for isn&apos;t here. It may have moved.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <ButtonLink href="/" variant="ink" size="lg">
                Go to the home page
              </ButtonLink>
              <ButtonLink href="/docs" variant="outline" size="lg" icon="search">
                Search the docs
              </ButtonLink>
            </div>
            <nav aria-label="Main places" className="mt-10">
              <p className="font-mono text-[0.72rem] tracking-[0.12em] text-gray-500 uppercase">Or try one of these</p>
              <ul className="mt-3 flex flex-wrap gap-2">
                {PLACES.map((place) => (
                  <li key={place.href}>
                    <SiteLink
                      href={place.href}
                      className="inline-flex rounded-full border border-ink/15 bg-white px-3.5 py-1.5 text-[0.9375rem] font-medium text-ink transition-colors hover:border-ink hover:bg-paper-deep"
                    >
                      {place.label}
                    </SiteLink>
                  </li>
                ))}
              </ul>
            </nav>
          </div>

          <BoardTile tone="dark" caption="Query" className="p-6! lg:ml-auto lg:w-full lg:max-w-[460px]">
            <div aria-hidden="true">
              <pre className="no-scrollbar overflow-x-auto pt-1 pb-6 font-mono text-[0.85rem] leading-relaxed whitespace-pre-wrap text-white/85">
                <span className="text-saffron">SELECT</span> *{'\n'}
                <span className="text-saffron">FROM</span> pages{'\n'}
                <span className="text-saffron">WHERE</span> path ={' '}
                <span className="break-all text-green-200">&apos;{pathname}&apos;</span>;
              </pre>
              <div className="flex items-center justify-between gap-3 -mx-6 border-t border-white/10 px-6 py-4 font-mono text-[0.8rem]">
                <span className="text-white/60">Result</span>
                <span className="rounded-full bg-white/10 px-2.5 py-0.5 text-white">0 rows</span>
              </div>
              <p className="-mx-6 -mb-6 border-t border-white/10 px-6 py-5 text-[0.9375rem] leading-relaxed text-white/70">
                No page has that address. Pick one of the pages listed here instead.
              </p>
            </div>
          </BoardTile>
        </div>
      </Container>
    </section>
  );
}
