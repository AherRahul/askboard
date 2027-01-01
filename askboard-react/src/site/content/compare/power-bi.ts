/** Askboard vs Power BI `/compare/power-bi` (plan 12, 3.20). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { PRICES, priceText, rupees, TEAM, teamMonthlyFor } from '../prices';
import { OURS } from './ours';
import { ICompareTool } from './types';

/** Power BI Pro in India, per person per month, billed yearly (the pricing row's ₹1,165; Microsoft's India page). */
const POWER_BI_PRO_INR = 1165;

export const POWER_BI: ICompareTool = {
  slug: 'power-bi',
  tool: 'Power BI',
  vendor: 'Microsoft',
  vendorLegal: 'Microsoft',
  summary:
    'For teams that would like AI answers, SQL and Python together in the browser, one price for the organization, and row-level security nobody is exempt from.',
  priceLine: 'Per person: Pro ₹1,165 or Premium Per User ₹1,995 a month in India (billed yearly, plus GST)',
  costExample: {
    members: 10,
    theirs: `10 people on Pro at ₹1,165 each: ${rupees(POWER_BI_PRO_INR * 10)} a month in India, billed yearly, plus GST.`
  },
  intro: `Power BI is Microsoft's BI tool, and often the default choice for companies already on Microsoft 365. ${PRODUCT_NAME} runs in the browser and ships AI, SQL and Python as part of the product. Below are the differences that matter most to a team that is still growing.`,
  description: `${PRODUCT_NAME} and Power BI side by side: pricing, AI assistant, row-level security, SQL and Python, AI clients and where each runs.`,
  fitsTheirs: [
    'Your team works in Microsoft 365, Excel and Teams',
    'Your reports are built on DAX models',
    'Reports must run on your own servers'
  ],
  fitsOurs: [
    'AI answers, SQL and Python should live in one browser tab',
    'One plan for the whole organization beats a licence per viewer',
    'Row-level security should cover everyone, admins too'
  ],
  rows: [
    {
      topic: 'Pricing',
      theirs:
        'Charged per person, billed yearly: Pro at $14 or Premium Per User at $24 a month (₹1,165 and ₹1,995 in India, plus GST). Viewers also need a licence, unless the content lives on a Premium or Fabric capacity of F64 or above.',
      ours: OURS.pricing
    },
    {
      topic: 'AI assistant',
      theirs:
        'Copilot only works with a paid Fabric capacity of F2 or above, or Premium P1. A Pro or Premium Per User licence on its own does not unlock it.',
      ours: OURS.ai
    },
    {
      topic: 'Row-level security',
      theirs: 'Roles on semantic models; workspace admins, members and contributors are not filtered by them.',
      ours: OURS.rls
    },
    {
      topic: 'SQL and Python',
      theirs: 'DAX and Power Query, plus Python and R visuals inside Power BI Desktop.',
      ours: OURS.sqlPython
    },
    { topic: 'AI clients (MCP)', theirs: 'A modeling MCP server; remote servers in preview.', ours: OURS.mcp },
    {
      topic: 'Where it runs',
      theirs:
        'Reports are built in Power BI Desktop (Windows only), shared through the Power BI service, or hosted on your own machines with Report Server.',
      ours: OURS.runs
    }
  ],
  strong: [
    'Close ties to Microsoft 365, Excel and Teams.',
    'A mature semantic model, with DAX for complicated measures.',
    'A huge community, plenty of partners and no shortage of training.'
  ],
  moving:
    'Start from the data the report already uses, whether a database or a spreadsheet, and rebuild the most-opened report as a board. Describe its key columns for Ask AI once, then run both tools in parallel for a few weeks before bringing over the rest.',
  faq: [
    {
      question: `Is ${PRODUCT_NAME} cheaper than Power BI?`,
      answer: [
        `From ${TEAM.members} people up, yes, on list prices. Power BI charges each person, viewers included unless you buy capacity: 10 people on Pro come to ${rupees(POWER_BI_PRO_INR * 10)} a month, billed yearly. Our plan covers the organization, with ${priceText(PRICES.teamMembers)} members included at ${priceText(PRICES.teamMonthly)} a month and ${priceText(PRICES.extraMember)} for each one after that, so the same 10 people cost ${rupees(teamMonthlyFor(10))} a month. Both before GST; for 1 to 4 people, Pro alone costs less.`
      ]
    },
    {
      question: `Does ${PRODUCT_NAME} have something like Copilot?`,
      answer: [
        "Ask AI takes plain-English questions, suggests charts and boards, and shows you the SQL for each answer. It uses your organization's own AI key, so there is no extra capacity to buy."
      ]
    },
    {
      question: 'Can I keep using Excel files?',
      answer: [
        'Yes. Upload them as they are (CSV, Excel, JSON, Parquet and SQLite all work), or connect the database that feeds the spreadsheet.'
      ]
    },
    {
      question: `Can ${PRODUCT_NAME} run on our own servers?`,
      answer: [
        'Not today: there is no self-hosted edition yet. Where production reports have to stay on your own hardware, Report Server or another self-hosted product is the safer pick.'
      ]
    }
  ],
  sources: [
    {
      label: 'Power BI pricing (Microsoft)',
      href: 'https://www.microsoft.com/en-us/power-platform/products/power-bi/pricing'
    },
    {
      label: 'Power BI pricing, India (Microsoft)',
      href: 'https://www.microsoft.com/en-in/power-platform/products/power-bi/pricing'
    },
    {
      label: 'Copilot in Power BI',
      href: 'https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-introduction'
    },
    {
      label: 'Row-level security with Power BI',
      href: 'https://learn.microsoft.com/en-us/fabric/security/service-admin-row-level-security'
    }
  ],
  marks: 'Power BI, Fabric, Excel and Microsoft 365 are trademarks of Microsoft Corporation.',
  checkedOn: '27 November 2026',
  updated: '2026-12-26'
};
