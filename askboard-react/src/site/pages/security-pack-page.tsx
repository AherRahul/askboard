/**
 * Security pack `/security/pack`: the answers a customer's security review asks for, on one page that prints
 * well. The answers are in content/security-pack.ts, where each section notes the server code it was checked
 * against.
 *
 * Layout, top to bottom:
 * 1. The head on paper: the kicker, the H1 with its serif accent and the lead, "Print or save as PDF" and a link
 *    to the trust center; beside them a panel saying what this document is (product, operator, last update,
 *    security contact).
 * 2. The document on white: on wide screens a sticky numbered contents column beside the sections; narrower,
 *    the folding "On this page" box above them. Each section is a numbered heading over question and answer
 *    rows (the question at the left, the answer at the right; stacked on phones). Then the related documents,
 *    and where the current version lives.
 *
 * Printing (Tailwind `print:` variants on this page only): the buttons, the contents and the icons drop out,
 * paper bands turn white, rows don't split across pages, and each document link prints its full address. The
 * site's header and footer need `print:hidden` in their own files to leave the printout.
 */
import { Printer } from 'lucide-react';
import { ReactElement } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { postDate } from '../blog/posts';
import { KeyPanel } from '../components/page-blocks';
import { ArrowLink, Container, Eyebrow, PageTitle, RichText } from '../components/primitives';
import { OnThisPage, OnThisPageList } from '../components/prose';
import { TrustDocumentList } from '../components/trust-documents';
import { PAGES } from '../content/pages';
import { HERO, IPackSection, SECTIONS } from '../content/security-pack';
import { EMAILS, LEGAL, siteHref } from '../content/site-config';
import { DOCUMENTS } from '../content/trust';
import { usePageMeta } from '../use-page-meta';

/** The related documents: every trust document except this one. */
const RELATED = DOCUMENTS.filter((document) => document.href !== PAGES.securityPack.path);

const LINK_CLASS =
  'font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink print:no-underline';

function Section({ section, index }: { section: IPackSection; index: number }): ReactElement {
  return (
    <section
      id={section.id}
      aria-labelledby={`${section.id}-title`}
      className="scroll-mt-24 pt-12 first:pt-0 print:pt-8"
    >
      <h2
        id={`${section.id}-title`}
        className="flex items-baseline gap-3 font-brand text-[1.45rem] leading-snug font-bold tracking-[-0.01em] text-ink print:break-after-avoid print:text-[1.2rem]"
      >
        <span className="font-mono text-[0.8rem] font-semibold tracking-[0.1em] text-saffron-ink">
          {String(index + 1).padStart(2, '0')}
        </span>
        {section.title}
      </h2>
      <dl className="mt-4 border-t-2 border-ink">
        {section.rows.map((row) => (
          <div
            key={row.label}
            className="grid gap-1.5 border-b border-ink/12 py-4 sm:grid-cols-[12.5rem_minmax(0,1fr)] sm:gap-8 print:break-inside-avoid print:py-2.5"
          >
            <dt className="text-[0.95rem] font-semibold text-ink">{row.label}</dt>
            <dd className="min-w-0 text-[0.98rem] leading-relaxed text-gray-700 print:text-[0.9rem]">
              <RichText text={row.text} linkClassName={LINK_CLASS} />
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function SecurityPackPage(): ReactElement {
  usePageMeta(PAGES.securityPack);
  const anchors = [
    ...SECTIONS.map((section, index) => ({ id: section.id, label: `${index + 1}. ${section.title}` })),
    { id: 'related-documents', label: `${SECTIONS.length + 1}. Related documents` }
  ];

  return (
    <article aria-label={PAGES.securityPack.title}>
      {/* 1. the head */}
      <header className="bg-paper pt-14 pb-14 sm:pt-20 sm:pb-16 print:bg-white print:pt-0 print:pb-6">
        <Container>
          <div className="grid gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
            <div className="min-w-0">
              <Eyebrow>{HERO.kicker}</Eyebrow>
              <PageTitle className="mt-5 print:text-[2rem]" accent={HERO.accent}>
                {HERO.title}
              </PageTitle>
              <p className="mt-6 max-w-[620px] text-[1.125rem] leading-relaxed text-pretty text-gray-600 print:text-[0.95rem]">
                {HERO.lead}
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-4 print:hidden">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-2 rounded-full bg-ink px-6 py-3.5 text-base font-semibold text-white transition-colors hover:bg-ink-soft focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none"
                >
                  <Printer className="h-4 w-4" aria-hidden="true" />
                  {HERO.print}
                </button>
                <ArrowLink href="/trust">Trust center</ArrowLink>
                <ArrowLink href="/security">Security overview</ArrowLink>
              </div>
            </div>
            <KeyPanel
              caption="About this document"
              className="print:shadow-none"
              rows={[
                ['Product', PRODUCT_NAME],
                ['Operator', LEGAL.operator],
                ['Updated', postDate(PAGES.securityPack.updated)],
                ['Security contact', EMAILS.security]
              ]}
            />
          </div>
        </Container>
      </header>

      {/* 2. the document */}
      <div className="bg-white py-14 sm:py-20 print:py-4">
        <Container>
          <div className="grid gap-10 lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-16">
            <aside className="hidden lg:block print:hidden">
              <nav aria-label="On this page" className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-y-auto pb-6">
                <p className="mb-3 font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                  {HERO.contentsTitle}
                </p>
                <OnThisPageList anchors={anchors} />
              </nav>
            </aside>
            <div className="min-w-0 max-w-[860px]">
              <OnThisPage className="mb-12 lg:hidden print:hidden" anchors={anchors} />
              {SECTIONS.map((section, index) => (
                <Section key={section.id} section={section} index={index} />
              ))}

              <section
                id="related-documents"
                aria-labelledby="related-documents-title"
                className="scroll-mt-24 pt-12 print:break-inside-avoid print:pt-8"
              >
                <h2
                  id="related-documents-title"
                  className="flex items-baseline gap-3 font-brand text-[1.45rem] leading-snug font-bold tracking-[-0.01em] text-ink print:text-[1.2rem]"
                >
                  <span className="font-mono text-[0.8rem] font-semibold tracking-[0.1em] text-saffron-ink">
                    {String(SECTIONS.length + 1).padStart(2, '0')}
                  </span>
                  Related documents
                </h2>
                <TrustDocumentList className="mt-4" printUrls documents={RELATED} />
              </section>

              <p className="mt-12 text-sm leading-relaxed [overflow-wrap:anywhere] text-gray-500">
                {HERO.printedFrom}{' '}
                <span className="font-mono text-[0.8125rem] text-gray-700">{siteHref(PAGES.securityPack.path)}</span>.
              </p>
            </div>
          </div>
        </Container>
      </div>
    </article>
  );
}
