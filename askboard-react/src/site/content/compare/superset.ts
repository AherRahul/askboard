/** Askboard vs Apache Superset `/compare/superset` (plan 12, 3.20). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { OURS } from './ours';
import { ICompareTool } from './types';

export const SUPERSET: ICompareTool = {
  slug: 'superset',
  tool: 'Apache Superset',
  vendor: 'Apache Software Foundation',
  vendorLegal: 'the Apache Software Foundation',
  summary:
    'For teams that want AI answers, Python and row rules that reach into SQL too, without running BI servers themselves.',
  priceLine:
    'Free software; the hosting and upkeep are yours. Hosted Superset from Preset has a free tier of up to 5 users',
  intro: `Apache Superset is open source and free, with lots of chart types and a capable SQL editor, provided someone on the team can run it. ${PRODUCT_NAME} is a hosted workspace with AI as part of the product. Here is the comparison.`,
  description: `${PRODUCT_NAME} and Apache Superset side by side: pricing, row-level security, AI assistant, AI clients and running it.`,
  fitsTheirs: [
    'You have engineers and want a free, Apache-licensed tool',
    'You want full control of the code and the hosting',
    'You are happy to host and upgrade it yourselves'
  ],
  fitsOurs: [
    'You would rather not run BI infrastructure',
    'You want AI answers and Python out of the box',
    'Row-level security should cover SQL work too'
  ],
  rows: [
    {
      topic: 'Pricing',
      theirs:
        'The software is free under an open-source licence; hosting and maintenance are your cost. Preset sells hosted Superset, with a free tier of up to 5 users.',
      ours: OURS.pricing
    },
    {
      topic: 'Row-level security',
      theirs:
        "Row-level filters can be set on datasets, but Superset's SQL Lab only honours them once a feature flag is switched on.",
      ours: `${OURS.rls} Raw SQL is refused on a connection where a rule covers the member.`
    },
    { topic: 'AI assistant', theirs: 'None built in; Preset adds one.', ours: OURS.ai },
    { topic: 'AI clients (MCP)', theirs: 'Superset 6.1 added an MCP service you switch on yourself.', ours: OURS.mcp },
    {
      topic: 'Running it',
      theirs:
        'Your team operates the metadata database, the cache, the background workers, and every upgrade and security patch.',
      ours: OURS.runs
    }
  ],
  strong: [
    'Free under the Apache licence, and fully in your hands.',
    'Many chart types and a capable SQL editor.',
    'Preset runs it for you if you prefer.'
  ],
  moving:
    'Connect the databases Superset uses today, recreate the most-viewed dashboards, and move any transformation code that sat around Superset into the Python editor or an automation.',
  faq: [
    {
      question: 'Is Apache Superset really free?',
      answer: [
        'The code costs nothing. Operating it does: you need a server, a backed-up metadata database, workers for alerts and reports, and time for upgrades and patches.'
      ]
    },
    {
      question: `Does ${PRODUCT_NAME} apply row-level security in SQL?`,
      answer: [
        'Yes. The same row and column rules hold in charts, boards, downloads and AI answers. If a rule covers a member, raw SQL and Python on that connection are blocked for them unless their role explicitly allows it.'
      ]
    },
    {
      question: `Does ${PRODUCT_NAME} have a SQL editor like Superset's?`,
      answer: [
        'The SQL editor has tabs, saved queries, history and the query plan, and any result can become a dataset for charts.'
      ]
    },
    {
      question: `Is ${PRODUCT_NAME} open source?`,
      answer: [`No, it isn't. When open-source self-hosting is a requirement, Superset itself is the better match.`]
    }
  ],
  sources: [
    { label: 'Apache Superset', href: 'https://superset.apache.org/' },
    { label: 'Superset security', href: 'https://superset.apache.org/docs/security/' },
    { label: 'Preset pricing', href: 'https://preset.io/pricing/' }
  ],
  marks: 'Apache and Apache Superset are trademarks of the Apache Software Foundation.',
  checkedOn: '27 November 2026',
  updated: '2026-12-26'
};
