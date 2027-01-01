/** Askboard vs Looker Studio `/compare/looker-studio` (plan 12, 3.20). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { OURS } from './ours';
import { ICompareTool } from './types';

export const LOOKER_STUDIO: ICompareTool = {
  slug: 'looker-studio',
  tool: 'Looker Studio',
  vendor: 'Google',
  vendorLegal: 'Google',
  summary:
    'For teams with their data in PostgreSQL, MySQL or another database, who want alerts, Python, AI answers and rules on who sees which rows.',
  priceLine:
    'No charge with a Google account; Pro costs extra per user and project, and many partner connectors charge',
  intro: `Looker Studio is Google's no-cost report builder, and it shines when the data already lives in Google: Sheets, BigQuery, Google Analytics. This page covers where it starts to pinch for a growing company, and what ${PRODUCT_NAME} does differently.`,
  description: `${PRODUCT_NAME} and Looker Studio side by side: pricing, data sources, AI and SQL, who sees what, and alerts.`,
  fitsTheirs: [
    'Your data lives mostly in Google products',
    'Free, shareable reports are enough',
    'Everyone already works in Google Workspace'
  ],
  fitsOurs: [
    'Your tables live in a database like PostgreSQL or MySQL',
    'Different people must see different rows',
    'You want alerts, AI answers and Python'
  ],
  rows: [
    {
      topic: 'Pricing',
      theirs:
        'No charge with a Google account. Looker Studio Pro costs extra, per user and per project, and many partner connectors carry their own fees.',
      ours: OURS.pricing
    },
    {
      topic: 'Data sources',
      theirs: 'Google sources directly; others through partner connectors.',
      ours: OURS.sources
    },
    {
      topic: 'AI and SQL',
      theirs: 'Report building in the browser.',
      ours: 'Ask AI for questions, plus the SQL and Python editors, all on one workspace.'
    },
    {
      topic: 'Who sees what',
      theirs: 'Sharing of reports and data sources.',
      ours: 'Custom roles, rules on rows and columns, and a full audit trail.'
    },
    {
      topic: 'Alerts',
      theirs: 'Scheduled email delivery of reports.',
      ours: 'Condition alerts plus timed digests, sent by email, Slack or WhatsApp.'
    }
  ],
  strong: [
    'Costs nothing, and shares in a click.',
    'Plugs straight into Google Sheets, BigQuery and Google Analytics.',
    'Feels familiar to anyone who lives in Google Workspace.'
  ],
  moving:
    'Point it at BigQuery or at the database your sheets are filled from, rebuild the report people open most as a board, then set alerts on the figures that get checked first thing each day.',
  faq: [
    {
      question: 'When does a team outgrow Looker Studio?',
      answer: [
        'Plenty of teams never do, as long as their reports run on Google data. The usual triggers are data moving into a database of its own, a need to show different people different rows, or wanting alerts and AI answers.'
      ]
    },
    {
      question: `Does ${PRODUCT_NAME} connect to BigQuery?`,
      answer: ['Yes, BigQuery is on the list of databases you can connect directly.']
    },
    {
      question: `Does ${PRODUCT_NAME} connect to Google Sheets?`,
      answer: [
        'Yes. It keeps a copy of the spreadsheet, one table per tab, and updates it on the schedule you pick, every 15 minutes unless you choose otherwise. See [Google Sheets](/integrations/google-sheets) and the guide [Google Sheets, Excel and Tally](/docs/google-sheets-excel-tally).'
      ]
    },
    {
      question: 'Can I share reports with people outside the company?',
      answer: ['Yes: by public link, embedded in your own site, as a PDF, or as a scheduled digest.']
    }
  ],
  sources: [
    { label: 'About Looker Studio Pro', href: 'https://cloud.google.com/looker/docs/studio/about-looker-studio-pro' },
    { label: 'Looker Studio', href: 'https://lookerstudio.google.com/' }
  ],
  marks: 'Google, Looker Studio and BigQuery are trademarks of Google LLC.',
  checkedOn: '27 November 2026',
  updated: '2026-12-26'
};
