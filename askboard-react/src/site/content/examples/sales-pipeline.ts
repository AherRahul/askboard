/** Sales pipeline `/examples/sales-pipeline` (plan 05, 3.37.1; seed: pipeline_deals, about 1,900 deals). */
import { IExample } from './types';

export const SALES_PIPELINE: IExample = {
  slug: 'sales-pipeline',
  token: 'ex-sales-pipeline-q7w2k9',
  name: 'Sales pipeline',
  category: 'Sales',
  line: 'Closed revenue, how often deals are won, and what is still in play',
  description:
    'A made-up B2B software company and about 1,900 of its deals over two years: what was booked each month, how often deals are won, which reps and regions bring the bookings in, and the largest deals still open. Amounts are in US dollars.',
  meta: 'A live sales pipeline board on sample data: bookings by month, win rate, average deal size, open pipeline by stage and the largest open deals.',
  answers: [
    {
      charts: 'Bookings, win rate, average deal size',
      question: 'Are we booking more than last month, and winning as often?'
    },
    { charts: 'Open pipeline', question: 'How much is still in play right now?' },
    { charts: 'Bookings by month', question: 'Is the trend going up, flat or down over the last two years?' },
    { charts: 'Open pipeline by stage', question: 'Where are open deals waiting, and how much sits at each stage?' },
    {
      charts: 'Bookings by sales rep, win rate by lead source',
      question: 'Who closes the most, and which lead sources win?'
    },
    { charts: 'Largest open deals', question: 'Which big deals should we chase before the quarter ends?' }
  ],
  dataLine:
    'One table, pipeline_deals, with a row per deal. About 70% of the deals are closed (won or lost); the rest are open.',
  columns: [
    { names: 'deal_id, account', holds: 'The deal and the customer company' },
    { names: 'stage', holds: 'Where the deal is: an open stage, Won or Lost' },
    { names: 'amount', holds: "The deal's value in US dollars" },
    { names: 'owner', holds: 'The sales rep who owns it' },
    { names: 'region, industry', holds: "The customer's location and line of business" },
    { names: 'source', holds: 'Where the lead came from' },
    {
      names: 'created_date, close_month, expected_close_date',
      holds: 'When the deal opened, closed, or is expected to close'
    }
  ],
  steps: [
    'Uploaded the deals as a CSV file.',
    'Made three datasets with SQL: won deals, closed deals (with a Win rate metric) and open deals.',
    'Built four KPI cards, a line chart, three bar charts and a table.',
    'Placed them on one board and added filters for Region, Sales rep and Industry.',
    'Shared the board with a public link.'
  ],
  questions: [
    'Which industry had the highest win rate last quarter?',
    'How much did each sales rep book in the last six months?',
    'Which open deals are expected to close this month?'
  ],
  published: true,
  updated: '2026-12-26'
};
