/** Askboard vs Tableau `/compare/tableau` (plan 12, 3.20). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { PRICES, priceText } from '../prices';
import { OURS } from './ours';
import { ICompareTool } from './types';

export const TABLEAU: ICompareTool = {
  slug: 'tableau',
  tool: 'Tableau',
  vendor: 'Salesforce',
  vendorLegal: 'Salesforce',
  summary:
    'For teams where most people read dashboards and ask questions rather than build visual analyses, and who want AI, SQL and Python in a single plan.',
  priceLine:
    'Each person pays by role: $75 a month for a Creator, $42 for an Explorer, $15 for a Viewer (Standard, yearly)',
  costExample: {
    members: 23,
    theirs: '3 Creators and 20 Viewers on the Standard edition: roughly $525 a month, billed yearly.'
  },
  intro: `Tableau is the visual exploration tool many analysts love, priced per person and per role. ${PRODUCT_NAME} puts boards, AI, SQL and Python for the whole team in one workspace. Here is how they compare.`,
  description: `${PRODUCT_NAME} and Tableau side by side: pricing, AI assistant, building charts, SQL and Python, and where each runs.`,
  fitsTheirs: [
    'Specialist analysts explore data visually all day',
    'Dashboards must be hosted on your own Tableau Server',
    'You already have Tableau skills in the team'
  ],
  fitsOurs: [
    'Most of the team reads dashboards and asks questions; few build analyses',
    'AI, SQL and Python should come in one plan',
    "You don't want to split people into creators and viewers"
  ],
  rows: [
    {
      topic: 'Pricing',
      theirs:
        'Each person pays by role, billed yearly. On the Standard edition a Creator is $75 a month, an Explorer $42 and a Viewer $15, so 3 Creators plus 20 Viewers is roughly $525 a month.',
      ours: OURS.pricing
    },
    {
      topic: 'AI assistant',
      theirs: 'Tableau Agent is only included with Tableau Cloud+ or the Tableau+ bundle.',
      ours: OURS.ai
    },
    {
      topic: 'Building',
      theirs: 'A drag-and-drop canvas for visual analysis: powerful, but it takes time to learn.',
      ours: OURS.building
    },
    {
      topic: 'SQL and Python',
      theirs: 'Calculated fields; Python needs TabPy, installed and run on its own.',
      ours: OURS.sqlPython
    },
    {
      topic: 'Where it runs',
      theirs: 'Hosted on Tableau Cloud, or on your own hardware with Tableau Server.',
      ours: OURS.runs
    }
  ],
  strong: [
    'Some of the best visual exploration tools for analysts.',
    'Tableau Public, with a huge community gallery to learn from.',
    'Self-hosting through Tableau Server.'
  ],
  moving:
    'Begin with the dashboards most people only read: rebuild them on the same database and describe their key columns for Ask AI. Analysts can keep exploring in Tableau for as long as they need it.',
  faq: [
    {
      question: `Is ${PRODUCT_NAME} a Tableau alternative for small teams?`,
      answer: [
        `If what the team mostly needs is shared dashboards, alerts and answers to questions, yes. Tableau bills each person by role; our plan is per organization, with members included: ${priceText(PRICES.teamMonthly)} a month covers ${priceText(PRICES.teamMembers)} members, and each extra member is ${priceText(PRICES.extraMember)}, before GST.`
      ]
    },
    {
      question: `Does ${PRODUCT_NAME} have AI like Tableau Agent?`,
      answer: [
        "Ask AI takes plain-English questions and suggests charts and boards. Every member gets it, with no extra AI bundle to buy, and it runs on your organization's own AI key."
      ]
    },
    {
      question: 'Can I explore data visually the way analysts do in Tableau?',
      answer: [
        "You build charts by placing columns on a chart type's slots and filter boards live, and the SQL and Python editors cover deeper analysis. Tableau's free-form visual canvas has no direct equivalent here."
      ]
    },
    {
      question: `Can ${PRODUCT_NAME} be self-hosted like Tableau Server?`,
      answer: [
        'Not yet, there is no self-hosted edition. If dashboards have to run on your own hardware, stay with Tableau Server or pick another self-hosted product.'
      ]
    }
  ],
  sources: [
    { label: 'Tableau pricing', href: 'https://www.tableau.com/pricing/teams-orgs' },
    { label: 'Tableau Agent', href: 'https://www.tableau.com/products/tableau-agent' },
    { label: 'Python with TabPy', href: 'https://github.com/tableau/TabPy' }
  ],
  marks: 'Tableau is a trademark of Salesforce, Inc.',
  checkedOn: '27 November 2026',
  updated: '2026-12-26'
};
