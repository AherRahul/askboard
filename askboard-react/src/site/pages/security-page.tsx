/**
 * Security `/security` (plan 12, 3.22): how the product protects an organization's data, calm and plain. The
 * words are in content/security.ts.
 *
 * Layout, top to bottom:
 * 1. Hero on paper: the H1 with its serif accent and the lead beside it, links to the report box, the
 *    security settings guide and the security pack (/security/pack), then four hard facts (AES-256-GCM, Argon2id, read-only sessions, fail safe).
 * 2. Ink: the path every request takes (organization, role and scope, row and column rules, a guarded session,
 *    the audit trail), as five pins on one line; a stack on phones.
 * 3. White: the eight topics. On wide screens a sticky list of the topics sits at the left and the topics read
 *    down the right, each with its number, icon and anchor (#organization-isolation and so on); on phones the
 *    list is a row of chips above them.
 * 4. Paper: the security questions, with the heading held at the left.
 * 5. White: how to report a vulnerability (#report), with the security address and security.txt, and the line
 *    pointing to the security pack, the trust center (/trust) and the enterprise page.
 * The footer then carries the closing call to action.
 */
import { ShieldAlert } from 'lucide-react';
import { ReactElement } from 'react';
import { Band } from '../components/brand';
import { FaqSplit } from '../components/page-blocks';
import {
  Accent,
  ArrowLink,
  ButtonLink,
  Container,
  Eyebrow,
  IconTile,
  PageTitle,
  RichText,
  SectionHeading
} from '../components/primitives';
import { PAGES } from '../content/pages';
import { CLOSING, FAQ, HERO, PATH, REPORT, SPECS, TOPICS, TOPICS_INTRO } from '../content/security';
import { EMAILS } from '../content/site-config';
import { usePageMeta } from '../use-page-meta';

// ── 1. Hero ─────────────────────────────────────────────────────────────────────────────────────

function Hero(): ReactElement {
  return (
    <section aria-label="Introduction" className="bg-paper pt-12 pb-20 sm:pt-16 sm:pb-24">
      <Container>
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>{HERO.eyebrow}</Eyebrow>
            <PageTitle className="mt-5" accent={HERO.accent}>
              {HERO.title}
            </PageTitle>
          </div>
          <div className="min-w-0 lg:pb-2">
            <p className="text-[1.125rem] leading-relaxed text-pretty text-gray-700">{HERO.lead}</p>
            <div className="mt-6 flex flex-wrap gap-x-8 gap-y-3">
              <ArrowLink href="#report">{REPORT.title}</ArrowLink>
              <ArrowLink href="/docs/settings-security">Security settings guide</ArrowLink>
              <ArrowLink href="/security/pack">Security pack for reviews</ArrowLink>
            </div>
          </div>
        </div>
        {/* four facts: the value large in the heading face, the line under it */}
        <dl className="mt-16 grid gap-x-6 gap-y-10 border-t border-ink/15 pt-10 sm:mt-20 sm:grid-cols-2 lg:grid-cols-4">
          {SPECS.map((spec) => (
            <div key={spec.value} className="min-w-0">
              <dt className="font-brand text-[1.85rem] leading-none font-bold tracking-tight text-ink sm:text-[2.1rem]">
                {spec.value}
              </dt>
              <dd className="mt-3 text-[0.95rem] leading-snug text-gray-600">{spec.label}</dd>
            </div>
          ))}
        </dl>
      </Container>
    </section>
  );
}

// ── 2. The path every request takes, on ink ─────────────────────────────────────────────────────

function RequestPath(): ReactElement {
  return (
    <Band tone="ink" labelledBy="request-path" className="dot-grid-dark">
      <SectionHeading
        dark
        eyebrow={PATH.eyebrow}
        title={
          <>
            {PATH.title} <Accent dark>{PATH.accent}</Accent>
          </>
        }
        lead={PATH.lead}
        id="request-path"
      />
      <ol className="relative mt-16 grid gap-8 lg:grid-cols-5 lg:gap-6">
        {/* the line the pins sit on: down the left on phones, across on wide screens */}
        <span aria-hidden="true" className="absolute top-2 bottom-2 left-[5px] w-px bg-white/20 lg:hidden" />
        <span aria-hidden="true" className="absolute top-[5px] right-0 left-0 hidden h-px bg-white/20 lg:block" />
        {PATH.steps.map((step, index) => (
          <li key={step.name} className="relative min-w-0 pl-8 lg:pt-9 lg:pl-0">
            <span
              aria-hidden="true"
              className="absolute top-0.5 left-0 h-[11px] w-[11px] rounded-full bg-saffron ring-4 ring-ink lg:top-0"
            />
            <p className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-saffron uppercase">
              <span className="sr-only">Step </span>
              {String(index + 1).padStart(2, '0')}
            </p>
            <h3 className="mt-2 font-brand text-[1.2rem] font-semibold text-white">{step.name}</h3>
            <p className="mt-2 text-[0.95rem] leading-relaxed text-white/70">{step.text}</p>
          </li>
        ))}
      </ol>
    </Band>
  );
}

// ── 3. The topics ───────────────────────────────────────────────────────────────────────────────

function Topics(): ReactElement {
  return (
    <Band tone="white" labelledBy="topics">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,0.75fr)_minmax(0,1.6fr)] lg:gap-20">
        <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
          <SectionHeading align="left" eyebrow={TOPICS_INTRO.eyebrow} title={TOPICS_INTRO.title} id="topics" />
          <nav aria-label={TOPICS_INTRO.nav} className="mt-8">
            <ol className="flex flex-wrap gap-2 lg:block lg:space-y-0.5">
              {TOPICS.map((topic, index) => (
                <li key={topic.id}>
                  <a
                    href={`#${topic.id}`}
                    className="inline-flex items-center gap-3 rounded-full border border-ink/10 bg-paper px-3.5 py-2 text-sm font-medium text-gray-700 hover:border-ink/30 hover:text-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none lg:flex lg:rounded-lg lg:border-transparent lg:bg-transparent lg:px-3 lg:hover:bg-paper"
                  >
                    <span aria-hidden="true" className="hidden font-mono text-xs text-gray-400 lg:inline">
                      {String(index + 1).padStart(2, '0')}
                    </span>
                    {topic.title}
                  </a>
                </li>
              ))}
            </ol>
          </nav>
        </div>
        <div className="min-w-0 border-t border-ink/15">
          {TOPICS.map((topic, index) => (
            <article
              key={topic.id}
              id={topic.id}
              aria-labelledby={`${topic.id}-title`}
              className="grid scroll-mt-24 gap-5 border-b border-ink/15 py-9 sm:grid-cols-[3rem_minmax(0,1fr)] sm:gap-6"
            >
              <IconTile icon={topic.icon} />
              <div className="min-w-0">
                <p className="font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                  {String(index + 1).padStart(2, '0')}
                </p>
                <h3 id={`${topic.id}-title`} className="mt-1.5 font-brand text-[1.35rem] font-semibold text-ink">
                  {topic.title}
                </h3>
                {topic.paragraphs.map((paragraph) => (
                  <p key={paragraph} className="mt-3 max-w-[680px] text-[1rem] leading-relaxed text-gray-600">
                    {paragraph}
                  </p>
                ))}
              </div>
            </article>
          ))}
        </div>
      </div>
    </Band>
  );
}

// ── 4. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions(): ReactElement {
  return (
    <Band tone="paper" labelledBy="security-faq">
      <FaqSplit
        id="security-faq"
        eyebrow="Questions"
        title="Security questions, answered plainly"
        lead="The ones security reviewers ask first."
        items={FAQ}
      />
    </Band>
  );
}

// ── 5. Report a vulnerability ───────────────────────────────────────────────────────────────────

function Report(): ReactElement {
  return (
    <Band tone="white" labelledBy="report-title">
      <div
        id="report"
        className="grid scroll-mt-24 gap-8 rounded-xl border border-saffron/50 bg-saffron-soft p-6 sm:p-10 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-center lg:gap-16"
      >
        <div className="min-w-0">
          <h2
            id="report-title"
            className="flex items-center gap-3 font-brand text-[1.75rem] leading-tight font-bold text-ink sm:text-[2.1rem]"
          >
            <span className="grid h-11 w-11 flex-none place-items-center rounded-xl bg-ink text-saffron">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
            </span>
            {REPORT.title}
          </h2>
          <p className="mt-4 text-[1.0625rem] leading-relaxed text-gray-700">{REPORT.line}</p>
        </div>
        <div className="min-w-0">
          <ButtonLink href={`mailto:${EMAILS.security}`} variant="ink" size="lg" icon="mail" className="max-w-full">
            <span className="truncate">{EMAILS.security}</span>
          </ButtonLink>
          <p className="mt-4 text-sm text-saffron-ink">
            Our contact details are also in{' '}
            <a
              href="/.well-known/security.txt"
              className="font-mono text-[0.8125rem] font-semibold underline underline-offset-2 hover:text-ink"
            >
              /.well-known/security.txt
            </a>
            .
          </p>
        </div>
      </div>
      <p className="mt-10 text-[0.9375rem] text-gray-600">
        <RichText text={CLOSING} />
      </p>
    </Band>
  );
}

export default function SecurityPage(): ReactElement {
  usePageMeta(PAGES.security);
  return (
    <>
      <Hero />
      <RequestPath />
      <Topics />
      <Questions />
      <Report />
    </>
  );
}
