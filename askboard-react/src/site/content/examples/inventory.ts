/** Inventory and stock `/examples/inventory` (plan 05, 3.37.7; seed: 25 products in 3 warehouses, 1,800 rows). */
import { IExample } from './types';

export const INVENTORY: IExample = {
  slug: 'inventory',
  token: 'ex-inventory-w6j3s8',
  name: 'Inventory and stock',
  category: 'Operations',
  line: 'What each warehouse holds, how long it lasts, and what to order next',
  description:
    'A made-up home and kitchen goods distributor with 25 products in three warehouses (Mumbai, Bengaluru and Delhi), month by month for two years. See what the stock is worth, how many days it lasts, what ran out and cost sales, and what to reorder. Amounts are in rupees.',
  meta: 'A live inventory board built on sample data. See what the stock is worth, how many days it will last, the sales lost to stock-outs, what needs reordering, and how the warehouses compare.',
  answers: [
    { charts: 'Stock value, days of cover', question: 'How much is tied up in stock, and how long will it last?' },
    {
      charts: 'Sales lost to empty shelves, products to reorder',
      question: 'What did running out cost us, and what needs ordering?'
    },
    { charts: 'Products: sales, margin and stock tied up', question: 'Which products earn their shelf space?' },
    { charts: 'Days of cover by category', question: 'Which categories are running low?' },
    {
      charts: 'Stock movement last month, stock value by warehouse',
      question: 'Where did stock come from and go to, warehouse by warehouse?'
    },
    { charts: 'Lowest stock, by days of cover', question: 'Which products will run out first?' }
  ],
  dataLine:
    'One table with a row per product, warehouse and month: 25 products in 3 warehouses over 24 months, 1,800 rows.',
  columns: [
    { names: 'month', holds: 'The month the row describes' },
    { names: 'product, category, supplier', holds: 'What it is, its category, and who supplies it' },
    { names: 'warehouse', holds: 'Mumbai, Bengaluru or Delhi' },
    {
      names: 'opening_units, received_units, sold_units, returned_units, written_off_units, closing_units',
      holds: 'How stock moved during the month'
    },
    {
      names: 'on_order_units, reorder_level, lead_time_days',
      holds: 'What is on its way, when to reorder, and how long delivery takes'
    },
    { names: 'unit_cost, unit_price', holds: 'Cost and selling price in rupees' },
    {
      names: 'stock_value, sales_value, lost_sales_value',
      holds: 'Stock and sales in rupees, and sales missed while out of stock'
    },
    { names: 'below_reorder, days_of_cover', holds: 'Whether to reorder, and how many days the stock lasts' }
  ],
  steps: [
    'Brought in the month-end stock figures from a CSV upload.',
    'Made datasets for stock by month, the latest month by product, and the stock movement.',
    'Built four KPI cards, a bubble chart, a bullet chart, a waterfall, a line chart and a table.',
    'Arranged them on a board with Warehouse and Category filters.',
    'Shared the board with a public link.'
  ],
  questions: [
    'Which products are below their reorder level in Mumbai?',
    'How much stock value is in Appliances?',
    "Which supplier's products run out most often?"
  ],
  published: true,
  updated: '2026-12-26'
};
