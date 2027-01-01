/**
 * The live boards gallery `/examples` (plan 12, 3.17): every published example, each a real board on sample
 * data that anyone can open. Laid out as a gallery, not a grid of equal cards:
 *
 * 1. Intro on the dot grid: "Real boards you can click around in", with a quick count of what is on offer.
 * 2. The gallery (white): team filter pills (All, Sales, Finance, ...), then the first board of the selection as a
 *    wide feature with its big preview, and the rest three across. The filter is a row of toggle buttons
 *    (aria-pressed); the count under it says how many boards show.
 * 3. Rather ask than click? (ink): the questions the boards answer, drifting past in two rows (still for reduced
 *    motion), and a link to Ask AI.
 * 4. Made with the steps you would use (paper): the build guides as a numbered list.
 */
import clsx from 'clsx';
import { Sparkles } from 'lucide-react';
import { ReactElement, useMemo, useState } from 'react';
import { Band, Drift } from '../components/brand';
import { ExampleCard } from '../components/example-card';
import { PageIntro } from '../components/page-intro';
import { ArrowLink, Container, SectionHeading, SiteLink, StartFreeButton } from '../components/primitives';
import { BUILD_GUIDES, EXAMPLE_TEAMS, EXAMPLES, EXAMPLES_INDEX } from '../content/examples';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

const ALL = 'All';

/** One question as a pill on the ink band. */
function QuestionPill({ text }: { text: string }): ReactElement {
  return (
    <span className="inline-flex flex-none items-center gap-2.5 rounded-full border border-white/12 bg-white/[0.06] px-5 py-3 text-[0.95rem] whitespace-nowrap text-white/90">
      <Sparkles className="h-4 w-4 flex-none text-saffron" aria-hidden="true" />
      {text}
    </span>
  );
}

export default function ExamplesPage(): ReactElement {
  usePageMeta(PAGES.examples);
  const [team, setTeam] = useState(ALL);
  const shown = useMemo(
    () => (team === ALL ? EXAMPLES : EXAMPLES.filter((example) => example.category === team)),
    [team]
  );
  const [feature, ...rest] = shown;

  // every board's questions, split over two drifting rows
  const questions = EXAMPLES.flatMap((example) => example.questions);
  const half = Math.ceil(questions.length / 2);
  const rows = [questions.slice(0, half), questions.slice(half)];

  return (
    <>
      <PageIntro
        kicker={EXAMPLES_INDEX.kicker}
        title={EXAMPLES_INDEX.title}
        accent={EXAMPLES_INDEX.accent}
        lead={<p>{EXAMPLES_INDEX.lead}</p>}
        actions={
          <dl className="flex flex-wrap gap-x-10 gap-y-4">
            {[
              { value: String(EXAMPLES.length), label: 'live boards' },
              {
                value: String(EXAMPLES.reduce((sum, example) => sum + example.answers.length, 0)),
                label: 'questions they answer'
              },
              { value: '0', label: 'sign-ups needed' }
            ].map((stat) => (
              <div key={stat.label} className="min-w-0 border-l-2 border-saffron pl-4">
                <dt className="sr-only">{stat.label}</dt>
                <dd className="font-brand text-[2.2rem] leading-none font-bold text-ink tabular-nums">{stat.value}</dd>
                <dd className="mt-1.5 text-sm text-gray-600">{stat.label}</dd>
              </div>
            ))}
          </dl>
        }
      />

      {/* 2. the gallery */}
      <Band tone="white" labelledBy="example-gallery">
        <SectionHeading id="example-gallery" title={EXAMPLES_INDEX.galleryTitle} lead={EXAMPLES_INDEX.galleryLead} />
        <div
          role="group"
          aria-label="Show boards for"
          className="no-scrollbar -mx-5 mt-10 flex gap-2 overflow-x-auto px-5 py-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0"
        >
          {[ALL, ...EXAMPLE_TEAMS].map((option) => {
            const active = option === team;
            return (
              <button
                key={option}
                type="button"
                aria-pressed={active}
                onClick={() => setTeam(option)}
                className={clsx(
                  'inline-flex min-h-10 flex-none items-center rounded-full border px-4 text-sm font-semibold whitespace-nowrap transition-colors',
                  'focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none',
                  active ? 'border-ink bg-ink text-white' : 'border-ink/15 bg-white text-ink hover:border-ink/40'
                )}
              >
                {option === ALL ? `All boards` : option}
              </button>
            );
          })}
        </div>
        <p className="mt-4 text-sm text-gray-500" aria-live="polite">
          {shown.length === EXAMPLES.length
            ? `Showing all ${EXAMPLES.length} boards`
            : `Showing ${shown.length} of ${EXAMPLES.length} boards: ${team}`}
        </p>

        {feature ? (
          <div className="mt-10">
            <ExampleCard key={feature.slug} example={feature} feature />
          </div>
        ) : null}
        {rest.length > 0 ? (
          <ul className="mt-16 grid gap-x-8 gap-y-14 sm:grid-cols-2 lg:grid-cols-3">
            {rest.map((example) => (
              <li key={example.slug} className="min-w-0">
                <ExampleCard example={example} />
              </li>
            ))}
          </ul>
        ) : null}
      </Band>

      {/* 3. the questions, drifting */}
      <Band tone="ink" labelledBy="example-ask" className="dot-grid-dark overflow-hidden" inner="max-w-none px-0!">
        <Container>
          <SectionHeading id="example-ask" dark title={EXAMPLES_INDEX.askTitle} lead={EXAMPLES_INDEX.askLead} />
        </Container>
        <div className="mt-12 space-y-3">
          {rows.map((row, index) => (
            <Drift
              key={index}
              label={index === 0 ? 'Questions the boards answer' : 'More questions the boards answer'}
              seconds={70 + index * 15}
              reverse={index === 1}
              copy={row.map((question) => (
                <QuestionPill key={question} text={question} />
              ))}
            >
              {row.map((question) => (
                <QuestionPill key={question} text={question} />
              ))}
            </Drift>
          ))}
        </div>
        <Container className="mt-12 flex flex-wrap items-center gap-x-6 gap-y-4">
          <StartFreeButton variant="white">Ask your own data</StartFreeButton>
          <ArrowLink href="/docs/insight-ai" dark>
            How Ask AI answers
          </ArrowLink>
        </Container>
      </Band>

      {/* 4. how they were built */}
      <Band tone="paper" labelledBy="example-build">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:gap-16">
          <SectionHeading
            id="example-build"
            align="left"
            title={EXAMPLES_INDEX.buildTitle}
            lead={EXAMPLES_INDEX.buildLead}
          />
          <ol className="min-w-0 border-t-2 border-ink">
            {BUILD_GUIDES.map((guide, index) => (
              <li key={guide.href} className="border-b border-ink/10">
                <SiteLink
                  href={guide.href}
                  className="group flex items-center gap-5 py-4 text-[1rem] font-semibold text-ink outline-none focus-visible:bg-white focus-visible:ring-2 focus-visible:ring-ink"
                >
                  <span aria-hidden="true" className="w-8 flex-none font-mono text-sm font-medium text-gray-500">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <span className="min-w-0 flex-1 underline-offset-4 group-hover:underline">{guide.label}</span>
                </SiteLink>
              </li>
            ))}
          </ol>
        </div>
      </Band>
    </>
  );
}
