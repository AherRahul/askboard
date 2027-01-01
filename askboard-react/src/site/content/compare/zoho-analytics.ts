/** Askboard vs Zoho Analytics `/compare/zoho-analytics` (plan 12, 3.20). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { PRICES, priceText } from '../prices';
import { OURS } from './ours';
import { ICompareTool } from './types';

export const ZOHO_ANALYTICS: ICompareTool = {
  slug: 'zoho-analytics',
  tool: 'Zoho Analytics',
  vendor: 'Zoho Corporation',
  vendorLegal: 'Zoho Corporation',
  summary:
    "For teams whose data sits in their own databases, who don't want a cap on the rows they query, and who need SQL, Python, MCP and row rules in one product.",
  priceLine:
    'A Free plan for 2 users, then Basic, Standard, Premium and Enterprise, each with a set number of users and a row cap',
  intro: `Zoho Analytics is one of the most common BI tools in India. It is priced per organization, with a set number of users and a cap on rows for each plan. This is how ${PRODUCT_NAME} differs.`,
  description: `${PRODUCT_NAME} and Zoho Analytics side by side: plans and users, data limits, AI assistant, SQL and Python, and AI clients.`,
  fitsTheirs: ['You already run on Zoho apps', 'You want a low entry price', 'Your data fits within its row limits'],
  fitsOurs: [
    'Your data lives in your own databases',
    "You don't want a row allowance on what you query",
    'SQL, Python, MCP and row rules should all be in one product'
  ],
  rows: [
    {
      topic: 'Plans and users',
      theirs:
        'A Free plan (2 users, 10,000 rows), then Basic with 2 users, Standard with 5, Premium with 15 and Enterprise with 50. More users and viewers cost extra. There is a 15-day trial, and paying yearly takes 20% off.',
      ours: OURS.pricing
    },
    {
      topic: 'Data limits',
      theirs:
        'Each plan caps stored rows: Basic 0.5 million, Standard 1 million, Premium 5 million, Enterprise 50 million. Add-ons raise the cap.',
      ours: 'No row cap on live queries, which go straight to your database. Imported datasets are copies we store and refresh on a schedule.'
    },
    {
      topic: 'AI assistant',
      theirs: 'Ask Zia and Zia agents, drawing on a monthly pool of AI credits that depends on the plan.',
      ours: OURS.ai
    },
    { topic: 'SQL and Python', theirs: 'Query tables, with a limit per plan.', ours: OURS.sqlPython },
    { topic: 'AI clients (MCP)', theirs: 'Not listed on the pricing page.', ours: OURS.mcp }
  ],
  strong: [
    'A free plan, and paid plans that start low.',
    "Built-in links to Zoho's own apps.",
    'Years of use by Indian businesses.'
  ],
  moving:
    'Connect the database behind your Zoho reports, rebuild the dashboards the team uses most, and add row rules so each team sees only its own figures.',
  faq: [
    {
      question: `Is ${PRODUCT_NAME} a Zoho Analytics alternative in India?`,
      answer: [
        `It is priced in rupees, per organization, with members included: ${priceText(PRICES.teamMonthly)} a month for ${priceText(PRICES.teamMembers)} members and ${priceText(PRICES.extraMember)} for each one after that, before GST. Next to boards it brings the SQL and Python editors, an MCP server, and row and column rules which govern AI answers as well.`
      ]
    },
    {
      question: 'How much does Zoho Analytics cost?',
      answer: [
        "There are five tiers (Free, Basic, Standard, Premium, Enterprise), and paying yearly costs less than paying monthly. For current rupee prices, see Zoho's own pricing page."
      ]
    },
    {
      question: `Does ${PRODUCT_NAME} connect to Zoho apps?`,
      answer: ['Not directly. Connect the database behind them, or export the data as CSV or Excel and upload it.']
    },
    {
      question: `Is there a row limit in ${PRODUCT_NAME}?`,
      answer: [
        "Not on live queries: they run on your own database. Uploaded files and imported datasets are stored copies, sized by the workspace's settings."
      ]
    }
  ],
  sources: [{ label: 'Zoho Analytics pricing', href: 'https://www.zoho.com/analytics/pricing.html' }],
  marks: 'Zia, Zoho and Zoho Analytics are trademarks of Zoho Corporation Pvt. Ltd.',
  checkedOn: '5 December 2026',
  updated: '2026-12-26'
};
