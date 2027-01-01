/**
 * A scorecard `/compare/<tool>` (plan 12, 3.20). It leads with the verdict and the choice, then the money, and
 * only then the detail:
 *
 * 1. Intro on the dot grid: "Askboard vs {Tool}" (the tool in the serif accent), the intro, and the verdict
 *    pinned beside it as an ink tile.
 * 2. Pick one (white): "Pick {Tool} if" and "Pick Askboard if" as two equal lists with an "or" between them.
 * 3. What it costs (paper): their pricing row and, where it gives one, a worked example for a named team; beside
 *    it our Team plan calculator, set to that same team size.
 * 4. Point by point (white): the rest of the rows as a ledger (compare-table.tsx), and the dated facts note.
 * 5. Credit where it's due (paper): what the other tool does well, and how to move over a step at a time.
 * 6. The questions (white).
 * 7. Sources (paper): the vendor's own pages, the trademark note, and the other scorecards.
 *
 * An unknown tool shows the site's Not found page.
 */
import { ReactElement } from 'react';
import { useParams } from 'react-router-dom';
import { PRODUCT_NAME } from '../../shared/brand';
import { Accordion } from '../components/accordion';
import { Band, BoardTile } from '../components/brand';
import { CompareTable } from '../components/compare-table';
import { PageIntro } from '../components/page-intro';
import { PriceCalculator } from '../components/price-calculator';
import {
  ArrowLink,
  CheckList,
  RichText,
  SectionHeading,
  SiteLink,
  StartFreeButton
} from '../components/primitives';
import { COMPARE_TOOLS, compareBySlug, ICompareTool, pricingRow } from '../content/compare';
import { factsNote, trademarkNote } from '../content/compare/notes';
import { usePageMeta } from '../use-page-meta';
import NotFoundPage from './not-found-page';

/** The team size our calculator opens on when the scorecard has no worked example. */
const DEFAULT_TEAM = 10;

/** One of the two "Pick ... if" lists. */
function PickList({ title, items, ours }: { title: string; items: string[]; ours: boolean }): ReactElement {
  return (
    <div className="min-w-0 rounded-xl border border-ink/10 bg-paper p-6 sm:p-8">
      <h3 className="flex items-center gap-2.5 font-brand text-[1.35rem] font-bold text-ink">
        {ours ? <span aria-hidden="true" className="h-2 w-2 flex-none rounded-full bg-saffron" /> : null}
        {title}
      </h3>
      <CheckList items={items} className="mt-6 gap-y-3.5!" />
    </div>
  );
}

function Compare({ tool }: { tool: ICompareTool }): ReactElement {
  usePageMeta({
    title: `${PRODUCT_NAME} vs ${tool.tool}`,
    description: tool.description,
    path: `/compare/${tool.slug}`
  });
  const others = COMPARE_TOOLS.filter((other) => other.slug !== tool.slug);
  const price = pricingRow(tool);
  const detailRows = tool.rows.slice(1);
  const team = tool.costExample?.members ?? DEFAULT_TEAM;

  return (
    <>
      <PageIntro
        kicker={
          <>
            <SiteLink href="/compare" className="underline-offset-4 hover:underline">
              Compare
            </SiteLink>
            <span aria-hidden="true">/</span>
            <span>Scorecard</span>
          </>
        }
        title={`${PRODUCT_NAME} vs`}
        accent={tool.tool}
        lead={<p>{tool.intro}</p>}
        aside={
          <BoardTile tone="dark" caption={`The verdict · who should pick ${PRODUCT_NAME}`} className="p-7! lg:ml-auto lg:max-w-[440px]">
            <p className="font-brand text-[1.3rem] leading-snug font-semibold text-pretty text-white">{tool.summary}</p>
            <p className="mt-5 border-t border-white/10 pt-4 text-sm text-white/65">
              Not you? The next section says when {tool.tool} is the better pick.
            </p>
          </BoardTile>
        }
      />

      {/* 2. the choice */}
      <Band tone="white" labelledBy="pick-one">
        <SectionHeading
          id="pick-one"
          eyebrow="Pick one"
          title="Which list sounds like your team?"
          lead={`Both tools build dashboards. They are made for different teams, and the honest answer is sometimes ${tool.tool}.`}
        />
        <div className="relative mt-12 grid gap-5 md:grid-cols-2 md:gap-10">
          <PickList title={`Pick ${tool.tool} if`} items={tool.fitsTheirs} ours={false} />
          <span
            aria-hidden="true"
            className="mx-auto -my-2 grid h-11 w-11 place-items-center rounded-full border border-ink/10 bg-white font-serif text-xl text-ink italic md:absolute md:top-1/2 md:left-1/2 md:my-0 md:-translate-x-1/2 md:-translate-y-1/2"
          >
            or
          </span>
          <PickList title={`Pick ${PRODUCT_NAME} if`} items={tool.fitsOurs} ours />
        </div>
      </Band>

      {/* 3. the money */}
      <Band tone="paper" labelledBy="what-it-costs">
        <SectionHeading
          id="what-it-costs"
          eyebrow="Price"
          title="What it costs"
          lead={`${tool.tool}'s published prices, next to ours. Ours are the same for everyone, and anyone who just views a shared link or an embed costs nothing.`}
        />
        <div className="mt-12 grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start lg:gap-12">
          <div className="min-w-0">
            <div className="border-t-2 border-ink pt-5">
              <p className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                {tool.tool} · {price.topic}
              </p>
              <p className="mt-3 text-[1.05rem] leading-relaxed text-gray-700">
                <RichText text={price.theirs} />
              </p>
            </div>
            {tool.costExample ? (
              <div className="mt-8 border-t border-ink/15 pt-5">
                <p className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                  Worked example · {tool.costExample.members} people
                </p>
                <p className="mt-3 font-brand text-[1.3rem] leading-snug font-semibold text-ink">
                  {tool.costExample.theirs}
                </p>
                <p className="mt-2 text-sm text-gray-500">
                  Worked out from {tool.tool}&apos;s pricing above. Our calculator opens on the same{' '}
                  {tool.costExample.members} people.
                </p>
              </div>
            ) : null}
            <div className="mt-8 border-t border-ink/15 pt-5">
              <p className="inline-flex items-center gap-2 font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-saffron" />
                {PRODUCT_NAME} · {price.topic}
              </p>
              <p className="mt-3 text-[1.05rem] leading-relaxed text-gray-700">
                <RichText text={price.ours} />
              </p>
            </div>
          </div>
          <div className="min-w-0">
            <PriceCalculator key={tool.slug} initialMembers={team} />
            <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
              <StartFreeButton variant="ink" />
              <ArrowLink href="/pricing">See every plan</ArrowLink>
            </div>
          </div>
        </div>
      </Band>

      {/* 4. the detail */}
      <Band tone="white" labelledBy="point-by-point">
        <SectionHeading
          id="point-by-point"
          eyebrow="The ledger"
          title="Point by point"
          lead="The rest of the comparison, one topic per row. Every fact about the other side comes from the sources at the foot of the page."
        />
        <CompareTable
          className="mt-12"
          caption={`${PRODUCT_NAME} and ${tool.tool} compared`}
          rows={detailRows}
          theirsLabel={tool.tool}
          oursLabel={PRODUCT_NAME}
        />
        <p className="mt-5 text-sm text-gray-500">{factsNote(tool.tool, tool.checkedOn)}</p>
      </Band>

      {/* 5. fair's fair */}
      <Band tone="paper" labelledBy="their-strengths">
        <div className="grid gap-14 lg:grid-cols-2 lg:gap-16">
          <div className="min-w-0">
            <SectionHeading
              id="their-strengths"
              align="left"
              eyebrow="Credit where it's due"
              title={`What ${tool.tool} does well`}
            />
            <ol className="mt-8 space-y-4">
              {tool.strong.map((point, index) => (
                <li key={point} className="flex gap-4 border-t border-ink/10 pt-4">
                  <span className="w-7 flex-none font-brand text-lg font-bold text-gray-400 tabular-nums" aria-hidden="true">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <span className="min-w-0 text-[1rem] leading-relaxed text-gray-700">{point}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="min-w-0">
            <SectionHeading align="left" eyebrow="Switching" title={`Moving over from ${tool.tool}`} level={2} />
            <p className="mt-8 border-t border-ink/10 pt-4 text-[1rem] leading-relaxed text-gray-700">{tool.moving}</p>
            <ArrowLink href="/docs/quickstart" className="mt-6">
              Follow the quickstart guide
            </ArrowLink>
          </div>
        </div>
      </Band>

      {/* 6. questions */}
      <Band tone="white" labelledBy="compare-faq">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-16">
          <SectionHeading
            id="compare-faq"
            align="left"
            eyebrow="Questions"
            title={`${PRODUCT_NAME} vs ${tool.tool}: what people ask`}
          />
          <Accordion items={tool.faq} className="min-w-0" />
        </div>
      </Band>

      {/* 7. sources, the trademark note, and the other scorecards */}
      <Band tone="paper" labelledBy="sources" className="py-16! sm:py-20!">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:gap-16">
          <div className="min-w-0">
            <h2 id="sources" className="font-brand text-2xl font-bold text-ink">
              Sources
            </h2>
            <ol className="mt-5 space-y-2.5">
              {tool.sources.map((source, index) => (
                <li key={source.href} className="flex gap-3 text-[0.9375rem]">
                  <span className="w-5 flex-none font-mono text-sm text-gray-500 tabular-nums" aria-hidden="true">
                    {index + 1}.
                  </span>
                  <SiteLink
                    href={source.href}
                    newTab
                    nofollow
                    className="min-w-0 font-semibold break-words text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink"
                  >
                    {source.label}
                  </SiteLink>
                </li>
              ))}
            </ol>
            <p className="mt-6 text-sm leading-relaxed text-gray-500">{trademarkNote(tool.marks, tool.vendorLegal)}</p>
          </div>
          <nav aria-label="Other comparisons" className="min-w-0">
            <h2 className="font-brand text-2xl font-bold text-ink">Other scorecards</h2>
            <ul className="mt-5 flex flex-wrap gap-2">
              {others.map((other) => (
                <li key={other.slug}>
                  <SiteLink
                    href={`/compare/${other.slug}`}
                    className="inline-flex min-h-10 items-center rounded-full border border-ink/15 bg-white px-4 py-2 text-sm font-semibold text-ink transition-colors hover:border-ink/40 focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
                  >
                    vs {other.tool}
                  </SiteLink>
                </li>
              ))}
            </ul>
            <ArrowLink href="/compare" className="mt-6">
              All scorecards
            </ArrowLink>
          </nav>
        </div>
      </Band>
    </>
  );
}

export default function CompareToolPage(): ReactElement {
  const { tool: slug } = useParams();
  const tool = compareBySlug(slug);
  return tool ? <Compare key={tool.slug} tool={tool} /> : <NotFoundPage />;
}
