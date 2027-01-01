/** Marketing campaigns `/examples/marketing-campaigns` (plan 05, 3.37.5; seed: 13 campaigns, 6 channels, 104 weeks). */
import { IExample } from './types';

export const MARKETING_CAMPAIGNS: IExample = {
  slug: 'marketing-campaigns',
  token: 'ex-marketing-k5x1d3',
  name: 'Marketing campaigns',
  category: 'Marketing',
  line: 'What each channel costs and what it brings back',
  description:
    "A made-up software company's 13 campaigns on six channels (Email, Webinars, Content & SEO, and ads on Google, Meta and LinkedIn), week by week for two years. See what each channel costs, the leads and customers it brings, and the revenue that comes back. Amounts are in US dollars.",
  meta: 'A live marketing board built on sample data: what the campaigns cost, the leads they bring, the return on ad spend and the price of each lead, split by channel and campaign.',
  answers: [
    { charts: 'Spend, leads', question: 'How much did we spend, and how many leads did it bring?' },
    { charts: 'Cost per lead, return on ad spend', question: 'Is marketing getting cheaper, and does it pay back?' },
    { charts: 'Leads by month and channel', question: 'Which channels bring leads, month by month?' },
    { charts: 'Spend by channel', question: 'Where does the budget go?' },
    {
      charts: 'Cost per lead by channel, spend and revenue by channel',
      question: 'Which channel gives the most back for each dollar?'
    },
    { charts: 'Campaign results', question: 'Which campaigns should we keep, and which should we stop?' }
  ],
  dataLine: 'One table with a row per campaign per week.',
  columns: [
    { names: 'week_start, month', holds: 'The week the row covers, and its month' },
    { names: 'channel, campaign', holds: 'Where the campaign ran, and its name' },
    { names: 'spend', holds: 'What the week cost, in US dollars' },
    { names: 'impressions, clicks', holds: 'How often it was seen and clicked' },
    { names: 'leads, customers', holds: 'The sign-ups it brought, and how many became customers' },
    { names: 'revenue', holds: 'First-year revenue from those customers, in US dollars' }
  ],
  steps: [
    'Uploaded the campaign weeks as a CSV file.',
    'Built a dataset from the campaign weeks and added two metrics: return on ad spend, and cost per lead.',
    'Built four KPI cards, three bar charts, a pie chart and a table.',
    'Arranged them on a board with Channel and Week filters.',
    'Shared the board with a public link.'
  ],
  questions: [
    'Last quarter, which channel brought in leads most cheaply?',
    'How many customers did webinars bring this year?',
    'What was the return on ad spend for LinkedIn Ads by month?'
  ],
  published: true,
  updated: '2026-12-26'
};
