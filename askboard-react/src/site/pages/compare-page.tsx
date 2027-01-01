/**
 * The compare index `/compare` (plan 12, 3.19), laid out as a scorecard board:
 *
 * 1. Intro on the dot grid: "Pick the right BI tool, even if it isn't us", with our own Team plan pinned beside
 *    it as a price tile (the one side of every scorecard that never changes).
 * 2. The scorecards (white): a pinned tile per tool with its vendor, who should pick us over it, and a link to
 *    the full scorecard. The whole tile is the link.
 * 3. How we write a scorecard (ink): the three rules every page follows (sourced, dated, their strengths first).
 * 4. What each one charges (paper): a price ledger, ours first, then each tool's list price in one line with a
 *    link to its scorecard, where the worked examples are.
 *
 * The page ends on the price ledger: the footer carries the closing call to action.
 */
import { ArrowUpRight, Check } from 'lucide-react';
import { ReactElement } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Band, BoardTile } from '../components/brand';
import { PageIntro } from '../components/page-intro';
import {
  ArrowLink,
  ButtonLink,
  IconFeature,
  SectionHeading,
  SiteLink,
  StartFreeButton
} from '../components/primitives';
import { COMPARE_INDEX, COMPARE_TOOLS } from '../content/compare';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

/** Our Team plan as a pinned tile: the price big, then what it covers. */
function OurPriceTile(): ReactElement {
  const ours = COMPARE_INDEX.ours;
  return (
    <BoardTile caption={ours.caption} className="p-6! sm:p-7! lg:ml-auto lg:max-w-[420px]">
      <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-brand text-[3rem] leading-none font-bold tracking-tight text-ink tabular-nums">
          {ours.price}
        </span>
        <span className="text-[0.95rem] text-gray-600">{ours.per}</span>
      </p>
      <ul className="mt-6 space-y-2.5 border-t border-ink/10 pt-5">
        {ours.lines.map((line) => (
          <li key={line} className="flex gap-3 text-[0.9375rem] leading-snug text-gray-700">
            <Check className="mt-0.5 h-4 w-4 flex-none text-ink" strokeWidth={2.5} aria-hidden="true" />
            <span className="min-w-0">{line}</span>
          </li>
        ))}
      </ul>
      <p className="mt-5 text-xs text-gray-500">{ours.note}</p>
    </BoardTile>
  );
}

export default function ComparePage(): ReactElement {
  usePageMeta(PAGES.compare);
  const ours = COMPARE_INDEX.ours;
  return (
    <>
      <PageIntro
        kicker={COMPARE_INDEX.kicker}
        title={COMPARE_INDEX.title}
        accent={COMPARE_INDEX.accent}
        lead={<p>{COMPARE_INDEX.lead}</p>}
        actions={
          <>
            <ButtonLink href="#scorecards" variant="ink" arrow>
              Open the scorecards
            </ButtonLink>
            <ArrowLink href="/pricing">How our pricing works</ArrowLink>
          </>
        }
        aside={<OurPriceTile />}
      />

      {/* 2. the board of scorecards */}
      <Band tone="white" id="scorecards" labelledBy="compare-board" className="scroll-mt-16">
        <SectionHeading id="compare-board" title={COMPARE_INDEX.boardTitle} lead={COMPARE_INDEX.boardLead} />
        <ol className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {COMPARE_TOOLS.map((tool, index) => (
            <BoardTile
              key={tool.slug}
              as="li"
              caption={`${String(index + 1).padStart(2, '0')} · ${tool.vendor}`}
              className="group flex flex-col p-6! transition-[box-shadow,transform] focus-within:shadow-md hover:shadow-md motion-safe:hover:-translate-y-0.5"
            >
              <h3 className="font-brand leading-tight text-ink">
                <span className="block text-sm font-medium text-gray-500">{PRODUCT_NAME} vs</span>
                <span className="mt-0.5 block text-[1.65rem] font-bold tracking-[-0.015em]">{tool.tool}</span>
              </h3>
              <p className="mt-4 flex-1 text-[0.9375rem] leading-relaxed text-gray-600">{tool.summary}</p>
              <SiteLink
                href={`/compare/${tool.slug}`}
                className="mt-6 inline-flex items-center gap-1.5 self-start text-sm font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-[5px] outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink"
              >
                Read the scorecard<span className="sr-only">: {PRODUCT_NAME} vs {tool.tool}</span>
                <ArrowUpRight
                  className="h-4 w-4 transition-transform motion-safe:group-hover:translate-x-0.5 motion-safe:group-hover:-translate-y-0.5"
                  aria-hidden="true"
                />
              </SiteLink>
            </BoardTile>
          ))}
        </ol>
      </Band>

      {/* 3. how the scorecards are written */}
      <Band tone="ink" labelledBy="compare-method" className="dot-grid-dark">
        <SectionHeading id="compare-method" dark title={COMPARE_INDEX.methodTitle} lead={COMPARE_INDEX.methodLead} />
        <div className="mt-14 grid gap-10 md:grid-cols-3">
          {COMPARE_INDEX.method.map((item) => (
            <IconFeature key={item.title} item={item} dark />
          ))}
        </div>
      </Band>

      {/* 4. the price ledger */}
      <Band tone="paper" labelledBy="compare-prices">
        <SectionHeading
          id="compare-prices"
          eyebrow="Prices"
          title="What each one charges"
          lead="List prices as each vendor publishes them, next to ours. Each scorecard works one example through, team for team."
        />
        <div className="mt-12 border-t-2 border-ink">
          <table className="block w-full border-collapse text-left md:table">
            <caption className="sr-only">How each tool charges, with {PRODUCT_NAME} first</caption>
            <thead className="sr-only">
              <tr>
                <th scope="col">Tool</th>
                <th scope="col">How it charges</th>
                <th scope="col">Scorecard</th>
              </tr>
            </thead>
            <tbody className="block md:table-row-group">
              <tr className="block border-b border-ink/10 py-5 md:table-row md:py-0">
                <th
                  scope="row"
                  className="block pb-1 align-top font-brand text-lg font-bold text-ink md:table-cell md:w-[24%] md:py-6 md:pr-6"
                >
                  <span className="inline-flex items-center gap-2">
                    <span aria-hidden="true" className="h-2 w-2 rounded-full bg-saffron" />
                    {PRODUCT_NAME}
                  </span>
                </th>
                <td className="block align-top text-[0.9375rem] leading-relaxed text-gray-700 md:table-cell md:py-6 md:pr-6">
                  <span className="font-semibold text-ink">
                    {ours.price} {ours.per}
                  </span>
                  , {ours.lines[0]}; {ours.lines[1]}. {ours.note}
                </td>
                <td className="block pt-3 align-top md:table-cell md:w-[16%] md:py-6 md:text-right">
                  <StartFreeButton size="sm" variant="ink" />
                </td>
              </tr>
              {COMPARE_TOOLS.map((tool) => (
                <tr key={tool.slug} className="block border-b border-ink/10 py-5 md:table-row md:py-0">
                  <th
                    scope="row"
                    className="block pb-1 align-top font-brand text-lg font-semibold text-ink md:table-cell md:py-6 md:pr-6"
                  >
                    {tool.tool}
                  </th>
                  <td className="block align-top text-[0.9375rem] leading-relaxed text-gray-700 md:table-cell md:py-6 md:pr-6">
                    {tool.priceLine}.
                  </td>
                  <td className="block pt-3 align-top md:table-cell md:py-6 md:text-right">
                    <ArrowLink href={`/compare/${tool.slug}`}>
                      Scorecard<span className="sr-only">: {tool.tool}</span>
                    </ArrowLink>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-6 max-w-[760px] text-sm leading-relaxed text-gray-500">
          Other vendors&apos; prices as listed on their own pages on the date each scorecard gives, not yet re-checked
          by us. Prices and plans change: check each vendor&apos;s own pages before you decide.
        </p>
      </Band>
    </>
  );
}
