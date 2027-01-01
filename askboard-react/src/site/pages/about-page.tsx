/**
 * About `/about` (plan 12, 3.26): a short, plain story of why the product exists, told like a note from the
 * people who make it. Nothing here is history we can't stand behind: no dates, no customer names, no numbers
 * beyond what the product does today (content/facts.ts).
 *
 * 1. The note (paper): the H1 at the left; the story at the right, with one line pulled out in the serif.
 * 2. What we hold ourselves to (white): three numbered promises set as an open list, not cards.
 * 3. Where it stands today (ink): what the product does right now, in big numbers.
 * 4. Talk to us (paper): where to write, and where to look first.
 */
import { ReactElement } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Band, StatRow } from '../components/brand';
import { ArrowLink, ButtonLink, Container, Eyebrow, PageTitle, SectionHeading } from '../components/primitives';
import { CHART_TYPE_COUNT, DATABASE_COUNT, MCP_CLIENTS, TRIAL_DAYS } from '../content/facts';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

const PROMISES = [
  {
    title: 'Answers anyone can check',
    text: 'A number nobody can trace is a number nobody should act on. Every answer, whether a chart or an AI reply, can be opened to the query that produced it.'
  },
  {
    title: 'Built for the whole team',
    text: 'The person who asks the question and the analyst who writes the SQL work on the same data, in the same place, under the same rules.'
  },
  {
    title: 'Your data stays yours',
    text: 'Boards read your database where it lives, secrets stay encrypted, and AI runs on your own provider key under your own terms.'
  }
];

const TODAY = [
  { value: String(CHART_TYPE_COUNT), label: 'chart types, drawn in the browser' },
  { value: String(DATABASE_COUNT), label: 'databases and warehouses you can connect' },
  { value: String(MCP_CLIENTS.length), label: 'AI clients with set-up guides, over MCP' },
  { value: `${TRIAL_DAYS} days`, label: 'free, with every feature switched on' }
];

export default function AboutPage(): ReactElement {
  usePageMeta(PAGES.about);
  return (
    <>
      {/* 1. the note */}
      <section aria-label="Introduction" className="bg-paper pt-14 pb-20 sm:pt-20 sm:pb-28">
        <Container className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-20">
          <div className="min-w-0">
            <Eyebrow>About</Eyebrow>
            <PageTitle className="mt-5" accent="Few teams can ask it.">
              Every team has the data.
            </PageTitle>
          </div>
          <div className="min-w-0 space-y-5 text-[1.125rem] leading-relaxed text-gray-700 lg:pt-12">
            <p>
              Most teams already have the data they need. It sits in a database, a warehouse or a folder of
              spreadsheets, and getting a number out of it means waiting for the one person who knows the SQL.
            </p>
            <blockquote className="border-l-2 border-saffron py-1 pl-5 font-serif text-[1.65rem] leading-snug text-ink italic">
              We wanted the question to be the hard part, not the asking.
            </blockquote>
            <p>
              {PRODUCT_NAME} is built to close that gap: connect the data once, let everyone build and read boards, and
              let anyone ask a question in plain English, with answers that show their working and permissions that hold
              everywhere.
            </p>
            <p>
              The name is the idea. You ask; the answer lands on a board your team shares, where anyone can open it to
              the query underneath.
            </p>
          </div>
        </Container>
      </section>

      {/* 2. the promises */}
      <Band tone="white" labelledBy="about-promises">
        <SectionHeading
          id="about-promises"
          eyebrow="What we care about"
          title="Three things we hold ourselves to"
          lead="They decide what we build next, and what we leave out."
        />
        <ol className="mt-14 grid gap-12 md:grid-cols-3 md:gap-10">
          {PROMISES.map((promise, index) => (
            <li key={promise.title} className="min-w-0 border-t-2 border-ink pt-6">
              <span aria-hidden="true" className="font-mono text-sm font-semibold text-gray-500">
                {String(index + 1).padStart(2, '0')}
              </span>
              <h3 className="mt-3 font-brand text-[1.45rem] leading-snug font-bold text-ink">{promise.title}</h3>
              <p className="mt-3 text-[1rem] leading-relaxed text-gray-600">{promise.text}</p>
            </li>
          ))}
        </ol>
      </Band>

      {/* 3. today */}
      <Band tone="ink" labelledBy="about-today" className="dot-grid-dark">
        <SectionHeading
          id="about-today"
          dark
          eyebrow="Today"
          title="Where it stands right now"
          lead="What the product does today, counted from the product itself. Nothing on this list is a plan."
        />
        <StatRow tone="dark" className="mt-14" items={TODAY} />
      </Band>

      {/* 4. talk to us */}
      <Band tone="paper" labelledBy="talk-to-us">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <SectionHeading
            id="talk-to-us"
            align="left"
            eyebrow="Say hello"
            title="Talk to us"
            lead="Questions, feedback, or a team that wants to try it? Write in. A person reads every message."
          />
          <div className="flex flex-wrap items-center gap-x-6 gap-y-4 lg:justify-end">
            <ButtonLink href="/contact" variant="ink" arrow>
              Contact us
            </ButtonLink>
            <ArrowLink href="/features">See what it does</ArrowLink>
          </div>
        </div>
      </Band>
    </>
  );
}
