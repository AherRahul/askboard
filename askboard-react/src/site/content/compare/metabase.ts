/** Askboard vs Metabase `/compare/metabase` (plan 12, 3.20). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { listText, PYTHON_PACKAGES } from '../facts';
import { OURS } from './ours';
import { ICompareTool } from './types';

export const METABASE: ICompareTool = {
  slug: 'metabase',
  tool: 'Metabase',
  vendor: 'Metabase, Inc.',
  vendorLegal: 'Metabase, Inc.',
  summary:
    'For teams that need row and column security without a higher tier, Python next to their SQL, and nothing to maintain.',
  priceLine: 'Free to host yourself; Cloud from $100 a month for 5 users (Starter) or $575 for 10 (Pro)',
  costExample: {
    members: 10,
    theirs: 'Metabase Cloud Pro, the first plan with row and column security: $575 a month for 10 users.'
  },
  intro: `Metabase is a well-liked open-source BI tool, best known for a question builder that non-technical people can use. Against ${PRODUCT_NAME}, the big differences are which plans include row-level security, whether Python is there, and how much of the running is on you.`,
  description: `${PRODUCT_NAME} and Metabase side by side: pricing, row and column security, AI assistant, AI clients, Python and running it.`,
  fitsTheirs: [
    'Your engineers are happy to host the open-source edition',
    "People who don't write SQL rely on its question builder",
    "You don't need row-level security"
  ],
  fitsOurs: [
    'You need row and column security on every plan',
    'You want Python next to your SQL',
    'You would rather not maintain a BI server'
  ],
  rows: [
    {
      topic: 'Pricing',
      theirs:
        'Open-source edition: free if you host it. Cloud plans: Starter at $100 a month for 5 users, Pro at $575 a month for 10 users, with extra users charged on top.',
      ours: OURS.pricing
    },
    {
      topic: 'Row and column security',
      theirs: 'Pro and Enterprise plans only, not in the open-source edition or Starter.',
      ours: OURS.rls
    },
    { topic: 'AI assistant', theirs: 'Metabot, on every plan.', ours: OURS.ai },
    { topic: 'AI clients (MCP)', theirs: 'An MCP server on every plan.', ours: OURS.mcp },
    {
      topic: 'Python',
      theirs: 'Not built in.',
      ours: `Python editor with ${listText(PYTHON_PACKAGES.slice(0, 4))} and more, in the browser.`
    },
    {
      topic: 'Running it',
      theirs: 'Use Metabase Cloud, or host it yourself and own the upgrades, backups and security patches.',
      ours: OURS.runs
    }
  ],
  strong: [
    'An open-source edition that costs nothing to self-host.',
    'A point-and-click question builder for non-SQL users.',
    'A big community, and a fast start if you host it yourself.'
  ],
  moving:
    'Hook up the same database, recreate the questions people lean on most as charts and boards, give the teams that need them row rules, then switch people over one team at a time.',
  faq: [
    {
      question: 'Does Metabase have row-level security?',
      answer: [
        `Yes, on the Pro and Enterprise plans. ${PRODUCT_NAME} puts row and column rules in every plan, and those rules also bind Ask AI and connected AI clients.`
      ]
    },
    {
      question: `Is ${PRODUCT_NAME} open source like Metabase?`,
      answer: [
        `No, ${PRODUCT_NAME} is not open source. If self-hosting open-source software is a must, look at Metabase's open-source edition or Apache Superset instead.`
      ]
    },
    {
      question: `Can ${PRODUCT_NAME} run Python like a notebook?`,
      answer: [
        `The Python editor gives you ${listText(PYTHON_PACKAGES.slice(0, 4))} and more without leaving the browser, and whatever you produce can be saved as a dataset and charted.`
      ]
    },
    {
      question: "Can people who don't know SQL still build charts?",
      answer: [
        "Yes. You build a chart by dropping columns into a chart type's slots, with no SQL involved, and anyone can put a question to Ask AI in plain English."
      ]
    }
  ],
  sources: [
    { label: 'Metabase pricing', href: 'https://www.metabase.com/pricing/' },
    {
      label: 'Metabase row and column security',
      href: 'https://www.metabase.com/docs/latest/permissions/row-and-column-security'
    },
    { label: 'Metabot', href: 'https://www.metabase.com/features/metabot' }
  ],
  marks: 'Metabase is a trademark of Metabase, Inc.',
  checkedOn: '27 November 2026',
  updated: '2026-12-26'
};
