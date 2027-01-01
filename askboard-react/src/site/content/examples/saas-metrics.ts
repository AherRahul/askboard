/** SaaS metrics `/examples/saas-metrics` (plan 05, 3.37.2; seed: saas_customer_months, about 2,200 customers). */
import { IExample } from './types';

export const SAAS_METRICS: IExample = {
  slug: 'saas-metrics',
  token: 'ex-saas-metrics-m4p8z1',
  name: 'SaaS metrics',
  category: 'Founders and finance',
  line: 'Recurring revenue, churn, and how long each signup cohort sticks around',
  description:
    'A made-up subscription software company with about 2,200 customers, one row per customer per month: recurring revenue, customers won and lost, where MRR moved each month, and how long customers from each signup month stay. Amounts are in US dollars.',
  meta: 'A live SaaS board built on sample data: monthly recurring revenue, active and lost customers, what moved MRR each month, and how well each signup month is retained.',
  answers: [
    { charts: 'MRR, active customers', question: 'How big is the business this month, and is it growing?' },
    { charts: 'Net new MRR, customers lost', question: 'Did we add more revenue than we lost?' },
    { charts: 'MRR by plan', question: 'Which plans bring in the recurring revenue?' },
    {
      charts: 'Where MRR moved each month',
      question: 'How much came from new customers, upgrades, downgrades and churn?'
    },
    {
      charts: 'Customers retained by signup month',
      question: 'Are recent signups sticking around longer than earlier ones?'
    },
    { charts: 'MRR by country', question: 'Which countries pay the most today?' }
  ],
  dataLine: 'One table, saas_customer_months, with a row per customer per month (about 25,000 rows).',
  columns: [
    { names: 'month', holds: 'The month the row describes' },
    { names: 'customer_id', holds: 'The customer' },
    { names: 'plan, country', holds: "The customer's plan and country that month" },
    { names: 'mrr', holds: 'Monthly recurring revenue from the customer, in US dollars' },
    { names: 'active, churned', holds: 'Whether the customer was paying, and whether they left that month' },
    { names: 'movement, mrr_change', holds: 'New, expansion, contraction or churn, and by how much MRR moved' },
    { names: 'signup_month, months_since_signup', holds: 'When the customer joined, and how long ago' }
  ],
  steps: [
    'Uploaded the customer months as a CSV file.',
    'Made datasets for all customer months, the MRR movements, the cohorts and the latest month.',
    'Built four KPI cards, two bar charts, a cohort chart and a map.',
    'Arranged them on a board with Plan and Country filters.',
    'Shared the board with a public link.'
  ],
  questions: [
    'What was net new MRR in each of the last six months?',
    'Which plan loses the most customers?',
    'How many customers who signed up in January are still active?'
  ],
  published: true,
  updated: '2026-12-26'
};
