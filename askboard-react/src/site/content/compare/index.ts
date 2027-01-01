/**
 * The compare index `/compare` (plan 12, 3.19) and the six compare pages, in display order.
 *
 * The index is a scorecard board: a tile per tool with the one-line difference and their price, our own Team
 * price beside the headline, and how the pages are written. The words here are the index's framing; every fact
 * about another tool lives in that tool's own file, with its sources.
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import { TRIAL_DAYS } from '../facts';
import { PRICES, priceText, TEAM } from '../prices';
import { LOOKER_STUDIO } from './looker-studio';
import { METABASE } from './metabase';
import { POWER_BI } from './power-bi';
import { SUPERSET } from './superset';
import { TABLEAU } from './tableau';
import { ICompareTool } from './types';
import { ZOHO_ANALYTICS } from './zoho-analytics';

export type { ICompareTool, ICostExample } from './types';

export const COMPARE_TOOLS: ICompareTool[] = [POWER_BI, TABLEAU, METABASE, SUPERSET, LOOKER_STUDIO, ZOHO_ANALYTICS];

export function compareBySlug(slug: string | undefined): ICompareTool | undefined {
  return COMPARE_TOOLS.find((tool) => tool.slug === slug);
}

/** The first row of a compare page is its pricing row ("Pricing", or "Plans and users" for Zoho). */
export function pricingRow(tool: ICompareTool): ICompareTool['rows'][number] {
  return tool.rows[0];
}

export const COMPARE_INDEX = {
  kicker: 'Compare',
  title: 'Pick the right BI tool,',
  accent: "even if it isn't us",
  lead: `Six side-by-side scorecards for the tools small and mid-sized teams most often weigh against us. Each one says where the other tool is the better pick, prices both sides, and links every claim about the other product to its source.`,
  boardTitle: 'The scorecards',
  boardLead:
    'One tile per tool, with the kind of team that should pick us over it. Open a tile for the verdict, the prices and the full ledger.',
  /** The tile beside the headline: our side of every scorecard. */
  ours: {
    caption: `${PRODUCT_NAME} Team plan`,
    price: priceText(PRICES.teamMonthly),
    per: `a month for ${priceText(PRICES.teamMembers)} members`,
    lines: [
      `${priceText(PRICES.extraMember)} a month for each member after ${TEAM.members}`,
      `${priceText(PRICES.teamYearly)} a year: two months free`,
      'Viewers of a shared link or an embed cost nothing',
      `${TRIAL_DAYS} days free, no card needed`
    ],
    note: 'Prices in rupees, before 18% GST.'
  },
  methodTitle: 'How we write a scorecard',
  methodLead:
    "A comparison written by one side is only useful if you can check it. So every page follows the same three rules, and tells you when it hasn't been re-checked yet.",
  method: [
    {
      icon: 'book' as const,
      title: 'Every claim has a source',
      text: "Facts about the other product link to the vendor's own pages, listed at the foot of each scorecard."
    },
    {
      icon: 'calendar' as const,
      title: 'Every page is dated',
      text: 'Each scorecard says the day its facts were listed. Prices change, so check the vendor before you decide.'
    },
    {
      icon: 'scale' as const,
      title: 'Their strengths come first',
      text: 'Each page opens with when the other tool is the right pick, and says plainly what we do not do yet.'
    }
  ]
};
