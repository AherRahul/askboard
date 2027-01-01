/**
 * A docs article, /docs/<slug> (plan 12, 3.31): the breadcrumb "Docs > {Group}", the H1 and grey lead, the
 * Markdown body, Previous / Next cards in sidebar order, and the footer line with "Last updated" and the support
 * address. On wide screens a sticky "On this page" column lists the H2 and H3 headings, the one being read marked
 * in ink with a saffron bar on its left, with "Back to top" under the list; narrower screens get the site's
 * folding "On this page" box under the lead instead.
 *
 * The breadcrumb is the site's mono kicker (a saffron dot, "DOCS / GROUP") and the H1 is set in the brand face, so
 * an article reads as part of the same site as the marketing pages.
 */
import clsx from 'clsx';
import { ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { OnThisPage } from '../components/prose';
import { EMAILS } from '../content/site-config';
import { Markdown } from '../markdown/markdown';
import { extractHeadings, IHeading } from '../markdown/headings';
import { usePageMeta } from '../use-page-meta';
import { formatUpdated, getDocPage, IDocPage, neighbours } from './docs-content';

/**
 * A heading counts as "being read" once its top is in the upper part of the window: the top 30 %, and never less
 * than the sticky header plus a margin.
 */
function spyOffset(): number {
  return Math.max(120, window.innerHeight * 0.3);
}

/** Pages with more headings than this list only their sections (H2) on the right, like the long Troubleshooting. */
const TOC_ALL_LEVELS_UP_TO = 14;

/** The id of the heading being read: the last one whose top has passed the offset (the last one at the bottom). */
function useScrollSpy(ids: string[]): string | undefined {
  const [active, setActive] = useState<string | undefined>(ids[0]);

  useEffect(() => {
    let frame = 0;
    const measure = (): void => {
      frame = 0;
      let current = ids[0];
      const offset = spyOffset();
      for (const id of ids) {
        const element = document.getElementById(id);
        if (element && element.getBoundingClientRect().top <= offset) current = id;
      }
      const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
      if (atBottom && window.scrollY > 0) current = ids[ids.length - 1];
      setActive(current);
    };
    const onScroll = (): void => {
      if (!frame) frame = window.requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [ids]);

  return active;
}

/** The right-hand "On this page" list (desktop). */
function TableOfContents({ headings }: { headings: IHeading[] }): ReactElement {
  const ids = useMemo(() => headings.map((heading) => heading.id), [headings]);
  const active = useScrollSpy(ids);
  return (
    <nav aria-label="On this page" className="text-sm">
      <p className="mb-3 font-mono text-[0.72rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">On this page</p>
      <ul className="border-l border-ink/10">
        {headings.map((heading) => (
          <li key={heading.id}>
            <a
              href={`#${heading.id}`}
              aria-current={heading.id === active ? 'location' : undefined}
              className={clsx(
                '-ml-px block border-l-2 py-1 leading-snug transition-colors',
                heading.level >= 3 ? 'pl-6' : 'pl-3',
                heading.id === active
                  ? 'border-saffron font-medium text-ink'
                  : 'border-transparent text-gray-500 hover:border-ink/30 hover:text-ink'
              )}
            >
              {heading.text}
            </a>
          </li>
        ))}
      </ul>
      <a href="#top" className="mt-4 inline-flex items-center gap-1.5 text-gray-500 hover:text-ink">
        <ArrowUp aria-hidden="true" className="h-3.5 w-3.5" />
        Back to top
      </a>
    </nav>
  );
}

/** "Previous" and "Next": two cards with the neighbouring pages' titles, in sidebar order. */
function PreviousNext({ slug }: { slug: string }): ReactElement | null {
  const { previous, next } = neighbours(slug);
  if (!previous && !next) return null;
  const card =
    'group flex flex-col gap-1 rounded-xl border border-ink/10 bg-white px-4 py-3 transition-colors hover:border-ink hover:bg-paper';
  return (
    <nav aria-label="Previous and next guides" className="mt-12 grid gap-3 sm:grid-cols-2">
      {previous && (
        <Link to={`/docs/${previous.slug}`} rel="prev" className={card}>
          <span className="inline-flex items-center gap-1 font-mono text-[0.72rem] tracking-[0.1em] text-gray-500 uppercase">
            <ChevronLeft aria-hidden="true" className="h-3.5 w-3.5" />
            Previous
          </span>
          <span className="font-brand font-semibold text-ink">{previous.title}</span>
        </Link>
      )}
      {next && (
        <Link to={`/docs/${next.slug}`} rel="next" className={clsx(card, 'items-end text-right sm:col-start-2')}>
          <span className="inline-flex items-center gap-1 font-mono text-[0.72rem] tracking-[0.1em] text-gray-500 uppercase">
            Next
            <ChevronRight aria-hidden="true" className="h-3.5 w-3.5" />
          </span>
          <span className="font-brand font-semibold text-ink">{next.title}</span>
        </Link>
      )}
    </nav>
  );
}

function Article({ page }: { page: IDocPage }): ReactElement {
  usePageMeta({ title: page.title, description: page.description, path: `/docs/${page.slug}` });
  // the right-hand list: H2 and H3, or only H2 on a page with very many headings
  const headings = useMemo(() => {
    const all = extractHeadings(page.body).filter((heading) => heading.level <= 3);
    return all.length > TOC_ALL_LEVELS_UP_TO ? all.filter((heading) => heading.level === 2) : all;
  }, [page.body]);
  const sections = useMemo(
    () => headings.filter((heading) => heading.level === 2).map((heading) => ({ id: heading.id, label: heading.text })),
    [headings]
  );

  return (
    <div className="flex justify-center gap-12 px-5 pt-8 pb-16 sm:px-8 lg:pr-0 lg:pl-12 lg:pt-12">
      <article className="w-full min-w-0 max-w-[720px]">
        <nav aria-label="Breadcrumb">
          <ol className="flex flex-wrap items-center gap-2 font-mono text-[0.75rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">
            <li className="flex items-center gap-2">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-saffron" />
              <Link to="/docs" className="hover:text-ink hover:underline">
                Docs
              </Link>
            </li>
            <li aria-hidden="true">/</li>
            <li>{page.group}</li>
          </ol>
        </nav>
        <h1 className="mt-4 font-brand text-[2.1rem] leading-[1.08] font-bold tracking-[-0.025em] text-balance text-ink sm:text-[2.6rem]">
          {page.title}
        </h1>
        {page.description && <p className="mt-4 text-lg leading-8 text-gray-600">{page.description}</p>}
        {sections.length > 1 && <OnThisPage anchors={sections} className="mt-6 xl:hidden" />}

        <Markdown source={page.body} className="mt-8" />

        <PreviousNext slug={page.slug} />

        <footer className="mt-10 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t-2 border-ink pt-6 text-sm text-gray-500">
          {page.updated && (
            <p>
              Last updated <time dateTime={page.updated}>{formatUpdated(page.updated)}</time>
            </p>
          )}
          <p>
            Something unclear or out of date? Email{' '}
            <a
              href={`mailto:${EMAILS.support}`}
              className="font-medium text-ink underline decoration-saffron decoration-2 underline-offset-4 hover:decoration-ink"
            >
              {EMAILS.support}
            </a>
          </p>
        </footer>
      </article>

      {headings.length > 0 && (
        <aside className="hidden w-56 shrink-0 xl:block">
          <div className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-y-auto pb-6">
            <TableOfContents headings={headings} />
          </div>
        </aside>
      )}
    </div>
  );
}

/** A slug with no page: a small not-found inside the docs frame, kept out of search engines. */
function MissingPage(): ReactElement {
  usePageMeta({
    title: 'Page not found',
    description: 'This docs page does not exist.',
    path: '/docs',
    noindex: true
  });
  return (
    <div className="px-5 py-16 sm:px-8 lg:pr-0 lg:pl-12">
      <div className="mx-auto max-w-[720px]">
        <h1 className="font-brand text-[2.1rem] font-bold tracking-[-0.025em] text-ink">Page not found</h1>
        <p className="mt-4 text-lg text-gray-600">
          There's no guide at this address. It may have moved: pick one from the guides, or search the docs.
        </p>
        <Link
          to="/docs"
          className="mt-8 inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 font-semibold text-white transition-colors hover:bg-ink-soft"
        >
          Go to the documentation home
        </Link>
      </div>
    </div>
  );
}

export default function DocsArticle(): ReactElement {
  const { slug } = useParams();
  const page = getDocPage(slug);
  // keyed by slug, so moving between pages starts each one fresh (scroll spy, copy buttons)
  return page ? <Article key={page.slug} page={page} /> : <MissingPage />;
}
