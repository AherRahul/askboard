/** Online store `/examples/online-store` (plan 05, 3.37.3; seed: online orders, about 12,800 over 24 months). */
import { IExample } from './types';

export const ONLINE_STORE: IExample = {
  slug: 'online-store',
  token: 'ex-online-store-r3n6t5',
  name: 'Online store',
  category: 'E-commerce',
  line: 'Revenue, orders and returns, state by state',
  description:
    'A made-up Indian beauty and personal care brand selling online: about 12,800 orders of 14 products over two years, to buyers in 17 states. See revenue from new and returning customers, where buyers live, which traffic sources sell, and which products come back. Amounts are in rupees.',
  meta: 'A live online store board on sample data: revenue, orders, average order value, return rate, revenue by state and traffic source, and product results.',
  answers: [
    {
      charts: 'Revenue, orders, average order value, return rate',
      question: 'Is this month better or worse than last month?'
    },
    {
      charts: 'Revenue by month, new and returning customers',
      question: 'Is growth coming from new buyers or from people coming back?'
    },
    { charts: 'Revenue by state', question: 'Where in India do our buyers live?' },
    { charts: 'Revenue by traffic source', question: 'Which channels bring in the revenue?' },
    { charts: 'Orders by payment method', question: 'How do people prefer to pay?' },
    { charts: 'Products', question: 'Which products sell best, and which are returned most?' }
  ],
  dataLine: 'One table of orders, a row per order.',
  columns: [
    { names: 'order_id', holds: 'The order' },
    { names: 'order_date, order_month', holds: 'When it was placed, and its month' },
    { names: 'state', holds: 'The Indian state it was delivered to' },
    { names: 'traffic_source', holds: 'Where the buyer came from' },
    { names: 'product, category', holds: 'What was bought, and its category' },
    { names: 'payment_method', holds: 'How the buyer paid' },
    { names: 'customer_type', holds: 'New or returning customer' },
    { names: 'revenue, quantity', holds: "The order's value in rupees, and how many items" },
    { names: 'returned', holds: 'Whether the order came back' }
  ],
  steps: [
    'Uploaded the orders as a CSV file.',
    'Made a dataset of the orders.',
    'Built four KPI cards, a bar chart, a map of India, a second bar chart, a pie chart and a table.',
    'Arranged them on a board with Category, Traffic source and Order date filters.',
    'Shared the board with a public link.'
  ],
  questions: [
    'Which state had the highest return rate last quarter?',
    'What share of revenue came from returning customers this year?',
    'Which product sold the most on Instagram?'
  ],
  published: true,
  updated: '2026-12-26'
};
