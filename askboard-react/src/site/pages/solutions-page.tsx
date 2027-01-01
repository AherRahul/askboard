/**
 * Solutions `/solutions` (plan 12, 3.13): what changes for a team that moves its reporting here. The words are
 * in content/solutions.ts.
 *
 * Layout, top to bottom:
 * 1. Hero on the dotted board: the H1 with its serif accent and the lead beside it, then Monday's report
 *    before and after, as two tiles pinned on the board (a spreadsheet full of broken totals, an arrow, and a
 *    live board with the ask bar typing a follow-up question).
 * 2. White: the three ways teams arrive, as a ledger (where you start, what today looks like, what changes).
 * 3. Paper: the four jobs teams hand over first, as a bento (two wide tiles with their pictures, two narrow).
 * 4. White: who uses what, as a two-column directory of teams.
 * 5. Paper: the three steps on a numbered timeline.
 * 6. Ink: how it adds up against the usual BI setup, topic by topic, then the real Team price in big numbers.
 * 7. White: the questions, with the heading (and a sales link) held at the left.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { ArrowDown, ArrowRight, Check } from 'lucide-react';
import { ReactElement } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { AskBar, Band, BoardTile, StatRow } from '../components/brand';
import { useTypedQuestions } from '../components/use-typed-questions';
import { MockSketch } from '../components/mocks';
import { FaqSplit, StepTimeline } from '../components/page-blocks';
import {
  Accent,
  ArrowLink,
  ButtonLink,
  CheckList,
  Container,
  Eyebrow,
  PageTitle,
  RichText,
  SectionHeading,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import { PAGES } from '../content/pages';
import { EMAILS } from '../content/site-config';
import { COMPARE, FAQ, HERO, ROUTES, STEPS, TEAMS, USE_CASES } from '../content/solutions';
import { usePageMeta } from '../use-page-meta';

// ── 1. Hero: Monday, before and after ───────────────────────────────────────────────────────────

function MondayBoard(): ReactElement {
  const { index, text, done } = useTypedQuestions(HERO.questions);
  return (
    <div className="mt-14 grid grid-cols-1 items-center gap-4 sm:mt-16 lg:grid-cols-[minmax(0,0.85fr)_3rem_minmax(0,1.25fr)] lg:gap-6">
      {/* before: last week's file, a little crooked on the board */}
      <BoardTile caption={HERO.before.caption} className="bg-paper-deep! lg:-rotate-[1.2deg]">
        <MockSketch name="spreadsheet" flush className="opacity-90" />
        <p className="mt-4 text-sm leading-relaxed text-gray-600">{HERO.before.note}</p>
      </BoardTile>

      <div aria-hidden="true" className="grid place-items-center">
        <span className="grid h-11 w-11 place-items-center rounded-full bg-ink text-white">
          <ArrowDown className="h-5 w-5 lg:hidden" />
          <ArrowRight className="hidden h-5 w-5 lg:block" />
        </span>
      </div>

      {/* after: one live board and the question bar */}
      <BoardTile caption={HERO.after.caption} className="shadow-xl">
        <AskBar text={text} fullQuestion={HERO.questions[index]} done={done} className="shadow-none!" />
        <MockSketch name="dashboard" flush className="mt-3" />
        <p className="mt-4 text-sm leading-relaxed text-gray-600">{HERO.after.note}</p>
      </BoardTile>
    </div>
  );
}

function Hero(): ReactElement {
  return (
    <section aria-label="Introduction" className="dot-grid bg-paper pt-12 pb-20 sm:pt-16 sm:pb-28">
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
            <div className="mt-7 flex flex-wrap items-center gap-x-7 gap-y-4">
              <StartFreeButton size="lg" />
              <ArrowLink href={`mailto:${EMAILS.sales}`}>Talk to sales</ArrowLink>
            </div>
            <TrialNote className="mt-4" />
          </div>
        </div>
        <MondayBoard />
      </Container>
    </section>
  );
}

// ── 2. Routes in: the ledger ────────────────────────────────────────────────────────────────────

function Routes(): ReactElement {
  return (
    <Band tone="white" labelledBy="routes">
      <SectionHeading eyebrow={ROUTES.eyebrow} title={ROUTES.title} lead={ROUTES.lead} id="routes" />
      <div className="mt-14">
        {/* column labels, on wide screens only (each row repeats them for phones) */}
        <div
          aria-hidden="true"
          className="hidden grid-cols-[minmax(0,0.75fr)_minmax(0,1fr)_minmax(0,1.2fr)] gap-10 pb-4 font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-gray-500 uppercase lg:grid"
        >
          <span>Starting from</span>
          <span>{ROUTES.todayLabel}</span>
          <span className="text-saffron-ink">{ROUTES.withLabel}</span>
        </div>
        <ol className="border-t border-ink">
          {ROUTES.items.map((route, index) => (
            <li
              key={route.title}
              className="grid gap-5 border-b border-ink/15 py-9 lg:grid-cols-[minmax(0,0.75fr)_minmax(0,1fr)_minmax(0,1.2fr)] lg:gap-10"
            >
              <h3 className="font-brand text-[1.5rem] leading-tight font-semibold text-ink">
                <span aria-hidden="true" className="mb-2 block font-mono text-sm text-gray-400">
                  {String(index + 1).padStart(2, '0')}
                </span>
                {route.title}
              </h3>
              <div className="min-w-0">
                <p className="font-mono text-[0.7rem] font-semibold tracking-[0.16em] text-gray-500 uppercase lg:sr-only">
                  {ROUTES.todayLabel}
                </p>
                <p className="mt-2 text-[1rem] leading-relaxed text-gray-600 lg:mt-0">{route.today}</p>
              </div>
              <div className="min-w-0">
                <p className="font-mono text-[0.7rem] font-semibold tracking-[0.16em] text-saffron-ink uppercase lg:sr-only">
                  {ROUTES.withLabel}
                </p>
                <CheckList items={route.checks} className="mt-3 lg:mt-0" />
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-8 text-[0.9375rem] text-gray-600">
          <RichText text={ROUTES.more} />
        </p>
      </div>
    </Band>
  );
}

// ── 3. First jobs: the bento ────────────────────────────────────────────────────────────────────

function UseCases(): ReactElement {
  return (
    <Band tone="paper" labelledBy="use-cases">
      <SectionHeading eyebrow={USE_CASES.eyebrow} title={USE_CASES.title} lead={USE_CASES.lead} id="use-cases" />
      <ul className="mt-14 grid gap-4 lg:grid-cols-3">
        {USE_CASES.items.map((item) => (
          <BoardTile
            key={item.title}
            as="li"
            className={clsx('p-6 sm:p-8', item.wide && 'lg:col-span-2')}
          >
            <div className={clsx('grid gap-8', item.wide && 'md:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] md:items-center')}>
              <div className="min-w-0">
                <h3 className="font-brand text-[1.4rem] leading-snug font-semibold text-ink">{item.title}</h3>
                <p className="mt-3 text-[0.98rem] leading-relaxed text-gray-600">{item.text}</p>
                <CheckList items={item.checks} className="mt-5" />
                <ArrowLink href={item.link.href} className="mt-6">
                  {item.link.label}
                </ArrowLink>
              </div>
              {item.wide ? (
                <div className="min-w-0 rounded-xl border border-ink/10 bg-paper">
                  <MockSketch name={item.mock} />
                </div>
              ) : null}
            </div>
          </BoardTile>
        ))}
      </ul>
    </Band>
  );
}

// ── 4. Who uses what: the directory ─────────────────────────────────────────────────────────────

function Teams(): ReactElement {
  return (
    <Band tone="white" labelledBy="teams">
      <SectionHeading eyebrow={TEAMS.eyebrow} title={TEAMS.title} lead={TEAMS.lead} id="teams" />
      <ul className="mt-14 grid gap-x-14 lg:grid-cols-2">
        {TEAMS.items.map((team) => (
          <li
            key={team.title}
            className="grid gap-5 border-t border-ink/15 py-8 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]"
          >
            <div className="min-w-0">
              <h3 className="font-brand text-[1.3rem] font-semibold text-ink">{team.title}</h3>
              <p className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">{team.promise}</p>
            </div>
            <CheckList items={team.checks} className="min-w-0 content-start self-start sm:pt-1" />
          </li>
        ))}
      </ul>
    </Band>
  );
}

// ── 5. Three steps ──────────────────────────────────────────────────────────────────────────────

function Steps(): ReactElement {
  return (
    <Band tone="paper" labelledBy="steps">
      <SectionHeading eyebrow={STEPS.eyebrow} title={STEPS.title} lead={STEPS.lead} id="steps" />
      <StepTimeline steps={STEPS.items} className="mt-14" />
      <p className="mt-12 text-[0.9375rem] text-gray-600">
        <RichText text={STEPS.after} />
      </p>
    </Band>
  );
}

// ── 6. How it adds up, on ink ───────────────────────────────────────────────────────────────────

function AddingUp(): ReactElement {
  return (
    <Band tone="ink" id="compare" labelledBy="compare-title" className="dot-grid-dark scroll-mt-16">
      <SectionHeading
        dark
        eyebrow={COMPARE.eyebrow}
        title={
          <>
            {COMPARE.title} <Accent dark>{COMPARE.accent}</Accent>
          </>
        }
        lead={COMPARE.lead}
        id="compare-title"
      />

      {/* the tally: topic, the usual way, ours. Rows, not a tinted table column. */}
      <div className="mt-14" role="list" aria-label={COMPARE.caption}>
        <div
          aria-hidden="true"
          className="hidden grid-cols-[minmax(0,0.7fr)_minmax(0,1fr)_minmax(0,1.25fr)] gap-10 pb-4 font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-white/50 uppercase lg:grid"
        >
          <span>Topic</span>
          <span>{COMPARE.theirsLabel}</span>
          <span className="text-saffron">{PRODUCT_NAME}</span>
        </div>
        {COMPARE.rows.map((row) => (
          <div
            key={row.topic}
            role="listitem"
            className="grid gap-2 border-t border-white/10 py-5 lg:grid-cols-[minmax(0,0.7fr)_minmax(0,1fr)_minmax(0,1.25fr)] lg:gap-10"
          >
            <p className="font-brand text-[1.08rem] font-semibold text-white">{row.topic}</p>
            <p className="text-[0.95rem] leading-relaxed text-white/55">
              <span className="font-mono text-[0.68rem] tracking-[0.14em] uppercase lg:sr-only">
                {COMPARE.theirsLabel}:{' '}
              </span>
              {row.theirs}
            </p>
            <p className="flex gap-2.5 text-[0.95rem] leading-relaxed text-white">
              <Check className="mt-1 h-4 w-4 flex-none text-saffron" strokeWidth={3} aria-hidden="true" />
              <span className="min-w-0">
                <span className="sr-only">{PRODUCT_NAME}: </span>
                {row.ours}
              </span>
            </p>
          </div>
        ))}
      </div>

      {/* the real Team price */}
      <div className="mt-16 rounded-xl border border-white/10 bg-ink-soft p-6 sm:p-10">
        <h3 className="font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-saffron uppercase">
          {COMPARE.price.title}
        </h3>
        <StatRow tone="dark" items={COMPARE.price.items} className="mt-6" />
        <div className="mt-10 flex flex-col gap-5 border-t border-white/10 pt-6 lg:flex-row lg:items-center lg:justify-between">
          <p className="text-sm text-white/60">{COMPARE.price.note}</p>
          <div className="flex flex-wrap gap-x-8 gap-y-3">
            {COMPARE.links.map((link) => (
              <ArrowLink key={link.href} href={link.href} dark>
                {link.label}
              </ArrowLink>
            ))}
          </div>
        </div>
      </div>
    </Band>
  );
}

// ── 7. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions(): ReactElement {
  return (
    <Band tone="white" labelledBy="solutions-faq">
      <FaqSplit
        id="solutions-faq"
        eyebrow="Questions"
        title="Asked before switching"
        lead="The questions teams ask while they weigh a move. Anything else, write to us and a person answers."
        items={FAQ}
      >
        <ButtonLink href={`mailto:${EMAILS.sales}`} variant="outline" icon="mail">
          {EMAILS.sales}
        </ButtonLink>
      </FaqSplit>
    </Band>
  );
}

export default function SolutionsPage(): ReactElement {
  usePageMeta(PAGES.solutions);
  return (
    <>
      <Hero />
      <Routes />
      <UseCases />
      <Teams />
      <Steps />
      <AddingUp />
      <Questions />
    </>
  );
}
