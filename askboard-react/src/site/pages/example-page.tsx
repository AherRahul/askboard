/**
 * A live board `/examples/<slug>` (plan 12, 3.18): one real board on sample data, shown live on the page.
 *
 * 1. The board itself, on the dot grid: the breadcrumb, the H1 ("{name} board", the last word in the serif
 *    accent), the description with "Build yours free", then the live frame across the page.
 * 2. Questions it answers (white): each chart group pinned as a tile with the question it answers.
 * 3. Under the hood (paper): the sample data's columns as a ledger, and how the board was built, step by step,
 *    with the guide for each step.
 * 4. Skip the clicking (ink): questions Ask AI would answer on your own data, as ask-bar pills.
 * 5. More boards (white): the next two boards in the gallery's order.
 *
 * The frame holds the real public board (plan 06's embed page, with the example's fixed link token) in an
 * iframe behind an overlay: until the visitor presses "Explore the live board", scrolling the page can't get
 * caught inside the iframe. "Open full screen" opens the public link page in a new tab.
 *
 * An unknown or unpublished example shows the site's Not found page.
 */
import { ArrowUpRight, ExternalLink, MousePointerClick, Sparkles } from 'lucide-react';
import { ReactElement, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { Band, BoardTile } from '../components/brand';
import { ExampleCard } from '../components/example-card';
import {
  ArrowLink,
  Container,
  Eyebrow,
  PageTitle,
  SectionHeading,
  SiteLink,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import {
  BUILD_GUIDES,
  EXAMPLE_PREVIEW_SIZE,
  EXAMPLES,
  exampleBySlug,
  examplePreviewSrc,
  IExample,
  nextExamples
} from '../content/examples';
import { usePageMeta } from '../use-page-meta';
import NotFoundPage from './not-found-page';

/** The live board in its frame: an ink bar on top, the preview picture until the iframe draws over it. */
function LiveFrame({ example }: { example: IExample }): ReactElement {
  const [live, setLive] = useState(false);
  const frame = useRef<HTMLIFrameElement>(null);

  const explore = (): void => {
    setLive(true);
    // hand the keyboard to the board straight away
    window.setTimeout(() => frame.current?.focus(), 0);
  };

  return (
    <div className="overflow-hidden rounded-xl border border-ink/15 bg-white shadow-xl">
      <div className="flex items-center justify-between gap-3 bg-ink px-4 py-2.5 text-sm text-white sm:px-5">
        <p className="min-w-0 truncate">
          <span className="mr-2.5 inline-block h-2 w-2 rounded-full bg-green-500" aria-hidden="true" />
          <span className="font-semibold">{example.name}</span>
          <span className="text-white/60"> · live, on sample data</span>
        </p>
        <a
          href={`/s/${example.token}`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex flex-none items-center gap-1.5 rounded-full px-2 py-1 font-semibold text-white hover:bg-white/10 focus-visible:ring-2 focus-visible:ring-saffron focus-visible:outline-none"
        >
          <span className="hidden sm:inline">Open full screen</span>
          <span className="sm:hidden">Full screen</span>
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
      </div>
      <div className="relative aspect-[4/3] w-full bg-paper md:aspect-auto md:h-[680px]">
        {/* the board's preview picture, seen until the live board has loaded and drawn over it */}
        <img
          src={examplePreviewSrc(example.slug)}
          alt=""
          aria-hidden="true"
          width={EXAMPLE_PREVIEW_SIZE.width}
          height={EXAMPLE_PREVIEW_SIZE.height}
          className="absolute inset-0 h-full w-full object-cover object-top"
        />
        <iframe
          ref={frame}
          src={`/embed/dashboards/${example.token}`}
          title={`${example.name} board, live, on sample data`}
          loading="lazy"
          className="relative h-full w-full border-0"
          tabIndex={live ? 0 : -1}
        />
        {live ? null : (
          <div className="absolute inset-0 flex items-start justify-center bg-paper/40 pt-[18%] backdrop-blur-[1px] md:pt-40">
            <button
              type="button"
              onClick={explore}
              className="inline-flex items-center gap-2 rounded-full bg-ink px-6 py-3.5 text-[0.9375rem] font-semibold text-white shadow-xl transition-colors hover:bg-ink-soft focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none"
            >
              <MousePointerClick className="h-4 w-4" aria-hidden="true" />
              Explore the live board
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function Example({ example }: { example: IExample }): ReactElement {
  usePageMeta({ title: `${example.name} board`, description: example.meta, path: `/examples/${example.slug}` });
  const more = nextExamples(example);

  return (
    <>
      {/* 1. the board */}
      <section aria-label="Introduction" className="dot-grid bg-paper pt-14 pb-20 sm:pt-20 sm:pb-24">
        <Container>
          <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end lg:gap-16">
            <div className="min-w-0">
              <Eyebrow>
                <SiteLink href="/examples" className="underline-offset-4 hover:underline">
                  Live boards
                </SiteLink>
                <span aria-hidden="true">/</span>
                <span>{example.category}</span>
              </Eyebrow>
              <PageTitle className="mt-5" accent="board">
                {example.name}
              </PageTitle>
              <p className="mt-6 max-w-[760px] text-[1.0625rem] leading-relaxed text-gray-600">{example.description}</p>
            </div>
            <div className="flex flex-col items-start gap-2.5 lg:items-end">
              <StartFreeButton size="lg">Build yours free</StartFreeButton>
              <TrialNote />
            </div>
          </div>
          <div className="mt-12">
            <LiveFrame example={example} />
          </div>
        </Container>
      </section>

      {/* 2. what it answers */}
      <Band tone="white" labelledBy="answers">
        <SectionHeading
          id="answers"
          eyebrow="What it answers"
          title="Questions this board settles"
          lead="Each group of charts on the board is there to answer one question. Hover a chart on the live board to see the numbers behind it."
        />
        <ul className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {example.answers.map((answer) => (
            <BoardTile key={answer.charts} as="li" caption={answer.charts} className="p-6!">
              <p className="font-brand text-[1.2rem] leading-snug font-semibold text-ink">{answer.question}</p>
            </BoardTile>
          ))}
        </ul>
      </Band>

      {/* 3. the data and the build */}
      <Band tone="paper" labelledBy="data">
        <SectionHeading
          id="data"
          eyebrow="Under the hood"
          title="The data, and how the board was built"
          lead={example.dataLine}
        />
        <div className="mt-12 grid gap-14 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16">
          <div className="min-w-0">
            <h3 className="font-brand text-xl font-bold text-ink">The columns</h3>
            <table className="mt-5 w-full border-t-2 border-ink text-left text-[0.9375rem]">
              <caption className="sr-only">The columns of the {example.name} sample data</caption>
              <thead>
                <tr className="border-b border-ink/15">
                  <th
                    scope="col"
                    className="w-[44%] py-3 pr-4 font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase"
                  >
                    Column
                  </th>
                  <th
                    scope="col"
                    className="py-3 font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase"
                  >
                    What it holds
                  </th>
                </tr>
              </thead>
              <tbody>
                {example.columns.map((column) => (
                  <tr key={column.names} className="border-b border-ink/10">
                    <td className="py-3 pr-4 align-top font-mono text-[0.8125rem] break-words text-ink">
                      {column.names}
                    </td>
                    <td className="py-3 align-top text-gray-700">{column.holds}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="min-w-0">
            <h3 className="font-brand text-xl font-bold text-ink">How it was built</h3>
            <ol className="mt-5 space-y-4">
              {example.steps.map((step, index) => (
                <li key={step} className="flex gap-4">
                  <span
                    className="grid h-8 w-8 flex-none place-items-center rounded-full bg-ink font-brand text-sm font-bold text-white"
                    aria-hidden="true"
                  >
                    {index + 1}
                  </span>
                  <span className="min-w-0 pt-1 text-[0.98rem] leading-relaxed text-gray-700">{step}</span>
                </li>
              ))}
            </ol>
            <div className="mt-10 rounded-xl border border-ink/10 bg-white p-5">
              <p className="font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                Guides for each step
              </p>
              <ul className="mt-3 space-y-2">
                {BUILD_GUIDES.map((guide) => (
                  <li key={guide.href}>
                    <SiteLink
                      href={guide.href}
                      className="inline-flex items-start gap-2 text-[0.9375rem] font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink"
                    >
                      <ArrowUpRight className="mt-0.5 h-4 w-4 flex-none" aria-hidden="true" />
                      {guide.label}
                    </SiteLink>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </Band>

      {/* 4. or just ask */}
      <Band tone="ink" labelledBy="just-ask" className="dot-grid-dark">
        <SectionHeading
          id="just-ask"
          dark
          eyebrow="Or just ask"
          title="Skip the clicking. Ask it."
          lead="Point Ask AI at your own data and type questions like these. Each reply comes with the SQL that produced it."
        />
        <ul className="mt-12 grid gap-3 lg:grid-cols-3">
          {example.questions.map((question) => (
            <li
              key={question}
              className="flex min-w-0 items-center gap-3 rounded-full border border-white/12 bg-white/[0.06] py-2 pr-2 pl-5 text-white"
            >
              <Sparkles className="h-4 w-4 flex-none text-saffron" aria-hidden="true" />
              <span className="min-w-0 flex-1 py-1.5 text-[0.95rem] leading-snug">{question}</span>
            </li>
          ))}
        </ul>
        <ArrowLink href="/docs/insight-ai" dark className="mt-10">
          How Ask AI answers
        </ArrowLink>
      </Band>

      {/* 5. more boards */}
      <Band tone="white" labelledBy="more-boards">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeading id="more-boards" align="left" eyebrow="Keep exploring" title="More live boards" />
          <ArrowLink href="/examples">All {EXAMPLES.length} boards</ArrowLink>
        </div>
        <ul className="mt-12 grid gap-x-8 gap-y-14 md:grid-cols-2">
          {more.map((other) => (
            <li key={other.slug} className="min-w-0">
              <ExampleCard example={other} />
            </li>
          ))}
        </ul>
      </Band>
    </>
  );
}

export default function ExamplePage(): ReactElement {
  const { slug } = useParams();
  const example = exampleBySlug(slug);
  return example ? <Example key={example.slug} example={example} /> : <NotFoundPage />;
}
