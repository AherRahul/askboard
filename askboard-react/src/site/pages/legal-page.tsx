/**
 * The legal pages `/privacy`, `/terms`, `/cookie-policy` and `/dpa` (plan 12, 3.29). The words come from
 * content/legal.ts unchanged; this file only lays them out:
 *
 * 1. The head on paper: the "Legal" kicker, the H1, "Last updated", and a switcher between the four documents
 *    (Privacy, Terms, Cookies and DPA; the current one marked).
 * 2. The document (white): on wide screens a sticky numbered "On this page" column beside the text; narrower,
 *    the folding "On this page" box above it. The numbered sections in the long-text style, then "Back to top".
 *    The cookie policy adds its two tables (cookies, then local storage) under its first section.
 */
import clsx from 'clsx';
import { ReactElement } from 'react';
import { postDate } from '../blog/posts';
import { Container, Eyebrow, RichText, SiteLink } from '../components/primitives';
import { BackToTop, OnThisPage, OnThisPageList, Prose } from '../components/prose';
import { COOKIE_POLICY, COOKIES, DPA, ILegalPage, IStoredItem, LOCAL_STORAGE, PRIVACY, TERMS } from '../content/legal';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

type LegalKey = 'privacy' | 'terms' | 'cookie-policy' | 'dpa';

const CONTENT: Record<LegalKey, { page: ILegalPage; meta: (typeof PAGES)['privacy'] }> = {
  privacy: { page: PRIVACY, meta: PAGES.privacy },
  terms: { page: TERMS, meta: PAGES.terms },
  'cookie-policy': { page: COOKIE_POLICY, meta: PAGES.cookiePolicy },
  dpa: { page: DPA, meta: PAGES.dpa }
};

/** The four documents, in the switcher's order. */
const DOCUMENTS: { key: LegalKey; label: string }[] = [
  { key: 'privacy', label: 'Privacy' },
  { key: 'terms', label: 'Terms' },
  { key: 'cookie-policy', label: 'Cookies' },
  { key: 'dpa', label: 'DPA' }
];

function StoredList({ caption, items }: { caption: string; items: IStoredItem[] }): ReactElement {
  return (
    <div className="mt-5">
      <p className="mb-2! font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
        {caption}
      </p>
      <ul className="my-0! list-none! border-t-2 border-ink pl-0!" aria-label={caption}>
        {items.map((item) => (
          <li
            key={item.name}
            className="my-0! flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-ink/10 py-3"
          >
            <code className="font-mono text-[0.8125rem] font-semibold text-ink">{item.name}</code>
            <span className="min-w-0 flex-1 text-sm text-gray-600">{item.purpose}</span>
            <span className="rounded-full bg-saffron-soft px-2.5 py-0.5 text-xs font-semibold text-saffron-ink">
              {item.kind}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Paragraphs, with consecutive "- " lines drawn as one list. */
function SectionBody({ body }: { body: string[] }): ReactElement {
  const blocks: (string | string[])[] = [];
  for (const line of body) {
    if (line.startsWith('- ')) {
      const last = blocks[blocks.length - 1];
      if (Array.isArray(last)) last.push(line.slice(2));
      else blocks.push([line.slice(2)]);
    } else blocks.push(line);
  }
  return (
    <>
      {blocks.map((block, index) =>
        Array.isArray(block) ? (
          <ul key={index}>
            {block.map((item) => (
              <li key={item}>
                <RichText text={item} />
              </li>
            ))}
          </ul>
        ) : (
          <p key={index}>
            <RichText text={block} />
          </p>
        )
      )}
    </>
  );
}

export default function LegalPage({ page: key }: { page: LegalKey }): ReactElement {
  const { page, meta } = CONTENT[key];
  usePageMeta(meta);
  const anchors = page.sections.map((section) => ({ id: section.id, label: section.title }));
  return (
    <article aria-label={page.title}>
      {/* 1. the head */}
      <header className="bg-paper pt-14 pb-12 sm:pt-20 sm:pb-14">
        <Container>
          <Eyebrow>Legal</Eyebrow>
          <h1 className="mt-5 font-brand text-[2.3rem] leading-[1.04] font-bold tracking-[-0.025em] text-ink sm:text-[3.2rem]">
            {page.title}
          </h1>
          <div className="mt-8 flex flex-wrap items-center justify-between gap-x-8 gap-y-4 border-t border-ink/10 pt-5">
            <p className="text-sm text-gray-600">Last updated: {postDate(meta.updated)}</p>
            <nav aria-label="Legal documents">
              <ul className="inline-flex rounded-full bg-paper-deep p-1">
                {DOCUMENTS.map((document) => {
                  const current = document.key === key;
                  return (
                    <li key={document.key}>
                      <SiteLink
                        href={`/${document.key}`}
                        aria-current={current ? 'page' : undefined}
                        className={clsx(
                          'inline-flex min-h-9 items-center rounded-full px-4 text-sm font-semibold transition-colors',
                          'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
                          current ? 'bg-ink text-white' : 'text-gray-600 hover:text-ink'
                        )}
                      >
                        {document.label}
                      </SiteLink>
                    </li>
                  );
                })}
              </ul>
            </nav>
          </div>
        </Container>
      </header>

      {/* 2. the document */}
      <div className="bg-white py-14 sm:py-20">
        <Container>
          <div className="grid gap-10 lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-16">
            <aside className="hidden lg:block">
              <nav aria-label="On this page" className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-y-auto pb-6">
                <p className="mb-3 font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                  On this page
                </p>
                <OnThisPageList anchors={anchors} />
              </nav>
            </aside>
            <div className="min-w-0">
              <OnThisPage className="mb-10 lg:hidden" anchors={anchors} />
              <Prose>
                <p className="mt-0! text-[1.08rem] text-gray-700">{page.intro}</p>
                {page.sections.map((section) => (
                  <div key={section.id}>
                    <h2 id={section.id} className="scroll-mt-24">
                      {section.title}
                    </h2>
                    <SectionBody body={section.body} />
                    {key === 'cookie-policy' && section.id === 'what-cookies-we-use' ? (
                      <>
                        <StoredList caption="Cookies" items={COOKIES} />
                        <StoredList caption="Local storage" items={LOCAL_STORAGE} />
                      </>
                    ) : null}
                  </div>
                ))}
              </Prose>
              <BackToTop className="mt-12" />
            </div>
          </div>
        </Container>
      </div>
    </article>
  );
}
